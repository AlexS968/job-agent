"""Render exact one-time owner setup. Applying it is separate from application delivery."""
import argparse
import base64
import copy
import json
import os
import re
from pathlib import Path
import subprocess
import boto3
from botocore.exceptions import ClientError
from .core import *
from .store import Store

SUBJECT = 'repo:AlexS968@61356947/job-agent@1414298987'
PROVIDER = f'arn:aws:iam::{ACCOUNT}:oidc-provider/token.actions.githubusercontent.com'
ROLES = {key:f'arn:aws:iam::{ACCOUNT}:role/job-agent-release-{key}' for key in ('prepare','deploy')}


def statement(actions, resources, condition=None, effect='Allow'):
    value={'Effect':effect,'Action':actions,'Resource':resources}
    if condition: value['Condition']=condition
    return value



def terraform_refresh_reads(state):
    """Six missing Terraform refresh reads; no runtime or authority mutations.

    AWS does not support resource-level scope for the two regional list APIs.
    Other reads use exact existing resource ARNs from reviewed Terraform state.
    """
    region = {'StringEquals': {'aws:RequestedRegion': REGION}}
    result = [statement(['rds:DescribeOrderableDBInstanceOptions',
                         'logs:DescribeResourcePolicies'], ['*'], region)]
    scopes = (
        ('aws_vpc', 'ec2:DescribeVpcAttribute',
         rf'arn:aws:ec2:{REGION}:{ACCOUNT}:vpc/vpc-[0-9a-f]+'),
        ('aws_rds_cluster_parameter_group', 'rds:DescribeDBClusterParameterGroups',
         rf'arn:aws:rds:{REGION}:{ACCOUNT}:cluster-pg:job-agent-p5a-[A-Za-z0-9-]+'),
        ('aws_dynamodb_table', 'dynamodb:DescribeContinuousBackups',
         rf'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/job-agent-p5a-[A-Za-z0-9_.-]+'),
        ('aws_cloudwatch_event_rule', 'events:DescribeRule',
         rf'arn:aws:events:{REGION}:{ACCOUNT}:rule/job-agent-p5a-[A-Za-z0-9_.-]+'),
    )
    for kind, action, pattern in scopes:
        targets = sorted({i['attributes'].get('arn', '')
                          for resource in state['resources']
                          if resource.get('mode') == 'managed' and resource['type'] == kind
                          for i in resource['instances']})
        require(all(re.fullmatch(pattern, arn) for arn in targets),
                'TERRAFORM_REFRESH_RESOURCE_SCOPE')
        if targets:
            result.append(statement([action], targets, region))
    return result



def terraform_release_read_amendment(state):
    """Audited G1-G10 reads beyond the installed six-read amendment.

    Source-confirmed reads are included before their preceding calls succeed.
    Tags are read to prevent a false tag-change plan; no tag writes are granted.
    """
    region = {'StringEquals': {'aws:RequestedRegion': REGION}}
    result = [
        statement(['ec2:DescribeSecurityGroupRules'], ['*'], region),
        statement(['rds:DescribeGlobalClusters'],
                  [f'arn:aws:rds::{ACCOUNT}:global-cluster:*'], region),
    ]
    scopes = (
        ('aws_rds_cluster_parameter_group',
         ['rds:DescribeDBClusterParameters', 'rds:ListTagsForResource'],
         rf'arn:aws:rds:{REGION}:{ACCOUNT}:cluster-pg:job-agent-p5a-[A-Za-z0-9-]+'),
        ('aws_cloudwatch_event_rule',
         ['events:ListTagsForResource', 'events:ListTargetsByRule'],
         rf'arn:aws:events:{REGION}:{ACCOUNT}:rule/job-agent-p5a-[A-Za-z0-9_.-]+'),
        ('aws_lambda_function',
         ['lambda:ListVersionsByFunction', 'lambda:GetFunctionCodeSigningConfig', 'lambda:ListTags'],
         rf'arn:aws:lambda:{REGION}:{ACCOUNT}:function:job-agent-p5a-[A-Za-z0-9_-]+'),
        ('aws_lambda_event_source_mapping', ['lambda:ListTags'],
         rf'arn:aws:lambda:{REGION}:{ACCOUNT}:event-source-mapping:'
         r'[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}'),
    )
    for kind, actions, pattern in scopes:
        targets = sorted({i['attributes'].get('arn', '')
                          for resource in state['resources']
                          if resource.get('mode') == 'managed' and resource['type'] == kind
                          for i in resource['instances']})
        require(all(re.fullmatch(pattern, arn) for arn in targets),
                'TERRAFORM_RELEASE_READ_RESOURCE_SCOPE')
        if targets:
            result.append(statement(actions, targets, region))
    return result



