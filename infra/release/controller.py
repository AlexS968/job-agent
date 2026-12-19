"""Job Agent release: prepare a concrete plan, then deploy only its approved identity."""
import argparse
import base64
import copy
import json
import os
from pathlib import Path
import subprocess
import time
import zipfile
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from .core import *
from .ci import github
from .store import Store
from .acl import contracts, query as acl_query
from .migration_policy import declarations


def error_category(error):
    if isinstance(error,ReleaseError):
        value=str(error)
        return value if re.fullmatch('[A-Z_]+',value) else 'RELEASE_CONTRACT_FAILED'
    if isinstance(error,ClientError):
        code=error.response.get('Error',{}).get('Code')
        if code not in {'AccessDenied','AccessDeniedException','UnauthorizedOperation','NoSuchEntity','Throttling','ThrottlingException','ExpiredToken','InvalidClientTokenId','ResourceNotFoundException','PreconditionFailed','ConditionalRequestConflict','DatabaseResumingException','ValidationException'}:
            code='OTHER_AWS_ERROR'
        operation=error.operation_name
        return code+':'+(operation if re.fullmatch('[A-Za-z]+',operation) else 'AWS_OPERATION')
    if isinstance(error,subprocess.TimeoutExpired):return 'COMMAND_TIMEOUT'
    from urllib.error import HTTPError
    if isinstance(error,HTTPError):return 'GITHUB_HTTP_'+str(error.code)
    return 'LOCAL_OR_EXTERNAL_OPERATION_FAILED'


