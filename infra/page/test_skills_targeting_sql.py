"""Focused V60 upgrade and current initial-screening visibility regressions."""
import json
import unittest
from infra.page import test_sql_integration as harness
from infra.page import test_skills_exclusion_sql as exclusion_tests


class SkillsTargetingSqlTest(unittest.TestCase):
    migration_ceiling=59
    setUpClass=classmethod(harness.SqlIntegrationTest.setUpClass.__func__)
    tearDownClass=classmethod(harness.SqlIntegrationTest.tearDownClass.__func__)
    sql=classmethod(harness.SqlIntegrationTest.sql.__func__)
    c1_fixture=exclusion_tests.SkillsExclusionSqlTest.c1_fixture
    c1_vacancies=exclusion_tests.SkillsExclusionSqlTest.c1_vacancies
    skills_fixture=exclusion_tests.SkillsExclusionSqlTest.skills_fixture
    match_fixture=exclusion_tests.SkillsExclusionSqlTest.match_fixture
    fixture=exclusion_tests.SkillsExclusionSqlTest.fixture
    assessments=exclusion_tests.SkillsExclusionSqlTest.assessments
    calculation=exclusion_tests.SkillsExclusionSqlTest.calculation
    query=staticmethod(exclusion_tests.SkillsExclusionSqlTest.query)
    exclusion=staticmethod(exclusion_tests.SkillsExclusionSqlTest.exclusion)

    @staticmethod
    def upgrade():
        return next((harness.ROOT/'src/main/resources/db/migration').glob('V60__*.sql')).read_text()

    def test_upgrade_invalidates_old_and_old_writer_results_without_deleting_history(self):
        rows=self.sql(self.fixture()+self.calculation()+"""
CREATE TEMP TABLE saved AS SELECT to_jsonb(c) row FROM skill_match_calculations c;
CREATE TEMP TABLE events AS SELECT to_jsonb(e) row FROM skill_match_events e;
SELECT skills_match_fresh(c) FROM skill_match_calculations c;
"""+self.upgrade()+"SELECT skills_match_fresh(c) FROM skill_match_calculations c;SELECT "+self.exclusion()+";"+"""
SELECT NOT EXISTS(SELECT row FROM saved EXCEPT SELECT to_jsonb(c) FROM skill_match_calculations c);
SELECT NOT EXISTS(SELECT row FROM events EXCEPT SELECT to_jsonb(e) FROM skill_match_events e);
"""+self.calculation()+"""
SELECT count(*) FROM skill_match_calculations;
SELECT bool_and(skills_match_fresh(c)) FROM skill_match_calculations c WHERE dependencies->>'policy'='skill-requirements-v2.2';
"""+'SELECT '+self.exclusion()+";"+"""
"""+self.calculation(source=88002).replace('"extractionVersion": "skill-requirements-v2.2", ', '')+"""
SELECT skills_match_fresh(c) FROM skill_match_calculations c WHERE source_id=88002;
ROLLBACK;
""")
        self.assertEqual(['t','f'],rows[:2])
        stale=json.loads(rows[2]);self.assertEqual('STALE',stale['state']);self.assertFalse(stale['excluded'])
        self.assertEqual(['t','t','2','t'],rows[3:7])
        self.assertTrue(json.loads(rows[7])['excluded']);self.assertEqual('f',rows[8])

    def test_current_not_candidate_before_all_sorts_counts_pages_and_telegram(self):
        for sort in ('NEWEST','OLDEST','DEFAULT','SKILL_MATCH'):
            with self.subTest(sort=sort):
                rows=self.sql(self.fixture()+self.upgrade()+"""
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
 VALUES(88002,88002,'himalayas-java-backend-v1','NOT_CANDIDATE','OTHER_ROLE_TITLE');
CREATE TEMP TABLE assessments AS SELECT to_jsonb(c) row FROM vacancy_candidate_assessments c;
"""+self.query(sort=sort,limit=1)+self.query(sort=sort,limit=1,offset=1)+self.query('EXCLUDED',sort=sort)+"""
SELECT count(*) FROM telegram_selection('alex-de','c1-owner') WHERE vacancy_id=88002;
SELECT NOT EXISTS(SELECT row FROM assessments EXCEPT SELECT to_jsonb(c) FROM vacancy_candidate_assessments c);
ROLLBACK;
""")
                first,empty,excluded=map(json.loads,rows[:3]);self.assertEqual(88001,first['vacancy'])
                self.assertEqual(1,first['total']);self.assertEqual(dict(normal=1,excluded=0),first['counts'])
                self.assertIsNone(empty['vacancy']);self.assertEqual(1,empty['total']);self.assertEqual(0,excluded['total'])
                self.assertEqual(['0','t'],rows[3:])

    def test_review_wrong_policy_and_exact_owner_recovery_are_preserved(self):
        for policy,decision,total in [('java-backend-candidate-v3','NOT_CANDIDATE',2),
                                      ('himalayas-java-backend-v1','REVIEW',2),
                                      ('himalayas-java-backend-v1','NOT_CANDIDATE',1)]:
            with self.subTest(policy=policy,decision=decision):
                rows=self.sql(self.fixture()+self.upgrade()+f"""
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
 VALUES(88002,88002,'{policy}','{decision}','OTHER_ROLE_TITLE');
"""+self.query()+self.query(exact=88002)+"ROLLBACK;")
                self.assertEqual(total,json.loads(rows[0])['total'])
                self.assertEqual(88002,json.loads(rows[-1])['vacancy'])

    def test_interested_history_and_separate_skills_view_survive_initial_rejection(self):
        rows=self.sql(self.fixture()+self.upgrade()+self.calculation()+"""
INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_subject,owner_decision,
 source_item_id,context_version,context_hash,review_context,evaluation_id,profile_version,vacancy_revision)
 SELECT gen_random_uuid(),88002,'alex-de','c1-owner','INTERESTED',
 (card#>>'{reviewContext,source}')::bigint,'review-v1',card->>'contextHash',card->'reviewContext',
 (card#>>'{reviewContext,evaluation}')::bigint,card#>>'{reviewContext,profileVersion}',card#>>'{reviewContext,revision}'
 FROM (SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88002,'ALL') card)c;
CREATE TEMP TABLE saved_feedback AS SELECT to_jsonb(f) row FROM review_feedback f;
CREATE TEMP TABLE saved_events AS SELECT to_jsonb(e) row FROM skill_match_events e;
CREATE TEMP TABLE saved_calculations AS SELECT to_jsonb(c) row FROM skill_match_calculations c;
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
 VALUES(88002,88002,'himalayas-java-backend-v1','NOT_CANDIDATE','OTHER_ROLE_TITLE');
"""+self.query()+self.query('EXCLUDED')+self.query(exact=88002)+self.query(cohort='DECISIONS')+"""
SELECT NOT EXISTS(SELECT row FROM saved_feedback EXCEPT SELECT to_jsonb(f) FROM review_feedback f);
SELECT NOT EXISTS(SELECT row FROM saved_events EXCEPT SELECT to_jsonb(e) FROM skill_match_events e);
SELECT NOT EXISTS(SELECT row FROM saved_calculations EXCEPT SELECT to_jsonb(c) FROM skill_match_calculations c);
SELECT count(*) FROM vacancies WHERE id IN(88001,88002);
ROLLBACK;
""")
        normal,excluded,direct,decisions=map(json.loads,rows[:4])
        self.assertEqual(0,normal['total']);self.assertEqual(dict(normal=0,excluded=1),normal['counts'])
        self.assertEqual(88001,excluded['vacancy']);self.assertEqual(1,excluded['total'])
        self.assertEqual(88002,direct['vacancy']);self.assertEqual(88002,decisions['vacancy'])
        self.assertEqual(['t','t','t','2'],rows[4:])

    def test_migration_rejects_unexpected_freshness_definition(self):
        bad="""DO $bad$DECLARE d text;BEGIN
 d:=pg_get_functiondef('public.skills_match_fresh(public.skill_match_calculations)'::regprocedure);
 EXECUTE replace(d,'SELECT c.dependencies IS NOT NULL','SELECT (c.dependencies IS NOT NULL)');
END $bad$;"""
        with self.assertRaisesRegex(AssertionError,'V60_FRESH_PREDECESSOR'):
            self.sql('BEGIN;'+bad+self.upgrade()+'ROLLBACK;')
