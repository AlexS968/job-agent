import unittest
from infra.release.authority import authority_scope
from infra.release.core import ReleaseError


class AuthorityTest(unittest.TestCase):
    def test_new_resource_delete_and_policy_expansion_fail_before_merge(self):
        lambda_code='resource "aws_lambda_function" "page" {\n  memory_size = 128\n}'
        role='resource "aws_iam_role_policy" "reader" {\n  policy = "read only"\n}'
        baseline={'main.tf':lambda_code+'\n'+role}
        authority_scope(baseline, {'main.tf':lambda_code.replace('128','256')+'\n'+role})
        for changed in (lambda_code, baseline['main.tf']+'\nresource "aws_s3_bucket" "new" {\n}', baseline['main.tf'].replace('read only','iam:*')):
            with self.assertRaises(ReleaseError):
                authority_scope(baseline,{'main.tf':changed})

    def test_edited_unsupported_resource_is_rejected(self):
        route='resource "aws_apigatewayv2_route" "example" {\n  route_key = "GET /old"\n}'
        with self.assertRaisesRegex(ReleaseError,'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED'):
            authority_scope({'main.tf':route},{'main.tf':route.replace('/old','/new')})

    def test_managed_reader_is_unchanged_but_reimport_is_rejected(self):
        from infra.release.core import plan_scope
        source = 'resource "aws_iam_role_policy" "frontend_release_read" {\n  name = "frontend-delivery-bootstrap"\n}'
        authority_scope({'page.tf':source}, {'page.tf':source})
        with self.assertRaisesRegex(ReleaseError,'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED'):
            authority_scope({}, {'page.tf':source})
        resource={'address':'aws_iam_role_policy.frontend_release_read[0]','mode':'managed','type':'aws_iam_role_policy',
                  'change':{'actions':['no-op']}}
        plan={'configuration':{'root_module':{'resources':[]}},'resource_changes':[resource]}
        self.assertEqual([],plan_scope(plan,{'components':['infrastructure']}))
        resource['change']['importing']={'id':'job-agent-p5a-vacancy-reader:frontend-delivery-bootstrap'}
        with self.assertRaisesRegex(ReleaseError,'INFRASTRUCTURE_AUTHORITY_REVIEW_REQUIRED'):
            plan_scope(plan,{'components':['infrastructure']})

    def test_pull_request_checks_use_merge_base_not_main_tip(self):
        import json
        import os
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from infra.release import ci
        head='a'*40;main='b'*40;base='c'*40
        with tempfile.TemporaryDirectory() as directory:
            event=Path(directory)/'event.json';event.write_text(json.dumps({'pull_request':{'base':{'sha':main}}}))
            with patch.dict(os.environ,{'GITHUB_EVENT_NAME':'pull_request','GITHUB_EVENT_PATH':str(event)}), \
                    patch.object(ci,'git',side_effect=[head,base]) as git,patch.object(ci,'baseline',return_value=main), \
                    patch.object(ci,'changes',return_value=[]),patch.object(ci,'verify_new_migrations') as migration, \
                    patch.object(ci,'verify_authority') as authority:
                ci.build(Path(directory)/'output')
            git.assert_any_call('merge-base',main,head)
            self.assertEqual(base,migration.call_args.args[0]);self.assertEqual(base,authority.call_args.args[0])
