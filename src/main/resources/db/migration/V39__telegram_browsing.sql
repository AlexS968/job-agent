-- C1 browsing uses the stored website projection and review-v1 context semantics.
-- No acquisition, evaluation or feedback write is performed here.
CREATE FUNCTION public.telegram_browse_card(p_profile text,p_namespace text,p_ceiling bigint,
 p_before bigint DEFAULT NULL,p_exact bigint DEFAULT NULL) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $card$

WITH profile AS (
  SELECT profile_version, criteria_hash FROM public.evaluation_profiles WHERE profile_id = p_profile
  ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
), observed AS MATERIALIZED (
  SELECT v.id AS vacancy_id, v.title, em.name AS employer, si.id AS source_item_id,
         si.source_namespace, si.input_version, coalesce(i.original_url,si.original_url) AS original_url, i.application_url, i.expires_at,
         i.input_fingerprint, v.location, dates.facts AS date_facts,
         CASE WHEN v.source_namespace = 'linkedin' THEN 'LINKEDIN'
              WHEN v.source_namespace = 'himalayas' THEN 'HIMALAYAS' ELSE 'CAREER_BOARDS' END AS channel,
         e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
         e.vacancy_revision, e.country_eligibility, e.country_evidence, candidate.decision AS candidate_decision,
         coalesce(enrichment.company_name, card.advertised_employer) AS advertised_employer,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN v.title ELSE card.advertised_title END AS advertised_title,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN coalesce(v.location, card.advertised_location) ELSE card.advertised_location END AS advertised_location,
         work.status AS acquisition_status, work.reason AS acquisition_reason,
         coalesce(enrichment.description_excerpt,v.description) AS description_excerpt, enrichment.description_truncated, enrichment.posted_date_reported,
         enrichment.posted_relative, enrichment.date_precision,
         CASE WHEN enrichment.working_arrangement IN ('REMOTE','HYBRID','ONSITE') THEN enrichment.working_arrangement
              ELSE (SELECT CASE WHEN length(value)<=255
      AND value !~ '\m(not|no|except|temporary|weeks?|abroad)\M'
      AND (remote::int+hybrid::int+onsite::int)=1
      THEN CASE WHEN remote THEN 'REMOTE' WHEN hybrid THEN 'HYBRID' ELSE 'ONSITE' END
      ELSE 'UNKNOWN' END FROM (
        SELECT value,value ~ '\m(remote|fernarbeit)\M' AS remote,
          value ~ '\mhybrid\M' AS hybrid,value ~ '\m(on-site|onsite|vor ort)\M' AS onsite
        FROM (SELECT lower(btrim(CASE WHEN enrichment.vacancy_id IS NOT NULL THEN coalesce(v.location,card.advertised_location) WHEN v.source_namespace='linkedin' THEN card.advertised_location ELSE v.location END)) AS value) location
      ) labels)
         END AS working_arrangement,
         enrichment.availability_status, enrichment.acquired_at, coalesce(enrichment.description_source,si.input_version) AS description_source,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN (SELECT CASE
      WHEN length(value) <= 255 AND
        value !~ '\m(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\M' AND
        label ~ '^([[:alpha:]. -]+,\s*)?(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)(\s*(/|,|&|and)\s*(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)){0,4}$' AND value ~ '\m(germany|deutschland|berlin|munich|münchen|hamburg)\M' AND NOT (value ~ '\m(austria|österreich|vienna|wien|graz)\M') AND NOT (value ~ '\m(france|paris)\M') THEN 'GERMANY'
      WHEN length(value) <= 255 AND
        value !~ '\m(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\M' AND
        label ~ '^([[:alpha:]. -]+,\s*)?(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)(\s*(/|,|&|and)\s*(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)){0,4}$' AND value ~ '\m(austria|österreich|vienna|wien|graz)\M' AND NOT (value ~ '\m(germany|deutschland|berlin|munich|münchen|hamburg)\M') AND NOT (value ~ '\m(france|paris)\M') THEN 'AUSTRIA'
      WHEN value ~ '^(remote[- ]*europe|europe(an)?( union)?[ ,()-]+remote[)]?|remote[ ,()-]+(europe|european union)[)]?)$' THEN 'REMOTE_EUROPE'
      WHEN value IN ('remote worldwide','worldwide','remote anywhere') THEN 'REMOTE_WORLDWIDE'
      ELSE 'UNKNOWN' END
      FROM (SELECT lower(btrim(normalize(coalesce(v.location, card.advertised_location), NFC))) AS value, btrim(regexp_replace(replace(replace(regexp_replace(lower(btrim(normalize(coalesce(v.location, card.advertised_location), NFC))),
        '\m(remote|hybrid|on-site|onsite|only)\M', '', 'g'), '(', ' '), ')', ' '),
        '^[-, ]+|[-, ]+$', '', 'g')) AS label) role_location)
              WHEN v.source_namespace = 'linkedin' THEN coalesce(card.parsed_direction, card.advertised_direction, 'UNKNOWN')
              ELSE (SELECT CASE
      WHEN length(value) <= 255 AND
        value !~ '\m(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\M' AND
        label ~ '^([[:alpha:]. -]+,\s*)?(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)(\s*(/|,|&|and)\s*(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)){0,4}$' AND value ~ '\m(germany|deutschland|berlin|munich|münchen|hamburg)\M' AND NOT (value ~ '\m(austria|österreich|vienna|wien|graz)\M') AND NOT (value ~ '\m(france|paris)\M') THEN 'GERMANY'
      WHEN length(value) <= 255 AND
        value !~ '\m(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\M' AND
        label ~ '^([[:alpha:]. -]+,\s*)?(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)(\s*(/|,|&|and)\s*(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)){0,4}$' AND value ~ '\m(austria|österreich|vienna|wien|graz)\M' AND NOT (value ~ '\m(germany|deutschland|berlin|munich|münchen|hamburg)\M') AND NOT (value ~ '\m(france|paris)\M') THEN 'AUSTRIA'
      WHEN value ~ '^(remote[- ]*europe|europe(an)?( union)?[ ,()-]+remote[)]?|remote[ ,()-]+(europe|european union)[)]?)$' THEN 'REMOTE_EUROPE'
      WHEN value IN ('remote worldwide','worldwide','remote anywhere') THEN 'REMOTE_WORLDWIDE'
      ELSE 'UNKNOWN' END
      FROM (SELECT lower(btrim(normalize(v.location, NFC))) AS value, btrim(regexp_replace(replace(replace(regexp_replace(lower(btrim(normalize(v.location, NFC))),
        '\m(remote|hybrid|on-site|onsite|only)\M', '', 'g'), '(', ' '), ')', ' '),
        '^[-, ]+|[-, ]+$', '', 'g')) AS label) role_location) END AS advertised_direction,
         f.id AS feedback_id, f.owner_decision, f.owner_reason, f.evaluation_id AS feedback_evaluation_id,
         f.context_hash AS feedback_context_hash, f.context_version AS feedback_context_version,
         CASE WHEN i.vacancy_id IS NULL THEN 'INPUT_REFRESH_REQUIRED'
              WHEN e.id IS NOT NULL THEN 'CURRENT'
              WHEN EXISTS (SELECT 1 FROM public.vacancy_evaluations history
                WHERE history.vacancy_id = v.id AND history.profile_id = p_profile) THEN 'STALE'
              ELSE 'NOT_EVALUATED' END AS evaluation_state
  FROM public.vacancies v JOIN public.employers em ON em.id = v.employer_id
  LEFT JOIN public.vacancy_date_facts dates ON dates.vacancy_id=v.id
  JOIN LATERAL (
    SELECT si.id, si.source_namespace, si.input_version, si.listing_id, si.fetched_at, si.original_url FROM public.vacancy_sources vs JOIN public.source_items si ON si.id = vs.source_item_id
    WHERE vs.vacancy_id = v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
    ORDER BY si.id DESC LIMIT 1
  ) si ON TRUE
  LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id = v.id AND i.source_item_id = si.id
  LEFT JOIN LATERAL (
    SELECT e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
           e.vacancy_revision, e.country_eligibility, e.country_evidence FROM public.vacancy_evaluations e JOIN profile p
      ON p.profile_version = e.profile_version AND p.criteria_hash = e.criteria_hash
    WHERE e.vacancy_id = v.id AND e.source_item_id = si.id AND e.vacancy_revision = i.input_fingerprint
      AND e.profile_id = p_profile AND e.policy_version = CASE WHEN v.source_namespace = 'linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END
      AND e.country_evidence_policy = CASE WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    ORDER BY e.evaluated_at DESC, e.id DESC LIMIT 1
  ) e ON TRUE
  LEFT JOIN public.linkedin_enrichment_work work ON work.vacancy_id = v.id
  LEFT JOIN public.linkedin_enrichment_evidence enrichment ON enrichment.vacancy_id = v.id AND enrichment.source_item_id = si.id
  LEFT JOIN public.vacancy_candidate_assessments candidate ON candidate.source_item_id = si.id
    AND candidate.policy_version = 'java-backend-candidate-v3'
  LEFT JOIN LATERAL (
    SELECT card.advertised_employer, card.advertised_title,
           coalesce(card.advertised_location, card.direction_evidence) AS advertised_location,
           card.parsed_direction, card.advertised_direction FROM public.vacancy_sources vs JOIN public.source_items observation ON observation.id = vs.source_item_id
    JOIN public.gmail_alert_cards card ON card.source_item_id = observation.id
    WHERE vs.vacancy_id = v.id AND observation.listing_id = si.listing_id
      AND ((si.input_version = 'linkedin-alert-v1' AND observation.id = si.id)
        OR (si.input_version = 'linkedin-posting-content-v1' AND observation.fetched_at <= si.fetched_at))
    ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1
  ) card ON TRUE
  LEFT JOIN LATERAL (
    SELECT id, owner_decision, owner_reason, evaluation_id, context_hash, context_version FROM public.review_feedback f
    WHERE vacancy_id = v.id AND profile_id = p_profile AND (f.owner_subject = p_namespace OR (f.context_version IS NULL AND f.owner_subject IS NULL
      AND EXISTS(SELECT FROM public.agent_accounts a WHERE a.role='OWNER' AND a.feedback_namespace=p_namespace))) ORDER BY id DESC LIMIT 1
  ) f ON TRUE
  WHERE ((v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1'))
     OR (v.source_namespace = 'himalayas' AND si.input_version = 'himalayas-search-v1')
     OR (v.source_namespace LIKE 'greenhouse:%' AND si.input_version = 'greenhouse-board-v1')
     OR (v.source_namespace LIKE 'lever:%' AND si.input_version = 'lever-postings-v1'))
), dated AS (
  SELECT *, CASE WHEN date_facts->'publication'->>'kind' IN ('TIMESTAMP','DATE_ONLY')
      AND NOT coalesce((date_facts->>'publicationDisagreement')::boolean,false)
      AND NOT coalesce((date_facts->>'evidenceLimitReached')::boolean,false)
      AND date_facts->'publication'->>'value' ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}($|T)'
      AND left(date_facts->'publication'->>'value',4)<>'0000'
      THEN left(date_facts->'publication'->>'value',10)::date END AS publication_day,
    (date_facts->>'firstStoredAt')::timestamptz AS first_stored_at
  FROM observed
), classified AS (
  SELECT *, (id IS NOT NULL AND decision IN ('SUITABLE','NEEDS_REVIEW')
      AND role_classification IN ('PREFERRED','RESERVE') AND country_eligibility = 'CONFIRMED'
      AND (expires_at IS NULL OR expires_at > statement_timestamp())) AS recommended
  FROM dated
), filtered AS MATERIALIZED (
  SELECT * FROM classified
  WHERE (true)
    AND owner_decision IS DISTINCT FROM 'NOT_INTERESTED'
    AND (expires_at IS NULL OR expires_at > statement_timestamp())
)
SELECT jsonb_build_object(
 'vacancyId',f.vacancy_id,'title',left(coalesce(f.advertised_title,f.title),240),
 'employer',left(coalesce(f.advertised_employer,nullif(f.employer,'Employer unknown')),160),
 'url',left(f.original_url,2048),'location',left(coalesce(f.advertised_location,f.location),240),
 'arrangement',f.working_arrangement,'source',f.channel,'evaluationState',f.evaluation_state,
 'decision',f.owner_decision,'reason',f.owner_reason,'assessment',f.decision,
 'countryEvidence',left(f.country_evidence,300),'countryEligibility',f.country_eligibility,
 'reasons',(SELECT jsonb_agg(left(x,80)) FROM (SELECT jsonb_array_elements_text(f.reasons::jsonb) x LIMIT 6) q),
 'unknowns',(SELECT jsonb_agg(left(x,80)) FROM (SELECT jsonb_array_elements_text(f.unknowns::jsonb) x LIMIT 6) q),'description',left(f.description_excerpt,1400),
 'descriptionSource',left(f.description_source,120),'availability',f.availability_status,
 'dateFacts',f.date_facts - 'publicationEvidence','contextHash',rc.context_hash,'reviewContext',rc.review_context,
 'earlierDecisionContext',f.feedback_id IS NOT NULL AND
   (f.feedback_context_hash IS DISTINCT FROM rc.context_hash OR f.feedback_context_version IS NULL))
