import json
from pathlib import Path
import subprocess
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
        self.assertEqual('production',deploy['environment']);self.assertEqual('prepare',deploy['needs'])
        self.assertIn('plan_sha256',deploy['name'])
        self.assertIn('needs.prepare.outputs.deploy_action',deploy['name'])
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

    def test_required_ci_not_removed_or_silently_skipped(self):
        ci=workflow('ci.yml')
        self.assertEqual(CHECKS,{j['name'] for j in ci['jobs'].values()})
        steps=ci['jobs']['build']['steps'];text='\n'.join(s.get('run','') for s in steps)
        for command in ('./mvnw -B clean verify','discover -s infra/page','test-session.sh','test-local.sh','infra.release.ci'):
            self.assertIn(command,text)
        self.assertIn('infra/page/session/package.py','\n'.join(s.get('run','') for s in ci['jobs']['terraform']['steps']))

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

    def test_ci_deployment_read_is_scoped_to_build(self):
        ci=workflow('ci.yml')
        self.assertEqual({'contents':'read'},ci['permissions'])
        self.assertEqual({'contents':'read','deployments':'read'},ci['jobs']['build']['permissions'])
        for name in ('terraform','sonar'):
            self.assertEqual({'contents':'read'},ci['jobs'][name]['permissions'])

    def test_release_candidate_upload_includes_hidden_output_directory(self):
        steps=workflow('ci.yml')['jobs']['build']['steps']
        uploads=[s for s in steps if s.get('with',{}).get('name')=='release-candidate-${{ github.sha }}']
        self.assertEqual(1,len(uploads))
        upload=uploads[0]
        self.assertTrue(upload['uses'].startswith('actions/upload-artifact@'))
        self.assertEqual('.release-ci/*',upload['with']['path'])
        self.assertIs(True,upload['with']['include-hidden-files'])
        self.assertEqual('error',upload['with']['if-no-files-found'])
        self.assertTrue(any(s.get('run')=='python3 -m infra.release.ci --output .release-ci' for s in steps))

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
