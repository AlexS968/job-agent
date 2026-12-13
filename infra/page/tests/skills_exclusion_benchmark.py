"""Bounded local SQL benchmark; creates/removes one synthetic PostgreSQL container.

No application/provider calls. Run only with explicit local resource approval.
Plans/timings measure PostgreSQL, never Lambda/Data API latency.
"""
import argparse
import json
import math
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[3]
sys.path[:0]=[str(ROOT),str(ROOT/'infra/page')]
from infra.page import test_sql_integration as harness
from infra.page.test_skills_exclusion_sql import SkillsExclusionSqlTest as Fixtures,CPP,JAVA,ISSUER
from infra.release.acl import contracts
from infra.page import prepare_accounts


def seed(fixture,archive,current):
    alternatives=[dict(id=JAVA,name='Java',target=3,floor=2,evidence=[dict(text='Java required')])]
    sql=fixture.fixture()+fixture.calculation()+fixture.calculation(source=88002,eligibility='MET',alternatives=alternatives)
    sql+=';'.join(entry['grant'] for entry in contracts() if not entry['grant'].endswith('TO job_agent_telegram_worker'))+';'
    sql+=';'.join(f'GRANT EXECUTE ON FUNCTION {prepare_accounts.FUNCTION} TO {role}' for role in prepare_accounts.ROLES)+';'
    return sql+f"""
CREATE TEMP TABLE volume AS SELECT 100000+n id,n,n>{archive-2} current,
 CASE WHEN n%10<7 THEN 'linkedin' WHEN n%10=7 THEN 'himalayas' ELSE 'greenhouse:performance' END source
 FROM generate_series(1,{archive+current-2}) n;
INSERT INTO employers(id,source_namespace,external_id,name) OVERRIDING SYSTEM VALUE
 SELECT 90000+n,'synthetic:performance','employer-'||n,'Synthetic employer '||n FROM generate_series(1,100)n;
INSERT INTO vacancies(id,employer_id,source_namespace,listing_id,title,location,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,90001+n%100,source,(1000000000+n)::text,'Synthetic Java backend role '||n,
 'Germany',repeat('a',64) FROM volume;
INSERT INTO source_items(id,source_namespace,source_item_id,listing_namespace,listing_id,original_url,
 fetched_at,created_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
 OVERRIDING SYSTEM VALUE SELECT id,source,'performance-'||n,source,(1000000000+n)::text,'https://example.test/performance/'||n,
 now(),(SELECT started_at FROM telegram_intake_boundary)+CASE WHEN current THEN interval '1 second' ELSE interval '-1 day' END,
 '{{"locationRestrictions":["Germany","Austria"]}}',CASE source WHEN 'linkedin' THEN 'linkedin-posting-content-v2'
 WHEN 'himalayas' THEN 'himalayas-search-v1' ELSE 'greenhouse-board-v1' END,'v1',repeat('a',64),repeat('a',64) FROM volume;
UPDATE source_items SET created_at=(SELECT started_at-interval '1 day' FROM telegram_intake_boundary) WHERE id IN (88001,88002);
INSERT INTO vacancy_sources(vacancy_id,source_item_id) SELECT id,id FROM volume;
INSERT INTO vacancy_evaluation_inputs(vacancy_id,source_item_id,input_fingerprint,original_url)
 SELECT id,id,repeat('a',64),'https://example.test/performance/'||n FROM volume;
INSERT INTO vacancy_evaluations(vacancy_id,source_item_id,vacancy_revision,profile_id,profile_version,criteria_hash,
 policy_version,decision,preference_rank,role_classification,reasons,unknowns,evidence,original_url,
 country_eligibility,country_evidence_policy)
 SELECT v.id,v.id,repeat('a',64),p.profile_id,p.profile_version,p.criteria_hash,
 CASE v.source WHEN 'linkedin' THEN 'rules-linkedin-salary-v2' WHEN 'himalayas' THEN 'rules-himalayas-facts-v1' ELSE 'rules-v3' END,
 'NEEDS_REVIEW',9,'RESERVE','[]','["SALARY_UNKNOWN"]','[]','https://example.test/performance/'||n,'CONFIRMED',
 CASE v.source WHEN 'linkedin' THEN 'country-linkedin-v1' WHEN 'himalayas' THEN 'country-himalayas-facts-v1' ELSE 'country-v1' END
 FROM volume v CROSS JOIN evaluation_profiles p;
INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,
 document,derived_dictionary,derived_strength,derived_constraints)
 SELECT id,repeat('a',64),CASE WHEN n%4=1 THEN 'Java required' ELSE 'C++ required' END,repeat('f',64),'READY',
 'dictionary-scanner-b-v2/rendered-text-b-v2','{{"extractionVersion":"dictionary-scanner-b-v2"}}',
 'dictionary-b-v1','strength-en-de-b-v2','constraints-en-de-b-v2' FROM volume;
INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,
 dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
 SELECT c.namespace,c.profile_id,v.id,repeat('a',64),c.inventory_revision,c.formula_version,c.dictionary_version,
 c.requirement_snapshot,c.owner_snapshot,c.result,c.valid_since,CASE WHEN n%4=2 THEN
 jsonb_set(c.dependencies,'{{skills,{CPP},assessment,level}}','2') ELSE c.dependencies END
 FROM volume v JOIN skill_match_calculations c ON c.source_id=CASE WHEN n%4=1 THEN 88002 ELSE 88001 END
 WHERE n%4<>3;
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision,owner_reason)
 SELECT gen_random_uuid(),v.id,e.id,e.profile_id,e.profile_version,e.vacancy_revision,
 CASE v.n%10 WHEN 0 THEN 'INTERESTED' WHEN 1 THEN 'NEED_MORE_INFO' ELSE 'NOT_INTERESTED' END,
 CASE WHEN v.n%10=0 THEN NULL ELSE 'OTHER' END
 FROM volume v JOIN vacancy_evaluations e ON e.vacancy_id=v.id AND e.profile_id='alex-de' WHERE v.n%10 IN (0,1,2);
DO $$BEGIN PERFORM public.telegram_browse_process((SELECT p FROM c1_request));END $$;
UPDATE telegram_browse_navigation SET list_id=gen_random_uuid(),list_profile='alex-de',list_mode='NORMAL',
 decision_filter='NORMAL',list_total={current},list_position=1,view='CARD',
 vacancy_id=(SELECT max(id) FROM volume WHERE current),context_hash=repeat('f',64);
INSERT INTO telegram_browse_members(account_id,list_id,ordinal,vacancy_id,visited)
 SELECT nav.account_id,nav.list_id,row_number() OVER(ORDER BY v.id DESC),v.id,v.n%3=0
 FROM volume v CROSS JOIN telegram_browse_navigation nav WHERE v.current;
COMMIT;
ANALYZE;
"""


