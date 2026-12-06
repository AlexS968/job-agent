import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock,patch
import boto3
from botocore.stub import Stubber
from infra.release.core import *
from infra.release.store import Store
from infra.release.controller import Controller


def client(name):return boto3.client(name,region_name=REGION,aws_access_key_id='synthetic',aws_secret_access_key='synthetic')


class OutputsTest(unittest.TestCase):
    def test_actual_approval_outputs_are_written_to_actions_file(self):
        c=Controller.__new__(Controller)
        values=binding({'revision':'a'*40}, b'exact saved plan') | {'deploy':'true','deploy_action':'deploy'}
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'github-output'
            with patch.dict(os.environ,{'GITHUB_OUTPUT':str(path)}):c.outputs(values)
            self.assertEqual(''.join(f'{key}={value}\n' for key,value in values.items()),path.read_text())
            self.assertEqual({'revision','manifest_sha256','plan_sha256','deploy','deploy_action'},set(values))

    def test_output_names_allow_digits_only_after_valid_initial_character(self):
        c=Controller.__new__(Controller)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'github-output'
            with patch.dict(os.environ,{'GITHUB_OUTPUT':str(path)}):
                c.outputs({'output_2':'safe','_output3':'safe'})
                self.assertEqual('output_2=safe\n_output3=safe\n',path.read_text())
                for name in ('','2output','bad-name','bad name','bad=name','bad\nname','bad\rname','badé'):
                    with self.subTest(name=name):
                        before=path.read_bytes()
                        with self.assertRaisesRegex(ReleaseError,'OUTPUT_INVALID'):c.outputs({name:'safe'})
                        self.assertEqual(before,path.read_bytes())

    def test_output_values_reject_lf_and_cr_injection(self):
        c=Controller.__new__(Controller)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'github-output'
            with patch.dict(os.environ,{'GITHUB_OUTPUT':str(path)}):
                for value in ('safe\ninjected=true','safe\rinjected=true','safe\r\ninjected=true'):
                    with self.subTest(value=value):
                        with self.assertRaisesRegex(ReleaseError,'OUTPUT_INVALID'):c.outputs({'deploy':value})
                        self.assertEqual('',path.read_text())


class StoreTest(unittest.TestCase):
    def test_real_sdk_conditional_write_and_conflict(self):
        s3=client('s3');store=Store(s3,'test-bucket')
        with Stubber(s3) as stub:
            stub.add_response('put_object',{'ETag':'"v1"'},{'Bucket':'test-bucket','Key':'release/active.json','Body':encoded({'release':'a'*40}),'ServerSideEncryption':'AES256','IfNoneMatch':'*'})
            self.assertEqual('"v1"',store.put('active.json',encoded({'release':'a'*40}),create=True))
            stub.add_client_error('put_object','PreconditionFailed',http_status_code=412)
            with self.assertRaisesRegex(ReleaseError,'JOURNAL_CONFLICT'):store.put('active.json',b'x',create=True)

    def test_another_unresolved_release_blocks(self):
        s3=client('s3');store=Store(s3,'test-bucket')
        with Stubber(s3) as stub:
            stub.add_response('get_object',{'Body':io.BytesIO(encoded({'release':'b'*40})),'ETag':'"v"'},{'Bucket':'test-bucket','Key':'release/active.json'})
            with self.assertRaisesRegex(ReleaseError,'UNRESOLVED_PRIOR_RELEASE'):store.acquire('a'*40)

    def test_lock_delete_requires_exact_etag(self):
        s3=client('s3');store=Store(s3,'test-bucket')
        with Stubber(s3) as stub:
            stub.add_response('get_object',{'Body':io.BytesIO(encoded({'release':'a'*40})),'ETag':'"v"'},{'Bucket':'test-bucket','Key':'release/active.json'})
            stub.add_response('delete_object',{}, {'Bucket':'test-bucket','Key':'release/active.json','IfMatch':'"v"'})
            store.finish('a'*40)

    def test_lost_lock_delete_response_is_reconciled_only_for_terminal_journal(self):
        for phase in ('complete','restored','deploying'):
            s3=client('s3');store=Store(s3,'test-bucket')
            with Stubber(s3) as stub:
                stub.add_client_error('get_object','NoSuchKey',http_status_code=404,expected_params={'Bucket':'test-bucket','Key':'release/active.json'})
                stub.add_response('get_object',{'Body':io.BytesIO(encoded({'phase':phase})),'ETag':'"v"'},{'Bucket':'test-bucket','Key':'release/runs/'+'a'*40+'/journal.json'})
                if phase=='deploying':
                    with self.assertRaisesRegex(ReleaseError,'LOCK_OWNER_MISMATCH'):store.finish('a'*40)
                else:store.finish('a'*40)
                stub.assert_no_pending_responses()


