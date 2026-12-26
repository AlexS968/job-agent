"""Offline cutover checks. The actual saved D2 plan still requires owner review."""
from pathlib import Path
from types import SimpleNamespace
import unittest

from infra.release.bootstrap import custom_domain_policy, custom_domain_reads, policies
from infra.release.controller import Controller
from infra.release.core import ACCOUNT, REGION, ReleaseError, components, encoded, plan_scope

TF = Path(__file__).resolve().parents[2] / 'terraform'
HOST = 'jobs.alexsablin.dev'
CERT = f'arn:aws:acm:{REGION}:{ACCOUNT}:certificate/12345678-1234-1234-1234-123456789abc'
DOMAIN = f'arn:aws:apigateway:{REGION}::/domainnames/{HOST}'
CERTIFICATE = 'aws_acm_certificate'
VALIDATION = 'aws_acm_certificate_validation'
GATEWAY = 'aws_apigatewayv2_domain_name'
MAPPING = 'aws_apigatewayv2_api_mapping'
RESOURCES = (CERTIFICATE, VALIDATION, GATEWAY, MAPPING)
API_ID = 'abc123def4'
LAMBDA = 'aws_lambda_function'
INFRA = 'infrastructure'
NO_CHANGE = ['no-op']


def resource(kind, attributes, name='jobs'):
    return {'mode': 'managed', 'type': kind, 'name': name,
            'instances': [{'index_key': 0, 'attributes': attributes}]}


class DomainPermissionsTest(unittest.TestCase):
    def setUp(self):
        self.items = [
            resource(CERTIFICATE, dict(arn=CERT, domain_name=HOST)),
            resource(VALIDATION, dict(certificate_arn=CERT)),
            resource(GATEWAY, dict(domain_name=HOST, domain_name_configuration=[dict(certificate_arn=CERT)])),
            resource(MAPPING, dict(id='map123', stage='$default', domain_name=HOST, api_id=API_ID)),
        ]

    def test_exact_delta_on_both_roles_without_replacing_existing_reads(self):
        config = dict(api_id=API_ID, bucket='private', backend=dict(bucket='backend', key='state'),
                      mapping='uuid', schedules=[], ecs_cluster='cluster', cluster='aurora',
                      cognito_pool_arn='pool', migrator_secret='secret')
        execution = resource('aws_iam_role', dict(arn=f'arn:aws:iam::{ACCOUNT}:role/job-agent-p5a-test'), 'execution')
        before = policies(config, {'resources': [execution]})
        after = policies(config, {'resources': [execution, *self.items]})
        expected = self.approved_statements()
        self.assertEqual({'prepare', 'deploy'}, set(after))
        for role, policy in after.items():
            self.assertCountEqual([*before[role]['Statement'], *expected], policy['Statement'])

    @staticmethod
    def approved_statements():
        condition = {'StringEquals': {'aws:RequestedRegion': REGION}}
        return [
            dict(Effect='Allow', Action=['acm:DescribeCertificate', 'acm:ListTagsForCertificate'],
                 Resource=[CERT], Condition=condition),
            dict(Effect='Allow', Action=['apigateway:GET'],
                 Resource=[DOMAIN, DOMAIN + '/apimappings/map123'], Condition=condition),
        ]

    def test_standalone_policy_matches_exact_delta_and_is_order_independent(self):
        actual = custom_domain_policy({'resources': self.items}, API_ID)
        expected = {'Version': '2012-10-17', 'Statement': self.approved_statements()}
        self.assertEqual(expected, actual)
        reordered = custom_domain_policy({'resources': self.items[::-1]}, API_ID)
        self.assertEqual(encoded(expected), encoded(reordered))

    def test_standalone_requires_a_complete_installation(self):
        for items in ([], self.items[:1], self.items[:2], self.items[:3], self.items[1:]):
            with self.subTest(count=len(items)), self.assertRaises(ReleaseError):
                custom_domain_policy({'resources': items}, API_ID)

    def test_missing_identity_is_rejected_without_serializing_private_state(self):
        del self.items[-1]['instances'][0]['attributes']['id']
        with self.assertRaisesRegex(ReleaseError, '^CUSTOM_DOMAIN_SCOPE_INVALID$'):
            custom_domain_policy({'resources': self.items}, API_ID)

    def test_tainted_or_deposed_instances_block_both_policy_paths(self):
        for item in self.items:
            instance = item['instances'][0]
            for key, value in (('status', 'tainted'), ('deposed', 'deadbeef')):
                instance[key] = value
                for render in (custom_domain_reads, custom_domain_policy):
                    with self.subTest(kind=item['type'], renderer=render.__name__, key=key):
                        with self.assertRaises(ReleaseError):
                            render({'resources': self.items}, API_ID)
                del instance[key]

    def test_no_authority_for_absent_or_partial_state(self):
        self.assertEqual([], custom_domain_reads({'resources': []}, API_ID))
        for items in (self.items[:-1], [*self.items, self.items[0]]):
            with self.assertRaises(ReleaseError):
                custom_domain_reads({'resources': items}, API_ID)

    def test_unrelated_certificate_domain_and_mapping_fail_closed(self):
        for index, field, invalid in ((0, 'arn', CERT + '*'), (0, 'arn', CERT.replace(REGION, 'us-west-2')),
                                      (0, 'arn', CERT.replace(ACCOUNT, '000000000000')),
                                      (1, 'certificate_arn', 'other'), (2, 'domain_name', 'other.invalid'),
                                      (3, 'api_id', 'other'), (3, 'id', '*'), (3, 'id', 'id/child'),
                                      (3, 'stage', 'other'), (3, 'api_mapping_key', 'subpath')):
            with self.subTest(field=field, value=invalid):
                attrs = self.items[index]['instances'][0]['attributes']
                previous = attrs.get(field)
                attrs[field] = invalid
                with self.assertRaises(ReleaseError):
                    custom_domain_reads({'resources': self.items}, API_ID)
                with self.assertRaises(ReleaseError):
                    custom_domain_policy({'resources': self.items}, API_ID)
                attrs[field] = previous


