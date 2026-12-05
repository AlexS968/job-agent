-- One active ID-only snapshot per account. No time-based retention or list-size cap.
ALTER TABLE public.telegram_browse_navigation
 ADD COLUMN list_id uuid,
 ADD COLUMN list_profile text,
 ADD COLUMN list_mode text,
 ADD COLUMN list_total bigint NOT NULL DEFAULT 0,
 ADD COLUMN list_position bigint NOT NULL DEFAULT 0,
 ADD CONSTRAINT telegram_list_identity UNIQUE(account_id,list_id),
 ADD CONSTRAINT telegram_list_shape CHECK (
  (list_id IS NULL AND list_profile IS NULL AND list_mode IS NULL AND list_total=0 AND list_position=0)
  OR (list_id IS NOT NULL AND list_profile IS NOT NULL AND list_profile IN ('alex-de','alex-at')
   AND list_mode IS NOT NULL AND list_mode IN ('NORMAL','ASSESSMENT')
   AND list_total>=0 AND list_position BETWEEN 0 AND list_total));
CREATE TABLE public.telegram_browse_members (
 account_id uuid NOT NULL,
 list_id uuid NOT NULL,
 ordinal bigint NOT NULL CHECK(ordinal>0),
 -- A removed vacancy must not erase a captured position or change M.
 vacancy_id bigint NOT NULL CHECK(vacancy_id>0),
 PRIMARY KEY(account_id,ordinal),
 UNIQUE(account_id,vacancy_id),
 FOREIGN KEY(account_id,list_id) REFERENCES public.telegram_browse_navigation(account_id,list_id) ON DELETE CASCADE
);
REVOKE ALL ON public.telegram_browse_members FROM PUBLIC;
ALTER TABLE public.telegram_browse_navigation DROP CONSTRAINT telegram_browse_navigation_view_check;
ALTER TABLE public.telegram_browse_navigation ADD CONSTRAINT telegram_browse_navigation_view_check
 CHECK(view IN ('MENU','PROFILES','HELP','CARD','EMPTY','END','ERROR','REASONS','SAVE_PENDING','FAILED','STALE','DENIED','CONFLICT','DECISIONS','UNAVAILABLE'));

-- Shared V42 admission, with optional indexed restriction to one ID or the active snapshot.
CREATE FUNCTION public.telegram_selection(p_profile text,p_namespace text,p_vacancy bigint DEFAULT NULL,
 p_account uuid DEFAULT NULL,p_ignore_decision boolean DEFAULT false)
RETURNS TABLE(vacancy_id bigint,latest_decision text,list_mode text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $selection$
WITH requested AS MATERIALIZED (
 SELECT member.vacancy_id FROM public.telegram_browse_members member WHERE p_account IS NOT NULL AND member.account_id=p_account
 UNION ALL SELECT p_vacancy WHERE p_account IS NULL AND p_vacancy IS NOT NULL
 UNION ALL SELECT v.id FROM public.vacancies v WHERE p_account IS NULL AND p_vacancy IS NULL
), profile AS (
 SELECT profile_version,criteria_hash FROM public.evaluation_profiles WHERE profile_id=p_profile
 ORDER BY first_seen_at DESC,profile_version DESC LIMIT 1
), observed AS (
 SELECT v.id AS vacancy_id,si.source_namespace,e.id,e.decision,e.role_classification,e.country_eligibility,
  candidate.decision AS candidate_decision,work.status AS acquisition_status,work.reason AS acquisition_reason,
  enrichment.availability_status,f.owner_decision,
  coalesce(i.expires_at,CASE WHEN si.input_version='himalayas-search-v1' AND si.raw_payload->>'expiryDate' ~ '^[0-9]{1,12}$'
   THEN CASE WHEN (si.raw_payload->>'expiryDate')::bigint>0 THEN to_timestamp((si.raw_payload->>'expiryDate')::bigint) END END) AS expires_at,
  CASE WHEN v.source_namespace='himalayas' THEN public.himalayas_source_geography(si.raw_payload,
   CASE p_profile WHEN 'alex-de' THEN 'DE' WHEN 'alex-at' THEN 'AT' END) ELSE 'UNKNOWN' END AS source_geography
 FROM requested r JOIN public.vacancies v ON v.id=r.vacancy_id
 JOIN LATERAL (
  SELECT si.id,si.source_namespace,si.input_version,si.raw_payload FROM public.vacancy_sources vs
  JOIN public.source_items si ON si.id=vs.source_item_id
  WHERE vs.vacancy_id=v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
  ORDER BY si.id DESC LIMIT 1
 ) si ON true
 LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id=v.id AND i.source_item_id=si.id
 LEFT JOIN LATERAL (
  SELECT e.id,e.decision,e.role_classification,e.country_eligibility
  FROM public.vacancy_evaluations e JOIN profile p ON p.profile_version=e.profile_version AND p.criteria_hash=e.criteria_hash
  WHERE e.vacancy_id=v.id AND e.source_item_id=si.id AND e.vacancy_revision=i.input_fingerprint AND e.profile_id=p_profile
   AND e.policy_version=CASE WHEN v.source_namespace='himalayas' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END
   AND e.country_evidence_policy=CASE WHEN v.source_namespace='himalayas' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
  ORDER BY e.evaluated_at DESC,e.id DESC LIMIT 1
 ) e ON true
 LEFT JOIN public.linkedin_enrichment_work work ON work.vacancy_id=v.id
 LEFT JOIN public.linkedin_enrichment_evidence enrichment ON enrichment.vacancy_id=v.id AND enrichment.source_item_id=si.id
 LEFT JOIN public.vacancy_candidate_assessments candidate ON candidate.source_item_id=si.id
  AND candidate.policy_version=CASE WHEN v.source_namespace='himalayas' THEN 'himalayas-java-backend-v1' ELSE 'java-backend-candidate-v3' END
 LEFT JOIN LATERAL (
  SELECT owner_decision FROM public.review_feedback f
  WHERE f.vacancy_id=v.id AND f.profile_id=p_profile AND (f.owner_subject=p_namespace OR (f.context_version IS NULL AND f.owner_subject IS NULL
   AND EXISTS(SELECT FROM public.agent_accounts a WHERE a.role='OWNER' AND a.feedback_namespace=p_namespace)))
  ORDER BY f.id DESC LIMIT 1
 ) f ON true
 WHERE ((v.source_namespace='linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1'))
  OR (v.source_namespace='himalayas' AND si.input_version='himalayas-search-v1')
  OR (v.source_namespace LIKE 'greenhouse:%' AND si.input_version='greenhouse-board-v1')
  OR (v.source_namespace LIKE 'lever:%' AND si.input_version='lever-postings-v1'))
)
SELECT vacancy_id,owner_decision,CASE WHEN coalesce(id IS NOT NULL AND decision IN ('SUITABLE','NEEDS_REVIEW')
 AND role_classification IN ('PREFERRED','RESERVE') AND country_eligibility='CONFIRMED'
 AND (source_namespace<>'himalayas' OR source_geography='COMPATIBLE'),false) THEN 'NORMAL' ELSE 'ASSESSMENT' END
