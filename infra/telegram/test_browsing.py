"""Offline C1 UI, callback admission, command identity and worker delivery boundaries."""

import html
import json
import re
import pathlib
import subprocess
import sys
import tempfile
import zipfile
import unittest
from unittest.mock import Mock, patch

import telegram_browsing as ui
import telegram_shared as shared
import telegram_worker as worker
import telegram_http as http
from test_http import Connection
import test_ingress


def screen(view="MENU", locale="en"):
    return {"view": view, "locale": locale, "profile": "alex-de", "profiles": ["alex-de"],
            "actions": {key: "c:" + "a" * 32 for key in ("SHOW", "PROFILES", "HELP", "MENU", "DETAILS", "NEXT", "COLLAPSE", "LANG_EN", "LANG_DE", "LANG_RU", "PROFILE_DE")},
            "expanded": False, "card": {"title": "Synthetic <Java> & Backend", "employer": "Example",
            "url": "https://example.test/job?x=1&y=2", "location": "Germany · Remote",
            "description": "😀<&>" * 2000, "source": "LINKEDIN", "dateFacts": {},
            "contextHash": "a" * 64}}


class BrowsingTest(unittest.TestCase):
    def test_worker_archive_imports_without_repository_path_or_sdk(self):
        root=pathlib.Path(__file__).resolve().parents[2]
        terraform=(root/'infra/terraform/telegram.tf').read_text()
        archive=terraform.split('data "archive_file" "telegram_worker"',1)[1].split('resource ',1)[0]
        names=re.findall(r'filename = "([a-z_]+\.py)"',archive)
        self.assertIn('telegram_browsing.py',names)
        with tempfile.TemporaryDirectory() as directory:
            path=pathlib.Path(directory)/'worker.zip'
            with zipfile.ZipFile(path,'w') as package:
                for name in names:
                    package.write(root/'infra/telegram'/name,name)
            code="import sys; sys.path.insert(0,sys.argv[1]); import telegram_worker; assert callable(telegram_worker.lambda_handler)"
            result=subprocess.run([sys.executable,'-I','-c',code,str(path)],cwd=directory,capture_output=True,text=True)
            self.assertEqual(0,result.returncode,result.stderr)

    def test_locales_escaping_utf16_and_honest_unknowns(self):
        self.assertEqual(set(ui.COPY['en']), set(ui.COPY['de']))
        self.assertEqual(set(ui.COPY['en']), set(ui.COPY['ru']))
        for locale in ui.COPY:
            for expanded in (False, True):
                value = screen("CARD", locale)
                value["expanded"] = expanded
                rendered = ui.render_screen(value, "https://example.test")
                self.assertIn("&lt;Java&gt; &amp;", rendered["text"])
                self.assertLessEqual(ui.units(html.unescape(re.sub(r'<[^>]*>', '', rendered['text']))), 3500)
                self.assertFalse(rendered["protect_content"])
                self.assertTrue(rendered['link_preview_options']['is_disabled'])
                self.assertEqual("https://example.test/job?x=1&y=2", rendered['reply_markup']['inline_keyboard'][0][0]['url'])
                self.assertNotIn("€80", rendered['text'])
        self.assertIsNone(ui.safe_url("javascript:alert(1)"))
        self.assertIsNone(ui.safe_url("https://user:password@example.test"))
        self.assertEqual(ui.render_screen(screen(locale='unsupported'), None), ui.render_screen(screen(), None))

    def test_rich_non_ascii_card_retains_required_sections_within_limit(self):
        for locale in ui.COPY:
            value=screen('CARD',locale)
            value['expanded']=True
            value['card'].update(title='😀'*240, employer='😀'*160, location='😀'*240,
                countryEvidence='😀'*300, reason='ROLE_DETAILS_UNKNOWN',
                unknowns=['SALARY_UNKNOWN','REMOTE_POLICY_UNKNOWN','ROLE_NOT_ESTABLISHED','OTHER'],
                earlierDecisionContext=True,
                dateFacts={'publication':{'kind':'RELATIVE','wording':'😀'*200,'observedAt':'2026-12-01T10:00:00Z'},
                           'latestAlertReceivedAt':'2026-12-01T10:00:00Z','firstStoredAt':'2026-12-01T10:00:00Z'})
            rendered=ui.render_screen(value,None)
            visible=html.unescape(re.sub(r'<[^>]*>','',rendered['text']))
            self.assertLessEqual(ui.units(visible),3500)
            self.assertIn(ui.COPY[locale]['source'],visible)
            self.assertIn(ui.COPY[locale]['staging'],visible)

    def test_menu_profiles_help_empty_end_and_no_fake_decisions(self):
        for view in ("MENU", "HELP", "PROFILES", "EMPTY", "END", "ERROR"):
            rendered = ui.render_screen(screen(view), "https://example.test")
            buttons = rendered['reply_markup']['inline_keyboard']
            self.assertTrue(all(len(row) == 1 for row in buttons))
            self.assertFalse(any('decision' in button.get('callback_data', '') for row in buttons for button in row))
            if view == 'PROFILES':
                self.assertFalse(any(button['text']=='Austria' for row in buttons for button in row))
        self.assertIn("Search profile: Germany", ui.render_screen(screen(), None)['reply_markup']['inline_keyboard'][1][0]['text'])

    def test_relative_publication_and_conflict_are_not_fabricated_dates(self):
        value = screen('CARD')
        value['card']['dateFacts'] = {'publication': {'kind':'RELATIVE','wording':'2 days ago','observedAt':'2026-12-01T10:00:00Z'}}
        text = ui.render_screen(value, None)['text']
        self.assertIn('Source wording: 2 days ago', text)
        self.assertIn('Observed: 2026-12-01', text)
        value['card']['dateFacts'] = {'publication':{'kind':'DATE_ONLY','value':'2026-12-01'},'publicationDisagreement':True}
        self.assertNotIn('Publication evidence: 2026-12-01', ui.render_screen(value,None)['text'])

    def callback(self):
        return {'update_id':9,'callback_query': {'id':'synthetic_callback','data':'c:'+'a'*32,
            'received_at':99999999, 'from':{'id':456,'is_bot':False},
            'message':{'message_id':8,'date':1,'from':{'id':123,'is_bot':True},
                       'chat':{'id':456,'type':'private'}}}}

    def test_callback_date_is_ingress_time_not_old_message_or_client_time(self):
        update = self.callback()
        payload = shared.parse_update(json.dumps(update),'123',1000)
        self.assertEqual(1000,payload['received_at'])
        self.assertNotIn('message_date', payload)
        self.assertFalse(shared.expired(payload,1001))
        self.assertEqual(payload, shared.parse_payload(shared.validate_payload(payload),'123',1001))
        for change in ({'inline_message_id':'bad'}, {'data':'vacancy:123'}, {'from':{'id':457,'is_bot':False}}):
            update=self.callback();update['callback_query'].update(change)
            self.assertIsNone(shared.parse_update(json.dumps(update),'123',1000))
        update=self.callback();update['callback_query']['message']['from']['id']=999
        self.assertIsNone(shared.parse_update(json.dumps(update),'123',1000))

    def test_http_one_send_then_edit_and_generic_ack(self):
        body=ui.render_screen(screen(),None)
        for message_id,method in ((None,'sendMessage'),(9,'editMessageText')):
            connection=Connection()
            self.assertEqual('DELIVERED',http.send_screen('123:synthetic_token','123',456,body,message_id,1020,lambda:1000,lambda *_args,**_kwargs:connection)[0])
            self.assertEqual('/bot123:synthetic_token/'+method, connection.request_call[0][1])
            self.assertFalse(json.loads(connection.request_call[1]['body'])['protect_content'])
        connection=Connection(body=b'{"ok":true,"result":true}')
        self.assertEqual('DELIVERED', http.answer_callback('123:synthetic_token','123',456,'synthetic_callback',1002,lambda:1000,lambda *_args,**_kwargs:connection)[0])
        self.assertEqual({'callback_query_id':'synthetic_callback'},json.loads(connection.request_call[1]['body']))

    def test_worker_ack_before_db_and_uncertain_reply_never_resends(self):
        app=worker.Worker('123','/bot','cluster','job_agent','secret',rds=Mock(),ssm=Mock(),sqs=Mock(),
                          queue_url='queue',monotonic=lambda:1000,wall=lambda:1000,
                          screen_sender=Mock(return_value=('AMBIGUOUS',None,None,'HTTP_UNCERTAIN')),
                          acknowledger=Mock())
        payload=shared.parse_update(json.dumps(self.callback()),'123',1000)
        events=[]
        app.acknowledger.side_effect=lambda *_args:events.append('ack')
        db=Mock()
        def call(operation,*args):
            events.append(operation)
            return {'process':{'outcome':'OK'},'claim':{'outcome':'OK','claim':'00000000-0000-4000-8000-000000000001','screen':screen(),'message_id':8},'complete':{'outcome':'UNCERTAIN'}}[operation]
        db.call.side_effect=call
        with patch.object(worker,'BrowseDatabase',return_value=db):
            self.assertTrue(app.run_browse({},payload,'123:synthetic_token',1050))
        self.assertEqual(['ack','process','claim','complete'],events)
        self.assertEqual(1,app.screen_sender.call_count)
        self.assertEqual(8,app.screen_sender.call_args.args[4])
        db.call.side_effect=lambda op,*args: {'outcome':'REPLAY'} if op=='process' else {'outcome':'UNCERTAIN'}
        with patch.object(worker,'BrowseDatabase',return_value=db):
            self.assertTrue(app.run_browse({},payload,'123:synthetic_token',1050))
        self.assertEqual(1,app.screen_sender.call_count)