FROM filtered f
LEFT JOIN LATERAL (
SELECT state.*, snapshot.context AS review_context,
       encode(sha256(convert_to(snapshot.context::text,'UTF8')),'hex') AS context_hash
FROM (
 SELECT v.id AS vacancy_id, si.id AS source_item_id, cp.profile_version, cp.criteria_hash,
        e.id AS evaluation_id, e.vacancy_revision, e.policy_version, e.country_evidence_policy,
        i.input_fingerprint,
        CASE WHEN i.vacancy_id IS NULL THEN 'INPUT_REFRESH_REQUIRED'
             WHEN e.id IS NOT NULL THEN 'CURRENT'
             WHEN EXISTS(SELECT FROM public.vacancy_evaluations h WHERE h.vacancy_id=v.id AND h.profile_id=p_profile)
                 THEN 'STALE' ELSE 'NOT_EVALUATED' END AS evaluation_state,
        v.source_namespace, si.input_version, v.content_digest,
        encode(sha256(convert_to(jsonb_build_array(v.title,v.location,card.source_item_id,
            card.advertised_title,card.advertised_employer,card.advertised_location,
            card.direction_evidence,card.parsed_direction,card.advertised_direction,dates.facts)::text,'UTF8')),'hex') AS display_hash
 FROM public.vacancies v
 LEFT JOIN public.vacancy_date_facts dates ON dates.vacancy_id=v.id
 JOIN LATERAL (
   SELECT si.id,si.input_version,si.listing_id,si.fetched_at FROM public.vacancy_sources vs
   JOIN public.source_items si ON si.id=vs.source_item_id
   WHERE vs.vacancy_id=v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
   ORDER BY si.id DESC LIMIT 1
 ) si ON TRUE
 LEFT JOIN LATERAL (SELECT profile_version,criteria_hash FROM public.evaluation_profiles WHERE profile_id=p_profile
   ORDER BY first_seen_at DESC,profile_version DESC LIMIT 1) cp ON TRUE
 LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=v.id AND i.source_item_id=si.id
 LEFT JOIN LATERAL (
   SELECT e.id,e.vacancy_revision,e.policy_version,e.country_evidence_policy FROM public.vacancy_evaluations e
   WHERE e.vacancy_id=v.id AND e.source_item_id=si.id AND e.vacancy_revision=i.input_fingerprint
     AND e.profile_id=p_profile AND e.profile_version=cp.profile_version AND e.criteria_hash=cp.criteria_hash
     AND e.policy_version=CASE WHEN v.source_namespace='linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END
     AND e.country_evidence_policy=CASE WHEN v.source_namespace='linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
   ORDER BY e.evaluated_at DESC,e.id DESC LIMIT 1
 ) e ON TRUE
 LEFT JOIN LATERAL (
   SELECT card.source_item_id,card.advertised_title,card.advertised_employer,card.advertised_location,
          card.direction_evidence,card.parsed_direction,card.advertised_direction FROM public.vacancy_sources vs JOIN public.source_items observation ON observation.id=vs.source_item_id
   JOIN public.gmail_alert_cards card ON card.source_item_id=observation.id
   WHERE vs.vacancy_id=v.id AND observation.listing_id=si.listing_id
     AND ((si.input_version='linkedin-alert-v1' AND observation.id=si.id)
       OR(si.input_version='linkedin-posting-content-v1' AND observation.fetched_at<=si.fetched_at))
   ORDER BY observation.fetched_at DESC,observation.id DESC LIMIT 1
 ) card ON TRUE
 WHERE v.id=f.vacancy_id AND ((v.source_namespace='linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1'))
   OR(v.source_namespace='himalayas' AND si.input_version='himalayas-search-v1')
   OR(v.source_namespace LIKE 'greenhouse:%' AND si.input_version='greenhouse-board-v1')
   OR(v.source_namespace LIKE 'lever:%' AND si.input_version='lever-postings-v1'))
) state
CROSS JOIN LATERAL (SELECT jsonb_build_object('version','review-v1','owner',CAST(p_namespace AS text),'profile',CAST(p_profile AS text),
 'vacancy',state.vacancy_id,'source',state.source_item_id,'namespace',state.source_namespace,
 'inputVersion',state.input_version,'contentDigest',state.content_digest,'profileVersion',state.profile_version,
 'criteriaHash',state.criteria_hash,'evaluation',state.evaluation_id,'revision',state.vacancy_revision,
 'evaluationState',state.evaluation_state,'inputFingerprint',state.input_fingerprint,'displayHash',state.display_hash,
 'policyVersion',state.policy_version,'countryPolicy',state.country_evidence_policy) AS context) snapshot
) rc ON true
WHERE f.vacancy_id <= p_ceiling AND (p_before IS NULL OR f.vacancy_id < p_before)
 AND (p_exact IS NULL OR f.vacancy_id = p_exact)
