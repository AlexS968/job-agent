"""Offline ACL/policy contracts; mocks do not validate live AWS IAM or SDK requests."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from infra.page import skills_permissions as skills
from infra.release.acl import contracts, query

ROOT=Path(__file__).resolve().parents[2]

class SkillsPermissionContractTest(unittest.TestCase):
    def test_exact_migration_application_grants_and_no_public_execute(self):
        migration=(ROOT/'src/main/resources/db/migration/V50__dictionary_skill_inventory.sql').read_text()+(ROOT/'src/main/resources/db/migration/V53__disabled_skills_digest.sql').read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V57__*.sql')).read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V58__*.sql')).read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V59__*.sql')).read_text()
        for grant in skills.APP_GRANTS:
            self.assertIn(grant,migration)
        self.assertIn("REVOKE ALL ON FUNCTION %s FROM PUBLIC",migration)
        self.assertNotIn('GRANT ALL',migration)
        grants=[e['grant'] for e in contracts()]
        self.assertIn('GRANT EXECUTE ON FUNCTION '+skills.READER_FUNCTION+' TO job_agent_page_reader',grants)
        self.assertIn('GRANT EXECUTE ON FUNCTION '+skills.WRITER_FUNCTION+' TO job_agent_feedback_writer',grants)
        worker=[g for g in grants if g.endswith('TO job_agent_telegram_worker')]
        self.assertEqual(8,len(worker))
        self.assertTrue(all(g.startswith('GRANT EXECUTE ON FUNCTION ') for g in worker))
        self.assertFalse(any('skill_assessments' in g and g.startswith(('GRANT SELECT','GRANT UPDATE','GRANT DELETE')) and not g.endswith('TO job_agent_app') for g in grants))

    def test_queue_permission_is_exact_and_installation_only(self):
        policy=json.loads((ROOT/'infra/release/owner-policies/skills-digest-batch-send.json.template').read_text())
        self.assertEqual('2012-10-17',policy['Version'])
        self.assertEqual([{'Sid':'WakeExistingTelegramWorkerForSkillsDigest','Effect':'Allow','Action':'sqs:SendMessage','Resource':'${existing_telegram_fifo_arn}'}],policy['Statement'])

    def test_upgrade_requires_v59_and_checks_effective_boundary(self):
        # The real SDK is imported by the existing operator module; calls are mocked.
        import sys
        sys.path.insert(0,str(ROOT/'infra/page'))
        import prepare_feedback
        with patch.object(prepare_feedback,'verify_schema') as schema,patch.object(prepare_feedback,'execute',return_value={'records':[[{'stringValue':'true'}]]}) as execute:
            skills.upgrade('synthetic-rds','cluster','migrator')
        schema.assert_called_once_with('synthetic-rds','cluster','migrator',minimum=59)
        self.assertEqual([('synthetic-rds','cluster','migrator','GRANT EXECUTE ON FUNCTION '+skills.READER_FUNCTION+' TO job_agent_page_reader'),
                          ('synthetic-rds','cluster','migrator','GRANT EXECUTE ON FUNCTION '+skills.WRITER_FUNCTION+' TO job_agent_feedback_writer')],
                         [c.args for c in execute.call_args_list[:2]])
        self.assertIn(skills.execution_boundary_sql(), execute.call_args_list[-1].args[-1])

    def test_release_checks_denial_and_only_grants_intended_callers(self):
        entries = contracts()
        sql = query(entries)
        self.assertIn("'skills_execution_boundary'", sql)
        self.assertIn(skills.execution_boundary_sql(), sql)
        migration = (ROOT/'src/main/resources/db/migration/V55__skills_execution_boundaries.sql').read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V57__*.sql')).read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V58__*.sql')).read_text()
        migration += next((ROOT/'src/main/resources/db/migration').glob('V59__*.sql')).read_text()
        for signature, caller in skills.EXECUTION_CONTRACT:
            with self.subTest(signature=signature):
                self.assertIn("'" + signature + "'", migration)
                grants = [entry['grant'] for entry in entries if
                          entry['grant'].startswith('GRANT EXECUTE ON FUNCTION ' + signature + ' TO ')]
                expected = [] if caller is None else [f'GRANT EXECUTE ON FUNCTION {signature} TO {caller}']
                self.assertEqual(expected, grants)
        self.assertIn('has_function_privilege', sql)
        self.assertIn('aclexplode', sql)
        self.assertIn('proowner', sql)

    def test_operator_rejects_reintroduced_effective_access(self):
        import prepare_feedback
        with patch.object(prepare_feedback, 'verify_schema'), patch.object(
                prepare_feedback, 'execute', return_value={'records':[[{'stringValue':'false'}]]}):
            with self.assertRaisesRegex(RuntimeError, 'execution boundary'):
                skills.upgrade('synthetic-rds', 'cluster', 'migrator')