class Controller:
    def __init__(self, revision, ci_run, root=Path('.release'), clients=None):
        os.umask(0o077)
        self.revision, self.ci_run = sha(revision), int(ci_run)
        self.root = root.resolve(); self.root.mkdir(parents=True, exist_ok=True)
        self.token = os.environ.get('GH_TOKEN')
        self.clients = clients or {}
        self.store = Store(self.client('s3'), os.environ['RELEASE_BUCKET'])
        config, _ = self.store.json('configuration.json')
        require(config and config['account'] == ACCOUNT and config['region'] == REGION, 'CONFIGURATION_UNAVAILABLE')
        self.config = config
        require(self.client('sts').get_caller_identity()['Account'] == ACCOUNT, 'ACCOUNT_MISMATCH')
        self.state, self.etag = self.store.journal(self.revision)

    def client(self, name):
        if name not in self.clients:
            self.clients[name] = boto3.client(name, region_name=REGION,
                config=Config(retries={'total_max_attempts': 1}, connect_timeout=5, read_timeout=60))
        return self.clients[name]

    def checkpoint(self):
        self.etag = self.store.record(self.revision, self.state, self.etag)

    def operation(self, name, execute, reconcile=None, repeatable=False):
        op = self.state['operations'].get(name)
        if op and op['status'] == 'done' and not repeatable:
            return op['result']
        if op and not repeatable:
            require(reconcile is not None, 'UNRESOLVED_OPERATION')
            result = reconcile(op)
            require(result is not None, 'OPERATION_OUTCOME_UNKNOWN')
        else:
            self.state['operations'][name] = {'status': 'intent', 'runner_run': os.environ.get('GITHUB_RUN_ID')}
            self.checkpoint()
            result = execute()
        self.state['operations'][name] = {'status': 'done', 'result': result}
        self.checkpoint()
        return result

    def command(self, args, log, timeout=1800):
        # Never stream Terraform state/plan/provider errors into public Actions logs.
        with (self.root/log).open('wb') as f:
            r = subprocess.run(args, stdout=f, stderr=subprocess.STDOUT, timeout=timeout)
        require(r.returncode == 0, 'COMMAND_FAILED')

    def tf(self, args, log):
        os.environ['TF_DATA_DIR'] = str(self.root/'tfdata')
        self.command(['terraform', '-chdir=infra/terraform', *args], log)

    def initialize_tf(self):
        (self.root/'backend.json').write_bytes(encoded(self.config['backend']))
        self.tf(['init', '-input=false', '-lockfile=readonly', '-backend-config='+str(self.root/'backend.json')], 'init.log')

    def remote(self, name):
        return f'runs/{self.revision}/{name}'

    def upload(self, name):
        self.store.put(self.remote(name), (self.root/name).read_bytes())

    def hydrate(self):
        # Exact closed list; never hydrate arbitrary paths from an artifact manifest.
        for name in ('manifest.json', 'approval.json', 'release.tfplan', 'plan.json', 'inputs.json', 'backend.json', 'original.json', 'page.zip', 'worker.zip', 'ingress.zip', 'session.zip'):
            data, _ = self.store.get(self.remote(name))
            if data is not None:
                (self.root/name).write_bytes(data)
        self.manifest = json.loads((self.root/'manifest.json').read_text())

    def verify_candidate(self, candidate):
        require(candidate['revision'] == self.revision and candidate['ci_run'] == self.ci_run, 'CI_ARTIFACT_IDENTITY')
        for name, expected in candidate['files'].items():
            require(name in ('java-image.tar', 'page.zip', 'worker.zip', 'ingress.zip') and
                    digest((self.root/name).read_bytes()) == expected, 'CI_ARTIFACT_HASH')

    def verify_github(self):
        run = github('/repos/'+REPOSITORY+f'/actions/runs/{self.ci_run}', self.token)
        jobs = github('/repos/'+REPOSITORY+f'/actions/runs/{self.ci_run}/jobs?per_page=100', self.token)['jobs']
        validate_ci(run, jobs)
        require(run['head_sha'] == self.revision and git('rev-parse', 'HEAD') == self.revision, 'CHECKOUT_MISMATCH')
        # The exact candidate must be part of main, not an arbitrary branch with green checks.
        main = github('/repos/'+REPOSITORY+'/branches/main', self.token)['commit']['sha']
        comparison = github('/repos/'+REPOSITORY+f'/compare/{self.revision}...{main}', self.token)
        require(comparison['status'] in ('ahead', 'identical'), 'NOT_MAIN_HISTORY')
        return main

    def published_image(self, image_id):
        require(re.fullmatch(r'sha256:[0-9a-f]{64}', image_id or ''), 'IMAGE_ID_INVALID')
        ecr = self.client('ecr'); tag = 'release-'+self.revision
        try:
            value = ecr.describe_images(repositoryName='job-agent-p5a', imageIds=[{'imageTag': tag}])['imageDetails'][0]
        except ecr.exceptions.ImageNotFoundException:
            return None

        def manifest_at(expected):
            require(re.fullmatch(r'sha256:[0-9a-f]{64}', expected or ''), 'REGISTRY_RESULT_UNKNOWN')
            response = ecr.batch_get_image(repositoryName='job-agent-p5a', imageIds=[{'imageDigest': expected}])
            images = response.get('images', [])
            require(not response.get('failures') and len(images) == 1, 'REGISTRY_RESULT_UNKNOWN')
            raw = images[0].get('imageManifest', '')
            require(images[0].get('imageId', {}).get('imageDigest') == expected and
                    'sha256:'+digest(raw.encode()) == expected, 'REGISTRY_MANIFEST_DIGEST_MISMATCH')
            manifest = json.loads(raw)
            require(isinstance(manifest, dict) and manifest.get('schemaVersion') == 2, 'REGISTRY_MANIFEST_UNSUPPORTED')
            return manifest

        registry_digest = value['imageDigest']
        manifest = manifest_at(registry_digest)
        indexes = {'application/vnd.oci.image.index.v1+json', 'application/vnd.docker.distribution.manifest.list.v2+json'}
        images = {'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.v2+json'}
        platform_digest = registry_digest
        if manifest.get('mediaType') in indexes:
            entries = manifest.get('manifests')
            require(isinstance(entries, list), 'REGISTRY_MANIFEST_UNSUPPORTED')
            platforms = [entry for entry in entries if isinstance(entry, dict) and
                entry.get('platform', {}).get('os') == 'linux' and
                entry.get('platform', {}).get('architecture') == 'amd64' and
                entry.get('platform', {}).get('variant') in (None, '')]
            require(len(platforms) == 1, 'REGISTRY_PLATFORM_AMBIGUOUS_OR_MISSING')
            require(platforms[0].get('mediaType') in images, 'REGISTRY_MANIFEST_UNSUPPORTED')
            platform_digest = platforms[0].get('digest')
            manifest = manifest_at(platform_digest)
        require(manifest.get('mediaType') in images, 'REGISTRY_MANIFEST_UNSUPPORTED')
        config_digest = manifest.get('config', {}).get('digest')
        require(re.fullmatch(r'sha256:[0-9a-f]{64}', config_digest or ''), 'REGISTRY_RESULT_UNKNOWN')
        # Classic Docker IDs identify configs; containerd IDs can identify manifests
        # or indexes. Each accepted ID is bound to the exact immutable tag graph.
        require(image_id in (registry_digest, platform_digest, config_digest), 'IMMUTABLE_TAG_CONFLICT')
        # ECS receives the exact linux/amd64 image, matching task imageDigest checks.
        return {'digest': platform_digest, 'image_id': image_id,
                'registry_digest': registry_digest, 'config_digest': config_digest}

    def reconcile_publication(self, controller_revision, controller_ci_run):
        """Owner-operated repair of publication only, before any production step.

        The CLI validates the committed recovery controller and both successful
        main CI identities before constructing this controller or reaching AWS.
        """
        active, _ = self.store.json('active.json')
        require(active and active.get('release') == self.revision, 'LOCK_OWNER_MISMATCH')
        require(self.state and self.state.get('revision') == self.revision and
                self.state.get('phase') == 'preparing' and
                set(self.state.get('operations', {})) == {'publish'}, 'PUBLICATION_RECONCILIATION_NOT_ALLOWED')
        op = self.state['operations']['publish']
        require(op.get('status') in ('intent', 'done'), 'PUBLICATION_RECONCILIATION_NOT_ALLOWED')
        data, _ = self.store.get(self.remote('candidate.json'))
        require(data is not None, 'CI_ARTIFACT_UNAVAILABLE_FOR_RECOVERY')
        candidate = json.loads(data)
        require(candidate.get('revision') == self.revision and candidate.get('ci_run') == self.ci_run and
                re.fullmatch('[0-9a-f]{64}', candidate.get('files', {}).get('java-image.tar', '')),
                'CI_ARTIFACT_IDENTITY')
        runner = op.get('runner_run')
        require(runner and str(runner).isdigit(), 'PUBLICATION_RUNNER_OUTCOME_UNRESOLVED')
        run = github('/repos/'+REPOSITORY+f'/actions/runs/{runner}', self.token)
        require(run.get('status') == 'completed' and run.get('head_sha') == self.revision,
                'PUBLICATION_RUNNER_OUTCOME_UNRESOLVED')
        result = self.published_image(candidate.get('image_id'))
        require(result is not None, 'PUBLICATION_OUTCOME_UNRESOLVED')
        if op['status'] == 'done':
            evidence = self.state.get('publication_reconciliation', {})
            require(op.get('result') == result and evidence.get('candidate_sha256') == digest(data),
                    'PUBLICATION_RECONCILIATION_MISMATCH')
            return result
        self.state['operations']['publish'] = {'status': 'done', 'result': result,
            'runner_run': runner, 'resolution': 'verified_existing_publication'}
        self.state['publication_reconciliation'] = {'controller_revision': sha(controller_revision),
            'controller_ci_run': int(controller_ci_run), 'candidate_sha256': digest(data)}
        self.checkpoint()  # Conditional ETag write; uncertainty is never auto-retried.
        return result

    def publish(self, candidate):
        image_id = candidate['image_id']; require(re.fullmatch(r'sha256:[0-9a-f]{64}', image_id or ''), 'IMAGE_ID_INVALID')
        existing = self.published_image(image_id)
        if existing:
            return existing
        repository = self.client('ecr').describe_repositories(repositoryNames=['job-agent-p5a'])['repositories'][0]
        require(repository['imageTagMutability'] == 'IMMUTABLE', 'REPOSITORY_NOT_IMMUTABLE')
        self.command(['docker', 'load', '-i', str(self.root/'java-image.tar')], 'image-load.log')
        inspected = json.loads(subprocess.check_output(['docker', 'image', 'inspect', image_id]))[0]
        require(inspected['Id'] == image_id and inspected['Architecture'] == 'amd64' and inspected['Os'] == 'linux', 'IMAGE_PLATFORM_MISMATCH')
        cid = subprocess.check_output(['docker', 'create', image_id]).decode().strip()
        try:
            self.command(['docker', 'cp', cid+':/opt/job-agent/app.jar', str(self.root/'app.jar')], 'jar-copy.log')
            with zipfile.ZipFile(self.root/'app.jar') as jar:
                for file in sorted(Path('src/main/resources/db/migration').glob('V*__*.sql')):
                    require(jar.read('BOOT-INF/classes/db/migration/'+file.name) == file.read_bytes(), 'MIGRATION_ARTIFACT_MISMATCH')
        finally:
            self.command(['docker', 'rm', cid], 'container-cleanup.log')
        auth = self.client('ecr').get_authorization_token()['authorizationData'][0]
        user, password = base64.b64decode(auth['authorizationToken']).split(b':', 1)
        r = subprocess.run(['docker', 'login', '--username', user.decode(), '--password-stdin', IMAGE_REPO.split('/')[0]],
                           input=password, capture_output=True, timeout=60)
        require(r.returncode == 0, 'REGISTRY_LOGIN_FAILED')
        tag = IMAGE_REPO+':release-'+self.revision
        self.command(['docker', 'tag', image_id, tag], 'image-tag.log')
        # A nonzero push can still have completed. Reconcile this exact immutable tag.
        try:
            self.command(['docker', 'push', tag], 'push.log')
        except ReleaseError:
            pass
        result = self.published_image(image_id)
        require(result is not None, 'PUSH_OUTCOME_UNRESOLVED')
        return result

    def original(self):
        l = self.client('lambda'); c = self.config
        ingress = l.get_function_configuration(FunctionName='job-agent-p5a-telegram-ingress')
        worker = l.get_function_configuration(FunctionName='job-agent-p5a-telegram-worker')
        return {'concurrency': l.get_function_concurrency(FunctionName=ingress['FunctionName']).get('ReservedConcurrentExecutions'),
                'mapping': {k: v for k, v in l.get_event_source_mapping(UUID=c['mapping']).items() if k in ('UUID','State','EventSourceArn','FunctionArn','BatchSize','MaximumBatchingWindowInSeconds','FunctionResponseTypes','ScalingConfig','FilterCriteria')},
                'worker_timeout': worker['Timeout'], 'ingress_timeout': ingress['Timeout'],
                'schedules': {name: {k: v for k, v in self.client('scheduler').get_schedule(Name=name).items() if k not in ('ResponseMetadata','CreationDate','LastModificationDate')}
                              for name in c['schedules']}}

    def stage_archives(self):
        paths = {'page': './.vacancy-page.zip', 'worker': './.telegram-worker.zip', 'ingress': './.telegram-ingress.zip', 'session': './../page/session/.session.zip'}
        for key, path in paths.items():
            target = Path('infra/terraform')/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((self.root/(key+'.zip')).read_bytes())
        return paths

    def verify_environment(self):
        env = github('/repos/'+REPOSITORY+'/environments/production', self.token)
        require(env.get('can_admins_bypass') is False, 'PRODUCTION_BYPASS_ENABLED')
        reviewers = [r for r in env.get('protection_rules', []) if r['type'] == 'required_reviewers']
        require(not reviewers or (len(reviewers) == 1 and
                [x['reviewer']['id'] for x in reviewers[0]['reviewers']] == [61356947]),
                'PRODUCTION_REVIEWER_UNEXPECTED')
        main_rules = github('/repos/'+REPOSITORY+'/rules/branches/main', self.token)
        require(any(rule.get('type') == 'pull_request' for rule in main_rules), 'MAIN_PR_REQUIRED')
        required_checks = {entry['context'] for rule in main_rules
                           if rule.get('type') == 'required_status_checks'
                           for entry in rule['parameters']['required_status_checks']}
        require(CHECKS <= required_checks, 'MAIN_CHECKS_REQUIRED')
        policy = env.get('deployment_branch_policy') or {}
        require(policy.get('custom_branch_policies') is True, 'PRODUCTION_MAIN_RULE_MISSING')
        rules = github('/repos/'+REPOSITORY+'/environments/production/deployment-branch-policies', self.token)['branch_policies']
        require(len(rules)==1 and rules[0]['name']=='main' and rules[0].get('type','branch')=='branch', 'PRODUCTION_MAIN_RULE_MISSING')

    def renew(self):
        self.verify_github(); self.verify_environment(); self.store.acquire(self.revision)
        require(self.state and self.state['phase']=='prepared' and
                set(self.state['operations']) <= {'publish','plan'} and
                all(op['status']=='done' for op in self.state['operations'].values()), 'RENEW_REQUIRES_NO_PRODUCTION_MUTATIONS')
        approval=self.state['approval'];old=approval['plan_sha256']
        for name in ('release.tfplan','plan.json','manifest.json','approval.json','original.json'):
            data,_=self.store.get(self.remote(name));require(data is not None, 'PRIOR_PLAN_EVIDENCE_MISSING')
            target=self.remote('superseded/'+old+'/'+name)
            existing,_=self.store.get(target)
            if existing is None:self.store.put(target,data,create=True)
            else:require(existing==data,'PRIOR_APPROVAL_ARCHIVE_MISMATCH')
        self.state.setdefault('superseded_approvals',[]).append(approval)
        self.state['operations'].pop('plan');self.state.pop('approval')
        self.state['phase']='preparing';self.checkpoint()
        self.prepare()  # A new plan hash goes to a new protected approval job.

    def abandon(self):
        self.verify_github(); self.store.acquire(self.revision)
        require(self.state and self.state['phase'] in ('preparing','prepared','abandoned') and
                set(self.state['operations']) <= {'publish','plan'}, 'ABANDON_REQUIRES_NO_PRODUCTION_MUTATIONS')
        op = self.state['operations'].get('publish')
        if op and op['status'] != 'done':
            data, _ = self.store.get(self.remote('candidate.json'))
            require(data is not None, 'PUBLICATION_OUTCOME_UNRESOLVED')
            candidate = json.loads(data)
            require(op.get('runner_run') and github('/repos/'+REPOSITORY+f'/actions/runs/{op["runner_run"]}',self.token).get('status')=='completed', 'PUBLICATION_RUNNER_OUTCOME_UNRESOLVED')
            result = self.published_image(candidate['image_id'])
            # Abandon does not retry publication; a definitive absent immutable tag
            # resolves it as absent. Network/read failure retains the lock and intent.
            self.state['operations']['publish'] = {'status':'done','result':result,'resolution':'published' if result else 'absent'}
            self.checkpoint()
        self.tag_completed(self.remote('java-image.tar'), optional=True)
        self.state['phase']='abandoned'; self.checkpoint(); self.store.finish(self.revision)
        self.outputs({'revision':self.revision,'deploy':'false'})
        self.summary({'revision':self.revision,'status':'ABANDONED_BEFORE_PRODUCTION_MUTATIONS','artifacts':'Retained; no implicit image deletion'})

    def restore_request(self):
        """Unprivileged job only requests a protected, exact-release restore."""
        self.verify_github(); self.verify_environment()
        require(self.state and self.state['phase'] in ('prepared','deploying','restoring','restored'), 'RELEASE_NOT_RESTORABLE')
        self.hydrate()
        self.outputs(self.state['approval'] | {'deploy':'true','deploy_action':'restore'})

    def require_failed_installation(self):
        require(os.environ.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and
                os.environ.get('GITHUB_REF') == 'refs/heads/main', 'MANUAL_RECOVERY_REQUIRED')
        active, _ = self.store.json('active.json')
        require(active and active['release'] == self.revision and self.state and
                self.state['phase'] in ('deploying', 'failed_installed') and self.state.get('smoke_failed') is True and
                'rollback_apply' not in self.state['operations'] and
                self.state['operations'].get('apply', {}).get('status') == 'done', 'FAILED_INSTALLATION_UNCONFIRMED')
        self.hydrate()
        require(bool(self.manifest['pending_migrations']) or not set(self.manifest['components']) <= set(LAMBDAS),
                'LAMBDA_ROLLBACK_AVAILABLE')

    def accept_failed_request(self):
        self.verify_github(); self.verify_environment()
        self.require_failed_installation()
        self.outputs(self.state['approval'] | {'deploy': 'true', 'deploy_action': 'accept-failed'})

    def accept_failed_installation(self, approval):
        """Owner-authorized handoff to a forward fix; a failed deployment remains failed."""
        self.verify_github(); self.verify_environment()
        self.require_failed_installation()
        require(self.state['approval'] == approval and self.manifest['configuration_sha256'] == digest(encoded(self.config))
                and self.manifest['ci_run'] == self.ci_run, 'PREPARED_CONFIGURATION_CHANGED')
        verify_binding(approval, self.manifest, (self.root/'release.tfplan').read_bytes())
        for file, field in (('original.json', 'original_sha256'), ('inputs.json', 'inputs_sha256'), ('plan.json', 'plan_json_sha256')):
            require(digest((self.root/file).read_bytes()) == self.manifest[field], 'APPROVED_PRIVATE_EVIDENCE_CHANGED')
        for key in LAMBDAS:
            require(digest((self.root/(key+'.zip')).read_bytes()) == self.manifest['artifacts'][key]['sha256'], 'DEPLOY_ARCHIVE_CHANGED')
        original = json.loads((self.root/'original.json').read_text())
        self.stage_archives(); self.initialize_tf()
        require(self.assess_apply() == 'applied', 'FAILED_INSTALLATION_UNCONFIRMED')
        state = json.loads((self.root/'state-reconcile.json').read_text())
        live = self.refreshed_values('failed-installation-refresh')
        values = {resource['address']: resource['values'] for resource in live['root_module']['resources']
                  if resource.get('mode') == 'managed'}
        plan = json.loads((self.root/'plan.json').read_text())
        for resource in plan['resource_changes']:
            change = resource['change']
            if resource['mode'] == 'managed' and change['actions'] != ['no-op']:
                require(resource['address'] in values and known_equal(change['after'], values[resource['address']],
                        change.get('after_unknown', {})), 'FAILED_INSTALLATION_LIVE_MISMATCH')
        self.verify_frontend_fence()
        self.verify_live(original)
        self.verify_policies(state)
        self.verify_flyway(self.manifest['migrations'])
        self.verified_acl(self.manifest['acl_contract'], self.manifest['acl_contract'])
        baseline, etag = self.store.json('last.json')
        installed = {key: self.manifest[key] for key in ('revision','image_digest','image_id','artifacts','migrations','acl_contract')}
        installed['database_invariants'] = self.manifest['database_after']
        installed['recovery_required'] = True
        require(etag and (baseline['revision'] == self.manifest['baseline'] or baseline == installed),
                'FAILED_INSTALLATION_BASELINE_CHANGED')
        if baseline != installed:
            self.store.put('last.json', encoded(installed), etag)
        self.state['phase'] = 'failed_installed'; self.checkpoint()
        self.store.finish(self.revision)
        self.summary({'revision': self.revision, 'status': 'FAILED_INSTALLATION_RECORDED_FORWARD_FIX_REQUIRED'})

    def stop_migration_request(self):
        """Request a protected stop without prepare-role mutation authority."""
        self.verify_github(); self.verify_environment()
        require(self.state and self.state['phase'] == 'deploying' and
                'migration_task' in self.state['operations'], 'NO_RECORDED_MIGRATION')
        self.hydrate()
        self.outputs(self.state['approval'] | {'deploy':'true','deploy_action':'stop-migration'})


    def verify_operational_state(self, original):
        """Only original values and this release's recorded pause are admissible.

        Every other field is compared, including full schedule target/settings.
        A restored original value is allowed, but pause() must reestablish it.
        """
        live = self.original()
        expected = copy.deepcopy(original)
        if self.manifest['pause_telegram']:
            if 'pause_ingress' in self.state['operations']:
                require(live['concurrency'] in (original['concurrency'],0), 'EXTERNAL_CONCURRENCY_DRIFT')
                live['concurrency'] = expected['concurrency']
            if 'pause_mapping' in self.state['operations']:
                require(live['mapping']['State'] in (original['mapping']['State'],'Disabled','Disabling','Enabling'), 'EXTERNAL_MAPPING_DRIFT')
                live['mapping']['State'] = expected['mapping']['State']
        for name in self.manifest['pause_schedules']:
            if 'pause_'+name in self.state['operations']:
                require(live['schedules'][name]['State'] in (original['schedules'][name]['State'],'DISABLED'), 'EXTERNAL_SCHEDULE_DRIFT')
                live['schedules'][name]['State'] = expected['schedules'][name]['State']
        require(encoded(live) == encoded(expected), 'OPERATIONAL_STATE_CHANGED_REAPPROVAL_REQUIRED')

    def desired(self, name, observe, execute):
        # Desired-state writes are idempotent, unlike a send, migration or apply.
        # Observe again even for a completed journal entry; a runner can die on
        # either side of the write/checkpoint and an operator can restore traffic.
        def establish():
            if not observe(): execute()
            return True
        return self.operation(name, establish, repeatable=True)

    def refreshed_values(self, name):
        # Never apply this diagnostic plan. Compare live provider values, including
        # the release's pause, rather than confusing pause drift with apply writes.
        self.tf(['plan','-refresh-only','-input=false','-var-file='+str(self.root/'inputs.json'),
                 '-out='+str(self.root/(name+'.tfplan'))],name+'.log')
        self.tf(['show','-json',str(self.root/(name+'.tfplan'))],name+'.json')
        value=json.loads((self.root/(name+'.json')).read_text())
        require(value.get('errored') is not True and value.get('complete',True) and 'planned_values' in value, 'LIVE_REFRESH_UNAVAILABLE')
        return value['planned_values']

    def assess_apply(self):
        self.tf(['state','pull'], 'state-reconcile.json')
        state = json.loads((self.root/'state-reconcile.json').read_text())
        plan = json.loads((self.root/'plan.json').read_text())
        if applied_plan_matches(plan,state): return 'applied'
        before, _ = self.store.get(self.remote('apply-before.json'))
        live_before, _ = self.store.get(self.remote('apply-before-live.json'))
        if before is not None and live_before is not None and encoded(state) == encoded(json.loads(before)) and self.state.get('apply_failed_exit'):
            live_after=self.refreshed_values('unchanged-apply-refresh')
            require(encoded(live_after)==encoded(json.loads(live_before)), 'LIVE_CHANGES_REQUIRE_REVIEWED_CORRECTION')
            self.state['apply_no_changes_verified'] = True; self.checkpoint()
            return 'unchanged'
        return 'partial_or_unknown'

    def restore_release(self, approval):
        self.verify_github(); self.verify_environment(); self.store.acquire(self.revision)
        require(self.state and self.state['phase'] in ('prepared','deploying','restoring','restored'), 'RELEASE_NOT_RESTORABLE')
        self.hydrate()
        verify_binding(approval,self.manifest,(self.root/'release.tfplan').read_bytes())
        require(self.state['approval'] == approval and self.manifest['configuration_sha256'] == digest(encoded(self.config)), 'PREPARED_CONFIGURATION_CHANGED')
        original = json.loads((self.root/'original.json').read_text())
        require(digest(encoded(original)) == self.manifest['original_sha256'], 'APPROVED_PRIVATE_EVIDENCE_CHANGED')
        for file,field in (('inputs.json','inputs_sha256'),('plan.json','plan_json_sha256')):
            require(digest((self.root/file).read_bytes())==self.manifest[field], 'APPROVED_PRIVATE_EVIDENCE_CHANGED')
        if self.state['phase'] == 'restored':
            self.tag_completed(self.remote('java-image.tar'), optional=True)
            self.store.finish(self.revision)
            require(not self.state.get('rollback_smoke_failure'), 'ROLLBACK_BASELINE_SMOKE_FAILED')
            return
        if self.state.get('smoke_failed'):
            self.initialize_tf()
            baseline, _ = self.store.json('last.json')
            self.rollback_lambda_release(original, baseline)
            return
        self.verify_operational_state(original)
        if 'apply' in self.state['operations']:
            self.stage_archives(); self.initialize_tf()
            require(self.assess_apply() == 'unchanged', 'RESTORE_REQUIRES_REVIEWED_COMPATIBLE_CORRECTION')
        migration_started = any(k.startswith('migration_') for k in self.state['operations'])
        if migration_started:
            compatible = self.manifest.get('restore_compatible_migrations',{})
            require(self.state.get('migration_verified') and all(compatible.get(n)==self.manifest['migrations'][n] for n in self.manifest['pending_migrations']), 'MIGRATION_COMPATIBILITY_REQUIRES_REVIEWED_CORRECTION')
        # Any additive grants retained are bounded by the approved ACL contract.
        self.invariants(before=not self.state.get('acl_verified',False))
        self.state['phase']='restoring'; self.checkpoint()
        self.restore(original,{})
        self.wait_restored(original)
        self.verify_operational_state(original)
        self.record_restored_database()
        self.tag_completed(self.remote('java-image.tar'), optional=True)
        self.state['phase']='restored'; self.checkpoint(); self.store.finish(self.revision)
        self.summary({'revision':self.revision,'status':'RESTORED_WITHOUT_DEPLOYMENT','migration_rollback':False})

    def verify_flyway(self, expected):
        rows = self.sql('SELECT version,script,checksum,success FROM public.flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank')
        names = []
        for row in rows:
            require(len(row) == 4, 'FLYWAY_OUTCOME_MISMATCH')
            name = row[1].get('stringValue')
            require(name in expected and row[3].get('booleanValue') is True and
                    row[0].get('stringValue') == name.split('__')[0][1:] and
                    type(row[2].get('longValue')) is int, 'FLYWAY_OUTCOME_MISMATCH')
            names.append(name)
        require(len(names) == len(set(names)) and set(names) == set(expected), 'FLYWAY_OUTCOME_MISMATCH')

    def verified_acl(self, entries, required):
        checks = json.loads(self.sql(acl_query(entries))[0][0]['stringValue'])
        by_key = {digest(entry['grant'].encode())[:16]: entry for entry in entries}
        require(set(checks) == set(by_key) | {'skills_execution_boundary'} and
                all(type(value) is bool for value in checks.values()) and checks['skills_execution_boundary'],
                'REQUIRED_ACL_MISSING')
        retained = [entry for key, entry in by_key.items() if checks[key]]
        require(all(entry in retained for entry in required), 'REQUIRED_ACL_MISSING')
        return sorted(retained, key=lambda entry: entry['grant'])

    def record_restored_database(self):
        migration_verified = self.state.get('migration_verified') is True
        grant_started = self.state.get('acl_verified') is True or any(
            name.startswith('grant_') for name in self.state['operations'])
        if not migration_verified and not grant_started:
            return
        baseline, etag = self.store.json('last.json')
        require(baseline['revision'] == self.manifest['baseline'] and etag, 'RESTORE_BASELINE_CHANGED')
        expected = self.manifest['migrations'] if migration_verified else baseline['migrations']
        require(all(self.manifest['migrations'].get(name) == value for name, value in baseline['migrations'].items()),
                'APPLIED_MIGRATION_CHANGED')
        self.verify_flyway(expected)
        actual = self.invariants(before=not self.state.get('acl_verified', False))
        existing = baseline.get('acl_contract', [])
        entries = existing + [entry for entry in self.manifest['acl_contract'] if entry not in existing]
        required = entries if self.state.get('acl_verified') else existing
        retained = self.verified_acl(entries, required)
        worker_grants = sorted(entry['grant'].split('FUNCTION ', 1)[1].split(' TO ', 1)[0].removeprefix('public.')
                               for entry in retained if entry['grant'].endswith('TO job_agent_telegram_worker'))
        require(worker_grants == actual['worker_execute'], 'BOUNDARY_OR_ACL_CHANGED')
        updated = baseline | {'migrations': expected, 'database_invariants': actual, 'acl_contract': retained}
        if updated != baseline:
            self.store.put('last.json', encoded(updated), etag)

    def frontend_context(self):
        from importlib import import_module

        pointer, etag = self.store.json('frontend/pointer.json')
        require(pointer is not None and etag, 'FRONTEND_POINTER_UNAVAILABLE')
        try:
            import_module('infra.page.lambda.frontend_static').validate_pointer(pointer)
        except ValueError:
            raise ReleaseError('FRONTEND_POINTER_INVALID') from None
        return {'pointer': pointer, 'etag': etag}

    def verify_frontend_fence(self):
        require(self.manifest.get('frontend') == self.frontend_context(), 'FRONTEND_POINTER_CHANGED')

    def frontend_compatibility(self):
        from infra.page.contract.probe import CHECKS

        self.verify_frontend_fence()
        report = self.state.get('frontend_compatibility')
        if report is None:
            raw = os.environ.get('FRONTEND_COMPATIBILITY_REPORT', '').encode()
            require(0 < len(raw) <= 8192, 'FRONTEND_COMPATIBILITY_MISSING')
            report = json.loads(raw)
        pointer = self.manifest['frontend']['pointer']
        require(isinstance(report, dict) and report.get('revision') == self.revision and
                report.get('version') == pointer['version'] and report.get('hashes') == pointer['hashes'] and
                report.get('passed') is True and report.get('checks') == dict.fromkeys(CHECKS, 'pass'),
                'FRONTEND_COMPATIBILITY_FAILED')
        if 'frontend_compatibility' not in self.state:
            self.state['frontend_compatibility'] = report
            self.checkpoint()

    def database_smoke(self):
        result = self.client('lambda').invoke(FunctionName=LAMBDAS['page'][1], InvocationType='RequestResponse',
                                               Payload=encoded({'releaseProbe': 'database'}))
        stream = result['Payload']
        try:
            raw = stream.read(1025)
        finally:
            stream.close()
        require(result.get('StatusCode') == 200 and not result.get('FunctionError') and
                len(raw) <= 1024 and json.loads(raw) == {'ok': True}, 'PAGE_DATABASE_SMOKE_FAILED')

    def post_deploy_smoke(self):
        from infra.page.contract.live import read_site, retry_read

        retry_read(self.database_smoke)
        self.verify_frontend_fence()
        read_site(os.environ.get('FRONTEND_SITE_ORIGIN'), self.manifest['frontend']['pointer'], smoke=True)
        self.verify_frontend_fence()


    def prepare(self):
        main = self.verify_github()
        self.verify_environment()
        if os.environ.get('GITHUB_EVENT_NAME') == 'workflow_run' and not self.state and main != self.revision:
            self.outputs({'revision': self.revision, 'deploy': 'false'})
            self.summary({'revision': self.revision, 'status': 'SUPERSEDED'})
            return
        if self.state and self.state['phase'] in ('prepared', 'deploying', 'verified'):
            self.store.acquire(self.revision); self.hydrate()
            self.outputs(json.loads((self.root/'approval.json').read_text()) | {'deploy': 'true','deploy_action':'deploy', 'frontend_pointer': encoded(self.manifest['frontend']['pointer']).decode()})
            return
        if self.state and self.state['phase'] in ('complete','restored','abandoned','failed_installed'):
            active, _ = self.store.json('active.json')
            if active and active['release']==self.revision: self.store.finish(self.revision)
            require(self.state['phase'] == 'complete', 'RELEASE_TERMINATED_WITHOUT_SUCCESS')
            self.outputs({'revision': self.revision, 'deploy': 'false'}); return
        latest, _ = self.store.json('last.json'); require(latest is not None, 'BASELINE_MISSING')
        selected = changes(latest['revision'], self.revision)
        if not selected:
            self.summary({'revision': self.revision, 'status': 'NO_RUNTIME_CHANGES', 'stages': 'build/publication/pause/migration/apply skipped'})
            self.outputs({'revision': self.revision, 'deploy': 'false'})
            return
        self.store.acquire(self.revision)
        if self.state is None:
            self.state = {'revision': self.revision, 'phase': 'preparing', 'operations': {}, 'baseline': latest['revision']}
            self.checkpoint()
        require(self.state['phase'] in ('preparing', 'prepared'), 'RESUME_DEPLOYMENT_REQUIRED')
        if self.state['phase'] == 'prepared':
            self.hydrate(); self.outputs(json.loads((self.root/'approval.json').read_text()) | {'deploy': 'true','deploy_action':'deploy', 'frontend_pointer': encoded(self.manifest['frontend']['pointer']).decode()})
            return
        if not (self.root/'candidate.json').exists():
            data, _ = self.store.get(self.remote('candidate.json'))
            require(data is not None, 'CI_ARTIFACT_UNAVAILABLE_FOR_RECOVERY')
            (self.root/'candidate.json').write_bytes(data)
            candidate = json.loads(data)
            for name in list(candidate['files'])+['session.zip']:
                require(name in ('java-image.tar','page.zip','worker.zip','ingress.zip','session.zip'), 'RECOVERY_ARTIFACT_PATH')
                value, _ = self.store.get(self.remote(name)); require(value is not None, 'RECOVERY_ARTIFACT_MISSING')
                (self.root/name).write_bytes(value)
        candidate = json.loads((self.root/'candidate.json').read_text()); self.verify_candidate(candidate)
        for name in ['candidate.json', *candidate['files'], 'session.zip']:
            if (self.root/name).exists(): self.upload(name)
        require(set(selected)-{'infrastructure', 'session'} <= set(candidate['components']), 'CI_ARTIFACT_SET_INCOMPLETE')
        image = latest['image_digest']
        if 'java' in selected:
            image = self.operation('publish', lambda: self.publish(candidate), lambda op: self.published_image(candidate['image_id']))['digest']
        artifacts = {}
        for key in LAMBDAS:
            name = key+'.zip'
            if key not in selected:
                data, _ = self.store.get(latest['artifacts'][key]['key']); require(data is not None, 'BASELINE_ARTIFACT_MISSING')
                (self.root/name).write_bytes(data)
                require(digest(data) == latest['artifacts'][key]['sha256'], 'BASELINE_ARTIFACT_HASH')
            require((self.root/name).is_file(), 'REQUIRED_ARTIFACT_MISSING')
            artifacts[key] = {'sha256': digest((self.root/name).read_bytes()), 'key': self.remote(name)}
            self.upload(name)
        migrations = {f.name: digest(f.read_bytes()) for f in Path('src/main/resources/db/migration').glob('V*__*.sql')}
        for name, value in latest['migrations'].items():
            require(migrations.get(name) == value, 'APPLIED_MIGRATION_CHANGED')
        pending = sorted(set(migrations)-set(latest['migrations']), key=lambda n: int(n.split('__')[0][1:]))
        migration_modes = declarations(pending, migrations)
        frontend = self.frontend_context()
        original = self.original()
        # Shared-image replacement retains currently recorded flags and private inputs.
        inputs = copy.deepcopy(self.config['inputs']); inputs['image_digest'] = image
        inputs['release_telegram_mapping_enabled'] = original['mapping']['State'] == 'Enabled'
        inputs['release_telegram_ingress_concurrency'] = -1 if original['concurrency'] is None else original['concurrency']
        inputs['release_archive_paths'] = self.stage_archives()
        inputs['frontend_release_bucket'] = self.store.bucket
        manifest = {'revision': self.revision, 'ci_run': self.ci_run, 'baseline': latest['revision'], 'components': selected,
                    'image_digest': image, 'image_id': self.state['operations'].get('publish',{}).get('result',{}).get('image_id',latest.get('image_id')), 'artifacts': artifacts, 'migrations': migrations, 'pending_migrations': pending,
                    'pause_telegram': bool(pending or set(selected) & {'worker', 'ingress'}),
                    'pause_schedules': list(self.config['schedules']) if pending or 'java' in selected else [],
                    'configuration_sha256': digest(encoded(self.config)), 'original_sha256': digest(encoded(original)),
                    'inputs_sha256': digest(encoded(inputs)), 'acl_contract': contracts(),
                    'restore_compatible_migrations': {name: migrations[name] for name, mode in migration_modes.items() if mode == 'compatible'},
                    'migration_modes': migration_modes,
                    'frontend': frontend, 'database_before': latest.get('database_invariants',self.config['database_invariants']),
                    'database_after': copy.deepcopy(latest.get('database_invariants',self.config['database_invariants']))}
        manifest['database_after']['worker_execute'] = sorted(e['grant'].split('FUNCTION ',1)[1].split(' TO ',1)[0].removeprefix('public.') for e in manifest['acl_contract'] if e['grant'].endswith('TO job_agent_telegram_worker'))
        (self.root/'inputs.json').write_bytes(encoded(inputs))
        (self.root/'original.json').write_bytes(encoded(original))
        self.initialize_tf()
        def plan():
            self.tf(['plan', '-input=false', '-var-file='+str(self.root/'inputs.json'), '-out='+str(self.root/'release.tfplan')], 'plan.log')
            self.tf(['show', '-json', str(self.root/'release.tfplan')], 'plan.json')
            return {'sha256': digest((self.root/'release.tfplan').read_bytes())}
        self.operation('plan', plan, repeatable=True)  # Read-only; a fresh hash always requires approval.
        manifest['plan_json_sha256']=digest((self.root/'plan.json').read_bytes())
        plan_json=json.loads((self.root/'plan.json').read_text())
        manifest['changes'] = plan_scope(plan_json, manifest)
        if any(c['permission_change'] for c in manifest['changes']):
            # Existing release IAM changes are task-ARN propagation, not authority edits.
            require(scheduler_templates_equal(latest['revision'],self.revision), 'POLICY_TEMPLATE_REVIEW_REQUIRED')
            policy_reference_contract(plan_json)
        (self.root/'manifest.json').write_bytes(encoded(manifest))
        approval = binding(manifest, (self.root/'release.tfplan').read_bytes())
        (self.root/'approval.json').write_bytes(encoded(approval))
        for name in ('manifest.json', 'approval.json', 'release.tfplan', 'plan.json', 'inputs.json', 'backend.json', 'original.json'):
            self.upload(name)
        self.state['phase'] = 'prepared'; self.state['approval'] = approval; self.checkpoint()
        self.outputs(approval | {'deploy': 'true','deploy_action':'deploy', 'frontend_pointer': encoded(frontend['pointer']).decode()})
        self.summary({'revision': self.revision, 'artifacts': artifacts, 'image_digest': image, 'approval': approval,
                      'changes': manifest['changes'], 'additive_sql_grants': [e['grant'] for e in manifest['acl_contract'] if e not in latest.get('acl_contract',[])], 'migration_versions': [n.split('__')[0] for n in pending], 'status': 'READY_FOR_COMPATIBILITY'})

    def outputs(self, values):
        if os.environ.get('GITHUB_OUTPUT'):
            with open(os.environ['GITHUB_OUTPUT'], 'a') as f:
                for key, value in values.items():
                    require(re.fullmatch('[a-z_][a-z0-9_]*', key) and not any(c in str(value) for c in ('\n','\r')), 'OUTPUT_INVALID')
                    f.write(f'{key}={value}\n')

    def summary(self, value):
        if os.environ.get('GITHUB_STEP_SUMMARY'):
            with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as f:
                f.write('## Job Agent production release\n```json\n'+json.dumps(value, indent=2)+'\n```\n')

    def sql(self, sql):
        for attempt in range(3):
            try:
                r = self.client('rds-data').execute_statement(resourceArn=self.config['cluster'], secretArn=self.config['migrator_secret'], database='job_agent', sql=sql)
                return r['records']
            except self.client('rds-data').exceptions.DatabaseResumingException:
                if attempt == 2:
                    raise ReleaseError('DATABASE_RESUME_UNRESOLVED') from None
                time.sleep(10)

    def schedule_request(self, original, state):
        keep = ('Name', 'GroupName', 'ScheduleExpression', 'ScheduleExpressionTimezone', 'FlexibleTimeWindow', 'Target', 'Description', 'StartDate', 'EndDate', 'KmsKeyArn', 'ActionAfterCompletion')
        request = {k: original[k] for k in keep if k in original}
        # JSON evidence serializes datetimes to strings; SDK requires dates parsed.
        from datetime import datetime
        for key in ('StartDate', 'EndDate'):
            if isinstance(request.get(key), str): request[key] = datetime.fromisoformat(request[key])
        request['State'] = state
        return request

    def ensure_paused_before_apply(self, original):
        self.verify_operational_state(original)
        live=self.original()
        telegram=not self.manifest['pause_telegram'] or (live['concurrency']==0 and live['mapping']['State']=='Disabled')
        schedules=all(live['schedules'][n]['State']=='DISABLED' for n in self.manifest['pause_schedules'])
        if not (telegram and schedules): self.pause(original)

    def pause(self, original):
        self.verify_operational_state(original)
        l = self.client('lambda')
        if self.manifest['pause_telegram']:
            self.desired('pause_ingress',
                lambda: l.get_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress').get('ReservedConcurrentExecutions') == 0,
                lambda: l.put_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress',ReservedConcurrentExecutions=0))
            self.desired('pause_mapping',
                lambda: l.get_event_source_mapping(UUID=self.config['mapping'])['State'] in ('Disabled','Disabling'),
                lambda: l.update_event_source_mapping(UUID=self.config['mapping'],Enabled=False))
            for _ in range(60):
                if l.get_event_source_mapping(UUID=self.config['mapping'])['State'] == 'Disabled': break
                time.sleep(2)
            else: raise ReleaseError('MAPPING_DISABLE_UNRESOLVED')
            time.sleep(max(original['worker_timeout'],original['ingress_timeout']))
        for name in self.manifest['pause_schedules']:
            self.desired('pause_'+name,
                lambda name=name: self.client('scheduler').get_schedule(Name=name)['State']=='DISABLED',
                lambda name=name: self.client('scheduler').update_schedule(**self.schedule_request(original['schedules'][name],'DISABLED')))
        if self.manifest['pause_schedules']:
            for _ in range(120):
                tasks=self.client('ecs').list_tasks(cluster=self.config['ecs_cluster'],desiredStatus='RUNNING')['taskArns']
                if not tasks: break
                time.sleep(10)
            else: raise ReleaseError('RUNNING_TASK_DRAIN_UNRESOLVED')
        paused = self.original()
        if self.manifest['pause_telegram']:
            require(paused['concurrency']==0 and paused['mapping']['State']=='Disabled','REQUIRED_PAUSE_NOT_CONFIRMED')
        require(all(paused['schedules'][n]['State']=='DISABLED' for n in self.manifest['pause_schedules']), 'REQUIRED_PAUSE_NOT_CONFIRMED')

    def locate_migration_task(self, definition):
        ecs = self.client('ecs'); found = []
        for status in ('RUNNING','STOPPED'):
            page = ecs.list_tasks(cluster=self.config['ecs_cluster'], family='job-agent-p5a-migrate',
                                  desiredStatus=status, maxResults=100)
            require(not page.get('nextToken'), 'MIGRATION_LOOKUP_REQUIRES_OPERATOR')
            if page['taskArns']:
                response = ecs.describe_tasks(cluster=self.config['ecs_cluster'], tasks=page['taskArns'])
                require(not response.get('failures'), 'MIGRATION_LOOKUP_UNAVAILABLE')
                found.extend(t['taskArn'] for t in response['tasks'] if
                             t.get('startedBy') == 'release-'+self.revision[:24] and
                             t['taskDefinitionArn'] == definition)
        found = list(set(found))
        require(len(found) <= 1, 'MULTIPLE_MIGRATION_TASKS')
        return found[0] if found else None

    def recorded_migration_task(self):
        operations = self.state['operations']
        definition = operations.get('migration_definition', {})
        require(definition.get('status') == 'done' and
                re.fullmatch(f'arn:aws:ecs:{REGION}:{ACCOUNT}:task-definition/job-agent-p5a-migrate:[0-9]+',
                             definition.get('result', '')), 'MIGRATION_IDENTITY_MISMATCH')
        definition = definition['result']
        require('migration_task' in operations, 'NO_RECORDED_MIGRATION')
        def never_launch(): raise ReleaseError('MIGRATION_REPLAY_FORBIDDEN')
        task = self.operation('migration_task', never_launch,
                              lambda op: self.locate_migration_task(definition))
        cluster = self.config['ecs_cluster']
        cluster_name = cluster.rsplit('/',1)[-1]
        require(re.fullmatch(f'arn:aws:ecs:{REGION}:{ACCOUNT}:task/{re.escape(cluster_name)}/[a-zA-Z0-9-]+', task),
                'MIGRATION_IDENTITY_MISMATCH')
        response = self.client('ecs').describe_tasks(cluster=cluster, tasks=[task])
        require(not response.get('failures') and len(response.get('tasks', [])) == 1, 'MIGRATION_TASK_UNAVAILABLE')
        value = response['tasks'][0]
        require(value.get('taskArn') == task and value.get('clusterArn') == cluster and
                value.get('taskDefinitionArn') == definition and
                value.get('startedBy') == 'release-'+self.revision[:24], 'MIGRATION_IDENTITY_MISMATCH')
        return value

    def stop_recorded_migration(self):
        """Record blocking intent only when this controller may issue StopTask."""
        task = self.recorded_migration_task()
        stop = self.state['operations'].get('migration_stop')
        if stop:
            require(stop.get('task') == task['taskArn'] and
                    stop.get('definition') == task['taskDefinitionArn'], 'MIGRATION_IDENTITY_MISMATCH')
        if task['lastStatus'] != 'STOPPED':
            # An external stop or natural exit is not our StopTask attempt.
            # Once our intent exists it stays conservative even after runner loss.
            if task.get('desiredStatus') != 'STOPPED':
                if stop is None:
                    stop = {'status':'intent','task':task['taskArn'], 'definition':task['taskDefinitionArn'],
                            'outcome':'requested','attempts':0}
                    self.state['operations']['migration_stop'] = stop
                stop.update(status='intent', outcome='requested', attempts=stop['attempts']+1)
                self.checkpoint()  # Durable intent precedes the external call.
                try:
                    self.client('ecs').stop_task(cluster=self.config['ecs_cluster'], task=task['taskArn'],
                                                 reason='Job Agent release migration deadline or approved recovery')
                except Exception as error:
                    stop.update(outcome='unconfirmed', error=error_category(error))
                    self.checkpoint()
            for _ in range(30):
                task = self.recorded_migration_task()
                if task['lastStatus'] == 'STOPPED': break
                time.sleep(2)
        if task['lastStatus'] != 'STOPPED':
            if stop is not None:
                stop.update(status='intent', outcome='unconfirmed')
            else:
                self.state['migration_stop_observation'] = {'outcome':'stopping_unconfirmed'}
            self.checkpoint()
            raise ReleaseError('MIGRATION_STOP_UNCONFIRMED')
        if stop is None:
            containers = task.get('containers', [])
            exit_code = containers[0].get('exitCode') if len(containers) == 1 else None
            self.state['migration_stop_observation'] = {'outcome':'already_exited','exit_code':exit_code}
            self.checkpoint()
            return {'stop':'not_attempted','outcome':'already_exited','exit_code':exit_code,
                    'processing':'PAUSED_NORMAL_VERIFICATION_REQUIRED'}
        stop.update(status='done', outcome='stopped'); self.checkpoint()
        # A stopped task may have committed some migrations. Read back, do not
        # infer rollback, mark migration_verified, reopen traffic or relaunch.
        try:
            rows = self.sql('SELECT version,script,checksum,success FROM public.flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank')
        except Exception:
            stop['flyway_read'] = 'unconfirmed'; self.checkpoint()
            raise ReleaseError('STOPPED_MIGRATION_FLYWAY_UNCONFIRMED') from None
        stop.update(flyway_read='confirmed', flyway_history=rows); self.checkpoint()
        return {'stop':'confirmed','flyway_read':'confirmed','processing':'NOT_RESTORED_REVIEW_REQUIRED'}

    def migration_deadline_result(self):
        # A task may exit between the wait-loop read and this fresh identity read.
        self.stop_recorded_migration()
        require('migration_stop' not in self.state['operations'], 'MIGRATION_DEADLINE_STOPPED_REQUIRES_REVIEW')
        return self.recorded_migration_task()

    def stop_migration(self, approval):
        """Approval-gated recovery for the recorded task after original runner loss."""
        self.verify_github(); self.verify_environment(); self.store.acquire(self.revision)
        require(self.state and self.state['phase'] == 'deploying', 'RELEASE_NOT_DEPLOYING')
        self.hydrate()
        verify_binding(approval, self.manifest, (self.root/'release.tfplan').read_bytes())
        require(self.state['approval'] == approval and self.manifest['ci_run'] == self.ci_run and
                self.manifest['configuration_sha256'] == digest(encoded(self.config)), 'PREPARED_CONFIGURATION_CHANGED')
        result = self.stop_recorded_migration()
        status = 'MIGRATION_ALREADY_EXITED_NORMAL_VERIFICATION_REQUIRED' if result['stop'] == 'not_attempted' else 'MIGRATION_STOPPED_REVIEW_REQUIRED'
        self.summary({'revision':self.revision,'status':status, **result})

    def irreversible_snapshot(self):
        if 'irreversible' not in self.manifest.get('migration_modes', {}).values():
            return
        cluster = self.config['cluster'].rsplit(':', 1)[-1]
        name = 'job-agent-release-' + self.revision
        rds = self.client('rds')

        def observe():
            try:
                rows = rds.describe_db_cluster_snapshots(DBClusterSnapshotIdentifier=name)['DBClusterSnapshots']
            except rds.exceptions.DBClusterSnapshotNotFoundFault:
                return None
            require(len(rows) == 1 and rows[0]['DBClusterIdentifier'] == cluster and
                    rows[0]['DBClusterSnapshotIdentifier'] == name, 'MIGRATION_SNAPSHOT_IDENTITY')
            return rows[0]

        def ready():
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline:
                snapshot = observe()
                if snapshot is None:
                    return None
                if snapshot['Status'] == 'available':
                    return {'snapshot': name}
                require(snapshot['Status'] in ('creating', 'copying'), 'MIGRATION_SNAPSHOT_FAILED')
                time.sleep(10)
            return None

        def create():
            if observe() is None:
                snapshots = rds.describe_db_cluster_snapshots(DBClusterIdentifier=cluster, SnapshotType='manual',
                                                               MaxRecords=100)
                retained = [row for row in snapshots['DBClusterSnapshots']
                            if row['DBClusterSnapshotIdentifier'].startswith('job-agent-release-')]
                require(not snapshots.get('Marker') and len(retained) < 2, 'SNAPSHOT_RETENTION_REVIEW_REQUIRED')
                rds.create_db_cluster_snapshot(DBClusterSnapshotIdentifier=name, DBClusterIdentifier=cluster)
            result = ready()
            require(result is not None, 'MIGRATION_SNAPSHOT_UNCONFIRMED')
            return result

        self.operation('pre_migration_snapshot', create, lambda op: ready())

    def migrate(self):
        require('migration_stop' not in self.state['operations'], 'MIGRATION_STOP_REQUIRES_OPERATOR_REVIEW')
        rows = self.sql('SELECT version,script,checksum,success FROM public.flyway_schema_history WHERE version IS NOT NULL ORDER BY installed_rank')
        require(all(r[3].get('booleanValue') is True for r in rows), 'FLYWAY_HISTORY_FAILED')
        applied = {r[1]['stringValue'] for r in rows}
        expected = set(self.manifest['migrations'])
        require(applied <= expected, 'UNEXPECTED_APPLIED_MIGRATION')
        pending = expected-applied
        require(pending <= set(self.manifest['pending_migrations']), 'MIGRATION_INTENT_CHANGED')
        if not pending and 'migration_task' not in self.state['operations']:
            require(not self.manifest['pending_migrations'], 'MIGRATION_OUTCOME_RECONCILIATION_REQUIRED')
            return
        ecs = self.client('ecs')
        def register():
            old = ecs.describe_task_definition(taskDefinition='job-agent-p5a-migrate')['taskDefinition']
            allowed = set(ecs.meta.service_model.operation_model('RegisterTaskDefinition').input_shape.members)
            request = {k: v for k, v in old.items() if k in allowed}
            require(len(request['containerDefinitions']) == 1, 'MIGRATION_DEFINITION_SHAPE')
            request['containerDefinitions'][0]['image'] = IMAGE_REPO+'@'+self.manifest['image_digest']
            self.state['migration_request'] = request; self.checkpoint()
            return ecs.register_task_definition(**request)['taskDefinition']['taskDefinitionArn']
        def locate_definition(op):
            request=self.state.get('migration_request')
            if not request:return None
            found=[]
            response=ecs.list_task_definitions(familyPrefix='job-agent-p5a-migrate',status='ACTIVE',sort='DESC',maxResults=10)
            for arn in response['taskDefinitionArns']:
                current=ecs.describe_task_definition(taskDefinition=arn)['taskDefinition']
                allowed=set(ecs.meta.service_model.operation_model('RegisterTaskDefinition').input_shape.members)
                if {k:v for k,v in current.items() if k in allowed}==request:found.append(arn)
            require(len(found)<=1, 'MULTIPLE_MATCHING_MIGRATION_DEFINITIONS')
            return found[0] if found else None
        definition = self.operation('migration_definition', register, locate_definition)
        def launch():
            r = ecs.run_task(cluster=self.config['ecs_cluster'], taskDefinition=definition, launchType='FARGATE', count=1,
                clientToken='release-'+self.revision, startedBy='release-'+self.revision[:24], networkConfiguration=self.config['network'])
            require(not r.get('failures') and len(r.get('tasks', [])) == 1, 'MIGRATION_LAUNCH_UNKNOWN')
            return r['tasks'][0]['taskArn']
        if 'migration_deadline_at' not in self.state:
            require('migration_task' not in self.state['operations'], 'MIGRATION_DEADLINE_UNAVAILABLE')
            self.state['migration_deadline_at'] = time.time() + 1200
            self.checkpoint()
        self.operation('migration_task', launch, lambda op: self.locate_migration_task(definition))
        for _ in range(120):
            t = self.recorded_migration_task()
            if t['lastStatus'] == 'STOPPED': break
            if time.time() >= self.state['migration_deadline_at']:
                t = self.migration_deadline_result()
                break
            time.sleep(min(10, max(0, self.state['migration_deadline_at'] - time.time())))
        else:
            t = self.migration_deadline_result()
        require(t['lastStatus'] == 'STOPPED' and t['taskDefinitionArn'] == definition and len(t['containers']) == 1 and
                t.get('stopCode') in (None, 'EssentialContainerExited') and
                t['containers'][0].get('exitCode') == 0 and t['containers'][0].get('imageDigest') == self.manifest['image_digest'], 'MIGRATION_FAILED')
        after = self.sql('SELECT script,success FROM public.flyway_schema_history WHERE version IS NOT NULL')
        require({r[0]['stringValue'] for r in after if r[1].get('booleanValue')} == expected, 'FLYWAY_OUTCOME_MISMATCH')

    def invariants(self, before=False):
        result = self.sql("""SELECT json_build_object(
 'boundary',(SELECT row_to_json(b) FROM public.telegram_intake_boundary b),
 'worker_execute',(SELECT json_agg(p.oid::regprocedure::text ORDER BY p.oid::regprocedure::text) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND has_function_privilege('job_agent_telegram_worker',p.oid,'EXECUTE')),
 'worker_direct',EXISTS(SELECT FROM pg_class t JOIN pg_namespace n ON n.oid=t.relnamespace JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum>0 AND NOT a.attisdropped WHERE n.nspname='public' AND t.relkind IN ('r','p','v','m') AND (has_table_privilege('job_agent_telegram_worker',t.oid,'SELECT,INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER') OR has_column_privilege('job_agent_telegram_worker',t.oid,a.attnum,'SELECT,INSERT,UPDATE,REFERENCES'))))::text""")
        value = json.loads(result[0][0]['stringValue'])
        expected=copy.deepcopy(self.manifest['database_before' if before else 'database_after'])
        if before and self.state.get('phase') in ('deploying', 'restoring'):
            # A crash may follow a subset of explicitly approved additive grants.
            actual=set(value['worker_execute']);old=set(expected['worker_execute']);new=set(self.manifest['database_after']['worker_execute'])
            require(old <= actual <= new, 'UNEXPECTED_WORKER_EXECUTE')
            expected['worker_execute']=value['worker_execute']
        require(value == expected, 'BOUNDARY_OR_ACL_CHANGED')
        return value

    def restore(self, original, deployed_state):
        l = self.client('lambda')
        if self.manifest['pause_telegram']:
            wanted=original['concurrency']
            self.desired('restore_ingress',
                lambda: l.get_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress').get('ReservedConcurrentExecutions')==wanted,
                lambda: l.delete_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress') if wanted is None else l.put_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress',ReservedConcurrentExecutions=wanted))
            enabled=original['mapping']['State']=='Enabled'
            self.desired('restore_mapping',
                lambda: l.get_event_source_mapping(UUID=self.config['mapping'])['State']==original['mapping']['State'],
                lambda: l.update_event_source_mapping(UUID=self.config['mapping'],Enabled=enabled))
        for name in self.manifest['pause_schedules']:
            current=self.client('scheduler').get_schedule(Name=name);desired=original['schedules'][name]['State']
            self.desired('restore_'+name,
                lambda name=name,desired=desired: self.client('scheduler').get_schedule(Name=name)['State']==desired,
                lambda current=current,desired=desired: self.client('scheduler').update_schedule(**self.schedule_request(current,desired)))

    def wait_restored(self, original):
        for _ in range(60):
            if self.client('lambda').get_event_source_mapping(UUID=self.config['mapping'])['State']==original['mapping']['State']: return
            time.sleep(2)
        raise ReleaseError('MAPPING_RESTORE_UNRESOLVED')

    def verify_live(self, original):
        l = self.client('lambda')
        for key, (_, name, _, _) in LAMBDAS.items():
            names = [name, 'job-agent-p5a-vacancy-feedback'] if key == 'page' else [name]
            expected = base64.b64encode(bytes.fromhex(self.manifest['artifacts'][key]['sha256'])).decode()
            for function in names:
                current = l.get_function_configuration(FunctionName=function)
                require(current['State'] == 'Active' and current['LastUpdateStatus'] == 'Successful' and current['CodeSha256'] == expected, 'DEPLOYED_ARTIFACT_MISMATCH')
        require(l.get_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress').get('ReservedConcurrentExecutions') == original['concurrency'], 'CONCURRENCY_NOT_RESTORED')
        current = l.get_event_source_mapping(UUID=self.config['mapping'])
        require(current['State'] == original['mapping']['State'], 'MAPPING_NOT_RESTORED')
        for key in ('BatchSize', 'MaximumBatchingWindowInSeconds', 'FunctionResponseTypes', 'ScalingConfig', 'EventSourceArn'):
            require(current.get(key) == original['mapping'].get(key), 'MAPPING_SETTINGS_CHANGED')
        for name, before in original['schedules'].items():
            current = self.client('scheduler').get_schedule(Name=name)
            for key in ('State', 'ScheduleExpression', 'ScheduleExpressionTimezone', 'FlexibleTimeWindow'):
                require(current.get(key) == before.get(key), 'SCHEDULE_NOT_RESTORED')
        self.invariants()

    def verify_policies(self, deployed):
        def canonical(v):
            if isinstance(v,dict): return {k:canonical(x) for k,x in sorted(v.items())}
            if isinstance(v,list): return sorted([canonical(x) for x in v],key=lambda x:json.dumps(x,sort_keys=True))
            return v
        changed={c['address'] for c in self.manifest['changes'] if c['permission_change']}
        for resource in deployed['resources']:
            if resource.get('mode')!='managed': continue
            for instance in resource['instances']:
                address=resource['type']+'.'+resource['name']+(('['+json.dumps(instance['index_key'])+']') if 'index_key' in instance else '')
                if address not in changed:continue
                value=instance['attributes']
                if resource['type']=='aws_iam_role_policy':
                    actual=self.client('iam').get_role_policy(RoleName=value['role'],PolicyName=value['name'])['PolicyDocument']
                elif resource['type']=='aws_sqs_queue_policy':
                    actual=json.loads(self.client('sqs').get_queue_attributes(QueueUrl=value['queue_url'],AttributeNames=['Policy'])['Attributes']['Policy'])
                else:raise ReleaseError('UNREVIEWED_PERMISSION_RESOURCE')
                require(canonical(actual)==canonical(json.loads(value['policy'])), 'ACTUAL_POLICY_MISMATCH')

    def rollback_lambda_release(self, original, baseline):
        # A Lambda-only smoke failure can revert the precise prior packages.
        # An unknown apply outcome or a migration is always an operator decision.
        require(self.state.get('smoke_failed') is True and not self.manifest['pending_migrations']
                and set(self.manifest['components']) <= set(LAMBDAS)
                and self.state['operations'].get('apply', {}).get('status') == 'done',
                'AUTOMATIC_ROLLBACK_NOT_SAFE')
        require(baseline['revision'] == self.manifest['baseline'] and
                self.store.json('last.json')[0] == baseline, 'ROLLBACK_BASELINE_CHANGED')
        self.verify_frontend_fence()
        self.verify_operational_state(original)
        paths = {'page': './.vacancy-page.zip', 'worker': './.telegram-worker.zip',
                 'ingress': './.telegram-ingress.zip', 'session': './../page/session/.session.zip'}
        by_address = {}
        for key, path in paths.items():
            previous = baseline['artifacts'][key]
            raw, _ = self.store.get(previous['key'])
            require(raw is not None and digest(raw) == previous['sha256'], 'ROLLBACK_ARTIFACT_HASH')
            destination = Path('infra/terraform') / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(raw)
            by_address[LAMBDAS[key][0]] = base64.b64encode(bytes.fromhex(previous['sha256'])).decode()
        by_address['vacancy_feedback'] = by_address['vacancy_page']
        plan_name = 'rollback.tfplan'
        if 'rollback_plan_sha256' not in self.state:
            require(self.original() == original, 'ROLLBACK_PLAN_REQUIRES_RESTORED_PROCESSING')
            self.tf(['plan', '-input=false', '-var-file='+str(self.root/'inputs.json'),
                     '-out='+str(self.root/plan_name)], 'rollback-plan.log')
            self.tf(['show', '-json', str(self.root/plan_name)], 'rollback-plan.json')
            plan = json.loads((self.root/'rollback-plan.json').read_text())
            scope = plan_scope(plan, self.manifest)
            require(scope and all(item['address'].startswith('aws_lambda_function.') and
                                  item['actions'] == ['update'] for item in scope), 'ROLLBACK_PLAN_SCOPE')
            for item in plan['resource_changes']:
                if item['mode'] != 'managed' or item['change']['actions'] == ['no-op']:
                    continue
                require(item['name'] in by_address and item['change']['after']['source_code_hash'] == by_address[item['name']],
                        'ROLLBACK_PLAN_HASH')
                change = item['change']
                code_fields = {'source_code_hash', 'source_code_size', 'filename', 'last_modified', 'version',
                               'qualified_arn', 'qualified_invoke_arn', 'code_sha256'}
                require(all(field in code_fields or change['before'].get(field) == change['after'].get(field)
                            for field in set(change['before']) | set(change['after'])), 'ROLLBACK_NON_CODE_CHANGE')
            self.state['rollback_plan_sha256'] = digest((self.root/plan_name).read_bytes())
            self.state['rollback_plan_json_sha256'] = digest((self.root/'rollback-plan.json').read_bytes())
            self.upload(plan_name); self.upload('rollback-plan.json'); self.checkpoint()
        else:
            for name in (plan_name, 'rollback-plan.json'):
                raw, _ = self.store.get(self.remote(name))
                require(raw is not None, 'ROLLBACK_PLAN_UNAVAILABLE')
                (self.root/name).write_bytes(raw)
        require(digest((self.root/plan_name).read_bytes()) == self.state['rollback_plan_sha256']
                and digest((self.root/'rollback-plan.json').read_bytes()) == self.state['rollback_plan_json_sha256'],
                'ROLLBACK_PLAN_CHANGED')

        def apply():
            self.verify_frontend_fence()
            self.tf(['apply', '-input=false', str(self.root/plan_name)], 'rollback-apply.log')
            return {'exit_code': 0}

        def reconcile(_):
            self.tf(['state', 'pull'], 'rollback-state.json')
            observed = json.loads((self.root/'rollback-state.json').read_text())
            plan = json.loads((self.root/'rollback-plan.json').read_text())
            return {'exit_code': 0, 'reconciled_from_state': True} if applied_plan_matches(plan, observed) else None

        if 'rollback_apply' not in self.state['operations']:
            self.tf(['state', 'pull'], 'rollback-before.json')
            with zipfile.ZipFile(self.root/plan_name) as archive:
                saved = json.loads(archive.read('tfstate'))
            live = json.loads((self.root/'rollback-before.json').read_text())
            require((saved['serial'], saved['lineage']) == (live['serial'], live['lineage']),
                    'STALE_ROLLBACK_PLAN')
            self.pause(original)
            self.ensure_paused_before_apply(original)
        self.operation('rollback_apply', apply, reconcile)
        self.tf(['state', 'pull'], 'rollback-state.json')
        deployed = json.loads((self.root/'rollback-state.json').read_text())
        for key, (_, function, _, _) in LAMBDAS.items():
            names = [function, 'job-agent-p5a-vacancy-feedback'] if key == 'page' else [function]
            for name in names:
                actual = self.client('lambda').get_function_configuration(FunctionName=name)
                expected = base64.b64encode(bytes.fromhex(baseline['artifacts'][key]['sha256'])).decode()
                require(actual['State'] == 'Active' and actual['LastUpdateStatus'] == 'Successful'
                        and actual['CodeSha256'] == expected, 'ROLLBACK_PACKAGE_UNVERIFIED')
        self.restore(original, deployed)
        self.wait_restored(original)
        self.verify_operational_state(original)
        self.invariants()
        try:
            self.post_deploy_smoke()
        except Exception as error:
            from urllib.error import HTTPError, URLError

            # Only an observed health failure on an already failed baseline can
            # permit a forward fix. Integrity/authorization errors stay locked.
            health_failure = (isinstance(error, ReleaseError) and str(error) in (
                'PAGE_DATABASE_SMOKE_FAILED', 'PAGE_CONFIG_INVALID', 'PUBLIC_API_TEMPORARILY_UNAVAILABLE'))
            if isinstance(error, HTTPError):
                health_failure = error.code in (408, 429, 500, 502, 503, 504)
            elif isinstance(error, (URLError, TimeoutError, json.JSONDecodeError)):
                health_failure = True
            if baseline.get('recovery_required') is not True or not health_failure:
                raise
            require(self.state['operations']['rollback_apply']['status'] == 'done', 'ROLLBACK_OUTCOME_UNCONFIRMED')
            require(self.original() == original, 'ROLLBACK_PROCESSING_NOT_RESTORED')
            self.invariants()
            self.verify_frontend_fence()
            require(self.store.json('last.json')[0] == baseline, 'ROLLBACK_BASELINE_CHANGED')
            active, _ = self.store.json('active.json')
            require(active and active['release'] == self.revision, 'LOCK_OWNER_MISMATCH')
            self.state['rollback_smoke_failure'] = error_category(error)
            self.state['phase'] = 'restored'; self.checkpoint()
            self.store.finish(self.revision)
            self.summary({'revision': self.revision, 'status': 'LAMBDA_ROLLBACK_FORWARD_FIX_REQUIRED'})
            raise
        self.state['phase'] = 'restored'; self.checkpoint()
        self.store.finish(self.revision)
        self.summary({'revision': self.revision, 'status': 'LAMBDA_ROLLBACK_VERIFIED'})

    def automatic_recovery(self):
        active, _ = self.store.json('active.json')
        if not active or active.get('release') != self.revision or not self.state:
            return
        phase = self.state.get('phase')
        if phase in ('preparing', 'prepared') and set(self.state['operations']) <= {'publish', 'plan'}:
            self.abandon()
        elif phase in ('deploying', 'restoring'):
            if self.state.get('smoke_failed'):
                self.hydrate()
                self.initialize_tf()
                original = json.loads((self.root/'original.json').read_text())
                latest, _ = self.store.json('last.json')
                self.rollback_lambda_release(original, latest)
            else:
                self.restore_release(self.state['approval'])

    def deploy(self, approval):
        self.verify_github(); self.verify_environment()
        require(self.state is not None and self.state['phase'] in ('prepared', 'deploying', 'verified'), 'RELEASE_NOT_PREPARED')
        self.store.acquire(self.revision)
        self.hydrate()
        verify_binding(approval, self.manifest, (self.root/'release.tfplan').read_bytes())
        require('rollback_apply' not in self.state['operations'], 'ROLLBACK_RECOVERY_REQUIRED')
        if self.state.get('smoke_failed'):
            require(self.state['operations'].get('apply', {}).get('status') == 'done',
                    'SMOKE_RESUME_APPLY_UNCONFIRMED')
        require(self.state['approval'] == approval and self.manifest['ci_run'] == self.ci_run and
                self.manifest['configuration_sha256'] == digest(encoded(self.config)), 'PREPARED_CONFIGURATION_CHANGED')
        for key in LAMBDAS:
            require(digest((self.root/(key+'.zip')).read_bytes()) == self.manifest['artifacts'][key]['sha256'], 'DEPLOY_ARCHIVE_CHANGED')
        latest, latest_etag = self.store.json('last.json')
        require(latest['revision'] in (self.manifest['baseline'], self.revision), 'OBSOLETE_PREPARED_RELEASE')
        for file,field in (('original.json','original_sha256'),('inputs.json','inputs_sha256'),('plan.json','plan_json_sha256')):
            require(digest((self.root/file).read_bytes())==self.manifest[field], 'APPROVED_PRIVATE_EVIDENCE_CHANGED')
        original = json.loads((self.root/'original.json').read_text())
        if 'apply' not in self.state['operations']:
            self.frontend_compatibility()
        self.stage_archives()
        self.initialize_tf()
        self.tf(['state', 'pull'], 'state-before.json')
        if 'apply' not in self.state['operations']:
            with zipfile.ZipFile(self.root/'release.tfplan') as z: saved = json.loads(z.read('tfstate'))
            live = json.loads((self.root/'state-before.json').read_text())
            require((saved['serial'], saved['lineage']) == (live['serial'], live['lineage']), 'STALE_PLAN_REAPPROVAL_REQUIRED')
            self.verify_frontend_fence()
            self.verify_operational_state(original)
        if self.state['phase'] == 'verified':
            self.verify_live(original)
            self.verify_policies(json.loads((self.root/'state-before.json').read_text()))
            self.post_deploy_smoke()
            self.finalize(approval,original,latest,latest_etag)
            return
        def reconcile_apply(op):
            outcome=self.assess_apply()
            require(outcome=='applied', 'UNCHANGED_FAILED_APPLY_RESTORE_REQUIRES_APPROVAL' if outcome=='unchanged' else 'PARTIAL_APPLY_REQUIRES_REVIEWED_CORRECTION')
            return {'exit_code':0,'reconciled_from_state':True}
        if 'apply' in self.state['operations']:
            self.operation('apply', lambda: None, reconcile_apply)
        else:
            self.invariants(before=not self.state.get('acl_verified',False))
            self.state['phase'] = 'deploying'; self.checkpoint()
            self.pause(original)
            if self.manifest['pending_migrations'] and not self.state.get('migration_verified'):
                self.verify_frontend_fence()
                self.irreversible_snapshot()
                self.migrate(); self.state['migration_verified'] = True; self.checkpoint()
            if not self.state.get('acl_verified'):
                required = self.manifest['acl_contract']
                have = json.loads(self.sql(acl_query(required))[0][0]['stringValue'])
                for entry in required:
                    key = digest(entry['grant'].encode())[:16]
                    if not have[key]:
                        def grant(entry=entry):
                            self.sql(entry['grant']); return True
                        def observe(op, entry=entry):
                            return True if self.sql('SELECT '+entry['check'])[0][0].get('booleanValue') is True else None
                        self.operation('grant_'+key, grant, observe)
                require(all(json.loads(self.sql(acl_query(required))[0][0]['stringValue']).values()), 'REQUIRED_ACL_MISSING')
                self.invariants(); self.state['acl_verified'] = True; self.checkpoint()
            self.ensure_paused_before_apply(original)
            def apply():
                (self.root/'apply-before.json').write_bytes((self.root/'state-before.json').read_bytes()); self.upload('apply-before.json')
                try:
                    self.verify_frontend_fence()
                    self.tf(['apply', '-input=false', str(self.root/'release.tfplan')], 'apply.log')
                except ReleaseError as error:
                    if str(error)=='COMMAND_FAILED':
                        self.state['apply_failed_exit']=True; self.checkpoint()
                    raise
                self.verify_frontend_fence()
                return {'exit_code': 0}
            (self.root/'apply-before-live.json').write_bytes(encoded(self.refreshed_values('apply-before-refresh'))); self.upload('apply-before-live.json')
            self.operation('apply', apply, reconcile_apply)  # Never reissue an uncertain apply.
        self.tf(['state', 'pull'], 'state-after.json')
        deployed = json.loads((self.root/'state-after.json').read_text())
        # Terraform waits for Lambda updates; verify hashes before reopening processing.
        for key in ('worker', 'ingress'):
            current = self.client('lambda').get_function_configuration(FunctionName=LAMBDAS[key][1])
            require(current['State'] == 'Active' and current['LastUpdateStatus'] == 'Successful' and current['CodeSha256'] == base64.b64encode(bytes.fromhex(self.manifest['artifacts'][key]['sha256'])).decode(), 'COMPATIBLE_DEPLOYMENT_NOT_CONFIRMED')
        self.restore(original, deployed)
        self.wait_restored(original)
        self.verify_live(original)
        self.verify_policies(deployed)
        try:
            self.post_deploy_smoke()
        except Exception:
            self.state['smoke_failed'] = True; self.checkpoint()
            raise
        self.state.pop('smoke_failed', None)
        self.state['baseline_before_finalization'] = latest if latest['revision'] != self.revision else self.state['baseline_before_finalization']
        self.state['phase'] = 'verified'; self.checkpoint()
        self.finalize(approval,original,latest,latest_etag)

    @staticmethod
    def marker_error(error):
        from urllib.error import HTTPError
        if isinstance(error,HTTPError):
            # Rate-limit 403 is retryable; authentication/validation rejection is
            # definitive. Never persist response bodies, URLs or header values.
            limited=error.code==403 and (error.headers.get('Retry-After') is not None or error.headers.get('X-RateLimit-Remaining')=='0') if error.headers else False
            if 400 <= error.code < 500 and error.code not in (408,429) and not limited:
                return 'permanently_rejected','GITHUB_REJECTED'
            return 'uncertain','GITHUB_TRANSIENT_OR_UNCERTAIN'
        return 'uncertain','GITHUB_OUTCOME_UNCERTAIN'

    def deployment_marker(self, approval):
        """Best-effort metadata only; journal writes deliberately remain blocking.

        Three durable attempts across resumes, each with reconciliation before
        creation. A lost HTTP response never becomes a claimed created marker.
        """
        require(self.state['phase']=='verified','PRODUCTION_NOT_VERIFIED')
        op=self.state['operations'].setdefault('deployment_marker',{'status':'intent','attempts':0})
        if op['status']=='intent' and 'attempts' not in op:
            op['creation_uncertain']=True  # Legacy create intent may have reached GitHub.
        if op.get('status')=='done' and isinstance(op.get('result'),dict):
            result=op['result']
        else:
            # Compatibility with the previously journaled integer marker ID.
            marker=op.get('deployment_id') or (op.get('result') if isinstance(op.get('result'),int) else None)
            result=op.get('result',{'outcome':'confirmed' if marker else 'uncertain','status_outcome':'uncertain','category':'GITHUB_OUTCOME_UNCERTAIN'})
            for _ in range(op.get('attempts',0),3):
                op['attempts']=op.get('attempts',0)+1
                self.checkpoint()  # Durability failures remain blocking.
                failure=None
                need_create=False
                if marker is None:
                    try:
                        listed=github('/repos/'+REPOSITORY+'/deployments?task=job-agent-release&environment=production&per_page=100',self.token)
                        require(isinstance(listed,list),'INVALID_MARKER_RESPONSE')
                        found=[d for d in listed if d['sha']==self.revision and d.get('payload',{}).get('manifest_sha256')==approval['manifest_sha256']]
                        require(len(found)<=1,'MULTIPLE_DEPLOYMENT_MARKERS')
                        if found:
                            require(type(found[0].get('id')) is int and found[0]['id']>0,'INVALID_MARKER_RESPONSE')
                            marker=found[0]['id']
                        else: need_create=True
                    except Exception as error:
                        outcome,category=self.marker_error(error)
                        if isinstance(error,ReleaseError) and str(error)=='MULTIPLE_DEPLOYMENT_MARKERS':category='MULTIPLE_DEPLOYMENT_MARKERS'
                        failure={'outcome':outcome,'category':category}
                if need_create:
                    earlier_uncertain=op.get('creation_uncertain',False)
                    op['creation_uncertain']=True
                    self.checkpoint()  # Lost create response must be reconciled, not asserted absent.
                    try:
                        response=github('/repos/'+REPOSITORY+'/deployments',self.token,'POST',{'ref':self.revision,'task':'job-agent-release','environment':'production','auto_merge':False,'required_contexts':[],'payload':{'manifest_sha256':approval['manifest_sha256']}})
                        require(type(response.get('id')) is int and response['id']>0,'INVALID_MARKER_RESPONSE')
                        marker=response['id']
                    except Exception as error:
                        outcome,category=self.marker_error(error)
                        if outcome=='permanently_rejected':op['creation_uncertain']=earlier_uncertain
                        failure={'outcome':outcome,'category':category}
                if marker is not None:
                    op['deployment_id']=marker;op['creation_uncertain']=False
                    self.checkpoint()
                    try:
                        github('/repos/'+REPOSITORY+f'/deployments/{marker}/statuses',self.token,'POST',{'state':'success','description':'Verified artifacts and restored operational states'})
                        result={'outcome':'confirmed','deployment_id':marker,'status_outcome':'confirmed','category':'GITHUB_CONFIRMED'}
                    except Exception as error:
                        outcome,category=self.marker_error(error)
                        result={'outcome':'confirmed','deployment_id':marker,'status_outcome':outcome,'category':category}
                        failure={'outcome':outcome,'category':category}
                else:
                    result={'outcome':'uncertain' if op.get('creation_uncertain') else failure['outcome'],
                            'request_outcome':failure['outcome'],'status_outcome':'not_attempted','category':failure['category']}
                op['result']=result
                self.checkpoint()
                if failure is None or failure['outcome']=='permanently_rejected' or result['category']=='MULTIPLE_DEPLOYMENT_MARKERS': break
                if op['attempts']<3: time.sleep(1)
            op['status']='done';op['result']=result
            self.checkpoint()
        if result['outcome']!='confirmed' or result['status_outcome']!='confirmed':
            # Constant text only: never expose provider exceptions/private payloads.
            print('::warning::GITHUB_DEPLOYMENT_MARKER_UNCONFIRMED — production verified; see journal marker outcome')
        return result

    def finalize(self, approval, original, latest, latest_etag):
        # Reporting/retention failures resume here, without pausing, migrating or applying.
        prior = self.state['baseline_before_finalization']
        baseline = {k: self.manifest[k] for k in ('revision', 'image_digest', 'image_id', 'artifacts', 'migrations', 'acl_contract')}
        baseline['database_invariants'] = self.manifest['database_after']
        if latest['revision'] != self.revision:
            self.store.put('last.json', encoded(baseline), latest_etag)
        marker=self.deployment_marker(approval)
        previous, previous_etag = self.store.json('previous.json')
        if previous is None or previous['revision'] != prior['revision']:
            if previous:
                for artifact in previous['artifacts'].values(): self.tag_completed(artifact['key'])
            self.store.put('previous.json', encoded(prior), previous_etag, create=previous is None)
        self.archive_evidence(completed=True)
        self.state['phase'] = 'complete'; self.checkpoint()
        self.store.finish(self.revision)
        self.summary({'revision': self.revision, 'image_digest': self.manifest['image_digest'], 'components': self.manifest['components'],
                      'status': 'DEPLOYED_AND_RESTORED',
                      'github_marker':marker,
                      'artifacts':self.manifest['artifacts'],
                      'stages':{'image':'published' if 'java' in self.manifest['components'] else 'reused',
                                'migration':'verified' if self.manifest['pending_migrations'] else 'skipped',
                                'apply':'verified', 'grant_count':sum(name.startswith('grant_') for name in self.state['operations'])},
                      'operational_states':{'ingress_concurrency':'UNRESERVED' if original['concurrency'] is None else original['concurrency'],
                                            'mapping':original['mapping']['State'],
                                            'schedules':{k:v['State'] for k,v in original['schedules'].items()}},
                      'owner_acceptance': 'Required only for changed user-visible behaviour',
                      'evidence': 'Private release evidence; raw plan/state are not public artifacts'})

    def tag_completed(self, name, optional=False):
        key = self.store.prefix + name
        request = {'Bucket':self.store.bucket, 'Prefix':key, 'MaxKeys':1000}
        found = False
        while True:
            versions = self.client('s3').list_object_versions(**request)
            # Tag exact-key object versions, not prefix siblings or delete markers.
            for version in versions.get('Versions', []):
                if version['Key'] != key: continue
                found = True
                self.client('s3').put_object_tagging(Bucket=self.store.bucket, Key=key,
                    VersionId=version['VersionId'],
                    Tagging={'TagSet':[{'Key':'release-retention','Value':'completed'}]})
            if not versions.get('IsTruncated'): break
            next_key, next_version = versions.get('NextKeyMarker'), versions.get('NextVersionIdMarker')
            require(next_key and (next_key, next_version) !=
                    (request.get('KeyMarker'),request.get('VersionIdMarker')), 'RETENTION_VERSION_LOOKUP_UNRESOLVED')
            request['KeyMarker'] = next_key
            if next_version: request['VersionIdMarker'] = next_version
            else: request.pop('VersionIdMarker', None)
        require(found or optional, 'RETENTION_OBJECT_UNAVAILABLE')

    def archive_evidence(self, completed=False):
        for file in self.root.iterdir():
            if file.is_file() and (file.suffix in ('.log','.json','.tar','.jar') or file.name=='release.tfplan'):
                self.upload(file.name)
                if completed and file.name not in ('manifest.json','approval.json'):
                    self.tag_completed(self.remote(file.name))
        if completed:
            # Deploy runners intentionally do not download the large image tar.
            self.tag_completed(self.remote('java-image.tar'), optional=True)

    def inspect(self):
        """Read-only recovery report; never releases a lock or retries a mutation."""
        operations=(self.state or {}).get('operations',{})
        pending=[name for name,op in operations.items() if op['status']!='done']
        known={'ingress_concurrency':'UNKNOWN','mapping':'UNKNOWN'}
        try:
            known['ingress_concurrency']=self.client('lambda').get_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress').get('ReservedConcurrentExecutions','UNRESERVED')
            known['mapping']=self.client('lambda').get_event_source_mapping(UUID=self.config['mapping'])['State']
        except Exception:pass
        self.summary({'revision':self.revision,'phase':(self.state or {}).get('phase','NO_JOURNAL'),
                      'pending_operations':pending,'actual_states':known,
                      'next_action':'Resume recorded release; partial apply requires reviewed correction, never blind retry'})

    def preserve_failure(self, reason="RELEASE_STAGE_FAILED"):
        # Do not restore blindly or expose exception messages/provider responses.
        for file in self.root.iterdir():
            if file.is_file() and (file.suffix in ('.log', '.json') or file.name == 'release.tfplan'):
                try: self.upload(file.name)
                except Exception: pass
        phase = self.state.get('phase') if self.state else 'preparation'
        pending = [name for name, op in (self.state or {}).get('operations', {}).items() if op['status'] != 'done']
        phase = pending[-1] if pending else phase
        known = {'ingress_concurrency': 'UNKNOWN', 'mapping': 'UNKNOWN'}
        try:
            known['ingress_concurrency'] = self.client('lambda').get_function_concurrency(FunctionName='job-agent-p5a-telegram-ingress').get('ReservedConcurrentExecutions', 'UNRESERVED')
            known['mapping'] = self.client('lambda').get_event_source_mapping(UUID=self.config['mapping'])['State']
        except Exception: pass
        self.summary({'revision': self.revision, 'status': 'DEPLOYED_FINALIZATION_PENDING' if self.state and self.state.get('phase') in ('verified','complete') else 'STOPPED', 'stage': phase, 'reason':reason,
                      'processing': known,
                      'recovery': 'Resume this recorded release after resolving its operation intent; never replay blindly'})


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('stage', choices=('prepare', 'deploy', 'renew', 'abandon', 'inspect', 'restore-request', 'restore', 'stop-migration-request', 'stop-migration', 'accept-failed-request', 'accept-failed'))
    parser.add_argument('--revision', required=True); parser.add_argument('--ci-run', required=True, type=int)
    parser.add_argument('--manifest-hash'); parser.add_argument('--plan-hash')
    args = parser.parse_args(); controller = None
    try:
        controller = Controller(args.revision, args.ci_run)
        if args.stage == 'prepare': controller.prepare()
        elif args.stage == 'renew': controller.renew()
        elif args.stage == 'abandon': controller.abandon()
        elif args.stage == 'inspect': controller.inspect()
        elif args.stage == 'restore-request': controller.restore_request()
        elif args.stage == 'accept-failed-request': controller.accept_failed_request()
        elif args.stage == 'accept-failed':
            controller.accept_failed_installation({'revision':args.revision,'manifest_sha256':args.manifest_hash,'plan_sha256':args.plan_hash})
        elif args.stage == 'stop-migration-request': controller.stop_migration_request()
        elif args.stage == 'stop-migration': controller.stop_migration({'revision':args.revision,'manifest_sha256':args.manifest_hash,'plan_sha256':args.plan_hash})
        elif args.stage == 'restore': controller.restore_release({'revision':args.revision,'manifest_sha256':args.manifest_hash,'plan_sha256':args.plan_hash})
        else: controller.deploy({'revision': args.revision, 'manifest_sha256': args.manifest_hash, 'plan_sha256': args.plan_hash})
    except Exception as error:
        reason=error_category(error)
        if controller and args.stage != 'inspect':
            if args.stage in ('prepare', 'deploy'):
                try:
                    controller.automatic_recovery()
                except Exception:
                    pass  # The original intent/lock remains for emergency reconciliation.
            controller.preserve_failure(reason)
        print('::error::'+reason+' — inspect the private operation journal; no automatic retry')
        raise SystemExit(1) from None


if __name__ == '__main__': main()
