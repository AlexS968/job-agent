"""Verify the actual pre-V59 Python renderer against real V59 PostgreSQL screens.

Read the legacy source from a local file exported from the verified base commit.
Run only after local test approval; one disposable database, no external sends.
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/'infra/page'),str(ROOT/'infra/telegram')]
from infra.page.test_skills_exclusion_sql import SkillsExclusionSqlTest as DB


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--legacy-renderer',type=Path,required=True)
    parser.add_argument('--evidence',type=Path,required=True)
    args=parser.parse_args();args.evidence.mkdir(parents=True,exist_ok=True)
    source=args.legacy_renderer.read_bytes()
    if b'SKILLS_EXCLUDED' in source:parser.error('Expected an actual pre-selector renderer')
    spec=importlib.util.spec_from_file_location('legacy_skills_renderer',args.legacy_renderer)
    legacy=importlib.util.module_from_spec(spec);spec.loader.exec_module(legacy)
    os.environ['JOB_AGENT_TEST_NO_PULL']='1';DB.setUpClass()
    try:
        fixture=DB()
        sql=fixture.c2_fixture()+"""
SELECT result->'screen' FROM c2_state;
SELECT jsonb_build_object('view','MENU','profile','alex-de','locale','en','actions',jsonb_build_object('SHOW','c:'||repeat('a',32),'SKILLS_EXCLUDED','c:'||repeat('b',32)));
INSERT INTO skill_match_accounts(namespace,activated_at) VALUES('c1-owner',now());
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,content_digest,'C++ required',repeat('f',64),'READY','dictionary-scanner-b-v2/rendered-text-b-v2',
 '{"extractionVersion":"dictionary-scanner-b-v2"}','dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2'
 FROM source_items WHERE id IN (88001,88002);
"""+fixture.assessments()+fixture.calculation(source=88002)+"""
DO $$BEGIN PERFORM pg_temp.c2_menu();END $$;
SELECT result->'screen' FROM c2_state;
DO $$BEGIN PERFORM pg_temp.c2_click('SKILLS_EXCLUDED');END $$;
SELECT result->'screen' FROM c2_state;
DO $$BEGIN PERFORM pg_temp.c2_click('DETAILS');END $$;
SELECT result->'screen' FROM c2_state;
UPDATE skill_match_accounts SET activated_at=NULL;
DO $$BEGIN PERFORM pg_temp.c2_click('COLLAPSE');END $$;
SELECT result->'screen' FROM c2_state;
ROLLBACK;
"""
        screens=[json.loads(row) for row in DB.sql(sql)]
        results=[]
        for number,screen in enumerate(screens):
            for locale in ('en','de','ru'):
                value={**screen,'locale':locale}
                result=legacy.render_screen(value,'https://example.test')
                if legacy.units(result['text'])>4096:raise AssertionError('Legacy rendered screen exceeds Telegram limit')
                results.append(dict(screen=number,view=screen['view'],filter=screen.get('filter'),locale=locale,ok=True))
        receipt=dict(base_commit='680d7b28884f63de64371c7bb0f48f21acb5a666',
                     legacy_renderer_sha256=hashlib.sha256(source).hexdigest(),screens=screens,results=results,
                     note='Old renderer ignores the unknown selector action; new worker exposes its label. This proves render tolerance, not old-UI selector discoverability.')
        (args.evidence/'legacy-renderer-receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False))
        print(json.dumps(dict(screens=len(screens),locale_render_checks=len(results),legacy_renderer_sha256=receipt['legacy_renderer_sha256'],result='PASS')))
    finally:DB.tearDownClass()


if __name__=='__main__':main()
