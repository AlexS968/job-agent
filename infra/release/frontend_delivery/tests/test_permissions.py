"""Static truth tables for this policy subset, not an AWS IAM simulator or SDK test."""
from fnmatch import fnmatchcase
import json
from pathlib import Path
import unittest
from ..store import S3Store


BUCKET = 'arn:aws:s3:::policy-test-bucket'
ROOT = BUCKET + '/release/frontend/'
ROLES = ('static_reader', 'preparation', 'promotion', 'backend_receipt_publisher', 'mode_preflight', 'admission')
ARNS = {role: 'arn:aws:iam::123456789012:role/test-' + role for role in ROLES}


def policies():
    text = (Path(__file__).resolve().parents[1] / 'aws-permissions.json').read_text()
    for key, value in {'BUCKET': 'policy-test-bucket', 'PREPARATION_ROLE_ARN': ARNS['preparation'],
                       'PROMOTION_ROLE_ARN': ARNS['promotion'], 'ADMISSION_ROLE_ARN': ARNS['admission']}.items():
        text = text.replace('${' + key + '}', value)
    return json.loads(text)


def values(value):
    return value if isinstance(value, list) else [value]


def conditions_match(conditions, context):
    for operator, entries in conditions.items():
        for key, expected in entries.items():
            options = values(expected)
            actual = context.get(key)
            if operator == 'Null':
                matched = (key not in context) == (expected == 'true')
            elif operator == 'StringEquals':
                matched = actual in options
            elif operator in ('StringNotEquals', 'ArnNotEquals'):
                matched = actual not in options
            elif operator == 'StringLike':
                matched = actual is not None and any(fnmatchcase(actual, option) for option in options)
            else:
                raise AssertionError('Unsupported local condition: ' + operator)
            if not matched:
                return False
    return True


def decision(role, action, resource, context=None, extra=(), matrix=None):
    policy = matrix if matrix is not None else policies()
    context = {'aws:PrincipalArn': ARNS[role], **(context or {})}
    statements = policy[role]['Statement'] + policy['bucket_guardrails']['Statement'] + list(extra)
    effects = [statement['Effect'] for statement in statements
               if any(fnmatchcase(action, pattern) for pattern in values(statement['Action']))
               and any(fnmatchcase(resource, pattern) for pattern in values(statement['Resource']))
               and conditions_match(statement.get('Condition', {}), context)]
    if 'Deny' in effects:
        return 'explicitDeny'
    return 'allowed' if 'Allow' in effects else 'implicitDeny'


BROAD_PUT = ({'Effect': 'Allow', 'Action': 's3:PutObject', 'Resource': '*'},)


