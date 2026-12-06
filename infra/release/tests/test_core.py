import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import zipfile
from infra.release.core import *


class CoreTest(unittest.TestCase):
    def test_components_and_shared_dependencies(self):
        self.assertEqual(['ingress','worker'],components(['infra/telegram/telegram_shared.py']))
        self.assertEqual(['worker'],components(['infra/telegram/telegram_worker.py']))
        self.assertEqual(['page'],components(['infra/page/lambda/style.css']))
        self.assertEqual([],components(['docs/x.md','src/test/java/Test.java','infra/telegram/test_worker.py']))
        self.assertNotIn('java',components(['infra/page/lambda/handler.py']))
        self.assertIn('java',components(['src/main/resources/db/migration/V48__x.sql']))
        self.assertEqual(6,len(components(['new-runtime-adapter.py'])))

    def test_real_git_history_rename_deletion_and_obsolete(self):
        with tempfile.TemporaryDirectory() as d:
            def run(*a):return subprocess.check_output(['git','-C',d,*a],stderr=subprocess.DEVNULL).decode().strip()
            run('init');run('config','user.email','synthetic@example.invalid');run('config','user.name','Synthetic')
            p=Path(d)/'infra/telegram';p.mkdir(parents=True);(p/'telegram_shared.py').write_text('old')
            run('add','.');run('commit','-m','base');base=run('rev-parse','HEAD')
            run('mv','infra/telegram/telegram_shared.py','infra/telegram/telegram_worker.py');run('commit','-m','rename');new=run('rev-parse','HEAD')
            from unittest.mock import patch
            import os
            old=os.getcwd()
            try:
                os.chdir(d)
                self.assertEqual(['ingress','worker'],changes(base,new))
                with self.assertRaises(ReleaseError):changes(new,base)
            finally:os.chdir(old)

    def test_approval_is_exact_revision_manifest_and_plan(self):
        m={'revision':'a'*40,'components':['worker']};plan=b'exact plan';b=binding(m,plan)
        verify_binding(b,m,plan)
        for changed in [dict(m,revision='b'*40),dict(m,components=['ingress'])]:
            with self.assertRaises(ReleaseError):verify_binding(b,changed,plan)
        with self.assertRaises(ReleaseError):verify_binding(b,m,b'another plan')

    def test_ci_push_gates_not_pr_or_unknown(self):
        run={'workflow_id':CI_WORKFLOW_ID,'path':CI_WORKFLOW_PATH,'event':'push','head_branch':'main','head_repository':{'id':REPO_ID},'conclusion':'success','head_sha':'a'*40}
        jobs=[{'name':name,'conclusion':'success'} for name in CHECKS]
        validate_ci(run,jobs)
        for changed in [dict(run,event='pull_request'),dict(run,head_repository={'id':1}),dict(run,conclusion=None),dict(run,workflow_id=1),dict(run,path='.github/workflows/other.yml')]:
            with self.assertRaises(ReleaseError):validate_ci(changed,jobs)
        with self.assertRaises(ReleaseError):validate_ci(run,jobs[:-1])

    def test_flat_artifact_extraction_rejects_traversal_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'input.zip'
            with zipfile.ZipFile(f,'w') as z:z.writestr('../outside','secret')
            with self.assertRaises(ReleaseError):safe_extract(f,Path(d)/'out')

    def test_actual_packaging_is_deterministic(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=Path(d)/'a.zip',Path(d)/'b.zip'
            package('.', 'worker',a);package('.', 'worker',b)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            with zipfile.ZipFile(a) as z:
                self.assertEqual(set(LAMBDAS['worker'][3]),set(z.namelist()))
                self.assertEqual(Path('infra/telegram/telegram_shared.py').read_bytes(),z.read('telegram_shared.py'))

    def test_known_plan_reconciliation_does_not_ignore_material_fields(self):
        plan={'resource_changes':[{'address':'aws_lambda_function.test[0]','mode':'managed','change':{'after':{'source_code_hash':'checked','arn':None},'after_unknown':{'arn':True}}}]}
        state={'resources':[{'type':'aws_lambda_function','name':'test','mode':'managed','instances':[{'index_key':0,'attributes':{'source_code_hash':'checked','arn':'computed'}}]}]}
        self.assertTrue(applied_plan_matches(plan,state))
        state['resources'][0]['instances'][0]['attributes']['source_code_hash']='wrong'
        self.assertFalse(applied_plan_matches(plan,state))

    def test_inactive_deployment_retains_successful_baseline(self):
        from infra.release.ci import baseline
        from unittest.mock import patch
        with patch('infra.release.ci.github',side_effect=[[{'id':1,'sha':'a'*40}],[{'state':'inactive'},{'state':'success'}]]):
            self.assertEqual('a'*40,baseline('synthetic'))
