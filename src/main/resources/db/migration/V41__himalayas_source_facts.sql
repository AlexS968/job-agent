-- Facts are source claims, not evaluations or verified employer identities.
-- No historical backfill runs during migration. The bounded operator mode is separate.
CREATE TABLE public.source_item_facts (
 source_item_id bigint PRIMARY KEY REFERENCES public.source_items(id) ON DELETE CASCADE,
 facts jsonb NOT NULL CHECK (jsonb_typeof(facts)='object' AND facts->>'version' IS NOT NULL
   AND facts->>'version'='himalayas-facts-v1' AND octet_length(facts::text)<=64000)
);
REVOKE ALL ON public.source_item_facts FROM PUBLIC;
DO $acl$
DECLARE role_name text;
BEGIN
 FOREACH role_name IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
  IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname=role_name) THEN
   EXECUTE format('REVOKE ALL ON public.source_item_facts FROM %I',role_name);
  END IF;
 END LOOP;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_app') THEN
  GRANT SELECT, INSERT, UPDATE ON public.source_item_facts TO job_agent_app;
 END IF;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_page_reader') THEN
  GRANT SELECT (source_item_id,facts) ON public.source_item_facts TO job_agent_page_reader;
 END IF;
END $acl$;

-- Shared bounded transport projection. The stored cache retains the complete facts.
CREATE FUNCTION public.source_fact_text(p text, bytes integer) RETURNS text
LANGUAGE plpgsql IMMUTABLE SET search_path=pg_catalog,pg_temp AS $$
DECLARE t text:=p;
BEGIN
 IF p IS NULL OR octet_length(p)<=bytes THEN RETURN p; END IF;
 WHILE octet_length(t)>bytes-3 LOOP t:=left(t,length(t)-1); END LOOP;
 IF substring(p FROM length(t)+1 FOR 1) !~ '[[:space:]]' THEN
   t:=regexp_replace(t,'[[:space:]]+[^[:space:]]*$','');
   IF t !~ '[[:space:]]' AND position(t IN p)=1 AND length(t)<length(p)
      AND substring(p FROM length(t)+1 FOR 1) !~ '[[:space:]]' THEN RETURN ''; END IF;
 END IF;
 RETURN rtrim(t)||'…';
END $$;
REVOKE ALL ON FUNCTION public.source_fact_text(text,integer) FROM PUBLIC;