def terraform_bucket_refresh_reads(state):
    """Complete the existing private bucket's v6.71.0 refresh reads.

    HeadBucket and object-key listings share s3:ListBucket. This intentionally
    permits key-name listing of this one bucket, not object-content reads.
    Existing release-prefix object permissions and all storage writes are unchanged.
    """
    buckets = sorted({i['attributes'].get('arn', '')
                      for resource in state['resources']
                      if resource.get('mode') == 'managed'
                      and resource['type'] == 'aws_s3_bucket'
                      and resource['name'] == 'private'
                      for i in resource['instances']})
    require(all(re.fullmatch(r'arn:aws:s3:::job-agent-p5a-private-[a-z0-9]+', arn)
                for arn in buckets), 'PRIVATE_BUCKET_REFRESH_SCOPE')
    require(len(buckets) <= 1, 'PRIVATE_BUCKET_REFRESH_SCOPE')
    if not buckets:
        return []
    region = {'StringEquals': {'aws:RequestedRegion': REGION}}
    return [
        statement(['s3:ListBucket'], buckets, region),
        statement(['s3:GetBucketCORS', 's3:GetBucketWebsite',
                   's3:GetAccelerateConfiguration', 's3:GetBucketRequestPayment',
                   's3:GetBucketLogging', 's3:GetReplicationConfiguration',
                   's3:GetBucketObjectLockConfiguration'], buckets, region),
    ]


JOBS_HOST = 'jobs.alexsablin.dev'
DOMAIN_SCOPE_ERROR = 'CUSTOM_DOMAIN_SCOPE_INVALID'


def _domain_resources(state):
    kinds = {'aws_acm_certificate', 'aws_acm_certificate_validation',
             'aws_apigatewayv2_domain_name', 'aws_apigatewayv2_api_mapping'}
    result = {}
    for resource in state['resources']:
        kind = resource['type']
        if resource.get('mode') != 'managed' or kind not in kinds or resource['name'] != 'jobs':
            continue
        instances = resource['instances']
        if not instances:
            continue
        require(not resource.get('module') and kind not in result and len(instances) == 1,
                DOMAIN_SCOPE_ERROR)
        instance = instances[0]
        require(instance.get('index_key') == 0 and not instance.get('deposed'), DOMAIN_SCOPE_ERROR)
        require(instance.get('status') in (None, 'ready'), DOMAIN_SCOPE_ERROR)
        result[kind] = instance['attributes']
    require(not result or result.keys() == kinds, DOMAIN_SCOPE_ERROR)
    return result


