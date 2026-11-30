"""Synthetic AWS/operator regressions; no subprocess, SDK, network or database calls."""
import argparse
import copy
from contextlib import redirect_stdout
from datetime import datetime, timezone
import importlib.util
import io
import json
import os
from pathlib import Path
import tempfile
import unittest

SPEC = importlib.util.spec_from_file_location('stored_runner', Path(__file__).parents[1]/'reassess_stored.py')
r = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(r)
ACCOUNT = '123456789012'
TD = 'arn:aws:ecs:us-east-1:'+ACCOUNT+':task-definition/synthetic-stored:3'
TASK = 'arn:aws:ecs:us-east-1:'+ACCOUNT+':task/synthetic/one'
ROLE = 'arn:aws:iam::'+ACCOUNT+':role/'
SECRET = 'arn:aws:secretsmanager:us-east-1:'+ACCOUNT+':secret:'


def config():
    return argparse.Namespace(expected_account_id=ACCOUNT,region='us-east-1',profile='alex-de',after_id=0,
        limit=3,deadline_seconds=300,max_invocations=2,next=False)


def definition():
    env = {name:'false' for name in ('JOBAGENT_SQS_ENABLED','JOBAGENT_SCHEDULED_ENABLED',
        'JOBAGENT_GMAIL_CUTOVER','JOBAGENT_LINKEDIN_ENRICHMENT_ENABLED','JOBAGENT_DISCOVERY_ENABLED')}
    env.update(DB_USER='job_agent_app',SPRING_PROFILES_ACTIVE='cloud-app',DB_URL='jdbc:postgresql://synthetic/db?sslmode=verify-full',
               SPRING_DATASOURCE_HIKARI_CONNECTIONTIMEOUT='60000',SPRING_DATASOURCE_HIKARI_MAXIMUMPOOLSIZE='2')
    return {'taskDefinitionArn':TD,'status':'ACTIVE','networkMode':'awsvpc','requiresCompatibilities':['FARGATE'],
        'executionRoleArn':ROLE+'execution','taskRoleArn':ROLE+'task',
        'runtimePlatform':{'cpuArchitecture':'X86_64','operatingSystemFamily':'LINUX'},'containerDefinitions':[{
            'name':'job-agent','command':[r.MODE],'image':ACCOUNT+'.dkr.ecr.us-east-1.amazonaws.com/synthetic@sha256:'+'a'*64,
            'environment':[{'name':k,'value':v} for k,v in env.items()],
            'secrets':[{'name':k,'valueFrom':SECRET+k} for k in ('DB_PASSWORD','JOBAGENT_SCHEDULED_DE_PROFILE_JSON','JOBAGENT_SCHEDULED_AT_PROFILE_JSON')],
            'logConfiguration':{'logDriver':'awslogs','options':{'awslogs-region':'us-east-1','awslogs-group':'/ecs/synthetic','awslogs-stream-prefix':'batch'}}}]}


class MemoryProgress:
    def __init__(self): self.value=None
    def save(self,value): self.value=copy.deepcopy(value)
    def load(self): return copy.deepcopy(self.value)


class Clock:
    def __init__(self): self.value=1000
    def now(self): return self.value
    def pause(self,_seconds): self.value+=100


