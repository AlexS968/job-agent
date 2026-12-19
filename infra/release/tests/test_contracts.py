import json
import collections
import copy
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from infra.release.core import *
from infra.release.bootstrap import policies, ROLES, SUBJECT
from infra.release.acl import contracts, query


def workflow(name):
    # JSON is a YAML 1.2 subset, parsed portably without a platform executable.
    return json.loads((Path('.github/workflows')/name).read_text())


class ContractTest(unittest.TestCase):
    def test_workflow_approval_order_and_disabled_default(self):
        w=workflow('production-release.yml')
        self.assertEqual(False,w['concurrency']['cancel-in-progress'])
        self.assertEqual('max',w['concurrency']['queue'])
        prep=w['jobs']['prepare'];deploy=w['jobs']['deploy']
        self.assertIn("RELEASE_AUTOMATION_ENABLED == 'true'",prep['if'])
        self.assertEqual('production',deploy['environment']);self.assertEqual(['prepare','compatibility'],deploy['needs'])
        self.assertIn("needs.compatibility.result == 'success'",deploy['if'])
        self.assertNotIn('id-token',w['jobs']['compatibility']['permissions'])
        self.assertIn('needs.prepare.outputs.revision',deploy['name'])
        steps=prep['steps'];resolve=next(i for i,s in enumerate(steps) if 'infra.release.resolve' in s.get('run',''))
        oidc=next(i for i,s in enumerate(steps) if 'configure-aws-credentials@' in s.get('uses',''))
        candidate=next(i for i,s in enumerate(steps) if s.get('with',{}).get('ref')=='${{ env.REVISION }}')
        self.assertLess(resolve,candidate);self.assertLess(candidate,oidc)
        self.assertFalse(any('apply' in s.get('run','') for s in steps))
        self.assertTrue(any('--manifest-hash "$MANIFEST_HASH" --plan-hash "$PLAN_HASH"' in s.get('run','') for s in deploy['steps']))
        for job in w['jobs'].values():
            for s in job['steps']:
                if 'uses' in s:self.assertRegex(s['uses'],r'@[a-f0-9]{40}$')

    def test_restore_is_routed_to_protected_job_and_never_prepare_writes(self):
        w=workflow('production-release.yml')
        self.assertIn('restore-request',w['on']['workflow_dispatch']['inputs']['action']['options'])
        self.assertEqual('production',w['jobs']['deploy']['environment'])
        self.assertEqual('${{ steps.prepare.outputs.deploy_action }}',w['jobs']['prepare']['outputs']['deploy_action'])
        self.assertEqual('${{ needs.prepare.outputs.deploy_action }}',w['jobs']['deploy']['env']['DEPLOY_ACTION'])
        self.assertTrue(any('controller "$DEPLOY_ACTION"' in s.get('run','') for s in w['jobs']['deploy']['steps']))
        from infra.release.controller import Controller
        from unittest.mock import Mock
        c=Controller.__new__(Controller);c.state={'phase':'deploying','approval':{'revision':'a'*40,'manifest_sha256':'m','plan_sha256':'p'}}
        c.verify_github=Mock();c.verify_environment=Mock();c.hydrate=Mock();c.outputs=Mock();c.restore=Mock();c.checkpoint=Mock()
        c.restore_request();c.restore.assert_not_called();c.checkpoint.assert_not_called()
        self.assertEqual('restore',c.outputs.call_args.args[0]['deploy_action'])

    def test_cleanup_includes_cancelled_or_skipped_compatibility_and_recovery_is_manual(self):
        w=workflow('production-release.yml')
        cleanup=w['jobs']['abandon_failed_compatibility']
        self.assertIn('always()',cleanup['if'])
        self.assertIn("needs.compatibility.result != 'success'",cleanup['if'])
        self.assertNotIn('!cancelled()',cleanup['if'])
        self.assertIn('accept-failed-request',w['on']['workflow_dispatch']['inputs']['action']['options'])
        self.assertEqual('production',w['jobs']['deploy']['environment'])

    def test_required_ci_not_removed_or_silently_skipped(self):
        ci = workflow('ci.yml')
        jobs = ci['jobs']
        self.assertEqual({'Build and test', 'Terraform validate', 'Sonar Quality Gate'}, CHECKS)
        names = collections.Counter(job['name'] for job in jobs.values())
        for name in CHECKS:
            self.assertEqual(1, names[name], name)
        producers = ('java', 'page', 'candidates', 'compatibility')
        self.assertEqual(4, len({jobs[key]['name'] for key in producers}))
        for key in producers:
            self.assertNotIn(jobs[key]['name'], CHECKS)
            self.assertNotIn('needs', jobs[key])
            self.assertNotIn('if', jobs[key])
            self.assertNotIn('continue-on-error', jobs[key])
            self.assertTrue(all('continue-on-error' not in step for step in jobs[key]['steps']))
            self.assertTrue(all('if' not in step for step in jobs[key]['steps'] if 'run' in step))
        self.assertEqual('Build and test', jobs['build']['name'])
        self.assertEqual({'push': {'branches': ['main']}, 'pull_request': {'branches': ['main']}}, ci['on'])
        self.assertNotIn('concurrency', ci)
        for key, job in jobs.items():
            self.assertEqual('ubuntu-24.04' if key == 'compatibility' else 'ubuntu-latest',job['runs-on'])

    def test_backend_compatibility_fetches_only_the_deployed_frontend_journey(self):
        for file in ('ci.yml', 'production-release.yml'):
            with self.subTest(file=file):
                job = workflow(file)['jobs']['compatibility']
                self.assertEqual({'contents':'read'}, job['permissions'])
                steps = job['steps']
                live = next(i for i,s in enumerate(steps) if s.get('id') == 'live')
                consumer = next(i for i,s in enumerate(steps) if s.get('with',{}).get('repository') == 'AlexS968/job-agent-frontend')
                browser = next(i for i,s in enumerate(steps) if s.get('name') == 'Run isolated connected browser check')
                self.assertLess(live,consumer)
                self.assertLess(consumer,browser)
                checkout = steps[consumer]['with']
                self.assertEqual('${{ steps.live.outputs.revision }}',checkout['ref'])
                self.assertEqual(False,checkout['persist-credentials'])
                self.assertEqual(0,checkout['fetch-depth'])
                self.assertIn('>> "$GITHUB_OUTPUT"\nrevision=$(cat "$RUNNER_TEMP/frontend/revision.txt")',steps[live]['run'])
                self.assertIn('rev-parse HEAD',steps[browser]['run'])
                self.assertIn('merge-base --is-ancestor "$FRONTEND_REVISION" refs/remotes/origin/main',steps[browser]['run'])
                self.assertIn('sudo unshare --net',steps[browser]['run'])
                self.assertIn('env -i',steps[browser]['run'])
                self.assertIn('--journey "$GITHUB_WORKSPACE/frontend-consumer/acceptance/probe_browser.cjs"',steps[browser]['run'])
                self.assertEqual('${{ steps.live.outputs.revision }}',steps[browser]['env']['FRONTEND_REVISION'])

    def test_ci_mandatory_commands_have_one_independent_owner(self):
        ci = workflow('ci.yml')
        commands = {
            'java': ['bash infra/release/ci-maven.sh -B clean verify'],
            'page': [
                'python3 -m pip install --only-binary=:all: --require-hashes -r infra/page/session/test-requirements.lock',
                'bash infra/page/session/test-session.sh',
                'python3 -m unittest infra.batch.tests.test_reassess_stored',
                "python3 -m unittest discover -s infra/page -p 'test_*.py' -v",
                'python3 -m unittest discover -s infra/release/tests -v'],
            'candidates': [
                'python3 -m infra.release.ci --output .release-ci',
                'docker buildx build --platform linux/amd64 --file infra/bootstrap/Dockerfile --tag job-agent-bootstrap:phase5b-local --load .',
                'bash infra/bootstrap/test-local.sh'],
            'terraform': ['python3 infra/page/session/package.py'],
        }
        for owner, expected in commands.items():
            for command in expected:
                locations = [key for key, job in ci['jobs'].items() for step in job['steps']
                             for _ in range(step.get('run', '').count(command))]
                expected_owners = {owner,'compatibility'} if command.startswith('python3 -m pip install') else {owner}
                self.assertEqual(expected_owners, set(locations), command)
        page_runs = [step['run'].strip() for step in ci['jobs']['page']['steps'] if 'run' in step]
        self.assertEqual(commands['page'], page_runs)
        candidate_runs = '\n'.join(step.get('run', '') for step in ci['jobs']['candidates']['steps'])
        self.assertNotIn('pip install', candidate_runs)
        candidate_steps = ci['jobs']['candidates']['steps']
        candidate_build = next(i for i, step in enumerate(candidate_steps) if step.get('run') == commands['candidates'][0])
        candidate_upload = next(i for i, step in enumerate(candidate_steps) if step.get('with', {}).get('name') == 'release-candidate-${{ github.sha }}')
        bootstrap = next(i for i, step in enumerate(candidate_steps) if commands['candidates'][1] in step.get('run', ''))
        self.assertLess(candidate_build, candidate_upload)
        self.assertLess(candidate_upload, bootstrap)
        self.assertEqual({'GH_TOKEN': '${{ github.token }}', 'RELEASE_BASELINE_SHA': '${{ vars.RELEASE_BASELINE_SHA }}',
                          'RELEASE_AUTHORITY_APPROVAL': '${{ vars.RELEASE_AUTHORITY_APPROVAL }}'},
                         candidate_steps[candidate_build]['env'])
        for key in ('page', 'candidates'):
            setup = [step for step in ci['jobs'][key]['steps'] if step.get('uses', '').startswith('actions/setup-python@')]
            self.assertEqual(1, len(setup))
            self.assertEqual({'python-version': '3.12'}, setup[0]['with'])
        java_setup = [step for step in ci['jobs']['java']['steps'] if step.get('uses', '').startswith('actions/setup-java@')]
        self.assertEqual(1, len(java_setup))
        self.assertEqual({'distribution': 'temurin', 'java-version': '21', 'cache': 'maven'}, java_setup[0]['with'])

    def test_ci_aggregate_always_requires_complete_producer_results(self):
        gate = workflow('ci.yml')['jobs']['build']
        self.assertEqual(['java', 'page', 'candidates','compatibility'], gate['needs'])
        self.assertEqual('always()', gate['if'])
        self.assertEqual({}, gate['permissions'])
        self.assertEqual(1, len(gate['steps']))
        step = gate['steps'][0]
        self.assertEqual('bash', step['shell'])
        self.assertEqual({'PRODUCER_RESULTS': '${{ toJSON(needs) }}'}, step['env'])
        self.assertNotIn('uses', step)
        self.assertNotIn('secrets.', json.dumps(gate))
        self.assertNotIn('./mvnw', step['run'])
        self.assertNotIn('docker ', step['run'])

    def test_ci_actual_aggregate_command_matrix(self):
        command = workflow('ci.yml')['jobs']['build']['steps'][0]['run']
        producers = ('java', 'page', 'candidates', 'compatibility')
        success = {key: {'result': 'success', 'outputs': {}} for key in producers}
        cases = [('all-success', json.dumps(success), True)]
        for key in producers:
            for status in ('failure', 'skipped', 'cancelled'):
                value = copy.deepcopy(success)
                value[key]['result'] = status
                cases.append((key + '-' + status, json.dumps(value), False))
            value = copy.deepcopy(success)
            del value[key]
            cases.append((key + '-missing', json.dumps(value), False))
            value = copy.deepcopy(success)
            del value[key]['result']
            cases.append((key + '-missing-result', json.dumps(value), False))
            value[key] = 'success'
            cases.append((key + '-malformed-object', json.dumps(value), False))
        for status in ('SUCCESS', ' success', 'success ', '', None, True, [], {}):
            value = copy.deepcopy(success)
            value['java']['result'] = status
            cases.append(('malformed-status-' + repr(status), json.dumps(value), False))
        value = copy.deepcopy(success)
        value['unexpected'] = {'result': 'success'}
        cases.append(('unexpected-producer', json.dumps(value), False))
        cases.extend((name, value, False) for name, value in (
            ('missing-environment', None), ('empty-environment', ''), ('invalid-json', '{'),
            ('array', '[]'), ('null', 'null'), ('boolean', 'true'), ('scalar', '1'),
            ('duplicate-producer', '{"java":{"result":"failure"},' + json.dumps(success)[1:]),
            ('duplicate-result', json.dumps(success).replace('"result": "success"', '"result":"failure","result":"success"', 1))))
        receipts = []
        for name, raw, expected in cases:
            with self.subTest(name=name):
                env = {'PATH': str(Path(sys.executable).parent) + os.pathsep + os.environ['PATH']}
                for key in ('TMPDIR', 'HOME', 'SYSTEMROOT'):
                    if key in os.environ:
                        env[key] = os.environ[key]
                if raw is not None:
                    env['PRODUCER_RESULTS'] = raw
                result = subprocess.run(['bash', '--noprofile', '--norc', '-e', '-o', 'pipefail', '-c', command],
                                        env=env, capture_output=True, text=True, timeout=5)
                self.assertEqual(0 if expected else 1, result.returncode, result.stdout + result.stderr)
                self.assertNotIn('Traceback', result.stderr)
                if expected:
                    self.assertEqual('All required producers succeeded', result.stdout.strip())
                else:
                    self.assertIn(result.stderr.strip(), ('Missing or malformed producer evidence',
                        'Incomplete or unexpected producer evidence', 'Every required producer must succeed'))
                receipts.append({'case': name, 'expected_success': expected, 'exit': result.returncode})
        if output := os.environ.get('CI_GATE_MATRIX_EVIDENCE'):
            Path(output).write_text(json.dumps(receipts, indent=2) + '\n')

    def test_ci_sonar_depends_only_on_java_and_current_run_artifact(self):
        ci = workflow('ci.yml')
        sonar = ci['jobs']['sonar']
        self.assertEqual('java', sonar['needs'])
        expected = ("github.event_name == 'push' || (github.event_name == 'pull_request' && "
                    "github.event.pull_request.head.repo.full_name == github.repository && "
                    "github.event.pull_request.user.type != 'Bot' && github.actor != 'dependabot[bot]')")
        self.assertEqual(expected, ' '.join(sonar['if'].split()))
        tested_ref = "${{ github.event_name == 'pull_request' && github.event.pull_request.head.sha || github.sha }}"
        for key in ('java', 'page', 'candidates', 'sonar'):
            checkout = [step for step in ci['jobs'][key]['steps'] if step.get('uses', '').startswith('actions/checkout@')]
            self.assertEqual(1, len(checkout))
            self.assertEqual({'ref': tested_ref, 'fetch-depth': 0}, checkout[0]['with'])
        downloads = [step for step in sonar['steps'] if step.get('uses', '').startswith('actions/download-artifact@')]
        self.assertEqual(1, len(downloads))
        self.assertEqual({'name': 'sonar-analysis-inputs', 'path': 'target'}, downloads[0]['with'])
        tested = next(step for step in sonar['steps'] if step.get('name') == 'Verify tested revision and analysis inputs')
        self.assertEqual({'EXPECTED_SHA': tested_ref}, tested['env'])
        self.assertEqual('test "$(git rev-parse HEAD)" = "$EXPECTED_SHA"\n'
                         'test -s target/site/jacoco/jacoco.xml\n'
                         'test -f target/classes/com/alexs/jobagent/JobAgentApplication.class\n'
                         'test -f target/test-classes/com/alexs/jobagent/ModuleBoundaryTest.class\n', tested['run'])
        upload = next(step for step in ci['jobs']['java']['steps'] if step.get('name') == 'Upload Sonar analysis inputs')
        self.assertEqual({'name': 'sonar-analysis-inputs',
            'path': 'target/classes/\ntarget/test-classes/\ntarget/site/jacoco/jacoco.xml\n',
            'if-no-files-found': 'error', 'retention-days': 1}, upload['with'])
        self.assertNotIn('if', upload)
        java_steps = ci['jobs']['java']['steps']
        built = next(i for i, step in enumerate(java_steps) if step.get('run') == 'bash infra/release/ci-maven.sh -B clean verify')
        verified = next(i for i, step in enumerate(java_steps) if step.get('name') == 'Verify analysis inputs')
        self.assertLess(built, verified)
        self.assertLess(verified, java_steps.index(upload))
        self.assertEqual('test -s target/site/jacoco/jacoco.xml\n'
                         'test -f target/classes/com/alexs/jobagent/JobAgentApplication.class\n'
                         'test -f target/test-classes/com/alexs/jobagent/ModuleBoundaryTest.class\n',java_steps[verified]['run'])
        scan = next(step for step in sonar['steps'] if step.get('name') == 'Analyze with SonarQube Cloud and wait for Quality Gate')
        self.assertEqual('${{ secrets.SONAR_TOKEN }}', scan['env']['SONAR_TOKEN'])
        for key, job in ci['jobs'].items():
            if key != 'sonar':
                self.assertNotIn('secrets.', json.dumps(job))

    def test_historical_and_parallel_ci_keep_exact_release_gates(self):
        run = {'workflow_id': CI_WORKFLOW_ID, 'path': CI_WORKFLOW_PATH, 'event': 'push',
               'head_branch': 'main', 'head_repository': {'id': REPO_ID},
               'conclusion': 'success', 'head_sha': 'a' * 40}
        historical = [{'name': name, 'conclusion': 'success'} for name in sorted(CHECKS)]
        producers = [{'name': name, 'conclusion': 'success'} for name in
                     ('Java build and tests', 'Page and SQL tests', 'Release candidates and bootstrap')]
        for jobs in (historical, historical + producers):
            validate_ci(run, jobs)
            for name in CHECKS:
                for status in ('failure', 'skipped', 'cancelled', None):
                    invalid = copy.deepcopy(jobs)
                    next(job for job in invalid if job['name'] == name)['conclusion'] = status
                    with self.subTest(name=name, status=status), self.assertRaises(ReleaseError):
                        validate_ci(run, invalid)
                with self.assertRaises(ReleaseError):
                    validate_ci(run, [job for job in jobs if job['name'] != name])
                with self.assertRaises(ReleaseError):
                    validate_ci(run, jobs + [{'name': name, 'conclusion': 'success'}])
            for change in ({'event': 'pull_request'}, {'conclusion': 'failure'}, {'conclusion': 'cancelled'},
                           {'head_branch': 'feature'}, {'head_repository': {'id': 0}}):
                with self.subTest(change=change), self.assertRaises(ReleaseError):
                    validate_ci(dict(run, **change), jobs)

    def test_workflow_only_delta_has_no_runtime_components(self):
        self.assertEqual([], components(['.github/workflows/ci.yml', 'infra/release/tests/test_contracts.py',
                                         'docs/CI_PARALLELIZATION_HANDOFF.md']))

    def test_terraform_ci_checks_the_committed_lock_readonly_before_validation(self):
        steps=workflow('ci.yml')['jobs']['terraform']['steps']
        initialized=next(i for i,s in enumerate(steps) if s.get('name')=='Initialize without backend')
        validated=next(i for i,s in enumerate(steps) if s.get('name')=='Validate without AWS credentials')
        self.assertIn('-backend=false',steps[initialized]['run'])
        self.assertIn('-input=false',steps[initialized]['run'])
        self.assertIn('-lockfile=readonly',steps[initialized]['run'])
        self.assertNotIn('-upgrade',steps[initialized]['run'])
        self.assertLess(initialized,validated)
        self.assertIn('terraform validate',steps[validated]['run'])
        self.assertIn('git diff --exit-code -- .terraform.lock.hcl',steps[validated]['run'])
        for stage in workflow('production-release.yml')['jobs'].values():
            for step in stage['steps']:
                self.assertNotIn('TF_PLUGIN_CACHE_MAY_BREAK_DEPENDENCY_LOCK_FILE',step.get('run',''))

    def test_ci_deployment_read_is_scoped_to_candidates(self):
        ci=workflow('ci.yml')
        self.assertEqual({'contents':'read'},ci['permissions'])
        self.assertEqual({'contents':'read','deployments':'read'},ci['jobs']['candidates']['permissions'])
        self.assertEqual({},ci['jobs']['build']['permissions'])
        for name in ('java','page','terraform','sonar'):
            self.assertEqual({'contents':'read'},ci['jobs'][name]['permissions'])

    def test_release_candidate_upload_includes_hidden_output_directory(self):
        steps=workflow('ci.yml')['jobs']['candidates']['steps']
        uploads=[s for s in steps if s.get('with',{}).get('name')=='release-candidate-${{ github.sha }}']
        self.assertEqual(1,len(uploads))
        upload=uploads[0]
        self.assertTrue(upload['uses'].startswith('actions/upload-artifact@'))
        self.assertEqual('.release-ci/*',upload['with']['path'])
        self.assertIs(True,upload['with']['include-hidden-files'])
        self.assertEqual('error',upload['with']['if-no-files-found'])
        self.assertTrue(any(s.get('run')=='python3 -m infra.release.ci --output .release-ci' for s in steps))
        self.assertEqual("github.event_name == 'push'",upload['if'])
        self.assertEqual(7,upload['with']['retention-days'])
        all_uploads=[step for job in workflow('ci.yml')['jobs'].values() for step in job['steps']
                     if step.get('uses','').startswith('actions/upload-artifact@')]
        self.assertEqual(3,len(all_uploads))
        for step in all_uploads:
            self.assertEqual('actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02',step['uses'])
        self.assertEqual(1,sum(step['with'].get('name')=='release-candidate-${{ github.sha }}' for step in all_uploads))
        session=next(step for step in all_uploads if step['with'].get('name')=='release-session-${{ github.sha }}')
        self.assertEqual("github.event_name == 'push'",session['if'])
        self.assertEqual({'name':'release-session-${{ github.sha }}','path':'infra/page/session/.session.zip',
            'include-hidden-files':True,'if-no-files-found':'error','retention-days':7},session['with'])


    def test_private_artifacts_never_uploaded_by_production_workflow(self):
        w=workflow('production-release.yml')
        self.assertFalse(any('upload-artifact' in s.get('uses','') for j in w['jobs'].values() for s in j['steps']))
        text=Path('infra/release/controller.py').read_text()
        self.assertNotIn('get_secret_value(',text)
        self.assertNotIn('put_parameter(',text)
        self.assertNotIn('terraform plan',text) # plan is only in prepare's argv, never deployment's shell.

    def test_native_paths_preserve_unchanged_lambda_identity(self):
        from infra.release.controller import Controller
        with tempfile.TemporaryDirectory() as d:
            # Test exact source choice without writing into the real Terraform tree.
            from unittest.mock import patch
            c=Controller.__new__(Controller);c.root=Path(d)/'artifacts';c.root.mkdir()
            for key in LAMBDAS:(c.root/(key+'.zip')).write_bytes(key.encode())
            import os
            before=os.getcwd()
            try:
                os.chdir(d);paths=c.stage_archives()
                self.assertEqual('./.telegram-worker.zip',paths['worker'])
                for key,path in paths.items():self.assertEqual(key.encode(),(Path('infra/terraform')/path).read_bytes())
            finally:os.chdir(before)

    def test_grants_are_exact_existing_protected_contracts(self):
        entries=contracts();q=query(entries)
        self.assertLess(len(q.encode()),64000)
        self.assertEqual(len(entries),len({e['grant'] for e in entries}))
        self.assertFalse(any('PUBLIC' in e['grant'] or 'ALL ' in e['grant'] or ';' in e['grant'] for e in entries))
        worker=[e for e in entries if e['grant'].endswith('TO job_agent_telegram_worker')]
        self.assertEqual(8,len(worker));self.assertTrue(all('EXECUTE ON FUNCTION' in e['grant'] for e in worker))

    def test_generated_iam_is_scoped_and_roles_cannot_change_own_authority(self):
        def resource(kind,name,attrs):return {'type':kind,'name':name,'mode':'managed','instances':[{'attributes':attrs}]}
        role=lambda name:'arn:aws:iam::'+ACCOUNT+':role/job-agent-p5a-'+name
        state={'resources':[resource('aws_iam_role',name,{'arn':role(name)}) for name in ('execution','task','batch_scheduler','gmail_scheduler')]+[
          resource('aws_ecs_task_definition','app',{'arn_without_revision':f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a','execution_role_arn':role('execution'),'task_role_arn':role('task')})]}
        config={'bucket':'private','backend':{'bucket':'backend','key':'state'},'mapping':'uuid','schedules':['batch','gmail'],'ecs_cluster':'cluster','cluster':'aurora','api_id':'api','cognito_pool_arn':'pool','migrator_secret':'secret'}
        generated=policies(config,state)
        for name,p in generated.items():
            deny=[x for x in p['Statement'] if x['Effect']=='Deny'][0]
            self.assertTrue(set(ROLES.values()) <= set(deny['Resource']))
            wildcard=[x for x in p['Statement'] if x['Effect']=='Allow' and x['Resource']==['*']]
            for x in wildcard:
                for action in x['Action']:
                    self.assertTrue(action.startswith(('ec2:Describe','rds:Describe','logs:Describe','cognito-idp:Describe')) or action in ('ecs:DeregisterTaskDefinition','ecs:DescribeTaskDefinition','ecs:ListTaskDefinitions','ecs:ListTasks','ecr:GetAuthorizationToken'),action)
        prep=json.dumps(generated['prepare'])
        for forbidden in ('rds-data:ExecuteStatement','secretsmanager:GetSecretValue','iam:PutRolePolicy','lambda:UpdateFunctionCode'):
            self.assertNotIn(forbidden,prep)
        deploy=generated['deploy']['Statement']
        writers=next(x for x in deploy if 'iam:PutRolePolicy' in x['Action'])
        self.assertEqual({role('batch_scheduler'),role('gmail_scheduler')},set(writers['Resource']))

    def test_plan_rejects_unrelated_image_and_unscoped_authority(self):
        config={'configuration':{'root_module':{'resources':[]}}}
        plan=config|{'resource_changes':[{'address':'aws_ecs_task_definition.app[0]','type':'aws_ecs_task_definition','mode':'managed','change':{'actions':['delete','create'],'after':{'container_definitions':'[{"image":"wrong"}]'}}}]}
        with self.assertRaisesRegex(ReleaseError,'UNRELATED_IMAGE'):plan_scope(plan,{'components':['worker']})
        plan['resource_changes'][0].update(address='aws_iam_role.release',type='aws_iam_role')
        with self.assertRaisesRegex(ReleaseError,'AUTHORITY_REVIEW'):plan_scope(plan,{'components':['infrastructure']})

    def test_managed_policy_documents_respect_real_aws_size_limits(self):
        from infra.release.bootstrap import policy_parts
        policy={'Version':'2012-10-17','Statement':[{'Effect':'Allow','Action':['s3:GetObject'],'Resource':['arn:aws:s3:::bucket/'+('a'*300)+str(i)]} for i in range(40)]}
        parts=policy_parts(policy)
        self.assertGreater(len(parts),1)
        self.assertTrue(all(len(encoded(part))<=6144 for part in parts))
        self.assertEqual(policy['Statement'],[s for part in parts for s in part['Statement']])


class TerraformRefreshReadTest(unittest.TestCase):
    def setUp(self):
        def resource(kind, name, arn):
            return {'mode': 'managed', 'type': kind, 'name': name,
                    'instances': [{'attributes': {'arn': arn}}]}
        self.targets = {
            'ec2:DescribeVpcAttribute': f'arn:aws:ec2:{REGION}:{ACCOUNT}:vpc/vpc-0123456789abcdef0',
            'rds:DescribeDBClusterParameterGroups': f'arn:aws:rds:{REGION}:{ACCOUNT}:cluster-pg:job-agent-p5a-pg17',
            'dynamodb:DescribeContinuousBackups': f'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/job-agent-p5a-page-sessions',
            'events:DescribeRule': f'arn:aws:events:{REGION}:{ACCOUNT}:rule/job-agent-p5a-batch-task-failed',
        }
        kinds = ('aws_vpc', 'aws_rds_cluster_parameter_group', 'aws_dynamodb_table', 'aws_cloudwatch_event_rule')
        self.state = {'resources': [resource(kind, 'fixture', arn)
                       for kind, arn in zip(kinds, self.targets.values())]}

    def test_exact_six_read_actions_and_resource_scopes(self):
        from infra.release.bootstrap import terraform_refresh_reads
        rules = terraform_refresh_reads(self.state)
        actions = {a for rule in rules for a in rule['Action']}
        self.assertEqual(set(self.targets) | {'rds:DescribeOrderableDBInstanceOptions',
                                            'logs:DescribeResourcePolicies'}, actions)
        self.assertEqual(5, len(rules))
        for rule in rules:
            self.assertEqual('Allow', rule['Effect'])
            self.assertEqual({'StringEquals': {'aws:RequestedRegion': REGION}}, rule['Condition'])
            for action in rule['Action']:
                self.assertEqual([self.targets[action]] if action in self.targets else ['*'], rule['Resource'])

    def test_both_release_roles_receive_the_same_read_delta(self):
        from infra.release.bootstrap import terraform_refresh_reads
        from unittest.mock import patch
        state = json.loads(json.dumps(self.state))
        state['resources'].append({'mode': 'managed', 'type': 'aws_iam_role', 'name': 'execution',
            'instances': [{'attributes': {'arn': f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-execution'}}]})
        config = {'bucket': 'private', 'backend': {'bucket': 'backend', 'key': 'state'},
                  'mapping': 'uuid', 'schedules': [], 'ecs_cluster': 'cluster', 'cluster': 'aurora',
                  'api_id': 'api', 'cognito_pool_arn': 'pool', 'migrator_secret': 'secret'}
        expected = terraform_refresh_reads(state)
        actual = policies(config, state)
        with patch('infra.release.bootstrap.terraform_refresh_reads', return_value=[]):
            previous = policies(config, state)
        for role in ('prepare', 'deploy'):
            delta = [rule for rule in actual[role]['Statement'] if rule not in previous[role]['Statement']]
            self.assertEqual(expected, delta)
            self.assertTrue(all(rule in actual[role]['Statement'] for rule in previous[role]['Statement']))

    def test_unrelated_or_wildcard_resource_is_rejected(self):
        from infra.release.bootstrap import terraform_refresh_reads
        for index in range(4):
            original = self.state['resources'][index]['instances'][0]['attributes']['arn']
            for replacement in (original.replace(ACCOUNT, '000000000000'),
                                original.replace(REGION, 'eu-west-1'), original + '*', ''):
                with self.subTest(index=index, arn=replacement):
                    state = json.loads(json.dumps(self.state))
                    state['resources'][index]['instances'][0]['attributes']['arn'] = replacement
                    with self.assertRaisesRegex(ReleaseError, 'TERRAFORM_REFRESH_RESOURCE_SCOPE'):
                        terraform_refresh_reads(state)

    def test_absent_resources_do_not_gain_wildcard_fallback(self):
        from infra.release.bootstrap import terraform_refresh_reads
        rules = terraform_refresh_reads({'resources': []})
        self.assertEqual(1, len(rules))
        self.assertEqual(['rds:DescribeOrderableDBInstanceOptions', 'logs:DescribeResourcePolicies'], rules[0]['Action'])

    def test_data_sources_are_not_used_as_managed_resource_authority(self):
        from infra.release.bootstrap import terraform_refresh_reads
        for resource in self.state['resources']:
            resource['mode'] = 'data'
        self.assertEqual(terraform_refresh_reads({'resources': []}), terraform_refresh_reads(self.state))


class ReleaseIamCompletenessTest(unittest.TestCase):
    def setUp(self):
        def resource(kind, name, arn):
            return {'mode': 'managed', 'type': kind, 'name': name,
                    'instances': [{'attributes': {'arn': arn}}]}
        self.pg = f'arn:aws:rds:{REGION}:{ACCOUNT}:cluster-pg:job-agent-p5a-pg17'
        self.rule = f'arn:aws:events:{REGION}:{ACCOUNT}:rule/job-agent-p5a-batch-task-failed'
        self.mapping = f'arn:aws:lambda:{REGION}:{ACCOUNT}:event-source-mapping:12345678-1234-1234-1234-123456789abc'
        self.cluster = f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch'
        self.functions = sorted(f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:job-agent-p5a-'+name
                                for name in ('page-session', 'telegram-ingress', 'telegram-worker', 'vacancies', 'vacancy-feedback'))
        self.state = {'resources': [resource('aws_rds_cluster_parameter_group', 'db', self.pg),
                      resource('aws_cloudwatch_event_rule', 'batch_task_failed', self.rule),
                      resource('aws_lambda_event_source_mapping', 'telegram_worker', self.mapping)] +
                      [resource('aws_lambda_function', str(index), arn) for index, arn in enumerate(self.functions)]}

    def test_G1_G10_exact_action_resource_pairs(self):
        from infra.release.bootstrap import terraform_release_read_amendment
        rules = terraform_release_read_amendment(self.state)
        actual = {(action, arn) for rule in rules for action in rule['Action'] for arn in rule['Resource']}
        expected = {
            ('ec2:DescribeSecurityGroupRules', '*'),  # G2
            ('rds:DescribeGlobalClusters', f'arn:aws:rds::{ACCOUNT}:global-cluster:*'),  # G7
            ('rds:DescribeDBClusterParameters', self.pg),  # G1
            ('rds:ListTagsForResource', self.pg),  # G6
            ('events:ListTagsForResource', self.rule),  # G4
            ('events:ListTargetsByRule', self.rule),  # G8
            ('lambda:ListTags', self.mapping),  # G9
        }
        expected |= {(action, arn) for arn in self.functions for action in
                     ('lambda:ListVersionsByFunction', 'lambda:GetFunctionCodeSigningConfig', 'lambda:ListTags')}  # G3/G5/G10
        self.assertEqual(expected, actual)
        self.assertEqual(6, len(rules))
        for rule in rules:
            self.assertEqual('Allow', rule['Effect'])
            self.assertEqual({'StringEquals': {'aws:RequestedRegion': REGION}}, rule['Condition'])
            if rule['Resource'] == ['*']:
                self.assertEqual(['ec2:DescribeSecurityGroupRules'], rule['Action'])

    def generated(self):
        state = json.loads(json.dumps(self.state))
        state['resources'].append({'mode': 'managed', 'type': 'aws_iam_role', 'name': 'execution',
            'instances': [{'attributes': {'arn': f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-execution'}}]})
        config = {'bucket': 'private', 'backend': {'bucket': 'backend', 'key': 'state'},
                  'mapping': self.mapping.rsplit(':', 1)[1], 'schedules': [], 'ecs_cluster': self.cluster,
                  'cluster': 'aurora', 'api_id': 'api', 'cognito_pool_arn': 'pool', 'migrator_secret': 'secret'}
        return policies(config, state)

    def test_G11_list_tasks_is_deploy_only_and_cluster_region_conditioned(self):
        generated = self.generated()
        for role in ('prepare', 'deploy'):
            rules = [r for r in generated[role]['Statement']
                     if r['Effect'] == 'Allow' and 'ecs:ListTasks' in r['Action'] and r['Resource'] == ['*']]
            self.assertEqual([] if role == 'prepare' else [{
                'Effect': 'Allow', 'Action': ['ecs:ListTasks'], 'Resource': ['*'],
                'Condition': {'ArnEquals': {'ecs:cluster': self.cluster},
                              'StringEquals': {'aws:RequestedRegion': REGION}}}], rules)

    def test_common_reads_reach_both_roles_without_tag_writes(self):
        from infra.release.bootstrap import terraform_release_read_amendment
        expected = terraform_release_read_amendment(self.state)
        for role, policy in self.generated().items():
            with self.subTest(role=role):
                self.assertTrue(all(rule in policy['Statement'] for rule in expected))
                for rule in policy['Statement']:
                    if rule['Effect'] == 'Allow':
                        self.assertNotIn('lambda:TagResource', rule['Action'])
                        self.assertNotIn('lambda:UntagResource', rule['Action'])
                deny = next(r for r in policy['Statement'] if r['Effect'] == 'Deny' and r['Action'] == ['iam:*'])
                self.assertTrue(set(ROLES.values()) <= set(deny['Resource']))

    def test_scoped_targets_reject_foreign_wildcard_missing_and_qualified_arns(self):
        from infra.release.bootstrap import terraform_release_read_amendment
        for index, resource in enumerate(self.state['resources']):
            original = resource['instances'][0]['attributes']['arn']
            invalid = (original.replace(ACCOUNT, '000000000000'), original.replace(REGION, 'eu-west-1'),
                       original + '*', original + ':version', '')
            for arn in invalid:
                with self.subTest(index=index, arn=arn):
                    state = json.loads(json.dumps(self.state))
                    state['resources'][index]['instances'][0]['attributes']['arn'] = arn
                    with self.assertRaisesRegex(ReleaseError, 'TERRAFORM_RELEASE_READ_RESOURCE_SCOPE'):
                        terraform_release_read_amendment(state)

    def test_absent_and_data_resources_do_not_widen_scoped_permissions(self):
        from infra.release.bootstrap import terraform_release_read_amendment
        empty = terraform_release_read_amendment({'resources': []})
        self.assertEqual(2, len(empty))
        for resource in self.state['resources']:
            resource['mode'] = 'data'
        self.assertEqual(empty, terraform_release_read_amendment(self.state))

    def test_duplicate_resources_do_not_duplicate_scoped_targets(self):
        from infra.release.bootstrap import terraform_release_read_amendment
        expected = terraform_release_read_amendment(self.state)
        self.state['resources'] += json.loads(json.dumps(self.state['resources']))
        self.assertEqual(expected, terraform_release_read_amendment(self.state))


class PrivateBucketRefreshTest(unittest.TestCase):
    def setUp(self):
        self.bucket = 'job-agent-p5a-private-synthetic123'
        self.arn = 'arn:aws:s3:::' + self.bucket
        self.state = {'resources': [{'mode': 'managed', 'type': 'aws_s3_bucket', 'name': 'private',
                      'instances': [{'attributes': {'arn': self.arn}}]}]}

    def test_exact_bucket_read_amendment_has_eight_actions_and_no_object_rights(self):
        from infra.release.bootstrap import terraform_bucket_refresh_reads
        rules = terraform_bucket_refresh_reads(self.state)
        self.assertEqual(2, len(rules))
        self.assertEqual({'s3:ListBucket', 's3:GetBucketCORS', 's3:GetBucketWebsite',
            's3:GetAccelerateConfiguration', 's3:GetBucketRequestPayment', 's3:GetBucketLogging',
            's3:GetReplicationConfiguration', 's3:GetBucketObjectLockConfiguration'},
            {a for rule in rules for a in rule['Action']})
        for rule in rules:
            self.assertEqual('Allow', rule['Effect'])
            self.assertEqual([self.arn], rule['Resource'])
            self.assertEqual({'StringEquals': {'aws:RequestedRegion': REGION}}, rule['Condition'])

    def test_head_bucket_permission_does_not_depend_on_prefix_context(self):
        from infra.release.bootstrap import terraform_bucket_refresh_reads
        rule = terraform_bucket_refresh_reads(self.state)[0]
        self.assertEqual(['s3:ListBucket'], rule['Action'])
        # HeadBucket has no s3:prefix context; this also permits listing key names.
        self.assertNotIn('s3:prefix', json.dumps(rule['Condition']))
        self.assertNotIn('s3:GetObject', rule['Action'])
        self.assertNotIn('s3:ListBucketVersions', rule['Action'])

    def test_only_one_existing_private_bucket_is_accepted(self):
        from infra.release.bootstrap import terraform_bucket_refresh_reads
        for arn in ('*', self.arn + '/*', self.arn + '*', '', 'arn:aws:s3:::unrelated-bucket',
                    'arn:aws:s3:::job-agent-p5a-private-123/objects'):
            with self.subTest(arn=arn):
                state = json.loads(json.dumps(self.state))
                state['resources'][0]['instances'][0]['attributes']['arn'] = arn
                with self.assertRaisesRegex(ReleaseError, 'PRIVATE_BUCKET_REFRESH_SCOPE'):
                    terraform_bucket_refresh_reads(state)
        self.state['resources'][0]['instances'].append({'attributes': {'arn': self.arn + '456'}})
        with self.assertRaisesRegex(ReleaseError, 'PRIVATE_BUCKET_REFRESH_SCOPE'):
            terraform_bucket_refresh_reads(self.state)

    def test_absent_data_or_other_bucket_does_not_gain_fallback(self):
        from infra.release.bootstrap import terraform_bucket_refresh_reads
        self.assertEqual([], terraform_bucket_refresh_reads({'resources': []}))
        for field, value in (('mode', 'data'), ('name', 'backend')):
            state = json.loads(json.dumps(self.state))
            state['resources'][0][field] = value
            self.assertEqual([], terraform_bucket_refresh_reads(state))

    def generated(self):
        state = json.loads(json.dumps(self.state))
        state['resources'].append({'mode': 'managed', 'type': 'aws_iam_role', 'name': 'execution',
            'instances': [{'attributes': {'arn': f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-execution'}}]})
        cfg = {'bucket': self.bucket, 'backend': {'bucket': 'backend', 'key': 'state'},
               'mapping': 'uuid', 'schedules': [], 'ecs_cluster': 'cluster', 'cluster': 'aurora',
               'api_id': 'api', 'cognito_pool_arn': 'pool', 'migrator_secret': 'secret'}
        return cfg, state

    def test_complete_provider_bucket_read_matrix_is_covered_for_both_roles(self):
        cfg, state = self.generated()
        required = {'s3:ListBucket', 's3:GetBucketPolicy', 's3:GetBucketAcl', 's3:GetBucketCORS',
                    's3:GetBucketWebsite', 's3:GetBucketVersioning', 's3:GetAccelerateConfiguration',
                    's3:GetBucketRequestPayment', 's3:GetBucketLogging', 's3:GetLifecycleConfiguration',
                    's3:GetReplicationConfiguration', 's3:GetEncryptionConfiguration',
                    's3:GetBucketObjectLockConfiguration', 's3:GetBucketLocation', 's3:GetBucketTagging'}
        for role, policy in policies(cfg, state).items():
            # Select bucket reads that do not require a list-prefix context.
            covered = {a for rule in policy['Statement'] if rule['Effect'] == 'Allow'
                       and self.arn in rule['Resource'] and 's3:prefix' not in json.dumps(rule.get('Condition', {}))
                       for a in rule['Action']}
            self.assertTrue(required <= covered, (role, required - covered))

    def test_existing_role_authority_is_unchanged_except_for_bucket_reads(self):
        from infra.release.bootstrap import terraform_bucket_refresh_reads
        from unittest.mock import patch
        cfg, state = self.generated()
        expected = terraform_bucket_refresh_reads(state)
        actual = policies(cfg, state)
        with patch('infra.release.bootstrap.terraform_bucket_refresh_reads', return_value=[]):
            previous = policies(cfg, state)
        for role in ('prepare', 'deploy'):
            self.assertEqual(expected, [rule for rule in actual[role]['Statement']
                                       if rule not in previous[role]['Statement']])
            self.assertTrue(all(rule in actual[role]['Statement'] for rule in previous[role]['Statement']))
