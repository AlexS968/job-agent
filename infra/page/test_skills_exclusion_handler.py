"""Configuration-aware handler checks; no external transport or owner writes."""
import json
import unittest
from unittest.mock import patch
from infra.page.test_handler import page,event,FakeDataApi,row,projected_records


class SkillsExclusionHandlerTest(unittest.TestCase):
    def setUp(self):
        env=patch.dict(page.os.environ,dict(COGNITO_ISSUER='https://synthetic-issuer.test',DB_CLUSTER_ARN='synthetic',DB_READER_SECRET_ARN='synthetic',ACCOUNT_FOUNDATION_ENABLED='false'))
        env.start();self.addCleanup(env.stop)

    def test_selection_counts_and_comparison_use_one_database_call_for_every_sort(self):
        for sort in ('NEWEST','OLDEST','DEFAULT','SKILL_MATCH'):
            with self.subTest(sort=sort):
                api=FakeDataApi(records=[row()])
                result=page.read_page(event(sort=sort,skills='EXCLUDED'),api)
                self.assertEqual(200,result['statusCode']);self.assertEqual(1,len(api.calls))
                values={p['name']:next(iter(p['value'].values())) for p in api.calls[0]['parameters']}
                self.assertEqual('EXCLUDED',values['skills']);self.assertEqual('false',values['skills_exact'])
                sql=api.calls[0]['sql'];self.assertIn('skills_observed AS MATERIALIZED',sql)
                self.assertIn('FROM skills_observed) totals',sql);self.assertIn('AS comparison',sql)
                body=json.loads(result['body']);self.assertEqual('EXCLUDED',body['skills']);self.assertIn('skillsCounts',body)
                self.assertEqual(page.BROWSE_DEFAULTS['sort'],'NEWEST')

    def test_default_and_exact_lookup_keep_existing_access_and_include_expected_identity(self):
        api=FakeDataApi(records=[row()]);response=page.read_page(event(vacancyId='10',expectedCalculationId='123'),api)
        self.assertEqual(200,response['statusCode']);self.assertEqual(1,len(api.calls))
        values={p['name']:next(iter(p['value'].values())) for p in api.calls[0]['parameters']}
        self.assertEqual('true',values['skills_exact']);self.assertEqual('123',values['expected_calculation'])
        self.assertEqual('NORMAL',values['skills']);self.assertIn('expectedCalculationId',api.calls[0]['sql'])
        self.assertEqual(403,page.read_page(event(owner=False),FakeDataApi())['statusCode'])

    def test_invalid_selection_or_identity_does_not_read_database(self):
        for query in (dict(skills='ALL'),dict(expectedCalculationId='1'),dict(vacancyId='10',expectedCalculationId=''),
                      dict(vacancyId='10',expectedCalculationId='abc')):
            api=FakeDataApi();self.assertEqual(400,page.read_page(event(**query),api)['statusCode']);self.assertEqual([],api.calls)

    def test_read_failures_never_return_successful_empty_or_unfiltered_data(self):
        self.assertEqual(503,page.read_page(event(),FakeDataApi(fail=True))['statusCode'])
        class MissingProjection:
            def execute_statement(self,**kwargs):return dict(records=[row()])
        self.assertEqual(503,page.read_page(event(),MissingProjection())['statusCode'])

    def test_paginated_details_passes_expected_calculation_and_returns_updated_state(self):
        value=dict(state='PENDING',reasonContext='UPDATED',expectedCalculationId='3',skillsExclusion=dict(excluded=False,state='STALE',reason='STALE_EVIDENCE'))
        api=FakeDataApi(records=[[dict(stringValue=json.dumps(value))]])
        request=event(view='skills',action='card',vacancyId='10',sourceId='20',expectedCalculationId='3')
        result=page.read_skills(request,api);self.assertEqual(200,result['statusCode'])
        args=json.loads(next(p['value']['stringValue'] for p in api.calls[0]['parameters'] if p['name']=='args'))
        self.assertEqual('3',args['expectedCalculationId']);self.assertEqual('UPDATED',json.loads(result['body'])['reasonContext'])
