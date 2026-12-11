-- Disabled conditional digest. Raw evidence, matching, boundaries and all previous migrations are unchanged.
ALTER TABLE public.skill_digest_deliveries DROP CONSTRAINT skill_digest_deliveries_status_check;
ALTER TABLE public.skill_digest_deliveries ADD CONSTRAINT skill_digest_deliveries_status_check
 CHECK(status IN('PENDING','PREPARED','QUEUED','CLAIMED','SENDING','SENT','UNCERTAIN','FAILED','CANCELLED','DISABLED'));
ALTER TABLE public.skill_digest_deliveries
 ADD COLUMN generation uuid NOT NULL DEFAULT gen_random_uuid(), ADD COLUMN account_id uuid REFERENCES public.agent_accounts(id),
 ADD COLUMN bot_id text, ADD COLUMN chat_id bigint, ADD COLUMN payload jsonb, ADD COLUMN inventory_revision uuid,
 ADD COLUMN dictionary_version text, ADD COLUMN policy_version text, ADD COLUMN strength_version text, ADD COLUMN constraint_version text,
 ADD COLUMN claim_until timestamptz, ADD COLUMN attempted_day date, ADD COLUMN delivered_message_id bigint,
 ADD COLUMN queue_claim uuid, ADD COLUMN queue_until timestamptz, ADD COLUMN queue_outcome varchar(16), ADD COLUMN complete_result text;
ALTER TABLE public.skill_digest_deliveries ADD CONSTRAINT skill_digest_payload_bound CHECK(payload IS NULL OR octet_length(payload::text)<=16000);
CREATE TABLE public.skill_digest_notices (
 delivery_id uuid NOT NULL REFERENCES public.skill_digest_deliveries(id),namespace varchar(128) NOT NULL,
 skill_id uuid NOT NULL REFERENCES public.skill_dictionary(id),epoch bigint NOT NULL,
 state varchar(12) NOT NULL CHECK(state IN('HELD','SENT','RELEASED')),created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
 PRIMARY KEY(delivery_id,skill_id,epoch)
);
CREATE UNIQUE INDEX skill_digest_notice_active ON public.skill_digest_notices(namespace,skill_id,epoch) WHERE state IN('HELD','SENT');
CREATE TABLE public.skill_digest_send_days (
 namespace varchar(128) NOT NULL,berlin_day date NOT NULL,delivery_id uuid NOT NULL REFERENCES public.skill_digest_deliveries(id),
 PRIMARY KEY(namespace,berlin_day)
);
CREATE TABLE public.skill_digest_attempts (
 claim uuid PRIMARY KEY,delivery_id uuid NOT NULL REFERENCES public.skill_digest_deliveries(id),generation uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),armed_at timestamptz,completed_at timestamptz,result text,message_id bigint
);
CREATE TABLE public.skill_digest_queue_attempts (
 claim uuid PRIMARY KEY,delivery_id uuid NOT NULL REFERENCES public.skill_digest_deliveries(id),generation uuid NOT NULL,
 created_at timestamptz NOT NULL DEFAULT statement_timestamp(),outcome varchar(16),completed_at timestamptz
);
CREATE TABLE public.skill_digest_resolutions (
 request_id uuid PRIMARY KEY,delivery_id uuid NOT NULL REFERENCES public.skill_digest_deliveries(id),claim uuid NOT NULL,
 fingerprint bytea NOT NULL,resolution varchar(32) NOT NULL,evidence_reference varchar(512) NOT NULL,
 actor text NOT NULL DEFAULT session_user,created_at timestamptz NOT NULL DEFAULT statement_timestamp(),result jsonb NOT NULL
);
CREATE TRIGGER skill_digest_resolution_immutable BEFORE UPDATE OR DELETE ON public.skill_digest_resolutions
 FOR EACH ROW EXECUTE FUNCTION public.skills_immutable_history();