class ControllerTest(unittest.TestCase):
    def app(self):
        c=Controller.__new__(Controller);c.revision='a'*40;c.state={'phase':'deploying','operations':{}};c.etag='v';c.store=Mock();c.store.record.return_value='next'
        c.clients={};c.config={'mapping':'mapping','schedules':[]};c.manifest={'pause_telegram':True,'pause_schedules':[]}
        return c

    def test_intent_precedes_mutation_and_unknown_is_not_replayed(self):
        c=self.app();events=[]
        c.store.record.side_effect=lambda *a:events.append('checkpoint') or 'etag'
        def mutate():events.append('mutation');raise TimeoutError()
        with self.assertRaises(TimeoutError):c.operation('apply',mutate)
        self.assertEqual(['checkpoint','mutation'],events)
        with self.assertRaisesRegex(ReleaseError,'UNRESOLVED_OPERATION'):c.operation('apply',mutate)
        self.assertEqual(1,events.count('mutation'))
        self.assertEqual({'exit_code':0},c.operation('apply',mutate,lambda op:{'exit_code':0}))
        self.assertEqual(1,events.count('mutation'))

    def test_original_disabled_and_reserved_states_are_restored_exactly(self):
        c=self.app();l=Mock();l.put_function_concurrency.return_value={'ReservedConcurrentExecutions':3};l.update_event_source_mapping.return_value={'State':'Disabled'};c.clients={'lambda':l};l.get_function_concurrency.return_value={};l.get_event_source_mapping.return_value={'State':'Enabled'}
        c.restore({'concurrency':3,'mapping':{'State':'Disabled'}}, {})
        l.put_function_concurrency.assert_called_once_with(FunctionName='job-agent-p5a-telegram-ingress',ReservedConcurrentExecutions=3)
        l.delete_function_concurrency.assert_not_called()
        l.update_event_source_mapping.assert_called_once_with(UUID='mapping',Enabled=False)

    def test_uncertain_restore_reconciles_without_second_write(self):
        c=self.app();c.state['operations']['restore_ingress']={'status':'intent'};l=Mock();l.get_function_concurrency.return_value={};l.get_event_source_mapping.return_value={'State':'Disabled'};c.clients={'lambda':l}
        c.restore({'concurrency':None,'mapping':{'State':'Enabled'}},{})
        l.delete_function_concurrency.assert_not_called()
        l.update_event_source_mapping.assert_called_once_with(UUID='mapping',Enabled=True)

    def test_failure_summary_never_contains_provider_exception_or_payload(self):
        c=self.app();c.config={'mapping':'mapping'};c.state['operations']['apply']={'status':'intent'}
        with tempfile.TemporaryDirectory() as d:
            c.root=Path(d);c.summary=Mock();c.client=Mock(side_effect=RuntimeError('token private payload'))
            c.preserve_failure()
            text=json.dumps(c.summary.call_args.args[0]);self.assertNotIn('token private',text);self.assertIn('UNKNOWN',text);self.assertIn('apply',text)

    def test_schedule_restore_preserves_new_task_reference(self):
        c=self.app();c.manifest={'pause_telegram':False,'pause_schedules':['batch']}
        current={'Name':'batch','State':'ENABLED','ScheduleExpression':'cron(0 19 * * ? *)','FlexibleTimeWindow':{'Mode':'OFF'},'Target':{'Arn':'cluster','RoleArn':'role','EcsParameters':{'TaskDefinitionArn':'new'}}}
        scheduler=Mock();scheduler.get_schedule.return_value=current;c.clients={'scheduler':scheduler}
        c.restore({'schedules':{'batch':{'State':'DISABLED'}}},{})
        request=scheduler.update_schedule.call_args.kwargs
        self.assertEqual('DISABLED',request['State']);self.assertEqual('new',request['Target']['EcsParameters']['TaskDefinitionArn'])

    def test_completed_migration_with_lost_response_reconciles_stopped_task(self):
        c=self.app();ecs=client('ecs');c.clients={'ecs':ecs};c.config={'ecs_cluster':f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch'}
        definition=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate:29'
        task=f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/'+'a'*32
        c.manifest={'migrations':{'V47__a.sql':'x','V48__b.sql':'y'},'pending_migrations':['V48__b.sql'],'image_digest':'sha256:'+'1'*64}
        c.state['operations']={'migration_definition':{'status':'done','result':definition},'migration_task':{'status':'intent'}}
        c.state['migration_deadline_at']=0
        # The database write finished; only the RunTask response/checkpoint was lost.
        c.sql=Mock(side_effect=[[[{'stringValue':'47'},{'stringValue':'V47__a.sql'},{'longValue':1},{'booleanValue':True}],[{'stringValue':'48'},{'stringValue':'V48__b.sql'},{'longValue':2},{'booleanValue':True}]],[[{'stringValue':'V47__a.sql'},{'booleanValue':True}],[{'stringValue':'V48__b.sql'},{'booleanValue':True}]]])
        stopped={'clusterArn':c.config['ecs_cluster'],'taskArn':task,'taskDefinitionArn':definition,'lastStatus':'STOPPED','startedBy':'release-'+c.revision[:24],'containers':[{'name':'job-agent','exitCode':0,'imageDigest':c.manifest['image_digest']}]}
        with Stubber(ecs) as stub:
            stub.add_response('list_tasks',{'taskArns':[]},{'cluster':c.config['ecs_cluster'],'family':'job-agent-p5a-migrate','desiredStatus':'RUNNING','maxResults':100})
            stub.add_response('list_tasks',{'taskArns':[task]},{'cluster':c.config['ecs_cluster'],'family':'job-agent-p5a-migrate','desiredStatus':'STOPPED','maxResults':100})
            for _ in range(2):stub.add_response('describe_tasks',{'tasks':[stopped],'failures':[]},{'cluster':c.config['ecs_cluster'],'tasks':[task]})
            c.migrate();stub.assert_no_pending_responses()
        self.assertEqual(task,c.state['operations']['migration_task']['result'])

    def test_renew_or_abandon_never_discards_production_mutations(self):
        c=self.app();c.verify_github=Mock();c.verify_environment=Mock()
        c.state['phase']='deploying';c.state['operations']={'apply':{'status':'intent'}}
        with self.assertRaisesRegex(ReleaseError,'RENEW_REQUIRES'):c.renew()
        with self.assertRaisesRegex(ReleaseError,'ABANDON_REQUIRES'):c.abandon()
        c.store.finish.assert_not_called()

    def test_error_category_exposes_only_safe_aws_code_and_operation(self):
        from infra.release.controller import error_category
        from botocore.exceptions import ClientError
        error=ClientError({'Error':{'Code':'AccessDenied','Message':'secret token private user'}},'PutRolePolicy')
        self.assertEqual('AccessDenied:PutRolePolicy',error_category(error))
        error=ClientError({'Error':{'Code':'private secret','Message':'secret token'}},'PutRolePolicy')
        self.assertEqual('OTHER_AWS_ERROR:PutRolePolicy',error_category(error))

    def test_completed_retention_tags_all_exact_key_versions(self):
        c=self.app();s3=client('s3');c.clients={'s3':s3};c.store.bucket='test-bucket';c.store.prefix='release/'
        key='release/runs/'+c.revision+'/plan.json'
        with Stubber(s3) as stub:
            stub.add_response('list_object_versions',{'Versions':[{'Key':key,'VersionId':'old'},{'Key':key,'VersionId':'new'},{'Key':key+'.other','VersionId':'unrelated'}]}, {'Bucket':'test-bucket','Prefix':key,'MaxKeys':1000})
            for version in ('old','new'):
                stub.add_response('put_object_tagging',{}, {'Bucket':'test-bucket','Key':key,'VersionId':version,'Tagging':{'TagSet':[{'Key':'release-retention','Value':'completed'}]}})
            c.tag_completed('runs/'+c.revision+'/plan.json');stub.assert_no_pending_responses()
