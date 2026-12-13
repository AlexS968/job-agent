CREATE TEMP TABLE skills_exclusion_migration_session(guard boolean) ON COMMIT DROP;

-- Every predecessor replacement has an explicit expected occurrence count.
-- The guard is session-local and grants no runtime execution surface.
CREATE FUNCTION pg_temp.skills_exclusion_replace(definition text,old_text text,new_text text,expected integer DEFAULT 1)
RETURNS text LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
DECLARE occurrences integer;
BEGIN
 IF old_text IS NULL OR old_text='' OR expected<1 THEN RAISE EXCEPTION 'V59_INVALID_GUARD'; END IF;
 occurrences:=(length(definition)-length(replace(definition,old_text,'')))/length(old_text);
 IF occurrences<>expected THEN RAISE EXCEPTION 'V59_PREDECESSOR_MISMATCH: expected %, got %, anchor %',expected,occurrences,old_text; END IF;
 RETURN replace(definition,old_text,new_text);
END $$;
REVOKE ALL ON FUNCTION pg_temp.skills_exclusion_replace(text,text,text,integer) FROM PUBLIC;

-- One set-based decision for both channels; callers never supply an untrusted namespace.
CREATE FUNCTION public.skills_vacancy_exclusions(ns text,profile text,vacancies bigint[])
RETURNS TABLE(vacancy_id bigint,decision jsonb)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
WITH requested AS MATERIALIZED (
 SELECT DISTINCT id FROM unnest(vacancies) id WHERE id IS NOT NULL
), active AS MATERIALIZED (
 SELECT EXISTS(SELECT FROM public.skill_match_accounts a WHERE a.namespace=ns AND a.activated_at IS NOT NULL) enabled
), sources AS MATERIALIZED (
 SELECT DISTINCT ON (vs.vacancy_id) vs.vacancy_id,si.id source_id,si.content_digest revision
 FROM requested r JOIN public.vacancies v ON v.id=r.id
 JOIN public.vacancy_sources vs ON vs.vacancy_id=v.id
 JOIN public.source_items si ON si.id=vs.source_item_id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
 CROSS JOIN active a WHERE a.enabled ORDER BY vs.vacancy_id,si.id DESC
), history AS MATERIALIZED (
 SELECT DISTINCT vs.vacancy_id FROM requested r JOIN public.vacancy_sources vs ON vs.vacancy_id=r.id
 JOIN public.skill_match_calculations c ON c.source_id=vs.source_item_id
 CROSS JOIN active a WHERE a.enabled AND c.namespace=ns AND c.profile_id=profile AND c.formula_version='v2.0'
), current_calculations AS MATERIALIZED (
 SELECT DISTINCT ON(c.source_id) c.* FROM sources s
 JOIN public.skill_public_requirements w ON w.source_id=s.source_id AND w.source_revision=s.revision AND w.status='READY'
 JOIN public.skill_match_calculations c ON c.source_id=s.source_id AND c.source_revision=s.revision
 WHERE c.namespace=ns AND c.profile_id=profile AND c.formula_version='v2.0'
 AND c.valid_since<=(statement_timestamp() AT TIME ZONE 'UTC')::date
 AND public.skills_match_fresh(c) AND public.skills_match_requirement_context(c)
 ORDER BY c.source_id,c.computed_at DESC,c.id DESC
), classified AS MATERIALIZED (
 SELECT r.id vacancy_id,s.source_id,s.revision,c.id calculation_id,c.formula_version,
 CASE WHEN NOT a.enabled THEN 'INACTIVE' WHEN s.source_id IS NULL OR w.source_id IS NULL THEN 'NO_EVIDENCE'
 WHEN w.source_revision IS DISTINCT FROM s.revision THEN 'STALE'
 WHEN w.status<>'READY' THEN 'UNAVAILABLE' WHEN c.id IS NOT NULL THEN 'CURRENT'
 WHEN h.vacancy_id IS NOT NULL THEN 'STALE' ELSE 'PENDING' END state,
 (SELECT count(*) FROM jsonb_array_elements(c.result->'items') item
 WHERE item->>'importance'='REQUIRED' AND item->>'eligibility'='BLOCKER') blockers
 FROM requested r CROSS JOIN active a LEFT JOIN sources s ON s.vacancy_id=r.id
 LEFT JOIN public.skill_public_requirements w ON w.source_id=s.source_id
 LEFT JOIN current_calculations c ON c.source_id=s.source_id
 LEFT JOIN history h ON h.vacancy_id=r.id
)
SELECT v.vacancy_id,jsonb_build_object('excluded',v.state='CURRENT' AND v.blockers>0,'state',v.state,
 'reason',CASE v.state WHEN 'INACTIVE' THEN 'NOT_ACTIVATED' WHEN 'NO_EVIDENCE' THEN 'NO_EVIDENCE'
 WHEN 'UNAVAILABLE' THEN 'REQUIREMENTS_UNAVAILABLE' WHEN 'PENDING' THEN 'CALCULATION_REQUIRED'
 WHEN 'STALE' THEN 'STALE_EVIDENCE' ELSE CASE WHEN v.blockers>0 THEN 'MANDATORY_BLOCKER' ELSE 'NO_MANDATORY_BLOCKER' END END,
 'blockerCount',v.blockers,'calculationId',v.calculation_id::text,'formulaVersion',v.formula_version,
 'sourceId',v.source_id,'sourceRevision',v.revision)
