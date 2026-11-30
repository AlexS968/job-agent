"""Route and permission invariants for the cookie trust boundary."""
from pathlib import Path
import re
import unittest

TF = Path(__file__).parents[1] / 'terraform'

def block(source, kind, name):
    found = re.search(rf'resource "{kind}" "{name}" \{{(.*?)^\}}',source,re.M|re.S)
    if not found: raise AssertionError('Missing resource '+name)
    return found[1]


class SessionContractTest(unittest.TestCase):
    def test_every_private_route_uses_uncached_cookie_authority(self):
        page = (TF/'vacancy_page.tf').read_text()
        auth = block(page,'aws_apigatewayv2_authorizer','page')
        self.assertRegex(auth,r'authorizer_type\s*=\s*"REQUEST"')
        self.assertRegex(auth,r'authorizer_result_ttl_in_seconds\s*=\s*0\b')
        self.assertIn('$request.header.Cookie',auth)
        private = re.findall(r'resource "aws_apigatewayv2_route" "[^"]+" \{(.*?)^\}',page,re.M|re.S)
        routes = [r for r in private if 'authorizer_id' in r]
        self.assertEqual(7,len(routes))
        self.assertTrue(all(re.search(r'authorization_type\s*=\s*"CUSTOM"',r) for r in routes))
        self.assertNotIn('authorization_scopes',page)
        self.assertNotIn('jwt_configuration',page)

    def test_lite_client_uses_nonrotating_hosted_oauth_refresh(self):
        client = block((TF/'vacancy_page.tf').read_text(), 'aws_cognito_user_pool_client', 'page')
        match = re.search(r'explicit_auth_flows\s*=\s*\[([^]]*)\]', client)
        self.assertIsNotNone(match, 'Keep the explicit reviewed auth flows')
        flows = set(re.findall(r'"([^" ]+)"', match[1]))
        self.assertEqual({'ALLOW_USER_SRP_AUTH'}, flows)
        self.assertNotIn('ALLOW_REFRESH_TOKEN_AUTH', flows)
        self.assertRegex(client, r'allowed_oauth_flows\s*=\s*\["code"\]')
        rotation = re.search(r'refresh_token_rotation\s*\{([^}]*)\}', client)
        self.assertIsNotNone(rotation)
        self.assertRegex(rotation[1], r'feature\s*=\s*"DISABLED"')
        self.assertRegex(rotation[1], r'retry_grace_period_seconds\s*=\s*0\b')
        pool = block((TF/'vacancy_page.tf').read_text(), 'aws_cognito_user_pool', 'page')
        self.assertRegex(pool, r'user_pool_tier\s*=\s*"LITE"')
        self.assertRegex(client, r'allowed_oauth_flows_user_pool_client\s*=\s*true')
        self.assertRegex(client, r'generate_secret\s*=\s*false')

    def test_session_role_cannot_read_database_or_scan(self):
        session = (TF/'page_session.tf').read_text()
        policy = block(session,'aws_iam_role_policy','page_session')
        actions = re.findall(r'"((?:dynamodb|secretsmanager|rds-data):[^\"]+)"',policy)
        self.assertCountEqual(['dynamodb:GetItem','dynamodb:PutItem'],actions)
        self.assertIn('aws_dynamodb_table.page_sessions[0].arn',policy)
        page = (TF/'vacancy_page.tf').read_text()
        for role in ('vacancy_page','vacancy_feedback'):
            self.assertNotIn('dynamodb:',block(page,'aws_iam_role_policy',role))
        self.assertNotIn('aws_lambda_function_url',session)
        self.assertNotIn('access_token',session)
