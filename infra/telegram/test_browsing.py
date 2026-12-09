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
    def test_null_unknowns_match_empty_and_missing_for_salary_cards(self):
        for locale in ('en', 'de', 'ru'):
            for source in ('HIMALAYAS', 'LINKEDIN'):
                for expanded in (False, True):
                    with self.subTest(locale=locale, source=source, expanded=expanded):
                        value = screen('CARD', locale)
                        value['expanded'] = expanded
                        value['card']['source'] = source
                        value['card']['sourceFacts'] = {
                            'salary': {'minSalary': 80000, 'maxSalary': 120000,
                                       'currency': 'EUR', 'period': 'annual'}}
                        value['card']['unknowns'] = []
                        expected = ui.render_screen(value, None)
                        value['card']['unknowns'] = None
                        self.assertEqual(expected, ui.render_screen(value, None))
                        del value['card']['unknowns']
                        self.assertEqual(expected, ui.render_screen(value, None))

    def test_salary_explanations_and_unavailable_facts_in_all_locales(self):
        for locale in ('en','de','ru'):
            value=screen('CARD',locale)
            value['card']['sourceFacts']={'version':'linkedin-salary-facts-v2','salaryStatus':'AMBIGUOUS',
                'salary':{'minSalary':80000,'maxSalary':80000,'currency':'USD','period':'year','basis':'BASE'}}
            value['card']['unknowns']=['SALARY_EVIDENCE_UNRESOLVED']
            text=ui.render_screen(value,'https://example.test/')['text']
            self.assertIn('80000 USD',text)
            self.assertIn(ui.SALARY_COPY[locale]['BASE'],text)
            self.assertIn(ui.SALARY_COPY[locale]['SALARY_EVIDENCE_UNRESOLVED'],text)
            value['card']['sourceFacts']={'version':'linkedin-salary-facts-v2','salaryStatus':'UNAVAILABLE'}
            value['card']['unknowns']=['SALARY_FACTS_UNAVAILABLE']
            text=ui.render_screen(value,'https://example.test/')['text']
            self.assertIn(ui.SALARY_COPY[locale]['SALARY_FACTS_UNAVAILABLE'],text)
            self.assertNotIn('80000',text)

    def test_linkedin_salary_facts_all_locales_and_details(self):
        for locale in ('en','de','ru'):
            value=screen('CARD',locale)
            value['card']['sourceFacts']={'version':'linkedin-salary-facts-v2','salaryStatus':'STATED',
                'salary':{'minSalary':210000,'maxSalary':300000,'currency':'USD','period':'year'},
                'salaryEvidence':'Salary: USD 210,000–300,000 annually'}
            value['card']['unknowns']=['SALARY_NOT_COMPARABLE']
            compact=ui.render_screen(value,'https://example.test/')['text']
            self.assertIn('USD',compact)
            self.assertIn('210000',compact)
            self.assertIn({'en':'year','de':'Jahr','ru':'год'}[locale],compact)
            value['expanded']=True
            detail=ui.render_screen(value,'https://example.test/')['text']
            self.assertIn('Salary: USD 210,000–300,000 annually',detail)
            value['card']['sourceFacts']['salaryStatus']='AMBIGUOUS'
            value['card']['sourceFacts']['salary']={}
            text=ui.render_screen(value,'https://example.test/')['text']
            self.assertTrue(any(word in text for word in ('incomplete or conflicting','unvollständig','неполны')))

    def test_selection_menu_locales_and_no_counter(self):
        expected = {"en": ("For review", "Needs assessment"),
                    "de": ("Zur Prüfung", "Bewertung ausstehend"),
                    "ru": ("К рассмотрению", "Требуют оценки")}
        for locale, labels in expected.items():
            screen = {"view": "MENU", "locale": locale, "profile": "alex-de",
                      "actions": {key: "c:" + "a" * 32 for key in ("SHOW", "ASSESS")}}
            rendered = ui.render_screen(screen, "https://example.test")
            text = [b["text"] for row in rendered["reply_markup"]["inline_keyboard"] for b in row]
            self.assertEqual(list(labels), text[:2])

    def test_reopen_list_notice_has_working_list_buttons_without_counters(self):
        for locale in ('en','de','ru'):
            value=screen('MENU',locale)
            value.update(notice='REOPEN_LIST',card=None,counters=None,
                         actions={k:'c:'+'a'*32 for k in ('SHOW','ASSESS')})
            rendered=ui.render_screen(value,None)
            self.assertIn(ui.COUNTER_COPY[locale]['reopen'],rendered['text'])
            self.assertNotIn(ui.COUNTER_COPY[locale]['undecided'].split(':')[0],rendered['text'])
            buttons=rendered['reply_markup']['inline_keyboard']
            self.assertEqual([ui.COPY[locale]['SHOW'],ui.COPY[locale]['ASSESS']],
                             [b['text'] for row in buttons for b in row])

    def test_counter_headers_changed_and_end_in_all_locales(self):
        expected = {"en": ("Vacancy 4 of 12", "Without a decision: 7"),
                    "de": ("Stelle 4 von 12", "Ohne Entscheidung: 7"),
                    "ru": ("Вакансия 4 из 12", "Без решения: 7")}
        for locale, labels in expected.items():
            for expanded in (False, True):
                value = screen("CARD", locale)
                value.update(filter="NORMAL", expanded=expanded,
                             counters={"position": 4, "total": 12, "undecided": 7})
                rendered = ui.render_screen(value, "https://example.test")
                for label in labels: self.assertIn(label, rendered["text"])
                self.assertLessEqual(ui.units(html.unescape(re.sub(r'<[^>]*>', '', rendered['text']))), 3500)
                # Counter metadata cannot enter the card's immutable source context.
                self.assertEqual("a" * 64, value["card"]["contextHash"])
            for view in ("UNAVAILABLE", "END"):
                value = screen(view, locale)
                value.update(filter="NORMAL", card=None, counters={"position": 4 if view == "UNAVAILABLE" else None, "total": 12, "undecided": 7})
                rendered = ui.render_screen(value, "https://example.test")
                self.assertIn(labels[1], rendered["text"])
                self.assertIn(ui.COUNTER_COPY[locale]["changed" if view == "UNAVAILABLE" else "end"], rendered["text"])
                if view == "UNAVAILABLE":
                    value["notice"] = "SAVED"
                    self.assertTrue(ui.render_screen(value, "https://example.test")["text"].startswith(ui.labels(locale, ui.REASON_COPY[locale])["SAVED"]))
                    self.assertIn(ui.COPY[locale]["NEXT"], str(rendered["reply_markup"]))
                else: self.assertNotIn(labels[0], rendered["text"])
            history = screen("CARD", locale)
            history.update(filter="INTERESTED", counters={"position": 4, "total": 12, "undecided": 7})
            self.assertNotIn(labels[0], ui.render_screen(history, "https://example.test")["text"])
        for bad in ({"position":0,"total":1,"undecided":0}, {"position":1,"total":1,"undecided":2}):
            with self.assertRaisesRegex(ValueError, "COUNTER_SHAPE"):
                ui.counter_header({"filter":"NORMAL","counters":bad},"en")

    def test_back_directions_and_unavailable_have_no_stale_card(self):
        for locale in ('en','de','ru'):
            for keys in (('BACK',), ('NEXT',), ('BACK','NEXT'), ()):
                value=screen('UNAVAILABLE',locale)
                value.update(card=None,actions={k:'c:'+'a'*32 for k in (*keys,'MENU')})
                rendered=ui.render_screen(value,None)
                rows=rendered['reply_markup']['inline_keyboard']
                self.assertEqual([ui.COPY[locale][k] for k in (*keys,'MENU')],
                                 [b['text'] for row in rows for b in row])
                self.assertNotIn('Synthetic',rendered['text'])
                self.assertNotIn('url',str(rows))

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
                countryEvidence='😀'*300, reason='ROLE_DETAILS_UNKNOWN', ownerReasons=list(ui.REASONS['NEED_MORE_INFO']),
                unknowns=['SALARY_UNKNOWN','REMOTE_POLICY_UNKNOWN','ROLE_NOT_ESTABLISHED','OTHER'],
                earlierDecisionContext=True,
                dateFacts={'publication':{'kind':'RELATIVE','wording':'😀'*200,'observedAt':'2026-12-01T10:00:00Z'},
                           'latestAlertReceivedAt':'2026-12-01T10:00:00Z','firstStoredAt':'2026-12-01T10:00:00Z'})
            rendered=ui.render_screen(value,None)
            visible=html.unescape(re.sub(r'<[^>]*>','',rendered['text']))
            self.assertLessEqual(ui.units(visible),3500)
            self.assertIn(ui.COPY[locale]['source'],visible)
            for reason in ui.REASONS['NEED_MORE_INFO']: self.assertIn(ui.REASON_COPY[locale][reason],visible)
            self.assertNotIn('C2', visible)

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
        self.assertIn('Observed: 01.12.2026 · 10:00 (UTC)', text)
        value['card']['dateFacts'] = {'publication':{'kind':'DATE_ONLY','value':'2026-12-01'},'publicationDisagreement':True}
        self.assertNotIn('Publication evidence: 2026-12-01', ui.render_screen(value,None)['text'])

    def test_source_facts_compact_card_and_useful_details(self):
        value = screen('CARD','ru')
        value['card'].update(employer='Employer not verified', description='', countryEligibility='CONFIRMED',
            dateFacts={'publication':{'kind':'TIMESTAMP','field':'pubDate','value':'2026-12-03T20:23:44Z'}},
            sourceFacts={'employer':'micro1','employerVerification':'UNVERIFIED','contract':'Contractor',
                'remoteScope':'WORLDWIDE','arrangement':'REMOTE','workload':'~15 hrs a week',
                'salary':{'minSalary':80,'maxSalary':120,'currency':'USD','period':'hourly'},
                'summary':'Train AI systems using software engineering workflows.',
                'description':'Detailed responsibilities: reproducible environments and reference solutions.',
                'skills':[{'name':'JAVA','key':'java','requirement':'REQUIRED','evidence':'C++, Python, JAVA or Rust'}],
                'conditions':['Compensation is output-based; experts are paid per task.']})
        compact=ui.render_screen(value,None)['text']
        self.assertIn('micro1',compact)
        self.assertIn('80–120 USD / час',compact)
        self.assertIn('Весь мир',compact)
        self.assertIn('03.12.2026 · 20:23 (UTC)',compact)
        self.assertEqual(1,compact.count('⚠'))
        self.assertNotIn('Employer not verified',compact)
        self.assertNotIn('структурированных данных нет',compact)
        self.assertNotIn('2026-12-03T',compact)
        value['expanded']=True
        detailed=ui.render_screen(value,None)['text']
        self.assertIn('reproducible environments',detailed)
        self.assertIn('C++, Python, JAVA or Rust',detailed)
        value['card']['dateFacts']['publication']['field']='updatedAt'
        self.assertIn('Обновлено:',ui.render_screen(value,None)['text'])
        self.assertNotIn('Опубликовано:',ui.render_screen(value,None)['text'])

    def test_fact_payload_remains_bounded_with_non_ascii_and_all_sections(self):
        value=screen('CARD','ru');value['expanded']=True
        value['card']['sourceFacts']={'employer':'😀'*400,'summary':'😀'*600,'description':'😀'*6000,
            'contract':'😀'*300,'workload':'😀'*300,'arrangement':'REMOTE',
            'locationRestrictions':['😀'*300]*5,'salary':{'minSalary':80,'maxSalary':120,'period':'hourly','currency':'USD'},
            'skills':[{'name':'😀'*100,'evidence':'😀'*500} for _ in range(32)],'conditions':['😀'*500]*5}
        rendered=ui.render_screen(value,None)
        visible=html.unescape(re.sub(r'<[^>]*>','',rendered['text']))
        self.assertLessEqual(ui.units(visible),3500)
        self.assertIn('80–120 USD / час',visible)
        self.assertLessEqual(visible.count('⚠'),1)
        self.assertIn('Допустимость работы из вашей страны нужно уточнить',visible)

    def test_real_himalayas_fixtures_all_locales_and_prioritized_details(self):
        cards=json.loads((pathlib.Path(__file__).parent/'card_examples.json').read_text())
        for card in cards:
            for locale in ('en','de','ru'):
                value=screen('CARD',locale);value['card']=card
                value.update(filter='ASSESSMENT',counters={'position':9223372036854775807,'total':9223372036854775807,'undecided':9223372036854775807})
                for expanded in (False,True):
                    value['expanded']=expanded
                    rendered=ui.render_screen(value,None)
                    text=html.unescape(re.sub('<[^>]*>','',rendered['text']))
                    self.assertLessEqual(ui.units(text),3500)
                    self.assertIn(ui.FACT_COPY[locale]['updated']+':',text)
                    self.assertNotIn(ui.FACT_COPY[locale]['published']+':',text)
                    self.assertIn(ui.FACT_COPY[locale]['countryUnknown'],text)
                    self.assertIn(ui.FACT_COPY[locale]['REQUIRED']+':',text)
                    if card['sourceFacts']['employer']=='micro1':
                        self.assertIn('paid per task',text)
                    if expanded and card['sourceFacts']['employer']=='Rockstardevelopers GmbH':
                        self.assertIn('Frankfurt am Main',text);self.assertIn('alle paar Wochen',text)
                        self.assertIn(ui.FACT_COPY[locale]['PREFERRED']+':',text)
        card=cards[0];value=screen('CARD','ru');value['card']={**card,'assessment':'EXCLUDED'}
        text=ui.render_screen(value,None)['text']
        self.assertIn(ui.EVIDENCE_COPY['ru']['excluded'],text)
        self.assertIn('Допустимость работы из вашей страны нужно уточнить',text)

    def test_evidence_priority_deduplication_and_word_boundaries(self):
        value=screen('CARD','en');value['expanded']=True
        value['card']['sourceFacts']={'skills':[
            {'name':'Git','key':'git','requirement':'MENTIONED','evidence':'Some secondary tool mention.'},
            {'name':'Java','key':'java','requirement':'REQUIRED','evidence':'Java or Kotlin required.'},
            {'name':'Kotlin','key':'kotlin','requirement':'REQUIRED','evidence':'Java or Kotlin required.'},
            {'name':'Python','key':'python','requirement':'PREFERRED','evidence':'Python is explicitly preferred.'}]}
        text=ui.render_screen(value,None)['text']
        self.assertEqual(1,text.count('Java or Kotlin required.'))
        self.assertLess(text.index('Java or Kotlin required.'),text.index('Some secondary tool mention.'))
        self.assertEqual('Some complete…',ui.clip_words('Some complete words after this',17))

    def test_source_candidates_are_distinct_from_known_skills_and_requirement_text(self):
        value=screen('CARD','ru');value['expanded']=True
        value['card']['sourceFacts']={'skillGroups':{'REQUIRED':['Java']},'skills':[
            {'name':'Java','key':'java','requirement':'REQUIRED','evidence':'Required skills: Java, Temporal'}],
            'skillCandidates':[{'name':'Temporal','key':'temporal','requirement':'REQUIRED',
                'status':'UNRECOGNIZED','evidence':'Required skills: Java, Temporal'}],
            'unparsedRequirements':[{'text':'Design reliable workflows across multiple distributed systems',
                'requirement':'REQUIRED','truncated':False}]}
        rendered=ui.render_screen(value,None)
        self.assertIn('Названия источника — нормализация не проверена',rendered['text'])
        self.assertIn('Temporal',rendered['text'])
        self.assertIn('Текст требований: Design reliable workflows',rendered['text'])
        self.assertNotIn('UNRECOGNIZED',rendered['text'])
        self.assertNotIn('temporal',rendered['text'])
        self.assertIn('Требуется: Java',rendered['text'])
        self.assertLessEqual(ui.units(html.unescape(re.sub('<[^>]*>','',rendered['text']))),3500)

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
