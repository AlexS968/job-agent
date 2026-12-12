CREATE TABLE public.skill_match_rules (version text PRIMARY KEY, rules jsonb NOT NULL);
INSERT INTO public.skill_match_rules VALUES('skill-requirements-v2.1',$rules$
{"version": "skill-requirements-v2.1", "wordTargets": {"familiarity": 1, "awareness": 1, "understanding of": 1, "basic": 2, "beginner": 2, "basics": 2, "grundkenntnisse": 2, "intermediate": 3, "good": 3, "confident": 3, "solid": 3, "advanced": 4, "expert": 4, "deep knowledge": 4, "expertenkenntnisse": 4}, "cefr": {"none": 0, "A1": 1, "A2": 1, "B1": 2, "B2": 3, "C1": 4, "C2": 4, "native": 4}, "hardKinds": ["TECHNOLOGY", "LANGUAGE"], "softNames": ["teamwork", "teamfähigkeit", "communication", "leadership", "collaboration"]}$rules$);
CREATE FUNCTION public.skills_match_classification(kind text,name text) RETURNS text
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT CASE WHEN rules->'hardKinds' ? kind THEN 'HARD'
 WHEN kind='COMPETENCY' AND rules->'softNames' ? lower(name) THEN 'SOFT' ELSE 'UNCLASSIFIED' END
 FROM public.skill_match_rules WHERE version='skill-requirements-v2.1'
$$;
REVOKE ALL ON FUNCTION public.skills_match_classification(text,text) FROM PUBLIC;
-- Preserve V57 receipts and calculations. New projections require explicit dependency provenance.
ALTER TABLE public.skill_match_calculations ADD COLUMN dependencies jsonb;
CREATE FUNCTION public.skills_match_dependency_hash(value jsonb) RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog,pg_temp AS $$
 SELECT encode(sha256(convert_to(value::text,'UTF8')),'hex')
$$;
REVOKE ALL ON FUNCTION public.skills_match_dependency_hash(jsonb) FROM PUBLIC;
ALTER TABLE public.skill_match_calculations ADD COLUMN dependency_hash text
 GENERATED ALWAYS AS (public.skills_match_dependency_hash(dependencies)) STORED;
DO $unique$
DECLARE c record;
BEGIN
 FOR c IN SELECT conname FROM pg_constraint WHERE conrelid='public.skill_match_calculations'::regclass AND contype='u' LOOP
  EXECUTE format('ALTER TABLE public.skill_match_calculations DROP CONSTRAINT %I',c.conname);
 END LOOP;
END $unique$;
CREATE UNIQUE INDEX skill_match_dependency_identity ON public.skill_match_calculations
 (namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,valid_since,coalesce(dependency_hash,'legacy-no-provenance'));

CREATE TABLE public.skill_match_classifications (
 namespace text NOT NULL REFERENCES public.skill_match_accounts(namespace),
 skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 request_id uuid NOT NULL,
 PRIMARY KEY(namespace,skill_id),
 FOREIGN KEY(namespace,request_id) REFERENCES public.skill_match_events(namespace,request_id)
);
CREATE TABLE public.skill_match_refresh_progress (
 namespace text NOT NULL, profile_id text NOT NULL, last_source bigint NOT NULL DEFAULT 0,
 PRIMARY KEY(namespace,profile_id)
);

