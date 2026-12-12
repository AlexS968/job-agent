-- V56 was used by an isolated assessment prototype. Preserve its identity.
-- V2 uses a separate inventory head; legacy receipts and calculations keep their original keys.
CREATE TABLE public.skill_match_accounts (
 namespace varchar(128) PRIMARY KEY,
 revision uuid NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000',
 activated_at timestamptz
);
CREATE TABLE public.skill_match_events (
 namespace varchar(128) NOT NULL REFERENCES public.skill_match_accounts(namespace),
 request_id uuid NOT NULL,
 request jsonb NOT NULL,
 skill_id uuid REFERENCES public.skill_dictionary(id),
 previous_assessment jsonb,
 revision uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 PRIMARY KEY(namespace,request_id)
);
CREATE INDEX skill_v2_history ON public.skill_match_events(namespace,skill_id,created_at DESC,revision);
CREATE TABLE public.skill_match_current (
 namespace varchar(128) NOT NULL,
 skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 request_id uuid NOT NULL,
 PRIMARY KEY(namespace,skill_id),
 FOREIGN KEY(namespace,request_id) REFERENCES public.skill_match_events(namespace,request_id)
);
CREATE TRIGGER skill_v2_event_immutable BEFORE UPDATE OR DELETE ON public.skill_match_events
 FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();

CREATE TABLE public.skill_match_calculations (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 namespace varchar(128) NOT NULL REFERENCES public.skill_match_accounts(namespace),
 profile_id varchar(40) NOT NULL,
 source_id bigint NOT NULL REFERENCES public.skill_public_requirements(source_id),
 source_revision text NOT NULL,
 inventory_revision uuid NOT NULL,
 formula_version text NOT NULL,
 dictionary_version text NOT NULL,
 requirement_snapshot jsonb NOT NULL,
 owner_snapshot jsonb NOT NULL,
 result jsonb NOT NULL,
 valid_since date NOT NULL,
 valid_through date,
 computed_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 UNIQUE(namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,valid_since)
);
CREATE TRIGGER skill_v2_calculation_immutable BEFORE UPDATE OR DELETE ON public.skill_match_calculations
 FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();