class FakeCli:
    def __init__(self,clock):
        self.clock=clock;self.calls=[];self.current=None;self.launch_uncertain=False
        self.code=0;self.running=False;self.stop_confirms=True;self.messages=None;self.version='v1';self.criteria='a'*64
        self.expected_account=ACCOUNT;self.td=definition()
    def outputs(self):
        return {'stored_reassessment_task_definition_arn':TD,'stored_reassessment_execution_role_arn':ROLE+'execution',
            'stored_reassessment_task_role_arn':ROLE+'task','ecs_cluster_name':'synthetic','task_subnet_ids':['subnet-test'],
            'task_security_group_id':'sg-test'}
    def aws(self,service,operation,*args):
        self.calls.append((service,operation,args))
        if operation=='get-caller-identity': return {'Account':self.expected_account}
        if operation=='describe-task-definition': return {'taskDefinition':copy.deepcopy(self.td)}
        if operation=='list-tasks':
            desired=args[args.index('--desired-status')+1]
            return {'taskArns':[TASK] if self.current and (self.current['lastStatus']=='STOPPED')==(desired=='STOPPED') else []}
        if operation=='describe-tasks': return {'tasks':[copy.deepcopy(self.current)] if self.current else []}
        if operation=='run-task':
            self.current={'taskArn':TASK,'taskDefinitionArn':TD,'startedBy':args[args.index('--started-by')+1],
                'clusterArn':'arn:aws:ecs:us-east-1:'+ACCOUNT+':cluster/synthetic','group':r.GROUP,
                'overrides':json.loads(args[args.index('--overrides')+1]),'lastStatus':'RUNNING' if self.running else 'STOPPED',
                'stoppedAt':datetime.fromtimestamp(self.clock.now(),timezone.utc).isoformat(),
                'containers':[{'name':'job-agent','exitCode':self.code}]}
            if self.launch_uncertain: raise r.ReassessmentError('Synthetic lost launch response')
            return {'tasks':[copy.deepcopy(self.current)]}
        if operation=='stop-task':
            if self.stop_confirms: self.current['lastStatus']='STOPPED'
            self.current['stoppedAt']=datetime.fromtimestamp(self.clock.now(),timezone.utc).isoformat()
            return {}
        if operation=='filter-log-events':
            commands=self.current['overrides']['containerOverrides'][0]['command']
            values=dict(arg.split('=',1) for arg in commands[1:])
            after=int(values['--after-id']);limit=int(values['--limit'])
            line=(f"Stored reassessment: profile={values['--configured-profile']}, version={self.version}, criteria={self.criteria}, "
                f"after_id={after}, limit={limit}, deadline_seconds={values['--deadline-seconds']}, "
                f"examined={limit}, created={limit}, already_current=0, last_vacancy_id={after+limit}, more_available=true")
            return {'events':[{'message':m} for m in ([line] if self.messages is None else self.messages)]}
        raise AssertionError(operation)


