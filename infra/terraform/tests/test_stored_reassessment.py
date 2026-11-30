"""Restricted manual reassessment task must never inherit business credentials/schedules."""
from pathlib import Path
import re
import unittest

ROOT=Path(__file__).parents[1]


class StoredReassessmentTaskTest(unittest.TestCase):
    def test_execution_secret_allowlist_and_runtime_role_are_separate(self):
        source=(ROOT/'stored_reassessment.tf').read_text()
        statement=re.search(r'Action = \["secretsmanager:GetSecretValue"\], Resource = \[([^]]+)\]',source)
        self.assertIsNotNone(statement)
        self.assertEqual({'var.app_db_secret_arn','var.scheduled_de_profile_secret_arn','var.scheduled_at_profile_secret_arn'},
                         {part.strip() for part in statement[1].split(',')})
        self.assertRegex(source,r'execution_role_arn\s*=\s*aws_iam_role.stored_reassessment_execution\[0\].arn')
        self.assertRegex(source,r'task_role_arn\s*=\s*aws_iam_role.task.arn')
        self.assertNotIn('aws_scheduler_schedule',source)
        self.assertNotIn('iam:PassRole',source) # operator permission is not granted to the task
        self.assertNotRegex(source,r'(?:sqs:|sns:|BRIGHTDATA_API_TOKEN|TAVILY_API_KEY|GMAIL_OAUTH)')
    def test_only_db_and_profiles_injected_and_collection_is_disabled(self):
        source=(ROOT/'stored_reassessment.tf').read_text()
        names=set(re.findall(r'\{ name = "([^"]+)", valueFrom',source))
        self.assertEqual({'DB_PASSWORD','JOBAGENT_SCHEDULED_DE_PROFILE_JSON','JOBAGENT_SCHEDULED_AT_PROFILE_JSON'},names)
        for gate in ('SQS_ENABLED','SCHEDULED_ENABLED','GMAIL_CUTOVER','LINKEDIN_ENRICHMENT_ENABLED','DISCOVERY_ENABLED'):
            self.assertRegex(source,rf'name = "JOBAGENT_{gate}", value = "false"')
        self.assertRegex(source,r'command\s*=\s*\["--mode=evaluate-rules"\]')
        self.assertRegex(source,r'stopTimeout\s*=\s*30\b')
        self.assertIn('@${var.image_digest}',source)
        scheduler=(ROOT/'scheduled_batch.tf').read_text()
        self.assertNotIn('stored_reassessment',scheduler)
