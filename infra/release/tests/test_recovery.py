"""Changing-state regressions for the reviewed recovery and authority defects.

These execute controller paths against in-memory services; they are not live IAM
or Terraform validation. Real-SDK request contracts remain in test_controller.
"""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from infra.release.core import *
from infra.release.controller import Controller
from infra.release.bootstrap import scheduler_boundaries, policies
from infra.release.tests import test_release_flow


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.cwd=os.getcwd();os.chdir(self.directory.name)
        self.c,self.runtime=test_release_flow.FlowTest().fixture(self.directory.name)
        self.context=patch('infra.release.controller.changes',return_value=['worker']);self.context.start()
        self.sleep=patch('infra.release.controller.time.sleep');self.sleep.start()
        self.github=patch('infra.release.controller.github',return_value={'id':1});self.gh=self.github.start()

    def tearDown(self):
        self.github.stop();self.sleep.stop();self.context.stop();os.chdir(self.cwd);self.directory.cleanup()

    def prepare(self):
        self.c.prepare();self.c.hydrate();self.c.state['frontend_compatibility']=self.c.compatibility_report;self.c.checkpoint();return json.loads((self.c.root/'approval.json').read_text())

    def fail_migration(self):
        f=Path('src/main/resources/db/migration/V48__fixture.sql');f.write_text('new synthetic migration')
        declaration=Path('infra/release/migrations.json');declaration.parent.mkdir(parents=True,exist_ok=True)
        declaration.write_bytes(encoded({f.name:{'sha256':digest(f.read_bytes()),'mode':'irreversible'}}))
        self.c.irreversible_snapshot=Mock()
        approval=self.prepare()
        self.c.migrate=Mock(side_effect=ReleaseError('MIGRATION_FAILED'))
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_FAILED'):self.c.deploy(approval)
        self.assertEqual(0,self.runtime['concurrency']);self.assertEqual('Disabled',self.runtime['mapping']['State'])
        return approval

    def test_pause_migration_failure_resume_verifies_own_pause(self):
        approval=self.fail_migration()
        def migrated():
            self.assertEqual(0,self.runtime['concurrency']);self.assertEqual('Disabled',self.runtime['mapping']['State'])
        self.c.migrate.side_effect=migrated
        self.c.deploy(approval)
        self.assertEqual('complete',self.c.state['phase']);self.assertEqual(1,self.c.apply_count)

    def test_externally_restored_original_processing_is_repaused_before_resume(self):
        approval=self.fail_migration()
        self.runtime.update(concurrency=None);self.runtime['mapping']['State']='Enabled'
        self.c.migrate.side_effect=lambda:self.assertEqual((0,'Disabled'),(self.runtime['concurrency'],self.runtime['mapping']['State']))
        self.c.deploy(approval)
        self.assertEqual(2,self.c.clients['lambda'].put_function_concurrency.call_count)

    def test_unrelated_mapping_and_concurrency_drift_stops_resume(self):
        approval=self.fail_migration();self.c.migrate.reset_mock()
        self.runtime['mapping']['BatchSize']=9
        with self.assertRaisesRegex(ReleaseError,'OPERATIONAL_STATE_CHANGED'):self.c.deploy(approval)
        self.c.migrate.assert_not_called();self.assertEqual(0,self.c.apply_count)
        self.runtime['mapping']['BatchSize']=1;self.runtime['concurrency']=8
        with self.assertRaisesRegex(ReleaseError,'EXTERNAL_CONCURRENCY_DRIFT'):self.c.deploy(approval)

    def test_runner_loss_during_plan_reexecutes_read_only_plan_with_new_approval(self):
        tf=self.c.tf.side_effect;first=[True]
        def fail(args,log):
            tf(args,log)
            if args[0]=='plan' and first[0]:first[0]=False;raise TimeoutError()
        self.c.tf.side_effect=fail
        with self.assertRaises(TimeoutError):self.c.prepare()
        self.assertEqual('intent',self.c.state['operations']['plan']['status'])
        self.c.prepare();self.assertEqual('prepared',self.c.state['phase'])
        self.assertEqual(2,sum(x.args[0][0]=='plan' for x in self.c.tf.call_args_list))
        self.assertEqual(0,self.c.apply_count)

    def test_safe_abandon_preparing_plan_intent_retains_evidence(self):
        self.c.store.acquire(self.c.revision)
        self.c.state={'phase':'preparing','operations':{'plan':{'status':'intent'}}};self.c.checkpoint()
        self.c.abandon()
        self.assertEqual('abandoned',self.c.state['phase']);self.assertIsNone(self.c.store.json('active.json')[0])
        self.assertIsNotNone(self.c.store.journal(self.c.revision)[0])

    def test_abandon_done_publication_and_failed_plan_preserves_processing_and_evidence(self):
        c=self.c;c.store.acquire(c.revision)
        publication={'digest':'sha256:'+'1'*64,'image_id':'sha256:'+'2'*64}
        c.state={'revision':c.revision,'phase':'preparing','operations':{
            'publish':{'status':'done','result':publication},'plan':{'status':'intent'}}}
        c.checkpoint();before=copy.deepcopy(self.runtime)
        c.published_image=Mock(side_effect=AssertionError('Completed publication must not be rechecked by old code'))
        c.abandon()
        self.assertEqual('abandoned',c.state['phase'])
        self.assertEqual(publication,c.state['operations']['publish']['result'])
        self.assertIsNone(c.store.json('active.json')[0])
        self.assertIsNotNone(c.store.journal(c.revision)[0])
        self.assertEqual(before,self.runtime)
        c.published_image.assert_not_called();c.publish.assert_not_called();c.tf.assert_not_called()
        self.assertEqual(0,c.apply_count)
        c.clients['lambda'].put_function_concurrency.assert_not_called()
        c.clients['lambda'].update_event_source_mapping.assert_not_called()

    def test_abandon_uncertain_publication_requires_stopped_runner_and_exact_registry_read(self):
        self.c.store.acquire(self.c.revision)
        self.c.upload('candidate.json');self.c.state={'phase':'preparing','operations':{'publish':{'status':'intent','runner_run':'17'}}};self.c.checkpoint()
        self.c.published_image=Mock(return_value=None)
        self.gh.return_value={'status':'in_progress'}
        with self.assertRaisesRegex(ReleaseError,'PUBLICATION_RUNNER_OUTCOME'):self.c.abandon()
        self.assertIsNotNone(self.c.store.json('active.json')[0])
        self.gh.return_value={'status':'completed'};self.c.abandon()
        self.assertEqual('absent',self.c.state['operations']['publish']['resolution'])

    def test_pause_and_restore_reconcile_loss_on_both_sides_of_write(self):
        self.prepare();original=json.loads((self.c.root/'original.json').read_text())
        l=self.c.clients['lambda'];write=l.put_function_concurrency.side_effect
        l.put_function_concurrency.side_effect=lambda **k: (_ for _ in ()).throw(TimeoutError())
        with self.assertRaises(TimeoutError):self.c.pause(original)
        l.put_function_concurrency.side_effect=write;self.c.pause(original)
        delete=l.delete_function_concurrency.side_effect
        def lost(**k):delete(**k);raise TimeoutError()
        l.delete_function_concurrency.side_effect=lost
        with self.assertRaises(TimeoutError):self.c.restore(original,{})
        count=l.delete_function_concurrency.call_count
        self.c.restore(original,{})
        self.assertEqual(count,l.delete_function_concurrency.call_count)
        self.assertEqual('Enabled',self.runtime['mapping']['State'])

    def test_protected_restore_before_apply_and_unsafe_migration(self):
        approval=self.prepare();original=json.loads((self.c.root/'original.json').read_text());self.c.pause(original)
        self.c.restore_release(approval)
        self.assertEqual('restored',self.c.state['phase']);self.assertIsNone(self.c.store.json('active.json')[0])
        self.assertEqual(None,self.runtime['concurrency']);self.assertEqual(0,self.c.apply_count)

    def test_unsafe_migration_restore_retains_pause_and_lock(self):
        approval=self.fail_migration();self.c.state['operations']['migration_task']={'status':'done','result':'synthetic'}
        self.c.state['migration_verified']=True;self.c.checkpoint()
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_COMPATIBILITY'):self.c.restore_release(approval)
        self.assertEqual(0,self.runtime['concurrency']);self.assertIsNotNone(self.c.store.json('active.json')[0])

    def failed_apply(self,partial=False):
        approval=self.prepare();tf=self.c.tf.side_effect
        def fail(args,log):
            if args[0]=='apply':
                self.c.apply_count+=1
                if partial:
                    tf(['state','pull'],'partial.json')
                    state=json.loads((self.c.root/'partial.json').read_text());state['serial']+=1
                    # Changed, but deliberately not the approved final state.
                    state['resources'][0]['instances'][0]['attributes']['source_code_hash']='partial'
                    self.c.partial_state=state
                raise ReleaseError('COMMAND_FAILED')
            if args[:2]==['state','pull'] and hasattr(self.c,'partial_state'):
                (self.c.root/log).write_bytes(encoded(self.c.partial_state));return
            tf(args,log)
        self.c.tf.side_effect=fail
        with self.assertRaisesRegex(ReleaseError,'COMMAND_FAILED'):self.c.deploy(approval)
        return approval

    def test_unchanged_failed_apply_can_restore_after_live_refresh(self):
        # Fixture's pre-apply resource must differ from desired plan.
        approval=self.failed_apply()
        self.c.restore_release(approval)
        self.assertTrue(self.c.state['apply_no_changes_verified']);self.assertEqual(1,self.c.apply_count)
        self.assertTrue(any(x.args[0][:2]==['plan','-refresh-only'] for x in self.c.tf.call_args_list))

    def test_partial_apply_never_restores_or_repeats_apply(self):
        approval=self.failed_apply(partial=True)
        with self.assertRaisesRegex(ReleaseError,'RESTORE_REQUIRES'):self.c.restore_release(approval)
        with self.assertRaisesRegex(ReleaseError,'PARTIAL_APPLY'):self.c.deploy(approval)
        self.assertEqual(1,self.c.apply_count);self.assertEqual(0,self.runtime['concurrency'])
        self.assertIsNotNone(self.c.store.json('active.json')[0])

    def test_marker_failure_and_durable_failure_resume_only_finalization(self):
        from urllib.error import HTTPError
        approval=self.prepare();self.gh.side_effect=HTTPError('private',403,'rejected',{},None)
        archive=self.c.archive_evidence;self.c.archive_evidence=Mock(side_effect=RuntimeError('durable failure'))
        with self.assertRaises(RuntimeError):self.c.deploy(approval)
        self.assertEqual('verified',self.c.state['phase']);self.assertEqual(None,self.runtime['concurrency'])
        self.assertIsNotNone(self.c.store.json('active.json')[0])
        self.c.summary=Mock();self.c.preserve_failure()
        self.assertEqual('DEPLOYED_FINALIZATION_PENDING',self.c.summary.call_args.args[0]['status'])
        pause_count=self.c.clients['lambda'].put_function_concurrency.call_count
        self.c.archive_evidence=archive;calls=self.gh.call_count
        self.c.deploy(approval)
        self.assertEqual(calls,self.gh.call_count)
        self.assertEqual(1,self.c.apply_count);self.assertEqual(pause_count,self.c.clients['lambda'].put_function_concurrency.call_count)
        self.assertEqual('b'*40,self.c.store.json('previous.json')[0]['revision'])

    def test_deterministic_marker_rejection_does_not_strand_verified_release(self):
        from urllib.error import HTTPError
        import contextlib,io
        approval=self.prepare()
        self.gh.side_effect=lambda path,*a: [] if '?task=' in path else (_ for _ in ()).throw(HTTPError('private',422,'private body',{},None))
        output=io.StringIO()
        with contextlib.redirect_stdout(output):self.c.deploy(approval)
        op=self.c.store.journal(self.c.revision)[0]['operations']['deployment_marker']
        self.assertEqual('permanently_rejected',op['result']['outcome']);self.assertEqual(1,op['attempts'])
        self.assertNotIn('deployment_id',op['result']);self.assertIn('::warning::',output.getvalue());self.assertNotIn('private body',output.getvalue())
        self.assertEqual('complete',self.c.state['phase']);self.assertIsNone(self.c.store.json('active.json')[0])

    def test_uncertain_create_reconciles_exact_duplicate_identity_without_second_create(self):
        approval=self.prepare();created=[]
        def gh(path,*args):
            if '?task=' in path:
                return [{'id':19,'sha':self.c.revision,'payload':{'manifest_sha256':approval['manifest_sha256']}}] if created else []
            if path.endswith('/deployments'):
                created.append(True);raise TimeoutError()
            return {}
        self.gh.side_effect=gh;self.c.deploy(approval)
        result=self.c.state['operations']['deployment_marker']['result']
        self.assertEqual(1,len(created));self.assertEqual('confirmed',result['outcome']);self.assertEqual(19,result['deployment_id'])
        self.assertEqual('confirmed',result['status_outcome'])

    def test_transient_marker_read_failure_is_bounded_and_persisted(self):
        from urllib.error import HTTPError
        approval=self.prepare();self.gh.side_effect=HTTPError('private',503,'private body',{},None)
        self.c.deploy(approval)
        op=self.c.state['operations']['deployment_marker']
        self.assertEqual(3,self.gh.call_count);self.assertEqual(3,op['attempts']);self.assertEqual('uncertain',op['result']['outcome'])
        self.assertEqual('complete',self.c.state['phase']);self.assertIsNone(self.c.store.json('active.json')[0])

    def test_prior_uncertain_create_then_rejection_stays_unknown(self):
        from urllib.error import HTTPError
        approval=self.prepare();calls=[]
        def gh(path,*args):
            calls.append(path)
            if len(calls)==1:return []
            if len(calls)==2:raise TimeoutError()
            raise HTTPError('private',403,'rejected',{},None)
        self.gh.side_effect=gh;self.c.deploy(approval)
        result=self.c.state['operations']['deployment_marker']['result']
        self.assertEqual('uncertain',result['outcome']);self.assertEqual('permanently_rejected',result['request_outcome'])
        self.assertNotIn('deployment_id',result)

    def test_actual_verification_failure_never_attempts_marker_or_completes(self):
        approval=self.prepare();self.c.verify_live=Mock(side_effect=ReleaseError('VERIFICATION_FAILED'))
        with self.assertRaisesRegex(ReleaseError,'VERIFICATION_FAILED'):self.c.deploy(approval)
        self.gh.assert_not_called();self.assertNotEqual('complete',self.c.state['phase'])
        self.assertIsNotNone(self.c.store.json('active.json')[0])

    def test_marker_checkpoint_failure_is_blocking_not_a_github_warning(self):
        approval=self.prepare();record=self.c.store.record
        def fail(revision,value,etag=None):
            if 'deployment_marker' in value['operations']:raise RuntimeError('journal unavailable')
            return record(revision,value,etag)
        self.c.store.record=fail
        with self.assertRaisesRegex(RuntimeError,'journal unavailable'):self.c.deploy(approval)
        self.gh.assert_not_called();self.assertEqual('verified',self.c.state['phase'])
        self.assertIsNotNone(self.c.store.json('active.json')[0])

    def test_marker_runner_loss_reconciles_then_finalizes_without_production_replay(self):
        approval=self.prepare();record=self.c.store.record;created=[];fail=[True]
        def gh(path,*args):
            if '?task=' in path:return [{'id':23,'sha':self.c.revision,'payload':{'manifest_sha256':approval['manifest_sha256']}}] if created else []
            if path.endswith('/deployments'):created.append(True);return {'id':23}
            return {}
        def lost(revision,value,etag=None):
            if fail[0] and value['operations'].get('deployment_marker',{}).get('deployment_id'):
                fail[0]=False;raise TimeoutError()
            return record(revision,value,etag)
        self.gh.side_effect=gh;self.c.store.record=lost
        with self.assertRaises(TimeoutError):self.c.deploy(approval)
        self.assertEqual('verified',self.c.store.journal(self.c.revision)[0]['phase'])
        self.assertIsNotNone(self.c.store.json('active.json')[0])
        self.c.state,self.c.etag=self.c.store.journal(self.c.revision)
        pauses=self.c.clients['lambda'].put_function_concurrency.call_count
        self.c.deploy(approval)
        self.assertEqual(1,len(created));self.assertEqual(1,self.c.apply_count)
        self.assertEqual(pauses,self.c.clients['lambda'].put_function_concurrency.call_count)
        self.assertEqual(23,self.c.state['operations']['deployment_marker']['result']['deployment_id'])
        self.assertEqual('complete',self.c.state['phase'])

    def test_uncertain_marker_creates_are_bounded_without_claiming_success(self):
        approval=self.prepare();creates=[]
        def gh(path,*args):
            if '?task=' in path:return []
            creates.append(True);raise TimeoutError()
        self.gh.side_effect=gh;self.c.deploy(approval)
        self.assertEqual(3,len(creates))
        result=self.c.state['operations']['deployment_marker']['result']
        self.assertEqual('uncertain',result['outcome']);self.assertNotIn('deployment_id',result)
        self.assertIsNone(self.c.store.json('active.json')[0])

    def test_confirmed_marker_with_rejected_status_warns_without_losing_id(self):
        from urllib.error import HTTPError
        approval=self.prepare()
        def gh(path,*args):
            if '?task=' in path:return []
            if path.endswith('/deployments'):return {'id':31}
            raise HTTPError('private',403,'rejected',{},None)
        self.gh.side_effect=gh;self.c.deploy(approval)
        result=self.c.state['operations']['deployment_marker']['result']
        self.assertEqual('confirmed',result['outcome']);self.assertEqual(31,result['deployment_id'])
        self.assertEqual('permanently_rejected',result['status_outcome'])
        self.assertEqual('complete',self.c.state['phase'])

    def test_finish_failure_resumes_complete_release_without_deploy(self):
        approval=self.prepare();finish=self.c.store.finish
        self.c.store.finish=Mock(side_effect=TimeoutError())
        with self.assertRaises(TimeoutError):self.c.deploy(approval)
        self.assertEqual('complete',self.c.state['phase']);self.assertIsNotNone(self.c.store.json('active.json')[0])
        self.c.store.finish=finish;self.c.prepare()
        self.assertIsNone(self.c.store.json('active.json')[0]);self.assertEqual(1,self.c.apply_count)

    def test_unchanged_state_but_changed_live_provider_cannot_restore(self):
        approval=self.failed_apply()
        self.c.refreshed_values=Mock(return_value={'changed_provider':True})
        with self.assertRaisesRegex(ReleaseError,'LIVE_CHANGES_REQUIRE'):self.c.restore_release(approval)
        self.assertEqual(0,self.runtime['concurrency']);self.assertIsNotNone(self.c.store.json('active.json')[0])

    def test_restore_runner_loss_resumes_the_recorded_release(self):
        approval=self.prepare();original=json.loads((self.c.root/'original.json').read_text());self.c.pause(original)
        l=self.c.clients['lambda'];write=l.delete_function_concurrency.side_effect
        def lost(**kwargs):write(**kwargs);raise TimeoutError()
        l.delete_function_concurrency.side_effect=lost
        with self.assertRaises(TimeoutError):self.c.restore_release(approval)
        self.assertEqual('restoring',self.c.state['phase']);self.assertIsNotNone(self.c.store.json('active.json')[0])
        l.delete_function_concurrency.side_effect=write;count=l.delete_function_concurrency.call_count
        self.c.restore_release(approval)
        self.assertEqual(count,l.delete_function_concurrency.call_count)
        self.assertEqual('restored',self.c.state['phase']);self.assertIsNone(self.c.store.json('active.json')[0])

    def test_own_schedule_pause_is_allowed_but_target_drift_is_not(self):
        self.prepare();original=json.loads((self.c.root/'original.json').read_text())
        original['schedules']={'batch':{'State':'ENABLED','Target':{'Arn':'cluster','Input':'fixed'},'ScheduleExpression':'cron(fixed)'}}
        self.c.manifest['pause_schedules']=['batch']
        live=copy.deepcopy(original);live['schedules']['batch']['State']='DISABLED'
        self.c.original=Mock(side_effect=lambda:copy.deepcopy(live))
        self.c.state['operations']['pause_batch']={'status':'intent'}
        self.c.verify_operational_state(original)
        live['schedules']['batch']['Target']['Input']='unrelated change'
        with self.assertRaisesRegex(ReleaseError,'OPERATIONAL_STATE_CHANGED'):self.c.verify_operational_state(original)

    def test_hash_bound_compatible_migration_allows_restore_without_schema_rollback(self):
        f=Path('src/main/resources/db/migration/V48__fixture.sql');f.write_text('reviewed additive fixture')
        compatibility=Path('infra/release/migrations.json');compatibility.parent.mkdir(parents=True)
        compatibility.write_bytes(encoded({f.name:{'sha256':digest(f.read_bytes()),'mode':'compatible'}}))
        approval=self.prepare();self.c.pause(json.loads((self.c.root/'original.json').read_text()))
        self.c.state['operations']['migration_task']={'status':'done','result':'synthetic'}
        self.c.state['migration_verified']=True;self.c.flyway=set(self.c.manifest['migrations']);self.c.checkpoint()
        self.c.restore_release(approval)
        self.assertEqual('restored',self.c.state['phase']);self.assertEqual(0,self.c.apply_count)


    def test_second_release_after_compatible_restore_reuses_database_baseline(self):
        c=self.c
        old,etag=c.store.json('last.json')
        prior=copy.deepcopy(old)
        added=next(e for e in old['acl_contract'] if e['grant'].endswith('TO job_agent_telegram_worker'))
        old['acl_contract'].remove(added)
        signature=added['grant'].split('FUNCTION ',1)[1].split(' TO ',1)[0].removeprefix('public.')
        old['database_invariants']['worker_execute'].remove(signature)
        c.store.put('last.json',encoded(old),etag)
        migration=Path('src/main/resources/db/migration/V48__fixture.sql');migration.write_text('reviewed additive fixture')
        declaration=Path('infra/release/migrations.json');declaration.parent.mkdir(parents=True,exist_ok=True)
        declaration.write_bytes(encoded({migration.name:{'sha256':digest(migration.read_bytes()),'mode':'compatible'}}))
        approval=self.prepare()
        c.state['phase']='deploying';c.pause(json.loads((c.root/'original.json').read_text()))
        c.state['operations']['migration_task']={'status':'done','result':'synthetic'}
        c.state['migration_verified']=True;c.flyway.add(migration.name)
        c.state['operations']['grant_'+digest(added['grant'].encode())[:16]]={'status':'done','result':True}
        c.checkpoint();c.restore_release(approval)
        baseline=c.store.json('last.json')[0]
        self.assertEqual(prior['revision'],baseline['revision']);self.assertEqual(prior['artifacts'],baseline['artifacts'])
        self.assertEqual(prior['database_invariants'],baseline['database_invariants']);self.assertIn(added,baseline['acl_contract'])
        self.assertEqual(digest(migration.read_bytes()),baseline['migrations'][migration.name])
        self.assertIsNone(c.store.json('active.json')[0]);self.assertEqual(0,c.apply_count)
        c.root=Path('.release-next').resolve();c.root.mkdir();c.revision='c'*40;c.ci_run=11;c.state=None;c.etag=None
        (c.root/'worker.zip').write_bytes(b'next-worker');(c.root/'session.zip').write_bytes(b'old-session')
        (c.root/'candidate.json').write_bytes(encoded({'revision':c.revision,'ci_run':11,'components':['worker'],'files':{'worker.zip':digest(b'next-worker')},'image_id':None}))
        c.compatibility_report['revision']=c.revision
        approval=self.prepare();self.assertEqual([],c.manifest['pending_migrations'])
        c.migrate=Mock(side_effect=AssertionError('already applied migration must not run again'))
        c.deploy(approval)
        c.migrate.assert_not_called();self.assertEqual('complete',c.state['phase']);self.assertEqual(1,c.apply_count)
        self.assertIsNone(c.store.json('active.json')[0])


    def test_irreversible_snapshot_retention_and_durable_readback(self):
        c=self.c
        c.state={'phase':'deploying','operations':{}};c.manifest={'migration_modes':{'V48':'irreversible'}}
        c.config['cluster']='arn:aws:rds:us-east-1:212857059160:cluster:synthetic'
        class Missing(Exception):pass
        rds=Mock();rds.exceptions.DBClusterSnapshotNotFoundFault=Missing;c.clients['rds']=rds
        name='job-agent-release-'+c.revision
        snapshot={'DBClusterIdentifier':'synthetic','DBClusterSnapshotIdentifier':name,'Status':'available'}
        rds.describe_db_cluster_snapshots.side_effect=[Missing(),{'DBClusterSnapshots':[{'DBClusterSnapshotIdentifier':'job-agent-release-old'}]}, {'DBClusterSnapshots':[snapshot]}]
        c.irreversible_snapshot();c.irreversible_snapshot()
        rds.create_db_cluster_snapshot.assert_called_once_with(DBClusterSnapshotIdentifier=name,DBClusterIdentifier='synthetic')
        self.assertEqual('done',c.state['operations']['pre_migration_snapshot']['status'])
        c.state['operations'].clear();rds.reset_mock()
        rds.describe_db_cluster_snapshots.side_effect=[Missing(),{'DBClusterSnapshots':[{'DBClusterSnapshotIdentifier':'job-agent-release-'+letter} for letter in ('a','b')]}]
        with self.assertRaisesRegex(ReleaseError,'SNAPSHOT_RETENTION_REVIEW_REQUIRED'):c.irreversible_snapshot()
        rds.create_db_cluster_snapshot.assert_not_called()


