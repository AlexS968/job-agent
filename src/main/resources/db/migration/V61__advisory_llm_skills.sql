-- Additive, disabled by default. Existing v2 calculation, configuration and visibility stay authoritative.
CREATE TABLE public.skill_llm_settings (
 singleton boolean PRIMARY KEY DEFAULT true CHECK(singleton), enabled boolean NOT NULL DEFAULT false,
 source_ceiling bigint NOT NULL, price_reviewed_through date,
 daily_micro_usd bigint NOT NULL DEFAULT 300000 CHECK(daily_micro_usd BETWEEN 1 AND 300000),
 monthly_micro_usd bigint NOT NULL DEFAULT 3000000 CHECK(monthly_micro_usd BETWEEN 1 AND 3000000),
 request_micro_usd bigint NOT NULL DEFAULT 50000 CHECK(request_micro_usd BETWEEN 1 AND 50000),
 validation_attempt_limit integer CHECK(validation_attempt_limit BETWEEN 1 AND 3),
 first_activated_at timestamptz, provider_resume_at timestamptz,
 dictionary_revision uuid NOT NULL DEFAULT gen_random_uuid()
);
INSERT INTO public.skill_llm_settings(source_ceiling) SELECT coalesce(max(id),0) FROM public.source_items;
-- Source creation time is immutable intake time; a transaction that started before activation stays outside the cutoff.
CREATE FUNCTION public.skill_llm_activation_fence() RETURNS trigger LANGUAGE plpgsql SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF OLD.first_activated_at IS NULL AND NEW.enabled THEN NEW.first_activated_at:=clock_timestamp();
 ELSIF NEW.first_activated_at IS DISTINCT FROM OLD.first_activated_at THEN RAISE EXCEPTION 'LLM_ACTIVATION_IMMUTABLE'; END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER skill_llm_activation_fence BEFORE UPDATE ON public.skill_llm_settings
 FOR EACH ROW EXECUTE FUNCTION public.skill_llm_activation_fence();
CREATE TABLE public.skill_llm_work (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 source_id bigint NOT NULL REFERENCES public.source_items(id),source_revision text NOT NULL,
 source_digest text NOT NULL CHECK(source_digest~'^[0-9a-f]{64}$'),configuration text, status text NOT NULL DEFAULT 'PENDING'
 CHECK(status IN('PENDING','CLAIMED','READY','PARTIAL','FAILED','UNCERTAIN','INELIGIBLE','PRE_ACTIVATION','EXPIRED','SUPERSEDED','DUPLICATE')),
 reason text, claim uuid, lease_until timestamptz, retry_after timestamptz, document jsonb,
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),finished_at timestamptz,
 UNIQUE(source_id,source_revision,source_digest),
 CHECK((status='CLAIMED')=(claim IS NOT NULL AND lease_until IS NOT NULL)),
 CHECK(document IS NULL OR octet_length(document::text)<=256000)
);
CREATE INDEX skill_llm_pending ON public.skill_llm_work(status,id);
CREATE TABLE public.skill_llm_budget (
 period text PRIMARY KEY, reserved_micro_usd bigint NOT NULL DEFAULT 0 CHECK(reserved_micro_usd>=0),
 estimated_micro_usd bigint NOT NULL DEFAULT 0 CHECK(estimated_micro_usd>=0)
);
CREATE TABLE public.skill_llm_attempts (
 claim uuid PRIMARY KEY,work_id bigint NOT NULL REFERENCES public.skill_llm_work(id),
 day_period text NOT NULL,month_period text NOT NULL,reserved_micro_usd bigint NOT NULL CHECK(reserved_micro_usd BETWEEN 1 AND 50000),
 outcome text NOT NULL DEFAULT 'CLAIMED',reason text,estimated_micro_usd bigint CHECK(estimated_micro_usd>=0),
 input_tokens bigint,output_tokens bigint,provider_request_id text,latency_millis bigint,
 started_at timestamptz NOT NULL DEFAULT statement_timestamp(),finished_at timestamptz
);
CREATE TABLE public.skill_llm_comparisons (
 namespace text NOT NULL, profile_id text NOT NULL, work_id bigint NOT NULL REFERENCES public.skill_llm_work(id),
 dictionary_revision uuid NOT NULL, inventory_revision uuid NOT NULL,result jsonb NOT NULL,
 context_source_id bigint NOT NULL REFERENCES public.source_items(id),context_source_revision text NOT NULL,context_title text NOT NULL,
 computed_at timestamptz NOT NULL DEFAULT statement_timestamp(),PRIMARY KEY(namespace,profile_id,work_id),
 CHECK(octet_length(result::text)<=256000)
);
CREATE FUNCTION public.skill_llm_normalize(name text) RETURNS text
LANGUAGE sql IMMUTABLE STRICT SET search_path=pg_catalog,pg_temp AS $$
 SELECT normalize(lower(normalize(btrim(name),NFC) COLLATE pg_catalog."und-x-icu"),NFC)
