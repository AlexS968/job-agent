"""Offline cost controls: changing synthetic state, not live AWS/IAM validation."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from infra.release.core import *
from infra.release.controller import Controller
from infra.release.tests.test_release_flow import MemoryStore


class PlanCostTest(unittest.TestCase):
    def resource(self, kind, before, after=None, unknown=None):
        return {'type':kind, 'mode':'managed', 'address':kind+'.fixture[0]',
                'change':{'actions':['update'], 'before':before,
                          'after':copy.deepcopy(before) if after is None else after,
                          'after_unknown':unknown or {}}}

    def cases(self):
        return [
            ('aws_ecs_task_definition', {'cpu':'256'}, {'cpu':'512'}),
            ('aws_ecs_task_definition', {'memory':'512'}, {'memory':'1024'}),
            ('aws_ecs_task_definition', {'ephemeral_storage':[]}, {'ephemeral_storage':[{'size_in_gib':40}]}),
            ('aws_lambda_function', {'memory_size':128}, {'memory_size':256}),
            ('aws_lambda_function', {'timeout':15}, {'timeout':60}),
            ('aws_lambda_function', {'reserved_concurrent_executions':-1}, {'reserved_concurrent_executions':10}),
            ('aws_lambda_function', {'ephemeral_storage':[{'size':512}]}, {'ephemeral_storage':[{'size':1024}]}),
            ('aws_lambda_event_source_mapping', {'batch_size':1}, {'batch_size':10}),
            ('aws_lambda_event_source_mapping', {'scaling_config':[{'maximum_concurrency':2}]}, {'scaling_config':[{'maximum_concurrency':10}]}),
            *[('aws_scheduler_schedule', {'target':[{'ecs_parameters':[{'task_count':1}], 'retry_policy':[{'maximum_event_age_in_seconds':60,'maximum_retry_attempts':0}], 'input':'old'}]},
                {'target':[{'ecs_parameters':[{'task_count':2 if key=='count' else 1}], 'retry_policy':[{'maximum_event_age_in_seconds':120 if key=='age' else 60,'maximum_retry_attempts':1 if key=='retry' else 0}], 'input':'new' if key=='input' else 'old'}]})
              for key in ('count','age','retry','input')],
        ]

    def test_every_requested_cost_attribute_fails_closed_in_real_plan_scope(self):
        for kind,before,after in self.cases():
            with self.subTest(kind=kind, after=after):
                plan={'configuration':{'root_module':{'resources':[]}},
                      'resource_changes':[self.resource(kind,before,after)]}
                with self.assertRaisesRegex(ReleaseError,'COST_CONFIGURATION_REVIEW_REQUIRED'):
                    plan_scope(plan,{'components':['java','infrastructure']})

    def test_unknown_guarded_values_and_ancestors_fail_closed(self):
        for kind,before,unknown in [
            ('aws_ecs_task_definition',{'cpu':'256'},{'cpu':True}),
            ('aws_lambda_function',{'ephemeral_storage':[{'size':512}]},{'ephemeral_storage':[{'size':True}]}),
            ('aws_scheduler_schedule',{'target':[{'input':'x'}]},{'target':True}),
            ('aws_scheduler_schedule',{'target':[{'input':'x'}]},{'target':[{'input':True}]}),
        ]:
            with self.subTest(kind=kind):
                with self.assertRaisesRegex(ReleaseError,'COST_CONFIGURATION_REVIEW_REQUIRED'):
                    guard_cost_attributes(self.resource(kind,before,unknown=unknown))

    def test_unchanged_controls_allow_code_and_computed_target_reference_updates(self):
        for kind,before,_ in self.cases():
            guard_cost_attributes(self.resource(kind,before))
        before={'target':[{'arn':'old','input':'x','ecs_parameters':[{'task_count':1,'task_definition_arn':'old'}]}]}
        after=copy.deepcopy(before);after['target'][0]['ecs_parameters'][0]['task_definition_arn']=None
        guard_cost_attributes(self.resource('aws_scheduler_schedule',before,after,
                                           {'target':[{'ecs_parameters':[{'task_definition_arn':True}]}]}))

    def test_committed_capacity_ceilings_allow_bounded_changes(self):
        task = self.resource('aws_ecs_task_definition', {'cpu':'256', 'memory':'512'}, {'cpu':'1024', 'memory':'2048'})
        task['name'] = 'migrate'
        guard_cost_attributes(task)
        task['change']['after']['cpu'] = '2048'
        with self.assertRaisesRegex(ReleaseError, 'COST_CONFIGURATION_REVIEW_REQUIRED'):
            guard_cost_attributes(task)

    def test_existing_schedule_expression_guards_remain(self):
        for key in ('state','schedule_expression','schedule_expression_timezone','flexible_time_window'):
            r=self.resource('aws_scheduler_schedule',{key:'old'},{key:'new'})
            with self.assertRaisesRegex(ReleaseError,'SCHEDULE_POLICY_CHANGED'):
                plan_scope({'configuration':{'root_module':{'resources':[]}},'resource_changes':[r]}, {'components':[]})


class RetentionTest(unittest.TestCase):
    def fixture(self):
        c=Controller.__new__(Controller);c.root=Path(self.directory.name);c.revision='a'*40
        c.store=MemoryStore();c.s3=Mock();c.client=lambda _:c.s3
        key='release/runs/'+c.revision+'/java-image.tar'
        pages=[{'Versions':[{'Key':key,'VersionId':'old'},{'Key':key+'.sibling','VersionId':'other'}],
                'IsTruncated':True,'NextKeyMarker':key,'NextVersionIdMarker':'old'},
               {'Versions':[{'Key':key,'VersionId':'current'}]}]
        c.s3.list_object_versions.side_effect=pages
        return c,key

    def setUp(self): self.directory=tempfile.TemporaryDirectory()
    def tearDown(self): self.directory.cleanup()

    def assert_tar_versions(self,c,key):
        self.assertEqual({'old','current'}, {v.kwargs['VersionId'] for v in c.s3.put_object_tagging.call_args_list})
        self.assertTrue(all(v.kwargs['Key']==key for v in c.s3.put_object_tagging.call_args_list))

    def test_completed_runner_without_local_tar_tags_every_remote_version(self):
        c,key=self.fixture();c.archive_evidence(completed=True)
        self.assertFalse((c.root/'java-image.tar').exists());self.assert_tar_versions(c,key)

    def test_unresolved_release_never_tags_tar(self):
        c,key=self.fixture();c.archive_evidence(completed=False)
        c.s3.put_object_tagging.assert_not_called();c.s3.list_object_versions.assert_not_called()

    def test_abandoned_release_tags_tar_before_unlock(self):
        c,key=self.fixture();c.verify_github=Mock();c.checkpoint=Mock();c.outputs=Mock();c.summary=Mock()
        c.state={'phase':'prepared','operations':{}};c.store.acquire(c.revision)
        c.abandon();self.assert_tar_versions(c,key)
        self.assertEqual('abandoned',c.state['phase']);self.assertIsNone(c.store.json('active.json')[0])

    def test_restored_release_and_retry_tag_remote_tar(self):
        # Use the real restore path, including approval binding and state checks.
        from infra.release.tests.test_recovery import RecoveryTest
        case=RecoveryTest();case.setUp()
        try:
            c=case.c;approval=case.prepare()
            c.s3=c.clients['s3'];key='release/'+c.remote('java-image.tar')
            c.s3.list_object_versions.side_effect=lambda **k:{'Versions':[{'Key':k['Prefix'],'VersionId':'v1'}]}
            c.restore_release(approval)
            tagged=[v.kwargs for v in c.s3.put_object_tagging.call_args_list]
            self.assertTrue(any(v['Key']==key for v in tagged));self.assertEqual('restored',c.state['phase'])
        finally: case.tearDown()

    def test_missing_tar_is_allowed_but_s3_failure_is_not_swallowed(self):
        c,_=self.fixture();c.s3.list_object_versions.side_effect=None;c.s3.list_object_versions.return_value={}
        c.tag_completed(c.remote('java-image.tar'),optional=True)
        c.s3.list_object_versions.side_effect=RuntimeError('synthetic read failure')
        with self.assertRaises(RuntimeError):c.tag_completed(c.remote('java-image.tar'),optional=True)


class MigrationStopTest(unittest.TestCase):
    def setUp(self):
        self.dir=tempfile.TemporaryDirectory();self.c=Controller.__new__(Controller)
        c=self.c;c.root=Path(self.dir.name);c.revision='a'*40;c.ci_run=10;c.store=MemoryStore();c.etag=None
        self.cluster=f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch'
        self.definition=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate:30'
        self.task=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/1234'
        c.config={'ecs_cluster':self.cluster,'network':{}}
        c.state={'phase':'deploying','operations':{'migration_definition':{'status':'done','result':self.definition},
                                                'migration_task':{'status':'done','result':self.task}},
                 'migration_deadline_at':0}
        c.checkpoint();c.store.acquire(c.revision)
        self.live={'taskArn':self.task,'clusterArn':self.cluster,'taskDefinitionArn':self.definition,
                   'startedBy':'release-'+c.revision[:24],'lastStatus':'RUNNING','desiredStatus':'RUNNING','containers':[]}
        self.ecs=Mock();c.client=lambda _:self.ecs
        self.ecs.describe_tasks.side_effect=lambda **_:{'tasks':[copy.deepcopy(self.live)]}
        def stop(**kwargs):self.live.update(lastStatus='STOPPED',desiredStatus='STOPPED');return {'task':copy.deepcopy(self.live)}
        self.ecs.stop_task.side_effect=stop
        self.rows=[[{'stringValue':'47'},{'stringValue':'V47__fixture.sql'},{'longValue':123},{'booleanValue':True}]]
        c.sql=Mock(return_value=self.rows)
        self.sleep=patch('infra.release.controller.time.sleep');self.sleep.start()
    def tearDown(self):self.sleep.stop();self.dir.cleanup()

    def test_deadline_stops_actual_recorded_task_reads_flyway_and_never_replays(self):
        c=self.c;c.manifest={'migrations':{'V48__new.sql':'hash'},'pending_migrations':['V48__new.sql'],'image_digest':'sha256:'+'1'*64}
        c.sql.side_effect=[[],self.rows]
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_DEADLINE_STOPPED_REQUIRES_REVIEW'):c.migrate()
        self.ecs.stop_task.assert_called_once();self.assertEqual(self.task,self.ecs.stop_task.call_args.kwargs['task'])
        self.assertEqual(self.rows,c.state['operations']['migration_stop']['flyway_history'])
        self.assertEqual('deploying',c.state['phase'])
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_STOP_REQUIRES_OPERATOR_REVIEW'):c.migrate()
        self.ecs.run_task.assert_not_called()

    def test_each_identity_mismatch_refuses_stop(self):
        original=copy.deepcopy(self.live)
        for key in ('clusterArn','taskDefinitionArn','startedBy','taskArn'):
            with self.subTest(key=key):
                self.live=copy.deepcopy(original);self.live[key]='wrong'
                with self.assertRaisesRegex(ReleaseError,'MIGRATION_IDENTITY_MISMATCH'):self.c.stop_recorded_migration()
                self.ecs.stop_task.assert_not_called()

    def test_unconfirmed_stop_retains_intent_and_lock(self):
        self.ecs.stop_task.side_effect=RuntimeError('synthetic lost response')
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_STOP_UNCONFIRMED'):self.c.stop_recorded_migration()
        op=self.c.store.journal(self.c.revision)[0]['operations']['migration_stop']
        self.assertEqual(('intent','unconfirmed'),(op['status'],op['outcome']))
        self.assertIsNotNone(self.c.store.json('active.json')[0]);self.ecs.run_task.assert_not_called()

    def test_runner_loss_before_or_after_stop_is_recoverable_without_launch(self):
        for after in (False,True):
            with self.subTest(after=after):
                self.c.state['operations']['migration_stop']={'status':'intent','task':self.task,'definition':self.definition,'outcome':'requested','attempts':1}
                self.live.update(lastStatus='STOPPED' if after else 'RUNNING',desiredStatus='STOPPED' if after else 'RUNNING')
                self.ecs.stop_task.reset_mock()
                self.c.stop_recorded_migration()
                self.assertEqual(0 if after else 1,self.ecs.stop_task.call_count)
                self.assertEqual('confirmed',self.c.state['operations']['migration_stop']['flyway_read'])
        self.ecs.run_task.assert_not_called()

    def test_lost_stop_response_reconciles_observed_stopped_state(self):
        def lost(**kwargs):self.live.update(lastStatus='STOPPED');raise RuntimeError('lost')
        self.ecs.stop_task.side_effect=lost
        self.c.stop_recorded_migration()
        self.assertEqual('stopped',self.c.state['operations']['migration_stop']['outcome'])

    def test_stopped_task_without_flyway_read_is_not_reported_safe(self):
        self.c.sql.side_effect=RuntimeError('DB unavailable')
        with self.assertRaisesRegex(ReleaseError,'STOPPED_MIGRATION_FLYWAY_UNCONFIRMED'):self.c.stop_recorded_migration()
        self.assertEqual('unconfirmed',self.c.state['operations']['migration_stop']['flyway_read'])

    def test_protected_recovery_requires_matching_approval(self):
        c=self.c;c.verify_github=Mock();c.verify_environment=Mock();c.hydrate=Mock();c.summary=Mock()
        c.manifest={'revision':c.revision,'ci_run':10,'configuration_sha256':digest(encoded(c.config))}
        (c.root/'release.tfplan').write_bytes(b'plan');approval=binding(c.manifest,b'plan');c.state['approval']=approval
        with self.assertRaisesRegex(ReleaseError,'APPROVAL_BINDING_MISMATCH'):c.stop_migration(dict(approval,plan_sha256='wrong'))
        self.ecs.stop_task.assert_not_called()
        c.stop_migration(approval);self.assertEqual('MIGRATION_STOPPED_REVIEW_REQUIRED',c.summary.call_args.args[0]['status'])
        self.ecs.run_task.assert_not_called()

    def test_stop_request_does_not_mutate_under_prepare_role(self):
        c=self.c;c.verify_github=Mock();c.verify_environment=Mock();c.hydrate=Mock();c.outputs=Mock()
        c.state['approval']={'revision':c.revision,'plan_sha256':'p','manifest_sha256':'m'}
        with patch.object(c,'checkpoint') as checkpoint:
            c.stop_migration_request();checkpoint.assert_not_called()
        self.assertEqual('stop-migration',c.outputs.call_args.args[0]['deploy_action']);self.ecs.stop_task.assert_not_called()

    def test_recovery_locates_unknown_run_response_but_never_launches(self):
        self.c.state['operations']['migration_task']={'status':'intent','runner_run':'lost-runner'}
        self.ecs.list_tasks.side_effect=[{'taskArns':[self.task]},{'taskArns':[]}]
        self.c.stop_recorded_migration()
        self.assertEqual(self.task,self.c.state['operations']['migration_task']['result'])
        self.ecs.run_task.assert_not_called();self.ecs.stop_task.assert_called_once()

    def test_deadline_is_not_extended_on_resume(self):
        before=self.c.state['migration_deadline_at']
        self.test_deadline_stops_actual_recorded_task_reads_flyway_and_never_replays()
        self.assertEqual(before,self.c.state['migration_deadline_at'])

    def test_stop_request_has_a_protected_workflow_route(self):
        w=json.loads(Path(__file__).resolve().parents[3].joinpath('.github/workflows/production-release.yml').read_text())
        self.assertIn('stop-migration-request',w['on']['workflow_dispatch']['inputs']['action']['options'])
        self.assertEqual('production',w['jobs']['deploy']['environment'])
        self.assertEqual('${{ needs.prepare.outputs.deploy_action }}',w['jobs']['deploy']['env']['DEPLOY_ACTION'])

    def natural_exit(self, code=0):
        c=self.c
        c.manifest={'revision':c.revision,'ci_run':10,'configuration_sha256':digest(encoded(c.config)),
                    'migrations':{'V47__fixture.sql':'hash'},'pending_migrations':['V47__fixture.sql'],
                    'image_digest':'sha256:'+'1'*64}
        self.live.update(lastStatus='STOPPED',desiredStatus='STOPPED',stopCode='EssentialContainerExited',
                         containers=[{'exitCode':code,'imageDigest':c.manifest['image_digest']}])
        c.sql.side_effect=lambda q: self.rows if q.startswith('SELECT version,') else [[{'stringValue':'V47__fixture.sql'},{'booleanValue':True}]]
        c.verify_github=Mock();c.verify_environment=Mock();c.hydrate=Mock();c.summary=Mock()
        (c.root/'release.tfplan').write_bytes(b'plan');approval=binding(c.manifest,b'plan');c.state['approval']=approval
        return approval

    def test_already_exited_zero_stop_request_then_normal_verification_no_launch(self):
        approval=self.natural_exit()
        self.c.stop_migration(approval)
        self.assertNotIn('migration_stop',self.c.state['operations'])
        result=self.c.summary.call_args.args[0]
        self.assertEqual(('already_exited',0,'not_attempted'),(result['outcome'],result['exit_code'],result['stop']))
        self.assertEqual('deploying',self.c.state['phase']);self.assertIsNotNone(self.c.store.json('active.json')[0])
        self.c.migrate()
        self.ecs.stop_task.assert_not_called();self.ecs.run_task.assert_not_called()

    def test_already_exited_nonzero_still_fails_normal_verification_no_launch(self):
        approval=self.natural_exit(1);self.c.stop_migration(approval)
        self.assertNotIn('migration_stop',self.c.state['operations'])
        self.assertEqual(1,self.c.summary.call_args.args[0]['exit_code'])
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_FAILED'):self.c.migrate()
        self.ecs.stop_task.assert_not_called();self.ecs.run_task.assert_not_called()

    def test_external_stop_even_with_zero_exit_cannot_pass_verification(self):
        approval=self.natural_exit();self.live['stopCode']='UserInitiated'
        self.c.stop_migration(approval)
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_FAILED'):self.c.migrate()
        self.assertNotIn('migration_stop',self.c.state['operations'])
        self.ecs.stop_task.assert_not_called();self.ecs.run_task.assert_not_called()

    def test_already_stopping_reaches_stopped_without_blocking_record(self):
        self.natural_exit();self.live['lastStatus']='RUNNING'
        def stopping(**kwargs):
            value=copy.deepcopy(self.live);self.live['lastStatus']='STOPPED';return {'tasks':[value]}
        self.ecs.describe_tasks.side_effect=stopping
        result=self.c.stop_recorded_migration()
        self.assertEqual('already_exited',result['outcome'])
        self.assertNotIn('migration_stop',self.c.state['operations'])
        self.c.migrate();self.ecs.stop_task.assert_not_called();self.ecs.run_task.assert_not_called()

    def test_already_stopping_unconfirmed_retains_lock_without_false_stop_record(self):
        self.live.update(desiredStatus='STOPPED')
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_STOP_UNCONFIRMED'):self.c.stop_recorded_migration()
        self.assertNotIn('migration_stop',self.c.state['operations'])
        self.assertEqual('stopping_unconfirmed',self.c.state['migration_stop_observation']['outcome'])
        self.assertIsNotNone(self.c.store.json('active.json')[0]);self.ecs.stop_task.assert_not_called()

    def test_task_exits_between_deadline_read_and_stop_is_verified_normally(self):
        self.natural_exit();stopped=copy.deepcopy(self.live)
        running=copy.deepcopy(stopped);running.update(lastStatus='RUNNING',desiredStatus='RUNNING')
        self.ecs.describe_tasks.side_effect=[{'tasks':[running]},{'tasks':[stopped]},{'tasks':[stopped]}]
        self.c.migrate()
        self.assertNotIn('migration_stop',self.c.state['operations'])
        self.ecs.stop_task.assert_not_called();self.ecs.run_task.assert_not_called()

    def test_attempted_stop_lost_response_stays_blocking_after_natural_exit(self):
        def lost(**kwargs):
            self.live.update(lastStatus='STOPPED',containers=[{'exitCode':0}]);raise RuntimeError('lost')
        self.ecs.stop_task.side_effect=lost;self.c.stop_recorded_migration()
        self.assertIn('migration_stop',self.c.state['operations'])
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_STOP_REQUIRES_OPERATOR_REVIEW'):self.c.migrate()
        self.ecs.run_task.assert_not_called()

    def test_stop_intent_durable_before_the_actual_call(self):
        def stop(**kwargs):
            journal=self.c.store.journal(self.c.revision)[0]
            self.assertEqual('intent',journal['operations']['migration_stop']['status'])
            self.live.update(lastStatus='STOPPED');return {'task':copy.deepcopy(self.live)}
        self.ecs.stop_task.side_effect=stop;self.c.stop_recorded_migration()
        with self.assertRaisesRegex(ReleaseError,'MIGRATION_STOP_REQUIRES_OPERATOR_REVIEW'):self.c.migrate()


class AlreadyExitedReleaseFlowTest(unittest.TestCase):
    def run_exited_release(self, exit_code):
        from infra.release.tests.test_recovery import RecoveryTest
        case=RecoveryTest();case.setUp()
        try:
            c=case.c
            cluster=f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch'
            c.config.update(ecs_cluster=cluster,network={})
            migration=Path('src/main/resources/db/migration/V48__fixture.sql')
            migration.write_text('new synthetic migration')
            declaration=Path('infra/release/migrations.json');declaration.parent.mkdir(parents=True,exist_ok=True)
            declaration.write_bytes(encoded({migration.name:{'sha256':digest(migration.read_bytes()),'mode':'compatible'}}))
            approval=case.prepare();c.state['phase']='deploying'
            original=json.loads((c.root/'original.json').read_text())
            c.pause(original);c.ensure_paused_before_apply(original)
            definition=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate:30'
            task=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/1234'
            c.state['operations'].update(migration_definition={'status':'done','result':definition},
                                         migration_task={'status':'intent','runner_run':'lost-runner'})
            c.state['migration_deadline_at']=0;c.checkpoint()
            live={'taskArn':task,'clusterArn':cluster,'taskDefinitionArn':definition,
                  'startedBy':'release-'+c.revision[:24],'lastStatus':'STOPPED','desiredStatus':'STOPPED',
                  'stopCode':'EssentialContainerExited',
                  'containers':[{'exitCode':exit_code,'imageDigest':c.manifest['image_digest']}]}
            ecs=Mock();c.clients['ecs']=ecs
            ecs.list_tasks.side_effect=lambda **k:{'taskArns':[task] if k['desiredStatus']=='STOPPED' else []}
            ecs.describe_tasks.side_effect=lambda **_:{'tasks':[copy.deepcopy(live)]}
            old_sql=c.sql
            def sql(query):
                if query.startswith('SELECT version,'):
                    return [[{'stringValue':n.split('__')[0][1:]},{'stringValue':n},{'longValue':1},{'booleanValue':True}]
                            for n in c.manifest['migrations']]
                if query.startswith('SELECT script,success'):
                    return [[{'stringValue':n},{'booleanValue':True}] for n in c.manifest['migrations']]
                return old_sql(query)
            c.sql=Mock(side_effect=sql)
            c.stop_migration_request();c.stop_migration(approval)
            self.assertNotIn('migration_stop',c.state['operations'])
            self.assertEqual('deploying',c.state['phase']);self.assertEqual(0,case.runtime['concurrency'])
            self.assertEqual('Disabled',case.runtime['mapping']['State'])
            if exit_code == 0:
                c.deploy(approval)
                self.assertEqual('complete',c.state['phase']);self.assertEqual(1,c.apply_count)
                self.assertIsNone(case.runtime['concurrency']);self.assertEqual('Enabled',case.runtime['mapping']['State'])
                self.assertIsNone(c.store.json('active.json')[0])
            else:
                with self.assertRaisesRegex(ReleaseError,'MIGRATION_FAILED'):c.deploy(approval)
                self.assertEqual(0,c.apply_count);self.assertEqual(0,case.runtime['concurrency'])
                self.assertIsNotNone(c.store.json('active.json')[0])
            ecs.stop_task.assert_not_called();ecs.run_task.assert_not_called()
        finally:case.tearDown()

    def test_stop_request_after_successful_exit_allows_real_deploy_resume(self):self.run_exited_release(0)
    def test_stop_request_after_failed_exit_real_resume_fails_without_relaunch(self):self.run_exited_release(1)


class StopIamTest(unittest.TestCase):
    def test_stop_is_deploy_only_task_and_cluster_scoped(self):
        from infra.release.bootstrap import policies
        def resource(kind,name,attrs):return {'type':kind,'name':name,'mode':'managed','instances':[{'attributes':attrs}]}
        role=lambda name:f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-'+name
        state={'resources':[resource('aws_iam_role',name,{'arn':role(name)}) for name in ('execution','task','batch_scheduler','gmail_scheduler')]+[
            resource('aws_ecs_task_definition','migrate',{'arn_without_revision':f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate','execution_role_arn':role('execution'),'task_role_arn':role('task')})]}
        cluster=f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch'
        cfg={'bucket':'private','backend':{'bucket':'backend','key':'state'},'mapping':'uuid','schedules':['batch','gmail'],'ecs_cluster':cluster,'cluster':'aurora','api_id':'api','cognito_pool_arn':'pool','migrator_secret':'secret'}
        result=policies(cfg,state)
        self.assertNotIn('ecs:StopTask',json.dumps(result['prepare']))
        grants=[v for v in result['deploy']['Statement'] if 'ecs:StopTask' in v.get('Action',[])]
        self.assertEqual([{'Effect':'Allow','Action':['ecs:StopTask'],
            'Resource':[f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/*'],
            'Condition':{'ArnEquals':{'ecs:cluster':cluster}}}],grants)

    def test_real_sdk_stop_task_request_contract(self):
        import boto3
        from botocore.stub import Stubber
        ecs=boto3.client('ecs',region_name=REGION,aws_access_key_id='synthetic',aws_secret_access_key='synthetic')
        case=MigrationStopTest();case.setUp()
        try:
            with Stubber(ecs) as stub:
                stub.add_response('stop_task',{'task':dict(case.live,lastStatus='STOPPED')},
                    {'cluster':case.cluster,'task':case.task,'reason':'Job Agent release migration deadline or approved recovery'})
                def stop(**kwargs):
                    result=ecs.stop_task(**kwargs);case.live.update(result['task']);return result
                case.ecs.stop_task.side_effect=stop
                case.c.stop_recorded_migration();stub.assert_no_pending_responses()
        finally:case.tearDown()