ORDER BY f.vacancy_id DESC LIMIT 1
$card$;
REVOKE ALL ON FUNCTION public.telegram_browse_card(text,text,bigint,bigint,bigint) FROM PUBLIC;

CREATE TABLE public.telegram_browse_navigation (
 account_id uuid PRIMARY KEY REFERENCES public.agent_accounts(id),
 profile_id text CHECK (profile_id IN ('alex-de','alex-at')),
 generation uuid NOT NULL DEFAULT gen_random_uuid(),
 view text NOT NULL DEFAULT 'MENU' CHECK (view IN ('MENU','PROFILES','HELP','CARD','EMPTY','END','ERROR')),
 ceiling bigint NOT NULL DEFAULT 0 CHECK (ceiling >= 0),
 vacancy_id bigint REFERENCES public.vacancies(id),
 context_hash text,
 expanded boolean NOT NULL DEFAULT false,
 message_id bigint CHECK (message_id > 0),
 bot_id text NOT NULL CHECK (bot_id ~ '^[1-9][0-9]{0,18}$'),
 chat_id bigint NOT NULL CHECK (chat_id > 0),
 CHECK ((vacancy_id IS NULL AND context_hash IS NULL) OR
        (vacancy_id IS NOT NULL AND context_hash IS NOT NULL))
);
CREATE TABLE public.telegram_browse_actions (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 account_id uuid NOT NULL REFERENCES public.agent_accounts(id),
 generation uuid NOT NULL, chat_id bigint NOT NULL CHECK (chat_id > 0),
 profile_id text CHECK (profile_id IN ('alex-de','alex-at')),
 action text NOT NULL CHECK (action IN ('MENU','SHOW','PROFILES','HELP','DETAILS','COLLAPSE','NEXT',
   'PROFILE_DE','PROFILE_AT','LANG_EN','LANG_DE','LANG_RU')),
 expires_at timestamptz NOT NULL,
 UNIQUE(account_id,generation,action)
);
CREATE TABLE public.telegram_browse_receipts (
 bot_id text NOT NULL, update_id bigint NOT NULL CHECK (update_id >= 0),
 account_id uuid NOT NULL REFERENCES public.agent_accounts(id),
 fingerprint bytea NOT NULL CHECK (octet_length(fingerprint)=32),
 received_at timestamptz NOT NULL,
 generation uuid NOT NULL,
 screen jsonb NOT NULL CHECK (jsonb_typeof(screen)='object' AND octet_length(screen::text)<=32000),
 message_id bigint CHECK (message_id > 0),
 state text NOT NULL DEFAULT 'PENDING' CHECK (state IN ('PENDING','SENDING','SENT','UNCERTAIN','FAILED_PERMANENT')),
 attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3),
 claim uuid,
 PRIMARY KEY(bot_id,update_id),
 CHECK ((state='PENDING' AND claim IS NULL) OR (state IN ('SENDING','SENT','UNCERTAIN','FAILED_PERMANENT')))
);

