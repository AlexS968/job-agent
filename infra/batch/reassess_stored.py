#!/usr/bin/env python3
"""One reviewed stored-reassessment task; no collection, implicit next chunk or launch retry."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
MODE = '--mode=evaluate-rules'
GROUP = 'stored-reassessment'
MAX_STATE = 65536
SUMMARY = re.compile(r'Stored reassessment: profile=(alex-de|alex-at), version=([A-Za-z0-9][A-Za-z0-9._-]{0,39}), '
    r'criteria=([0-9a-f]{64}), after_id=(\d+), limit=(\d+), deadline_seconds=(\d+), '
    r'examined=(\d+), created=(\d+), already_current=(\d+), last_vacancy_id=(\d+), more_available=(true|false)$')


class ReassessmentError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise ReassessmentError(message)


def bounded(low, high):
    def parse(value):
        if not re.fullmatch(r'[0-9]{1,19}', value) or not low <= int(value) <= high:
            raise argparse.ArgumentTypeError('Outside approved bounds')
        return int(value)
    return parse


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-account-id', required=True)
    parser.add_argument('--region', choices=['us-east-1'], default='us-east-1')
    parser.add_argument('--profile', choices=['alex-de', 'alex-at'], required=True)
    parser.add_argument('--after-id', type=bounded(0, 2**63-1), required=True)
    parser.add_argument('--limit', type=bounded(1, 500), required=True)
    parser.add_argument('--deadline-seconds', type=bounded(60, 600), required=True)
    parser.add_argument('--max-invocations', type=bounded(1, 10), required=True)
    parser.add_argument('--progress-file', type=Path, required=True)
    parser.add_argument('--next', action='store_true')
    args = parser.parse_args(argv)
    require(bool(re.fullmatch(r'[0-9]{12}', args.expected_account_id)), 'Expected account must be explicit')
    return args


class Progress:
    def __init__(self, path):
        self.path = path.absolute()

    @staticmethod
    def secure(fd):
        metadata = os.fstat(fd)
        require(stat.S_ISREG(metadata.st_mode) and metadata.st_uid == os.getuid()
                and not metadata.st_mode & 0o077 and metadata.st_nlink == 1, 'Progress/lock must be private and owned')
        require(metadata.st_size <= MAX_STATE, 'Progress exceeds bound')

    @contextmanager
    def locked(self):
        parent = self.path.parent
        parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        metadata = parent.lstat()
        require(stat.S_ISDIR(metadata.st_mode) and metadata.st_uid == os.getuid()
                and not metadata.st_mode & 0o077, 'Use a private owned progress directory')
        fd = os.open(str(self.path) + '.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            self.secure(fd)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise ReassessmentError('Another invocation owns this progress file') from None
            yield
        finally:
            os.close(fd)

    def load(self):
        try:
            fd = os.open(self.path, os.O_RDONLY | os.O_NOFOLLOW)
        except FileNotFoundError:
            return None
        try:
            self.secure(fd)
            with os.fdopen(fd, 'r', closefd=False) as source:
                value = json.load(source)
                require(isinstance(value,dict) and bool(value), 'Progress is not a valid state object')
                return value
        finally:
            os.close(fd)

    def save(self, value):
        if self.path.is_symlink():
            raise ReassessmentError('Progress path cannot be a symlink')
        payload = json.dumps(value, separators=(',', ':')).encode()
        require(len(payload) <= MAX_STATE, 'Progress exceeds bound')
        fd, temporary = tempfile.mkstemp(prefix='.reassessment-', dir=self.path.parent)
        try:
            with os.fdopen(fd, 'wb') as target:
                target.write(payload)
                target.flush()
                os.fsync(target.fileno())
            os.replace(temporary, self.path)
            directory = os.open(self.path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)


class Cli:
    def __init__(self, region):
        self.region = region

    @staticmethod
    def call(command):
        try:
            result = subprocess.run(command, cwd=ROOT, capture_output=True, text=True, timeout=20,
                env={**os.environ, "AWS_MAX_ATTEMPTS":"1", "AWS_RETRY_MODE":"standard",
                     "AWS_EC2_METADATA_DISABLED":"true", "AWS_CLI_AUTO_PROMPT":"off"})
        except (OSError, subprocess.TimeoutExpired):
            raise ReassessmentError('Operational command unavailable/uncertain; preserve progress and inspect') from None
        require(result.returncode == 0, 'Operational command failed; inspect safe metadata before retry')
        try:
            return json.loads(result.stdout)
        except (ValueError, TypeError):
            raise ReassessmentError('Operational metadata is invalid') from None

    def aws(self, service, operation, *args):
        return self.call(['aws', '--profile', 'job-agent', '--region', self.region, '--no-cli-pager',
            '--no-paginate', '--cli-connect-timeout', '5', '--cli-read-timeout', '10', '--output', 'json', service, operation, *args])

    def outputs(self):
        return {key: value['value'] for key, value in self.call(
            ['terraform', '-chdir=infra/terraform', 'output', '-json']).items()}


def command(plan, after, identity):
    result = [MODE, '--configured-profile='+plan['profile'], '--after-id='+str(after),
              '--limit='+str(plan['limit']), '--deadline-seconds='+str(plan['deadline'])]
    if identity:
        result += ['--expected-profile-version='+identity['version'], '--expected-criteria-hash='+identity['criteria']]
    return result


def definition_plan(args, outputs, definition):
    account, region = args.expected_account_id, args.region
    arn = outputs['stored_reassessment_task_definition_arn']
    require(bool(re.fullmatch(r'arn:aws:ecs:'+region+':'+account+r':task-definition/[A-Za-z0-9_-]+:\d+', arn)),
            'Task definition account/region is not reviewed')
    require(definition['taskDefinitionArn'] == arn and definition.get('status') == 'ACTIVE'
            and definition.get('networkMode') == 'awsvpc' and 'FARGATE' in definition.get('requiresCompatibilities', []),
            'Task definition is not the restricted active Fargate definition')
    require(definition.get('runtimePlatform') == {'cpuArchitecture':'X86_64', 'operatingSystemFamily':'LINUX'},
            'Unreviewed runtime platform')
    require(definition.get('executionRoleArn') == outputs['stored_reassessment_execution_role_arn']
            and definition.get('taskRoleArn') == outputs['stored_reassessment_task_role_arn'], 'Unreviewed task roles')
    require(all(definition.get(field,'').startswith('arn:aws:iam::'+account+':role/') for field in ('executionRoleArn','taskRoleArn')), 'Task role account mismatch')
    containers = definition['containerDefinitions']
    require(len(containers) == 1 and containers[0]['name'] == 'job-agent', 'Unexpected containers')
    container = containers[0]
    require(container.get('command') == [MODE] and not container.get('entryPoint')
            and not container.get('privileged') and not container.get('mountPoints'), 'Unexpected task entry point')
    require(bool(re.fullmatch(account+r'\.dkr\.ecr\.'+region+r'\.amazonaws\.com/[a-z0-9_./-]+@sha256:[0-9a-f]{64}', container['image'])),
            'An account/region-bound immutable image is required')
    env = {item['name']:item['value'] for item in container.get('environment', [])}
    expected = {'DB_URL', 'DB_USER', 'SPRING_PROFILES_ACTIVE', 'SPRING_DATASOURCE_HIKARI_CONNECTIONTIMEOUT',
                'SPRING_DATASOURCE_HIKARI_MAXIMUMPOOLSIZE', 'JOBAGENT_SQS_ENABLED', 'JOBAGENT_SCHEDULED_ENABLED',
                'JOBAGENT_GMAIL_CUTOVER', 'JOBAGENT_LINKEDIN_ENRICHMENT_ENABLED', 'JOBAGENT_DISCOVERY_ENABLED'}
    require(set(env) == expected and len(env) == len(container['environment'])
            and env['DB_USER'] == 'job_agent_app' and env['SPRING_PROFILES_ACTIVE'] == 'cloud-app'
            and 'sslmode=verify-full' in env['DB_URL']
            and all(env[name] == 'false' for name in expected if name.startswith('JOBAGENT_')),
            'Collection/provider settings must be absent or disabled')
    secret_values = {item['name']:item['valueFrom'] for item in container.get('secrets', [])}
    require(set(secret_values) == {'DB_PASSWORD','JOBAGENT_SCHEDULED_DE_PROFILE_JSON','JOBAGENT_SCHEDULED_AT_PROFILE_JSON'}
            and len(secret_values) == len(container['secrets'])
            and all(value.startswith('arn:aws:secretsmanager:'+region+':'+account+':secret:') for value in secret_values.values()),
            'Unexpected secret injection')
    logs = container['logConfiguration']
    require(logs['logDriver'] == 'awslogs' and logs['options']['awslogs-region'] == region, 'Unexpected log destination')
    require(bool(outputs['task_subnet_ids']) and bool(outputs['task_security_group_id']), 'Missing reviewed network')
    return {'account':account, 'region':region, 'operation':MODE, 'profile':args.profile, 'definition':arn,
            'image':container['image'], 'executionRole':definition['executionRoleArn'], 'taskRole':definition['taskRoleArn'],
            'cluster':outputs['ecs_cluster_name'], 'subnets':outputs['task_subnet_ids'], 'securityGroup':outputs['task_security_group_id'],
            'limit':args.limit, 'deadline':args.deadline_seconds, 'maxInvocations':args.max_invocations,
            'logGroup':logs['options']['awslogs-group'], 'logPrefix':logs['options']['awslogs-stream-prefix']}


def parse_summary(messages, plan, attempt, identity):
    matches = set()
    for message in messages:
        if 'Stored reassessment:' not in message:
            continue
        match = SUMMARY.search(message.strip())
        require(match is not None, 'Malformed reassessment summary')
        matches.add(match.groups())
    require(len(matches) == 1, 'Exactly one consistent task summary is required')
    profile, version, criteria, after, limit, deadline, examined, created, current, cursor, more = next(iter(matches))
    after, limit, deadline, examined, created, current, cursor = map(int, (after,limit,deadline,examined,created,current,cursor))
    require(profile == plan['profile'] and after == attempt['after'] and limit == plan['limit'] and deadline == plan['deadline'],
            'Summary does not belong to the reviewed task/profile/budget')
    require(0 <= created <= examined <= limit and current >= 0 and created+current == examined
            and cursor <= 2**63-1 and (cursor == after if examined == 0 else cursor >= after+examined)
            and (examined > 0 or more == 'false'), 'Inconsistent summary counts/cursor')
    result_identity = {'version':version, 'criteria':criteria}
    require(identity is None or identity == result_identity, 'Profile criteria changed between chunks')
    return {'identity':result_identity,'examined':examined,'created':created,'alreadyCurrent':current,
            'cursor':cursor,'moreAvailable':more == 'true'}


class Runner:
    def __init__(self, cli, progress, now=time.time, pause=time.sleep, monotonic=time.monotonic):
        self.cli, self.progress, self.now, self.pause, self.monotonic = cli, progress, now, pause, monotonic

    def tasks(self, plan, status):
        data = self.cli.aws('ecs','list-tasks','--cluster',plan['cluster'],'--family',plan['definition'].rsplit('/',1)[-1].split(':')[0],
                            '--desired-status',status,'--max-results','100')
        require(not data.get('nextToken'), 'Task inventory exceeds reconciliation bound')
        arns = data.get('taskArns', [])
        if not arns:
            return []
        data = self.cli.aws('ecs','describe-tasks','--cluster',plan['cluster'],'--tasks',*arns)
        require(not data.get('failures'), 'Task metadata unavailable')
        return data.get('tasks', [])

    def validate_task(self, task, state, attempt):
        plan = state['plan']
        expected = command(plan, attempt['after'], attempt['identity'])
        overrides = task.get('overrides',{}).get('containerOverrides',[])
        require(task.get('taskDefinitionArn') == plan['definition'] and task.get('startedBy') == attempt['token']
                and task.get('group') == GROUP and len(overrides) == 1 and overrides[0].get('name') == 'job-agent'
                and overrides[0].get('command') == expected, 'Tracked task identity/command mismatch')
        arn = task.get('taskArn','')
        require(arn.startswith('arn:aws:ecs:'+plan['region']+':'+plan['account']+':task/'), 'Task ARN mismatch')
        require(task.get('clusterArn') == 'arn:aws:ecs:'+plan['region']+':'+plan['account']+':cluster/'+plan['cluster'], 'Task cluster mismatch')

    def reconcile(self, state, attempt):
        plan = state['plan']
        candidates = [task for status in ('RUNNING','STOPPED') for task in self.tasks(plan,status)
                      if task.get('startedBy') == attempt['token']]
        require(len(candidates) == 1, 'Launch outcome unresolved/ambiguous; do not launch a replacement')
        self.validate_task(candidates[0],state,attempt)
        attempt['arn'] = candidates[0]['taskArn']
        self.progress.save(state)

    def wait(self, state, attempt):
        plan = state['plan']
        require(attempt['arn'].startswith('arn:aws:ecs:'+plan['region']+':'+plan['account']+':task/'), 'Tracked ARN account/region mismatch')
        stop_at = attempt['intent'] + plan['deadline'] + 180
        local_end = self.monotonic() + max(0, stop_at-self.now())
        stop_end = self.monotonic()+max(0, attempt['stopIntent']+90-self.now()) if 'stopIntent' in attempt else None
        while True:
            data = self.cli.aws('ecs','describe-tasks','--cluster',plan['cluster'],'--tasks',attempt['arn'])
            require(not data.get('failures') and len(data.get('tasks',[])) == 1, 'Tracked task unavailable; preserve progress')
            task = data['tasks'][0]
            self.validate_task(task,state,attempt)
            status = task.get('lastStatus')
            require(status in {'PROVISIONING','PENDING','ACTIVATING','RUNNING','DEACTIVATING','STOPPING','DEPROVISIONING','STOPPED'}, 'Unrecognized task state')
            print('Stored reassessment task: '+str(status),flush=True)
            if status == 'STOPPED':
                attempt['stopped'] = True
                containers = task.get('containers',[])
                require(len(containers) == 1 and containers[0]['name'] == 'job-agent', 'Stopped container identity mismatch')
                attempt['exitCode'] = containers[0].get('exitCode')
                self.progress.save(state)
                stopped_at = task.get('stoppedAt')
                require(isinstance(stopped_at,str), 'Stopped timestamp is unavailable')
                parsed = datetime.fromisoformat(stopped_at.replace('Z','+00:00'))
                require(parsed.tzinfo is not None, 'Stopped timestamp timezone is unavailable')
                stopped_at = parsed.timestamp()
                require('stopIntent' not in attempt and attempt['intent']-60 <= stopped_at <= stop_at, 'Task stopped after timeout; cursor is unconfirmed')
                require(attempt['exitCode'] == 0, 'Task exited nonzero/missing code; cursor is unconfirmed')
                return
            if 'stopIntent' in attempt:
                require(self.now() < attempt['stopIntent']+90 and self.monotonic() < stop_end, 'Stop remains unconfirmed; inspect task, never infer termination')
            elif self.now() >= stop_at or self.monotonic() >= local_end:
                attempt['stopIntent'] = self.now()
                stop_end = self.monotonic()+90
                self.progress.save(state)
                self.cli.aws('ecs','stop-task','--cluster',plan['cluster'],'--task',attempt['arn'],
                             '--reason','Bounded stored reassessment timeout')
            self.pause(5)

    def summary(self, state, attempt):
        plan = state['plan']
        stream = plan['logPrefix']+'/job-agent/'+attempt['arn'].rsplit('/',1)[-1]
        for poll in range(3):
            messages = []
            token = None
            for page in range(3):
                extra = ['--next-token',token] if token else []
                data = self.cli.aws('logs','filter-log-events','--log-group-name',plan['logGroup'],
                    '--log-stream-names',stream,'--filter-pattern','"Stored reassessment:"','--limit','20',*extra)
                messages += [item['message'] for item in data.get('events',[])]
                following = data.get('nextToken')
                if not following:
                    break
                require(following != token and page < 2, 'Summary log pagination exceeds bound')
                token = following
            if messages:
                return parse_summary(messages, plan, attempt, state['identity'])
            if poll < 2:
                self.pause(5)
        raise ReassessmentError('Exit zero without a verified summary; cursor remains unchanged')

    def run(self, args):
        require(self.cli.aws('sts','get-caller-identity').get('Account') == args.expected_account_id, 'Unexpected AWS account')
        outputs = self.cli.outputs()
        definition = self.cli.aws('ecs','describe-task-definition','--task-definition',outputs['stored_reassessment_task_definition_arn'])['taskDefinition']
        plan = definition_plan(args,outputs,definition)
        state = self.progress.load()
        if state is None:
            require(not args.next, 'No previous chunk exists')
            state = {'schema':1,'plan':plan,'initialCursor':args.after_id,'confirmedCursor':args.after_id,'identity':None,'attempts':[]}
        require(state.get('schema') == 1 and state.get('plan') == plan, 'Progress belongs to another identity/artifact/budget')
        attempts = state['attempts']
        require(len(attempts) <= plan['maxInvocations'], 'Progress exceeds invocation budget')
        latest = attempts[-1] if attempts else None
        if latest and args.after_id == latest['after']:
            if latest.get('confirmed'):
                print(json.dumps(latest['result'],sort_keys=True)); return
        elif latest:
            require(args.next and latest.get('confirmed') and latest['result']['moreAvailable']
                    and args.after_id == state['confirmedCursor'], 'Next chunk requires reviewed success, cursor and explicit --next')
            latest = None
        if latest is None:
            require(len(attempts) < plan['maxInvocations'], 'Invocation budget exhausted')
            require(not self.tasks(plan,'RUNNING'), 'Another reassessment task exists; reconcile before launching')
            latest = {'token':uuid.uuid4().hex,'after':args.after_id,'identity':state['identity'],'intent':self.now()}
            attempts.append(latest)
            self.progress.save(state)  # An uncertain launch consumes its attempt budget.
            network = {'awsvpcConfiguration':{'subnets':plan['subnets'],'securityGroups':[plan['securityGroup']],'assignPublicIp':'ENABLED'}}
            overrides = {'containerOverrides':[{'name':'job-agent','command':command(plan,latest['after'],latest['identity'])}]}
            data = self.cli.aws('ecs','run-task','--cluster',plan['cluster'],'--launch-type','FARGATE','--count','1',
                '--task-definition',plan['definition'],'--started-by',latest['token'],'--client-token',latest['token'],
                '--group',GROUP,'--network-configuration',json.dumps(network),'--overrides',json.dumps(overrides))
            require(not data.get('failures') and len(data.get('tasks',[])) == 1, 'Launch rejected/uncertain; preserve intent')
            latest['arn'] = data['tasks'][0]['taskArn']
            self.progress.save(state)
        if not latest.get('arn'):
            self.reconcile(state,latest)
        self.wait(state,latest)
        result = self.summary(state,latest)
        latest.update(confirmed=True,result=result)
        state.update(confirmedCursor=result['cursor'],identity=result['identity'])
        self.progress.save(state)
        print('Stored reassessment '+plan['profile']+': '+json.dumps(result,sort_keys=True),flush=True)


def main(argv=None):
    args = arguments(argv)
    progress = Progress(args.progress_file)
    # One operator host/account/region at a time. This is not a distributed lock.
    gate = Progress(Path(tempfile.gettempdir()) / ('job-agent-reassessment-'+str(os.getuid()))
                    / (args.expected_account_id+'-'+args.region))
    with gate.locked(), progress.locked():
        Runner(Cli(args.region),progress).run(args)


if __name__ == '__main__':
    try:
        main()
    except (ReassessmentError, OSError, ValueError, KeyError, KeyboardInterrupt):
        raise SystemExit('Stored reassessment not confirmed; preserve progress and inspect safe task evidence') from None
