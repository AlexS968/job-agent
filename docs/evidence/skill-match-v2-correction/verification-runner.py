"""Sequential local correction verification. Each command preserves its source identity and log."""
from pathlib import Path
import os,sys,json,subprocess,time,hashlib
E=Path('/private/tmp/skills-v2-correction'); W=E/'work'
PY='/private/tmp/job-agent-phase10-3-final-blockers/session-venv/bin/python'
env=os.environ.copy()
for key in list(env):
 if key.lower() in ('http_proxy','https_proxy','all_proxy') or key.startswith(('AWS_','SESSION_','ANTHROPIC_','OLLAMA_','BRIGHTDATA_','TAVILY_','JOBAGENT_','JOB_AGENT_','SPRING_','TELEGRAM_','GITHUB_')):env.pop(key,None)
env.update(PYTHONDONTWRITEBYTECODE='1',JOB_AGENT_TEST_NO_PULL='1',
 TESTCONTAINERS_PULL_POLICY='com.alexs.jobagent.LocalImagesOnlyPullPolicy',TESTCONTAINERS_RYUK_CONTAINER_IMAGE='testcontainers/ryuk:0.14.0',
 AWS_EC2_METADATA_DISABLED='true',AWS_SHARED_CREDENTIALS_FILE='/dev/null',AWS_CONFIG_FILE='/dev/null',
 AWS_ACCESS_KEY_ID='synthetic-local',AWS_SECRET_ACCESS_KEY='synthetic-local',AWS_DEFAULT_REGION='us-east-1',AWS_REGION='us-east-1',
 PYTHONPATH=str(W/'infra/page')+':'+str(W/'infra/telegram')+':'+str(W),
 GITHUB_OUTPUT=str(E/'github-output.txt'),SKILLS_BROWSER_EVIDENCE=str(E),SKILLS_CORRECTION_EVIDENCE=str(E))
files={str(p.relative_to(W)):hashlib.sha256(p.read_bytes()).hexdigest() for p in W.rglob('*') if p.is_file() and not any(x in p.relative_to(W).parts for x in ('target','__pycache__','.git'))}
identity=hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest()
(E/'verification-source.json').write_text(json.dumps({'identity':identity,'files':files},indent=2))
records=[]
started=os.environ.get("SKILLS_CHECK_START") is None
def guard():
 for name,expected in files.items():
  if hashlib.sha256((W/name).read_bytes()).hexdigest()!=expected:raise RuntimeError('SOURCE_CHANGED '+name)
def run(name,args,extra=None):
 global started
 if not started:
  if name!=os.environ["SKILLS_CHECK_START"]:return
  started=True
 guard();values=env.copy();values.update(extra or {});start=time.monotonic()
 with (E/(name+'.log')).open('w') as log:
  result=subprocess.run(args,cwd=W,env=values,stdout=log,stderr=subprocess.STDOUT,timeout=2400)
 records.append(dict(name=name,args=args,exit=result.returncode,seconds=round(time.monotonic()-start,3),source=identity))
 (E/'results.json').write_text(json.dumps(records,indent=2))
 print(name,result.returncode,flush=True);guard()
 if result.returncode:raise SystemExit('Stopped after '+name+'; preserve failure and correct affected checks.')
run('environment',[PY,'-c','import boto3,botocore,jwt,cryptography; import infra.page.test_sql_integration; print(boto3.__version__,botocore.__version__,jwt.__version__,cryptography.__version__)'])
run('images',['docker','image','inspect','postgres:17.11-alpine','testcontainers/ryuk:0.14.0','softwaremill/elasticmq-native:1.7.1','amazon/dynamodb-local:latest','--format','{{.RepoTags}} {{.Id}}'])
run('preflight-java',['./mvnw','-o','-B','-Dtest=SkillMatchCalculatorTest,SkillsRefreshIsolationTest,SkillsPipelineIT','test'])
run('preflight-sql',[PY,'-m','unittest','-v',*['infra.page.test_sql_integration.SqlIntegrationTest.'+name for name in (
 'test_skill_match_legacy_cache_identity_stays_idempotent','test_skill_match_unknown_union_impact_and_telegram_member_order','test_skill_match_pending_priorities_and_distinct_profile_union','test_skill_match_override_requires_both_profiles_and_invalidates_only_its_source',
 'test_skill_match_truthful_capture_states','test_skill_match_scoped_dependency_and_classification_confirmation',
 'test_skill_match_inventory_position_includes_retained_inactive_identity','test_skill_match_volume_population_and_query_plans',
 'test_skill_match_rank_uses_full_precision_before_id','test_skill_match_v2_confirmation_retry_and_activation')]])
run('final-maven',['./mvnw','-o','-B',
 '-Dtest=SkillMatchCalculatorTest,SkillsRefreshIsolationTest,SkillsPipelineIT,SkillsDigestServiceIT,DictionaryRequirementScannerTest,RequirementMatcherTest,RequirementsContractTest,RequirementsBContractTest,SkillDictionaryTest,SyntheticIngestionIT,LeverIngestionIT,OutboxMigrationIT,OutboxIT,GreenhouseIngestionIT,RuleEvaluationIT,LinkedInEnrichmentIT,HimalayasIntakeIT,SqsEvaluationIT,ScheduledBatchServiceTest',
 '-Dit.test=BatchStartupIT','verify'])
run('final-node',['node','--test',*[str(p.relative_to(W)) for p in sorted((W/'infra/page/tests').glob('*.test.js'))]])
ddb=None
try:
 ddb=subprocess.check_output(['docker','run','--rm','--pull=never','-d','--memory=512m','--cpus=1','-e','JAVA_TOOL_OPTIONS=-Xmx256m','-p','127.0.0.1::8000','amazon/dynamodb-local:latest','-jar','DynamoDBLocal.jar','-inMemory','-sharedDb'],text=True).strip()
 address=subprocess.check_output(['docker','port',ddb,'8000/tcp'],text=True).strip()
 endpoint='http://'+address
 import boto3
 from botocore.config import Config
 client=boto3.client('dynamodb',endpoint_url=endpoint,region_name='us-east-1',aws_access_key_id='synthetic',aws_secret_access_key='synthetic',config=Config(connect_timeout=1,read_timeout=1,retries={'total_max_attempts':1},proxies={}))
 deadline=time.monotonic()+20
 while True:
  try:client.list_tables();break
  except Exception:
   if time.monotonic()>=deadline:raise
   time.sleep(.25)
 run('final-website-python',[PY,'-m','unittest','discover','-s','infra/page','-p','test_*.py','-v'],{'SESSION_DYNAMODB_ENDPOINT':endpoint})
finally:
 if ddb:subprocess.run(['docker','stop',ddb],check=True,capture_output=True)
run('final-sql-reverse',[PY,'/private/tmp/job-agent-phase10-3-final-verification/reverse_sql.py'])
run('final-telegram',[PY,'-m','unittest','discover','-s','infra/telegram','-p','test_*.py','-v'])
run('final-contracts',[PY,'-m','unittest','infra.page.test_skills_permissions','infra.page.test_prepare_telegram_worker',
 'infra.release.tests.test_core','infra.release.tests.test_contracts','infra.release.tests.test_controller',
 'infra.release.tests.test_release_flow','infra.release.tests.test_recovery','-v'])
run('final-browser',['node','infra/page/tests/skills-v2-browser.cjs'])
guard()
(E/'verified-final.json').write_text(json.dumps({'source':identity,'results':records},indent=2))
