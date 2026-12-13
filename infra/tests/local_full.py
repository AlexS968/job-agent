#!/usr/bin/env python3
"""Sequential, offline local CI/browser verification. --run needs owner authorization.

--prepare-only probes existing tools/dependencies and writes the command plan.
It never runs Docker, Maven, test groups, installs, scans or release publication.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
import zipfile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
IMAGES = ('postgres:17.11-alpine', 'testcontainers/ryuk:0.14.0',
          'softwaremill/elasticmq-native:1.7.1', 'amazon/dynamodb-local:latest')


def snapshot(root):
    def git(*args):
        return subprocess.check_output(['git', *args], cwd=root).decode().strip()
    names = subprocess.check_output(['git', 'ls-files', '-co', '--exclude-standard', '-z'], cwd=root).decode().split('\0')
    files = {}
    for name in sorted(set(filter(None, names))):
        path = root / name
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return {'head': git('rev-parse', 'HEAD'), 'branch': git('branch', '--show-current'),
            'status': git('status', '--porcelain=v1'), 'files': files,
            'identity': hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()}


def probe(python):
    code = "import importlib.metadata as m,json,sys; import boto3,botocore,jwt,cryptography; print(json.dumps({'python':sys.version,'packages':{p:m.version(p) for p in ['boto3','botocore','PyJWT','cryptography','cffi','jmespath','pycparser','python-dateutil','s3transfer','six','urllib3']}}))"
    try:
        result = subprocess.run([python, '-B', '-c', code], text=True, capture_output=True)
    except OSError as error:
        return {'error':str(error),'exit_code':None}
    if result.returncode:
        return {'error': result.stderr, 'exit_code': result.returncode}
    data = json.loads(result.stdout)
    pins = dict(re.findall(r'^([A-Za-z0-9_-]+)==([^\s\\]+)',
                          (ROOT / 'infra/page/session/test-requirements.lock').read_text(), re.M))
    normalized = {k.lower().replace('_', '-'): v for k, v in pins.items()}
    data['pins_match'] = all(normalized.get(k.lower().replace('_', '-')) == v for k, v in data['packages'].items())
    data['python_312'] = data['python'].startswith('3.12.')
    return data


def versions(tools):
    found = {}
    for name,args in {'java':['-version'],'node':['-p',"JSON.stringify({version:process.version,webSocket:typeof WebSocket})"],
                      'terraform':['version','-json']}.items():
        if tools[name]:
            try:
                value=subprocess.run([tools[name],*args],text=True,capture_output=True,timeout=10,env={**os.environ,'CHECKPOINT_DISABLE':'1','TF_IN_AUTOMATION':'1'})
                found[name]=dict(exit_code=value.returncode,output=value.stdout+value.stderr)
            except (OSError,subprocess.TimeoutExpired) as error:
                found[name]=dict(exit_code=None,output=str(error))
    return found


def tool_ready(found, name):
    info=found.get(name,{})
    if info.get('exit_code')!=0:return False
    if name=='java':return bool(re.search(r'version "21[."]',info.get('output','')))
    try:
        value=json.loads(info.get('output','{}'))
    except ValueError:return False
    return value.get('webSocket')=='function' if name=='node' else value.get('terraform_version')=='1.17.1'


def session_archive(path):
    if not path or not path.is_file():return {'valid':False,'reason':'Existing Linux session ZIP required'}
    try:
        with zipfile.ZipFile(path) as archive:
            if any(archive.read(n)!=(ROOT/'infra/page/session'/n).read_bytes() for n in ('session_handler.py','session_store.py')):
                raise ValueError('Session source bytes do not match current source')
            pins=dict(re.findall(r'^([\w-]+)==(.+)$',(ROOT/'infra/page/session/requirements.txt').read_text(),re.M))
            metadata={}
            native=[]
            for name in archive.namelist():
                if name.endswith('.dist-info/METADATA'):
                    text=archive.read(name).decode();package=re.search(r'^Name: (.+)$',text,re.M);version=re.search(r'^Version: (.+)$',text,re.M)
                    if package and version:metadata[package[1].lower()]=version[1]
                if name.endswith('.so'):
                    data=archive.read(name);native.append(name)
                    if data[:4]!=b'\x7fELF' or int.from_bytes(data[18:20],'little')!=62:
                        raise ValueError('Session native library is not Linux x86_64')
            if not native or any(metadata.get(k.lower())!=v for k,v in pins.items()):
                raise ValueError('Session native libraries or dependency pins missing/mismatched')
        return {'valid':True,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'path':str(path)}
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as error:
        return {'valid':False,'reason':str(error)}


def network_guard(evidence):
    directory=evidence/'python-network-guard';directory.mkdir()
    (directory/'sitecustomize.py').write_text('''import ipaddress,socket
_original_connect=socket.socket.connect
_original_connect_ex=socket.socket.connect_ex
_original_address=socket.getaddrinfo
def _allowed(host):
    if host is None or host in ('localhost',b'localhost'):return
    try:
        value=host.decode() if isinstance(host,bytes) else host
        if ipaddress.ip_address(value).is_loopback:return
    except (ValueError,TypeError):pass
    raise RuntimeError('Non-loopback Python network access forbidden by local verification')
def _connect(self,address):
    if self.family in (socket.AF_INET,socket.AF_INET6):_allowed(address[0])
    return _original_connect(self,address)
def _connect_ex(self,address):
    if self.family in (socket.AF_INET,socket.AF_INET6):_allowed(address[0])
    return _original_connect_ex(self,address)
def _address(host,*args,**kwargs):
    _allowed(host);return _original_address(host,*args,**kwargs)
socket.socket.connect=_connect
socket.socket.connect_ex=_connect_ex
socket.getaddrinfo=_address
''')
    return directory


def reverse_sql():
    """The complete two production SQL modules, reversed, without benchmark drivers."""
    loader = unittest.TestLoader()
    def flatten(suite):
        for item in suite:
            if isinstance(item, unittest.TestSuite):
                yield from flatten(item)
            else:
                yield item
    cases = list(flatten(loader.loadTestsFromNames([
        'infra.page.test_sql_integration', 'infra.page.test_skills_exclusion_sql'])))
    print('Discovered reverse SQL cases:', len(cases), flush=True)
    result = unittest.TextTestRunner(verbosity=2).run(unittest.TestSuite(sorted(cases, key=lambda case: case.id(), reverse=True)))
    return 0 if result.wasSuccessful() and not result.skipped else 1


class Runner:
    def __init__(self, root, evidence, env, budget_seconds=7200):
        self.deadline=time.monotonic()+budget_seconds
        self.root, self.evidence, self.env = root, evidence, env
        self.rows = []

    def record(self, name, status, reason='', code=None, command=None, seconds=0):
        row = dict(group=name, status=status, exit_code=code, seconds=round(seconds, 3),
                   reason=reason, command=command, log=str(self.evidence / (name + '.log')))
        if not Path(row['log']).exists():
            Path(row['log']).write_text(reason or status + '\n')
        self.rows.append(row)
        (self.evidence / 'results.json').write_text(json.dumps(self.rows, indent=2) + '\n')
        return row

    def group(self, name, command, *, needs=(), timeout=1800, env=None, cwd=None):
        remaining=self.deadline-time.monotonic()
        if remaining<=0:return self.record(name,'SKIPPED','Overall local verification budget exhausted',command=command)
        timeout=min(timeout,remaining)
        missing = [reason for ok, reason in needs if not ok]
        if missing:
            (self.evidence / (name + '.log')).write_text('\n'.join(missing) + '\n')
            return self.record(name, 'BLOCKED', '; '.join(missing), command=command)
        start = time.monotonic()
        with (self.evidence / (name + '.log')).open('wb') as log:
            log.write((shlex.join(command) + '\n').encode()); log.flush()
            try:
                process = subprocess.Popen(command, cwd=cwd or self.root, env=env or self.env,
                                           stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    code = process.wait(timeout=timeout)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL); process.wait()
                    return self.record(name, 'FAIL', 'Timed out; see group log', 124, command, time.monotonic()-start)
            except OSError as error:
                log.write(str(error).encode())
                return self.record(name, 'BLOCKED', str(error), command=command)
        text = (self.evidence / (name + '.log')).read_text(errors='replace')
        reason = ''
        actual_code = code
        counts = re.findall(r'Ran (\d+) tests?', text)
        node_counts = re.findall(r'(?:#|ℹ) tests (\d+)', text)
        is_suite = '-m' in command and 'unittest' in command or '--test' in command or name in ('bootstrap','postgres-reverse')
        if code == 0 and is_suite and not any(int(n) for n in counts + node_counts):
            code, reason = 1, 'No executed tests found in the suite log'
        skips = re.findall(r'skipped=(\d+)|(?:#|ℹ) skipped (\d+)', text)
        if code == 0 and any(int(a or b) for a,b in skips):
            code, reason = 1, 'Unexpected skipped tests: incomplete local suite'
        row = self.record(name, 'PASS' if code == 0 else 'FAIL', reason, code=actual_code,
                          command=command, seconds=time.monotonic()-start)
        if counts or node_counts:
            row['test_count'] = sum(map(int, counts + node_counts))
            (self.evidence / 'results.json').write_text(json.dumps(self.rows, indent=2) + '\n')
        return row

    def incomplete(self):
        return any(row['status'] != 'PASS' for row in self.rows)


def docker_wrapper(evidence, python, real_docker, label):
    """Enforce no-pull on legacy shell harnesses too; never change their source."""
    directory = evidence / 'bin'; directory.mkdir()
    code = '''import os,sys
args=sys.argv[1:]
if not args or args[0] not in ('run','create','exec','stop','rm','port','image','inspect','info','version','context','ps','network'):
    sys.exit('Docker operation forbidden by local verification runner')
if args[0]=='image' and (len(args)<2 or args[1]!='inspect'):
    sys.exit('Only local image inspection is allowed')
if args[0]=='network' and (len(args)<2 or args[1] not in ('create','rm','ls','inspect')):
    sys.exit('Network operation forbidden')
if args[0] in ('run','create'):
    if any(a.startswith('--pull') and a!='--pull=never' for a in args):
        sys.exit('Image downloads are forbidden')
    args[1:1]=['--pull=never','--label',LABEL]
if args[:2]==['network','create']:
    args[2:2]=['--internal','--label',LABEL]
os.execv(DOCKER,[DOCKER,*args])
'''
    (directory / 'docker_guard.py').write_text('DOCKER=' + repr(real_docker) + '\nLABEL=' + repr(label) + '\n' + code)
    wrapper = directory / 'docker'
    wrapper.write_text('#!/bin/sh\nexec ' + shlex.quote(python) + ' ' + shlex.quote(str(directory/'docker_guard.py')) + ' "$@"\n')
    wrapper.chmod(0o700)
    return directory


def clean_environment(root, python):
    allowed = ('PATH', 'HOME', 'JAVA_HOME', 'TMPDIR', 'DOCKER_HOST', 'DOCKER_CONTEXT', 'DOCKER_CONFIG', 'LANG', 'LC_ALL', 'SYSTEMROOT')
    env = {key: os.environ[key] for key in allowed if key in os.environ}
    env.update(PYTHONDONTWRITEBYTECODE='1', JOB_AGENT_TEST_NO_PULL='1', AWS_EC2_METADATA_DISABLED='true',
               AWS_SHARED_CREDENTIALS_FILE=os.devnull, AWS_CONFIG_FILE=os.devnull, PIP_NO_INDEX='1',
               TESTCONTAINERS_PULL_POLICY='com.alexs.jobagent.LocalImagesOnlyPullPolicy',
               TESTCONTAINERS_RYUK_CONTAINER_IMAGE='testcontainers/ryuk:0.14.0', MAVEN_SKIP_RC='true',
               PYTHONPATH=os.pathsep.join(map(str, [root, root/'infra/page', root/'infra/telegram'])),
               CHECKPOINT_DISABLE='1', SESSION_TEST_PYTHON=python, SKILLS_BROWSER_PYTHON=python, SKILLS_BROWSER_ROOT=str(root))
    env['PATH'] = str(Path(python).parent) + os.pathsep + env.get('PATH', '')
    return env


def source_whitespace(root, before):
    subprocess.run(['git', 'diff', '--check'], cwd=root, check=True)
    tracked = set(subprocess.check_output(['git','ls-files','-z'], cwd=root).decode().split('\0'))
    for name in before['files']:
        path = root / name
        if path.is_file() and name not in tracked:
            try:
                text = path.read_text()
            except (UnicodeError, ValueError):
                continue
            for number, line in enumerate(text.splitlines(), 1):
                if line.endswith((' ', '\t')):
                    raise ValueError(f'Untracked whitespace: {name}:{number}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--run', action='store_true')
    mode.add_argument('--prepare-only', action='store_true')
    parser.add_argument('--python', default=sys.executable)
    parser.add_argument('--chrome', default=shutil.which('google-chrome') or '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome')
    parser.add_argument('--evidence-dir', type=Path)
    parser.add_argument('--bootstrap-image', default='job-agent-bootstrap:phase5b-local')
    parser.add_argument('--terraform-plugin-dir', type=Path)
    parser.add_argument('--session-archive', type=Path)
    parser.add_argument('--expected-source')
    parser.add_argument('--budget-minutes',type=int,default=120)
    args = parser.parse_args()
    evidence = args.evidence_dir or Path(tempfile.mkdtemp(prefix='job-agent-local-full-'))
    evidence = evidence.resolve()
    if args.run and evidence.exists() and any(evidence.iterdir()):
        parser.error('Use a new empty evidence directory; prior logs are never overwritten')
    evidence.mkdir(parents=True, exist_ok=True)
    if evidence.is_relative_to(ROOT):
        parser.error('Evidence must be outside the source tree')
    python = str(Path(args.python).absolute())
    before = snapshot(ROOT)
    (evidence/'source-before.json').write_text(json.dumps(before, indent=2)+'\n')
    environment = probe(python)
    tools = {name: shutil.which(name) for name in ('java','node','docker','terraform')}
    tool_versions = versions(tools)
    archive_status = session_archive(args.session_archive)
    report = dict(tool_versions=tool_versions,tool_readiness={name:tool_ready(tool_versions,name) for name in ('java','node','terraform')},session_archive=archive_status,
                  offline_providers_available=bool(args.terraform_plugin_dir and args.terraform_plugin_dir.is_dir()),
                  mode='PREPARED_NOT_EXECUTED' if args.prepare_only else 'RUN', python=python,
                  environment=environment, tools=tools, chrome=args.chrome,
                  bootstrap_image=args.bootstrap_image, images=IMAGES,budget_minutes=args.budget_minutes,
                  source_identity=before['identity'], evidence=str(evidence))
    (evidence/'environment.json').write_text(json.dumps(report,indent=2)+'\n')
    if args.expected_source and before['identity'] != args.expected_source:
        print('Source identity differs from approved source'); return 2
    groups = ['runner-contracts','maven','analysis-inputs','session','page-python-postgres-main','postgres-reverse',
              'telegram','node','browser-inventory','browser-selector','reassessment','release-contracts',
              'bootstrap','terraform-contracts','terraform-format','terraform-validate','whitespace','preservation','cleanup']
    (evidence/'plan.json').write_text(json.dumps({'groups':groups,'workflow':'.github/workflows/ci.yml',
        'excluded':['Sonar remote analysis/Quality Gate','GitHub upload/download and producer aggregate evidence',
        'release candidate classification/build/publication','Linux session dependency download/ZIP build',
        'standalone benchmarks and explicit dictionary baseline measurement','manual security scans'],
        'notes':['CI session+handler overlap with page discovery is intentional',
                 'All Python SDK/JWT imports must be real and match declared pins',
                 'Terraform validation requires existing offline providers and real session ZIP',
                 'Bootstrap uses an existing source/dependency-verified local image; never builds/downloads']},indent=2)+'\n')
    if args.prepare_only:
        after=snapshot(ROOT)
        (evidence/'source-after.json').write_text(json.dumps(after,indent=2)+'\n')
        report['preparation_source_preserved']=before==after
        (evidence/'environment.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps(report,indent=2)); print('Plan prepared; NO test groups executed.')
        return 0 if before==after else 1
    env = clean_environment(ROOT, python)
    guard_path=network_guard(evidence)
    env['PYTHONPATH']=str(guard_path)+os.pathsep+env['PYTHONPATH']
    runner = Runner(ROOT, evidence, env,budget_seconds=args.budget_minutes*60)
    python_ok = bool(environment.get('pins_match') and environment.get('python_312'))
    pyneed = [(python_ok, 'Real Python3.12/declared SDK/JWT dependencies are required; no installs/stubs')]
    docker = tools['docker']; local = False; images = {}; label = 'job-agent-local-verification=' + str(uuid.uuid4())
    dynamo = None
    runner.group('runner-contracts',[python,'-B','-m','unittest','infra.tests.test_local_full','-v'])
    try:
        try:
            if docker:
                context = subprocess.run([docker,'context','inspect','--format','{{.Endpoints.docker.Host}}'], text=True,capture_output=True,timeout=10)
                endpoint = os.environ.get('DOCKER_HOST') or context.stdout.strip()
                local = context.returncode == 0 and endpoint.startswith('unix://')
                if local:
                    guard = docker_wrapper(evidence, python, docker, label)
                    env['PATH'] = str(guard) + os.pathsep + env['PATH']
                    for image in (*IMAGES, args.bootstrap_image):
                        result = subprocess.run([docker,'image','inspect',image,'--format','{{.Id}}'],text=True,capture_output=True,timeout=10)
                        if result.returncode == 0: images[image] = result.stdout.strip()
                (evidence/'local-images.json').write_text(json.dumps(images,indent=2)+'\n')
        except (OSError,subprocess.TimeoutExpired) as error:
            local=False
            (evidence/'docker-preflight.log').write_text(str(error)+'\n')
        pgneed = pyneed + [(local and IMAGES[0] in images,'Existing local PostgreSQL image and unix Docker endpoint required')]
        java_need = [(tool_ready(tool_versions,'java'),'Java21 required'),
                     (local and all(image in images for image in IMAGES[:3]),'Existing Postgres/Ryuk/ElasticMQ images required'),
                     (any(Path.home().glob('.m2/wrapper/dists/apache-maven-3.9.11*/**/bin/mvn')),'Cached Maven wrapper3.9.11 required; no downloads')]
        java = runner.group('maven',['./mvnw','-o','-B','clean','verify'],needs=java_need,timeout=1800)
        analysis_ok = java['status']=='PASS' and all((ROOT/n).is_file() for n in ['target/site/jacoco/jacoco.xml','target/classes/com/alexs/jobagent/JobAgentApplication.class','target/test-classes/com/alexs/jobagent/ModuleBoundaryTest.class'])
        if analysis_ok:
            totals={'tests':0,'skipped':[],'reports':[]}
            sure=list((ROOT/'target/surefire-reports').glob('TEST-*.xml'))
            failsafe=list((ROOT/'target/failsafe-reports').glob('TEST-*.xml'))
            for reportfile in sure+failsafe:
                tree=ET.parse(reportfile); totals['tests']+=int(tree.getroot().get('tests','0'))
                totals['reports'].append({'file':str(reportfile.relative_to(ROOT)),**tree.getroot().attrib})
                totals['skipped'] += [case.attrib for case in tree.findall('.//testcase') if case.find('skipped') is not None]
            analysis_ok = bool(sure and failsafe) and totals['tests']>0 and all(case.get('classname','').endswith('DictionarySyntheticBaselineTest') for case in totals['skipped'])
            totals['executed']=totals['tests']-len(totals['skipped'])
            (evidence/'java-test-counts.json').write_text(json.dumps(totals,indent=2)+'\n')
        runner.record('analysis-inputs','PASS' if analysis_ok else 'BLOCKED','JaCoCo/classes and actual Java counts; only opt-in baseline skip permitted')
        try:
            if python_ok and local and IMAGES[3] in images:
                result = subprocess.run(['docker','run','--rm','-d','--memory=512m','--cpus=1','-e','JAVA_TOOL_OPTIONS=-Xmx256m','-p','127.0.0.1::8000',IMAGES[3],'-jar','DynamoDBLocal.jar','-inMemory','-sharedDb'],env=env,text=True,capture_output=True)
                (evidence/'dynamo-start.log').write_text(result.stdout+result.stderr)
                if result.returncode==0:
                    dynamo=result.stdout.strip()
                    port=subprocess.check_output([docker,'port',dynamo,'8000/tcp']).decode().strip()
                    env['SESSION_DYNAMODB_ENDPOINT']='http://'+port
                    ready="import boto3,os,time; from botocore.config import Config; c=boto3.client('dynamodb',endpoint_url=os.environ['SESSION_DYNAMODB_ENDPOINT'],region_name='us-east-1',aws_access_key_id='synthetic',aws_secret_access_key='synthetic',config=Config(connect_timeout=1,read_timeout=1,retries={'total_max_attempts':1}));\nfor i in range(20):\n try: c.list_tables();break\n except Exception:\n  if i==19:raise\n  time.sleep(1)"
                    readiness=runner.group('dynamo-readiness',[python,'-B','-c',ready],timeout=45)
                    if readiness['status']!='PASS':env.pop('SESSION_DYNAMODB_ENDPOINT',None)
        except (OSError,subprocess.TimeoutExpired) as error:
            env.pop('SESSION_DYNAMODB_ENDPOINT',None)
            (evidence/'dynamo-start.log').write_text(str(error)+'\n')
        session_need=pyneed+[(bool(env.get('SESSION_DYNAMODB_ENDPOINT')),'Real local DynamoDB endpoint required; no skipped conditional tests')]
        runner.group('session',[python,'-B','-m','unittest','infra.page.test_sessions','infra.page.test_session_dynamodb','infra.page.test_handler','-v'],needs=session_need)
        runner.group('page-python-postgres-main',[python,'-B','-m','unittest','discover','-s','infra/page','-p','test_*.py','-v'],needs=pgneed+session_need,timeout=1200,env={**env,'SKILLS_CORRECTION_EVIDENCE':str(evidence/'sql-main')})
        runner.group('postgres-reverse',[python,'-B',str(Path(__file__).resolve()),'--internal-sql-reverse'],needs=pgneed,timeout=1200,env={**env,'SKILLS_CORRECTION_EVIDENCE':str(evidence/'sql-reverse')})
        runner.group('telegram',[python,'-B','-m','unittest','discover','-s','infra/telegram','-p','test_*.py','-v'],needs=pyneed)
        runner.group('node',[tools['node'] or 'node','--test',*map(str,sorted((ROOT/'infra/page/tests').glob('*.test.js')))],needs=[(bool(tools['node']),'Node required')])
        browser_need=pgneed+[(tool_ready(tool_versions,'node') and Path(args.chrome).is_file(),'Node with WebSocket and real local Chrome required')]
        for group,script in [('browser-inventory','skills-v2-browser.cjs'),('browser-selector','skills-selector-browser.cjs')]:
            browser_env={**env,'SKILLS_BROWSER_EVIDENCE':str(evidence/group),'SKILLS_BROWSER_CHROME':args.chrome,
                         'SKILLS_SELECTOR_SERVER':str(ROOT/'infra/page/tests/skills_exclusion_browser_server.py')}
            runner.group(group,[tools['node'] or 'node','infra/page/tests/'+script],needs=browser_need,timeout=300,env=browser_env)
        runner.group('reassessment',[python,'-B','-m','unittest','infra.batch.tests.test_reassess_stored','-v'],needs=pyneed)
        runner.group('release-contracts',[python,'-B','-m','unittest','discover','-s','infra/release/tests','-v'],needs=pyneed,env={**env,'GITHUB_OUTPUT':str(evidence/'github-output.txt')})
        bootstrap_ok = local and args.bootstrap_image in images
        try:
            if bootstrap_ok:
                check=subprocess.run([docker,'run','--rm','--pull=never','--network=none','--label',label,'--entrypoint','python',images[args.bootstrap_image],'-c',"import hashlib,importlib.metadata as m,json;print(json.dumps({'source':hashlib.sha256(open('/opt/bootstrap/bootstrap.py','rb').read()).hexdigest(),'boto3':m.version('boto3'),'psycopg':m.version('psycopg')}))"],text=True,capture_output=True,timeout=30)
                (evidence/'bootstrap-image.log').write_text(check.stdout+check.stderr)
                if check.returncode==0:
                    value=json.loads(check.stdout);pins=dict(re.findall(r'^([\w-]+)(?:\[[^]]+\])?==(.+)$',(ROOT/'infra/bootstrap/requirements.txt').read_text(),re.M))
                    bootstrap_ok=value['source']==hashlib.sha256((ROOT/'infra/bootstrap/bootstrap.py').read_bytes()).hexdigest() and all(value[k]==v for k,v in pins.items())
                else:bootstrap_ok=False
        except (OSError,ValueError,KeyError,subprocess.TimeoutExpired) as error:
            bootstrap_ok=False
            (evidence/'bootstrap-image.log').write_text(str(error)+'\n')
        runner.group('bootstrap',['bash','infra/bootstrap/test-local.sh'],needs=[(bootstrap_ok,'Existing bootstrap image must match bootstrap.py and declared dependency versions; no rebuild/install')],env={**env,'BOOTSTRAP_TEST_IMAGE':images.get(args.bootstrap_image,args.bootstrap_image)},timeout=600)
        runner.group('terraform-contracts',[python,'-B','-m','unittest','infra.terraform.tests.test_scheduler_pass_roles','infra.terraform.tests.test_stored_reassessment','-v'],needs=pyneed)
        runner.group('terraform-format',[tools['terraform'] or 'terraform','fmt','-check','-recursive','infra/terraform'],needs=[(tool_ready(tool_versions,'terraform'),'Terraform1.17.1 required')])
        providers=args.terraform_plugin_dir
        archive=args.session_archive
        tf_ready=bool(tool_ready(tool_versions,'terraform') and providers and providers.is_dir() and archive_status['valid'])
        try:
            if tf_ready:
                stage=evidence/'terraform-fixture';stage.mkdir()
                for name in before['files']:
                    if name.startswith('infra/') and (ROOT/name).is_file():
                        target=stage/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(ROOT/name,target)
                shutil.copy2(archive,stage/'infra/page/session/.session.zip')
                config=evidence/'terraform.rc';config.write_text('provider_installation { filesystem_mirror { path = '+json.dumps(str(providers.resolve()))+' } }\n')
                tf_env={**env,'TF_CLI_CONFIG_FILE':str(config),'TF_IN_AUTOMATION':'1'}
                init=runner.group('terraform-offline-init',[tools['terraform'],'init','-backend=false','-input=false','-lockfile=readonly','-no-color'],env=tf_env,cwd=stage/'infra/terraform',timeout=180)
                tf_ready=init['status']=='PASS'
        except (OSError,ValueError) as error:
            tf_ready=False
            (evidence/'terraform-preparation.log').write_text(str(error)+'\n')
        runner.group('terraform-validate',[tools['terraform'] or 'terraform','validate','-no-color'],needs=[(tf_ready,'Provide existing offline provider mirror and real Linux session archive; runner never downloads/packages dependencies')],env=tf_env if tf_ready else env,cwd=stage/'infra/terraform' if tf_ready else ROOT,timeout=120)
        try:source_whitespace(ROOT,before);runner.record('whitespace','PASS')
        except Exception as error:runner.record('whitespace','FAIL',str(error))
    except Exception as error:
        runner.record('runner-error','FAIL',str(error))
    finally:
        cleanup_ok=True
        try:
            if docker and local:
                with (evidence/'cleanup.log').open('w') as log:
                    for kind in ('container','network'):
                        cmd=[docker,'ps','-aq','--filter','label='+label] if kind=='container' else [docker,'network','ls','-q','--filter','label='+label]
                        result=subprocess.run(cmd,text=True,capture_output=True);log.write(result.stderr)
                        cleanup_ok &= result.returncode==0
                        ids=result.stdout.split()
                        if ids:
                            command=[docker,'rm','-f',*ids] if kind=='container' else [docker,'network','rm',*ids]
                            result=subprocess.run(command,text=True,stdout=log,stderr=log);cleanup_ok &= result.returncode==0
        except (OSError,subprocess.TimeoutExpired) as error:
            cleanup_ok=False
            (evidence/'cleanup.log').write_text(str(error)+'\n')
        runner.record('cleanup','PASS' if cleanup_ok else 'FAIL','Only resources labelled by this runner are removed; Testcontainers retains its own Ryuk cleanup')
        after=snapshot(ROOT);(evidence/'source-after.json').write_text(json.dumps(after,indent=2)+'\n')
        runner.record('preservation','PASS' if before==after else 'FAIL','No automatic source corrections/restoration')
        executed={row['group'] for row in runner.rows}
        for group in groups:
            if group not in executed:runner.record(group,'SKIPPED','Runner could not reach this required group')
        print('\nGROUP                            RESULT     EXIT   SECONDS')
        for row in runner.rows:print(f"{row['group']:<32} {row['status']:<10} {str(row['exit_code']):<6} {row['seconds']}")
        print('Evidence:',evidence)
    return 1 if runner.incomplete() else 0


if __name__ == '__main__':
    if sys.argv[1:] == ['--internal-sql-reverse']:
        raise SystemExit(reverse_sql())
    raise SystemExit(main())