class CallbackIngressTest(unittest.TestCase):
    def test_authenticated_callback_admission(self):
        fixture = test_ingress.IngressTest()
        fixture.setUp()
        for user in (456, 457):
            fixture.sqs.reset_mock()
            update = BrowsingTest().callback()
            update['callback_query']['from']['id'] = user
            update['callback_query']['message']['chat']['id'] = user
            event = fixture.event()
            event['body'] = json.dumps(update)
            self.assertEqual(200, fixture.app.handle(event)['statusCode'])
            if user == 456:
                payload = json.loads(fixture.sqs.send_message.call_args.kwargs['MessageBody'])
                self.assertEqual(1000, payload['received_at'])
                self.assertEqual('CALLBACK', payload['kind'])
            else:
                fixture.sqs.send_message.assert_not_called()

class CommandMenuTest(unittest.TestCase):
    def test_command_menu_is_prepared_and_read_back_in_each_locale(self):
        import telegram_operator as tool
        configured={}
        def sender(url,payload):
            if url.endswith('/setMyCommands'):
                configured[payload['language_code']]=payload['commands']
                return True
            return configured[payload['language_code']]
        self.assertEqual('VERIFIED',tool.configure_commands('123:synthetic_token',sender))
        self.assertEqual({'','en','de','ru'},set(configured))
        self.assertTrue(all([c['command'] for c in commands]==['start','status','help'] for commands in configured.values()))
