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
    def fixture(self,d):
        c=Controller.__new__(Controller);c.root=Path(d)/'.release';c.root.mkdir()
        c.revision='a'*40;c.ci_run=10;c.token='synthetic';c.store=MemoryStore();c.state=None;c.etag=None
        c.verify_github=Mock();c.verify_environment=Mock();c.publish=Mock(side_effect=AssertionError('Lambda-only must not publish'))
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
        (c.root/'worker.zip').write_bytes(b'new-worker')
        (c.root/'session.zip').write_bytes(b'old-session')
        (c.root/'candidate.json').write_bytes(encoded({'revision':c.revision,'ci_run':10,'components':['worker'],'files':{'worker.zip':digest(b'new-worker')},'image_id':None}))
        state={'serial':1,'lineage':'fixture','resources':[{'mode':'managed','type':'aws_lambda_function','name':'telegram_worker','instances':[{'index_key':0,'attributes':{'source_code_hash':'old'}}]}]}
        plan={'configuration':{'root_module':{'resources':[]}},'resource_changes':[{'address':'aws_lambda_function.telegram_worker[0]','type':'aws_lambda_function','mode':'managed','change':{'actions':['update'],'before':{'source_code_hash':'old'},'after':{'source_code_hash':'checked'},'after_unknown':{}}}]}
        c.apply_count=0;c.lose_completion=False
        def tf(args,log):
            if args[0]=='plan':
                output, = (arg.removeprefix('-out=') for arg in args if arg.startswith('-out='))
                with zipfile.ZipFile(output, 'w') as z:
                    z.writestr('tfstate', json.dumps(state))
            elif args[:2]==['show','-json']:(c.root/log).write_bytes(encoded({'planned_values':{'root_module':{'resources':copy.deepcopy(state['resources'])},'runtime':copy.deepcopy(runtime)}} if 'refresh' in log else plan))
            elif args[:2]==['state','pull']:(c.root/log).write_bytes(encoded(state))
            elif args[0]=='apply':
                c.apply_count+=1;state['serial']+=1;state['resources'][0]['instances'][0]['attributes']['source_code_hash']='checked'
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
            source = c.manifest if hasattr(c, 'manifest') else baseline
            return {'FunctionName':k['FunctionName'], 'RevisionId':'page-revision',
                    'State':'Active','LastUpdateStatus':'Successful','CodeSha256':base64.b64encode(bytes.fromhex(source['artifacts'][key]['sha256'])).decode()}
        l.get_function_configuration.side_effect=configuration
        def sql(statement):
            self.assertTrue(statement.startswith('SELECT '),'Unexpected mutation: '+statement)
            if 'json_object_agg(name,allowed)' in statement:return [[{'stringValue':json.dumps({digest(e['grant'].encode())[:16]:True for e in contracts()})}]]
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

    def test_frontend_admission_policy_only_skips_runtime_and_a5_receipt_publication(self):
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            controller, _ = self.fixture(directory)
            controller.summary, controller.outputs = Mock(), Mock()
            controller.config['publish_frontend_backend_receipt'] = True
            baseline = encoded({'revision': controller.store.json('last.json')[0]['revision'],
                                'apiContract': 'job-agent-page-api-v1'})
            tag = controller.store.put('frontend/backend.json', baseline, create=True)
            selected_path = b'infra/release/frontend_delivery/production-policy.json\0'
            with patch('infra.release.core.subprocess.run', return_value=Mock(returncode=0)) as ancestor, \
                    patch('infra.release.core.subprocess.check_output', return_value=selected_path) as diff, \
                    patch.object(controller, 'publish_frontend_backend_receipt') as publish:
                controller.prepare()
            ancestor.assert_called_once()
            diff.assert_called_once()
            publish.assert_not_called()
            controller.tf.assert_not_called()
            controller.publish.assert_not_called()
            controller.summary.assert_called_once()
            self.assertEqual('NO_RUNTIME_CHANGES', controller.summary.call_args.args[0]['status'])
            self.assertEqual('false', controller.outputs.call_args.args[0]['deploy'])
            self.assertEqual((baseline, tag), controller.store.get('frontend/backend.json'))
            self.assertEqual((None, None), controller.store.get('active.json'))

    def test_refresh_only_preserves_approved_plan(self):
        with patch('zipfile.time.localtime', return_value=(2026, 1, 1, 0, 0, 0)) as clock, \
                self.receipt_flow() as (controller, approval):
            plan = controller.root / 'release.tfplan'
            approved = plan.read_bytes()
            clock.return_value = (2026, 1, 1, 0, 0, 2)
            controller.refreshed_values('apply-before-refresh')
            self.assertEqual(approved, plan.read_bytes())
            self.assertEqual(approval['plan_sha256'], digest(plan.read_bytes()))
            self.assertNotEqual(approved, (controller.root / 'apply-before-refresh.tfplan').read_bytes())

    def test_missing_prospective_evidence_blocks_release_before_planning(self):
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            controller, _ = self.fixture(directory)
            controller.config['require_frontend_compatibility'] = True
            with patch('infra.release.controller.changes', return_value=['worker']), \
                    self.assertRaisesRegex(ReleaseError, 'PROSPECTIVE_EVIDENCE_MISSING'):
                controller.prepare()
            controller.tf.assert_not_called()
            controller.publish.assert_not_called()
            self.assertEqual(0, controller.apply_count)
            controller.clients['lambda'].put_function_concurrency.assert_not_called()

    def test_backend_receipt_is_disabled_by_default(self):
        with self.receipt_flow(enabled=False) as (controller, approval):
            controller.deploy(approval)
            self.assertIsNone(controller.store.get('frontend/backend.json')[0])
            self.assertNotIn('frontend_backend_receipt', controller.state['operations'])

    @contextmanager
    def receipt_flow(self, enabled=True):
        with tempfile.TemporaryDirectory() as directory:
            old = os.getcwd()
            try:
                os.chdir(directory)
                controller, runtime = self.fixture(directory)
                self.runtime = runtime
                if enabled:
                    controller.config['publish_frontend_backend_receipt'] = True
                with patch('infra.release.controller.changes', return_value=['worker']), \
                        patch('infra.release.controller.time.sleep'), \
                        patch('infra.release.controller.github', return_value={'id': 1}):
                    controller.prepare()
                    yield controller, json.loads((controller.root/'approval.json').read_text())
            finally:
                os.chdir(old)

    def test_receipt_write_is_after_restore_and_verification_and_before_finish(self):
        with self.receipt_flow() as (controller, approval):
            events = []
            put = controller.store.put
            finish = controller.store.finish

            def traced_put(name, data, *args, **kwargs):
                if name == 'frontend/backend.json':
                    live.assert_called_once()
                    self.assertIsNone(self.runtime['concurrency'])
                    self.assertEqual('Enabled', self.runtime['mapping']['State'])
                    self.assertEqual({'release': controller.revision}, controller.store.json('active.json')[0])
                    journal = controller.store.journal(controller.revision)[0]
                    self.assertEqual('verified', journal['phase'])
                    self.assertEqual('intent', journal['operations']['frontend_backend_receipt']['status'])
                    events.append('receipt')
                return put(name, data, *args, **kwargs)

            def traced_finish(revision):
                journal = controller.store.journal(revision)[0]
                self.assertEqual('done', journal['operations']['frontend_backend_receipt']['status'])
                events.append('finish')
                return finish(revision)

            with patch.object(controller, 'verify_live', wraps=controller.verify_live) as live, \
                    patch.object(controller.store, 'put', side_effect=traced_put), \
                    patch.object(controller.store, 'finish', side_effect=traced_finish):
                controller.deploy(approval)
                live.assert_called_once()
            self.assertEqual(['receipt', 'finish'], events)
            receipt, _ = controller.store.json('frontend/backend.json')
            self.assertEqual(controller.revision, receipt['revision'])
            self.assertEqual('job-agent-page-api-v1', receipt['apiContract'])
            self.assertEqual('release/runs/'+controller.revision+'/journal.json', receipt['verification']['key'])
            op = controller.store.journal(controller.revision)[0]['operations']['frontend_backend_receipt']
            self.assertEqual(digest(encoded(op['verification'])), receipt['verification']['sha256'])

    def test_verification_failure_never_publishes(self):
        for method in ('verify_live', 'verify_policies'):
            with self.subTest(method=method), self.receipt_flow() as (controller, approval):
                previous = encoded({'revision': 'b'*40, 'apiContract': 'old'})
                tag = controller.store.put('frontend/backend.json', previous, create=True)
                with patch.object(controller, method, side_effect=ReleaseError('VERIFICATION_FAILED')):
                    with self.assertRaisesRegex(ReleaseError, 'VERIFICATION_FAILED'):
                        controller.deploy(approval)
                self.assertEqual((previous, tag), controller.store.get('frontend/backend.json'))
                self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])

    def test_unknown_receipt_write_retains_lock_and_resumes_by_readback(self):
        for committed in (False, True):
            with self.subTest(committed=committed), self.receipt_flow() as (controller, approval):
                previous = encoded({'revision': 'b'*40})
                tag = controller.store.put('frontend/backend.json', previous, create=True)
                put = controller.store.put
                get = controller.store.get
                writes = []
                unclear = False

                def lost(name, data, *args, **kwargs):
                    nonlocal unclear
                    if name != 'frontend/backend.json':
                        return put(name, data, *args, **kwargs)
                    writes.append(name)
                    self.assertEqual(tag, kwargs['etag'])
                    if len(writes) == 1:
                        if committed:
                            put(name, data, *args, **kwargs)
                        unclear = True
                        raise TimeoutError('synthetic response loss')
                    return put(name, data, *args, **kwargs)

                def read(name):
                    if name == 'frontend/backend.json' and unclear:
                        raise ReleaseError('EVIDENCE_READ_FAILED')
                    return get(name)

                with patch.object(controller.store, 'put', side_effect=lost), \
                        patch.object(controller.store, 'get', side_effect=read):
                    with self.assertRaisesRegex(ReleaseError, 'EVIDENCE_READ_FAILED'):
                        controller.deploy(approval)
                    controller.state, controller.etag = controller.store.journal(controller.revision)
                    self.assertEqual('verified', controller.state['phase'])
                    self.assertEqual('intent', controller.state['operations']['frontend_backend_receipt']['status'])
                    self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])
                    unclear = False
                    pointer_before_resume = controller.store.get('frontend/backend.json')
                    controller.deploy(approval)
                self.assertEqual(1 if committed else 2, len(writes))
                if committed:
                    self.assertEqual(pointer_before_resume, controller.store.get('frontend/backend.json'))
                self.assertEqual(1, controller.apply_count)
                self.assertIsNone(controller.store.json('active.json')[0])

    def test_changed_page_configuration_prevents_saved_apply(self):
        with self.receipt_flow() as (controller, approval):
            with patch.object(controller, 'frontend_fence', return_value={'revision': 'different'}):
                with self.assertRaisesRegex(ReleaseError, 'FRONTEND_MODE_CHANGED_REAPPROVAL_REQUIRED'):
                    controller.deploy(approval)
            self.assertEqual(controller.apply_count, 0)

    def test_outstanding_receipt_blocks_frontend_then_invalidates_its_approval(self):
        from infra.release.frontend_delivery.core import Delivery, DeliveryError, WriteRejected
        from infra.release.frontend_delivery.discovery import evidence
        from infra.release.frontend_delivery.store import Objects
        from infra.release.frontend_delivery.tests.support import archive, compatible, seed

        with self.receipt_flow() as (controller, approval):
            backend_store = controller.store

            class FrontendStore(Objects):
                @staticmethod
                def key(name):
                    return name if name == 'active.json' else 'frontend/' + name

                def get(self, name):
                    return backend_store.get(self.key(name))

                def put(self, name, data, tag=None, create=False):
                    try:
                        return backend_store.put(self.key(name), data, etag=tag, create=create)
                    except ReleaseError as error:
                        raise WriteRejected('OBJECT_CAS_CONFLICT') from error

            frontend = FrontendStore()
            # Preparation can read the old receipt while the backend holds the shared lock.
            seed(frontend)
            data, run, jobs, checks, artifact = archive()
            delivery = Delivery(frontend, {'environment': 'rehearsal'}, compatible)
            prepared, _ = delivery.discover(data, evidence(run, jobs, checks, artifact, 77))
            put = backend_store.put

            def fail_receipt(name, *args, **kwargs):
                if name == 'frontend/backend.json':
                    raise TimeoutError()
                return put(name, *args, **kwargs)

            with patch.object(backend_store, 'put', side_effect=fail_receipt):
                with self.assertRaisesRegex(ReleaseError, 'FRONTEND_BACKEND_RECEIPT_UNCONFIRMED'):
                    controller.deploy(approval)
            with self.assertRaises(WriteRejected):
                delivery.promote(prepared['candidate']['id'], prepared['approval'], Mock())
            controller.state, controller.etag = backend_store.journal(controller.revision)
            controller.deploy(approval)
            with self.assertRaisesRegex(DeliveryError, 'PREPARATION_STALE_RECHECK_AND_APPROVE'):
                delivery.promote(prepared['candidate']['id'], prepared['approval'], Mock())
            self.assertEqual(prepared['context']['pointer'], frontend.json('pointer.json')[0])
            self.assertIsNone(backend_store.json('active.json')[0])

    def test_receipt_resume_refuses_a_third_party_receipt_change(self):
        with self.receipt_flow() as (controller, approval):
            key = 'frontend/backend.json'
            controller.store.put(key, encoded({'revision': 'b'*40}), create=True)
            original = controller.store.put

            def unavailable(name, *args, **kwargs):
                if name == key:
                    raise TimeoutError()
                return original(name, *args, **kwargs)

            with patch.object(controller.store, 'put', side_effect=unavailable):
                with self.assertRaisesRegex(ReleaseError, 'FRONTEND_BACKEND_RECEIPT_UNCONFIRMED'):
                    controller.deploy(approval)
            # Inject an unexpected concurrent writer despite the lock.
            other = encoded({'revision': 'c'*40})
            new_tag = original(key, other, etag=controller.store.get(key)[1])
            controller.state, controller.etag = controller.store.journal(controller.revision)
            with self.assertRaisesRegex(ReleaseError, 'FRONTEND_BACKEND_RECEIPT_CHANGED'):
                controller.deploy(approval)
            self.assertEqual((other, new_tag), controller.store.get(key))
            self.assertEqual(controller.revision, controller.store.json('active.json')[0]['release'])