class DomainReleaseTest(unittest.TestCase):
    def test_regional_root_and_legacy_routes(self):
        domain = (TF / 'custom_domain.tf').read_text()
        self.assertIn(f'"{HOST}"', domain)
        self.assertEqual(4, domain.count('var.enable_vacancy_page ? 1 : 0'))
        for kind in RESOURCES:
            self.assertIn(f'resource "{kind}" "jobs"', domain)
        self.assertIn('create = "45m"', domain)
        self.assertIn('security_policy = "TLS_1_2"', domain)
        self.assertIn('endpoint_type   = "REGIONAL"', domain)
        self.assertNotIn('api_mapping_key', domain)
        self.assertIn('aws_apigatewayv2_stage.page[0].name', domain)
        page = (TF / 'vacancy_page.tf').read_text()
        self.assertIn('disable_execute_api_endpoint = false', page)
        self.assertNotIn('cors_configuration', page)
        for suffix in ('/auth/callback', '/'):
            pair = '["${aws_apigatewayv2_api.page[0].api_endpoint}' + suffix + '", "${local.jobs_origin}' + suffix + '"]'
            self.assertIn(pair, page)
        self.assertIn('${aws_apigatewayv2_api.page[0].api_endpoint}/telegram/webhook', (TF / 'outputs.tf').read_text())

    def test_primary_false_omits_custom_env_and_keeps_old_urls(self):
        session = (TF / 'page_session.tf').read_text()
        self.assertRegex(session, r'PAGE_URL\s+= aws_apigatewayv2_api.page\[0\].api_endpoint')
        self.assertIn('var.custom_domain_primary ? { CUSTOM_ORIGIN = local.jobs_origin } : {}', session)
        self.assertIn('var.release_archive_paths["session"]', session)
        self.assertNotIn('custom_domain_primary', (TF / 'vacancy_page.tf').read_text())
        telegram = (TF / 'telegram.tf').read_text()
        self.assertRegex(telegram, r'depends_on = \[aws_iam_role_policy.telegram_worker, [^\]]+aws_lambda_function.page_session\]')
        self.assertRegex(telegram, r'TELEGRAM_WEBSITE_URL\s+= local.website_url')
        domain = (TF / 'custom_domain.tf').read_text()
        self.assertIn('default     = true', domain)
        self.assertIn('var.custom_domain_primary ? local.jobs_origin : aws_apigatewayv2_api.page[0].api_endpoint', domain)

    def test_only_installed_resources_and_expected_lambda_updates_pass_ordinary_guard(self):
        selected = components(['infra/terraform/custom_domain.tf', 'infra/page/session/session_handler.py',
                               'infra/release/bootstrap.py', 'infra/page/contract/probe.py'])
        self.assertEqual([INFRA, 'session'], selected)
        changes = [dict(mode='managed', type=kind, address=kind + '.jobs[0]', change=dict(actions=NO_CHANGE))
                   for kind in RESOURCES]
        changes.append(dict(mode='managed', type='aws_cognito_user_pool_client',
                            address='aws_cognito_user_pool_client.page[0]', change=dict(actions=NO_CHANGE)))
        plan = dict(configuration=dict(root_module=dict(resources=[])), resource_changes=changes)
        manifest = dict(components=selected, pending_migrations=[])
        self.assertEqual([], plan_scope(plan, manifest))
        for name in ('page_session', 'telegram_worker'):
            changes.append(dict(mode='managed', type=LAMBDA, name=name, address=f'{LAMBDA}.{name}[0]',
                                change=dict(actions=['update'], before=dict(role='same', environment=['old']),
                                            after=dict(role='same', environment=['new']))))
        self.assertEqual([item['address'] for item in changes[-2:]],
                         [item['address'] for item in plan_scope(plan, manifest)])
        changes[0]['change']['actions'] = ['create']
        with self.assertRaisesRegex(ReleaseError, 'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED'):
            plan_scope(plan, manifest)
        applied = dict(smoke_failed=True, operations=dict(apply=dict(status='done')))
        with self.assertRaisesRegex(ReleaseError, 'AUTOMATIC_ROLLBACK_NOT_SAFE'):
            Controller.rollback_lambda_release(SimpleNamespace(state=applied, manifest=manifest), {}, {})