FROM observed WHERE public.telegram_new_arrival(vacancy_id)
      AND (p_ignore_decision OR owner_decision IS DISTINCT FROM 'NOT_INTERESTED')
      AND (expires_at IS NULL OR expires_at>statement_timestamp())
      AND availability_status IS DISTINCT FROM 'UNAVAILABLE'
      AND NOT coalesce(acquisition_status='UNAVAILABLE' AND acquisition_reason='PROVIDER_UNAVAILABLE',false)
      AND decision IS DISTINCT FROM 'EXCLUDED'
      AND country_eligibility IS DISTINCT FROM 'INCOMPATIBLE'
      AND candidate_decision IS DISTINCT FROM 'NOT_CANDIDATE'
      AND source_geography<>'INCOMPATIBLE'

$selection$;
REVOKE ALL ON FUNCTION public.telegram_selection(text,text,bigint,uuid,boolean) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.telegram_review_card(p_profile text,p_namespace text,p_ceiling bigint,
 p_before bigint DEFAULT NULL,p_exact bigint DEFAULT NULL,p_filter text DEFAULT 'NORMAL') RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $card$

WITH profile AS (
  SELECT profile_version, criteria_hash FROM public.evaluation_profiles WHERE profile_id = p_profile
  ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
), observed AS MATERIALIZED (
  SELECT v.id AS vacancy_id, v.title, em.name AS employer, si.id AS source_item_id,
         si.source_namespace, si.input_version, coalesce(i.original_url,si.original_url) AS original_url, i.application_url, coalesce(i.expires_at,
          CASE WHEN si.input_version='himalayas-search-v1' AND si.raw_payload->>'expiryDate' ~ '^[0-9]{1,12}$'
           THEN CASE WHEN (si.raw_payload->>'expiryDate')::bigint>0
            THEN to_timestamp((si.raw_payload->>'expiryDate')::bigint) END END) AS expires_at,
         i.input_fingerprint, v.location, dates.facts AS date_facts, facts.facts AS source_facts,
         CASE WHEN v.source_namespace = 'linkedin' THEN 'LINKEDIN'
              WHEN v.source_namespace = 'himalayas' THEN 'HIMALAYAS' ELSE 'CAREER_BOARDS' END AS channel,
         e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
         e.vacancy_revision, e.country_eligibility, e.country_evidence, candidate.decision AS candidate_decision,
         CASE WHEN v.source_namespace='himalayas' THEN public.himalayas_source_geography(si.raw_payload,
          CASE p_profile WHEN 'alex-de' THEN 'DE' WHEN 'alex-at' THEN 'AT' END) ELSE 'UNKNOWN' END AS source_geography,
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
    SELECT si.id, si.source_namespace, si.input_version, si.listing_id, si.fetched_at, si.original_url, si.raw_payload FROM public.vacancy_sources vs JOIN public.source_items si ON si.id = vs.source_item_id
    WHERE vs.vacancy_id = v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
    ORDER BY si.id DESC LIMIT 1
  ) si ON TRUE
  LEFT JOIN public.source_item_facts facts ON facts.source_item_id=si.id
  LEFT JOIN public.vacancy_evaluation_inputs i ON i.vacancy_id = v.id AND i.source_item_id = si.id
  LEFT JOIN LATERAL (
    SELECT e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
           e.vacancy_revision, e.country_eligibility, e.country_evidence FROM public.vacancy_evaluations e JOIN profile p
      ON p.profile_version = e.profile_version AND p.criteria_hash = e.criteria_hash
    WHERE e.vacancy_id = v.id AND e.source_item_id = si.id AND e.vacancy_revision = i.input_fingerprint
      AND e.profile_id = p_profile AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND public.telegram_new_arrival(v.id) THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END
      AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND public.telegram_new_arrival(v.id) THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    ORDER BY e.evaluated_at DESC, e.id DESC LIMIT 1
  ) e ON TRUE
  LEFT JOIN public.linkedin_enrichment_work work ON work.vacancy_id = v.id
  LEFT JOIN public.linkedin_enrichment_evidence enrichment ON enrichment.vacancy_id = v.id AND enrichment.source_item_id = si.id
  LEFT JOIN public.vacancy_candidate_assessments candidate ON candidate.source_item_id = si.id
    AND candidate.policy_version = CASE WHEN v.source_namespace='himalayas' AND public.telegram_new_arrival(v.id)
     THEN 'himalayas-java-backend-v1' ELSE 'java-backend-candidate-v3' END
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
  WHERE v.id<=p_ceiling AND (p_before IS NULL OR v.id<p_before) AND (p_exact IS NULL OR v.id=p_exact)
   AND ((v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1'))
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
  WHERE (p_filter IN ('ALL','INTERESTED','NEED_MORE_INFO','NOT_INTERESTED') OR EXISTS(
    SELECT FROM public.telegram_selection(p_profile,p_namespace,vacancy_id) admission WHERE admission.list_mode=p_filter))
    AND (p_filter IN ('ALL','ASSESSMENT') OR (p_filter='NORMAL' AND owner_decision IS DISTINCT FROM 'NOT_INTERESTED')
      OR owner_decision=p_filter)
    AND (p_exact IS NOT NULL OR expires_at IS NULL OR expires_at > statement_timestamp())
)
SELECT jsonb_build_object(
 'vacancyId',f.vacancy_id,'title',left(coalesce(f.advertised_title,f.title),240),
 'employer',left(coalesce(f.source_facts->>'employer',f.advertised_employer,nullif(nullif(f.employer,'Employer unknown'),'Employer not verified')),160),
 'url',left(f.original_url,2048),'location',left(coalesce(f.advertised_location,f.location),240),
 'arrangement',f.working_arrangement,'source',f.channel,'evaluationState',f.evaluation_state,
 'decision',f.owner_decision,'reason',f.owner_reason,'assessment',f.decision,
 'countryEvidence',left(f.country_evidence,300),'countryEligibility',f.country_eligibility,
 'reasons',(SELECT jsonb_agg(left(x,80)) FROM (SELECT jsonb_array_elements_text(f.reasons::jsonb) x LIMIT 6) q),
 'unknowns',(SELECT jsonb_agg(left(x,80)) FROM (SELECT jsonb_array_elements_text(f.unknowns::jsonb) x LIMIT 6) q),'description',left(f.description_excerpt,1400),
 'descriptionSource',left(f.description_source,120),'availability',f.availability_status,
 'sourceFacts',public.source_facts_projection(f.source_facts,p_exact IS NOT NULL),'dateFacts',f.date_facts - 'publicationEvidence','contextHash',rc.context_hash,'reviewContext',rc.review_context,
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
     AND e.policy_version=CASE WHEN v.source_namespace='himalayas' AND public.telegram_new_arrival(v.id) THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN 'rules-linkedin-location-v1' ELSE 'rules-v3' END
     AND e.country_evidence_policy=CASE WHEN v.source_namespace='himalayas' AND public.telegram_new_arrival(v.id) THEN 'country-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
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



-- Callers already hold the account/navigation lock; the snapshot is replaced atomically.
CREATE FUNCTION public.telegram_list_close(p_account uuid) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
BEGIN
 DELETE FROM public.telegram_browse_members WHERE account_id=p_account;
 UPDATE public.telegram_browse_navigation SET list_id=NULL,list_profile=NULL,list_mode=NULL,list_total=0,list_position=0
 WHERE account_id=p_account;
END $$;
REVOKE ALL ON FUNCTION public.telegram_list_close(uuid) FROM PUBLIC;

CREATE FUNCTION public.telegram_list_open(p_account uuid,p_profile text,p_namespace text,p_mode text) RETURNS void
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE token uuid:=gen_random_uuid();
BEGIN
 PERFORM public.telegram_list_close(p_account);
 UPDATE public.telegram_browse_navigation SET list_id=token,list_profile=p_profile,list_mode=p_mode WHERE account_id=p_account;
 WITH captured AS (
  INSERT INTO public.telegram_browse_members(account_id,list_id,ordinal,vacancy_id)
  SELECT p_account,token,row_number() OVER(ORDER BY a.vacancy_id DESC),a.vacancy_id
  FROM public.telegram_selection(p_profile,p_namespace) a WHERE a.list_mode=p_mode RETURNING ordinal
 ) UPDATE public.telegram_browse_navigation SET list_total=(SELECT count(*) FROM captured) WHERE account_id=p_account;
END $$;
REVOKE ALL ON FUNCTION public.telegram_list_open(uuid,text,text,text) FROM PUBLIC;

CREATE FUNCTION public.telegram_list_counters(p_account uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('session',n.list_id,'position',CASE WHEN n.vacancy_id IS NOT NULL THEN n.list_position END,
  'total',n.list_total,'undecided',(
   SELECT count(*) FROM public.telegram_selection(n.list_profile,a.feedback_namespace,NULL,p_account) s
   WHERE s.list_mode=n.list_mode AND s.latest_decision IS NULL))
 FROM public.telegram_browse_navigation n JOIN public.agent_accounts a ON a.id=n.account_id
 LEFT JOIN public.telegram_decision_requests q ON q.request_id=n.pending_request
 WHERE n.account_id=p_account AND n.list_id IS NOT NULL AND n.profile_id=n.list_profile AND n.decision_filter=n.list_mode
 AND n.view IN ('CARD','REASONS','SAVE_PENDING','STALE','UNAVAILABLE','EMPTY','END')
 AND (n.pending_request IS NULL OR q.display_snapshot->>'listId'=n.list_id::text)
 AND (n.vacancy_id IS NULL OR EXISTS(SELECT FROM public.telegram_browse_members member
   WHERE member.account_id=p_account AND member.list_id=n.list_id AND member.ordinal=n.list_position AND member.vacancy_id=n.vacancy_id))
$$;
REVOKE ALL ON FUNCTION public.telegram_list_counters(uuid) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.telegram_review_screen(p_account uuid,p_card jsonb,p_notice text DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE n public.telegram_browse_navigation%ROWTYPE; q public.telegram_decision_requests%ROWTYPE;
 keys text[]; k text; profiles jsonb; actions jsonb; locale text; result jsonb;
BEGIN
 SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=p_account;
 SELECT ui_locale INTO locale FROM public.agent_accounts WHERE id=p_account;
 SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=n.pending_request AND account_id=p_account;
 IF p_notice IS NULL AND q.state='SAVED' AND n.vacancy_id=q.vacancy_id THEN p_notice:='SAVED'; END IF;
 SELECT jsonb_agg(profile_id ORDER BY profile_id) INTO profiles FROM public.account_profile_grants
 WHERE account_id=p_account AND can_browse AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at>statement_timestamp());
 keys:=CASE n.view
 WHEN 'CARD' THEN ARRAY[CASE WHEN n.expanded THEN 'COLLAPSE' ELSE 'DETAILS' END,
  'CHOOSE_INTERESTED','CHOOSE_NOT_INTERESTED','CHOOSE_NEED_MORE_INFO','NEXT']
 WHEN 'REASONS' THEN CASE q.decision WHEN 'INTERESTED' THEN ARRAY['REASON_NULL','CANCEL']
  WHEN 'NOT_INTERESTED' THEN ARRAY['REASON_ROLE_MISMATCH','REASON_SENIORITY','REASON_LOCATION_OR_WORK_COUNTRY',
   'REASON_REMOTE_POLICY','REASON_SALARY','REASON_TECH_STACK','REASON_COMPANY_OR_BUSINESS_MODEL','REASON_OTHER','CANCEL']
  ELSE ARRAY['REASON_WORK_COUNTRY_UNCONFIRMED','REASON_SALARY_UNKNOWN','REASON_REMOTE_POLICY_UNKNOWN','REASON_ROLE_DETAILS_UNKNOWN','REASON_OTHER','CANCEL'] END
 WHEN 'UNAVAILABLE' THEN ARRAY['NEXT','MENU']
 WHEN 'SAVE_PENDING' THEN ARRAY['RETRY','CANCEL']
 WHEN 'FAILED' THEN ARRAY['RETRY','CANCEL','MENU']
 WHEN 'STALE' THEN ARRAY['REFRESH','CANCEL','MENU']
 WHEN 'DENIED' THEN ARRAY['CANCEL','MENU']
 WHEN 'CONFLICT' THEN ARRAY['CANCEL','MENU']
 WHEN 'DECISIONS' THEN ARRAY['FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','SHOW','ASSESS','MENU']
 WHEN 'PROFILES' THEN ARRAY['PROFILE_DE','PROFILE_AT','MENU']
 WHEN 'HELP' THEN ARRAY['LANG_EN','LANG_DE','LANG_RU','MENU']
 ELSE ARRAY['SHOW','ASSESS','PROFILES','MY_DECISIONS','HELP','MENU'] END;
 IF n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN
   keys:=keys||CASE WHEN q.state='PREPARED' THEN ARRAY['RETRY'] ELSE ARRAY['RESUME'] END;
 END IF;
 DELETE FROM public.telegram_browse_actions WHERE account_id=p_account;
 FOREACH k IN ARRAY keys LOOP
   IF (k='PROFILE_DE' AND NOT profiles ? 'alex-de') OR (k='PROFILE_AT' AND NOT profiles ? 'alex-at') THEN CONTINUE; END IF;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(p_account,n.generation,n.chat_id,n.profile_id,k,n.action_deadline);
 END LOOP;
 SELECT jsonb_object_agg(action,'c:'||replace(id::text,'-','')) INTO actions
 FROM public.telegram_browse_actions WHERE account_id=p_account;
 IF p_card IS NOT NULL THEN
   p_card:=jsonb_set(p_card,'{sourceFacts}',public.source_facts_projection(p_card->'sourceFacts',n.expanded));
 END IF;
 result:=jsonb_build_object('view',n.view,'locale',locale,'profile',n.profile_id,'profiles',profiles,
   'counters',public.telegram_list_counters(p_account),'card',p_card,'expanded',n.expanded,'actions',actions,'filter',n.decision_filter,
   'notice',p_notice,'selectedDecision',q.decision,'selectedReason',q.reason,
   'pendingSummary',CASE WHEN n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN q.display_snapshot||jsonb_build_object('decision',q.decision,'reason',q.reason) ELSE NULL END,
   'recovery',CASE WHEN n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN q.state ELSE NULL END);
 IF octet_length(result::text)>32000 THEN
   UPDATE public.telegram_browse_navigation SET view='ERROR',vacancy_id=NULL,context_hash=NULL WHERE account_id=p_account;
   DELETE FROM public.telegram_browse_actions WHERE account_id=p_account;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(p_account,n.generation,n.chat_id,n.profile_id,'MENU',n.action_deadline);
   SELECT jsonb_build_object('MENU','c:'||replace(id::text,'-','')) INTO actions FROM public.telegram_browse_actions WHERE account_id=p_account;
   result:=jsonb_build_object('view','ERROR','locale',locale,'profile',n.profile_id,'profiles',profiles,
     'card',jsonb_build_object('url',p_card->>'url'),'expanded',false,'actions',actions);
 END IF;
 RETURN result;
END $$;

CREATE OR REPLACE FUNCTION public.telegram_decision_apply(p jsonb,p_request uuid) RETURNS text
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE q public.telegram_decision_requests%ROWTYPE; f public.review_feedback%ROWTYPE;
 a uuid; ns text; c jsonb;
BEGIN
 a:=public.telegram_browse_actor(p);
 IF a IS NULL THEN RETURN 'DENIED'; END IF;
 SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=p_request AND account_id=a FOR UPDATE;
 IF NOT FOUND OR q.bot_id<>p->>'bot_id' OR q.chat_id<>(p->>'private_chat_id')::bigint THEN RETURN 'DENIED'; END IF;
 SELECT feedback_namespace INTO ns FROM public.agent_accounts WHERE id=a AND state='ACTIVE';
 IF NOT EXISTS(SELECT FROM public.account_actor_for_telegram(p->>'bot_id',(p->>'user_id')::bigint,
 (p->>'private_chat_id')::bigint,q.profile_id,'DECIDE') x WHERE x.account_id=a AND x.feedback_namespace=ns)
 THEN RETURN 'DENIED'; END IF;
 SELECT * INTO f FROM public.review_feedback WHERE request_id=q.request_id;
 IF FOUND THEN
   IF f.owner_subject IS DISTINCT FROM ns OR f.vacancy_id<>q.vacancy_id OR f.profile_id<>q.profile_id
   OR f.context_hash IS DISTINCT FROM q.context_hash OR f.owner_decision<>q.decision
   OR f.owner_reason IS DISTINCT FROM q.reason THEN RETURN 'CONFLICT'; END IF;
   UPDATE public.telegram_decision_requests SET state='SAVED',feedback_id=f.id WHERE request_id=q.request_id;
   RETURN 'SAVED';
 END IF;
 IF q.state<>'PREPARED' THEN RETURN q.state; END IF;
 -- Same guarded INSERT and review-v1 fields as the website; authorization is
 -- inside this statement, in addition to preliminary actor resolution above.
 INSERT INTO public.review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,
   vacancy_revision,owner_decision,owner_reason,owner_subject,source_item_id,context_version,context_hash,review_context)
 SELECT q.request_id,q.vacancy_id,(ctx->'reviewContext'->>'evaluation')::bigint,q.profile_id,
   ctx->'reviewContext'->>'profileVersion',ctx->'reviewContext'->>'revision',q.decision,q.reason,
   ns,(ctx->'reviewContext'->>'source')::bigint,'review-v1',ctx->>'contextHash',ctx->'reviewContext'
 FROM public.telegram_review_card(q.profile_id,ns,9223372036854775807,NULL,q.vacancy_id,'ALL') ctx
 WHERE ctx->>'contextHash'=q.context_hash
 AND (q.display_snapshot->>'listId' IS NULL OR EXISTS(SELECT FROM public.telegram_selection(q.profile_id,ns,q.vacancy_id,NULL,true) a
   WHERE a.list_mode=q.display_snapshot->>'listMode'))
 AND EXISTS(SELECT FROM public.account_actor_for_telegram(p->>'bot_id',(p->>'user_id')::bigint,
   (p->>'private_chat_id')::bigint,q.profile_id,'DECIDE') actor
   WHERE actor.account_id=q.account_id AND actor.feedback_namespace=ns)
 ON CONFLICT(request_id) DO NOTHING;
 SELECT * INTO f FROM public.review_feedback WHERE request_id=q.request_id AND owner_subject=ns;
 IF FOUND THEN
   IF f.vacancy_id<>q.vacancy_id OR f.profile_id<>q.profile_id OR f.context_hash IS DISTINCT FROM q.context_hash
   OR f.owner_decision<>q.decision OR f.owner_reason IS DISTINCT FROM q.reason THEN RETURN 'CONFLICT'; END IF;
   UPDATE public.telegram_decision_requests SET state='SAVED',feedback_id=f.id WHERE request_id=q.request_id;
   RETURN 'SAVED';
 END IF;
 c:=public.telegram_review_card(q.profile_id,ns,9223372036854775807,NULL,q.vacancy_id,'ALL');
 IF c IS NULL OR c->>'contextHash' IS DISTINCT FROM q.context_hash
 OR (q.display_snapshot->>'listId' IS NOT NULL AND NOT EXISTS(SELECT FROM public.telegram_selection(q.profile_id,ns,q.vacancy_id,NULL,true) a WHERE a.list_mode=q.display_snapshot->>'listMode'))
 THEN RETURN 'STALE'; END IF;
 RETURN 'DENIED';
END $$;
REVOKE ALL ON FUNCTION public.telegram_decision_apply(jsonb,uuid) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.telegram_browse_process(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fp bytea; v_account uuid; v_nav public.telegram_browse_navigation%ROWTYPE;
 v_old public.telegram_browse_receipts%ROWTYPE; v_action public.telegram_browse_actions%ROWTYPE;
 v_profiles jsonb; v_locale text; v_namespace text; v_card jsonb; v_screen jsonb;
 v_matching_list boolean; v_ordinal bigint; v_member bigint; v_actions jsonb; q public.telegram_decision_requests%ROWTYPE; v_submit uuid; v_notice text; v_reason text; v_key text; v_generation uuid; v_now timestamptz:=statement_timestamp();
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
 IF v_nav.list_id IS NOT NULL AND v_nav.list_profile IS DISTINCT FROM v_nav.profile_id THEN
   PERFORM public.telegram_list_close(v_account);
   v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
 END IF;
 IF v_key IN ('PROFILE_DE','PROFILE_AT','MY_DECISIONS') THEN
   PERFORM public.telegram_list_close(v_account);
   v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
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

 IF v_key IN ('MENU','HELP','PROFILES','MY_DECISIONS') THEN
   v_nav.view:=CASE WHEN v_key='MY_DECISIONS' THEN 'DECISIONS' ELSE v_key END;
   v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   IF v_key='MENU' THEN
     SELECT request_id INTO v_nav.pending_request FROM public.telegram_decision_requests
     WHERE account_id=v_account AND profile_id=v_nav.profile_id AND bot_id=p->>'bot_id'
       AND chat_id=(p->>'private_chat_id')::bigint AND state IN ('CHOOSING','PREPARED','SAVED')
       AND (state<>'SAVED' OR request_id=v_nav.pending_request)
     ORDER BY CASE WHEN state='PREPARED' THEN 0 WHEN state='CHOOSING' THEN 1 ELSE 2 END,created_at DESC,request_id DESC LIMIT 1;
   END IF;
 ELSIF v_key IN ('SHOW','ASSESS','NEXT','DETAILS','COLLAPSE','FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','REFRESH') THEN
   v_matching_list:=coalesce(v_nav.list_id IS NOT NULL AND v_nav.list_profile=v_nav.profile_id
     AND v_nav.list_mode=v_nav.decision_filter AND EXISTS(SELECT FROM public.telegram_browse_members member
       WHERE member.account_id=v_account AND member.list_id=v_nav.list_id AND member.ordinal=v_nav.list_position
         AND member.vacancy_id=v_nav.vacancy_id),false);
   IF v_key IN ('SHOW','ASSESS','NEXT','FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED') THEN v_nav.pending_request:=NULL; END IF;
   IF v_key IN ('SHOW','ASSESS') THEN v_nav.decision_filter:=CASE WHEN v_key='SHOW' THEN 'NORMAL' ELSE 'ASSESSMENT' END; END IF;
   IF v_key LIKE 'FILTER_%' THEN v_nav.decision_filter:=substring(v_key FROM 8); END IF;
   IF v_key IN ('SHOW','ASSESS') OR v_key LIKE 'FILTER_%' THEN SELECT coalesce(max(id),0) INTO v_nav.ceiling FROM public.vacancies; END IF;
   IF v_key IN ('SHOW','ASSESS') THEN
     PERFORM public.telegram_list_open(v_account,v_nav.profile_id,v_namespace,v_nav.decision_filter);
     SELECT list_id,list_profile,list_mode,list_total,list_position INTO v_nav.list_id,v_nav.list_profile,v_nav.list_mode,v_nav.list_total,v_nav.list_position
     FROM public.telegram_browse_navigation WHERE account_id=v_account;
   END IF;
   IF v_nav.decision_filter IN ('NORMAL','ASSESSMENT') AND v_key IN ('SHOW','ASSESS','NEXT') THEN
     SELECT member.ordinal,member.vacancy_id INTO v_ordinal,v_member
     FROM public.telegram_selection(v_nav.profile_id,v_namespace,NULL,v_account) a
     JOIN public.telegram_browse_members member ON member.account_id=v_account AND member.vacancy_id=a.vacancy_id
     WHERE member.list_id=v_nav.list_id AND a.list_mode=v_nav.decision_filter AND member.ordinal>v_nav.list_position
     ORDER BY member.ordinal LIMIT 1;
     IF FOUND THEN
       v_nav.list_position:=v_ordinal;
       v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,9223372036854775807,NULL,v_member,'ALL');
     ELSE v_nav.list_position:=v_nav.list_total; v_card:=NULL; END IF;
   ELSE
     v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,v_nav.ceiling,
       CASE WHEN v_key='NEXT' THEN v_nav.vacancy_id ELSE NULL END,
       CASE WHEN v_key IN ('DETAILS','COLLAPSE','REFRESH') THEN v_nav.vacancy_id ELSE NULL END,
       CASE WHEN v_key IN ('DETAILS','COLLAPSE') OR (v_key='REFRESH' AND v_nav.pending_request IS NOT NULL) THEN 'ALL' ELSE v_nav.decision_filter END);
   END IF;
   IF v_key IN ('NEXT','REFRESH') AND v_nav.decision_filter IN ('NORMAL','ASSESSMENT') AND NOT v_matching_list THEN
     -- A recovered/pre-V43 card has no usable browsing list. It is not exhausted.
     PERFORM public.telegram_list_close(v_account);
     v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
     v_nav.view:='MENU'; v_notice:='REOPEN_LIST'; v_card:=NULL;
     v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSIF v_key='REFRESH' AND v_matching_list AND v_card IS NULL THEN
     -- Keep the exact member/cursor. Only an explicit Next may skip it.
     v_nav.view:='UNAVAILABLE'; v_card:=NULL; v_nav.expanded:=false;
   ELSIF v_key IN ('DETAILS','COLLAPSE') AND (v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM v_nav.context_hash)
   THEN RETURN jsonb_build_object('outcome','STALE');
   ELSIF v_card IS NULL THEN
     v_nav.view:=CASE WHEN v_key IN ('SHOW','ASSESS') OR v_key LIKE 'FILTER_%' THEN 'EMPTY' ELSE 'END' END;
     v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSE
     v_nav.view:='CARD'; v_nav.vacancy_id:=(v_card->>'vacancyId')::bigint;
     v_nav.context_hash:=v_card->>'contextHash'; v_nav.expanded:=v_key='DETAILS';
   END IF;
 ELSIF v_key LIKE 'CHOOSE_%' THEN
   v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,9223372036854775807,NULL,v_nav.vacancy_id,'ALL');
   IF v_nav.list_id IS NOT NULL AND NOT EXISTS(SELECT FROM public.telegram_selection(v_nav.profile_id,v_namespace,v_nav.vacancy_id,NULL,true) a WHERE a.list_mode=v_nav.list_mode) THEN
     v_nav.view:='UNAVAILABLE'; v_card:=NULL;
   ELSIF v_nav.view<>'CARD' OR v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM v_nav.context_hash THEN
     v_nav.view:='STALE'; v_notice:='STALE';
   ELSE
     INSERT INTO public.telegram_decision_requests(account_id,bot_id,chat_id,profile_id,vacancy_id,context_hash,review_context,display_snapshot,decision)
     VALUES(v_account,p->>'bot_id',(p->>'private_chat_id')::bigint,v_nav.profile_id,v_nav.vacancy_id,
       v_nav.context_hash,v_card->'reviewContext',jsonb_build_object('title',v_card->>'title','employer',v_card->>'employer','url',v_card->>'url',
        'listId',v_nav.list_id,'listMode',v_nav.list_mode),substring(v_key FROM 8)) RETURNING request_id INTO v_nav.pending_request;
     v_nav.view:='REASONS';
   END IF;
 ELSIF v_key LIKE 'REASON_%' OR v_key IN ('RETRY','RESUME','CANCEL') THEN
   SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=v_nav.pending_request AND account_id=v_account FOR UPDATE;
   IF NOT FOUND OR q.bot_id<>p->>'bot_id' OR q.chat_id<>(p->>'private_chat_id')::bigint
      OR q.profile_id<>v_nav.profile_id THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
   v_card:=public.telegram_review_card(q.profile_id,v_namespace,9223372036854775807,NULL,q.vacancy_id,'ALL');
   IF q.display_snapshot->>'listId' IS DISTINCT FROM v_nav.list_id::text THEN
     PERFORM public.telegram_list_close(v_account);
     v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
   ELSIF v_nav.list_id IS NOT NULL THEN
     SELECT ordinal INTO v_nav.list_position FROM public.telegram_browse_members WHERE account_id=v_account AND vacancy_id=q.vacancy_id;
   END IF;
   v_nav.vacancy_id:=q.vacancy_id; v_nav.context_hash:=q.context_hash;
   IF v_key LIKE 'REASON_%' THEN
     v_reason:=nullif(substring(v_key FROM 8),'NULL');
     IF q.state<>'CHOOSING' OR NOT public.telegram_decision_reason_valid(q.decision,v_reason) THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
     UPDATE public.telegram_decision_requests SET state='PREPARED',reason=v_reason WHERE request_id=q.request_id;
     v_submit:=q.request_id; v_nav.view:='SAVE_PENDING';
   ELSIF v_key='RETRY' THEN
     IF q.state NOT IN ('PREPARED','SAVED') THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
     v_submit:=q.request_id; v_nav.view:='SAVE_PENDING';
   ELSE
     IF v_key='CANCEL' AND q.state IN ('CHOOSING','PREPARED') THEN
       UPDATE public.telegram_decision_requests SET state='CANCELLED' WHERE request_id=q.request_id;
       v_notice:='CANCELLED';
     ELSIF q.state='SAVED' THEN v_notice:='SAVED'; END IF;
     IF v_key='RESUME' AND q.state='CHOOSING' THEN v_nav.view:='REASONS';
     ELSE v_nav.view:='CARD'; END IF;
     IF v_card IS NULL THEN v_nav.view:='ERROR';v_nav.vacancy_id:=NULL;v_nav.context_hash:=NULL;
     ELSE v_nav.context_hash:=v_card->>'contextHash'; END IF;
   END IF;
 ELSE RETURN jsonb_build_object('outcome','INVALID'); END IF;
 v_generation:=gen_random_uuid();
 UPDATE public.telegram_browse_navigation SET profile_id=v_nav.profile_id,generation=v_generation,
   view=v_nav.view,ceiling=v_nav.ceiling,vacancy_id=v_nav.vacancy_id,context_hash=v_nav.context_hash,
   list_id=v_nav.list_id,list_profile=v_nav.list_profile,list_mode=v_nav.list_mode,list_total=v_nav.list_total,list_position=v_nav.list_position,
   expanded=v_nav.expanded,message_id=v_nav.message_id,bot_id=p->>'bot_id',chat_id=(p->>'private_chat_id')::bigint,
   decision_filter=v_nav.decision_filter,pending_request=v_nav.pending_request,action_deadline=v_now+interval '24 hours'
 WHERE account_id=v_account;
 v_screen:=public.telegram_review_screen(v_account,v_card,v_notice);
 INSERT INTO public.telegram_browse_receipts(bot_id,update_id,account_id,fingerprint,received_at,generation,screen,message_id,pending_request)
 VALUES(p->>'bot_id',(p->>'update_id')::bigint,v_account,v_fp,to_timestamp((p->>'received_at')::bigint),v_generation,v_screen,v_nav.message_id,v_submit);
 RETURN jsonb_build_object('outcome','OK');
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_process(jsonb) FROM PUBLIC;