$$;
CREATE TABLE public.skill_llm_aliases (
 name_key text PRIMARY KEY, canonical_name text NOT NULL,skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),
 CHECK(length(name_key) BETWEEN 1 AND 80)
);
INSERT INTO public.skill_llm_aliases(name_key,canonical_name,skill_id)
 SELECT public.skill_llm_normalize(a.value),a.value,d.id FROM public.skill_dictionary d
 CROSS JOIN LATERAL jsonb_array_elements_text(d.aliases) a(value) WHERE d.active;
-- Exact aliases take priority over a narrowly recognized technology version/years suffix.
-- This is the single resolver for the Java advisory projection, live suggestions and writes.
CREATE FUNCTION public.skill_llm_resolve(name text) RETURNS uuid LANGUAGE sql STABLE SECURITY DEFINER
 SET search_path=pg_catalog,pg_temp AS $$
 WITH key AS (SELECT public.skill_llm_normalize(name) value), base AS (
  SELECT CASE WHEN value ~ '^c\+\+(11|14|17|20|23|26)$' THEN 'c++'
   ELSE regexp_replace(value,' +(?:v(?:ersion)? *)?[0-9]{1,3}(?:\.[0-9]{1,3}){0,2}\+?(?: +(?:years?|jahre[n]?))?$','') END value FROM key
 ), candidates AS (
  SELECT a.skill_id,0 priority FROM public.skill_llm_aliases a JOIN key ON a.name_key=key.value JOIN public.skill_dictionary d ON d.id=a.skill_id AND d.active
  UNION ALL SELECT a.skill_id,1 FROM public.skill_llm_aliases a JOIN base ON a.name_key=base.value JOIN public.skill_dictionary d ON d.id=a.skill_id AND d.active AND d.kind='TECHNOLOGY'
 ) SELECT skill_id FROM candidates ORDER BY priority LIMIT 1
$$;
CREATE TABLE public.skill_llm_dictionary_events (
 namespace text NOT NULL, actor_account_id uuid NOT NULL REFERENCES public.agent_accounts(id), request_id uuid NOT NULL, request jsonb NOT NULL, revision uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),PRIMARY KEY(namespace,request_id)
);
CREATE TRIGGER skill_llm_event_immutable BEFORE UPDATE OR DELETE ON public.skill_llm_dictionary_events
 FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();
CREATE TABLE public.skill_llm_rejections (
 namespace text NOT NULL,name_key text NOT NULL,request_id uuid NOT NULL,
 PRIMARY KEY(namespace,name_key),FOREIGN KEY(namespace,request_id) REFERENCES public.skill_llm_dictionary_events(namespace,request_id)
);

-- Enlist only future successful public captures in the source transaction, even while disabled.
CREATE FUNCTION public.skill_llm_enqueue() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
 SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 IF NEW.source_text IS NOT NULL AND NEW.source_digest IS NOT NULL AND NEW.status='PENDING'
  AND NEW.source_id>(SELECT source_ceiling FROM public.skill_llm_settings WHERE singleton) THEN
  INSERT INTO public.skill_llm_work(source_id,source_revision,source_digest)
   VALUES(NEW.source_id,NEW.source_revision,NEW.source_digest) ON CONFLICT DO NOTHING;
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER skill_llm_enqueue AFTER INSERT ON public.skill_public_requirements
 FOR EACH ROW EXECUTE FUNCTION public.skill_llm_enqueue();

-- Authorize a current source using the established owner/profile population. Do not use
-- Skills exclusion as a second filter; authorized excluded details remain accessible.
CREATE FUNCTION public.skill_llm_current_source(ns text,profile text,vacancy bigint,source bigint)
RETURNS boolean LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT EXISTS(SELECT FROM public.skills_match_population(profile,ns,vacancy,NULL,true) p
 JOIN public.vacancies v ON v.id=p.vacancy_id
 JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=v.id AND i.source_item_id=source
 JOIN public.source_items si ON si.id=i.source_item_id AND si.content_digest=v.content_digest
 WHERE si.id=(SELECT max(s2.id) FROM public.vacancy_sources vs2 JOIN public.source_items s2 ON s2.id=vs2.source_item_id
  WHERE vs2.vacancy_id=v.id AND s2.content_digest=v.content_digest)
)
$$;

