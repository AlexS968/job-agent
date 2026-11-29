-- Append-only, bounded source claims, separate from assessment inputs and source content hashes.
CREATE TABLE source_observation_facts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    source_item_id bigint NOT NULL REFERENCES source_items(id),
    observed_at timestamptz NOT NULL,
    facts jsonb NOT NULL CHECK ((octet_length(facts::text) <= 2048
        AND facts->>'version' = 'vacancy-dates-v1'
        AND facts->'publication'->>'kind' IN ('UNKNOWN','TIMESTAMP','DATE_ONLY','RELATIVE')
        AND facts->'publication'->>'precision' IS NOT NULL
        AND facts->'availability'->>'status' IN ('OPEN','CLOSED','UNVERIFIED')) IS TRUE),
    UNIQUE(source_item_id, observed_at)
);
CREATE INDEX source_observation_facts_latest ON source_observation_facts(source_item_id, observed_at DESC, id DESC);

-- The view owner is the migrator. Consumers get only this small metadata projection,
-- never source payloads. Historical fallbacks use already stored evidence, no backfill.
CREATE VIEW vacancy_date_facts AS
SELECT v.id AS vacancy_id,
 jsonb_build_object('version','vacancy-dates-v1',
   'firstStoredBasis','source_items.created_at',
   'firstStoredSourceItemId',first_observation.source_item_id,
   'firstStoredAt', to_char(dates.first_stored AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'), 'firstAlertReceivedAt',to_char(dates.first_alert AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
   'latestAlertReceivedAt',to_char(dates.latest_alert AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
   'publication', CASE WHEN publications.disagreement THEN jsonb_build_object(
      'kind','UNKNOWN','precision','CONFLICTING','explanation','Publication date unknown: stored source claims cannot be reconciled')
      ELSE coalesce(publications.selected, jsonb_build_object('kind','UNKNOWN','precision','UNKNOWN',
        'explanation','Publication date unknown')) END,
   'publicationDisagreement',coalesce(publications.disagreement,false),
   'publicationEvidence',coalesce(publications.examples,'[]'::jsonb),
   'evidenceLimitReached',coalesce(publications.exceeded,false),
   'availability',coalesce(availability.fact,jsonb_build_object('status','UNVERIFIED','basis','NO_ACCEPTED_STATUS_EVIDENCE'))
 ) AS facts
FROM vacancies v
LEFT JOIN LATERAL (
 SELECT si.id AS source_item_id FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id
 WHERE vs.vacancy_id=v.id ORDER BY si.created_at,si.id LIMIT 1
) first_observation ON TRUE
LEFT JOIN LATERAL (
 SELECT min(si.created_at) AS first_stored,
   min(si.fetched_at) FILTER(WHERE si.input_version='linkedin-alert-v1') AS first_alert,
   max(si.fetched_at) FILTER(WHERE si.input_version='linkedin-alert-v1') AS latest_alert
 FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id WHERE vs.vacancy_id=v.id
) dates ON TRUE
LEFT JOIN LATERAL (
 WITH evidence AS (
   SELECT f.id,f.observed_at, f.facts->'publication' || jsonb_build_object(
     'sourceItemId',si.id,'namespace',si.source_namespace,'observedAt',to_char(f.observed_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"')) AS fact
   FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id
   JOIN source_observation_facts f ON f.source_item_id=si.id
   WHERE vs.vacancy_id=v.id AND (f.facts->'publication'->>'kind'<>'UNKNOWN'
     OR f.facts->'publication'->>'wording' IS NOT NULL)
   UNION ALL
   SELECT -si.id, e.acquired_at, jsonb_build_object('kind',CASE WHEN e.posted_relative IS NOT NULL THEN 'RELATIVE' ELSE 'UNKNOWN' END,
     'precision','HISTORICAL_UNINTERPRETED','wording',coalesce(e.posted_relative,e.posted_date_reported),
     'reportedWording',e.posted_date_reported,'referenceTime',to_char(coalesce(e.provider_timestamp,e.acquired_at) AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
     'field','stored enrichment publication fields','sourceItemId',si.id,'namespace',si.source_namespace,'observedAt',to_char(e.acquired_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
     'explanation','Stored provider wording; exact publication time is not established')
   FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id
   JOIN linkedin_enrichment_evidence e ON e.source_item_id=si.id
   WHERE vs.vacancy_id=v.id AND (e.posted_relative IS NOT NULL OR e.posted_date_reported IS NOT NULL)
     AND NOT EXISTS(SELECT FROM source_observation_facts f WHERE f.source_item_id=si.id)
 ), distinct_absolute AS (
   -- Compare semantic claims, not fetch count. Keep their earliest witness so
   -- equivalent replays do not churn publication provenance or the review hash.
   SELECT DISTINCT ON (fact->>'kind',fact->>'precision',fact->>'value',
       coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false),
       CASE WHEN coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false) THEN fact->>'relativeWording' END,
       CASE WHEN coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false) THEN fact->>'referenceTime' END)
     * FROM evidence WHERE fact->>'kind' IN ('TIMESTAMP','DATE_ONLY')
   ORDER BY fact->>'kind',fact->>'precision',fact->>'value',
       coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false),
       CASE WHEN coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false) THEN fact->>'relativeWording' END,
       CASE WHEN coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false) THEN fact->>'referenceTime' END,
       observed_at,id
 ), bounded AS (
   SELECT * FROM distinct_absolute ORDER BY
     CASE fact->>'precision' WHEN 'SOURCE_REPORTED' THEN 3 WHEN 'PROVIDER_APPROXIMATE' THEN 2 ELSE 1 END DESC,
     CASE fact->>'kind' WHEN 'TIMESTAMP' THEN 2 ELSE 1 END DESC,
     observed_at DESC,id DESC LIMIT 51
 ), considered AS (
   SELECT * FROM bounded ORDER BY
     CASE fact->>'precision' WHEN 'SOURCE_REPORTED' THEN 3 WHEN 'PROVIDER_APPROXIMATE' THEN 2 ELSE 1 END DESC,
     CASE fact->>'kind' WHEN 'TIMESTAMP' THEN 2 ELSE 1 END DESC,
     observed_at DESC,id DESC LIMIT 50
 ), distinct_weaker AS (
   SELECT DISTINCT ON (fact->>'kind',fact->>'precision',fact->>'wording',fact->>'reportedWording',
     CASE WHEN fact->>'kind'='RELATIVE' THEN fact->>'referenceTime' END) *
   FROM evidence WHERE fact->>'kind' IN ('RELATIVE','UNKNOWN')
   ORDER BY fact->>'kind',fact->>'precision',fact->>'wording',fact->>'reportedWording',
     CASE WHEN fact->>'kind'='RELATIVE' THEN fact->>'referenceTime' END,observed_at,id
 ), weaker AS (
   SELECT * FROM distinct_weaker
   ORDER BY CASE fact->>'kind' WHEN 'RELATIVE' THEN 1 ELSE 0 END DESC,observed_at DESC,id DESC LIMIT 2
 ), examples AS (
   SELECT fact,observed_at,id,1 AS is_absolute FROM considered
   UNION ALL
   SELECT fact,observed_at,id,0 FROM weaker
 )
 SELECT coalesce((SELECT fact FROM considered ORDER BY
     CASE fact->>'precision' WHEN 'SOURCE_REPORTED' THEN 3 WHEN 'PROVIDER_APPROXIMATE' THEN 2 ELSE 1 END DESC,
     CASE fact->>'kind' WHEN 'TIMESTAMP' THEN 2 ELSE 1 END DESC,
     observed_at DESC,id DESC LIMIT 1),
     (SELECT fact FROM weaker ORDER BY CASE fact->>'kind' WHEN 'RELATIVE' THEN 1 ELSE 0 END DESC,
        observed_at DESC,id DESC LIMIT 1)) AS selected,
   (count(DISTINCT fact->>'day')>1
    OR count(DISTINCT fact->>'value') FILTER(WHERE fact->>'kind'='TIMESTAMP')>1
    OR coalesce(bool_or(coalesce(fact->>'comparisonStatus'='CONTRADICTORY',false)),false)
    OR (SELECT count(*)>50 FROM bounded)) AS disagreement,
   (SELECT jsonb_agg(fact ORDER BY is_absolute DESC,observed_at DESC,id DESC) FROM
      (SELECT * FROM examples ORDER BY is_absolute DESC,observed_at DESC,id DESC LIMIT 3) exposed) AS examples,
   (SELECT count(*)>50 FROM bounded) AS exceeded
 FROM considered
) publications ON TRUE
LEFT JOIN LATERAL (
 SELECT fact FROM (
   SELECT f.observed_at,f.id,f.facts->'availability' || jsonb_build_object('sourceItemId',si.id,
     'namespace',si.source_namespace) AS fact
   FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id
   JOIN source_observation_facts f ON f.source_item_id=si.id
   WHERE vs.vacancy_id=v.id AND f.facts->'availability'->>'status' IN ('OPEN','CLOSED')
   UNION ALL
   SELECT si.fetched_at,-si.id,jsonb_build_object('status','OPEN','basis','SOURCE_PUBLISHED_LIST',
     'checkedAt',to_char(si.fetched_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),'sourceItemId',si.id,'namespace',si.source_namespace)
   FROM vacancy_sources vs JOIN source_items si ON si.id=vs.source_item_id
   WHERE vs.vacancy_id=v.id AND si.input_version IN ('greenhouse-board-v1','lever-postings-v1')
     AND NOT EXISTS(SELECT FROM source_observation_facts f WHERE f.source_item_id=si.id AND f.facts->'availability'->>'status' IN ('OPEN','CLOSED'))
 ) checks ORDER BY observed_at DESC,id DESC LIMIT 1
) availability ON TRUE;
