"""Synthetic end-to-end controller paths; no live AWS, Terraform or Docker."""
import base64
import copy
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
                with zipfile.ZipFile(c.root/'release.tfplan','w') as z:z.writestr('tfstate',json.dumps(state))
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
            return {'State':'Active','LastUpdateStatus':'Successful','CodeSha256':base64.b64encode(bytes.fromhex(c.manifest['artifacts'][key]['sha256'])).decode()}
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