-- One effective queue decision. Transient missing evaluation, access or owner reversal can recover until expiry.
CREATE FUNCTION public.skill_llm_queue_state(work bigint) RETURNS text LANGUAGE plpgsql STABLE SECURITY DEFINER
 SET search_path=pg_catalog,pg_temp AS $$
DECLARE w public.skill_llm_work; cfg public.skill_llm_settings; intake timestamptz; vacancy bigint; source_channel text; candidate text;
BEGIN
 SELECT * INTO w FROM public.skill_llm_work WHERE id=work;
 IF w.id IS NULL THEN RETURN 'NO_EVIDENCE'; END IF;
 IF w.status<>'PENDING' THEN RETURN w.status; END IF;
 SELECT * INTO STRICT cfg FROM public.skill_llm_settings WHERE singleton;
 SELECT created_at,source_namespace INTO intake,source_channel FROM public.source_items WHERE id=w.source_id;
 IF cfg.first_activated_at IS NULL THEN RETURN 'DISABLED'; END IF;
 IF intake<cfg.first_activated_at THEN RETURN 'PRE_ACTIVATION'; END IF;
 IF (intake AT TIME ZONE 'Europe/Berlin')::date+7 <= (statement_timestamp() AT TIME ZONE 'Europe/Berlin')::date THEN RETURN 'EXPIRED'; END IF;
 SELECT v.id INTO vacancy FROM public.vacancy_sources vs JOIN public.vacancies v ON v.id=vs.vacancy_id WHERE vs.source_item_id=w.source_id;
 IF vacancy IS NULL THEN RETURN 'DEFERRED'; END IF;
 IF NOT EXISTS(SELECT FROM public.vacancies v JOIN public.source_items si ON si.id=w.source_id AND si.content_digest=v.content_digest
  JOIN public.skill_public_requirements c ON c.source_id=si.id AND c.source_revision=w.source_revision AND c.source_digest=w.source_digest
  WHERE v.id=vacancy AND si.content_digest=w.source_revision AND si.id=(SELECT max(s2.id) FROM public.vacancy_sources vs2
   JOIN public.source_items s2 ON s2.id=vs2.source_item_id WHERE vs2.vacancy_id=vacancy AND s2.content_digest=v.content_digest)) THEN RETURN 'SUPERSEDED'; END IF;
 IF EXISTS(SELECT FROM public.skill_llm_work prior JOIN public.vacancy_sources vs ON vs.source_item_id=prior.source_id AND vs.vacancy_id=vacancy
  JOIN public.skill_llm_attempts a ON a.work_id=prior.id WHERE prior.id<>w.id AND prior.source_digest=w.source_digest
  AND (a.estimated_micro_usd IS DISTINCT FROM 0 OR a.outcome NOT IN('PROVIDER_REJECTED','CONFIGURATION_FAILED'))) THEN RETURN 'DUPLICATE'; END IF;
 -- A current manual NOT_INTERESTED decision in an authorised owner profile prevents spend for the vacancy.
 IF EXISTS(SELECT FROM public.skills_refresh_scopes() s JOIN LATERAL (
  SELECT f.owner_decision FROM public.review_feedback f WHERE f.vacancy_id=vacancy AND f.profile_id=s.profile_id
   AND (f.owner_subject=s.namespace OR (f.context_version IS NULL AND f.owner_subject IS NULL)) ORDER BY f.id DESC LIMIT 1
 ) f ON true WHERE f.owner_decision='NOT_INTERESTED') THEN RETURN 'REJECTED'; END IF;
 SELECT a.decision INTO candidate FROM public.vacancy_candidate_assessments a WHERE a.source_item_id=w.source_id
 AND a.policy_version=CASE WHEN source_channel='himalayas' THEN 'himalayas-java-backend-v1' ELSE 'java-backend-candidate-v3' END;
 IF candidate='NOT_CANDIDATE' THEN RETURN 'INELIGIBLE'; END IF;
 IF NOT EXISTS(SELECT FROM public.skills_refresh_scopes() s JOIN public.skill_match_accounts h ON h.namespace=s.namespace AND h.activated_at IS NOT NULL
  CROSS JOIN LATERAL public.skills_match_population(s.profile_id,s.namespace,vacancy) p
  JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=p.vacancy_id AND i.source_item_id=w.source_id) THEN RETURN 'DEFERRED'; END IF;
 IF candidate IS NULL AND w.reason IS DISTINCT FROM 'DETERMINISTIC_ADMITTED' AND w.reason IS DISTINCT FROM 'TRANSIENT_RETRY' THEN RETURN 'SCREENING'; END IF;
 IF NOT cfg.enabled THEN RETURN 'DISABLED'; END IF;
 IF cfg.price_reviewed_through IS NULL OR cfg.price_reviewed_through < (statement_timestamp() AT TIME ZONE 'Europe/Berlin')::date THEN RETURN 'PRICE_REVIEW_REQUIRED'; END IF;
 IF EXISTS(SELECT FROM public.skill_llm_attempts a WHERE a.estimated_micro_usd>a.reserved_micro_usd OR
  (a.outcome='CONFIGURATION_FAILED' AND (cfg.provider_resume_at IS NULL OR a.started_at>=cfg.provider_resume_at))) THEN RETURN 'CONFIGURATION_PAUSED'; END IF;
 IF cfg.validation_attempt_limit IS NOT NULL AND (SELECT count(*) FROM public.skill_llm_attempts)>=cfg.validation_attempt_limit THEN RETURN 'VALIDATION_LIMIT'; END IF;
 IF w.retry_after>statement_timestamp() THEN RETURN 'RETRY_WAIT'; END IF;
 RETURN 'PENDING';