CREATE FUNCTION public.source_facts_projection(f jsonb, details boolean DEFAULT false) RETURNS jsonb
LANGUAGE sql IMMUTABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $facts$
WITH skill_rows AS (
 SELECT s,ord,CASE s->>'requirement' WHEN 'REQUIRED' THEN 0 WHEN 'PREFERRED' THEN 1 ELSE 2 END priority
 FROM jsonb_array_elements(CASE WHEN jsonb_typeof(f->'skills')='array' THEN f->'skills' ELSE '[]'::jsonb END)
 WITH ORDINALITY a(s,ord)
), unique_skills AS (
 SELECT DISTINCT ON (coalesce(s->>'key',lower(s->>'name'))) s,ord,priority FROM skill_rows
 WHERE s->>'name' IS NOT NULL ORDER BY coalesce(s->>'key',lower(s->>'name')),priority,ord
), ranked AS (
 SELECT *,row_number() OVER(PARTITION BY priority ORDER BY ord) n FROM unique_skills
), conditions AS (
 SELECT value,ord FROM jsonb_array_elements_text(CASE WHEN jsonb_typeof(f->'conditions')='array'
 THEN f->'conditions' ELSE '[]'::jsonb END) WITH ORDINALITY a(value,ord)
), base AS (
 SELECT jsonb_strip_nulls(jsonb_build_object(
 'version',f->>'version','employer',public.source_fact_text(f->>'employer',96),
 'employerVerification',CASE WHEN f->>'employerVerification'='UNVERIFIED' THEN 'UNVERIFIED' END,
 'contract',public.source_fact_text(f->>'contract',40),'workload',public.source_fact_text(f->>'workload',64),
 'arrangement',CASE WHEN f->>'arrangement' IN ('REMOTE','HYBRID','ONSITE') THEN f->>'arrangement' END,
 'remoteScope',CASE WHEN f->>'remoteScope'='WORLDWIDE' THEN 'WORLDWIDE' END,
 'remoteEvidence',public.source_fact_text(f->>'remoteEvidence',80),
 'locationRestrictions',(SELECT jsonb_agg(public.source_fact_text(value,CASE WHEN details THEN 80 ELSE 32 END) ORDER BY ord)
 FROM (SELECT value,ord FROM jsonb_array_elements_text(CASE WHEN jsonb_typeof(f->'locationRestrictions')='array'
 THEN f->'locationRestrictions' ELSE '[]'::jsonb END) WITH ORDINALITY a(value,ord)
 ORDER BY ord LIMIT CASE WHEN details THEN 16 ELSE 3 END) countries),
 'summary',public.source_fact_text(f->>'summary',CASE WHEN details THEN 550 ELSE 120 END),
 'salary',CASE WHEN jsonb_typeof(f->'salary')='object' THEN jsonb_strip_nulls(jsonb_build_object(
   'minSalary',CASE WHEN length(f->'salary'->>'minSalary')<=24 THEN f->'salary'->'minSalary' END,
   'maxSalary',CASE WHEN length(f->'salary'->>'maxSalary')<=24 THEN f->'salary'->'maxSalary' END,
   'currency',public.source_fact_text(f->'salary'->>'currency',8),
   'period',public.source_fact_text(f->'salary'->>'period',16),
   'qualifier',CASE WHEN f->'salary'->>'qualifier'='AT_LEAST' THEN 'AT_LEAST' END)) END,
 'skillGroups',jsonb_strip_nulls(jsonb_build_object(
   'REQUIRED',coalesce((SELECT jsonb_agg(public.source_fact_text(s->>'name',32) ORDER BY ord) FROM ranked WHERE priority=0 AND n<=5),
   (SELECT jsonb_agg(public.source_fact_text(value,32) ORDER BY ord) FROM (SELECT value,ord FROM
     jsonb_array_elements_text(coalesce(f->'skillGroups'->'REQUIRED','[]'::jsonb)) WITH ORDINALITY a(value,ord) ORDER BY ord LIMIT 5) names)),
   'PREFERRED',coalesce((SELECT jsonb_agg(public.source_fact_text(s->>'name',32) ORDER BY ord) FROM ranked WHERE priority=1 AND n<=2),
   (SELECT jsonb_agg(public.source_fact_text(value,32) ORDER BY ord) FROM (SELECT value,ord FROM
     jsonb_array_elements_text(coalesce(f->'skillGroups'->'PREFERRED','[]'::jsonb)) WITH ORDINALITY a(value,ord) ORDER BY ord LIMIT 2) names)),
   'MENTIONED',coalesce((SELECT jsonb_agg(public.source_fact_text(s->>'name',32) ORDER BY ord) FROM ranked WHERE priority=2 AND n<=2),
   (SELECT jsonb_agg(public.source_fact_text(value,32) ORDER BY ord) FROM (SELECT value,ord FROM
     jsonb_array_elements_text(coalesce(f->'skillGroups'->'MENTIONED','[]'::jsonb)) WITH ORDINALITY a(value,ord) ORDER BY ord LIMIT 2) names)))),
 'payCondition',coalesce((SELECT public.source_fact_text(value,CASE WHEN details THEN 180 ELSE 96 END) FROM conditions
 WHERE lower(value) ~ '(output-based|paid per task)' ORDER BY ord LIMIT 1), public.source_fact_text(f->>'payCondition',CASE WHEN details THEN 180 ELSE 96 END)))) value
)
SELECT coalesce(value,'{}'::jsonb) || CASE WHEN details THEN jsonb_strip_nulls(jsonb_build_object(
 'detail',true,'description',public.source_fact_text(f->>'description',4000),
 'skills',(SELECT jsonb_agg(jsonb_build_object('name',public.source_fact_text(s->>'name',40),
    'key',public.source_fact_text(s->>'key',40),'requirement',CASE priority WHEN 0 THEN 'REQUIRED' WHEN 1 THEN 'PREFERRED' ELSE 'MENTIONED' END,
    'evidence',public.source_fact_text(s->>'evidence',320)) ORDER BY priority,ord) FROM unique_skills),
 'conditions',(SELECT jsonb_agg(public.source_fact_text(value,500) ORDER BY ord) FROM
   (SELECT DISTINCT ON (value) value,ord FROM conditions ORDER BY value,ord) c),
 'skillCandidates',(SELECT jsonb_agg(jsonb_build_object(
   'name',public.source_fact_text(s->>'name',80),'key',public.source_fact_text(s->>'key',80),
   'requirement',s->>'requirement','status','UNRECOGNIZED','evidence',public.source_fact_text(s->>'evidence',160)) ORDER BY ord)
   FROM (SELECT s,ord FROM jsonb_array_elements(CASE WHEN jsonb_typeof(f->'skillCandidates')='array'
     THEN f->'skillCandidates' ELSE '[]'::jsonb END) WITH ORDINALITY a(s,ord) ORDER BY ord LIMIT 16) candidates),
 'skillCandidateVersion',public.source_fact_text(f->>'skillCandidateVersion',64),
 'skillCandidatesTruncated',coalesce((f->>'skillCandidatesTruncated')::boolean,false) OR CASE WHEN jsonb_typeof(f->'skillCandidates')='array' THEN jsonb_array_length(f->'skillCandidates')>16 ELSE false END,
 'unparsedRequirements',(SELECT jsonb_agg(jsonb_build_object('text',public.source_fact_text(s->>'text',320),
   'requirement',s->>'requirement','truncated',coalesce((s->>'truncated')::boolean,false) OR octet_length(s->>'text')>320) ORDER BY ord)
   FROM (SELECT s,ord FROM jsonb_array_elements(CASE WHEN jsonb_typeof(f->'unparsedRequirements')='array'
     THEN f->'unparsedRequirements' ELSE '[]'::jsonb END) WITH ORDINALITY a(s,ord) ORDER BY ord LIMIT 4) requirements),
 'unparsedRequirementsTruncated',coalesce((f->>'unparsedRequirementsTruncated')::boolean,false) OR CASE WHEN jsonb_typeof(f->'unparsedRequirements')='array' THEN jsonb_array_length(f->'unparsedRequirements')>4 ELSE false END,
 'salaryEvidence',public.source_fact_text(f->'salary'->>'evidence',320))) ELSE '{}'::jsonb END FROM base