CREATE FUNCTION public.skills_match_write(p_issuer text,p_subject text,p_request jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE
 ns text; scope text:=p_request->>'profile'; action text:=p_request->>'action';
 rid uuid:=(p_request->>'requestId')::uuid; expected uuid:=(p_request->>'expectedRevision')::uuid;
 skill uuid; payload jsonb:=p_request->'payload'; prior jsonb; rev uuid:=gen_random_uuid();
 head public.skill_match_accounts; event public.skill_match_events; dictionary public.skill_dictionary;
 legacy jsonb; origin text:=payload->>'source';
BEGIN
 IF scope IS NULL OR scope NOT IN('alex-de','alex-at','ALL') OR action IS NULL
 OR action NOT IN('skills_v2_assess','skills_v2_activate','skills_v2_override') OR rid IS NULL OR expected IS NULL
 OR substring(rid::text,15,1)<>'4' OR substring(rid::text,20,1) NOT IN('8','9','a','b')
 OR jsonb_typeof(payload) IS DISTINCT FROM 'object' OR octet_length(p_request::text)>16000
 OR NOT p_request ?& ARRAY['action','profile','requestId','expectedRevision','payload']
 OR (p_request-ARRAY['action','profile','requestId','expectedRevision','payload','skillId'])<>'{}'::jsonb
 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 IF action='skills_v2_activate' AND (scope<>'ALL' OR p_request ? 'skillId' OR payload<>'{"confirm":true}'::jsonb)
 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 ns:=public.skills_actor(p_issuer,p_subject,scope,'DECIDE');
 INSERT INTO public.skill_match_accounts(namespace) VALUES(ns) ON CONFLICT DO NOTHING;
 SELECT * INTO STRICT head FROM public.skill_match_accounts WHERE namespace=ns FOR UPDATE;
 SELECT * INTO event FROM public.skill_match_events WHERE namespace=ns AND request_id=rid;
 IF FOUND THEN
  IF event.request IS DISTINCT FROM p_request THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
  RETURN jsonb_build_object('saved',true,'replayed',true,'revision',event.revision,'request',event.request);
 END IF;
 IF head.revision<>expected THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
 IF action='skills_v2_override' THEN
  IF scope='ALL' OR p_request ? 'skillId' OR NOT payload ?& ARRAY['vacancyId','sourceId','identity','alternative','target','importance']
   OR (payload-ARRAY['vacancyId','sourceId','identity','alternative','target','importance'])<>'{}'::jsonb
   OR payload->>'alternative' IS NULL
   OR (payload->'target'='null'::jsonb AND payload->'importance'='null'::jsonb)
   OR (payload->'target'<>'null'::jsonb AND (jsonb_typeof(payload->'target')<>'number' OR payload->>'target' !~ '^[1-4]$'))
   OR (payload->'importance'<>'null'::jsonb AND payload->>'importance' NOT IN('REQUIRED','PREFERRED','MENTIONED'))
  THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  SELECT g INTO prior FROM public.skill_match_calculations c
   JOIN public.vacancy_evaluation_inputs i ON i.source_item_id=c.source_id
   JOIN public.source_items si ON si.id=c.source_id AND si.content_digest=c.source_revision
   JOIN public.vacancies v ON v.id=i.vacancy_id AND v.content_digest=si.content_digest
   CROSS JOIN LATERAL jsonb_array_elements(c.requirement_snapshot->'groups') g
   WHERE c.namespace=ns AND c.profile_id=scope AND c.id=(payload->>'identity')::bigint
    AND c.source_id=(payload->>'sourceId')::bigint AND i.vacancy_id=(payload->>'vacancyId')::bigint
    AND c.inventory_revision=head.revision AND c.formula_version='v2.0' AND head.activated_at IS NOT NULL AND (c.valid_through IS NULL OR c.valid_through >= (statement_timestamp() AT TIME ZONE 'UTC')::date)
    AND EXISTS(SELECT FROM jsonb_array_elements(g->'alternatives') t WHERE t->>'id'=payload->>'alternative');
  IF prior IS NULL THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
  IF payload->>'importance'='REQUIRED' AND EXISTS(SELECT FROM jsonb_array_elements(prior->'alternatives') t
     WHERE (t->>'mandatoryAllowed')::boolean IS DISTINCT FROM true)
  THEN RAISE EXCEPTION 'SKILLS_REQUIRED_EVIDENCE'; END IF;
 END IF;
 IF action='skills_v2_assess' THEN
  skill:=(p_request->>'skillId')::uuid;
  SELECT * INTO dictionary FROM public.skill_dictionary WHERE id=skill AND active;
  IF NOT FOUND THEN RAISE EXCEPTION 'SKILLS_NOT_FOUND'; END IF;
  IF payload->>'scale' IS DISTINCT FROM 'v2.0' OR origin IS NULL OR origin NOT IN('self','migration_confirmed')
   OR NOT payload ?& ARRAY['level','classification','source','scale','fact','dictionaryVersion','from']
   OR (payload-ARRAY['level','classification','source','scale','fact','dictionaryVersion','from'])<>'{}'::jsonb
   OR payload->>'dictionaryVersion' IS DISTINCT FROM (SELECT dictionary_version FROM public.skills_config WHERE singleton)
   OR (payload->'classification'<>'null'::jsonb AND (jsonb_typeof(payload->'classification')<>'string' OR payload->>'classification' NOT IN('HARD','SOFT','UNCLASSIFIED')))
   OR (payload->'level'<>'null'::jsonb AND (jsonb_typeof(payload->'level')<>'number' OR payload->>'level' !~ '^[0-4]$'))
  THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  IF (dictionary.kind IN('TECHNOLOGY','COMPETENCY') AND payload->'fact'<>'null'::jsonb)
   OR (dictionary.kind NOT IN('TECHNOLOGY','COMPETENCY') AND payload->'level'<>'null'::jsonb)
  THEN RAISE EXCEPTION 'SKILLS_KIND_INPUT_INVALID'; END IF;
  IF payload->'fact'<>'null'::jsonb THEN
   IF dictionary.kind='LANGUAGE' THEN
    IF payload->>'fact' NOT IN('none','A1','A2','B1','B2','C1','C2','native') THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
   ELSIF dictionary.kind='CERTIFICATION' THEN
    IF jsonb_typeof(payload->'fact')<>'object' OR NOT (payload->'fact') ?& ARRAY['held','expiry']
     OR ((payload->'fact')-ARRAY['held','expiry'])<>'{}'::jsonb
     OR jsonb_typeof(payload#>'{fact,held}') NOT IN('boolean','null')
     OR (payload#>>'{fact,expiry}' IS NOT NULL AND ((payload#>>'{fact,expiry}')::date)::text<>payload#>>'{fact,expiry}')
    THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
   ELSIF dictionary.kind='EDUCATION' THEN
    IF jsonb_typeof(payload->'fact')<>'object' OR NOT (payload->'fact') ?& ARRAY['type','level','field']
     OR ((payload->'fact')-ARRAY['type','level','field'])<>'{}'::jsonb
     OR payload#>>'{fact,type}' IS NULL OR payload#>>'{fact,type}' NOT IN('ACADEMIC','VOCATIONAL','OTHER')
     OR jsonb_typeof(payload#>'{fact,field}') NOT IN('null','string')
     OR length(payload#>>'{fact,field}')>160
     OR (payload#>>'{fact,level}' IS NOT NULL AND (payload#>>'{fact,type}'<>'ACADEMIC'
          OR payload#>>'{fact,level}' NOT IN('BACHELOR','MASTER','DOCTORATE')))
    THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
   ELSE RAISE EXCEPTION 'SKILLS_KIND_INPUT_INVALID'; END IF;
  END IF;
  WITH RECURSIVE ancestors(id) AS (
   SELECT (x->>'from')::uuid FROM jsonb_array_elements(dictionary.lineage) x
   UNION SELECT (x->>'from')::uuid FROM ancestors a JOIN public.skill_dictionary d ON d.id=a.id
    CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x
  ) SELECT coalesce(jsonb_agg(id ORDER BY id),'[]') INTO prior FROM ancestors a WHERE
   EXISTS(SELECT FROM public.skill_inventory_current c WHERE c.namespace=ns AND c.skill_id=a.id)
   OR EXISTS(SELECT FROM public.skill_match_current c WHERE c.namespace=ns AND c.skill_id=a.id);
  IF prior IS DISTINCT FROM payload->'from' THEN RAISE EXCEPTION 'SKILLS_EXPLICIT_REMAP_REQUIRED'; END IF;
  SELECT a.payload INTO legacy FROM public.skill_inventory_current c JOIN public.skill_assessments a ON a.id=c.assessment_id
   WHERE c.namespace=ns AND c.skill_id=skill;
  SELECT e.request->'payload' INTO prior FROM public.skill_match_current c JOIN public.skill_match_events e USING(namespace,request_id)
   WHERE c.namespace=ns AND c.skill_id=skill;
  IF origin='migration_confirmed' AND (prior IS NOT NULL OR legacy IS NULL
    OR coalesce(legacy->>'scale','PROFICIENCY_V1')<>'PROFICIENCY_V1'
    OR NOT coalesce(CASE legacy->>'level' WHEN 'NONE' THEN payload->>'level'='0'
      WHEN 'BASIC' THEN payload->>'level' IN('1','2') WHEN 'GOOD' THEN payload->>'level' IN('2','3')
      WHEN 'EXCELLENT' THEN payload->>'level' IN('3','4') ELSE false END,false))
  THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
  prior:=coalesce(prior,legacy);
 END IF;
 INSERT INTO public.skill_match_events(namespace,request_id,request,revision,skill_id,previous_assessment)
 SELECT ns,rid,p_request,rev,skill,prior WHERE public.skills_actor(p_issuer,p_subject,scope,'DECIDE')=ns;
 IF NOT FOUND THEN RAISE EXCEPTION 'SKILLS_ACTOR_DENIED'; END IF;
 IF skill IS NOT NULL THEN
  INSERT INTO public.skill_match_current(namespace,skill_id,request_id) VALUES(ns,skill,rid)
   ON CONFLICT(namespace,skill_id) DO UPDATE SET request_id=excluded.request_id;
 END IF;
 UPDATE public.skill_match_accounts SET revision=rev,
  activated_at=CASE WHEN action='skills_v2_activate' THEN coalesce(activated_at,statement_timestamp()) ELSE activated_at END
 WHERE namespace=ns;
 RETURN jsonb_build_object('saved',true,'replayed',false,'revision',rev,'request',p_request);
END $$;

DO $update$
DECLARE original text; revised text; find text;
BEGIN
 original:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure); revised:=original;
 find:=$old$c.observations DESC,d.name,d.id$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$lower(d.name) COLLATE "C",d.name,d.id$new$);
 find:=$old$observations DESC,name,id$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$lower(name) COLLATE "C",name,id$new$);
 find:=$old$coalesce(dem.n,0) DESC,d.name,d.id$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$lower(d.name) COLLATE "C",d.name,d.id$new$);
 find:=$old$demand DESC,name,id$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$lower(name) COLLATE "C",name,id$new$);
 find:=$old$WITH page AS(SELECT a.* FROM public.skill_assessments a WHERE a.namespace=ns AND a.skill_id=skill ORDER BY id DESC OFFSET off LIMIT lim+1),
   numbered AS(SELECT *,row_number()OVER(ORDER BY id DESC) n FROM page)$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$WITH history AS(
 SELECT a.payload,a.created_at,a.revision,a.previous_revision,a.remap_from FROM public.skill_assessments a
 WHERE a.namespace=ns AND a.skill_id=skill UNION ALL
 SELECT e.request->'payload',e.created_at,e.revision,(e.request->>'expectedRevision')::uuid,
 ARRAY(SELECT value::uuid FROM jsonb_array_elements_text(e.request#>'{payload,from}')) FROM public.skill_match_events e
 WHERE e.namespace=ns AND e.skill_id=skill
 ),page AS(SELECT * FROM history ORDER BY created_at DESC,revision OFFSET off LIMIT lim+1),
 numbered AS(SELECT *,row_number()OVER(ORDER BY created_at DESC,revision) n FROM page)$new$);
 find:=$old$ RETURN answer;$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_read(text,text,text,text,jsonb,text)'; END IF;
 revised:=replace(revised,find,$new$
 IF p_action IN('inventory','demand','assessment') THEN
  answer:=answer||jsonb_build_object('v2Revision',coalesce((SELECT revision FROM public.skill_match_accounts WHERE namespace=ns),'00000000-0000-0000-0000-000000000000'::uuid),
   'v2Active',EXISTS(SELECT FROM public.skill_match_accounts WHERE namespace=ns AND activated_at IS NOT NULL));
 END IF;
 IF p_action IN('inventory','demand') THEN
  WITH interested AS MATERIALIZED(SELECT DISTINCT vacancy_id,source_id FROM public.skills_interest_sources(ns,p_scope,p_legacy)),
  coverage AS(SELECT count(DISTINCT i.vacancy_id) sample,coalesce(bool_and(coalesce(
    w.status='READY' AND w.document->>'status'='COMPLETE'
    AND w.extractor_version='dictionary-scanner-b-v2/rendered-text-b-v2'
    AND w.document->>'extractionVersion'='dictionary-scanner-b-v2' AND w.derived_dictionary=cfg.dictionary_version
    AND w.derived_strength=cfg.strength_version AND w.derived_constraints=cfg.constraint_version,false)),true) complete
    FROM interested i LEFT JOIN public.skill_public_requirements w ON w.source_id=i.source_id)
  SELECT answer||jsonb_build_object('sample',sample,'items',coalesce((
   SELECT jsonb_agg(entry||jsonb_build_object('v2',e.request->'payload','classification',coalesce(e.request#>>'{payload,classification}',CASE WHEN entry->>'kind' IN('TECHNOLOGY','LANGUAGE') THEN 'HARD'
 WHEN entry->>'kind'='COMPETENCY' AND lower(entry->>'name') IN('teamwork','communication','leadership','collaboration') THEN 'SOFT'
 ELSE 'UNCLASSIFIED' END),
    'frequencyObserved',coalesce(entry->'interested',entry->'demand'),'frequencyComplete',complete) ORDER BY ordinal)
   FROM jsonb_array_elements(answer->'items') WITH ORDINALITY t(entry,ordinal)
   LEFT JOIN public.skill_match_current c ON c.namespace=ns AND c.skill_id=(entry->>'skillId')::uuid
   LEFT JOIN public.skill_match_events e USING(namespace,request_id)), '[]')) INTO answer FROM coverage;
 ELSIF p_action='assessment' THEN
  SELECT answer||jsonb_build_object('v2',(SELECT e.request->'payload' FROM public.skill_match_current c
    JOIN public.skill_match_events e USING(namespace,request_id) WHERE c.namespace=ns AND c.skill_id=skill),
    'position',count(*)) INTO answer FROM public.skill_dictionary d WHERE d.active
    AND (lower(d.name) COLLATE "C",d.name,d.id)<(lower(answer#>>'{skill,name}') COLLATE "C",answer#>>'{skill,name}',skill);
 END IF;
 RETURN answer;$new$);
 EXECUTE revised;
END $update$;
DO $update$
DECLARE original text; revised text; find text;
BEGIN
 original:=pg_get_functiondef('public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)'::regprocedure); revised:=original;
 find:=$old$ answer:=public.skills_card_json$old$;
 IF (length(revised)-length(replace(revised,find,'')))/length(find)<>1 THEN RAISE EXCEPTION 'Unexpected predecessor for public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)'; END IF;
 revised:=replace(revised,find,$new$
 IF EXISTS(SELECT FROM public.skill_match_accounts WHERE namespace=p_namespace AND activated_at IS NOT NULL) THEN
  SELECT (c.result-'items'-'unknownRequired'-'unknownPreferred')||jsonb_build_object('state','CURRENT','sourceId',p_source,'identity',c.id::text,
    'dictionaryVersion',c.dictionary_version,'inventoryRevision',c.inventory_revision,'formulaVersion',c.formula_version)
    INTO answer FROM public.skill_match_calculations c JOIN public.skill_match_accounts a USING(namespace)
    JOIN public.skill_public_requirements w ON w.source_id=c.source_id
    JOIN public.source_items si ON si.id=w.source_id AND si.content_digest=w.source_revision
    JOIN public.skills_config cfg ON cfg.singleton
    WHERE c.namespace=p_namespace AND c.profile_id=p_profile AND c.source_id=p_source AND c.formula_version='v2.0'
     AND c.inventory_revision=a.revision AND c.source_revision=w.source_revision AND c.dictionary_version=cfg.dictionary_version
     AND w.status='READY' AND (c.valid_through IS NULL OR c.valid_through >= (statement_timestamp() AT TIME ZONE 'UTC')::date);
  IF answer IS NULL THEN RETURN jsonb_build_object('state','PENDING','formulaVersion','v2.0','sourceId',p_source); END IF;
  IF NOT p_details THEN RETURN answer; END IF;
  SELECT result->'items' INTO cached FROM public.skill_match_calculations WHERE id=(answer->>'identity')::bigint;
  total:=jsonb_array_length(cached);
  SELECT coalesce(jsonb_agg(value ORDER BY ord),'[]') INTO items FROM jsonb_array_elements(cached) WITH ORDINALITY t(value,ord)
   WHERE ord>p_offset AND ord<=p_offset+p_limit;
  shown:=jsonb_array_length(items);
  WHILE shown>0 AND octet_length((answer||jsonb_build_object('items',items))::text)>least(p_bytes,24000) LOOP
   items:=items-(shown-1);shown:=shown-1;
  END LOOP;
  RETURN answer||jsonb_build_object('items',items,'offset',p_offset,'nextOffset',CASE WHEN shown>0 AND p_offset+shown<total THEN p_offset+shown END,
   'pageTruncated',p_offset+shown<total,'detailsUnavailable',shown=0 AND p_offset<total);
 END IF;
 answer:=public.skills_card_json$new$);
 EXECUTE revised;
END $update$;
-- Rank only the existing visible selection. Missing or stale calculations stay in Insufficient data.
CREATE FUNCTION public.skills_match_ranking(ns text,profile text)
RETURNS TABLE(vacancy_id bigint,ordinal bigint,unknown_required jsonb,unknown_preferred jsonb)
LANGUAGE sql STABLE SET search_path=pg_catalog,pg_temp AS $$
 WITH visible AS MATERIALIZED(
  SELECT sel.vacancy_id, c.result,
   CASE WHEN dates.facts->'publication'->>'kind' IN('TIMESTAMP','DATE_ONLY')
    AND NOT coalesce((dates.facts->>'publicationDisagreement')::boolean,false)
    THEN (dates.facts#>>'{publication,value}')::timestamptz ELSE (dates.facts->>'firstStoredAt')::timestamptz END newer
  FROM public.skill_match_accounts a CROSS JOIN public.skills_config cfg
  CROSS JOIN LATERAL public.telegram_selection(profile,ns) sel
  JOIN public.vacancies v ON v.id=sel.vacancy_id
  LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=v.id
  LEFT JOIN public.source_items si ON si.id=i.source_item_id AND si.content_digest=v.content_digest
  LEFT JOIN public.skill_match_calculations c ON c.namespace=ns AND c.profile_id=profile AND c.source_id=si.id
    AND c.source_revision=si.content_digest AND c.inventory_revision=a.revision AND c.formula_version='v2.0'
    AND c.dictionary_version=cfg.dictionary_version AND (c.valid_through IS NULL OR c.valid_through >= (statement_timestamp() AT TIME ZONE 'UTC')::date)
  LEFT JOIN public.vacancy_date_facts dates ON dates.vacancy_id=v.id
  WHERE a.namespace=ns AND a.activated_at IS NOT NULL AND cfg.singleton
 ), missing AS MATERIALIZED(
 SELECT v.vacancy_id, skill FROM visible v CROSS JOIN LATERAL jsonb_array_elements_text(v.result->'unknownRequired') skill
 ), impacts AS(
 SELECT m.vacancy_id,count(DISTINCT other.vacancy_id) impact FROM missing m JOIN missing other USING(skill) GROUP BY m.vacancy_id
 ), keyed AS(
 SELECT v.*,coalesce(impact,0) impact,CASE result->>'section' WHEN 'FITS' THEN 0 WHEN 'SERIOUS_SHORTFALL' THEN 2
  WHEN 'BLOCKERS' THEN 3 ELSE 1 END section FROM visible v LEFT JOIN impacts USING(vacancy_id)
 )
 SELECT k.vacancy_id,row_number() OVER(ORDER BY section,
  CASE WHEN section=1 THEN (result->>'potential')::numeric ELSE (result->>'score')::numeric END DESC NULLS LAST,
  CASE WHEN section=1 THEN impact ELSE (result->>'coverage')::numeric END DESC NULLS LAST,
  CASE WHEN section<>1 THEN (result->>'satisfiedPreferred')::integer END DESC NULLS LAST,
  CASE WHEN section<>1 THEN newer END DESC NULLS LAST,k.vacancy_id DESC),
  result->'unknownRequired',result->'unknownPreferred' FROM keyed k
$$;
CREATE FUNCTION public.skills_match_order(issuer text,subject text,profile text)
RETURNS TABLE(vacancy_id bigint,ordinal bigint) LANGUAGE plpgsql STABLE SECURITY DEFINER
SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text;
BEGIN
 IF NOT EXISTS(SELECT FROM public.skill_match_accounts WHERE activated_at IS NOT NULL) THEN RETURN; END IF;
 ns:=public.skills_actor(issuer,subject,profile,'BROWSE');
 RETURN QUERY SELECT r.vacancy_id,r.ordinal FROM public.skills_match_ranking(ns,profile) r;
END $$;
DO $navigation$
DECLARE fn text; old text; revised text;
BEGIN
 fn:=pg_get_functiondef('public.telegram_list_open(uuid,text,text,text)'::regprocedure);
 old:='row_number() OVER(ORDER BY a.vacancy_id DESC),a.vacancy_id
  FROM public.telegram_selection(p_profile,p_namespace) a WHERE a.list_mode=p_mode';
 revised:='row_number() OVER(ORDER BY r.ordinal NULLS LAST,a.vacancy_id DESC),a.vacancy_id
  FROM public.telegram_selection(p_profile,p_namespace) a LEFT JOIN public.skills_match_ranking(p_namespace,p_profile) r USING(vacancy_id)
  WHERE a.list_mode=p_mode';
 IF strpos(fn,old)=0 THEN RAISE EXCEPTION 'Unexpected Telegram list selection'; END IF;
 EXECUTE replace(fn,old,revised);
END $navigation$;
DO $priorities$
DECLARE def text; anchor text:=' IF p_action NOT IN(';
BEGIN
 def:=pg_get_functiondef('public.skills_read(text,text,text,text,jsonb,text)'::regprocedure);
 IF strpos(def,anchor)=0 THEN RAISE EXCEPTION 'Missing skills read dispatch'; END IF;
 EXECUTE replace(def,anchor,$next$
 IF p_action='priorities' THEN
  off:=coalesce((p_args->>'offset')::integer,0);lim:=coalesce((p_args->>'limit')::integer,20);
  IF off<0 OR off>1000 OR lim<1 OR lim>20 THEN RAISE EXCEPTION 'SKILLS_PAGE_INVALID'; END IF;
  WITH visible AS MATERIALIZED(
    SELECT r.* FROM unnest(CASE WHEN p_scope='ALL' THEN ARRAY['alex-de','alex-at'] ELSE ARRAY[p_scope] END) profile
    CROSS JOIN LATERAL public.skills_match_ranking(ns,profile) r
  ), evidence AS(
   SELECT vacancy_id,skill,true required FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_required) skill
   UNION ALL SELECT vacancy_id,skill,false FROM visible CROSS JOIN LATERAL jsonb_array_elements_text(unknown_preferred) skill
  ), ranked AS(
   SELECT d.id,d.name,count(DISTINCT vacancy_id) FILTER(WHERE required) required_count,
    count(DISTINCT vacancy_id) FILTER(WHERE NOT required) preferred_count FROM evidence JOIN public.skill_dictionary d ON d.id=skill::uuid GROUP BY d.id,d.name
  ), page AS(
   SELECT *,row_number() OVER(ORDER BY required_count DESC,preferred_count DESC,name,id) n FROM ranked
   ORDER BY n LIMIT lim+1 OFFSET off
  )
  SELECT jsonb_build_object('items',coalesce(jsonb_agg(jsonb_build_object('skillId',id,'name',name,'requiredCount',required_count,
   'preferredCount',preferred_count) ORDER BY n) FILTER(WHERE n<=off+lim),'[]'),'nextOffset',CASE WHEN count(*)>lim THEN off+lim END)
  INTO answer FROM page;
  RETURN answer;
 END IF;
$next$||anchor);
END $priorities$;
DO $acl$
DECLARE item record; fn regprocedure; owner_id oid; grantee record; runtime record;
BEGIN
 FOR item IN SELECT * FROM (VALUES
 ('public.skills_match_write(text,text,jsonb)','job_agent_feedback_writer'),
 ('public.skills_match_ranking(text,text)',NULL::text),
 ('public.skills_match_order(text,text,text)','job_agent_page_reader')
 ) expected(signature,caller) LOOP
  fn:=to_regprocedure(item.signature);
  IF fn IS NULL THEN RAISE EXCEPTION 'V57_MISSING_FUNCTION: %',item.signature; END IF;
  SELECT proowner INTO owner_id FROM pg_proc WHERE oid=fn;
  IF EXISTS(SELECT FROM pg_roles WHERE oid=owner_id AND rolname IN
    ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')) THEN
   RAISE EXCEPTION 'V57_UNEXPECTED_RUNTIME_OWNER: %',item.signature;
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
  IF EXISTS(SELECT FROM pg_proc p
    CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
    WHERE p.oid=fn AND a.privilege_type='EXECUTE' AND a.grantee<>owner_id
    AND (item.caller IS NULL OR a.grantee IS DISTINCT FROM to_regrole(item.caller) OR a.is_grantable)) THEN
   RAISE EXCEPTION 'V57_UNEXPECTED_EXECUTE_GRANT: %',item.signature;
  END IF;
  -- Revoking a child grant cannot deny owner/allowed-caller membership. Fail closed;
  -- do not change unrelated role membership or remove the intended caller's access.
  FOR runtime IN SELECT oid,rolname FROM pg_roles WHERE rolname IN
   ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')
   AND rolname IS DISTINCT FROM item.caller LOOP
   IF has_function_privilege(runtime.oid,fn,'EXECUTE') THEN
    RAISE EXCEPTION 'V57_INHERITED_EXECUTE: % %',runtime.rolname,item.signature;
   END IF;
  END LOOP;
 END LOOP;
END $acl$;

DO $batch_grants$ BEGIN
 IF to_regrole('job_agent_app') IS NOT NULL THEN
  GRANT SELECT (namespace,revision,activated_at) ON public.skill_match_accounts TO job_agent_app;
  GRANT SELECT (namespace,skill_id,request_id) ON public.skill_match_current TO job_agent_app;
  GRANT SELECT (namespace,request_id,request,created_at,revision) ON public.skill_match_events TO job_agent_app;
  GRANT SELECT (namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,valid_through) ON public.skill_match_calculations TO job_agent_app;
  GRANT INSERT (namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,valid_through) ON public.skill_match_calculations TO job_agent_app;
 END IF;
END $batch_grants$;