CREATE FUNCTION public.telegram_browse_fingerprint(p jsonb) RETURNS bytea
LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_keys text[];
BEGIN
 IF p IS NULL OR jsonb_typeof(p)<>'object' THEN RETURN NULL; END IF;
 IF EXISTS(SELECT FROM jsonb_each(p) e WHERE e.value='null'::jsonb) THEN RETURN NULL; END IF;
 SELECT array_agg(k ORDER BY k) INTO v_keys FROM jsonb_object_keys(p) k;
 IF v_keys IS DISTINCT FROM (CASE WHEN p->>'kind'='CALLBACK' THEN
   ARRAY['action','bot_id','callback_id','kind','message_id','private_chat_id','received_at','update_id','user_id','v']
   ELSE ARRAY['bot_id','kind','message_date','private_chat_id','received_at','update_id','user_id','v'] END)
 THEN RETURN NULL; END IF;
 IF p->'v' IS DISTINCT FROM '2'::jsonb OR p->>'kind' NOT IN ('MENU','HELP','CALLBACK')
 OR jsonb_typeof(p->'bot_id')<>'string' OR p->>'bot_id' !~ '^[1-9][0-9]{0,18}$'
 OR (p->>'bot_id')::bigint<=0 THEN RETURN NULL; END IF;
 IF jsonb_typeof(p->'update_id')<>'number' OR p->>'update_id' !~ '^[0-9]+$'
 OR (p->>'update_id')::bigint<0 OR jsonb_typeof(p->'user_id')<>'number'
 OR p->>'user_id' !~ '^[1-9][0-9]*$' OR (p->>'user_id')::bigint<=0
 OR p->'user_id' IS DISTINCT FROM p->'private_chat_id'
 OR jsonb_typeof(p->'received_at')<>'number' OR p->>'received_at' !~ '^[1-9][0-9]*$'
 OR (p->>'received_at')::bigint NOT BETWEEN 1 AND 253402300799 THEN RETURN NULL; END IF;
 IF p->>'kind'='CALLBACK' THEN
   IF jsonb_typeof(p->'action')<>'string' OR p->>'action' !~ '^c:[0-9a-f]{32}$'
   OR jsonb_typeof(p->'callback_id')<>'string' OR p->>'callback_id' !~ '^[A-Za-z0-9_-]{1,128}$'
   OR jsonb_typeof(p->'message_id')<>'number' OR p->>'message_id' !~ '^[1-9][0-9]*$'
   OR (p->>'message_id')::bigint<=0 THEN RETURN NULL; END IF;
 ELSE
   IF jsonb_typeof(p->'message_date')<>'number' OR p->>'message_date' !~ '^[1-9][0-9]*$'
   OR (p->>'message_date')::bigint NOT BETWEEN 1 AND 253402300799 THEN RETURN NULL; END IF;
 END IF;
 -- Delivery time is assigned by ingress; retries never change command identity or button TTL.
 RETURN sha256(convert_to((p-'received_at')::text,'UTF8'));
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN RETURN NULL;
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_fingerprint(jsonb) FROM PUBLIC;