FROM classified v WHERE profile IN ('alex-de','alex-at')
$$;
REVOKE ALL ON FUNCTION public.skills_vacancy_exclusions(text,text,bigint[]) FROM PUBLIC;

CREATE FUNCTION public.skills_vacancy_exclusion(ns text,profile text,vacancy bigint) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT decision FROM public.skills_vacancy_exclusions(ns,profile,ARRAY[vacancy])
$$;
REVOKE ALL ON FUNCTION public.skills_vacancy_exclusion(text,text,bigint) FROM PUBLIC;

-- Preserve the exact V58 population SQL and admission predicates. A generic SQL
-- function plan repeatedly scans the archive for single-card membership. Bound
-- EXECUTE chooses a plan for the actual scalar/batch arguments, without new filters.
DO $population_plan$
DECLARE query text; language text;
BEGIN
 SELECT p.prosrc,l.lanname INTO query,language FROM pg_proc p JOIN pg_language l ON l.oid=p.prolang
 WHERE p.oid='public.skills_match_population(text,text,bigint,uuid,boolean)'::regprocedure;
 IF language<>'sql' OR strpos(query,'WITH requested AS MATERIALIZED')=0 THEN RAISE EXCEPTION 'V59_POPULATION_PREDECESSOR'; END IF;
 query:=pg_temp.skills_exclusion_replace(query,'p_profile','$1',4);
 query:=pg_temp.skills_exclusion_replace(query,'p_namespace','$2',2);
 query:=pg_temp.skills_exclusion_replace(query,'p_vacancy','$3',3);
 query:=pg_temp.skills_exclusion_replace(query,'p_account','$4',4);
 query:=pg_temp.skills_exclusion_replace(query,'p_ignore_decision','$5',1);
 -- SQL-language return coercion is explicit in the PL/pgSQL execution wrapper.
 query:='SELECT result.vacancy_id::bigint,result.latest_decision::text,result.list_mode::text FROM ('||query||') AS result(vacancy_id,latest_decision,list_mode)';
 EXECUTE format($ddl$CREATE OR REPLACE FUNCTION public.skills_match_population(p_profile text,p_namespace text,
 p_vacancy bigint DEFAULT NULL,p_account uuid DEFAULT NULL,p_ignore_decision boolean DEFAULT false)
 RETURNS TABLE(vacancy_id bigint,latest_decision text,list_mode text)
 LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $body$
 BEGIN RETURN QUERY EXECUTE %L USING p_profile,p_namespace,p_vacancy,p_account,p_ignore_decision;END $body$$ddl$,query);
END $population_plan$;