class PermissionTest(unittest.TestCase):
    def test_scoped_list_requests_for_every_role(self):
        requests = {
            'static_reader': ['release/frontend/pointer.json', 'release/frontend/versions/' + 'a' * 64 + '/app.js'],
            'preparation': ['release/frontend/backend.json', 'release/frontend/pointer.json',
                            'release/frontend/candidates/' + 'b' * 64 + '.json', 'release/frontend/versions/a/app.js',
                            'release/active.json'],
            'promotion': ['release/frontend/backend.json', 'release/frontend/pointer.json',
                          'release/frontend/candidates/a.json', 'release/frontend/versions/a/app.js', 'release/active.json'],
            'backend_receipt_publisher': ['release/frontend/backend.json'],
        }
        for role, prefixes in requests.items():
            for prefix in prefixes:
                with self.subTest(role=role, prefix=prefix):
                    self.assertEqual(decision(role, 's3:ListBucket', BUCKET, {'s3:prefix': prefix}), 'allowed')

    def test_unscoped_listing_foreign_prefix_and_wrong_bucket_denied(self):
        for role in ROLES:
            for prefix in ['', 'release/', 'release/frontend/', 'private/', 'release/other.json']:
                with self.subTest(role=role, prefix=prefix):
                    self.assertEqual(decision(role, 's3:ListBucket', BUCKET, {'s3:prefix': prefix}), 'implicitDeny')
            self.assertEqual(decision(role, 's3:ListBucket', BUCKET), 'implicitDeny')
            self.assertEqual(decision(role, 's3:ListBucket', 'arn:aws:s3:::other',
                                      {'s3:prefix': 'release/frontend/backend.json'}), 'implicitDeny')
        self.assertEqual(decision('static_reader', 's3:ListBucket', BUCKET,
                                  {'s3:prefix': 'release/frontend/candidates/a.json'}), 'implicitDeny')

    def test_preparation_can_only_read_the_exact_shared_lock_key(self):
        lock = 'release/active.json'
        self.assertEqual(decision('preparation', 's3:GetObject', BUCKET + '/' + lock), 'allowed')
        self.assertEqual(decision('preparation', 's3:ListBucket', BUCKET, {'s3:prefix': lock}), 'allowed')
        for other in ('release/', 'release/active', lock + '.backup', lock + '/child'):
            with self.subTest(other=other):
                self.assertEqual(decision('preparation', 's3:GetObject', BUCKET + '/' + other), 'implicitDeny')
                self.assertEqual(decision('preparation', 's3:ListBucket', BUCKET, {'s3:prefix': other}), 'implicitDeny')
        for condition in ({}, {'s3:if-none-match': '*'}, {'s3:if-match': 'lock-etag'}):
            self.assertEqual(decision('preparation', 's3:PutObject', BUCKET + '/' + lock, condition),
                             'implicitDeny')
        for action in ('s3:DeleteObject', 's3:DeleteObjectVersion'):
            self.assertEqual(decision('preparation', action, BUCKET + '/' + lock), 'implicitDeny')

    def test_compatibility_consumers_can_read_but_preflight_cannot_mutate_release_state(self):
        prefix = 'release/frontend/compatibility/'
        key = BUCKET + '/' + prefix + 'a' * 64 + '.json'
        for role in ('preparation', 'promotion', 'mode_preflight'):
            self.assertEqual(decision(role, 's3:GetObject', key), 'allowed')
            self.assertEqual(decision(role, 's3:ListBucket', BUCKET, {'s3:prefix': prefix + 'a.json'}), 'allowed')
            self.assertEqual(decision(role, 's3:PutObject', key), 'implicitDeny')
            self.assertEqual(decision(role, 's3:DeleteObject', key), 'implicitDeny')
        self.assertEqual(decision('static_reader', 's3:GetObject', key), 'implicitDeny')
        for key in ('release/active.json', 'release/frontend/pointer.json', 'release/frontend/backend.json',
                    'release/frontend/versions/a/app.js', prefix + 'a.json'):
            for action in ('s3:PutObject', 's3:DeleteObject', 's3:DeleteObjectVersion'):
                self.assertNotEqual(decision('mode_preflight', action, BUCKET + '/' + key), 'allowed')

    def test_get_has_no_prefix_context_so_no_claim_of_missing_get_404(self):
        # A normal GetObject carries Bucket/Key, not ListObjectsV2's Prefix parameter.
        for role in ROLES:
            self.assertEqual(decision(role, 's3:ListBucket', BUCKET), 'implicitDeny')
        self.assertEqual(decision('static_reader', 's3:GetObject', ROOT + 'pointer.json'), 'allowed')

    def test_versions_allow_only_create_only_put(self):
        key = ROOT + 'versions/a/app.js'
        self.assertEqual(decision('promotion', 's3:PutObject', key, {'s3:if-none-match': '*'}), 'allowed')
        for context in [{}, {'s3:if-match': 'etag'}, {'s3:if-none-match': ''}, {'s3:if-none-match': 'etag'}]:
            self.assertEqual(decision('promotion', 's3:PutObject', key, context, BROAD_PUT), 'explicitDeny')

    def test_other_roles_cannot_create_or_replace_versions_even_with_broader_allow(self):
        for role in ['preparation', 'static_reader', 'backend_receipt_publisher']:
            self.assertEqual(decision(role, 's3:PutObject', ROOT + 'versions/a/app.js',
                                      {'s3:if-none-match': '*'}, BROAD_PUT), 'explicitDeny')

    def test_delete_recreate_bypass_denied(self):
        for role in ROLES:
            for action in ['s3:DeleteObject', 's3:DeleteObjectVersion']:
                broad = ({'Effect': 'Allow', 'Action': action, 'Resource': '*'},)
                self.assertEqual(decision(role, action, ROOT + 'versions/a/app.js', extra=broad), 'explicitDeny')
                self.assertEqual(decision(role, action, ROOT + 'pointer.json', extra=broad), 'explicitDeny')

    def test_pointer_requires_promotion_and_exact_match_condition(self):
        key = ROOT + 'pointer.json'
        self.assertEqual(decision('promotion', 's3:PutObject', key, {'s3:if-match': 'observed-etag'}), 'allowed')
        for context in [{}, {'s3:if-none-match': '*'}, {'s3:if-match': ''}, {'s3:if-match': '*'}]:
            self.assertEqual(decision('promotion', 's3:PutObject', key, context, BROAD_PUT), 'explicitDeny')
        for role in ['static_reader', 'preparation', 'backend_receipt_publisher']:
            self.assertEqual(decision(role, 's3:PutObject', key, {'s3:if-match': 'etag'}, BROAD_PUT), 'explicitDeny')

    def test_staged_assets_require_create_only_even_with_broader_journal_grants(self):
        role_only = policies()
        role_only['bucket_guardrails']['Statement'] = []
        for suffix in ('app.js', 'index.html', 'style.css', 'overlap.json'):
            path = ROOT + 'candidates/assets/' + 'a'*64 + '/' + suffix
            create = {'s3:if-none-match': '*'}
            self.assertEqual(decision('preparation', 's3:PutObject', path, create), 'allowed')
            for context in ({}, {'s3:if-match': 'tag'}, {'s3:if-none-match': 'wrong'}):
                for matrix in (None, role_only):
                    self.assertEqual(decision('preparation', 's3:PutObject', path, context, BROAD_PUT, matrix),
                                     'explicitDeny')
            self.assertEqual(decision('promotion', 's3:PutObject', path, create, BROAD_PUT), 'explicitDeny')
        journal = ROOT + 'candidates/' + 'a'*64 + '.json'
        self.assertEqual(decision('preparation', 's3:PutObject', journal, create), 'allowed')
        for role in ('preparation', 'promotion'):
            self.assertEqual(decision(role, 's3:PutObject', journal, {'s3:if-match': 'tag'}), 'allowed')
            self.assertEqual(decision(role, 's3:PutObject', journal), 'implicitDeny')

    def test_guardrails_are_limited_to_staged_version_and_pointer_resources(self):
        for statement in policies()['bucket_guardrails']['Statement']:
            self.assertEqual(statement['Effect'], 'Deny')
            self.assertEqual(statement['Principal'], '*')
            self.assertTrue(set(values(statement['Resource'])) <= {
                ROOT + 'versions/*', ROOT + 'pointer.json', ROOT + 'candidates/assets/*',
                ROOT + 'admission/registry.json', ROOT + 'admission/initialization.json', ROOT + 'admission/operations/*.json'})
        self.assertEqual(decision('preparation', 's3:GetObject', ROOT + 'candidates/a.json'), 'allowed')
        self.assertEqual(decision('promotion', 's3:PutObject', BUCKET + '/release/active.json'), 'implicitDeny')
        self.assertEqual(decision('promotion', 's3:PutObject', BUCKET + '/release/active.json',
                                  {'s3:if-none-match': '*'}), 'allowed')

    def test_original_unconditional_write_regression_is_detected(self):
        before = ({'Effect': 'Allow', 'Action': 's3:PutObject', 'Resource': ROOT + 'versions/*'},)
        legacy = policies()
        legacy['bucket_guardrails']['Statement'] = []
        self.assertEqual(decision('preparation', 's3:PutObject', ROOT + 'versions/a/app.js',
                                  extra=before, matrix=legacy), 'allowed')
        # Adding that exact legacy grant cannot bypass the new resource-policy denies.
        self.assertEqual(decision('preparation', 's3:PutObject', ROOT + 'versions/a/app.js', extra=before), 'explicitDeny')

    def test_s3_error_double_propagates_403_and_only_maps_explicit_missing(self):
        # Transport double only; not real SDK or server-side permission validation.
        class ResponseError(Exception):
            def __init__(self, code):
                self.response = {'Error': {'Code': code}}
        class Client:
            def __init__(self, code):
                self.error = ResponseError(code)
            def get_object(self, **kwargs):
                raise self.error
        for code in ['AccessDenied', '403', 'ExpiredToken']:
            client = Client(code)
            with self.assertRaises(ResponseError) as caught:
                S3Store(client, 'policy-test-bucket').get('pointer.json')
            self.assertIs(caught.exception, client.error)
        for code in ['NoSuchKey', '404']:
            self.assertEqual(S3Store(Client(code), 'policy-test-bucket').get('pointer.json'), (None, None))

    def test_registry_cannot_be_deleted_or_written_by_an_unrelated_role(self):
        key = ROOT + 'admission/registry.json'
        self.assertEqual('allowed', decision('admission', 's3:PutObject', key, {'s3:if-match': 'actual'}))
        self.assertEqual('explicitDeny', decision('promotion', 's3:PutObject', key,
                                                 {'s3:if-match': 'actual'}, BROAD_PUT))
        delete = ({'Effect': 'Allow', 'Action': 's3:DeleteObject*', 'Resource': '*'},)
        for action in ('s3:DeleteObject', 's3:DeleteObjectVersion'):
            self.assertEqual('explicitDeny', decision('admission', action, key, extra=delete))
