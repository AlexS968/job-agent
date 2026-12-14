"""Isolated PostgreSQL tests of the production read paths; no external provider calls."""
import json
import re
import unittest
from infra.page import test_sql_integration as harness

page=harness.page
ISSUER='https://cognito-idp.us-east-1.amazonaws.com/synthetic'
CPP='dddddddd-dddd-4ddd-8ddd-000000000059'
JAVA='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
ACTOR=f"'{ISSUER}','c1-owner'"


class SkillsExclusionSqlTest(unittest.TestCase):
    migration_ceiling=58

    @classmethod
    def setUpClass(cls):
        harness.SqlIntegrationTest.setUpClass.__func__(cls)
        try:
            instance=cls()
            migration=next((harness.ROOT/'src/main/resources/db/migration').glob('V59__*.sql')).read_text()
            corruptions=[
                ("DO $bad$DECLARE d text;BEGIN d:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure);EXECUTE replace(d,' IF p_action NOT IN(',' IF p_action /* changed predecessor */ NOT IN(');END $bad$;",'V59_READ_PREDECESSOR'),
                ("ALTER TABLE public.telegram_browse_navigation DROP CONSTRAINT telegram_list_shape;",'V59_MISSING_CONSTRAINT'),
                ("DO $bad$DECLARE d text;BEGIN d:=pg_get_functiondef('public.telegram_review_screen(uuid,jsonb,text)'::regprocedure);EXECUTE replace(d,E'\\nBEGIN\\n',E'\\nBEGIN\\n -- p_card:=p_card-''comparison'';\\n');END $bad$;",'V59_PREDECESSOR_MISMATCH')]
            cls.guard_failures=[]
            for corruption,expected in corruptions:
                try:cls.sql('BEGIN;'+corruption+migration+'ROLLBACK;')
                except AssertionError as error:
                    if expected not in str(error):raise
                    cls.guard_failures.append(expected)
                else:raise AssertionError('V59 accepted an unexpected predecessor')
            cls.upgrade_evidence=cls.sql(instance.fixture()+instance.calculation()+"""
CREATE TEMP TABLE saved_calculations AS SELECT to_jsonb(c) row FROM skill_match_calculations c;
CREATE TEMP TABLE saved_events AS SELECT to_jsonb(e) row FROM skill_match_events e;
CREATE TEMP TABLE saved_population AS SELECT * FROM skills_match_population('alex-de','c1-owner');
"""+migration+"""
SELECT NOT EXISTS(SELECT row FROM saved_calculations EXCEPT SELECT to_jsonb(c) FROM skill_match_calculations c);
SELECT NOT EXISTS(SELECT row FROM saved_events EXCEPT SELECT to_jsonb(e) FROM skill_match_events e);
SELECT NOT EXISTS(SELECT * FROM saved_population EXCEPT SELECT * FROM skills_match_population('alex-de','c1-owner')) AND NOT EXISTS(SELECT * FROM skills_match_population('alex-de','c1-owner') EXCEPT SELECT * FROM saved_population);
ROLLBACK;
""")
            cls.sql(migration)
        except Exception:
            cls.tearDownClass()
            raise

    def test_migration_rejects_changed_definition_and_missing_constraint(self):
        self.assertEqual(['V59_READ_PREDECESSOR','V59_MISSING_CONSTRAINT','V59_PREDECESSOR_MISMATCH'],self.guard_failures)

    def test_additive_upgrade_preserves_calculation_and_assessment_history(self):
        self.assertEqual(['t','t','t'],self.upgrade_evidence)
    tearDownClass=classmethod(harness.SqlIntegrationTest.tearDownClass.__func__)
    sql=classmethod(harness.SqlIntegrationTest.sql.__func__)
    c1_fixture=harness.SqlIntegrationTest.c1_fixture
    c1_vacancies=harness.SqlIntegrationTest.c1_vacancies
    skills_fixture=harness.SqlIntegrationTest.skills_fixture
    match_fixture=harness.SqlIntegrationTest.match_fixture
    c1_sent_menu=harness.SqlIntegrationTest.c1_sent_menu
    c2_fixture=harness.SqlIntegrationTest.c2_fixture
    back_third_card_fixture=harness.SqlIntegrationTest.back_third_card_fixture

    # Existing access, decision, retry and navigation regressions.
    test_telegram_back_next_revisits_rejected_members_in_order=harness.SqlIntegrationTest.test_telegram_back_next_revisits_rejected_members_in_order
    test_telegram_back_unavailable_authorization_and_reopen=harness.SqlIntegrationTest.test_telegram_back_unavailable_authorization_and_reopen
    test_telegram_counters_membership_and_changes=harness.SqlIntegrationTest.test_telegram_counters_membership_and_changes
    test_telegram_counters_decisions_retry_and_isolation=harness.SqlIntegrationTest.test_telegram_counters_decisions_retry_and_isolation
    test_telegram_counters_refresh_ineligible_retains_cursor=harness.SqlIntegrationTest.test_telegram_counters_refresh_ineligible_retains_cursor
    test_telegram_selection_matrix_and_geography=harness.SqlIntegrationTest.test_telegram_selection_matrix_and_geography
    test_telegram_c2_exact_retry_and_uncertain_delivery=harness.SqlIntegrationTest.test_telegram_c2_exact_retry_and_uncertain_delivery
    test_telegram_c2_history_filters_revision_and_isolation=harness.SqlIntegrationTest.test_telegram_c2_history_filters_revision_and_isolation

    def fixture(self,cpp=0):
        return self.match_fixture()+self.assessments(cpp)

    def assessments(self,cpp=0):
        cpp="NULL" if cpp is None else str(cpp)
        return f"""
INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version)
 VALUES('{CPP}','C++','TECHNOLOGY','["C++"]',true,'dictionary-b-v1');
DO $$DECLARE skill uuid;level integer;BEGIN
 FOR skill,level IN SELECT '{CPP}'::uuid,{cpp} UNION ALL SELECT '{JAVA}'::uuid,3 LOOP
  PERFORM public.skills_match_write({ACTOR},jsonb_build_object('action','skills_v2_assess','profile','alex-de',
   'requestId',gen_random_uuid(),'expectedRevision',(SELECT revision FROM skill_match_accounts WHERE namespace='c1-owner'),
   'skillId',skill,'payload',jsonb_build_object('scale','v2.0','level',level,'classification',null,'fact',null,
    'source','self','dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)));
 END LOOP;
END $$;
"""

    def calculation(self, source=88001, importance='REQUIRED', eligibility='BLOCKER', alternatives=None,
                    namespace='c1-owner',profile='alex-de',expired=False):
        alternatives=alternatives or [dict(id=CPP,name='C++',target=3,floor=2,evidence=[dict(text='C++ required')])]
        level=None if eligibility=='UNKNOWN' else 1 if eligibility in ('SEVERE','MINOR') else 0
        if eligibility=='SEVERE': alternatives[0]['floor']=3
        group=dict(importance=importance,alternatives=alternatives,eligibility=eligibility,
                   assessed={CPP:level,JAVA:3},qualificationReasons={})
        section='BLOCKERS' if eligibility=='BLOCKER' and importance=='REQUIRED' else 'SERIOUS_SHORTFALL' if eligibility=='SEVERE' else 'INSUFFICIENT_DATA' if eligibility=='UNKNOWN' or importance!='REQUIRED' else 'FITS'
        score=None if eligibility=='UNKNOWN' else 100/3 if eligibility in ('SEVERE','MINOR') else 100 if eligibility=='MET' else 0
        result=dict(section=section,worst=eligibility if importance=='REQUIRED' and eligibility!='UNKNOWN' else None,
                    score=score,coverage=0 if eligibility=='UNKNOWN' else 1 if importance=='REQUIRED' else None,
                    preliminary=eligibility=='UNKNOWN',items=[group],largestLosses=[])
        ids=json.dumps([a['id'] for a in alternatives])
        snapshot=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=[group]));result=json.dumps(result)
        return f"""
INSERT INTO public.skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,
 formula_version,dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,valid_through,dependencies)
 SELECT '{namespace}','{profile}',source_id,source_revision,(SELECT revision FROM skill_match_accounts WHERE namespace='{namespace}'),
 'v2.0','dictionary-b-v1','{snapshot}','{{}}','{result}',current_date-1,
 {'current_date-1' if expired else 'NULL'},public.skills_match_dependencies('{namespace}','{ids}')||'{{"overrides":[]}}'::jsonb
 FROM skill_public_requirements WHERE source_id={source};
"""

    @staticmethod
    def exclusion(vacancy=88001,profile='alex-de',subject='c1-owner'):
        return f"public.skills_read('{ISSUER}','{subject}','{profile}','exclusion','{{\"vacancyId\":{vacancy}}}')"

    @staticmethod
    def query(selection='NORMAL',sort='NEWEST',offset=0,limit=20,profile='alex-de',source='ALL',exact=None,expected='',raw=False,cohort='CURRENT'):
        sql,params=page.filtered_vacancy_sql(page.browse_filters(dict(sort=sort)), cohort,(ISSUER,'c1-owner'))
        values={p['name']:next(iter(p['value'].values())) for p in params}
        if exact:
            sql=page.skills_browse_sql(page.VACANCY_LOOKUP_SQL)
            values['vacancy_id']=exact
        values.update(profile=profile,source=source,status='ALL',owner='c1-owner',legacy_owner='',limit=limit,offset=offset,
                      rank_issuer=ISSUER,rank_subject='c1-owner',skills=selection,skills_exact='true' if exact else 'false',expected_calculation=expected)
        sql=re.sub(r'(?<!:):([a-z_]+)',lambda m:m[0] if m[1] not in values else str(values[m[1]]) if type(values[m[1]]) is int else "'"+str(values[m[1]]).replace("'","''")+"'",sql)
        if raw: return sql
        return "SELECT jsonb_build_object('vacancy',q.vacancy_id,'total',q.total,'counts',q.skills_counts::jsonb,'exclusion',q.skills_exclusion::jsonb,'comparison',q.comparison::jsonb) FROM ("+sql+") q;"

    def test_required_preferred_alternative_and_unknown_shortfall_vectors(self):
        # Persisted calculation groups are Java-shaped fixtures; SQL consumes their
        # established group eligibility rather than recomputing scoring semantics.
        for importance,eligibility,alternatives,excluded in [
            ('REQUIRED','BLOCKER',None,True),('PREFERRED',None,None,False),
            ('REQUIRED','MET',[dict(id=JAVA,name='Java',target=3,floor=2),dict(id=CPP,name='C++',target=3,floor=2)],False),
            ('REQUIRED','UNKNOWN',None,False),('REQUIRED','SEVERE',None,False),('REQUIRED','MINOR',None,False)]:
            with self.subTest(importance=importance,eligibility=eligibility):
                rows=self.sql(self.fixture(cpp=None if eligibility=='UNKNOWN' else 1 if eligibility in ('SEVERE','MINOR') else 0)+self.calculation(importance=importance,eligibility=eligibility,alternatives=alternatives)+
                              'SET LOCAL ROLE job_agent_page_reader;SELECT '+self.exclusion()+';ROLLBACK;')
                value=json.loads(rows[0]);self.assertEqual('CURRENT',value['state']);self.assertEqual(excluded,value['excluded'])
                self.assertEqual('MANDATORY_BLOCKER' if excluded else 'NO_MANDATORY_BLOCKER',value['reason'])

    def test_activation_off_missing_failed_pending_and_expired_states(self):
        rows=self.sql(self.fixture()+f"""
UPDATE skill_match_accounts SET activated_at=NULL;
SELECT {self.exclusion()};
UPDATE skill_match_accounts SET activated_at=now();
SELECT {self.exclusion()};
DELETE FROM skill_public_requirements WHERE source_id=88002;
SELECT {self.exclusion(88002)};
UPDATE skill_public_requirements SET status='FAILED' WHERE source_id=88001;
SELECT {self.exclusion()};
UPDATE skill_public_requirements SET status='READY' WHERE source_id=88001;
"""+self.calculation(expired=True)+f'SELECT {self.exclusion()};ROLLBACK;')
        self.assertEqual(['INACTIVE','PENDING','NO_EVIDENCE','UNAVAILABLE','STALE'],[json.loads(row)['state'] for row in rows])
        self.assertFalse(any(json.loads(row)['excluded'] for row in rows))

    def test_dependency_change_reappearance_and_details_reason_identity(self):
        query=lambda expected:"SELECT public.skills_read("+ACTOR+",'alex-de','card',jsonb_build_object('vacancyId',88001,'sourceId',88001,'expectedCalculationId',"+expected+"));"
        rows=self.sql(self.fixture()+self.calculation()+"CREATE TEMP TABLE original AS SELECT id::text id FROM skill_match_calculations;"+
         query('(SELECT id FROM original)')+f"""
DO $$BEGIN
 PERFORM public.skills_match_write({ACTOR},jsonb_build_object('action','skills_v2_assess','profile','alex-de',
 'requestId',gen_random_uuid(),'expectedRevision',(SELECT revision FROM skill_match_accounts WHERE namespace='c1-owner'),
 'skillId','{CPP}','payload',jsonb_build_object('scale','v2.0','level',1,'classification',null,'fact',null,
 'source','self','dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)));
END $$;
"""+query('(SELECT id FROM original)')+self.query(limit=1)+self.calculation(eligibility='MINOR')+query('(SELECT id FROM original)')+"SELECT count(*) FROM skill_match_calculations;ROLLBACK;")
        original,stale,normal,recalculated=map(json.loads,rows[:4])
        self.assertEqual('UNCHANGED',original['reasonContext']);self.assertTrue(original['skillsExclusion']['excluded'])
        self.assertEqual(original['identity'],original['skillsExclusion']['calculationId'])
        self.assertEqual('UPDATED',stale['reasonContext']);self.assertEqual('STALE',stale['skillsExclusion']['state']);self.assertNotIn('items',stale)
        self.assertEqual(2,normal['total']);self.assertEqual(dict(normal=2,excluded=0),normal['counts'])
        self.assertEqual('UPDATED',recalculated['reasonContext']);self.assertEqual('CURRENT',recalculated['state'])
        self.assertFalse(recalculated['skillsExclusion']['excluded']);self.assertNotEqual(original['identity'],recalculated['identity'])
        self.assertEqual('2',rows[-1])

    def test_source_capture_and_dictionary_changes_invalidate(self):
        for mutation in ["UPDATE source_items SET content_digest=repeat('b',64) WHERE id=88001;UPDATE vacancies SET content_digest=repeat('b',64) WHERE id=88001;",
                         "UPDATE skill_public_requirements SET status='FAILED' WHERE source_id=88001;",
                         "INSERT INTO skill_dictionary_versions(version,payload) VALUES('different','{}');UPDATE skills_config SET dictionary_version='different' WHERE singleton;"]:
            with self.subTest(mutation=mutation):
                rows=self.sql(self.fixture()+self.calculation()+mutation+'SELECT '+self.exclusion()+';'+self.query()+'ROLLBACK;')
                self.assertFalse(json.loads(rows[0])['excluded']);self.assertEqual(0,json.loads(rows[1])['counts']['excluded'])

    def test_counts_all_sorts_pagination_empty_page_and_direct_lookup(self):
        for sort in ('NEWEST','OLDEST','DEFAULT','SKILL_MATCH'):
            with self.subTest(sort=sort):
                rows=self.sql(self.fixture()+self.calculation()+self.query(sort=sort,limit=1)+self.query('EXCLUDED',sort,limit=1)+
                  self.query(sort=sort,offset=1,limit=1)+self.query(source='LINKEDIN')+self.query(exact=88001)+
                  "SELECT count(*) FROM skills_match_population('alex-de','c1-owner');ROLLBACK;")
                normal,excluded,empty,filtered,direct=map(json.loads,rows[:5])
                self.assertEqual(88002,normal['vacancy']);self.assertEqual(88001,excluded['vacancy'])
                for item in (normal,excluded,empty):self.assertEqual(dict(normal=1,excluded=1),item['counts']);self.assertEqual(1,item['total'])
                self.assertIsNone(empty['vacancy']);self.assertEqual(dict(normal=0,excluded=0),filtered['counts'])
                self.assertEqual(88001,direct['vacancy']);self.assertTrue(direct['exclusion']['excluded'])
                self.assertEqual('2',rows[-1])

    def test_profile_account_acl_isolation_and_preserved_owner_decisions(self):
        rows=self.sql(self.fixture()+self.calculation()+f"""
INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_subject,owner_decision,owner_reason,
 source_item_id,context_version,context_hash,review_context,evaluation_id,profile_version,vacancy_revision)
 SELECT gen_random_uuid(),88001,'alex-de','c1-owner','INTERESTED',NULL,
 (card#>>'{{reviewContext,source}}')::bigint,'review-v1',card->>'contextHash',card->'reviewContext',
 (card#>>'{{reviewContext,evaluation}}')::bigint,card#>>'{{reviewContext,profileVersion}}',card#>>'{{reviewContext,revision}}'
 FROM (SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'ALL') card) c;
CREATE TEMP TABLE decisions AS SELECT to_jsonb(f) row FROM review_feedback f;
SELECT {self.exclusion(profile='alex-at')};
SELECT public.skills_vacancy_exclusion('other-account','alex-de',88001);
SET LOCAL ROLE job_agent_page_reader;
SELECT {self.exclusion()};
RESET ROLE;
SELECT count(*) FROM review_feedback f JOIN decisions d ON to_jsonb(f)=d.row;
SELECT has_function_privilege('job_agent_page_reader','public.skills_vacancy_exclusion(text,text,bigint)','EXECUTE');
UPDATE account_profile_grants SET revoked_at=now() WHERE profile_id='alex-de';
DO $$BEGIN
 BEGIN PERFORM {self.exclusion()}; RAISE EXCEPTION 'authorization bypass';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;
END $$;
ROLLBACK;
""")
        self.assertFalse(json.loads(rows[0])['excluded']);self.assertFalse(json.loads(rows[1])['excluded'])
        self.assertTrue(json.loads(rows[2])['excluded']);self.assertEqual(['1','f'],rows[3:])

    def test_telegram_old_snapshot_next_back_counts_stored_claim_and_excluded_view(self):
        # Open the real worker path before activation, then add a blocker for its
        # captured current card. A previously captured ID must not keep it visible.
        fixture=self.c2_fixture()+"""
INSERT INTO skill_match_accounts(namespace,activated_at) VALUES('c1-owner',now());
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,'C++ required',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id IN (88001,88002);
"""+self.assessments()+self.calculation(source=88002)
        rows=self.sql(fixture+"""
SELECT telegram_list_counters(account_id) FROM telegram_browse_navigation;
SELECT pg_temp.c2_click('DETAILS');
SELECT result#>>'{screen,view}' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result#>>'{screen,card,vacancyId}' FROM c2_state;
SELECT pg_temp.c2_menu();
SELECT pg_temp.c2_click('SKILLS_EXCLUDED');
SELECT result#>>'{screen,card,vacancyId}',result#>>'{screen,card,skillsExclusion,reason}' FROM c2_state;
"""+f"""
DO $$BEGIN
 PERFORM public.skills_match_write({ACTOR},jsonb_build_object('action','skills_v2_assess','profile','alex-de',
 'requestId',gen_random_uuid(),'expectedRevision',(SELECT revision FROM skill_match_accounts WHERE namespace='c1-owner'),
 'skillId','{CPP}','payload',jsonb_build_object('scale','v2.0','level',0,'classification',null,'fact',null,
 'source','self','dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)));
END $$;
"""+self.calculation(source=88002)+"""
SELECT pg_temp.c2_click('DETAILS');
SELECT result#>>'{screen,card,comparison,items,0,eligibility}',result#>>'{screen,card,comparison,reasonContext}' FROM c2_state;
UPDATE skill_match_accounts SET activated_at=NULL;
SELECT pg_temp.c2_click('COLLAPSE');
SELECT result#>>'{screen,view}' FROM c2_state;
SELECT pg_temp.c2_menu();
SELECT pg_temp.c2_click('SHOW');
SELECT result#>>'{screen,card,vacancyId}' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result#>>'{screen,card,vacancyId}' FROM c2_state;
UPDATE skill_match_accounts SET activated_at=now();
SELECT telegram_back_directions(account_id)::text FROM telegram_browse_navigation;
SELECT pg_temp.c2_menu();
SELECT pg_temp.c2_click('SHOW');
SELECT result#>>'{screen,card,vacancyId}' FROM c2_state;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        counters=json.loads(rows[0]);self.assertEqual(1,counters['total']);self.assertIsNone(counters['position'])
        self.assertEqual(['OK','UNAVAILABLE','OK','88001','OK','OK','88002|MANDATORY_BLOCKER','OK','BLOCKER|UPDATED','OK','UNAVAILABLE'],rows[1:12])
        self.assertEqual(['OK','OK','88002','OK','88001','{}','OK','OK','88001','0'],rows[12:])

    def test_items_counts_and_reason_share_statement_snapshot(self):
        query=self.query(limit=1,raw=True)
        start=query.index("\nSELECT entries.id,")
        end=query.index("\nFROM (SELECT",start)
        query=query[:start]+"\nSELECT jsonb_build_object('vacancy',entries.vacancy_id,'total',totals.total,'counts',totals.skills_counts)"+query[end:]
        query=query.replace("WITH skills_access AS", "WITH changed AS (UPDATE skill_match_accounts SET activated_at=NULL RETURNING namespace), skills_access AS",1)
        rows=self.sql(self.fixture()+self.calculation()+query+";SELECT activated_at IS NULL FROM skill_match_accounts;ROLLBACK;")
        value=json.loads(rows[0]);self.assertEqual(dict(normal=1,excluded=1),value['counts'])
        self.assertEqual(1,value['total']);self.assertEqual(88002,value['vacancy']);self.assertEqual('t',rows[1])

    def test_empty_selection_still_checks_authorization_in_snapshot(self):
        query=self.query(source='LINKEDIN',raw=True)
        rows=self.sql(self.fixture()+"UPDATE account_profile_grants SET revoked_at=now() WHERE profile_id='alex-de';"+
         "DO $test$BEGIN BEGIN PERFORM q.total FROM ("+query+" ) q; RAISE EXCEPTION 'authorization bypass'; EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;END $test$;ROLLBACK;")
        self.assertEqual([],rows)

    def test_missing_current_source_is_absent_from_lists_counts_and_exact_lookup(self):
        mutations=["UPDATE vacancies SET content_digest=repeat('b',64) WHERE id=88001;",
                   "DELETE FROM vacancy_sources WHERE vacancy_id=88001;"]
        for mutation in mutations:
            for sort in ('NEWEST','OLDEST','DEFAULT','SKILL_MATCH'):
                with self.subTest(mutation=mutation,sort=sort):
                    statements=[]
                    # Cover both partitions/cohorts and an authorized exact lookup.
                    for cohort in ('CURRENT','HISTORICAL'):
                        for selection in ('NORMAL','EXCLUDED'):
                            statements.append(self.query(selection,sort,cohort=cohort))
                    statements.append(self.query(exact=88001))
                    statements.append("SELECT public.skills_read("+ACTOR+",'alex-de','card',jsonb_build_object('vacancyId',88001,'sourceId',88001,'expectedCalculationId',(SELECT id::text FROM skill_match_calculations WHERE source_id=88001 LIMIT 1)));")
                    rows=self.sql(self.fixture()+self.calculation()+mutation+''.join(statements)+'ROLLBACK;')
                    current_normal,current_excluded,archive_normal,archive_excluded,exact,details=map(json.loads,rows)
                    self.assertEqual(88002,current_normal['vacancy'])
                    for value in (current_normal,current_excluded):
                        self.assertEqual(dict(normal=1,excluded=0),value['counts'])
                    self.assertEqual(1,current_normal['total']);self.assertEqual(0,current_excluded['total'])
                    for value in (current_excluded,archive_normal,archive_excluded,exact):
                        self.assertIsNone(value['vacancy']);self.assertEqual(0,value['total'])
                    for value in (archive_normal,archive_excluded,exact):
                        self.assertEqual(dict(normal=0,excluded=0),value['counts'])
                    # The independent Details guard must not substitute old source evidence.
                    self.assertEqual('CONTEXT_CHANGED',details['state'])
                    self.assertEqual('UPDATED',details['reasonContext'])
                    self.assertEqual('NO_EVIDENCE',details['skillsExclusion']['state'])
                    self.assertFalse(details['skillsExclusion']['excluded']);self.assertNotIn('items',details)

    def test_reader_statement_runs_under_actual_reader_grants(self):
        grants=';'.join(harness.reader.GRANTS)+';GRANT SELECT ('+','.join(harness.feedback.READ_COLUMNS)+') ON review_feedback TO job_agent_page_reader;'
        rows=self.sql(self.fixture()+self.calculation()+grants+'SET LOCAL ROLE job_agent_page_reader;'+self.query('EXCLUDED')+'ROLLBACK;')
        value=json.loads(rows[0]);self.assertTrue(value['exclusion']['excluded']);self.assertEqual(value['exclusion']['calculationId'],value['comparison']['identity'])


if __name__=='__main__':unittest.main()