CREATE FUNCTION public.skills_match_dependencies(ns text, ids jsonb) RETURNS jsonb
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('policy','skill-requirements-v2.1','dictionary',
 (SELECT dictionary_version FROM public.skills_config WHERE singleton),'skills',
 coalesce(jsonb_object_agg(skill, jsonb_build_object('assessment',e.request->'payload',
 'classification',k.request#>'{payload,classification}')),'{}'))
 FROM jsonb_array_elements_text(ids) skill
 LEFT JOIN public.skill_match_current c ON c.namespace=ns AND c.skill_id=skill::uuid
 LEFT JOIN public.skill_match_events e ON e.namespace=c.namespace AND e.request_id=c.request_id
 LEFT JOIN public.skill_match_classifications h ON h.namespace=ns AND h.skill_id=skill::uuid
 LEFT JOIN public.skill_match_events k ON k.namespace=h.namespace AND k.request_id=h.request_id
$$;

CREATE FUNCTION public.skills_match_fresh(c public.skill_match_calculations) RETURNS boolean
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT c.dependencies IS NOT NULL
 AND (c.dependencies-'overrides')=public.skills_match_dependencies(c.namespace,
  (SELECT coalesce(jsonb_agg(key ORDER BY key),'[]') FROM jsonb_object_keys(c.dependencies->'skills') key))
 AND (c.valid_through IS NULL OR c.valid_through>=(statement_timestamp() AT TIME ZONE 'UTC')::date)
 AND c.dependencies->'overrides'=(SELECT coalesce(jsonb_agg(e.request_id ORDER BY e.request_id),'[]')
 FROM public.skill_match_events e JOIN public.vacancy_evaluation_inputs i ON i.source_item_id=c.source_id
 WHERE e.namespace=c.namespace AND e.request->>'action'='skills_v2_override'
  AND e.request#>>'{payload,sourceId}'=c.source_id::text
  AND e.request#>>'{payload,vacancyId}'=i.vacancy_id::text
  AND e.request#>>'{payload,sourceRevision}'=c.source_revision)

$$;

DO $population$
DECLARE def text; first integer; last integer;
BEGIN
 def:=pg_get_functiondef('public.telegram_selection(text,text,bigint,uuid,boolean)'::regprocedure);
 def:=replace(def,'public.telegram_selection(','public.skills_match_population(');
 first:=strpos(def,' WHERE ((v.source_namespace=');
 last:=strpos(def,E'
)
SELECT vacancy_id,owner_decision');
 IF first=0 OR last<=first THEN RAISE EXCEPTION 'V58_POPULATION_PREDECESSOR'; END IF;
 def:=substring(def,1,first-1)||substring(def,last);
 EXECUTE def;
END $population$;

CREATE FUNCTION public.skills_match_requirement_context(c public.skill_match_calculations) RETURNS boolean
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT c.dependencies->>'policy'='skill-requirements-v2.1'
 AND c.dictionary_version=(SELECT dictionary_version FROM public.skills_config WHERE singleton)
 AND EXISTS(SELECT FROM public.source_items si JOIN public.skill_public_requirements w ON w.source_id=si.id
  WHERE si.id=c.source_id AND si.content_digest=c.source_revision AND w.source_revision=c.source_revision AND w.status='READY')
 AND NOT EXISTS(SELECT FROM jsonb_each(c.dependencies->'skills') d
   LEFT JOIN public.skill_match_classifications h ON h.namespace=c.namespace AND h.skill_id=d.key::uuid
   LEFT JOIN public.skill_match_events e ON e.namespace=h.namespace AND e.request_id=h.request_id
   WHERE d.value->'classification' IS DISTINCT FROM coalesce(e.request#>'{payload,classification}','null'))
$$;

CREATE OR REPLACE FUNCTION public.skills_match_ranking(ns text,profile text)
RETURNS TABLE(vacancy_id bigint,ordinal bigint,unknown_required jsonb,unknown_preferred jsonb)
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 WITH visible AS MATERIALIZED(
 SELECT sel.vacancy_id, CASE WHEN public.skills_match_fresh(c) THEN c.result END result,
  c.requirement_snapshot,public.skills_match_requirement_context(c) retained,
  CASE WHEN dates.facts->'publication'->>'kind' IN('TIMESTAMP','DATE_ONLY')
    AND NOT coalesce((dates.facts->>'publicationDisagreement')::boolean,false)
    THEN (dates.facts#>>'{publication,value}')::timestamptz ELSE (dates.facts->>'firstStoredAt')::timestamptz END newer
 FROM public.skill_match_accounts a
 CROSS JOIN LATERAL public.skills_match_population(profile,ns) sel
 JOIN public.vacancies v ON v.id=sel.vacancy_id
 LEFT JOIN public.vacancy_date_facts dates ON dates.vacancy_id=v.id
 LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=v.id
 LEFT JOIN public.source_items si ON si.id=i.source_item_id AND si.content_digest=v.content_digest
 LEFT JOIN LATERAL (
  SELECT c.* FROM public.skill_match_calculations c
  WHERE c.namespace=ns AND c.profile_id=profile AND c.source_id=si.id
   AND c.source_revision=si.content_digest AND c.formula_version='v2.0'
  ORDER BY public.skills_match_fresh(c) DESC NULLS LAST,
   public.skills_match_requirement_context(c) DESC NULLS LAST,c.computed_at DESC,c.id DESC LIMIT 1
 ) c ON true
 WHERE a.namespace=ns AND a.activated_at IS NOT NULL
 ), unknowns AS (
 SELECT DISTINCT v.vacancy_id,g->>'importance' importance,t->>'id' skill
 FROM visible v CROSS JOIN LATERAL jsonb_array_elements(v.requirement_snapshot->'groups') g
 CROSS JOIN LATERAL jsonb_array_elements(g->'alternatives') t
 LEFT JOIN public.skill_match_current h ON h.namespace=ns AND h.skill_id=(t->>'id')::uuid
 LEFT JOIN public.skill_match_events e ON e.namespace=h.namespace AND e.request_id=h.request_id
 WHERE v.retained AND (e.request IS NULL OR
  (e.request#>'{payload,level}'='null' AND e.request#>'{payload,fact}'='null'))
 ), missing AS (
 SELECT DISTINCT vacancy_id,skill FROM unknowns WHERE importance='REQUIRED'
 ), impacts AS (
 SELECT m.vacancy_id,count(DISTINCT other.vacancy_id) impact
 FROM missing m JOIN missing other USING(skill) GROUP BY m.vacancy_id
 ), keyed AS (
 SELECT v.*,coalesce(impact,0) impact,CASE result->>'section'
 WHEN 'FITS' THEN 0 WHEN 'SERIOUS_SHORTFALL' THEN 2 WHEN 'BLOCKERS' THEN 3 ELSE 1 END section
 FROM visible v LEFT JOIN impacts USING(vacancy_id)
 )
 SELECT k.vacancy_id,row_number() OVER(ORDER BY section,
 CASE WHEN section=1 THEN (result->>'potential')::numeric ELSE (result->>'score')::numeric END DESC NULLS LAST,
 CASE WHEN section=1 THEN impact ELSE (result->>'coverage')::numeric END DESC NULLS LAST,
 CASE WHEN section<>1 THEN (result->>'satisfiedPreferred')::integer END DESC NULLS LAST,
 CASE WHEN section<>1 THEN newer END DESC NULLS LAST,k.vacancy_id DESC),
 (SELECT coalesce(jsonb_agg(skill ORDER BY skill),'[]') FROM unknowns u WHERE u.vacancy_id=k.vacancy_id AND importance='REQUIRED'),
 (SELECT coalesce(jsonb_agg(skill ORDER BY skill),'[]') FROM unknowns u WHERE u.vacancy_id=k.vacancy_id AND importance='PREFERRED')
 FROM keyed k
$$;

-- Preserve the prior comparison implementation as an owner-only legacy delegate.
ALTER FUNCTION public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer) RENAME TO skills_comparison_view_before_dependencies;
CREATE FUNCTION public.skills_comparison_view(p_namespace text,p_profile text,p_source bigint,
 p_details boolean DEFAULT false,p_offset integer DEFAULT 0,p_limit integer DEFAULT 20,p_bytes integer DEFAULT 24000)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE w public.skill_public_requirements; c public.skill_match_calculations; answer jsonb; items jsonb; shown integer; total integer;
BEGIN
 IF p_profile NOT IN('alex-de','alex-at') OR p_offset<0 OR p_offset>1024 OR p_limit<1 OR p_limit>20 OR p_bytes<1000 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 IF NOT EXISTS(SELECT FROM public.skill_match_accounts WHERE namespace=p_namespace AND activated_at IS NOT NULL) THEN
  RETURN public.skills_comparison_view_before_dependencies(p_namespace,p_profile,p_source,p_details,p_offset,p_limit,p_bytes);
 END IF;
 SELECT * INTO w FROM public.skill_public_requirements WHERE source_id=p_source;
 IF NOT FOUND THEN RETURN jsonb_build_object('population',CASE WHEN EXISTS(
 SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
 WHERE i.source_item_id=p_source) THEN 'ACTIONABLE' ELSE 'OTHER' END) || jsonb_build_object('state','NO_EVIDENCE','formulaVersion','v2.0','sourceId',p_source); END IF;
 IF NOT EXISTS(SELECT FROM public.source_items WHERE id=p_source AND content_digest=w.source_revision) THEN
  RETURN jsonb_build_object('population',CASE WHEN EXISTS(
 SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
 WHERE i.source_item_id=p_source) THEN 'ACTIONABLE' ELSE 'OTHER' END) || jsonb_build_object('state','STALE','formulaVersion','v2.0','sourceId',p_source);
 END IF;
 IF w.status<>'READY' THEN RETURN jsonb_build_object('population',CASE WHEN EXISTS(
 SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
 WHERE i.source_item_id=p_source) THEN 'ACTIONABLE' ELSE 'OTHER' END) || jsonb_build_object('state',w.status,'formulaVersion','v2.0','sourceId',p_source); END IF;
 SELECT * INTO c FROM public.skill_match_calculations x WHERE x.namespace=p_namespace AND x.profile_id=p_profile
  AND x.source_id=p_source AND x.source_revision=w.source_revision AND x.formula_version='v2.0'
  AND public.skills_match_fresh(x) ORDER BY x.computed_at DESC,x.id DESC LIMIT 1;
 IF NOT FOUND THEN
  IF NOT EXISTS(SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
    WHERE i.source_item_id=p_source) THEN
   RETURN jsonb_build_object('state','UNAVAILABLE','population','OTHER','reason','NOT_ACTIONABLE','formulaVersion','v2.0','sourceId',p_source);
  END IF;
  RETURN jsonb_build_object('population',CASE WHEN EXISTS(
 SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
 WHERE i.source_item_id=p_source) THEN 'ACTIONABLE' ELSE 'OTHER' END) || jsonb_build_object('state','PENDING','formulaVersion','v2.0','sourceId',p_source,
  'reason','CALCULATION_REQUIRED'); END IF;
 answer:=jsonb_build_object('population',CASE WHEN EXISTS(
 SELECT FROM public.vacancy_evaluation_inputs i CROSS JOIN LATERAL public.skills_match_population(p_profile,p_namespace,i.vacancy_id) p
 WHERE i.source_item_id=p_source) THEN 'ACTIONABLE' ELSE 'OTHER' END) || (c.result-'items'-'unknownRequired'-'unknownPreferred')||jsonb_build_object('state','CURRENT','sourceId',p_source,
 'sourceRevision',c.source_revision,'identity',c.id::text,'inventoryRevision',c.inventory_revision,
 'writeRevision',(SELECT revision FROM public.skill_match_accounts WHERE namespace=p_namespace),
 'formulaVersion',c.formula_version,'dictionaryVersion',c.dictionary_version);
 IF NOT p_details THEN
  RETURN answer-'largestLosses'-'satisfiedPreferred'-'noRequiredDetected'-'sourceRevision'-'writeRevision';
 END IF;
 total:=jsonb_array_length(c.result->'items');
 SELECT coalesce(jsonb_agg(value ORDER BY ord),'[]') INTO items
 FROM jsonb_array_elements(c.result->'items') WITH ORDINALITY t(value,ord) WHERE ord>p_offset AND ord<=p_offset+p_limit;
 shown:=jsonb_array_length(items);
 WHILE shown>0 AND octet_length((answer||jsonb_build_object('items',items))::text)>least(p_bytes,24000) LOOP
  items:=items-(shown-1);shown:=shown-1;
 END LOOP;
 RETURN answer||jsonb_build_object('items',items,'offset',p_offset,'nextOffset',CASE WHEN shown>0 AND p_offset+shown<total THEN p_offset+shown END,
 'pageTruncated',p_offset+shown<total,'detailsUnavailable',shown=0 AND p_offset<total);
END $$;

DO $inventory$
DECLARE def text;
BEGIN
 def:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure);
 IF strpos(def,'FROM public.skill_dictionary d WHERE d.active')=0 THEN RAISE EXCEPTION 'V58_INVENTORY_PREDECESSOR'; END IF;
 def:=replace(def,'FROM public.skill_dictionary d WHERE d.active',
 'FROM public.skill_dictionary d WHERE (d.active OR EXISTS(SELECT FROM public.skill_inventory_current h WHERE h.namespace=ns AND h.skill_id=d.id) OR EXISTS(SELECT FROM public.skill_match_current h WHERE h.namespace=ns AND h.skill_id=d.id))');
 def:=replace(def,'WHERE d.active OR current.skill_id IS NOT NULL','WHERE d.active OR current.skill_id IS NOT NULL OR EXISTS(SELECT FROM public.skill_match_current h WHERE h.namespace=ns AND h.skill_id=d.id)');
 EXECUTE def;
END $inventory$;

DO $writes$
DECLARE def text; anchor text;
BEGIN
 def:=pg_get_functiondef('public.skills_match_write(text,text,jsonb)'::regprocedure);
 def:=replace(def,'''skills_v2_assess'',''skills_v2_activate'',''skills_v2_override''',
 '''skills_v2_assess'',''skills_v2_activate'',''skills_v2_override'',''skills_v2_classify''');
 def:=replace(def,'ns:=public.skills_actor(p_issuer,p_subject,scope,''DECIDE'');',
 'ns:=public.skills_actor(p_issuer,p_subject,CASE WHEN action=''skills_v2_override'' THEN ''ALL'' ELSE scope END,''DECIDE'');');
 def:=replace(def,'WHERE public.skills_actor(p_issuer,p_subject,scope,''DECIDE'')=ns',
 'WHERE public.skills_actor(p_issuer,p_subject,CASE WHEN action=''skills_v2_override'' THEN ''ALL'' ELSE scope END,''DECIDE'')=ns');
 def:=replace(def,'''alternative'',''target'',''importance''',
 '''alternative'',''target'',''importance'',''sourceRevision''');
 def:=replace(def,'AND c.inventory_revision=head.revision AND c.formula_version=',
 'AND public.skills_match_fresh(c) AND c.source_revision=payload->>''sourceRevision'' AND c.formula_version=');
 anchor:=' IF action=''skills_v2_override'' THEN';
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'V58_WRITE_PREDECESSOR'; END IF;
 def:=replace(def,anchor,$next$
 IF action='skills_v2_classify' THEN
  skill:=(p_request->>'skillId')::uuid;
  IF NOT EXISTS(SELECT FROM public.skill_dictionary WHERE id=skill)
   OR payload-ARRAY['classification','dictionaryVersion']<>'{}'::jsonb
   OR NOT payload ?& ARRAY['classification','dictionaryVersion']
   OR (payload->'classification'<>'null'::jsonb AND payload->>'classification' NOT IN('HARD','SOFT','UNCLASSIFIED'))
   OR payload->>'dictionaryVersion' IS DISTINCT FROM (SELECT dictionary_version FROM public.skills_config WHERE singleton)
  THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  INSERT INTO public.skill_match_events(namespace,request_id,request,revision,skill_id)
   SELECT ns,rid,p_request,rev,skill WHERE public.skills_actor(p_issuer,p_subject,scope,'DECIDE')=ns;
  IF NOT FOUND THEN RAISE EXCEPTION 'SKILLS_ACTOR_DENIED'; END IF;
  INSERT INTO public.skill_match_classifications(namespace,skill_id,request_id) VALUES(ns,skill,rid)
   ON CONFLICT(namespace,skill_id) DO UPDATE SET request_id=excluded.request_id;
  UPDATE public.skill_match_accounts SET revision=rev WHERE namespace=ns;
  RETURN jsonb_build_object('saved',true,'replayed',false,'revision',rev,'request',p_request);
 END IF;
$next$||anchor);
 def:=replace(def,' IF skill IS NOT NULL THEN',$next$
 IF skill IS NOT NULL THEN
  INSERT INTO public.skill_match_classifications(namespace,skill_id,request_id) VALUES(ns,skill,rid)
   ON CONFLICT(namespace,skill_id) DO UPDATE SET request_id=excluded.request_id;
$next$);
 EXECUTE def;
END $writes$;

CREATE FUNCTION public.skills_match_fence(ns text, expected uuid) RETURNS boolean
LANGUAGE plpgsql VOLATILE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE head public.skill_match_accounts;
BEGIN
 SELECT * INTO head FROM public.skill_match_accounts WHERE namespace=ns FOR SHARE;
 RETURN head.activated_at IS NOT NULL AND head.revision=expected;
END $$;

-- Runtime permissions originate here and in the canonical operator/release contract.
DO $batch_grants$ BEGIN
 IF to_regrole('job_agent_app') IS NOT NULL THEN
  GRANT SELECT (namespace,skill_id,request_id) ON public.skill_match_classifications TO job_agent_app;
  GRANT SELECT (namespace,profile_id,last_source) ON public.skill_match_refresh_progress TO job_agent_app;
  GRANT INSERT (namespace,profile_id,last_source) ON public.skill_match_refresh_progress TO job_agent_app;
  GRANT UPDATE (last_source) ON public.skill_match_refresh_progress TO job_agent_app;
  GRANT SELECT (id,dependencies,requirement_snapshot,owner_snapshot,result,valid_since,computed_at,dependency_hash) ON public.skill_match_calculations TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_match_dependency_hash(jsonb) TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_match_fence(text,uuid) TO job_agent_app;
  GRANT INSERT (dependencies) ON public.skill_match_calculations TO job_agent_app;
  GRANT SELECT (id,title,content_digest) ON public.vacancies TO job_agent_app;
  GRANT SELECT (vacancy_id,source_item_id) ON public.vacancy_evaluation_inputs TO job_agent_app;
  GRANT SELECT (id,source_namespace,input_version,content_digest) ON public.source_items TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_match_dependencies(text,jsonb) TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_match_fresh(public.skill_match_calculations) TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_match_population(text,text,bigint,uuid,boolean) TO job_agent_app;
 END IF;
END $batch_grants$;

DO $acl$
DECLARE item record; fn regprocedure; owner_id oid; grantee record; runtime record;
BEGIN
 FOR item IN SELECT * FROM (VALUES
 ('public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)',NULL::text),
 ('public.skills_match_classification(text,text)',NULL::text),
 ('public.skills_match_dependency_hash(jsonb)','job_agent_app'),
 ('public.skills_match_fence(text,uuid)','job_agent_app'),
 ('public.skills_match_dependencies(text,jsonb)','job_agent_app'),
 ('public.skills_match_fresh(public.skill_match_calculations)','job_agent_app'),
 ('public.skills_match_population(text,text,bigint,uuid,boolean)','job_agent_app'),
 ('public.skills_match_requirement_context(public.skill_match_calculations)',NULL::text),
 ('public.skills_comparison_view_before_dependencies(text,text,bigint,boolean,integer,integer,integer)',NULL::text)
 ) expected(signature,caller) LOOP
  fn:=to_regprocedure(item.signature);
  IF fn IS NULL THEN RAISE EXCEPTION 'V58_MISSING_FUNCTION: %',item.signature; END IF;
  SELECT proowner INTO owner_id FROM pg_proc WHERE oid=fn;
  IF EXISTS(SELECT FROM pg_roles WHERE oid=owner_id AND rolname IN
    ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')) THEN
   RAISE EXCEPTION 'V58_UNEXPECTED_RUNTIME_OWNER';
  END IF;
  EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC',fn);
  FOR grantee IN SELECT DISTINCT r.rolname FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE p.oid=fn AND a.privilege_type='EXECUTE' AND a.grantee<>owner_id
    AND r.rolname IS DISTINCT FROM item.caller LOOP
   EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM %I',fn,grantee.rolname);
  END LOOP;
  IF item.caller IS NOT NULL AND to_regrole(item.caller) IS NOT NULL THEN
   EXECUTE format('REVOKE GRANT OPTION FOR EXECUTE ON FUNCTION %s FROM %I',fn,item.caller);
   EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO %I',fn,item.caller);
  END IF;
  FOR runtime IN SELECT oid,rolname FROM pg_roles WHERE rolname IN
   ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')
   AND rolname IS DISTINCT FROM item.caller LOOP
   IF has_function_privilege(runtime.oid,fn,'EXECUTE') THEN RAISE EXCEPTION 'V58_INHERITED_EXECUTE'; END IF;
  END LOOP;
 END LOOP;
END $acl$;
REVOKE ALL ON FUNCTION public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer) FROM PUBLIC;

DO $classification$
DECLARE def text; first integer; last integer;
BEGIN
 def:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure);
 first:=strpos(def,'''classification'',coalesce(e.request');
 last:=strpos(def,E'
    ''frequencyObserved''');
 IF first=0 OR last<=first THEN RAISE EXCEPTION 'V58_CLASSIFICATION_PREDECESSOR'; END IF;
 def:=substring(def,1,first-1)||$next$'classification',coalesce(
 (SELECT ev.request#>>'{payload,classification}' FROM public.skill_match_classifications h
 JOIN public.skill_match_events ev USING(namespace,request_id)
 WHERE h.namespace=ns AND h.skill_id=(entry->>'skillId')::uuid),
 public.skills_match_classification(entry->>'kind',entry->>'name')),
$next$||substring(def,last);
 def:=replace(def,'''position'',count(*)','''classification'',(SELECT e.request#>>''{payload,classification}'' FROM public.skill_match_classifications h JOIN public.skill_match_events e USING(namespace,request_id) WHERE h.namespace=ns AND h.skill_id=skill),''position'',count(*)');
 def:=replace(def,'SELECT vacancy_id,skill,true required FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_required) skill',
 'SELECT vacancy_id,x.skill,true required FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_required) x(skill)');
 def:=replace(def,'SELECT vacancy_id,skill,false FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_preferred) skill',
 'SELECT vacancy_id,x.skill,false FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_preferred) x(skill)');
 def:=replace(def,'ON d.id=skill::uuid','ON d.id=evidence.skill::uuid');
 def:=replace(def,'''preferredCount'',preferred_count)', '''preferredCount'',preferred_count,''basis'',''RETAINED_REQUIREMENTS'')');
 EXECUTE def;
END $classification$;