END $$;

-- Effective extraction is resolved only for the current linked source and exact capture digest.
-- This function resolves evidence; read/write still require the existing owner/profile fence.
CREATE FUNCTION public.skill_llm_effective_extraction(p_vacancy bigint,p_source bigint) RETURNS bigint
LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE current_work public.skill_llm_work; effective bigint;
BEGIN
 SELECT w.* INTO current_work FROM public.skill_llm_work w
 JOIN public.skill_public_requirements c ON c.source_id=w.source_id AND c.source_revision=w.source_revision AND c.source_digest=w.source_digest
 JOIN public.source_items si ON si.id=w.source_id AND si.content_digest=w.source_revision
 JOIN public.vacancy_sources vs ON vs.source_item_id=si.id AND vs.vacancy_id=p_vacancy
 JOIN public.vacancies v ON v.id=vs.vacancy_id AND v.content_digest=si.content_digest
 WHERE si.id=p_source AND si.id=(SELECT max(s2.id) FROM public.vacancy_sources vs2
  JOIN public.source_items s2 ON s2.id=vs2.source_item_id WHERE vs2.vacancy_id=v.id AND s2.content_digest=v.content_digest);
 IF current_work.id IS NULL THEN RETURN NULL; END IF;
 IF current_work.status IN('READY','PARTIAL') THEN RETURN current_work.id; END IF;
 IF public.skill_llm_queue_state(current_work.id)<>'DUPLICATE' THEN RETURN NULL; END IF;
 SELECT prior.id INTO effective FROM public.skill_llm_work prior
 JOIN public.vacancy_sources vs ON vs.source_item_id=prior.source_id AND vs.vacancy_id=p_vacancy
 WHERE prior.source_id<p_source AND prior.source_digest=current_work.source_digest AND prior.status IN('READY','PARTIAL')
 ORDER BY prior.finished_at DESC NULLS LAST,prior.id DESC LIMIT 1;
 RETURN effective;
END $$;

CREATE FUNCTION public.skill_llm_read(p_issuer text,p_subject text,p_profile text,p_vacancy bigint,p_source bigint,p_offset integer,p_limit integer)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text; cfg public.skill_llm_settings; w public.skill_llm_work; c public.skill_llm_comparisons;
 inv uuid; body jsonb; total integer; stale boolean; queue_state text; effective bigint; current_revision text; current_title text;
