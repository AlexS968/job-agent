"""Synthetic end-to-end controller paths; no live AWS, Terraform or Docker."""
import base64
import copy
from contextlib import chdir, contextmanager
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import zipfile
from infra.release.core import *
from infra.release.controller import Controller
from infra.release.acl import contracts


class MemoryStore:
    def __init__(self):self.values={};self.serial=0;self.bucket='private';self.prefix='release/'
    def get(self,name):
        item=self.values.get(name);return (item[0],item[1]) if item else (None,None)
    def json(self,name):
        value,etag=self.get(name);return (json.loads(value) if value is not None else None),etag
    def put(self,name,data,etag=None,create=False):
        old,version=self.get(name)
        require(not create or old is None,'JOURNAL_CONFLICT')
        require(etag is None or etag==version,'JOURNAL_CONFLICT')
        self.serial+=1;self.values[name]=(data,str(self.serial));return str(self.serial)
    def acquire(self,release):
        active,_=self.json('active.json')
        require(active is None or active['release']==release,'UNRESOLVED_PRIOR_RELEASE')
        if active is None:self.put('active.json',encoded({'release':release}),create=True)
    def journal(self,release):return self.json('runs/'+release+'/journal.json')
    def record(self,release,value,etag=None):return self.put('runs/'+release+'/journal.json',encoded(value),etag,create=etag is None)
    def finish(self,release):
        require(self.json('active.json')[0]['release']==release,'LOCK_OWNER_MISMATCH');del self.values['active.json']