CREATE FUNCTION public.skills_digest_assessed(p_kind text,p_payload jsonb) RETURNS boolean
LANGUAGE sql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
 SELECT CASE p_kind WHEN 'TECHNOLOGY' THEN coalesce(p_payload->>'level','NOT_ASSESSED')<>'NOT_ASSESSED'
 WHEN 'LANGUAGE' THEN p_payload->>'languageLevel' IS NOT NULL
 WHEN 'EDUCATION' THEN p_payload->>'qualificationConfirmed' IS NOT NULL
 WHEN 'CERTIFICATION' THEN p_payload->>'qualificationConfirmed' IS NOT NULL ELSE false END
$$;
CREATE FUNCTION public.skills_digest_candidates(p_namespace text)
RETURNS TABLE(skill_id uuid,epoch bigint,name varchar,profiles jsonb,observations bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 WITH interested AS MATERIALIZED (
  SELECT i.* FROM public.skills_refresh_scopes() s
  CROSS JOIN LATERAL public.skills_interest_sources(s.namespace,s.profile_id,'') i WHERE s.namespace=p_namespace
 ), observed AS (
  SELECT DISTINCT f.skill_id,i.vacancy_id,i.profile_id
  FROM interested i JOIN public.skill_public_requirements w ON w.source_id=i.source_id
  JOIN public.source_items si ON si.id=w.source_id JOIN public.vacancies v ON v.id=i.vacancy_id
  JOIN public.vacancy_evaluation_inputs vi ON vi.vacancy_id=i.vacancy_id AND vi.source_item_id=w.source_id
  JOIN public.skill_public_facts f ON f.source_id=w.source_id AND f.role='REQUIREMENT'
  CROSS JOIN public.skills_config cfg
  WHERE cfg.singleton AND si.id>cfg.source_ceiling AND si.content_digest=v.content_digest
   AND w.source_revision=si.content_digest AND w.extractor_version='dictionary-scanner-b-v2/rendered-text-b-v1'
   AND w.derived_dictionary=cfg.dictionary_version AND w.derived_strength=cfg.strength_version AND w.derived_constraints=cfg.constraint_version
   AND f.dictionary_version=cfg.dictionary_version AND f.strength_version=cfg.strength_version AND f.constraint_version=cfg.constraint_version
   AND public.skills_card_json(p_namespace,i.profile_id,w.source_id)->>'state'='CURRENT'
 ), counted AS (
  SELECT skill_id,count(DISTINCT vacancy_id) observations,jsonb_agg(DISTINCT profile_id ORDER BY profile_id) profiles
  FROM observed GROUP BY skill_id HAVING count(DISTINCT vacancy_id)>=2
 ) SELECT d.id,coalesce((SELECT max(h.id) FROM public.skill_assessments h WHERE h.namespace=p_namespace AND h.skill_id=d.id
    AND public.skills_digest_assessed(d.kind,h.payload)),0),d.name,c.profiles,c.observations
 FROM counted c JOIN public.skill_dictionary d ON d.id=c.skill_id AND d.active
 LEFT JOIN public.skill_inventory_current cur ON cur.namespace=p_namespace AND cur.skill_id=d.id
 LEFT JOIN public.skill_assessments a ON a.id=cur.assessment_id
 WHERE d.kind IN('TECHNOLOGY','LANGUAGE','EDUCATION','CERTIFICATION') AND NOT public.skills_digest_assessed(d.kind,a.payload)
$$;
CREATE FUNCTION public.skills_digest_fresh(p_id uuid) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT EXISTS(SELECT FROM public.skill_digest_deliveries d JOIN public.agent_accounts a ON a.id=d.account_id
 JOIN public.account_external_identities i ON i.account_id=a.id AND i.provider='TELEGRAM' AND i.state='ACTIVE'
 CROSS JOIN public.skills_config cfg
 WHERE d.id=p_id AND a.role='OWNER' AND a.state='ACTIVE' AND a.feedback_namespace=d.namespace
  AND i.issuer=d.bot_id AND i.private_chat_id=d.chat_id AND i.telegram_user_id=d.chat_id
  AND cfg.singleton AND d.inventory_revision=coalesce((SELECT revision FROM public.skill_inventory_heads WHERE namespace=d.namespace),'00000000-0000-0000-0000-000000000000'::uuid)
  AND d.dictionary_version=cfg.dictionary_version AND d.policy_version=cfg.policy_version AND d.strength_version=cfg.strength_version AND d.constraint_version=cfg.constraint_version
  AND jsonb_array_length(d.payload->'items')>0
  AND NOT EXISTS(SELECT FROM jsonb_array_elements(d.payload->'items') item WHERE NOT EXISTS(
   SELECT FROM public.skills_digest_candidates(d.namespace) c WHERE c.skill_id=(item->>'skill_id')::uuid
    AND c.epoch=(item->>'epoch')::bigint AND c.profiles @> (item->'profiles'))))
$$;
CREATE FUNCTION public.skills_digest_expire(p_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 UPDATE public.skill_digest_deliveries SET status=CASE status WHEN 'CLAIMED' THEN 'PREPARED' ELSE 'UNCERTAIN' END
 WHERE id=p_id AND status IN('CLAIMED','SENDING') AND claim_until<statement_timestamp();
END $$;
CREATE FUNCTION public.skills_digest_cancel(p_id uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 UPDATE public.skill_digest_deliveries SET status='CANCELLED',outcome='CONTEXT_CHANGED'
 WHERE id=p_id AND status IN('PREPARED','QUEUED','CLAIMED');
 IF FOUND THEN UPDATE public.skill_digest_notices SET state='RELEASED' WHERE delivery_id=p_id AND state='HELD'; END IF;
END $$;

CREATE FUNCTION public.skills_digest_next() RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE a public.agent_accounts; ident public.account_external_identities; d public.skill_digest_deliveries;
 cfg public.skills_config; items jsonb; skills uuid[]; token uuid; today date:=(statement_timestamp() AT TIME ZONE 'Europe/Berlin')::date;
 missing integer; total integer;
BEGIN
 SELECT * INTO cfg FROM public.skills_config WHERE singleton;
 IF NOT cfg.digest_enabled THEN RETURN jsonb_build_object('outcome','DISABLED'); END IF;
 SELECT * INTO a FROM public.agent_accounts WHERE role='OWNER' AND state='ACTIVE' FOR UPDATE;
 SELECT * INTO ident FROM public.account_external_identities WHERE account_id=a.id AND provider='TELEGRAM' AND state='ACTIVE'
  AND private_chat_id=telegram_user_id ORDER BY id LIMIT 1;
 IF a.id IS NULL OR ident.id IS NULL THEN RETURN jsonb_build_object('outcome','UNAVAILABLE'); END IF;
 SELECT * INTO d FROM public.skill_digest_deliveries WHERE namespace=a.feedback_namespace
  AND status IN('PREPARED','QUEUED','CLAIMED','SENDING') ORDER BY created_at LIMIT 1 FOR UPDATE;
 IF FOUND THEN
  PERFORM public.skills_digest_expire(d.id);SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=d.id;
  IF d.status IN('CLAIMED','SENDING') THEN RETURN jsonb_build_object('outcome','BUSY'); END IF;
  IF d.status='UNCERTAIN' THEN RETURN jsonb_build_object('outcome','UNCERTAIN'); END IF;
  IF NOT public.skills_digest_fresh(d.id) THEN PERFORM public.skills_digest_cancel(d.id);RETURN jsonb_build_object('outcome','STALE'); END IF;
 ELSE
  IF EXISTS(SELECT FROM public.skill_digest_deliveries WHERE namespace=a.feedback_namespace AND berlin_day=today)
   OR EXISTS(SELECT FROM public.skill_digest_send_days WHERE namespace=a.feedback_namespace AND berlin_day=today) THEN RETURN jsonb_build_object('outcome','DAILY_LIMIT'); END IF;
  SELECT count(*) INTO missing FROM public.skills_refresh_scopes() s
   CROSS JOIN LATERAL public.skills_interest_sources(s.namespace,s.profile_id,'') i
   JOIN public.source_items si ON si.id=i.source_id CROSS JOIN public.skills_config c
   WHERE s.namespace=a.feedback_namespace AND c.singleton AND si.id>c.source_ceiling
    AND public.skills_card_json(s.namespace,s.profile_id,i.source_id)->>'state'<>'CURRENT';
  SELECT count(*) INTO total FROM public.skills_digest_candidates(a.feedback_namespace) c WHERE NOT EXISTS(
   SELECT FROM public.skill_digest_notices n WHERE n.namespace=a.feedback_namespace AND n.skill_id=c.skill_id AND n.epoch=c.epoch AND n.state IN('HELD','SENT'));
  SELECT jsonb_agg(to_jsonb(chosen) ORDER BY chosen.observations DESC,chosen.name,chosen.skill_id),array_agg(chosen.skill_id ORDER BY chosen.observations DESC,chosen.name,chosen.skill_id)
   INTO items,skills FROM (SELECT * FROM public.skills_digest_candidates(a.feedback_namespace) c WHERE NOT EXISTS(
    SELECT FROM public.skill_digest_notices n WHERE n.namespace=a.feedback_namespace AND n.skill_id=c.skill_id AND n.epoch=c.epoch AND n.state IN('HELD','SENT'))
    ORDER BY observations DESC,name,skill_id LIMIT 12) chosen;
  IF items IS NULL THEN RETURN jsonb_build_object('outcome',CASE WHEN missing>0 THEN 'NOT_READY' ELSE 'EMPTY' END); END IF;
  INSERT INTO public.skill_digest_deliveries(namespace,berlin_day,skills,status,account_id,bot_id,chat_id,payload,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version)
   VALUES(a.feedback_namespace,today,skills,'PREPARED',a.id,ident.issuer,ident.private_chat_id,jsonb_build_object('items',items,'more',total>12,'incomplete',missing>0),
   coalesce((SELECT revision FROM public.skill_inventory_heads WHERE namespace=a.feedback_namespace),'00000000-0000-0000-0000-000000000000'::uuid),
   cfg.dictionary_version,cfg.policy_version,cfg.strength_version,cfg.constraint_version) RETURNING * INTO d;
  INSERT INTO public.skill_digest_notices(delivery_id,namespace,skill_id,epoch,state)
   SELECT d.id,d.namespace,(item->>'skill_id')::uuid,(item->>'epoch')::bigint,'HELD' FROM jsonb_array_elements(items) item;
 END IF;
 IF d.queue_until>statement_timestamp() THEN RETURN jsonb_build_object('outcome','BUSY'); END IF;
 UPDATE public.skill_digest_queue_attempts SET outcome='UNCERTAIN',completed_at=statement_timestamp() WHERE delivery_id=d.id AND outcome IS NULL;
 token:=gen_random_uuid();
 INSERT INTO public.skill_digest_queue_attempts(claim,delivery_id,generation) VALUES(token,d.id,d.generation);
 UPDATE public.skill_digest_deliveries SET queue_claim=token,queue_until=statement_timestamp()+interval '60 seconds' WHERE id=d.id;
 RETURN jsonb_build_object('outcome','READY','id',d.id,'generation',d.generation,'queue_claim',token,
  'group_id',d.bot_id||':'||d.chat_id,'body',jsonb_build_object('v',1,'kind','SKILLS_DIGEST','digest_id',d.id,'generation',d.generation)::text);
END $$;
CREATE FUNCTION public.skills_digest_queued(p_id uuid,p_token uuid,p_outcome text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE owner_id uuid;
BEGIN
 SELECT account_id INTO owner_id FROM public.skill_digest_deliveries WHERE id=p_id;
 IF owner_id IS NULL THEN RETURN; END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=owner_id FOR UPDATE;
 PERFORM 1 FROM public.skill_digest_deliveries WHERE id=p_id FOR UPDATE;
 IF p_outcome NOT IN('CONFIRMED','FAILED','UNCERTAIN') THEN RAISE EXCEPTION 'SKILLS_DIGEST_INPUT'; END IF;
 UPDATE public.skill_digest_queue_attempts SET outcome=p_outcome,completed_at=statement_timestamp() WHERE claim=p_token AND delivery_id=p_id AND outcome IS NULL;
 UPDATE public.skill_digest_deliveries SET queue_outcome=p_outcome,status=CASE WHEN status='PREPARED' AND p_outcome<>'FAILED' THEN 'QUEUED' ELSE status END
 WHERE id=p_id AND queue_claim=p_token;
END $$;

CREATE FUNCTION public.skills_digest_dispatch(p jsonb,p_operation text) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE d public.skill_digest_deliveries; token uuid; v_result text; msg bigint; a public.skill_digest_attempts; day date;
BEGIN
 IF jsonb_typeof(p)<>'object' OR p->>'kind'<>'SKILLS_DIGEST' OR p->>'v'<>'1' OR octet_length(p::text)>1024 THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=(p->>'digest_id')::uuid;
 IF NOT FOUND OR d.account_id IS NULL THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=d.account_id FOR UPDATE;
 SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=d.id FOR UPDATE;
 IF d.generation IS DISTINCT FROM(p->>'generation')::uuid OR d.bot_id IS DISTINCT FROM p->>'bot_id' THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
 PERFORM public.skills_digest_expire(d.id);SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=d.id;
 IF p_operation='complete' THEN
  token:=(p->>'claim')::uuid;v_result:=p->>'result';msg:=(p->>'message')::bigint;
  IF token IS DISTINCT FROM d.claim_token THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
  SELECT * INTO a FROM public.skill_digest_attempts WHERE claim=token;
  IF a.result IS NOT NULL THEN
   IF a.result IS DISTINCT FROM v_result OR a.message_id IS DISTINCT FROM msg THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
   RETURN jsonb_build_object('outcome',CASE d.status WHEN 'PREPARED' THEN 'PENDING' WHEN 'QUEUED' THEN 'PENDING' ELSE d.status END);
  END IF;
  IF d.status NOT IN('SENDING','UNCERTAIN') OR v_result NOT IN('DELIVERED','PROVEN_NOT_DELIVERED','AMBIGUOUS','PERMANENT')
   OR(v_result='DELIVERED' AND(msg IS NULL OR msg<=0)) OR(v_result<>'DELIVERED' AND msg IS NOT NULL) THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
  UPDATE public.skill_digest_attempts SET result=v_result,message_id=msg,completed_at=statement_timestamp() WHERE claim=token;
  UPDATE public.skill_digest_deliveries SET status=CASE v_result WHEN 'DELIVERED' THEN 'SENT' WHEN 'AMBIGUOUS' THEN 'UNCERTAIN' WHEN 'PERMANENT' THEN 'FAILED' ELSE 'PREPARED' END,
   complete_result=v_result,delivered_message_id=msg WHERE id=d.id;
  IF v_result='DELIVERED' THEN UPDATE public.skill_digest_notices SET state='SENT' WHERE delivery_id=d.id AND state='HELD';
  ELSIF v_result IN('PROVEN_NOT_DELIVERED','PERMANENT') THEN
   DELETE FROM public.skill_digest_send_days WHERE delivery_id=d.id AND berlin_day=d.attempted_day;
   IF v_result='PERMANENT' THEN UPDATE public.skill_digest_notices SET state='RELEASED' WHERE delivery_id=d.id AND state='HELD'; END IF;
  END IF;
  RETURN jsonb_build_object('outcome',CASE v_result WHEN 'DELIVERED' THEN 'SENT' WHEN 'AMBIGUOUS' THEN 'UNCERTAIN' WHEN 'PERMANENT' THEN 'FAILED' ELSE 'PENDING' END);
 END IF;
 IF d.status IN('SENT','UNCERTAIN','FAILED','CANCELLED') THEN RETURN jsonb_build_object('outcome',CASE WHEN d.status='CANCELLED' THEN 'STALE' ELSE d.status END); END IF;
 IF NOT(SELECT digest_enabled FROM public.skills_config WHERE singleton) THEN RETURN jsonb_build_object('outcome','DISABLED'); END IF;
 IF d.status='SENDING' THEN RETURN jsonb_build_object('outcome','BUSY'); END IF;
 IF NOT public.skills_digest_fresh(d.id) THEN PERFORM public.skills_digest_cancel(d.id);RETURN jsonb_build_object('outcome','STALE'); END IF;
 IF p_operation='process' THEN RETURN jsonb_build_object('outcome',CASE WHEN d.status='CLAIMED' THEN 'BUSY' ELSE 'READY' END); END IF;
 IF p_operation='claim' AND d.status IN('PREPARED','QUEUED') AND d.queue_claim IS NOT NULL THEN
  token:=gen_random_uuid();INSERT INTO public.skill_digest_attempts(claim,delivery_id,generation) VALUES(token,d.id,d.generation);
  UPDATE public.skill_digest_deliveries SET status='CLAIMED',claim_token=token,claim_until=statement_timestamp()+interval '60 seconds',complete_result=NULL WHERE id=d.id;
  RETURN jsonb_build_object('outcome','CLAIMED','claim',token,'chat_id',d.chat_id,'locale',(SELECT ui_locale FROM public.agent_accounts WHERE id=d.account_id))||d.payload;
 END IF;
 IF p_operation='reconcile' AND p->>'step'='ARM' AND d.status='CLAIMED' AND d.claim_token=(p->>'claim')::uuid AND d.claim_until>statement_timestamp() THEN
  day:=(statement_timestamp() AT TIME ZONE 'Europe/Berlin')::date;
  INSERT INTO public.skill_digest_send_days(namespace,berlin_day,delivery_id) VALUES(d.namespace,day,d.id) ON CONFLICT DO NOTHING;
  IF NOT EXISTS(SELECT FROM public.skill_digest_send_days WHERE namespace=d.namespace AND berlin_day=day AND delivery_id=d.id) THEN
   PERFORM public.skills_digest_cancel(d.id);RETURN jsonb_build_object('outcome','STALE'); END IF;
  UPDATE public.skill_digest_deliveries SET status='SENDING',attempted_day=day WHERE id=d.id;
  UPDATE public.skill_digest_attempts SET armed_at=statement_timestamp() WHERE claim=d.claim_token;
  RETURN jsonb_build_object('outcome','ARMED');
 END IF;
 RETURN jsonb_build_object('outcome','BUSY');
END $$;

CREATE FUNCTION public.skills_digest_resolve(p_request uuid,p_id uuid,p_claim uuid,p_resolution text,p_evidence text,p_message bigint DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE d public.skill_digest_deliveries; fp bytea; old public.skill_digest_resolutions; answer jsonb;
BEGIN
 IF p_request IS NULL OR p_claim IS NULL OR p_resolution NOT IN('CONFIRMED_DELIVERED','CONFIRMED_NOT_SENT') OR p_evidence IS NULL OR length(btrim(p_evidence))<1 OR length(p_evidence)>512
 OR(p_resolution='CONFIRMED_DELIVERED' AND(p_message IS NULL OR p_message<=0)) OR(p_resolution='CONFIRMED_NOT_SENT' AND p_message IS NOT NULL) THEN RAISE EXCEPTION 'SKILLS_DIGEST_RESOLUTION_INPUT'; END IF;
 fp:=sha256(convert_to(jsonb_build_array(p_id,p_claim,p_resolution,p_evidence,p_message)::text,'UTF8'));
 SELECT * INTO old FROM public.skill_digest_resolutions WHERE request_id=p_request;
 IF FOUND THEN IF old.fingerprint<>fp THEN RAISE EXCEPTION 'SKILLS_DIGEST_RESOLUTION_CONFLICT'; END IF;RETURN old.result;END IF;
 SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=p_id;
 PERFORM 1 FROM public.agent_accounts WHERE id=d.account_id FOR UPDATE;
 SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=p_id FOR UPDATE;
 PERFORM public.skills_digest_expire(p_id);SELECT * INTO d FROM public.skill_digest_deliveries WHERE id=p_id;
 SELECT * INTO old FROM public.skill_digest_resolutions WHERE request_id=p_request;
 IF FOUND THEN IF old.fingerprint<>fp THEN RAISE EXCEPTION 'SKILLS_DIGEST_RESOLUTION_CONFLICT'; END IF;RETURN old.result;END IF;
 IF d.status<>'UNCERTAIN' OR d.claim_token IS DISTINCT FROM p_claim THEN RAISE EXCEPTION 'SKILLS_DIGEST_RESOLUTION_STALE'; END IF;
 IF p_resolution='CONFIRMED_DELIVERED' THEN
  UPDATE public.skill_digest_deliveries SET status='SENT',delivered_message_id=p_message,outcome='AUDITED_DELIVERED' WHERE id=p_id;
  UPDATE public.skill_digest_notices SET state='SENT' WHERE delivery_id=p_id AND state='HELD';
 ELSE
  UPDATE public.skill_digest_deliveries SET status='PREPARED',generation=gen_random_uuid(),claim_token=NULL,claim_until=NULL,queue_claim=NULL,queue_until=NULL,outcome='AUDITED_NOT_SENT' WHERE id=p_id;
  DELETE FROM public.skill_digest_send_days WHERE delivery_id=p_id AND berlin_day=d.attempted_day;
 END IF;
 answer:=jsonb_build_object('resolved',true,'id',p_id,'resolution',p_resolution);
 INSERT INTO public.skill_digest_resolutions(request_id,delivery_id,claim,fingerprint,resolution,evidence_reference,result) VALUES(p_request,p_id,p_claim,fp,p_resolution,p_evidence,answer);
 RETURN answer;
END $$;

-- Preserve the existing eight runtime EXECUTEs; digest dispatch uses only the four browse wrappers.
DO $wrap$
DECLARE operation text; definition text; signature regprocedure;
BEGIN
 FOREACH operation IN ARRAY ARRAY['process','reconcile','claim','complete'] LOOP
  signature:=to_regprocedure('public.telegram_browse_'||operation||'(jsonb)');
  IF signature IS NULL THEN RAISE EXCEPTION 'V53_MISSING_BROWSE_CONTRACT';END IF;
  EXECUTE format('ALTER FUNCTION public.telegram_browse_%I(jsonb) RENAME TO telegram_browse_%s_v52',operation,operation);
  definition:=format($fn$CREATE FUNCTION public.telegram_browse_%I(p jsonb) RETURNS jsonb LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $body$
   BEGIN IF p->>'kind'='SKILLS_DIGEST' THEN RETURN public.skills_digest_dispatch(p,%L);END IF;
   RETURN public.telegram_browse_%s_v52(p);END $body$$fn$,operation,operation,operation);
  EXECUTE definition;
  EXECUTE format('REVOKE ALL ON FUNCTION public.telegram_browse_%I(jsonb) FROM PUBLIC',operation);
  IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_telegram_worker') THEN
   EXECUTE format('REVOKE ALL ON FUNCTION public.telegram_browse_%s_v52(jsonb) FROM job_agent_telegram_worker',operation);
   EXECUTE format('GRANT EXECUTE ON FUNCTION public.telegram_browse_%I(jsonb) TO job_agent_telegram_worker',operation);
  END IF;
 END LOOP;
END $wrap$;
DO $acl$
DECLARE fn regprocedure;
BEGIN
 FOR fn IN SELECT p.oid::regprocedure FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace WHERE n.nspname='public' AND p.proname LIKE 'skills_digest_%' LOOP
  EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',fn);
 END LOOP;
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN
  REVOKE SELECT,INSERT ON public.skill_digest_deliveries FROM job_agent_app;
  REVOKE SELECT(id,namespace,berlin_day,skills,status,outcome,created_at),INSERT(namespace,berlin_day,skills,status) ON public.skill_digest_deliveries FROM job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_digest_next() TO job_agent_app;
  GRANT EXECUTE ON FUNCTION public.skills_digest_queued(uuid,uuid,text) TO job_agent_app;
 END IF;
END $acl$;