CREATE OR REPLACE FUNCTION public.telegram_browse_claim(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; a uuid; n public.telegram_browse_navigation%ROWTYPE;
 f bytea:=public.telegram_browse_fingerprint(p); v_card jsonb; v_namespace text; v_result text; q public.telegram_decision_requests%ROWTYPE;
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

 IF r.pending_request IS NOT NULL AND r.screen->>'view'='SAVE_PENDING' THEN
   -- This is a separate transaction from process/preparation. A failed INSERT
   -- rolls back this claim, leaving the exact prepared UUID/payload recoverable.
   v_result:=public.telegram_decision_apply(p,r.pending_request);
   IF v_result NOT IN ('SAVED','STALE','DENIED','CONFLICT') THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
   SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=r.pending_request AND account_id=a;
   IF NOT FOUND THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   IF v_result<>'SAVED' THEN
     UPDATE public.telegram_decision_requests SET state=v_result WHERE request_id=q.request_id AND state='PREPARED';
   END IF;
   SELECT feedback_namespace INTO v_namespace FROM public.agent_accounts WHERE id=a;
   v_card:=public.telegram_review_card(q.profile_id,v_namespace,9223372036854775807,NULL,q.vacancy_id,'ALL');
   UPDATE public.telegram_browse_navigation SET
     view=CASE WHEN v_result='SAVED' AND v_card IS NOT NULL THEN 'CARD' ELSE CASE WHEN v_result='SAVED' THEN 'ERROR' ELSE v_result END END,
     vacancy_id=CASE WHEN v_card IS NULL THEN NULL ELSE q.vacancy_id END,
     context_hash=CASE WHEN v_card IS NULL THEN NULL ELSE v_card->>'contextHash' END
   WHERE account_id=a;
   -- A deleted/unsupported card can still have an exact saved result.
   IF v_result='SAVED' AND v_card IS NULL THEN
     UPDATE public.telegram_browse_navigation SET view='ERROR' WHERE account_id=a;
   END IF;
   r.screen:=public.telegram_review_screen(a,v_card,v_result);
   UPDATE public.telegram_browse_receipts SET screen=r.screen WHERE bot_id=r.bot_id AND update_id=r.update_id;
   SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=a;
 END IF;
 -- Membership is stable; authorization and source contents are not. Never advance on claim.
 IF n.vacancy_id IS NOT NULL AND n.view IN ('CARD','REASONS','UNAVAILABLE') THEN
   SELECT feedback_namespace INTO v_namespace FROM public.agent_accounts WHERE id=a;
   v_card:=public.telegram_review_card(n.profile_id,v_namespace,9223372036854775807,NULL,n.vacancy_id,'ALL');
   IF n.list_id IS NOT NULL AND n.decision_filter=n.list_mode AND NOT EXISTS(
     SELECT FROM public.telegram_selection(n.profile_id,v_namespace,n.vacancy_id,NULL,
       n.pending_request IS NOT NULL) admission WHERE admission.list_mode=n.list_mode) THEN
     UPDATE public.telegram_browse_navigation SET view='UNAVAILABLE' WHERE account_id=a;
     r.screen:=public.telegram_review_screen(a,NULL);
   ELSIF v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM n.context_hash
     OR (n.view<>'UNAVAILABLE' AND v_card->'decision' IS DISTINCT FROM r.screen->'card'->'decision') THEN
     UPDATE public.telegram_browse_receipts SET state='FAILED_PERMANENT' WHERE bot_id=r.bot_id AND update_id=r.update_id;
     RETURN jsonb_build_object('outcome','STALE');
   ELSE
     IF n.view='UNAVAILABLE' THEN UPDATE public.telegram_browse_navigation SET view='CARD' WHERE account_id=a; END IF;
     r.screen:=public.telegram_review_screen(a,v_card,r.screen->>'notice');
   END IF;
 ELSE
   r.screen:=public.telegram_review_screen(a,nullif(r.screen->'card','null'::jsonb),r.screen->>'notice');
 END IF;
 UPDATE public.telegram_browse_receipts SET screen=r.screen WHERE bot_id=r.bot_id AND update_id=r.update_id;
 IF r.attempts>=3 THEN RETURN jsonb_build_object('outcome','FAILED_PERMANENT'); END IF;
 r.claim:=gen_random_uuid();
 UPDATE public.telegram_browse_receipts SET state='SENDING',attempts=attempts+1,claim=r.claim WHERE bot_id=r.bot_id AND update_id=r.update_id;
 RETURN jsonb_build_object('outcome','OK','claim',r.claim,'screen',r.screen,'message_id',r.message_id);
END $$;
REVOKE ALL ON FUNCTION public.telegram_browse_claim(jsonb) FROM PUBLIC;

-- Existing runtime entrypoints suffice. Revoke inherited defaults on new state/helpers.
DO $$ DECLARE r text; f regprocedure;
BEGIN
 FOREACH r IN ARRAY ARRAY['PUBLIC','job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker'] LOOP
  IF r='PUBLIC' OR EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname=r) THEN
   EXECUTE format('REVOKE ALL ON public.telegram_browse_members FROM %s',CASE WHEN r='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r) END);
   FOR f IN SELECT p.oid::regprocedure FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
    WHERE n.nspname='public' AND (p.proname='telegram_selection' OR p.proname LIKE 'telegram_list_%')
   LOOP EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',f,CASE WHEN r='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r) END); END LOOP;
  END IF;
 END LOOP;
END $$;
