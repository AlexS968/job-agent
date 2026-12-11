"""Synthetic persisted projection through the actual Telegram renderer; no SDK imports."""
import html
import json
from pathlib import Path
import re
import unittest
import telegram_browsing as ui

FIXTURE=Path(__file__).resolve().parents[1]/'page/tests/fixtures/comparison.json'

class ComparisonTest(unittest.TestCase):
    def screen(self, value, expanded=False, locale='en'):
        return dict(view='CARD',locale=locale,profile='alex-de',filter='NORMAL',expanded=expanded,
                    counters=dict(total=10,position=2,undecided=4),actions={key:'c:'+'a'*32 for key in ['DETAILS','COLLAPSE','BACK','NEXT','MENU']},
                    card=dict(title='Java <&>',url='https://example.test/1',source='HIMALAYAS',comparison=value))
    def test_same_fixture_summary_details_and_keyboard(self):
        data=json.loads(FIXTURE.read_text())
        for locale in ('en','de','ru'):
            for expanded in (False,True):
                result=ui.render_screen(self.screen(data,expanded,locale),'https://example.test')
                plain=html.unescape(re.sub('<[^>]*>','',result['text']))
                self.assertLessEqual(ui.units(plain),3500)
                self.assertIn(ui.COMPARISON_COPY[locale]['partial'],plain)
                self.assertNotIn('<script>',result['text'])
                callbacks=[b['callback_data'] for row in result['reply_markup']['inline_keyboard'] for b in row if 'callback_data' in b]
                self.assertTrue(all(len(v.encode())<=64 for v in callbacks))
                for key in ('REQUIRED','PREFERRED','UNKNOWN'):
                    self.assertIn(str(data['summary'][key]['COVERED']),plain)
    def test_unavailable_states_and_dense_multilingual_details_remain_visible(self):
        for state in ('PENDING','STALE','NO_EVIDENCE','FAILED','OVERSIZE','CONTEXT_CHANGED'):
            self.assertIn(ui.COMPARISON_COPY['en'][state],ui.render_screen(self.screen({'state':state}),'')['text'])
        data=json.loads(FIXTURE.read_text());data['items']*=30
        for item in data['items']:item['sourceExcerpt']='😀<&>Пример '*40
        text=ui.render_screen(self.screen(data,True,'ru'),'')['text']
        self.assertIn(ui.COMPARISON_COPY['ru']['more'],text)
        self.assertLessEqual(ui.units(html.unescape(re.sub('<[^>]*>','',text))),3500)

    def test_comparison_with_existing_rich_cards_never_loses_status_or_navigation(self):
        data=json.loads(FIXTURE.read_text())
        cards=json.loads((Path(__file__).parent/'card_examples.json').read_text())
        for card in cards:
            for locale in ('en','de','ru'):
                value=self.screen(data,True,locale);value['card']={**card,'comparison':data}
                result=ui.render_screen(value,'https://example.test')
                plain=html.unescape(re.sub('<[^>]*>','',result['text']))
                self.assertLessEqual(ui.units(plain),3500)
                self.assertIn(ui.COMPARISON_COPY[locale]['CURRENT'],plain)
                self.assertIn(ui.COMPARISON_COPY[locale]['partial'],plain)
                self.assertTrue(any(b.get('text')==ui.COPY[locale]['NEXT'] for row in result['reply_markup']['inline_keyboard'] for b in row))

    def test_negated_evidence_has_a_distinct_non_assessable_label(self):
        data=json.loads(FIXTURE.read_text());data['items']=[dict(index=0,parent=None,name='Docker',strength='UNKNOWN',outcome='NOT_ASSESSED',displayOnly=True,reason='NEGATED_REQUIREMENT',sourceExcerpt='Docker not required')]
        for locale,label in [('en','Negated requirement'),('de','Verneinte Anforderung'),('ru','Отрицаемое требование')]:
            text=ui.comparison_text(data,True,locale)
            self.assertIn(label,text);self.assertIn('Docker not required',text)
