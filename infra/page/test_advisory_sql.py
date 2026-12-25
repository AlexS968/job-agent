"""V61 is additive, owner-scoped and disabled; no network or model calls."""
import json
import unittest
from infra.page import test_sql_integration as harness
from infra.page import test_skills_exclusion_sql as exclusion

ACTOR, JAVA = exclusion.ACTOR, exclusion.JAVA


class AdvisorySqlTest(unittest.TestCase):
    migration_ceiling = 60
    setUpClass = classmethod(harness.SqlIntegrationTest.setUpClass.__func__)
    tearDownClass = classmethod(harness.SqlIntegrationTest.tearDownClass.__func__)
    sql = classmethod(harness.SqlIntegrationTest.sql.__func__)
    c1_fixture = exclusion.SkillsExclusionSqlTest.c1_fixture
    c1_vacancies = exclusion.SkillsExclusionSqlTest.c1_vacancies
    skills_fixture = exclusion.SkillsExclusionSqlTest.skills_fixture
    match_fixture = exclusion.SkillsExclusionSqlTest.match_fixture
    fixture = exclusion.SkillsExclusionSqlTest.fixture
    assessments = exclusion.SkillsExclusionSqlTest.assessments

    @staticmethod
    def v61():
        return next((harness.ROOT/'src/main/resources/db/migration').glob('V61__*.sql')).read_text()

    @staticmethod
    def v62():
        return next((harness.ROOT/'src/main/resources/db/migration').glob('V62__*.sql')).read_text()

    @classmethod
    def migration(cls):
        return cls.v61()+cls.v62()

    @staticmethod
    def v63():
        return (harness.ROOT/'src/main/resources/db/migration/V63__advisory_dictionary_candidate_02.sql').read_text()

    def test_v63_preserves_history_and_projections_and_serves_all_inventory_pages(self):
        before = self.match_fixture()+self.migration()+f"""
UPDATE skill_llm_settings SET validation_attempt_limit=4;
SELECT skills_match_write({ACTOR},jsonb_build_object('action','skills_v2_assess','profile','alex-de',
 'requestId',gen_random_uuid(),'expectedRevision',(SELECT revision FROM skill_match_accounts WHERE namespace='c1-owner'),
 'skillId','{JAVA}','payload',jsonb_build_object('scale','v2.0','level',0,'classification',null,'fact',null,
 'source','self','dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)))->>'saved';
"""
        before += exclusion.SkillsExclusionSqlTest.calculation(self,alternatives=[
            dict(id=JAVA,name='Java',target=3,floor=2,evidence=[dict(text='Java required')])])
        before += """
CREATE TEMP TABLE saved AS SELECT
 (SELECT to_jsonb(s) FROM skill_llm_settings s) settings,
 (SELECT to_jsonb(s) FROM skills_config s) config,
 (SELECT jsonb_agg(to_jsonb(c) ORDER BY id) FROM skill_match_calculations c) calculations,
 (SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id) FROM skill_match_events e) history,
 (SELECT jsonb_agg(to_jsonb(r) ORDER BY vacancy_id) FROM skills_match_ranking('c1-owner','alex-de') r) ranking,
 (SELECT jsonb_agg(to_jsonb(t) ORDER BY vacancy_id) FROM telegram_selection('alex-de','c1-owner',NULL,NULL,true) t) telegram,
 (SELECT skills_vacancy_exclusion('c1-owner','alex-de',88001)) decision;
"""
        check = f"""
SELECT count(*),count(*) FILTER(WHERE created_version='dictionary-b-v1'),
 sum(jsonb_array_length(aliases)) FROM skill_dictionary WHERE active;
SELECT count(*),count(DISTINCT name_key) FROM skill_llm_aliases;
SELECT (s.settings-'dictionary_revision')=(to_jsonb(cfg)-'dictionary_revision'),
 s.settings->>'dictionary_revision'<>cfg.dictionary_revision::text,
 s.config=(SELECT to_jsonb(c) FROM skills_config c),
 v.payload->>'previousRevision'=s.settings->>'dictionary_revision',
 v.payload->'entries'=(SELECT jsonb_agg(to_jsonb(d)-ARRAY['lineage','created_version'] ORDER BY id::text) FROM skill_dictionary d)
 FROM saved s CROSS JOIN skill_llm_settings cfg JOIN skill_dictionary_versions v ON v.version='llm-dictionary-'||cfg.dictionary_revision;
SELECT s.calculations=(SELECT jsonb_agg(to_jsonb(c) ORDER BY id) FROM skill_match_calculations c),
 s.history=(SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id) FROM skill_match_events e),
 s.ranking IS NOT DISTINCT FROM (SELECT jsonb_agg(to_jsonb(r) ORDER BY vacancy_id) FROM skills_match_ranking('c1-owner','alex-de') r),
 s.telegram IS NOT DISTINCT FROM (SELECT jsonb_agg(to_jsonb(t) ORDER BY vacancy_id) FROM telegram_selection('alex-de','c1-owner',NULL,NULL,true) t),
 s.decision=skills_vacancy_exclusion('c1-owner','alex-de',88001),s.decision->>'excluded' FROM saved s;
SET LOCAL ROLE job_agent_page_reader;
WITH pages AS (SELECT off,skills_read({ACTOR},'alex-de','inventory',jsonb_build_object('offset',off,'limit',20)) page
               FROM generate_series(0,80,20) off),
 items AS (SELECT item FROM pages CROSS JOIN LATERAL jsonb_array_elements(page->'items') item)
SELECT count(*),count(DISTINCT item->>'skillId'),count(*) FILTER(WHERE item->'v2'='null'::jsonb AND item->'assessment'='null'::jsonb),
 count(*) FILTER(WHERE item#>>'{{v2,level}}'='0'),
 (SELECT string_agg(coalesce(page->>'nextOffset','end'),',' ORDER BY off) FROM pages) FROM items;
RESET ROLE;
SET LOCAL ROLE job_agent_app;
SELECT skill_llm_resolve('JUnit 5')=skill_llm_resolve('JUnit'),
 skill_llm_resolve('Versicherungsbranche')=skill_llm_resolve('Insurance domain'),
 skill_llm_resolve('Versicherungswesen')=skill_llm_resolve('Insurance domain'),
 skill_llm_resolve('AWS')<>skill_llm_resolve('AWS Certified Developer – Associate'),
 skill_llm_resolve('Java')<>skill_llm_resolve('JavaScript'),
 skill_llm_resolve('REST')<>skill_llm_resolve('REST API design'),
 skill_llm_resolve('J2EE')=skill_llm_resolve('Jakarta EE'),
 skill_llm_resolve('JMS')=skill_llm_resolve('Jakarta Messaging');
SELECT bool_and(skill_llm_resolve(name) IS NULL) FROM unnest(ARRAY['S3','DDD','RAG','TDD','RESTful','Spring ecosystem',
 'AWS Certified Developer','Spring Professional Certification','Continuous Integration','Continuous Deployment',
 'Insurance domain 5','Spring Integration','MQ','cloud']) name;
RESET ROLE;
ROLLBACK;
"""
        self.assertEqual(['true','96|14|245','245|245','t|t|t|t|t','t|t|t|t|t|true',
                          '96|96|95|1|20,40,60,80,end','t|t|t|t|t|t|t|t','t'],
                         self.sql(before+self.v63()+check))

    def test_v63_fails_closed_on_drift_and_conflicting_rejections(self):
        baseline = self.match_fixture()+self.migration()
        cases = [
            ("UPDATE skill_dictionary SET kind='LANGUAGE' WHERE name='Java';", 'V63_UNEXPECTED_BASELINE'),
            ("UPDATE skill_dictionary SET active=false WHERE name='Java';", 'V63_UNEXPECTED_BASELINE'),
            ("UPDATE skill_dictionary SET lineage='[{}]' WHERE name='Java';", 'V63_UNEXPECTED_BASELINE'),
            ("UPDATE skill_llm_aliases SET canonical_name='JAVA' WHERE name_key='java';", 'V63_UNEXPECTED_ALIASES'),
            ("INSERT INTO skill_dictionary_versions(version,payload) VALUES('other','{}');", 'V63_UNEXPECTED_REVISION'),
            ("INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version) VALUES"
             "(gen_random_uuid(),'JUnit','TECHNOLOGY','[\"JUnit\"]',false,'dictionary-b-v1');", 'V63_UNEXPECTED_BASELINE'),
        ]
        for key in ('junit','junit 5','versicherungsbranche'):
            cases.append((f"""
WITH event AS (
 INSERT INTO skill_llm_dictionary_events(namespace,actor_account_id,request_id,request,revision)
 SELECT 'c1-owner',id,gen_random_uuid(),'{{"payload":{{"decision":"REJECT"}}}}',
        (SELECT dictionary_revision FROM skill_llm_settings) FROM agent_accounts WHERE feedback_namespace='c1-owner'
 RETURNING namespace,request_id)
INSERT INTO skill_llm_rejections(namespace,name_key,request_id) SELECT namespace,'{key}',request_id FROM event;
""", 'V63_REJECTED_NAME'))
        for change,reason in cases:
            with self.subTest(reason=reason,change=change):
                with self.assertRaisesRegex(AssertionError,reason):
                    self.sql(baseline+change+self.v63()+'ROLLBACK;')
        self.assertEqual(['14','1'],self.sql('SELECT count(*) FROM skill_dictionary;SELECT count(*) FROM skill_dictionary_versions;'))

    def test_v63_snapshot_is_immutable_and_migration_is_not_replayed(self):
        baseline = self.match_fixture()+self.migration()+self.v63()
        with self.assertRaisesRegex(AssertionError,'V63_UNEXPECTED_REVISION'):
            self.sql(baseline+self.v63()+'ROLLBACK;')
        with self.assertRaises(AssertionError):
            self.sql(baseline+"DELETE FROM skill_dictionary_versions WHERE version LIKE 'llm-dictionary-%';ROLLBACK;")

    def test_v63_serializes_owner_decisions_and_rejects_stale_requests(self):
        # Keep the migration transaction open while a second connection checks the writer lock.
        import subprocess
        command = ['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1',
                   *harness.PG_CONNECTION,'-d','job_agent']
        setup = self.match_fixture()+self.migration()+"""
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,document)
 SELECT source_id,source_revision,source_digest,'READY',
 '{"groups":[{"operator":"SINGLE","terms":[{"name":"NewDB","kind":"TECHNOLOGY"}]}]}'::jsonb
 FROM skill_public_requirements WHERE source_id=88001;
CREATE TEMP TABLE saved_revision AS SELECT dictionary_revision FROM skill_llm_settings;
"""
        checks = f"""
DO $$ DECLARE decision text; req jsonb; BEGIN
 FOREACH decision IN ARRAY ARRAY['ACCEPT','LINK','REJECT'] LOOP
  req:=jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),
   'expectedRevision',(SELECT dictionary_revision FROM saved_revision),'payload',jsonb_build_object('vacancyId',88001,
    'sourceId',88001,'extractionId',(SELECT id::text FROM skill_llm_work WHERE source_id=88001),
    'nameKey','newdb','decision',decision,'targetSkillId',CASE WHEN decision='LINK' THEN '{JAVA}' END));
  BEGIN
   SET LOCAL ROLE job_agent_feedback_writer;
   PERFORM skill_llm_dictionary_write({ACTOR},req);
   RAISE EXCEPTION 'STALE_WRITE_ACCEPTED';
  EXCEPTION WHEN raise_exception THEN
   IF SQLERRM <> 'SKILLS_CONFLICT' THEN RAISE; END IF;
  END;
 END LOOP;
END $$;
SELECT count(*) FROM skill_llm_dictionary_events;
ROLLBACK;
"""
        with subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True) as db:
            try:
                db.stdin.write(setup.replace(':legacy_owner',"'synthetic-owner'").replace(':owner',"'synthetic-owner'")+self.v63()+"SELECT 'LOCKED';\n")
                db.stdin.flush()
                import select
                self.assertTrue(select.select([db.stdout],[],[],15)[0])
                self.assertEqual('LOCKED',db.stdout.readline().strip())
                self.assertEqual(['f'],self.sql('SELECT pg_try_advisory_xact_lock(61003001);'))
                output,errors=db.communicate(checks,timeout=15)
                self.assertEqual(0,db.returncode,errors[:1000])
                self.assertEqual('0',output.strip())
            finally:
                if db.poll() is None:
                    db.kill()

    def test_v62_extends_ceiling_without_rewriting_v61_state(self):
        snapshot = """SELECT jsonb_build_object(
 'settings',(SELECT to_jsonb(s) FROM skill_llm_settings s),
 'work',(SELECT jsonb_agg(to_jsonb(w) ORDER BY id) FROM skill_llm_work w),
 'attempts',(SELECT jsonb_agg(to_jsonb(a) ORDER BY claim) FROM skill_llm_attempts a),
 'budget',(SELECT jsonb_agg(to_jsonb(b) ORDER BY period) FROM skill_llm_budget b),
 'comparisons',(SELECT jsonb_agg(to_jsonb(c) ORDER BY work_id,namespace,profile_id) FROM skill_llm_comparisons c),
 'queueFunction',pg_get_functiondef('public.skill_llm_queue_state(bigint)'::regprocedure),
 'readFunction',pg_get_functiondef('public.skill_llm_read(text,text,text,bigint,bigint,integer,integer)'::regprocedure),
 'writeFunction',pg_get_functiondef('public.skill_llm_dictionary_write(text,text,jsonb)'::regprocedure))"""
        rows=self.sql(self.match_fixture()+self.v61()+f"""
UPDATE skill_llm_settings SET enabled=true,price_reviewed_through=current_date+1,validation_attempt_limit=3;
UPDATE source_items SET created_at=(SELECT first_activated_at FROM skill_llm_settings) WHERE id IN (88001,88002);
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,reason,document)
 SELECT source_id,source_revision,source_digest,CASE WHEN source_id=88001 THEN 'PARTIAL' ELSE 'PENDING' END,
 CASE WHEN source_id=88001 THEN 'PARTIAL_CONTRACT' ELSE 'DETERMINISTIC_ADMITTED' END,
 CASE WHEN source_id=88001 THEN '{{"groups":[{{"operator":"SINGLE","terms":[{{"name":"NewSkill","kind":"TECHNOLOGY"}}]}}],"complete":false,"rejectedGroups":1,"diagnostics":[{{"groupIndex":1,"reason":"GROUP_INVALID"}}]}}'::jsonb END
 FROM skill_public_requirements;
INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd,outcome,estimated_micro_usd)
 SELECT gen_random_uuid(),w.id,'day:synthetic','month:synthetic',100,'PARTIAL',7
 FROM skill_llm_work w CROSS JOIN generate_series(1,3) WHERE source_id=88001;
INSERT INTO skill_llm_budget(period,reserved_micro_usd,estimated_micro_usd) VALUES('day:synthetic',21,21),('month:synthetic',21,21);
INSERT INTO skill_llm_comparisons(namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title)
 SELECT 'c1-owner','alex-de',w.id,cfg.dictionary_revision,h.revision,
 '{{"items":[{{"operator":"SINGLE","matchState":"UNKNOWN","alternatives":[{{"name":"NewSkill","kind":"TECHNOLOGY"}}]}}],"complete":false,"rejectedGroups":1}}'::jsonb,
 w.source_id,w.source_revision,v.title
 FROM skill_llm_work w JOIN vacancies v ON v.id=w.source_id CROSS JOIN skill_llm_settings cfg CROSS JOIN skill_match_accounts h WHERE w.source_id=88001;
CREATE TEMP TABLE before_v62 AS {snapshot} AS state;
"""+self.v62()+f"""
SELECT state=({snapshot}) FROM before_v62;
SELECT validation_attempt_limit,(SELECT count(*) FROM skill_llm_attempts) FROM skill_llm_settings;
SET LOCAL ROLE job_agent_app;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88002;
RESET ROLE;
SET LOCAL ROLE job_agent_page_reader;
SELECT card->>'state',card->>'extractionState',card->>'total',card->>'rejectedGroups'
 FROM (SELECT skill_llm_read({ACTOR},'alex-de',88001,88001,0,20) card) c;
RESET ROLE;
DO $$ DECLARE limit_value integer; BEGIN
 FOREACH limit_value IN ARRAY ARRAY[0,13] LOOP
  BEGIN
   UPDATE skill_llm_settings SET validation_attempt_limit=limit_value;
   RAISE EXCEPTION 'INVALID_CEILING_ACCEPTED';
  EXCEPTION WHEN check_violation THEN NULL; END;
 END LOOP;
 FOREACH limit_value IN ARRAY ARRAY[1,3,4,12,NULL::integer] LOOP
  UPDATE skill_llm_settings SET validation_attempt_limit=limit_value;
  IF (SELECT validation_attempt_limit FROM skill_llm_settings) IS DISTINCT FROM limit_value THEN RAISE EXCEPTION 'CEILING_MISMATCH'; END IF;
 END LOOP;
END $$;
UPDATE skill_llm_settings SET validation_attempt_limit=4;
SET LOCAL ROLE job_agent_app;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88002;
INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd)
 SELECT gen_random_uuid(),id,'day:synthetic','month:synthetic',100 FROM skill_llm_work WHERE source_id=88002;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88002;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88001;
RESET ROLE;
SELECT count(*) FROM skill_llm_attempts;
ROLLBACK;
""")
        self.assertEqual(['t','3|3','VALIDATION_LIMIT','CURRENT|PARTIAL|1|1','PENDING','VALIDATION_LIMIT','PARTIAL','4'],rows)

    def test_existing_sources_are_not_enrolled_and_roles_are_bound(self):
        from infra.page import skills_permissions as permissions
        rows = self.sql(self.match_fixture()+self.migration()+f"""
SELECT enabled,source_ceiling,validation_attempt_limit IS NULL FROM skill_llm_settings;
SELECT count(*) FROM skill_llm_work;
SET LOCAL ROLE job_agent_page_reader;
SELECT skill_llm_read({ACTOR},'alex-de',88001,88001,0,20)->>'state';
RESET ROLE;
SELECT has_function_privilege('job_agent_page_reader','public.skill_llm_dictionary_write(text,text,jsonb)','EXECUTE'),
 has_function_privilege('job_agent_feedback_writer','public.skill_llm_read(text,text,text,bigint,bigint,integer,integer)','EXECUTE'),
 has_column_privilege('job_agent_app','skill_llm_settings','enabled','UPDATE');
{permissions.execution_boundary_sql()};
ROLLBACK;
""")
        self.assertEqual(['f|88002|t','0','NO_EVIDENCE','f|f|f','t'],rows)

    def test_accept_link_reject_replay_and_original_dictionary_pin(self):
        source = self.match_fixture()+self.migration()+self.v63()+"""
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,document)
 SELECT source_id,source_revision,source_digest,'READY',
 '{"groups":[{"operator":"SINGLE","terms":[{"name":"TestDB","kind":"TECHNOLOGY"}]},{"operator":"SINGLE","terms":[{"name":"SynonymJava","kind":"TECHNOLOGY"}]},{"operator":"SINGLE","terms":[{"name":"Unwanted","kind":"TECHNOLOGY"}]}]}'::jsonb
 FROM skill_public_requirements WHERE source_id=88001;
"""
        # Source evidence is synthetic; SQL accepts only names in the validated immutable document.
        source+=f"""
DO $$ DECLARE req jsonb; first jsonb; replay jsonb; skill uuid; key text; decision text; target uuid; BEGIN
 FOR key,decision,target IN SELECT 'testdb','ACCEPT',NULL::uuid UNION ALL SELECT 'synonymjava','LINK','{JAVA}'::uuid UNION ALL SELECT 'unwanted','REJECT',NULL::uuid LOOP
  req:=jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),
   'expectedRevision',(SELECT dictionary_revision FROM skill_llm_settings),'payload',jsonb_build_object('vacancyId',88001,'sourceId',88001,
   'extractionId',(SELECT id::text FROM skill_llm_work WHERE source_id=88001),'nameKey',key,'decision',decision,'targetSkillId',target));
  SET LOCAL ROLE job_agent_feedback_writer;
  first:=skill_llm_dictionary_write({ACTOR},req);
  replay:=skill_llm_dictionary_write({ACTOR},req);
  RESET ROLE;
  IF first->>'saved'<>'true' OR replay->>'replayed'<>'true' OR first->>'revision'<>replay->>'revision' THEN RAISE EXCEPTION 'test receipt mismatch';END IF;
 END LOOP;
END $$;
SELECT count(*) FROM skill_llm_dictionary_events;
SELECT count(*) FROM skill_llm_aliases WHERE name_key='testdb';
SELECT skill_id FROM skill_llm_aliases WHERE name_key='synonymjava';
SELECT namespace,name_key FROM skill_llm_rejections;
SELECT dictionary_version FROM skills_config;
SELECT count(*) FROM skill_llm_attempts;
ROLLBACK;
"""
        self.assertEqual(['3','1',JAVA,'c1-owner|unwanted','dictionary-b-v1','0'],self.sql(source))

    def test_owner_binding_version_collisions_and_stale_suggestions_across_cards(self):
        rows=self.sql(self.match_fixture()+self.migration()+f"""
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,document)
 SELECT source_id,source_revision,source_digest,'READY',jsonb_build_object('groups',jsonb_build_array(
 jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object('name','Übersetzung','kind','TECHNOLOGY'))),
 jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object('name','AnotherDB','kind','TECHNOLOGY'))),
 jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object('name','Java 17','kind','TECHNOLOGY'))),
 jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object('name','Spring Boot 3','kind','TECHNOLOGY'))),
 jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object('name','C++17','kind','TECHNOLOGY'))))) FROM skill_public_requirements;
INSERT INTO skill_llm_comparisons(namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title)
 SELECT 'c1-owner','alex-de',w.id,cfg.dictionary_revision,h.revision,jsonb_build_object('items',jsonb_build_array(
 jsonb_build_object('operator','SINGLE','matchState','MET','alternatives',jsonb_build_array(jsonb_build_object('name','Übersetzung','nameKey','übersetzung','skillId',null,'matchState','MET','assessment',3))),
 jsonb_build_object('operator','SINGLE','matchState','MET','alternatives',jsonb_build_array(jsonb_build_object('name','AnotherDB','nameKey','anotherdb','skillId',null,'matchState','MET'))))),w.source_id,w.source_revision,v.title
 FROM skill_llm_work w JOIN vacancies v ON v.id=w.source_id CROSS JOIN skill_llm_settings cfg CROSS JOIN skill_match_accounts h;
SELECT skill_llm_normalize('ÜBERSETZUNG')=skill_llm_normalize(U&'U\\0308bersetzung'),skill_llm_resolve('Java 17')='{JAVA}'::uuid,
 skill_llm_resolve('Spring Boot 3') IS NOT NULL,skill_llm_resolve('C++17') IS NOT NULL,skill_llm_resolve('Java 17000') IS NULL;
INSERT INTO agent_accounts(role,feedback_namespace) VALUES('TESTER','tester-advisory');
INSERT INTO account_external_identities(account_id,provider,issuer,subject)
 SELECT id,'COGNITO','https://cognito-idp.us-east-1.amazonaws.com/synthetic','tester-advisory' FROM agent_accounts WHERE feedback_namespace='tester-advisory';
INSERT INTO account_profile_grants(account_id,profile_id,can_browse,can_decide,expires_at) SELECT id,'alex-de',true,true,created_at+interval '1 day' FROM agent_accounts WHERE feedback_namespace='tester-advisory';
DO $$ DECLARE req jsonb; rev uuid; k text; BEGIN
 SELECT dictionary_revision INTO rev FROM skill_llm_settings;
 req:=jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),'expectedRevision',rev,
 'payload',jsonb_build_object('vacancyId',88001,'sourceId',88001,'extractionId',(SELECT id::text FROM skill_llm_work WHERE source_id=88001),
 'nameKey','übersetzung','decision','ACCEPT','targetSkillId',null));
 BEGIN
  PERFORM skill_llm_dictionary_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','tester-advisory',req);
  RAISE EXCEPTION 'TESTER_WRITE_ACCEPTED';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF; END;
 IF rev<>(SELECT dictionary_revision FROM skill_llm_settings) THEN RAISE EXCEPTION 'TESTER_CHANGED_REVISION';END IF;
 PERFORM skill_llm_dictionary_write({ACTOR},req);
 FOREACH k IN ARRAY ARRAY['java 17','spring boot 3','c++17'] LOOP
  req:=jsonb_set(jsonb_set(jsonb_set(req,'{{requestId}}',to_jsonb(gen_random_uuid())),'{{expectedRevision}}',to_jsonb((SELECT dictionary_revision FROM skill_llm_settings))),'{{payload,nameKey}}',to_jsonb(k));
  BEGIN PERFORM skill_llm_dictionary_write({ACTOR},req);RAISE EXCEPTION 'DUPLICATE_ACCEPTED';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;
  req:=jsonb_set(jsonb_set(req,'{{payload,decision}}','"LINK"'::jsonb),'{{payload,targetSkillId}}',to_jsonb('{JAVA}'::text));
  BEGIN PERFORM skill_llm_dictionary_write({ACTOR},req);RAISE EXCEPTION 'DUPLICATE_LINKED';
  EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;
  req:=jsonb_set(jsonb_set(req,'{{payload,decision}}','"ACCEPT"'::jsonb),'{{payload,targetSkillId}}','null'::jsonb);
 END LOOP;
END $$;
SET LOCAL ROLE job_agent_page_reader;
SELECT skill_llm_read({ACTOR},'alex-de',88002,88002,0,20)->>'comparisonStale',
 skill_llm_read({ACTOR},'alex-de',88002,88002,0,20)#>>'{{items,0,alternatives,0,suggestionState}}',
 skill_llm_read({ACTOR},'alex-de',88002,88002,0,20)#>>'{{items,0,alternatives,0,matchState}}',
 (skill_llm_read({ACTOR},'alex-de',88002,88002,0,20)#>'{{items,0,alternatives,0}}')?'assessment';
RESET ROLE;
SELECT skill_llm_dictionary_write({ACTOR},jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),
 'expectedRevision',(SELECT dictionary_revision FROM skill_llm_settings),'payload',jsonb_build_object('vacancyId',88002,'sourceId',88002,
 'extractionId',(SELECT id::text FROM skill_llm_work WHERE source_id=88002),'nameKey','anotherdb','decision','ACCEPT','targetSkillId',null)))->>'saved';
SELECT count(*) FROM skill_llm_dictionary_events;
ROLLBACK;
""")
        self.assertEqual(['t|t|t|t|t','true|KNOWN|PENDING_REFRESH|f','true','2'],rows)

    def test_cutoff_age_reenable_and_manual_decision_are_rechecked(self):
        rows=self.sql(self.match_fixture()+self.migration()+f"""
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,reason)
 SELECT source_id,source_revision,source_digest,'PENDING','DETERMINISTIC_ADMITTED' FROM skill_public_requirements;
SELECT skill_llm_queue_state(id) FROM skill_llm_work ORDER BY source_id;
UPDATE skill_llm_settings SET enabled=true,price_reviewed_through=current_date+1;
CREATE TEMP TABLE cutoff AS SELECT first_activated_at FROM skill_llm_settings;
SELECT skill_llm_queue_state(id) FROM skill_llm_work ORDER BY source_id;
UPDATE source_items SET created_at=(SELECT first_activated_at FROM cutoff) WHERE id=88001;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88001;
UPDATE skill_llm_settings SET enabled=false;
UPDATE skill_llm_settings SET enabled=true;
SELECT first_activated_at=(SELECT first_activated_at FROM cutoff) FROM skill_llm_settings;
INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_subject,owner_decision,owner_reason,
 source_item_id,context_version,context_hash,review_context,evaluation_id,profile_version,vacancy_revision)
 SELECT gen_random_uuid(),88001,'alex-de','c1-owner','NOT_INTERESTED','ROLE_MISMATCH',
 (card#>>'{{reviewContext,source}}')::bigint,'review-v1',card->>'contextHash',card->'reviewContext',
 (card#>>'{{reviewContext,evaluation}}')::bigint,card#>>'{{reviewContext,profileVersion}}',card#>>'{{reviewContext,revision}}'
 FROM (SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'ALL') card)c;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88001;
-- The fixture changes intake time only to exercise the exact calendar boundary with a synthetic source.
ALTER TABLE skill_llm_settings DISABLE TRIGGER skill_llm_activation_fence;
UPDATE skill_llm_settings SET first_activated_at=statement_timestamp()-interval '8 days';
ALTER TABLE skill_llm_settings ENABLE TRIGGER skill_llm_activation_fence;
UPDATE source_items SET created_at=statement_timestamp()-interval '7 days' WHERE id=88002;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88002;
SELECT count(*) FROM skill_llm_attempts;
ROLLBACK;
""")
        self.assertEqual(['DISABLED','DISABLED','PRE_ACTIVATION','PRE_ACTIVATION','PENDING','t','REJECTED','EXPIRED','0'],rows)

    def test_interested_skills_excluded_baseline_rejection_and_unchanged_source(self):
        calculation=exclusion.SkillsExclusionSqlTest.calculation(self,alternatives=[dict(id=JAVA,name='Java',target=3,floor=2)])
        rows=self.sql(self.match_fixture()+calculation+"""
CREATE TEMP TABLE historical AS SELECT to_jsonb(c) original FROM skill_match_calculations c;
"""+self.migration()+f"""
SELECT count(*) FROM skill_match_calculations c JOIN historical h ON to_jsonb(c)=h.original;
UPDATE skill_llm_settings SET enabled=true,price_reviewed_through=current_date+1;
UPDATE source_items SET created_at=(SELECT first_activated_at FROM skill_llm_settings) WHERE id IN(88001,88002);
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,reason)
 SELECT source_id,source_revision,source_digest,'PENDING','DETERMINISTIC_ADMITTED' FROM skill_public_requirements;
INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_subject,owner_decision,owner_reason,
 source_item_id,context_version,context_hash,review_context,evaluation_id,profile_version,vacancy_revision)
 SELECT gen_random_uuid(),88001,'alex-de','c1-owner','INTERESTED',NULL,
 (card#>>'{{reviewContext,source}}')::bigint,'review-v1',card->>'contextHash',card->'reviewContext',
 (card#>>'{{reviewContext,evaluation}}')::bigint,card#>>'{{reviewContext,profileVersion}}',card#>>'{{reviewContext,revision}}'
 FROM (SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'ALL') card)c;
SELECT public.skills_vacancy_exclusion('c1-owner','alex-de',88001)->>'excluded',skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88001;
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
 VALUES(88002,88002,'himalayas-java-backend-v1','NOT_CANDIDATE','OTHER_ROLE_TITLE');
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88002;
SELECT count(*) FROM skill_llm_attempts;
-- Simulate previously settled unchanged evidence and a later current observation of the same vacancy.
INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd,outcome,estimated_micro_usd)
 SELECT gen_random_uuid(),id,'day:synthetic','month:synthetic',100,'READY',7 FROM skill_llm_work WHERE source_id=88001;
UPDATE skill_llm_work SET status='READY' WHERE source_id=88001;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest,created_at)
 OVERRIDING SYSTEM VALUE SELECT 88003,source_namespace,'synthetic-later',listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest,statement_timestamp()
 FROM source_items WHERE id=88001;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88001,88003);
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version)
 SELECT 88003,source_revision,source_text,source_digest,'PENDING',extractor_version FROM skill_public_requirements WHERE source_id=88001;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88003;
SELECT count(*) FROM skill_llm_attempts;
SELECT count(*) FROM skill_match_calculations c JOIN historical h ON to_jsonb(c)=h.original;
ROLLBACK;
""")
        self.assertEqual(['1','true|PENDING','INELIGIBLE','0','DUPLICATE','1','1'],rows)

    def test_effective_extraction_fences_recapture_and_deterministic_selection(self):
        rows=self.sql(self.match_fixture()+self.migration()+f"""
UPDATE skill_llm_settings SET enabled=true,price_reviewed_through=current_date+1;
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,finished_at,document)
 SELECT source_id,source_revision,source_digest,'READY',statement_timestamp()-interval '1 hour',
 '{{"groups":[{{"operator":"SINGLE","terms":[{{"name":"NewDB","kind":"TECHNOLOGY"}}]}},{{"operator":"SINGLE","terms":[{{"name":"OtherDB","kind":"TECHNOLOGY"}}]}},{{"operator":"SINGLE","terms":[{{"name":"NewJava","kind":"TECHNOLOGY"}}]}}]}}'::jsonb
 FROM skill_public_requirements WHERE source_id=88001;
CREATE TEMP TABLE original AS SELECT id FROM skill_llm_work WHERE source_id=88001;
INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd,outcome,estimated_micro_usd)
 SELECT gen_random_uuid(),id,'day:synthetic','month:synthetic',100,'READY',7 FROM original;
INSERT INTO skill_llm_budget(period,reserved_micro_usd,estimated_micro_usd) VALUES('day:synthetic',7,7),('month:synthetic',7,7);
CREATE TEMP TABLE saved_attempts AS SELECT to_jsonb(a) row FROM skill_llm_attempts a;
CREATE TEMP TABLE saved_budget AS SELECT to_jsonb(b) row FROM skill_llm_budget b;
INSERT INTO skill_llm_comparisons(namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title)
 SELECT 'c1-owner','alex-de',w.id,cfg.dictionary_revision,h.revision,
 '{{"items":[{{"operator":"SINGLE","matchState":"MET","alternatives":[{{"name":"NewDB","nameKey":"newdb","matchState":"MET","assessment":4}}]}}]}}'::jsonb,w.source_id,w.source_revision,v.title
 FROM skill_llm_work w JOIN vacancies v ON v.id=w.source_id CROSS JOIN skill_llm_settings cfg CROSS JOIN skill_match_accounts h;
-- B is a genuine new current revision of the same vacancy, with identical capture text.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest,created_at)
 OVERRIDING SYSTEM VALUE SELECT 88003,source_namespace,'synthetic-recapture',listing_namespace,listing_id,original_url,statement_timestamp(),raw_payload,input_version,normalization_version,input_digest,repeat('b',64),statement_timestamp()
 FROM source_items WHERE id=88001;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88001,88003);
UPDATE vacancies SET content_digest=repeat('b',64),title='Changed title' WHERE id=88001;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES(88001,88003,repeat('b',64),'https://example.test/1');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy)
 SELECT vacancy_id,88003,repeat('b',64),profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy
 FROM vacancy_evaluations WHERE vacancy_id=88001 AND source_item_id=88001;
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version)
 SELECT 88003,repeat('b',64),source_text,source_digest,'PENDING',extractor_version FROM skill_public_requirements WHERE source_id=88001;
SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id=88003;
SET LOCAL ROLE job_agent_app;
SELECT public.skill_llm_effective_extraction(88001,88003) IS NOT NULL;
RESET ROLE;
SET LOCAL ROLE job_agent_page_reader;
SELECT card->>'state',card->>'sourceId',card->>'sourceRevision',card->>'extractionId',card->>'comparisonStale',card#>>'{{items,0,alternatives,0,matchState}}',
 (card#>'{{items,0,alternatives,0}}')?'assessment'
 FROM (SELECT skill_llm_read({ACTOR},'alex-de',88001,88003,0,20) card)c;
RESET ROLE;
SELECT id FROM original;
DO $$ DECLARE req jsonb; result jsonb; key text; decision text; target uuid; effective bigint; wrong bigint; BEGIN
 SELECT id INTO effective FROM original;SELECT id INTO wrong FROM skill_llm_work WHERE source_id=88003;
 FOR key,decision,target IN SELECT 'newdb','ACCEPT',NULL::uuid UNION ALL SELECT 'otherdb','REJECT',NULL::uuid UNION ALL SELECT 'newjava','LINK','{JAVA}'::uuid LOOP
  req:=jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),'expectedRevision',(SELECT dictionary_revision FROM skill_llm_settings),
   'payload',jsonb_build_object('vacancyId',88001,'sourceId',88003,'extractionId',effective::text,'nameKey',key,'decision',decision,'targetSkillId',target));
  SET LOCAL ROLE job_agent_feedback_writer;
  result:=skill_llm_dictionary_write({ACTOR},req);
  IF result->>'saved'<>'true' OR skill_llm_dictionary_write({ACTOR},req)->>'replayed'<>'true' THEN RAISE EXCEPTION 'N1_REPLAY_FAILED';END IF;
  RESET ROLE;
 END LOOP;
 req:=jsonb_set(jsonb_set(jsonb_set(req,'{{requestId}}',to_jsonb(gen_random_uuid())),'{{expectedRevision}}',to_jsonb((SELECT dictionary_revision FROM skill_llm_settings))),'{{payload,extractionId}}',to_jsonb(wrong::text));
 SET LOCAL ROLE job_agent_feedback_writer;
 BEGIN PERFORM skill_llm_dictionary_write({ACTOR},req);RAISE EXCEPTION 'WRONG_ID_ACCEPTED';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;
 RESET ROLE;
END $$;
SELECT count(*) FROM skill_llm_dictionary_events;
-- Latest finished_at wins; when equal the greater work ID wins.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT old.id,source_namespace,'older-'||old.id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest
 FROM source_items CROSS JOIN (VALUES(87998),(87999)) old(id) WHERE source_items.id=88001;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88001,87998),(88001,87999);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES(88001,88003,repeat('b',64),'https://example.test/1');
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,finished_at,document)
 SELECT 87998,source_revision,source_digest,'PARTIAL',statement_timestamp(),document FROM skill_llm_work WHERE source_id=88001;
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,finished_at,document)
 SELECT 87999,source_revision,source_digest,'READY',(SELECT finished_at FROM skill_llm_work WHERE source_id=87998),document FROM skill_llm_work WHERE source_id=88001;
SELECT public.skill_llm_effective_extraction(88001,88003)=(SELECT id FROM skill_llm_work WHERE source_id=87999);
UPDATE skill_llm_work SET finished_at=statement_timestamp()+interval '1 second' WHERE source_id=87998;
SELECT public.skill_llm_effective_extraction(88001,88003)=(SELECT id FROM skill_llm_work WHERE source_id=87998);
UPDATE skill_llm_work SET status='READY',document=(SELECT document FROM skill_llm_work WHERE source_id=88001),finished_at=statement_timestamp()-interval '1 day' WHERE source_id=88003;
SELECT public.skill_llm_effective_extraction(88001,88003)=(SELECT id FROM skill_llm_work WHERE source_id=88003);
SELECT NOT EXISTS(SELECT row FROM saved_attempts EXCEPT SELECT to_jsonb(a) FROM skill_llm_attempts a),
 NOT EXISTS(SELECT to_jsonb(a) FROM skill_llm_attempts a EXCEPT SELECT row FROM saved_attempts),
 NOT EXISTS(SELECT row FROM saved_budget EXCEPT SELECT to_jsonb(b) FROM skill_llm_budget b),
 NOT EXISTS(SELECT to_jsonb(b) FROM skill_llm_budget b EXCEPT SELECT row FROM saved_budget);
ROLLBACK;
""")
        self.assertEqual('DUPLICATE',rows[0]);self.assertEqual('t',rows[1])
        self.assertEqual(f"CURRENT|88003|{'b'*64}|{rows[3]}|true|PENDING_REFRESH|f",rows[2])
        self.assertEqual(['3','t','t','t','t|t|t|t'],rows[4:])

    def test_duplicate_without_reusable_evidence_and_different_digest(self):
        rows=self.sql(self.match_fixture()+self.migration()+f"""
-- Current source has an explicit duplicate; older attempts are uncertain/failed or different text.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT old.id,source_namespace,'older-'||old.id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest
 FROM source_items CROSS JOIN (VALUES(87995),(87996),(87997)) old(id) WHERE source_items.id=88002;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88002,87995),(88002,87996),(88002,87997);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES(88002,88002,repeat('a',64),'https://example.test/2');
INSERT INTO skill_llm_work(source_id,source_revision,source_digest,status,document)
 VALUES(87995,repeat('a',64),repeat('f',64),'UNCERTAIN',NULL),(87996,repeat('a',64),repeat('f',64),'FAILED',NULL),
 (87997,repeat('a',64),repeat('e',64),'READY','{{"groups":[{{"terms":[{{"name":"DifferentDB","kind":"TECHNOLOGY"}}]}}]}}'),
 (88002,repeat('a',64),repeat('f',64),'DUPLICATE',NULL),
 (88001,repeat('a',64),repeat('f',64),'READY','{{"groups":[]}}');
INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd,outcome,estimated_micro_usd)
 SELECT gen_random_uuid(),id,'day:synthetic','month:synthetic',100,status,CASE WHEN status='UNCERTAIN' THEN NULL ELSE 7 END FROM skill_llm_work WHERE source_id<88002;
SET LOCAL ROLE job_agent_page_reader;
SELECT card->>'state',jsonb_array_length(card->'items'),card->'extractionId' IS NULL OR card->'extractionId'='null'::jsonb
 FROM (SELECT public.skill_llm_read({ACTOR},'alex-de',88002,88002,0,20) card)c;
RESET ROLE;
DO $$ DECLARE req jsonb; wrong bigint; BEGIN
 SELECT id INTO wrong FROM skill_llm_work WHERE source_id=87997;
 req:=jsonb_build_object('action','skills_llm_dictionary','profile','alex-de','requestId',gen_random_uuid(),'expectedRevision',(SELECT dictionary_revision FROM skill_llm_settings),
 'payload',jsonb_build_object('vacancyId',88002,'sourceId',88002,'extractionId',wrong::text,'nameKey','differentdb','decision','ACCEPT','targetSkillId',null));
 SET LOCAL ROLE job_agent_feedback_writer;
 BEGIN PERFORM skill_llm_dictionary_write({ACTOR},req);RAISE EXCEPTION 'DIFFERENT_TEXT_ACCEPTED';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;
 RESET ROLE;
END $$;
SELECT count(*) FROM skill_llm_dictionary_events;
ROLLBACK;
""")
        self.assertEqual(['DUPLICATE|0|t','0'],rows)
