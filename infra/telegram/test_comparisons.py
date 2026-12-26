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
    def test_v2_missing_skill_opens_an_explicit_web_assessment(self):
        skill = '00000000-0000-4000-8000-000000000001'
        term = dict(id=skill, name='Java', kind='TECHNOLOGY', target=3, floor=2)
        data = dict(state='CURRENT', formulaVersion='v2.0', section='INSUFFICIENT_DATA',
                    category='green', preliminary=True, coverage=0, potential=100,sourceId=5,sourceRevision='context',
                    items=[dict(alternatives=[term], assessed={}, eligibility='UNKNOWN')])
        for locale in ('en', 'de', 'ru'):
            result = ui.render_screen(self.screen(data, True, locale), 'https://example.test')
            urls = [b['url'] for row in result['reply_markup']['inline_keyboard'] for b in row if 'url' in b]
            self.assertIn(f'https://example.test?assess={skill}&skillProfile=alex-de&skillVacancy=&skillSource=5&skillContext=context#skills', urls)
            self.assertIn(f'https://example.test?assess={skill}&draft=zero&skillProfile=alex-de&skillVacancy=&skillSource=5&skillContext=context#skills', urls)
            self.assertIn('🟢', result['text'])
        for root in ('https://abc123def4.execute-api.us-east-1.amazonaws.com/', 'https://jobs.alexsablin.dev/'):
            result = ui.render_screen(self.screen(data, True), root)
            buttons = result['reply_markup']['inline_keyboard']
            link = f'{root}?assess={skill}&skillProfile=alex-de&skillVacancy=&skillSource=5&skillContext=context#skills'
            self.assertIn(link, [button.get('url') for row in buttons for button in row])
        data['items'][0]['assessed'][skill] = 0
        self.assertNotIn('draft=zero', str(ui.render_screen(self.screen(data, True), 'https://example.test')))

    def test_v2_qualification_explanations_are_localized_and_quotes_remain_verbatim(self):
        skill='00000000-0000-4000-8000-000000000001'
        quote='AWS certificate must be valid.'
        data=dict(state='CURRENT',formulaVersion='v2.0',category='red',worst='BLOCKER',section='BLOCKERS',score=0,
            items=[dict(importance='REQUIRED',eligibility='BLOCKER',points=0,
                alternatives=[dict(id=skill,name='AWS certificate',kind='CERTIFICATION',target=3,floor=2,evidence=[dict(text=quote)])],
                assessed={skill:dict(held=True,expiry='2020-01-01')},qualificationReasons={skill:'CERTIFICATE_EXPIRED'})])
        for locale,word in [('en','certificate expired'),('de','Zertifikat abgelaufen'),('ru','сертификат просрочен')]:
            text=ui.render_screen(self.screen(data,True,locale),'https://example.test')['text']
            self.assertIn(word,text);self.assertIn(quote,text)
            self.assertNotIn('CERTIFICATE_EXPIRED',text);self.assertNotIn('BLOCKER',text);self.assertNotIn('REQUIRED',text)

    def test_v2_assessment_links_prioritize_required_and_preserve_profile_source_context(self):
        preferred='00000000-0000-4000-8000-000000000001'
        required='00000000-0000-4000-8000-000000000002'
        def item(skill,name,importance):
            return dict(importance=importance,assessed={},alternatives=[dict(id=skill,name=name,kind='TECHNOLOGY',target=3,floor=2)])
        data=dict(state='CURRENT',formulaVersion='v2.0',sourceId=99,sourceRevision='context',
                  items=[item(preferred,'Kotlin','PREFERRED'),item(required,'Java','REQUIRED')])
        screen=self.screen(data,True);screen['profile']='alex-at';screen['card']['vacancyId']=7
        result=ui.render_screen(screen,'https://example.test')
        buttons=[b for row in result['reply_markup']['inline_keyboard'] for b in row if b.get('text','').startswith('Assess')]
        self.assertEqual(['Assess · Java','Assess · Kotlin'],[b['text'] for b in buttons])
        self.assertTrue(all('skillProfile=alex-at' in b['url'] and 'skillSource=99' in b['url']
                            and 'skillContext=context' in b['url'] and 'skillVacancy=7' in b['url'] for b in buttons))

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

    def test_excluded_list_and_updated_calculation_are_explicit_in_every_locale(self):
        data=dict(state='CURRENT',formulaVersion='v2.0',identity='123',reasonContext='UPDATED',
                  section='BLOCKERS',worst='BLOCKER',score=0,items=[])
        for locale in ('en','de','ru'):
            screen=self.screen(data,expanded=True,locale=locale)
            screen['filter']='SKILLS_EXCLUDED'
            screen['card']['skillsExclusion']=dict(excluded=True,state='CURRENT',reason='MANDATORY_BLOCKER',calculationId='123')
            rendered=ui.render_screen(screen,'https://example.test')
            text=html.unescape(re.sub(r'<[^>]*>','',rendered['text']))
            self.assertIn(ui.COPY[locale]['SKILLS_EXCLUDED'],text)
            self.assertIn('123',text)
            self.assertIn({'en':'evidence changed','de':'haben sich geändert','ru':'Данные по навыкам изменились'}[locale],text)
            menu=dict(view='MENU',locale=locale,profile='alex-de',filter='NORMAL',actions={'SKILLS_EXCLUDED':'c:'+'a'*32})
            buttons=ui.render_screen(menu,'https://example.test')['reply_markup']['inline_keyboard']
            self.assertTrue(any(b.get('text')==ui.COPY[locale]['SKILLS_EXCLUDED'] for row in buttons for b in row))
