"""Actual Terraform environment -> real feedback handler; only Data API transport is mocked."""
import copy
import json
import os
from pathlib import Path
import re
import unittest
import uuid
from unittest.mock import patch

from infra.page.test_handler import page, FakeDataApi
from infra.page.test_skills_handler import request
from infra.release.core import components, plan_scope

ROOT = Path(__file__).resolve().parents[2]
TF = ROOT / 'infra/terraform/vacancy_page.tf'
FLAG = 'PAGE_FEEDBACK_ENABLED'


def resource(source, kind, name):
    """Read one formatted top-level resource; do not borrow another Lambda's env."""
    return source.split(f'resource "{kind}" "{name}" {{', 1)[1].split('\n}', 1)[0]


def environment(source, name, enabled=True, accounts=True):
    """Resolve only expressions declared in the real environment map, using synthetic inputs.

    This is a strict fixture evaluator for these simple references, not a Terraform
    engine. Unknown/new expressions fail rather than injecting missing variables.
    """
    references = {
        'var.enable_vacancy_feedback': enabled, 'var.enable_account_foundation': accounts,
        'var.aws_region': 'us-east-1', 'aws_cognito_user_pool.page[0].id': 'synthetic-pool',
        'aws_rds_cluster.db.arn': 'synthetic-cluster',
        'var.page_feedback_secret_arn': 'synthetic-writer', 'var.page_reader_secret_arn': 'synthetic-reader',
        'aws_cognito_user_pool_client.page[0].id': 'synthetic-client',
        'aws_cognito_user_pool_domain.page[0].domain': 'synthetic-login',
        'aws_apigatewayv2_api.page[0].api_endpoint': 'https://synthetic-page.test',
        'var.legacy_feedback_owner_sub': 'synthetic-owner',
        'var.frontend_release_bucket': 'synthetic-frontend-bucket',
    }
    block = resource(source, 'aws_lambda_function', name)
    variables = re.search(r'environment\s*\{\s*variables\s*=\s*\{(.*?)^    \}', block, re.S | re.M)
    if variables is None:
        raise AssertionError('Expected the actual Lambda environment map')
    result = {}
    for line in variables[1].splitlines():
        if not line.strip():
            continue
        key, expression = line.strip().split('=', 1)
        expression = expression.strip()
        if expression.startswith('tostring(') and expression.endswith(')'):
            value = references[expression[9:-1]]
            if not isinstance(value, bool):
                raise AssertionError('Expected a boolean toggle')
            value = str(value).lower()
        elif expression.startswith('"'):
            value = re.sub(r'\$\{([^}]+)\}', lambda match: references[match[1]], json.loads(expression))
        else:
            value = references[expression]
        if not isinstance(value, str):
            raise AssertionError('Lambda environment values must be strings')
        result[key.strip()] = value
    return result


def write_event(kind, env):
    changes = {} if kind == 'legacy' else {'action': 'skills_v2_assess', 'payload': {
        'scale': 'v2.0', 'level': 2, 'fact': None, 'classification': None,
        'source': 'self', 'from': [], 'dictionaryVersion': 'dictionary-b-v1'}}
    event = request(**changes)
    # Synthetic verified cookie-authorizer context; real CSRF/session checks run separately.
    event['requestContext']['authorizer']['lambda']['issuer'] = env['COGNITO_ISSUER']
    return event


def receipt(event, replayed=False):
    data = json.loads(event['body'])
    value = {'saved': True, 'replayed': replayed, 'revision': str(uuid.uuid4())}
    if data['action'] == 'skills_inventory':
        value.update(requestId=data['requestId'], skillId=data['skillId'], payload=data['payload'])
    else:
        value['request'] = data
    return value


def data_api(value):
    return FakeDataApi(records=[[{'stringValue': json.dumps(value)}]])