-- Keep the existing authenticated entry point; no new namespace-accepting runtime API.
DO $read$
DECLARE def text; anchor text;
BEGIN
 def:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure);
 anchor:=' IF p_action NOT IN(';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_READ_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,$next$
 IF p_action='browse_access' THEN RETURN jsonb_build_object('authorized',true); END IF;
 IF p_action='exclusions' THEN
  IF p_scope='ALL' OR p_args IS NULL OR jsonb_typeof(p_args->'vacancyIds') IS DISTINCT FROM 'array'
   OR p_args-ARRAY['vacancyIds']<>'{}'::jsonb THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  SELECT coalesce(jsonb_object_agg(vacancy_id,decision),'{}') INTO answer
  FROM public.skills_vacancy_exclusions(ns,p_scope,ARRAY(SELECT jsonb_array_elements_text(p_args->'vacancyIds')::bigint));
  RETURN answer;
 END IF;
 IF p_action='exclusion' THEN
  IF p_scope='ALL' OR p_args IS NULL OR jsonb_typeof(p_args)<>'object'
   OR EXISTS(SELECT FROM jsonb_object_keys(p_args) k WHERE k<>'vacancyId')
   OR coalesce((p_args->>'vacancyId')::bigint,0)<1 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  RETURN public.skills_vacancy_exclusion(ns,p_scope,(p_args->>'vacancyId')::bigint);
 END IF;
$next$||anchor);
 def:=pg_temp.skills_exclusion_replace(def,'WHERE vs.vacancy_id=v ORDER BY','WHERE vs.vacancy_id=v AND si.content_digest IS NOT DISTINCT FROM vacancy.content_digest ORDER BY');
 def:=pg_temp.skills_exclusion_replace(def,'''vacancyId'',''sourceId''','''vacancyId'',''sourceId'',''expectedCalculationId''');
 def:=pg_temp.skills_exclusion_replace(def,$literal$RETURN jsonb_build_object('state','CONTEXT_CHANGED');$literal$,$next$RETURN jsonb_build_object('state','CONTEXT_CHANGED',
 'skillsExclusion',public.skills_vacancy_exclusion(ns,p_scope,v),'reasonContext','UPDATED',
 'expectedCalculationId',p_args->>'expectedCalculationId');$next$);
 anchor:='  answer:=public.skills_comparison_view(ns,p_scope,src,p_action=''card'',off,lim);';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_DETAILS_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,anchor||$next$
  answer:=answer||jsonb_build_object('skillsExclusion',public.skills_vacancy_exclusion(ns,p_scope,v));
  IF p_args ? 'expectedCalculationId' THEN
   answer:=answer||jsonb_build_object('expectedCalculationId',p_args->>'expectedCalculationId',
    'reasonContext',CASE WHEN answer#>>'{skillsExclusion,state}'='CURRENT'
     AND answer#>>'{skillsExclusion,calculationId}'=p_args->>'expectedCalculationId' THEN 'UNCHANGED' ELSE 'UPDATED' END);
  END IF;
$next$);
 EXECUTE def;
END $read$;

-- Comparison evidence selects the same current calculation as the exclusion reason.
DO $comparison$
DECLARE def text; anchor text:='AND public.skills_match_fresh(x) ORDER BY';
BEGIN
 def:=pg_get_functiondef('public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)'::regprocedure);
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_COMPARISON_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,'AND public.skills_match_fresh(x) AND public.skills_match_requirement_context(x) AND x.valid_since<=(statement_timestamp() AT TIME ZONE ''UTC'')::date ORDER BY');
 EXECUTE def;
END $comparison$;

-- The population's SQL and admission semantics remain unfiltered by Skills.
ALTER FUNCTION public.telegram_selection(text,text,bigint,uuid,boolean) RENAME TO telegram_selection_before_skills;
CREATE FUNCTION public.telegram_selection(p_profile text,p_namespace text,p_vacancy bigint DEFAULT NULL,
 p_account uuid DEFAULT NULL,p_ignore_decision boolean DEFAULT false)