class FlowTest(unittest.TestCase):
    def fixture(self,d,component="worker"):
        c=Controller.__new__(Controller);c.root=Path(d)/'.release';c.root.mkdir()
        c.revision='a'*40;c.ci_run=10;c.token='synthetic';c.store=MemoryStore();c.state=None;c.etag=None
        c.verify_github=Mock();c.verify_environment=Mock();c.publish=Mock(side_effect=AssertionError('Lambda-only must not publish'))
        from infra.page.contract.probe import CHECKS
        pointer={'version':'f'*64,'hashes':dict.fromkeys(('index.html','app.js','style.css'),'e'*64)}
        c.store.put('frontend/pointer.json',encoded(pointer))
        c.compatibility_report={'revision':c.revision,**pointer,'checks':dict.fromkeys(CHECKS,'pass'),'passed':True}
        c.post_deploy_smoke=Mock()
        database={'boundary':{'started_at':'fixed','vacancy_ceiling':1370},'worker_execute':sorted(e['grant'].split('FUNCTION ',1)[1].split(' TO ',1)[0].removeprefix('public.') for e in contracts() if e['grant'].endswith('TO job_agent_telegram_worker')),'worker_direct':False}
        c.config={'account':ACCOUNT,'region':REGION,'mapping':'mapping','schedules':[],'backend':{},'inputs':{'image_digest':'sha256:'+'1'*64},'database_invariants':database}
        old={'concurrency':None,'mapping':{'State':'Enabled','BatchSize':1,'MaximumBatchingWindowInSeconds':0,'FunctionResponseTypes':['ReportBatchItemFailures'],'ScalingConfig':{'MaximumConcurrency':2},'EventSourceArn':'queue'},'worker_timeout':60,'ingress_timeout':15,'schedules':{}}
        c.original=Mock(return_value=copy.deepcopy(old))
        baseline={'revision':'b'*40,'image_digest':'sha256:'+'1'*64,'artifacts':{},'migrations':{},'database_invariants':database,'acl_contract':contracts()}
        for key in LAMBDAS:
            data=('old-'+key).encode();k='baseline/'+key+'.zip';c.store.put(k,data)
            baseline['artifacts'][key]={'sha256':digest(data),'key':k}
        f=Path('src/main/resources/db/migration/V47__test.sql');f.parent.mkdir(parents=True);f.write_text('fixture')
        baseline['migrations'][f.name]=digest(f.read_bytes());c.store.put('last.json',encoded(baseline))
        (c.root/(component+'.zip')).write_bytes(('new-'+component).encode())
        (c.root/'session.zip').write_bytes(b'old-session')
        (c.root/'candidate.json').write_bytes(encoded({'revision':c.revision,'ci_run':10,'components':[component],'files':{component+'.zip':digest(('new-'+component).encode())},'image_id':None}))
        state={'serial':1,'lineage':'fixture','resources':[{'mode':'managed','type':'aws_lambda_function','name':LAMBDAS[component][0],'instances':[{'index_key':0,'attributes':{'source_code_hash':'old'}}]}]}
        plan={'configuration':{'root_module':{'resources':[]}},'resource_changes':[{'address':'aws_lambda_function.'+LAMBDAS[component][0]+'[0]','type':'aws_lambda_function','mode':'managed','change':{'actions':['update'],'before':{'source_code_hash':'old'},'after':{'source_code_hash':'checked'},'after_unknown':{}}}]}
        plan['resource_changes'][0]['name']=LAMBDAS[component][0]
        old_worker_hash=base64.b64encode(bytes.fromhex(baseline['artifacts'][component]['sha256'])).decode()
        rollback_plan=copy.deepcopy(plan)
        rollback_plan['resource_changes'][0]['change'].update(before={'source_code_hash':'checked'},after={'source_code_hash':old_worker_hash})
        c.apply_count=0;c.lose_completion=False;c.lose_rollback=False;c.rolled_back=False
        c.flyway=set(baseline['migrations']);c.database=database
        c.rollback_plans=[];c.paused_at_rollback_apply=[]
        def tf(args,log):
            if args[0]=='plan':
                output, = (arg.removeprefix('-out=') for arg in args if arg.startswith('-out='))
                with zipfile.ZipFile(output, 'w') as z:
                    z.writestr('tfstate', json.dumps(state))
            elif args[:2]==['show','-json']:
                if 'refresh' in log:
                    resources=[{'address':'aws_lambda_function.'+r['name']+'[0]', 'mode':'managed', 'values':copy.deepcopy(r['instances'][0]['attributes'])} for r in state['resources']]
                    value={'planned_values':{'root_module':{'resources':resources},'runtime':copy.deepcopy(runtime)}}
                elif log=='rollback-plan.json':
                    value=copy.deepcopy(rollback_plan)
                    c.rollback_plans.append((runtime['concurrency'],runtime['mapping']['State']))
                    if runtime['concurrency']==0:
                        value['resource_changes'].append({'address':'aws_lambda_function.telegram_ingress[0]', 'type':'aws_lambda_function', 'mode':'managed','name':'telegram_ingress','change':{'actions':['update'],'before':{'reserved_concurrent_executions':0},'after':{'reserved_concurrent_executions':-1}}})
                    if runtime['mapping']['State']=='Disabled':
                        value['resource_changes'].append({'address':'aws_lambda_event_source_mapping.telegram_worker[0]', 'type':'aws_lambda_event_source_mapping','mode':'managed','name':'telegram_worker','change':{'actions':['update'],'before':{'enabled':False},'after':{'enabled':True}}})
                else:value=plan
                (c.root/log).write_bytes(encoded(value))
            elif args[:2]==['state','pull']:(c.root/log).write_bytes(encoded(state))
            elif args[0]=='apply':
                c.apply_count+=1
                if args[-1].endswith('rollback.tfplan'):
                    c.paused_at_rollback_apply.append((runtime['concurrency'],runtime['mapping']['State']))
                    if c.lose_rollback:raise ReleaseError('UNCERTAIN_ROLLBACK')
                    c.rolled_back=True
                state['serial']+=1;state['resources'][0]['instances'][0]['attributes']['source_code_hash']=old_worker_hash if c.rolled_back else 'checked'
                if c.lose_completion:raise ReleaseError('UNCERTAIN_APPLY')
        c.tf=Mock(side_effect=tf)
        c.initialize_tf=Mock(side_effect=lambda:(c.root/'backend.json').write_text('{}'))
        l=Mock();c.clients={'lambda':l,'s3':Mock()};c.client=lambda name:c.clients[name]
        c.clients['s3'].list_object_versions.side_effect=lambda **k:{'Versions':[{'Key':k['Prefix'],'VersionId':'v1'}]}
        runtime={'concurrency':None,'mapping':copy.deepcopy(old['mapping'])}
        c.original.side_effect=lambda:copy.deepcopy(old)|copy.deepcopy(runtime)
        l.put_function_concurrency.side_effect=lambda **k:runtime.update(concurrency=k['ReservedConcurrentExecutions']) or {'ok':True}
        l.delete_function_concurrency.side_effect=lambda **k:runtime.update(concurrency=None) or {'ok':True}
        l.update_event_source_mapping.side_effect=lambda **k:runtime['mapping'].update(State='Enabled' if k['Enabled'] else 'Disabled') or {'ok':True}
        l.get_event_source_mapping.side_effect=lambda **k:copy.deepcopy(runtime['mapping'])
        l.get_function_concurrency.side_effect=lambda **k:({'ReservedConcurrentExecutions':runtime['concurrency']} if runtime['concurrency'] is not None else {})
        def configuration(**k):
            key=next(key for key,v in LAMBDAS.items() if v[1]==k['FunctionName'] or (key=='page' and k['FunctionName'].endswith('vacancy-feedback')))
            source = c.manifest if hasattr(c, 'manifest') and not c.rolled_back else baseline
            return {'FunctionName':k['FunctionName'], 'RevisionId':'page-revision',
                    'State':'Active','LastUpdateStatus':'Successful','CodeSha256':base64.b64encode(bytes.fromhex(source['artifacts'][key]['sha256'])).decode()}
        l.get_function_configuration.side_effect=configuration
        def sql(statement):
            self.assertTrue(statement.startswith('SELECT '),'Unexpected mutation: '+statement)
            if statement.startswith('SELECT version,script,checksum,success'):
                return [[{'stringValue':name.split('__')[0][1:]},{'stringValue':name},{'longValue':1},{'booleanValue':True}] for name in sorted(c.flyway)]
            if 'json_object_agg(name,allowed)' in statement:
                keys=re.findall(r"\('([a-f0-9]{16})',",statement)
                return [[{'stringValue':json.dumps(dict.fromkeys(keys,True) | {'skills_execution_boundary':True})}]]
            return [[{'stringValue':json.dumps(database)}]]
        c.sql=Mock(side_effect=sql)
        return c,runtime

    def run_flow(self,lose=False,tamper=False):
        with tempfile.TemporaryDirectory() as d:
            old=os.getcwd()
            try:
                os.chdir(d)
                c,runtime=self.fixture(d)
                with patch('infra.release.controller.changes',return_value=['worker']),patch('infra.release.controller.time.sleep'),patch('infra.release.controller.github',return_value={'id':1}):
                    c.prepare();approval=json.loads((c.root/'approval.json').read_text())
                    c.state['frontend_compatibility']=c.compatibility_report;c.checkpoint()
                    if tamper:
                        approval['plan_sha256']='bad'
                        with self.assertRaisesRegex(ReleaseError,'APPROVAL_BINDING'):c.deploy(approval)
                        self.assertEqual(0,c.apply_count);c.clients['lambda'].put_function_concurrency.assert_not_called();return
                    c.lose_completion=lose
                    if lose:
                        with self.assertRaisesRegex(ReleaseError,'UNCERTAIN_APPLY'):c.deploy(approval)
                        self.assertEqual(0,runtime['concurrency']);self.assertEqual('Disabled',runtime['mapping']['State'])
                        c.lose_completion=False
                    c.deploy(approval)
                    self.assertEqual(1,c.apply_count)
                    self.assertEqual(None,runtime['concurrency']);self.assertEqual('Enabled',runtime['mapping']['State'])
                    self.assertEqual('complete',c.state['phase']);self.assertIsNone(c.store.json('active.json')[0])
                    self.assertEqual('sha256:'+'1'*64,c.store.json('last.json')[0]['image_digest'])
                    c.publish.assert_not_called()
            finally:os.chdir(old)

    def test_lambda_only_prepare_approval_apply_restore(self):self.run_flow()
    def test_uncertain_apply_is_reconciled_without_second_apply(self):self.run_flow(lose=True)
    def test_changed_approval_never_pauses_or_applies(self):self.run_flow(tamper=True)

    def test_documentation_only_no_lock_no_plan_no_publish(self):
        with tempfile.TemporaryDirectory() as d:
            old=os.getcwd()
            try:
                os.chdir(d);c,_=self.fixture(d)
                with patch('infra.release.controller.changes',return_value=[]):c.prepare()
                c.tf.assert_not_called();c.publish.assert_not_called();self.assertIsNone(c.store.json('active.json')[0])
            finally:os.chdir(old)

    @contextmanager
    def prepared_flow(self,component="worker",infrastructure=False,recovery_required=False):
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            controller, runtime = self.fixture(directory,component)
            self.runtime = runtime
            if recovery_required:
                baseline, etag = controller.store.json('last.json')
                baseline['recovery_required'] = True
                controller.store.put('last.json', encoded(baseline), etag)
            with patch('infra.release.controller.changes', return_value=[component]+(['infrastructure'] if infrastructure else [])), \
                    patch('infra.release.controller.time.sleep'), \
                    patch('infra.release.controller.github', return_value={'id': 1}):
                controller.prepare()
                yield controller, json.loads((controller.root/'approval.json').read_text())

    def test_refresh_only_preserves_approved_plan(self):
        with patch('zipfile.time.localtime', return_value=(2026, 1, 1, 0, 0, 0)) as clock, \
                self.prepared_flow() as (controller, approval):
            plan = controller.root / 'release.tfplan'
            approved = plan.read_bytes()
            clock.return_value = (2026, 1, 1, 0, 0, 2)
            controller.refreshed_values('apply-before-refresh')
            self.assertEqual(approved, plan.read_bytes())
            self.assertEqual(approval['plan_sha256'], digest(plan.read_bytes()))
            self.assertNotEqual(approved, (controller.root / 'apply-before-refresh.tfplan').read_bytes())

    def test_missing_and_failed_compatibility_stop_before_mutations(self):
        for report in ('', '{"passed": false}'):
            with self.subTest(report=report), self.prepared_flow() as (controller, approval):
                with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':report}), self.assertRaises(ReleaseError):
                    controller.deploy(approval)
                self.assertEqual(0, controller.apply_count)
                controller.clients['lambda'].put_function_concurrency.assert_not_called()
                controller.automatic_recovery()
                self.assertIsNone(controller.store.json('active.json')[0])

    def test_frontend_switch_after_backend_lock_is_rejected(self):
        with self.prepared_flow() as (controller, approval):
            controller.store.put('frontend/pointer.json', encoded({
                'version':'a'*64, 'hashes':dict.fromkeys(('index.html','app.js','style.css'),'b'*64)}))
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}), \
                    self.assertRaisesRegex(ReleaseError, 'FRONTEND_POINTER_CHANGED'):
                controller.deploy(approval)
            self.assertEqual(0, controller.apply_count)
            controller.clients['lambda'].put_function_concurrency.assert_not_called()

    def test_successful_compatibility_preserves_frontend_pointer(self):
        with self.prepared_flow() as (controller, approval):
            before=controller.store.json('frontend/pointer.json')
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                controller.deploy(approval)
            self.assertEqual(before,controller.store.json('frontend/pointer.json'))
            self.assertIsNone(controller.store.json('active.json')[0])
            self.assertTrue(controller.state['frontend_compatibility']['passed'])

    def test_uncertain_apply_automatic_recovery_preserves_original_lock(self):
        with self.prepared_flow() as (controller, approval):
            controller.lose_completion=True
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaises(ReleaseError):
                    controller.deploy(approval)
            with self.assertRaises(ReleaseError):
                controller.automatic_recovery()
            self.assertEqual(controller.revision,controller.store.json('active.json')[0]['release'])
            self.assertEqual(1,controller.apply_count)

    def test_lambda_smoke_failure_restores_prior_packages_and_processing(self):
        with self.prepared_flow() as (controller, approval):
            previous = controller.store.json('last.json')[0]
            controller.post_deploy_smoke.side_effect = [ReleaseError('SMOKE_FAILED'), None]
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError, 'SMOKE_FAILED'):
                    controller.deploy(approval)
            controller.automatic_recovery()
            self.assertEqual(2, controller.apply_count)
            self.assertTrue(controller.rolled_back)
            self.assertEqual([(None,'Enabled')], controller.rollback_plans)
            self.assertEqual([(0,'Disabled')], controller.paused_at_rollback_apply)
            self.assertEqual(previous, controller.store.json('last.json')[0])
            self.assertIsNone(controller.store.json('active.json')[0])
            self.assertEqual((None, 'Enabled'), (self.runtime['concurrency'], self.runtime['mapping']['State']))

    def test_unknown_rollback_retains_lock_and_is_not_reapplied(self):
        with self.prepared_flow() as (controller, approval):
            controller.post_deploy_smoke.side_effect = ReleaseError('SMOKE_FAILED')
            controller.lose_rollback = True
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError, 'SMOKE_FAILED'):
                    controller.deploy(approval)
            with self.assertRaisesRegex(ReleaseError, 'UNCERTAIN_ROLLBACK'):
                controller.automatic_recovery()
            with self.assertRaises(ReleaseError):
                controller.automatic_recovery()
            self.assertEqual(2, controller.apply_count)
            self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])

    def test_ingress_rollback_plan_before_pause_and_resume_after_pause(self):
        with self.prepared_flow('ingress') as (controller, approval):
            controller.post_deploy_smoke.side_effect = [ReleaseError('SMOKE_FAILED'), None]
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError, 'SMOKE_FAILED'):
                    controller.deploy(approval)
            original_pause=controller.pause
            def interrupted(original):
                original_pause(original)
                raise TimeoutError('after pause')
            with patch.object(controller,'pause', side_effect=interrupted), self.assertRaises(TimeoutError):
                controller.automatic_recovery()
            self.assertEqual([(None,'Enabled')], controller.rollback_plans)
            self.assertEqual((0,'Disabled'), (self.runtime['concurrency'], self.runtime['mapping']['State']))
            plan_hash=controller.state['rollback_plan_sha256']
            controller.automatic_recovery()
            self.assertEqual(plan_hash, controller.state['rollback_plan_sha256'])
            self.assertEqual([(None,'Enabled')], controller.rollback_plans)
            self.assertEqual([(0,'Disabled')], controller.paused_at_rollback_apply)
            self.assertEqual(2,controller.apply_count)
            self.assertIsNone(controller.store.json('active.json')[0])

    def test_smoke_failure_on_nonrollbackable_release_can_resume_verification(self):
        with self.prepared_flow(infrastructure=True) as (controller, approval):
            controller.post_deploy_smoke.side_effect=[ReleaseError('SMOKE_FAILED'),None]
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError,'SMOKE_FAILED'): controller.deploy(approval)
            controller.deploy(approval)
            self.assertEqual(1,controller.apply_count)
            self.assertEqual('complete',controller.state['phase'])
            self.assertIsNone(controller.store.json('active.json')[0])

    def test_terminal_deploy_retry_never_acquires_or_changes_a_lock(self):
        with tempfile.TemporaryDirectory() as directory,chdir(directory):
            c,_=self.fixture(directory)
            c.store.acquire=Mock(wraps=c.store.acquire)
            for phase in ('restored','complete','abandoned','failed_installed',None):
                c.state={'phase':phase} if phase else None
                for owner in (None,'d'*40):
                    with self.subTest(phase=phase,owner=owner):
                        if owner:
                            c.store.put('active.json',encoded({'release':owner}),create=True)
                        before=c.store.json('active.json')
                        with self.assertRaisesRegex(ReleaseError,'RELEASE_NOT_PREPARED'):
                            c.deploy({})
                        self.assertEqual(before,c.store.json('active.json'))
                        if owner:
                            c.store.finish(owner)
            c.store.acquire.assert_not_called()
            self.assertEqual(0,c.apply_count)

    def test_abandoned_and_restored_are_red_on_prepare_retry(self):
        with self.prepared_flow() as (controller, approval):
            controller.abandon()
            with self.assertRaisesRegex(ReleaseError,'RELEASE_TERMINATED_WITHOUT_SUCCESS'):
                controller.prepare()

    def test_superseded_workflow_skips_without_lock_or_plan(self):
        with tempfile.TemporaryDirectory() as directory,chdir(directory):
            controller,_=self.fixture(directory)
            controller.verify_github.return_value='d'*40
            with patch.dict(os.environ,{'GITHUB_EVENT_NAME':'workflow_run'}): controller.prepare()
            self.assertIsNone(controller.store.json('active.json')[0]);controller.tf.assert_not_called()

    def test_owner_can_record_failed_installation_without_success_marker(self):
        with self.prepared_flow(infrastructure=True) as (controller, approval):
            controller.post_deploy_smoke.side_effect=ReleaseError('SMOKE_FAILED')
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError,'SMOKE_FAILED'): controller.deploy(approval)
            with self.assertRaisesRegex(ReleaseError,'AUTOMATIC_ROLLBACK_NOT_SAFE'):
                controller.automatic_recovery()
            self.assertEqual(controller.revision,controller.store.json('active.json')[0]['release'])
            controller.deployment_marker=Mock(side_effect=AssertionError('failed release must not publish marker'))
            with patch.dict(os.environ, {'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REF':'refs/heads/main'}):
                controller.accept_failed_request()
                controller.accept_failed_installation(approval)
            baseline=controller.store.json('last.json')[0]
            self.assertEqual(controller.revision,baseline['revision']);self.assertTrue(baseline['recovery_required'])
            self.assertEqual('failed_installed',controller.state['phase'])
            self.assertEqual(1,controller.apply_count)
            self.assertIsNone(controller.store.json('active.json')[0])
            controller.deployment_marker.assert_not_called()
            with self.assertRaisesRegex(ReleaseError,'RELEASE_TERMINATED_WITHOUT_SUCCESS'):controller.prepare()

    def test_failed_installation_rejects_unknown_apply_and_changed_live_state(self):
        with self.prepared_flow(infrastructure=True) as (controller, approval):
            controller.post_deploy_smoke.side_effect=ReleaseError('SMOKE_FAILED')
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError,'SMOKE_FAILED'):controller.deploy(approval)
            operation=controller.state['operations']['apply']
            controller.state['operations']['apply']={'status':'intent'}
            with patch.dict(os.environ, {'GITHUB_EVENT_NAME':'workflow_dispatch','GITHUB_REF':'refs/heads/main'}):
                with self.assertRaisesRegex(ReleaseError,'FAILED_INSTALLATION_UNCONFIRMED'):controller.accept_failed_installation(approval)
                controller.state['operations']['apply']=operation
                controller.refreshed_values=Mock(return_value={'root_module':{'resources':[]}})
                with self.assertRaisesRegex(ReleaseError,'FAILED_INSTALLATION_LIVE_MISMATCH'):controller.accept_failed_installation(approval)
            self.assertEqual(controller.revision,controller.store.json('active.json')[0]['release'])
            self.assertEqual('b'*40,controller.store.json('last.json')[0]['revision'])

    def test_failed_baseline_rollback_releases_lock_for_next_forward_fix(self):
        with self.prepared_flow(recovery_required=True) as (controller, approval):
            baseline = controller.store.json('last.json')[0]
            controller.post_deploy_smoke.side_effect = ReleaseError('PAGE_DATABASE_SMOKE_FAILED')
            controller.deployment_marker = Mock(side_effect=AssertionError('failed rollback must not publish marker'))
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                with self.assertRaisesRegex(ReleaseError, 'PAGE_DATABASE_SMOKE_FAILED'):
                    controller.deploy(approval)
            with self.assertRaisesRegex(ReleaseError, 'PAGE_DATABASE_SMOKE_FAILED'):
                controller.automatic_recovery()
            self.assertEqual('done', controller.state['operations']['rollback_apply']['status'])
            self.assertEqual('restored', controller.state['phase'])
            self.assertEqual('PAGE_DATABASE_SMOKE_FAILED', controller.state['rollback_smoke_failure'])
            self.assertEqual(controller.state, controller.store.journal(controller.revision)[0])
            self.assertEqual(baseline, controller.store.json('last.json')[0])
            self.assertTrue(baseline['recovery_required'])
            self.assertIsNone(controller.store.json('active.json')[0])
            self.assertEqual((None, 'Enabled'), (self.runtime['concurrency'], self.runtime['mapping']['State']))
            self.assertEqual(2, controller.apply_count)
            controller.deployment_marker.assert_not_called()
            with self.assertRaisesRegex(ReleaseError, 'RELEASE_TERMINATED_WITHOUT_SUCCESS'):
                controller.prepare()
            # The next release uses exactly the restored, still-failed baseline.
            controller.root = Path('.release-forward-fix').resolve(); controller.root.mkdir()
            controller.revision = 'c'*40; controller.ci_run = 11
            controller.state = None; controller.etag = None; controller.rolled_back = False
            (controller.root/'worker.zip').write_bytes(b'forward-fix-worker')
            (controller.root/'session.zip').write_bytes(b'old-session')
            (controller.root/'candidate.json').write_bytes(encoded({'revision':controller.revision,'ci_run':11,
                'components':['worker'],'files':{'worker.zip':digest(b'forward-fix-worker')},'image_id':None}))
            controller.compatibility_report['revision'] = controller.revision
            controller.post_deploy_smoke.side_effect = None
            controller.deployment_marker = Mock(return_value={'outcome':'confirmed','status_outcome':'confirmed'})
            controller.prepare()
            self.assertEqual(baseline['revision'], controller.manifest['baseline'])
            self.assertTrue(controller.store.json('last.json')[0]['recovery_required'])
            next_approval = json.loads((controller.root/'approval.json').read_text())
            with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                controller.deploy(next_approval)
            self.assertEqual(3, controller.apply_count)
            self.assertEqual(controller.revision, controller.store.json('last.json')[0]['revision'])
            self.assertNotIn('recovery_required', controller.store.json('last.json')[0])
            self.assertIsNone(controller.store.json('active.json')[0])
            controller.deployment_marker.assert_called_once()

    def test_failed_rollback_smoke_preserves_lock_for_healthy_or_integrity_failure(self):
        cases = ((False,'PAGE_DATABASE_SMOKE_FAILED'), (True,'FRONTEND_POINTER_CHANGED'),
                 (True,'PUBLIC_API_AUTHORIZATION_FAILED'), (True,'SERVED_VERSION_UNVERIFIED'))
        for flagged, reason in cases:
            with self.subTest(flagged=flagged, reason=reason), self.prepared_flow(recovery_required=flagged) as (controller, approval):
                controller.post_deploy_smoke.side_effect = [ReleaseError('PAGE_DATABASE_SMOKE_FAILED'), ReleaseError(reason)]
                with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                    with self.assertRaisesRegex(ReleaseError, 'PAGE_DATABASE_SMOKE_FAILED'):
                        controller.deploy(approval)
                with self.assertRaisesRegex(ReleaseError, reason):
                    controller.automatic_recovery()
                self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])
                self.assertNotIn('rollback_smoke_failure', controller.state)

    def test_failed_baseline_does_not_release_lock_for_unrestored_processing_or_unknown_apply(self):
        for unknown in (False, True):
            with self.subTest(unknown=unknown), self.prepared_flow(recovery_required=True) as (controller, approval):
                controller.post_deploy_smoke.side_effect = ReleaseError('PAGE_DATABASE_SMOKE_FAILED')
                with patch.dict(os.environ, {'FRONTEND_COMPATIBILITY_REPORT':encoded(controller.compatibility_report).decode()}):
                    with self.assertRaisesRegex(ReleaseError, 'PAGE_DATABASE_SMOKE_FAILED'):
                        controller.deploy(approval)
                if unknown:
                    controller.lose_rollback = True
                else:
                    controller.clients['lambda'].delete_function_concurrency.side_effect = lambda **_: {'ok':True}
                with self.assertRaisesRegex(ReleaseError, 'UNCERTAIN_ROLLBACK' if unknown else 'ROLLBACK_PROCESSING_NOT_RESTORED'):
                    controller.automatic_recovery()
                self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])
                self.assertNotIn('rollback_smoke_failure', controller.state)
                self.assertTrue(controller.store.json('last.json')[0]['recovery_required'])