BEGIN
 IF p_vacancy IS NULL OR p_source IS NULL OR p_offset IS NULL OR p_limit IS NULL OR p_profile IS NULL OR p_profile NOT IN('alex-de','alex-at') OR p_vacancy<=0 OR p_source<=0
  OR p_offset<0 OR p_offset>1024 OR p_limit<1 OR p_limit>20 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 ns:=public.skills_actor(p_issuer,p_subject,p_profile,'BROWSE');
 IF NOT public.skill_llm_current_source(ns,p_profile,p_vacancy,p_source) THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
 SELECT * INTO STRICT cfg FROM public.skill_llm_settings WHERE singleton;
 SELECT l.* INTO w FROM public.skill_llm_work l JOIN public.source_items si ON si.id=l.source_id AND si.content_digest=l.source_revision
 JOIN public.skill_public_requirements capture ON capture.source_id=l.source_id AND capture.source_digest=l.source_digest WHERE l.source_id=p_source;
 SELECT revision INTO inv FROM public.skill_match_accounts WHERE namespace=ns;
 IF w.id IS NULL THEN RETURN jsonb_build_object('state','NO_EVIDENCE','items','[]'::jsonb,'nextOffset',NULL,'enabled',cfg.enabled); END IF;
 current_revision:=w.source_revision;
 SELECT title INTO STRICT current_title FROM public.vacancies WHERE id=p_vacancy;
 effective:=public.skill_llm_effective_extraction(p_vacancy,p_source);
 IF effective IS NULL THEN
  queue_state:=public.skill_llm_queue_state(w.id);
  RETURN jsonb_build_object('state',queue_state,'reason',w.reason,'items','[]'::jsonb,'nextOffset',NULL,
    'extractionId',CASE WHEN queue_state='DUPLICATE' THEN NULL ELSE w.id::text END,'enabled',cfg.enabled); END IF;
 SELECT * INTO STRICT w FROM public.skill_llm_work WHERE id=effective;
 SELECT * INTO c FROM public.skill_llm_comparisons WHERE namespace=ns AND profile_id=p_profile AND work_id=w.id;
 stale:=c.inventory_revision IS DISTINCT FROM coalesce(inv,'00000000-0000-0000-0000-000000000000'::uuid)
  OR c.dictionary_revision IS DISTINCT FROM cfg.dictionary_revision
  OR c.context_source_id IS DISTINCT FROM p_source OR c.context_source_revision IS DISTINCT FROM current_revision
  OR c.context_title IS DISTINCT FROM current_title;
 IF c.work_id IS NULL OR (c.result->>'validThrough')::date < (statement_timestamp() AT TIME ZONE 'UTC')::date THEN
  RETURN jsonb_build_object('state','PENDING_COMPARISON','items','[]'::jsonb,'nextOffset',NULL,'extractionId',w.id::text,
    'extractionState',w.status,'sourceId',p_source,'sourceRevision',current_revision,'enabled',cfg.enabled,'dictionaryRevision',cfg.dictionary_revision);
 END IF;
 total:=jsonb_array_length(c.result->'items');
 SELECT coalesce(jsonb_agg((CASE WHEN stale THEN g.obj||jsonb_build_object('matchState','PENDING_REFRESH') ELSE g.obj END)||jsonb_build_object('alternatives',(
  SELECT coalesce(jsonb_agg((CASE WHEN stale THEN (alt.obj-ARRAY['assessment','target','floor'])||jsonb_build_object('matchState','PENDING_REFRESH') ELSE alt.obj END)
   ||jsonb_build_object('nameKey',public.skill_llm_normalize(alt.obj->>'name'),'skillId',resolved.id,'suggestionState',CASE
   WHEN EXISTS(SELECT FROM public.skill_llm_rejections r WHERE r.namespace=ns AND r.name_key=public.skill_llm_normalize(alt.obj->>'name')) THEN 'REJECTED'
   WHEN resolved.id IS NOT NULL THEN 'KNOWN' ELSE 'NEW' END) ORDER BY alt.ord),'[]'::jsonb)
   FROM jsonb_array_elements(g.obj->'alternatives') WITH ORDINALITY alt(obj,ord)
   CROSS JOIN LATERAL (SELECT public.skill_llm_resolve(alt.obj->>'name') id) resolved
 )) ORDER BY g.ord),'[]'::jsonb) INTO body
 FROM (SELECT obj,ord,sum(octet_length(obj::text)+2000) OVER(ORDER BY ord) AS bytes
  FROM jsonb_array_elements(c.result->'items') WITH ORDINALITY a(obj,ord)
  WHERE ord>p_offset AND ord<=p_offset+p_limit) g
 WHERE g.bytes<=26000 OR g.ord=p_offset+1;
 RETURN jsonb_build_object('state','CURRENT','extractionState',w.status,'reason',w.reason,'items',body,
   'nextOffset',CASE WHEN total>p_offset+jsonb_array_length(body) THEN p_offset+jsonb_array_length(body) ELSE NULL END,
   'sourceId',p_source,'sourceRevision',current_revision,'extractionId',w.id::text,'enabled',cfg.enabled,
   'dictionaryRevision',cfg.dictionary_revision,'inventoryRevision',c.inventory_revision,'comparisonStale',stale,'total',total,
   'complete',c.result->'complete','rejectedGroups',c.result->'rejectedGroups');
END $$;

