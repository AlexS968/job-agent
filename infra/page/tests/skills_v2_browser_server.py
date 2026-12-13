"""Loopback HTTP bridge to the real page handler and isolated PostgreSQL runtime roles."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import sys,os,time,json,re,subprocess,base64,uuid,signal,atexit,tempfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[3]
EVIDENCE=Path(os.environ['SKILLS_BROWSER_EVIDENCE']) if 'SKILLS_BROWSER_EVIDENCE' in os.environ else Path(tempfile.mkdtemp(prefix='job-agent-skills-browser-'))
EVIDENCE.mkdir(parents=True,exist_ok=True)
sys.path[:0]=[str(ROOT),str(ROOT/'infra/page')]
from infra.page.test_sql_integration import SqlIntegrationTest as DB,page
from botocore.exceptions import ClientError
ISSUER='https://cognito-idp.us-east-1.amazonaws.com/synthetic'
EXPIRES=int(time.time())+600
os.environ.update(COGNITO_ISSUER=ISSUER,DB_CLUSTER_ARN='local-only',DB_READER_SECRET_ARN='reader',DB_FEEDBACK_SECRET_ARN='writer',
                  PAGE_FEEDBACK_ENABLED='true',ACCOUNT_FOUNDATION_ENABLED='true',LEGACY_FEEDBACK_OWNER_SUB='c1-owner')
signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
signal.signal(signal.SIGINT,lambda *_:sys.exit(0))
DB.setUpClass()
atexit.register(DB.tearDownClass)
with (EVIDENCE/"browser-containers.txt").open("a") as log:
    log.write(DB.container+"\n")
fixture=DB()
names=['Agile','Angular','Ansible','AWS','Azure','Bash','C','C++','C#','CI/CD','Collaboration','Communication','Docker','Elasticsearch','Git','Go','Grafana','Java','JavaScript','Jenkins','Kafka','Kotlin','Kubernetes','Leadership','Linux','MongoDB','PostgreSQL','Problem solving','Python','Redis','Spring Boot','Terraform']
ids={name:str(uuid.UUID(int=1000+i)) for i,name in enumerate(sorted(names,key=str.lower))}
seed=fixture.skills_fixture()
from infra.release.acl import contracts
from infra.page import prepare_accounts
seed+=';'.join(item['grant'] for item in contracts() if not item['grant'].endswith('TO job_agent_telegram_worker'))+';'
for role in prepare_accounts.ROLES:
    seed+=f"GRANT EXECUTE ON FUNCTION {prepare_accounts.FUNCTION} TO {role};"

seed+="TRUNCATE skill_dictionary CASCADE;\n".replace("\\n","\n")
# All entries are isolated synthetic dictionary records; production dictionaries are untouched.
for name,id in ids.items():
    label=name.replace("'","''")
    kind='COMPETENCY' if name in ('Collaboration','Communication','Leadership','Problem solving') else 'TECHNOLOGY'
    seed+=f"INSERT INTO skill_dictionary(id,name,kind,aliases,active,created_version) VALUES('{id}','{label}','{kind}','[]',true,'dictionary-b-v1');\n"
legacy=fixture.skills_payload().replace('GOOD','GOOD')
seed+=f"SELECT skills_inventory_write('{ISSUER}','c1-owner','alex-de',gen_random_uuid(),'00000000-0000-0000-0000-000000000000','{ids['Kotlin']}','{legacy}');COMMIT;"
DB.sql(seed)
FAILED=False
class Transport:
 def execute_statement(self,**request):
    sql=request['sql'].rstrip(';')
    for parameter in sorted(request.get('parameters',[]),key=lambda p:-len(p['name'])):
        value=parameter['value']
        value=None if value.get('isNull') else next(iter(value.values()))
        literal='NULL' if value is None else str(value) if type(value) in (int,float) else "'"+str(value).replace("'","''")+"'"
        sql=re.sub(r'(?<!:):'+re.escape(parameter['name'])+r'\b',lambda _:literal,sql)
    role='job_agent_feedback_writer' if request['secretArn']=='writer' else 'job_agent_page_reader'
    raw=subprocess.run(['docker','exec','-i',DB.container,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent'],
        input=f"BEGIN;SET LOCAL ROLE {role};SELECT coalesce(json_agg(row_to_json(result)),'[]') FROM ({sql}) result;COMMIT;",
        text=True,capture_output=True,timeout=20)
    if raw.returncode:
        # Keep PostgreSQL error private in the local evidence directory.
        (EVIDENCE/'browser-sql-error.txt').write_text(raw.stderr)
        raise ClientError({'Error':{'Code':'DatabaseErrorException','Message':raw.stderr}},'ExecuteStatement')
    rows=json.loads(raw.stdout,object_pairs_hook=lambda pairs: pairs)
    def cell(value):
        if value is None:return {'isNull':True}
        if type(value) is bool:return {'booleanValue':value}
        if type(value) is int:return {'longValue':value}
        if type(value) is float:return {'doubleValue':value}
        return {'stringValue':value if isinstance(value,str) else json.dumps(value)}
    return {'records':[[cell(v) for _,v in row] for row in rows]}
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_GET(self):self.dispatch()
 def do_POST(self):self.dispatch()
 def dispatch(self):
    global FAILED
    from urllib.parse import urlsplit,parse_qs
    u=urlsplit(self.path)
    if u.path=='/__fixture_counts':
        rows=DB.sql("SELECT (SELECT count(*) FROM skill_match_current),(SELECT count(*) FROM skill_match_events);")
        current,events=map(int,rows[0].split('|'))
        return self.send(200,json.dumps(dict(current=current,events=events)),'application/json')
    if u.path=='/session':
        data={'state':'ACTIVE','issuer':ISSUER,'subject':'c1-owner','csrf':'local-csrf','expires':EXPIRES}
        return self.send(200,json.dumps(data),'application/json')
    query={k:v[0] for k,v in parse_qs(u.query).items()}
    event={'rawPath':u.path,'queryStringParameters':query,'requestContext':{'http':{'method':self.command},
      'authorizer':{'lambda':dict(authVersion='cookie-v1',owner='true',sub='c1-owner',issuer=ISSUER,
       sessionExpires=EXPIRES,accessExpires=EXPIRES)}}}
    if self.command=='POST':
        if self.headers.get('X-CSRF-Token')!='local-csrf':return self.send(403,'{}','application/json')
        event['body']=self.rfile.read(int(self.headers['Content-Length'])).decode()
    with patch.object(page.boto3,'client',return_value=Transport()):
        result=page.handler(event,None)
    if self.command=='POST' and result['statusCode'] in (200,201):
        saved=json.loads(result['body'])
        if saved.get('request',{}).get('action')=='skills_v2_activate':
            skill=ids['Kotlin']
            term=dict(id=skill,name='Kotlin',kind='TECHNOLOGY',target=3,floor=2,floorSource='default',targetSource='default',
                      evidence=[dict(text='Required skills: Kotlin',start=0,end=23)],notes=[])
            projection=dict(section='FITS',worst='MET',category='green',score=100,coverage=1,preliminary=False,
                 items=[dict(alternatives=[term],eligibility='MET',importance='REQUIRED',points=100,assessed={skill:3})])
            doc=json.dumps(projection).replace("'","''")
            java_term={**term,'id':ids['Java'],'name':'Java','evidence':[dict(text='Required skills: Java',start=0,end=21)]}
            java_projection=dict(section='INSUFFICIENT_DATA',worst='MET',category='green',score=None,coverage=0,preliminary=True,potential=100,
                items=[dict(alternatives=[java_term],eligibility='UNKNOWN',importance='REQUIRED',points=None,assessed={},assessmentEffects={ids['Java']:'BLOCKER_POSSIBLE'})])
            java_doc=json.dumps(java_projection).replace("'","''")
            java_requirements=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=[dict(importance='REQUIRED',core=False,importanceUncertain=False,alternatives=[java_term])])).replace("'","''")
            requirements=json.dumps(dict(extractionVersion='skill-requirements-v2.2',groups=[dict(importance='REQUIRED',core=False,importanceUncertain=False,alternatives=[term])])).replace("'","''")
            DB.sql(f"""
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,CASE id WHEN 88001 THEN 'Required skills: Kotlin' ELSE 'Required skills: Java' END,repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{{"extractionVersion":"dictionary-scanner-b-v2"}}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id IN(88001,88002) ON CONFLICT DO NOTHING;
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT 'c1-owner','alex-de',source_id,source_revision,a.revision,'v2.0',
 'dictionary-b-v1',CASE source_id WHEN 88001 THEN '{requirements}'::jsonb ELSE '{java_requirements}'::jsonb END,'{{}}',
 CASE source_id WHEN 88001 THEN '{doc}'::jsonb ELSE '{java_doc}'::jsonb END,current_date,
 public.skills_match_dependencies('c1-owner',CASE source_id WHEN 88001 THEN '["{skill}"]'::jsonb ELSE '["{ids['Java']}"]'::jsonb END)||'{{"overrides":[]}}'::jsonb
 FROM skill_public_requirements,skill_match_accounts a WHERE source_id IN(88001,88002) AND a.namespace='c1-owner';
""")
    if self.command=='POST' and result['statusCode'] in (200,201) and not FAILED:
        FAILED=True
        return self.send(503,json.dumps({'error':'Synthetic response loss after committed SQL write'}),'application/json')
    if query.get('view')=='skills':
        data=json.loads(result['body'])
        print('SYNTHETIC READ',query.get('action'),query.get('offset'),data.get('position'),data.get('skill'),data.get('nextOffset'),[x.get('name') for x in data.get('items',[])][:2],flush=True)
    body=result['body']
    if result.get('isBase64Encoded'):body=base64.b64decode(body)
    self.send(result['statusCode'],body,result.get('headers',{}).get('Content-Type','application/json'))
 def send(self,status,body,mime):
    body=body.encode() if isinstance(body,str) else body
    self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(body)
try:
 ThreadingHTTPServer(('127.0.0.1',8765),Handler).serve_forever()
finally:
 atexit.unregister(DB.tearDownClass)
 DB.tearDownClass()
