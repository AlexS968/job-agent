"""Offline C2 screens, final keyboard and no-success-on-uncertainty behavior."""

import unittest
from unittest.mock import Mock,patch

import telegram_browsing as ui
import telegram_decisions as decisions
import telegram_worker as worker
from test_browsing import screen
import test_browsing as browsing_tests


class DecisionRenderingTest(unittest.TestCase):
    def c2_screen(self,view,locale='en',decision='NOT_INTERESTED'):
        value=screen(view,locale)
        value.update(selectedDecision=decision,filter='NORMAL',notice=None)
        keys=['BACK','CHOOSE_INTERESTED','CHOOSE_NOT_INTERESTED','CHOOSE_NEED_MORE_INFO','MY_DECISIONS',
              'FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','CANCEL','RETRY','RESUME','REFRESH']
        keys+=['REASON_'+(reason or 'NULL') for reason in decisions.REASONS[decision]]
        value['actions'].update({key:'c:'+'b'*32 for key in keys})
        return value

    def test_final_card_keyboard_and_copyable_linked_title(self):
        for locale in ui.COPY:
            value=self.c2_screen('CARD',locale)
            rendered=ui.render_screen(value,'https://example.test')
            rows=rendered['reply_markup']['inline_keyboard']
            self.assertEqual([1,1,2,1,2,1],[len(r) for r in rows])
            self.assertEqual([ui.COPY[locale]['BACK'],ui.COPY[locale]['NEXT']], [b['text'] for b in rows[-2]])
            self.assertEqual(ui.COPY[locale]['MENU'],rows[-1][0]['text'])
            self.assertIn('<a href=',rendered['text'])
            self.assertNotIn('C2',rendered['text'])
            self.assertFalse(rendered['protect_content'])
            self.assertTrue(rendered['link_preview_options']['is_disabled'])

    def test_three_reason_sets_and_cancel_without_free_text(self):
        for locale in decisions.COPY:
            for decision,reasons in decisions.REASONS.items():
                value=self.c2_screen('REASONS',locale,decision)
                rendered=ui.render_screen(value,None)
                rows=rendered['reply_markup']['inline_keyboard']
                self.assertEqual(len(reasons)+1,len(rows))
                self.assertEqual(decisions.COPY[locale]['CANCEL'],rows[-1][0]['text'])
                self.assertTrue(all('callback_data' in row[0] for row in rows))
                if decision=='INTERESTED':
                    self.assertEqual(decisions.COPY[locale]['REASON_NULL'],rows[0][0]['text'])

    def test_saved_failed_stale_recovery_filters_and_fallback(self):
        self.assertEqual(set(decisions.COPY['en']),set(decisions.COPY['de']))
        self.assertEqual(set(decisions.COPY['en']),set(decisions.COPY['ru']))
        for locale in decisions.COPY:
            for view in ('SAVE_PENDING','FAILED','STALE','DENIED','CONFLICT','DECISIONS'):
                value=self.c2_screen(view,locale)
                rendered=ui.render_screen(value,None)
                self.assertIn(decisions.COPY[locale][view],rendered['text'])
                self.assertNotIn(decisions.COPY[locale]['SAVED'],rendered['text'].splitlines())
            value=self.c2_screen('CARD',locale);value['notice']='SAVED'
            self.assertTrue(ui.render_screen(value,None)['text'].startswith(decisions.COPY[locale]['SAVED']))
            value=self.c2_screen('MENU',locale);value['recovery']='PREPARED'
            rendered=ui.render_screen(value,None)
            self.assertIn(decisions.COPY[locale]['PREPARED'],rendered['text'])
        value=self.c2_screen('REASONS','unknown')
        self.assertEqual(ui.render_screen(value,None),ui.render_screen(self.c2_screen('REASONS','en'),None))

    def test_uncertain_reply_reconciles_without_second_save_or_http(self):
        app=worker.Worker('123','/bot','cluster','job_agent','secret',rds=Mock(),ssm=Mock(),sqs=Mock(),
            queue_url='queue',monotonic=lambda:1000,wall=lambda:1000,screen_sender=Mock(),acknowledger=Mock())
        payload=__import__('telegram_shared').parse_update(__import__('json').dumps(browsing_tests.BrowsingTest().callback()),'123',1000)
        db=Mock();db.call.side_effect=[{'outcome':'REPLAY'},{'outcome':'UNCERTAIN'}]
        with patch.object(worker,'BrowseDatabase',return_value=db):
            self.assertTrue(app.run_browse({},payload,'123:synthetic_token',1050))
        self.assertEqual(['process','claim'],[call.args[0] for call in db.call.call_args_list])
        app.screen_sender.assert_not_called()

class MultipleReasonRenderingTest(unittest.TestCase):
    c2_screen = DecisionRenderingTest.c2_screen

    def test_multiple_toggle_checks_save_and_complete_confirmation(self):
        for locale in ('en','de','ru'):
            value=self.c2_screen('REASONS',locale,'NEED_MORE_INFO')
            value['selectedReasons']=['SALARY_UNKNOWN','OTHER']
            value['actions']['SAVE_REASONS']='c:'+'c'*32
            rendered=ui.render_screen(value,None)
            rows=rendered['reply_markup']['inline_keyboard']
            self.assertEqual(2,sum(row[0]['text'].startswith('✓ ') for row in rows))
            self.assertEqual(decisions.COPY[locale]['SAVE_REASONS'],rows[-2][0]['text'])
            value=self.c2_screen('CARD',locale,'NEED_MORE_INFO')
            value['card']['ownerReasons']=list(decisions.REASONS['NEED_MORE_INFO'])
            text=ui.render_screen(value,None)['text']
            for reason in decisions.REASONS['NEED_MORE_INFO']:
                self.assertIn(ui.REASON_COPY[locale][reason],text)
