"""Handler-only checks for the protected advisory contract; synthetic Data API responses."""
import json
import os
import unittest
import uuid
from unittest.mock import patch
from infra.page import test_handler as fixture


class AdvisoryHandlerTest(unittest.TestCase):
    def setUp(self):
        patcher = patch.dict(os.environ, {'COGNITO_ISSUER':'https://synthetic-issuer.test',
            'DB_CLUSTER_ARN':'synthetic-cluster','DB_READER_SECRET_ARN':'synthetic-reader',
            'DB_FEEDBACK_SECRET_ARN':'synthetic-writer','PAGE_FEEDBACK_ENABLED':'true'})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_scoped_read_and_failed_database_read(self):
        request = fixture.event(view='skills', action='llm_card', vacancyId='8', sourceId='99')
        body = {'state':'CURRENT','items':[],'nextOffset':None,'extractionId':'123'}
        body['items'] = [{'importance':'PREFERRED','importanceOrigin':'DEFAULT','alternatives':[
            {'name':'Java','strength':'PREFERRED','strengthOrigin':'DEFAULT','interpretation':None},
            {'name':'Docker','strength':'PREFERRED','strengthOrigin':'EXPLICIT','interpretation':None}]}]
        client = fixture.FakeDataApi([[{'stringValue':json.dumps(body)}]])
        page = fixture.page.read_skills(request,client)
        self.assertEqual(200,page['statusCode'])
        self.assertEqual('llm_card',json.loads(page['body'])['action'])
        self.assertEqual(body['items'],json.loads(page['body'])['items'])
        call = client.calls[0]
        self.assertIn('public.skill_llm_read(',call['sql'])
        self.assertEqual('synthetic-reader',call['secretArn'])
        bound = {parameter['name']:next(iter(parameter['value'].values())) for parameter in call['parameters']}
        self.assertEqual((8,99,'alex-de','synthetic-owner'),(bound['vacancy'],bound['source'],bound['scope'],bound['subject']))
        self.assertEqual(403,fixture.page.read_skills(fixture.event(owner=False,view='skills',action='llm_card'),client)['statusCode'])
        self.assertNotEqual(200,fixture.page.read_skills(request,fixture.FakeDataApi(fail=True))['statusCode'])
        self.assertEqual(1,len(client.calls))

    def test_exact_write_receipt_and_invalid_link(self):
        request = {'action':'skills_llm_dictionary','profile':'alex-de','requestId':str(uuid.uuid4()),
            'expectedRevision':str(uuid.uuid4()),'payload':{'vacancyId':8,'sourceId':99,'extractionId':'123',
            'nameKey':'synthetic skill','decision':'ACCEPT','targetSkillId':None}}
        event = fixture.event();event['body']=json.dumps(request)
        receipt = {'saved':True,'revision':str(uuid.uuid4()),'replayed':False,'request':request}
        client = fixture.FakeDataApi([[{'stringValue':json.dumps(receipt)}]])
        saved = fixture.page.write_page_request(event,client)
        self.assertEqual(201,saved['statusCode'])
        self.assertEqual(request,json.loads(saved['body'])['request'])
        self.assertIn('public.skill_llm_dictionary_write(',client.calls[0]['sql'])
        self.assertEqual('synthetic-writer',client.calls[0]['secretArn'])
        request['payload']['decision']='LINK';event['body']=json.dumps(request)
        self.assertEqual(400,fixture.page.write_page_request(event,client)['statusCode'])
        self.assertEqual(1,len(client.calls))
        request['payload']['targetSkillId']=str(uuid.uuid4());event['body']=json.dumps(request)
        self.assertEqual(503,fixture.page.write_page_request(event,client)['statusCode'])
        with patch.dict(os.environ,{'PAGE_FEEDBACK_ENABLED':'false'}):
            self.assertEqual(403,fixture.page.write_page_request(event,client)['statusCode'])
        self.assertEqual(2,len(client.calls))
