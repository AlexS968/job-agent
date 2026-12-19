"""Pure release identity, component and saved-plan contracts."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

ACCOUNT = '212857059160'
REGION = 'us-east-1'
REPOSITORY = 'AlexS968/job-agent'
REPO_ID = 1414298987
IMAGE_REPO = f'{ACCOUNT}.dkr.ecr.{REGION}.amazonaws.com/job-agent-p5a'
CI_WORKFLOW_ID = 381323526
CI_WORKFLOW_PATH = '.github/workflows/ci.yml'
CHECKS = {'Build and test', 'Terraform validate', 'Sonar Quality Gate'}
LAMBDAS = {
    'page': ('vacancy_page', 'job-agent-p5a-vacancies', 'infra/page/lambda',
             ('handler.py', 'frontend_static.py')),
    'session': ('page_session', 'job-agent-p5a-page-session', 'infra/page/session', ()),
    'worker': ('telegram_worker', 'job-agent-p5a-telegram-worker', 'infra/telegram',
               ('telegram_worker.py', 'telegram_shared.py', 'telegram_http.py', 'telegram_messages.py', 'telegram_browsing.py', 'telegram_decisions.py', 'telegram_digest.py')),
    'ingress': ('telegram_ingress', 'job-agent-p5a-telegram-ingress', 'infra/telegram',
                ('telegram_ingress.py', 'telegram_shared.py')),
}

class ReleaseError(RuntimeError):
    """Constant, public-safe failure code; never interpolate provider responses."""


def require(condition, code):
    if not condition:
        raise ReleaseError(code)


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, default=lambda v: v.isoformat()).encode()


def digest(value):
    return hashlib.sha256(value).hexdigest()


def sha(value):
    require(isinstance(value, str) and re.fullmatch('[0-9a-f]{40}', value), 'REVISION_INVALID')
    return value


def git(*args):
    r = subprocess.run(['git', *args], capture_output=True)
    require(r.returncode == 0, 'GIT_FAILED')
    return r.stdout.decode().strip()


def components(paths):
    """Paths include both sides of renames/deletions; unknown runtime paths include all."""
    result = set()
    for path in paths:
        if path.startswith(('docs/', 'src/test/', 'infra/release/', 'infra/page/contract/', '.github/', 'infra/terraform/tests/')) or path in ('AGENTS.md', 'CLAUDE.md', 'MASTER_PLAN.md', 'CAREER_EVIDENCE.md') or path.endswith('.md'):
            continue
        if path.startswith(('src/main/', '.mvn/', 'infra/certs/')) or path in ('Dockerfile', 'pom.xml', 'mvnw', 'mvnw.cmd', '.dockerignore'):
            result.add('java')
        elif path.startswith('infra/page/lambda/'):
            result.add('page')
        elif path.startswith('infra/page/session/'):
            result.add('session')
        elif path.startswith('infra/telegram/'):
            name = Path(path).name
            if name.startswith('test_') or name == 'telegram_operator.py':
                continue
            matched = {key for key, (_, _, _, names) in LAMBDAS.items() if name in names and key in ('worker', 'ingress')}
            result.update(matched or {'worker', 'ingress'})
        elif path in ('infra/page/prepare_reader.py','infra/page/prepare_feedback.py','infra/page/prepare_telegram_worker.py'):
            result.add('infrastructure')
        elif path.startswith('infra/terraform/'):
            result.add('infrastructure')
        elif path.startswith('infra/') and ('/test' in path or Path(path).name.startswith('test_')):
            continue
        else:
            result.update({'java', 'page', 'session', 'worker', 'ingress', 'infrastructure'})
    return sorted(result)


def changes(base, revision):
    sha(base); sha(revision)
    require(subprocess.run(['git', 'merge-base', '--is-ancestor', base, revision], capture_output=True).returncode == 0, 'OBSOLETE_OR_DIVERGENT_RELEASE')
    # --no-renames represents a rename as deletion plus addition, preserving dependencies.
    raw = subprocess.check_output(['git', 'diff', '--no-renames', '--name-only', '-z', base, revision])
    return components([p.decode() for p in raw.split(b'\0') if p])


def scheduler_templates_equal(base, revision):
    # Compare only the editable inline policies. Owner-installed boundary wiring
    # on the role in the same file does not change these policy templates.
    for file,name in [('scheduled_batch.tf','batch_scheduler'),('gmail_cutover.tf','gmail_scheduler')]:
        pattern=r'resource "aws_iam_role_policy" "'+name+r'" \{.*?(?=\nresource |\Z)'
        blocks=[]
        for ref in (base,revision):
            value=git('show',ref+':infra/terraform/'+file)
            matches=re.findall(pattern,value,re.S)
            require(len(matches)==1,'SCHEDULER_POLICY_TEMPLATE_UNAVAILABLE')
            blocks.append(matches[0].strip())
        if blocks[0]!=blocks[1]: return False
    return True


def validate_ci(run, jobs):
    require(run.get('workflow_id') == CI_WORKFLOW_ID and run.get('path') == CI_WORKFLOW_PATH, 'UNTRUSTED_CI_WORKFLOW')
    require(run.get('event') == 'push' and run.get('head_branch') == 'main' and
            run.get('head_repository', {}).get('id') == REPO_ID and
            run.get('conclusion') == 'success', 'UNTRUSTED_CI_RUN')
    sha(run.get('head_sha'))
    for name in CHECKS:
        matches = [j for j in jobs if j.get('name') == name]
        require(len(matches) == 1 and matches[0].get('conclusion') == 'success', 'CI_GATE_UNAVAILABLE')


def binding(manifest, plan_bytes):
    return {'revision': sha(manifest['revision']), 'manifest_sha256': digest(encoded(manifest)),
            'plan_sha256': digest(plan_bytes)}


def verify_binding(expected, manifest, plan_bytes):
    require(expected == binding(manifest, plan_bytes), 'APPROVAL_BINDING_MISMATCH')


def package(root, key, destination):
    _, _, directory, names = LAMBDAS[key]
    require(key != 'session', 'USE_SESSION_PACKAGER')
    with zipfile.ZipFile(destination, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in sorted(names):
            p = Path(root) / directory / name
            require(p.is_file() and not p.is_symlink(), 'ARCHIVE_SOURCE_MISSING')
            info = zipfile.ZipInfo(name, (2026, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            z.writestr(info, p.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)


def safe_extract(archive, destination):
    """Only flat, expected CI bundle files; no symlinks, traversal or executable hooks."""
    allowed = {'candidate.json', 'java-image.tar', 'page.zip', 'worker.zip', 'ingress.zip', 'session.zip'}
    with zipfile.ZipFile(archive) as z:
        require(len(z.namelist()) == len(set(z.namelist())), 'ARTIFACT_DUPLICATE')
        for info in z.infolist():
            require(info.filename in allowed and info.file_size < 2_000_000_000 and
                    (info.external_attr >> 16) & 0o170000 != 0o120000, 'ARTIFACT_PATH_INVALID')
        z.extractall(destination)


def plan_path(value, path):
    """Select a Terraform leaf, preserving unknown ancestors as fail-closed."""
    for key in path:
        if value is True:
            return True
        if isinstance(key, int):
            value = value[key] if isinstance(value, list) and len(value) > key else None
        else:
            value = value.get(key) if isinstance(value, dict) else None
    return value


def plan_unknown(value):
    if isinstance(value, dict): return any(plan_unknown(v) for v in value.values())
    if isinstance(value, list): return any(plan_unknown(v) for v in value)
    return value is True


def guard_cost_attributes(resource):
    """Routine releases may not silently change capacity or invocation controls."""
    paths = {
        'aws_ecs_task_definition': [('cpu',), ('memory',), ('ephemeral_storage',)],
        'aws_lambda_function': [('memory_size',), ('timeout',), ('reserved_concurrent_executions',), ('ephemeral_storage',)],
        'aws_lambda_event_source_mapping': [('batch_size',), ('scaling_config',)],
        'aws_scheduler_schedule': [('target', 0, 'ecs_parameters', 0, 'task_count'),
                                   ('target', 0, 'retry_policy'), ('target', 0, 'input')],
    }
    lambda_ceilings = {
        'vacancy_page': (128, 30), 'vacancy_feedback': (128, 30), 'page_session': (256, 30),
        'telegram_ingress': (128, 15), 'telegram_worker': (256, 60),
    }
    ecs_ceilings = {name: (1024, 2048) for name in ('stored_reassessment', 'sqs_producer',
                    'sqs_consumer', 'sqs_evaluation', 'batch_pipeline', 'migrate', 'app',
                    'gmail_cutover', 'linkedin_intake')}
    ecs_ceilings.update({'bootstrap': (256, 512), 'restore_verifier': (256, 512)})
    change = resource['change']
    for path in paths.get(resource['type'], []):
        before = plan_path(change.get('before') or {}, path)
        after = plan_path(change.get('after') or {}, path)
        known = not plan_unknown(plan_path(change.get('after_unknown', {}), path))
        limit = None
        if resource['type'] == 'aws_lambda_function' and resource.get('name') in lambda_ceilings:
            memory, timeout = lambda_ceilings[resource['name']]
            limit = {('memory_size',): memory, ('timeout',): timeout}.get(path)
        elif resource['type'] == 'aws_ecs_task_definition' and resource.get('name') in ecs_ceilings:
            cpu, memory = ecs_ceilings[resource['name']]
            limit = {('cpu',): cpu, ('memory',): memory}.get(path)
        proposed = int(after) if isinstance(after, str) and after.isdecimal() else after
        # Committed ceilings never exceed the currently reviewed resource settings.
        require(known and (before == after or (limit is not None and type(proposed) is int and 0 < proposed <= limit)),
                'COST_CONFIGURATION_REVIEW_REQUIRED')


PLAN_ALLOWED_TYPES = {'aws_ecs_task_definition', 'aws_lambda_function', 'aws_lambda_event_source_mapping',
                      'aws_scheduler_schedule', 'aws_iam_role_policy', 'aws_sqs_queue_policy'}


def plan_scope(plan, manifest):
    """No broad resource allowance: display every ordinary managed change for approval."""
    resources = plan['configuration']['root_module']['resources']
    by_name = {r['address']: r for r in resources}
    for address in ('aws_lambda_function.telegram_ingress', 'aws_lambda_event_source_mapping.telegram_worker'):
        if address in by_name:
            require('aws_lambda_function.telegram_worker' in by_name[address].get('depends_on', []), 'ORDERING_MISSING')
    summary = []
    for r in plan.get('resource_changes', []):
        importing = r['change'].get('importing')
        if importing is not None:
            require(r['address']=='aws_iam_role_policy.frontend_release_read[0]' and
                    importing.get('id')=='job-agent-p5a-vacancy-reader:frontend-delivery-bootstrap' and
                    r['change']['actions']==['no-op'], 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED')
        if r.get('mode') != 'managed' or r['change']['actions'] == ['no-op']:
            continue
        require(r['type'] in PLAN_ALLOWED_TYPES, 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED')
        if r['type']=='aws_sqs_queue_policy':
            require(r['address']=='aws_sqs_queue_policy.batch_launch_dlq[0]', 'QUEUE_POLICY_AUTHORITY_REVIEW_REQUIRED')
        if r['type']=='aws_iam_role_policy':
            require(r['address'] in ('aws_iam_role_policy.batch_scheduler[0]','aws_iam_role_policy.gmail_scheduler[0]'), 'IAM_AUTHORITY_REVIEW_REQUIRED')
        action = r['change']['actions']
        require('delete' not in action or (r['type'] == 'aws_ecs_task_definition' and set(action) == {'delete', 'create'}), 'DESTRUCTIVE_PLAN')
        before, after = r['change'].get('before') or {}, r['change'].get('after') or {}
        guard_cost_attributes(r)
        if r['type'] == 'aws_lambda_function':
            require(before.get('role') == after.get('role'), 'IAM_AUTHORITY_REVIEW_REQUIRED')
        if r['type'] == 'aws_ecs_task_definition':
            require(all(before.get(k)==after.get(k) for k in ('task_role_arn','execution_role_arn')),
                    'IAM_AUTHORITY_REVIEW_REQUIRED')
        if r['type'] == 'aws_ecs_task_definition':
            require('java' in manifest['components'], 'UNRELATED_IMAGE_REPLACEMENT')
            require(json.loads(after['container_definitions'])[0]['image'] == IMAGE_REPO + '@' + manifest['image_digest'], 'TASK_IMAGE_MISMATCH')
        if r['type'] == 'aws_scheduler_schedule':
            require(all(before.get(k) == after.get(k) for k in ('state', 'schedule_expression', 'schedule_expression_timezone', 'flexible_time_window')), 'SCHEDULE_POLICY_CHANGED')
        if r['type'] == 'aws_lambda_function':
            require(before.get('environment') == after.get('environment') or 'infrastructure' in manifest['components'], 'UNEXPECTED_ENVIRONMENT_CHANGE')
        # Never publish values, policies or sensitive flags in public summaries.
        summary.append({'address': r['address'], 'actions': action,
                        'permission_change': r['type'].startswith('aws_iam_') or r['type'].endswith('_policy')})
    return summary


def known_equal(expected, actual, unknown=False):
    """Compare planned known leaves; computed provider values are not authorization."""
    if unknown is True: return True
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(known_equal(v, actual.get(k), unknown.get(k, False) if isinstance(unknown, dict) else False) for k,v in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected)==len(actual) and all(known_equal(v, actual[i], unknown[i] if isinstance(unknown,list) and i<len(unknown) else False) for i,v in enumerate(expected))
    return expected == actual


def applied_plan_matches(plan, state):
    actual = {}
    for r in state['resources']:
        if r.get('mode') != 'managed': continue
        for i in r['instances']:
            address = r['type']+'.'+r['name']+(('['+json.dumps(i['index_key'])+']') if 'index_key' in i else '')
            actual[address] = i['attributes']
    for r in plan['resource_changes']:
        if r.get('mode') != 'managed': continue
        change = r['change']
        if not known_equal(change.get('after'), actual.get(r['address']), change.get('after_unknown', {})): return False
    return True


def policy_reference_contract(plan):
    """Validate the existing exact scheduler templates while task ARNs are computed."""
    values={r['address']:r['values'] for r in plan['planned_values']['root_module']['resources']}
    def arn(address):return values[address]['arn']
    expected={
      'aws_iam_role_policy.batch_scheduler[0]':{'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Action':['ecs:RunTask'],'Resource':'<task>','Condition':{'ArnEquals':{'ecs:cluster':arn('aws_ecs_cluster.batch')}}},
        {'Effect':'Allow','Action':['iam:PassRole'],'Resource':[arn('aws_iam_role.batch_execution[0]'),arn('aws_iam_role.batch_pipeline[0]')],'Condition':{'StringEquals':{'iam:PassedToService':'ecs-tasks.amazonaws.com'}}},
        {'Effect':'Allow','Action':['sqs:SendMessage'],'Resource':arn('aws_sqs_queue.batch_launch_dlq[0]')}]},
      'aws_iam_role_policy.gmail_scheduler[0]':{'Version':'2012-10-17','Statement':[
        {'Effect':'Allow','Action':['ecs:RunTask'],'Resource':'<task>','Condition':{'ArnEquals':{'ecs:cluster':arn('aws_ecs_cluster.batch')}}},
        {'Effect':'Allow','Action':['iam:PassRole'],'Resource':[arn('aws_iam_role.gmail_cutover_execution[0]'),arn('aws_iam_role.task')],'Condition':{'StringEquals':{'iam:PassedToService':'ecs-tasks.amazonaws.com'}}}]},
      'aws_sqs_queue_policy.batch_launch_dlq[0]':{'Version':'2012-10-17','Statement':[
        {'Sid':'AllowThisScheduleOnly','Effect':'Allow','Action':'sqs:SendMessage','Principal':{'Service':'scheduler.amazonaws.com'},'Resource':arn('aws_sqs_queue.batch_launch_dlq[0]'),'Condition':{'ArnEquals':{'aws:SourceArn':arn('aws_scheduler_schedule.batch[0]')},'StringEquals':{'aws:SourceAccount':ACCOUNT}}}]}}
    for r in plan['resource_changes']:
        if r['address'] not in expected or r['change']['actions']==['no-op']:continue
        before=json.loads(r['change']['before']['policy'])
        if r['address'].startswith('aws_iam_role_policy'):
            family='job-agent-p5a-batch-pipeline' if 'batch_scheduler' in r['address'] else 'job-agent-p5a-gmail-cutover'
            require(re.fullmatch(f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/'+family+r':[0-9]+',before['Statement'][0]['Resource']), 'POLICY_REFERENCE_SCOPE')
            before['Statement'][0]['Resource']='<task>'
        require(before==expected[r['address']], 'POLICY_PERMISSION_EXPANSION')