class SchedulerBoundaryTest(unittest.TestCase):
    def setUp(self):
        self.state={'resources':[]}
        for name,family in [('batch_scheduler','batch-pipeline'),('gmail_scheduler','gmail-cutover')]:
            policy={'Version':'2012-10-17','Statement':[
              {'Effect':'Allow','Action':['ecs:RunTask'],'Resource':f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-{family}:20','Condition':{'ArnEquals':{'ecs:cluster':'cluster'}}},
              {'Effect':'Allow','Action':['iam:PassRole'],'Resource':['execution','task'],'Condition':{'StringEquals':{'iam:PassedToService':'ecs-tasks.amazonaws.com'}}}]}
            if name=='batch_scheduler':policy['Statement'].append({'Effect':'Allow','Action':['sqs:SendMessage'],'Resource':'dlq'})
            self.state['resources'].append({'type':'aws_iam_role_policy','name':name,'mode':'managed','instances':[{'attributes':{'role':name,'policy':json.dumps(policy)}}]})

    def test_universal_iam_target_is_denied_even_with_malicious_inline_allow(self):
        boundaries=scheduler_boundaries(self.state)
        for entry in boundaries.values():
            statements=entry['policy']['Statement'];deny=next(x for x in statements if x['Effect']=='Deny')
            self.assertEqual('*',deny['Resource'])
            self.assertNotIn('iam:PutRolePolicy',deny['NotAction'])
            self.assertNotIn('sts:AssumeRole',deny['NotAction'])
            allowed={a for r in statements if r['Effect']=='Allow' for a in r['Action']}
            self.assertEqual({'ecs:RunTask','iam:PassRole','sqs:SendMessage'} if entry['role']=='batch_scheduler' else {'ecs:RunTask','iam:PassRole'},allowed)
            run=next(x for x in statements if x.get('Action')==['ecs:RunTask'])
            self.assertNotIn('*',run['Resource']);self.assertEqual({'ArnEquals':{'ecs:cluster':'cluster'}},run['Condition'])
            passed=next(x for x in statements if x.get('Action')==['iam:PassRole'])
            self.assertEqual(['execution','task'],passed['Resource']);self.assertEqual('ecs-tasks.amazonaws.com',passed['Condition']['StringEquals']['iam:PassedToService'])

    def test_boundary_does_not_accept_preexisting_arbitrary_authority(self):
        policy=json.loads(self.state['resources'][0]['instances'][0]['attributes']['policy'])
        policy['Statement'].append({'Effect':'Allow','Action':['iam:PutRolePolicy'],'Resource':'*'})
        self.state['resources'][0]['instances'][0]['attributes']['policy']=json.dumps(policy)
        with self.assertRaisesRegex(ReleaseError,'SCHEDULER_BOUNDARY_ACTION'):scheduler_boundaries(self.state)

    def test_release_role_cannot_remove_boundary_or_edit_boundary_policy(self):
        # Run the existing full generated-policy scope contract, then check the
        # additional explicit boundary protection separately on the same shape.
        def resource(kind,name,attrs):return {'type':kind,'name':name,'mode':'managed','instances':[{'attributes':attrs}]}
        role=lambda n:f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-'+n
        state={'resources':[resource('aws_iam_role',n,{'arn':role(n)}) for n in ('execution','task','batch_scheduler','gmail_scheduler')]+[resource('aws_ecs_task_definition','app',{'arn_without_revision':f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a','execution_role_arn':role('execution'),'task_role_arn':role('task')})]}
        config={'bucket':'private','backend':{'bucket':'backend','key':'state'},'mapping':'uuid','schedules':['batch','gmail'],'ecs_cluster':'cluster','cluster':'aurora','api_id':'api','cognito_pool_arn':'pool','migrator_secret':'secret'}
        rules=policies(config,state)['deploy']['Statement']
        deny=next(r for r in rules if 'iam:DeleteRolePermissionsBoundary' in r['Action'])
        self.assertEqual('Deny',deny['Effect']);self.assertEqual({role('batch_scheduler'),role('gmail_scheduler')},set(deny['Resource']))
        self.assertTrue(any(r['Effect']=='Deny' and r['Action']==['iam:*'] and f'arn:aws:iam::{ACCOUNT}:policy/job-agent-release-*' in r['Resource'] for r in rules))
        self.assertFalse(any(r['Effect']=='Allow' and any(a in r['Action'] for a in ('iam:CreatePolicyVersion','iam:SetDefaultPolicyVersion','iam:PutRolePermissionsBoundary','iam:DeleteRolePermissionsBoundary','sts:AssumeRole')) for r in rules))