def bind_query(cohort,selection,sort):
    sql,parameters=harness.page.filtered_vacancy_sql(harness.page.browse_filters(dict(sort=sort)),cohort,(ISSUER,'c1-owner'))
    values={p['name']:next(iter(p['value'].values())) for p in parameters}
    values.update(profile='alex-de',source='ALL',status='ALL',owner='c1-owner',legacy_owner='c1-owner',
                  limit=21,offset=0,skills=selection,skills_exact='false',expected_calculation='')
    def literal(match):
        if match[1] not in values:return match[0]
        value=values[match[1]]
        return str(value) if type(value) is int else "'"+str(value).replace("'","''")+"'"
    return re.sub(r'(?<!:):([a-z_]+)',literal,sql)


def explain(container,name,sql,role,samples,timeout,evidence):
    # One fresh PostgreSQL backend per case; repeat in that same backend so warm
    # samples include its function-plan cache. Seeding may already warm buffers.
    script=f"BEGIN READ ONLY;SET LOCAL statement_timeout='{timeout}ms';"
    if role:script+=f'SET LOCAL ROLE {role};'
    for number in range(samples+1):
        script+=f"\n\\echo SAMPLE_{number}\nEXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) {sql.rstrip(';')};\n"
    script+='ROLLBACK;\n'
    (evidence/(name+'.sql')).write_text(script)
    start=time.monotonic()
    result=subprocess.run(['docker','exec','-i',container,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','postgres','-d','job_agent'],
      input=script,text=True,capture_output=True,timeout=(samples+1)*timeout/1000+30)
    elapsed=time.monotonic()-start
    (evidence/(name+'.stdout')).write_text(result.stdout)
    (evidence/(name+'.stderr')).write_text(result.stderr)
    plans=[]
    for part in re.split(r'SAMPLE_\d+\n',result.stdout)[1:]:
        try:plans.append(json.loads(part))
        except json.JSONDecodeError:pass
    (evidence/(name+'.plans.json')).write_text(json.dumps(plans,indent=2))
    warm=[plan[0]['Execution Time'] for plan in plans[1:]]
    warm_total=[plan[0]['Execution Time']+plan[0]['Planning Time'] for plan in plans[1:]]
    summary=dict(case=name,role=role or 'migration-owner/private-helper',exit_code=result.returncode,
                 requested_warm_samples=samples,completed_warm_samples=len(warm),batch_wall_seconds=elapsed,
                 first_execution_ms=plans[0][0]['Execution Time'] if plans else None,
                 first_planning_ms=plans[0][0]['Planning Time'] if plans else None,
                 warm_p95_execution_ms=sorted(warm)[math.ceil(.95*len(warm))-1] if warm else None,
                 warm_max_execution_ms=max(warm) if warm else None,
                 warm_execution_ms=warm,statement_timeout_ms=timeout,
                 first_total_sql_ms=plans[0][0]['Execution Time']+plans[0][0]['Planning Time'] if plans else None,
                 warm_p95_total_sql_ms=sorted(warm_total)[math.ceil(.95*len(warm_total))-1] if warm_total else None,
                 warm_max_total_sql_ms=max(warm_total) if warm_total else None,warm_total_sql_ms=warm_total)
    print(json.dumps(summary),flush=True)
    return summary


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence',type=Path,required=True)
    parser.add_argument('--warm-samples',type=int,default=20)
    parser.add_argument('--diagnose',action='store_true')
    parser.add_argument('--archive',type=int,default=12000)
    parser.add_argument('--current',type=int,default=1200)
    parser.add_argument('--statement-timeout-ms',type=int,default=15000)
    args=parser.parse_args()
    if args.archive<2 or args.current<600 or not 0<=args.warm_samples<=30:parser.error('Bounded fixture/sample limits')
    args.evidence.mkdir(parents=True,exist_ok=True)
    os.environ['JOB_AGENT_TEST_NO_PULL']='1'
    class Database(harness.SqlIntegrationTest):migration_ceiling=58
    Database.setUpClass()
    try:
        definitions=Database.sql("SELECT jsonb_object_agg(oid::regprocedure::text,pg_get_functiondef(oid)) FROM pg_proc WHERE pronamespace='public'::regnamespace AND proname IN ('skills_read','skills_comparison_view','telegram_browse_process_v52','telegram_review_screen','telegram_review_card','telegram_back_directions','telegram_list_counters','telegram_browse_complete_v52');")
        (args.evidence/'v58-definitions.json').write_text(definitions[0])
        Database.sql(next((ROOT/'src/main/resources/db/migration').glob('V59__*.sql')).read_text())
        Database.sql(seed(Fixtures(),args.archive,args.current))
        metadata=Database.sql("""SELECT jsonb_build_object('version',version(),'shared_buffers',current_setting('shared_buffers'),
 'work_mem',current_setting('work_mem'),'jit',current_setting('jit'),
 'vacancies',(SELECT count(*) FROM vacancies),'sources',(SELECT count(*) FROM source_items),
 'current',(SELECT count(*) FROM vacancies WHERE website_vacancy_cohort(id)='CURRENT'),
 'archive',(SELECT count(*) FROM vacancies WHERE website_vacancy_cohort(id)='HISTORICAL'),
 'snapshot_members',(SELECT count(*) FROM telegram_browse_members),
 'account_active',(SELECT bool_and(activated_at IS NOT NULL) FROM skill_match_accounts),
 'calculations',(SELECT count(*) FROM skill_match_calculations),
 'fresh',(SELECT count(*) FROM skill_match_calculations c WHERE skills_match_fresh(c)),
 'stale',(SELECT count(*) FROM skill_match_calculations c WHERE NOT skills_match_fresh(c)),
 'feedback',(SELECT count(*) FROM review_feedback),
 'source_distribution',(SELECT jsonb_object_agg(source_namespace,n) FROM (SELECT source_namespace,count(*) n FROM vacancies GROUP BY source_namespace) s));""")
        info=json.loads(metadata[0]);info.update(host_platform=platform.platform(),host_machine=platform.machine(),warm_definition='First sample versus repeats in the same backend; no OS/shared-buffer flush; seeded pages may already be warm')
        (args.evidence/'fixture.json').write_text(json.dumps(info,indent=2));print(json.dumps(info),flush=True)
        account=Database.sql("SELECT account_id::text FROM telegram_browse_navigation;")[0]
        cases=[('web-current-normal',bind_query('CURRENT','NORMAL','NEWEST'),'job_agent_page_reader'),
               ('web-current-excluded',bind_query('CURRENT','EXCLUDED','NEWEST'),'job_agent_page_reader'),
               ('web-archive-normal',bind_query('HISTORICAL','NORMAL','NEWEST'),'job_agent_page_reader'),
               ('web-current-skill-match',bind_query('CURRENT','NORMAL','SKILL_MATCH'),'job_agent_page_reader'),
               ('telegram-selection',"SELECT * FROM public.telegram_selection('alex-de','c1-owner')",None),
               ('telegram-snapshot-selection',f"SELECT * FROM public.telegram_selection('alex-de','c1-owner',NULL,'{account}',true)",None),
               ('telegram-counters',f"SELECT public.telegram_list_counters('{account}')",None)]
        if args.diagnose:
            vacancy=100000+args.archive+args.current-2
            scalar=f"SELECT public.skills_vacancy_exclusion('c1-owner','alex-de',{vacancy})"
            card=f"SELECT public.skills_read('{ISSUER}','c1-owner','alex-de','card_summary',jsonb_build_object('vacancyId',{vacancy},'sourceId',{vacancy}),'c1-owner')"
            population=f"SELECT * FROM public.skills_match_population('alex-de','c1-owner',{vacancy})"
            context=harness.page.review_context_sql(str(vacancy))
            for key,value in dict(profile='alex-de',owner='c1-owner',legacy_owner='c1-owner').items():context=context.replace(':'+key,"'"+value+"'")
            migration=next((ROOT/'src/main/resources/db/migration').glob('V59__*.sql')).read_text()
            body=re.search(r'CREATE FUNCTION public.skills_vacancy_exclusions\(.*?AS \$\$(.*?)\$\$;',migration,re.S).group(1)
            for key,value in dict(ns="'c1-owner'",profile="'alex-de'",vacancies=f'ARRAY[{vacancy}]::bigint[]').items():
                body=re.sub(r'(?<![\w.])'+key+r'\b',lambda _:value,body)
            cases=[('diag-exclusion-function',scalar,None),('diag-exclusion-literal-body',body,None),
                   ('diag-card-summary',card,'job_agent_page_reader'),('diag-population',population,None),
                   ('diag-review-context',context,'job_agent_page_reader')]
        results=[]
        for name,sql,role in cases:
            result=explain(Database.container,name,sql,role,args.warm_samples,args.statement_timeout_ms,args.evidence)
            results.append(result)
            if result['exit_code']:break

        (args.evidence/'summary.json').write_text(json.dumps(results,indent=2))
        return 1 if any(row['exit_code'] or row['completed_warm_samples']!=args.warm_samples for row in results) else 0
    finally:Database.tearDownClass()


if __name__=='__main__':raise SystemExit(main())