class StoredRunnerTest(unittest.TestCase):
    def setUp(self):
        self.args=config();self.clock=Clock();self.cli=FakeCli(self.clock);self.progress=MemoryProgress()
        self.runner=r.Runner(self.cli,self.progress,self.clock.now,self.clock.pause,self.clock.now)
        self.output=redirect_stdout(io.StringIO());self.output.__enter__();self.addCleanup(self.output.__exit__,None,None,None)
    def test_success_repeat_and_explicit_next_are_single_tasks_with_bound_criteria(self):
        self.runner.run(self.args)
        self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='run-task']))
        self.assertEqual(3,self.progress.value['confirmedCursor'])
        self.args.after_id=3
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.args.next=True
        self.runner.run(self.args)
        self.runner.run(self.args)
        self.assertEqual(2,len([c for c in self.cli.calls if c[1]=='run-task']))
        command=self.cli.current['overrides']['containerOverrides'][0]['command']
        self.assertIn('--expected-profile-version=v1',command)
        self.assertIn('--expected-criteria-hash='+'a'*64,command)
        self.args.after_id=6
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
    def test_uncertain_launch_is_counted_and_reconciled_without_replacement(self):
        self.cli.launch_uncertain=True
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(1,len(self.progress.value['attempts']))
        self.assertNotIn('arn',self.progress.value['attempts'][0])
        self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='run-task']))
        self.assertEqual(3,self.progress.value['confirmedCursor'])
    def test_uncertain_launch_with_no_match_cannot_submit_again(self):
        self.cli.launch_uncertain=True
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.cli.current=None
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='run-task']))
        self.assertEqual(0,self.progress.value['confirmedCursor'])
    def test_nonzero_exit_and_absent_summary_do_not_advance_cursor(self):
        for code,messages in ((1,None),(0,[]),(0,['Stored reassessment: malformed'])):
            with self.subTest(code=code,messages=messages):
                self.setUpCase();self.cli.code=code;self.cli.messages=messages
                with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
                self.assertEqual(0,self.progress.value['confirmedCursor'])
                self.assertEqual(1,len(self.progress.value['attempts']))
    def setUpCase(self):
        self.args=config();self.clock=Clock();self.cli=FakeCli(self.clock);self.progress=MemoryProgress()
        self.runner=r.Runner(self.cli,self.progress,self.clock.now,self.clock.pause,self.clock.now)
    def test_timeout_requests_stop_once_but_never_confirms_cursor(self):
        self.cli.running=True
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertTrue(self.progress.value['attempts'][0]['stopped'])
        self.assertIn('stopIntent',self.progress.value['attempts'][0])
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='stop-task']))
        self.assertEqual(0,self.progress.value['confirmedCursor'])
    def test_interrupted_wait_preserves_task_and_resumes_without_new_launch(self):
        self.cli.running=True
        def interrupted(_seconds): raise KeyboardInterrupt()
        self.runner.pause=interrupted
        with self.assertRaises(KeyboardInterrupt): self.runner.run(self.args)
        self.assertEqual(TASK,self.progress.value['attempts'][0]['arn'])
        self.assertEqual(0,self.progress.value['confirmedCursor'])
        self.cli.current['lastStatus']='STOPPED'
        self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='run-task']))
        self.assertEqual(3,self.progress.value['confirmedCursor'])
    def test_unconfirmed_stop_never_claims_termination_or_advances(self):
        self.cli.running=True;self.cli.stop_confirms=False
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertNotIn('stopped',self.progress.value['attempts'][0])
        self.assertEqual(0,self.progress.value['confirmedCursor'])
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='stop-task']))
    def test_changed_artifact_budget_profile_or_account_is_rejected(self):
        self.runner.run(self.args)
        for name,value in (('profile','alex-at'),('deadline_seconds',301),('limit',4),('max_invocations',3)):
            with self.subTest(field=name):
                altered=copy.copy(self.args);setattr(altered,name,value)
                with self.assertRaises(r.ReassessmentError): self.runner.run(altered)
        self.cli.expected_account='999999999999'
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.cli.expected_account=ACCOUNT
        self.cli.td['containerDefinitions'][0]['image']=ACCOUNT+'.dkr.ecr.us-east-1.amazonaws.com/synthetic@sha256:'+'b'*64
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(1,len([c for c in self.cli.calls if c[1]=='run-task']))
    def test_provider_or_mail_secret_and_enabled_collection_fail_before_launch(self):
        for change in ('secret','enabled'):
            self.setUpCase()
            container=self.cli.td['containerDefinitions'][0]
            if change=='secret': container['secrets'].append({'name':'BRIGHTDATA_API_TOKEN','valueFrom':SECRET+'provider'})
            else: next(v for v in container['environment'] if v['name']=='JOBAGENT_SQS_ENABLED')['value']='true'
            with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
            self.assertFalse(any(c[1]=='run-task' for c in self.cli.calls))
    def test_wrong_task_identity_and_profile_hash_mismatch_do_not_advance(self):
        self.cli.launch_uncertain=True
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.cli.current['overrides']['containerOverrides'][0]['command']=['--mode=scheduled-batch']
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(0,self.progress.value['confirmedCursor'])
        self.setUpCase();self.runner.run(self.args)
        self.args.next=True;self.args.after_id=3;self.cli.criteria='b'*64
        with self.assertRaises(r.ReassessmentError): self.runner.run(self.args)
        self.assertEqual(3,self.progress.value['confirmedCursor'])
    def test_summary_rejects_inconsistent_counts_wrong_profile_and_wrong_cursor(self):
        self.runner.run(self.args)
        state=self.progress.value;attempt=state['attempts'][0]
        good='Stored reassessment: profile=alex-de, version=v1, criteria='+('a'*64)+', after_id=0, limit=3, deadline_seconds=300, examined=3, created=3, already_current=0, last_vacancy_id=3, more_available=true'
        for wrong in (good.replace('profile=alex-de','profile=alex-at'),good.replace('created=3','created=4'),
                      good.replace('last_vacancy_id=3','last_vacancy_id=1'),good.replace('after_id=0','after_id=2')):
            with self.assertRaises(r.ReassessmentError): r.parse_summary([wrong],state['plan'],attempt,state['identity'])


class ProgressSafetyTest(unittest.TestCase):
    def test_atomic_private_state_rejects_symlink_broad_permissions_and_unsafe_parent(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'progress.json';progress=r.Progress(path)
            with progress.locked():
                self.assertIsNone(progress.load());progress.save({'safe':'metadata'})
                self.assertEqual({'safe':'metadata'},progress.load())
                self.assertEqual(0o600,path.stat().st_mode & 0o777)
            path.chmod(0o644)
            with self.assertRaises(r.ReassessmentError): progress.load()
            path.unlink();path.symlink_to(Path(directory)/'missing')
            with self.assertRaises(OSError): progress.load()
            with self.assertRaises(r.ReassessmentError): progress.save({})
            path.unlink();Path(directory).chmod(0o755)
            with self.assertRaises(r.ReassessmentError):
                with progress.locked(): pass