-- Existing owner-authorized session and receipt binding; global approved aliases,
-- private per-namespace rejections. Never mutate the base deterministic version.
CREATE FUNCTION public.skill_llm_dictionary_write(p_issuer text,p_subject text,p_request jsonb)
RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text; profile text:=p_request->>'profile'; rid uuid; expected uuid; payload jsonb:=p_request->'payload';
 cfg public.skill_llm_settings; prior public.skill_llm_dictionary_events; w public.skill_llm_work;
 key text; decision text; selected_name text; selected_kind text; target uuid; known uuid; actor uuid; ver text; rev uuid; skill public.skill_dictionary;
BEGIN
 IF jsonb_typeof(p_request) IS DISTINCT FROM 'object' OR p_request->>'action' IS DISTINCT FROM 'skills_llm_dictionary'
 OR p_request-ARRAY['action','profile','requestId','expectedRevision','payload']<>'{}'::jsonb
 OR profile IS NULL OR profile NOT IN('alex-de','alex-at') OR octet_length(p_request::text)>16000
 OR NOT p_request ?& ARRAY['action','profile','requestId','expectedRevision','payload']
 OR jsonb_typeof(payload) IS DISTINCT FROM 'object'
 OR NOT payload ?& ARRAY['vacancyId','sourceId','extractionId','nameKey','decision','targetSkillId']
 OR payload-ARRAY['vacancyId','sourceId','extractionId','nameKey','decision','targetSkillId']<>'{}'::jsonb THEN
 RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 rid:=(p_request->>'requestId')::uuid;expected:=(p_request->>'expectedRevision')::uuid;
 key:=payload->>'nameKey';decision:=payload->>'decision';target:=(payload->>'targetSkillId')::uuid;
 IF rid IS NULL OR expected IS NULL OR substring(rid::text,15,1)<>'4' OR substring(rid::text,20,1) NOT IN('8','9','a','b')
 OR key IS NULL OR length(key) NOT BETWEEN 1 AND 80 OR key<>public.skill_llm_normalize(key)
 OR decision IS NULL OR decision NOT IN('ACCEPT','REJECT','LINK') OR (decision='LINK') IS DISTINCT FROM (target IS NOT NULL)
 OR (payload->>'vacancyId') IS NULL OR (payload->>'vacancyId') !~ '^[1-9][0-9]{0,15}$'
 OR (payload->>'sourceId') IS NULL OR (payload->>'sourceId') !~ '^[1-9][0-9]{0,15}$'
 OR (payload->>'extractionId') IS NULL OR (payload->>'extractionId') !~ '^[1-9][0-9]{0,15}$'
 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 ns:=public.skills_actor(p_issuer,p_subject,profile,'DECIDE');
 -- Enforce authoritative single-owner identity even if the delegated DECIDE function later admits testers.
 SELECT a.id INTO actor FROM public.agent_accounts a JOIN public.account_external_identities i ON i.account_id=a.id
 WHERE a.role='OWNER' AND a.state='ACTIVE' AND a.feedback_namespace=ns AND i.provider='COGNITO' AND i.state='ACTIVE'
  AND i.issuer=p_issuer AND i.subject=p_subject;
 IF actor IS NULL THEN RAISE EXCEPTION 'SKILLS_ACTOR_DENIED'; END IF;
 PERFORM pg_advisory_xact_lock(61003001);
 SELECT * INTO STRICT cfg FROM public.skill_llm_settings WHERE singleton FOR UPDATE;
 SELECT * INTO prior FROM public.skill_llm_dictionary_events WHERE namespace=ns AND request_id=rid;
 IF FOUND THEN
  IF prior.request IS DISTINCT FROM p_request THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
  RETURN jsonb_build_object('saved',true,'replayed',true,'revision',prior.revision,'request',prior.request);
 END IF;
 IF cfg.dictionary_revision<>expected THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
 IF NOT public.skill_llm_current_source(ns,profile,(payload->>'vacancyId')::bigint,(payload->>'sourceId')::bigint)
 THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
 SELECT * INTO w FROM public.skill_llm_work WHERE id=(payload->>'extractionId')::bigint
  AND id=public.skill_llm_effective_extraction((payload->>'vacancyId')::bigint,(payload->>'sourceId')::bigint);
 IF NOT FOUND THEN RAISE EXCEPTION 'SKILLS_CONFLICT'; END IF;
 -- Resolve only names already present in accepted, source-verified groups.
 SELECT a.obj->>'name',a.obj->>'kind' INTO selected_name,selected_kind FROM jsonb_array_elements(w.document->'groups') g
 CROSS JOIN LATERAL jsonb_array_elements(g->'terms') a(obj)
 WHERE public.skill_llm_normalize(a.obj->>'name')=key LIMIT 1;
 IF (SELECT count(DISTINCT a.obj->>'kind') FROM jsonb_array_elements(w.document->'groups') g
 CROSS JOIN LATERAL jsonb_array_elements(g->'terms') a(obj) WHERE public.skill_llm_normalize(a.obj->>'name')=key)<>1 THEN
   RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 IF selected_name IS NULL OR selected_name<>btrim(selected_name) OR length(selected_name)>80 OR selected_kind IS NULL OR selected_kind NOT IN('TECHNOLOGY','COMPETENCY','LANGUAGE','EDUCATION','CERTIFICATION') THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 rev:=cfg.dictionary_revision;
 known:=public.skill_llm_resolve(selected_name);
 IF known IS NOT NULL THEN
  -- A scoped rejection is durable even if another owner subsequently approves the
  -- shared alias. Explicit linkage to the existing id restores this owner's suggestion.
  IF decision='LINK' AND known=target
   AND EXISTS(SELECT FROM public.skill_llm_rejections WHERE namespace=ns AND name_key=key) THEN
   INSERT INTO public.skill_llm_dictionary_events(namespace,actor_account_id,request_id,request,revision) VALUES(ns,actor,rid,p_request,rev);
   DELETE FROM public.skill_llm_rejections WHERE namespace=ns AND name_key=key;
   RETURN jsonb_build_object('saved',true,'replayed',false,'revision',rev,'request',p_request,'skillId',target);
  END IF;
  RAISE EXCEPTION 'SKILLS_CONFLICT';
 END IF;
 IF decision IN('ACCEPT','LINK') THEN
  IF decision='LINK' THEN
   SELECT * INTO skill FROM public.skill_dictionary WHERE id=target AND active FOR UPDATE;
   IF NOT FOUND OR skill.kind<>selected_kind OR jsonb_array_length(skill.aliases)>=16 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
  ELSE
   IF (SELECT count(*) FROM public.skill_dictionary WHERE active)>=256 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
   target:=gen_random_uuid();
  END IF;
  rev:=gen_random_uuid();ver:='llm-dictionary-'||rev::text;
  -- The snapshot is immutable and records this owner-approved delta. The base
  -- skills_config dictionary_version and deterministic matcher remain pinned.
  INSERT INTO public.skill_dictionary_versions(version,payload) VALUES(ver,jsonb_build_object('version',ver,
   'previousRevision',cfg.dictionary_revision,'action',decision,'skillId',target,'alias',selected_name,'requestId',rid,
   'entries',(SELECT coalesce(jsonb_agg(entry ORDER BY entry->>'id'),'[]'::jsonb) FROM (
     SELECT jsonb_build_object('id',d.id,'name',d.name,'kind',d.kind,'aliases',CASE WHEN decision='LINK' AND d.id=target THEN d.aliases||jsonb_build_array(selected_name) ELSE d.aliases END,'active',d.active) AS entry FROM public.skill_dictionary d
     UNION ALL SELECT jsonb_build_object('id',target,'name',selected_name,'kind',selected_kind,'aliases',jsonb_build_array(selected_name),'active',true) WHERE decision='ACCEPT'
   ) snapshot)));
  IF decision='ACCEPT' THEN
   INSERT INTO public.skill_dictionary(id,name,kind,aliases,active,created_version)
    VALUES(target,selected_name,selected_kind,jsonb_build_array(selected_name),true,ver);
  ELSE
   UPDATE public.skill_dictionary SET aliases=aliases||jsonb_build_array(selected_name) WHERE id=target;
  END IF;
  INSERT INTO public.skill_llm_aliases(name_key,canonical_name,skill_id) VALUES(key,selected_name,target);
  UPDATE public.skill_llm_settings SET dictionary_revision=rev WHERE singleton;
 END IF;
 INSERT INTO public.skill_llm_dictionary_events(namespace,actor_account_id,request_id,request,revision) VALUES(ns,actor,rid,p_request,rev);
 IF decision='REJECT' THEN
  INSERT INTO public.skill_llm_rejections(namespace,name_key,request_id) VALUES(ns,key,rid)
   ON CONFLICT(namespace,name_key) DO UPDATE SET request_id=excluded.request_id;
 ELSE
  DELETE FROM public.skill_llm_rejections WHERE namespace=ns AND name_key=key;
 END IF;
 RETURN jsonb_build_object('saved',true,'replayed',false,'revision',rev,'request',p_request,'skillId',target);