CREATE FUNCTION public.telegram_browse_actor(p jsonb) RETURNS uuid
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
 SELECT a.id FROM public.agent_accounts a JOIN public.account_external_identities i ON i.account_id=a.id
 WHERE a.state='ACTIVE' AND i.state='ACTIVE' AND i.provider='TELEGRAM'
 AND i.issuer=p->>'bot_id' AND i.telegram_user_id=(p->>'user_id')::bigint
 AND i.private_chat_id=(p->>'private_chat_id')::bigint
 AND EXISTS(SELECT FROM public.account_profile_grants g WHERE g.account_id=a.id
   AND g.can_browse AND g.revoked_at IS NULL AND (g.expires_at IS NULL OR g.expires_at>statement_timestamp()))
$$;
REVOKE ALL ON FUNCTION public.telegram_browse_actor(jsonb) FROM PUBLIC;

CREATE FUNCTION public.telegram_browse_process(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fp bytea; v_account uuid; v_nav public.telegram_browse_navigation%ROWTYPE;
 v_old public.telegram_browse_receipts%ROWTYPE; v_action public.telegram_browse_actions%ROWTYPE;
 v_profiles jsonb; v_locale text; v_namespace text; v_card jsonb; v_screen jsonb;
 v_actions jsonb; v_key text; v_generation uuid; v_now timestamptz:=statement_timestamp();
BEGIN
 v_fp:=public.telegram_browse_fingerprint(p);
 IF v_fp IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended((p->>'bot_id')||':'||(p->>'update_id'),39));
 SELECT * INTO v_old FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id'
 AND update_id=(p->>'update_id')::bigint;
 IF FOUND THEN RETURN jsonb_build_object('outcome',CASE WHEN v_old.fingerprint=v_fp THEN 'REPLAY' ELSE 'CONFLICT' END); END IF;
 IF to_timestamp((p->>'received_at')::bigint)>v_now+interval '60 seconds'
 OR to_timestamp((p->>'received_at')::bigint)<v_now-interval '300 seconds'
 OR (p->>'kind'<>'CALLBACK' AND (to_timestamp((p->>'message_date')::bigint)<v_now-interval '300 seconds'
 OR to_timestamp((p->>'message_date')::bigint)>v_now+interval '60 seconds'))
 THEN RETURN jsonb_build_object('outcome','EXPIRED'); END IF;
 v_account:=public.telegram_browse_actor(p);
 IF v_account IS NULL THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
 SELECT ui_locale,feedback_namespace INTO v_locale,v_namespace FROM public.agent_accounts WHERE id=v_account FOR UPDATE;
 -- Re-resolve after taking the account lock used by suspension/revocation.
 IF public.telegram_browse_actor(p) IS DISTINCT FROM v_account THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
 SELECT jsonb_agg(g.profile_id ORDER BY g.profile_id) INTO v_profiles FROM public.account_profile_grants g
 WHERE g.account_id=v_account AND g.can_browse AND g.revoked_at IS NULL
 AND (g.expires_at IS NULL OR g.expires_at>v_now);
 INSERT INTO public.telegram_browse_navigation(account_id,bot_id,chat_id)
 VALUES(v_account,p->>'bot_id',(p->>'private_chat_id')::bigint) ON CONFLICT DO NOTHING;
 SELECT * INTO v_nav FROM public.telegram_browse_navigation WHERE account_id=v_account FOR UPDATE;
 v_key:=p->>'kind';
 IF v_key='CALLBACK' THEN
   SELECT * INTO v_action FROM public.telegram_browse_actions WHERE id=substring(p->>'action' FROM 3)::uuid;
   IF NOT FOUND OR v_action.account_id<>v_account OR v_action.generation<>v_nav.generation
   OR v_action.chat_id<>(p->>'private_chat_id')::bigint OR v_action.expires_at<=v_now
   OR v_nav.message_id IS DISTINCT FROM (p->>'message_id')::bigint
   OR v_nav.bot_id<>p->>'bot_id' OR v_action.profile_id IS DISTINCT FROM v_nav.profile_id
   THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
   IF EXISTS(SELECT FROM public.telegram_browse_receipts WHERE account_id=v_account AND state IN ('PENDING','SENDING'))
   THEN RETURN jsonb_build_object('outcome','BUSY'); END IF;
   IF v_nav.profile_id IS NOT NULL AND NOT v_profiles ? v_nav.profile_id
   THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   v_key:=v_action.action;
 ELSE
   -- /start and /help are explicit recovery: one new message, no replay of uncertain delivery.
   UPDATE public.telegram_browse_receipts SET state=CASE WHEN state='SENDING' THEN 'UNCERTAIN' ELSE 'FAILED_PERMANENT' END
   WHERE account_id=v_account AND state IN ('PENDING','SENDING');
   v_nav.message_id:=NULL;
 END IF;
 IF v_nav.profile_id IS NULL OR NOT v_profiles ? v_nav.profile_id THEN
   v_nav.profile_id:=CASE WHEN v_profiles ? 'alex-de' THEN 'alex-de' ELSE v_profiles->>0 END;
 END IF;
 IF v_key IN ('PROFILE_DE','PROFILE_AT') THEN
   v_nav.profile_id:=CASE WHEN v_key='PROFILE_DE' THEN 'alex-de' ELSE 'alex-at' END;
   IF NOT v_profiles ? v_nav.profile_id THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   v_key:='MENU';
 END IF;
 IF v_key LIKE 'LANG_%' THEN
   v_locale:=lower(right(v_key,2));
   UPDATE public.agent_accounts SET ui_locale=v_locale WHERE id=v_account;
   v_key:='HELP';
 END IF;
 IF v_key IN ('MENU','HELP','PROFILES') THEN
   v_nav.view:=v_key; v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
 ELSIF v_key IN ('SHOW','NEXT','DETAILS','COLLAPSE') THEN
   IF v_key='SHOW' THEN SELECT coalesce(max(id),0) INTO v_nav.ceiling FROM public.vacancies; END IF;
   v_card:=public.telegram_browse_card(v_nav.profile_id,v_namespace,v_nav.ceiling,
     CASE WHEN v_key='NEXT' THEN v_nav.vacancy_id ELSE NULL END,
     CASE WHEN v_key IN ('DETAILS','COLLAPSE') THEN v_nav.vacancy_id ELSE NULL END);
   IF v_key IN ('DETAILS','COLLAPSE') AND (v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM v_nav.context_hash)
   THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
   IF v_card IS NULL THEN
     v_nav.view:=CASE WHEN v_key='SHOW' THEN 'EMPTY' ELSE 'END' END;
     v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSE
     v_nav.view:='CARD'; v_nav.vacancy_id:=(v_card->>'vacancyId')::bigint;
     v_nav.context_hash:=v_card->>'contextHash'; v_nav.expanded:=v_key='DETAILS';
   END IF;
 ELSE RETURN jsonb_build_object('outcome','INVALID'); END IF;
 v_generation:=gen_random_uuid();
 DELETE FROM public.telegram_browse_actions WHERE account_id=v_account;
 FOREACH v_key IN ARRAY CASE WHEN v_nav.view='CARD' THEN
   ARRAY[CASE WHEN v_nav.expanded THEN 'COLLAPSE' ELSE 'DETAILS' END,'NEXT']
   WHEN v_nav.view='PROFILES' THEN ARRAY['PROFILE_DE','PROFILE_AT','MENU']
   WHEN v_nav.view='HELP' THEN ARRAY['LANG_EN','LANG_DE','LANG_RU','MENU']
   ELSE ARRAY['SHOW','PROFILES','HELP','MENU'] END
 LOOP
   IF (v_key='PROFILE_DE' AND NOT v_profiles ? 'alex-de') OR (v_key='PROFILE_AT' AND NOT v_profiles ? 'alex-at') THEN CONTINUE; END IF;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(v_account,v_generation,(p->>'private_chat_id')::bigint,v_nav.profile_id,v_key,v_now+interval '24 hours');
 END LOOP;
 SELECT jsonb_object_agg(action,'c:'||replace(id::text,'-','')) INTO v_actions
 FROM public.telegram_browse_actions WHERE account_id=v_account;
 v_screen:=jsonb_build_object('view',v_nav.view,'locale',v_locale,'profile',v_nav.profile_id,
   'profiles',v_profiles,'card',v_card,'expanded',v_nav.expanded,'actions',v_actions);
 IF octet_length(v_screen::text)>32000 THEN
   -- Explicit bounded error; never retry the oversized projection or pretend it was delivered.
   v_nav.view:='ERROR'; v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   DELETE FROM public.telegram_browse_actions WHERE account_id=v_account;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(v_account,v_generation,(p->>'private_chat_id')::bigint,v_nav.profile_id,'MENU',v_now+interval '24 hours');
   SELECT jsonb_build_object('MENU','c:'||replace(id::text,'-','')) INTO v_actions
   FROM public.telegram_browse_actions WHERE account_id=v_account;
   v_screen:=jsonb_build_object('view','ERROR','locale',v_locale,'profile',v_nav.profile_id,
     'profiles',v_profiles,'card',jsonb_build_object('url',v_card->>'url'),'expanded',false,'actions',v_actions);
 END IF;
 UPDATE public.telegram_browse_navigation SET profile_id=v_nav.profile_id,generation=v_generation,
   view=v_nav.view,ceiling=v_nav.ceiling,vacancy_id=v_nav.vacancy_id,context_hash=v_nav.context_hash,
   expanded=v_nav.expanded,message_id=v_nav.message_id,bot_id=p->>'bot_id',chat_id=(p->>'private_chat_id')::bigint
 WHERE account_id=v_account;
 INSERT INTO public.telegram_browse_receipts(bot_id,update_id,account_id,fingerprint,received_at,generation,screen,message_id)
 VALUES(p->>'bot_id',(p->>'update_id')::bigint,v_account,v_fp,to_timestamp((p->>'received_at')::bigint),v_generation,v_screen,v_nav.message_id);
 RETURN jsonb_build_object('outcome','OK');
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_process(jsonb) FROM PUBLIC;

