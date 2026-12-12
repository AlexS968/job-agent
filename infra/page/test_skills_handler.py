"""Offline real handler tests. Data API transport is mocked; runtime SQL tests are separate."""
import copy
import json
import os
import uuid
import unittest
from unittest.mock import patch
from botocore.exceptions import ClientError
from infra.page.test_handler import page, event, FakeDataApi

SKILL = '78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
ZERO = '00000000-0000-0000-0000-000000000000'


def assessment():
    return dict(level='GOOD', years=3, version='17', languageLevel=None,
                qualificationConfirmed=None, evidence='Synthetic owner evidence',
                **{'from': []}, dictionaryVersion='dictionary-b-v1')


def request(**changes):
    data=dict(action='skills_inventory', requestId=str(uuid.uuid4()), profile='alex-de',
              expectedRevision=ZERO, skillId=SKILL, payload=assessment())
    data.update(changes)
    result=event()
    result.update(rawPath='/feedback', body=json.dumps(data))
    result['requestContext']['http']={'method':'POST'}
    return result


def result(body):
    return FakeDataApi(records=[[{'stringValue':json.dumps(body)}]])


class SkillsHandlerTest(unittest.TestCase):
    def setUp(self):
        self.env=patch.dict(os.environ, {'COGNITO_ISSUER':'https://synthetic-issuer.test',
            'DB_CLUSTER_ARN':'synthetic-cluster','DB_READER_SECRET_ARN':'synthetic-reader',
            'DB_FEEDBACK_SECRET_ARN':'synthetic-writer','PAGE_FEEDBACK_ENABLED':'true',
            'ACCOUNT_FOUNDATION_ENABLED':'false','LEGACY_FEEDBACK_OWNER_SUB':'synthetic-owner'})
        self.env.start();self.addCleanup(self.env.stop)

    def test_v2_receipt_requires_complete_original_request(self):
        req = request(action='skills_v2_assess',payload={'scale':'v2.0','level':0,'fact':None,'classification':None,
            'source':'self','from':[],'dictionaryVersion':'dictionary-b-v1'})
        data=json.loads(req['body'])
        db=result(dict(saved=True,replayed=False,request=data,revision=str(uuid.uuid4())))
        self.assertEqual(201,page.write_page_request(req,db)['statusCode'])
        self.assertEqual(page.SKILLS_V2_WRITE_SQL,db.calls[0]['sql'])
        wrong=copy.deepcopy(data); wrong['payload']['level']=None
        self.assertEqual(503,page.write_page_request(req,result(dict(saved=True,request=wrong,revision=str(uuid.uuid4()))))['statusCode'])
        with patch.dict(os.environ,{'PAGE_FEEDBACK_ENABLED':'false'}):
            db=result({})
            self.assertEqual(403,page.write_page_request(req,db)['statusCode'])
            self.assertEqual([],db.calls)

    def test_existing_route_dispatch_uses_exact_functions_and_verified_actor_even_with_flag_off(self):
        db=result({'items':[], 'nextOffset':None,'inventoryRevision':ZERO,'dictionaryVersion':'dictionary-b-v1'})
        with patch.object(page.boto3,'client',return_value=db):
            response=page.handler(event(view='skills',action='inventory'),None)
        self.assertEqual(200,response['statusCode'])
        self.assertEqual(page.SKILLS_READ_SQL,db.calls[0]['sql'])
        values={x['name']:page.cell_value(x['value']) for x in db.calls[0]['parameters']}
        self.assertEqual('synthetic-owner',values['subject'])
        self.assertEqual('https://synthetic-issuer.test',values['issuer'])
        self.assertEqual('synthetic-owner',values['legacy_owner'])
        self.assertEqual('synthetic-reader',db.calls[0]['secretArn'])
        self.assertNotIn('agent_accounts',db.calls[0]['sql'])

    def test_invalid_queries_and_owner_context_never_reach_sql(self):
        for query in ({'action':'card'},{'owner':'other'},{'action':'history','skillId':'bad'},
                      {'profile':'unknown'},{'limit':'21'},{'offset':'1001'},{'history':'decisions'}):
            db=result({});query_event=event(view='skills');query_event['queryStringParameters'].update(query)
            response=page.read_skills(query_event,db)
            self.assertEqual(400,response['statusCode']);self.assertEqual([],db.calls)
        db=result({});self.assertEqual(403,page.read_skills(event(owner=False,view='skills'),db)['statusCode'])
        self.assertEqual([],db.calls)

    def test_all_input_fields_are_validated_without_mutation(self):
        original=json.loads(request()['body'])
        mutations=[dict(owner='other'),dict(requestId=ZERO),dict(expectedRevision='bad'),dict(skillId='bad'),dict(profile='unknown'),
                   dict(payload={**assessment(),'years':True}),dict(payload={**assessment(),'years':101}),
                   dict(payload={**assessment(),'level':'EXPERT'}),dict(payload={**assessment(),'languageLevel':'native'}),
                   dict(payload={**assessment(),'qualificationConfirmed':'yes'}),dict(payload={**assessment(),'evidence':'技'*171}),
                   dict(payload={**assessment(),'from':[SKILL,SKILL]}),dict(payload={**assessment(),'version':5}),
                   dict(payload={**assessment(),'dictionaryVersion':'../bad'}),dict(payload={**assessment(),'extra':True})]
        for values in mutations:
            bad=request();bad['body']=json.dumps({**original,**values});db=result({})
            self.assertEqual(400,page.write_page_request(bad,db)['statusCode'],values);self.assertEqual([],db.calls)
        bad=request();bad['body']=bad['body'].replace('"GOOD"','NaN');self.assertEqual(400,page.write_page_request(bad,result({}))['statusCode'])
        bad=request();bad['body']='{"action":"skills_inventory","action":"skills_inventory"}'
        self.assertEqual(400,page.write_page_request(bad,result({}))['statusCode'])

    def test_canonical_set_retry_echo_and_single_sql_write(self):
        old=[str(uuid.uuid4()),str(uuid.uuid4())];payload={**assessment(),'from':sorted(old,reverse=True)}
        event_value=request(payload=payload);data=page.skills_write_input(event_value)
        self.assertEqual(sorted(old),data['payload']['from'])
        for replayed in (False,True):
            saved=dict(saved=True,replayed=replayed,requestId=data['requestId'],skillId=SKILL,
                       payload=data['payload'],revision=str(uuid.uuid4()))
            db=result(saved)
            with patch.object(page.boto3,'client',return_value=db): response=page.handler(event_value,None)
            self.assertEqual(200 if replayed else 201,response['statusCode'])
            self.assertEqual(1,len(db.calls));self.assertEqual(page.SKILLS_WRITE_SQL,db.calls[0]['sql'])
            self.assertEqual('synthetic-writer',db.calls[0]['secretArn'])
        self.assertEqual(503,page.write_skills(event_value,result({**saved,'payload':assessment()}))['statusCode'])

    def test_db_auth_conflict_and_uncertainty_are_distinct_safe_categories(self):
        for category,status in [('SKILLS_ACTOR_DENIED',403),('SKILLS_SCOPE_DENIED',403),('SKILLS_CONFLICT',409),
                                ('SKILLS_EXPLICIT_REMAP_REQUIRED',409),('SKILLS_KIND_INPUT_INVALID',400)]:
            db=FakeDataApi()
            db.execute_statement=lambda **k: (_ for _ in ()).throw(ClientError({'Error':{'Code':'DatabaseErrorException','Message':'ERROR: '+category+' synthetic-private-text'}},'ExecuteStatement'))
            response=page.write_skills(request(),db)
            self.assertEqual(status,response['statusCode']);self.assertNotIn('private-text',response['body'])
        self.assertEqual(503,page.write_skills(request(),FakeDataApi(fail=True))['statusCode'])
        with patch.dict(os.environ,{'PAGE_FEEDBACK_ENABLED':'false'}):
            db=result({});self.assertEqual(403,page.write_skills(request(),db)['statusCode']);self.assertEqual([],db.calls)

    def test_category_evidence_is_not_generic_language_proficiency(self):
        for payload in ({**assessment(),'level':'NOT_ASSESSED','years':None,'version':None,'languageLevel':'C1'},
                        {**assessment(),'level':'NOT_ASSESSED','years':None,'version':None,'qualificationConfirmed':True}):
            self.assertEqual(payload,page.skills_write_input(request(payload=payload))['payload'])
        self.assertEqual(400,page.write_skills(request(payload={**assessment(),'languageLevel':'C1'}),result({}))['statusCode'])

    def test_dense_lists_are_projected_and_history_paginates_without_losing_full_rows(self):
        payload={**assessment(),'evidence':'技'*170,'from':[str(uuid.uuid4()) for _ in range(256)]}
        items=[dict(skillId=str(uuid.uuid4()),name='技'*160,kind='TECHNOLOGY',assessment=payload,demand=2) for _ in range(20)]
        db=result(dict(items=items,nextOffset=None,inventoryRevision=ZERO,dictionaryVersion='dictionary-b-v1'))
        response=page.read_skills(event(view='skills',action='inventory'),db)
        self.assertEqual(200,response['statusCode']);self.assertLessEqual(len(response['body'].encode()),64000)
        self.assertEqual(20,len(json.loads(response['body'])['items']))
        self.assertNotIn('from',json.loads(response['body'])['items'][0]['assessment'])
        rows=[dict(payload=payload,remapFrom=payload['from'],revision=str(uuid.uuid4())) for _ in range(20)]
        response=page.skills_bounded(dict(items=rows,nextOffset=None),0);body=json.loads(response['body'])
        self.assertLessEqual(len(response['body'].encode()),64000);self.assertGreater(body['nextOffset'],0)
        self.assertEqual(payload,body['items'][0]['payload']);self.assertEqual(payload['from'],body['items'][0]['remapFrom'])