class FeedbackConfigurationTest(unittest.TestCase):
    def setUp(self):
        self.source = TF.read_text()

    def invoke(self, env, event, db):
        # clear=True is essential: a developer/parent fixture must not supply a missing flag.
        with patch.dict(os.environ, env, clear=True), patch.object(page.boto3, 'client', return_value=db):
            return page.handler(event, None)

    def test_deployed_feedback_environment_reaches_legacy_and_v2_sql_and_receipt(self):
        for accounts in (False, True):
            env = environment(self.source, 'vacancy_feedback', accounts=accounts)
            for kind, sql in (('legacy', page.SKILLS_WRITE_SQL), ('v2', page.SKILLS_V2_WRITE_SQL)):
                with self.subTest(kind=kind, accounts=accounts):
                    event = write_event(kind, env)
                    before = copy.deepcopy(event)
                    confirmation = receipt(event)
                    db = data_api(confirmation)
                    saved = self.invoke(env, event, db)
                    self.assertEqual(201, saved['statusCode'])
                    self.assertEqual(confirmation, json.loads(saved['body']))
                    self.assertEqual(1, len(db.calls))
                    call = db.calls[0]
                    self.assertEqual(sql, call['sql'])
                    self.assertEqual(env['DB_FEEDBACK_SECRET_ARN'], call['secretArn'])
                    self.assertEqual(env['DB_CLUSTER_ARN'], call['resourceArn'])
                    params = {p['name']: page.cell_value(p['value']) for p in call['parameters']}
                    self.assertEqual('synthetic-owner', params['subject'])
                    self.assertEqual(env['COGNITO_ISSUER'], params['issuer'])
                    replayed = {**confirmation, 'replayed': True}
                    replay = data_api(replayed)
                    replay_result = self.invoke(env, event, replay)
                    self.assertEqual(200, replay_result['statusCode'])
                    self.assertEqual(replayed, json.loads(replay_result['body']))
                    self.assertEqual(call, replay.calls[0])
                    self.assertEqual(before, event)

    def test_removing_writer_flag_reproduces_offered_editor_but_rejected_save(self):
        writer = resource(self.source, 'aws_lambda_function', 'vacancy_feedback')
        omitted = re.sub(r'(?m)^\s*PAGE_FEEDBACK_ENABLED\s*=.*\n', '', writer)
        self.assertNotEqual(writer, omitted, 'The regression must remove an actual declaration')
        old_source = self.source.replace(writer, omitted, 1)
        read_env = environment(old_source, 'vacancy_page')
        with patch.dict(os.environ, read_env, clear=True):
            self.assertTrue(json.loads(page.handler({'rawPath': '/config'}, None)['body'])['feedbackEnabled'])
        env = environment(old_source, 'vacancy_feedback')
        self.assertNotIn(FLAG, env)
        for kind in ('legacy', 'v2'):
            db = data_api({})
            self.assertEqual(403, self.invoke(env, write_event(kind, env), db)['statusCode'])
            self.assertEqual([], db.calls)

    def test_false_or_missing_flag_never_executes_a_write(self):
        env = environment(self.source, 'vacancy_feedback', enabled=False, accounts=False)
        self.assertEqual('false', env.get(FLAG))
        for missing in (False, True):
            selected = dict(env)
            if missing:
                selected.pop(FLAG)
            for kind in ('legacy', 'v2'):
                db = data_api({})
                self.assertEqual(403, self.invoke(selected, write_event(kind, selected), db)['statusCode'])
                self.assertEqual([], db.calls)

    def test_invalid_or_expired_owner_context_never_reaches_data_api(self):
        env = environment(self.source, 'vacancy_feedback')
        for kind in ('legacy', 'v2'):
            for changes in ({'owner': 'false'}, {'issuer': 'https://other.example.test'},
                            {'sessionExpires': 1}, {'accessExpires': 1}, {'authVersion': 'unverified'}, {'sub': 'bad subject'}):
                event = write_event(kind, env)
                event['requestContext']['authorizer']['lambda'].update(changes)
                db = data_api({})
                with patch.dict(os.environ, env, clear=True), patch.object(page.boto3, 'client', return_value=db) as client:
                    self.assertEqual(403, page.handler(event, None)['statusCode'])
                client.assert_not_called()
                self.assertEqual([], db.calls)

    def test_unconfirmed_or_changed_receipt_is_not_saved_success(self):
        env = environment(self.source, 'vacancy_feedback')
        for kind in ('legacy', 'v2'):
            event = write_event(kind, env)
            changed = receipt(event)
            if kind == 'legacy':
                changed['requestId'] = str(uuid.uuid4())
            else:
                changed['request']['requestId'] = str(uuid.uuid4())
            self.assertEqual(503, self.invoke(env, event, data_api(changed))['statusCode'])

    def test_actual_route_toggle_and_release_scope_remain_narrow(self):
        route = resource(self.source, 'aws_apigatewayv2_route', 'vacancy_feedback')
        integration = resource(self.source, 'aws_apigatewayv2_integration', 'vacancy_feedback')
        self.assertIn('route_key          = "POST /feedback"', route)
        self.assertIn('authorization_type = "CUSTOM"', route)
        self.assertIn('aws_apigatewayv2_authorizer.page[0].id', route)
        self.assertIn('aws_apigatewayv2_integration.vacancy_feedback[0].id', route)
        self.assertIn('aws_lambda_function.vacancy_feedback[0].invoke_arn', integration)
        for enabled in (False, True):
            self.assertEqual(str(enabled).lower(), environment(self.source, 'vacancy_feedback', enabled=enabled, accounts=enabled)[FLAG])
        selected = components(['infra/terraform/vacancy_page.tf', 'infra/page/test_feedback_configuration.py'])
        self.assertEqual(['infrastructure'], selected)
        env = environment(self.source, 'vacancy_feedback')
        before = dict(env); before.pop(FLAG)
        plan = {'configuration': {'root_module': {'resources': []}}, 'resource_changes': [{
            'address': 'aws_lambda_function.vacancy_feedback[0]', 'type': 'aws_lambda_function', 'mode': 'managed',
            'change': {'actions': ['update'], 'before': {'environment': [{'variables': before}]},
                       'after': {'environment': [{'variables': env}]}}}]}
        self.assertEqual([{'address': 'aws_lambda_function.vacancy_feedback[0]', 'actions': ['update'],
                           'permission_change': False}], plan_scope(plan, {'components': selected}))
