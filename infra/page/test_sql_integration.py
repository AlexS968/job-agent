"""Exercise the page projection and reader grants against project migrations."""

import importlib.util
import json
import os
import uuid
from pathlib import Path
import re
import subprocess
import sys
import threading
import tempfile
import time
import types
import unittest

# SQL tests use Docker/PostgreSQL, not the AWS SDK. Keep them runnable with the
# system Python when optional operator dependencies are absent.
try:
    import boto3
    from botocore.exceptions import ClientError
except ModuleNotFoundError:
    sys.modules.setdefault("boto3", types.SimpleNamespace())
    botocore = types.ModuleType("botocore")
    exceptions = types.ModuleType("botocore.exceptions")
    exceptions.ClientError = type("ClientError", (Exception,), {})
    sys.modules.setdefault("botocore", botocore)
    sys.modules.setdefault("botocore.exceptions", exceptions)

# Match the helper imports used by standalone scripts and the other page tests.
# Reuse cached canonical modules rather than replacing another test's dependencies.
sys.path.insert(0, str(Path(__file__).parent))
import prepare_reader as reader
import prepare_feedback as feedback
import prepare_telegram_worker as telegram_worker_prep
sys.path.insert(0, str(Path(__file__).parent.parent / "telegram"))
import telegram_operator

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("page_sql", Path(__file__).parent / "lambda" / "handler.py")
page = importlib.util.module_from_spec(spec)
spec.loader.exec_module(page)


# These fixtures predate Java-backed input projections. Their synthetic revision hashes
# stand for Java output; RuleEvaluationIT verifies the real serialization/hash contract.
FIXTURE_INPUTS = """
INSERT INTO vacancy_evaluation_inputs(vacancy_id, source_item_id, input_fingerprint, original_url)
SELECT DISTINCT ON (v.id) v.id, si.id, e.vacancy_revision, e.original_url
FROM vacancies v JOIN vacancy_sources vs ON vs.vacancy_id=v.id
JOIN source_items si ON si.id=vs.source_item_id
JOIN vacancy_evaluations e ON e.vacancy_id=v.id AND e.source_item_id=si.id
WHERE si.content_digest IS NOT DISTINCT FROM v.content_digest
  AND e.vacancy_revision=v.content_digest
ORDER BY v.id,si.id DESC,e.id DESC ON CONFLICT (vacancy_id) DO NOTHING;
"""

def safe_error(stderr):
    excerpt = re.sub(r"[\x00-\x1f\x7f]", " ", stderr or "")[:800]
    return re.sub(r"(?i)(password|secret|token)\s*[:=]\s*\S+", r"\1=<redacted>", excerpt)


PG_CONNECTION = ["-h", "127.0.0.1", "-p", "5432", "-U", "postgres"]


def startup_connection_failure(stderr):
    message = (stderr or "").lower()
    return any(marker in message for marker in (
        "connection refused", "starting up", "database system is shutting down",
        "server closed the connection unexpectedly"))


def wait_for_database(container, database, run=subprocess.run, pause=time.sleep, now=time.monotonic):
    # The image's initialization server accepts Unix sockets before its restart;
    # only the final TCP listener and a real query establish readiness.
    deadline = now() + 15
    command = ["docker", "exec", container, "psql", "-X", "-qAt", "-v", "ON_ERROR_STOP=1",
               *PG_CONNECTION, "-d", database, "-c", "SELECT 1"]
    detail = "no response"
    while True:
        remaining = deadline - now()
        if remaining <= 0:
            raise AssertionError(f"Isolated PostgreSQL readiness timed out for {database}: {detail}")
        try:
            result = run(command, capture_output=True, text=True, timeout=min(2, remaining))
        except subprocess.TimeoutExpired as error:
            raise AssertionError(f"Isolated PostgreSQL readiness command timed out for {database}") from error
        if result.returncode == 0:
            if result.stdout.strip() != "1":
                raise AssertionError(f"Unexpected PostgreSQL readiness query output for {database}")
            return
        detail = safe_error(result.stderr)
        if not startup_connection_failure(result.stderr):
            raise AssertionError(f"Isolated PostgreSQL readiness failed for {database}: {detail}")
        pause(max(0, min(0.25, deadline - now())))


def postgres_diagnostics(container):
    details = []
    for args in (["inspect", "--format", "{{json .State}}", container], ["logs", "--tail", "20", container]):
        try:
            result = subprocess.run(["docker", *args], capture_output=True, text=True, timeout=2)
            details.append(safe_error(result.stdout + result.stderr))
        except (OSError, subprocess.TimeoutExpired):
            details.append("container diagnostics unavailable")
    return " | ".join(details)


def create_database(container, run=subprocess.run, pause=time.sleep, now=time.monotonic):
    deadline = now() + 10
    command = ["docker", "exec", container, "createdb", *PG_CONNECTION, "job_agent"]
    last_detail = "no response"
    while True:
        remaining = deadline - now()
        if remaining <= 0:
            raise AssertionError(f"Isolated PostgreSQL database creation timed out: {last_detail}")
        try:
            result = run(command, capture_output=True, text=True, timeout=min(2, remaining))
        except subprocess.TimeoutExpired as error:
            stderr = error.stderr.decode(errors="replace") if isinstance(error.stderr, bytes) else error.stderr
            raise AssertionError(f"Isolated PostgreSQL createdb command timed out: {safe_error(stderr)}") from error
        if result.returncode == 0:
            return
        detail = safe_error(result.stderr)
        last_detail = detail
        if not startup_connection_failure(result.stderr) or now() >= deadline:
            raise AssertionError(f"Isolated PostgreSQL database creation failed: {detail}")
        pause(max(0, min(0.25, deadline - now())))


class DatabaseStartupTest(unittest.TestCase):
    def test_helpers_share_canonical_modules_in_discovery_order(self):
        import prepare_reader
        import prepare_feedback
        import upgrade_reader
        self.assertIs(reader, prepare_reader)
        self.assertIs(feedback, prepare_feedback)
        self.assertIs(feedback.base, reader)
        self.assertIs(upgrade_reader.reader, reader)

    def test_transient_restart_error_is_retried(self):
        replies = iter((subprocess.CompletedProcess([], 1, "", "connection to server failed: starting up"),
                        subprocess.CompletedProcess([], 0, "", "")))
        calls = []

        def run(command, **kwargs):
            calls.append((command, kwargs))
            return next(replies)

        create_database("synthetic-container", run=run, pause=lambda _: None)
        self.assertEqual(2, len(calls))
        self.assertEqual("createdb", calls[0][0][3])

    def test_unrelated_error_fails_immediately_with_redacted_stderr(self):
        calls = []

        def run(command, **_kwargs):
            calls.append(command)
            return subprocess.CompletedProcess([], 1, "", "database already exists password=synthetic-secret")

        with self.assertRaisesRegex(AssertionError, "database already exists password=<redacted>"):
            create_database("synthetic-container", run=run)
        self.assertEqual(1, len(calls))

    def test_persistent_connection_error_stops_at_deadline_with_stderr(self):
        elapsed = [0.0]
        calls = []

        def run(command, **_kwargs):
            calls.append(command)
            return subprocess.CompletedProcess([], 1, "", "connection to server failed: starting up")

        def pause(seconds):
            elapsed[0] += seconds

        with self.assertRaisesRegex(AssertionError, "timed out: connection to server failed: starting up"):
            create_database("synthetic-container", run=run, pause=pause, now=lambda: elapsed[0])
        self.assertLessEqual(len(calls), 41)


    def test_temporary_unix_readiness_does_not_admit_migrations(self):
        calls = []
        def run(command, **_kwargs):
            calls.append(command)
            # A socket-only initialization server would report ready. It must not be used.
            if "-h" not in command:
                return subprocess.CompletedProcess(command, 0, "1\n", "")
            if len(calls) == 1:
                return subprocess.CompletedProcess(command, 2, "", "connection refused")
            return subprocess.CompletedProcess(command, 0, "1\n", "")
        wait_for_database("synthetic", "job_agent", run=run, pause=lambda _: None)
        self.assertEqual(2, len(calls))
        for command in calls:
            self.assertEqual("127.0.0.1", command[command.index("-h") + 1])
            self.assertEqual("job_agent", command[command.index("-d") + 1])
            self.assertEqual("SELECT 1", command[-1])

    def test_readiness_rejects_unrelated_errors_and_unexpected_output_immediately(self):
        for reply, message in [(subprocess.CompletedProcess([], 2, "", "password authentication failed password=synthetic-secret"), "password=<redacted>"),
                               (subprocess.CompletedProcess([], 0, "wrong output", ""), "Unexpected")]:
            calls = []
            def run(command, **_kwargs):
                calls.append(command)
                return reply
            with self.assertRaisesRegex(AssertionError, message):
                wait_for_database("synthetic", "job_agent", run=run)
            self.assertEqual(1, len(calls))

    def test_readiness_timeout_is_bounded_and_preserves_last_error(self):
        elapsed = [0.0]
        def run(command, **_kwargs):
            return subprocess.CompletedProcess(command, 2, "", "database system is shutting down")
        def pause(seconds):
            elapsed[0] += seconds
        with self.assertRaisesRegex(AssertionError, "readiness timed out.*shutting down"):
            wait_for_database("synthetic", "job_agent", run=run, pause=pause, now=lambda: elapsed[0])
        self.assertEqual(15, elapsed[0])

    def test_createdb_uses_the_same_final_tcp_listener(self):
        calls = []
        def run(command, **_kwargs):
            calls.append(command)
            return subprocess.CompletedProcess(command, 0, "", "")
        create_database("synthetic", run=run)
        self.assertEqual("127.0.0.1", calls[0][calls[0].index("-h") + 1])
        self.assertEqual("5432", calls[0][calls[0].index("-p") + 1])


class SqlIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.container = f"job-agent-page-it-{cls.__name__.lower()}-{__import__('os').getpid()}"
        pull_option = ["--pull=never"] if os.environ.get("JOB_AGENT_TEST_NO_PULL") == "1" else []
        subprocess.run(["docker", "run", "--rm", "-d", *pull_option, "--name", cls.container,
                        "-e", "POSTGRES_PASSWORD=synthetic-test-only", "postgres:17.11-alpine"],
                       check=True, capture_output=True)
        try:
            wait_for_database(cls.container, "postgres")
            create_database(cls.container)
            wait_for_database(cls.container, "job_agent")
            for migration in sorted((ROOT / "src/main/resources/db/migration").glob("V*.sql"),
                                    key=lambda p: int(p.name.split("__")[0][1:])):
                if int(migration.name.split("__")[0][1:]) <= getattr(cls, "migration_ceiling", float("inf")):
                    cls.sql(migration.read_text())
        except Exception as error:
            diagnostics = postgres_diagnostics(cls.container)
            subprocess.run(["docker", "stop", cls.container], capture_output=True)
            raise AssertionError(f"{error} | {diagnostics}") from error

    @classmethod
    def tearDownClass(cls):
        subprocess.run(["docker", "stop", cls.container], capture_output=True)

    @classmethod
    def sql(cls, statement):
        # Existing fixtures explicitly represent the original owner and reviewed legacy binding.
        statement = statement.replace(":legacy_owner", "'synthetic-owner'").replace(":owner", "'synthetic-owner'")
        result = subprocess.run(["docker", "exec", "-i", cls.container, "psql", "-X", "-q", "-A", "-t",
                                 "-F", "|", "-v", "ON_ERROR_STOP=1", *PG_CONNECTION, "-d", "job_agent"],
                                input=statement, text=True, capture_output=True)
        if result.returncode:
            raise AssertionError(result.stderr[:1000])
        return result.stdout.strip().splitlines()

    @staticmethod
    def skills_api_statement(write=False, **values):
        # Execute the exact exported production statement with synthetic bound parameters.
        statement=page.SKILLS_WRITE_SQL if write else page.SKILLS_READ_SQL
        bindings=dict(issuer='https://cognito-idp.us-east-1.amazonaws.com/synthetic',subject='c1-owner',
                      scope='alex-de',action='inventory',args='{}',legacy_owner='c1-owner')
        bindings.update(values)
        return re.sub(r'(?<!:):([a-z_]+)',lambda match:"'"+str(bindings[match[1]]).replace("'","''")+"'",statement)

    @staticmethod
    def skills_payload(**changes):
        payload=dict(level='GOOD',years=3,version='17',languageLevel=None,qualificationConfirmed=None,
                     evidence='Synthetic owner evidence',dictionaryVersion='dictionary-b-v1',**{'from':[]})
        payload.update(changes)
        return json.dumps(payload)

    def test_skills_website_api_retry_history_and_remap(self):
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138';zero='00000000-0000-0000-0000-000000000000'
        save=self.skills_api_statement(True,request='11111111-1111-4111-8111-111111111111',expected=zero,skill=skill,payload=self.skills_payload())
        history=self.skills_api_statement(action='history',args=json.dumps(dict(skillId=skill)))
        rows=self.sql(self.skills_fixture()+"SET LOCAL ROLE job_agent_feedback_writer;"+save+";"+save+";RESET ROLE;SET LOCAL ROLE job_agent_page_reader;"+history+";RESET ROLE;SELECT count(*) FROM review_feedback;ROLLBACK;")
        first,again,saved=json.loads(rows[0]),json.loads(rows[1]),json.loads(rows[2])
        self.assertTrue(first['saved']);self.assertTrue(again['replayed']);self.assertEqual(first['revision'],again['revision'])
        self.assertEqual(1,len(saved['items']));self.assertEqual('Synthetic owner evidence',saved['items'][0]['payload']['evidence']);self.assertEqual('0',rows[3])
        target='dddddddd-dddd-4ddd-8ddd-000000000001';sibling='dddddddd-dddd-4ddd-8ddd-000000000002'
        # A reviewed split fixture retains the old identity and requires independent target confirmation.
        initial=save+';'
        query=self.skills_api_statement(action='assessment',args=json.dumps(dict(skillId=target)))
        mapped=self.skills_api_statement(True,request='22222222-2222-4222-8222-222222222222',expected='EXPECTED',skill=target,payload=self.skills_payload(level='BASIC',**{'from':[skill]}))
        rows=self.sql(self.skills_fixture()+initial+f"""
UPDATE skill_dictionary SET active=false WHERE id='{skill}';
INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version,lineage)
VALUES('{target}','Split target A','TECHNOLOGY','["Split target A"]',true,'dictionary-b-v1','[{{"from":"{skill}","action":"SPLIT"}}]'),
 ('{sibling}','Split target B','TECHNOLOGY','["Split target B"]',true,'dictionary-b-v1','[{{"from":"{skill}","action":"SPLIT"}}]');
SET LOCAL ROLE job_agent_page_reader;
"""+query+";RESET ROLE;"+"""
DO $$DECLARE result jsonb;statement text;BEGIN
 statement:=$statement$"""+mapped+"""$statement$;
 statement:=replace(statement,'EXPECTED',(SELECT revision::text FROM skill_inventory_heads WHERE namespace='c1-owner'));
 SET LOCAL ROLE job_agent_feedback_writer;
 EXECUTE statement INTO result;
 IF result->'payload'->>'level'<>'BASIC' THEN RAISE EXCEPTION 'confirmed level not preserved';END IF;
END $$;
RESET ROLE;
SELECT count(*) FROM skill_inventory_current;
SELECT count(*) FROM skill_inventory_current WHERE skill_id='"""+sibling+"""';
SELECT count(*) FROM skill_assessments;
ROLLBACK;
""")
        remap=json.loads(rows[1]);self.assertEqual([skill],remap['remapFrom']);self.assertEqual('GOOD',remap['previousAssessments'][0]['assessment']['level'])
        self.assertEqual(['2','0','2'],rows[2:])

        # A true two-input merge exposes conflicting old levels and requires both identities.
        go='79450b9b-d157-46f5-80a5-faa913798458'
        second=self.skills_api_statement(True,request='33333333-3333-4333-8333-333333333333',expected='EXPECTED',skill=go,payload=self.skills_payload(level='EXCELLENT'))
        merged=self.skills_api_statement(True,request='44444444-4444-4444-8444-444444444444',expected='EXPECTED',skill=target,payload=self.skills_payload(level='BASIC',**{'from':sorted([skill,go])}))
        missing=self.skills_api_statement(True,request='55555555-5555-4555-8555-555555555555',expected='EXPECTED',skill=target,payload=self.skills_payload(level='BASIC',**{'from':[skill]}))
        rows=self.sql(self.skills_fixture()+save+";"+"""
DO $$DECLARE revision text;statement text;result text;BEGIN
 SELECT h.revision::text INTO revision FROM skill_inventory_heads h WHERE namespace='c1-owner';
 statement:=replace($query$"""+second+"""$query$,'EXPECTED',revision);
 SET LOCAL ROLE job_agent_feedback_writer;EXECUTE statement INTO result;
END$$;RESET ROLE;
UPDATE skill_dictionary SET active=false WHERE id IN('"""+skill+"','"+go+"""');
INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version,lineage)
VALUES('"""+target+"""','Merged target','TECHNOLOGY','["Merged target"]',true,'dictionary-b-v1',
 '"""+json.dumps([{'from':skill,'action':'MERGE'},{'from':go,'action':'MERGE'}])+"""');
SET LOCAL ROLE job_agent_page_reader;
"""+query+";RESET ROLE;"+"""
DO $$DECLARE revision text;statement text;result text;BEGIN
 SELECT h.revision::text INTO revision FROM skill_inventory_heads h WHERE namespace='c1-owner';
 SET LOCAL ROLE job_agent_feedback_writer;
 statement:=replace($query$"""+missing+"""$query$,'EXPECTED',revision);
 BEGIN EXECUTE statement INTO result;RAISE EXCEPTION 'partial merge accepted';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_EXPLICIT_REMAP_REQUIRED' THEN RAISE;END IF;END;
 statement:=replace($query$"""+merged+"""$query$,'EXPECTED',revision);EXECUTE statement INTO result;
END$$;RESET ROLE;
SELECT count(*) FROM skill_assessments;
SELECT count(*) FROM skill_inventory_current;
ROLLBACK;
""")
        previous=json.loads(rows[1])['previousAssessments']
        self.assertEqual({'GOOD','EXCELLENT'},{item['assessment']['level'] for item in previous})
        self.assertEqual(['3','3'],rows[2:])

    def test_skills_website_api_permissions_and_revocation(self):
        read=self.skills_api_statement()
        save=self.skills_api_statement(True,request='11111111-1111-4111-8111-111111111111',expected='00000000-0000-0000-0000-000000000000',skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138',payload=self.skills_payload())
        # Actual definer functions remain authoritative when the website foundation flag is off.
        checks=[]
        for statement in [self.skills_api_statement(subject='another-owner'),self.skills_api_statement(scope='ALL')]:
            checks.append("BEGIN EXECUTE $checked$"+statement+"$checked$ INTO ignored;RAISE EXCEPTION 'unauthorized read accepted';EXCEPTION WHEN raise_exception THEN IF SQLERRM NOT IN('SKILLS_ACTOR_DENIED','SKILLS_SCOPE_DENIED') THEN RAISE;END IF;END;")
        rows=self.sql(self.skills_fixture()+"""
UPDATE account_profile_grants SET can_decide=false WHERE profile_id='alex-de';
UPDATE account_profile_grants SET expires_at=now()-interval '1 second' WHERE profile_id='alex-at';
SET LOCAL ROLE job_agent_page_reader;
"""+read+";DO $$DECLARE ignored text;BEGIN "+''.join(checks)+"END$$;RESET ROLE;SET LOCAL ROLE job_agent_feedback_writer;DO $$DECLARE ignored text;BEGIN BEGIN EXECUTE $checked$"+save+"$checked$ INTO ignored;RAISE EXCEPTION 'unauthorized write accepted';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;END$$;RESET ROLE;SELECT count(*) FROM skill_assessments;ROLLBACK;")
        self.assertIn('items',json.loads(rows[0]));self.assertEqual('0',rows[1])

    def test_skills_website_api_demand_and_response_bounds(self):
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        dense=self.skills_payload(evidence='技'*170,**{'from':[str(uuid.uuid4()) for _ in range(256)]})
        read=self.skills_api_statement(action='history',args=json.dumps(dict(skillId=skill,limit=20,offset=0)))
        rows=self.sql(self.skills_fixture()+"""
INSERT INTO skill_inventory_heads(namespace) VALUES('c1-owner'),('another-owner');
INSERT INTO skill_assessments(namespace,request_id,request_hash,skill_id,previous_revision,revision,payload,remap_from)
SELECT 'c1-owner',gen_random_uuid(),repeat('a',64),'"""+skill+"""','00000000-0000-0000-0000-000000000000',gen_random_uuid(),
 '"""+dense.replace("'","''")+"""'::jsonb,ARRAY(SELECT value::uuid FROM jsonb_array_elements_text('"""+dense.replace("'","''")+"""'::jsonb->'from')) FROM generate_series(1,20);
INSERT INTO skill_assessments(namespace,request_id,request_hash,skill_id,previous_revision,revision,payload)
VALUES('another-owner',gen_random_uuid(),repeat('b',64),'"""+skill+"""','00000000-0000-0000-0000-000000000000',gen_random_uuid(),'{"level":"EXCELLENT","evidence":"Another owner private note"}');
SET LOCAL ROLE job_agent_page_reader;
"""+read+";ROLLBACK;")
        body=json.loads(rows[0]);self.assertEqual(20,len(body['items']));self.assertNotIn('Another owner',rows[0])
        bounded=page.skills_bounded(body,0);returned=json.loads(bounded['body'])
        self.assertLessEqual(len(bounded['body'].encode()),64000);self.assertEqual(len(returned['items']),returned['nextOffset'])
        self.assertEqual(json.loads(dense),returned['items'][0]['payload']);self.assertEqual(json.loads(dense)['from'],returned['items'][0]['remapFrom'])

    def test_skills_website_api_concurrent_save(self):
        # A disposable DB in the existing local container avoids committing shared-fixture TRUNCATE.
        database='skills_site_'+uuid.uuid4().hex[:12]
        subprocess.run(['docker','exec',self.container,'createdb','-U','postgres',database],check=True,capture_output=True)
        command=['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1','-U','postgres','-d',database]
        def execute(statement,checked=True):
            result=subprocess.run(command,input=statement,text=True,capture_output=True,timeout=30)
            if checked and result.returncode:self.fail(result.stderr[:1000])
            return result
        before_roles=set(self.sql("SELECT rolname FROM pg_roles WHERE rolname IN('job_agent_app','job_agent_page_reader','job_agent_feedback_writer');"))
        try:
            migrations=sorted((ROOT/'src/main/resources/db/migration').glob('V*.sql'),key=lambda p:int(p.name.split('__')[0][1:]))
            execute('\n'.join(p.read_text() for p in migrations))
            execute(self.skills_fixture()+'COMMIT;')
            skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138';zero='00000000-0000-0000-0000-000000000000'
            def race(requests,expected):
                results=[None,None];barrier=threading.Barrier(2)
                def save(index):
                    barrier.wait(timeout=5)
                    statement=self.skills_api_statement(True,request=requests[index],expected=expected,skill=skill,payload=self.skills_payload())
                    results[index]=execute('BEGIN;SET LOCAL ROLE job_agent_feedback_writer;'+statement+';COMMIT;',False)
                threads=[threading.Thread(target=save,args=(i,)) for i in range(2)]
                for thread in threads:thread.start()
                for thread in threads:thread.join(timeout=35)
                self.assertTrue(all(result is not None for result in results))
                return results
            identity=str(uuid.uuid4());replays=race([identity,identity],zero)
            self.assertEqual([0,0],[r.returncode for r in replays]);self.assertEqual('1',execute('SELECT count(*) FROM skill_assessments;').stdout.strip())
            revision=execute("SELECT revision FROM skill_inventory_heads WHERE namespace='c1-owner';").stdout.strip()
            results=race([str(uuid.uuid4()),str(uuid.uuid4())],revision)
            self.assertEqual(1,sum(r.returncode==0 for r in results));self.assertTrue(any('SKILLS_CONFLICT' in r.stderr for r in results))
            self.assertEqual('2',execute('SELECT count(*) FROM skill_assessments;').stdout.strip())
            self.assertEqual('0',execute('SELECT count(*) FROM review_feedback;').stdout.strip())
        finally:
            subprocess.run(['docker','exec',self.container,'dropdb','--force','-U','postgres',database],check=True,capture_output=True)
            for role in sorted({'job_agent_app','job_agent_page_reader','job_agent_feedback_writer'}-before_roles):
                self.sql('DROP ROLE '+role+';')

    def skills_fixture(self):
        # Execute exactly the migration's role-conditional production grant block,
        # since these local roles are created after the migration harness.
        migration = (ROOT / "src/main/resources/db/migration/V50__dictionary_skill_inventory.sql").read_text()
        grants = "DO $grants$" + migration.split("DO $grants$", 1)[1]
        digest=(ROOT/"src/main/resources/db/migration/V53__disabled_skills_digest.sql").read_text()
        grants += "DO $acl$"+digest.split("DO $acl$",1)[1]
        from infra.page import skills_permissions
        current_grants = "\n".join(skills_permissions.APP_GRANTS)
        current_grants += f"GRANT EXECUTE ON FUNCTION {skills_permissions.V2_WRITER_FUNCTION} TO job_agent_feedback_writer;"
        current_grants += f"GRANT EXECUTE ON FUNCTION {skills_permissions.RANK_FUNCTION} TO job_agent_page_reader;"
        grants += "DO $canonical$ BEGIN IF to_regprocedure('public.skills_match_fence(text,uuid)') IS NOT NULL THEN " + current_grants + " END IF; END $canonical$;"
        return self.c1_fixture(isolate_vacancies=True) + self.c1_vacancies() + """
DO $$ DECLARE r text; BEGIN
 FOREACH r IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname=r) THEN EXECUTE format('CREATE ROLE %I NOLOGIN NOINHERIT',r); END IF;
 EXECUTE format('GRANT USAGE ON SCHEMA public TO %I',r);
 END LOOP;
END $$;
""" + grants

    def test_skill_match_upgrade_preserves_prior_rows_and_frequency(self):
        class Legacy(SqlIntegrationTest):
            migration_ceiling = 55
        Legacy.setUpClass()
        self.addCleanup(Legacy.tearDownClass)
        migration=next((ROOT / "src/main/resources/db/migration").glob("V57__*.sql")).read_text()
        actor="'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        zero='00000000-0000-0000-0000-000000000000'
        before=self.skills_fixture()+f"""
SELECT public.skills_inventory_write({actor},'alex-de',gen_random_uuid(),'{zero}','{skill}','{self.skills_payload()}')->>'saved';
CREATE TEMP TABLE saved_legacy AS SELECT to_jsonb(a) previous FROM public.skill_assessments a;
"""
        after=f"""
SELECT count(*) FROM public.skill_assessments a JOIN saved_legacy l ON to_jsonb(a)=l.previous;
SELECT count(*) FROM public.skill_match_events;
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read({actor},'ALL','assessment','{{"skillId":"{skill}"}}')->>'v2Active';
WITH inventory AS(SELECT item,ord FROM jsonb_array_elements(public.skills_read({actor},'ALL','inventory','{{}}')->'items')
 WITH ORDINALITY t(item,ord))
SELECT bool_and(ord=ordered),bool_and(item?'frequencyComplete') FROM
 (SELECT *,row_number() OVER(ORDER BY lower(item->>'name') COLLATE "C",item->>'name',item->>'skillId') ordered FROM inventory) sorted;
SELECT count(*) FROM public.skills_match_order({actor},'alex-de');
ROLLBACK;"""
        self.assertEqual(['true','1','0','false','t|t','0'],Legacy.sql(before+migration+after))

    def match_fixture(self):
        migration = next((ROOT / "src/main/resources/db/migration").glob("V58__*.sql")).read_text()
        runtime = "DO $batch_grants$" + migration.split("DO $batch_grants$",1)[1].split("END $batch_grants$;",1)[0] + "END $batch_grants$;"
        return self.skills_fixture() + runtime + """
INSERT INTO skill_match_accounts(namespace,activated_at) VALUES('c1-owner',now());
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id IN (88001,88002);
"""

    def test_skill_match_truthful_capture_states(self):
        rows=self.sql(self.match_fixture()+"""
DELETE FROM skill_public_requirements WHERE source_id=88001;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001}')->>'state';
RESET ROLE;
UPDATE skill_public_requirements SET status='OVERSIZE' WHERE source_id=88002;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88002}')->>'state';
RESET ROLE;
UPDATE skill_public_requirements SET status='FAILED' WHERE source_id=88002;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88002}')->>'state';
RESET ROLE;
UPDATE skill_public_requirements SET status='READY' WHERE source_id=88002;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88002}')->>'state';
RESET ROLE;
UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88002;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88002}')->>'state';
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88002}')->>'reason';
ROLLBACK;""")
        self.assertEqual(['NO_EVIDENCE','OVERSIZE','FAILED','PENDING','UNAVAILABLE','NOT_ACTIONABLE'],rows)

    def test_skill_match_scoped_dependency_and_classification_confirmation(self):
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        actor="'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        zero='00000000-0000-0000-0000-000000000000'
        classify=dict(action='skills_v2_classify',profile='alex-de',requestId=str(uuid.uuid4()),
                      expectedRevision=zero,skillId=skill,payload=dict(classification='SOFT',dictionaryVersion='dictionary-b-v1'))
        rows=self.sql(self.match_fixture()+f"""
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner','alex-de',source_id,source_revision,'{zero}','v2.0',
 'dictionary-b-v1','{{"extractionVersion":"skill-requirements-v2.2"}}','{{}}','{{"section":"FITS","score":100,"items":[]}}',current_date,
 public.skills_match_dependencies('c1-owner',CASE source_id WHEN 88001 THEN '["{skill}"]'::jsonb ELSE '[]' END)||'{{"overrides":[]}}'::jsonb
 FROM skill_public_requirements;
SET LOCAL ROLE job_agent_feedback_writer;
SELECT skills_match_write({actor},'{json.dumps(classify)}')->>'saved';
RESET ROLE;
SELECT public.skills_match_fresh(c) FROM skill_match_calculations c ORDER BY source_id;
SELECT count(*) FROM skill_match_current;
SELECT count(*) FROM skill_match_events WHERE request->>'action'='skills_v2_classify';
ROLLBACK;""")
        self.assertEqual(['true','f','t','0','1'],rows)

    def test_skill_match_inventory_position_includes_retained_inactive_identity(self):
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        actor="'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        target='00000000-0000-4000-8000-000000000026'
        rows=self.sql(self.skills_fixture()+f"""
SELECT skills_inventory_write({actor},'alex-de',gen_random_uuid(),'00000000-0000-0000-0000-000000000000','{skill}','{self.skills_payload()}')->>'saved';
UPDATE skill_dictionary SET active=false;
INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version)
 SELECT ('00000000-0000-4000-8000-'||lpad(n::text,12,'0'))::uuid,
 'Synthetic skill '||lpad(n::text,2,'0'),'TECHNOLOGY','[]',true,'dictionary-b-v1'
 FROM generate_series(1,32) n;
SET LOCAL ROLE job_agent_page_reader;
SELECT jsonb_array_length(skills_read({actor},'ALL','inventory','{{}}')->'items');
SELECT skills_read({actor},'ALL','inventory','{{"offset":20}}')->>'nextOffset';
SELECT skills_read({actor},'ALL','assessment','{{"skillId":"{target}"}}')->>'position';
SELECT count(*) FROM jsonb_array_elements(skills_read({actor},'ALL','inventory','{{"offset":20}}')->'items') item
 WHERE item->>'skillId'='{target}';
ROLLBACK;""")
        self.assertEqual(['true','20',None,'26','1'],[None if v=='' else v for v in rows])

    def test_skill_match_volume_population_and_query_plans(self):
        source=(ROOT/'src/main/java/com/alexs/jobagent/skills/service/SkillScoreRefresh.java').read_text()
        query=re.search(r'jdbc\.query\("""(.*?)""", extractor,',source,re.S)
        self.assertIsNotNone(query, 'Locate the actual typed work-selection query')
        refresh=query.group(1)
        for value in ["'alex-de'","'c1-owner'","'c1-owner'","'alex-de'","'v2.0'","'c1-owner'","'alex-de'","'{}'","NULL","NULL","'alex-de'","false","false"]:
            refresh=refresh.replace('?',value,1)
        self.assertNotIn('?',refresh,'Bind every typed work-selection parameter')
        rows=self.sql(self.match_fixture()+"""
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 90000+n,88001,'synthetic:volume','volume-'||n,'Synthetic Java role','Germany',repeat('a',64)
 FROM generate_series(1,600)n;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 90000+n,'synthetic:volume','volume-'||n,'synthetic:volume','volume-'||n,
 'https://example.test/volume/'||n,now(),'{}','synthetic-feed-v1','v1',repeat('a',64),repeat('a',64)
 FROM generate_series(1,600)n;
INSERT INTO vacancy_sources SELECT 90000+n,90000+n FROM generate_series(1,600)n;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT 90000+n,90000+n,repeat('a',64),'https://example.test/volume/'||n FROM generate_series(1,600)n;
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id>90000;
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner','alex-de',source_id,source_revision,'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1',jsonb_build_object('extractionVersion','skill-requirements-v2.2','groups',jsonb_build_array(jsonb_build_object('importance','REQUIRED',
 'alternatives',jsonb_build_array(jsonb_build_object('id','78efb7c7-e1dd-4cfe-ae1f-a886914b2138'))))),
 '{}','{"section":"INSUFFICIENT_DATA","coverage":0,"items":[]}',current_date,
 (CASE WHEN source_id%3=0 THEN jsonb_set(public.skills_match_dependencies('c1-owner','["78efb7c7-e1dd-4cfe-ae1f-a886914b2138"]'),
 '{skills,78efb7c7-e1dd-4cfe-ae1f-a886914b2138,assessment}','{"scale":"v2.0","level":0}')
 ELSE public.skills_match_dependencies('c1-owner','["78efb7c7-e1dd-4cfe-ae1f-a886914b2138"]') END)||'{"overrides":[]}'::jsonb
 FROM skill_public_requirements WHERE source_id>90000;
SELECT count(*) FROM skills_match_population('alex-de','c1-owner');
SELECT count(*) FROM telegram_selection('alex-de','c1-owner');
EXPLAIN(ANALYZE,BUFFERS,FORMAT JSON) SELECT * FROM skills_match_ranking('c1-owner','alex-de');
EXPLAIN(ANALYZE,BUFFERS,FORMAT JSON) SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','ALL','priorities','{}');
"""+"EXPLAIN(ANALYZE,BUFFERS,FORMAT JSON) "+refresh+";ROLLBACK;")
        self.assertEqual('602',rows[0])
        self.assertEqual('2',rows[1])
        # Preserve the actual plans and timings outside Git. This is a bounded local check.
        override=os.environ.get('SKILLS_CORRECTION_EVIDENCE')
        directory=Path(override) if override is not None else Path(tempfile.mkdtemp(prefix='job-agent-skills-volume-'))
        directory.mkdir(parents=True,exist_ok=True)
        (directory/'volume-plans.txt').write_text('\n'.join(rows[2:])+'\n')

    def test_skill_match_pending_priorities_and_distinct_profile_union(self):
        dictionary=json.loads((ROOT/'src/main/resources/requirements/dictionary-b-v1.json').read_text())
        ids={e['name']:e['id'] for e in dictionary['entries']}
        java,kotlin,docker=(ids[n] for n in ('Java','Kotlin','Docker'))
        groups=[dict(importance='REQUIRED',alternatives=[dict(id=java,mandatoryAllowed=True)]),
                dict(importance='PREFERRED',alternatives=[dict(id=kotlin,mandatoryAllowed=True)])]
        required=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=groups));deps=json.dumps([java,kotlin])
        actor="'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        def save(skill,level,revision):
            return f"skills_match_write({actor},jsonb_build_object('action','skills_v2_assess','profile','alex-de','requestId',gen_random_uuid(),'expectedRevision',{revision},'skillId','{skill}','payload',jsonb_build_object('scale','v2.0','level',{level},'source','self','classification',null,'fact',null,'dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)))"
        unrelated=save(docker,2,"'00000000-0000-0000-0000-000000000000'")
        relevant=save(java,0,"(SELECT data->>'revision' FROM saved)")
        rows=self.sql(self.match_fixture()+f"""
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner',profile,source_id,source_revision,'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1','{required}','{{}}','{{"section":"INSUFFICIENT_DATA","items":[]}}',current_date,
 public.skills_match_dependencies('c1-owner','{deps}')||'{{"overrides":[]}}'::jsonb
 FROM skill_public_requirements CROSS JOIN unnest(ARRAY['alex-de','alex-at']) profile;
SET LOCAL ROLE job_agent_page_reader;
SELECT jsonb_array_length(skills_read({actor},'ALL','priorities','{{}}')->'items');
SELECT item->>'requiredCount' FROM jsonb_array_elements(skills_read({actor},'ALL','priorities','{{}}')->'items') item WHERE item->>'skillId'='{java}';
SET LOCAL ROLE job_agent_feedback_writer;
CREATE TEMP TABLE saved AS SELECT {unrelated} data;
DO $client$ BEGIN PERFORM set_config('fixture.revision',(SELECT data->>'revision' FROM saved),true); END $client$;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read({actor},'alex-de','card','{{"vacancyId":88001}}')->>'state';
SELECT skills_read({actor},'alex-de','card','{{"vacancyId":88001}}')->>'writeRevision'=current_setting('fixture.revision');
SET LOCAL ROLE job_agent_feedback_writer;
SELECT {relevant}->>'saved';
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read({actor},'alex-de','card','{{"vacancyId":88001}}')->>'state';
SELECT jsonb_array_length(skills_read({actor},'ALL','priorities','{{}}')->'items');
SELECT item->>'preferredCount' FROM jsonb_array_elements(skills_read({actor},'ALL','priorities','{{}}')->'items') item WHERE item->>'skillId'='{kotlin}';
ROLLBACK;""")
        self.assertEqual(['2','2','CURRENT','t','true','PENDING','1','2'],rows)

    def test_skill_match_override_requires_both_profiles_and_invalidates_only_its_source(self):
        actor="'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        groups=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=[dict(importance='REQUIRED',alternatives=[dict(id=skill,mandatoryAllowed=True)])]))
        request=dict(action='skills_v2_override',profile='alex-de',requestId=str(uuid.uuid4()),
          expectedRevision='00000000-0000-0000-0000-000000000000',payload=dict(vacancyId=88001,sourceId=88001,
          identity='IDENTITY',alternative=skill,target=4,importance=None,sourceRevision='a'*64))
        encoded=json.dumps(request)
        call=f"skills_match_write({actor},jsonb_set('{encoded}'::jsonb,'{{payload,identity}}',to_jsonb(current_setting('fixture.identity'))))"
        rows=self.sql(self.match_fixture()+f"""
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner',profile,source_id,source_revision,'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1','{groups}','{{}}','{{"section":"FITS","score":100,"items":[]}}',current_date,
 public.skills_match_dependencies('c1-owner','["{skill}"]')||'{{"overrides":[]}}'::jsonb
 FROM skill_public_requirements CROSS JOIN unnest(ARRAY['alex-de','alex-at']) profile;
SET LOCAL ROLE job_agent_page_reader;
DO $client$ BEGIN PERFORM set_config('fixture.identity',skills_read({actor},'alex-de','card','{{"vacancyId":88001}}')->>'identity',true); END $client$;
RESET ROLE;
UPDATE account_profile_grants SET can_decide=false WHERE profile_id='alex-at';
SET LOCAL ROLE job_agent_feedback_writer;
DO $check$ BEGIN
 BEGIN PERFORM {call};RAISE EXCEPTION 'UNEXPECTED_CROSS_PROFILE_WRITE';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_SCOPE_DENIED' THEN RAISE;END IF;END;
END $check$;
RESET ROLE;
SELECT count(*) FROM skill_match_events;
UPDATE account_profile_grants SET can_decide=true WHERE profile_id='alex-at';
SET LOCAL ROLE job_agent_feedback_writer;
SELECT {call}->>'saved';
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read({actor},'alex-de','card','{{"vacancyId":88001}}')->>'state';
SELECT skills_read({actor},'alex-at','card','{{"vacancyId":88001}}')->>'state';
SELECT skills_read({actor},'alex-de','card','{{"vacancyId":88002}}')->>'state';
ROLLBACK;""")
        self.assertEqual(['0','true','PENDING','PENDING','CURRENT'],rows)

    def test_skill_match_unknown_union_impact_and_telegram_member_order(self):
        dictionary=json.loads((ROOT/'src/main/resources/requirements/dictionary-b-v1.json').read_text())
        ids={e['name']:e['id'] for e in dictionary['entries']}
        graph={88007:['Java','Kotlin'],88001:['Java'],88002:['Kotlin'],88004:['Go'],88005:['Go'],88006:['Go'],88008:['Go']}
        setup=self.match_fixture()+"""
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 88000+n,88001,'himalayas','overlap-'||n,'Synthetic overlap','Germany',repeat('a',64)
 FROM unnest(ARRAY[4,5,6,7,8]) n;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 88000+n,'himalayas','overlap-'||n,'himalayas','overlap-'||n,
 'https://example.test/overlap/'||n,now(),'{"locationRestrictions":["Germany","Austria"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64)
 FROM unnest(ARRAY[4,5,6,7,8])n;
INSERT INTO vacancy_sources SELECT 88000+n,88000+n FROM unnest(ARRAY[4,5,6,7,8])n;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT 88000+n,88000+n,repeat('a',64),'https://example.test/overlap/'||n FROM unnest(ARRAY[4,5,6,7,8])n;
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version)
 SELECT id,content_digest,'Required skills: Go',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2'
 FROM source_items WHERE id IN(88004,88005,88006,88007,88008);
"""
        for source,names in graph.items():
            snapshot=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=[dict(importance='REQUIRED',alternatives=[dict(id=ids[name])]) for name in names]))
            dependencies=json.dumps([ids[name] for name in names])
            setup+=f"""
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 VALUES('c1-owner','alex-de',{source},repeat('a',64),'00000000-0000-0000-0000-000000000000','v2.0','dictionary-b-v1',
 '{snapshot}','{{}}','{{"section":"INSUFFICIENT_DATA","potential":100,"items":[]}}',current_date,
 public.skills_match_dependencies('c1-owner','{dependencies}')||'{{"overrides":[]}}'::jsonb);
"""
        rows=self.sql(setup+"""
SET LOCAL ROLE job_agent_page_reader;
SELECT vacancy_id FROM skills_match_order('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de') ORDER BY ordinal;
RESET ROLE;
INSERT INTO telegram_browse_navigation(account_id,bot_id,chat_id,profile_id) SELECT id,'123',456,'alex-de' FROM agent_accounts WHERE role='OWNER' ON CONFLICT DO NOTHING;
DO $open$ BEGIN PERFORM telegram_list_open((SELECT id FROM agent_accounts WHERE role='OWNER'),'alex-de','c1-owner','ASSESSMENT');END $open$;
SELECT vacancy_id FROM telegram_browse_members ORDER BY ordinal;
ROLLBACK;""")
        self.assertEqual([str(i) for i in [88008,88006,88005,88004,88007,88002,88001,88008,88006,88005,88004,88007]],rows)

    def test_skill_match_legacy_cache_identity_stays_idempotent(self):
        legacy="""
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since)
 VALUES('c1-owner','alex-de',88001,repeat('a',64),'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1','{}','{"legacySnapshot":true}','{"score":75,"legacy":true}',current_date) ON CONFLICT DO NOTHING;
"""
        rows=self.sql(self.match_fixture()+legacy+legacy+"""
SELECT count(*) FROM skill_match_calculations;
SET LOCAL ROLE job_agent_page_reader;
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
RESET ROLE;
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 VALUES('c1-owner','alex-de',88001,repeat('a',64),'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1','{"extractionVersion":"skill-requirements-v2.2"}','{}',jsonb_build_object('score',100,'items','[]'::jsonb,'largestLosses',jsonb_build_array(jsonb_build_object('names',(SELECT jsonb_agg(repeat('x',158)||n::text) FROM generate_series(1,14)n),'points',1))),current_date,
 public.skills_match_dependencies('c1-owner','[]')||'{"overrides":[]}'::jsonb);
SELECT count(*) FROM skill_match_calculations;
SELECT owner_snapshot='{"legacySnapshot":true}'::jsonb AND result='{"score":75,"legacy":true}'::jsonb
 FROM skill_match_calculations WHERE dependencies IS NULL;
SET LOCAL ROLE job_agent_page_reader;
SELECT (summary ? 'largestLosses'),(details ? 'largestLosses'),octet_length(summary::text)<600 FROM
 (SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001}') summary,
 skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}') details) proof;
ROLLBACK;""")
        self.assertEqual(['1','PENDING','2','t','f|t|t'],rows)

    def test_skill_match_rank_uses_full_precision_before_id(self):
        migration = next((ROOT / "src/main/resources/db/migration").glob("V57__*.sql")).read_text()
        grants = "DO $acl$" + migration.split("DO $acl$", 1)[1]
        rows = self.sql(self.skills_fixture() + grants + """
INSERT INTO skill_match_accounts(namespace,activated_at) VALUES('c1-owner',now());
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id IN (88001,88002);
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner','alex-de',source_id,source_revision,'00000000-0000-0000-0000-000000000000','v2.0',
 'dictionary-b-v1','{"extractionVersion":"skill-requirements-v2.2"}','{}',jsonb_build_object('section','FITS','score',
 CASE source_id WHEN 88001 THEN 90.625 ELSE 90.61 END,'coverage',1,'satisfiedPreferred',0),current_date,public.skills_match_dependencies('c1-owner','[]')||'{"overrides":[]}'::jsonb
 FROM skill_public_requirements WHERE source_id IN (88001,88002);
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,
 requirement_snapshot,owner_snapshot,'{"section":"BLOCKERS","score":0}',valid_since,'{"policy":"old","skills":{},"overrides":[]}'
 FROM skill_match_calculations WHERE source_id=88001;
SET LOCAL ROLE job_agent_page_reader;
SELECT vacancy_id FROM skills_match_order('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de')
 ORDER BY ordinal;
ROLLBACK;""")
        self.assertEqual(['88001', '88002'], rows)

    def test_skill_match_v2_confirmation_retry_and_activation(self):
        migration = next((ROOT / "src/main/resources/db/migration").glob("V57__*.sql")).read_text()
        grants = "DO $acl$" + migration.split("DO $acl$", 1)[1]
        issuer = "'https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'"
        skill = '78efb7c7-e1dd-4cfe-ae1f-a886914b2138'
        zero = '00000000-0000-0000-0000-000000000000'
        request = dict(action='skills_v2_assess', profile='alex-de', expectedRevision=zero,
                       requestId=str(uuid.uuid4()), skillId=skill, payload=dict(scale='v2.0', level=3,
                       classification=None, fact=None, source='migration_confirmed',
                       dictionaryVersion='dictionary-b-v1', **{'from': []}))
        save = f"public.skills_match_write({issuer},'{json.dumps(request)}')"
        read = f"public.skills_read({issuer},'alex-de','assessment','{json.dumps({'skillId':skill})}')"
        rows = self.sql(self.skills_fixture() + grants + f"""
SET LOCAL ROLE job_agent_feedback_writer;
SELECT public.skills_inventory_write({issuer},'alex-de',gen_random_uuid(),'{zero}','{skill}','{self.skills_payload()}')->>'saved';
SET LOCAL ROLE job_agent_page_reader;
SELECT {read}->'v2', {read}->>'v2Active';
SET LOCAL ROLE job_agent_feedback_writer;
SELECT {save}->>'replayed';
SELECT {save}->>'replayed';
SET LOCAL ROLE job_agent_page_reader;
SELECT {read}#>>'{{assessment,level}}', {read}#>>'{{v2,level}}', {read}->>'v2Active';
RESET ROLE;
SELECT previous_assessment->>'level' FROM public.skill_match_events;
SET LOCAL ROLE job_agent_feedback_writer;
SELECT public.skills_match_write({issuer},jsonb_build_object('action','skills_v2_activate','profile','ALL',
 'requestId',gen_random_uuid(),'expectedRevision',({save}->>'revision'),'payload','{{"confirm":true}}'::jsonb))->>'saved';
SET LOCAL ROLE job_agent_page_reader;
SELECT {read}->>'v2Active';
SELECT jsonb_array_length(public.skills_read({issuer},'alex-de','history','{{"skillId":"{skill}"}}')->'items');
RESET ROLE;
SELECT count(*) FROM public.skill_assessments;
ROLLBACK""")
        self.assertEqual(['true','null|false','false','true','GOOD|3|false','GOOD','true','true','2','1'],rows)

    def test_skills_inventory_history_remap_and_owner_permissions(self):
        rows=self.sql(self.skills_fixture()+"""
CREATE TEMP TABLE skill_payload AS SELECT jsonb_build_object('level','GOOD','years',3,'version','17',
 'languageLevel',NULL,'qualificationConfirmed',NULL,'evidence','Synthetic owner confirmation','from','[]'::jsonb,
 'dictionaryVersion','dictionary-b-v1') p;
GRANT SELECT ON skill_payload TO job_agent_feedback_writer;
SET LOCAL ROLE job_agent_feedback_writer;
DO $$ DECLARE a jsonb;b jsonb;BEGIN
 a:=public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
 '11111111-1111-4111-8111-111111111111','00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',(SELECT p FROM skill_payload));
 b:=public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
 '11111111-1111-4111-8111-111111111111','00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',(SELECT p FROM skill_payload));
 IF b->>'replayed'<>'true' OR a->>'revision'<>b->>'revision' OR b->'payload'<>(SELECT p FROM skill_payload) THEN RAISE EXCEPTION 'exact retry mismatch';END IF;
 BEGIN
  PERFORM public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
  '11111111-1111-4111-8111-111111111111','00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',(SELECT p||'{"level":"BASIC"}' FROM skill_payload));
  RAISE EXCEPTION 'different payload accepted';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;
 BEGIN PERFORM 1 FROM public.skill_assessments;RAISE EXCEPTION 'writer table access';EXCEPTION WHEN insufficient_privilege THEN NULL;END;
END $$;
RESET ROLE;
SELECT count(*) FROM skill_assessments;
SET LOCAL ROLE job_agent_page_reader;
SELECT jsonb_array_length(public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-at','history',
 '{"skillId":"78efb7c7-e1dd-4cfe-ae1f-a886914b2138"}')->'items');
DO $$BEGIN
 BEGIN PERFORM 1 FROM public.agent_accounts;RAISE EXCEPTION 'reader account access';EXCEPTION WHEN insufficient_privilege THEN NULL;END;
 BEGIN PERFORM public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','another-owner','alex-de','inventory','{}');
 RAISE EXCEPTION 'other owner accepted';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;
END $$;
RESET ROLE;
UPDATE account_profile_grants SET can_decide=false WHERE profile_id='alex-de';
SET LOCAL ROLE job_agent_feedback_writer;
DO $$BEGIN
 BEGIN PERFORM public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
 gen_random_uuid(),'00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',(SELECT p FROM skill_payload));
 RAISE EXCEPTION 'revoked decide accepted';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;
END $$;
RESET ROLE;
-- Simulate a reviewed dictionary merge; no implicit level migration.
INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version,lineage)
VALUES('dddddddd-dddd-4ddd-8ddd-000000000001','Merged Java','TECHNOLOGY','["Merged Java"]',true,'dictionary-b-v1',
 '[{"from":"78efb7c7-e1dd-4cfe-ae1f-a886914b2138","action":"MERGE"}]');
UPDATE account_profile_grants SET can_decide=true WHERE profile_id='alex-de';
SET LOCAL ROLE job_agent_feedback_writer;
DO $$DECLARE revision uuid;payload jsonb;BEGIN
 -- Browser obtains its expected revision and old evidence through skills_read, never direct tables.
 RESET ROLE;
 SELECT h.revision INTO revision FROM skill_inventory_heads h WHERE namespace='c1-owner';
 SELECT p INTO payload FROM skill_payload;
 SET LOCAL ROLE job_agent_feedback_writer;
 BEGIN PERFORM public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
 gen_random_uuid(),revision,'dddddddd-dddd-4ddd-8ddd-000000000001',payload);
 RAISE EXCEPTION 'missing remap accepted';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_EXPLICIT_REMAP_REQUIRED' THEN RAISE;END IF;END;
 PERFORM public.skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',
 gen_random_uuid(),revision,'dddddddd-dddd-4ddd-8ddd-000000000001',payload||'{"from":["78efb7c7-e1dd-4cfe-ae1f-a886914b2138"]}');
END $$;
RESET ROLE;
SELECT count(*) FROM skill_assessments;
SELECT count(*) FROM skill_inventory_current;
ROLLBACK;
""")
        self.assertEqual(['1','1','2','2'], rows)

    def test_skills_demand_profile_union_decisions_and_legacy(self):
        rows=self.sql(self.skills_fixture()+"""
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version)
SELECT id,content_digest,'Required skills: Java',repeat('f',64),'READY','synthetic' FROM source_items WHERE id IN(88001,88002);
INSERT INTO skill_public_facts(source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence)
SELECT id,'78efb7c7-e1dd-4cfe-ae1f-a886914b2138','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2','REQUIRED','REQUIREMENT','{}'
FROM source_items WHERE id IN(88001,88002);
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision)
SELECT gen_random_uuid(),v.id,e.id,e.profile_id,e.profile_version,e.vacancy_revision,'INTERESTED'
FROM vacancies v JOIN vacancy_evaluations e ON e.vacancy_id=v.id WHERE v.id IN(88001,88002);
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','ALL','demand','{}','c1-owner')->>'sample';
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','ALL','demand','{}','c1-owner')->'items'->0->>'interested';
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','demand','{}','c1-owner')->>'sample';
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','ALL','demand','{}','wrong-owner')->>'sample';
RESET ROLE;
UPDATE account_profile_grants SET expires_at=now()-interval '1 second' WHERE profile_id='alex-at';
SET LOCAL ROLE job_agent_page_reader;
DO $$BEGIN BEGIN PERFORM public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','ALL','demand','{}','c1-owner');
 RAISE EXCEPTION 'expired union access';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_SCOPE_DENIED' THEN RAISE;END IF;END;END $$;
ROLLBACK;
""")
        self.assertEqual(['2','2','2','0'],rows)

    def test_skills_public_evidence_versions_and_capture_floor(self):
        rows=self.sql(self.skills_fixture()+"""
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,document,derived_dictionary,derived_strength,derived_constraints)
VALUES(88001,repeat('a',64),'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2','{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2');
INSERT INTO skill_comparisons(namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result)
VALUES('c1-owner','alex-de',88001,'00000000-0000-0000-0000-000000000000','dictionary-b-v1','matching-b-v3','strength-en-de-b-v2','constraints-en-de-b-v2',
 '{"summary":{},"items":[],"additionalRequirementsUnknown":true,"status":"PARTIAL"}');
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
RESET ROLE;
INSERT INTO skill_inventory_heads(namespace,revision) VALUES('c1-owner',gen_random_uuid());
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
RESET ROLE;
DO $$BEGIN
 BEGIN UPDATE skill_public_requirements SET source_text='changed' WHERE source_id=88001;RAISE EXCEPTION 'raw mutated';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_RAW_IMMUTABLE' THEN RAISE;END IF;END;
 BEGIN UPDATE skill_public_requirements SET document='{"changed":true}' WHERE source_id=88001;RAISE EXCEPTION 'document mutated';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_RAW_IMMUTABLE' THEN RAISE;END IF;END;
END $$;
SELECT count(*) FROM skills_refresh_scopes();
SELECT has_function_privilege('job_agent_page_reader','skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)','EXECUTE');
SELECT has_column_privilege('job_agent_app','skill_public_requirements','source_text','UPDATE');
ROLLBACK;
""")
        self.assertEqual(['CURRENT','PENDING','2','f','f'],rows)

    def test_skills_baseline_policy_versions_and_stale_reader(self):
        rows = self.sql(self.skills_fixture() + """
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,document,derived_dictionary,derived_strength,derived_constraints)
VALUES(88001,repeat('a',64),'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v1/rendered-text-b-v1',
 '{"extractionVersion":"dictionary-scanner-b-v1"}','dictionary-b-v1','strength-en-de-b-v1','constraints-en-de-b-v1');
INSERT INTO skill_comparisons(namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result)
VALUES('c1-owner','alex-de',88001,'00000000-0000-0000-0000-000000000000','dictionary-b-v1','matching-b-v1','strength-en-de-b-v1','constraints-en-de-b-v1',
 '{"summary":{"REQUIRED":{"COVERED":1}},"items":[],"additionalRequirementsUnknown":false,"status":"COMPLETE"}');
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}') ? 'summary';
SELECT has_table_privilege(current_user,'skill_public_requirements','SELECT');
RESET ROLE;
SELECT policy_version||'/'||strength_version||'/'||constraint_version FROM skills_config;
SELECT document->>'extractionVersion' FROM skill_public_requirements WHERE source_id=88001;
SELECT policy_version FROM skill_comparisons WHERE source_id=88001;
ROLLBACK;
""")
        self.assertEqual(['STALE', 'f', 'f',
                          'matching-b-v3/strength-en-de-b-v2/constraints-en-de-b-v2',
                          'dictionary-scanner-b-v1', 'matching-b-v1'], rows)

    def comparison_fixture(self):
        return self.skills_fixture()+self.comparison_rows()

    def comparison_rows(self):
        value=json.loads((ROOT/'infra/page/tests/fixtures/comparison.json').read_text())
        value.pop('state');value.pop('sourceId');value.pop('inventoryRevision');value.pop('dictionaryVersion');value.pop('nextOffset');value['status']=value.pop('sourceStatus')
        return """
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,document,derived_dictionary,derived_strength,derived_constraints)
SELECT id,content_digest,'Required skills: Java',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2','{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
FROM source_items WHERE id IN(88001,88002);
INSERT INTO skill_comparisons(namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result)
SELECT 'c1-owner',p,id,'00000000-0000-0000-0000-000000000000','dictionary-b-v1','matching-b-v3','strength-en-de-b-v2','constraints-en-de-b-v2',__COMPARISON__::jsonb
FROM source_items CROSS JOIN(VALUES('alex-de'),('alex-at')) profiles(p) WHERE id IN(88001,88002);
""".replace('__COMPARISON__',"'"+json.dumps(value).replace("'","''")+"'")

    def test_skills_comparison_shared_projection_and_runtime_access(self):
        # Execute the handler's current one-statement list/Skills projection, not
        # the retired comparison attachment query or a copied SQL approximation.
        query, parameters=page.filtered_vacancy_sql(page.browse_filters({}), 'CURRENT',
            ('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner'))
        bindings={p['name']:next(iter(p['value'].values())) for p in parameters}
        bindings.update(profile='alex-de',source='ALL',status='ALL',owner='c1-owner',legacy_owner='',
                        limit=20,offset=0,skills='NORMAL',skills_exact='false',expected_calculation='')
        query=re.sub(r'(?<!:):([a-z_]+)',lambda m:m[0] if m[1] not in bindings else str(bindings[m[1]]) if type(bindings[m[1]]) is int
                     else "'"+str(bindings[m[1]]).replace("'","''")+"'",query)
        # This fixture creates runtime roles after migrations; install the same
        # column/function contracts as the actual reader/feedback operators.
        grants=';'.join(reader.GRANTS)+';GRANT SELECT ('+','.join(feedback.READ_COLUMNS)+') ON public.review_feedback TO job_agent_page_reader;'
        batch=self.sql(self.comparison_fixture()+grants+"SET LOCAL ROLE job_agent_page_reader;"
            +"SELECT jsonb_build_object('vacancy',q.vacancy_id,'comparison',q.comparison::jsonb) FROM ("+query+") q;ROLLBACK;")
        projected={row['vacancy']:row['comparison'] for row in map(json.loads,batch)}
        self.assertEqual({88001,88002},set(projected))
        self.assertEqual('CURRENT',projected[88001]['state'])
        self.assertNotIn('items',projected[88001])
        rows=self.sql(self.comparison_fixture()+"""
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001,"sourceId":88001}')::text;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001,"sourceId":88001,"limit":2}')::text;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-at','card_summary','{"vacancyId":88001}')::text;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001,"sourceId":1}')->>'state';
SELECT has_function_privilege(current_user,'skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)','EXECUTE');
ROLLBACK;
""")
        compact,detail,at=map(json.loads,rows[:3]);self.assertEqual('CURRENT',compact['state']);self.assertNotIn('items',compact)
        self.assertEqual(compact['summary'],detail['summary']);self.assertEqual(compact['summary'],at['summary'])
        self.assertEqual(2,len(detail['items']));self.assertEqual(2,detail['nextOffset']);self.assertTrue(detail['detailsTruncated'])
        self.assertEqual(['CONTEXT_CHANGED','f'],rows[3:])

    def test_skills_comparison_freshness_revocation_and_account_isolation(self):
        rows=self.sql(self.comparison_fixture()+"""
DO $$DECLARE a uuid;BEGIN
 INSERT INTO agent_accounts(role,feedback_namespace) VALUES('TESTER','another-owner') RETURNING id INTO a;
 INSERT INTO account_external_identities(account_id,provider,issuer,subject) VALUES(a,'COGNITO','https://cognito-idp.us-east-1.amazonaws.com/synthetic','another-owner');
 INSERT INTO account_profile_grants(account_id,profile_id,can_browse,can_decide,expires_at) VALUES(a,'alex-de',true,true,now()+interval '1 hour');
END $$;
INSERT INTO skill_inventory_heads(namespace,revision) VALUES('c1-owner',gen_random_uuid());
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001}')->>'state';
RESET ROLE;
DELETE FROM skill_inventory_heads;
UPDATE skill_comparisons SET policy_version='old';
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
RESET ROLE;
UPDATE skill_comparisons SET policy_version='matching-b-v3';
UPDATE skill_public_requirements SET derived_strength='old';
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
DO $$BEGIN BEGIN PERFORM public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','another-owner','alex-de','card_summary','{"vacancyId":88001}');RAISE EXCEPTION 'leak';
EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;END $$;
RESET ROLE;
UPDATE skill_public_requirements SET derived_strength='strength-en-de-b-v2';
UPDATE source_items SET content_digest=repeat('b',64) WHERE id=88001;
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001}')->>'state';
RESET ROLE;
UPDATE account_profile_grants SET can_browse=false,can_decide=false WHERE profile_id='alex-de';
SET LOCAL ROLE job_agent_page_reader;
DO $$BEGIN BEGIN PERFORM public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001}');RAISE EXCEPTION 'revoked leak';
EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_ACTOR_DENIED' THEN RAISE;END IF;END;END $$;
ROLLBACK;
""")
        # Changing the source revision removes matching current capture evidence;
        # the earlier stale-policy check remains distinct from missing evidence.
        self.assertEqual(['PENDING','PENDING','STALE','NO_EVIDENCE'],rows)

    def test_skills_comparison_dense_detail_and_telegram_screen(self):
        rows=self.sql(self.comparison_fixture()+"""
UPDATE skill_comparisons SET result=jsonb_set(result,'{items}',(SELECT jsonb_agg(jsonb_build_object('index',n,'parent',NULL,'name','Java','sourceExcerpt',repeat('😀Пример<&>',30),'constraints','[]'::jsonb,'displayOnly',false,'strength','REQUIRED','outcome','COVERED')) FROM generate_series(0,200)n));
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001,"limit":20}')::text;
RESET ROLE;
-- 1024 small flat nodes fit the existing persisted-cache byte bound; do not enlarge it for this test.
UPDATE skill_comparisons SET result=jsonb_set(result,'{items}',(SELECT jsonb_agg(
 CASE WHEN n%17=0 THEN jsonb_build_object('index',n,'parent',NULL,'operator','AND','childCount',least(16,1023-n),'strength','REQUIRED','outcome','COVERED','displayOnly',false)
 ELSE jsonb_build_object('index',n,'parent',n-n%17,'name','Java','sourceExcerpt','Java','strength','REQUIRED','outcome','COVERED','displayOnly',false) END
 ) FROM generate_series(0,1023)n));
SET LOCAL ROLE job_agent_page_reader;
SELECT public.skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card','{"vacancyId":88001,"offset":1020,"limit":20}')::text;
RESET ROLE;
DO $$BEGIN PERFORM public.telegram_browse_process((SELECT p FROM c1_request)||jsonb_build_object('update_id',90003,'kind','MENU'));END $$;
UPDATE telegram_browse_navigation SET view='CARD',vacancy_id=88001,context_hash=(public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'NORMAL')->>'contextHash'),expanded=true;
SELECT public.telegram_review_screen((SELECT id FROM agent_accounts WHERE feedback_namespace='c1-owner'),
 public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'NORMAL'))::text;
UPDATE account_profile_grants SET can_browse=false,can_decide=false WHERE profile_id='alex-de';
SELECT public.telegram_review_screen((SELECT id FROM agent_accounts WHERE feedback_namespace='c1-owner'),
 jsonb_build_object('reviewContext',jsonb_build_object('source',88001),'sourceFacts','{}'::jsonb,'comparison',jsonb_build_object('state','CURRENT','summary',jsonb_build_object('REQUIRED',jsonb_build_object('COVERED',999))))) #> '{card,comparison}' IS NULL;
ROLLBACK;
""")
        detail,last,screen=map(json.loads,rows[:3]);self.assertEqual('t',rows[3]);self.assertEqual(4,len(last['items']));self.assertIsNone(last['nextOffset']);self.assertLessEqual(len(json.dumps(detail,ensure_ascii=False).encode()),26000)
        self.assertIsNotNone(detail['nextOffset']);self.assertEqual('CARD',screen['view']);self.assertLessEqual(len(json.dumps(screen,ensure_ascii=False).encode()),32000)
        self.assertEqual('CURRENT',screen['card']['comparison']['state'])
        self.assertEqual(detail['summary'],screen['card']['comparison']['summary'])

    def test_review_b03_all_scope_save_cas_retry_and_grants(self):
        save=self.skills_api_statement(True,scope='ALL',request='11111111-1111-4111-8111-111111111111',expected='00000000-0000-0000-0000-000000000000',skill='78efb7c7-e1dd-4cfe-ae1f-a886914b2138',payload=self.skills_payload())
        rows=self.sql(self.skills_fixture()+"SET LOCAL ROLE job_agent_feedback_writer;"+save+";"+save+";RESET ROLE;SELECT count(*) FROM skill_assessments;ROLLBACK;")
        self.assertTrue(json.loads(rows[0])['saved']);self.assertTrue(json.loads(rows[1])['replayed']);self.assertEqual('1',rows[2])
        for change in ("can_decide=false", "revoked_at=statement_timestamp()", "expires_at=statement_timestamp()-interval '1 second'"):
            # Exact production write statement under the runtime role; a failed write rolls back its head/history.
            script=self.skills_fixture()+"UPDATE account_profile_grants SET "+change+" WHERE profile_id='alex-at';SET LOCAL ROLE job_agent_feedback_writer;"
            script+="DO $deny$BEGIN BEGIN PERFORM ("+save+");RAISE EXCEPTION 'unauthorized ALL save';EXCEPTION WHEN raise_exception THEN IF SQLERRM NOT IN('SKILLS_ACTOR_DENIED','SKILLS_SCOPE_DENIED') THEN RAISE;END IF;END;END $deny$;RESET ROLE;SELECT count(*) FROM skill_assessments;ROLLBACK;"
            self.assertEqual(['0'],self.sql(script))
        changed=save.replace('"GOOD"','"BASIC"')
        rows=self.sql(self.skills_fixture()+"SET LOCAL ROLE job_agent_feedback_writer;"+save+";DO $conflict$BEGIN BEGIN PERFORM ("+changed+");RAISE EXCEPTION 'missing conflict';EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_CONFLICT' THEN RAISE;END IF;END;END $conflict$;RESET ROLE;SELECT count(*) FROM skill_assessments;ROLLBACK;")
        self.assertEqual('1',rows[-1])

    def test_review_b04_queue_uncertain_is_not_queued_or_delivered(self):
        rows=self.sql(self.digest_fixture()+"""
UPDATE skills_config SET digest_enabled=true;
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
SELECT public.skills_digest_queued((SELECT(job->>'id')::uuid FROM digest_state),(SELECT(job->>'queue_claim')::uuid FROM digest_state),'UNCERTAIN') IS NULL;
RESET ROLE;
SELECT status,queue_outcome FROM skill_digest_deliveries;
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
SELECT indexdef LIKE '%UNIQUE%' FROM pg_indexes WHERE indexname='agent_accounts_one_owner';
DO $one$BEGIN BEGIN INSERT INTO agent_accounts(role,feedback_namespace) VALUES('OWNER','second-owner');RAISE EXCEPTION 'second owner admitted';
 EXCEPTION WHEN unique_violation THEN NULL;END;END $one$;
SET LOCAL ROLE job_agent_telegram_worker;
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"AMBIGUOUS","message":null}')->>'outcome';
RESET ROLE;
SELECT status,queue_outcome FROM skill_digest_deliveries;
ROLLBACK;
""")
        self.assertEqual(['READY','f','QUEUE_UNCERTAIN|UNCERTAIN','0','t','READY','CLAIMED','ARMED','UNCERTAIN','UNCERTAIN|UNCERTAIN'],rows)

    def test_stored_comparison_receipt_rejects_changed_source_and_evaluation_context(self):
        grants=';'.join('GRANT EXECUTE ON FUNCTION '+f+' TO job_agent_telegram_worker' for f in telegram_worker_prep.FUNCTIONS)+';'
        rows=self.sql(self.c2_fixture()+self.comparison_rows()+"""
DO $$BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_telegram_worker') THEN CREATE ROLE job_agent_telegram_worker NOLOGIN NOINHERIT;END IF;END$$;
GRANT USAGE ON SCHEMA public TO job_agent_telegram_worker;
"""+grants+"""
-- Actual process writes a pending receipt containing the pre-change private comparison.
SELECT pg_temp.c2_click('DETAILS',false);
CREATE TEMP TABLE saved_receipt AS SELECT r.screen,r.fingerprint,(r.screen#>>'{card,vacancyId}')::bigint vacancy,
 (r.screen#>>'{card,reviewContext,source}')::bigint source,r.screen#>>'{card,contextHash}' context
 FROM telegram_browse_receipts r WHERE r.update_id=(SELECT(p->>'update_id')::bigint FROM c2_state);
SELECT screen#>>'{card,comparison,state}' FROM saved_receipt;
SELECT screen#>>'{card,comparison,sourceId}'=source::text FROM saved_receipt;
-- Simulate one later, genuinely changed source and its new evaluation/input; keep the old snapshot immutable.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 88003,'himalayas','stored-new','himalayas','stored-new','https://example.test/changed',statement_timestamp(),'{"locationRestrictions":["Germany","Austria"]}','himalayas-search-v1','v1',repeat('b',64),repeat('b',64);
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT vacancy,88003 FROM saved_receipt;
UPDATE vacancies SET content_digest=repeat('b',64),title='Changed Java Engineer' WHERE id=(SELECT vacancy FROM saved_receipt);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT vacancy,88003,repeat('b',64),'https://example.test/changed' FROM saved_receipt ON CONFLICT(vacancy_id) DO UPDATE SET source_item_id=excluded.source_item_id,input_fingerprint=excluded.input_fingerprint;
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy)
 SELECT e.vacancy_id,88003,repeat('b',64),e.profile_id,e.profile_version,e.criteria_hash,e.policy_version,e.decision,e.preference_rank,e.role_classification,e.reasons,e.unknowns,e.evidence,'https://example.test/changed',e.country_eligibility,e.country_evidence_policy
 FROM vacancy_evaluations e JOIN saved_receipt old ON old.vacancy=e.vacancy_id AND old.source=e.source_item_id;
SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,vacancy,'ALL')->>'contextHash'<>context FROM saved_receipt;
-- The old source comparison can still be valid for its immutable text/current inventory; it must not authorize the changed card.
SELECT skills_comparison_view('c1-owner','alex-de',source)->>'state' FROM saved_receipt;
GRANT SELECT ON c2_state TO job_agent_telegram_worker;
SET LOCAL ROLE job_agent_telegram_worker;
CREATE TEMP TABLE rejected_claim AS SELECT public.telegram_browse_claim((SELECT p FROM c2_state)) result;
SELECT result->>'outcome',result?'screen' FROM rejected_claim;
RESET ROLE;
SELECT r.state,r.screen=old.screen,r.fingerprint=old.fingerprint FROM telegram_browse_receipts r CROSS JOIN saved_receipt old WHERE r.update_id=(SELECT(p->>'update_id')::bigint FROM c2_state);
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','CURRENT','t','t','CURRENT','STALE|f','FAILED_PERMANENT|t|t','0'],rows)

    def test_review_b05_two_sources_website_and_telegram_identity(self):
        query=self.website_query('CURRENT',owner='c1-owner',legacy='')
        website="SELECT comparison_source FROM ("+query+") actual WHERE vacancy_id=88001;"
        sql=self.comparison_fixture()+self.website_grants()+"""
UPDATE vacancy_sources SET vacancy_id=88001 WHERE source_item_id=88002;

UPDATE vacancy_evaluations SET source_item_id=88002 WHERE vacancy_id=88001;
UPDATE source_items SET fetched_at=statement_timestamp()-interval '1 day' WHERE id=88002;
SELECT count(*) FROM vacancy_evaluation_inputs WHERE vacancy_id=88001;
SELECT list_mode FROM public.telegram_selection('alex-de','c1-owner',88001);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(88001,88002,repeat('a',64),'https://example.test/2') ON CONFLICT(vacancy_id) DO UPDATE SET source_item_id=excluded.source_item_id,input_fingerprint=excluded.input_fingerprint;
SET LOCAL ROLE job_agent_page_reader;
"""+website+"""
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001,"sourceId":88002}')->>'sourceId';
RESET ROLE;
SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'NORMAL')#>>'{reviewContext,source}';
UPDATE source_items SET content_digest=repeat('b',64) WHERE id=88002;

UPDATE vacancy_evaluations SET source_item_id=88001 WHERE vacancy_id=88001;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(88001,88001,repeat('a',64),'https://example.test/1') ON CONFLICT(vacancy_id) DO UPDATE SET source_item_id=excluded.source_item_id,input_fingerprint=excluded.input_fingerprint;
SET LOCAL ROLE job_agent_page_reader;
"""+website+"""
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001,"sourceId":88002}')->>'state';
SELECT skills_read('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de','card_summary','{"vacancyId":88001,"sourceId":88001}')->>'sourceId';
RESET ROLE;
SELECT public.telegram_review_card('alex-de','c1-owner',9223372036854775807,NULL,88001,'NORMAL')#>>'{reviewContext,source}';
ROLLBACK;
"""
        self.assertEqual(['0','ASSESSMENT','88002','88002','88002','88001','CONTEXT_CHANGED','88001','88001'],self.sql(sql))

    def digest_fixture(self):
        grants=';'.join('GRANT EXECUTE ON FUNCTION '+f+' TO job_agent_telegram_worker' for f in telegram_worker_prep.FUNCTIONS)+';'
        return self.comparison_fixture()+"""
DO $$BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_telegram_worker') THEN CREATE ROLE job_agent_telegram_worker NOLOGIN NOINHERIT;END IF;END $$;
GRANT USAGE ON SCHEMA public TO job_agent_telegram_worker;
"""+grants+"""
INSERT INTO skill_public_facts(source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence)
SELECT id,'78efb7c7-e1dd-4cfe-ae1f-a886914b2138','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2','REQUIRED','REQUIREMENT','{}'
FROM source_items WHERE id IN(88001,88002);
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision,
 owner_subject,source_item_id,context_version,context_hash,review_context)
SELECT gen_random_uuid(),v.id,(card->'reviewContext'->>'evaluation')::bigint,p.profile_id,
 card->'reviewContext'->>'profileVersion',card->'reviewContext'->>'revision','INTERESTED','c1-owner',
 (card->'reviewContext'->>'source')::bigint,'review-v1',card->>'contextHash',card->'reviewContext'
FROM vacancies v CROSS JOIN evaluation_profiles p
CROSS JOIN LATERAL(SELECT public.telegram_review_card(p.profile_id,'c1-owner',9223372036854775807,NULL,v.id,'NORMAL') card) c
WHERE v.id IN(88001,88002) AND p.profile_version='selection-v1';
CREATE TEMP TABLE digest_state(job jsonb,p jsonb,c jsonb);
INSERT INTO digest_state VALUES(NULL,NULL,NULL);
GRANT SELECT,UPDATE ON digest_state TO job_agent_app,job_agent_telegram_worker;
CREATE FUNCTION pg_temp.digest_prepare() RETURNS text LANGUAGE plpgsql AS $$DECLARE j jsonb;BEGIN
 j:=public.skills_digest_next();UPDATE digest_state SET job=j;
 IF j->>'outcome'='READY' THEN UPDATE digest_state SET p=(j->>'body')::jsonb||jsonb_build_object('bot_id','123'),c=NULL; END IF;
 RETURN j->>'outcome';END $$;
CREATE FUNCTION pg_temp.digest_step(op text,extra jsonb DEFAULT '{}') RETURNS jsonb LANGUAGE plpgsql AS $$DECLARE q jsonb;r jsonb;BEGIN
 SELECT p||extra INTO q FROM digest_state;
 IF op IN('reconcile','complete') THEN q:=q||jsonb_build_object('claim',(SELECT c->>'claim' FROM digest_state));END IF;
 EXECUTE format('SELECT public.telegram_browse_%I($1)',op) INTO r USING q;
 IF op='claim' AND r->>'outcome'='CLAIMED' THEN UPDATE digest_state SET c=r;END IF;
 RETURN r;END $$;
"""

    def test_skills_digest_eligibility_novelty_disabled(self):
        rows=self.sql(self.digest_fixture()+"""
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
SELECT count(*) FROM skill_digest_deliveries;
SELECT count(*),max(observations),max(jsonb_array_length(profiles)) FROM skills_digest_candidates('c1-owner');
UPDATE skill_public_facts SET role='MENTION' WHERE source_id=88001;
SELECT count(*) FROM skills_digest_candidates('c1-owner');
UPDATE skill_public_facts SET role='REQUIREMENT';
UPDATE skill_comparisons SET policy_version='old';
SELECT count(*) FROM skills_digest_candidates('c1-owner');
UPDATE skills_config SET digest_enabled=true;
SELECT count(*) FROM skills_digest_candidates('another-owner');
UPDATE skill_public_facts SET role='MENTION';
UPDATE skill_comparisons SET policy_version='matching-b-v3';
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
SELECT has_any_column_privilege(current_user,'skill_digest_deliveries','SELECT'),has_any_column_privilege(current_user,'skill_digest_deliveries','INSERT');
RESET ROLE;
UPDATE skill_public_facts SET role='REQUIREMENT';
UPDATE skill_comparisons SET policy_version='old';
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
UPDATE skill_comparisons SET policy_version='matching-b-v3';
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
SELECT cardinality(skills),jsonb_array_length(payload->'items') FROM skill_digest_deliveries;
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
-- Recover a lost queue acknowledgement after the operational lease, retaining job/generation.
CREATE TEMP TABLE lost_queue AS SELECT job old FROM digest_state;
UPDATE skill_digest_deliveries SET queue_until=statement_timestamp()-interval '1 second';
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
SELECT job->>'id'=old->>'id',job->>'generation'=old->>'generation',job->>'queue_claim'<>old->>'queue_claim' FROM digest_state,lost_queue;
SELECT outcome FROM skill_digest_queue_attempts WHERE claim=((SELECT old FROM lost_queue)->>'queue_claim')::uuid;
-- A queued wake-up is never a Telegram delivery.
SET LOCAL ROLE job_agent_app;
SELECT public.skills_digest_queued((SELECT(job->>'id')::uuid FROM digest_state),(SELECT(job->>'queue_claim')::uuid FROM digest_state),'CONFIRMED') IS NULL;
RESET ROLE;
SELECT status FROM skill_digest_deliveries;
CREATE TEMP TABLE original_notice AS SELECT epoch FROM skill_digest_notices;
SELECT skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',gen_random_uuid(),'00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',
 '{"level":"GOOD","years":null,"version":null,"languageLevel":null,"qualificationConfirmed":null,"evidence":"Synthetic owner assessment","from":[],"dictionaryVersion":"dictionary-b-v1"}')->>'saved';
UPDATE skill_comparisons SET inventory_revision=(SELECT revision FROM skill_inventory_heads WHERE namespace='c1-owner');
SELECT count(*) FROM skills_digest_candidates('c1-owner');
SELECT skills_inventory_write('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner','alex-de',gen_random_uuid(),(SELECT revision FROM skill_inventory_heads WHERE namespace='c1-owner'),'78efb7c7-e1dd-4cfe-ae1f-a886914b2138',
 '{"level":"NOT_ASSESSED","years":null,"version":null,"languageLevel":null,"qualificationConfirmed":null,"evidence":"","from":[],"dictionaryVersion":"dictionary-b-v1"}')->>'saved';
UPDATE skill_comparisons SET inventory_revision=(SELECT revision FROM skill_inventory_heads WHERE namespace='c1-owner');
SELECT count(*),bool_and(epoch>(SELECT epoch FROM original_notice)) FROM skills_digest_candidates('c1-owner');
ROLLBACK;
""")
        self.assertEqual(['DISABLED','0','1|2|2','0','0','0','EMPTY','f|f','NOT_READY','READY','1|1','0','READY','t|t|t','UNCERTAIN','f','QUEUED','true','0','true','1|t'],rows)

    def test_skills_digest_claim_uncertain_audit_and_exact_completion(self):
        rows=self.sql(self.digest_fixture()+"""
UPDATE skills_config SET digest_enabled=true;
CREATE TEMP TABLE nav_before AS SELECT to_jsonb(n) j FROM telegram_browse_navigation n;
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
SET LOCAL ROLE job_agent_telegram_worker;
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"AMBIGUOUS","message":null}')->>'outcome';
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"AMBIGUOUS","message":null}')->>'outcome';
SELECT has_table_privilege(current_user,'skill_digest_deliveries','SELECT');
SELECT has_function_privilege(current_user,'skills_digest_resolve(uuid,uuid,uuid,text,text,bigint)','EXECUTE');
RESET ROLE;
SELECT count(*) FROM skill_digest_notices WHERE state='HELD';
CREATE TEMP TABLE old_request AS SELECT p||jsonb_build_object('claim',c->>'claim','result','DELIVERED','message',900) p,c->>'claim' claim,job->>'id' id FROM digest_state;
DO $$DECLARE args record;r jsonb;BEGIN
 SELECT * INTO args FROM old_request;
 r:=public.skills_digest_resolve('11111111-1111-4111-8111-111111111111',args.id::uuid,args.claim::uuid,'CONFIRMED_NOT_SENT','synthetic authoritative non-send evidence');
 IF r IS DISTINCT FROM public.skills_digest_resolve('11111111-1111-4111-8111-111111111111',args.id::uuid,args.claim::uuid,'CONFIRMED_NOT_SENT','synthetic authoritative non-send evidence') THEN RAISE EXCEPTION 'resolution replay'; END IF;
 BEGIN PERFORM public.skills_digest_resolve('11111111-1111-4111-8111-111111111111',args.id::uuid,args.claim::uuid,'CONFIRMED_NOT_SENT','changed evidence');RAISE EXCEPTION 'missing conflict';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'SKILLS_DIGEST_RESOLUTION_CONFLICT' THEN RAISE;END IF;END;
END $$;
SELECT count(*) FROM skill_digest_resolutions;
SELECT public.telegram_browse_complete((SELECT p FROM old_request))->>'outcome';
SET LOCAL ROLE job_agent_app;
SELECT pg_temp.digest_prepare();
RESET ROLE;
SET LOCAL ROLE job_agent_telegram_worker;
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"DELIVERED","message":901}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"DELIVERED","message":901}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"DELIVERED","message":902}')->>'outcome';
RESET ROLE;
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
SELECT count(*) FROM skill_digest_send_days;
SELECT public.skills_digest_next()->>'outcome';
-- Simulate only the passage to a later local day, retaining the completed notice.
UPDATE skill_digest_deliveries SET berlin_day=berlin_day-1;
UPDATE skill_digest_send_days SET berlin_day=berlin_day-1;
SELECT public.skills_digest_next()->>'outcome';
SELECT coalesce((SELECT jsonb_agg(to_jsonb(n)) FROM telegram_browse_navigation n),'[]')=
 coalesce((SELECT jsonb_agg(j) FROM nav_before),'[]');
ROLLBACK;
""")
        self.assertEqual(['READY','READY','CLAIMED','BUSY','ARMED','BUSY','UNCERTAIN','UNCERTAIN','UNCERTAIN','f','f','1','1','STALE','READY','CLAIMED','ARMED','SENT','SENT','CONFLICT','1','1','DAILY_LIMIT','EMPTY','t'],rows)

    def test_skills_digest_expiry_revocation_and_runtime_fencing(self):
        rows=self.sql(self.digest_fixture()+"""
UPDATE skills_config SET digest_enabled=true;
SELECT pg_temp.digest_prepare();
SELECT pg_temp.digest_step('claim')->>'outcome';
UPDATE account_profile_grants SET can_browse=false,can_decide=false WHERE profile_id='alex-de';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT count(*) FROM skill_digest_send_days;
SELECT count(*) FROM skill_digest_notices WHERE state='RELEASED';
TRUNCATE skill_digest_deliveries CASCADE;
UPDATE account_profile_grants SET can_browse=true,can_decide=true;
SELECT pg_temp.digest_prepare();
SELECT pg_temp.digest_step('claim')->>'outcome';
CREATE TEMP TABLE prior_claim AS SELECT c->>'claim' old FROM digest_state;
UPDATE skill_digest_deliveries SET claim_until=statement_timestamp()-interval '1 second';
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT(c->>'claim')<>(SELECT old FROM prior_claim) FROM digest_state;
SELECT public.telegram_browse_reconcile((SELECT p||jsonb_build_object('claim',(SELECT old FROM prior_claim),'step','ARM') FROM digest_state))->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
UPDATE skill_digest_deliveries SET claim_until=statement_timestamp()-interval '1 second';
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT count(*) FROM skill_digest_notices WHERE state='HELD';
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
SET LOCAL ROLE job_agent_telegram_worker;
SELECT has_function_privilege(current_user,'skills_digest_next()','EXECUTE');
RESET ROLE;
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public'
 AND has_function_privilege('job_agent_telegram_worker',p.oid,'EXECUTE');
SELECT public.skills_digest_resolve(gen_random_uuid(),(SELECT (job->>'id')::uuid FROM digest_state),
 (SELECT (c->>'claim')::uuid FROM digest_state),'CONFIRMED_DELIVERED','synthetic authoritative delivered evidence',903)->>'resolved';
SELECT status||':'||delivered_message_id FROM skill_digest_deliveries;
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
UPDATE account_profile_grants SET expires_at=statement_timestamp()-interval '1 second';
SELECT count(*) FROM skills_digest_candidates('c1-owner');
SELECT skills_digest_fresh((SELECT (job->>'id')::uuid FROM digest_state));
UPDATE account_profile_grants SET expires_at=NULL;
UPDATE account_external_identities SET state='REVOKED',revoked_at=statement_timestamp() WHERE provider='TELEGRAM';
SELECT skills_digest_fresh((SELECT (job->>'id')::uuid FROM digest_state));
-- Confirmed non-execution may recover; permanent rejection releases the notice without claiming delivery.
UPDATE account_external_identities SET state='ACTIVE',revoked_at=NULL WHERE provider='TELEGRAM';
TRUNCATE skill_digest_deliveries CASCADE;
SELECT pg_temp.digest_prepare();
SET LOCAL ROLE job_agent_telegram_worker;
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"PROVEN_NOT_DELIVERED","message":null}')->>'outcome';
RESET ROLE;
SELECT count(*) FROM skill_digest_send_days;
SET LOCAL ROLE job_agent_telegram_worker;
SELECT pg_temp.digest_step('process')->>'outcome';
SELECT pg_temp.digest_step('claim')->>'outcome';
SELECT pg_temp.digest_step('reconcile','{"step":"ARM"}')->>'outcome';
SELECT pg_temp.digest_step('complete','{"result":"PERMANENT","message":null}')->>'outcome';
RESET ROLE;
SELECT count(*) FROM skill_digest_notices WHERE state='SENT';
SELECT count(*) FROM skill_digest_notices WHERE state='RELEASED';
ROLLBACK;
""")
        self.assertEqual(['READY','CLAIMED','STALE','0','1','READY','CLAIMED','READY','CLAIMED','t','BUSY','ARMED','UNCERTAIN','UNCERTAIN','1','0','f','8','true','SENT:903','1','0','f','f','READY','CLAIMED','ARMED','PENDING','0','READY','CLAIMED','ARMED','FAILED','0','1'],rows)

    def test_skills_digest_concurrent_preparation_and_claim(self):
        before_roles=set(self.sql("SELECT rolname FROM pg_roles WHERE rolname IN('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')"))
        database='digest_race_'+uuid.uuid4().hex[:12]
        def execute(statement):
            return subprocess.run(['docker','exec','-i',self.container,'psql','-X','-q','-At','-v','ON_ERROR_STOP=1','-U','postgres','-d',database],input=statement,text=True,capture_output=True)
        self.sql('CREATE DATABASE '+database)
        try:
            migrations=sorted((ROOT/'src/main/resources/db/migration').glob('V*.sql'),key=lambda p:int(p.name.split('__')[0][1:]))
            setup=execute('\n'.join(p.read_text() for p in migrations));self.assertEqual(0,setup.returncode,setup.stderr[:1000])
            seeded=execute(self.digest_fixture()+"UPDATE skills_config SET digest_enabled=true;COMMIT;");self.assertEqual(0,seeded.returncode,seeded.stderr[:1000])
            def race(statement):
                results=[None,None];barrier=threading.Barrier(2)
                def run(index):barrier.wait();results[index]=execute(statement)
                threads=[threading.Thread(target=run,args=(i,)) for i in range(2)]
                for t in threads:t.start()
                for t in threads:t.join(timeout=30)
                self.assertTrue(all(r is not None for r in results));self.assertTrue(all(r.returncode==0 for r in results),[r.stderr for r in results]);return [json.loads(r.stdout.strip()) for r in results]
            prepared=race('SET ROLE job_agent_app;SELECT public.skills_digest_next()::text;')
            self.assertEqual(['BUSY','READY'],sorted(x['outcome'] for x in prepared))
            chosen=next(x for x in prepared if x['outcome']=='READY');payload=json.loads(chosen['body']);payload['bot_id']='123'
            claims=race("SET ROLE job_agent_telegram_worker;SELECT public.telegram_browse_claim('"+json.dumps(payload)+"'::jsonb)::text;")
            self.assertEqual(['BUSY','CLAIMED'],sorted(x['outcome'] for x in claims));self.assertEqual('1',execute('SELECT count(*) FROM skill_digest_deliveries;').stdout.strip())
        finally:
            self.sql('DROP DATABASE '+database+' WITH(FORCE)')
            for role in sorted({'job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker'}-before_roles):
                self.sql('DROP ROLE '+role)

    def c1_fixture(self, isolate_vacancies=False):
        # Every mutation, including role/ACL changes in these tests, rolls back
        # on session exit even if SQL or a Python assertion fails.
        isolation = ("SET LOCAL client_min_messages = warning;\n"
                     "TRUNCATE public.vacancies, public.source_items, public.employers, "
                     "public.evaluation_profiles RESTART IDENTITY CASCADE;\n"
                     if isolate_vacancies else "")
        return "BEGIN;\n" + isolation + """
TRUNCATE public.telegram_intake_boundary;
DO $$ BEGIN PERFORM public.telegram_start_corrected_intake(); END $$;
DO $$ DECLARE a uuid; BEGIN
 a:=public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-owner');
 PERFORM public.telegram_issue_link(a,'123','OWNER_CONNECT',456,sha256(convert_to('c1-token','UTF8')));
 PERFORM public.telegram_process_update('123',90000,'START_LINK',sha256(convert_to('c1-token','UTF8')),456,456);
END $$;
CREATE TEMP TABLE c1_request AS SELECT jsonb_build_object('v',2,'bot_id','123','update_id',90001,
 'kind','MENU','user_id',456,'private_chat_id',456,
 'received_at',extract(epoch FROM statement_timestamp())::bigint,
 'message_date',extract(epoch FROM statement_timestamp())::bigint) p;
"""

    def c1_sent_menu(self, isolate_vacancies=False):
        return self.c1_fixture(isolate_vacancies=isolate_vacancies) + """
DO $$ BEGIN PERFORM public.telegram_browse_process((SELECT p FROM c1_request)); END $$;
CREATE TEMP TABLE c1_claim AS SELECT public.telegram_browse_claim(p) c FROM c1_request;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p || jsonb_build_object(
 'claim',(SELECT c->>'claim' FROM c1_claim),'result','DELIVERED','delivered_message_id',800) FROM c1_request)); END $$;
CREATE TEMP TABLE c1_callback AS SELECT (p-'message_date') || jsonb_build_object(
 'update_id',90002,'kind','CALLBACK','callback_id','synthetic_callback','message_id',800,
 'action',(SELECT c->'screen'->'actions'->>'PROFILES' FROM c1_claim)) p FROM c1_request;
"""

    def c2_fixture(self, isolate_vacancies=True):
        return self.c1_sent_menu(isolate_vacancies=isolate_vacancies)+self.c1_vacancies()+"""
CREATE TEMP TABLE c2_state AS SELECT p,NULL::jsonb AS result FROM c1_callback;
CREATE FUNCTION pg_temp.c2_click(k text,do_claim boolean DEFAULT true,finish boolean DEFAULT true)
RETURNS text LANGUAGE plpgsql AS $$
DECLARE q jsonb; r jsonb; c jsonb;
BEGIN
 SELECT p INTO q FROM c2_state;
 q:=q||jsonb_build_object('update_id',(q->>'update_id')::bigint+1,
 'callback_id','click_'||((q->>'update_id')::bigint+1)::text,
 'action',(SELECT 'c:'||replace(id::text,'-','') FROM public.telegram_browse_actions WHERE action=k),
 'received_at',extract(epoch FROM statement_timestamp())::bigint);
 r:=public.telegram_browse_process(q);
 UPDATE c2_state SET p=q,result=r;
 IF r->>'outcome'<>'OK' OR NOT do_claim THEN RETURN r->>'outcome'; END IF;
 c:=public.telegram_browse_claim(q);
 UPDATE c2_state SET result=c;
 IF finish AND c->>'outcome'='OK' THEN
   PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',800));
 END IF;
 RETURN c->>'outcome';
END $$;
CREATE FUNCTION pg_temp.c2_menu() RETURNS text LANGUAGE plpgsql AS $$
DECLARE q jsonb; c jsonb;
BEGIN
 SELECT (p-'action'-'callback_id'-'message_id')||jsonb_build_object('kind','MENU',
 'update_id',(p->>'update_id')::bigint+1,'message_date',extract(epoch FROM statement_timestamp())::bigint,
 'received_at',extract(epoch FROM statement_timestamp())::bigint) INTO q FROM c2_state;
 PERFORM public.telegram_browse_process(q);
 c:=public.telegram_browse_claim(q);
 IF c->>'outcome'='OK' THEN PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',800)); END IF;
 -- Keep a callback-shaped request for the next click on the newly sent menu.
 UPDATE c2_state SET p=(q-'message_date')||jsonb_build_object('kind','CALLBACK','callback_id','menu_click','message_id',800,'action','c:'||repeat('a',32)),result=c;
 RETURN c->>'outcome';
END $$;
DO $$ BEGIN PERFORM pg_temp.c2_click('SHOW'); END $$;
"""

    def back_third_card_fixture(self):
        return """
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88000,88001,'himalayas','back-third','Java Engineer 3','Germany',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88000,'himalayas','back-third','himalayas','back-third','https://example.test/3',statement_timestamp(),'{"locationRestrictions":["Germany"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88000,88000);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES(88000,88000,repeat('a',64),'https://example.test/3');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy)
 SELECT 88000,88000,repeat('a',64),profile_id,profile_version,criteria_hash,'rules-himalayas-facts-v1','NEEDS_REVIEW',9,'RESERVE','[]','[]','[]','https://example.test/3','CONFIRMED','country-himalayas-facts-v1' FROM evaluation_profiles WHERE profile_id='alex-de';
DO $$ BEGIN PERFORM pg_temp.c2_click('MENU'); PERFORM pg_temp.c2_click('SHOW'); END $$;
"""

    def test_shared_reasons_concurrent_save(self):
        boundary=self.sql("SELECT row_to_json(b)::text FROM telegram_intake_boundary b;")
        restore="TRUNCATE telegram_intake_boundary;"
        if boundary:
            saved=json.loads(boundary[0]);restore+="INSERT INTO telegram_intake_boundary(started_at,vacancy_ceiling) VALUES ('"+saved['started_at']+"',"+str(saved['vacancy_ceiling'])+");"
        self.addCleanup(lambda:self.sql(restore))
        # Never commit the isolated fixture's TRUNCATE. This case adds only owned rows.
        self.assertEqual(['0'],self.sql("SELECT (SELECT count(*) FROM public.vacancies WHERE id IN (88001,88002))+(SELECT count(*) FROM public.source_items WHERE id IN (88001,88002))+(SELECT count(*) FROM public.employers WHERE id=88001);"))
        boundary_before = self.sql("SELECT row_to_json(b)::text FROM public.telegram_intake_boundary b;")
        restore = "TRUNCATE public.telegram_intake_boundary;"
        if boundary_before:
            b = json.loads(boundary_before[0])
            restore += "INSERT INTO public.telegram_intake_boundary(started_at,vacancy_ceiling) VALUES ('"+b['started_at']+"',"+str(b['vacancy_ceiling'])+");"
        self.addCleanup(lambda: self.sql(restore))
        profiles_before = set(self.sql("SELECT profile_id FROM evaluation_profiles WHERE profile_version='selection-v1';"))
        created_profiles = [x for x in ('alex-de','alex-at') if x not in profiles_before]
        if created_profiles:
            self.addCleanup(lambda: self.sql("DELETE FROM public.evaluation_profiles WHERE profile_version='selection-v1' AND profile_id IN ("+','.join("'"+x+"'" for x in created_profiles)+");"))
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.telegram_browse_receipts WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_browse_actions WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_browse_navigation WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_decision_requests WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.review_feedback WHERE owner_subject='c2-race';
DELETE FROM public.telegram_update_receipts WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_link_audit WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_account_links WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.account_external_identities WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.account_profile_grants WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.agent_accounts WHERE feedback_namespace='c2-race';
DELETE FROM public.vacancy_evaluations WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancy_evaluation_inputs WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancy_sources WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancies WHERE id IN (88001,88002);
DELETE FROM public.source_items WHERE id IN (88001,88002);
DELETE FROM public.employers WHERE id=88001;
"""))
        rows=self.sql(self.c2_fixture(isolate_vacancies=False).replace("'c1-owner'","'c2-race'")+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_SALARY_UNKNOWN'); PERFORM pg_temp.c2_click('REASON_OTHER'); PERFORM pg_temp.c2_click('SAVE_REASONS',false); END $$;
SELECT p::text FROM c2_state;
COMMIT;
""")
        request=json.loads(rows[-1])
        command=['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent']
        gate=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        def close_gate():
            if gate.poll() is None:
                gate.kill();gate.communicate(timeout=5)
            for stream in (gate.stdin,gate.stdout,gate.stderr):
                if stream and not stream.closed:
                    stream.close()
        self.addCleanup(close_gate)
        gate.stdin.write("BEGIN; SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race' FOR UPDATE; SELECT 'GATE';\n");gate.stdin.flush()
        for _ in range(3):
            if gate.stdout.readline().strip()=='GATE':break
        else:self.fail('Save account gate was not acquired')
        statement="SELECT public.telegram_browse_claim('"+json.dumps(request)+"'::jsonb)->>'outcome';"
        results=[None,None]
        def submit(index):results[index]=subprocess.run(command,input=statement,text=True,capture_output=True,timeout=15)
        threads=[threading.Thread(target=submit,args=(i,),daemon=True) for i in range(2)]
        self.addCleanup(lambda:[t.join(timeout=20) for t in threads if t.ident is not None])
        for t in threads:t.start()
        for _ in range(40):
            if self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname='job_agent' AND wait_event_type='Lock' AND query LIKE '%telegram_browse_claim%';")[0]=='2':break
            time.sleep(0.05)
        else:self.fail('Two saves did not reach the held account lock')
        gate.stdin.write('COMMIT;\n');gate.stdin.flush()
        for t in threads:
            t.join(timeout=15);self.assertFalse(t.is_alive())
        for result in results:self.assertEqual(0,result.returncode,safe_error(result.stderr))
        self.assertEqual(['OK','UNCERTAIN'],sorted(r.stdout.strip() for r in results))
        self.assertEqual(['1','SAVED','UNCERTAIN','1|2|1'],self.sql("""
SELECT count(*) FROM public.review_feedback WHERE owner_subject='c2-race';
SELECT state FROM public.telegram_decision_requests WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
SELECT state FROM public.telegram_browse_receipts WHERE pending_request IS NOT NULL AND account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
SELECT list_position,list_total,public.telegram_list_counters(account_id)->>'undecided' FROM public.telegram_browse_navigation WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
"""))

    def test_shared_reasons_toggle_cancel_revision_retry_and_navigation(self):
        allowed=list(page.REASONS['NEED_MORE_INFO'])
        for selected in ([allowed[1]],allowed[:2],allowed):
            with self.subTest(selected=selected):
                toggles=''.join("PERFORM pg_temp.c2_click('REASON_"+x+"');" for x in reversed(selected))
                literal=json.dumps(selected)
                rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); END $$;
SELECT result->'screen'->'actions' ? 'SAVE_REASONS',(SELECT count(*) FROM review_feedback) FROM c2_state;
"""+"DO $$ BEGIN "+toggles+" END $$;"+"""
SELECT result->'screen'->>'view',result->'screen'->'selectedReasons',(SELECT count(*) FROM review_feedback) FROM c2_state;
SELECT pg_temp.c2_click('SAVE_REASONS');
SELECT result->'screen'->>'notice',result->'screen'->'card'->'ownerReasons',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c2_state;
SELECT public.telegram_decision_apply(p,(SELECT pending_request FROM telegram_browse_navigation)) FROM c2_state;
SELECT pg_temp.c2_click('NEXT'); SELECT pg_temp.c2_click('BACK');
SELECT result->'screen'->'card'->'ownerReasons',result->'screen'->'counters'->>'position' FROM c2_state;
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_OTHER'); PERFORM pg_temp.c2_click('SAVE_REASONS'); END $$;
SELECT count(*),public.review_reason_set((array_agg(owner_reason ORDER BY id))[1],(array_agg(owner_reasons ORDER BY id))[1]) FROM review_feedback;
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_SALARY_UNKNOWN'); PERFORM pg_temp.c2_click('CANCEL'); END $$;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
                self.assertEqual(['f|0',f'REASONS|{literal}|0','OK',f'SAVED|{literal}|1','REPLAY','SAVED','OK','OK',f'{literal}|1',f'2|{literal}','2'],rows)

    def test_telegram_start_new_menu_preserves_pending_and_fenced_cleanup(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ DECLARE q jsonb; c jsonb; done jsonb; cleanup jsonb; BEGIN
 PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO');
 PERFORM pg_temp.c2_click('REASON_SALARY_UNKNOWN');
 PERFORM pg_temp.c2_click('REASON_OTHER');
 PERFORM pg_temp.c2_click('SAVE_REASONS',false);
 SELECT p||jsonb_build_object('update_id',940001,'command_message_id',77) INTO q FROM c1_request;
 IF public.telegram_browse_process(q)->>'outcome'<>'OK' THEN RAISE EXCEPTION 'Start not accepted'; END IF;
 IF (SELECT message_id FROM telegram_browse_navigation)<>800 THEN RAISE EXCEPTION 'binding cleared before send'; END IF;
 c:=public.telegram_browse_claim(q);
 IF c->'message_id'<>'null'::jsonb OR c->'screen'->>'recovery'<>'PREPARED' THEN RAISE EXCEPTION 'new-send/pending contract'; END IF;
 IF (SELECT count(*) FROM review_feedback)<>0 THEN RAISE EXCEPTION 'Start saved feedback'; END IF;
 done:=public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',801));
 IF done->>'outcome'<>'SENT' OR (SELECT message_id FROM telegram_browse_navigation)<>801 THEN RAISE EXCEPTION 'new binding not confirmed'; END IF;
 cleanup:=public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','CLEANUP','delivered_message_id',801));
 IF cleanup IS DISTINCT FROM '{"outcome":"CLEANUP","previous_message_id":800,"command_message_id":77}'::jsonb
 THEN RAISE EXCEPTION 'wrong cleanup targets'; END IF;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','CLEANUP','delivered_message_id',801))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'cleanup claimed twice'; END IF;
 IF public.telegram_browse_process(q)->>'outcome'<>'REPLAY' OR public.telegram_browse_claim(q)->>'outcome'<>'SENT'
 THEN RAISE EXCEPTION 'same update authorized another send'; END IF;
END $$;
SELECT count(*) FROM review_feedback;
SELECT state,reasons FROM telegram_decision_requests WHERE state='PREPARED';
SELECT message_id,previous_message_id,cleanup_claimed,attempts FROM telegram_browse_receipts WHERE update_id=940001;
ROLLBACK;
""")
        self.assertEqual(['0','PREPARED|["SALARY_UNKNOWN", "OTHER"]','801|800|t|1'],rows)

    def test_telegram_start_failures_keep_binding_and_do_not_replay_send(self):
        for result,outcome in [('AMBIGUOUS','UNCERTAIN'),('PROVEN_NOT_DELIVERED','FAILED_PERMANENT'),('PERMANENT','FAILED_PERMANENT')]:
            with self.subTest(result=result):
                rows=self.sql(self.c2_fixture()+"""
DO $$ DECLARE q jsonb; c jsonb; BEGIN
 SELECT p||jsonb_build_object('update_id',940002,'command_message_id',77) INTO q FROM c1_request;
 PERFORM public.telegram_browse_process(q);c:=public.telegram_browse_claim(q);
 IF c->'message_id'<>'null'::jsonb THEN RAISE EXCEPTION 'Start tried old edit'; END IF;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','/*RESULT*/'))->>'outcome'<>'/*OUTCOME*/'
 THEN RAISE EXCEPTION 'wrong terminal result'; END IF;
 IF (SELECT message_id FROM telegram_browse_navigation)<>800 THEN RAISE EXCEPTION 'old binding lost'; END IF;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','CLEANUP','delivered_message_id',801))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'cleanup after unconfirmed completion'; END IF;
 IF public.telegram_browse_process(q)->>'outcome'<>'REPLAY' OR public.telegram_browse_claim(q)->>'outcome'<>'/*OUTCOME*/'
 THEN RAISE EXCEPTION 'redelivery authorized resend'; END IF;
 q:=q||jsonb_build_object('update_id',940003);
 PERFORM public.telegram_browse_process(q);c:=public.telegram_browse_claim(q);
 IF c->>'outcome'<>'OK' OR c->'message_id'<>'null'::jsonb THEN RAISE EXCEPTION 'fresh Start cannot recover'; END IF;
END $$;
SELECT message_id FROM telegram_browse_navigation;
SELECT cleanup_claimed,attempts FROM telegram_browse_receipts WHERE update_id=940002;
ROLLBACK;
""".replace('/*RESULT*/',result).replace('/*OUTCOME*/',outcome))
                self.assertEqual(['800','f|1'],rows)

    def test_telegram_start_late_completion_and_cleanup_preserve_new_generation(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ DECLARE a jsonb; b jsonb; ca jsonb; cb jsonb; BEGIN
 SELECT p||jsonb_build_object('update_id',940004,'command_message_id',77) INTO a FROM c1_request;
 PERFORM public.telegram_browse_process(a);ca:=public.telegram_browse_claim(a);
 b:=a||jsonb_build_object('update_id',940005,'command_message_id',78);
 PERFORM public.telegram_browse_process(b);cb:=public.telegram_browse_claim(b);
 IF public.telegram_browse_complete(a||jsonb_build_object('claim',ca->>'claim','result','DELIVERED','delivered_message_id',801))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'late completion overwrote generation'; END IF;
 PERFORM public.telegram_browse_complete(b||jsonb_build_object('claim',cb->>'claim','result','DELIVERED','delivered_message_id',802));
 IF public.telegram_browse_complete(a||jsonb_build_object('claim',ca->>'claim','result','CLEANUP','delivered_message_id',801))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'late cleanup authorized'; END IF;
 -- A completed Start may also become stale before its cleanup authorization.
 a:=b;ca:=cb;b:=b||jsonb_build_object('update_id',940006,'command_message_id',79);
 PERFORM public.telegram_browse_process(b);cb:=public.telegram_browse_claim(b);
 IF public.telegram_browse_complete(a||jsonb_build_object('claim',ca->>'claim','result','CLEANUP','delivered_message_id',802))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'old cleanup could affect a newer working screen'; END IF;
 PERFORM public.telegram_browse_complete(b||jsonb_build_object('claim',cb->>'claim','result','DELIVERED','delivered_message_id',803));
 IF public.telegram_browse_complete(b||jsonb_build_object('claim',cb->>'claim','result','CLEANUP','delivered_message_id',803))
 IS DISTINCT FROM '{"outcome":"CLEANUP","previous_message_id":802,"command_message_id":79}'::jsonb
 THEN RAISE EXCEPTION 'cleanup must exclude new bound message'; END IF;
END $$;
SELECT message_id FROM telegram_browse_navigation;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['803','0'],rows)

    def test_telegram_start_cleanup_runtime_acl_and_current_id_guard(self):
        role='start_worker_'+uuid.uuid4().hex[:12]
        grant=';'.join(f'GRANT EXECUTE ON FUNCTION {name} TO {role}' for name in telegram_worker_prep.FUNCTIONS)+';'
        rows=self.sql(self.c2_fixture()+f'CREATE ROLE {role} NOLOGIN NOINHERIT;GRANT USAGE ON SCHEMA public TO {role};'+grant+"""
CREATE TEMP TABLE start_request AS SELECT p||jsonb_build_object('update_id',940007,'command_message_id',801) p FROM c1_request;
"""+f'GRANT SELECT ON start_request TO {role};SET LOCAL ROLE {role};'+"""
DO $$ DECLARE q jsonb; c jsonb; BEGIN
 SELECT p INTO q FROM start_request;
 PERFORM public.telegram_browse_process(q);c:=public.telegram_browse_claim(q);
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',801));
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','CLEANUP','delivered_message_id',801))
 IS DISTINCT FROM '{"outcome":"CLEANUP","previous_message_id":800,"command_message_id":null}'::jsonb
 THEN RAISE EXCEPTION 'cleanup exposes current message'; END IF;
 BEGIN
  PERFORM 1 FROM public.telegram_browse_receipts;
  RAISE EXCEPTION 'runtime gained direct access';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
RESET ROLE;
SELECT message_id FROM telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['801'],rows)

    def test_telegram_working_message_reuse_pending_and_command_identity(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ DECLARE k text; q jsonb; c jsonb; BEGIN
 FOREACH k IN ARRAY ARRAY['DETAILS','COLLAPSE','CHOOSE_NEED_MORE_INFO','REASON_SALARY_UNKNOWN',
   'REASON_OTHER','SAVE_REASONS','MENU'] LOOP
  IF pg_temp.c2_click(k)<>'OK' OR (SELECT result->>'message_id' FROM c2_state)<>'800'
  THEN RAISE EXCEPTION 'working message changed at %',k; END IF;
 END LOOP;
 FOREACH k IN ARRAY ARRAY['MENU','MENU','HELP','MENU'] LOOP
  SELECT p||jsonb_build_object('update_id',910000+(CASE k WHEN 'HELP' THEN 5 ELSE 1 END)) INTO q FROM c1_request;
  -- Every explicit command gets a fresh update, including repeated Menu.
  q:=q||jsonb_build_object('kind',k,'update_id',(SELECT max(update_id)+1 FROM telegram_browse_receipts),
                         'command_message_id',77);
  IF public.telegram_browse_process(q)->>'outcome'<>'OK' THEN RAISE EXCEPTION 'command not processed'; END IF;
  c:=public.telegram_browse_claim(q);
  IF (k='MENU' AND c->'message_id'<>'null'::jsonb) OR (k='HELP' AND c->>'message_id'<>'800') THEN RAISE EXCEPTION 'command target contract'; END IF;
  IF k='MENU' AND c->'screen'->>'recovery'<>'SAVED' THEN RAISE EXCEPTION 'lost saved recovery'; END IF;
  PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',800));
  IF public.telegram_browse_process(q)->>'outcome'<>'REPLAY' THEN RAISE EXCEPTION 'not replay'; END IF;
  IF public.telegram_browse_claim(q)->>'outcome'<>'SENT' THEN RAISE EXCEPTION 'replay authorized delivery'; END IF;
  IF public.telegram_browse_process(q||jsonb_build_object('command_message_id',78))->>'outcome'<>'CONFLICT'
   THEN RAISE EXCEPTION 'command identity not sealed'; END IF;
 END LOOP;
END $$;
SELECT count(*),max(owner_reasons::text) FROM review_feedback;
SELECT message_id FROM telegram_browse_navigation;
SELECT public.telegram_browse_fingerprint(p) IS NOT NULL,
 public.telegram_browse_fingerprint(p||'{"command_message_id":true}'::jsonb) IS NULL,
 public.telegram_browse_fingerprint(p||'{"command_message_id":null}'::jsonb) IS NULL
FROM c1_request;
ROLLBACK;
""")
        self.assertEqual(['1|["SALARY_UNKNOWN", "OTHER"]','800','t|t|t'],rows)

    def test_telegram_working_message_uncertain_and_replacement_fencing(self):
        rows=self.sql(self.c1_fixture()+"""
DO $$ DECLARE q jsonb; c jsonb; old_q jsonb; old_c jsonb; new_c jsonb; BEGIN
 SELECT p INTO q FROM c1_request;
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 IF c->'message_id'<>'null'::jsonb THEN RAISE EXCEPTION 'first send bound'; END IF;
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','AMBIGUOUS'));
 IF public.telegram_browse_process(q)->>'outcome'<>'REPLAY' OR public.telegram_browse_claim(q)->>'outcome'<>'UNCERTAIN'
 THEN RAISE EXCEPTION 'uncertain initial send replayed'; END IF;
 old_q:=q; old_c:=c;
 q:=q||jsonb_build_object('update_id',920001,'command_message_id',77);
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 IF c->'message_id'<>'null'::jsonb THEN RAISE EXCEPTION 'fresh send has no confirmed target'; END IF;
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','DELIVERED','delivered_message_id',801));
 IF public.telegram_browse_complete(old_q||jsonb_build_object('claim',old_c->>'claim','result','DELIVERED','delivered_message_id',999))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'late completion accepted'; END IF;
 q:=q||jsonb_build_object('update_id',920002,'kind','HELP');
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 IF c->>'message_id'<>'801' THEN RAISE EXCEPTION 'edit target lost'; END IF;
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','AMBIGUOUS'));
 IF (SELECT message_id FROM telegram_browse_navigation)<>801 THEN RAISE EXCEPTION 'uncertain edit cleared binding'; END IF;
 q:=q||jsonb_build_object('update_id',920003);
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 IF c->>'message_id'<>'801' THEN RAISE EXCEPTION 'Help must edit known ID'; END IF;
 old_c:=c;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','UNUSABLE'))->>'outcome'<>'PENDING'
 THEN RAISE EXCEPTION 'replacement not authorized'; END IF;
 new_c:=public.telegram_browse_claim(q);
 IF new_c->'message_id'<>'null'::jsonb OR new_c->>'claim'=old_c->>'claim' THEN RAISE EXCEPTION 'replacement unfenced'; END IF;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',old_c->>'claim','result','DELIVERED','delivered_message_id',801))->>'outcome'<>'STALE'
 THEN RAISE EXCEPTION 'old edit claim overwrote replacement'; END IF;
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',new_c->>'claim','result','DELIVERED','delivered_message_id',802));
 IF public.telegram_browse_claim(q)->>'outcome'<>'SENT' THEN RAISE EXCEPTION 'replacement repeated'; END IF;
END $$;
SELECT message_id FROM telegram_browse_navigation;
SELECT count(*) FROM telegram_browse_receipts WHERE replacement_used;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['802','1','0'],rows)

    def test_telegram_working_message_replacement_is_single_attempt_and_authorized(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ DECLARE q jsonb; c jsonb; BEGIN
 SELECT p||jsonb_build_object('update_id',930001,'command_message_id',77,'kind','HELP') INTO q FROM c1_request;
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 -- A definitive failure after the third edit still permits one replacement.
 UPDATE telegram_browse_receipts SET attempts=3 WHERE update_id=930001;
 PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','UNUSABLE'));
 c:=public.telegram_browse_claim(q);
 IF c->>'outcome'<>'OK' OR c->'message_id'<>'null'::jsonb THEN RAISE EXCEPTION 'replacement refused'; END IF;
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','PROVEN_NOT_DELIVERED'))->>'outcome'<>'FAILED_PERMANENT'
 THEN RAISE EXCEPTION 'replacement send was retryable'; END IF;
 IF public.telegram_browse_claim(q)->>'outcome'<>'FAILED_PERMANENT' THEN RAISE EXCEPTION 'extra replacement'; END IF;
 UPDATE telegram_browse_navigation SET message_id=800;
 q:=q||jsonb_build_object('update_id',930002);
 PERFORM public.telegram_browse_process(q); c:=public.telegram_browse_claim(q);
 UPDATE agent_accounts SET state='SUSPENDED';
 IF public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','UNUSABLE'))->>'outcome'<>'INVALID'
 THEN RAISE EXCEPTION 'revoked replacement authorized'; END IF;
END $$;
SELECT attempts FROM telegram_browse_receipts WHERE update_id=930001;
ROLLBACK;
""")
        self.assertEqual(['4'],rows)

    def test_shared_reasons_history_reader_owner_and_legacy(self):
        def bind(statement, **values):
            for key in sorted(values, key=len, reverse=True):
                value = values[key]
                literal = str(value) if isinstance(value, int) else "'" + value.replace("'", "''") + "'"
                statement = statement.replace(':' + key, literal)
            return statement

        inserts = ''
        for owner in ('c1-owner', 'another-owner'):
            inserts += bind(page.INSERT_FEEDBACK_SET_SQL, request=str(uuid.uuid4()),
                profile='alex-de', vacancy=88002, decision='NEED_MORE_INFO', reason='SALARY_UNKNOWN',
                selected_reasons='["SALARY_UNKNOWN","OTHER"]', owner=owner,
                context_hash='CONTEXT_HASH') + ';'
        inserts = inserts.replace("'CONTEXT_HASH'", '(SELECT context_hash FROM telegram_browse_navigation)')
        grants = ';'.join(reader.GRANTS) + ';GRANT SELECT (' + ','.join(feedback.READ_COLUMNS) + ') ON public.review_feedback TO job_agent_page_reader;'
        query = page.FEEDBACK_HISTORY_SQL
        def history(legacy='', **overrides):
            values = dict(owner='c1-owner', legacy_owner=legacy, profile='alex-de',
                          vacancy=88002, before=9223372036854775807)
            values.update(overrides)
            return bind(query, **values) + ';'
        rows = self.sql(self.c2_fixture() + inserts + """
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,
 vacancy_revision,owner_decision)
SELECT gen_random_uuid(),88002,e.id,'alex-de',e.profile_version,e.vacancy_revision,'INTERESTED'
FROM vacancy_evaluations e WHERE e.vacancy_id=88002 AND e.profile_id='alex-de' LIMIT 1;
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
  CREATE ROLE job_agent_page_reader;
 END IF;
END $$;
""" + grants + """
SET LOCAL ROLE job_agent_page_reader;
SELECT has_table_privilege(current_user,'public.agent_accounts','SELECT');
DO $$ BEGIN
 BEGIN
  PERFORM 1 FROM public.agent_accounts;
  RAISE EXCEPTION 'reader unexpectedly accessed accounts';
 EXCEPTION WHEN insufficient_privilege THEN NULL;
 END;
END $$;
SELECT 'DENIED';
""" + history() + "SELECT 'ALLOWED';" + history('c1-owner') +
            "SELECT 'WRONG_BINDING';" + history('another-owner') +
            "SELECT 'SCOPED';" + history('c1-owner', profile='alex-at') +
            history('c1-owner', vacancy=88001) + history('c1-owner', before=1) + 'ROLLBACK;')
        self.assertEqual('f', rows[0])
        denied = rows[rows.index('DENIED')+1:rows.index('ALLOWED')]
        allowed = rows[rows.index('ALLOWED')+1:rows.index('WRONG_BINDING')]
        wrong = rows[rows.index('WRONG_BINDING')+1:rows.index('SCOPED')]
        self.assertEqual(1, len(denied))
        self.assertEqual('["SALARY_UNKNOWN", "OTHER"]', denied[0].split('|')[3])
        self.assertEqual(2, len(allowed))
        self.assertEqual('INTERESTED', allowed[0].split('|')[1])
        self.assertEqual(denied, allowed[1:])
        self.assertGreater(int(allowed[0].split('|')[0]), int(allowed[1].split('|')[0]))
        self.assertEqual(denied, wrong)
        self.assertEqual([], rows[rows.index('SCOPED')+1:])

    def test_shared_reasons_website_sql_roundtrip_and_legacy(self):
        stmt=page.INSERT_FEEDBACK_SET_SQL
        values={'request':"'00000000-0000-4000-8000-000000000045'",'profile':"'alex-de'",'vacancy':'88002',
                'decision':"'NEED_MORE_INFO'",'reason':"'WORK_COUNTRY_UNCONFIRMED'",'selected_reasons':"'[\"WORK_COUNTRY_UNCONFIRMED\",\"SALARY_UNKNOWN\"]'",'owner':"'c1-owner'",'context_hash':'(SELECT context_hash FROM telegram_browse_navigation)'}
        for key in sorted(values,key=len,reverse=True):stmt=stmt.replace(':'+key,values[key])
        lookup=page.READ_FEEDBACK_SQL.replace(':request',values['request']).replace(':owner',values['owner'])
        rows=self.sql(self.c2_fixture()+stmt+';'+stmt+';'+"""
SELECT count(*) FROM review_feedback;
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL')->'ownerReasons';
"""+lookup+""";
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_REMOTE_POLICY_UNKNOWN'); PERFORM pg_temp.c2_click('REASON_OTHER'); PERFORM pg_temp.c2_click('SAVE_REASONS'); END $$;
SELECT owner_reasons FROM review_feedback ORDER BY id;
-- A historical/prepared scalar request keeps its original identity and singleton semantics.
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); END $$;
UPDATE telegram_decision_requests SET reasons=NULL,reason='SALARY_UNKNOWN',state='PREPARED' WHERE state='CHOOSING';
SELECT public.telegram_decision_apply(p,(SELECT pending_request FROM telegram_browse_navigation)) FROM c2_state;
SELECT public.review_reason_set(reason,reasons),reasons IS NULL FROM telegram_decision_requests WHERE request_id=(SELECT pending_request FROM telegram_browse_navigation);
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual('1',rows[0]);self.assertEqual('["WORK_COUNTRY_UNCONFIRMED", "SALARY_UNKNOWN"]',rows[1])
        self.assertEqual('["WORK_COUNTRY_UNCONFIRMED", "SALARY_UNKNOWN"]',rows[2].split('|')[-1])
        self.assertEqual(['["WORK_COUNTRY_UNCONFIRMED", "SALARY_UNKNOWN"]','["REMOTE_POLICY_UNKNOWN", "OTHER"]','SAVED','["SALARY_UNKNOWN"]|t','3'],rows[3:])

    def test_shared_reasons_constraints_and_failed_write_recovery(self):
        invalid=[[],['OTHER','OTHER'],['OTHER','SALARY_UNKNOWN'],['TECH_STACK'],[None],['other']]
        for reasons in invalid:
            value=json.dumps(reasons)
            self.assertEqual(['f'],self.sql("SELECT public.review_reasons_valid('NEED_MORE_INFO','OTHER','"+value+"'::jsonb);"))
            # Exercise the table constraint, not just its pure validation helper.
            rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN
 BEGIN
  INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_decision,owner_reason,owner_reasons,
   evaluation_id,profile_version,vacancy_revision,owner_subject,source_item_id,context_version,context_hash,review_context)
  SELECT gen_random_uuid(),88002,'alex-de','NEED_MORE_INFO','OTHER',/*invalid*/,
   (c->'reviewContext'->>'evaluation')::bigint,c->'reviewContext'->>'profileVersion',
   c->'reviewContext'->>'revision',c->'reviewContext'->>'owner',(c->'reviewContext'->>'source')::bigint,
   'review-v1',c->>'contextHash',c->'reviewContext'
  FROM public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') c;
  RAISE EXCEPTION 'invalid reason set was inserted';
 EXCEPTION WHEN check_violation THEN NULL;
 END;
END $$;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""".replace('/*invalid*/',"'"+value+"'::jsonb"))
            self.assertEqual(['0'],rows)

        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_SALARY_UNKNOWN'); PERFORM pg_temp.c2_click('REASON_OTHER'); PERFORM pg_temp.c2_click('SAVE_REASONS',false); END $$;
CREATE FUNCTION pg_temp.reject_multi_save() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE SQLSTATE 'P1234'; END $$;
CREATE TRIGGER reject_multi_save BEFORE INSERT ON review_feedback FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_multi_save();
DO $$ BEGIN BEGIN PERFORM public.telegram_browse_claim((SELECT p FROM c2_state)); RAISE EXCEPTION 'expected failure'; EXCEPTION WHEN SQLSTATE 'P1234' THEN NULL; END; END $$;
SELECT state,reasons,(SELECT count(*) FROM review_feedback) FROM telegram_decision_requests;
DO $$ BEGIN BEGIN UPDATE telegram_decision_requests SET reasons='["OTHER"]',reason='OTHER'; RAISE SQLSTATE 'P1234'; EXCEPTION WHEN raise_exception THEN NULL; END; END $$;
SELECT reasons FROM telegram_decision_requests;
DROP TRIGGER reject_multi_save ON review_feedback;
SELECT c->>'outcome',c->'screen'->>'notice' FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
SELECT count(*),min(owner_reasons::text) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['PREPARED|["SALARY_UNKNOWN", "OTHER"]|0','["SALARY_UNKNOWN", "OTHER"]','OK|SAVED','1|["SALARY_UNKNOWN", "OTHER"]'],rows)

    def test_shared_reasons_account_insert_guards(self):
        script = ["""
BEGIN;
TRUNCATE account_profile_grants,account_external_identities,agent_accounts RESTART IDENTITY CASCADE;
TRUNCATE vacancies,source_items,employers,evaluation_profiles RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name)
 VALUES('synthetic','account-feedback','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(1101,1,'himalayas','1101','Java Engineer',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(1101,'himalayas','1101','himalayas','1101',
 'https://example.test/job/1101',now(),'{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1101,1101);
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
 VALUES('alex-de','v1',repeat('d',64));
SELECT bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner');
"""]

        def submit(request_id, owner="synthetic-owner"):
            expected = page.review_context_sql("1101")
            sql = page.INSERT_FEEDBACK_ACCOUNT_SET_SQL.replace(
                ":context_hash", "(SELECT context_hash FROM (" + expected + ") expected)")
            values = {"request": f"'{request_id}'", "profile": "'alex-de'", "vacancy": "1101",
                      "decision": "'NEED_MORE_INFO'", "reason": "'WORK_COUNTRY_UNCONFIRMED'", "selected_reasons": "'[\"WORK_COUNTRY_UNCONFIRMED\",\"SALARY_UNKNOWN\"]'", "owner": f"'{owner}'",
                      "issuer": "'https://cognito-idp.us-east-1.amazonaws.com/synthetic'",
                      "subject": "'synthetic-owner'"}
            for name in sorted(values, key=len, reverse=True):
                sql = sql.replace(":" + name, values[name])
            script.extend((sql + ";", "SELECT count(*) FROM review_feedback;"))

        first = str(uuid.uuid4())
        submit(first)
        submit(first)  # Exact request replay is still idempotent.
        script.append("UPDATE account_profile_grants SET expires_at=now()-interval '1 second';")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET expires_at=now()+interval '1 day', revoked_at=now();")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET revoked_at=NULL, can_decide=false;")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET can_decide=true;")
        submit(str(uuid.uuid4()), owner="acct_wrong")
        script.append("ROLLBACK;")
        # A failed SQL statement closes the psql connection and rolls back too.
        self.assertEqual(["1"] * 6, self.sql("\n".join(script))[-6:])

    def test_telegram_back_next_revisits_rejected_members_in_order(self):
        for total in (2,3):
            with self.subTest(total=total):
                setup=self.c2_fixture()+(self.back_third_card_fixture() if total==3 else '')
                rows=self.sql(setup+"""
DO $$ BEGIN
 PERFORM pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); PERFORM pg_temp.c2_click('REASON_OTHER');
 PERFORM pg_temp.c2_click('NEXT');
 PERFORM pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); PERFORM pg_temp.c2_click('REASON_OTHER');
END $$;
"""+("DO $$ BEGIN PERFORM pg_temp.c2_click('NEXT'); PERFORM pg_temp.c2_click('BACK'); END $$;" if total==3 else '')+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('BACK'); END $$;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
DO $$ BEGIN PERFORM pg_temp.c2_click('DETAILS'); PERFORM pg_temp.c2_click('COLLAPSE'); END $$;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'card'->>'decision',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
DO $$ BEGIN PERFORM pg_temp.c2_click('DETAILS'); PERFORM pg_temp.c2_click('COLLAPSE'); END $$;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
"""+("""
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'undecided' FROM c2_state;
""" if total==3 else '')+"""
SELECT count(*),(SELECT count(*) FROM telegram_browse_members) FROM review_feedback;
ROLLBACK;
""")
                k=total-2;next_visible='t' if total==3 else 'f'
                expected=[f'88002|1|{total}|{k}|t','88002|t','OK',f'88001|NOT_INTERESTED|2|{total}|{k}|{next_visible}',f'88001|{next_visible}']
                if total==3:expected+=['OK','88000|3|1']
                expected+=[f'2|{total}'];self.assertEqual(expected,rows)

    def test_telegram_back_next_excludes_unvisited_rejected_member(self):
        for third_available in (True,False):
            with self.subTest(third_available=third_available):
                # Another interface records a valid decision for an unvisited member.
                rows=self.sql(self.c2_fixture()+self.back_third_card_fixture()+"""
INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_decision,owner_reason,
 evaluation_id,profile_version,vacancy_revision,owner_subject,source_item_id,context_version,context_hash,review_context)
SELECT gen_random_uuid(),88001,'alex-de','NOT_INTERESTED','OTHER',(c->'reviewContext'->>'evaluation')::bigint,
 c->'reviewContext'->>'profileVersion',c->'reviewContext'->>'revision',c->'reviewContext'->>'owner',
 (c->'reviewContext'->>'source')::bigint,'review-v1',c->>'contextHash',c->'reviewContext'
 FROM public.telegram_review_card('alex-de','c1-owner',88002,NULL,88001,'ALL') c;
"""+('' if third_available else "UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second' WHERE vacancy_id=88000;")+"""
SELECT 'NEXT'=ANY(public.telegram_back_directions(account_id)) FROM telegram_browse_navigation;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view',result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT visited FROM telegram_browse_members WHERE vacancy_id=88001;
SELECT count(*),min(owner_decision),(SELECT count(*) FROM telegram_browse_members) FROM review_feedback;
ROLLBACK;
""")
                self.assertEqual(['t' if third_available else 'f','OK',
                                  'CARD|88000|2' if third_available else 'END||1',
                                  'f','1|NOT_INTERESTED|3'],rows)

    def test_telegram_back_confirmed_visits_decisions_and_boundaries(self):
        rows=self.sql(self.c2_fixture()+"""
SELECT count(*) FILTER(WHERE visited),count(*) FROM telegram_browse_members;
SELECT result->'screen'->'actions' ? 'BACK',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); SELECT pg_temp.c2_click('REASON_OTHER');
SELECT result->'screen'->>'notice',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'actions' ? 'BACK',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT pg_temp.c2_click('BACK');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'card'->>'decision',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided',result->'screen'->'actions' ? 'BACK' FROM c2_state;
SELECT pg_temp.c2_click('DETAILS'); SELECT pg_temp.c2_click('COLLAPSE');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position' FROM c2_state;
SELECT count(*),min(owner_decision) FROM review_feedback;
SELECT count(*) FROM public.telegram_selection('alex-de','c1-owner') WHERE vacancy_id=88002;
SELECT pg_temp.c2_click('MENU'); SELECT pg_temp.c2_click('SHOW');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'total',result->'screen'->'actions' ? 'BACK' FROM c2_state;
SELECT pg_temp.c2_click('MENU'); SELECT pg_temp.c2_click('MY_DECISIONS'); SELECT pg_temp.c2_click('FILTER_NOT_INTERESTED');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'='null'::jsonb FROM c2_state;
ROLLBACK;
""")
        self.assertEqual(['1|2','f|t','OK','OK','SAVED|1','OK','88001|t|f','OK',
                          '88002|NOT_INTERESTED|1|2|1|f','OK','OK','88002|1','1|NOT_INTERESTED','0',
                          'OK','OK','88001|1|f','OK','OK','OK','88002|t'],rows)

    def test_telegram_back_unavailable_authorization_and_reopen(self):
        for mutation in ("UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second' WHERE vacancy_id=88002;",
                         "UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88002;",
                         "DELETE FROM vacancy_evaluations WHERE vacancy_id=88002; DELETE FROM vacancy_evaluation_inputs WHERE vacancy_id=88002; DELETE FROM vacancy_sources WHERE vacancy_id=88002; DELETE FROM vacancies WHERE id=88002;"):
            with self.subTest(mutation=mutation):
                rows=self.sql(self.c2_fixture()+"SELECT pg_temp.c2_click('NEXT');"+mutation+"""
SELECT pg_temp.c2_click('BACK');
SELECT result->'screen'->>'view',result->'screen'->'card',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId',(SELECT count(*) FROM review_feedback) FROM c2_state;
ROLLBACK;
""")
                self.assertEqual(['OK','OK','UNAVAILABLE|null|1|2|1|t','OK','88001|0'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('NEXT');
UPDATE account_profile_grants SET revoked_at=statement_timestamp();
SELECT pg_temp.c2_click('BACK');
SELECT list_position,(SELECT count(*) FROM review_feedback) FROM telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['OK','SILENT','2|0'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('NEXT');
DO $$ BEGIN PERFORM public.telegram_list_close((SELECT account_id FROM telegram_browse_navigation)); END $$;
SELECT pg_temp.c2_click('BACK');
SELECT result->'screen'->>'view',result->'screen'->>'notice',result->'screen'->'counters',result->'screen'->'actions' ? 'SHOW',result->'screen'->'actions' ? 'ASSESS' FROM c2_state;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','MENU|REOPEN_LIST|null|t|t'],rows)

        # A previously offered Next can become exhausted before the click; Back from
        # that real END returns to the confirmed card, never wraps or loses membership.
        rows=self.sql(self.c2_fixture()+"""
UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second' WHERE vacancy_id=88001;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view',result->'screen'->'actions' ? 'BACK',result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT pg_temp.c2_click('BACK');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided',result->'screen'->'actions' ? 'BACK' FROM c2_state;
ROLLBACK;
""")
        self.assertEqual(['OK','END|t|f','OK','88002|1|2|1|f'],rows)

    def test_telegram_back_confirmed_delivery_and_legacy_snapshot(self):
        rows=self.sql(self.c2_fixture()+"""
-- Simulate an existing pre-upgrade snapshot: never infer earlier visits from cursor.
UPDATE telegram_browse_members SET visited=false;
SELECT pg_temp.c2_click('NEXT',true,false);
SELECT result->'screen'->'actions' ? 'BACK',(SELECT count(*) FROM telegram_browse_members WHERE visited) FROM c2_state;
CREATE TEMP TABLE pending_delivery AS SELECT p,result->>'claim' AS claim FROM c2_state;
SELECT public.telegram_browse_complete(p||jsonb_build_object('claim',claim,'result','AMBIGUOUS','delivered_message_id',NULL))->>'outcome' FROM pending_delivery;
SELECT count(*) FROM telegram_browse_members WHERE visited;
-- Existing Start recovery replaces this snapshot; an old completion cannot mark it.
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('SHOW');
SELECT public.telegram_browse_complete(p||jsonb_build_object('claim',claim,'result','DELIVERED','delivered_message_id',800))->>'outcome' FROM pending_delivery;
SELECT string_agg(ordinal::text||':'||visited::text,',' ORDER BY ordinal) FROM telegram_browse_members;
SELECT pg_temp.c2_click('NEXT'); SELECT pg_temp.c2_click('BACK');
-- Updated source context is obtained for the same visited member; no frozen content.
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position' FROM c2_state;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','f|0','UNCERTAIN','0','OK','OK','STALE','1:true,2:false','OK','OK','88002|1','0'],rows)

    def test_telegram_back_runtime_acl_and_context(self):
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('NEXT');
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_telegram_worker') THEN CREATE ROLE job_agent_telegram_worker; END IF; END $$;
GRANT EXECUTE ON FUNCTION public.telegram_browse_process(jsonb),public.telegram_browse_claim(jsonb),public.telegram_browse_complete(jsonb) TO job_agent_telegram_worker;
SELECT has_function_privilege('job_agent_telegram_worker','public.telegram_back_visited(uuid,bigint)','EXECUTE'),has_function_privilege('job_agent_telegram_worker','public.telegram_back_directions(uuid)','EXECUTE');
GRANT SELECT,UPDATE ON c2_state TO job_agent_telegram_worker;
UPDATE c2_state SET p=p||jsonb_build_object('update_id',990001,'action',(SELECT 'c:'||replace(id::text,'-','') FROM telegram_browse_actions WHERE action='BACK'));
SET LOCAL ROLE job_agent_telegram_worker;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c2_state;
UPDATE c2_state SET result=public.telegram_browse_claim(p);
SELECT result->>'outcome',result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT public.telegram_browse_complete(p||jsonb_build_object('claim',result->>'claim','result','DELIVERED','delivered_message_id',800))->>'outcome' FROM c2_state;
RESET ROLE;
-- Facts/context changed after Back: Details must not display the old context.
UPDATE vacancy_evaluation_inputs SET input_fingerprint=repeat('b',64) WHERE vacancy_id=88002;
SELECT pg_temp.c2_click('DETAILS',false);
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','f|f','OK','OK|88002','SENT','STALE','0'],rows)

    def test_telegram_counters_recovery_replaced_snapshot_requires_reopen(self):
        for complete in ('CANCEL','REASON_NULL'):
            with self.subTest(complete=complete):
                rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); END $$;
CREATE TEMP TABLE original_request AS SELECT request_id FROM telegram_decision_requests;
DO $$ BEGIN
 PERFORM pg_temp.c2_menu(); PERFORM pg_temp.c2_click('SHOW');
 PERFORM pg_temp.c2_menu(); PERFORM pg_temp.c2_click('RESUME');
END $$;
SELECT result->'screen'->'counters' IS NULL OR result->'screen'->'counters'='null'::jsonb FROM c2_state;
"""+f"DO $$ BEGIN PERFORM pg_temp.c2_click('{complete}'); END $$;"+"""
CREATE TEMP TABLE completed_command AS SELECT p FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view',result->'screen'->>'notice',
 result->'screen'->'counters' IS NULL OR result->'screen'->'counters'='null'::jsonb FROM c2_state;
SELECT result->'screen'->'actions'->>'SHOW' IS NOT NULL,result->'screen'->'actions'->>'ASSESS' IS NOT NULL FROM c2_state;
SELECT count(*) FROM review_feedback WHERE request_id=(SELECT request_id FROM original_request);
SELECT public.telegram_browse_process(p)->>'outcome' FROM completed_command;
SELECT pg_temp.c2_click('SHOW');
SELECT result->'screen'->>'view',result->'screen'->>'filter',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided' FROM c2_state;
ROLLBACK;
""")
                saved=complete=='REASON_NULL'
                self.assertEqual(['t','OK','MENU|REOPEN_LIST|t','t|t',str(int(saved)),'REPLAY','OK',
                                  'CARD|NORMAL|2|'+('1' if saved else '2')],rows)

    def test_telegram_counters_legacy_card_requires_reopen(self):
        for action,vacancy in [('SHOW','88002'),('ASSESS','88001')]:
            with self.subTest(action=action):
                rows=self.sql(self.c2_fixture()+"""
UPDATE vacancy_evaluations SET country_eligibility='UNKNOWN' WHERE vacancy_id=88001;
-- The V43 default state on a pre-V43 card has no snapshot, but retains its card/context.
DO $$ BEGIN PERFORM public.telegram_list_close((SELECT account_id FROM telegram_browse_navigation)); END $$;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view',result->'screen'->>'notice',
 result->'screen'->'counters' IS NULL OR result->'screen'->'counters'='null'::jsonb FROM c2_state;
"""+f"SELECT pg_temp.c2_click('{action}');"+"""
SELECT result->'screen'->>'view',result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total' FROM c2_state;
ROLLBACK;
""")
                self.assertEqual(['OK','MENU|REOPEN_LIST|t','OK','CARD|'+vacancy+'|1|1'],rows)

    def test_telegram_counters_refresh_ineligible_retains_cursor(self):
        rows=self.sql(self.c2_fixture()+"""
CREATE TEMP TABLE original_list AS SELECT list_id,list_position FROM telegram_browse_navigation;
-- A new normalized revision/evaluation keeps admission current but invalidates the displayed context.
UPDATE vacancies SET title='Java Backend revised context' WHERE id=88002;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(88002,88002,repeat('b',64),'https://example.test/2');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy)
 SELECT vacancy_id,source_item_id,repeat('b',64),profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy
 FROM vacancy_evaluations WHERE vacancy_id=88002;
SELECT pg_temp.c2_click('CHOOSE_INTERESTED');
SELECT result->'screen'->>'view' FROM c2_state;
UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88002;
SELECT pg_temp.c2_click('REFRESH');
SELECT result->'screen'->>'view',result->'screen'->'card',result->'screen'->'counters'->>'position',
 result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT n.list_id=o.list_id,n.list_position=o.list_position,n.vacancy_id,(SELECT count(*) FROM telegram_browse_members)
 FROM telegram_browse_navigation n CROSS JOIN original_list o;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view',result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position' FROM c2_state;
SELECT result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT result->'screen'->>'view',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','STALE','OK','UNAVAILABLE|null|1|2|1','t|t|88002|2',
                          'OK','CARD|88001|2','f','CARD|2|1','0'],rows)

    def test_telegram_counters_membership_and_changes(self):
        rows=self.sql(self.c2_fixture()+"""
SELECT result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided' FROM c2_state;
-- Capture a third entry by opening a fresh list; keep an original-ordinal gap.
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88003,88001,'himalayas','counter-new','New Java Engineer','Germany',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88003,'himalayas','counter-new','himalayas','counter-new','https://example.test/3',now(),'{"locationRestrictions":["Germany"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88003,88003);
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy)
 SELECT 88003,88003,repeat('a',64),profile_id,profile_version,criteria_hash,'rules-himalayas-facts-v1','NEEDS_REVIEW',9,'RESERVE','[]','[]','[]','https://example.test/3','CONFIRMED','country-himalayas-facts-v1' FROM evaluation_profiles WHERE profile_id='alex-de';
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES(88003,88003,repeat('a',64),'https://example.test/3');
SELECT list_total,(SELECT count(*) FROM telegram_browse_members) FROM telegram_browse_navigation;
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('SHOW');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total' FROM c2_state;
UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second' WHERE vacancy_id=88002;
SELECT pg_temp.c2_click('DETAILS');
SELECT result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total' FROM c2_state;
SELECT result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT result->'screen'->>'view',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided' FROM c2_state;
-- A capture failure must restore the prior session, including all its membership.
CREATE TEMP TABLE saved_list AS SELECT list_id FROM telegram_browse_navigation;
CREATE FUNCTION pg_temp.reject_member() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE SQLSTATE 'P1234'; END $$;
CREATE TRIGGER reject_member BEFORE INSERT ON telegram_browse_members FOR EACH ROW EXECUTE FUNCTION pg_temp.reject_member();
DO $$ BEGIN
 BEGIN PERFORM public.telegram_list_open((SELECT account_id FROM telegram_browse_navigation),'alex-de','c1-owner','NORMAL');
 RAISE EXCEPTION 'expected capture failure'; EXCEPTION WHEN SQLSTATE 'P1234' THEN NULL; END;
END $$;
SELECT list_id=(SELECT list_id FROM saved_list),list_total,(SELECT count(*) FROM telegram_browse_members) FROM telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['1|2|2','2|2','OK','OK','88003|1|3','OK','2','OK','88001|3|3','f','CARD|3|3|2','t|3|3'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('NEXT',false);
UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88001;
SELECT c->>'outcome',c->'screen'->>'view',c->'screen'->'counters'->>'position',c->'screen'->'counters'->>'total',c->'screen'->'counters'->>'undecided',c->'screen'->'card' FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
ROLLBACK;
""")
        self.assertEqual(['OK','OK|UNAVAILABLE|2|2|1|null'],rows)

        # ID-only membership is not bounded by the card/page sizes or a hidden list cap.
        rows=self.sql(self.c2_fixture()+"""
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,88001,'himalayas','bulk-'||id,'Java Engineer','Germany',repeat('a',64)
 FROM generate_series(89000,89999) id;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,'himalayas','bulk-'||id,'himalayas','bulk-'||id,'https://example.test/'||id,statement_timestamp(),'{"locationRestrictions":["Germany"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64) FROM generate_series(89000,89999) id;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT id,id FROM generate_series(89000,89999) id;
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('ASSESS');
SELECT list_total,public.telegram_list_counters(account_id)->>'undecided',(SELECT count(*) FROM telegram_browse_members) FROM telegram_browse_navigation;
SELECT octet_length(result::text)<32000,result->'screen'->>'view' FROM c2_state;
-- A fresh list starts a new snapshot, rather than retaining the other mode's members.
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('SHOW');
SELECT list_total,(SELECT count(*) FROM telegram_browse_members) FROM telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','1000|1000|1000','t|CARD','OK','OK','2|2'],rows)

        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('NEXT',false); END $$;
UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88001;
CREATE TEMP TABLE unavailable AS SELECT public.telegram_browse_claim(p) c FROM c2_state;
SELECT c->'screen'->>'view',c->'screen'->'counters'->>'position' FROM unavailable;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p||jsonb_build_object('claim',(SELECT c->>'claim' FROM unavailable),'result','PROVEN_NOT_DELIVERED','delivered_message_id',NULL) FROM c2_state)); END $$;
UPDATE vacancy_evaluations SET decision='NEEDS_REVIEW' WHERE vacancy_id=88001;
SELECT c->'screen'->>'view',c->'screen'->'card'->>'vacancyId',c->'screen'->'counters'->>'position',c->'screen'->'counters'->>'undecided'
 FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
ROLLBACK;
""")
        self.assertEqual(['UNAVAILABLE|2','CARD|88001|2|2'],rows)

    def test_telegram_counters_decisions_retry_and_isolation(self):
        for decision,reason in [('INTERESTED','NULL'),('NOT_INTERESTED','OTHER'),('NEED_MORE_INFO','SALARY_UNKNOWN')]:
            with self.subTest(decision=decision):
                rows=self.sql(self.c2_fixture()+f"""
SELECT pg_temp.c2_click('CHOOSE_{decision}'); SELECT pg_temp.c2_click('REASON_{reason}');
DO $$ BEGIN IF '{decision}'='NEED_MORE_INFO' THEN PERFORM pg_temp.c2_click('SAVE_REASONS'); END IF; END $$;
SELECT result->'screen'->>'notice',result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'total',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT pg_temp.c2_click('DETAILS');
SELECT pg_temp.c2_click('CHOOSE_INTERESTED'); SELECT pg_temp.c2_click('REASON_NULL');
SELECT result->'screen'->'counters'->>'position',result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT count(*) FROM review_feedback;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c2_state;
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('MY_DECISIONS'); SELECT pg_temp.c2_click('FILTER_INTERESTED');
SELECT result->'screen'->'counters' IS NULL OR result->'screen'->'counters'='null'::jsonb FROM c2_state;
SELECT count(*) FROM telegram_browse_members;
ROLLBACK;
""")
                self.assertEqual(['OK','OK','SAVED|1|2|1','OK','OK','OK','1|1','2','REPLAY','OK','OK','OK','t','0'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('CHOOSE_INTERESTED');
SELECT pg_temp.c2_click('REASON_NULL',false);
UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second' WHERE vacancy_id=88002;
SELECT public.telegram_browse_claim(p)->'screen'->>'view' FROM c2_state;
SELECT count(*) FROM review_feedback;
SELECT (public.telegram_list_counters(account_id)->>'undecided')::int FROM telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','STALE','0','1'],rows)
        rows=self.sql(self.c2_fixture()+"""
CREATE TEMP TABLE old_list AS SELECT list_id FROM telegram_browse_navigation;
SELECT pg_temp.c2_click('CHOOSE_INTERESTED');
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('SHOW');
SELECT list_id<>(SELECT list_id FROM old_list),list_total FROM telegram_browse_navigation;
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('RESUME');
SELECT result->'screen'->'counters' IS NULL OR result->'screen'->'counters'='null'::jsonb FROM c2_state;
SELECT count(*) FROM telegram_browse_members;
SELECT pg_temp.c2_click('CANCEL'); SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('PROFILES'); SELECT pg_temp.c2_click('PROFILE_AT');
SELECT result->'screen'->>'profile',list_id IS NULL FROM c2_state CROSS JOIN telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','OK','t|2','OK','OK','t','0','OK','OK','OK','OK','alex-at|t'],rows)

        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL',false); END $$;
CREATE TEMP TABLE original_request AS SELECT request_id FROM telegram_decision_requests;
CREATE FUNCTION pg_temp.counter_fail() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE SQLSTATE 'P1234'; END $$;
CREATE TRIGGER counter_fail BEFORE INSERT ON review_feedback FOR EACH ROW EXECUTE FUNCTION pg_temp.counter_fail();
DO $$ BEGIN
 BEGIN PERFORM public.telegram_browse_claim((SELECT p FROM c2_state)); RAISE EXCEPTION 'expected failure';
 EXCEPTION WHEN SQLSTATE 'P1234' THEN NULL; END;
END $$;
SELECT state,public.telegram_list_counters(account_id)->>'undecided' FROM telegram_decision_requests;
SELECT count(*) FROM review_feedback;
DROP TRIGGER counter_fail ON review_feedback;
SELECT pg_temp.c2_menu(); SELECT pg_temp.c2_click('RETRY');
SELECT result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT count(*) FROM review_feedback WHERE request_id=(SELECT request_id FROM original_request);
ROLLBACK;
""")
        self.assertEqual(['PREPARED|2','0','OK','OK','1','1'],rows)
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); PERFORM pg_temp.c2_click('REASON_OTHER'); END $$;
CREATE TEMP TABLE other_account AS SELECT * FROM public.telegram_create_tester(gen_random_uuid(),statement_timestamp()+interval '1 day');
INSERT INTO telegram_browse_navigation(account_id,bot_id,chat_id,profile_id,decision_filter,view)
 SELECT account_id,'123',457,'alex-de','NORMAL','END' FROM other_account;
DO $$ DECLARE a record; BEGIN
 SELECT * INTO a FROM other_account;
 PERFORM public.telegram_list_open(a.account_id,'alex-de',a.feedback_namespace,'NORMAL');
END $$;
SELECT public.telegram_list_counters(n.account_id)->>'undecided',n.list_total FROM telegram_browse_navigation n JOIN other_account a ON a.account_id=n.account_id;
SELECT result->'screen'->'counters'->>'undecided' FROM c2_state;
SELECT NOT EXISTS(SELECT FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) acl WHERE c.oid='public.telegram_browse_members'::regclass AND acl.grantee=0);
ROLLBACK;
""")
        self.assertEqual(['2|2','1','t'],rows)

    def test_telegram_counters_concurrent_show_next_and_save(self):
        # The existing C2 account-lock race below covers concurrent save and K;
        # this case covers competing Show/Next commands and receipt replay.
        self.assertEqual(['0'],self.sql("SELECT count(*) FROM vacancies WHERE id IN (88001,88002);"))
        boundary=self.sql("SELECT row_to_json(b)::text FROM telegram_intake_boundary b;")
        restore="TRUNCATE telegram_intake_boundary;"
        if boundary:
            b=json.loads(boundary[0]);restore+="INSERT INTO telegram_intake_boundary(started_at,vacancy_ceiling) VALUES ('"+b['started_at']+"',"+str(b['vacancy_ceiling'])+");"
        self.addCleanup(lambda:self.sql(restore))
        profiles_before=set(self.sql("SELECT profile_id FROM evaluation_profiles WHERE profile_version='selection-v1';"))
        created=[x for x in ('alex-de','alex-at') if x not in profiles_before]
        if created:self.addCleanup(lambda:self.sql("DELETE FROM evaluation_profiles WHERE profile_version='selection-v1' AND profile_id IN ("+','.join("'"+x+"'" for x in created)+");"))
        self.addCleanup(lambda:self.sql("""
DELETE FROM telegram_browse_receipts WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM telegram_browse_actions WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM telegram_browse_navigation WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM telegram_decision_requests WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM review_feedback WHERE owner_subject='counter-race';
DELETE FROM telegram_update_receipts WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM telegram_link_audit WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM telegram_account_links WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM account_external_identities WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM account_profile_grants WHERE account_id IN(SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race');
DELETE FROM agent_accounts WHERE feedback_namespace='counter-race';
DELETE FROM vacancy_evaluations WHERE vacancy_id IN(88001,88002);
DELETE FROM vacancy_evaluation_inputs WHERE vacancy_id IN(88001,88002);
DELETE FROM vacancy_sources WHERE vacancy_id IN(88001,88002);
DELETE FROM vacancies WHERE id IN(88001,88002);
DELETE FROM source_items WHERE id IN(88001,88002);
DELETE FROM employers WHERE id=88001;
"""))
        self.sql(self.c2_fixture(isolate_vacancies=False).replace("'c1-owner'","'counter-race'")+"COMMIT;")
        request={'v':2,'bot_id':'123','update_id':991001,'kind':'MENU','user_id':456,'private_chat_id':456,'received_at':int(time.time()),'message_date':int(time.time())}
        def finish(q):
            literal=json.dumps(q).replace("'","''")
            c=json.loads(self.sql("SELECT public.telegram_browse_claim('"+literal+"'::jsonb)::text;")[0])
            self.assertEqual('OK',c['outcome'])
            self.sql("SELECT public.telegram_browse_complete('"+json.dumps(dict(q,claim=c['claim'],result='DELIVERED',delivered_message_id=800))+"'::jsonb);")
            return c
        self.sql("SELECT public.telegram_browse_process('"+json.dumps(request)+"'::jsonb);")
        menu=finish(request)
        request.pop('message_date');request.update(kind='CALLBACK',callback_id='counter_show',message_id=800,update_id=991002,action=menu['screen']['actions']['SHOW'])
        def race(requests):
            command=['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent']
            gate=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
            def close():
                if gate.poll() is None:gate.kill();gate.communicate(timeout=5)
                for stream in (gate.stdin,gate.stdout,gate.stderr):
                    if stream and not stream.closed:stream.close()
            self.addCleanup(close)
            gate.stdin.write("BEGIN; SELECT id FROM agent_accounts WHERE feedback_namespace='counter-race' FOR UPDATE; SELECT 'GATE';\n");gate.stdin.flush()
            for _ in range(3):
                if gate.stdout.readline().strip()=='GATE':break
            else:self.fail('counter account gate not acquired')
            results=[None,None]
            def submit(index):results[index]=subprocess.run(command,input="SELECT public.telegram_browse_process('"+json.dumps(requests[index])+"'::jsonb)->>'outcome';",capture_output=True,text=True,timeout=15)
            threads=[threading.Thread(target=submit,args=(i,),daemon=True) for i in range(2)]
            self.addCleanup(lambda:[t.join(timeout=20) for t in threads if t.ident is not None])
            for t in threads:t.start()
            for _ in range(80):
                if self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname='job_agent' AND wait_event_type='Lock' AND query LIKE '%telegram_browse_process%';")[0]=='2':break
                time.sleep(0.025)
            else:self.fail('two calls did not reach counter account gate')
            gate.stdin.write('COMMIT;\n');gate.stdin.flush()
            for t in threads:t.join(timeout=15);self.assertFalse(t.is_alive())
            for r in results:self.assertEqual(0,r.returncode,safe_error(r.stderr))
            return [r.stdout.strip() for r in results]
        self.assertEqual(['OK','REPLAY'],sorted(race([request,request])))
        opened=finish(request)
        self.assertEqual({'position':1,'total':2,'undecided':2},{k:opened['screen']['counters'][k] for k in ('position','total','undecided')})
        next_a=dict(request,update_id=991003,callback_id='next_a',action=opened['screen']['actions']['NEXT'])
        next_b=dict(next_a,update_id=991004,callback_id='next_b')
        outcomes=race([next_a,next_b]);self.assertEqual(['OK','STALE'],sorted(outcomes))
        selected=next_a if outcomes[0]=='OK' else next_b
        advanced=finish(selected)
        self.assertEqual(2,advanced['screen']['counters']['position'])
        self.assertEqual(2,advanced['screen']['counters']['total'])
        self.assertEqual(['REPLAY'],self.sql("SELECT public.telegram_browse_process('"+json.dumps(selected)+"'::jsonb)->>'outcome';"))
        self.assertEqual(['2|2|2'],self.sql("SELECT list_position,list_total,(SELECT count(*) FROM telegram_browse_members) FROM telegram_browse_navigation;"))
        back_a=dict(selected,update_id=991005,callback_id='back_a',action=advanced['screen']['actions']['BACK'])
        back_b=dict(back_a,update_id=991006,callback_id='back_b')
        outcomes=race([back_a,back_b]);self.assertEqual(['OK','STALE'],sorted(outcomes))
        back=finish(back_a if outcomes[0]=='OK' else back_b)
        self.assertEqual({'position':1,'total':2,'undecided':2},{k:back['screen']['counters'][k] for k in ('position','total','undecided')})
        self.assertNotIn('BACK',back['screen']['actions'])
        self.assertEqual(['2|0'],self.sql("SELECT (SELECT count(*) FROM telegram_browse_members WHERE visited),(SELECT count(*) FROM review_feedback);"))
        start=dict(v=2,bot_id='123',update_id=991007,kind='MENU',user_id=456,private_chat_id=456,
                   received_at=int(time.time()),message_date=int(time.time()),command_message_id=77)
        callback=dict(back_a,update_id=991008,callback_id='during_start',action=back['screen']['actions']['NEXT'])
        outcomes=race([start,callback])
        self.assertEqual('OK',outcomes[0]);self.assertIn(outcomes[1],('OK','STALE'))
        reused=finish(start)
        self.assertIsNone(reused['message_id'])
        obsolete=dict(callback,update_id=991009,callback_id='obsolete_after_start')
        self.assertEqual(['STALE'],self.sql("SELECT public.telegram_browse_process('"+json.dumps(obsolete)+"'::jsonb)->>'outcome';"))
        self.assertEqual(['800|0'],self.sql("SELECT message_id,(SELECT count(*) FROM review_feedback) FROM telegram_browse_navigation;"))
        starts=[dict(start,update_id=991010,command_message_id=78),dict(start,update_id=991011,command_message_id=79)]
        self.assertEqual(['OK','OK'],race(starts))
        claims=[]
        for q in starts:
            claims.append(json.loads(self.sql("SELECT public.telegram_browse_claim('"+json.dumps(q)+"'::jsonb);")[0]))
        self.assertEqual(1,sum(c['outcome']=='OK' for c in claims))
        index=next(i for i,c in enumerate(claims) if c['outcome']=='OK')
        self.assertIsNone(claims[index]['message_id'])
        completion=dict(starts[index],claim=claims[index]['claim'],result='DELIVERED',delivered_message_id=850)
        self.assertEqual(['SENT'],self.sql("SELECT public.telegram_browse_complete('"+json.dumps(completion)+"'::jsonb)->>'outcome';"))
        self.assertEqual(['850|0'],self.sql("SELECT message_id,(SELECT count(*) FROM review_feedback) FROM telegram_browse_navigation;"))




    def test_telegram_selection_matrix_and_geography(self):
        # Every variant runs inside a rollback transaction, including source/input changes.
        cases = [
            ("", 't|f'),
            ("UPDATE vacancy_evaluations SET decision='SUITABLE';", 't|f'),
            ("UPDATE vacancy_evaluations SET decision='EXCLUDED';", 'f|f'),
            ("UPDATE vacancy_evaluations SET role_classification='UNMATCHED';", 'f|t'),
            ("DELETE FROM vacancy_evaluations;", 'f|t'),
            ("UPDATE vacancy_evaluations SET policy_version='rules-v3';", 'f|t'),
            ("UPDATE vacancy_evaluations SET country_eligibility='UNKNOWN';", 'f|t'),
            ("UPDATE vacancy_evaluations SET country_eligibility='INCOMPATIBLE';", 'f|f'),
            ("INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason) VALUES(88002,88002,'himalayas-java-backend-v1','NOT_CANDIDATE','OTHER_ROLE_TITLE');", 'f|f'),
            ("UPDATE vacancy_evaluation_inputs SET expires_at=statement_timestamp()-interval '1 second';", 'f|f'),
        ]
        for mutation,expected in cases:
            with self.subTest(mutation=mutation):
                rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+mutation+"""
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'NORMAL') IS NOT NULL,
 public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ASSESSMENT') IS NOT NULL;
ROLLBACK;
""")
                self.assertEqual([expected],rows)
        for raw,expected in [
            ({'description':'Remote (Globally)','locationRestrictions':[]},'t|f'),
            ({'locationRestrictions':['Germany']},'t|f'),
            ({'locationRestrictions':['Austria']},'f|f'),
            ({'locationRestrictions':['United States']},'f|f'),
            ({'locationRestrictions':['Unknown source label']},'f|t'),
            ({'description':'Office in Austria','locationRestrictions':[]},'f|t'),
            ({},'f|t'),
            ({'description':'Remote (Globally)','locationRestrictions':['Austria']},'f|t'),
            ({'locationRestrictions':['Germany'],'expiryDate':1},'f|f'),
            ({'locationRestrictions':['Germany'],'expiryDate':0},'t|f'),
        ]:
            literal=json.dumps(raw).replace("'","''")
            rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+f"""
UPDATE source_items SET raw_payload='{literal}'::jsonb WHERE id=88002;
"""+FIXTURE_INPUTS+"""
-- Matching fixture evaluations use a synthetic revision; unresolved source geography
-- still prevents admission even if a fixture claims country CONFIRMED.
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'NORMAL') IS NOT NULL,
 public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ASSESSMENT') IS NOT NULL;
ROLLBACK;
""")
            self.assertEqual([expected],rows,raw)

        # Provider dead_page is explicit unavailability; missing retrieval is not.
        for reason,expected in [('PROVIDER_UNAVAILABLE','f|f'),('MISSING_RESULT','t|f')]:
            rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+f"""
UPDATE vacancies SET source_namespace='linkedin' WHERE id=88002;
UPDATE source_items SET source_namespace='linkedin',input_version='linkedin-alert-v1' WHERE id=88002;
UPDATE vacancy_evaluations SET policy_version='rules-linkedin-location-v1',country_evidence_policy='country-linkedin-v1' WHERE vacancy_id=88002;
INSERT INTO linkedin_enrichment_work(vacancy_id,job_id,canonical_url,status,reason)
 VALUES(88002,'88002','https://www.linkedin.com/jobs/view/88002/','UNAVAILABLE','{reason}');
"""+FIXTURE_INPUTS+"""
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'NORMAL') IS NOT NULL,
 public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ASSESSMENT') IS NOT NULL;
ROLLBACK;
""")
            self.assertEqual([expected],rows,reason)

    def test_telegram_selection_boundary_and_privileges(self):
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
TRUNCATE telegram_intake_boundary;
UPDATE vacancy_evaluations SET policy_version='rules-v3',country_evidence_policy='country-v1';
CREATE TEMP TABLE historical_context AS SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL')->>'contextHash' hash;
SELECT public.telegram_review_card('alex-de','c1-owner',88002) IS NULL;
DO $$ BEGIN PERFORM public.telegram_start_corrected_intake(); END $$;
CREATE TEMP TABLE boundary_before AS SELECT * FROM telegram_intake_boundary;
SELECT NOT public.telegram_new_arrival(88002);
SELECT (SELECT hash FROM historical_context)=public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL')->>'contextHash';
-- Old records cannot become new through a changed title, fetch time or refreshed facts.
UPDATE vacancies SET title='Refetched old vacancy' WHERE id=88002;
UPDATE source_items SET fetched_at=statement_timestamp()+interval '1 day' WHERE id=88002;
SELECT NOT public.telegram_new_arrival(88002);
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'NORMAL') IS NULL,
 public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ASSESSMENT') IS NULL,
 public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') IS NOT NULL;
DO $$ BEGIN PERFORM public.telegram_start_corrected_intake(); END $$;
SELECT (SELECT row(b.*)::text FROM boundary_before b)=(SELECT row(b.*)::text FROM telegram_intake_boundary b);
DO $$ BEGIN
 BEGIN UPDATE telegram_intake_boundary SET started_at=statement_timestamp();
  RAISE EXCEPTION 'boundary update accepted';
 EXCEPTION WHEN raise_exception THEN IF SQLERRM<>'Corrected intake boundary is immutable' THEN RAISE; END IF; END;
END $$;
DO $$ DECLARE r text; BEGIN
 FOREACH r IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker'] LOOP
  IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname=r) THEN EXECUTE format('CREATE ROLE %I NOLOGIN',r); END IF;
 END LOOP;
END $$;
SELECT bool_and(NOT has_table_privilege(r,'public.telegram_intake_boundary','INSERT,UPDATE,DELETE,TRUNCATE')),
 bool_and(NOT has_function_privilege(r,'public.telegram_start_corrected_intake()','EXECUTE'))
 FROM unnest(ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker']) r;
SELECT NOT EXISTS(SELECT FROM pg_proc p CROSS JOIN LATERAL aclexplode(p.proacl) a
 WHERE p.oid='public.telegram_start_corrected_intake()'::regprocedure AND a.grantee=0);
ROLLBACK;
""")
        self.assertEqual(['t','t','t','t','t|t|t','t','t|t','t'],rows)

    def test_telegram_selection_navigation_recovery_and_history(self):
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('DETAILS');
SELECT result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT pg_temp.c2_click('COLLAPSE');
SELECT pg_temp.c2_click('CHOOSE_NOT_INTERESTED');
SELECT pg_temp.c2_click('REASON_OTHER');
SELECT result->'screen'->>'notice',result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT pg_temp.c2_click('DETAILS');
SELECT result->'screen'->>'notice',result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT pg_temp.c2_click('COLLAPSE');
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->'card'->>'vacancyId' FROM c2_state;
-- Make the remaining card uncertain and start that explicit list through recovery.
UPDATE vacancy_evaluations SET country_eligibility='UNKNOWN' WHERE vacancy_id=88001;
SELECT pg_temp.c2_menu();
SELECT result->'screen'->>'recovery' IS NULL FROM c2_state;
SELECT pg_temp.c2_click('ASSESS');
SELECT result->'screen'->>'filter',result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT result->'screen'->'actions' ? 'NEXT' FROM c2_state;
SELECT result->'screen'->>'view' FROM c2_state;
-- Historical decision remains revisable after the boundary moves beyond its vacancy.
TRUNCATE telegram_intake_boundary;
DO $$ BEGIN PERFORM public.telegram_start_corrected_intake(); END $$;
SELECT pg_temp.c2_menu();
SELECT pg_temp.c2_click('MY_DECISIONS');
SELECT pg_temp.c2_click('FILTER_NOT_INTERESTED');
SELECT result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT pg_temp.c2_click('CHOOSE_INTERESTED');
SELECT pg_temp.c2_click('REASON_NULL');
SELECT count(*) FROM review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','88002','OK','OK','OK','SAVED|88002','OK','SAVED|88002','OK','OK','88001','OK','t','OK',
                          'ASSESSMENT|88001','f','CARD','OK','OK','OK','88002','OK','OK','2'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('NEXT',false);
-- No feedback is pending: delayed ordinary delivery must recheck the selected list.
UPDATE vacancy_evaluations SET decision='EXCLUDED' WHERE vacancy_id=88001;
SELECT c->>'outcome',c->'screen'->>'view' FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
ROLLBACK;
""")
        self.assertEqual(['OK','OK|UNAVAILABLE'],rows)

    def test_telegram_c2_decisions_reasons_cancel(self):
        for decision,reason in [('INTERESTED','NULL'),('NOT_INTERESTED','TECH_STACK'),('NEED_MORE_INFO','SALARY_UNKNOWN')]:
            with self.subTest(decision=decision):
                rows=self.sql(self.c2_fixture()+f"""
SELECT pg_temp.c2_click('CHOOSE_{decision}');
SELECT count(*) FROM public.review_feedback;
SELECT pg_temp.c2_click('REASON_{reason}');
DO $$ BEGIN IF '{decision}'='NEED_MORE_INFO' THEN PERFORM pg_temp.c2_click('SAVE_REASONS'); END IF; END $$;
SELECT result->'screen'->>'notice',result->'screen'->'card'->>'decision' FROM c2_state;
SELECT owner_decision,coalesce(owner_reason,'NULL'),vacancy_id FROM public.review_feedback;
SELECT vacancy_id FROM public.telegram_browse_navigation;
ROLLBACK;
""")
                self.assertEqual(['OK','0','OK',f'SAVED|{decision}',f'{decision}|{reason}|88002','88002'],rows)
        rows=self.sql(self.c2_fixture()+"""
SELECT pg_temp.c2_click('CHOOSE_NEED_MORE_INFO');
SELECT pg_temp.c2_click('CANCEL');
SELECT result->'screen'->>'notice',result->'screen'->'card'->>'vacancyId' FROM c2_state;
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','CANCELLED|88002','0'],rows)
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); END $$;
UPDATE public.telegram_browse_actions SET action='REASON_OTHER' WHERE action='REASON_NULL';
SELECT pg_temp.c2_click('REASON_OTHER');
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['INVALID','0'],rows)
        # The SQL reason contract must exactly match the existing website validator.
        for decision,reasons in page.REASONS.items():
            for reason in reasons:
                value='NULL' if reason is None else "'"+reason+"'"
                self.assertEqual(['t'],self.sql(f"SELECT public.telegram_decision_reason_valid('{decision}',{value});"))

    def test_telegram_c2_decide_authorization_and_context(self):
        for change,expected in [
            ("UPDATE public.account_profile_grants SET can_decide=false WHERE profile_id='alex-de';",'OK|DENIED'),
            ("UPDATE public.account_profile_grants SET revoked_at=statement_timestamp() WHERE profile_id='alex-de';",'SILENT|'),
            ("UPDATE public.account_profile_grants SET expires_at=statement_timestamp()-interval '1 second' WHERE profile_id='alex-de';",'SILENT|'),
            ("UPDATE public.vacancies SET title='Changed after preparation' WHERE id=88002;",'OK|STALE')]:
            with self.subTest(change=change):
                rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL',false); END $$;
"""+change+"""
SELECT c->>'outcome',c->'screen'->>'view' FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
SELECT count(*) FROM public.review_feedback;
SELECT count(*) FROM public.telegram_decision_requests;
ROLLBACK;
""")
                self.assertEqual([expected,'0','1'],rows)
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL',false); END $$;
-- Transaction-only resolver hook: return the first authorized row, then revoke
-- DECIDE before the guarded INSERT invokes the resolver again. ROLLBACK restores it.
CREATE OR REPLACE FUNCTION public.account_actor_for_telegram(p_bot text,p_user bigint,p_chat bigint,p_profile text,p_capability text)
RETURNS TABLE(account_id uuid,feedback_namespace varchar(128))
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
BEGIN
 RETURN QUERY SELECT a.id,a.feedback_namespace FROM public.agent_accounts a
 JOIN public.account_external_identities i ON i.account_id=a.id
 JOIN public.account_profile_grants g ON g.account_id=a.id
 WHERE a.state='ACTIVE' AND i.provider='TELEGRAM' AND i.state='ACTIVE'
 AND i.issuer=p_bot AND i.telegram_user_id=p_user AND i.private_chat_id=p_chat
 AND g.profile_id=p_profile AND g.revoked_at IS NULL
 AND (g.expires_at IS NULL OR g.expires_at>statement_timestamp())
 AND ((p_capability='BROWSE' AND g.can_browse) OR (p_capability='DECIDE' AND g.can_decide));
 UPDATE public.account_profile_grants SET can_decide=false WHERE profile_id=p_profile;
END $$;
SELECT c->'screen'->>'view' FROM c2_state CROSS JOIN LATERAL public.telegram_browse_claim(p) c;
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['DENIED','0'],rows)
        rows=self.sql(self.c2_fixture()+"""
CREATE TEMP TABLE old_button AS SELECT p FROM c2_state;
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); END $$;
SELECT public.telegram_browse_process(jsonb_set(p,'{update_id}','99999'))->>'outcome' FROM old_button;
ROLLBACK;
""")
        self.assertEqual(['STALE'],rows)

    def test_telegram_c2_exact_retry_and_uncertain_delivery(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); PERFORM pg_temp.c2_click('REASON_OTHER',false); END $$;
CREATE TEMP TABLE prepared AS SELECT request_id,decision,reason,context_hash FROM public.telegram_decision_requests;
DO $$ BEGIN
 BEGIN UPDATE public.telegram_decision_requests SET reason='SALARY';
 RAISE SQLSTATE 'P1235' USING MESSAGE='prepared reason unexpectedly mutable';
 EXCEPTION WHEN raise_exception THEN NULL; END;
END $$;
CREATE FUNCTION pg_temp.fail_save() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN RAISE SQLSTATE 'P1234' USING MESSAGE='synthetic save failure'; END $$;
CREATE TRIGGER c2_fail_save BEFORE INSERT ON public.review_feedback FOR EACH ROW EXECUTE FUNCTION pg_temp.fail_save();
DO $$ BEGIN
 BEGIN PERFORM public.telegram_browse_claim((SELECT p FROM c2_state)); RAISE EXCEPTION 'expected failure';
 EXCEPTION WHEN SQLSTATE 'P1234' THEN NULL; END;
END $$;
SELECT state,decision,reason FROM public.telegram_decision_requests;
SELECT count(*) FROM public.review_feedback;
DROP TRIGGER c2_fail_save ON public.review_feedback;
SELECT pg_temp.c2_menu();
SELECT count(*) FROM public.review_feedback;
SELECT result->'screen'->>'recovery' FROM c2_state;
SELECT pg_temp.c2_click('RETRY',true,false);
SELECT result->'screen'->>'notice' FROM c2_state;
SELECT count(*) FROM public.review_feedback f JOIN prepared p ON f.request_id=p.request_id
 AND f.owner_decision=p.decision AND f.owner_reason=p.reason AND f.context_hash=p.context_hash;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c2_state;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c2_state;
SELECT count(*) FROM public.review_feedback;
SELECT pg_temp.c2_menu();
SELECT result->'screen'->>'recovery' FROM c2_state;
SELECT pg_temp.c2_click('RESUME');
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['PREPARED|NOT_INTERESTED|OTHER','0','OK','0','PREPARED','OK','SAVED','1',
                          'UNCERTAIN','REPLAY','1','OK','SAVED','OK','1'],rows)

    def test_telegram_c2_history_filters_revision_and_isolation(self):
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN
 PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL');
 PERFORM pg_temp.c2_click('CHOOSE_NEED_MORE_INFO'); PERFORM pg_temp.c2_click('REASON_SALARY_UNKNOWN'); PERFORM pg_temp.c2_click('SAVE_REASONS');
 PERFORM pg_temp.c2_click('CHOOSE_NOT_INTERESTED'); PERFORM pg_temp.c2_click('REASON_OTHER');
END $$;
SELECT count(*) FROM public.review_feedback;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->>'notice' FROM c2_state;
SELECT public.telegram_browse_card('alex-de','c1-owner',88002)->>'vacancyId';
DO $$ BEGIN PERFORM pg_temp.c2_menu(); PERFORM pg_temp.c2_click('MY_DECISIONS'); PERFORM pg_temp.c2_click('FILTER_NOT_INTERESTED'); END $$;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->>'filter' FROM c2_state;
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL'); END $$;
SELECT result->'screen'->'card'->>'vacancyId',result->'screen'->>'notice' FROM c2_state;
SELECT pg_temp.c2_click('NEXT');
SELECT result->'screen'->>'view' FROM c2_state;
SELECT count(*) FROM public.review_feedback;
CREATE TEMP TABLE tester AS SELECT * FROM public.telegram_create_tester(gen_random_uuid(),statement_timestamp()+interval '1 day');
CREATE TEMP TABLE tc AS SELECT public.telegram_review_card('alex-de',feedback_namespace,88002,NULL,88002,'ALL') c FROM tester;
INSERT INTO public.review_feedback(request_id,vacancy_id,profile_id,owner_decision,owner_reason,
 evaluation_id,profile_version,vacancy_revision,owner_subject,source_item_id,context_version,context_hash,review_context)
SELECT gen_random_uuid(),88002,'alex-de','NOT_INTERESTED','OTHER',(c->'reviewContext'->>'evaluation')::bigint,
 c->'reviewContext'->>'profileVersion',c->'reviewContext'->>'revision',c->'reviewContext'->>'owner',
 (c->'reviewContext'->>'source')::bigint,'review-v1',c->>'contextHash',c->'reviewContext' FROM tc;
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL')->>'decision';
SELECT public.telegram_review_card('alex-de',feedback_namespace,88002,NULL,88002,'ALL')->>'decision' FROM tester;
SELECT count(*) FROM public.review_feedback WHERE owner_subject='c1-owner';
SELECT count(*) FROM public.review_feedback WHERE owner_subject=(SELECT feedback_namespace FROM tester) AND owner_subject='c1-owner';
DO $$ DECLARE a uuid; code text; link uuid; BEGIN
 SELECT account_id INTO a FROM tester;
 PERFORM public.telegram_issue_link(a,'123','TESTER_CONNECT',457,sha256(convert_to('c2-tester','UTF8')));
 SELECT c.link_id,c.confirmation_code INTO link,code FROM public.telegram_capture_link('123',sha256(convert_to('c2-tester','UTF8')),457,457) c;
 PERFORM public.telegram_confirm_link(link,'123','TESTER_CONNECT',457,code);
END $$;
SELECT public.telegram_browse_reconcile(p||jsonb_build_object('user_id',457,'private_chat_id',457))->>'outcome' FROM c2_state;
SELECT public.telegram_browse_claim(p||jsonb_build_object('user_id',457,'private_chat_id',457))->>'outcome' FROM c2_state;
SELECT public.telegram_decision_apply(p||jsonb_build_object('user_id',457,'private_chat_id',457),
 (SELECT request_id FROM public.telegram_decision_requests ORDER BY created_at DESC,request_id DESC LIMIT 1)) FROM c2_state;
ROLLBACK;
""")
        self.assertEqual(['3','88002|SAVED','88001','88002|NOT_INTERESTED','88002|SAVED','OK','END','4','INTERESTED','NOT_INTERESTED','4','0','CONFLICT','CONFLICT','DENIED'],rows)

        # Read the Telegram save through the actual website exact-request lookup.
        lookup=page.READ_FEEDBACK_SQL.replace(':request',
            '(SELECT request_id::text FROM public.telegram_decision_requests LIMIT 1)').replace(':owner',"'c1-owner'")
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL'); END $$;
"""+lookup+"; ROLLBACK;")
        values=rows[0].split('|')
        self.assertEqual(['88002','alex-de'],values[1:3])
        self.assertRegex(values[3],r'^[0-9a-f]{64}$')
        self.assertEqual(['INTERESTED',''],values[4:6])
        self.assertRegex(values[6],r'^[1-9][0-9]*$')
        website_context=page.review_context_sql('88002').replace(':profile',"'alex-de'").replace(':owner',"'c1-owner'")
        website_insert=page.INSERT_FEEDBACK_SQL
        for key,value in {'request':'gen_random_uuid()::text','vacancy':'88002','profile':"'alex-de'",'owner':"'c1-owner'",
                          'decision':"'NEED_MORE_INFO'",'reason':"'ROLE_DETAILS_UNKNOWN'",
                          'context_hash':'(SELECT context_hash FROM public.telegram_decision_requests LIMIT 1)'}.items():
            website_insert=website_insert.replace(':'+key,value)
        rows=self.sql(self.c2_fixture()+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL'); END $$;
"""+"SELECT context_hash=(SELECT context_hash FROM public.telegram_decision_requests LIMIT 1) FROM ("+website_context+") website;"+
            website_insert+"; SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL')->>'decision'; ROLLBACK;")
        self.assertEqual(['t','NEED_MORE_INFO'],rows)


    def test_telegram_c2_concurrent_save(self):
        # Never commit the isolated fixture's TRUNCATE. This case adds only owned rows.
        self.assertEqual(['0'],self.sql("SELECT (SELECT count(*) FROM public.vacancies WHERE id IN (88001,88002))+(SELECT count(*) FROM public.source_items WHERE id IN (88001,88002))+(SELECT count(*) FROM public.employers WHERE id=88001);"))
        boundary_before = self.sql("SELECT row_to_json(b)::text FROM public.telegram_intake_boundary b;")
        restore = "TRUNCATE public.telegram_intake_boundary;"
        if boundary_before:
            b = json.loads(boundary_before[0])
            restore += "INSERT INTO public.telegram_intake_boundary(started_at,vacancy_ceiling) VALUES ('"+b['started_at']+"',"+str(b['vacancy_ceiling'])+");"
        self.addCleanup(lambda: self.sql(restore))
        profiles_before = set(self.sql("SELECT profile_id FROM evaluation_profiles WHERE profile_version='selection-v1';"))
        created_profiles = [x for x in ('alex-de','alex-at') if x not in profiles_before]
        if created_profiles:
            self.addCleanup(lambda: self.sql("DELETE FROM public.evaluation_profiles WHERE profile_version='selection-v1' AND profile_id IN ("+','.join("'"+x+"'" for x in created_profiles)+");"))
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.telegram_browse_receipts WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_browse_actions WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_browse_navigation WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_decision_requests WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.review_feedback WHERE owner_subject='c2-race';
DELETE FROM public.telegram_update_receipts WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_link_audit WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.telegram_account_links WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.account_external_identities WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.account_profile_grants WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
DELETE FROM public.agent_accounts WHERE feedback_namespace='c2-race';
DELETE FROM public.vacancy_evaluations WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancy_evaluation_inputs WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancy_sources WHERE vacancy_id IN (88001,88002);
DELETE FROM public.vacancies WHERE id IN (88001,88002);
DELETE FROM public.source_items WHERE id IN (88001,88002);
DELETE FROM public.employers WHERE id=88001;
"""))
        rows=self.sql(self.c2_fixture(isolate_vacancies=False).replace("'c1-owner'","'c2-race'")+"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL',false); END $$;
SELECT p::text FROM c2_state;
COMMIT;
""")
        request=json.loads(rows[-1])
        command=['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent']
        gate=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        def close_gate():
            if gate.poll() is None:
                gate.kill();gate.communicate(timeout=5)
            for stream in (gate.stdin,gate.stdout,gate.stderr):
                if stream and not stream.closed:
                    stream.close()
        self.addCleanup(close_gate)
        gate.stdin.write("BEGIN; SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race' FOR UPDATE; SELECT 'GATE';\n");gate.stdin.flush()
        for _ in range(3):
            if gate.stdout.readline().strip()=='GATE':break
        else:self.fail('Save account gate was not acquired')
        statement="SELECT public.telegram_browse_claim('"+json.dumps(request)+"'::jsonb)->>'outcome';"
        results=[None,None]
        def submit(index):results[index]=subprocess.run(command,input=statement,text=True,capture_output=True,timeout=15)
        threads=[threading.Thread(target=submit,args=(i,),daemon=True) for i in range(2)]
        self.addCleanup(lambda:[t.join(timeout=20) for t in threads if t.ident is not None])
        for t in threads:t.start()
        for _ in range(40):
            if self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname='job_agent' AND wait_event_type='Lock' AND query LIKE '%telegram_browse_claim%';")[0]=='2':break
            time.sleep(0.05)
        else:self.fail('Two saves did not reach the held account lock')
        gate.stdin.write('COMMIT;\n');gate.stdin.flush()
        for t in threads:
            t.join(timeout=15);self.assertFalse(t.is_alive())
        for result in results:self.assertEqual(0,result.returncode,safe_error(result.stderr))
        self.assertEqual(['OK','UNCERTAIN'],sorted(r.stdout.strip() for r in results))
        self.assertEqual(['1','SAVED','UNCERTAIN','1|2|1'],self.sql("""
SELECT count(*) FROM public.review_feedback WHERE owner_subject='c2-race';
SELECT state FROM public.telegram_decision_requests WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
SELECT state FROM public.telegram_browse_receipts WHERE pending_request IS NOT NULL AND account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
SELECT list_position,list_total,public.telegram_list_counters(account_id)->>'undecided' FROM public.telegram_browse_navigation WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c2-race');
"""))

    def test_telegram_c2_runtime_acl_and_upgrade(self):
        role='c2_worker_'+uuid.uuid4().hex[:12]
        grant=';\n'.join(f'GRANT EXECUTE ON FUNCTION {name} TO {role}' for name in telegram_worker_prep.BROWSE_FUNCTIONS)+';\n'
        rows=self.sql(self.c2_fixture()+f"CREATE ROLE {role} NOLOGIN NOINHERIT; GRANT USAGE ON SCHEMA public TO {role};\n"+grant+f"""
DO $$ BEGIN PERFORM pg_temp.c2_click('CHOOSE_INTERESTED'); PERFORM pg_temp.c2_click('REASON_NULL',false); END $$;
CREATE TEMP TABLE request_copy AS SELECT p FROM c2_state;
GRANT SELECT ON request_copy TO {role};
SET LOCAL ROLE {role};
SELECT public.telegram_browse_claim(p)->>'outcome' FROM request_copy;
DO $$ BEGIN
 BEGIN PERFORM 1 FROM public.telegram_decision_requests; RAISE EXCEPTION 'unexpected direct table access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.telegram_decision_apply((SELECT p FROM request_copy),gen_random_uuid()); RAISE EXCEPTION 'unexpected helper access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
SELECT count(*) FROM public.review_feedback;
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
 WHERE n.nspname='public' AND (p.proname LIKE 'telegram_decision_%' OR p.proname LIKE 'telegram_review_%') AND a.grantee=0 AND a.privilege_type='EXECUTE';
ROLLBACK;
""")
        self.assertEqual(['OK','1','0'],rows)

    def test_linkedin_salary_migration_rewrite_guards(self):
        def prior(file, name, delimiter):
            text=(ROOT/'src/main/resources/db/migration'/file).read_text()
            start=text.index('CREATE ',text.index('CREATE '))
            import re
            found=re.search(r'CREATE (?:OR REPLACE )?FUNCTION public\.'+name+r'\(',text)
            self.assertIsNotNone(found)
            start=found.start()
            body=text[start:text.index(delimiter+';',start)+len(delimiter)+1]
            return body.replace('CREATE FUNCTION','CREATE OR REPLACE FUNCTION',1)
        selection=prior('V43__telegram_browsing_counters.sql','telegram_selection','$selection$')
        card=prior('V45__shared_clarification_reasons.sql','telegram_review_card','$card$')
        projection=prior('V41__himalayas_source_facts.sql','source_facts_projection','$facts$')
        migration=(ROOT/'src/main/resources/db/migration/V49__linkedin_salary_facts.sql').read_text()
        rewrite=migration[migration.index('DO $migration$'):]
        corruptions=[
            ('selection',"'rules-linkedin-location-v1'","'rules-linkedin-location-v0'"),
            ('selection',"IN ('linkedin-alert-v1','linkedin-posting-content-v1')","IN ( 'linkedin-alert-v1','linkedin-posting-content-v1')"),
            ('card',"'rules-linkedin-location-v1'","'rules-linkedin-location-v0'"),
            ('card',"si.input_version = 'linkedin-posting-content-v1'","si.input_version /* changed */ = 'linkedin-posting-content-v1'"),
            ('card',"si.input_version='linkedin-posting-content-v1'","si.input_version/* changed */='linkedin-posting-content-v1'"),
            ('card',"IN ('linkedin-alert-v1','linkedin-posting-content-v1')","IN ( 'linkedin-alert-v1','linkedin-posting-content-v1')"),
            ('card','facts.facts AS source_facts','facts.facts /* changed */ AS source_facts')]
        sql="BEGIN;\n"+projection+"\nCREATE TEMP TABLE acl_before AS SELECT oid,proacl,proowner,prosecdef,proconfig FROM pg_proc WHERE oid IN ('public.telegram_selection'::regproc,'public.telegram_review_card'::regproc,'public.source_facts_projection'::regproc);\n"
        for target,old,new in corruptions:
            self.assertIn(old,selection if target=='selection' else card)
            sql+=(selection.replace(old,new,1) if target=='selection' else selection)+"\n"
            sql+=(card.replace(old,new,1) if target=='card' else card)+"\n"
            sql+="CREATE TEMP TABLE guard_before AS SELECT oid,pg_get_functiondef(oid) body FROM pg_proc WHERE oid IN ('public.telegram_selection'::regproc,'public.telegram_review_card'::regproc);\n"
            sql+="DO $guard$ BEGIN BEGIN EXECUTE $attempt$"+rewrite+"$attempt$; RAISE EXCEPTION 'rewrite incorrectly accepted'; EXCEPTION WHEN OTHERS THEN IF SQLERRM NOT LIKE 'V49 unexpected%' THEN RAISE; END IF; END; END $guard$;\n"
            sql+="SELECT bool_and(pg_get_functiondef(oid)=body) FROM guard_before; DROP TABLE guard_before;\n"
        sql+=selection+"\n"+card+"\n"+rewrite+"\n"
        sql+="SELECT bool_and(p.proacl IS NOT DISTINCT FROM b.proacl AND p.proowner=b.proowner AND p.prosecdef=b.prosecdef AND p.proconfig IS NOT DISTINCT FROM b.proconfig) FROM pg_proc p JOIN acl_before b USING(oid);\n"
        sql+="SELECT position('rules-linkedin-salary-v2' IN pg_get_functiondef('public.telegram_selection'::regproc))>0,position('UNAVAILABLE' IN pg_get_functiondef('public.telegram_review_card'::regproc))>0; ROLLBACK;"
        self.assertEqual(['t']*8+['t|t'],self.sql(sql))

    def test_linkedin_salary_facts_projection_and_context(self):
        query = page.SQL
        for key, value in {'legacy_owner':"''", 'owner':"'c1-owner'", 'profile':"'alex-de'",
                           'source':"'ALL'", 'status':"'ALL'", 'limit':'1', 'offset':'0'}.items():
            query = query.replace(':'+key, value)
        projection = "SELECT (row_to_json(projected)->>'source_facts')::jsonb->'salary'->>'currency',row_to_json(projected)->>'evaluation_state' FROM ("+query+") projected;"
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
UPDATE public.vacancies SET source_namespace='linkedin' WHERE id IN (88001,88002);
UPDATE public.source_items SET source_namespace='linkedin:brightdata',listing_namespace='linkedin',
 input_version=CASE id WHEN 88002 THEN 'linkedin-posting-content-v2' ELSE 'linkedin-posting-content-v1' END WHERE id IN (88001,88002);
UPDATE public.vacancy_evaluations SET country_evidence_policy='country-linkedin-v1',
 policy_version=CASE source_item_id WHEN 88002 THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END WHERE vacancy_id IN (88001,88002);
CREATE TEMP TABLE original AS SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') c;
SELECT c->'sourceFacts'->>'salaryStatus' FROM original;
INSERT INTO public.source_item_facts(source_item_id,facts) VALUES (88002,
 '{"version":"linkedin-salary-facts-v2","salaryStatus":"STATED","sourceField":"description","salary":{"minSalary":210000,"maxSalary":300000,"currency":"USD","period":"year","evidence":"Salary: USD 210,000–300,000 annually"}}'::jsonb);
CREATE TEMP TABLE updated AS SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') c;
SELECT c->'sourceFacts'->'salary'->>'currency',c->'sourceFacts'->>'salaryStatus',c->'sourceFacts'->>'salaryEvidence' FROM updated;
SELECT c->>'assessment' FROM updated;
SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88001,'ALL')->>'assessment';
SELECT (SELECT c->>'contextHash' FROM original)=(SELECT c->>'contextHash' FROM updated);
SELECT public.source_facts_projection(facts,true)->>'salaryEvidence' FROM public.source_item_facts WHERE source_item_id=88002;
/* website_projection */
SELECT NOT (public.source_facts_projection(facts,false) ? 'salaryEvidence') FROM public.source_item_facts WHERE source_item_id=88002;
ROLLBACK;
""".replace("/* website_projection */", self.website_grants()+"SET LOCAL ROLE job_agent_page_reader;"+projection+"RESET ROLE;"))
        self.assertEqual(['UNAVAILABLE','USD|STATED|Salary: USD 210,000–300,000 annually','NEEDS_REVIEW','NEEDS_REVIEW','t',
                          'Salary: USD 210,000–300,000 annually','USD|CURRENT','t'],rows)

    def test_himalayas_facts_projection_and_context(self):
        query = page.SQL
        for key, value in {'legacy_owner':"''", 'owner':"'c1-owner'", 'profile':"'alex-de'",
                           'source':"'ALL'", 'status':"'ALL'", 'limit':'1', 'offset':'0'}.items():
            query = query.replace(':'+key, value)
        projection = "SELECT (row_to_json(projected)->>'source_facts')::jsonb->>'employer' FROM ("+query+") projected;"
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
CREATE TEMP TABLE original AS SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') c;
INSERT INTO public.source_item_facts(source_item_id,facts) VALUES (88002,
 '{"version":"himalayas-facts-v1","employer":"Synthetic advertised employer","salary":{"minSalary":80,"maxSalary":120,"currency":"USD","period":"hourly"},"skills":[{"name":"Java","key":"java","requirement":"MENTIONED","evidence":"Java or Kotlin"}]}'::jsonb);
CREATE TEMP TABLE updated AS SELECT public.telegram_review_card('alex-de','c1-owner',88002,NULL,88002,'ALL') c;
SELECT c->>'employer',c->'sourceFacts'->'salary'->>'period',c->'sourceFacts'->'skills'->0->>'evidence' FROM updated;
SELECT (SELECT c->>'contextHash' FROM original)=(SELECT c->>'contextHash' FROM updated);
SELECT c->'reviewContext'->>'version' FROM updated;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader; END IF; END $$;
GRANT USAGE ON SCHEMA public TO job_agent_page_reader;
GRANT SELECT(source_item_id,facts) ON public.source_item_facts TO job_agent_page_reader;
SET LOCAL ROLE job_agent_page_reader;
SELECT facts->>'employer' FROM public.source_item_facts WHERE source_item_id=88002;
RESET ROLE;
/* website_projection */
SET LOCAL ROLE job_agent_page_reader;
RESET ROLE;
SELECT has_table_privilege('job_agent_page_reader','public.source_item_facts','INSERT');
SELECT NOT EXISTS(SELECT FROM pg_class c CROSS JOIN LATERAL aclexplode(c.relacl) a
 WHERE c.oid='public.source_item_facts'::regclass AND a.grantee=0);
ROLLBACK;
""".replace("/* website_projection */", projection))
        self.assertEqual(['Synthetic advertised employer|hourly|Java or Kotlin','t','review-v1',
                          'Synthetic advertised employer','Synthetic advertised employer','f','t'],rows)

    def test_himalayas_facts_rich_page_and_details(self):
        from unittest.mock import patch
        import test_handler
        import telegram_browsing as ui
        facts = {'version':'himalayas-facts-v1','employer':'Example 技術 employer',
                 'employerVerification':'UNVERIFIED','contract':'Full Time','workload':'38,5 Stunden pro Woche',
                 'arrangement':'REMOTE','remoteEvidence':'überwiegend remote','locationRestrictions':['Germany'],
                 'salary':{'minSalary':80000,'maxSalary':120000,'currency':'EUR','period':'annual',
                           'evidence':'Evidence ' * 500},
                 'summary':'Java und Kotlin für robuste Systeme. 技術 ' * 25,
                 'description':'Full detailed description 技術 ' * 150,
                 'conditions':['Die Arbeit läuft überwiegend remote. Kundentermine finden meist in Frankfurt am Main statt, alle paar Wochen für einzelne Tage.',
                               'Compensation is output-based; experts are paid per task. ' * 8],
                 'skillCandidates':[{'name':'Temporal'+str(i),'key':'temporal'+str(i),'requirement':'REQUIRED',
                     'status':'UNRECOGNIZED','evidence':'Explicit source list: Java, Temporal 技術 ' * 10} for i in range(24)],
                 'unparsedRequirements':[{'text':'Design resilient systems across independent teams 技術 ' * 10,
                     'requirement':'REQUIRED','truncated':False} for _ in range(6)],
                 'skills':[{'name':name,'key':str(i),'requirement':('REQUIRED','PREFERRED','MENTIONED')[i%3],
                            'evidence':('Evidence for '+name+' 技術 ') * 20}
                           for i,name in enumerate(['Java','Kotlin','Spring Boot','Docker','AWS','React']*4)]}
        literal = "'"+json.dumps(facts,ensure_ascii=False).replace("'","''")+"'::jsonb"
        query = page.SQL
        for key,value in {'legacy_owner':"''",'owner':"'c1-owner'",'profile':"'alex-de'",'source':"'ALL'",
                          'status':"'ALL'",'limit':'20','offset':'0'}.items():
            query=query.replace(':'+key,value)
        lookup = page.VACANCY_LOOKUP_SQL
        for key,value in {'legacy_owner':"''",'owner':"'c1-owner'",'profile':"'alex-de'",'source':"'ALL'",
                          'status':"'ALL'",'limit':'1','offset':'0','vacancy_id':'88020'}.items():
            lookup=lookup.replace(':'+key,value)
        fixture = self.c1_sent_menu(isolate_vacancies=True)+self.c1_vacancies()+"""
INSERT INTO public.vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,88001,'himalayas',id::text,'Java Engineer 技術 '||id,'Germany',repeat('a',64)
 FROM generate_series(88003,88020) id;
INSERT INTO public.source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,'himalayas',id::text,'himalayas',id::text,'https://example.test/'||id,now(),
 '{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64) FROM generate_series(88003,88020) id;
INSERT INTO public.vacancy_sources(vacancy_id,source_item_id) SELECT id,id FROM generate_series(88003,88020) id;
INSERT INTO public.vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT id,id,repeat('a',64),'https://himalayas.app/companies/example/jobs/java-engineer-'||id
 FROM generate_series(88001,88020) id ON CONFLICT(vacancy_id) DO UPDATE SET original_url=EXCLUDED.original_url;
INSERT INTO public.source_item_facts(source_item_id,facts) SELECT id,/*facts*/ FROM generate_series(88001,88020) id;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader; END IF; END $$;
""".replace('/*facts*/',literal)
        grants=';'.join(reader.GRANTS)+';GRANT SELECT ('+','.join(feedback.READ_COLUMNS)+') ON public.review_feedback TO job_agent_page_reader;'
        rows=self.sql(fixture+grants+"SET LOCAL ROLE job_agent_page_reader; SELECT row_to_json(projected)::text FROM ("+query+") projected; SELECT row_to_json(projected)::text FROM ("+lookup+") projected; RESET ROLE;"+"""
UPDATE public.telegram_browse_navigation SET view='CARD',vacancy_id=88020,expanded=false,
 context_hash=(public.telegram_review_card('alex-de','c1-owner',88020,NULL,88020,'ALL')->>'contextHash');
SELECT public.telegram_review_screen(account_id,public.telegram_review_card('alex-de','c1-owner',88020,NULL,88020,'ALL'))::text FROM public.telegram_browse_navigation;
UPDATE public.telegram_browse_navigation SET expanded=true;
SELECT public.telegram_review_screen(account_id,public.telegram_review_card('alex-de','c1-owner',88020,NULL,88020,'ALL'))::text FROM public.telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(23,len(rows))
        cells=[]
        for line in rows[:21]:
            values=json.loads(line,object_pairs_hook=lambda pairs:[value for _,value in pairs])
            cells.append([{'isNull':True} if value is None else {'booleanValue':value} if isinstance(value,bool)
                          else {'longValue':value} if isinstance(value,int) else {'stringValue':value} for value in values])
        request=test_handler.event();request['queryStringParameters']['status']='ALL'
        with patch.dict(os.environ,{'DB_CLUSTER_ARN':'synthetic','DB_READER_SECRET_ARN':'synthetic','ACCOUNT_FOUNDATION_ENABLED':'false','COGNITO_ISSUER':'https://synthetic-issuer.test'}):
            response=page.read_page(request,test_handler.FakeDataApi(cells[:20]))
            exact_request=test_handler.event()
            exact_request['queryStringParameters'].update({'status':'ALL','vacancyId':'88020'})
            exact_response=page.read_page(exact_request,test_handler.FakeDataApi(cells[20:]))
        self.assertEqual(200,response['statusCode'])
        body=json.loads(response['body'])
        print('FACTS_PAGE_BYTES',len(response['body'].encode('utf-8')))
        self.assertEqual(20,len(body['items']))
        self.assertEqual(20,len({item['vacancyId'] for item in body['items']}))
        self.assertTrue(all(item['url'].startswith('https://himalayas.app/') for item in body['items']))
        self.assertLessEqual(len(response['body'].encode('utf-8')),page.MAX_BODY)
        for item in body['items']:
            compact=item['sourceFacts']
            self.assertNotIn('skills',compact)
            self.assertNotIn('conditions',compact)
            self.assertNotIn('description',compact)
            self.assertNotIn('salaryEvidence',compact)
            self.assertNotIn('skillCandidates',compact)
            self.assertNotIn('unparsedRequirements',compact)
            self.assertNotIn('skillGroups',compact)
            self.assertTrue(item['detailsAvailable'])
            self.assertLessEqual(len(json.dumps(compact,ensure_ascii=False).encode()),1800)
        # The website list is intentionally smaller than Telegram's compact facts.
        # Its exact lookup must still expose the complete evidence under reader ACLs.
        self.assertEqual(200,exact_response['statusCode'])
        exact_body=json.loads(exact_response['body'])
        self.assertLessEqual(len(exact_response['body'].encode('utf-8')),page.MAX_BODY)
        self.assertEqual(1,len(exact_body['items']))
        exact=exact_body['items'][0]
        self.assertEqual(88020,exact['vacancyId'])
        for key in ('skills','skillGroups','conditions','description','skillCandidates','unparsedRequirements'):
            self.assertIn(key,exact['sourceFacts'])
        self.assertEqual(16,len(exact['sourceFacts']['skillCandidates']))
        self.assertTrue(exact['sourceFacts']['skillCandidatesTruncated'])
        self.assertIn('alle paar Wochen',json.dumps(exact['sourceFacts']))
        compact,details=map(json.loads,rows[-2:])
        self.assertEqual('CARD',compact['view']);self.assertEqual('CARD',details['view'])
        self.assertNotIn('skills',compact['card']['sourceFacts'])
        self.assertIn('skillGroups',compact['card']['sourceFacts'])
        self.assertIn('skills',details['card']['sourceFacts'])
        self.assertEqual(16,len(details['card']['sourceFacts']['skillCandidates']))
        self.assertTrue(details['card']['sourceFacts']['skillCandidatesTruncated'])
        self.assertIn('unparsedRequirements',details['card']['sourceFacts'])
        self.assertNotIn('skillCandidates',compact['card']['sourceFacts'])
        self.assertIn('alle paar Wochen',json.dumps(details['card']['sourceFacts']))
        for screen in (compact,details):
            self.assertLessEqual(len(json.dumps(screen,ensure_ascii=False).encode()),32000)
            for locale in ('en','de','ru'):
                screen['locale']=locale
                rendered=ui.render_screen(screen,None)
                self.assertLessEqual(ui.units(__import__('html').unescape(re.sub('<[^>]*>','',rendered['text']))),3500)
        # Website headline facts agree with Telegram without requiring identical
        # list projections. Compare the shared detailed facts explicitly: Telegram
        # reprojects its transport payload, while website Details projects raw facts.
        self.assertEqual(body['items'][0]['sourceFacts'],{key:value for key,value in
            compact['card']['sourceFacts'].items() if key in body['items'][0]['sourceFacts']})
        self.assertIn('salaryEvidence',exact['sourceFacts'])
        self.assertTrue(exact['sourceFacts']['salaryEvidence'].startswith('Evidence '))
        self.assertLessEqual(len(exact['sourceFacts']['salaryEvidence'].encode('utf-8')),320)
        for key in ('salary','skills','skillGroups','conditions','description','skillCandidates',
                    'unparsedRequirements','skillCandidatesTruncated','unparsedRequirementsTruncated'):
            with self.subTest(shared_detail=key):
                self.assertEqual(exact['sourceFacts'][key],details['card']['sourceFacts'][key])
        self.assertEqual(exact['reviewContext']['hash'],details['card']['contextHash'])


        # The same public examples pass Java extraction, real SQL transport projection,
        # then the final EN/DE/RU renderer, rather than a separate mock formatter.
        examples=json.loads((ROOT/'infra/telegram/card_examples.json').read_text())
        statements=[]
        for card in examples:
            raw="'"+json.dumps(card['sourceFacts'],ensure_ascii=False).replace("'","''")+"'::jsonb"
            statements += ["SELECT public.source_facts_projection("+raw+",false)::text;",
                           "SELECT public.source_facts_projection("+raw+",true)::text;"]
        projections=self.sql('\n'.join(statements));projected=[]
        for index,card in enumerate(examples):
            record={}
            for expanded,key in ((False,'card'),(True,'details')):
                current={**card,'sourceFacts':json.loads(projections[index*2+int(expanded)])}
                record[key]=current
                for locale in ('en','de','ru'):
                    screen={'view':'CARD','profile':'alex-de','locale':locale,'actions':{},'expanded':expanded,'card':current}
                    rendered=ui.render_screen(screen,None)
                    text=__import__('html').unescape(re.sub('<[^>]*>','',rendered['text']))
                    self.assertLessEqual(ui.units(text),3500)
                    self.assertIn(ui.FACT_COPY[locale]['updated']+':',text)
                    self.assertIn(ui.FACT_COPY[locale]['countryUnknown'],text)
                    if expanded and 'rockstardevelopers' in card['url']:
                        self.assertIn('Frankfurt am Main',text);self.assertIn('alle paar Wochen',text)
            projected.append(record)
        output=ROOT/'target/projected-card-examples.json';output.parent.mkdir(exist_ok=True)
        output.write_text(json.dumps(projected,ensure_ascii=False,indent=2))
        print('REAL_CARD_RENDER_CASES',len(examples)*3*2)

    def test_telegram_c1_menu_profiles_locale(self):
        rows = self.sql(self.c1_sent_menu() + """
SELECT c->'screen'->>'view',c->'screen'->>'profile',c->'screen'->>'locale' FROM c1_claim;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_claim(p)->'screen'->>'view' FROM c1_callback;
SELECT public.telegram_browse_process(p||jsonb_build_object('received_at',extract(epoch FROM statement_timestamp())::bigint+30))->>'outcome' FROM c1_callback;
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['MENU|alex-de|en','OK','PROFILES','REPLAY','0'], rows)
        rows = self.sql(self.c1_sent_menu() + """
UPDATE public.telegram_browse_actions SET action='LANG_RU' WHERE action='HELP';
UPDATE c1_callback SET p=jsonb_set(p,'{action}',to_jsonb((SELECT 'c:'||replace(id::text,'-','') FROM public.telegram_browse_actions WHERE action='LANG_RU')));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
SELECT ui_locale FROM public.agent_accounts WHERE role='OWNER';
SELECT profile_id FROM public.telegram_browse_navigation;
ROLLBACK;
""")
        self.assertEqual(['OK','ru','alex-de'],rows)

    def test_telegram_c1_callback_ownership_replay_and_revocation(self):
        rows=self.sql(self.c1_sent_menu()+"""
SELECT public.telegram_browse_process(p||jsonb_build_object('user_id',457,'private_chat_id',457))->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process(jsonb_set(p,'{message_id}','801'))->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process(p||jsonb_build_object('action',NULL))->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process(jsonb_set(p,'{callback_id}','"other"'))->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process(jsonb_set(p,'{update_id}','90003'))->>'outcome' FROM c1_callback;
DO $$ BEGIN PERFORM public.telegram_disconnect_owner((SELECT id FROM public.agent_accounts WHERE role='OWNER')); END $$;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_process((p-'message_date')||jsonb_build_object('update_id',90004))->>'outcome' FROM c1_request;
ROLLBACK;
""")
        self.assertEqual(['SILENT','STALE','INVALID','OK','CONFLICT','STALE','SILENT','INVALID'],rows)
        rows=self.sql(self.c1_sent_menu()+"""
UPDATE public.telegram_browse_actions SET expires_at=statement_timestamp()-interval '1 second';
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
UPDATE public.telegram_browse_actions SET expires_at=statement_timestamp()+interval '1 hour';
UPDATE public.account_profile_grants SET revoked_at=statement_timestamp() WHERE profile_id='alex-de';
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
ROLLBACK;
""")
        self.assertEqual(['STALE','SILENT'],rows)


    def c1_vacancies(self):
        return """
INSERT INTO public.employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE VALUES(88001,'synthetic','c1','Synthetic employer');
INSERT INTO public.vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88001,88001,'himalayas','c1-1','Java <Backend>','Germany',repeat('a',64)),
 (88002,88001,'himalayas','c1-2','Java Backend 2','Austria',repeat('a',64));
INSERT INTO public.source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88001,'himalayas','c1-1','himalayas','c1-1','https://example.test/1',now(),'{"locationRestrictions":["Germany","Austria"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64)),
 (88002,'himalayas','c1-2','himalayas','c1-2','https://example.test/2',now(),'{"locationRestrictions":["Germany","Austria"]}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO public.vacancy_sources(vacancy_id,source_item_id) VALUES(88001,88001),(88002,88002);
INSERT INTO public.evaluation_profiles(profile_id,profile_version,criteria_hash)
 VALUES ('alex-de','selection-v1',repeat('c',64)),('alex-at','selection-v1',repeat('d',64)) ON CONFLICT DO NOTHING;
INSERT INTO public.vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,
 original_url,country_eligibility,country_evidence_policy)
 SELECT v.id,v.id,repeat('a',64),p.profile_id,p.profile_version,p.criteria_hash,
 'rules-himalayas-facts-v1','NEEDS_REVIEW',9,'RESERVE','[]','["SALARY_UNKNOWN"]','[]','https://example.test/'||v.id,
 'CONFIRMED','country-himalayas-facts-v1'
 FROM public.vacancies v CROSS JOIN public.evaluation_profiles p WHERE v.id IN (88001,88002);
INSERT INTO public.vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT id,id,repeat('a',64),'https://example.test/'||CASE id WHEN 88001 THEN '1' ELSE '2' END
 FROM public.vacancies WHERE id IN (88001,88002);
"""

    def website_query(self, cohort, owner="synthetic-owner", legacy="synthetic-owner", profile="alex-de"):
        query, parameters=page.filtered_vacancy_sql(page.BROWSE_DEFAULTS,cohort)
        bindings={"cohort":cohort,"profile":profile,"source":"ALL","status":"ALL","owner":owner,"legacy_owner":legacy,"limit":21,"offset":0}
        for key in sorted(bindings,key=len,reverse=True):
            v=bindings[key];query=query.replace(":"+key,str(v) if isinstance(v,int) else "'"+v.replace("'","''")+"'")
        return query

    def website_grants(self):
        return """
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
 CREATE ROLE job_agent_page_reader; END IF; END $$;
"""+";".join(reader.GRANTS)+";GRANT SELECT ("+",".join(feedback.READ_COLUMNS)+") ON public.review_feedback TO job_agent_page_reader;"

    def test_website_archive_cohort_and_reader(self):
        current=self.website_query("CURRENT");historical=self.website_query("HISTORICAL")
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
UPDATE public.source_items SET created_at=(SELECT started_at-interval '1 second' FROM telegram_intake_boundary) WHERE id=88001;
-- Refetching the old listing later does not change its first observation.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,
 raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE VALUES(88003,'himalayas','refetched-old','himalayas','c1-1','https://example.test/1',now(),'{}','himalayas-search-v1','v1',repeat('b',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88001,88003);
"""+"""
UPDATE vacancy_evaluation_inputs SET expires_at=now()-interval '1 day' WHERE vacancy_id=88002;
UPDATE source_items SET raw_payload=raw_payload||'{"pubDate":"2000-01-01T00:00:00Z"}' WHERE id=88002;
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
OVERRIDING SYSTEM VALUE VALUES (88004,88001,'greenhouse:website','web-4','Unassessed board role','Berlin',repeat('a',64)),
 (88005,88001,'linkedin','12345678','Unassessed alert role','Vienna',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,
 raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE VALUES(88004,'greenhouse:website','web-4','greenhouse:website','web-4','https://example.test/4',now(),'{}','greenhouse-board-v1','v1',repeat('a',64),repeat('a',64)),
 (88005,'linkedin:gmail','web-5','linkedin','12345678','https://www.linkedin.com/jobs/view/12345678/',now(),'{}','linkedin-alert-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88004,88004),(88005,88005);
"""+self.website_grants()+"SET LOCAL ROLE job_agent_page_reader;"+
          "SELECT public.website_vacancy_cohort(88001),public.website_vacancy_cohort(88002);"+
          "SELECT array_agg(vacancy_id ORDER BY vacancy_id) FROM ("+current+") q WHERE vacancy_id IS NOT NULL;"+
          "SELECT array_agg(vacancy_id ORDER BY vacancy_id) FROM ("+historical+") q WHERE vacancy_id IS NOT NULL;"+
          "SELECT has_table_privilege(current_user,'public.telegram_intake_boundary','SELECT'),has_table_privilege(current_user,'public.agent_accounts','SELECT'),has_function_privilege('public','public.website_vacancy_cohort(bigint)','EXECUTE');ROLLBACK;")
        self.assertEqual(['HISTORICAL|CURRENT','{88002,88004,88005}','{88001}','f|f|f'],rows)
        rows=self.sql("BEGIN;TRUNCATE telegram_intake_boundary;"+self.website_grants()+
          "SET LOCAL ROLE job_agent_page_reader;SELECT public.website_vacancy_cohort(NULL),public.website_vacancy_cohort(88001);ROLLBACK;")
        self.assertEqual(['UNAVAILABLE|UNAVAILABLE'],rows)

        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
UPDATE source_items SET created_at=(SELECT started_at FROM telegram_intake_boundary) WHERE id=88001;
SELECT public.website_vacancy_cohort(88001),public.website_vacancy_cohort(88002);ROLLBACK;
""")
        self.assertEqual(['HISTORICAL|CURRENT'],rows)

    def test_website_archive_decisions_and_namespaces(self):
        decisions=self.website_query("DECISIONS");denied=self.website_query("DECISIONS",legacy="")
        other=self.website_query("DECISIONS",owner="another-owner",legacy="")
        at=self.website_query("DECISIONS",profile="alex-at",legacy="")
        inserts="""
UPDATE source_items SET created_at=(SELECT started_at-interval '1 second' FROM telegram_intake_boundary) WHERE id IN (88001,88002);
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision)
SELECT gen_random_uuid(),88002,e.id,'alex-de',e.profile_version,e.vacancy_revision,'INTERESTED'
 FROM vacancy_evaluations e WHERE vacancy_id=88002 AND profile_id='alex-de';
"""
        ctx=page.review_context_sql("88001").replace(":profile","'alex-de'")
        save=page.INSERT_FEEDBACK_SET_SQL
        values={"request":str(uuid.uuid4()),"profile":"alex-de","vacancy":88001,"decision":"NEED_MORE_INFO",
                "reason":"SALARY_UNKNOWN","selected_reasons":'["SALARY_UNKNOWN","OTHER"]',"owner":"synthetic-owner"}
        save=save.replace(":context_hash","(SELECT context_hash FROM ("+ctx+") current_context)")
        for key in sorted(values,key=len,reverse=True):
            value=values[key];save=save.replace(":"+key,str(value) if isinstance(value,int) else "'"+value.replace("'","''")+"'")
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+inserts+save+";"+self.website_grants()+
            "SET LOCAL ROLE job_agent_page_reader;"+
            "SELECT array_agg(vacancy_id ORDER BY vacancy_id) FROM ("+decisions+") q WHERE vacancy_id IS NOT NULL;"+
            "SELECT owner_reasons::jsonb FROM ("+decisions+") q WHERE vacancy_id=88001;"+
            "SELECT array_agg(vacancy_id ORDER BY vacancy_id) FROM ("+denied+") q WHERE vacancy_id IS NOT NULL;"+
            "SELECT count(vacancy_id) FROM ("+other+") q;"+
            "SELECT count(vacancy_id) FROM ("+at+") q;"+
            "SELECT count(vacancy_id) FROM ("+self.website_query("CURRENT")+") q;ROLLBACK;")
        self.assertEqual(['{88001,88002}','["SALARY_UNKNOWN", "OTHER"]','{88001}','0','0','0'],rows)

    def test_telegram_c1_navigation_and_context(self):
        # Isolate all four scenarios, including EMPTY, inside their own rollback transaction.
        # TRUNCATE and its cascades roll back on psql session exit even after SQL failure.
        rows=self.sql(self.c1_sent_menu(isolate_vacancies=True)+self.c1_vacancies()+"""
UPDATE c1_callback SET p=jsonb_set(p,'{action}',to_jsonb((SELECT 'c:'||replace(id::text,'-','') FROM public.telegram_browse_actions WHERE action='SHOW')));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
CREATE TEMP TABLE card_claim AS SELECT public.telegram_browse_claim(p) c FROM c1_callback;
SELECT c->'screen'->'card'->>'vacancyId',c->'screen'->'card'->>'url',c->'screen'->>'view' FROM card_claim;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p||jsonb_build_object('claim',(SELECT c->>'claim' FROM card_claim),'result','DELIVERED','delivered_message_id',800) FROM c1_callback)); END $$;
UPDATE c1_callback SET p=p||jsonb_build_object('update_id',90003,'action',(SELECT c->'screen'->'actions'->>'DETAILS' FROM card_claim));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
CREATE TEMP TABLE details_claim AS SELECT public.telegram_browse_claim(p) c FROM c1_callback;
SELECT c->'screen'->>'expanded',c->'screen'->'card'->>'vacancyId' FROM details_claim;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p||jsonb_build_object('claim',(SELECT c->>'claim' FROM details_claim),'result','DELIVERED','delivered_message_id',800) FROM c1_callback)); END $$;
INSERT INTO public.vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88003,88001,'himalayas','c1-new','New arrival','Austria',repeat('a',64));
INSERT INTO public.source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(88003,'himalayas','c1-new','himalayas','c1-new','https://example.test/new',now(),'{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO public.vacancy_sources(vacancy_id,source_item_id) VALUES(88003,88003);
UPDATE c1_callback SET p=p||jsonb_build_object('update_id',90004,'action',(SELECT c->'screen'->'actions'->>'NEXT' FROM details_claim));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
CREATE TEMP TABLE next_claim AS SELECT public.telegram_browse_claim(p) c FROM c1_callback;
SELECT c->'screen'->'card'->>'vacancyId' FROM next_claim;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p||jsonb_build_object('claim',(SELECT c->>'claim' FROM next_claim),'result','DELIVERED','delivered_message_id',800) FROM c1_callback)); END $$;
SELECT c->'screen'->'actions' ? 'NEXT',c->'screen'->'actions' ? 'BACK' FROM next_claim;
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['OK','88002|https://example.test/2|CARD','OK','true|88002','OK','88001','f|t','0'],rows)
        rows=self.sql(self.c1_sent_menu(isolate_vacancies=True)+"""
UPDATE c1_callback SET p=jsonb_set(p,'{action}',to_jsonb((SELECT 'c:'||replace(id::text,'-','') FROM public.telegram_browse_actions WHERE action='SHOW')));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
SELECT public.telegram_browse_claim(p)->'screen'->>'view' FROM c1_callback;
ROLLBACK;
""")
        self.assertEqual(['OK','EMPTY'],rows)
        rows=self.sql(self.c1_sent_menu(isolate_vacancies=True)+self.c1_vacancies()+"""
UPDATE c1_callback SET p=jsonb_set(p,'{action}',to_jsonb((SELECT 'c:'||replace(id::text,'-','') FROM public.telegram_browse_actions WHERE action='SHOW')));
DO $$ BEGIN PERFORM public.telegram_browse_process((SELECT p FROM c1_callback)); END $$;
CREATE TEMP TABLE cc AS SELECT public.telegram_browse_claim(p) c FROM c1_callback;
DO $$ BEGIN PERFORM public.telegram_browse_complete((SELECT p||jsonb_build_object('claim',(SELECT c->>'claim' FROM cc),'result','DELIVERED','delivered_message_id',800) FROM c1_callback)); END $$;
UPDATE public.vacancies SET title='Changed source title' WHERE id=88002;
UPDATE c1_callback SET p=p||jsonb_build_object('update_id',90003,'action',(SELECT c->'screen'->'actions'->>'DETAILS' FROM cc));
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_callback;
SELECT count(*) FROM public.telegram_browse_receipts;
ROLLBACK;
""")
        self.assertEqual(['STALE','2'],rows)
        rows=self.sql(self.c1_fixture(isolate_vacancies=True)+self.c1_vacancies()+"""
-- Legacy feedback retains a real historical evaluation identity, without owner/context attribution.
INSERT INTO public.evaluation_profiles(profile_id,profile_version,criteria_hash,first_seen_at)
VALUES('alex-de','c1-legacy',repeat('b',64),statement_timestamp()-interval '1 day');
INSERT INTO public.vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url)
VALUES(88002,88002,repeat('b',64),'alex-de','c1-legacy',repeat('b',64),'rules-v3',
 'NEEDS_REVIEW',1,'RESERVE','[]','[]','[]','https://example.test/2');
INSERT INTO public.review_feedback(request_id,vacancy_id,evaluation_id,profile_id,
 profile_version,vacancy_revision,owner_decision,owner_reason)
SELECT gen_random_uuid(),88002,id,'alex-de',profile_version,vacancy_revision,'NOT_INTERESTED','OTHER'
FROM public.vacancy_evaluations WHERE vacancy_id=88002 AND profile_version='c1-legacy';
SELECT public.telegram_browse_card('alex-de','c1-owner',88002)->>'vacancyId';
CREATE TEMP TABLE tester AS SELECT * FROM public.telegram_create_tester(gen_random_uuid(),statement_timestamp()+interval '1 day');
CREATE TEMP TABLE tester_card AS SELECT public.telegram_browse_card('alex-de',feedback_namespace,88002) c FROM tester;
SELECT c->>'vacancyId',c->>'decision' FROM tester_card;
INSERT INTO public.review_feedback(request_id,vacancy_id,profile_id,owner_decision,owner_reason,
 evaluation_id,profile_version,vacancy_revision,owner_subject,source_item_id,context_version,context_hash,review_context)
SELECT gen_random_uuid(),88002,'alex-de','NEED_MORE_INFO','ROLE_DETAILS_UNKNOWN',
 (c->'reviewContext'->>'evaluation')::bigint,c->'reviewContext'->>'profileVersion',c->'reviewContext'->>'revision',
 c->'reviewContext'->>'owner',(c->'reviewContext'->>'source')::bigint,'review-v1',c->>'contextHash',c->'reviewContext' FROM tester_card;
SELECT public.telegram_browse_card('alex-de',feedback_namespace,88002)->>'decision' FROM tester;
SELECT public.telegram_browse_card('alex-de','c1-owner',88002)->>'vacancyId';
SELECT count(*) FROM public.review_feedback;
ROLLBACK;
""")
        self.assertEqual(['88001','88002|','NEED_MORE_INFO','88001','2'],rows)



    def test_telegram_c1_navigation_and_context_with_preexisting_vacancies(self):
        # A committed, browseable predecessor must survive every isolated scenario.
        # Register targeted cleanup before creating it, including on assertion failure.
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.vacancy_sources WHERE vacancy_id IN
 (SELECT id FROM public.vacancies WHERE id=87001 AND listing_id='c1-preexisting-isolation');
DELETE FROM public.source_items WHERE id=87001 AND source_item_id='c1-preexisting-isolation';
DELETE FROM public.vacancies WHERE id=87001 AND listing_id='c1-preexisting-isolation';
DELETE FROM public.employers WHERE id=87001 AND external_id='c1-preexisting-isolation';
"""))
        self.sql("""
INSERT INTO public.employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE
VALUES(87001,'synthetic','c1-preexisting-isolation','Pre-existing employer');
INSERT INTO public.vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
OVERRIDING SYSTEM VALUE VALUES(87001,87001,'himalayas','c1-preexisting-isolation',
 'Pre-existing Java vacancy','Germany',repeat('c',64));
INSERT INTO public.source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE VALUES(87001,'himalayas','c1-preexisting-isolation','himalayas',
 'c1-preexisting-isolation','https://example.test/preexisting',statement_timestamp(),
 '{}','himalayas-search-v1','v1',repeat('c',64),repeat('c',64));
INSERT INTO public.vacancy_sources(vacancy_id,source_item_id) VALUES(87001,87001);
""")
        snapshot_sql = """
SELECT jsonb_build_object('vacancy',to_jsonb(v),'source',to_jsonb(s),
 'employer',to_jsonb(e),'link',to_jsonb(l),
 'vacancies',(SELECT count(*) FROM public.vacancies),
 'sources',(SELECT count(*) FROM public.source_items),
 'feedback',(SELECT count(*) FROM public.review_feedback))::text
FROM public.vacancies v JOIN public.source_items s ON s.id=87001
JOIN public.employers e ON e.id=v.employer_id
JOIN public.vacancy_sources l ON l.vacancy_id=v.id AND l.source_item_id=s.id
WHERE v.id=87001;
"""
        before = self.sql(snapshot_sql)
        self.assertEqual(1, len(before))
        # Without isolation this is precisely another card after 88001, and EMPTY
        # would also be false. Do not mask the problem by changing production filters.
        self.assertEqual(['87001'], self.sql("""
SELECT public.telegram_browse_card('alex-de','c1-owner',88002,88001)->>'vacancyId';
"""))
        self.addCleanup(lambda: self.assertEqual(before, self.sql(snapshot_sql)))
        self.test_telegram_c1_navigation_and_context()
        self.assertEqual(before, self.sql(snapshot_sql))
        # Exercise rollback when psql exits on an error after the transactional TRUNCATE.
        with self.assertRaisesRegex(AssertionError, 'division by zero'):
            self.sql(self.c1_fixture(isolate_vacancies=True) + "SELECT 1/0;")
        self.assertEqual(before, self.sql(snapshot_sql))

    def test_telegram_c1_delivery_uncertainty(self):
        rows=self.sql(self.c1_fixture()+"""
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_request;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c1_request;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c1_request;
SELECT public.telegram_browse_reconcile(p)->>'state' FROM c1_request;
SELECT public.telegram_browse_process(jsonb_set(p,'{update_id}','90002'))->>'outcome' FROM c1_request;
SELECT public.telegram_browse_claim(jsonb_set(p,'{update_id}','90002'))->>'outcome' FROM c1_request;
ROLLBACK;
""")
        self.assertEqual(['OK','OK','UNCERTAIN','UNCERTAIN','OK','OK'],rows)
        # Help retains the pre-existing proven-nondelivery retry contract;
        # ordinary Start's single-send terminal behavior is covered separately.
        rows=self.sql(self.c1_fixture()+"""
UPDATE c1_request SET p=p||'{"kind":"HELP"}'::jsonb;
DO $$ DECLARE q jsonb; c jsonb; BEGIN
 SELECT p INTO q FROM c1_request;
 PERFORM public.telegram_browse_process(q);
 FOR i IN 1..3 LOOP
  c:=public.telegram_browse_claim(q);
  PERFORM public.telegram_browse_complete(q||jsonb_build_object('claim',c->>'claim','result','PROVEN_NOT_DELIVERED','delivered_message_id',NULL));
 END LOOP;
END $$;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c1_request;
SELECT attempts,state FROM public.telegram_browse_receipts;
ROLLBACK;
""")
        self.assertEqual(['FAILED_PERMANENT','3|FAILED_PERMANENT'],rows)

    def test_telegram_c1_concurrent_duplicate(self):
        # Register cleanup before committed fixtures; preserve unrelated roles/data.
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.telegram_browse_receipts WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.telegram_browse_actions WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.telegram_browse_navigation WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.telegram_update_receipts WHERE bot_id='123' AND update_id=990101;
DELETE FROM public.telegram_link_audit WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.telegram_account_links WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.account_external_identities WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.account_profile_grants WHERE account_id IN (SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
DELETE FROM public.agent_accounts WHERE feedback_namespace='c1-race';
"""))
        self.sql("""
DO $$ DECLARE a uuid; BEGIN
 a:=public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','c1-race');
 PERFORM public.telegram_issue_link(a,'123','OWNER_CONNECT',990101,sha256(convert_to('c1-race','UTF8')));
 PERFORM public.telegram_process_update('123',990101,'START_LINK',sha256(convert_to('c1-race','UTF8')),990101,990101);
END $$;
""")
        command=['docker','exec','-i',self.container,'psql','-X','-q','-A','-t','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent']
        gate=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,bufsize=1)
        def close_gate():
            if gate.poll() is None:
                gate.kill(); gate.communicate(timeout=5)
            for stream in (gate.stdin,gate.stdout,gate.stderr):
                if stream and not stream.closed:
                    stream.close()
        self.addCleanup(close_gate)
        gate.stdin.write("BEGIN; SELECT pg_advisory_xact_lock(hashtextextended('123:990102',39)); SELECT 'GATE';\n")
        gate.stdin.flush()
        for _ in range(3):
            if gate.stdout.readline().strip()=='GATE':
                break
        else:
            self.fail('C1 update gate was not acquired')
        request=json.dumps({'v':2,'bot_id':'123','update_id':990102,'kind':'MENU','user_id':990101,
                            'private_chat_id':990101,'received_at':int(time.time()),'message_date':int(time.time())})
        statement="SELECT public.telegram_browse_process('"+request+"'::jsonb)->>'outcome';"
        results=[None,None]
        def submit(index):
            results[index]=subprocess.run(command,input=statement,text=True,capture_output=True,timeout=15)
        threads=[threading.Thread(target=submit,args=(i,),daemon=True) for i in range(2)]
        # Join before fixture cleanup even after an assertion failure.
        self.addCleanup(lambda: [t.join(timeout=20) for t in threads if t.ident is not None])
        for t in threads:
            t.start()
        for _ in range(40):
            waiting=self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname='job_agent' AND wait_event_type='Lock' AND query LIKE '%telegram_browse_process%';")[0]
            if waiting=='2':
                break
            time.sleep(0.05)
        else:
            self.fail('Two C1 calls did not reach the held update gate')
        gate.stdin.write('COMMIT;\n'); gate.stdin.flush()
        for t in threads:
            t.join(timeout=15)
            self.assertFalse(t.is_alive())
        for result in results:
            self.assertEqual(0,result.returncode,safe_error(result.stderr))
        self.assertEqual(['OK','REPLAY'],sorted(r.stdout.strip() for r in results))
        self.assertEqual(['1','1'],self.sql("""
SELECT count(*) FROM public.telegram_browse_receipts WHERE bot_id='123' AND update_id=990102;
SELECT count(*) FROM public.telegram_browse_navigation WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='c1-race');
"""))

    def test_telegram_c1_runtime_acl(self):
        role='c1_worker_'+uuid.uuid4().hex[:12]
        grant=';\n'.join(f'GRANT EXECUTE ON FUNCTION {name} TO {role}' for name in telegram_worker_prep.BROWSE_FUNCTIONS)+';\n'
        rows=self.sql(self.c1_fixture()+f"CREATE ROLE {role} NOLOGIN NOINHERIT; GRANT USAGE ON SCHEMA public TO {role};\n"+grant+f"""
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
 WHERE n.nspname='public' AND p.proname LIKE 'telegram_browse_%' AND a.grantee=0 AND a.privilege_type='EXECUTE';
GRANT SELECT ON c1_request TO {role};
SET LOCAL ROLE {role};
SELECT public.telegram_browse_process(p)->>'outcome' FROM c1_request;
SELECT public.telegram_browse_claim(p)->>'outcome' FROM c1_request;
DO $$ BEGIN
 BEGIN PERFORM 1 FROM public.telegram_browse_navigation; RAISE EXCEPTION 'unexpected table access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.telegram_browse_card('alex-de','c1-owner',0); RAISE EXCEPTION 'unexpected helper access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN PERFORM public.telegram_create_tester(gen_random_uuid(),now()+interval '1 day'); RAISE EXCEPTION 'unexpected admin access'; EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
ROLLBACK;
""")
        self.assertEqual(['0','OK','OK'],rows)

    def test_telegram_b2c3_worker_recovery_privileges(self):
        # All role/ACL changes are in one psql transaction; even a psql failure
        # closes the session and rolls them back. No pre-existing role is touched.
        role = f"b2c3_worker_{uuid.uuid4().hex[:12]}"
        role_sql = telegram_worker_prep.ROLE_STATE_SQL.replace(telegram_worker_prep.ROLE, role)
        public_sql = telegram_worker_prep.PUBLIC_STATE_SQL
        functions = telegram_worker_prep.FUNCTIONS
        statements = ["BEGIN", "REVOKE CONNECT ON DATABASE job_agent FROM PUBLIC",
            "REVOKE USAGE ON SCHEMA public FROM PUBLIC",
            f"CREATE ROLE {role} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION",
            public_sql, role_sql,
            f"GRANT CONNECT ON DATABASE job_agent TO {role}",
            f"GRANT USAGE ON SCHEMA public TO {role}"]
        statements += [f"GRANT EXECUTE ON FUNCTION {name} TO {role}" for name in functions]
        statements += [role_sql,
            f"GRANT SELECT ON public.agent_accounts TO {role}", role_sql,
            f"REVOKE SELECT ON public.agent_accounts FROM {role}",
            f"GRANT SELECT (role) ON public.agent_accounts TO {role}", role_sql,
            f"REVOKE SELECT (role) ON public.agent_accounts FROM {role}",
            f"GRANT USAGE ON SEQUENCE public.account_external_identities_id_seq TO {role}", role_sql,
            f"REVOKE USAGE ON SEQUENCE public.account_external_identities_id_seq FROM {role}",
            f"GRANT EXECUTE ON FUNCTION public.telegram_create_tester(uuid,timestamptz) TO {role}", role_sql,
            f"REVOKE EXECUTE ON FUNCTION public.telegram_create_tester(uuid,timestamptz) FROM {role}",
            f"GRANT CREATE ON DATABASE job_agent TO {role}", role_sql,
            f"REVOKE CREATE ON DATABASE job_agent FROM {role}",
            f"GRANT CREATE ON SCHEMA public TO {role}", role_sql,
            f"REVOKE CREATE ON SCHEMA public FROM {role}",
            f"GRANT pg_read_all_data TO {role}", role_sql,
            f"REVOKE pg_read_all_data FROM {role}",
            "GRANT SELECT ON public.agent_accounts TO PUBLIC", public_sql,
            "ROLLBACK"]
        rows = self.sql(";\n".join(statements) + ";")
        public_initial = json.loads(rows[0])
        self.assertTrue(all(value == 0 for value in public_initial.values()))
        partial = json.loads(rows[1])
        telegram_worker_prep.validate_recoverable_role(partial)
        with self.assertRaises(RuntimeError):
            telegram_worker_prep.validate_role(partial)
        telegram_worker_prep.validate_role(json.loads(rows[2]))
        for row in rows[3:-1]:
            with self.assertRaises(RuntimeError):
                telegram_worker_prep.validate_recoverable_role(json.loads(row))
        self.assertGreater(json.loads(rows[-1])["tableAccess"], 0)
        self.assertEqual("f", self.sql(f"SELECT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='{role}');")[0])

    def test_telegram_b2c3_admission_select(self):
        owner = "10000000-0000-4000-8000-000000000001"
        tester = "10000000-0000-4000-8000-000000000002"
        suspended = "10000000-0000-4000-8000-000000000003"
        query = telegram_operator.ADMISSION_SQL.replace(":bot", "$1")
        setup = f"""
BEGIN;
INSERT INTO public.agent_accounts(id,role,state,feedback_namespace) VALUES
 ('{owner}','OWNER','ACTIVE','synthetic_b2c3_owner'),
 ('{tester}','TESTER','ACTIVE','acct_10000000000040008000000000000002'),
 ('{suspended}','TESTER','SUSPENDED','acct_10000000000040008000000000000003');
INSERT INTO public.account_profile_grants(account_id,profile_id,can_browse,can_decide,expires_at)
 VALUES ('{owner}','alex-de',true,true,statement_timestamp()-interval '1 day'),
 ('{tester}','alex-at',true,true,statement_timestamp()+interval '1 day');
INSERT INTO public.account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id,state,revoked_at)
 VALUES ('{owner}','TELEGRAM','123',101,101,'ACTIVE',NULL),
 ('{tester}','TELEGRAM','123',201,201,'ACTIVE',NULL),
 ('{owner}','TELEGRAM','123',102,102,'REVOKED',statement_timestamp()),
 ('{suspended}','TELEGRAM','123',301,301,'ACTIVE',NULL);
INSERT INTO public.telegram_account_links(account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,issued_at,capture_deadline,state)
 VALUES ('{owner}','123','OWNER_CONNECT',111,sha256('b2c3-issued'::bytea),
 statement_timestamp(),statement_timestamp()+interval '15 minutes','ISSUED'),
 ('{suspended}','123','TESTER_CONNECT',311,sha256('b2c3-suspended'::bytea),
 statement_timestamp(),statement_timestamp()+interval '15 minutes','ISSUED');
INSERT INTO public.telegram_account_links(account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,issued_at,capture_deadline,state,finished_at)
 VALUES ('{owner}','123','OWNER_CONNECT',112,sha256('b2c3-cancelled'::bytea),
 statement_timestamp()-interval '1 minute',statement_timestamp()+interval '14 minutes',
 'CANCELLED',statement_timestamp()),
 ('{owner}','123','OWNER_CONNECT',113,sha256('b2c3-locked'::bytea),
 statement_timestamp()-interval '1 minute',statement_timestamp()+interval '14 minutes',
 'LOCKED',statement_timestamp()),
 ('{owner}','123','OWNER_CONNECT',114,sha256('b2c3-expired'::bytea),
 statement_timestamp()-interval '16 minutes',statement_timestamp()-interval '1 minute',
 'EXPIRED',statement_timestamp());
INSERT INTO public.telegram_account_links(account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,issued_at,capture_deadline,state,candidate_telegram_user_id,candidate_private_chat_id,
 captured_at,confirmation_deadline,code_verifier)
 VALUES ('{tester}','123','TESTER_CONNECT',211,sha256('b2c3-captured'::bytea),
 statement_timestamp()-interval '1 minute',statement_timestamp()+interval '14 minutes',
 'CAPTURED',211,211,statement_timestamp(),statement_timestamp()+interval '30 minutes',sha256('code'::bytea));
INSERT INTO public.telegram_account_links(account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,issued_at,capture_deadline,state,candidate_telegram_user_id,candidate_private_chat_id,
 captured_at,confirmation_deadline,confirmed_identity_id,finished_at)
 VALUES ('{owner}','123','OWNER_CONNECT',101,sha256('b2c3-confirmed'::bytea),
 statement_timestamp()-interval '1 minute',statement_timestamp()+interval '14 minutes',
 'CONFIRMED',101,101,statement_timestamp(),statement_timestamp()+interval '30 minutes',
 (SELECT id FROM public.account_external_identities WHERE telegram_user_id=101),statement_timestamp());
PREPARE b2c3_admission(text) AS SELECT coalesce(
 string_agg(user_id || ':' || role, ',' ORDER BY user_id),'-') FROM ({query}) q;
EXECUTE b2c3_admission('123');
EXECUTE b2c3_admission('999');
UPDATE public.telegram_account_links SET issued_at=statement_timestamp()-interval '15 minutes',
 capture_deadline=statement_timestamp() WHERE expected_telegram_user_id=111;
UPDATE public.telegram_account_links SET captured_at=statement_timestamp()-interval '30 minutes',
 confirmation_deadline=statement_timestamp() WHERE expected_telegram_user_id=211;
EXECUTE b2c3_admission('123');
UPDATE public.telegram_account_links SET state='EXPIRED',finished_at=statement_timestamp()
 WHERE expected_telegram_user_id=111;
UPDATE public.telegram_account_links SET state='EXPIRED',code_verifier=NULL,
 finished_at=statement_timestamp() WHERE expected_telegram_user_id=211;
INSERT INTO public.telegram_account_links(account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,issued_at,capture_deadline,state)
 VALUES ('{owner}','999','OWNER_CONNECT',901,sha256('b2c3-other-bot'::bytea),
 statement_timestamp(),statement_timestamp()+interval '15 minutes','ISSUED');
EXECUTE b2c3_admission('123');
EXECUTE b2c3_admission('999');
ROLLBACK;
"""
        rows = self.sql(setup)
        self.assertEqual("101:OWNER,111:OWNER,201:TESTER,211:TESTER", rows[0])
        self.assertEqual("-", rows[1])
        self.assertEqual("101:OWNER,201:TESTER", rows[2])
        self.assertEqual("101:OWNER,201:TESTER", rows[3])
        self.assertEqual("901:OWNER", rows[4])
        self.assertEqual("0", self.sql("SELECT count(*) FROM public.agent_accounts WHERE feedback_namespace='synthetic_b2c3_owner';")[0])

    def test_telegram_b2b_pending_account_selector_and_runtime_role(self):
        role = f"b2b_runtime_{uuid.uuid4().hex[:16]}"
        replacement = (ROOT / "src/main/resources/db/migration" /
                       "V37__telegram_pending_account_lookup.sql").read_text()
        rows = self.sql(f"""
BEGIN;
INSERT INTO public.agent_accounts(id,role,feedback_namespace) VALUES
 ('00000000-0000-4000-8000-000000000020','OWNER','synthetic-owner'),
 ('00000000-0000-4000-8000-000000000010','TESTER','acct_00000000000040008000000000000010');
INSERT INTO public.account_profile_grants(account_id,profile_id,can_browse,can_decide,expires_at)
 SELECT id,'alex-de',true,true,
  CASE WHEN role='TESTER' THEN created_at + interval '1 day' ELSE NULL END
 FROM public.agent_accounts;
WITH moments AS (SELECT statement_timestamp() AS ts), fixtures AS (
 SELECT '00000000-0000-4000-8000-000000000100'::uuid AS link_id,
        '00000000-0000-4000-8000-000000000020'::uuid AS account_id,
        'OWNER_CONNECT'::text AS purpose,'b2b-owner'::text AS token
 UNION ALL
 SELECT '00000000-0000-4000-8000-000000000200'::uuid,
        '00000000-0000-4000-8000-000000000010'::uuid,
        'TESTER_CONNECT'::text,'b2b-tester'::text)
INSERT INTO public.telegram_account_links(id,account_id,bot_id,purpose,expected_telegram_user_id,
 token_digest,state,issued_at,capture_deadline,candidate_telegram_user_id,
 candidate_private_chat_id,captured_at,confirmation_deadline,code_verifier)
SELECT f.link_id,f.account_id,'123',f.purpose,9901,sha256(convert_to(f.token,'UTF8')),
 'CAPTURED',m.ts-interval '1 minute',m.ts+interval '14 minutes',9901,9901,
 m.ts,m.ts+interval '30 minutes',sha256(convert_to('synthetic-verifier','UTF8'))
FROM fixtures f CROSS JOIN moments m;
-- Old V36 picked the smaller link ID (owner); V35 picks the smaller account ID (tester).
SELECT (SELECT l.account_id FROM public.telegram_account_links l
        WHERE l.candidate_telegram_user_id=9901 ORDER BY l.id LIMIT 1)=
       '00000000-0000-4000-8000-000000000020'::uuid,
       (SELECT l.account_id FROM public.telegram_account_links l
        JOIN public.agent_accounts a ON a.id=l.account_id
        WHERE l.candidate_telegram_user_id=9901 ORDER BY a.id,l.id LIMIT 1)=
       '00000000-0000-4000-8000-000000000010'::uuid;
SELECT connection_state FROM public.telegram_connection_status('123',9901,9901);
CREATE ROLE {role} NOINHERIT;
GRANT USAGE ON SCHEMA public TO {role};
GRANT EXECUTE ON FUNCTION public.telegram_process_update(text,bigint,text,bytea,bigint,bigint),
 public.telegram_claim_reply(text,bigint,text,bytea,bigint,bigint,uuid) TO {role};
SELECT has_function_privilege('{role}',
 'public.telegram_process_update(text,bigint,text,bytea,bigint,bigint)','EXECUTE');
{replacement}
SELECT has_function_privilege('{role}',
 'public.telegram_process_update(text,bigint,text,bytea,bigint,bigint)','EXECUTE');
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='public' AND has_function_privilege('{role}',p.oid,'EXECUTE');
SET LOCAL ROLE {role};
SELECT outcome,message_key FROM public.telegram_process_update('123',9901,'STATUS',NULL,9901,9901);
SELECT outcome,message_key FROM public.telegram_claim_reply('123',9901,'STATUS',NULL,9901,9901,NULL);
RESET ROLE;
SELECT (SELECT account_id FROM public.telegram_update_receipts WHERE update_id=9901)=
 '00000000-0000-4000-8000-000000000010'::uuid;
SELECT count(*) FROM pg_proc p CROSS JOIN LATERAL
 aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
 WHERE p.proname IN ('telegram_process_update','telegram_claim_reply')
 AND acl.grantee=0 AND acl.privilege_type='EXECUTE';
ROLLBACK;
""")
        self.assertEqual(["t|t", "PENDING_CONFIRMATION", "t", "t", "2",
                          "OK|STATUS_PENDING_CONFIRMATION", "OK|STATUS_PENDING_CONFIRMATION",
                          "t", "0"], rows)

    def test_telegram_b2a_constraints_and_rollback(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT public.telegram_command_fingerprint('123',7,'STATUS',NULL,456,456) IS NOT NULL,
 public.telegram_command_fingerprint('123',7,'STATUS',decode(repeat('a',64),'hex'),456,456) IS NULL,
 public.telegram_command_fingerprint('123',7,'START_LINK',NULL,456,456) IS NULL,
 public.telegram_command_fingerprint('123',7,'START_LINK',decode(repeat('a',64),'hex'),456,456) IS NOT NULL;
SELECT encode(public.telegram_command_fingerprint('123',7,'STATUS',NULL,456,456),'hex');
SELECT outcome FROM public.telegram_process_update('123',NULL,'STATUS',NULL,456,456);
SELECT outcome FROM public.telegram_process_update('123',7,'STATUS',decode(repeat('a',64),'hex'),456,456);
SELECT outcome FROM public.telegram_process_update('123',7,'STATUS',NULL,456,NULL);
SELECT outcome FROM public.telegram_process_update('123',7,'UNSUPPORTED',NULL,456,456);
SELECT count(*) FROM public.telegram_update_receipts;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',456,sha256(convert_to('rollback-token','UTF8')));
CREATE FUNCTION public.synthetic_b2a_fail() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'synthetic receipt failure'; END; $$;
CREATE TRIGGER synthetic_b2a_fail BEFORE INSERT ON public.telegram_update_receipts
 FOR EACH ROW EXECUTE FUNCTION public.synthetic_b2a_fail();
DO $$ BEGIN
  BEGIN
    PERFORM public.telegram_process_update('123',8,'START_LINK',
      sha256(convert_to('rollback-token','UTF8')),456,456);
    RAISE EXCEPTION 'expected failure';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM='expected failure' THEN RAISE; END IF;
  END;
END $$;
SELECT state FROM public.telegram_account_links;
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CAPTURE';
SELECT count(*) FROM public.telegram_update_receipts;
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual("t|t|t|t", rows[1])
        import hashlib
        self.assertEqual(hashlib.sha256(b"v1|123|7|STATUS|-|456|456").hexdigest(), rows[2])
        self.assertEqual(["INVALID"] * 4 + ["0", "OK", "ISSUED", "0", "0"], rows[3:])

    def test_telegram_b2a_process_dedup_and_silent(self):
        rows = self.sql("""
BEGIN;
SELECT account_id::text FROM public.telegram_create_tester(gen_random_uuid(),
 statement_timestamp()+interval '1 day');
UPDATE public.agent_accounts SET ui_locale='de' WHERE role='TESTER' AND state='ACTIVE';
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER' AND state='ACTIVE'),
 '123','TESTER_CONNECT',456,sha256(convert_to('b2a-token','UTF8')));
SELECT outcome FROM public.telegram_process_update('123',10,'START_LINK',
 sha256(convert_to('b2a-token','UTF8')),457,457);
SELECT count(*) FROM public.telegram_update_receipts;
CREATE TEMP TABLE first_process AS SELECT * FROM public.telegram_process_update('123',10,'START_LINK',
 sha256(convert_to('b2a-token','UTF8')),456,456);
SELECT outcome,message_key,ui_locale,length(confirmation_code),claim_capability IS NOT NULL
 FROM first_process;
SELECT count(*),state FROM public.telegram_account_links GROUP BY state;
SELECT position((SELECT confirmation_code FROM first_process) in
 (SELECT to_jsonb(r)::text FROM public.telegram_update_receipts r WHERE update_id=10));
SELECT outcome,confirmation_code IS NULL,claim_capability IS NULL
 FROM public.telegram_process_update('123',10,'START_LINK',
 sha256(convert_to('b2a-token','UTF8')),456,456);
SELECT outcome,confirmation_code IS NULL,claim_capability IS NULL
 FROM public.telegram_process_update('123',10,'STATUS',NULL,456,456);
SELECT outcome,message_key,ui_locale FROM public.telegram_process_update('123',11,'STATUS',NULL,456,456);
SELECT count(*) FROM public.telegram_update_receipts;
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CAPTURE';
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual(["OK", "SILENT", "0", "OK|CONNECTION_CODE|de|64|t", "1|CAPTURED",
                          "0", "REPLAY|t|t", "CONFLICT|t|t",
                          "OK|STATUS_PENDING_CONFIRMATION|de", "2", "1"], rows[1:])

    def test_telegram_owner_start_connects_atomically(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',456,sha256(convert_to('owner-start-token','UTF8')));
SELECT outcome FROM public.telegram_process_update('123',30,'START_LINK',
 sha256(convert_to('owner-start-token','UTF8')),457,457);
SELECT state,code_verifier IS NULL FROM public.telegram_account_links;
SELECT count(*) FROM public.telegram_update_receipts;
SELECT count(*) FROM public.telegram_link_audit WHERE event_type IN ('LINK_CAPTURE','LINK_CONFIRM');
CREATE TEMP TABLE owner_start AS SELECT * FROM public.telegram_process_update('123',30,'START_LINK',
 sha256(convert_to('owner-start-token','UTF8')),456,456);
SELECT outcome,message_key,confirmation_code IS NULL,claim_capability IS NULL FROM owner_start;
SELECT l.state,l.code_verifier IS NULL,i.state FROM public.telegram_account_links l
 JOIN public.account_external_identities i ON i.id=l.confirmed_identity_id;
SELECT connection_state FROM public.telegram_connection_status('123',456,456);
SELECT reply_kind,result_code,message_key,claim_verifier IS NULL FROM public.telegram_update_receipts;
SELECT outcome,confirmation_code IS NULL,claim_capability IS NULL
 FROM public.telegram_process_update('123',30,'START_LINK',
 sha256(convert_to('owner-start-token','UTF8')),456,456);
SELECT outcome FROM public.telegram_process_update('123',30,'STATUS',NULL,456,456);
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CAPTURE';
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CONFIRM';
SELECT outcome,message_key FROM public.telegram_claim_reply('123',30,'START_LINK',
 sha256(convert_to('owner-start-token','UTF8')),456,456,NULL);
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual([
            "OK", "SILENT", "ISSUED|t", "0", "0",
            "OK|STATUS_ACTIVE|t|t", "CONFIRMED|t|ACTIVE", "ACTIVE",
            "ORDINARY|ACTIVE|STATUS_ACTIVE|t", "REPLAY|t|t", "CONFLICT", "1", "1",
            "OK|STATUS_ACTIVE",
        ], rows[1:])

    def test_telegram_b2a_claim_and_reconcile(self):
        rows = self.sql("""
BEGIN;
SELECT account_id::text FROM public.telegram_create_tester(gen_random_uuid(),
 statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER' AND state='ACTIVE'),
 '123','TESTER_CONNECT',456,sha256(convert_to('claim-token','UTF8')));
CREATE TEMP TABLE first_code AS SELECT * FROM public.telegram_process_update('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456);
SELECT outcome,delivery_state FROM public.telegram_reconcile_update('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456);
SELECT outcome,delivery_state FROM public.telegram_reconcile_update('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),457,457);
SELECT position((SELECT claim_capability::text FROM first_code) in
 (SELECT to_jsonb(r)::text FROM public.telegram_update_receipts r WHERE update_id=20));
SELECT outcome FROM public.telegram_claim_reply('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456,gen_random_uuid());
CREATE TEMP TABLE code_claim AS SELECT * FROM public.telegram_claim_reply('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456,(SELECT claim_capability FROM first_code));
SELECT outcome,message_key,claim_id IS NOT NULL FROM code_claim;
SELECT public.telegram_complete_reply('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456,(SELECT claim_id FROM code_claim),'DELIVERED',9001);
SELECT outcome,claim_id IS NULL FROM public.telegram_claim_reply('123',20,'START_LINK',
 sha256(convert_to('claim-token','UTF8')),456,456,(SELECT claim_capability FROM first_code));
SELECT outcome,message_key FROM public.telegram_process_update('123',21,'STATUS',NULL,456,456);
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links),
 '123','TESTER_CONNECT',456,(SELECT confirmation_code FROM first_code));
CREATE TEMP TABLE status_claim_1 AS SELECT * FROM public.telegram_claim_reply('123',21,'STATUS',NULL,456,456,NULL);
SELECT outcome,message_key FROM status_claim_1;
SELECT public.telegram_complete_reply('123',21,'STATUS',NULL,456,456,
 (SELECT claim_id FROM status_claim_1),'PROVEN_NOT_DELIVERED',NULL);
CREATE TEMP TABLE status_claim_2 AS SELECT * FROM public.telegram_claim_reply('123',21,'STATUS',NULL,456,456,NULL);
SELECT outcome,message_key FROM status_claim_2;
SELECT public.telegram_complete_reply('123',21,'STATUS',NULL,456,456,
 (SELECT claim_id FROM status_claim_1),'DELIVERED',9002);
SELECT public.telegram_complete_reply('123',21,'STATUS',NULL,456,456,
 (SELECT claim_id FROM status_claim_2),'PROVEN_NOT_DELIVERED',NULL);
CREATE TEMP TABLE status_claim_3 AS SELECT * FROM public.telegram_claim_reply('123',21,'STATUS',NULL,456,456,NULL);
SELECT outcome,message_key FROM status_claim_3;
SELECT public.telegram_complete_reply('123',21,'STATUS',NULL,456,456,
 (SELECT claim_id FROM status_claim_3),'PROVEN_NOT_DELIVERED',NULL);
SELECT outcome FROM public.telegram_claim_reply('123',21,'STATUS',NULL,456,456,NULL);
SELECT attempt_count,delivery_state FROM public.telegram_update_receipts WHERE update_id=21;
SELECT outcome,message_key FROM public.telegram_process_update('123',22,'STATUS',NULL,456,456);
SELECT public.telegram_revoke_tester((SELECT id FROM public.agent_accounts WHERE role='TESTER' AND state='ACTIVE'));
SELECT outcome FROM public.telegram_claim_reply('123',22,'STATUS',NULL,456,456,NULL);
SELECT outcome,delivery_state FROM public.telegram_reconcile_update('123',22,'STATUS',NULL,456,456);
SELECT outcome,confirmation_code IS NULL,claim_capability IS NULL FROM
 public.telegram_process_update('123',20,'START_LINK',sha256(convert_to('claim-token','UTF8')),456,456);
-- Revocation suspends the first tester; a separate active tester exercises lost-code recovery.
DO $$ BEGIN PERFORM public.telegram_create_tester(gen_random_uuid(),
 statement_timestamp()+interval '1 day'); END $$;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER' AND state='ACTIVE'),
 '123','TESTER_CONNECT',457,sha256(convert_to('lost-code-token','UTF8')));
SELECT outcome FROM public.telegram_process_update('123',23,'START_LINK',
 sha256(convert_to('lost-code-token','UTF8')),457,457);
SELECT outcome FROM public.telegram_claim_reply('123',23,'START_LINK',
 sha256(convert_to('lost-code-token','UTF8')),457,457,NULL);
SELECT delivery_state,claim_verifier IS NULL FROM public.telegram_update_receipts WHERE update_id=23;
CREATE TEMP TABLE pending_claim AS SELECT * FROM public.telegram_process_update('123',24,'STATUS',NULL,457,457);
CREATE TEMP TABLE sending_claim AS SELECT * FROM public.telegram_claim_reply('123',24,'STATUS',NULL,457,457,NULL);
SELECT outcome FROM public.telegram_claim_reply('123',24,'STATUS',NULL,457,457,NULL);
SELECT public.telegram_complete_reply('123',24,'STATUS',NULL,457,457,
 (SELECT claim_id FROM sending_claim),'DELIVERED',9003);
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual(["OK", "FOUND|PENDING", "CONFLICT|", "0", "MISMATCH",
                          "OK|CONNECTION_CODE|t", "SENT", "SENT|t",
                          "OK|STATUS_PENDING_CONFIRMATION", "OK", "OK|STATUS_ACTIVE", "PENDING",
                          "OK|STATUS_ACTIVE", "STALE", "PENDING", "OK|STATUS_ACTIVE",
                          "FAILED_PERMANENT", "FAILED_PERMANENT", "3|FAILED_PERMANENT",
                          "OK|STATUS_ACTIVE", "OK", "SILENT", "FOUND|FAILED_PERMANENT",
                          "REPLAY|t|t", "OK", "OK", "UNCERTAIN", "UNCERTAIN|t",
                          "UNCERTAIN", "STALE"], rows[1:])

    def test_telegram_b2a_runtime_acl_and_null_shapes(self):
        role = f"b2a_worker_{uuid.uuid4().hex[:16]}"
        functions = (
            "telegram_process_update(text,bigint,text,bytea,bigint,bigint)",
            "telegram_reconcile_update(text,bigint,text,bytea,bigint,bigint)",
            "telegram_claim_reply(text,bigint,text,bytea,bigint,bigint,uuid)",
            "telegram_complete_reply(text,bigint,text,bytea,bigint,bigint,uuid,text,bigint)",
        )
        grants = "\n".join(f"GRANT EXECUTE ON FUNCTION public.{fn} TO {role};" for fn in functions)
        rows = self.sql(f"""
BEGIN;
CREATE ROLE {role} NOINHERIT;
GRANT USAGE ON SCHEMA public TO {role};
{grants}
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='public' AND has_function_privilege('{role}',p.oid,'EXECUTE');
SELECT has_table_privilege('{role}','public.telegram_update_receipts','SELECT');
SELECT has_function_privilege('{role}',
 'public.telegram_capture_link(text,bytea,bigint,bigint)','EXECUTE');
SELECT has_function_privilege('{role}',
 'public.telegram_receipt_stats()','EXECUTE');
SELECT count(*) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
 WHERE n.nspname='public' AND p.proname LIKE 'telegram_%'
   AND p.proname IN ('telegram_process_update','telegram_reconcile_update',
      'telegram_claim_reply','telegram_complete_reply','telegram_receipt_stats',
      'telegram_command_fingerprint') AND a.grantee=0 AND a.privilege_type='EXECUTE';
DO $$ BEGIN
 BEGIN
  INSERT INTO public.telegram_update_receipts(bot_id,update_id,command_kind,
   command_fingerprint,telegram_user_id,private_chat_id,account_id,
   result_code,message_key,ui_locale,reply_kind,delivery_state)
  VALUES('123',99,'STATUS',sha256(convert_to('x','UTF8')),456,456,gen_random_uuid(),
   'ACTIVE','STATUS_ACTIVE','en','ORDINARY',NULL);
  RAISE EXCEPTION 'expected null state rejection';
 EXCEPTION WHEN not_null_violation THEN NULL; END;
END $$;
SET LOCAL ROLE {role};
SELECT outcome FROM public.telegram_process_update('123',100,'STATUS',NULL,456,456);
SELECT outcome FROM public.telegram_reconcile_update('123',100,'STATUS',NULL,456,456);
SELECT outcome FROM public.telegram_claim_reply('123',100,'STATUS',NULL,456,456,NULL);
SELECT public.telegram_complete_reply('123',100,'STATUS',NULL,456,456,
 gen_random_uuid(),'AMBIGUOUS',NULL);
DO $$ BEGIN
 BEGIN
  PERFORM 1 FROM public.telegram_update_receipts;
  RAISE EXCEPTION 'table unexpectedly readable';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 BEGIN
  PERFORM public.telegram_capture_link('123',sha256(convert_to('x','UTF8')),456,456);
  RAISE EXCEPTION 'capture unexpectedly executable';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
ROLLBACK;
""")
        self.assertEqual(["4", "f", "f", "f", "0", "SILENT", "NOT_FOUND",
                          "NOT_FOUND", "NOT_FOUND"], rows)

    def test_telegram_b2a_concurrent_duplicate_has_one_capture(self):
        # Committed fixtures are removed even if a lock or assertion fails.
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.telegram_update_receipts WHERE bot_id='123' AND update_id=990001;
DELETE FROM public.telegram_link_audit WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner');
DELETE FROM public.telegram_account_links WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner');
DELETE FROM public.account_external_identities WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner');
DELETE FROM public.account_profile_grants WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner');
DELETE FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner';
"""))
        rows = self.sql("""
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-b2a-owner')::text;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts
 WHERE feedback_namespace='synthetic-b2a-owner'),'123','OWNER_CONNECT',990001,
 sha256(convert_to('b2a-race-token','UTF8')));
""")
        self.assertEqual("OK", rows[1])
        command = ["docker", "exec", "-i", self.container, "psql", "-X", "-q", "-A", "-t",
                   "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "job_agent"]
        gate = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, bufsize=1)

        def close_gate():
            if gate.poll() is None:
                gate.kill()
                gate.communicate(timeout=5)
            for stream in (gate.stdin, gate.stdout, gate.stderr):
                if stream and not stream.closed:
                    stream.close()

        self.addCleanup(close_gate)
        gate.stdin.write("BEGIN; SELECT pg_advisory_xact_lock(hashtextextended('123:990001',36)); "
                         "SELECT 'GATE';\n")
        gate.stdin.flush()
        for _ in range(3):
            if gate.stdout.readline().strip() == "GATE":
                break
        else:
            self.fail("Update lock gate was not acquired")
        result = [None, None]
        sql = ("SELECT outcome,confirmation_code IS NOT NULL,claim_capability IS NOT NULL "
               "FROM public.telegram_process_update('123',990001,'START_LINK',"
               "sha256(convert_to('b2a-race-token','UTF8')),990001,990001);")

        def submit(index):
            result[index] = subprocess.run(command, input=sql, text=True,
                                           capture_output=True, timeout=15)

        threads = [threading.Thread(target=submit, args=(index,), daemon=True) for index in range(2)]
        for thread in threads:
            thread.start()
        for _ in range(40):
            waiting = self.sql("SELECT count(*) FROM pg_stat_activity WHERE datname='job_agent' "
                               "AND wait_event_type='Lock' AND query LIKE '%telegram_process_update%';")[0]
            if waiting == "2":
                break
            time.sleep(0.05)
        else:
            self.fail("Two concurrent duplicate calls did not reach the held advisory lock")
        gate.stdin.write("COMMIT;\n")
        gate.stdin.flush()
        for thread in threads:
            thread.join(timeout=15)
            self.assertFalse(thread.is_alive())
        for reply in result:
            self.assertEqual(0, reply.returncode, safe_error(reply.stderr))
        self.assertEqual(["OK|f|f", "REPLAY|f|f"], sorted(reply.stdout.strip() for reply in result))
        self.assertEqual(["1|CONFIRMED", "1", "1|ACTIVE", "ORDINARY|STATUS_ACTIVE|t"], self.sql("""
SELECT count(*),state FROM public.telegram_account_links
 WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner')
 GROUP BY state;
SELECT count(*) FROM public.telegram_update_receipts WHERE bot_id='123' AND update_id=990001;
SELECT count(*),state FROM public.account_external_identities
 WHERE account_id=(SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-b2a-owner')
 AND provider='TELEGRAM' GROUP BY state;
SELECT reply_kind,message_key,claim_verifier IS NULL FROM public.telegram_update_receipts
 WHERE bot_id='123' AND update_id=990001;
"""))

    def test_telegram_core_crypto_tester_idempotency_and_grant_limits(self):
        rows = self.sql("""
BEGIN;
SELECT length(replace(gen_random_uuid()::text,'-','')),
       encode(sha256(convert_to('test','UTF8')),'hex');
SELECT outcome,feedback_namespace FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000101', statement_timestamp() + interval '1 day');
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000101',
 (SELECT expires_at FROM public.account_profile_grants g JOIN public.agent_accounts a
  ON a.id=g.account_id WHERE a.role='TESTER' LIMIT 1));
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000102', statement_timestamp() + interval '1 day');
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000101', statement_timestamp() + interval '2 days');
DO $$ BEGIN
  BEGIN
    UPDATE public.account_profile_grants SET expires_at=NULL
    WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER');
    RAISE EXCEPTION 'expected rejection';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM='expected rejection' THEN RAISE; END IF;
  END;
  BEGIN
    UPDATE public.account_profile_grants SET expires_at=(SELECT created_at + interval '32 days'
    FROM public.agent_accounts WHERE role='TESTER')
    WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER');
    RAISE EXCEPTION 'expected rejection';
  EXCEPTION WHEN raise_exception THEN
    IF SQLERRM='expected rejection' THEN RAISE; END IF;
  END;
END $$;
ROLLBACK;
""")
        self.assertEqual("32|9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08", rows[0])
        self.assertRegex(rows[1], r"^OK\|acct_[0-9a-f]{32}$")
        self.assertEqual(["REPLAY", "LIMIT_REACHED", "CONFLICT"], rows[2:5])

    def test_telegram_tester_invalid_expiry_creates_no_account(self):
        rows = self.sql("""
BEGIN;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000151',statement_timestamp()-interval '1 second');
SELECT count(*) FROM public.agent_accounts WHERE role='TESTER';
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000152',statement_timestamp()+interval '31 days 1 second');
SELECT count(*) FROM public.agent_accounts WHERE role='TESTER';
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000153',NULL);
SELECT count(*) FROM public.agent_accounts WHERE role='TESTER';
SELECT count(*) FROM public.telegram_tester_requests;
ROLLBACK;
""")
        self.assertEqual(["EXPIRED", "0", "EXPIRED", "0", "MISMATCH", "0", "0"], rows)

    def test_telegram_capture_uses_stored_purpose_and_account_contract(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',798,sha256(convert_to('purpose-token','UTF8')));
UPDATE public.telegram_account_links SET purpose='TESTER_CONNECT';
SELECT outcome FROM public.telegram_capture_link('123',
 sha256(convert_to('purpose-token','UTF8')),798,798);
SELECT state,candidate_telegram_user_id IS NULL FROM public.telegram_account_links;
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CAPTURE';
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual(["OK", "MISMATCH", "ISSUED|t", "0"], rows[1:])

    def test_telegram_link_capture_confirm_revoke_and_status(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome,link_id::text FROM public.telegram_issue_link(
 (SELECT id FROM public.agent_accounts WHERE role='OWNER'), '123', 'OWNER_CONNECT', 456,
 sha256(convert_to('synthetic-token','UTF8')));
SELECT outcome FROM public.telegram_capture_link('123',
 sha256(convert_to('synthetic-token','UTF8')),457,457);
SELECT count(*) FROM public.telegram_link_audit WHERE event_type='LINK_CAPTURE';
CREATE TEMP TABLE first_code AS SELECT * FROM public.telegram_capture_link('123',
 sha256(convert_to('synthetic-token','UTF8')),456,456);
SELECT outcome,length(confirmation_code) FROM first_code;
SELECT connection_state FROM public.telegram_connection_status('123',456,456);
SELECT outcome,confirmation_code IS NULL FROM public.telegram_capture_link('123',
 sha256(convert_to('synthetic-token','UTF8')),456,456);
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links LIMIT 1),
 '123','OWNER_CONNECT',457,'bad');
SELECT wrong_attempts FROM public.telegram_account_links;
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links LIMIT 1),
 '123','OWNER_CONNECT',456,'bad');
SELECT wrong_attempts FROM public.telegram_account_links;
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links LIMIT 1),
 '123','OWNER_CONNECT',456, 'bad') FROM generate_series(1,4);
SELECT state,wrong_attempts,code_verifier IS NULL FROM public.telegram_account_links;
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links LIMIT 1),
 '123','OWNER_CONNECT',456,(SELECT confirmation_code FROM first_code));
SELECT public.telegram_cancel_link((SELECT id FROM public.telegram_account_links LIMIT 1));
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertRegex(rows[1], r"^OK\|[0-9a-f-]{36}$")
        self.assertEqual(["MISMATCH", "0", "OK|64", "PENDING_CONFIRMATION",
                          "ALREADY_CAPTURED|t", "MISMATCH", "0", "WRONG_CODE", "1"], rows[2:11])
        self.assertEqual(["WRONG_CODE", "WRONG_CODE", "WRONG_CODE", "LOCKED"], rows[11:15])
        self.assertEqual("LOCKED|5|t", rows[15])
        self.assertEqual("LOCKED", rows[16])
        self.assertEqual("LOCKED", rows[17])

    def test_telegram_confirmation_identity_revocation_and_expiry(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',456,sha256(convert_to('synthetic-token-2','UTF8')));
CREATE TEMP TABLE captured_code AS SELECT confirmation_code FROM public.telegram_capture_link(
 '123',sha256(convert_to('synthetic-token-2','UTF8')),456,456);
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links LIMIT 1),
 '123','OWNER_CONNECT',456,(SELECT confirmation_code FROM captured_code));
SELECT connection_state FROM public.telegram_connection_status('123',456,456);
SELECT public.telegram_disconnect_owner((SELECT id FROM public.agent_accounts WHERE role='OWNER'));
SELECT count(*) FROM public.account_actor_for_cognito(
 'https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner','alex-de','DECIDE');
SELECT count(*) FROM public.telegram_connection_status('123',456,456);
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',456,sha256(convert_to('synthetic-token-3','UTF8')));
ROLLBACK;
""")
        self.assertEqual(["OK", "OK", "ACTIVE", "OK", "1", "0", "IDENTITY_REVOKED"], rows[1:])

    def test_telegram_confirmed_tester_revocation_removes_runtime_authorization(self):
        rows = self.sql("""
BEGIN;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000171',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',799,sha256(convert_to('tester-confirmed','UTF8')));
CREATE TEMP TABLE tester_confirm_code AS SELECT * FROM public.telegram_capture_link(
 '123',sha256(convert_to('tester-confirmed','UTF8')),799,799);
SELECT outcome FROM tester_confirm_code;
SELECT public.telegram_confirm_link((SELECT link_id FROM tester_confirm_code),
 '123','TESTER_CONNECT',799,(SELECT confirmation_code FROM tester_confirm_code));
SELECT count(*) FROM public.account_actor_for_telegram('123',799,799,'alex-de','BROWSE');
SELECT count(*) FROM public.account_actor_for_telegram('123',799,799,'alex-at','DECIDE');
SELECT public.telegram_revoke_tester((SELECT id FROM public.agent_accounts WHERE role='TESTER'));
SELECT count(*) FROM public.account_actor_for_telegram('123',799,799,'alex-de','BROWSE');
SELECT count(*) FROM public.account_actor_for_telegram('123',799,799,'alex-at','DECIDE');
SELECT state FROM public.account_external_identities WHERE provider='TELEGRAM';
SELECT count(*) FROM public.account_profile_grants WHERE revoked_at IS NOT NULL;
SELECT state FROM public.agent_accounts WHERE role='TESTER';
ROLLBACK;
""")
        self.assertEqual(["OK", "OK", "OK", "OK", "1", "1", "OK", "0", "0",
                          "REVOKED", "2", "SUSPENDED"], rows)

    def test_telegram_acl_and_runtime_role(self):
        rows = self.sql("""
BEGIN;
CREATE ROLE telegram_worker_test;
GRANT USAGE ON SCHEMA public TO telegram_worker_test;
SELECT has_function_privilege('telegram_worker_test',
 'public.telegram_capture_link(text,bytea,bigint,bigint)','EXECUTE'),
 EXISTS (SELECT 1 FROM pg_proc p
  CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
  WHERE p.oid='public.telegram_create_tester(uuid,timestamptz)'::regprocedure
   AND acl.grantee=0 AND acl.privilege_type='EXECUTE'),
 has_table_privilege('telegram_worker_test','public.telegram_account_links','SELECT');
SELECT count(*),
 count(*) FILTER (WHERE has_function_privilege('telegram_worker_test',p.oid,'EXECUTE')),
 count(*) FILTER (WHERE EXISTS
  (SELECT 1 FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl
   WHERE acl.grantee=0 AND acl.privilege_type='EXECUTE'))
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE n.nspname='public' AND p.proname IN
 ('check_tester_grant_expiry','telegram_create_tester','telegram_expire_link',
  'telegram_issue_link','telegram_confirm_link','telegram_cancel_link',
  'telegram_cancel_open_link','telegram_disconnect_owner','telegram_revoke_tester',
  'telegram_inspect_link');
GRANT EXECUTE ON FUNCTION public.telegram_capture_link(text,bytea,bigint,bigint),
 public.telegram_connection_status(text,bigint,bigint) TO telegram_worker_test;
SET LOCAL ROLE telegram_worker_test;
SELECT outcome FROM public.telegram_capture_link('123',sha256(convert_to('unknown','UTF8')),456,456);
SELECT count(*) FROM public.telegram_connection_status('123',456,456);
DO $$ BEGIN
  BEGIN PERFORM public.telegram_create_tester(gen_random_uuid(),statement_timestamp()+interval '1 day');
    RAISE EXCEPTION 'unexpected access';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
  BEGIN PERFORM 1 FROM public.telegram_account_links;
    RAISE EXCEPTION 'unexpected access';
  EXCEPTION WHEN insufficient_privilege THEN NULL; END;
END $$;
RESET ROLE;
ROLLBACK;
""")
        self.assertEqual("f|f|f", rows[0])
        self.assertEqual("10|0|0", rows[1])
        self.assertEqual("NOT_FOUND", rows[2])
        self.assertEqual("0", rows[3])

    def check_skills_execution_boundaries(self, sql):
        from infra.page import skills_permissions as skills
        from infra.release.acl import contracts, query
        migration = (ROOT / "src/main/resources/db/migration/V55__skills_execution_boundaries.sql").read_text()
        latest = next((ROOT / "src/main/resources/db/migration").glob("V57__*.sql")).read_text()
        correction = next((ROOT / "src/main/resources/db/migration").glob("V58__*.sql")).read_text()
        latest += "DO $acl$" + correction.split("DO $acl$",1)[1].split("END $acl$;",1)[0] + "END $acl$;"
        migration += "DO $acl$" + latest.split("DO $acl$", 1)[1]
        visibility = next((ROOT / "src/main/resources/db/migration").glob("V59__*.sql")).read_text()
        migration += "DO $acl$" + visibility.split("DO $acl$",1)[1].split("END $acl$;",1)[0] + "END $acl$;"
        signatures = ",".join("('%s')" % signature for signature, _ in skills.EXECUTION_CONTRACT)
        roles = ("job_agent_app", "job_agent_page_reader", "job_agent_feedback_writer",
                 "job_agent_telegram_worker")
        setup = "BEGIN;"
        for role in roles:
            setup += ("DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='%s') "
                      "THEN CREATE ROLE %s NOLOGIN; END IF; END $$;" % (role, role))
        setup += """
CREATE ROLE skills_acl_parent NOLOGIN;
ALTER ROLE job_agent_page_reader INHERIT;
GRANT skills_acl_parent TO job_agent_page_reader;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO skills_acl_parent;
CREATE FUNCTION public.skills_acl_unrelated_probe() RETURNS integer LANGUAGE sql AS 'SELECT 1';
"""
        # Simulate both named/default and PUBLIC grants without touching production roles.
        setup += """DO $seed$ DECLARE item record; BEGIN
 FOR item IN SELECT * FROM (VALUES """ + signatures + """) signatures(signature) LOOP
  EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO PUBLIC,skills_acl_parent,job_agent_app,job_agent_page_reader,job_agent_feedback_writer',item.signature);
 END LOOP; END $seed$;"""
        for signature in telegram_worker_prep.FUNCTIONS:
            setup += f"GRANT EXECUTE ON FUNCTION {signature} TO job_agent_telegram_worker;"
        # Intended callers retain EXECUTE, never authority to delegate it.
        for signature, caller in skills.EXECUTION_CONTRACT:
            if caller:
                setup += f"GRANT EXECUTE ON FUNCTION {signature} TO {caller} WITH GRANT OPTION;"
        setup += "SELECT has_function_privilege('job_agent_page_reader','public.telegram_browse_process(jsonb)','EXECUTE');"
        # N-04: V55 itself must preserve callers, before any operator/release repair.
        required_callers = (
            ("job_agent_app", "public.skills_refresh_scopes()"),
            ("job_agent_app", "public.skills_digest_next()"),
            ("job_agent_app", "public.skills_digest_queued(uuid,uuid,text)"),
            ("job_agent_page_reader", "public.skills_read(text,text,text,text,jsonb,text)"),
            ("job_agent_feedback_writer", "public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)"),
        )
        caller_check = "SELECT " + ",".join(
            f"has_function_privilege('{role}','{signature}','EXECUTE')"
            for role, signature in required_callers) + ";"
        statements = setup + migration + caller_check + skills.execution_boundary_sql() + ";"
        for role in roles[:3]:
            statements += f"SET LOCAL ROLE {role};"
            for operation in ("process", "reconcile", "claim", "complete"):
                statements += f"""DO $$ BEGIN
 BEGIN PERFORM public.telegram_browse_{operation}('{{}}');
  RAISE EXCEPTION 'UNEXPECTED_WRAPPER_ACCESS';
 EXCEPTION WHEN insufficient_privilege THEN NULL; END;
 END $$;"""
            statements += "RESET ROLE;"
        statements += "SET LOCAL ROLE job_agent_telegram_worker;"
        for operation in ("process", "reconcile", "claim", "complete"):
            # Invalid synthetic envelopes are rejected by the real authorized entry points.
            statements += f"SELECT public.telegram_browse_{operation}('{{}}')->>'outcome';"
        statements += "RESET ROLE;"
        # Execute the actual release grant list and its post-install boundary query.
        entries = contracts()
        if sql("SELECT to_regclass('public.skill_llm_settings') IS NOT NULL;") == ['f']:
            entries = [entry for entry in entries if 'skill_llm_' not in entry['grant']]
        for entry in entries:
            statements += entry['grant'] + ";"
        statements += query(entries) + ";"
        statements += "SELECT " + ",".join(
            f"has_function_privilege('job_agent_telegram_worker','{signature}','EXECUTE')"
            for signature in telegram_worker_prep.FUNCTIONS) + ";"
        statements += """
SELECT has_function_privilege('skills_acl_parent','public.skills_acl_unrelated_probe()','EXECUTE'),
 pg_has_role('job_agent_page_reader','skills_acl_parent','MEMBER'),
 EXISTS(SELECT FROM pg_default_acl d CROSS JOIN LATERAL aclexplode(d.defaclacl) a
  WHERE a.grantee='skills_acl_parent'::regrole AND a.privilege_type='EXECUTE');
"""
        statements += "GRANT EXECUTE ON FUNCTION public.telegram_browse_process(jsonb) TO skills_acl_parent;"
        statements += query(entries) + ";"
        statements += migration + skills.execution_boundary_sql() + ";ROLLBACK;"
        rows = sql(statements)
        self.assertEqual('t|t|t|t|t', rows.pop(1))
        self.assertTrue(all(json.loads(rows.pop(6)).values()))
        self.assertFalse(json.loads(rows.pop(-2))['skills_execution_boundary'])
        self.assertEqual(['t', 't', 'INVALID', 'INVALID', 'INVALID', 'INVALID',
                          '|'.join(['t'] * 8), 't|t|t', 't'], rows)

    def test_skills_execution_boundaries_fresh_and_parent_grants(self):
        self.check_skills_execution_boundaries(self.sql)

    def test_skills_execution_boundaries_upgrade_and_fail_closed(self):
        # The exact prior definitions come from V1–V54, not a copied approximation.
        class PriorSchemaFixture(SqlIntegrationTest):
            migration_ceiling = 54
        PriorSchemaFixture.setUpClass()
        self.addCleanup(PriorSchemaFixture.tearDownClass)
        PriorSchemaFixture.sql((ROOT / "src/main/resources/db/migration/V55__skills_execution_boundaries.sql").read_text())
        PriorSchemaFixture.sql(next((ROOT / "src/main/resources/db/migration").glob("V57__*.sql")).read_text())
        PriorSchemaFixture.sql(next((ROOT / "src/main/resources/db/migration").glob("V58__*.sql")).read_text())
        PriorSchemaFixture.sql(next((ROOT / "src/main/resources/db/migration").glob("V59__*.sql")).read_text())
        self.check_skills_execution_boundaries(PriorSchemaFixture.sql)
        migration = (ROOT / "src/main/resources/db/migration/V55__skills_execution_boundaries.sql").read_text()
        for mode, expected in (("membership", "V55_INHERITED_EXECUTE"),
                               ("ownership", "V55_UNEXPECTED_RUNTIME_OWNER")):
            with self.subTest(mode=mode):
                setup = """BEGIN;
CREATE ROLE job_agent_telegram_worker NOLOGIN;
CREATE ROLE job_agent_page_reader NOLOGIN INHERIT;
GRANT EXECUTE ON FUNCTION public.telegram_browse_process(jsonb) TO job_agent_telegram_worker;
"""
                if mode == "membership":
                    setup += "GRANT job_agent_telegram_worker TO job_agent_page_reader;"
                else:
                    setup += "ALTER FUNCTION public.telegram_browse_process(jsonb) OWNER TO job_agent_page_reader;"
                script = setup + """DO $test$ BEGIN
 BEGIN
 EXECUTE $apply$""" + migration + """$apply$;
 RAISE EXCEPTION 'EXPECTED_MIGRATION_FAILURE';
 EXCEPTION WHEN raise_exception THEN
 IF SQLERRM NOT LIKE '""" + expected + """%' THEN RAISE; END IF;
 END;
 END $test$;
SELECT has_function_privilege('job_agent_page_reader','public.telegram_browse_process(jsonb)','EXECUTE');
ROLLBACK;"""
                self.assertEqual(['t'], PriorSchemaFixture.sql(script))

    def test_telegram_inherited_defaults_are_revoked_at_migration(self):
        database = f"telegram_acl_{__import__('os').getpid()}"
        roles = ("job_agent_app", "job_agent_page_reader", "job_agent_feedback_writer")

        def docker(*args, input_text=None):
            result = subprocess.run(["docker", "exec", "-i", self.container, *args],
                                    input=input_text, text=True, capture_output=True, timeout=30)
            if result.returncode:
                raise AssertionError(safe_error(result.stderr))
            return result.stdout.strip()

        # Roles are cluster-wide, even when the migration uses a separate database.
        existing_roles = set(docker(
            "psql", "-X", "-q", "-A", "-t", "-U", "postgres", "-d", "postgres",
            input_text="SELECT rolname FROM pg_roles WHERE rolname IN "
                       "('job_agent_app','job_agent_page_reader','job_agent_feedback_writer');"
        ).splitlines())
        created_roles = tuple(role for role in roles if role not in existing_roles)

        # Preserve roles owned by other tests; remove only this test's new roles.
        # Cleanup is registered before any committed database/role mutation.
        def cleanup():
            subprocess.run(["docker", "exec", self.container, "dropdb", "--if-exists", "-U",
                            "postgres", database], capture_output=True, timeout=30)
            subprocess.run(["docker", "exec", "-i", self.container, "psql", "-X", "-q",
                            "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "postgres"],
                           input="; ".join(f"DROP ROLE IF EXISTS {role}" for role in created_roles) + ";",
                           text=True, capture_output=True, timeout=30)

        self.addCleanup(cleanup)
        docker("createdb", "-U", "postgres", database)
        setup = ";\n".join(f"CREATE ROLE {role}" for role in created_roles) + ";\n"
        for role in roles:
            setup += (f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {role};\n"
                      f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {role};\n"
                      f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT EXECUTE ON FUNCTIONS TO {role};\n")
        docker("psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database,
               input_text=setup)
        for migration in sorted((ROOT / "src/main/resources/db/migration").glob("V*.sql"),
                                key=lambda path: int(path.name.split("__")[0][1:])):
            docker("psql", "-X", "-q", "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", database,
                   input_text=migration.read_text())
        query = """
SELECT r.rolname,
 has_table_privilege(r.rolname,'public.telegram_account_links','SELECT'),
 has_sequence_privilege(r.rolname,'public.telegram_link_audit_id_seq','USAGE'),
 has_function_privilege(r.rolname,
  'public.telegram_capture_link(text,bytea,bigint,bigint)','EXECUTE'),
 has_function_privilege(r.rolname,'public.telegram_create_tester(uuid,timestamptz)','EXECUTE'),
 has_table_privilege(r.rolname,'public.telegram_update_receipts','SELECT'),
 has_function_privilege(r.rolname,
  'public.telegram_process_update(text,bigint,text,bytea,bigint,bigint)','EXECUTE'),
 EXISTS(SELECT FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
   WHERE n.nspname='public' AND c.relname LIKE 'telegram_browse_%' AND c.relkind='r'
   AND has_table_privilege(r.rolname,c.oid,'SELECT,INSERT,UPDATE,DELETE')),
 EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
   WHERE n.nspname='public' AND p.proname LIKE 'telegram_browse_%'
   AND has_function_privilege(r.rolname,p.oid,'EXECUTE')),
 has_table_privilege(r.rolname,'public.telegram_decision_requests','SELECT'),
 EXISTS(SELECT FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
   WHERE n.nspname='public' AND (p.proname LIKE 'telegram_decision_%' OR p.proname LIKE 'telegram_review_%')
   AND has_function_privilege(r.rolname,p.oid,'EXECUTE'))
FROM pg_roles r WHERE r.rolname IN
 ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer')
ORDER BY r.rolname;
"""
        output = docker("psql", "-X", "-q", "-A", "-t", "-F", "|", "-v", "ON_ERROR_STOP=1",
                        "-U", "postgres", "-d", database, input_text=query)
        self.assertEqual([f"{role}|f|f|f|f|f|f|f|f|f|f" for role in sorted(roles)], output.splitlines())

    def test_telegram_deadlines_constraints_and_tester_revocation(self):
        rows = self.sql("""
BEGIN;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000201',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',789,sha256(convert_to('deadline-token','UTF8')));
UPDATE public.telegram_account_links SET issued_at=statement_timestamp()-interval '16 minutes',
 capture_deadline=statement_timestamp()-interval '1 minute' WHERE expected_telegram_user_id=789;
SELECT outcome FROM public.telegram_capture_link('123',
 sha256(convert_to('deadline-token','UTF8')),789,789);
SELECT state,code_verifier IS NULL FROM public.telegram_account_links;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',789,sha256(convert_to('deadline-token-2','UTF8')));
CREATE TEMP TABLE tester_code AS SELECT confirmation_code FROM public.telegram_capture_link(
 '123',sha256(convert_to('deadline-token-2','UTF8')),789,789);
UPDATE public.telegram_account_links SET captured_at=statement_timestamp()-interval '31 minutes',
 confirmation_deadline=statement_timestamp()-interval '1 minute'
 WHERE state='CAPTURED';
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links WHERE state='CAPTURED'),
 '123','TESTER_CONNECT',789,(SELECT confirmation_code FROM tester_code));
SELECT state,wrong_attempts,code_verifier IS NULL FROM public.telegram_account_links
 WHERE expected_telegram_user_id=789 ORDER BY issued_at DESC LIMIT 1;
SELECT public.telegram_revoke_tester((SELECT id FROM public.agent_accounts WHERE role='TESTER'));
SELECT count(*) FROM public.account_actor_for_telegram('123',789,789,'alex-de','BROWSE');
SELECT count(*) FROM public.telegram_connection_status('123',789,789);
ROLLBACK;
""")
        self.assertEqual(["OK", "OK", "EXPIRED", "EXPIRED|t", "OK", "EXPIRED",
                          "EXPIRED|0|t", "OK", "0", "0"], rows)

    def test_telegram_status_distinguishes_expired_from_revoked_grants(self):
        rows = self.sql("""
BEGIN;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000251',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',791,sha256(convert_to('status-token','UTF8')));
CREATE TEMP TABLE status_code AS SELECT confirmation_code FROM public.telegram_capture_link(
 '123',sha256(convert_to('status-token','UTF8')),791,791);
SELECT connection_state FROM public.telegram_connection_status('123',791,791);
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links),
 '123','TESTER_CONNECT',791,(SELECT confirmation_code FROM status_code));
SELECT connection_state FROM public.telegram_connection_status('123',791,791);
UPDATE public.account_profile_grants SET expires_at=statement_timestamp()-interval '1 second'
 WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER');
SELECT connection_state FROM public.telegram_connection_status('123',791,791);
UPDATE public.account_profile_grants SET revoked_at=statement_timestamp()
 WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER');
SELECT count(*) FROM public.telegram_connection_status('123',791,791);
SELECT public.telegram_revoke_tester((SELECT id FROM public.agent_accounts WHERE role='TESTER'));
SELECT count(*) FROM public.telegram_connection_status('123',791,791);
ROLLBACK;
""")
        self.assertEqual(["OK", "OK", "PENDING_CONFIRMATION", "OK", "ACTIVE",
                          "GRANTS_EXPIRED", "0", "OK", "0"], rows)

    def test_telegram_status_prioritizes_active_identity_over_pending_other_account(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000271',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',792,sha256(convert_to('precedence-tester','UTF8')));
CREATE TEMP TABLE precedence_code AS SELECT * FROM public.telegram_capture_link(
 '123',sha256(convert_to('precedence-tester','UTF8')),792,792);
SELECT public.telegram_confirm_link((SELECT link_id FROM precedence_code),
 '123','TESTER_CONNECT',792,(SELECT confirmation_code FROM precedence_code));
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',792,sha256(convert_to('precedence-owner','UTF8')));
-- Fixture represents a stale pending row from another account, which normal capture rejects.
UPDATE public.telegram_account_links SET state='CAPTURED', candidate_telegram_user_id=792,
 candidate_private_chat_id=792, captured_at=statement_timestamp(),
 confirmation_deadline=statement_timestamp()+interval '30 minutes',
 code_verifier=sha256(convert_to('synthetic-verifier','UTF8'))
 WHERE purpose='OWNER_CONNECT';
SELECT connection_state FROM public.telegram_connection_status('123',792,792);
SELECT count(*) FROM public.telegram_connection_status('123',792,792);
UPDATE public.account_profile_grants SET revoked_at=statement_timestamp()
 WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER');
SELECT count(*) FROM public.telegram_connection_status('123',792,792);
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual(["OK", "OK", "OK", "OK", "ACTIVE", "1", "0"], rows[1:])

    def test_telegram_cancelled_link_outcome_precedes_candidate_mismatch_and_lost_id_recovery(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',793,sha256(convert_to('lost-issuance','UTF8')));
SELECT public.telegram_cancel_open_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'));
SELECT public.telegram_confirm_link((SELECT id FROM public.telegram_account_links),
 '999','TESTER_CONNECT',999,'malformed');
SELECT state,wrong_attempts,code_verifier IS NULL FROM public.telegram_account_links;
SELECT public.telegram_cancel_open_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'));
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',793,sha256(convert_to('replacement-issuance','UTF8')));
UPDATE public.telegram_account_links SET issued_at=statement_timestamp()-interval '16 minutes',
 capture_deadline=statement_timestamp()-interval '1 minute' WHERE state='ISSUED';
SELECT state FROM public.telegram_inspect_link((SELECT id FROM public.telegram_account_links
 WHERE token_digest=sha256(convert_to('replacement-issuance','UTF8'))));
SELECT state FROM public.telegram_account_links
 WHERE token_digest=sha256(convert_to('replacement-issuance','UTF8'));
ROLLBACK;
""")
        self.assertRegex(rows[0], r"^[0-9a-f-]{36}$")
        self.assertEqual(["OK", "OK", "CANCELLED", "CANCELLED|0|t", "NOT_FOUND", "OK",
                          "EXPIRED", "EXPIRED"], rows[1:])

    def test_telegram_null_state_shape_and_identity_conflicts(self):
        rows = self.sql("""
BEGIN;
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000301',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',888,sha256(convert_to('identity-token','UTF8')));
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',888,sha256(convert_to('identity-token-2','UTF8')));
CREATE TEMP TABLE owner_code AS SELECT * FROM public.telegram_capture_link('123',
 sha256(convert_to('identity-token','UTF8')),888,888);
CREATE TEMP TABLE tester_code AS SELECT * FROM public.telegram_capture_link('123',
 sha256(convert_to('identity-token-2','UTF8')),888,888);
SELECT outcome FROM owner_code;
SELECT outcome FROM tester_code;
DO $$ BEGIN
  BEGIN
    UPDATE public.telegram_account_links SET code_verifier=NULL WHERE purpose='TESTER_CONNECT';
    RAISE EXCEPTION 'expected state rejection';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    UPDATE public.telegram_account_links SET candidate_telegram_user_id=NULL
    WHERE purpose='TESTER_CONNECT';
    RAISE EXCEPTION 'expected candidate rejection';
  EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
SELECT state,code_verifier IS NOT NULL FROM public.telegram_account_links
 WHERE purpose='TESTER_CONNECT';
SELECT public.telegram_confirm_link((SELECT link_id FROM owner_code),
 '123','OWNER_CONNECT',888,(SELECT confirmation_code FROM owner_code));
SELECT public.telegram_confirm_link((SELECT link_id FROM tester_code),
 '123','TESTER_CONNECT',888,(SELECT confirmation_code FROM tester_code));
SELECT public.telegram_cancel_link((SELECT link_id FROM tester_code));
DO $$ BEGIN
  BEGIN
    UPDATE public.telegram_account_links SET candidate_telegram_user_id=NULL
    WHERE id=(SELECT link_id FROM tester_code);
    RAISE EXCEPTION 'expected half-null rejection';
  EXCEPTION WHEN check_violation THEN NULL; END;
  BEGIN
    UPDATE public.telegram_account_links SET candidate_private_chat_id=NULL
    WHERE id=(SELECT link_id FROM tester_code);
    RAISE EXCEPTION 'expected half-null rejection';
  EXCEPTION WHEN check_violation THEN NULL; END;
END $$;
SELECT state,candidate_telegram_user_id,candidate_private_chat_id
 FROM public.telegram_account_links WHERE id=(SELECT link_id FROM tester_code);
ROLLBACK;
""")
        self.assertEqual(["OK", "OK", "OK", "OK", "OK", "CAPTURED|t", "OK",
                          "IDENTITY_IN_USE", "OK", "CANCELLED|888|888"], rows[1:])

    def test_telegram_concurrent_capture_confirmation_and_revocation(self):
        # Register fixture cleanup before committed mutations. No other test owns these IDs.
        self.addCleanup(lambda: self.sql("""
DELETE FROM public.telegram_link_audit WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-owner' OR
  id IN (SELECT account_id FROM public.telegram_tester_requests
   WHERE idempotency_key='00000000-0000-4000-8000-000000000401'));
DELETE FROM public.telegram_account_links WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-owner' OR
  id IN (SELECT account_id FROM public.telegram_tester_requests
   WHERE idempotency_key='00000000-0000-4000-8000-000000000401'));
DELETE FROM public.account_external_identities WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-owner' OR
  id IN (SELECT account_id FROM public.telegram_tester_requests
   WHERE idempotency_key='00000000-0000-4000-8000-000000000401'));
DELETE FROM public.account_profile_grants WHERE account_id IN
 (SELECT id FROM public.agent_accounts WHERE feedback_namespace='synthetic-owner' OR
  id IN (SELECT account_id FROM public.telegram_tester_requests
   WHERE idempotency_key='00000000-0000-4000-8000-000000000401'));
DELETE FROM public.telegram_tester_requests
 WHERE idempotency_key='00000000-0000-4000-8000-000000000401';
DELETE FROM public.agent_accounts WHERE feedback_namespace='synthetic-owner' OR
 (role='TESTER' AND feedback_namespace LIKE 'acct_%');
"""))
        rows = self.sql("""
SELECT public.bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic',
 'synthetic-owner')::text;
SELECT outcome FROM public.telegram_create_tester(
 '00000000-0000-4000-8000-000000000401',statement_timestamp()+interval '1 day');
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='OWNER'),
 '123','OWNER_CONNECT',501,sha256(convert_to('race-owner','UTF8')));
SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts WHERE role='TESTER'),
 '123','TESTER_CONNECT',502,sha256(convert_to('race-tester','UTF8')));
""")
        self.assertEqual(["OK", "OK", "OK"], rows[1:])
        owner_id = rows[0]
        tester_id = self.sql("SELECT id::text FROM public.agent_accounts WHERE role='TESTER';")[0]

        def gated(account_id, blocked_sql, release_sql):
            command = ["docker", "exec", "-i", self.container, "psql", "-X", "-q", "-A", "-t",
                       "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", "job_agent"]
            gate = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, text=True, bufsize=1)

            def close_gate():
                if gate.poll() is None:
                    gate.kill()
                    gate.communicate(timeout=5)
                for stream in (gate.stdin, gate.stdout, gate.stderr):
                    if stream and not stream.closed:
                        stream.close()

            self.addCleanup(close_gate)
            gate.stdin.write(f"BEGIN; SELECT id FROM public.agent_accounts WHERE id='{account_id}' FOR UPDATE; "
                             "SELECT 'GATE';\n")
            gate.stdin.flush()
            for _ in range(3):
                if gate.stdout.readline().strip() == "GATE":
                    break
            else:
                self.fail("Account lock gate was not acquired")
            result = {}

            def blocked():
                result["call"] = subprocess.run(command, input=blocked_sql, text=True,
                                                capture_output=True, timeout=15)

            thread = threading.Thread(target=blocked, daemon=True)
            thread.start()
            try:
                for _ in range(40):
                    waiting = self.sql("SELECT count(*) FROM pg_stat_activity WHERE "
                        "wait_event_type='Lock' AND query LIKE '%telegram_%' AND pid<>pg_backend_pid();")
                    if waiting == ["1"]:
                        break
                    time.sleep(0.05)  # Scheduling only; deadlines are fixture updates.
                else:
                    self.fail("Competing session did not wait on the held account row")
                gate.stdin.write(release_sql + " COMMIT;\n")
                gate.stdin.flush()
                gate.stdin.close()
                gate.wait(timeout=10)
            finally:
                if gate.poll() is None:
                    gate.kill()
                    gate.wait(timeout=5)
                thread.join(timeout=16)
            self.assertFalse(thread.is_alive())
            self.assertEqual(0, gate.returncode, gate.stderr.read()[:500])
            self.assertEqual(0, result["call"].returncode, safe_error(result["call"].stderr))
            return result["call"].stdout.strip().splitlines()

        capture_owner = ("SELECT outcome,confirmation_code IS NULL FROM public.telegram_capture_link("
                         "'123',sha256(convert_to('race-owner','UTF8')),501,501);")
        rows = gated(owner_id, capture_owner,
            "SELECT outcome FROM public.telegram_capture_link('123',"
            "sha256(convert_to('race-owner','UTF8')),501,501);")
        self.assertEqual(["ALREADY_CAPTURED|t"], rows)
        # Capture versus tester revocation: delayed capture cannot bind a candidate.
        rows = gated(tester_id,
            "SELECT outcome FROM public.telegram_capture_link('123',"
            "sha256(convert_to('race-tester','UTF8')),502,502);",
            f"SELECT public.telegram_revoke_tester('{tester_id}'::uuid);")
        self.assertEqual(["ACCOUNT_SUSPENDED"], rows)
        self.assertEqual(["0"], self.sql("SELECT count(*) FROM public.telegram_account_links "
            "WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='TESTER') "
            "AND state='CAPTURED';"))

        # Confirmation wins the account lock; the delayed disconnect must revoke it.
        self.sql("SELECT public.telegram_cancel_link((SELECT id FROM public.telegram_account_links "
                 "WHERE account_id=(SELECT id FROM public.agent_accounts WHERE role='OWNER')));")
        self.sql("SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts "
                 "WHERE role='OWNER'),'123','OWNER_CONNECT',503,"
                 "sha256(convert_to('race-confirm','UTF8')));")
        code = self.sql("SELECT confirmation_code FROM public.telegram_capture_link("
            "'123',sha256(convert_to('race-confirm','UTF8')),503,503);")[0]
        link_id = self.sql("SELECT id::text FROM public.telegram_account_links "
            "WHERE expected_telegram_user_id=503;")[0]
        rows = gated(owner_id,
            f"SELECT public.telegram_disconnect_owner('{owner_id}'::uuid);",
            f"SELECT public.telegram_confirm_link('{link_id}'::uuid,'123','OWNER_CONNECT',503,'{code}');")
        self.assertEqual(["OK"], rows)
        self.assertEqual(["REVOKED"], self.sql("SELECT state FROM public.account_external_identities "
            "WHERE provider='TELEGRAM' AND telegram_user_id=503;"))

        # Disconnect wins the account lock; delayed confirmation cannot restore access.
        self.sql("SELECT outcome FROM public.telegram_issue_link((SELECT id FROM public.agent_accounts "
                 "WHERE role='OWNER'),'123','OWNER_CONNECT',504,"
                 "sha256(convert_to('race-disconnect','UTF8')));")
        code = self.sql("SELECT confirmation_code FROM public.telegram_capture_link("
            "'123',sha256(convert_to('race-disconnect','UTF8')),504,504);")[0]
        link_id = self.sql("SELECT id::text FROM public.telegram_account_links "
            "WHERE expected_telegram_user_id=504;")[0]
        rows = gated(owner_id,
            f"SELECT public.telegram_confirm_link('{link_id}'::uuid,'123','OWNER_CONNECT',504,'{code}');",
            f"SELECT public.telegram_disconnect_owner('{owner_id}'::uuid);")
        self.assertEqual(["CANCELLED"], rows)
        self.assertEqual(["0"], self.sql("SELECT count(*) FROM public.account_external_identities "
            "WHERE provider='TELEGRAM' AND state='ACTIVE';"))

    def test_account_feedback_insert_sql_enforces_current_decide_grant(self):
        script = ["""
BEGIN;
TRUNCATE account_profile_grants,account_external_identities,agent_accounts RESTART IDENTITY CASCADE;
TRUNCATE vacancies,source_items,employers,evaluation_profiles RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name)
 VALUES('synthetic','account-feedback','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(1101,1,'himalayas','1101','Java Engineer',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(1101,'himalayas','1101','himalayas','1101',
 'https://example.test/job/1101',now(),'{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1101,1101);
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
 VALUES('alex-de','v1',repeat('d',64));
SELECT bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner');
"""]

        def submit(request_id, owner="synthetic-owner"):
            expected = page.review_context_sql("1101")
            sql = page.INSERT_FEEDBACK_ACCOUNT_SQL.replace(
                ":context_hash", "(SELECT context_hash FROM (" + expected + ") expected)")
            values = {"request": f"'{request_id}'", "profile": "'alex-de'", "vacancy": "1101",
                      "decision": "'INTERESTED'", "reason": "NULL", "owner": f"'{owner}'",
                      "issuer": "'https://cognito-idp.us-east-1.amazonaws.com/synthetic'",
                      "subject": "'synthetic-owner'"}
            for name in sorted(values, key=len, reverse=True):
                sql = sql.replace(":" + name, values[name])
            script.extend((sql + ";", "SELECT count(*) FROM review_feedback;"))

        first = str(uuid.uuid4())
        submit(first)
        submit(first)  # Exact request replay is still idempotent.
        script.append("UPDATE account_profile_grants SET expires_at=now()-interval '1 second';")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET expires_at=now()+interval '1 day', revoked_at=now();")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET revoked_at=NULL, can_decide=false;")
        submit(str(uuid.uuid4()))
        script.append("UPDATE account_profile_grants SET can_decide=true;")
        submit(str(uuid.uuid4()), owner="acct_wrong")
        script.append("ROLLBACK;")
        # A failed SQL statement closes the psql connection and rolls back too.
        self.assertEqual(["1"] * 6, self.sql("\n".join(script))[-6:])

    def test_account_function_effective_privileges_before_and_after_operator_grant(self):
        script = ["""
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='job_agent_app') THEN CREATE ROLE job_agent_app; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader; END IF;
 IF NOT EXISTS(SELECT 1 FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN CREATE ROLE job_agent_feedback_writer; END IF;
END $$;
GRANT USAGE ON SCHEMA public TO job_agent_app,job_agent_page_reader,job_agent_feedback_writer;
REVOKE EXECUTE ON FUNCTION account_actor_for_cognito(text,text,text,text)
 FROM job_agent_app,job_agent_page_reader,job_agent_feedback_writer;
"""]
        roles = ("job_agent_app", "job_agent_page_reader", "job_agent_feedback_writer")
        for signature in ("bootstrap_owner_account(text,text)",
                          "account_actor_for_telegram(text,bigint,bigint,text,text)"):
            for role in roles:
                script.append(f"SELECT has_function_privilege('{role}','public.{signature}','EXECUTE')::text;")
            script.append("SELECT count(*) FROM pg_proc p CROSS JOIN LATERAL "
                "aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) acl "
                f"WHERE p.oid='public.{signature}'::regprocedure AND acl.grantee=0;")
        for role in roles:
            script.append(
                "SELECT has_function_privilege('" + role + "',"
                "'public.account_actor_for_cognito(text,text,text,text)','EXECUTE')::text;")
        script.append("GRANT EXECUTE ON FUNCTION account_actor_for_cognito(text,text,text,text) "
                      "TO job_agent_page_reader,job_agent_feedback_writer;")
        for role in roles[1:]:
            script.append(
                "SELECT has_function_privilege('" + role + "',"
                "'public.account_actor_for_cognito(text,text,text,text)','EXECUTE')::text;")
            script.append("SET LOCAL ROLE " + role + "; SELECT count(*) FROM "
                          "account_actor_for_cognito('', '', '', ''); RESET ROLE;")
        script.append("SELECT has_function_privilege('job_agent_app',"
                      "'public.account_actor_for_cognito(text,text,text,text)','EXECUTE')::text;")
        script.append("ROLLBACK;")
        results = self.sql("\n".join(script))
        self.assertEqual(["false", "false", "false", "0"] * 2 + ["false"] * 3
                         + ["true", "0"] * 2 + ["false"], results)

    def test_account_foundation_bootstrap_grant_expiry_and_owner_report_isolation(self):
        script = """
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
  CREATE ROLE job_agent_page_reader;
 END IF;
END $$;
GRANT EXECUTE ON FUNCTION account_actor_for_cognito(text,text,text,text) TO job_agent_page_reader;
SELECT bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner');
SELECT bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner');
INSERT INTO agent_accounts(role,feedback_namespace) VALUES('TESTER','acct_tester');
INSERT INTO account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id)
 SELECT id,'TELEGRAM','synthetic-bot',5000000000,5000000001
 FROM agent_accounts WHERE feedback_namespace='acct_tester';
INSERT INTO account_profile_grants(account_id,profile_id,can_browse,can_decide,expires_at)
 SELECT id,'alex-de',true,true,now()-interval '1 second'
 FROM agent_accounts WHERE feedback_namespace='acct_tester';
SELECT count(*) FROM account_actor_for_telegram('synthetic-bot',5000000000,5000000001,'alex-de','DECIDE');
UPDATE account_profile_grants SET expires_at=now()+interval '1 day'
 WHERE account_id=(SELECT id FROM agent_accounts WHERE feedback_namespace='acct_tester');
SELECT feedback_namespace FROM account_actor_for_telegram('synthetic-bot',5000000000,5000000001,'alex-de','DECIDE');
SELECT count(*) FROM account_actor_for_telegram('synthetic-bot',5000000000,5000000002,'alex-de','DECIDE');
UPDATE account_profile_grants SET revoked_at=now()
 WHERE account_id=(SELECT id FROM agent_accounts WHERE feedback_namespace='acct_tester');
SELECT count(*) FROM account_actor_for_telegram('synthetic-bot',5000000000,5000000001,'alex-de','DECIDE');
SET ROLE job_agent_page_reader;
SELECT feedback_namespace FROM account_actor_for_cognito(
 'https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner','alex-at','BROWSE');
RESET ROLE;
SELECT count(*) FROM (VALUES ('synthetic-owner'::text,'review-v1'::text),
 ('acct_tester','review-v1')) f(owner_subject,context_version)
 WHERE """ + page.feedback_owner_sql('f') + """;
ROLLBACK;
"""
        results = self.sql(script)
        self.assertEqual(["0", "acct_tester", "0", "0", "synthetic-owner", "1"], results[-6:])
        self.assertIn(page.feedback_owner_sql('f'), page.QUALITY_SQL)

    def test_account_identity_rejects_null_shapes_duplicates_mutation_and_wrong_bootstrap(self):
        script = """
BEGIN;
SELECT bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','synthetic-owner');
INSERT INTO agent_accounts(role,feedback_namespace) VALUES('TESTER','acct_negative');
DO $$
DECLARE aid uuid;
BEGIN
 SELECT id INTO aid FROM agent_accounts WHERE feedback_namespace='acct_negative';
 BEGIN
  INSERT INTO account_external_identities(account_id,provider,issuer,subject)
  VALUES(aid,'COGNITO','synthetic',NULL);
  RAISE EXCEPTION 'NULL Cognito subject accepted';
 EXCEPTION WHEN check_violation THEN NULL; END;
 BEGIN
  INSERT INTO account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id)
  VALUES(aid,'TELEGRAM','bot',NULL,4);
  RAISE EXCEPTION 'NULL Telegram user accepted';
 EXCEPTION WHEN check_violation THEN NULL; END;
 BEGIN
  INSERT INTO account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id)
  VALUES(aid,'TELEGRAM','bot',4,NULL);
  RAISE EXCEPTION 'NULL private chat accepted';
 EXCEPTION WHEN check_violation THEN NULL; END;
 BEGIN
  INSERT INTO account_external_identities(account_id,provider,issuer,subject,telegram_user_id,private_chat_id)
  VALUES(aid,'TELEGRAM','bot','wrong',4,4);
  RAISE EXCEPTION 'Telegram subject accepted';
 EXCEPTION WHEN check_violation THEN NULL; END;
 INSERT INTO account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id)
 VALUES(aid,'TELEGRAM','bot',5000000000,5000000001);
 BEGIN
  INSERT INTO account_external_identities(account_id,provider,issuer,telegram_user_id,private_chat_id)
  VALUES(aid,'TELEGRAM','bot',5000000000,5000000002);
  RAISE EXCEPTION 'Duplicate Telegram user accepted';
 EXCEPTION WHEN unique_violation THEN NULL; END;
 BEGIN
  UPDATE account_external_identities SET private_chat_id=5000000002 WHERE account_id=aid;
  RAISE SQLSTATE 'P1234' USING MESSAGE = 'External identity mutation accepted';
 EXCEPTION WHEN raise_exception THEN NULL; END;
 BEGIN
  UPDATE agent_accounts SET feedback_namespace='acct_changed' WHERE id=aid;
  RAISE SQLSTATE 'P1234' USING MESSAGE = 'Account namespace mutation accepted';
 EXCEPTION WHEN raise_exception THEN NULL; END;
 BEGIN
  PERFORM bootstrap_owner_account('https://cognito-idp.us-east-1.amazonaws.com/synthetic','other-owner');
  RAISE SQLSTATE 'P1234' USING MESSAGE = 'Owner bootstrap mismatch accepted';
 EXCEPTION WHEN raise_exception THEN NULL; END;
END $$;
SELECT count(*) FROM account_external_identities WHERE provider='TELEGRAM';
ROLLBACK;
"""
        self.assertEqual("1", self.sql(script)[-1])

    def test_account_tables_revoke_inherited_batch_defaults_and_runtime_access(self):
        migration = (ROOT / "src/main/resources/db/migration/V34__account_foundation.sql").read_text()
        script = """
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='job_agent_app') THEN CREATE ROLE job_agent_app; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader; END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN CREATE ROLE job_agent_feedback_writer; END IF;
END $$;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO job_agent_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE,SELECT,UPDATE ON SEQUENCES TO job_agent_app;
CREATE TABLE public.account_default_probe(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY);
SELECT has_table_privilege('job_agent_app','public.account_default_probe','SELECT')::text;
SELECT has_sequence_privilege('job_agent_app','public.account_default_probe_id_seq','USAGE')::text;
DROP TABLE public.account_default_probe;
DROP FUNCTION public.bootstrap_owner_account(text,text);
DROP FUNCTION public.account_actor_for_cognito(text,text,text,text);
DROP FUNCTION public.account_actor_for_telegram(text,bigint,bigint,text,text);
DROP TABLE public.account_profile_grants,public.account_external_identities,public.agent_accounts CASCADE;
DROP FUNCTION public.prevent_account_identity_change();
""" + migration + """
SELECT (NOT has_table_privilege('job_agent_app','public.agent_accounts','SELECT')
 AND NOT has_table_privilege('job_agent_app','public.account_external_identities','INSERT')
 AND NOT has_table_privilege('job_agent_page_reader','public.agent_accounts','SELECT')
 AND NOT has_table_privilege('job_agent_feedback_writer','public.account_profile_grants','SELECT')
 AND NOT EXISTS (SELECT 1 FROM pg_class c CROSS JOIN LATERAL
   aclexplode(coalesce(c.relacl,acldefault('r',c.relowner))) acl
   WHERE c.oid='public.agent_accounts'::regclass AND acl.grantee=0)
 AND NOT has_sequence_privilege('job_agent_app','public.account_external_identities_id_seq','USAGE')
 AND NOT EXISTS (SELECT 1 FROM pg_class c CROSS JOIN LATERAL
   aclexplode(coalesce(c.relacl,acldefault('S',c.relowner))) acl
   WHERE c.oid='public.account_external_identities_id_seq'::regclass AND acl.grantee=0))::text;
ROLLBACK;
"""
        self.assertEqual(["true", "true", "true"], self.sql(script)[-3:])

    def test_unified_list_uses_exact_input_identity_and_matching_source_status_counts(self):
        fixture = """
BEGIN;
SET LOCAL client_min_messages=warning;
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
  CREATE ROLE job_agent_page_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
 END IF;
END $$;
TRUNCATE vacancies, source_items, employers, evaluation_profiles RESTART IDENTITY CASCADE;
INSERT INTO employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE
VALUES (701,'synthetic-fixture','owner','Synthetic Employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
OVERRIDING SYSTEM VALUE VALUES
 (701,701,'linkedin','7001','Backend Engineer',NULL,repeat('a',64)),
 (702,701,'himalayas','7002','Java Engineer','Deutschland (Remote)',repeat('a',64)),
 (703,701,'greenhouse:fixture','7003','Java Developer','Österreich (Remote)',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE
SELECT id,namespace,id::text,namespace,id::text,'https://example.test/job/'||id,now(),'{}',version,'v1',repeat('a',64),repeat('a',64)
FROM (VALUES (701,'linkedin:gmail','linkedin-alert-v1'),(702,'himalayas','himalayas-search-v1'),
 (703,'greenhouse:fixture','greenhouse-board-v1')) fixture(id,namespace,version);
-- Equal unknown-publication keys: stable vacancy-ID tie-break, not clock/insertion order.
UPDATE source_items SET created_at='2026-11-29T10:00:00Z' WHERE id IN (701,702,703);
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (701,701),(702,702),(703,703);
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
VALUES ('alex-de','v1',repeat('e',64)),('alex-at','v1',repeat('f',64));
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
SELECT id,id,'java-backend-candidate-v3','CANDIDATE','JAVA_BACKEND_TITLE' FROM vacancies;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url,expires_at)
VALUES (701,701,repeat('b',64),'https://www.linkedin.com/jobs/view/7001/',NULL),
 (702,702,repeat('c',64),'https://himalayas.app/jobs/fixture',now()-interval '1 day'),
 (703,703,repeat('d',64),'https://example.test/job/7003',NULL);
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,
 criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,
 country_eligibility)
VALUES (701,701,repeat('b',64),'alex-de','v1',repeat('e',64),'rules-linkedin-location-v1','NEEDS_REVIEW',1,'PREFERRED',
 '["ROLE_PREFERRED"]','["SALARY_UNKNOWN","WORK_ELIGIBILITY_UNCONFIRMED"]','[]','https://example.test/job/701','UNKNOWN'),
 (701,701,repeat('a',64),'alex-de','v1',repeat('e',64),'rules-linkedin-location-v1','SUITABLE',1,'PREFERRED',
 '[]','[]','[]','https://example.test/job/701','CONFIRMED'),
 (703,703,repeat('a',64),'alex-de','v1',repeat('e',64),'rules-v3','SUITABLE',1,'PREFERRED',
 '[]','[]','[]','https://example.test/job/703','CONFIRMED');
"""
        fixture += "UPDATE vacancy_evaluations SET country_evidence_policy='country-linkedin-v1' WHERE policy_version='rules-linkedin-location-v1';"
        def query(profile="alex-de", source="ALL", status="ALL", limit=20, offset=0):
            sql = page.SQL
            for key, value in {"profile": profile, "source": source, "status": status,
                               "limit": limit, "offset": offset}.items():
                sql = sql.replace(":" + key, str(value) if isinstance(value, int) else "'" + value + "'")
            return "SET LOCAL ROLE job_agent_page_reader; " + sql + "; RESET ROLE;\n"

        grants = ";\n".join((*reader.GRANTS,
            "GRANT SELECT (" + ", ".join(feedback.READ_COLUMNS) +
            ") ON public.review_feedback TO job_agent_page_reader"))
        statements = [query(), query(status="SHORTLIST"), query(source="LINKEDIN"),
                      query(source="HIMALAYAS"), query(limit=1), query(limit=1, offset=1),
                      query(profile="alex-at", source="LINKEDIN")]
        results = self.sql(fixture + grants + ";\n" + "".join(statements) +
            "UPDATE vacancies SET title='Senior Backend Engineer' WHERE id=701;\n" + query(source="LINKEDIN") +
            "SELECT has_table_privilege('job_agent_page_reader','vacancy_evaluation_inputs','UPDATE'), "
            "has_column_privilege('job_agent_page_reader','source_items','raw_payload','SELECT'); ROLLBACK;")
        rows = [row.split("|") for row in results]
        self.assertEqual(["703", "701"], [r[1] for r in rows[:2]])
        self.assertEqual(["2", "2"], [r[24] for r in rows[:2]])
        self.assertEqual("CURRENT", rows[1][16])
        self.assertEqual("NEEDS_REVIEW", rows[1][5])  # Not the later stale SUITABLE result.
        self.assertEqual("STALE", rows[0][16])
        self.assertEqual("", rows[0][5])
        self.assertEqual("AUSTRIA", rows[0][22])
        self.assertEqual("0", rows[2][24])
        self.assertEqual("1", rows[3][24])
        self.assertEqual("0", rows[4][24])
        self.assertEqual("2", rows[5][24])
        self.assertEqual("701", rows[6][1])
        self.assertEqual("NOT_EVALUATED", rows[7][16])
        self.assertEqual("", rows[7][5])
        self.assertEqual("INPUT_REFRESH_REQUIRED", rows[8][16])
        self.assertEqual("", rows[8][5])
        self.assertEqual(["f", "f"], rows[9])

    def test_exact_vacancy_recovery_beyond_first_100_under_reader(self):
        fixture = """
BEGIN;
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader LOGIN; END IF;
END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','exact-recovery','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT n,1,'himalayas',n::text,'Current title '||n,'Vienna, Austria',repeat('a',64)
 FROM generate_series(10001,10121) n;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,'himalayas',id::text,'himalayas',id::text,'https://example.test/job/'||id,
 now(),'{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64) FROM vacancies;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT id,id FROM vacancies;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT id,id,repeat('b',64),'https://example.test/job/'||id FROM vacancies;
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
 VALUES('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
"""
        grants = ";".join(reader.GRANTS) + ";GRANT SELECT (" + ",".join(feedback.READ_COLUMNS) + ") ON review_feedback TO job_agent_page_reader;"
        def query(statement, profile="alex-de", vacancy_id=10001):
            for key, value in {"profile":profile,"source":"ALL","status":"ALL","limit":100,
                               "offset":0,"vacancy_id":vacancy_id}.items():
                statement = statement.replace(":"+key, str(value) if type(value) is int else "'"+value+"'")
            return "SET ROLE job_agent_page_reader; " + statement + "; RESET ROLE;"
        self.sql(fixture.replace("BEGIN;", "") + grants)
        try:
            listed = self.sql(query(page.SQL))
            self.assertEqual(100,len(listed))
            self.assertNotIn("10001", [r.split("|")[1] for r in listed])
            de = self.sql(query(page.VACANCY_LOOKUP_SQL))[0].split("|")
            at = self.sql(query(page.VACANCY_LOOKUP_SQL,profile="alex-at"))[0].split("|")
            self.assertEqual(("10001","Current title 10001","Vienna, Austria","1"),(de[1],de[2],de[21],de[24]))
            self.assertEqual(64,len(de[38]))
            self.assertNotEqual(de[38],at[38])  # Selected-profile context cannot be reused for the other country.
            missing = self.sql(query(page.VACANCY_LOOKUP_SQL,vacancy_id=99999))[0].split("|")
            self.assertEqual("",missing[1]); self.assertEqual("0",missing[24])
            self.sql("UPDATE vacancy_evaluation_inputs SET expires_at=now()-interval '1 day' WHERE vacancy_id=10001;")
            expired = self.sql(query(page.VACANCY_LOOKUP_SQL))[0].split("|")
            self.assertEqual("10001",expired[1]); self.assertEqual("f",expired[19])
            self.assertEqual(["f|f"], self.sql("SET ROLE job_agent_page_reader; SELECT "
                "has_table_privilege(current_user,'vacancies','UPDATE'), "
                "has_column_privilege(current_user,'source_items','raw_payload','SELECT'); RESET ROLE;"))
        finally:
            self.sql("TRUNCATE vacancies,source_items,employers,evaluation_profiles RESTART IDENTITY CASCADE;")

    def test_shared_dates_selection_context_and_column_grants(self):
        self.sql("""
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader LOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN CREATE ROLE job_agent_feedback_writer LOGIN; END IF;
END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','dates','Synthetic employer');
INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,content_digest)
 VALUES(1,'himalayas','fixture','Java Engineer',repeat('a',64));
INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,
 created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
VALUES('himalayas','one','himalayas','fixture','https://example.test/job','2026-11-20T12:00:00Z',
 '2026-11-29T12:00:00Z','{}','himalayas-search-v1','v1',repeat('a',64),repeat('a',64)),
 ('linkedin:gmail','two','linkedin','fixture','https://example.test/job','2026-11-19T12:00:00Z',
 '2026-11-30T12:00:00Z','{}','linkedin-alert-v1','v1',repeat('a',64),repeat('c',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,1),(1,2);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(1,1,repeat('b',64),'https://example.test/job');
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash) VALUES('alex-de','v1',repeat('d',64));
""")
        self.sql(";".join(reader.GRANTS) + ";GRANT SELECT ("+",".join(feedback.READ_COLUMNS)+") ON review_feedback TO job_agent_page_reader;")
        for table, columns in feedback.WRITER_SELECT.items():
            self.sql("GRANT SELECT ("+",".join(columns)+") ON "+table+" TO job_agent_feedback_writer;")
        self.sql("GRANT USAGE ON SCHEMA public TO job_agent_feedback_writer;")

        def append(at, publication, availability=None):
            facts = {"version":"vacancy-dates-v1","publication":publication,
                     "availability":availability or {"status":"UNVERIFIED"}}
            self.sql("INSERT INTO source_observation_facts(source_item_id,observed_at,facts) VALUES(1,'"+at+"','"+
                     json.dumps(facts).replace("'","''")+"'::jsonb);")
        def facts():
            return json.loads(self.sql("SET ROLE job_agent_page_reader; SELECT facts::text FROM vacancy_date_facts WHERE vacancy_id=1; RESET ROLE;")[0])
        def context(role="job_agent_page_reader"):
            statement = page.review_context_sql("1").replace(":profile","'alex-de'")
            return self.sql("SET ROLE "+role+"; SELECT context_hash FROM ("+statement+") ctx; RESET ROLE;")[0]
        timestamp={"kind":"TIMESTAMP","precision":"SOURCE_REPORTED","value":"2026-11-20T10:00:00Z",
                   "day":"2026-11-20","field":"pubDate","wording":"2026-11-20T10:00:00Z"}
        append("2026-11-29T12:00:00Z",timestamp)
        baseline=facts(); token=context()
        self.assertTrue(baseline["firstStoredAt"].startswith("2026-11-29"))
        self.assertTrue(baseline["firstAlertReceivedAt"].startswith("2026-11-19"))
        self.assertEqual("TIMESTAMP",baseline["publication"]["kind"])
        self.assertEqual(token,context("job_agent_feedback_writer"))
        self.assertEqual(token,context())  # Reading later alone cannot change context.
        statement = page.review_context_sql("1").replace(":profile","'alex-de'")
        other_zone = self.sql("SET TIME ZONE 'Europe/Berlin'; SET ROLE job_agent_page_reader; SELECT context_hash FROM ("+statement+") ctx; RESET ROLE;")[0]
        self.assertEqual(token,other_zone)
        append("2026-11-30T12:00:00Z",{"kind":"UNKNOWN","precision":"UNKNOWN"})
        self.assertEqual(token,context())  # No-information retrieval must not erase earlier evidence.
        self.assertEqual(baseline["firstStoredAt"],facts()["firstStoredAt"])
        append("2026-12-01T12:00:00Z",{"kind":"DATE_ONLY","precision":"SOURCE_REPORTED","value":"2026-11-20","day":"2026-11-20"},
               {"status":"OPEN","basis":"SOURCE_PUBLISHED_LIST","checkedAt":"2026-12-01T12:00:00Z"})
        self.assertEqual("TIMESTAMP",facts()["publication"]["kind"])
        checked=facts()["availability"]["checkedAt"]
        append("2026-12-02T12:00:00Z",{"kind":"UNKNOWN","precision":"UNKNOWN"})
        self.assertEqual(checked,facts()["availability"]["checkedAt"])
        append("2026-12-03T12:00:00Z",{"kind":"UNKNOWN","precision":"UNKNOWN"},
               {"status":"CLOSED","basis":"SYNTHETIC_EXPLICIT_STATUS","checkedAt":"2026-12-03T12:00:00Z"})
        self.assertEqual("CLOSED",facts()["availability"]["status"])
        self.assertNotEqual(token,context())
        append("2026-12-04T12:00:00Z",{**timestamp,"value":"2026-11-21T10:00:00Z","day":"2026-11-21"})
        self.assertEqual("UNKNOWN",facts()["publication"]["kind"])
        self.assertTrue(facts()["publicationDisagreement"])
        self.assertEqual(3,len(facts()["publicationEvidence"]))
        self.assertEqual(["f|f|f"],self.sql("SET ROLE job_agent_page_reader; SELECT "
            "has_column_privilege(current_user,'source_items','raw_payload','SELECT'), "
            "has_column_privilege(current_user,'source_observation_facts','facts','SELECT'), "
            "has_table_privilege(current_user,'vacancy_date_facts','UPDATE'); RESET ROLE;"))

    def test_browse_filters_and_publication_sorting_under_reader(self):
        fixture_roles = {"job_agent_page_reader", "job_agent_feedback_writer"}
        existing_roles = set(self.sql("SELECT rolname FROM pg_roles WHERE rolname IN ('job_agent_page_reader','job_agent_feedback_writer');"))
        created_roles = fixture_roles - existing_roles
        def cleanup_fixture():
            self.sql("TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;")
            remaining = set(self.sql("SELECT rolname FROM pg_roles WHERE rolname IN ('job_agent_page_reader','job_agent_feedback_writer');"))
            for role in sorted(created_roles & remaining):
                self.sql(f"DROP OWNED BY {role}; DROP ROLE {role};")
        self.addCleanup(cleanup_fixture)
        self.sql("""
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader LOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN CREATE ROLE job_agent_feedback_writer LOGIN; END IF;
END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE VALUES(3000,'synthetic','browse','Synthetic employer');
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash) VALUES('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
""")
        # id, source, dedicated location, stored publication claim, availability, first storage.
        samples = [
            (3001,'greenhouse:fixture','Berlin, Germany (Remote)','2026-11-27T12:00:00Z','OPEN','2026-11-29T10:00:00Z'),
            (3002,'lever:fixture','Vienna, Austria (Hybrid)','2026-11-27T18:00:00Z','OPEN','2026-11-29T10:00:00Z'),
            (3003,'himalayas','Remote Worldwide','2026-11-27','UNVERIFIED','2026-11-29T10:00:00Z'),
            (3004,'linkedin','Germany (Remote)','2026-11-26T23:30:00Z','UNVERIFIED','2026-11-29T10:00:00Z'),
            (3005,'linkedin','Remote Europe',None,'UNVERIFIED','2026-11-29T16:00:00Z'),
            (3006,'greenhouse:fixture','Paris, France',None,'OPEN','2026-11-29T12:00:00Z'),
            (3007,'lever:fixture','Graz, Austria (On-site)',None,'CLOSED','2026-11-29T20:00:00Z'),
            (3008,'himalayas',None,'2026-11-28T09:00:00Z','UNVERIFIED','2026-11-29T10:00:00Z'),
            (3009,'greenhouse:fixture','Germany (Remote)','2026-11-27T12:00:00Z','OPEN','2026-11-29T10:00:00Z'),
            (3010,'linkedin','Remote hybrid',None,'UNVERIFIED','2026-11-29T16:00:00Z'),
            (3011,'himalayas','Germany','2026-11-28','UNVERIFIED','2026-11-29T10:00:00Z'),
            (3012,'himalayas',None,None,'UNVERIFIED','2026-11-28T10:00:00Z'),
        ]
        def literal(value):
            return 'NULL' if value is None else "'"+str(value).replace("'","''")+"'"
        for identity,namespace,location,published,availability,stored in samples:
            version = 'linkedin-alert-v1' if namespace=='linkedin' else 'himalayas-search-v1' if namespace=='himalayas' else 'greenhouse-board-v1' if namespace.startswith('greenhouse:') else 'lever-postings-v1'
            self.sql(f"INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest) OVERRIDING SYSTEM VALUE VALUES({identity},3000,{literal(namespace)},{literal(identity)},'Java role {identity}',{literal(location)},repeat('a',64));"
                f"INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest) OVERRIDING SYSTEM VALUE VALUES({identity},{literal(namespace)},{literal(identity)},{literal(namespace)},{literal(identity)},'https://example.test/job/{identity}','2026-11-29T12:00:00Z',{literal(stored)},'{{}}',{literal(version)},'v1',repeat('a',64),repeat('a',64));"
                f"INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES({identity},{identity});"
                f"INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url) VALUES({identity},{identity},repeat('b',64),'https://example.test/job/{identity}');"
                f"INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason) VALUES({identity},{identity},'java-backend-candidate-v3','CANDIDATE','JAVA_BACKEND_TITLE');")
            if namespace=='linkedin':
                direction={3004:'GERMANY',3005:'REMOTE_EUROPE',3010:'UNKNOWN'}[identity]
                self.sql(f"INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at) VALUES('browse-{identity}','2026-11-29T12:00:00Z',1,0,'COMPLETE',now());"
                    f"INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,advertised_direction,parsed_direction,advertised_location) VALUES('browse-{identity}',{literal(identity)},{identity},{identity},'CREATED',{literal(direction)},{literal(direction)},{literal(location)});")
            publication={"kind":"UNKNOWN","precision":"UNKNOWN"}
            if published:
                publication={"kind":"TIMESTAMP" if 'T' in published else "DATE_ONLY","precision":"SOURCE_REPORTED",
                             "value":published,"day":published[:10],"field":"synthetic-publication","wording":published}
            if identity==3005:
                publication={"kind":"RELATIVE","precision":"RELATIVE_UNINTERPRETED","wording":"2 days ago","referenceTime":"2026-11-29T12:00:00Z"}
            facts={"version":"vacancy-dates-v1","publication":publication,"availability":{"status":availability,"basis":"SYNTHETIC_EXPLICIT_STATUS"}}
            if availability!='UNVERIFIED':facts['availability']['checkedAt']='2026-11-29T12:00:00Z'
            self.sql(f"INSERT INTO source_observation_facts(source_item_id,observed_at,facts) VALUES({identity},'2026-11-29T12:00:00Z',{literal(json.dumps(facts))}::jsonb);")
            if identity==3010:
                for index,day in enumerate(('2026-11-20','2026-11-21')):
                    facts['publication']={"kind":"DATE_ONLY","precision":"SOURCE_REPORTED","value":day,"day":day}
                    self.sql(f"INSERT INTO source_observation_facts(source_item_id,observed_at,facts) VALUES({identity},'2026-11-30T12:00:0{index}Z',{literal(json.dumps(facts))}::jsonb);")
            for profile,criteria in (('alex-de','d'),('alex-at','e')):
                country='CONFIRMED' if (identity in (3001,3004,3009,3011) and profile=='alex-de') or (identity in (3002,3007) and profile=='alex-at') else 'UNKNOWN'
                decision='EXCLUDED' if identity==3006 else 'NEEDS_REVIEW'
                policy='rules-linkedin-location-v1' if namespace=='linkedin' else 'rules-v3'
                country_policy='country-linkedin-v1' if namespace=='linkedin' else 'country-v1'
                self.sql(f"INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy) VALUES({identity},{identity},repeat('b',64),'{profile}','v1',repeat('{criteria}',64),'{policy}','{decision}',1,'PREFERRED','[]','[\"SALARY_UNKNOWN\"]','[]','https://example.test/job/{identity}','{country}','{country_policy}');")
        # Populate the post-pagination facts join for equal timestamp keys.
        self.sql("INSERT INTO source_item_facts(source_item_id,facts) VALUES "
            "(3001,'{\"version\":\"himalayas-facts-v1\",\"employer\":\"Synthetic employer\"}'),"
            "(3009,'{\"version\":\"himalayas-facts-v1\",\"employer\":\"Synthetic employer\"}');")
        self.sql(';'.join(reader.GRANTS)+';GRANT SELECT ('+','.join(feedback.READ_COLUMNS)+') ON review_feedback TO job_agent_page_reader;')
        for table,columns in feedback.WRITER_SELECT.items():
            self.sql('GRANT SELECT ('+','.join(columns)+') ON '+table+' TO job_agent_feedback_writer;')
        self.sql('GRANT USAGE ON SCHEMA public TO job_agent_feedback_writer; GRANT INSERT ('+','.join(feedback.WRITER_INSERT)+') ON review_feedback TO job_agent_feedback_writer; GRANT USAGE ON SEQUENCE review_feedback_id_seq TO job_agent_feedback_writer;')
        self.sql(feedback.REASON_FUNCTION_GRANT + ';')
        def bind(sql,values):
            for key,value in sorted(values.items(),key=lambda item:-len(item[0])):
                sql=sql.replace(':'+key,str(value) if type(value) is int else literal(value))
            return sql
        def save(identity,decision,reason=None,owner='synthetic-owner',profile='alex-de'):
            context=bind(page.review_context_sql(str(identity)),{'owner':owner,'profile':profile})
            values={'owner':owner,'profile':profile,'vacancy':identity,'request':str(uuid.uuid4()),'decision':decision,'reason':reason}
            sql=page.INSERT_FEEDBACK_SQL.replace(':context_hash','(SELECT context_hash FROM ('+context+') current_context)')
            self.sql('SET ROLE job_agent_feedback_writer; '+bind(sql,values)+'; RESET ROLE;')
        save(3001,'INTERESTED'); save(3001,'NOT_INTERESTED','LOCATION_OR_WORK_COUNTRY',profile='alex-at')
        save(3002,'NEED_MORE_INFO','SALARY_UNKNOWN',owner='another-owner'); save(3003,'NEED_MORE_INFO','SALARY_UNKNOWN')
        save(3004,'INTERESTED'); save(3004,'NOT_INTERESTED','SALARY')
        self.sql("INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision) SELECT '"+str(uuid.uuid4())+"',vacancy_id,id,profile_id,profile_version,vacancy_revision,'INTERESTED' FROM vacancy_evaluations WHERE vacancy_id=3006 AND profile_id='alex-de';")
        # A new current evaluation preserves the earlier successfully saved owner decision.
        self.sql("UPDATE vacancy_evaluation_inputs SET input_fingerprint=repeat('c',64) WHERE vacancy_id=3001;"
            "INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy) SELECT vacancy_id,source_item_id,repeat('c',64),profile_id,profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility,country_evidence_policy FROM vacancy_evaluations WHERE vacancy_id=3001;")
        def query(profile='alex-de',owner='synthetic-owner',legacy='',limit=20,offset=0,source='ALL',status='ALL',exact=None,timezone=None,**filters):
            sql,params=page.filtered_vacancy_sql(page.browse_filters(filters))
            if exact is not None: sql=page.VACANCY_LOOKUP_SQL
            values={'profile':profile,'owner':owner,'legacy_owner':legacy,'source':source,'status':status,'limit':limit,'offset':offset}
            values.update({item['name']:page.cell_value(item['value']) for item in params})
            if exact is not None: values['vacancy_id']=exact
            zone='SET TIME ZONE '+literal(timezone)+';' if timezone else ''
            return [r.split('|') for r in self.sql(zone+'SET ROLE job_agent_page_reader; '+bind(sql,values)+'; RESET ROLE;')]
        def ids(**values):return [int(r[1]) for r in query(**values) if r[1]]
        newest=[3008,3011,3002,3009,3001,3003,3004,3007,3010,3005,3006,3012]
        oldest=[3004,3009,3001,3002,3003,3008,3011,3007,3010,3005,3006,3012]
        self.assertEqual(newest,ids());self.assertEqual(oldest,ids(sort='OLDEST'))
        self.assertEqual(oldest,ids(sort='OLDEST',timezone='Europe/Berlin'))
        self.assertEqual(newest,ids())
        for direction, expected in (("NEWEST",newest),("OLDEST",oldest)):
            pages = []
            for offset in range(0,12,2):
                rows = query(sort=direction,limit=2,offset=offset)
                self.assertEqual({'12'}, {r[24] for r in rows})
                pages.extend(int(r[1]) for r in rows if r[1])
            self.assertEqual(expected,pages)
            self.assertEqual(12,len(set(pages)))
            beyond = query(sort=direction,limit=2,offset=12)
            self.assertEqual(1,len(beyond))
            self.assertEqual(('', '12'),(beyond[0][1],beyond[0][24]))
            empty = query(sort=direction,source='HIMALAYAS',geography='AUSTRIA')
            self.assertEqual(1,len(empty))
            self.assertEqual(('', '0'),(empty[0][1],empty[0][24]))
            selected = [identity for offset in range(0,4,2) for identity in
                ids(sort=direction,source='CAREER_BOARDS',publication='KNOWN',limit=2,offset=offset)]
            expected_filtered = [identity for identity in expected if identity in (3001,3002,3009)]
            self.assertEqual(expected_filtered,selected)
            self.assertEqual({'3'}, {r[24] for r in query(sort=direction,source='CAREER_BOARDS',publication='KNOWN',limit=2)})
        self.assertEqual(newest[:7],ids(publication='KNOWN'));self.assertEqual(newest[7:],ids(publication='UNKNOWN'))
        self.assertEqual([3002,3009,3001,3003],ids(publishedFrom='2026-11-27',publishedTo='2026-11-27'))
        self.assertEqual([3008,3011],ids(publishedFrom='2026-11-28'));self.assertEqual([3004],ids(publishedTo='2026-11-26'))
        self.assertEqual([3008,3011,3003,3012],ids(source='HIMALAYAS'))
        self.assertEqual([3009,3001],ids(availability='OPEN',geography='GERMANY',arrangement='REMOTE'))
        self.assertEqual([3001],ids(profile='alex-at',availability='OPEN',geography='GERMANY',arrangement='REMOTE',reviewed='REVIEWED'))
        self.assertEqual([3001],ids(ownerDecision='INTERESTED'));self.assertEqual([3003],ids(ownerDecision='NEED_MORE_INFO'))
        self.assertEqual([3004],ids(ownerDecision='NOT_INTERESTED'))
        self.assertEqual([3001,3004],ids(reviewed='REVIEWED',publication='KNOWN',publishedTo='2026-11-27',arrangement='REMOTE',geography='GERMANY'))
        self.assertEqual([3002],ids(owner='another-owner',reviewed='REVIEWED'))
        self.assertEqual([3001],ids(profile='alex-at',reviewed='REVIEWED'))
        self.assertEqual([3006],ids(legacy='synthetic-owner',ownerDecision='INTERESTED',source='CAREER_BOARDS',publication='UNKNOWN'))
        self.assertEqual([],ids(owner='another-owner',legacy='synthetic-owner',ownerDecision='INTERESTED'))
        self.assertEqual([3008,3011,3002,3009,3007,3010,3005,3006,3012],ids(ownerDecision='NONE'))
        self.assertEqual(ids(ownerDecision='NONE'),ids(reviewed='UNREVIEWED'))
        self.assertEqual([3007],ids(availability='CLOSED',arrangement='ONSITE',geography='AUSTRIA'))
        self.assertEqual([3008,3010,3012],ids(geography='UNKNOWN',availability='UNVERIFIED',arrangement='UNKNOWN'))
        self.assertEqual([3005],ids(geography='REMOTE_EUROPE',arrangement='REMOTE'))
        self.assertEqual([3003],ids(geography='REMOTE_WORLDWIDE',arrangement='REMOTE'))
        self.assertEqual([3002],ids(geography='AUSTRIA',arrangement='HYBRID'))
        self.assertEqual([],ids(geography='AUSTRIA',arrangement='REMOTE',reviewed='REVIEWED'))
        self.assertNotIn(3006,ids(status='CANDIDATES'))
        reviewed=query(reviewed='REVIEWED',ownerDecision='INTERESTED')[0]
        self.assertTrue(reviewed[11])
        self.assertNotEqual(reviewed[38],reviewed[39])  # Current reevaluation does not erase the earlier decision.
        exact=query(exact=3001)[0]
        self.assertEqual('3001',exact[1]); self.assertEqual(reviewed[38],exact[38])
        self.assertEqual('INTERESTED',exact[12])
        self.assertEqual(7,int(self.sql('SELECT count(*) FROM review_feedback;')[0]))
        self.assertEqual(['f|f|f'],self.sql("SET ROLE job_agent_page_reader; SELECT has_column_privilege(current_user,'source_items','raw_payload','SELECT'),has_column_privilege(current_user,'source_observation_facts','facts','SELECT'),has_table_privilege(current_user,'review_feedback','INSERT'); RESET ROLE;"))

    def test_current_profiles_sources_pagination_and_reader_permissions(self):
        # Ownership/grant installation requires a pristine cluster-wide role namespace.
        class IsolatedReaderFixture(SqlIntegrationTest):
            pass
        IsolatedReaderFixture.setUpClass()
        self.addCleanup(IsolatedReaderFixture.tearDownClass)
        self.check_current_profiles_sources_pagination(IsolatedReaderFixture.sql)

    def check_current_profiles_sources_pagination(self, sql):
        sql("""
INSERT INTO employers(source_namespace,external_id,name) VALUES
 ('greenhouse:demo','e1','Synthetic Employer'),('synthetic','e2','Fixture');
INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,location,content_digest)
 VALUES (1,'greenhouse:demo','l1','Java Engineer','Berlin',repeat('a',64)),
        (1,'greenhouse:demo','l2','Backend Engineer','Vienna',repeat('b',64)),
        (2,'synthetic','l3','Fixture Role','Remote',repeat('c',64));
INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 VALUES ('greenhouse:demo','s1','greenhouse:demo','l1','https://jobs.example.test/1',now(),'{}',
         'greenhouse-board-v1','v1',repeat('a',64),repeat('a',64)),
        ('greenhouse:demo','s2','greenhouse:demo','l2','https://jobs.example.test/2',now(),'{}',
         'greenhouse-board-v1','v1',repeat('b',64),repeat('b',64)),
        ('synthetic','s3','synthetic','l3','https://example.test/3',now(),'{}',
         'synthetic-v1','v1',repeat('c',64),repeat('c',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (1,1),(2,2),(3,3);
INSERT INTO verified_source_registry(platform,region,source_id,employer_domain,employer_name,
 official_page_url,evidence_url,evidence_hash,verified_at,status,active)
 VALUES ('GREENHOUSE','global','demo','example.test','Synthetic Employer',
 'https://jobs.example.test','https://jobs.example.test',repeat('f',64),now(),'VERIFIED',true);
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
 VALUES ('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url) VALUES
 (1,1,repeat('a',64),'alex-de','v1',repeat('d',64),'rules-v3','SUITABLE',1,'PREFERRED',
  '["ROLE_PREFERRED"]','[]','[]','https://jobs.example.test/1'),
 (2,2,repeat('b',64),'alex-de','v1',repeat('d',64),'rules-v3','NEEDS_REVIEW',2,'RESERVE',
  '["ROLE_RESERVE"]','["WORK_ELIGIBILITY_UNCONFIRMED","SALARY_UNKNOWN"]','[]','https://jobs.example.test/2'),
 (2,2,repeat('b',64),'alex-at','v1',repeat('e',64),'rules-v3','SUITABLE',1,'PREFERRED',
  '["ROLE_PREFERRED"]','[]','[]','https://jobs.example.test/2'),
 (3,3,repeat('c',64),'alex-de','v1',repeat('d',64),'rules-v3','SUITABLE',1,'PREFERRED',
  '[]','[]','[]','https://example.test/3');
UPDATE vacancy_evaluations SET country_eligibility = 'CONFIRMED'
 WHERE (vacancy_id = 1 AND profile_id = 'alex-de') OR (vacancy_id = 2 AND profile_id = 'alex-at');
CREATE ROLE job_agent_page_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION;
""")
        before = json.loads(sql(reader.ROLE_STATE_SQL + ";")[0])
        reader.validate_role(before)
        self.assertEqual([], before["selectedColumns"])
        sql("CREATE ROLE job_agent_migrator LOGIN; GRANT USAGE ON SCHEMA public TO job_agent_migrator;")
        for table in reader.TABLE_COLUMNS:
            kind = "VIEW" if table in ("linkedin_enrichment_owner_status", "vacancy_date_facts") else "TABLE"
            sql(f"ALTER {kind} public.{table} OWNER TO job_agent_migrator;")
        # Match V30 ownership: the narrow status view is owned by the migrator, not the reader.
        for table in ("linkedin_enrichment_budget_checkpoints", "linkedin_enrichment_budget_reservations",
                      "linkedin_enrichment_owner_notices", "source_observation_facts"):
            sql(f"ALTER TABLE public.{table} OWNER TO job_agent_migrator;")
        sql("ALTER TABLE public.review_feedback OWNER TO job_agent_migrator;")
        # Match V41 executed by the migrator, including the projection's private helper.
        sql("ALTER FUNCTION public.source_fact_text(text,integer) OWNER TO job_agent_migrator;")
        sql("ALTER TABLE public.telegram_intake_boundary OWNER TO job_agent_migrator; ALTER FUNCTION public.website_vacancy_cohort(bigint) OWNER TO job_agent_migrator; ALTER FUNCTION public.telegram_new_arrival(bigint) OWNER TO job_agent_migrator;")
        sql("ALTER FUNCTION public.review_reason_set(text,jsonb) OWNER TO job_agent_migrator; ALTER FUNCTION public.review_reasons_valid(text,text,jsonb) OWNER TO job_agent_migrator;")
        sql("ALTER FUNCTION public.source_facts_projection(jsonb,boolean) OWNER TO job_agent_migrator;")
        for grant in reader.GRANTS[:2]:
            sql(grant + ";")
        for grant in reader.GRANTS[2:]:
            sql("SET ROLE job_agent_migrator; " + grant + ";")
        after = json.loads(sql(reader.ROLE_STATE_SQL + ";")[0])
        reader.validate_role(after)
        self.assertEqual(reader.EXPECTED_COLUMNS, set(after["selectedColumns"]))
        self.assertEqual(set(reader.TABLE_COLUMNS), set(json.loads(sql(reader.OWNER_SQL + ";")[0])))
        sql("SET ROLE job_agent_migrator; GRANT SELECT "
                 "(id, vacancy_id, profile_id, evaluation_id, owner_decision, owner_reason, recorded_at) "
                 "ON public.review_feedback TO job_agent_page_reader;")
        sql("SET ROLE job_agent_migrator; GRANT SELECT "
                 "(owner_subject, context_version, context_hash, owner_reasons) "
                 "ON public.review_feedback TO job_agent_page_reader;")
        sql(FIXTURE_INPUTS)
        def query(profile, limit, offset):
            statement = (page.SQL.replace(":profile", f"'{profile}'").replace(":limit", str(limit))
                         .replace(":source", "'ALL'").replace(":status", "'SHORTLIST'"))
            statement = statement.replace(":offset", str(offset))
            return [row for row in sql("SET ROLE job_agent_page_reader; " + statement + ";")
                    if row.split("|")[1]]
        def quality(profile):
            statement = page.QUALITY_SQL.replace(":profile", f"'{profile}'")
            return sql("SET ROLE job_agent_page_reader; " + statement + ";")[0].split("|")
        de = query("alex-de", 20, 0)
        at = query("alex-at", 20, 0)
        self.assertEqual(1, len(de))
        self.assertEqual(1, len(at))
        self.assertIn("Java Engineer", de[0])
        self.assertIn("Backend Engineer", at[0])
        self.assertEqual(0, len(query("alex-de", 1, 1)))
        initial_de = quality("alex-de")
        self.assertEqual(["2", "2", "1"], initial_de[:3])
        self.assertEqual({"COUNTRY_UNCONFIRMED": 1, "SHORTLISTED": 1}, json.loads(initial_de[3]))
        self.assertEqual({"WORK_ELIGIBILITY_UNCONFIRMED": 1, "SALARY_UNKNOWN": 1},
                         json.loads(initial_de[5]))
        self.assertEqual("0", initial_de[6])  # No owner decision is not an application outcome.
        self.assertEqual(["2", "1", "1"], quality("alex-at")[:3])
        self.assertEqual("", quality("alex-de")[12])  # No previous registered profile version.
        self.assertEqual({"greenhouse-board-v1": 2}, json.loads(initial_de[23]))
        sql("""
INSERT INTO employers(source_namespace,external_id,name)
 VALUES ('linkedin-unverified-job','123456','Employer unknown');
INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,content_digest)
 VALUES (3,'linkedin','123456','Java Engineer',repeat('f',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES (1000,'linkedin:gmail','message-1:123456','linkedin','123456',
 'https://www.linkedin.com/jobs/view/123456/',TIMESTAMPTZ '2026-11-18 10:00:00+00',
 '{}','linkedin-alert-v1',
 'linkedin-normalization-v1',repeat('f',64),repeat('f',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (4,1000);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
 VALUES ('message-1',TIMESTAMPTZ '2026-11-18 10:00:00+00',1,0,'COMPLETE',now());
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,
 advertised_direction,direction_evidence)
 VALUES ('message-1','123456',1000,4,'CREATED','GERMANY','Berlin, Germany');
""")
        linkedin = page.LINKEDIN_SQL.replace(":profile", "'alex-at'").replace(":limit", "20")
        linkedin = linkedin.replace(":offset", "0")
        observed = sql("SET ROLE job_agent_page_reader; " + linkedin + ";")
        self.assertEqual(1, len(observed))
        self.assertIn("Java Engineer", observed[0])
        self.assertIn("GERMANY", observed[0])
        self.assertIn("Berlin, Germany", observed[0])
        self.assertNotIn("123456", "".join(quality("alex-at")))  # Not a confirmed recommendation.
        sql("""
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES (1001,'linkedin:gmail','message-2:123456','linkedin','123456',
 'https://www.linkedin.com/jobs/view/123456/',TIMESTAMPTZ '2026-11-18 11:00:00+00',
 '{}','linkedin-alert-v1',
 'linkedin-normalization-v1',repeat('e',64),repeat('e',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (4,1001);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
 VALUES ('message-2',TIMESTAMPTZ '2026-11-18 11:00:00+00',1,0,'COMPLETE',now());
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,
 advertised_direction,direction_evidence)
 VALUES ('message-2','123456',1001,4,'UNCHANGED','REMOTE_EUROPE','Remote Europe');
""")
        latest = sql("SET ROLE job_agent_page_reader; " + linkedin + ";")
        self.assertEqual(1, len(latest))
        self.assertIn("Java Engineer", latest[0])
        self.assertIn("REMOTE_EUROPE", latest[0])
        sql("""
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES (1002,'linkedin:gmail','message-3:123456','linkedin','123456',
 'https://www.linkedin.com/jobs/view/123456/',TIMESTAMPTZ '2026-11-18 09:00:00+00',
 '{}','linkedin-alert-v1','linkedin-normalization-v1',repeat('d',64),repeat('d',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (4,1002);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
 VALUES ('message-3',TIMESTAMPTZ '2026-11-18 09:00:00+00',1,0,'COMPLETE',now());
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,
 advertised_direction,direction_evidence)
 VALUES ('message-3','123456',1002,4,'UNCHANGED','UNKNOWN',NULL);
""")
        out_of_order = sql("SET ROLE job_agent_page_reader; " + linkedin + ";")
        self.assertEqual(1, len(out_of_order))
        self.assertIn("REMOTE_EUROPE", out_of_order[0])
        self.assertIn("Remote Europe", out_of_order[0])
        sql("""
UPDATE gmail_alert_cards SET advertised_title='Backend Developer', advertised_employer='Synthetic employer',
 advertised_location='Belgium (Hybrid)', parsed_direction='UNKNOWN' WHERE message_id='message-2';
""")
        repaired = sql("SET ROLE job_agent_page_reader; " + linkedin + ";")
        self.assertEqual(1, len(repaired))
        for value in ("Backend Developer", "Synthetic employer", "Belgium (Hybrid)", "UNKNOWN"):
            self.assertIn(value, repaired[0])
        self.assertNotIn("REMOTE_EUROPE", repaired[0])
        sql("CREATE ROLE job_agent_feedback_writer LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION; "
                 "GRANT CONNECT ON DATABASE job_agent TO job_agent_feedback_writer; "
                 "GRANT USAGE ON SCHEMA public TO job_agent_feedback_writer;")
        for table, columns in feedback.WRITER_SELECT.items():
            if table == "vacancy_evaluation_inputs":
                continue  # Reproduce the existing production writer before its column-only upgrade.
            sql("SET ROLE job_agent_migrator; GRANT SELECT (" + ", ".join(columns) +
                     f") ON public.{table} TO job_agent_feedback_writer;")
        sql("SET ROLE job_agent_migrator; GRANT INSERT (" + ", ".join(feedback.WRITER_INSERT) +
                 ") ON public.review_feedback TO job_agent_feedback_writer; "
                 "GRANT USAGE ON SEQUENCE public.review_feedback_id_seq TO job_agent_feedback_writer;")
        sql("SET ROLE job_agent_migrator; " + feedback.REASON_FUNCTION_GRANT + ";")
        before_writer_upgrade = json.loads(sql(feedback.WRITER_STATE_SQL + ";")[0])
        feedback.validate_writer(before_writer_upgrade, complete=False)
        with self.assertRaisesRegex(RuntimeError, "SELECT grants"):
            feedback.validate_writer(before_writer_upgrade)
        sql("SET ROLE job_agent_migrator; " + feedback.FINGERPRINT_GRANT + ";")
        feedback.validate_writer(json.loads(sql(feedback.WRITER_STATE_SQL + ";")[0]))
        self.assertEqual(["t|t|t|t|f|f|f"], sql("SELECT " + ", ".join(
            f"has_column_privilege('job_agent_feedback_writer','public.vacancy_evaluation_inputs','{column}','SELECT')"
            for column in (*feedback.FINGERPRINT_COLUMNS, "original_url", "application_url", "refreshed_at")) + ";"))
        sql("SET ROLE job_agent_feedback_writer; SELECT vacancy_id, source_item_id, input_fingerprint, "
                 "expires_at FROM public.vacancy_evaluation_inputs WHERE false;")

        contexts = {}
        def submit(evaluation, vacancy, profile, decision, reason, request_id=None, version="v1"):
            identity = request_id or str(uuid.uuid4())
            if (evaluation, vacancy) not in contexts:
                actual_profile = sql(f"SELECT profile_id FROM vacancy_evaluations WHERE id={evaluation};")[0]
                context_query = page.review_context_sql(str(vacancy)).replace(":profile", "'"+actual_profile+"'")
                found = sql("SET ROLE job_agent_feedback_writer; SELECT context_hash,evaluation_id FROM ("+context_query+") ctx;")[0].split("|")
                contexts[(evaluation,vacancy)] = found[0] if found[1] == str(evaluation) else "0"*64
            statement = page.INSERT_FEEDBACK_SQL
            for name, value in {"request": f"'{identity}'", "profile": f"'{profile}'", "vacancy": str(vacancy),
                                "context_hash": "'"+contexts[(evaluation,vacancy)]+"'",
                                "decision": f"'{decision}'", "reason": "NULL" if reason is None else f"'{reason}'"}.items():
                statement = statement.replace(":" + name, value)
            sql("SET ROLE job_agent_feedback_writer; " + statement + ";")
            return identity

        request = submit(1, 1, "alex-de", "INTERESTED", None)
        submit(1, 1, "alex-de", "INTERESTED", None, request)
        self.assertEqual(["1"], sql("SELECT count(*) FROM review_feedback;"))
        submit(1, 1, "alex-at", "INTERESTED", None)  # Forged profile/evaluation combination.
        self.assertEqual(["1"], sql("SELECT count(*) FROM review_feedback;"))
        submit(1, 1, "alex-de", "NOT_INTERESTED", "TECH_STACK")
        submit(3, 2, "alex-at", "NEED_MORE_INFO", "SALARY_UNKNOWN")
        self.assertEqual(["3"], sql("SELECT count(*) FROM review_feedback;"))
        with self.assertRaisesRegex(AssertionError, "review_feedback_reason"):
            sql("SET ROLE job_agent_feedback_writer; INSERT INTO review_feedback "
                     "(request_id,vacancy_id,evaluation_id,profile_id,profile_version,"
                     "vacancy_revision,owner_decision,owner_reason) VALUES "
                     f"('{uuid.uuid4()}',1,1,'alex-de','v1',repeat('a',64),'INTERESTED','SALARY');")
        self.assertEqual(["3"], sql("SELECT count(*) FROM review_feedback;"))
        self.assertIn("NOT_INTERESTED", query("alex-de", 20, 0)[0])
        self.assertIn("NEED_MORE_INFO", query("alex-at", 20, 0)[0])
        self.assertEqual(["false", "false", "false"], sql("SELECT "
            "has_table_privilege('job_agent_page_reader','public.review_feedback','INSERT')::text, "
            "has_table_privilege('job_agent_feedback_writer','public.review_feedback','UPDATE')::text, "
            "has_column_privilege('job_agent_feedback_writer','public.source_items','raw_payload','SELECT')::text;"
            )[0].split("|"))
        diagnostic = sql("SET ROLE job_agent_page_reader; " +
                              page.YIELD_SQL.replace(":profile", "'alex-de'")
                              .replace(":limit", "20").replace(":offset", "0") + ";")
        self.assertEqual(1, len(diagnostic))
        self.assertTrue(all("greenhouse:demo" in row for row in diagnostic))
        sql("""
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash,first_seen_at)
 VALUES ('alex-de','v2',repeat('f',64),now() + interval '1 second');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url)
 VALUES (1,1,repeat('a',64),'alex-de','v2',repeat('f',64),'rules-v3','NEEDS_REVIEW',1,
 'PREFERRED','[]','["SALARY_UNKNOWN"]','[]','https://jobs.example.test/1');
UPDATE vacancy_evaluations SET country_eligibility = 'CONFIRMED'
 WHERE profile_id = 'alex-de' AND profile_version = 'v2';
""")
        updated = query("alex-de", 20, 0)
        self.assertEqual(1, len(updated))  # Do not mix v1 into a partially evaluated v2 shortlist.
        self.assertIn("v2", updated[0])
        self.assertIn("NOT_INTERESTED", updated[0])  # Latest owner judgment remains visible after reevaluation.
        versions = quality("alex-de")
        self.assertEqual("v1", versions[12])
        self.assertEqual(["2", "1", "2", "1"], versions[14:18])
        self.assertEqual("0", versions[18])  # Feedback was not recorded for both evaluation versions.
        submit(1, 1, "alex-de", "INTERESTED", None)  # Historical v1 is no longer the displayed evaluation.
        self.assertEqual(["3"], sql("SELECT count(*) FROM review_feedback;"))
        sql("""
INSERT INTO verified_source_registry(platform,region,source_id,employer_domain,employer_name,
 official_page_url,evidence_url,evidence_hash,verified_at,status,active)
 VALUES ('LEVER','global','demo','example.test','Synthetic Employer',
 'https://jobs.example.test','https://jobs.example.test',repeat('e',64),now(),'VERIFIED',true);
INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 VALUES ('lever:global:demo','s4','lever:global:demo','l4',
 'https://jobs.example.test/4',now(),'{}','lever-postings-v1','v1',repeat('d',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (1,4);
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url,country_eligibility)
 VALUES (1,4,repeat('d',64),'alex-de','v2',repeat('f',64),'rules-v3','SUITABLE',1,
 'PREFERRED','["PREFERRED_ROLE"]','["SALARY_UNKNOWN"]','[]','https://jobs.example.test/4',
 'CONFIRMED');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url)
 VALUES (1,4,repeat('d',64),'alex-at','v1',repeat('e',64),'rules-v3','EXCLUDED',9,
 'PREFERRED','["EXPLICIT_COUNTRY_EXCLUSION"]','["SALARY_UNKNOWN"]','[]',
 'https://jobs.example.test/4');
-- Simulate the Java-refreshed projection after this new linked evidence invalidates it.
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
VALUES (1,4,repeat('d',64),'https://jobs.example.test/4');
""")
        shared = sql("SET ROLE job_agent_page_reader; " +
                          page.YIELD_SQL.replace(":profile", "'alex-de'")
                          .replace(":limit", "20").replace(":offset", "0") + ";")
        self.assertEqual(2, len(shared))
        rows = {parts[0:2][0] + "|" + parts[0:2][1]: parts
                for parts in (row.split("|") for row in shared)}
        self.assertEqual(["2", "2", "0", "0"], rows["greenhouse:demo|alex-de"][3:7])
        self.assertEqual(["1", "1", "1", "0"], rows["lever:global:demo|alex-de"][3:7])
        self.assertEqual("1", rows["lever:global:demo|alex-de"][9])
        self.assertEqual("0", rows["greenhouse:demo|alex-de"][9])
        self.assertEqual("{}", rows["greenhouse:demo|alex-de"][11])
        self.assertEqual('{"SALARY_UNKNOWN": 1}', rows["lever:global:demo|alex-de"][11])
        austria = sql("SET ROLE job_agent_page_reader; " +
                           page.YIELD_SQL.replace(":profile", "'alex-at'")
                           .replace(":limit", "20").replace(":offset", "0") + ";")
        at_rows = {parts[0]: parts for parts in (row.split("|") for row in austria)}
        self.assertEqual(["1", "1"], at_rows["lever:global:demo"][5:7])
        self.assertEqual('{"EXPLICIT_COUNTRY_EXCLUSION": 1}', at_rows["lever:global:demo"][10])
        self.assertTrue(all(parts[-2] == "1" for parts in rows.values()))
        de_quality, at_quality = quality("alex-de"), quality("alex-at")
        self.assertEqual(["2", "0", "0"], de_quality[:3])
        self.assertEqual({"UNEVALUATED": 2}, json.loads(de_quality[3]))
        self.assertEqual("1", de_quality[6])  # Latest DE decision, not both historical rows.
        self.assertEqual([{"decision": "NOT_INTERESTED", "reason": "TECH_STACK", "count": 1}],
                         json.loads(de_quality[7]))
        self.assertEqual(["2", "1", "1"], at_quality[:3])
        self.assertEqual({"SHORTLISTED": 1, "UNEVALUATED": 1}, json.loads(at_quality[3]))
        self.assertEqual("1", at_quality[6])
        self.assertEqual("1", de_quality[9])  # One cross-source vacancy, not two stored vacancies.
        sql("""
INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 VALUES ('greenhouse:demo','s5','greenhouse:demo','l1',
 'https://jobs.example.test/1',now(),'{}','greenhouse-board-v1','v1',repeat('e',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES (1,5);
""")
        self.assertEqual([], query("alex-de", 20, 0))  # Older source snapshot is not current.
        overlap = sql("SET ROLE job_agent_page_reader; " +
                           page.YIELD_SQL.replace(":profile", "'alex-de'")
                           .replace(":limit", "20").replace(":offset", "0") + ";")
        self.assertEqual(2, len(overlap))
        self.assertTrue(all(row.split("|")[-2] == "1" for row in overlap))
        greenhouse = [row.split("|") for row in overlap if row.startswith("greenhouse:demo|")]
        self.assertTrue(all(row[3:5] == ["2", "2"] for row in greenhouse))
        self.assertEqual({"UNEVALUATED": 2}, json.loads(quality("alex-de")[3]))
        sql("UPDATE vacancy_evaluations SET decision = 'EXCLUDED', "
                 "role_classification = 'UNMATCHED', "
                 "reasons = '[\"EXPLICIT_TITLE_EXCLUSION\"]'::jsonb, "
                 "unknowns = '[\"SALARY_UNKNOWN\"]'::jsonb "
                 "WHERE vacancy_id = 2 AND profile_id = 'alex-at';")
        unmatched = quality("alex-at")
        self.assertEqual({"ROLE_UNMATCHED": 1, "UNEVALUATED": 1}, json.loads(unmatched[3]))
        self.assertEqual({"EXPLICIT_TITLE_EXCLUSION": 1}, json.loads(unmatched[4]))
        self.assertEqual({"SALARY_UNKNOWN": 1}, json.loads(unmatched[5]))
        sql("""
INSERT INTO vacancies(employer_id,source_namespace,listing_id,title,location,content_digest)
SELECT 1,'greenhouse:demo','cmp-' || n,'Synthetic Java ' || n,'Berlin',repeat('f',64)
FROM generate_series(1,10) n;
INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,
 original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
SELECT 'greenhouse:demo','cmp-' || n,'greenhouse:demo','cmp-' || n,
 'https://jobs.example.test/cmp/' || n,now(),'{}','greenhouse-board-v1','v1',
 repeat('f',64),repeat('f',64) FROM generate_series(1,10) n;
INSERT INTO vacancy_sources(vacancy_id,source_item_id)
SELECT v.id,si.id FROM vacancies v JOIN source_items si ON si.listing_id = v.listing_id
WHERE v.listing_id LIKE 'cmp-%';
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,
 profile_version,criteria_hash,policy_version,decision,preference_rank,role_classification,
 reasons,unknowns,evidence,original_url,country_eligibility)
SELECT v.id,si.id,repeat('f',64),'alex-de',version.profile_version,version.criteria_hash,
 'rules-v3',version.decision,1,'PREFERRED','[]','[]','[]',si.original_url,'CONFIRMED'
FROM vacancies v JOIN vacancy_sources vs ON vs.vacancy_id = v.id
JOIN source_items si ON si.id = vs.source_item_id
CROSS JOIN (VALUES ('v1',repeat('d',64),'EXCLUDED'),
                   ('v2',repeat('f',64),'SUITABLE'))
  version(profile_version,criteria_hash,decision)
WHERE v.listing_id LIKE 'cmp-%';
-- Both profile versions deliberately share the same current source and synthetic Java-output revision.
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
SELECT DISTINCT e.vacancy_id,e.source_item_id,e.vacancy_revision,e.original_url
FROM vacancy_evaluations e JOIN vacancies v ON v.id=e.vacancy_id
WHERE v.listing_id LIKE 'cmp-%';
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,
 vacancy_revision,owner_decision,owner_reason)
SELECT gen_random_uuid(),e.vacancy_id,e.id,'alex-de',e.profile_version,e.vacancy_revision,
 CASE WHEN e.profile_version = 'v2' THEN 'INTERESTED' ELSE 'NOT_INTERESTED' END,
 CASE WHEN e.profile_version = 'v2' THEN NULL ELSE 'ROLE_MISMATCH' END
FROM vacancy_evaluations e JOIN vacancies v ON v.id = e.vacancy_id
WHERE v.listing_id LIKE 'cmp-%';
""")
        comparable = quality("alex-de")
        self.assertEqual(["10", "10", "10"], comparable[17:20])
        self.assertEqual(["0", "10", "0"], comparable[20:23])
        comparison_sql = page.QUALITY_SQL.replace(":profile", "'alex-de'")
        invalidated = sql("BEGIN; UPDATE vacancy_evaluation_inputs SET input_fingerprint=repeat('a',64) "
            "WHERE vacancy_id=(SELECT id FROM vacancies WHERE listing_id='cmp-1'); "
            "SET LOCAL ROLE job_agent_page_reader; " + comparison_sql + "; RESET ROLE; "
            "DELETE FROM vacancy_evaluation_inputs WHERE vacancy_id="
            "(SELECT id FROM vacancies WHERE listing_id='cmp-2'); "
            "SET LOCAL ROLE job_agent_page_reader; " + comparison_sql + "; ROLLBACK;")
        mismatched, missing = (row.split("|") for row in invalidated)
        self.assertEqual(["9", "9", "9"], mismatched[17:20])
        self.assertEqual(["0", "9", "0"], mismatched[20:23])
        self.assertEqual(["8", "8", "8"], missing[17:20])
        self.assertEqual(["0", "8", "0"], missing[20:23])
        with self.assertRaises(AssertionError):
            sql("SET ROLE job_agent_page_reader; SELECT raw_payload FROM source_items;")
        with self.assertRaises(AssertionError):
            sql("SET ROLE job_agent_page_reader; DELETE FROM vacancies;")


    def test_owner_decisions_cover_all_assessment_states_and_exact_retries(self):
        fixture = """
DO $$ BEGIN
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN CREATE ROLE job_agent_page_reader LOGIN; END IF;
 IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN CREATE ROLE job_agent_feedback_writer LOGIN; END IF;
END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','decisions','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,1,namespace,id::text,'Java Engineer',repeat('a',64)
 FROM (VALUES(1101,'linkedin'),(1102,'linkedin'),(1103,'greenhouse:synthetic'),(1104,'himalayas'),(1105,'linkedin'),(1106,'linkedin')) v(id,namespace);
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,
 raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,source_namespace,id::text,source_namespace,id::text,'https://example.test/job/'||id,now(),'{}',
 CASE WHEN source_namespace='linkedin' THEN 'linkedin-alert-v1' WHEN source_namespace='himalayas' THEN 'himalayas-search-v1'
 ELSE 'greenhouse-board-v1' END,'v1',repeat('a',64),repeat('a',64) FROM vacancies;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT id,id FROM vacancies;
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash) VALUES('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT id,id,repeat('b',64),'https://example.test/job/'||id FROM vacancies WHERE id<>1106;
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_evidence_policy,country_eligibility)
 SELECT id,id,repeat(CASE WHEN id=1105 THEN 'a' ELSE 'b' END,64),'alex-de','v1',repeat('d',64),
 CASE WHEN source_namespace='linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END,
 CASE WHEN id=1103 THEN 'EXCLUDED' ELSE 'NEEDS_REVIEW' END,9,'PREFERRED','[]','["SALARY_UNKNOWN"]','[]','https://example.test/job',
 CASE WHEN source_namespace='linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END,
 CASE WHEN id=1102 THEN 'CONFIRMED' ELSE 'UNKNOWN' END FROM vacancies WHERE id NOT IN(1104,1106);
"""
        self.sql(fixture)
        self.sql("GRANT USAGE ON SCHEMA public TO job_agent_page_reader,job_agent_feedback_writer;" + ";".join(reader.GRANTS)
                 + ";GRANT SELECT ("+",".join(feedback.READ_COLUMNS)+") ON review_feedback TO job_agent_page_reader;")
        for table, columns in feedback.WRITER_SELECT.items():
            self.sql("GRANT SELECT ("+",".join(columns)+") ON "+table+" TO job_agent_feedback_writer;")
        self.sql("GRANT INSERT ("+",".join(feedback.WRITER_INSERT)+") ON review_feedback TO job_agent_feedback_writer;"
                 "GRANT USAGE ON SEQUENCE review_feedback_id_seq TO job_agent_feedback_writer;")
        self.sql(feedback.REASON_FUNCTION_GRANT + ';')

        def bind(statement, **values):
            for key, value in values.items():
                statement = statement.replace(":"+key, "NULL" if value is None else str(value) if type(value) is int else "'"+value+"'")
            return statement
        def context(vacancy, profile="alex-de", owner="synthetic-owner"):
            query = bind(page.review_context_sql(":vacancy"),vacancy=vacancy,profile=profile,owner=owner)
            row = self.sql("SET ROLE job_agent_feedback_writer; SELECT context_hash,review_context::text FROM ("+query+") c;")[0]
            token, snapshot = row.split("|",1)
            return token,json.loads(snapshot)
        def submit(vacancy, token, decision="INTERESTED", reason=None, profile="alex-de", owner="synthetic-owner", request=None):
            request = request or str(uuid.uuid4())
            statement = bind(page.INSERT_FEEDBACK_SQL,request=request,vacancy=vacancy,context_hash=token,
                             decision=decision,reason=reason,profile=profile,owner=owner)
            self.sql("SET ROLE job_agent_feedback_writer;"+statement+";")
            return request
        def cards(profile="alex-de", owner="synthetic-owner", legacy=""):
            query = bind(page.SQL,profile=profile,owner=owner,legacy_owner=legacy,source="ALL",status="ALL",limit=20,offset=0)
            rows = self.sql("SET ROLE job_agent_page_reader;"+query+";")
            return {r[1]: r for r in (row.split("|") for row in rows)}
        original_country = self.sql("SELECT id,country_eligibility,decision FROM vacancy_evaluations ORDER BY id;")
        for vacancy,state in ((1101,"CURRENT"),(1102,"CURRENT"),(1103,"CURRENT"),(1104,"NOT_EVALUATED"),
                              (1105,"STALE"),(1106,"INPUT_REFRESH_REQUIRED")):
            token,snapshot = context(vacancy)
            self.assertEqual(state,snapshot["evaluationState"])
            self.assertEqual(state=="CURRENT",snapshot["evaluation"] is not None)
            submit(vacancy,token)
        self.assertEqual(["6"],self.sql("SELECT count(*) FROM review_feedback;"))
        self.assertEqual(original_country,self.sql("SELECT id,country_eligibility,decision FROM vacancy_evaluations ORDER BY id;"))
        self.assertTrue(all(row[11] for row in cards().values()))
        self.assertTrue(all(not row[11] for row in cards(owner="other-owner").values()))
        self.assertTrue(all(not row[11] for row in cards(profile="alex-at").values()))
        token,_ = context(1101)
        submit(1101,token,"NOT_INTERESTED","ROLE_MISMATCH")
        submit(1101,token,"NEED_MORE_INFO","SALARY_UNKNOWN")
        self.assertEqual("NEED_MORE_INFO",cards()["1101"][12])
        request=submit(1101,token)
        # Exact concurrent duplicate requests append exactly one history row.
        concurrent_id=str(uuid.uuid4())
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures=[pool.submit(submit,1101,token,request=concurrent_id) for _ in range(2)]
            for future in futures: future.result()
        self.assertEqual(["1"],self.sql(f"SELECT count(*) FROM review_feedback WHERE request_id='{concurrent_id}';"))
        before=self.sql("SELECT count(*) FROM review_feedback;")
        submit(1101,token,request=request)
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        # Stale context is rejected, while an exact retry still finds the committed original result.
        self.sql("UPDATE vacancies SET title='Updated Java Engineer' WHERE id=1101;")
        submit(1101,token)
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        lookup=bind(page.READ_FEEDBACK_SQL,request=request,owner="synthetic-owner")
        self.assertEqual(token,self.sql("SET ROLE job_agent_feedback_writer;"+lookup+";")[0].split("|")[3])
        self.assertEqual([],self.sql("SET ROLE job_agent_feedback_writer;"+bind(page.READ_FEEDBACK_SQL,request=request,owner="other-owner")+";"))
        self.assertEqual("INTERESTED",cards()["1101"][12]) # Reevaluation/source edits never erase owner judgment.
        token_other,_=context(1101,owner="other-owner")
        submit(1101,token_other,owner="other-owner",request=request)
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        submit(1102,context(1102)[0],profile="alex-at") # Token forged across profiles.
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        submit(1103,context(1102)[0]) # Token forged across vacancy/source identities.
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        old_profile_token=context(1102)[0]
        self.sql("INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash,first_seen_at) "
                 "VALUES('alex-de','v2',repeat('f',64),now()+interval '1 second');")
        submit(1102,old_profile_token)
        self.assertEqual(before,self.sql("SELECT count(*) FROM review_feedback;"))
        # A private profile not yet registered does not block a stored-card decision.
        self.sql("DELETE FROM evaluation_profiles WHERE profile_id='alex-at';")
        token_at,snapshot=context(1104,profile="alex-at")
        self.assertIsNone(snapshot["profileVersion"])
        submit(1104,token_at,profile="alex-at")
        self.assertTrue(cards(profile="alex-at")["1104"][11])
        # Explicit legacy visibility never assigns a new subject to existing history.
        self.sql("INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision) "
                 f"VALUES('{uuid.uuid4()}',1102,2,'alex-de','v1',repeat('b',64),'INTERESTED');")
        self.assertEqual("",cards(owner="legacy-owner")["1102"][11])
        self.assertTrue(cards(owner="legacy-owner",legacy="legacy-owner")["1102"][11])
        self.assertEqual(["1"],self.sql("SELECT count(*) FROM review_feedback WHERE context_version IS NULL AND owner_subject IS NULL;"))
        with self.assertRaisesRegex(AssertionError,"review_feedback_context"):
            self.sql("INSERT INTO review_feedback(request_id,vacancy_id,profile_id,owner_decision,context_version) "
                     f"VALUES('{uuid.uuid4()}',1104,'alex-de','INTERESTED','review-v1');")
        self.assertEqual(["f|f|f|f"],self.sql("SELECT has_table_privilege('job_agent_page_reader','review_feedback','INSERT'),"
            "has_table_privilege('job_agent_feedback_writer','review_feedback','UPDATE,DELETE'),"
            "has_column_privilege('job_agent_feedback_writer','source_items','raw_payload','SELECT'),"
            "has_column_privilege('job_agent_page_reader','review_feedback','review_context','SELECT');"))

    def test_linkedin_acquired_geography_matches_display_and_source_report_filters(self):
        fixture = """
BEGIN;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
 CREATE ROLE job_agent_page_reader; END IF; END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','geography','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,1,'linkedin',id::text,'Java Backend Engineer',location,repeat('a',64)
 FROM (VALUES (9701,'Munich, Germany'),(9702,'Graz, Austria'),(9703,NULL),
              (9704,'Remote Europe'),(9705,'Worldwide'),(9706,'Germany / Austria')) fixture(id,location);
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id+10000,'linkedin:brightdata','synthetic-'||id,'linkedin',id::text,
 'https://www.linkedin.com/jobs/view/'||id||'/',now()-interval '1 day',now()-interval '1 day','{}',
 'linkedin-posting-content-v1','v1',repeat('a',64),repeat('a',64) FROM vacancies;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT id,id+10000 FROM vacancies;
INSERT INTO linkedin_enrichment_batches(id,status,snapshot_id,started_at,next_read_at)
 VALUES('00000000-0000-0000-0000-000000009700','APPLIED','sd_synthetic_geography',now(),now());
INSERT INTO linkedin_enrichment_work(vacancy_id,job_id,canonical_url,status)
 SELECT id,id::text,'https://www.linkedin.com/jobs/view/'||id||'/','ACQUIRED' FROM vacancies;
INSERT INTO linkedin_enrichment_evidence(vacancy_id,source_item_id,batch_id,acquired_at,
 description_excerpt,description_truncated,date_precision,working_arrangement,application_availability)
 SELECT id,id+10000,'00000000-0000-0000-0000-000000009700',now()-interval '1 day',
 'Java backend services',false,'UNKNOWN','UNKNOWN',false FROM vacancies;
-- The posting omits location; its earlier same-job card supplies the displayed location.
-- Deliberately unknown cached direction proves the acquired projection parses that field.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(9703,'linkedin:gmail','synthetic-card','linkedin','9703',
 'https://www.linkedin.com/jobs/view/9703/',now()-interval '2 days',now()-interval '2 days','{}',
 'linkedin-alert-v1','v1',repeat('b',64),repeat('b',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(9703,9703);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
 VALUES('synthetic-card',now()-interval '2 days',1,0,'COMPLETE',now());
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,
 advertised_direction,parsed_direction,advertised_location)
 VALUES('synthetic-card','9703',9703,9703,'UNCHANGED','UNKNOWN','UNKNOWN','Germany (Remote)');
"""
        def page_query(profile):
            query = page.SQL
            for name, value in {"profile": profile, "source": "LINKEDIN", "status": "ALL", "limit": 20, "offset": 0}.items():
                query = query.replace(":"+name, str(value) if isinstance(value, int) else "'"+value+"'")
            return query + ";"
        def report(geography):
            return (page.SOURCE_REPORT_SQL.replace(":days", "30").replace(":geography", "'"+geography+"'")
                    .replace(":cohort_limit", "5000").replace(":employer_limit", "50")) + ";"
        grants = ";".join(reader.GRANTS) + ";GRANT SELECT (" + ",".join(feedback.READ_COLUMNS) + ") ON review_feedback TO job_agent_page_reader;"
        geographies = ("ALL", "GERMANY", "AUSTRIA", "REMOTE_EUROPE", "REMOTE_WORLDWIDE", "UNKNOWN")
        mappings = page.advertised_location_sql("location")
        mapping_query = "SELECT location, " + mappings + " FROM (VALUES " + ",".join(
            "('"+location+"')" for location in ("Munich", "München, Germany", "Hamburg", "Graz", "Wien",
            "Germany and Austria", "Berlin, France", "Headquarters: Germany", "Mu\u0308nchen, Germany",
            "Österreich (Hybrid)", "O\u0308sterreich (Hybrid)")) + ") inputs(location);"
        result = self.sql(fixture + grants + "SET LOCAL ROLE job_agent_page_reader;"
                          + page_query("alex-de") + page_query("alex-at")
                          + "".join(report(geography) for geography in geographies) + mapping_query + "ROLLBACK;")
        expected = {"9701": "GERMANY", "9702": "AUSTRIA", "9703": "GERMANY",
                    "9704": "REMOTE_EUROPE", "9705": "REMOTE_WORLDWIDE", "9706": "UNKNOWN"}
        for offset in (0, 6):
            rows = {row.split("|")[1]: row.split("|") for row in result[offset:offset+6]}
            self.assertEqual(expected, {key: row[22] for key, row in rows.items()})
            self.assertEqual("Germany (Remote)", rows["9703"][23])
            self.assertEqual("Munich, Germany", rows["9701"][23])
            self.assertEqual("Graz, Austria", rows["9702"][23])
            self.assertTrue(all(row[17] == "" for row in rows.values())) # No eligibility used to infer geography.
        for raw, expected_count in zip(result[12:18], (6, 2, 1, 1, 1, 1)):
            report_result = json.loads(raw)
            self.assertEqual(expected_count, report_result["total"])
            self.assertEqual(expected_count, report_result["channels"][0]["vacancies"])
        self.assertEqual(["GERMANY", "GERMANY", "GERMANY", "AUSTRIA", "AUSTRIA", "UNKNOWN", "UNKNOWN", "UNKNOWN",
                          "GERMANY", "AUSTRIA", "AUSTRIA"],
                         [row.split("|")[1] for row in result[18:]])

    def test_source_scoped_country_policy_is_current_across_page_report_and_feedback_boundary(self):
        fixture = """
BEGIN;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
 CREATE ROLE job_agent_page_reader; END IF; END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name) VALUES('synthetic','one','Synthetic employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,content_digest)
 OVERRIDING SYSTEM VALUE VALUES (910,1,'linkedin','9101','Java Backend Engineer',repeat('a',64)),
 (911,1,'greenhouse:synthetic','9111','Java Backend Engineer',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES
 (910,'linkedin:gmail','synthetic','linkedin','9101','https://www.linkedin.com/jobs/view/9101/',now(),'{}','linkedin-alert-v1','v1',repeat('a',64),repeat('a',64)),
 (911,'greenhouse:synthetic','synthetic','greenhouse:synthetic','9111','https://example.test/9111',now(),'{}','greenhouse-board-v1','v1',repeat('a',64),repeat('a',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(910,910),(911,911);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
 VALUES('synthetic',now(),1,0,'COMPLETE',now());
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,advertised_direction,advertised_location)
 VALUES('synthetic','9101',910,910,'CREATED','GERMANY','Germany (Remote)');
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash) VALUES('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT vs.vacancy_id,si.id,repeat('b',64),si.original_url FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id;
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_evidence_policy,country_eligibility,country_evidence)
 SELECT vacancy, vacancy, repeat('b',64), profile,'v1',repeat(hash,64),policy,'NEEDS_REVIEW',9,'PREFERRED','[]','[]','[]',
 'https://example.test/post',country_policy,eligibility,'source role location: Germany (Remote)' FROM (VALUES
 (910,'alex-de','d','rules-v3','country-v1','CONFIRMED'),
 (910,'alex-de','d','rules-linkedin-location-v1','country-linkedin-v1','CONFIRMED'),
 (910,'alex-at','e','rules-linkedin-location-v1','country-linkedin-v1','UNKNOWN'),
 (911,'alex-de','d','rules-v3','country-v1','CONFIRMED'),
 (911,'alex-de','d','rules-linkedin-location-v1','country-linkedin-v1','CONFIRMED'))
 fixture(vacancy,profile,hash,policy,country_policy,eligibility);
"""
        def page_query(profile):
            query = page.SQL
            for name, value in {"profile": profile, "source": "ALL", "status": "SHORTLIST", "limit": 20, "offset": 0}.items():
                query = query.replace(":"+name, str(value) if isinstance(value, int) else "'"+value+"'")
            return query + ";"
        report = (page.SOURCE_REPORT_SQL.replace(":days", "30").replace(":geography", "'ALL'")
                  .replace(":cohort_limit", "5000").replace(":employer_limit", "50"))
        grants = ";".join(reader.GRANTS) + ";GRANT SELECT (" + ",".join(feedback.READ_COLUMNS) + ") ON review_feedback TO job_agent_page_reader;"
        result = self.sql(fixture + grants + "SET LOCAL ROLE job_agent_page_reader;" + page_query("alex-de")
                          + page_query("alex-at") + report + ";ROLLBACK;")
        rows = [row.split("|") for row in result[:3]]
        self.assertEqual(["911", "910"], [row[1] for row in rows[:2]])
        self.assertEqual("source role location: Germany (Remote)", rows[1][37])
        self.assertEqual("0", rows[2][24])
        channels = {row["channel"]: row for row in json.loads(result[3])["channels"]}
        self.assertEqual(1, channels["LINKEDIN"]["shortlistDe"])
        self.assertEqual(0, channels["LINKEDIN"]["shortlistAt"])
        # The current LinkedIn context can now carry an independent owner decision.
        context_query = page.review_context_sql("910").replace(":profile", "'alex-de'")
        validation = page.INSERT_FEEDBACK_SQL
        params = {"profile": "'alex-de'", "request": "'00000000-0000-0000-0000-000000000910'",
                  "decision": "'INTERESTED'", "reason": "NULL", "vacancy": "910",
                  "context_hash": "(SELECT context_hash FROM ("+context_query+") ctx)"}
        for name, value in params.items(): validation = validation.replace(":"+name,value)
        self.assertEqual(["1"], self.sql(fixture + validation + ";SELECT count(*) FROM review_feedback;ROLLBACK;"))

    def test_enriched_linkedin_evidence_is_current_plain_projection_under_reader(self):
        fixture = """
BEGIN;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
 CREATE ROLE job_agent_page_reader; END IF; END $$;
TRUNCATE vacancies,source_items,employers,evaluation_profiles RESTART IDENTITY CASCADE;
INSERT INTO employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE
 VALUES(801,'linkedin-unverified-job','80001','Employer unknown');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,description,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(801,801,'linkedin','80001','Software Engineer','Berlin (Hybrid)','Java backend APIs',repeat('b',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(801,'linkedin:brightdata','sd_fixture:80001','linkedin','80001',
 'https://www.linkedin.com/jobs/view/80001/',now(),'{}','linkedin-posting-content-v1','v1',repeat('b',64),repeat('b',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(801,801);
INSERT INTO linkedin_enrichment_batches(id,status,snapshot_id,started_at,next_read_at)
 VALUES('00000000-0000-0000-0000-000000000801','APPLIED','sd_fixture',now(),now());
INSERT INTO linkedin_enrichment_work(vacancy_id,job_id,canonical_url,status)
 VALUES(801,'80001','https://www.linkedin.com/jobs/view/80001/','ACQUIRED');
INSERT INTO linkedin_enrichment_evidence(vacancy_id,source_item_id,batch_id,acquired_at,company_name,
 description_excerpt,description_truncated,posted_relative,date_precision,working_arrangement,application_availability)
 VALUES(801,801,'00000000-0000-0000-0000-000000000801',now(),'Advertised Synthetic Employer',
 'Java backend APIs',false,'2 days ago','RELATIVE_DERIVED','HYBRID',false);
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash) VALUES('alex-de','v1',repeat('c',64));
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(801,801,repeat('d',64),'https://www.linkedin.com/jobs/view/80001/');
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,country_eligibility)
 VALUES(801,801,repeat('d',64),'alex-de','v1',repeat('c',64),'rules-linkedin-location-v1','NEEDS_REVIEW',1,'PREFERRED',
 '[]','["WORK_ELIGIBILITY_UNCONFIRMED"]','[]','https://www.linkedin.com/jobs/view/80001/','UNKNOWN');
"""
        fixture += "UPDATE vacancy_evaluations SET country_evidence_policy='country-linkedin-v1' WHERE policy_version='rules-linkedin-location-v1';"
        query = page.SQL
        for name, value in {"profile": "alex-de", "source": "LINKEDIN", "status": "ALL", "limit": 1, "offset": 0}.items():
            query = query.replace(":" + name, str(value) if isinstance(value, int) else "'" + value + "'")
        grants = ";".join(reader.GRANTS) + ";GRANT SELECT (" + ",".join(feedback.READ_COLUMNS) + ") ON review_feedback TO job_agent_page_reader;"
        result = self.sql(fixture + grants + "SET LOCAL ROLE job_agent_page_reader;" + query + ";"
            "SELECT has_column_privilege(current_user,'source_items','raw_payload','SELECT'),"
            "has_table_privilege(current_user,'linkedin_enrichment_evidence','UPDATE');ROLLBACK;")
        row = result[0].split("|")
        self.assertEqual("Software Engineer", row[2])
        self.assertEqual("Advertised Synthetic Employer", row[3])
        self.assertEqual("CURRENT", row[16])
        self.assertEqual("UNKNOWN", row[17])
        self.assertEqual("ACQUIRED", row[25])
        self.assertEqual("Java backend APIs", row[27])
        self.assertEqual("RELATIVE_DERIVED", row[31])
        self.assertEqual("UNVERIFIED", row[33])
        self.assertEqual("f|f", result[1])

    def test_source_report_period_replay_overlap_geography_and_current_shortlist(self):
        fixture = """
BEGIN;
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'job_agent_page_reader') THEN
    CREATE ROLE job_agent_page_reader LOGIN;
  END IF;
END $$;
TRUNCATE vacancies, source_items, employers, evaluation_profiles, verified_source_registry,
         gmail_alert_messages RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name)
VALUES ('greenhouse:report','report','Synthetic employer');
INSERT INTO verified_source_registry(platform,region,source_id,employer_domain,employer_name,
 official_page_url,evidence_url,evidence_hash,verified_at,status,active)
VALUES ('GREENHOUSE','global','report','example.test','Synthetic Board',
        'https://example.test/careers','https://example.test/careers',repeat('b',64),now(),'VERIFIED',true);

INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
OVERRIDING SYSTEM VALUE VALUES
 (10,1,'greenhouse:report','10','Identical title','Berlin',repeat('a',64)),
 (20,1,'himalayas','20','Identical title','Remote Europe',repeat('a',64)),
 (30,1,'linkedin','30','Identical title',NULL,repeat('a',64)),
 (40,1,'greenhouse:report','40','Identical title','Worldwide',repeat('a',64)),
 (50,1,'himalayas','50','Identical title','Austria',repeat('a',64)),
 (60,1,'greenhouse:report','60','Identical title','Vienna',repeat('a',64));

INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE
SELECT id, ns, 'report-' || id, ns, vacancy::text, 'https://example.test/post',
       now()-fetched::interval, now()-stored::interval, '{}', version, 'v1',
       repeat('a',64), repeat(digest,64)
FROM (VALUES
 (1,10,'linkedin:gmail','linkedin-alert-v1','20 days','6 days','b'),
 (2,10,'greenhouse:report','greenhouse-board-v1','6 days','6 days','a'),
 (3,20,'himalayas','himalayas-search-v1','8 days','8 days','a'),
 (4,20,'himalayas','himalayas-search-v1','3 days','3 days','a'),
 (5,30,'linkedin:gmail','linkedin-alert-v1','20 days','6 days 23 hours 59 minutes 50 seconds','a'),
 (6,40,'greenhouse:report','greenhouse-board-v1','8 days','7 days 10 seconds','a'),
 (7,50,'himalayas','himalayas-search-v1','1 day','1 day','a'),
 (8,60,'greenhouse:report','greenhouse-board-v1','4 days','4 days','a'),
 (9,30,'linkedin:gmail','linkedin-alert-v1','19 days','2 days','a')
) fixture(id,vacancy,ns,version,fetched,stored,digest);
INSERT INTO vacancy_sources(vacancy_id,source_item_id)
VALUES (10,1),(10,2),(20,3),(20,4),(30,5),(40,6),(50,7),(60,8),(30,9);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
SELECT 'report-' || id,fetched_at,1,0,'COMPLETE',created_at FROM source_items WHERE id IN (1,5,9);
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,advertised_direction)
VALUES ('report-1','1000',1,10,'CREATED','AUSTRIA'),('report-5','3000',5,30,'CREATED','UNKNOWN'),
       ('report-9','3000',9,30,'UNCHANGED','UNKNOWN');
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason)
VALUES (10,1,'java-backend-candidate-v3','REVIEW','TEST'),
       (10,2,'java-backend-candidate-v3','CANDIDATE','TEST'),
       (60,8,'candidate-v1','CANDIDATE','TEST');
INSERT INTO evaluation_profiles(profile_id,profile_version,criteria_hash)
VALUES ('alex-de','v1',repeat('d',64)),('alex-at','v1',repeat('e',64));
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,
 criteria_hash,policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,
 country_eligibility)
VALUES (10,2,repeat('a',64),'alex-de','v1',repeat('d',64),'rules-v3','SUITABLE',1,'PREFERRED',
        '[]','[]','[]','https://example.test/post','CONFIRMED'),
       (60,8,repeat('a',64),'alex-at','v1',repeat('e',64),'rules-v3','NEEDS_REVIEW',1,'RESERVE',
        '[]','[]','[]','https://example.test/post','CONFIRMED'),
       (10,2,repeat('a',64),'alex-at','v1',repeat('e',64),'rules-v3','NEEDS_REVIEW',1,'RESERVE',
        '[]','[]','[]','https://example.test/post','UNKNOWN');
"""
        def query(days, geography, limit=5000):
            sql = (page.SOURCE_REPORT_SQL.replace(":days", str(days)).replace(":geography", f"'{geography}'")
                   .replace(":cohort_limit", str(limit)).replace(":employer_limit", "50"))
            return sql + ";"

        statements = [query(7, "ALL"), query(30, "ALL"), query(7, "UNKNOWN"),
                      query(7, "AUSTRIA"), query(7, "ALL", 1)]
        grants = ";\n".join(reader.GRANTS)
        results = self.sql(fixture + FIXTURE_INPUTS + grants + "; SET LOCAL ROLE job_agent_page_reader;\n"
                           + "\n".join(statements) + "ROLLBACK;")
        seven, thirty, unknown, austria, too_large = map(json.loads, results)
        self.assertEqual((4, 1), (seven["total"], seven["overlap"]))
        self.assertEqual((6, 1), (thirty["total"], thirty["overlap"]))
        channels = {row["channel"]: row for row in seven["channels"]}
        self.assertEqual((2, 1, 0, 1), tuple(channels["LINKEDIN"][k] for k in
                         ("vacancies", "channelOnly", "candidates", "shortlistDe")))
        self.assertEqual((2, 1, 1, 1, 1), tuple(channels["CAREER_BOARDS"][k] for k in
                         ("vacancies", "channelOnly", "candidates", "shortlistDe", "shortlistAt")))
        self.assertEqual("Synthetic Board", seven["employers"][0]["employer_name"])
        self.assertEqual(2, unknown["total"])
        self.assertEqual(1, unknown["overlap"])
        self.assertEqual(2, austria["total"])
        self.assertEqual(0, austria["overlap"])
        self.assertTrue(too_large["cohortExceeded"])


    def test_source_report_preserves_mixed_versions_and_historical_noncurrent_evidence(self):
        fixture = """
BEGIN;
TRUNCATE vacancies,source_items,employers,evaluation_profiles,verified_source_registry RESTART IDENTITY CASCADE;
DO $$ BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
 CREATE ROLE job_agent_page_reader; END IF; END $$;
INSERT INTO employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE VALUES(1,'synthetic','mixed','Synthetic Employer');
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,content_digest)
 OVERRIDING SYSTEM VALUE SELECT n,1,'linkedin',(10000+n)::text,
 CASE WHEN n=2 THEN 'LinkedIn job 10002' ELSE 'Software Engineer' END,repeat('c',64) FROM generate_series(1,7)n;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT n,'linkedin:gmail','mixed-'||n,'linkedin',(10000+n)::text,
 'https://www.linkedin.com/jobs/view/'||(10000+n)||'/',now()-interval '2 days',now()-interval '2 days',
 '{}','linkedin-alert-v1','v1',repeat('b',64),repeat('b',64) FROM generate_series(1,7)n;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT n,n FROM generate_series(1,7)n;
-- A newer assessment input does not erase the old observation's v2 evidence.
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE VALUES(101,'linkedin:brightdata','sd_mixed:10001','linkedin','10001',
 'https://www.linkedin.com/jobs/view/10001/',now(),now(),'{}','linkedin-posting-content-v1','v1',repeat('c',64),repeat('c',64));
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(1,101);
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(1,101,repeat('d',64),'https://www.linkedin.com/jobs/view/10001/');
INSERT INTO vacancy_candidate_assessments(vacancy_id,source_item_id,policy_version,decision,reason) VALUES
 (1,1,'java-backend-candidate-v2','CANDIDATE','GENERIC_TITLE_WITH_JAVA_BACKEND_EVIDENCE'),
 (1,101,'java-backend-candidate-v3','REVIEW','GENERIC_TITLE_WITHOUT_CLEAR_STACK_EVIDENCE'),
 (2,2,'java-backend-candidate-v2','NOT_CANDIDATE','OTHER_ROLE_TITLE'),
 (3,3,'java-backend-candidate-v3','CANDIDATE','JAVA_BACKEND_TITLE'),
 (4,4,'java-backend-candidate-v3','NOT_CANDIDATE','OTHER_ROLE_TITLE'),
 (5,5,'java-backend-candidate-v2','REVIEW','GENERIC_TITLE_WITHOUT_CLEAR_STACK_EVIDENCE'),
 (6,6,'java-backend-candidate-v2','CANDIDATE','JAVA_BACKEND_TITLE'),
 (6,6,'java-backend-candidate-v3','NOT_CANDIDATE','OTHER_ROLE_TITLE');
"""
        query=(page.SOURCE_REPORT_SQL.replace(":days","30").replace(":geography","'ALL'")
               .replace(":cohort_limit","5000").replace(":employer_limit","50"))
        result=self.sql(fixture+";".join(reader.GRANTS)+";SET LOCAL ROLE job_agent_page_reader;"+query+";ROLLBACK;")
        report=json.loads(result[0])
        entry=next(row for row in report["channels"] if row["channel"]=="LINKEDIN")
        self.assertEqual(7,entry["vacancies"])
        self.assertEqual(2,entry["candidates"])
        self.assertEqual(1,entry["candidateLegacyV2"])
        self.assertEqual(1,entry["candidateV3"])
        self.assertEqual(1,entry["candidateReview"])
        self.assertEqual(2,entry["notCandidate"])
        self.assertEqual(2,entry["candidateUnknown"]) # Legacy placeholder rejection is not a current rejection.
        self.assertEqual(0,entry["shortlistDe"])
        self.assertTrue(any(v["version"]=="java-backend-candidate-v2" and v["decision"]=="NOT_CANDIDATE"
                            for v in report["assessmentVersions"]))

    def test_market_analysis_berlin_boundaries_replay_overlap_and_source_mix(self):
        fixture = """
BEGIN;
DO $$ BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'job_agent_page_reader') THEN
    CREATE ROLE job_agent_page_reader LOGIN;
  END IF;
END $$;
TRUNCATE vacancies, source_items, employers, verified_source_registry, gmail_alert_messages
  RESTART IDENTITY CASCADE;
INSERT INTO employers(source_namespace,external_id,name)
VALUES ('greenhouse:market','market','Synthetic employer');
INSERT INTO verified_source_registry(platform,region,source_id,employer_domain,employer_name,
 official_page_url,evidence_url,evidence_hash,verified_at,status,active)
VALUES ('GREENHOUSE','global','market','example.test','Synthetic Board',
        'https://example.test/careers','https://example.test/careers',repeat('b',64),now(),'VERIFIED',true);
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
OVERRIDING SYSTEM VALUE VALUES
 (10,1,'greenhouse:market','10','Identical title','Berlin',repeat('a',64)),
 (20,1,'himalayas','20','Identical title','Remote Europe',repeat('a',64)),
 (30,1,'linkedin','30','Identical title',NULL,repeat('a',64)),
 (40,1,'linkedin','40','Identical title',NULL,repeat('a',64)),
 (50,1,'himalayas','50','Identical title','Germany',repeat('a',64)),
 (60,1,'greenhouse:market','60','Identical title','Vienna',repeat('a',64)),
 (70,1,'greenhouse:market','70','Identical title','Vienna',repeat('a',64)),
 (80,1,'himalayas','80','Identical title','Germany',repeat('a',64));
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
OVERRIDING SYSTEM VALUE
SELECT id, ns, 'market-' || id, ns, vacancy::text, 'https://example.test/post',
       stored::timestamptz - interval '35 days', stored::timestamptz, '{}',
       CASE ns WHEN 'linkedin:gmail' THEN 'linkedin-alert-v1'
               WHEN 'himalayas' THEN 'himalayas-search-v1' ELSE 'greenhouse-board-v1' END,
       'v1', repeat('a',64), repeat(digest,64)
FROM (VALUES
 (1,10,'linkedin:gmail','2026-08-31T22:00:00Z','b'),
 (2,10,'greenhouse:market','2026-09-15T12:00:00Z','a'),
 (3,20,'himalayas','2026-09-30T22:00:00Z','a'),
 (4,10,'linkedin:gmail','2026-10-05T12:00:00Z','b'),
 (5,30,'linkedin:gmail','2026-08-31T21:59:59Z','a'),
 (6,30,'linkedin:gmail','2026-10-10T12:00:00Z','a'),
 (7,40,'linkedin:gmail','2026-10-31T22:59:59Z','a'),
 (8,50,'himalayas','2026-10-31T23:00:00Z','a'),
 (9,60,'greenhouse:market','2026-10-15T12:00:00Z','b'),
 (10,70,'greenhouse:market','2026-10-15T12:00:00Z','a'),
 (11,80,'himalayas','2026-10-15T12:00:00Z','a'),
 (12,80,'himalayas','2026-10-16T12:00:00Z','a')
) fixture(id,vacancy,ns,stored,digest);
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES
 (10,1),(10,2),(20,3),(10,4),(30,5),(30,6),(40,7),(50,8),(60,9),(70,10),(80,11),(80,12);
INSERT INTO gmail_alert_messages(message_id,observed_at,recognized_cards,unsupported_links,status,completed_at)
SELECT 'market-' || id,fetched_at,1,0,'COMPLETE',created_at FROM source_items WHERE id IN (1,7);
INSERT INTO gmail_alert_cards(message_id,linkedin_job_id,source_item_id,vacancy_id,outcome,advertised_direction)
VALUES ('market-1','1000',1,10,'CREATED','AUSTRIA'),('market-7','4000',7,40,'CREATED','REMOTE_WORLDWIDE');
"""

        def query(as_of, limit=5000):
            return (page.MARKET_ANALYSIS_SQL.replace("statement_timestamp()", f"'{as_of}'::timestamptz")
                    .replace(":observation_limit", str(limit)).replace(":board_limit", "50") + ";")

        grants = ";\n".join(reader.GRANTS)
        results = self.sql(fixture + FIXTURE_INPUTS + grants + "; SET LOCAL ROLE job_agent_page_reader;\n"
                           + query("2026-10-31T23:00:00Z")
                           + query("2026-10-31T23:00:00Z", 1)
                           + query("2026-08-01T00:00:00Z") + "ROLLBACK;")
        report, oversized, empty = map(json.loads, results)
        old, new = report["months"]
        self.assertEqual(("2026-09", 1, 1), (old["month"], old["total"], old["overlap"]))
        self.assertEqual(("2026-10", 5, 0), (new["month"], new["total"], new["overlap"]))
        self.assertEqual({"LINKEDIN": 1, "CAREER_BOARDS": 1}, old["sources"])
        self.assertEqual({"LINKEDIN": 1, "CAREER_BOARDS": 2, "HIMALAYAS": 2}, new["sources"])
        self.assertEqual({"UNKNOWN": 1}, old["geographies"])
        self.assertEqual({
            "GERMANY": 1, "AUSTRIA": 1, "REMOTE_EUROPE": 1, "REMOTE_WORLDWIDE": 1, "UNKNOWN": 1,
        }, new["geographies"])
        self.assertEqual([{"board": "greenhouse:market", "employer": "Synthetic Board", "vacancies": 2}],
                         new["boards"])
        self.assertTrue(oversized["observationLimitExceeded"])
        self.assertEqual([0, 0], [month["total"] for month in empty["months"]])


if __name__ == "__main__":
    unittest.main()