RETURNS TABLE(vacancy_id bigint,latest_decision text,list_mode text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 WITH selection AS MATERIALIZED (
  SELECT * FROM public.telegram_selection_before_skills(p_profile,p_namespace,p_vacancy,p_account,p_ignore_decision)
 ), exclusions AS MATERIALIZED (
  SELECT * FROM public.skills_vacancy_exclusions(p_namespace,p_profile,ARRAY(SELECT s.vacancy_id FROM selection s))
 )
 SELECT s.vacancy_id,s.latest_decision,CASE WHEN (e.decision->>'excluded')::boolean THEN 'SKILLS_EXCLUDED' ELSE s.list_mode END
 FROM selection s JOIN exclusions e USING(vacancy_id)
$$;
REVOKE ALL ON FUNCTION public.telegram_selection(text,text,bigint,uuid,boolean) FROM PUBLIC;

-- Extend only the relevant enumerations; preserve every existing constraint clause.
DO $constraints$
DECLARE r record; definition text; revised text;
BEGIN
 FOR r IN SELECT * FROM (VALUES
 ('public.telegram_browse_navigation'::regclass,'telegram_list_shape','ASSESSMENT'),
 ('public.telegram_browse_navigation'::regclass,'telegram_browse_navigation_decision_filter_check','ASSESSMENT'),
 ('public.telegram_browse_actions'::regclass,'telegram_browse_actions_action_check','ASSESS')
 ) expected(rel,name,token) LOOP
  SELECT pg_get_constraintdef(oid) INTO definition FROM pg_constraint WHERE conrelid=r.rel AND conname=r.name AND contype='c';
  IF NOT FOUND THEN RAISE EXCEPTION 'V59_MISSING_CONSTRAINT: %',r.name; END IF;
  revised:=pg_temp.skills_exclusion_replace(definition,quote_literal(r.token)||'::text',
    quote_literal(r.token)||'::text, ''SKILLS_EXCLUDED''::text');
  EXECUTE format('ALTER TABLE %s DROP CONSTRAINT %I',r.rel,r.name);
  EXECUTE format('ALTER TABLE %s ADD CONSTRAINT %I %s',r.rel,r.name,revised);
 END LOOP;
END $constraints$;

DO $navigation$
DECLARE def text; anchor text;
BEGIN
 def:=pg_get_functiondef('public.telegram_browse_process_v52(jsonb)'::regprocedure);
 IF strpos(def,'v_nav.decision_filter:=CASE WHEN v_key=''SHOW''')=0 THEN RAISE EXCEPTION 'V59_NAV_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,'''SHOW'',''ASSESS''','''SHOW'',''ASSESS'',''SKILLS_EXCLUDED''',7);
 def:=pg_temp.skills_exclusion_replace(def,$literal$WHEN v_key='SHOW' THEN 'NORMAL' ELSE 'ASSESSMENT' END$literal$, $literal$WHEN v_key='SHOW' THEN 'NORMAL' WHEN v_key='ASSESS' THEN 'ASSESSMENT' ELSE 'SKILLS_EXCLUDED' END$literal$);
 def:=pg_temp.skills_exclusion_replace(def,'''NORMAL'',''ASSESSMENT''','''NORMAL'',''ASSESSMENT'',''SKILLS_EXCLUDED''',2);
 anchor:='WHERE m.account_id=v_account AND m.list_id=v_nav.list_id AND m.visited';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_BACK_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,anchor||$next$
 AND ((public.skills_vacancy_exclusion(v_namespace,v_nav.profile_id,m.vacancy_id)->>'excluded')::boolean=(v_nav.list_mode='SKILLS_EXCLUDED'))$next$);
 EXECUTE def;
 def:=pg_get_functiondef('public.telegram_back_directions(uuid)'::regprocedure);
 anchor:='AND m.visited AND (m.ordinal<n.list_position';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_DIRECTIONS_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,$next$AND m.visited AND ((public.skills_vacancy_exclusion(a.feedback_namespace,n.profile_id,m.vacancy_id)->>'excluded')::boolean=(n.list_mode='SKILLS_EXCLUDED'))
 AND (m.ordinal<n.list_position$next$);
 EXECUTE def;
 def:=pg_get_functiondef('public.telegram_review_card(text,text,bigint,bigint,bigint,text)'::regprocedure);
 IF strpos(def,$literal$p_filter IN ('ALL','ASSESSMENT')$literal$)=0 THEN RAISE EXCEPTION 'V59_CARD_PREDECESSOR'; END IF;
 EXECUTE pg_temp.skills_exclusion_replace(def,$literal$p_filter IN ('ALL','ASSESSMENT')$literal$,$literal$p_filter IN ('ALL','ASSESSMENT','SKILLS_EXCLUDED')$literal$);
 -- Refresh receipt cards and add the explicit excluded list action.
 def:=pg_get_functiondef('public.telegram_review_screen(uuid,jsonb,text)'::regprocedure);
 def:=pg_temp.skills_exclusion_replace(def,'result jsonb;','result jsonb; previous_calculation text;');
 def:=pg_temp.skills_exclusion_replace(def,$literal$p_card:=p_card-'comparison';$literal$,$literal$p_card:=p_card-'comparison'-'skillsExclusion';$literal$);
 def:=pg_temp.skills_exclusion_replace(def,'''SHOW'',''ASSESS''','''SHOW'',''ASSESS'',''SKILLS_EXCLUDED''',3);
 anchor:='p_card:=p_card||jsonb_build_object(''comparison'',public.skills_comparison_view(';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_SCREEN_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,$next$p_card:=p_card||jsonb_build_object('skillsExclusion',public.skills_vacancy_exclusion(
 (SELECT feedback_namespace FROM public.agent_accounts WHERE id=p_account),n.profile_id,(p_card->>'vacancyId')::bigint));
 $next$||anchor);
 anchor:=E' END IF;\n result:=jsonb_build_object';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V59_REASON_CONTEXT_PREDECESSOR'; END IF;
 def:=pg_temp.skills_exclusion_replace(def,anchor,$next$ END IF;
 IF p_card ? 'skillsExclusion' THEN
  SELECT r.screen#>>'{card,skillsExclusion,calculationId}' INTO previous_calculation
  FROM public.telegram_browse_receipts r WHERE r.account_id=p_account AND r.state='SENT'
   AND r.screen->>'profile'=n.profile_id AND r.screen#>>'{card,vacancyId}'=p_card->>'vacancyId'
  ORDER BY r.received_at DESC,r.update_id DESC LIMIT 1;
  IF previous_calculation IS NOT NULL THEN
   p_card:=jsonb_set(p_card,'{comparison}',coalesce(p_card->'comparison','{}')||jsonb_build_object(
    'expectedCalculationId',previous_calculation,'reasonContext',CASE
     WHEN p_card#>>'{skillsExclusion,state}'='CURRENT'
      AND p_card#>>'{skillsExclusion,calculationId}'=previous_calculation THEN 'UNCHANGED' ELSE 'UPDATED' END));
  END IF;
 END IF;
 result:=jsonb_build_object$next$);
 EXECUTE def;
END $navigation$;

-- Snapshot identity/order is retained. Skills-ineligible members no longer contribute
-- to displayed totals/positions. Other existing snapshot semantics are preserved.
DO $counter_predecessor$
DECLARE def text;
BEGIN
 def:=pg_get_functiondef('public.telegram_list_counters(uuid)'::regprocedure);
 PERFORM pg_temp.skills_exclusion_replace(def,'CASE WHEN n.vacancy_id IS NOT NULL OR n.view=''UNAVAILABLE'' THEN n.list_position END','position_checked');
 PERFORM pg_temp.skills_exclusion_replace(def,$literal$'total',n.list_total$literal$,'total_checked');
 PERFORM pg_temp.skills_exclusion_replace(def,'public.telegram_selection(n.list_profile,a.feedback_namespace,NULL,p_account)','membership_checked');
END $counter_predecessor$;

CREATE OR REPLACE FUNCTION public.telegram_list_counters(p_account uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 WITH nav AS MATERIALIZED (
  SELECT n.*,a.feedback_namespace FROM public.telegram_browse_navigation n JOIN public.agent_accounts a ON a.id=n.account_id
  LEFT JOIN public.telegram_decision_requests q ON q.request_id=n.pending_request
  WHERE n.account_id=p_account AND n.list_id IS NOT NULL AND n.profile_id=n.list_profile AND n.decision_filter=n.list_mode
  AND n.view IN ('CARD','REASONS','SAVE_PENDING','STALE','UNAVAILABLE','EMPTY','END')
  AND (n.pending_request IS NULL OR q.display_snapshot->>'listId'=n.list_id::text)
  AND (n.vacancy_id IS NULL OR EXISTS(SELECT FROM public.telegram_browse_members m
    WHERE m.account_id=p_account AND m.list_id=n.list_id AND m.ordinal=n.list_position AND m.vacancy_id=n.vacancy_id))
 ), members AS MATERIALIZED (
  SELECT m.* FROM nav n JOIN public.telegram_browse_members m ON m.account_id=n.account_id AND m.list_id=n.list_id
 ), exclusions AS MATERIALIZED (
  SELECT e.* FROM nav n CROSS JOIN LATERAL public.skills_vacancy_exclusions(n.feedback_namespace,n.list_profile,
   ARRAY(SELECT m.vacancy_id FROM members m)) e
 ), admission AS MATERIALIZED (
  SELECT s.* FROM nav n CROSS JOIN LATERAL public.telegram_selection_before_skills(n.list_profile,n.feedback_namespace,NULL,p_account) s
 )
 SELECT jsonb_build_object('session',n.list_id,'position',CASE WHEN (n.vacancy_id IS NOT NULL OR n.view='UNAVAILABLE')
   AND count(*) FILTER(WHERE m.ordinal=n.list_position AND (e.decision->>'excluded')::boolean=(n.list_mode='SKILLS_EXCLUDED'))>0
   THEN count(*) FILTER(WHERE m.ordinal<=n.list_position AND (e.decision->>'excluded')::boolean=(n.list_mode='SKILLS_EXCLUDED')) END,
  'total',count(*) FILTER(WHERE (e.decision->>'excluded')::boolean=(n.list_mode='SKILLS_EXCLUDED')),
  'undecided',count(*) FILTER(WHERE (e.decision->>'excluded')::boolean=(n.list_mode='SKILLS_EXCLUDED')
   AND s.vacancy_id IS NOT NULL AND s.latest_decision IS NULL AND (n.list_mode='SKILLS_EXCLUDED' OR s.list_mode=n.list_mode)))
 FROM nav n LEFT JOIN members m ON true LEFT JOIN exclusions e ON e.vacancy_id=m.vacancy_id LEFT JOIN admission s ON s.vacancy_id=m.vacancy_id
 GROUP BY n.list_id,n.vacancy_id,n.view,n.list_position,n.list_mode
$$;

DO $visits$
DECLARE def text;
BEGIN
 def:=pg_get_functiondef('public.telegram_browse_complete_v52(jsonb)'::regprocedure);
 def:=pg_temp.skills_exclusion_replace(def,'AND r.screen->''counters''->>''position''=m.ordinal::text','AND m.ordinal=n.list_position');
 EXECUTE def;
END $visits$;

DO $acl$
DECLARE signature text; f regprocedure; r record; owner_id oid;
BEGIN
 FOREACH signature IN ARRAY ARRAY[
 'public.skills_vacancy_exclusions(text,text,bigint[])',
 'public.skills_vacancy_exclusion(text,text,bigint)',
 'public.telegram_selection_before_skills(text,text,bigint,uuid,boolean)',
 'public.telegram_selection(text,text,bigint,uuid,boolean)'] LOOP
  f:=signature::regprocedure;
  SELECT proowner INTO owner_id FROM pg_proc WHERE oid=f;
  IF EXISTS(SELECT FROM pg_roles WHERE oid=owner_id AND rolname IN('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')) THEN RAISE EXCEPTION 'V59_RUNTIME_OWNER'; END IF;
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',f);
  FOR r IN SELECT DISTINCT grantee::regrole role FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   WHERE p.oid=f AND a.grantee<>p.proowner AND a.grantee<>0 LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',f,r.role);
  END LOOP;
  FOR r IN SELECT oid,rolname FROM pg_roles WHERE rolname IN('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker') LOOP
   IF has_function_privilege(r.oid,f,'EXECUTE') THEN RAISE EXCEPTION 'V59_INHERITED_EXECUTE: % %',r.rolname,signature; END IF;
  END LOOP;
 END LOOP;
END $acl$;

DROP FUNCTION pg_temp.skills_exclusion_replace(text,text,text,integer);