CREATE FUNCTION public.telegram_browse_reconcile(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; f bytea:=public.telegram_browse_fingerprint(p);
BEGIN
 IF f IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 SELECT * INTO r FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','NOT_FOUND'); END IF;
 IF r.fingerprint<>f THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 RETURN jsonb_build_object('outcome','FOUND','state',r.state);
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_reconcile(jsonb) FROM PUBLIC;

CREATE FUNCTION public.telegram_browse_claim(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; a uuid; n public.telegram_browse_navigation%ROWTYPE;
 f bytea:=public.telegram_browse_fingerprint(p); v_card jsonb; v_namespace text;
BEGIN
 IF f IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 SELECT account_id INTO a FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','NOT_FOUND'); END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=a FOR UPDATE;
 SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=a FOR UPDATE;
 SELECT * INTO r FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint FOR UPDATE;
 IF r.fingerprint<>f THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 IF r.state='SENDING' THEN
   UPDATE public.telegram_browse_receipts SET state='UNCERTAIN' WHERE bot_id=r.bot_id AND update_id=r.update_id;
   RETURN jsonb_build_object('outcome','UNCERTAIN');
 END IF;
 IF r.state<>'PENDING' THEN RETURN jsonb_build_object('outcome',r.state); END IF;
 IF public.telegram_browse_actor(p) IS DISTINCT FROM a OR n.generation<>r.generation
 OR NOT EXISTS(SELECT FROM public.account_profile_grants g WHERE g.account_id=a AND g.profile_id=n.profile_id
 AND g.can_browse AND g.revoked_at IS NULL AND (g.expires_at IS NULL OR g.expires_at>statement_timestamp()))
 OR r.received_at<statement_timestamp()-interval '300 seconds' THEN
   UPDATE public.telegram_browse_receipts SET state='FAILED_PERMANENT' WHERE bot_id=r.bot_id AND update_id=r.update_id;
   RETURN jsonb_build_object('outcome','SILENT');
 END IF;
 IF n.vacancy_id IS NOT NULL THEN
   SELECT feedback_namespace INTO v_namespace FROM public.agent_accounts WHERE id=a;
   v_card:=public.telegram_browse_card(n.profile_id,v_namespace,n.ceiling,NULL,n.vacancy_id);
   IF v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM n.context_hash
     OR v_card->'decision' IS DISTINCT FROM r.screen->'card'->'decision' THEN
     UPDATE public.telegram_browse_receipts SET state='FAILED_PERMANENT' WHERE bot_id=r.bot_id AND update_id=r.update_id;
     RETURN jsonb_build_object('outcome','STALE');
   END IF;
 END IF;
 IF r.attempts>=3 THEN RETURN jsonb_build_object('outcome','FAILED_PERMANENT'); END IF;
 r.claim:=gen_random_uuid();
 UPDATE public.telegram_browse_receipts SET state='SENDING',attempts=attempts+1,claim=r.claim WHERE bot_id=r.bot_id AND update_id=r.update_id;
 RETURN jsonb_build_object('outcome','OK','claim',r.claim,'screen',r.screen,'message_id',r.message_id);
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_claim(jsonb) FROM PUBLIC;

CREATE FUNCTION public.telegram_browse_complete(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; a uuid; v_request jsonb:=p-'claim'-'result'-'delivered_message_id';
 f bytea:=public.telegram_browse_fingerprint(v_request); v_state text; v_message bigint;
BEGIN
 IF f IS NULL OR p->>'result' IS NULL OR p->>'result' NOT IN ('DELIVERED','PROVEN_NOT_DELIVERED','AMBIGUOUS','PERMANENT')
 OR p->>'claim' IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 IF p->>'result'='DELIVERED' THEN
   IF jsonb_typeof(p->'delivered_message_id')<>'number' OR p->>'delivered_message_id' !~ '^[1-9][0-9]*$'
   THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
   v_message:=(p->>'delivered_message_id')::bigint;
 END IF;
 SELECT account_id INTO a FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','NOT_FOUND'); END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=a FOR UPDATE;
 PERFORM 1 FROM public.telegram_browse_navigation WHERE account_id=a FOR UPDATE;
 SELECT * INTO r FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint FOR UPDATE;
 IF r.fingerprint<>f THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 IF r.state<>'SENDING' OR r.claim IS DISTINCT FROM (p->>'claim')::uuid THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
 IF p->>'result'='DELIVERED' AND r.message_id IS NOT NULL AND r.message_id<>v_message THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 v_state:=CASE p->>'result' WHEN 'DELIVERED' THEN 'SENT' WHEN 'AMBIGUOUS' THEN 'UNCERTAIN'
 WHEN 'PERMANENT' THEN 'FAILED_PERMANENT' ELSE CASE WHEN r.attempts<3 THEN 'PENDING' ELSE 'FAILED_PERMANENT' END END;
 UPDATE public.telegram_browse_receipts SET state=v_state,claim=CASE WHEN v_state='PENDING' THEN NULL ELSE claim END
 WHERE bot_id=r.bot_id AND update_id=r.update_id;
 IF v_state='SENT' THEN UPDATE public.telegram_browse_navigation SET message_id=v_message
   WHERE account_id=a AND generation=r.generation; END IF;
 RETURN jsonb_build_object('outcome',v_state);
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN RETURN jsonb_build_object('outcome','INVALID');
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_complete(jsonb) FROM PUBLIC;

-- Default grants may have been inherited from the batch/page migration owner.
DO $$ DECLARE r text; f regprocedure;
BEGIN
 FOREACH r IN ARRAY ARRAY['PUBLIC','job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker'] LOOP
   IF r='PUBLIC' OR EXISTS(SELECT FROM pg_roles WHERE rolname=r) THEN
     EXECUTE format('REVOKE ALL ON TABLE public.telegram_browse_navigation, public.telegram_browse_actions, public.telegram_browse_receipts FROM %s',CASE WHEN r='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r) END);
     FOR f IN SELECT p.oid::regprocedure FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
       WHERE n.nspname='public' AND p.proname LIKE 'telegram_browse_%'
     LOOP EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',f,CASE WHEN r='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r) END); END LOOP;
   END IF;
 END LOOP;
END $$;