def custom_domain_reads(state, api_id):
    """Render only after the owner has installed and reconciled the root mapping."""
    resources = _domain_resources(state)
    if not resources:
        return []
    certificate = resources['aws_acm_certificate']
    validation = resources['aws_acm_certificate_validation']
    domain = resources['aws_apigatewayv2_domain_name']
    mapping = resources['aws_apigatewayv2_api_mapping']
    require(all(item.get('domain_name') == JOBS_HOST for item in (certificate, domain, mapping)),
            DOMAIN_SCOPE_ERROR)
    prefix = f'arn:aws:acm:{REGION}:{ACCOUNT}:certificate/'
    arn = certificate['arn']
    require(re.fullmatch(re.escape(prefix) + r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', arn),
            DOMAIN_SCOPE_ERROR)
    require(validation['certificate_arn'] == arn and
            [item['certificate_arn'] for item in domain['domain_name_configuration']] == [arn],
            DOMAIN_SCOPE_ERROR)
    require(mapping['api_id'] == api_id and mapping['stage'] == '$default'
            and not mapping.get('api_mapping_key'), DOMAIN_SCOPE_ERROR)
    mapping_id = mapping['id']
    require(re.fullmatch('[a-z0-9]{1,32}', mapping_id), DOMAIN_SCOPE_ERROR)
    path = f'arn:aws:apigateway:{REGION}::/domainnames/{JOBS_HOST}'
    region = {'StringEquals': {'aws:RequestedRegion': REGION}}
    return [
        statement(['acm:DescribeCertificate', 'acm:ListTagsForCertificate'], [arn], region),
        statement(['apigateway:GET'], [path, f'{path}/apimappings/{mapping_id}'], region),
    ]


def custom_domain_policy(state, api_id):
    """Standalone installation document. Serialize with core.encoded before hashing."""
    try:
        require(isinstance(api_id, str) and re.fullmatch('[a-z0-9]{10}', api_id), DOMAIN_SCOPE_ERROR)
        statements = custom_domain_reads(state, api_id)
    except (KeyError, TypeError, AttributeError):
        raise ReleaseError(DOMAIN_SCOPE_ERROR) from None
    require(statements, DOMAIN_SCOPE_ERROR)
    return {'Version': '2012-10-17', 'Statement': statements}


def policies(config, state):
    """Existing resource scope is derived from reviewed Terraform state, never '*'."""
    resources={}
    for r in state['resources']:
        if r.get('mode')=='managed':
            for i in r['instances']:
                resources[(r['type'],r['name'])]=i['attributes']
    def arn(kind,name):return resources[(kind,name)]['arn']
    runtime_roles=[v['arn'] for (kind,name),v in resources.items() if kind=='aws_iam_role']
    require(runtime_roles and all(a.startswith(f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-') for a in runtime_roles), 'RUNTIME_ROLE_SCOPE')
    bucket=config['bucket'];backend=config['backend']['bucket'];key=config['backend']['key']
    common=[
      statement(['s3:ListBucket','s3:ListBucketVersions'],[f'arn:aws:s3:::{bucket}'],{'StringLike':{'s3:prefix':['release/*']}}),
      statement(['s3:GetObject'],[f'arn:aws:s3:::{bucket}/release/*']),
      statement(['s3:PutObject','s3:DeleteObject','s3:PutObjectTagging','s3:PutObjectVersionTagging'],[f'arn:aws:s3:::{bucket}/release/runs/*',f'arn:aws:s3:::{bucket}/release/active.json']),
      statement(['s3:ListBucket'],[f'arn:aws:s3:::{backend}'],{'StringLike':{'s3:prefix':[key,key+'.tflock','env:/']}}),
      statement(['s3:GetObject'],[f'arn:aws:s3:::{backend}/{key}']),
      statement(['s3:GetObject','s3:PutObject','s3:DeleteObject'],[f'arn:aws:s3:::{backend}/{key}.tflock']),
      statement(['s3:GetBucketLocation','s3:GetBucketAcl','s3:GetBucketTagging','s3:GetBucketVersioning','s3:GetBucketPolicy','s3:GetBucketPublicAccessBlock','s3:GetEncryptionConfiguration','s3:GetLifecycleConfiguration','s3:GetBucketOwnershipControls'],[f'arn:aws:s3:::{bucket}',f'arn:aws:s3:::{backend}']),
      statement(['iam:GetRole','iam:GetRolePolicy','iam:ListRolePolicies','iam:ListAttachedRolePolicies'],runtime_roles),
      statement(['lambda:GetFunction','lambda:GetFunctionConfiguration','lambda:GetFunctionConcurrency','lambda:GetPolicy'],[f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:job-agent-p5a-*']),
      statement(['lambda:GetEventSourceMapping'],[f'arn:aws:lambda:{REGION}:{ACCOUNT}:event-source-mapping:{config["mapping"]}']),
      statement(['scheduler:GetSchedule'],[f'arn:aws:scheduler:{REGION}:{ACCOUNT}:schedule/default/{n}' for n in config['schedules']]),
      statement(['ecs:DescribeTaskDefinition'],['*']),
      statement(['ecs:DescribeClusters'],[config['ecs_cluster']]),
      statement(['ecs:ListTaskDefinitions'],['*']),
      statement(['ecs:ListTasks','ecs:DescribeTasks'],[f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/*',config['ecs_cluster']]),
      statement(['sqs:GetQueueAttributes','sqs:GetQueueUrl','sqs:ListQueueTags'],[f'arn:aws:sqs:{REGION}:{ACCOUNT}:job-agent-p5a-*']),
      statement(['dynamodb:DescribeTable','dynamodb:DescribeTimeToLive','dynamodb:ListTagsOfResource'],[f'arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/job-agent-p5a-*']),
      statement(['ecr:DescribeRepositories','ecr:DescribeImages','ecr:BatchGetImage','ecr:GetLifecyclePolicy','ecr:ListTagsForResource'],[f'arn:aws:ecr:{REGION}:{ACCOUNT}:repository/job-agent-p5a']),
      statement(['ec2:DescribeVpcs','ec2:DescribeSubnets','ec2:DescribeSecurityGroups','ec2:DescribeRouteTables','ec2:DescribeInternetGateways','ec2:DescribeAvailabilityZones','logs:DescribeLogGroups'],['*']),
      statement(['rds:DescribeDBClusters','rds:ListTagsForResource'],[config['cluster']]),
      statement(['logs:ListTagsForResource'],[f'arn:aws:logs:{REGION}:{ACCOUNT}:log-group:/aws/*/job-agent-p5a-*']),
      statement(['apigateway:GET'],[f'arn:aws:apigateway:{REGION}::/apis/{config["api_id"]}',f'arn:aws:apigateway:{REGION}::/apis/{config["api_id"]}/*']),
      statement(['cognito-idp:DescribeUserPool','cognito-idp:DescribeUserPoolClient','cognito-idp:GetGroup','cognito-idp:GetUserPoolMfaConfig'],[config['cognito_pool_arn']]),
      statement(['cognito-idp:DescribeUserPoolDomain'],['*']),
      statement(['iam:*'],list(ROLES.values())+[PROVIDER,f'arn:aws:iam::{ACCOUNT}:policy/job-agent-release-*'],effect='Deny'),
    ]
    for kind,actions in (
        ('aws_rds_cluster_instance',['rds:DescribeDBInstances','rds:ListTagsForResource']),
        ('aws_db_subnet_group',['rds:DescribeDBSubnetGroups','rds:ListTagsForResource']),
        ('aws_cloudwatch_metric_alarm',['cloudwatch:DescribeAlarms','cloudwatch:ListTagsForResource'])):
        targets=[v['arn'] for (t,n),v in resources.items() if t==kind]
        if targets:common.append(statement(actions,targets))
    groups=[v['arn'].removesuffix(':*') for (t,n),v in resources.items() if t=='aws_cloudwatch_log_group']
    for rule in common:
        if 'logs:ListTagsForResource' in rule['Action'] and groups:
            rule['Resource']=groups+[g+':*' for g in groups]
    common.append(statement(['scheduler:ListTagsForResource'],[f'arn:aws:scheduler:{REGION}:{ACCOUNT}:schedule/default/{n}' for n in config['schedules']]))
    common.append(statement(['cognito-idp:ListTagsForResource'],[config['cognito_pool_arn']]))
    common.extend(terraform_refresh_reads(state))
    common.extend(terraform_release_read_amendment(state))
    common.extend(terraform_bucket_refresh_reads(state))
    common.extend(custom_domain_reads(state, config["api_id"]))
    task_families=sorted({v['arn_without_revision']+':*' for (kind,name),v in resources.items() if kind=='aws_ecs_task_definition'})
    ecs_roles=sorted({v[k] for (kind,name),v in resources.items() if kind=='aws_ecs_task_definition' for k in ('execution_role_arn','task_role_arn') if v.get(k)})
    scheduler_roles=[v['arn'] for (kind,name),v in resources.items() if kind=='aws_iam_role' and name in ('batch_scheduler','gmail_scheduler')]
    common.append(statement(['iam:PutRolePermissionsBoundary','iam:DeleteRolePermissionsBoundary','iam:UpdateAssumeRolePolicy','iam:DeleteRole'],scheduler_roles,effect='Deny'))
    common.append(statement(['ecs:ListTagsForResource'],task_families+[config['ecs_cluster']]))
    prepare=common+[
      statement(['ecr:GetAuthorizationToken'],['*']),
      statement(['ecr:BatchCheckLayerAvailability','ecr:InitiateLayerUpload','ecr:UploadLayerPart','ecr:CompleteLayerUpload','ecr:PutImage'],[f'arn:aws:ecr:{REGION}:{ACCOUNT}:repository/job-agent-p5a'])]
    deploy=common+[
      statement(['s3:PutObject'],[f'arn:aws:s3:::{bucket}/release/last.json',f'arn:aws:s3:::{bucket}/release/previous.json']),
      statement(['s3:PutObjectTagging','s3:PutObjectVersionTagging'],[f'arn:aws:s3:::{bucket}/release/baseline/*']),
      statement(['s3:PutObject'],[f'arn:aws:s3:::{backend}/{key}']),
      statement(['lambda:UpdateFunctionCode','lambda:UpdateFunctionConfiguration','lambda:PutFunctionConcurrency','lambda:DeleteFunctionConcurrency'],[f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:job-agent-p5a-*']),
      statement(['lambda:UpdateEventSourceMapping'],[f'arn:aws:lambda:{REGION}:{ACCOUNT}:event-source-mapping:{config["mapping"]}']),
      statement(['ecs:RegisterTaskDefinition'],task_families),
      statement(['ecs:TagResource'],task_families,{'StringEquals':{'ecs:CreateAction':'RegisterTaskDefinition'}}),
      statement(['ecs:DeregisterTaskDefinition'],['*']),
      statement(['ecs:RunTask'],[f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate:*'],{'ArnEquals':{'ecs:cluster':config['ecs_cluster']}}),
      # StopTask cannot condition on startedBy or task-definition family. The
      # controller verifies these; IAM confines the grant to this cluster's tasks.
      statement(['ecs:StopTask'],[f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/job-agent-p5a-batch/*'],{'ArnEquals':{'ecs:cluster':config['ecs_cluster']}}),
      statement(['iam:PassRole'],ecs_roles,{'StringEquals':{'iam:PassedToService':'ecs-tasks.amazonaws.com'}}),
      statement(['iam:PutRolePolicy'],scheduler_roles),
      statement(['scheduler:UpdateSchedule'],[f'arn:aws:scheduler:{REGION}:{ACCOUNT}:schedule/default/{n}' for n in config['schedules']]),
      statement(['sqs:SetQueueAttributes'],[f'arn:aws:sqs:{REGION}:{ACCOUNT}:job-agent-p5a-batch-launch-dlq']),
      statement(['lambda:InvokeFunction'],[f'arn:aws:lambda:{REGION}:{ACCOUNT}:function:job-agent-p5a-vacancies']),
      statement(['rds:CreateDBClusterSnapshot','rds:DescribeDBClusterSnapshots'],
                [config['cluster'],f'arn:aws:rds:{REGION}:{ACCOUNT}:cluster-snapshot:job-agent-release-*']),
      statement(['rds-data:ExecuteStatement'],[config['cluster']]),
      statement(['secretsmanager:GetSecretValue'],[config['migrator_secret']]),
    ]
    # ListTasks does not authorize against task or cluster resource ARNs.
    # Keep this desired read deploy-only, bounded by the request cluster/region.
    deploy.append(statement(['ecs:ListTasks'], ['*'],
        {'ArnEquals': {'ecs:cluster': config['ecs_cluster']},
         'StringEquals': {'aws:RequestedRegion': REGION}}))
    # Scheduler UpdateSchedule also requires PassRole of its existing scheduler roles.
    scheduler_roles=[v['arn'] for (kind,name),v in resources.items() if kind=='aws_iam_role' and name in ('batch_scheduler','gmail_scheduler')]
    deploy.append(statement(['iam:PassRole'],scheduler_roles,{'StringEquals':{'iam:PassedToService':'scheduler.amazonaws.com'}}))
    return {k:{'Version':'2012-10-17','Statement':v} for k,v in [('prepare',prepare),('deploy',deploy)]}


def scheduler_boundaries(state):
    """Maximum Scheduler authority, independent of editable inline policies.

    Use each reviewed existing inline policy, relaxing only the task revision to
    its existing family. No arbitrary API target, task family, cluster or role.
    """
    result={}
    for r in state['resources']:
        if r.get('mode')=='managed' and r['type']=='aws_iam_role_policy' and r['name'] in ('batch_scheduler','gmail_scheduler'):
            value=r['instances'][0]['attributes']
            policy=json.loads(value['policy'])
            for rule in policy['Statement']:
                actions=rule['Action'] if isinstance(rule['Action'],list) else [rule['Action']]
                require(rule['Effect']=='Allow' and set(actions) <= {'ecs:RunTask','iam:PassRole','sqs:SendMessage'}, 'SCHEDULER_BOUNDARY_ACTION')
                if 'ecs:RunTask' in actions:
                    targets=rule['Resource'] if isinstance(rule['Resource'],list) else [rule['Resource']]
                    require(all(re.fullmatch(f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-[a-z-]+:[0-9]+',v) for v in targets), 'SCHEDULER_BOUNDARY_FAMILY')
                    rule['Resource']=[v.rsplit(':',1)[0]+':*' for v in targets]
            policy['Statement'].append({'Effect':'Deny','NotAction':['ecs:RunTask','iam:PassRole','sqs:SendMessage'],'Resource':'*'})
            name=r['name']
            result[name]={'role':value['role'],'arn':f'arn:aws:iam::{ACCOUNT}:policy/job-agent-release-{name.replace("_","-")}-boundary','policy':policy}
    require(set(result)=={'batch_scheduler','gmail_scheduler'}, 'SCHEDULER_BOUNDARIES_MISSING')
    return result


def policy_parts(policy):
    parts=[];current=[]
    for item in policy['Statement']:
        if len(encoded({'Version':'2012-10-17','Statement':current+[item]}))>6000:
            require(current,'POLICY_STATEMENT_TOO_LARGE');parts.append({'Version':'2012-10-17','Statement':current});current=[]
        current.append(item)
    if current:parts.append({'Version':'2012-10-17','Statement':current})
    require(len(parts)<=10 and all(len(encoded(p))<=6144 for p in parts),'POLICY_ATTACHMENT_LIMIT')
    return parts


def render(evidence, state_path, identifiers_path, output):
    os.umask(0o077);output.mkdir(mode=0o700,parents=True,exist_ok=True)
    state=json.loads(state_path.read_text());ids=json.loads(identifiers_path.read_text())
    inputs=json.loads((evidence/'release.tfvars.json').read_text());inputs.pop('release_archive_paths',None)
    rs={(r['type'],r['name']):r['instances'][0]['attributes'] for r in state['resources'] if r.get('mode')=='managed' and r['instances']}
    original=json.loads((evidence/'original-runtime-state.json').read_text())
    from .acl import contracts
    import sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
    try:
        from prepare_telegram_worker import FUNCTIONS
    finally:sys.path.pop(0)
    boundary=json.loads(original['boundary'][0][0]['stringValue'])
    config={'account':ACCOUNT,'region':REGION,'bucket':rs[('aws_s3_bucket','private')]['bucket'],
      'backend':json.loads((evidence/'backend.json').read_text()),'inputs':inputs,
      'cluster':ids['cluster_arn'],'migrator_secret':ids['migrator_secret_arn'],
      'api_id':ids['api_id'],'cognito_pool_arn':rs[('aws_cognito_user_pool','page')]['arn'],
      'mapping':original['mapping']['UUID'],'ecs_cluster':f'arn:aws:ecs:{REGION}:{ACCOUNT}:cluster/job-agent-p5a-batch',
      'network':json.loads((evidence/'network.json').read_text()),'schedules':list(original['schedules']),
      'database_invariants':{'boundary':boundary,'worker_execute':sorted(x.removeprefix('public.') for x in FUNCTIONS),'worker_direct':False}}
    require(ids['aws_account']==ACCOUNT and ids['aws_region']==REGION,'BOOTSTRAP_TARGET_MISMATCH')
    config['inputs']['release_scheduler_boundaries']={name:value['arn'] for name,value in scheduler_boundaries(state).items()}
    result=policies(config,state)
    for name,value in scheduler_boundaries(state).items():
        (output/(name+'-boundary.json')).write_bytes(encoded(value))
    for key in ROLES:
        subject=SUBJECT+(':ref:refs/heads/main' if key=='prepare' else ':environment:production')
        trust={'Version':'2012-10-17','Statement':[{'Effect':'Allow','Principal':{'Federated':PROVIDER},'Action':'sts:AssumeRoleWithWebIdentity','Condition':{'StringEquals':{'token.actions.githubusercontent.com:aud':'sts.amazonaws.com','token.actions.githubusercontent.com:sub':subject}}}]}
        (output/(key+'-trust.json')).write_bytes(encoded(trust));(output/(key+'-policy.json')).write_bytes(encoded(result[key]))
        for index,part in enumerate(policy_parts(result[key])):
            (output/(key+f'-managed-{index}.json')).write_bytes(encoded(part))
    (output/'configuration.json').write_bytes(encoded(config))
    baseline={'revision':json.loads((evidence/'artifact-evidence.json').read_text())['revision'],
              'image_digest':(evidence/'ecr-digest.txt').read_text().strip(),'image_id':json.loads((evidence/'artifact-evidence.json').read_text())['image_id'],'artifacts':{},'migrations':{},'acl_contract':contracts(),'database_invariants':config['database_invariants']}
    root=evidence/'source'
    paths={'page':root/'infra/terraform/.vacancy-page.zip','worker':root/'infra/terraform/.telegram-worker.zip','ingress':root/'infra/terraform/.telegram-ingress.zip','session':root/'infra/page/session/.session.zip'}
    for key,path in paths.items():
        data=path.read_bytes();(output/(key+'.zip')).write_bytes(data)
        functions=[LAMBDAS[key][1]]+(['job-agent-p5a-vacancy-feedback'] if key=='page' else [])
        live={r['instances'][0]['attributes']['function_name']:r['instances'][0]['attributes'] for r in state['resources'] if r['type']=='aws_lambda_function'}
        require(all(live[name]['source_code_hash']==base64.b64encode(bytes.fromhex(digest(data))).decode() for name in functions),'BASELINE_ZIP_HASH_MISMATCH')
        baseline['artifacts'][key]={'sha256':digest(data),'key':f'baseline/{baseline["revision"]}/{key}.zip'}
    for f in (root/'src/main/resources/db/migration').glob('V*__*.sql'):baseline['migrations'][f.name]=digest(f.read_bytes())
    (output/'last.json').write_bytes(encoded(baseline))
    env={'reviewers':[{'type':'User','id':61356947}],'prevent_self_review':False,'can_admins_bypass':False,
         'deployment_branch_policy':{'protected_branches':False,'custom_branch_policies':True}}
    (output/'production-environment.json').write_bytes(encoded(env))
    lifecycle={'ID':'release-completed-details-30-days','Status':'Enabled',
       'Filter':{'And':{'Prefix':'release/','Tags':[{'Key':'release-retention','Value':'completed'}]}},
       'Expiration':{'Days':30},'NoncurrentVersionExpiration':{'NoncurrentDays':1}}
    (output/'release-lifecycle-rule.json').write_bytes(encoded(lifecycle))
    files={p.name:digest(p.read_bytes()) for p in output.iterdir() if p.is_file() and p.name!='review.json'}
    review={'account':ACCOUNT,'region':REGION,'files':files,'roles':ROLES,'activation_enabled':False}
    (output/'review.json').write_bytes(encoded(review))
    print('Setup review hash: '+digest(encoded(review)))


def apply(directory, approval_hash):
    """Owner-operated one-time setup only. Never called by the release workflow."""
    os.umask(0o077)
    review=json.loads((directory/'review.json').read_text());require(digest(encoded(review))==approval_hash,'SETUP_APPROVAL_MISMATCH')
    for name,value in review['files'].items():require(digest((directory/name).read_bytes())==value,'SETUP_FILE_CHANGED')
    session=boto3.Session(profile_name='job-agent',region_name=REGION)
    require(session.client('sts').get_caller_identity()['Account']==ACCOUNT,'ACCOUNT_MISMATCH')
    iam=session.client('iam');cfg=json.loads((directory/'configuration.json').read_text())
    log=directory/'setup-history.jsonl'
    def write(stage, fn):
        with log.open('a') as f:f.write(json.dumps({'stage':stage,'status':'intent'})+'\n')
        result=fn()
        with log.open('a') as f:f.write(json.dumps({'stage':stage,'status':'confirmed'})+'\n')
        return result
    def gh(path, data, method='PUT'):
        r=subprocess.run(['gh','api','--method',method,'repos/'+REPOSITORY+'/'+path,'--input','-'],input=encoded(data),capture_output=True)
        require(r.returncode==0,'GITHUB_SETUP_FAILED')
    existing=subprocess.run(['gh','api','repos/'+REPOSITORY+'/environments/production'],capture_output=True)
    wanted=json.loads((directory/'production-environment.json').read_text())
    if existing.returncode==0:
        value=json.loads(existing.stdout)
        reviewers=[r for r in value.get('protection_rules',[]) if r['type']=='required_reviewers']
        require(len(reviewers)==1 and reviewers[0].get('prevent_self_review') is False and
                [(x['type'],x['reviewer']['id']) for x in reviewers[0]['reviewers']]==[('User',61356947)] and
                value.get('deployment_branch_policy')==wanted['deployment_branch_policy'] and value.get('can_admins_bypass') is False,'EXISTING_ENVIRONMENT_MISMATCH')
    else:
        require(b'HTTP 404' in existing.stderr,'ENVIRONMENT_READ_UNAVAILABLE')
        write('production-environment',lambda:gh('environments/production',wanted))
    r=subprocess.run(['gh','api','repos/'+REPOSITORY+'/environments/production/deployment-branch-policies'],capture_output=True)
    require(r.returncode==0,'GITHUB_BRANCH_RULE_READ_FAILED')
    rules=json.loads(r.stdout)['branch_policies'];require(all(r['name']=='main' and r.get('type','branch')=='branch' for r in rules),'EXISTING_BRANCH_RULE_MISMATCH')
    if not rules:write('production-main-rule',lambda:gh('environments/production/deployment-branch-policies',{'name':'main','type':'branch'},'POST'))
    try: provider=iam.get_open_id_connect_provider(OpenIDConnectProviderArn=PROVIDER)
    except iam.exceptions.NoSuchEntityException:
        provider=write('oidc-provider',lambda:iam.create_open_id_connect_provider(Url='https://token.actions.githubusercontent.com',ClientIDList=['sts.amazonaws.com']))
    else:require('sts.amazonaws.com' in provider['ClientIDList'],'OIDC_AUDIENCE_MISMATCH')
    for name in ('batch_scheduler','gmail_scheduler'):
        entry=json.loads((directory/(name+'-boundary.json')).read_text())
        role=iam.get_role(RoleName=entry['role'])['Role']
        current=role.get('PermissionsBoundary',{}).get('PermissionsBoundaryArn')
        require(current in (None,entry['arn']), 'EXISTING_SCHEDULER_BOUNDARY_MISMATCH')
        try: live=iam.get_policy(PolicyArn=entry['arn'])['Policy']
        except iam.exceptions.NoSuchEntityException:
            write('boundary-policy-'+name,lambda entry=entry:iam.create_policy(PolicyName=entry['arn'].split('/')[-1],PolicyDocument=json.dumps(entry['policy'])))
        else:
            document=iam.get_policy_version(PolicyArn=entry['arn'],VersionId=live['DefaultVersionId'])['PolicyVersion']['Document']
            require(document==entry['policy'], 'EXISTING_SCHEDULER_BOUNDARY_POLICY_MISMATCH')
        if current is None:
            write('boundary-attach-'+name,lambda entry=entry:iam.put_role_permissions_boundary(RoleName=entry['role'],PermissionsBoundary=entry['arn']))
    for key,arn in ROLES.items():
        name=arn.split('/')[-1];trust=json.loads((directory/(key+'-trust.json')).read_text());policy=json.loads((directory/(key+'-policy.json')).read_text())
        try: existing=iam.get_role(RoleName=name)['Role']
        except iam.exceptions.NoSuchEntityException:
            write('role-'+key,lambda name=name,trust=trust:iam.create_role(RoleName=name,AssumeRolePolicyDocument=json.dumps(trust)))
        else: require(existing['AssumeRolePolicyDocument']==trust,'EXISTING_ROLE_TRUST_MISMATCH')
        expected={f'arn:aws:iam::{ACCOUNT}:policy/job-agent-release-{key}-{i}':part for i,part in enumerate(policy_parts(policy))}
        require(not iam.list_role_policies(RoleName=name)['PolicyNames'],'UNEXPECTED_INLINE_POLICY')
        attached={x['PolicyArn'] for x in iam.list_attached_role_policies(RoleName=name)['AttachedPolicies']}
        require(attached <= set(expected),'UNEXPECTED_MANAGED_POLICY')
        for policy_arn,document in expected.items():
            try:
                live=iam.get_policy(PolicyArn=policy_arn)['Policy']
            except iam.exceptions.NoSuchEntityException:
                write('managed-policy-'+policy_arn.split('/')[-1],lambda policy_arn=policy_arn,document=document:iam.create_policy(PolicyName=policy_arn.split('/')[-1],PolicyDocument=json.dumps(document)))
            else:
                value=iam.get_policy_version(PolicyArn=policy_arn,VersionId=live['DefaultVersionId'])['PolicyVersion']['Document']
                require(value==document,'EXISTING_MANAGED_POLICY_MISMATCH')
            if policy_arn not in attached:
                write('attach-'+policy_arn.split('/')[-1],lambda name=name,policy_arn=policy_arn:iam.attach_role_policy(RoleName=name,PolicyArn=policy_arn))
    s3=session.client('s3');store=Store(s3,cfg['bucket']);baseline=json.loads((directory/'last.json').read_text())
    for name,data in [('configuration.json',(directory/'configuration.json').read_bytes()),('last.json',(directory/'last.json').read_bytes())]+[(v['key'],(directory/(key+'.zip')).read_bytes()) for key,v in baseline['artifacts'].items()]:
        existing,_=store.get(name)
        if existing is None:write('seed-'+name,lambda name=name,data=data:store.put(name,data,create=True))
        else:require(existing==data,'EXISTING_RELEASE_SEED_MISMATCH')
    try: lifecycle=s3.get_bucket_lifecycle_configuration(Bucket=cfg['bucket'])['Rules']
    except ClientError as error:
        require(error.response['Error']['Code']=='NoSuchLifecycleConfiguration','LIFECYCLE_READ_FAILED');lifecycle=[]
    rule=json.loads((directory/'release-lifecycle-rule.json').read_text())
    found=[r for r in lifecycle if r['ID']==rule['ID']]
    if found:require(found==[rule],'EXISTING_RELEASE_LIFECYCLE_MISMATCH')
    else:write('release-prefix-lifecycle',lambda:s3.put_bucket_lifecycle_configuration(Bucket=cfg['bucket'],LifecycleConfiguration={'Rules':lifecycle+[rule]}))
    for name,value in {'RELEASE_BUCKET':cfg['bucket'],'RELEASE_PREPARE_ROLE_ARN':ROLES['prepare'],'RELEASE_DEPLOY_ROLE_ARN':ROLES['deploy'],'RELEASE_BASELINE_SHA':baseline['revision'],'RELEASE_AUTOMATION_ENABLED':'false'}.items():
        write('variable-'+name,lambda name=name,value=value:subprocess.run(['gh','variable','set',name,'--repo',REPOSITORY,'--body',value],check=True,capture_output=True))
    print('Setup completed; workflow remains disabled. No application deployment performed.')


if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='command',required=True)
    r=sub.add_parser('render');r.add_argument('--evidence',type=Path,required=True);r.add_argument('--state',type=Path,required=True);r.add_argument('--identifiers',type=Path,required=True);r.add_argument('--output',type=Path,required=True)
    a=sub.add_parser('apply');a.add_argument('--directory',type=Path,required=True);a.add_argument('--approval-hash',required=True)
    args=p.parse_args()
    try:
        if args.command=='render':render(args.evidence,args.state,args.identifiers,args.output)
        else:apply(args.directory,args.approval_hash)
    except Exception:
        print('SETUP_STOPPED — inspect private review/history; do not broaden permissions or retry blindly');raise SystemExit(1) from None
