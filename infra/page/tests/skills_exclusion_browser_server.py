"""Loopback-only selector scenario: actual handler, canonical grants, synthetic PostgreSQL.

This is a test operator, never packaged with a production Lambda. Starting it
creates one disposable local database/container. Obtain grouped local approval.
"""
import argparse
import atexit
import base64
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from unittest.mock import patch

ROOT=Path(os.environ.get('SKILLS_BROWSER_ROOT',Path(__file__).resolve().parents[3])).resolve()
sys.path[:0]=[str(ROOT),str(ROOT/'infra/page')]
from infra.page.test_skills_exclusion_sql import SkillsExclusionSqlTest as DB,ACTOR,CPP,ISSUER
from infra.page.test_sql_integration import page
from infra.page import prepare_accounts
from infra.release.acl import contracts
from botocore.exceptions import ClientError


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port',type=int,default=8765)
    parser.add_argument('--assets-root',type=Path,default=ROOT/'infra/page/lambda')
    args=parser.parse_args()
    assets=args.assets_root.resolve()
    if not (assets/'index.html').is_file():parser.error('Expected the actual browser assets directory')
    evidence=Path(os.environ.get('SKILLS_BROWSER_EVIDENCE',tempfile.mkdtemp(prefix='skills-selector-')))
    evidence.mkdir(parents=True,exist_ok=True)
    os.environ.update(COGNITO_ISSUER=ISSUER,DB_CLUSTER_ARN='local-only',DB_READER_SECRET_ARN='reader',
                      DB_FEEDBACK_SECRET_ARN='writer',PAGE_FEEDBACK_ENABLED='true',
                      ACCOUNT_FOUNDATION_ENABLED='true',LEGACY_FEEDBACK_OWNER_SUB='c1-owner')
    # No image download, provider/network clients or production identity can be used.
    os.environ['JOB_AGENT_TEST_NO_PULL']='1'
    DB.setUpClass()
    atexit.register(DB.tearDownClass)
    migration=ROOT/'src/main/resources/db/migration/V60__cpp_scoring_freshness.sql'
    DB.sql(migration.read_text())
    policy=DB.sql("SELECT public.skills_match_dependencies('synthetic-policy-probe','[]'::jsonb)->>'policy';")
    if policy != ['skill-requirements-v2.2']:
        raise AssertionError(f'Expected selector fixture policy skill-requirements-v2.2, got {policy!r}')
    print(f'Selector fixture policy: {policy[0]}',flush=True)
    fixture=DB()
    seed=fixture.fixture()+fixture.calculation()
    seed+=';'.join(entry['grant'] for entry in contracts() if not entry['grant'].endswith('TO job_agent_telegram_worker'))+';'
    seed+=';'.join(f'GRANT EXECUTE ON FUNCTION {prepare_accounts.FUNCTION} TO {role}' for role in prepare_accounts.ROLES)+';'
    seed+="UPDATE vacancies SET title=CASE id WHEN 88001 THEN 'C++ mandatory - excluded fixture' ELSE 'Java backend - normal fixture' END WHERE id IN (88001,88002);COMMIT;"
    DB.sql(seed)
    (evidence/'selector-container.txt').write_text(DB.container+'\n')
    # Only the handler's asset lookup root changes in this harness. Handler source
    # and frontend asset bytes are read unchanged from their respective checkouts.
    page.__file__=str(assets/'handler.py')
    expires=int(time.time())+3600
    applied=set()

    class Transport:
        def execute_statement(self,**request):
            sql=request['sql'].rstrip(';')
            for parameter in sorted(request.get('parameters',[]),key=lambda p:-len(p['name'])):
                value=parameter['value']
                value=None if value.get('isNull') else next(iter(value.values()))
                literal='NULL' if value is None else str(value) if type(value) in (int,float) else "'"+str(value).replace("'","''")+"'"
                sql=re.sub(r'(?<!:):'+re.escape(parameter['name'])+r'\b',lambda _:literal,sql)
            if request['secretArn'] not in ('reader','writer'):raise AssertionError('Synthetic roles only')
            role='job_agent_feedback_writer' if request['secretArn']=='writer' else 'job_agent_page_reader'
            result=subprocess.run(['docker','exec','-i',DB.container,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent'],
              input=f"BEGIN;SET LOCAL ROLE {role};SELECT coalesce(json_agg(row_to_json(result)),'[]') FROM ({sql}) result;COMMIT;",
              text=True,capture_output=True,timeout=25)
            if result.returncode:
                (evidence/'selector-sql-error.txt').write_text(result.stderr)
                raise ClientError({'Error':{'Code':'DatabaseErrorException','Message':'Synthetic SQL failed; inspect local evidence'}},'ExecuteStatement')
            rows=json.loads(result.stdout,object_pairs_hook=lambda pairs:pairs)
            def cell(value):
                if value is None:return {'isNull':True}
                if type(value) is bool:return {'booleanValue':value}
                if type(value) is int:return {'longValue':value}
                if type(value) is float:return {'doubleValue':value}
                return {'stringValue':value if isinstance(value,str) else json.dumps(value)}
            return {'records':[[cell(value) for _,value in row] for row in rows]}

    def scenario(action):
        if action in applied:return dict(applied=False,action=action)
        if action=='replace_calculation':
            DB.sql(f"""BEGIN;
DO $$BEGIN
 PERFORM public.skills_match_write({ACTOR},jsonb_build_object('action','skills_v2_assess','profile','alex-de',
 'requestId',gen_random_uuid(),'expectedRevision',(SELECT revision FROM skill_match_accounts WHERE namespace='c1-owner'),
 'skillId','{CPP}','payload',jsonb_build_object('scale','v2.0','level',0,'classification',null,'fact',null,
 'source','self','dictionaryVersion','dictionary-b-v1','from','[]'::jsonb)));
END $$;
"""+fixture.calculation()+"COMMIT;")
        elif action=='change_source':
            DB.sql("""BEGIN;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT 88003,source_namespace,'selector-source-v2',listing_namespace,listing_id,original_url,
 now(),raw_payload,input_version,normalization_version,repeat('b',64),repeat('b',64) FROM source_items WHERE id=88001;
INSERT INTO vacancy_sources(vacancy_id,source_item_id) VALUES(88001,88003);
UPDATE vacancies SET content_digest=repeat('b',64) WHERE id=88001;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 VALUES(88001,88003,repeat('b',64),'https://example.test/1');
COMMIT;
""")
        else:raise ValueError('Unknown scenario action')
        applied.add(action)
        return dict(applied=True,action=action,sourceId=88003 if action=='change_source' else 88001)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def do_GET(self):self.dispatch()
        def do_POST(self):self.dispatch()
        def dispatch(self):
            from urllib.parse import urlsplit,parse_qs
            url=urlsplit(self.path)
            query={key:values[0] for key,values in parse_qs(url.query,keep_blank_values=True).items()}
            if url.path=='/__fixture_skills':
                if self.headers.get('X-Scenario-Key')!='local-skills-only':return self.send(403,'{}')
                try:return self.send(200,json.dumps(scenario(query.get('action'))))
                except ValueError:return self.send(400,'{}')
            if url.path=='/session':
                return self.send(200,json.dumps(dict(state='ACTIVE',issuer=ISSUER,subject='c1-owner',csrf='local-csrf',expires=expires)))
            event=dict(rawPath=url.path,queryStringParameters=query,requestContext=dict(http=dict(method=self.command),
              authorizer={'lambda':dict(authVersion='cookie-v1',owner='true',sub='c1-owner',issuer=ISSUER,sessionExpires=expires,accessExpires=expires)}))
            if self.command=='POST':
                if self.headers.get('X-CSRF-Token')!='local-csrf':return self.send(403,'{}')
                event['body']=self.rfile.read(int(self.headers['Content-Length'])).decode()
            def client(service):
                if service!='rds-data':raise AssertionError('External clients are forbidden in this fixture')
                return Transport()
            with patch.object(page.boto3,'client',side_effect=client):result=page.handler(event,None)
            body=base64.b64decode(result['body']) if result.get('isBase64Encoded') else result['body']
            self.send(result['statusCode'],body,result.get('headers',{}).get('Content-Type','application/json'))
        def send(self,status,body,mime='application/json'):
            body=body.encode() if isinstance(body,str) else body
            self.send_response(status)
            self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)

    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    signal.signal(signal.SIGINT,lambda *_:sys.exit(0))
    server=HTTPServer(('127.0.0.1',args.port),Handler)
    print(json.dumps(dict(ready=True,port=server.server_port,normal=88002,excluded=88001,evidence=str(evidence))),flush=True)
    try:server.serve_forever()
    finally:server.server_close()


if __name__=='__main__':main()