$facts$;
REVOKE ALL ON FUNCTION public.source_facts_projection(jsonb,boolean) FROM PUBLIC;
DO $grant$ DECLARE r text; BEGIN
 FOREACH r IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
  IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname=r) THEN
   EXECUTE format('REVOKE ALL ON FUNCTION public.source_fact_text(text,integer),public.source_facts_projection(jsonb,boolean) FROM %I',r);
  END IF;
 END LOOP;
 IF EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname='job_agent_page_reader') THEN
  GRANT EXECUTE ON FUNCTION public.source_facts_projection(jsonb,boolean) TO job_agent_page_reader;
 END IF;
END $grant$;

CREATE OR REPLACE FUNCTION public.telegram_review_card(p_profile text,p_namespace text,p_ceiling bigint,
 p_before bigint DEFAULT NULL,p_exact bigint DEFAULT NULL,p_filter text DEFAULT 'NORMAL') RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $card$

WITH profile AS (
  SELECT profile_version, criteria_hash FROM public.evaluation_profiles WHERE profile_id = p_profile
  ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
), observed AS MATERIALIZED (
  SELECT v.id AS vacancy_id, v.title, em.name AS employer, si.id AS source_item_id,
         si.source_namespace, si.input_version, coalesce(i.original_url,si.original_url) AS original_url, i.application_url, i.expires_at,
         i.input_fingerprint, v.location, dates.facts AS date_facts, facts.facts AS source_facts,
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
  LEFT JOIN public.source_item_facts facts ON facts.source_item_id=si.id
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
    AND (p_filter='ALL' OR (p_filter='NORMAL' AND owner_decision IS DISTINCT FROM 'NOT_INTERESTED')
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

CREATE OR REPLACE FUNCTION public.telegram_review_screen(p_account uuid,p_card jsonb,p_notice text DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE n public.telegram_browse_navigation%ROWTYPE; q public.telegram_decision_requests%ROWTYPE;
 keys text[]; k text; profiles jsonb; actions jsonb; locale text; result jsonb;
BEGIN
 SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=p_account;
 SELECT ui_locale INTO locale FROM public.agent_accounts WHERE id=p_account;
 SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=n.pending_request AND account_id=p_account;
 SELECT jsonb_agg(profile_id ORDER BY profile_id) INTO profiles FROM public.account_profile_grants
 WHERE account_id=p_account AND can_browse AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at>statement_timestamp());
 keys:=CASE n.view
 WHEN 'CARD' THEN ARRAY[CASE WHEN n.expanded THEN 'COLLAPSE' ELSE 'DETAILS' END,
  'CHOOSE_INTERESTED','CHOOSE_NOT_INTERESTED','CHOOSE_NEED_MORE_INFO','NEXT']
 WHEN 'REASONS' THEN CASE q.decision WHEN 'INTERESTED' THEN ARRAY['REASON_NULL','CANCEL']
  WHEN 'NOT_INTERESTED' THEN ARRAY['REASON_ROLE_MISMATCH','REASON_SENIORITY','REASON_LOCATION_OR_WORK_COUNTRY',
   'REASON_REMOTE_POLICY','REASON_SALARY','REASON_TECH_STACK','REASON_COMPANY_OR_BUSINESS_MODEL','REASON_OTHER','CANCEL']
  ELSE ARRAY['REASON_WORK_COUNTRY_UNCONFIRMED','REASON_SALARY_UNKNOWN','REASON_REMOTE_POLICY_UNKNOWN','REASON_ROLE_DETAILS_UNKNOWN','REASON_OTHER','CANCEL'] END
 WHEN 'SAVE_PENDING' THEN ARRAY['RETRY','CANCEL']
 WHEN 'FAILED' THEN ARRAY['RETRY','CANCEL','MENU']
 WHEN 'STALE' THEN ARRAY['REFRESH','CANCEL','MENU']
 WHEN 'DENIED' THEN ARRAY['CANCEL','MENU']
 WHEN 'CONFLICT' THEN ARRAY['CANCEL','MENU']
 WHEN 'DECISIONS' THEN ARRAY['FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','SHOW','MENU']
 WHEN 'PROFILES' THEN ARRAY['PROFILE_DE','PROFILE_AT','MENU']
 WHEN 'HELP' THEN ARRAY['LANG_EN','LANG_DE','LANG_RU','MENU']
 ELSE ARRAY['SHOW','PROFILES','MY_DECISIONS','HELP','MENU'] END;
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
   'card',p_card,'expanded',n.expanded,'actions',actions,'filter',n.decision_filter,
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