END $$;

REVOKE ALL ON FUNCTION public.skill_llm_activation_fence(),public.skill_llm_resolve(text),public.skill_llm_queue_state(bigint),public.skill_llm_normalize(text),public.skill_llm_enqueue(),
 public.skill_llm_current_source(text,text,bigint,bigint),public.skill_llm_effective_extraction(bigint,bigint),public.skill_llm_read(text,text,text,bigint,bigint,integer,integer),
 public.skill_llm_dictionary_write(text,text,jsonb) FROM PUBLIC;
DO $grants$
DECLARE signature text; caller text; grantee text;
BEGIN
 FOR signature,caller IN SELECT * FROM (VALUES
 ('public.skill_llm_normalize(text)','job_agent_app'),('public.skill_llm_resolve(text)','job_agent_app'),('public.skill_llm_queue_state(bigint)','job_agent_app'),
 ('public.skill_llm_activation_fence()',NULL),('public.skill_llm_enqueue()',NULL),
 ('public.skill_llm_current_source(text,text,bigint,bigint)',NULL),
 ('public.skill_llm_effective_extraction(bigint,bigint)','job_agent_app'),
 ('public.skill_llm_read(text,text,text,bigint,bigint,integer,integer)','job_agent_page_reader'),
 ('public.skill_llm_dictionary_write(text,text,jsonb)','job_agent_feedback_writer')) f(signature,caller) LOOP
  FOR grantee IN SELECT DISTINCT r.rolname FROM pg_proc p CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   JOIN pg_roles r ON r.oid=a.grantee WHERE p.oid=signature::regprocedure AND a.grantee<>p.proowner LOOP
   EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %I CASCADE',signature,grantee);
  END LOOP;
 END LOOP;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN
  -- The default broad bootstrap grant is not the permission contract for new tables.
  REVOKE ALL ON public.skill_llm_settings,public.skill_llm_work,public.skill_llm_budget,public.skill_llm_attempts,
   public.skill_llm_comparisons,public.skill_llm_aliases,public.skill_llm_dictionary_events,public.skill_llm_rejections FROM job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skill_llm_normalize(text),public.skill_llm_resolve(text),public.skill_llm_queue_state(bigint),public.skill_llm_effective_extraction(bigint,bigint) TO job_agent_app;
  GRANT SELECT (created_at) ON public.source_items TO job_agent_app;
  GRANT SELECT (source_item_id,policy_version,decision) ON public.vacancy_candidate_assessments TO job_agent_app;
  GRANT SELECT (singleton,enabled,source_ceiling,price_reviewed_through,daily_micro_usd,monthly_micro_usd,request_micro_usd,dictionary_revision,validation_attempt_limit,first_activated_at,provider_resume_at) ON public.skill_llm_settings TO job_agent_app;
  GRANT SELECT (id,source_id,source_revision,source_digest,configuration,status,reason,claim,lease_until,retry_after,document,created_at,finished_at) ON public.skill_llm_work TO job_agent_app;
  GRANT SELECT (period,reserved_micro_usd,estimated_micro_usd) ON public.skill_llm_budget TO job_agent_app;
  GRANT SELECT (claim,work_id,day_period,month_period,reserved_micro_usd,outcome,reason,estimated_micro_usd,input_tokens,output_tokens,provider_request_id,latency_millis,started_at,finished_at) ON public.skill_llm_attempts TO job_agent_app;
  GRANT SELECT (namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title,computed_at) ON public.skill_llm_comparisons TO job_agent_app;
  GRANT UPDATE (configuration,status,reason,claim,lease_until,retry_after,document,finished_at) ON public.skill_llm_work TO job_agent_app;
  GRANT INSERT (period) ON public.skill_llm_budget TO job_agent_app;
  GRANT UPDATE (reserved_micro_usd,estimated_micro_usd) ON public.skill_llm_budget TO job_agent_app;
  GRANT INSERT (claim,work_id,day_period,month_period,reserved_micro_usd) ON public.skill_llm_attempts TO job_agent_app;
  GRANT UPDATE (outcome,reason,estimated_micro_usd,input_tokens,output_tokens,provider_request_id,latency_millis,finished_at) ON public.skill_llm_attempts TO job_agent_app;
  GRANT INSERT (namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title) ON public.skill_llm_comparisons TO job_agent_app;
  GRANT UPDATE (dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title,computed_at) ON public.skill_llm_comparisons TO job_agent_app;
 END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
  GRANT EXECUTE ON FUNCTION public.skill_llm_read(text,text,text,bigint,bigint,integer,integer) TO job_agent_page_reader;
 END IF;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_feedback_writer') THEN
  GRANT EXECUTE ON FUNCTION public.skill_llm_dictionary_write(text,text,jsonb) TO job_agent_feedback_writer;
 END IF;
END $grants$;
