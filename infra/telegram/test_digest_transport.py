"""Pure isolated digest-transport tests; no SDK, HTTP, SQS or production SQL acceptance."""
import html
import re
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch
import telegram_digest as digest

JOB=dict(v=1,kind='SKILLS_DIGEST',digest_id='11111111-1111-4111-8111-111111111111',generation='22222222-2222-4222-8222-222222222222')
CLAIM=dict(outcome='CLAIMED',claim='33333333-3333-4333-8333-333333333333',chat_id=456,locale='en',items=[dict(name='Java <&>',profiles=['alex-de'])])

class DigestTransportTest(unittest.TestCase):
    def worker(self):
        return SimpleNamespace(digest_enabled=True,monotonic=lambda:0,cluster='synthetic',database_name='job_agent',secret='synthetic',bot_id='123',rds=object(),
                               website='https://example.test',token=Mock(return_value='synthetic-token'),screen_sender=Mock(return_value=('DELIVERED',901,None,'OK')),defer=Mock())
    def test_envelope_is_small_exact_and_does_not_accept_actor_or_token_fields(self):
        self.assertEqual(JOB,digest.envelope(json.dumps(JOB)))
        for extra in ({'chat_id':456},{'token':'private'},{'v':2},{'generation':'bad'}):
            value=dict(JOB,**extra)
            with self.assertRaises((ValueError,TypeError)):digest.envelope(json.dumps(value))
        with self.assertRaises(ValueError):digest.envelope('{"v":1,"v":1}')
        with self.assertRaises(ValueError):digest.envelope(' '*513)
    def test_disabled_gate_makes_no_database_token_or_external_call(self):
        worker=self.worker();worker.digest_enabled=False
        with patch.object(digest,'DigestDatabase') as db:
            self.assertTrue(digest.deliver(worker,{},JOB,50));db.assert_not_called()
        worker.token.assert_not_called();worker.screen_sender.assert_not_called()
    def test_success_is_one_new_send_then_durable_completion(self):
        worker=self.worker();db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,{'outcome':'ARMED'},{'outcome':'SENT'}]
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertTrue(digest.deliver(worker,{},JOB,50))
        self.assertEqual(['process','claim','reconcile','complete'],[c.args[0] for c in db.call.call_args_list]);worker.screen_sender.assert_called_once()
        self.assertEqual('https://example.test#skills',worker.screen_sender.call_args.args[3]['reply_markup']['inline_keyboard'][0][0]['url']);self.assertIsNone(worker.screen_sender.call_args.args[4]);self.assertEqual('DELIVERED',db.call.call_args.kwargs['result'])
    def test_terminal_or_disabled_database_state_does_not_retrieve_token_or_send(self):
        for state in ('SENT','UNCERTAIN','DISABLED','STALE','FAILED'):
            worker=self.worker();db=Mock();db.call.return_value={'outcome':state}
            with patch.object(digest,'DigestDatabase',return_value=db):self.assertTrue(digest.deliver(worker,{},JOB,50))
            worker.token.assert_not_called();worker.screen_sender.assert_not_called()
    def test_uncertain_arm_never_sends_or_blindly_retries(self):
        worker=self.worker();db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,RuntimeError('synthetic')]
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertFalse(digest.deliver(worker,{},JOB,50))
        worker.screen_sender.assert_not_called();worker.defer.assert_called_once()
    def test_uncertain_send_is_recorded_once_and_completion_retries_do_not_resend(self):
        worker=self.worker();worker.screen_sender.return_value=('AMBIGUOUS',None,None,'HTTP_UNCERTAIN')
        db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,{'outcome':'ARMED'},RuntimeError('synthetic'),{'outcome':'UNCERTAIN'}]
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertTrue(digest.deliver(worker,{},JOB,50))
        worker.screen_sender.assert_called_once();self.assertEqual('AMBIGUOUS',db.call.call_args.kwargs['result'])
    def test_completion_failure_preserves_uncertainty_and_does_not_resend(self):
        worker=self.worker();db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,{'outcome':'ARMED'}]+[RuntimeError('synthetic')]*3
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertFalse(digest.deliver(worker,{},JOB,50))
        worker.screen_sender.assert_called_once();worker.defer.assert_called_once()
    def test_insufficient_budget_does_not_claim_or_send(self):
        worker=self.worker()
        with patch.object(digest,'DigestDatabase') as db:self.assertFalse(digest.deliver(worker,{},JOB,20));db.assert_not_called()
        worker.screen_sender.assert_not_called()
    def test_render_escapes_all_selected_names_without_dropping_notified_items(self):
        for locale in ('en','de','ru'):
            claim=dict(CLAIM,locale=locale,more=True,items=[dict(name='<script>😀'*160,profiles=['alex-de','alex-at']) for _ in range(12)])
            result=digest.render(claim,'https://example.test')
            self.assertNotIn('<script>',result['text']);self.assertEqual(12,result['text'].count('• '));self.assertLessEqual(digest.units(html.unescape(re.sub(r'<[^>]*>','',result['text']))),3500);self.assertLess(len(json.dumps(result,ensure_ascii=False).encode()),16000)
        with self.assertRaises(ValueError):digest.render(dict(CLAIM,items=[]),'https://example.test')
        with self.assertRaises(ValueError):digest.render(dict(CLAIM,items=CLAIM['items']*13),'https://example.test')

    def test_worker_dispatches_digest_before_ordinary_payload_validation(self):
        import telegram_worker
        worker=telegram_worker.Worker('123','/synthetic','cluster','job_agent','secret',rds=Mock(),ssm=Mock(),sqs=Mock(),queue_url='queue',monotonic=lambda:0)
        with patch.object(digest,'deliver',return_value=True) as deliver:
            self.assertEqual({'batchItemFailures':[]},worker.handle({'Records':[{'messageId':'synthetic','body':json.dumps(JOB)}]}))
        deliver.assert_called_once();worker.ssm.get_parameter.assert_not_called()
    def test_revocation_before_arm_and_thrown_transport_do_not_fabricate_success(self):
        worker=self.worker();db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,{'outcome':'STALE'}]
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertTrue(digest.deliver(worker,{},JOB,50))
        worker.screen_sender.assert_not_called()
        worker=self.worker();worker.screen_sender.side_effect=RuntimeError('synthetic')
        db=Mock();db.call.side_effect=[{'outcome':'READY'},CLAIM,{'outcome':'ARMED'}]
        with patch.object(digest,'DigestDatabase',return_value=db):self.assertFalse(digest.deliver(worker,{},JOB,50))
        self.assertEqual(3,db.call.call_count);worker.screen_sender.assert_called_once()

    def test_dense_escaped_names_and_incomplete_evidence_are_bounded(self):
        for locale in ('en','de','ru'):
            result=digest.render(dict(CLAIM,locale=locale,more=True,incomplete=True,items=[dict(name='&'*255,profiles=['alex-de','alex-at']) for _ in range(12)]),'https://example.test')
            self.assertEqual(12,result['text'].count('• '))
            self.assertLessEqual(digest.units(html.unescape(re.sub(r'<[^>]*>','',result['text']))),3500)
            self.assertLess(len(json.dumps(result,ensure_ascii=False).encode()),16000)
    def test_worker_archive_contains_exact_module_with_terraform_parity(self):
        from pathlib import Path
        import tempfile
        import zipfile
        from infra.release.core import package
        root=Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as temporary:
            archive=Path(temporary)/'worker.zip';package(root,'worker',archive)
            with zipfile.ZipFile(archive) as zipped:self.assertEqual((root/'infra/telegram/telegram_digest.py').read_bytes(),zipped.read('telegram_digest.py'))
        self.assertIn('filename = "telegram_digest.py"',(root/'infra/terraform/telegram.tf').read_text())
        self.assertIn('jobagent.skills.digest.enabled=false',(root/'src/main/resources/application.properties').read_text())
        self.assertNotIn('SKILLS_DIGEST_DELIVERY_ENABLED',(root/'infra/terraform/telegram.tf').read_text())
