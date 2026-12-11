-- Dictionary-first B. No historical text enrollment, paid work, review-context or boundary changes.
CREATE TABLE public.skill_dictionary_versions (
 version text PRIMARY KEY, payload jsonb NOT NULL, installed_at timestamptz NOT NULL DEFAULT statement_timestamp()
);
CREATE TABLE public.skill_dictionary (
 id uuid PRIMARY KEY, name varchar(160) NOT NULL, kind varchar(24) NOT NULL,
 aliases jsonb NOT NULL CHECK(jsonb_typeof(aliases)='array'), active boolean NOT NULL,
 created_version text NOT NULL REFERENCES public.skill_dictionary_versions(version), lineage jsonb NOT NULL DEFAULT '[]'
);
CREATE TABLE public.skills_config (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), source_ceiling bigint NOT NULL,
 dictionary_version text NOT NULL REFERENCES public.skill_dictionary_versions(version), policy_version text NOT NULL, strength_version text NOT NULL, constraint_version text NOT NULL,
 digest_enabled boolean NOT NULL DEFAULT false, digest_timezone text NOT NULL DEFAULT 'Europe/Berlin'
);
CREATE TABLE public.skill_public_requirements (
 source_id bigint PRIMARY KEY REFERENCES public.source_items(id), source_revision text NOT NULL,
 source_text text, source_digest varchar(64), status varchar(24) NOT NULL CHECK(status IN('PENDING','READY','FAILED','NO_SOURCE_TEXT','OVERSIZE')),
 document jsonb, derived_dictionary text, derived_strength text, derived_constraints text, extractor_version text NOT NULL, error_category varchar(64),
 CHECK(source_text IS NULL OR length(source_text)<=100000),
 CHECK(document IS NULL OR octet_length(document::text)<=256000),
 created_at timestamptz NOT NULL DEFAULT statement_timestamp()
);
CREATE TABLE public.skill_public_facts (
 source_id bigint NOT NULL REFERENCES public.skill_public_requirements(source_id), skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 dictionary_version text NOT NULL, strength_version text NOT NULL, constraint_version text NOT NULL, strength varchar(16) NOT NULL CHECK(strength IN('REQUIRED','PREFERRED','UNKNOWN')),
 role varchar(16) NOT NULL CHECK(role IN('REQUIREMENT','MENTION','NEGATED')), evidence jsonb NOT NULL,
 PRIMARY KEY(source_id,skill_id,role)
);
CREATE TABLE public.skill_inventory_heads (
 namespace varchar(128) PRIMARY KEY, revision uuid NOT NULL DEFAULT '00000000-0000-0000-0000-000000000000'::uuid, updated_at timestamptz NOT NULL DEFAULT statement_timestamp()
);
CREATE TABLE public.skill_assessments (
 id bigserial PRIMARY KEY, namespace varchar(128) NOT NULL REFERENCES public.skill_inventory_heads(namespace),
 request_id uuid NOT NULL, request_hash varchar(64) NOT NULL, skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 previous_revision uuid NOT NULL, revision uuid NOT NULL, payload jsonb NOT NULL, remap_from uuid[] NOT NULL DEFAULT '{}',
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(), UNIQUE(namespace,request_id)
);
CREATE TABLE public.skill_inventory_current (
 namespace varchar(128) NOT NULL REFERENCES public.skill_inventory_heads(namespace), skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 assessment_id bigint NOT NULL REFERENCES public.skill_assessments(id), PRIMARY KEY(namespace,skill_id)
);
CREATE TABLE public.skill_comparisons (
 namespace varchar(128) NOT NULL, profile_id varchar(40) NOT NULL, source_id bigint NOT NULL REFERENCES public.skill_public_requirements(source_id),
 inventory_revision uuid, dictionary_version text NOT NULL, policy_version text NOT NULL, strength_version text NOT NULL, constraint_version text NOT NULL, result jsonb NOT NULL,
 completed_at timestamptz NOT NULL DEFAULT statement_timestamp(), PRIMARY KEY(namespace,profile_id,source_id),
 CHECK(octet_length(result::text)<=512000)
);
CREATE TABLE public.skill_refresh_requests (
 namespace varchar(128) NOT NULL, profile_id varchar(40) NOT NULL, requested_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 PRIMARY KEY(namespace,profile_id)
);
CREATE TABLE public.skill_digest_deliveries (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), namespace varchar(128) NOT NULL, berlin_day date NOT NULL,
 skills uuid[] NOT NULL, status varchar(16) NOT NULL DEFAULT 'PENDING' CHECK(status IN('PENDING','SENDING','SENT','UNCERTAIN','DISABLED')),
 claim_token uuid, outcome varchar(48), created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 UNIQUE(namespace,berlin_day)
);
CREATE FUNCTION public.skills_immutable_history() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN RAISE EXCEPTION 'SKILLS_HISTORY_IMMUTABLE'; END $$;
CREATE TRIGGER skill_history_immutable BEFORE UPDATE OR DELETE ON public.skill_assessments FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();
CREATE TRIGGER skill_dictionary_version_immutable BEFORE UPDATE OR DELETE ON public.skill_dictionary_versions FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();
INSERT INTO public.skill_dictionary_versions(version,payload) VALUES('dictionary-b-v1',$dictionary$
{"version":"dictionary-b-v1","entries":[{"id":"78efb7c7-e1dd-4cfe-ae1f-a886914b2138","kind":"TECHNOLOGY","name":"Java","aliases":["Java"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"5fc4283e-f67a-4134-bb02-7809393442fb","kind":"TECHNOLOGY","name":"JavaScript","aliases":["JavaScript"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"691924e4-afb1-4434-8f36-84685ed73d31","kind":"TECHNOLOGY","name":"Spring","aliases":["Spring","Spring framework"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"04f1940e-78e4-4d34-8888-432be29db129","kind":"TECHNOLOGY","name":"Spring Boot","aliases":["Spring Boot","Spring-Boot"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"79450b9b-d157-46f5-80a5-faa913798458","kind":"TECHNOLOGY","name":"Go","aliases":["Go","Golang"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"93e22f34-0cb0-4261-a8d7-f5632b18afd3","kind":"TECHNOLOGY","name":"R","aliases":["R"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"a327f0f8-5f6b-486a-8f8a-0706f557707e","kind":"TECHNOLOGY","name":"C","aliases":["C"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"8b88cf4b-d8af-4f08-a828-01611591b657","kind":"TECHNOLOGY","name":"C++","aliases":["C++"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"11d5d296-c2b7-4e20-9ee8-0581ed930420","kind":"TECHNOLOGY","name":"Kotlin","aliases":["Kotlin"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"ae6300f3-03f4-4c58-a6cd-085160e1084d","kind":"TECHNOLOGY","name":"SQL","aliases":["SQL"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"0dbb3b50-28c7-4cb6-9ef2-25768f9d14ef","kind":"TECHNOLOGY","name":"Docker","aliases":["Docker"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"0580cb3d-91cb-46c3-985b-b319f5e952c5","kind":"LANGUAGE","name":"English","aliases":["English","Englisch"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"565e7ad4-1d06-41b5-b104-9ba3f0705fe9","kind":"COMPETENCY","name":"Teamwork","aliases":["Teamwork","Teamfähigkeit"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"},{"id":"e485c275-ff4d-4b92-b3d7-9794afd5b6f8","kind":"CERTIFICATION","name":"AWS Developer certificate","aliases":["AWS Developer certificate"],"active":true,"reviewReference":"phase10-3-pr1-reviewed-file"}],"lineage":[]}$dictionary$::jsonb);
INSERT INTO public.skill_dictionary(id,name,kind,aliases,active,created_version)
SELECT (item->>'id')::uuid,item->>'name',item->>'kind',item->'aliases',true,'dictionary-b-v1'
FROM public.skill_dictionary_versions v CROSS JOIN LATERAL jsonb_array_elements(v.payload->'entries') item WHERE v.version='dictionary-b-v1';
INSERT INTO public.skills_config(singleton,source_ceiling,dictionary_version,policy_version,strength_version,constraint_version)
SELECT true,coalesce(max(id),0),'dictionary-b-v1','matching-b-v1','strength-en-de-b-v1','constraints-en-de-b-v1' FROM public.source_items;

CREATE FUNCTION public.skills_raw_immutable() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF (NEW.source_id,NEW.source_revision,NEW.source_text,NEW.source_digest,NEW.extractor_version)
 IS DISTINCT FROM (OLD.source_id,OLD.source_revision,OLD.source_text,OLD.source_digest,OLD.extractor_version)
 OR OLD.document IS NOT NULL AND NEW.document IS DISTINCT FROM OLD.document THEN
 RAISE EXCEPTION 'SKILLS_RAW_IMMUTABLE'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER skill_public_raw_immutable BEFORE UPDATE ON public.skill_public_requirements
 FOR EACH ROW EXECUTE FUNCTION public.skills_raw_immutable();

CREATE FUNCTION public.skills_actor(p_issuer text,p_subject text,p_scope text,p_capability text) RETURNS text
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE n text; other_n text;
BEGIN
 IF p_scope NOT IN('alex-de','alex-at','ALL') OR p_capability NOT IN('BROWSE','DECIDE') THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
 SELECT feedback_namespace INTO n FROM public.account_actor_for_cognito(p_issuer,p_subject,CASE WHEN p_scope='ALL' THEN 'alex-de' ELSE p_scope END,p_capability);
 IF n IS NULL THEN RAISE EXCEPTION 'SKILLS_ACTOR_DENIED'; END IF;
 IF p_scope='ALL' THEN
  SELECT feedback_namespace INTO other_n FROM public.account_actor_for_cognito(p_issuer,p_subject,'alex-at',p_capability);
  IF other_n IS DISTINCT FROM n THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
 END IF;
 RETURN n;
END $$;

CREATE FUNCTION public.skills_card_json(p_namespace text,p_profile text,p_source bigint) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT CASE
 WHEN w.source_id IS NULL THEN jsonb_build_object('state','NO_EVIDENCE','additionalRequirementsUnknown',true)
 WHEN w.status<>'READY' THEN jsonb_build_object('state',w.status,'additionalRequirementsUnknown',true)
 WHEN c.source_id IS NULL OR c.inventory_revision IS DISTINCT FROM coalesce(h.revision,'00000000-0000-0000-0000-000000000000'::uuid)
   OR c.dictionary_version IS DISTINCT FROM cfg.dictionary_version OR c.policy_version IS DISTINCT FROM cfg.policy_version
   OR c.strength_version IS DISTINCT FROM cfg.strength_version OR c.constraint_version IS DISTINCT FROM cfg.constraint_version
 THEN jsonb_build_object('state','PENDING','additionalRequirementsUnknown',true)
 ELSE jsonb_build_object('state','CURRENT','summary',c.result->'summary','additionalRequirementsUnknown',c.result->'additionalRequirementsUnknown',
  'observedIncompleteGroups',c.result->'observedIncompleteGroups','sourceStatus',c.result->'status','inventoryRevision',coalesce(h.revision,'00000000-0000-0000-0000-000000000000'::uuid))
 END
 FROM public.skills_config cfg
 LEFT JOIN public.skill_public_requirements w ON w.source_id=p_source
 LEFT JOIN public.skill_inventory_heads h ON h.namespace=p_namespace
 LEFT JOIN public.skill_comparisons c ON c.namespace=p_namespace AND c.profile_id=p_profile AND c.source_id=p_source
 WHERE cfg.singleton
$$;

CREATE FUNCTION public.skills_inventory_write(p_issuer text,p_subject text,p_profile text,p_request uuid,p_expected uuid,p_skill uuid,p_payload jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text; old public.skill_assessments; head public.skill_inventory_heads; definition public.skill_dictionary;
 h text; rev uuid; inserted bigint; provided uuid[]; needed uuid[]; event jsonb; k text;
BEGIN
 ns:=public.skills_actor(p_issuer,p_subject,p_profile,'DECIDE');
 IF p_payload IS NULL OR jsonb_typeof(p_payload)<>'object' OR (SELECT count(*) FROM jsonb_object_keys(p_payload))<>8
 OR NOT p_payload ?& ARRAY['level','years','version','languageLevel','qualificationConfirmed','evidence','from','dictionaryVersion']
 OR p_payload->>'level' IS NULL OR p_payload->>'level' NOT IN('NOT_ASSESSED','NONE','BASIC','GOOD','EXCELLENT')
 OR jsonb_typeof(p_payload->'from')<>'array' OR jsonb_array_length(p_payload->'from')>256
 OR octet_length(convert_to(coalesce(p_payload->>'evidence',''),'UTF8'))>512 OR length(coalesce(p_payload->>'version',''))>80
 OR length(coalesce(p_payload->>'languageLevel',''))>80 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 IF (p_payload->'years'<>'null'::jsonb AND (jsonb_typeof(p_payload->'years')<>'number' OR (p_payload->>'years')::numeric<0 OR (p_payload->>'years')::numeric>100))
 OR (p_payload->'qualificationConfirmed'<>'null'::jsonb AND jsonb_typeof(p_payload->'qualificationConfirmed')<>'boolean')
 OR (p_payload->'version'<>'null'::jsonb AND jsonb_typeof(p_payload->'version')<>'string')
 OR (p_payload->'languageLevel'<>'null'::jsonb AND jsonb_typeof(p_payload->'languageLevel')<>'string')
 OR jsonb_typeof(p_payload->'evidence')<>'string' THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 SELECT * INTO definition FROM public.skill_dictionary WHERE id=p_skill AND active;
 IF definition.id IS NULL OR definition.kind NOT IN('TECHNOLOGY','LANGUAGE','EDUCATION','CERTIFICATION') THEN RAISE EXCEPTION 'SKILLS_NOT_ASSESSABLE'; END IF;
 IF definition.kind<>'TECHNOLOGY' AND p_payload->>'level'<>'NOT_ASSESSED'
 OR definition.kind<>'LANGUAGE' AND p_payload->'languageLevel'<>'null'::jsonb
 OR definition.kind NOT IN('EDUCATION','CERTIFICATION') AND p_payload->'qualificationConfirmed'<>'null'::jsonb
 OR definition.kind='LANGUAGE' AND p_payload->'languageLevel'<>'null'::jsonb AND p_payload->>'languageLevel' NOT IN('A1','A2','B1','B2','C1','C2')
 THEN RAISE EXCEPTION 'SKILLS_KIND_INPUT_INVALID'; END IF;
 IF p_payload->>'dictionaryVersion' IS DISTINCT FROM (SELECT dictionary_version FROM public.skills_config WHERE singleton) THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
 SELECT coalesce(array_agg(value::uuid ORDER BY value::uuid),'{}') INTO provided FROM jsonb_array_elements_text(p_payload->'from');
 IF cardinality(provided)<>(SELECT count(DISTINCT value) FROM unnest(provided) value) THEN RAISE EXCEPTION 'SKILLS_DUPLICATE_REMAP'; END IF;
 h:=encode(sha256(convert_to(jsonb_build_array(p_profile,p_expected,p_skill,p_payload)::text,'UTF8')),'hex');
 INSERT INTO public.skill_inventory_heads(namespace,revision) VALUES(ns,'00000000-0000-0000-0000-000000000000'::uuid) ON CONFLICT DO NOTHING;
 SELECT * INTO head FROM public.skill_inventory_heads WHERE namespace=ns FOR UPDATE;
 SELECT * INTO old FROM public.skill_assessments WHERE namespace=ns AND request_id=p_request;
 IF FOUND THEN
  IF old.request_hash<>h THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
  RETURN jsonb_build_object('saved',true,'replayed',true,'revision',old.revision,'assessmentId',old.id,'requestId',p_request,'skillId',p_skill,'payload',old.payload);
 END IF;
 IF head.revision IS DISTINCT FROM p_expected THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
 -- Lineage entries are installed only by reviewed migrations, not browser input.
 WITH RECURSIVE ancestors(id) AS (
  SELECT (x->>'from')::uuid FROM jsonb_array_elements(definition.lineage) x
  UNION SELECT (x->>'from')::uuid FROM ancestors a JOIN public.skill_dictionary d ON d.id=a.id CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x
 ) SELECT coalesce(array_agg(DISTINCT c.skill_id ORDER BY c.skill_id),'{}') INTO needed
 FROM ancestors a JOIN public.skill_inventory_current c ON c.namespace=ns AND c.skill_id=a.id;
 IF provided IS DISTINCT FROM needed THEN RAISE EXCEPTION 'SKILLS_EXPLICIT_REMAP_REQUIRED'; END IF;
 rev:=gen_random_uuid();
 INSERT INTO public.skill_assessments(namespace,request_id,request_hash,skill_id,previous_revision,revision,payload,remap_from)
 SELECT ns,p_request,h,p_skill,head.revision,rev,p_payload,provided
 WHERE EXISTS(SELECT FROM public.account_actor_for_cognito(p_issuer,p_subject,p_profile,'DECIDE') actor WHERE actor.feedback_namespace=ns)
 RETURNING id INTO inserted;
 IF inserted IS NULL THEN RAISE EXCEPTION 'SKILLS_ACTOR_DENIED'; END IF;
 INSERT INTO public.skill_inventory_current(namespace,skill_id,assessment_id) VALUES(ns,p_skill,inserted)
 ON CONFLICT(namespace,skill_id) DO UPDATE SET assessment_id=excluded.assessment_id;
 UPDATE public.skill_inventory_heads SET revision=rev,updated_at=statement_timestamp() WHERE namespace=ns;
 INSERT INTO public.skill_refresh_requests(namespace,profile_id)
 SELECT ns,profile_id FROM public.account_profile_grants g JOIN public.agent_accounts a ON a.id=g.account_id
 WHERE a.feedback_namespace=ns AND a.state='ACTIVE' AND g.can_browse AND g.revoked_at IS NULL
 AND (g.expires_at IS NULL OR g.expires_at>statement_timestamp())
 ON CONFLICT(namespace,profile_id) DO UPDATE SET requested_at=excluded.requested_at;
 RETURN jsonb_build_object('saved',true,'replayed',false,'revision',rev,'assessmentId',inserted,'requestId',p_request,'skillId',p_skill,'payload',p_payload,'comparisonState','PENDING');
END $$;

CREATE FUNCTION public.skills_interest_sources(p_namespace text,p_scope text,p_legacy text)
RETURNS TABLE(vacancy_id bigint,profile_id varchar,source_id bigint) LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 WITH latest AS (
  SELECT DISTINCT ON(f.vacancy_id,f.profile_id) f.* FROM public.review_feedback f
  WHERE (p_scope='ALL' OR f.profile_id=p_scope)
   AND (f.owner_subject=p_namespace OR(f.context_version IS NULL AND f.owner_subject IS NULL AND p_legacy<>'' AND p_namespace=p_legacy))
  ORDER BY f.vacancy_id,f.profile_id,f.id DESC
 ) SELECT f.vacancy_id,f.profile_id,coalesce(f.source_item_id,current_source.id)
 FROM latest f LEFT JOIN LATERAL(
  SELECT si.id FROM public.vacancy_sources vs JOIN public.source_items si ON si.id=vs.source_item_id
  WHERE vs.vacancy_id=f.vacancy_id ORDER BY si.id DESC LIMIT 1
 ) current_source ON true WHERE f.owner_decision='INTERESTED'
$$;

CREATE FUNCTION public.skills_read(p_issuer text,p_subject text,p_scope text,p_action text,p_args jsonb,p_legacy text DEFAULT '')
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text; rev uuid; cfg public.skills_config; answer jsonb; off integer; lim integer; skill uuid; src bigint; v bigint; total integer;
BEGIN
 ns:=public.skills_actor(p_issuer,p_subject,p_scope,'BROWSE');
 IF p_action NOT IN('demand','inventory','assessment','history','card') OR p_args IS NULL OR jsonb_typeof(p_args)<>'object'
 OR EXISTS(SELECT FROM jsonb_object_keys(p_args) k WHERE k NOT IN('offset','limit','skillId','vacancyId','sourceId')) THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 off:=coalesce((p_args->>'offset')::integer,0); lim:=coalesce((p_args->>'limit')::integer,20);
 IF off<0 OR off>1000 OR lim<1 OR lim>20 THEN RAISE EXCEPTION 'SKILLS_PAGE_INVALID'; END IF;
 SELECT * INTO cfg FROM public.skills_config WHERE singleton;
 SELECT coalesce((SELECT revision FROM public.skill_inventory_heads WHERE namespace=ns),'00000000-0000-0000-0000-000000000000'::uuid) INTO rev;
 IF p_action='demand' THEN
  WITH interested AS MATERIALIZED(SELECT * FROM public.skills_interest_sources(ns,p_scope,p_legacy)),
  by_vacancy AS (
   SELECT f.skill_id,i.vacancy_id,max(CASE f.strength WHEN 'REQUIRED' THEN 3 WHEN 'PREFERRED' THEN 2 ELSE 1 END) strength
   FROM interested i JOIN public.skill_public_facts f ON f.source_id=i.source_id
   WHERE f.dictionary_version=cfg.dictionary_version AND f.strength_version=cfg.strength_version AND f.constraint_version=cfg.constraint_version AND f.role='REQUIREMENT'
   GROUP BY f.skill_id,i.vacancy_id
  ), counted AS (
   SELECT skill_id,count(*) observations,count(*) FILTER(WHERE strength=3) required,
    count(*) FILTER(WHERE strength=2) preferred,count(*) FILTER(WHERE strength=1) unknown FROM by_vacancy GROUP BY skill_id HAVING count(*)>=2
  ), page AS (
   SELECT d.id,d.name,d.kind,c.observations,c.required,c.preferred,c.unknown,a.payload
   FROM counted c JOIN public.skill_dictionary d ON d.id=c.skill_id
   LEFT JOIN public.skill_inventory_current current ON current.namespace=ns AND current.skill_id=d.id
   LEFT JOIN public.skill_assessments a ON a.id=current.assessment_id
   WHERE d.active ORDER BY c.observations DESC,d.name,d.id OFFSET off LIMIT lim+1
  ), numbered AS(SELECT *,row_number()OVER(ORDER BY observations DESC,name,id) AS n FROM page)
  SELECT jsonb_build_object('sample',(SELECT count(DISTINCT vacancy_id) FROM interested),
   'withEvidence',(SELECT count(DISTINCT i.vacancy_id) FROM interested i JOIN public.skill_public_requirements w ON w.source_id=i.source_id AND w.status='READY'),
   'items',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',id,'name',name,'kind',kind,'interested',observations,
    'required',required,'preferred',preferred,'unknown',unknown,'assessment',payload) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
   'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'scope',p_scope,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
 ELSIF p_action='inventory' THEN
  WITH demand AS (
   SELECT f.skill_id,count(DISTINCT i.vacancy_id) AS n FROM public.skills_interest_sources(ns,p_scope,p_legacy) i
   JOIN public.skill_public_facts f ON f.source_id=i.source_id AND f.role='REQUIREMENT' AND f.dictionary_version=cfg.dictionary_version AND f.strength_version=cfg.strength_version AND f.constraint_version=cfg.constraint_version GROUP BY f.skill_id
  ), page AS (
   SELECT d.id,d.name,d.kind,d.active,coalesce(dem.n,0) demand,a.payload,jsonb_array_length(d.lineage)>0 remap_needed
   FROM public.skill_dictionary d LEFT JOIN demand dem ON dem.skill_id=d.id
   LEFT JOIN public.skill_inventory_current current ON current.namespace=ns AND current.skill_id=d.id
   LEFT JOIN public.skill_assessments a ON a.id=current.assessment_id
   WHERE d.active OR current.skill_id IS NOT NULL ORDER BY coalesce(dem.n,0) DESC,d.name,d.id OFFSET off LIMIT lim+1
  ), numbered AS(SELECT *,row_number()OVER(ORDER BY demand DESC,name,id) n FROM page)
  SELECT jsonb_build_object('items',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',id,'name',name,'kind',kind,'active',active,
   'demand',demand,'assessment',payload,'lineageAvailable',remap_needed) ORDER BY n)FROM numbered WHERE n<=lim),'[]'::jsonb),
   'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
 ELSIF p_action IN('assessment','history') THEN
  skill:=(p_args->>'skillId')::uuid;
  IF skill IS NULL OR NOT EXISTS(SELECT FROM public.skill_dictionary WHERE id=skill) THEN RAISE EXCEPTION 'SKILLS_NOT_FOUND'; END IF;
  IF p_action='history' THEN
   WITH page AS(SELECT a.* FROM public.skill_assessments a WHERE a.namespace=ns AND a.skill_id=skill ORDER BY id DESC OFFSET off LIMIT lim+1),
   numbered AS(SELECT *,row_number()OVER(ORDER BY id DESC) n FROM page)
   SELECT jsonb_build_object('items',coalesce((SELECT jsonb_agg(jsonb_build_object('payload',payload,'createdAt',created_at,'revision',revision,
    'previousRevision',previous_revision,'remapFrom',remap_from) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
    'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END) INTO answer;
  ELSE
   WITH RECURSIVE ancestors(id) AS (
    SELECT (x->>'from')::uuid FROM public.skill_dictionary d CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x WHERE d.id=skill
    UNION SELECT (x->>'from')::uuid FROM ancestors a JOIN public.skill_dictionary d ON d.id=a.id CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x
   ), prior AS (
    SELECT c.skill_id,d.name,a.payload FROM ancestors old JOIN public.skill_inventory_current c ON c.namespace=ns AND c.skill_id=old.id
    JOIN public.skill_assessments a ON a.id=c.assessment_id JOIN public.skill_dictionary d ON d.id=c.skill_id
   ), page AS(SELECT * FROM prior ORDER BY name,skill_id OFFSET off LIMIT lim+1),numbered AS(SELECT *,row_number()OVER(ORDER BY name,skill_id) n FROM page)
   SELECT jsonb_build_object('skill',(SELECT jsonb_build_object('skillId',id,'name',name,'kind',kind,'active',active) FROM public.skill_dictionary WHERE id=skill),
    'assessment',(SELECT a.payload FROM public.skill_inventory_current c JOIN public.skill_assessments a ON a.id=c.assessment_id WHERE c.namespace=ns AND c.skill_id=skill),
    'remapFrom',(SELECT coalesce(jsonb_agg(skill_id ORDER BY skill_id),'[]'::jsonb) FROM prior),
    'previousAssessments',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',skill_id,'name',name,'assessment',payload) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
    'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
  END IF;
 ELSE
  IF p_scope='ALL' THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
  v:=(p_args->>'vacancyId')::bigint;
  IF v IS NULL OR v<1 OR NOT EXISTS(SELECT FROM public.vacancies WHERE id=v) THEN RAISE EXCEPTION 'SKILLS_NOT_FOUND'; END IF;
  SELECT si.id INTO src FROM public.vacancy_sources vs JOIN public.source_items si ON si.id=vs.source_item_id
   JOIN public.vacancies vacancy ON vacancy.id=vs.vacancy_id
   WHERE vs.vacancy_id=v ORDER BY (si.content_digest IS NOT DISTINCT FROM vacancy.content_digest) DESC,si.id DESC LIMIT 1;
  IF p_args ? 'sourceId' AND src IS DISTINCT FROM(p_args->>'sourceId')::bigint THEN RETURN jsonb_build_object('state','CONTEXT_CHANGED'); END IF;
  answer:=public.skills_card_json(ns,p_scope,src);
  IF answer->>'state'='CURRENT' THEN
   SELECT answer || jsonb_build_object('items',coalesce((SELECT jsonb_agg(value ORDER BY ord) FROM(
    SELECT value,ord FROM public.skill_comparisons c CROSS JOIN LATERAL jsonb_array_elements(c.result->'items') WITH ORDINALITY t(value,ord)
    WHERE c.namespace=ns AND c.profile_id=p_scope AND c.source_id=src ORDER BY ord OFFSET off LIMIT lim)q),'[]'::jsonb),
    'nextOffset',CASE WHEN jsonb_array_length(c.result->'items')>off+lim THEN off+lim END)
   INTO answer FROM public.skill_comparisons c WHERE c.namespace=ns AND c.profile_id=p_scope AND c.source_id=src;
  END IF;
 END IF;
 RETURN answer;
END $$;

CREATE FUNCTION public.skills_refresh_scopes() RETURNS TABLE(namespace varchar,profile_id varchar)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT DISTINCT a.feedback_namespace,g.profile_id FROM public.agent_accounts a JOIN public.account_profile_grants g ON g.account_id=a.id
 WHERE a.state='ACTIVE' AND a.role='OWNER' AND g.can_browse AND g.revoked_at IS NULL AND(g.expires_at IS NULL OR g.expires_at>statement_timestamp())
$$;

DO $grants$
DECLARE fn regprocedure; r text;
BEGIN
 FOR fn IN SELECT p.oid::regprocedure FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname LIKE 'skills_%' LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',fn);
 END LOOP;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_app') THEN
  GRANT SELECT (singleton,source_ceiling,dictionary_version,policy_version,strength_version,constraint_version,digest_enabled,digest_timezone) ON public.skills_config TO job_agent_app;
  GRANT SELECT (version,payload) ON public.skill_dictionary_versions TO job_agent_app;
  GRANT SELECT (id,name,kind,aliases,active,created_version,lineage) ON public.skill_dictionary TO job_agent_app;
  GRANT SELECT (namespace,revision) ON public.skill_inventory_heads TO job_agent_app;
  GRANT SELECT (id,namespace,skill_id,payload,remap_from) ON public.skill_assessments TO job_agent_app;
  GRANT SELECT (namespace,skill_id,assessment_id) ON public.skill_inventory_current TO job_agent_app;
  GRANT SELECT (namespace,profile_id,requested_at) ON public.skill_refresh_requests TO job_agent_app;
  GRANT SELECT (source_id,source_revision,source_text,source_digest,status,document,derived_dictionary,derived_strength,derived_constraints,extractor_version,error_category,created_at) ON public.skill_public_requirements TO job_agent_app;
  GRANT SELECT (source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence) ON public.skill_public_facts TO job_agent_app;
  GRANT SELECT (namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;
  GRANT SELECT (id,namespace,berlin_day,skills,status,outcome,created_at) ON public.skill_digest_deliveries TO job_agent_app;
  GRANT INSERT (source_id,source_revision,source_text,source_digest,status,extractor_version) ON public.skill_public_requirements TO job_agent_app;
  GRANT INSERT (source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence) ON public.skill_public_facts TO job_agent_app;
  GRANT INSERT (namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;
  GRANT INSERT (namespace,berlin_day,skills,status) ON public.skill_digest_deliveries TO job_agent_app;
  GRANT UPDATE (status,document,error_category,derived_dictionary,derived_strength,derived_constraints) ON public.skill_public_requirements TO job_agent_app;
  GRANT UPDATE (inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;
  GRANT DELETE ON public.skill_public_facts,public.skill_refresh_requests TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_refresh_scopes() TO job_agent_app;
 END IF;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_page_reader') THEN
  GRANT EXECUTE ON FUNCTION public.skills_read(text,text,text,text,jsonb,text) TO job_agent_page_reader;
 END IF;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_feedback_writer') THEN
  GRANT EXECUTE ON FUNCTION public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb) TO job_agent_feedback_writer;
 END IF;
END $grants$;
