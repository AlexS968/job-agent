"""Inline comparison API errors and byte bounds; no external transport."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from infra.page.test_handler import page,event,FakeDataApi,row,projected_records

FIXTURE=Path(__file__).parent/'tests/fixtures/comparison.json'

class ComparisonHandlerTest(unittest.TestCase):
    def setUp(self):
        env=patch.dict(page.os.environ,{'COGNITO_ISSUER':'https://synthetic-issuer.test','DB_CLUSTER_ARN':'synthetic','DB_READER_SECRET_ARN':'synthetic','ACCOUNT_FOUNDATION_ENABLED':'false'})
        env.start();self.addCleanup(env.stop)

    def test_comparison_sql_failure_is_an_explicit_read_error(self):
        api=FakeDataApi(fail=True)
        result=page.read_page(event(),api)
        self.assertEqual(503,result['statusCode']);self.assertNotIn('items',json.loads(result['body']))
        self.assertEqual(1,len(api.calls))

    def test_twenty_non_ascii_summaries_fit_actual_serialized_response(self):
        fixture=json.loads(FIXTURE.read_text());fixture.pop('items');fixture.pop('nextOffset')
        items=[dict(vacancyId=i,title='😀Пример '+str(i),comparison=fixture,sourceFacts={},descriptionExcerpt='é'*200) for i in range(20)]
        result=page.response(200,dict(items=[page.summary_item(item) for item in items]))
        self.assertLessEqual(len(result['body'].encode()),page.MAX_BODY);self.assertEqual(20,len(json.loads(result['body'])['items']))

    def test_inline_oversized_exact_details_return_bounded_terminal_error(self):
        cells=projected_records([row()],page.skills_browse_sql(page.VACANCY_LOOKUP_SQL))[0]
        cells[50]={'stringValue':json.dumps(dict(state='CURRENT',identity='123',items=[dict(evidence='😀'*30000)]))}
        api=FakeDataApi(records=[cells]);result=page.read_page(event(vacancyId='10'),api)
        self.assertEqual(413,result['statusCode']);self.assertLessEqual(len(result['body'].encode()),page.MAX_BODY)
        self.assertEqual('VACANCY_CARD_TOO_LARGE',json.loads(result['body'])['code']);self.assertEqual(1,len(api.calls))

    def test_card_route_rejects_all_profile_and_unexpected_identity(self):
        for query in [dict(view='skills',action='card',profile='ALL',vacancyId='1',sourceId='2'),dict(view='skills',action='inventory',vacancyId='1')]:
            request=event();request['queryStringParameters']=query
            self.assertEqual(400,page.read_skills(request,FakeDataApi())['statusCode'])
