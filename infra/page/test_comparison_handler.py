"""Real handler/projection tests; Data API transport mocked, authorization separately tested in PostgreSQL."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from infra.page.test_handler import page,event,FakeDataApi

FIXTURE=Path(__file__).parent/'tests/fixtures/comparison.json'

class ComparisonHandlerTest(unittest.TestCase):
    def setUp(self):
        env=patch.dict(page.os.environ,{'COGNITO_ISSUER':'https://synthetic-issuer.test','DB_CLUSTER_ARN':'synthetic','DB_READER_SECRET_ARN':'synthetic','ACCOUNT_FOUNDATION_ENABLED':'false'})
        env.start();self.addCleanup(env.stop)
    def test_batch_reads_only_returned_cards_and_compact_projection(self):
        fixture=json.loads(FIXTURE.read_text());fixture.pop('items');fixture.pop('nextOffset')
        api=FakeDataApi(records=[[{'stringValue':json.dumps({'10':fixture})}]])
        items=[dict(vacancyId=10,_comparisonSource=88001,title='Example')]
        with patch.dict(page.os.environ,{'DB_CLUSTER_ARN':'synthetic','DB_READER_SECRET_ARN':'synthetic'}):
            page.attach_comparisons(event(),api,'alex-de',items,False)
        self.assertEqual('CURRENT',items[0]['comparison']['state']);self.assertNotIn('items',items[0]['comparison']);self.assertNotIn('_comparisonSource',items[0])
    def test_failed_comparison_does_not_hide_vacancy_or_claim_zero_gaps(self):
        items=[dict(vacancyId=10,_comparisonSource=88001,title='Retained')]
        class Failed:
            def execute_statement(self,**kwargs):raise RuntimeError('synthetic')
        with patch.dict(page.os.environ,{'DB_CLUSTER_ARN':'synthetic','DB_READER_SECRET_ARN':'synthetic'}):
            page.attach_comparisons(event(),Failed(),'alex-de',items,False)
        self.assertEqual('Retained',items[0]['title']);self.assertEqual('UNAVAILABLE',items[0]['comparison']['state']);self.assertNotIn('summary',items[0]['comparison'])
    def test_twenty_non_ascii_summaries_fit_actual_serialized_response(self):
        fixture=json.loads(FIXTURE.read_text());fixture.pop('items');fixture.pop('nextOffset')
        items=[dict(vacancyId=i,title='😀Пример '+str(i),comparison=fixture,sourceFacts={},descriptionExcerpt='é'*200) for i in range(20)]
        result=page.response(200,dict(items=[page.summary_item(item) for item in items]))
        self.assertLessEqual(len(result['body'].encode()),page.MAX_BODY);self.assertEqual(20,len(json.loads(result['body'])['items']))
    def test_card_route_rejects_all_profile_and_unexpected_identity(self):
        for query in [dict(view='skills',action='card',profile='ALL',vacancyId='1',sourceId='2'),dict(view='skills',action='inventory',vacancyId='1')]:
            request=event();request['queryStringParameters']=query
            self.assertEqual(400,page.read_skills(request,FakeDataApi())['statusCode'])

    def test_non_ascii_detail_keeps_status_and_actual_next_offset_within_card_budget(self):
        fixture=json.loads(FIXTURE.read_text());fixture['items']=[dict(index=i,sourceExcerpt='😀Пример'*60) for i in range(20)]
        api=FakeDataApi(records=[[{'stringValue':json.dumps({'10':fixture})}]])
        items=[dict(vacancyId=10,_comparisonSource=88001)]
        page.attach_comparisons(event(),api,'alex-de',items,True)
        data=items[0]['comparison'];self.assertEqual('CURRENT',data['state']);self.assertTrue(data['items'])
        self.assertEqual(len(data['items']),data['nextOffset']);self.assertTrue(data['pageTruncated'])
        self.assertLessEqual(len(json.dumps(data,separators=(',',':')).encode()),22500)
