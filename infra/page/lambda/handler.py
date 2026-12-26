"""Read-only, owner-gated vacancy projection for API Gateway HTTP API."""

import logging
from datetime import date
import time
import json
import re
import os
from urllib.parse import urlsplit
import uuid

import boto3

MAX_PAGE = 20
MAX_OFFSET = 1000
MAX_BODY = 64_000
MIN_COMPARABLE_FEEDBACK = 10

def advertised_location_sql(column):
    # Static column expressions only. Match dedicated location labels, including
    # the single-country forms accepted by LinkedInRoleLocation, not arbitrary prose.
    countries = "(germany|deutschland|austria|österreich|france|berlin|munich|münchen|hamburg|vienna|wien|graz|paris)"
    german = r"value ~ '\m(germany|deutschland|berlin|munich|münchen|hamburg)\M'"
    austrian = r"value ~ '\m(austria|österreich|vienna|wien|graz)\M'"
    french = r"value ~ '\m(france|paris)\M'"
    label = rf"""btrim(regexp_replace(replace(replace(regexp_replace(lower(btrim(normalize({column}, NFC))),
        '\m(remote|hybrid|on-site|onsite|only)\M', '', 'g'), '(', ' '), ')', ' '),
        '^[-, ]+|[-, ]+$', '', 'g'))"""
    valid = rf"""length(value) <= 255 AND
        value !~ '\m(headquarters|head office|office address|temporary|weeks?|abroad|except|not)\M' AND
        label ~ '^([[:alpha:]. -]+,\s*)?{countries}(\s*(/|,|&|and)\s*{countries}){{0,4}}$'"""
    return rf"""(SELECT CASE
      WHEN {valid} AND {german} AND NOT ({austrian}) AND NOT ({french}) THEN 'GERMANY'
      WHEN {valid} AND {austrian} AND NOT ({german}) AND NOT ({french}) THEN 'AUSTRIA'
      WHEN value ~ '^(remote[- ]*europe|europe(an)?( union)?[ ,()-]+remote[)]?|remote[ ,()-]+(europe|european union)[)]?)$' THEN 'REMOTE_EUROPE'
      WHEN value IN ('remote worldwide','worldwide','remote anywhere') THEN 'REMOTE_WORLDWIDE'
      ELSE 'UNKNOWN' END
      FROM (SELECT lower(btrim(normalize({column}, NFC))) AS value, {label} AS label) role_location)"""


def working_arrangement_sql(column):
    # Dedicated source location labels only; absence or conflicting labels is unknown.
    return rf"""(SELECT CASE WHEN length(value)<=255
      AND value !~ '\m(not|no|except|temporary|weeks?|abroad)\M'
      AND (remote::int+hybrid::int+onsite::int)=1
      THEN CASE WHEN remote THEN 'REMOTE' WHEN hybrid THEN 'HYBRID' ELSE 'ONSITE' END
      ELSE 'UNKNOWN' END FROM (
        SELECT value,value ~ '\m(remote|fernarbeit)\M' AS remote,
          value ~ '\mhybrid\M' AS hybrid,value ~ '\m(on-site|onsite|vor ort)\M' AS onsite
        FROM (SELECT lower(btrim({column})) AS value) location
      ) labels)"""


BROWSE_DEFAULTS = {
    "publication":"ALL", "publishedFrom":"", "publishedTo":"", "reviewed":"ALL",
    "availability":"ALL", "geography":"ALL", "arrangement":"ALL", "ownerDecision":"ALL", "sort":"NEWEST",
}
BROWSE_CHOICES = {
    "publication":{"ALL","KNOWN","UNKNOWN"}, "reviewed":{"ALL","REVIEWED","UNREVIEWED"},
    "availability":{"ALL","OPEN","CLOSED","UNVERIFIED"},
    "geography":{"ALL","GERMANY","AUSTRIA","REMOTE_EUROPE","REMOTE_WORLDWIDE","UNKNOWN"},
    "arrangement":{"ALL","REMOTE","HYBRID","ONSITE","UNKNOWN"},
    "ownerDecision":{"ALL","INTERESTED","NOT_INTERESTED","NEED_MORE_INFO","NONE"},
    "sort":{"NEWEST","OLDEST","SKILL_MATCH","DEFAULT"},
}


def browse_filters(query, exact=False):
    filters = {name:query.get(name,default) for name,default in BROWSE_DEFAULTS.items()}
    for name, choices in BROWSE_CHOICES.items():
        if not isinstance(filters[name],str) or filters[name] not in choices:
            raise ValueError("Unsupported vacancy filter")
    for name in ("publishedFrom","publishedTo"):
        value = filters[name]
        if not isinstance(value,str) or (value and (len(value)!=10 or date.fromisoformat(value).isoformat()!=value)):
            raise ValueError("Invalid publication date")
    if filters["publishedFrom"] and filters["publishedTo"] and filters["publishedFrom"]>filters["publishedTo"]:
        raise ValueError("Publication range is reversed")
    if filters["publication"]=="UNKNOWN" and (filters["publishedFrom"] or filters["publishedTo"]):
        raise ValueError("Unknown publication cannot have a date range")
    if exact and filters != BROWSE_DEFAULTS:
        raise ValueError("Exact recovery lookup must not use browsing filters")
    return filters


def publication_order(direction, *, outer=False):
    # direction is selected exclusively by validated enum branches, never user SQL.
    order = "ASC" if direction=="OLDEST" else "DESC"
    prefix = "entries." if outer else ""
    day, facts, stored, identity = (prefix + column for column in
        ("publication_day", "date_facts", "first_stored_at", "vacancy_id"))
    return (f"{day} {order} NULLS LAST, "
        f"CASE WHEN {day} IS NOT NULL AND {facts}->'publication'->>'kind'='TIMESTAMP' THEN 0 WHEN {day} IS NOT NULL THEN 1 ELSE 2 END ASC, "
        f"CASE WHEN {day} IS NOT NULL AND {facts}->'publication'->>'kind'='TIMESTAMP' "
        f"THEN ({facts}->'publication'->>'value')::timestamptz END {order} NULLS LAST, "
        f"CASE WHEN {day} IS NULL THEN {stored} END DESC NULLS LAST, {identity} DESC")


def ordered_vacancy_sql(template, direction):
    # Page selection order does not survive later joins without a final ORDER BY.
    return (template.replace("/* publication_order */", publication_order(direction))
        .replace("/* output_order */", publication_order(direction, outer=True)))


LINKEDIN_SQL = """
SELECT v.id,
       CASE WHEN card.parsed_direction IS NULL THEN v.title
            ELSE coalesce(card.advertised_title, prior.title, v.title) END,
       em.name, si.listing_id, e.decision,
       e.role_classification, e.reasons::text, e.unknowns::text,
       coalesce(card.parsed_direction, card.advertised_direction),
       CASE WHEN card.parsed_direction IS NULL THEN card.direction_evidence ELSE card.advertised_location END,
       card.advertised_employer
FROM vacancies v
JOIN employers em ON em.id = v.employer_id
JOIN LATERAL (
  SELECT si.id AS source_item_id, si.listing_id
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
  WHERE vs.vacancy_id = v.id AND si.source_namespace = 'linkedin:gmail'
    AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2')
  ORDER BY si.fetched_at DESC, si.id DESC LIMIT 1
) si ON TRUE
JOIN gmail_alert_cards card ON card.source_item_id = si.source_item_id
LEFT JOIN LATERAL (
  SELECT prior_card.advertised_title AS title
  FROM vacancy_sources vs
  JOIN source_items observation ON observation.id = vs.source_item_id
  JOIN gmail_alert_cards prior_card ON prior_card.source_item_id = observation.id
  WHERE vs.vacancy_id = v.id AND prior_card.advertised_title IS NOT NULL
  ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1
) prior ON card.parsed_direction IS NOT NULL AND card.advertised_title IS NULL
LEFT JOIN LATERAL (
  SELECT decision, role_classification, reasons, unknowns
  FROM vacancy_evaluations e
  WHERE e.vacancy_id = v.id AND EXISTS (SELECT 1 FROM vacancy_evaluation_inputs fingerprint
      WHERE fingerprint.vacancy_id = e.vacancy_id AND fingerprint.source_item_id = e.source_item_id
        AND fingerprint.input_fingerprint = e.vacancy_revision)
    AND e.profile_id = :profile AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
    AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    AND e.criteria_hash = (SELECT criteria_hash FROM evaluation_profiles WHERE profile_id = :profile
      ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1)
    AND e.profile_version = (
      SELECT profile_version FROM evaluation_profiles
      WHERE profile_id = :profile ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1)
  ORDER BY e.evaluated_at DESC, e.id DESC LIMIT 1
) e ON TRUE
WHERE v.source_namespace = 'linkedin' AND si.listing_id ~ '^[0-9]{4,32}$'
ORDER BY v.id DESC LIMIT :limit OFFSET :offset
"""

def current_shortlist_ctes(profile_filter, for_source_report=False):
    # Shared between the vacancy page and the source report. The filter is a static SQL fragment.
    prefix = "," if for_source_report else "WITH"
    scope = "JOIN membership m ON m.vacancy_id = vs.vacancy_id" if for_source_report else ""
    return f"""
{prefix} current_profile AS (
  SELECT profile_id, profile_version, criteria_hash,
         row_number() OVER (PARTITION BY profile_id ORDER BY first_seen_at DESC,
                            profile_version DESC) AS profile_rank
  FROM evaluation_profiles WHERE {profile_filter}
), current_source AS (
  SELECT vs.vacancy_id, si.id AS source_item_id,
         row_number() OVER (PARTITION BY vs.vacancy_id ORDER BY si.id DESC) AS source_rank
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
  JOIN vacancies v ON v.id = vs.vacancy_id
  {scope}
  WHERE si.content_digest IS NOT DISTINCT FROM v.content_digest
), current_evaluation AS (
  SELECT e.id, e.profile_id, e.vacancy_id, e.profile_version, e.vacancy_revision,
         e.original_url, e.decision, e.role_classification, e.reasons,
         e.unknowns, e.preference_rank, e.evaluated_at,
         v.title, em.name AS employer,
         row_number() OVER (PARTITION BY e.profile_id, e.vacancy_id ORDER BY e.evaluated_at DESC,
                           e.id DESC) AS evaluation_rank
  FROM vacancy_evaluations e
  JOIN current_profile cp ON cp.profile_id = e.profile_id AND cp.profile_version = e.profile_version
      AND cp.criteria_hash = e.criteria_hash AND cp.profile_rank = 1
  JOIN current_source cs ON cs.vacancy_id = e.vacancy_id
      AND cs.source_item_id = e.source_item_id AND cs.source_rank = 1
  JOIN vacancies v ON v.id = e.vacancy_id
  JOIN employers em ON em.id = v.employer_id
  JOIN source_items si ON si.id = e.source_item_id
  WHERE e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
    AND EXISTS (SELECT 1 FROM vacancy_evaluation_inputs fingerprint
      WHERE fingerprint.vacancy_id = e.vacancy_id AND fingerprint.source_item_id = e.source_item_id
        AND fingerprint.input_fingerprint = e.vacancy_revision
        AND (fingerprint.expires_at IS NULL OR fingerprint.expires_at > now()))
    AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    AND e.country_eligibility = 'CONFIRMED'
    AND e.decision IN ('SUITABLE', 'NEEDS_REVIEW')
    AND e.role_classification IN ('PREFERRED', 'RESERVE')
    AND ((v.source_namespace LIKE 'greenhouse:%' AND si.input_version = 'greenhouse-board-v1')
      OR (v.source_namespace LIKE 'lever:%' AND si.input_version = 'lever-postings-v1')
      OR (v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2'))
      OR (v.source_namespace = 'himalayas' AND si.input_version = 'himalayas-search-v1'))
)
"""


def feedback_owner_sql(alias):
    # Static SQL alias only. Legacy ownership is an explicit private deployment binding.
    return f"({alias}.owner_subject = :owner OR ({alias}.context_version IS NULL AND :legacy_owner <> '' AND :owner = :legacy_owner))"


def review_context_sql(vacancy):
    # Static call-site expression, never interpolated request input. This token
    # describes the visible source state, not Java's evaluation revision or authorization.
    return f"""
SELECT state.*, snapshot.context AS review_context,
       encode(sha256(convert_to(snapshot.context::text,'UTF8')),'hex') AS context_hash
FROM (
 SELECT v.id AS vacancy_id, si.id AS source_item_id, cp.profile_version, cp.criteria_hash,
        e.id AS evaluation_id, e.vacancy_revision, e.policy_version, e.country_evidence_policy,
        i.input_fingerprint,
        CASE WHEN i.vacancy_id IS NULL THEN 'INPUT_REFRESH_REQUIRED'
             WHEN e.id IS NOT NULL THEN 'CURRENT'
             WHEN EXISTS(SELECT FROM vacancy_evaluations h WHERE h.vacancy_id=v.id AND h.profile_id=:profile)
                 THEN 'STALE' ELSE 'NOT_EVALUATED' END AS evaluation_state,
        v.source_namespace, si.input_version, v.content_digest,
        encode(sha256(convert_to(jsonb_build_array(v.title,v.location,card.source_item_id,
            card.advertised_title,card.advertised_employer,card.advertised_location,
            card.direction_evidence,card.parsed_direction,card.advertised_direction,dates.facts)::text,'UTF8')),'hex') AS display_hash
 FROM vacancies v
 LEFT JOIN vacancy_date_facts dates ON dates.vacancy_id=v.id
 JOIN LATERAL (
   SELECT si.id,si.input_version,si.listing_id,si.fetched_at FROM vacancy_sources vs
   JOIN source_items si ON si.id=vs.source_item_id
   WHERE vs.vacancy_id=v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
   ORDER BY si.id DESC LIMIT 1
 ) si ON TRUE
 LEFT JOIN LATERAL (SELECT profile_version,criteria_hash FROM evaluation_profiles WHERE profile_id=:profile
   ORDER BY first_seen_at DESC,profile_version DESC LIMIT 1) cp ON TRUE
 LEFT JOIN vacancy_evaluation_inputs i ON i.vacancy_id=v.id AND i.source_item_id=si.id
 LEFT JOIN LATERAL (
   SELECT e.id,e.vacancy_revision,e.policy_version,e.country_evidence_policy FROM vacancy_evaluations e
   WHERE e.vacancy_id=v.id AND e.source_item_id=si.id AND e.vacancy_revision=i.input_fingerprint
     AND e.profile_id=:profile AND e.profile_version=cp.profile_version AND e.criteria_hash=cp.criteria_hash
     AND e.policy_version=CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
     AND e.country_evidence_policy=CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace='linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
   ORDER BY e.evaluated_at DESC,e.id DESC LIMIT 1
 ) e ON TRUE
 LEFT JOIN LATERAL (
   SELECT card.source_item_id,card.advertised_title,card.advertised_employer,card.advertised_location,
          card.direction_evidence,card.parsed_direction,card.advertised_direction FROM vacancy_sources vs JOIN source_items observation ON observation.id=vs.source_item_id
   JOIN gmail_alert_cards card ON card.source_item_id=observation.id
   WHERE vs.vacancy_id=v.id AND observation.listing_id=si.listing_id
     AND ((si.input_version='linkedin-alert-v1' AND observation.id=si.id)
       OR(si.input_version IN ('linkedin-posting-content-v1','linkedin-posting-content-v2') AND observation.fetched_at<=si.fetched_at))
   ORDER BY observation.fetched_at DESC,observation.id DESC LIMIT 1
 ) card ON TRUE
 WHERE v.id={vacancy} AND ((v.source_namespace='linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2'))
   OR(v.source_namespace='himalayas' AND si.input_version='himalayas-search-v1')
   OR(v.source_namespace LIKE 'greenhouse:%' AND si.input_version='greenhouse-board-v1')
   OR(v.source_namespace LIKE 'lever:%' AND si.input_version='lever-postings-v1'))
) state
CROSS JOIN LATERAL (SELECT jsonb_build_object('version','review-v1','owner',CAST(:owner AS text),'profile',CAST(:profile AS text),
 'vacancy',state.vacancy_id,'source',state.source_item_id,'namespace',state.source_namespace,
 'inputVersion',state.input_version,'contentDigest',state.content_digest,'profileVersion',state.profile_version,
 'criteriaHash',state.criteria_hash,'evaluation',state.evaluation_id,'revision',state.vacancy_revision,
 'evaluationState',state.evaluation_state,'inputFingerprint',state.input_fingerprint,'displayHash',state.display_hash,
 'policyVersion',state.policy_version,'countryPolicy',state.country_evidence_policy) AS context) snapshot
"""


# Source/status filters apply before pagination and the total is computed from the same rows.
# Historical evaluations supply existence only; their assessment is never presented as current.
ROLE_LOCATION_SQL = "CASE WHEN enrichment.vacancy_id IS NOT NULL THEN coalesce(v.location,card.advertised_location) WHEN v.source_namespace='linkedin' THEN card.advertised_location ELSE v.location END"
SUMMARY_DATES_SQL = """jsonb_build_object('version',entries.date_facts->'version',
 'publication',entries.date_facts->'publication','firstStoredAt',entries.date_facts->'firstStoredAt',
 'availability',entries.date_facts->'availability',
 'publicationDisagreement',entries.date_facts->'publicationDisagreement',
 'evidenceLimitReached',entries.date_facts->'evidenceLimitReached')"""
SQL_TEMPLATE = f"""
WITH profile AS (
  SELECT profile_version, criteria_hash FROM evaluation_profiles WHERE profile_id = :profile
  ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
), observed AS MATERIALIZED (
  SELECT v.id AS vacancy_id, v.title, em.name AS employer, si.id AS source_item_id,
         si.source_namespace, si.input_version, i.original_url, i.application_url, i.expires_at,
         i.input_fingerprint, v.location, dates.facts AS date_facts,
         CASE WHEN v.source_namespace = 'linkedin' THEN 'LINKEDIN'
              WHEN v.source_namespace = 'himalayas' THEN 'HIMALAYAS' ELSE 'CAREER_BOARDS' END AS channel,
         e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
         e.vacancy_revision, e.country_eligibility, e.country_evidence, candidate.decision AS candidate_decision,
         coalesce(enrichment.company_name, card.advertised_employer) AS advertised_employer,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN v.title ELSE card.advertised_title END AS advertised_title,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN coalesce(v.location, card.advertised_location) ELSE card.advertised_location END AS advertised_location,
         work.status AS acquisition_status, work.reason AS acquisition_reason,
         enrichment.description_excerpt, enrichment.description_truncated, enrichment.posted_date_reported,
         enrichment.posted_relative, enrichment.date_precision,
         CASE WHEN enrichment.working_arrangement IN ('REMOTE','HYBRID','ONSITE') THEN enrichment.working_arrangement
              ELSE {working_arrangement_sql(ROLE_LOCATION_SQL)}
         END AS working_arrangement,
         enrichment.availability_status, enrichment.acquired_at, enrichment.description_source,
         CASE WHEN enrichment.vacancy_id IS NOT NULL THEN {advertised_location_sql('coalesce(v.location, card.advertised_location)')}
              WHEN v.source_namespace = 'linkedin' THEN coalesce(card.parsed_direction, card.advertised_direction, 'UNKNOWN')
              ELSE {advertised_location_sql('v.location')} END AS advertised_direction,
         f.id AS feedback_id, f.owner_decision, f.owner_reason, f.owner_reasons, f.evaluation_id AS feedback_evaluation_id,
         f.context_hash AS feedback_context_hash, f.context_version AS feedback_context_version,
         CASE WHEN i.vacancy_id IS NULL THEN 'INPUT_REFRESH_REQUIRED'
              WHEN e.id IS NOT NULL THEN 'CURRENT'
              WHEN EXISTS (SELECT 1 FROM vacancy_evaluations history
                WHERE history.vacancy_id = v.id AND history.profile_id = :profile) THEN 'STALE'
              ELSE 'NOT_EVALUATED' END AS evaluation_state
  FROM vacancies v JOIN employers em ON em.id = v.employer_id
  LEFT JOIN vacancy_date_facts dates ON dates.vacancy_id=v.id
  JOIN LATERAL (
    SELECT si.id, si.source_namespace, si.input_version, si.listing_id, si.fetched_at FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
    WHERE vs.vacancy_id = v.id AND si.content_digest IS NOT DISTINCT FROM v.content_digest
    ORDER BY si.id DESC LIMIT 1
  ) si ON TRUE
  LEFT JOIN vacancy_evaluation_inputs i ON i.vacancy_id = v.id AND i.source_item_id = si.id
  LEFT JOIN LATERAL (
    SELECT e.id, e.decision, e.role_classification, e.reasons, e.unknowns, e.profile_version,
           e.vacancy_revision, e.country_eligibility, e.country_evidence FROM vacancy_evaluations e JOIN profile p
      ON p.profile_version = e.profile_version AND p.criteria_hash = e.criteria_hash
    WHERE e.vacancy_id = v.id AND e.source_item_id = si.id AND e.vacancy_revision = i.input_fingerprint
      AND e.profile_id = :profile AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
      AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    ORDER BY e.evaluated_at DESC, e.id DESC LIMIT 1
  ) e ON TRUE
  LEFT JOIN linkedin_enrichment_work work ON work.vacancy_id = v.id
  LEFT JOIN linkedin_enrichment_evidence enrichment ON enrichment.vacancy_id = v.id AND enrichment.source_item_id = si.id
  LEFT JOIN vacancy_candidate_assessments candidate ON candidate.source_item_id = si.id
    AND candidate.policy_version = CASE WHEN v.source_namespace='himalayas' THEN 'himalayas-java-backend-v1' ELSE 'java-backend-candidate-v3' END
  LEFT JOIN LATERAL (
    SELECT card.advertised_employer, card.advertised_title,
           coalesce(card.advertised_location, card.direction_evidence) AS advertised_location,
           card.parsed_direction, card.advertised_direction FROM vacancy_sources vs JOIN source_items observation ON observation.id = vs.source_item_id
    JOIN gmail_alert_cards card ON card.source_item_id = observation.id
    WHERE vs.vacancy_id = v.id AND observation.listing_id = si.listing_id
      AND ((si.input_version = 'linkedin-alert-v1' AND observation.id = si.id)
        OR (si.input_version IN ('linkedin-posting-content-v1','linkedin-posting-content-v2') AND observation.fetched_at <= si.fetched_at))
    ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1
  ) card ON TRUE
  LEFT JOIN LATERAL (
    SELECT id, owner_decision, owner_reason, owner_reasons, evaluation_id, context_hash, context_version FROM review_feedback f
    WHERE vacancy_id = v.id AND profile_id = :profile AND {feedback_owner_sql('f')} ORDER BY id DESC LIMIT 1
  ) f ON TRUE
  WHERE ((v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2'))
     OR (v.source_namespace = 'himalayas' AND si.input_version = 'himalayas-search-v1')
     OR (v.source_namespace LIKE 'greenhouse:%' AND si.input_version = 'greenhouse-board-v1')
     OR (v.source_namespace LIKE 'lever:%' AND si.input_version = 'lever-postings-v1'))
), dated AS (
  SELECT *, CASE WHEN date_facts->'publication'->>'kind' IN ('TIMESTAMP','DATE_ONLY')
      AND NOT coalesce((date_facts->>'publicationDisagreement')::boolean,false)
      AND NOT coalesce((date_facts->>'evidenceLimitReached')::boolean,false)
      AND date_facts->'publication'->>'value' ~ '^[0-9]{{4}}-[0-9]{{2}}-[0-9]{{2}}($|T)'
      AND left(date_facts->'publication'->>'value',4)<>'0000'
      THEN left(date_facts->'publication'->>'value',10)::date END AS publication_day,
    (date_facts->>'firstStoredAt')::timestamptz AS first_stored_at
  FROM observed
), classified AS (
  SELECT *, (id IS NOT NULL AND decision IN ('SUITABLE','NEEDS_REVIEW')
      AND role_classification IN ('PREFERRED','RESERVE') AND country_eligibility = 'CONFIRMED'
      AND (expires_at IS NULL OR expires_at > now())) AS recommended
  FROM dated
), filtered AS MATERIALIZED (
  SELECT * FROM classified
  WHERE (:source = 'ALL' OR channel = :source)
    /* browse_filters */
    AND (expires_at IS NULL OR expires_at > now())
    AND (:status = 'ALL'
      OR (:status = 'SHORTLIST' AND recommended)
      OR (:status = 'CANDIDATES' AND input_fingerprint IS NOT NULL AND (role_classification IN ('PREFERRED','RESERVE')
           OR candidate_decision IN ('CANDIDATE','REVIEW')) AND decision IS DISTINCT FROM 'EXCLUDED')
      OR (:status = 'EXCLUDED' AND decision = 'EXCLUDED')
      OR (:status = 'UNASSESSED' AND evaluation_state <> 'CURRENT'))
)
SELECT entries.id, entries.vacancy_id,
       coalesce(entries.advertised_title, entries.title),
       coalesce(source_facts.facts->>'employer', entries.advertised_employer, nullif(nullif(entries.employer, 'Employer unknown'),'Employer not verified')),
       entries.original_url, entries.decision, entries.role_classification, entries.reasons::text,
       entries.unknowns::text, entries.profile_version, entries.vacancy_revision,
       entries.feedback_id, entries.owner_decision, entries.owner_reason, entries.feedback_evaluation_id,
       entries.channel, entries.evaluation_state, entries.country_eligibility, entries.candidate_decision,
       entries.recommended, entries.application_url, entries.location, entries.advertised_direction,
       entries.advertised_location, totals.total, entries.acquisition_status, entries.acquisition_reason,
       entries.description_excerpt, entries.description_truncated, entries.posted_date_reported, entries.posted_relative,
       entries.date_precision, entries.working_arrangement, entries.availability_status, entries.acquired_at::text, entries.description_source,
       (SELECT status FROM linkedin_enrichment_owner_status)::text AS enrichment_budget, entries.country_evidence,
       rc.context_hash, entries.feedback_context_hash, entries.feedback_context_version, {SUMMARY_DATES_SQL}::text, public.source_facts_projection(CASE WHEN entries.input_version='linkedin-posting-content-v2' THEN CASE WHEN source_facts.facts->>'version'='linkedin-salary-facts-v2' THEN source_facts.facts ELSE jsonb_build_object('version','linkedin-salary-facts-v2','salaryStatus','UNAVAILABLE') END ELSE source_facts.facts END,false)::text AS source_facts, public.review_reason_set(entries.owner_reason,entries.owner_reasons)::text AS owner_reasons, public.website_vacancy_cohort(NULL) AS cohort_state, public.website_vacancy_cohort(entries.vacancy_id) AS intake_cohort, entries.expires_at::text AS expires_at, entries.source_item_id AS comparison_source
FROM (SELECT count(*) AS total FROM filtered) totals
LEFT JOIN LATERAL (SELECT * FROM filtered ORDER BY /* publication_order */ LIMIT :limit OFFSET :offset) entries ON TRUE
LEFT JOIN public.source_item_facts source_facts ON source_facts.source_item_id=entries.source_item_id
LEFT JOIN LATERAL ({review_context_sql('entries.vacancy_id')}) rc ON TRUE
ORDER BY /* output_order */
"""

SQL = ordered_vacancy_sql(SQL_TEMPLATE.replace("/* browse_filters */", ""), "NEWEST")


def skills_browse_sql(template):
    """One statement snapshot for selection, totals, reasons and comparison evidence."""
    template = template.replace("WITH profile AS (", """WITH skills_access AS MATERIALIZED (
 SELECT public.skills_read(:rank_issuer,:rank_subject,:profile,'browse_access','{}'::jsonb,:legacy_owner) AS authorization
), profile AS (""",1)
    template = template.replace(", filtered AS MATERIALIZED (", ", skills_base AS MATERIALIZED (", 1)
    anchor = "\n)\nSELECT entries.id, entries.vacancy_id,"
    replacement = """
), skills_decisions AS MATERIALIZED (
 SELECT public.skills_read(:rank_issuer,:rank_subject,:profile,'exclusions',
  jsonb_build_object('vacancyIds',coalesce(jsonb_agg(vacancy_id),'[]')),:legacy_owner) decisions FROM skills_base
), skills_observed AS MATERIALIZED (
 SELECT b.*,d.decisions->b.vacancy_id::text AS skills_exclusion FROM skills_base b CROSS JOIN skills_decisions d
), filtered AS MATERIALIZED (
 SELECT * FROM skills_observed WHERE :skills_exact='true'
 OR (skills_exclusion->>'excluded')::boolean=(:skills='EXCLUDED')
)
SELECT entries.id, entries.vacancy_id,"""
    if anchor not in template:
        raise ValueError("Missing vacancy selection boundary")
    template = template.replace(anchor,replacement,1)
    template = template.replace("entries.source_item_id AS comparison_source", """entries.source_item_id AS comparison_source,
 entries.skills_exclusion::text, totals.skills_counts::text,
 CASE WHEN entries.vacancy_id IS NOT NULL THEN public.skills_read(:rank_issuer,:rank_subject,:profile,
 CASE WHEN :skills_exact='true' THEN 'card' ELSE 'card_summary' END,
 jsonb_build_object('vacancyId',entries.vacancy_id,'sourceId',entries.source_item_id)
 || CASE WHEN :expected_calculation='' THEN '{}'::jsonb ELSE jsonb_build_object('expectedCalculationId',:expected_calculation) END,
 :legacy_owner)::text END AS comparison""")
    template=template.replace("FROM (SELECT count(*) AS total FROM filtered) totals", """FROM (SELECT
 (SELECT count(*) FROM filtered) AS total,
 jsonb_build_object('normal',count(*) FILTER(WHERE NOT (skills_exclusion->>'excluded')::boolean),
 'excluded',count(*) FILTER(WHERE (skills_exclusion->>'excluded')::boolean)) AS skills_counts
 FROM skills_observed) totals CROSS JOIN skills_access""")
    # The authorization predicate is evaluated even for an empty base selection.
    head,separator,order=template.rpartition("\nORDER BY ")
    if not separator:
        raise ValueError("Missing vacancy output boundary")
    return head+"\nWHERE (skills_access.authorization->>'authorized')::boolean"+separator+order


def filtered_vacancy_sql(filters, cohort=None, actor=None):
    clauses, parameters = [], []
    if cohort in ("CURRENT", "HISTORICAL"):
        clauses.append("public.website_vacancy_cohort(vacancy_id) = :cohort")
        clauses.append("candidate_decision IS DISTINCT FROM 'NOT_CANDIDATE'")
        parameters.append(parameter("cohort",cohort))
    elif cohort == "DECISIONS":
        clauses.append("feedback_id IS NOT NULL")
    if filters["publication"]!="ALL":
        clauses.append("publication_day IS NOT NULL" if filters["publication"]=="KNOWN" else "publication_day IS NULL")
    for key, operator in (("publishedFrom",">="),("publishedTo","<=")):
        if filters[key]:
            clauses.append(f"publication_day {operator} CAST(:{key} AS date)")
            parameters.append(parameter(key,filters[key]))
    if filters["reviewed"]!="ALL":
        clauses.append("feedback_id IS NOT NULL" if filters["reviewed"]=="REVIEWED" else "feedback_id IS NULL")
    for key, expression in (("availability","coalesce(date_facts->'availability'->>'status','UNVERIFIED')"),
                             ("geography","advertised_direction"),("arrangement","working_arrangement")):
        if filters[key]!="ALL":
            clauses.append(f"{expression} = :{key}")
            parameters.append(parameter(key,filters[key]))
    if filters["ownerDecision"]=="NONE":
        clauses.append("feedback_id IS NULL")
    elif filters["ownerDecision"]!="ALL":
        clauses.append("owner_decision = :ownerDecision")
        parameters.append(parameter("ownerDecision",filters["ownerDecision"]))
    predicates = "AND " + " AND ".join(clauses) if clauses else ""
    template = SQL_TEMPLATE
    if cohort in ("CURRENT", "HISTORICAL", "DECISIONS"):
        template = template.replace("    AND (expires_at IS NULL OR expires_at > now())\n", "", 1)
    if actor is not None and cohort in ("CURRENT","DECISIONS") and filters["sort"] in ("SKILL_MATCH","DEFAULT"):
        template = template.replace("SELECT * FROM filtered ORDER BY", """SELECT filtered.*, match_order.ordinal AS skill_ordinal
            FROM filtered LEFT JOIN public.skills_match_order(:rank_issuer,:rank_subject,:profile) match_order
            USING(vacancy_id) ORDER BY match_order.ordinal NULLS LAST,""")
        template = template.replace("ORDER BY /* output_order */", "ORDER BY entries.skill_ordinal NULLS LAST, /* output_order */")
        parameters.extend([parameter("rank_issuer", actor[0]), parameter("rank_subject", actor[1])])
    if cohort in ("CURRENT","HISTORICAL"):
        predicates=predicates.replace("public.website_vacancy_cohort(vacancy_id) = :cohort", "true")
        template=template.replace("WHERE ((v.source_namespace", "WHERE public.website_vacancy_cohort(v.id)=:cohort AND ((v.source_namespace",1)
    template=template.replace("/* browse_filters */",predicates)
    if actor is not None:
        template=skills_browse_sql(template)
        if not any(p["name"]=="rank_issuer" for p in parameters):
            parameters.extend([parameter("rank_issuer",actor[0]),parameter("rank_subject",actor[1])])
    return ordered_vacancy_sql(template, filters["sort"]), parameters

# Exact owner/profile recovery uses the same projection, including supported expired
# observations. It never makes an expired observation a recommendation.
VACANCY_LOOKUP_SQL = SQL.replace(SUMMARY_DATES_SQL,"entries.date_facts").replace(
    "public.source_facts_projection(CASE WHEN entries.input_version='linkedin-posting-content-v2' THEN CASE WHEN source_facts.facts->>'version'='linkedin-salary-facts-v2' THEN source_facts.facts ELSE jsonb_build_object('version','linkedin-salary-facts-v2','salaryStatus','UNAVAILABLE') END ELSE source_facts.facts END,false)", "public.source_facts_projection(CASE WHEN entries.input_version='linkedin-posting-content-v2' THEN CASE WHEN source_facts.facts->>'version'='linkedin-salary-facts-v2' THEN source_facts.facts ELSE jsonb_build_object('version','linkedin-salary-facts-v2','salaryStatus','UNAVAILABLE') END ELSE source_facts.facts END,true)"
).replace(
    "WHERE ((v.source_namespace", "WHERE v.id = :vacancy_id AND ((v.source_namespace", 1
).replace("    AND (expires_at IS NULL OR expires_at > now())\n", "", 1)


INSERT_FEEDBACK_SQL = """
INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,
 owner_decision,owner_reason,owner_subject,source_item_id,context_version,context_hash,review_context)
SELECT CAST(:request AS uuid),ctx.vacancy_id,ctx.evaluation_id,:profile,ctx.profile_version,ctx.vacancy_revision,
 :decision,:reason,:owner,ctx.source_item_id,'review-v1',ctx.context_hash,ctx.review_context
FROM (""" + review_context_sql(":vacancy") + """) ctx WHERE ctx.context_hash=:context_hash
ON CONFLICT(request_id) DO NOTHING
"""
INSERT_FEEDBACK_ACCOUNT_SQL = INSERT_FEEDBACK_SQL.replace(
    "WHERE ctx.context_hash=:context_hash",
    "WHERE ctx.context_hash=:context_hash AND EXISTS (SELECT 1 FROM "
    "public.account_actor_for_cognito(:issuer,:subject,:profile,'DECIDE') actor "
    "WHERE actor.feedback_namespace=:owner)")
# Legacy scalar INSERT remains usable; both forms share the same context/DECIDE guards.
INSERT_FEEDBACK_SET_SQL = INSERT_FEEDBACK_SQL.replace(
    "owner_decision,owner_reason,owner_subject", "owner_decision,owner_reason,owner_reasons,owner_subject"
).replace(":decision,:reason,:owner", ":decision,:reason,CAST(:selected_reasons AS jsonb),:owner")
INSERT_FEEDBACK_ACCOUNT_SET_SQL = INSERT_FEEDBACK_ACCOUNT_SQL.replace(
    "owner_decision,owner_reason,owner_subject", "owner_decision,owner_reason,owner_reasons,owner_subject"
).replace(":decision,:reason,:owner", ":decision,:reason,CAST(:selected_reasons AS jsonb),:owner")
READ_FEEDBACK_SQL = """
SELECT id,vacancy_id,profile_id,context_hash::text,owner_decision,owner_reason,evaluation_id,public.review_reason_set(owner_reason,owner_reasons)::text
FROM review_feedback WHERE request_id=CAST(:request AS uuid) AND owner_subject=:owner
"""

REASONS = {
    "INTERESTED": (None,),
    "NOT_INTERESTED": ("ROLE_MISMATCH", "SENIORITY", "LOCATION_OR_WORK_COUNTRY", "REMOTE_POLICY",
                       "SALARY", "TECH_STACK", "COMPANY_OR_BUSINESS_MODEL", "OTHER"),
    "NEED_MORE_INFO": ("WORK_COUNTRY_UNCONFIRMED", "SALARY_UNKNOWN", "REMOTE_POLICY_UNKNOWN",
                       "ROLE_DETAILS_UNKNOWN", "OTHER"),
}

YIELD_SQL = """
WITH active_sources AS (
  SELECT platform, region, source_id,
         CASE WHEN platform = 'GREENHOUSE' THEN 'greenhouse:' || source_id
              WHEN platform = 'LEVER' THEN 'lever:' || region || ':' || source_id END AS namespace
  FROM verified_source_registry WHERE active AND status = 'VERIFIED'
  ORDER BY platform, region, source_id LIMIT :limit OFFSET :offset
), profiles AS (
  SELECT names.profile_id, registered.profile_version, registered.criteria_hash
  FROM (VALUES ('alex-de'), ('alex-at')) AS names(profile_id)
  LEFT JOIN LATERAL (
    SELECT profile_version, criteria_hash FROM evaluation_profiles
    WHERE profile_id = names.profile_id
    ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
  ) registered ON TRUE
), current_source AS (
  SELECT vs.vacancy_id, si.id AS source_item_id,
         row_number() OVER (PARTITION BY vs.vacancy_id ORDER BY si.id DESC) AS rank
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
  JOIN vacancies v ON v.id = vs.vacancy_id
  WHERE si.content_digest IS NOT DISTINCT FROM v.content_digest
), source_vacancies AS (
  SELECT DISTINCT si.source_namespace, vs.vacancy_id
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
), current_evaluations AS (
  SELECT DISTINCT ON (si.source_namespace, e.vacancy_id, e.profile_id)
         si.source_namespace, e.vacancy_id, e.profile_id, e.profile_version,
         e.decision, e.role_classification, e.country_eligibility, e.reasons, e.unknowns
  FROM current_source cs JOIN source_items si ON si.id = cs.source_item_id
  JOIN vacancies v ON v.id = cs.vacancy_id
  JOIN vacancy_evaluations e ON e.vacancy_id = cs.vacancy_id AND e.source_item_id = cs.source_item_id
  JOIN profiles p ON p.profile_id = e.profile_id AND p.profile_version = e.profile_version
                 AND p.criteria_hash = e.criteria_hash
  WHERE cs.rank = 1 AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
    AND EXISTS (SELECT 1 FROM vacancy_evaluation_inputs fingerprint
      WHERE fingerprint.vacancy_id = e.vacancy_id AND fingerprint.source_item_id = e.source_item_id
        AND fingerprint.input_fingerprint = e.vacancy_revision
        AND (fingerprint.expires_at IS NULL OR fingerprint.expires_at > now()))
    AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
  ORDER BY si.source_namespace, e.vacancy_id, e.profile_id, e.evaluated_at DESC, e.id DESC
), rows AS (
  SELECT s.namespace, p.profile_id, p.profile_version,
         (SELECT count(DISTINCT si.listing_id) FROM source_items si
          WHERE si.source_namespace = s.namespace) AS observed,
         (SELECT count(*) FROM source_vacancies sv WHERE sv.source_namespace = s.namespace) AS stored,
         (SELECT count(*) FROM current_evaluations e WHERE e.source_namespace = s.namespace
          AND e.profile_id = p.profile_id) AS evaluated,
         (SELECT count(*) FROM current_evaluations e WHERE e.source_namespace = s.namespace
          AND e.profile_id = p.profile_id AND e.decision = 'EXCLUDED') AS excluded,
         (SELECT count(*) FROM current_evaluations e WHERE e.source_namespace = s.namespace
          AND e.profile_id = p.profile_id AND e.country_eligibility = 'UNKNOWN') AS country_unknown,
         (SELECT count(*) FROM current_evaluations e WHERE e.source_namespace = s.namespace
          AND e.profile_id = p.profile_id AND e.role_classification = 'UNMATCHED') AS role_unmatched,
         (SELECT count(*) FROM current_evaluations e WHERE e.source_namespace = s.namespace
          AND e.profile_id = p.profile_id AND e.country_eligibility = 'CONFIRMED'
          AND e.decision IN ('SUITABLE', 'NEEDS_REVIEW')
          AND e.role_classification IN ('PREFERRED', 'RESERVE')) AS shortlisted,
         (SELECT coalesce(jsonb_object_agg(code, occurrences), '{}'::jsonb) FROM (
            SELECT code, count(*) AS occurrences FROM current_evaluations e
            CROSS JOIN LATERAL jsonb_array_elements_text(e.reasons) AS code
            WHERE e.source_namespace = s.namespace AND e.profile_id = p.profile_id
              AND e.decision = 'EXCLUDED'
              AND code IN ('EXPLICIT_TITLE_EXCLUSION', 'EXPLICIT_ARRANGEMENT_EXCLUSION',
                           'EXPLICIT_COUNTRY_EXCLUSION') GROUP BY code) reasons) AS exclusions,
         (SELECT coalesce(jsonb_object_agg(code, occurrences), '{}'::jsonb) FROM (
            SELECT code, count(*) AS occurrences FROM current_evaluations e
            CROSS JOIN LATERAL jsonb_array_elements_text(e.unknowns) AS code
            WHERE e.source_namespace = s.namespace AND e.profile_id = p.profile_id
              GROUP BY code) unknowns) AS unknowns
  FROM active_sources s CROSS JOIN profiles p WHERE p.profile_id = :profile
), overlap AS (
  SELECT count(*) AS overlapping FROM (
    SELECT sv.vacancy_id FROM source_vacancies sv
    JOIN verified_source_registry r ON r.active AND r.status = 'VERIFIED'
      AND sv.source_namespace = CASE WHEN r.platform = 'GREENHOUSE' THEN 'greenhouse:' || r.source_id
             WHEN r.platform = 'LEVER' THEN 'lever:' || r.region || ':' || r.source_id END
    GROUP BY sv.vacancy_id HAVING count(DISTINCT sv.source_namespace) > 1
  ) shared
)
SELECT namespace, profile_id, profile_version, observed, stored, evaluated, excluded,
       country_unknown, role_unmatched, shortlisted, exclusions::text, unknowns::text,
       (SELECT overlapping FROM overlap), CURRENT_TIMESTAMP::text
FROM rows ORDER BY namespace, profile_id
"""

QUALITY_SQL = """
WITH active_sources AS (
  SELECT CASE WHEN platform = 'GREENHOUSE' THEN 'greenhouse:' || source_id
              WHEN platform = 'LEVER' THEN 'lever:' || region || ':' || source_id END AS namespace
  FROM verified_source_registry WHERE active AND status = 'VERIFIED'
), stored AS (
  SELECT DISTINCT vs.vacancy_id
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
  JOIN active_sources a ON a.namespace = si.source_namespace
), current_profile AS (
  SELECT profile_version, criteria_hash FROM evaluation_profiles
  WHERE profile_id = :profile ORDER BY first_seen_at DESC, profile_version DESC LIMIT 1
), current_source AS (
  SELECT vs.vacancy_id, si.id AS source_item_id,
         row_number() OVER (PARTITION BY vs.vacancy_id ORDER BY si.id DESC) AS source_rank
  FROM vacancy_sources vs JOIN source_items si ON si.id = vs.source_item_id
  JOIN vacancies v ON v.id = vs.vacancy_id
  WHERE si.content_digest IS NOT DISTINCT FROM v.content_digest
), current_evaluation AS (
  SELECT DISTINCT ON (e.vacancy_id) e.vacancy_id, e.id, e.decision,
         e.role_classification, e.country_eligibility, e.reasons, e.unknowns,
         e.original_url, v.title
  FROM vacancy_evaluations e JOIN current_profile p
    ON p.profile_version = e.profile_version AND p.criteria_hash = e.criteria_hash
  JOIN current_source cs ON cs.vacancy_id = e.vacancy_id
    AND cs.source_item_id = e.source_item_id AND cs.source_rank = 1
  JOIN source_items si ON si.id = e.source_item_id
  JOIN active_sources a ON a.namespace = si.source_namespace
  JOIN vacancies v ON v.id = e.vacancy_id
  WHERE e.profile_id = :profile AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
    AND EXISTS (SELECT 1 FROM vacancy_evaluation_inputs fingerprint
      WHERE fingerprint.vacancy_id = e.vacancy_id AND fingerprint.source_item_id = e.source_item_id
        AND fingerprint.input_fingerprint = e.vacancy_revision
        AND (fingerprint.expires_at IS NULL OR fingerprint.expires_at > now()))
    AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    AND ((v.source_namespace LIKE 'greenhouse:%' AND si.input_version = 'greenhouse-board-v1')
      OR (v.source_namespace LIKE 'lever:%' AND si.input_version = 'lever-postings-v1')
      OR (v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2'))
      OR (v.source_namespace = 'himalayas' AND si.input_version = 'himalayas-search-v1'))
  ORDER BY e.vacancy_id, e.evaluated_at DESC, e.id DESC
), classified AS (
  SELECT s.vacancy_id, e.id AS evaluation_id, e.decision, e.reasons, e.unknowns,
         e.original_url, e.title,
    CASE WHEN e.id IS NULL THEN 'UNEVALUATED'
         WHEN e.role_classification = 'UNMATCHED' THEN 'ROLE_UNMATCHED'
         WHEN e.decision = 'EXCLUDED' THEN 'EXCLUDED'
         WHEN e.country_eligibility <> 'CONFIRMED' THEN 'COUNTRY_UNCONFIRMED'
         WHEN e.decision IN ('SUITABLE','NEEDS_REVIEW')
              AND e.role_classification IN ('PREFERRED','RESERVE') THEN 'SHORTLISTED'
         ELSE 'OTHER' END AS stage,
    (e.role_classification IN ('PREFERRED','RESERVE')) AS role_relevant
  FROM stored s LEFT JOIN current_evaluation e ON e.vacancy_id = s.vacancy_id
), latest_feedback AS (
  SELECT DISTINCT ON (f.vacancy_id) f.vacancy_id, f.owner_decision, f.owner_reason
  FROM review_feedback f JOIN stored s ON s.vacancy_id = f.vacancy_id
  WHERE f.profile_id = :profile AND @FEEDBACK_OWNER@ ORDER BY f.vacancy_id, f.id DESC
), feedback_counts AS (
  SELECT owner_decision, owner_reason, count(*) AS n FROM latest_feedback
  GROUP BY owner_decision, owner_reason
), registered_versions AS (
  SELECT profile_version, criteria_hash,
         row_number() OVER (ORDER BY first_seen_at DESC, profile_version DESC) AS version_rank
  FROM evaluation_profiles WHERE profile_id = :profile
), comparison_stored AS (
  SELECT vacancy_id FROM stored ORDER BY vacancy_id LIMIT 1001
), version_evaluations AS (
  SELECT e.id, e.vacancy_id, rv.version_rank, e.source_item_id, e.vacancy_revision,
         e.policy_version, e.country_evidence_policy, e.decision, e.role_classification,
         e.country_eligibility,
         count(*) OVER (PARTITION BY e.vacancy_id, rv.version_rank) AS variants
  FROM comparison_stored s JOIN vacancy_evaluations e ON e.vacancy_id = s.vacancy_id
  JOIN registered_versions rv ON rv.profile_version = e.profile_version
    AND rv.criteria_hash = e.criteria_hash AND rv.version_rank <= 2
  JOIN current_source cs ON cs.vacancy_id = e.vacancy_id
    AND cs.source_item_id = e.source_item_id AND cs.source_rank = 1
  JOIN source_items si ON si.id = e.source_item_id
  JOIN active_sources a ON a.namespace = si.source_namespace
  JOIN vacancies v ON v.id = e.vacancy_id
  WHERE e.profile_id = :profile AND e.policy_version = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'rules-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id) ELSE 'rules-v3' END
    AND EXISTS (SELECT 1 FROM vacancy_evaluation_inputs fingerprint
      WHERE fingerprint.vacancy_id = e.vacancy_id AND fingerprint.source_item_id = e.source_item_id
        AND fingerprint.input_fingerprint = e.vacancy_revision
        AND (fingerprint.expires_at IS NULL OR fingerprint.expires_at > now()))
    AND e.country_evidence_policy = CASE WHEN v.source_namespace='himalayas' AND e.policy_version='rules-himalayas-facts-v1' THEN 'country-himalayas-facts-v1' WHEN v.source_namespace = 'linkedin' THEN 'country-linkedin-v1' ELSE 'country-v1' END
    AND ((v.source_namespace LIKE 'greenhouse:%' AND si.input_version = 'greenhouse-board-v1')
      OR (v.source_namespace LIKE 'lever:%' AND si.input_version = 'lever-postings-v1')
      OR (v.source_namespace = 'linkedin' AND si.input_version IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2'))
      OR (v.source_namespace = 'himalayas' AND si.input_version = 'himalayas-search-v1'))
), matched_versions AS (
  SELECT newer.id AS newer_id, older.id AS older_id,
         (newer.decision IN ('SUITABLE','NEEDS_REVIEW')
          AND newer.role_classification IN ('PREFERRED','RESERVE')
          AND newer.country_eligibility = 'CONFIRMED') AS newer_shortlisted,
         (older.decision IN ('SUITABLE','NEEDS_REVIEW')
          AND older.role_classification IN ('PREFERRED','RESERVE')
          AND older.country_eligibility = 'CONFIRMED') AS older_shortlisted
  FROM version_evaluations newer JOIN version_evaluations older
    ON newer.vacancy_id = older.vacancy_id AND newer.version_rank = 1
    AND older.version_rank = 2 AND newer.source_item_id = older.source_item_id
    AND newer.vacancy_revision = older.vacancy_revision
    AND newer.policy_version = older.policy_version
    AND newer.country_evidence_policy = older.country_evidence_policy
  WHERE newer.variants = 1 AND older.variants = 1
), paired_decisions AS (
  SELECT m.*,
         (SELECT f.owner_decision FROM review_feedback f
          WHERE f.evaluation_id = m.newer_id AND f.profile_id = :profile AND @FEEDBACK_OWNER@
          ORDER BY f.id DESC LIMIT 1) AS newer_feedback,
         (SELECT f.owner_decision FROM review_feedback f
          WHERE f.evaluation_id = m.older_id AND f.profile_id = :profile AND @FEEDBACK_OWNER@
          ORDER BY f.id DESC LIMIT 1) AS older_feedback
  FROM matched_versions m
), comparison_metrics AS (
  SELECT count(*) AS paired,
         count(*) FILTER (WHERE newer_feedback IS NOT NULL AND older_feedback IS NOT NULL)
           AS paired_feedback,
         count(*) FILTER (WHERE newer_shortlisted) AS newer_shortlisted,
         count(*) FILTER (WHERE older_shortlisted) AS older_shortlisted,
         count(*) FILTER (WHERE newer_feedback = 'INTERESTED'
                           AND older_feedback IS NOT NULL) AS newer_interested,
         count(*) FILTER (WHERE older_feedback = 'INTERESTED'
                           AND newer_feedback IS NOT NULL) AS older_interested
  FROM paired_decisions
), processing_versions AS (
  SELECT coalesce(jsonb_object_agg(input_version,n),'{}'::jsonb)::text AS versions FROM (
    SELECT si.input_version, count(DISTINCT s.vacancy_id) AS n
    FROM comparison_stored s JOIN current_source cs ON cs.vacancy_id = s.vacancy_id
      AND cs.source_rank = 1
    JOIN source_items si ON si.id = cs.source_item_id
    JOIN active_sources a ON a.namespace = si.source_namespace
    GROUP BY si.input_version
  ) counts
), source_overlap AS (
  SELECT count(*) AS n FROM (
    SELECT vs.vacancy_id FROM vacancy_sources vs
    JOIN source_items si ON si.id = vs.source_item_id
    JOIN active_sources a ON a.namespace = si.source_namespace
    GROUP BY vs.vacancy_id HAVING count(DISTINCT si.source_namespace) > 1
  ) shared
), examples AS (
  SELECT stage, title, original_url FROM (
    SELECT stage, title, original_url,
      row_number() OVER (PARTITION BY stage ORDER BY vacancy_id) AS example_rank
    FROM classified WHERE evaluation_id IS NOT NULL
  ) ranked WHERE example_rank <= 3
)
SELECT (SELECT count(*) FROM stored),
       (SELECT count(*) FROM classified WHERE role_relevant),
       (SELECT count(*) FROM classified WHERE stage = 'SHORTLISTED'),
       (SELECT coalesce(jsonb_object_agg(stage,n),'{}'::jsonb)::text FROM
          (SELECT stage,count(*) AS n FROM classified GROUP BY stage) stages),
       (SELECT coalesce(jsonb_object_agg(code,n),'{}'::jsonb)::text FROM
          (SELECT code,count(*) AS n FROM classified c
           CROSS JOIN LATERAL jsonb_array_elements_text(c.reasons) code
           WHERE c.decision = 'EXCLUDED' GROUP BY code) reasons),
       (SELECT coalesce(jsonb_object_agg(code,n),'{}'::jsonb)::text FROM
          (SELECT code,count(*) AS n FROM classified c
           CROSS JOIN LATERAL jsonb_array_elements_text(c.unknowns) code
           GROUP BY code) unknowns),
       (SELECT count(*) FROM latest_feedback),
       (SELECT coalesce(jsonb_agg(jsonb_build_object('decision',owner_decision,
         'reason',owner_reason,'count',n)),'[]'::jsonb)::text FROM feedback_counts),
       (SELECT coalesce(jsonb_agg(jsonb_build_object('stage',stage,'title',title,
         'url',original_url)),'[]'::jsonb)::text FROM examples),
       (SELECT n FROM source_overlap),
       (SELECT profile_version FROM current_profile), CURRENT_TIMESTAMP::text,
       (SELECT profile_version FROM registered_versions WHERE version_rank = 2),
       (SELECT criteria_hash FROM registered_versions WHERE version_rank = 1) IS DISTINCT FROM
         (SELECT criteria_hash FROM registered_versions WHERE version_rank = 2),
       (SELECT count(*) FROM comparison_stored),
       (SELECT count(DISTINCT vacancy_id) FROM version_evaluations WHERE version_rank = 1),
       (SELECT count(DISTINCT vacancy_id) FROM version_evaluations WHERE version_rank = 2),
       (SELECT paired FROM comparison_metrics),
       (SELECT paired_feedback FROM comparison_metrics),
       (SELECT newer_shortlisted FROM comparison_metrics),
       (SELECT older_shortlisted FROM comparison_metrics),
       (SELECT newer_interested FROM comparison_metrics),
       (SELECT older_interested FROM comparison_metrics),
       (SELECT versions FROM processing_versions)
"""
QUALITY_SQL = QUALITY_SQL.replace('@FEEDBACK_OWNER@', feedback_owner_sql('f'))


SOURCE_REPORT_CHANNELS = {
    "LINKEDIN": "LinkedIn",
    "HIMALAYAS": "Himalayas",
    "CAREER_BOARDS": "Verified company career boards",
}
REPORT_GEOGRAPHIES = {"ALL", "GERMANY", "AUSTRIA", "REMOTE_EUROPE", "REMOTE_WORLDWIDE", "UNKNOWN"}
MAX_REPORT_OBSERVATIONS = 5000
MAX_REPORT_EMPLOYERS = 50

REPORT_SOURCE_NAMESPACES = """
, boards AS (
  SELECT employer_name, platform, region, source_id,
         CASE WHEN platform = 'GREENHOUSE' THEN 'greenhouse:' || source_id
              ELSE 'lever:' || region || ':' || source_id END AS namespace
  FROM verified_source_registry
  WHERE status = 'VERIFIED' AND ((platform = 'GREENHOUSE' AND region = 'global') OR platform = 'LEVER')
), source_namespaces AS (
  SELECT 'linkedin:gmail' AS namespace, 'linkedin-alert-v1' AS input_version, 'LINKEDIN' AS channel,
         NULL::text AS employer_name
  UNION ALL SELECT 'linkedin:brightdata', 'linkedin-posting-content-v1', 'LINKEDIN', NULL
  UNION ALL SELECT 'linkedin:brightdata', 'linkedin-posting-content-v2', 'LINKEDIN', NULL
  UNION ALL SELECT 'himalayas', 'himalayas-search-v1', 'HIMALAYAS', NULL
  UNION ALL SELECT namespace,
                   CASE WHEN platform = 'GREENHOUSE' THEN 'greenhouse-board-v1' ELSE 'lever-postings-v1' END,
                   'CAREER_BOARDS', employer_name FROM boards
)
"""

ADVERTISED_DIRECTION_SQL = """
CASE
  WHEN c.namespace = 'linkedin:brightdata' AND c.content_digest = v.content_digest THEN
    """ + advertised_location_sql("coalesce(v.location, card.advertised_location, card.direction_evidence)") + """
  WHEN c.namespace = 'linkedin:gmail' THEN coalesce(card.parsed_direction, card.advertised_direction)
  WHEN c.namespace = v.source_namespace AND c.content_digest = v.content_digest THEN
    """ + advertised_location_sql("v.location") + """
END
"""

SOURCE_REPORT_SQL = """
WITH report_period AS (
  SELECT statement_timestamp() AS as_of
)
""" + REPORT_SOURCE_NAMESPACES + """
, recent_observations AS MATERIALIZED (
  SELECT vs.vacancy_id, si.id AS source_item_id, si.fetched_at, si.content_digest,
         sn.namespace, sn.channel, sn.employer_name
  FROM source_namespaces sn
  JOIN source_items si ON si.source_namespace = sn.namespace AND si.input_version = sn.input_version
  JOIN vacancy_sources vs ON vs.source_item_id = si.id
  CROSS JOIN report_period p
  WHERE si.created_at BETWEEN p.as_of - (:days * interval '24 hours') AND p.as_of
  LIMIT (:cohort_limit + 1)
), first_channels AS MATERIALIZED (
  SELECT DISTINCT r.vacancy_id, r.channel
  FROM recent_observations r CROSS JOIN report_period p
  WHERE NOT EXISTS (
    SELECT 1 FROM vacancy_sources prior
    JOIN source_items si ON si.id = prior.source_item_id
    JOIN source_namespaces sn ON sn.namespace = si.source_namespace AND sn.input_version = si.input_version
    WHERE prior.vacancy_id = r.vacancy_id AND sn.channel = r.channel
      AND si.created_at < p.as_of - (:days * interval '24 hours')
  )
), cohort AS (
  SELECT DISTINCT ON (r.vacancy_id, r.namespace) r.*
  FROM recent_observations r JOIN first_channels f USING (vacancy_id, channel)
  ORDER BY r.vacancy_id, r.namespace, r.fetched_at DESC, r.source_item_id DESC
), evidence AS (
  SELECT c.*, a.decision = 'CANDIDATE' AS candidate, a.policy_version AS assessment_version,
         a.decision AS assessment_decision,
         (a.policy_version = 'java-backend-candidate-v3' OR a.decision IN ('CANDIDATE','REVIEW')) AS assessment_compatible,
    """ + ADVERTISED_DIRECTION_SQL + """ AS advertised
  FROM cohort c JOIN vacancies v ON v.id = c.vacancy_id
  LEFT JOIN LATERAL (
    SELECT card.parsed_direction, card.advertised_direction, card.advertised_location, card.direction_evidence
    FROM vacancy_sources vs JOIN source_items observation ON observation.id = vs.source_item_id
    JOIN gmail_alert_cards card ON card.source_item_id = observation.id
    JOIN source_items assessed ON assessed.id = c.source_item_id
    WHERE vs.vacancy_id = c.vacancy_id AND c.channel = 'LINKEDIN'
      AND observation.source_namespace = 'linkedin:gmail' AND observation.listing_id = assessed.listing_id
      AND (observation.id = c.source_item_id
        OR (c.namespace = 'linkedin:brightdata' AND observation.fetched_at <= c.fetched_at))
    ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1
  ) card ON TRUE
  LEFT JOIN LATERAL (
    SELECT a.policy_version, a.decision FROM vacancy_candidate_assessments a
    WHERE a.source_item_id = c.source_item_id
      AND a.policy_version IN ('java-backend-candidate-v3','java-backend-candidate-v2')
    ORDER BY CASE WHEN a.policy_version = 'java-backend-candidate-v3' THEN 0 ELSE 1 END LIMIT 1
  ) a ON TRUE
), geography AS (
  SELECT vacancy_id, CASE WHEN count(DISTINCT advertised) FILTER (WHERE advertised <> 'UNKNOWN') = 1
       THEN min(advertised) FILTER (WHERE advertised <> 'UNKNOWN') ELSE 'UNKNOWN' END AS advertised
  FROM evidence GROUP BY vacancy_id
), selected AS MATERIALIZED (
  SELECT e.* FROM evidence e JOIN geography g USING (vacancy_id)
  WHERE :geography = 'ALL' OR g.advertised = :geography
), membership AS (
  SELECT vacancy_id, count(DISTINCT channel) AS channels FROM selected GROUP BY vacancy_id
)
""" + current_shortlist_ctes("profile_id IN ('alex-de', 'alex-at')", for_source_report=True) + """
, shortlist AS MATERIALIZED (
  SELECT e.vacancy_id, bool_or(e.profile_id = 'alex-de') AS de, bool_or(e.profile_id = 'alex-at') AS at
  FROM current_evaluation e JOIN membership m USING (vacancy_id)
  WHERE e.evaluation_rank = 1 GROUP BY e.vacancy_id
), assessment_scopes AS (
  SELECT e.*, scope.namespace AS grouping_namespace, scope.employer_name AS grouping_employer
  FROM selected e CROSS JOIN LATERAL (
    SELECT NULL::text AS namespace,NULL::text AS employer_name
    UNION ALL SELECT e.namespace,e.employer_name WHERE e.channel='CAREER_BOARDS'
  ) scope
), vacancy_assessments AS (
  SELECT channel,grouping_namespace AS namespace,grouping_employer AS employer_name,vacancy_id,
    bool_or(candidate) AS candidate,
    bool_or(candidate AND assessment_version='java-backend-candidate-v3') AS v3_candidate,
    bool_or(assessment_compatible AND assessment_decision='REVIEW') AS review,
    bool_or(assessment_compatible AND assessment_decision='NOT_CANDIDATE') AS not_candidate
  FROM assessment_scopes GROUP BY channel,grouping_namespace,grouping_employer,vacancy_id
), counts AS (
  SELECT e.channel,e.namespace,e.employer_name,count(*) AS vacancies,
    count(*) FILTER (WHERE e.candidate) AS candidates,
    count(*) FILTER (WHERE e.candidate AND coalesce(e.v3_candidate,false)) AS "candidateV3",
    count(*) FILTER (WHERE e.candidate AND NOT coalesce(e.v3_candidate,false)) AS "candidateLegacyV2",
    count(*) FILTER (WHERE NOT coalesce(e.candidate,false) AND e.review) AS "candidateReview",
    count(*) FILTER (WHERE NOT coalesce(e.candidate,false) AND NOT coalesce(e.review,false) AND e.not_candidate) AS "notCandidate",
    count(*) FILTER (WHERE NOT coalesce(e.candidate,false) AND NOT coalesce(e.review,false)
                    AND NOT coalesce(e.not_candidate,false)) AS "candidateUnknown",
    count(*) FILTER (WHERE s.de) AS "shortlistDe",count(*) FILTER (WHERE s.at) AS "shortlistAt",
    count(*) FILTER (WHERE m.channels=1) AS "channelOnly"
  FROM vacancy_assessments e JOIN membership m USING(vacancy_id)
  LEFT JOIN shortlist s USING(vacancy_id) GROUP BY e.channel,e.namespace,e.employer_name
), employer_rows AS (
  SELECT * FROM counts WHERE channel = 'CAREER_BOARDS' AND namespace IS NOT NULL
  ORDER BY employer_name, namespace LIMIT :employer_limit
)
SELECT jsonb_build_object(
  'total', (SELECT count(*) FROM membership),
  'overlap', (SELECT count(*) FROM membership WHERE channels > 1),
  'asOf', (SELECT as_of FROM report_period),
  'assessmentVersions', (SELECT coalesce(json_agg(v),'[]') FROM (SELECT channel,assessment_version AS version,
      assessment_decision AS decision,count(DISTINCT source_item_id) AS observations
      FROM selected GROUP BY channel,assessment_version,assessment_decision) v),
  'cohortExceeded', (SELECT count(*) > :cohort_limit FROM recent_observations),
  'employersTruncated', (SELECT count(*) > :employer_limit FROM counts
                        WHERE channel = 'CAREER_BOARDS' AND namespace IS NOT NULL),
  'channels', (SELECT coalesce(json_agg(counts ORDER BY channel), '[]') FROM counts WHERE namespace IS NULL),
  'employers', (SELECT coalesce(json_agg(employer_rows ORDER BY employer_name, namespace), '[]') FROM employer_rows)
)::text
"""


MARKET_GEOGRAPHIES = {
    "GERMANY": "Germany",
    "AUSTRIA": "Austria",
    "REMOTE_EUROPE": "Remote Europe",
    "REMOTE_WORLDWIDE": "Remote Worldwide",
    "UNKNOWN": "Unknown",
}

MARKET_ANALYSIS_SQL = """
WITH berlin_clock AS (
  SELECT date_trunc('month', statement_timestamp() AT TIME ZONE 'Europe/Berlin') AS month_start
), months AS (
  SELECT to_char(month_start - n * interval '1 month', 'YYYY-MM') AS month,
    (month_start - n * interval '1 month') AT TIME ZONE 'Europe/Berlin' AS starts_at,
    (month_start - (n - 1) * interval '1 month') AT TIME ZONE 'Europe/Berlin' AS ends_at
  FROM berlin_clock CROSS JOIN (VALUES (1), (2)) AS offsets(n)
)
""" + REPORT_SOURCE_NAMESPACES + """
, observations AS MATERIALIZED (
  SELECT m.month, vs.vacancy_id, si.id AS source_item_id, si.fetched_at, si.content_digest,
         sn.namespace, sn.channel, sn.employer_name
  FROM months m
  JOIN source_items si ON si.created_at >= m.starts_at AND si.created_at < m.ends_at
  JOIN source_namespaces sn ON sn.namespace = si.source_namespace AND sn.input_version = si.input_version
  JOIN vacancy_sources vs ON vs.source_item_id = si.id
  LIMIT (:observation_limit + 1)
), first_channels AS MATERIALIZED (
  SELECT o.vacancy_id, o.channel, min(o.month) AS month
  FROM observations o
  WHERE NOT EXISTS (
    SELECT 1 FROM vacancy_sources prior
    JOIN source_items si ON si.id = prior.source_item_id
    JOIN source_namespaces sn ON sn.namespace = si.source_namespace AND sn.input_version = si.input_version
    WHERE prior.vacancy_id = o.vacancy_id AND sn.channel = o.channel
      AND si.created_at < (SELECT min(starts_at) FROM months)
  )
  GROUP BY o.vacancy_id, o.channel
), cohort AS (
  SELECT DISTINCT ON (o.month, o.vacancy_id, o.namespace) o.*
  FROM observations o JOIN first_channels f USING (vacancy_id, channel, month)
  ORDER BY o.month, o.vacancy_id, o.namespace, o.fetched_at DESC, o.source_item_id DESC
), evidence AS MATERIALIZED (
  SELECT c.*, """ + ADVERTISED_DIRECTION_SQL + """ AS advertised
  FROM cohort c JOIN vacancies v ON v.id = c.vacancy_id
  LEFT JOIN LATERAL (
    SELECT card.parsed_direction, card.advertised_direction, card.advertised_location, card.direction_evidence
    FROM vacancy_sources vs JOIN source_items observation ON observation.id = vs.source_item_id
    JOIN gmail_alert_cards card ON card.source_item_id = observation.id
    JOIN source_items assessed ON assessed.id = c.source_item_id
    WHERE vs.vacancy_id = c.vacancy_id AND c.channel = 'LINKEDIN'
      AND observation.source_namespace = 'linkedin:gmail' AND observation.listing_id = assessed.listing_id
      AND (observation.id = c.source_item_id
        OR (c.namespace = 'linkedin:brightdata' AND observation.fetched_at <= c.fetched_at))
    ORDER BY observation.fetched_at DESC, observation.id DESC LIMIT 1
  ) card ON TRUE
), vacancies_by_month AS (
  SELECT month, vacancy_id, count(DISTINCT channel) AS channels,
    CASE WHEN count(DISTINCT advertised) FILTER (WHERE advertised <> 'UNKNOWN') = 1
         THEN min(advertised) FILTER (WHERE advertised <> 'UNKNOWN') ELSE 'UNKNOWN' END AS geography
  FROM evidence GROUP BY month, vacancy_id
), totals AS (
  SELECT month, count(*) AS total, count(*) FILTER (WHERE channels > 1) AS overlap
  FROM vacancies_by_month GROUP BY month
), geography_counts AS (
  SELECT month, jsonb_object_agg(geography, vacancies) AS counts
  FROM (SELECT month, geography, count(*) AS vacancies FROM vacancies_by_month GROUP BY month, geography) g
  GROUP BY month
), source_counts AS (
  SELECT month, jsonb_object_agg(channel, vacancies) AS counts
  FROM (SELECT month, channel, count(DISTINCT vacancy_id) AS vacancies FROM evidence GROUP BY month, channel) s
  GROUP BY month
), board_counts AS (
  SELECT month, namespace, employer_name, count(DISTINCT vacancy_id) AS vacancies
  FROM evidence WHERE channel = 'CAREER_BOARDS' GROUP BY month, namespace, employer_name
), ranked_boards AS (
  SELECT *, row_number() OVER (PARTITION BY month ORDER BY vacancies DESC, namespace) AS rank
  FROM board_counts
)
SELECT jsonb_build_object(
  'observationLimitExceeded', (SELECT count(*) > :observation_limit FROM observations),
  'months', jsonb_agg(jsonb_build_object(
    'month', m.month, 'total', coalesce(t.total, 0), 'overlap', coalesce(t.overlap, 0),
    'geographies', coalesce(g.counts, '{}'::jsonb), 'sources', coalesce(s.counts, '{}'::jsonb),
    'boards', coalesce((SELECT jsonb_agg(jsonb_build_object(
      'board', b.namespace, 'employer', b.employer_name, 'vacancies', b.vacancies) ORDER BY b.rank)
      FROM ranked_boards b WHERE b.month = m.month AND b.rank <= :board_limit), '[]'::jsonb),
    'boardsTruncated', EXISTS (SELECT 1 FROM ranked_boards b WHERE b.month = m.month AND b.rank > :board_limit)
  ) ORDER BY m.month)
)::text
FROM months m LEFT JOIN totals t USING (month)
LEFT JOIN geography_counts g USING (month) LEFT JOIN source_counts s USING (month)
"""


def read_failure(error):
    metadata = getattr(error, "response", {})
    category = metadata.get("Error", {}).get("Code") if isinstance(metadata, dict) else None
    waking = category == "DatabaseResumingException"
    terminal = category in {"AccessDeniedException", "ForbiddenException", "BadRequestException",
                            "DatabaseErrorException", "InvalidSecretException", "SecretsErrorException"}

    logging.getLogger(__name__).warning("Page read failed category=%s",
                                        "DATABASE_RESUMING" if waking else "READ_UNAVAILABLE")
    return response(500 if terminal else 503, {"error": "Read temporarily unavailable",
                          "code": "DATABASE_RESUMING" if waking else "READ_FAILED" if terminal else "READ_UNAVAILABLE"})


def response(status, body, content_type="application/json"):
    payload = body if isinstance(body, str) else json.dumps(body, separators=(",", ":"))
    return {"statusCode": status, "headers": {
        "Content-Type": content_type, "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
        "Content-Security-Policy": "default-src 'none'; script-src 'self'; style-src 'self'; "
                                   "connect-src 'self'; img-src 'self'; form-action 'none'; "
                                   "base-uri 'none'; frame-ancestors 'none'"
    }, "body": payload}


def session_context(event):
    context = event.get("requestContext", {}).get("authorizer", {}).get("lambda", {})
    if (context.get("authVersion") != "cookie-v1" or context.get("owner") != "true"
            or not isinstance(context.get("issuer"), str)
            or context["issuer"] != os.environ.get("COGNITO_ISSUER")):
        raise ValueError("Invalid authenticated owner")
    try:
        if min(int(context["sessionExpires"]), int(context["accessExpires"])) <= time.time():
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        raise ValueError("Invalid authenticated owner") from None
    return context


def authorized(event):
    try:
        owner_subject(event)
        return True
    except ValueError:
        return False


def owner_subject(event):
    subject = session_context(event).get("sub")
    if not isinstance(subject, str) or not 1 <= len(subject) <= 128 or not all(
            c.isascii() and (c.isalnum() or c in "_-") for c in subject):
        raise ValueError("Invalid authenticated owner")
    return subject


ACCOUNT_ACTOR_SQL = """SELECT feedback_namespace FROM public.account_actor_for_cognito(
    :issuer, :subject, :profile, :capability)"""


def feedback_namespace(event, client, secret, profile, capability):
    subject = owner_subject(event)  # Requires the verified cookie-authorizer context.
    if os.environ.get("ACCOUNT_FOUNDATION_ENABLED") != "true":
        return subject
    result = client.execute_statement(
        resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=secret, database="job_agent",
        sql=ACCOUNT_ACTOR_SQL, parameters=[
            parameter("issuer", session_context(event)["issuer"]), parameter("subject", subject),
            parameter("profile", profile), parameter("capability", capability)])
    records = result.get("records", [])
    if len(records) != 1 or cell_value(records[0][0]) != subject:
        raise PermissionError("Owner account or profile grant unavailable")
    return subject


def owner_parameters(event, client, secret, profile):
    return [parameter("owner", feedback_namespace(event, client, secret, profile, "BROWSE")),
            parameter("legacy_owner", os.environ.get("LEGACY_FEEDBACK_OWNER_SUB", ""))]


def integer(value, low, high):
    if not isinstance(value, str) or not value.isdecimal():
        raise ValueError("Invalid pagination")
    number = int(value)
    if number < low or number > high:
        raise ValueError("Invalid pagination")
    return number


def decode_row(row):
    values = [cell_value(cell) for cell in row]
    keys = ("evaluationId", "vacancyId", "title", "employer", "url", "decision",
            "roleClassification", "reasons", "unknowns", "profileVersion", "revision",
            "feedbackId", "ownerDecision", "ownerReason", "feedbackEvaluationId")
    item = dict(zip(keys, values))
    if item.get("vacancyId") is None:
        return None
    item["url"] = safe_link(item["url"])
    extras = ("source", "evaluationState", "countryEligibility", "candidateDecision", "recommended",
              "applicationUrl", "location", "advertisedDirection", "advertisedLocation", "total", "acquisitionStatus", "acquisitionReason",
              "descriptionExcerpt", "descriptionTruncated", "postedDateReported", "postedRelative",
              "datePrecision", "workingArrangement", "availabilityStatus", "acquiredAt", "descriptionSource")
    item.update(zip(extras, values[15:]))
    item["countryEvidence"] = values[37] if len(values) > 37 else None
    item["reviewed"] = item.get("feedbackId") is not None
    item["reviewContext"] = {"version": "review-v1", "hash": values[38]} if len(values)>38 and values[38] else None
    item["earlierDecisionContext"] = bool(item["reviewed"] and (len(values)<41 or values[39]!=values[38] or values[40] is None))
    item["dateFacts"] = json.loads(values[41]) if len(values)>41 and values[41] else {}
    item["sourceFacts"] = json.loads(values[42]) if len(values)>42 and values[42] else {}
    item["ownerReasons"] = json.loads(values[43]) if len(values)>43 and values[43] else ([item["ownerReason"]] if item.get("ownerReason") else [])
    item["cohort"] = values[45] if len(values)>45 else "UNAVAILABLE"
    item["expiresAt"] = values[46] if len(values)>46 else None
    item["_comparisonSource"] = values[47] if len(values)>47 else None
    if len(values)>50:
        item["skillsExclusion"]=json.loads(values[48]) if values[48] else None
        item["comparison"]=json.loads(values[50]) if values[50] else None
    item["applicationUrl"] = safe_link(item.get("applicationUrl"))
    item["explanation"] = explain_vacancy(item)
    for key in ("reasons", "unknowns"):
        raw = json.loads(item[key] or "[]")
        item[key] = [str(value)[:80] for value in raw[:20] if isinstance(value, str)]
    return item


def safe_link(value):
    try:
        url = urlsplit(value or "")
        return value if (url.scheme == "https" and url.hostname and not url.username and not url.password
                         and len(value) <= 2048 and not any(ord(c) < 32 for c in value)) else None
    except ValueError:
        return None


def explain_vacancy(item):
    state = item.get("evaluationState", "CURRENT")
    assessments = {
        "INPUT_REFRESH_REQUIRED": "Currentness has not been checked against the stored evidence yet. Job Agent needs a bounded input refresh; no queued work is established.",
        "STALE": "An earlier assessment exists but does not match the current profile, policy or evidence. Job Agent needs to reassess this vacancy.",
        "NOT_EVALUATED": "No assessment is stored for this profile. Job Agent needs to evaluate it; processing is not known to be queued.",
    }
    if item.get("cohort")=="HISTORICAL":
        assessment="Historical observation. Stored assessments are not refreshed; this is not a current recommendation."
    elif state in assessments:
        assessment = assessments[state]
    elif item.get("decision") == "EXCLUDED":
        assessment = "The current assessment does not match this profile; review the specific reasons below."
    elif item.get("recommended"):
        assessment = "Role relevance and work-country evidence support the current country shortlist. Other unresolved facts still need checking."
    else:
        assessment = "This is an observation to review, not a confirmed recommendation for the selected country."
    relevance = ("Stored Java/backend evidence supports role relevance."
                 if item.get("candidateDecision") == "CANDIDATE" else
                 "The current assessment matches the profile's role criteria."
                 if item.get("roleClassification") in ("PREFERRED", "RESERVE") else
                 "Role relevance is not established. Job Agent needs more title or description evidence.")
    questions = {
        "SALARY_FACTS_UNAVAILABLE": "Stored pay facts are unavailable; this does not mean the source omitted pay.",
        "SALARY_NOT_COMPARABLE": "Pay is stated but cannot be compared with the profile currency or period; no conversion is assumed.",
        "SALARY_EVIDENCE_UNRESOLVED": "Source pay evidence is incomplete or conflicting; inspect Details.",
        "SALARY_UNKNOWN": "The stored assessment has unresolved salary terms — compare the saved source evidence or ask the employer.",
        "WORK_ELIGIBILITY_UNCONFIRMED": "Permission to work from the selected country is unconfirmed — ask the employer; the owner must check personal authorization separately.",
        "ROLE_NOT_ESTABLISHED": "Role details are unclear — Job Agent needs source evidence; the owner can inspect the posting.",
        "ROLE_CANDIDATE_UNCERTAIN": "Java/backend relevance is unclear — Job Agent needs more description evidence; the owner can inspect the posting.",
        "CONFLICTING_COUNTRY_ELIGIBILITY": "Work-country statements conflict — ask the employer which restriction applies.",
        "REMOTE_POLICY_UNKNOWN": "Remote terms are unclear — check the posting or ask the employer.",
    }
    reasons = {
        "ROLE_UNMATCHED": "The role does not match the configured role criteria.",
        "ROLE_OUTSIDE_JAVA_BACKEND_SCOPE": "The source evidence places this role outside the Java/backend candidate scope.",
        "EXPLICIT_TITLE_EXCLUSION": "The title matches an explicitly excluded role criterion.",
        "EXPLICIT_COUNTRY_EXCLUSION": "The source explicitly restricts the work country outside the configured criteria.",
        "EXPLICIT_ARRANGEMENT_EXCLUSION": "The advertised working arrangement conflicts with the configured criteria.",
        "ROLE_NOT_ESTABLISHED": "Role relevance is not established from the available evidence.",
        "WORK_COUNTRY_EXCLUDED": "The source restricts work to another country.",
        "SALARY_BELOW_MINIMUM": "The stated salary is below the configured minimum.",
    }
    unknowns = item.get("unknowns") or []
    if isinstance(unknowns, str):
        unknowns = json.loads(unknowns)
    unresolved = [questions.get(code, "A configured condition remains unresolved — the owner should inspect the posting and ask the employer where needed.")
                  for code in unknowns[:20]]
    if item.get("countryEligibility") != "CONFIRMED" and not any("Permission to work" in q for q in unresolved):
        unresolved.append(questions["WORK_ELIGIBILITY_UNCONFIRMED"])
    country_evidence = item.get("countryEvidence")
    if country_evidence:
        country_evidence = str(country_evidence)[:320]
        unresolved = [q for q in unresolved if q != questions["WORK_ELIGIBILITY_UNCONFIRMED"]]
        if item.get("countryEligibility") != "CONFIRMED":
            unresolved.append("Source work-location evidence: " + country_evidence
                              + " — check the posting or ask the employer which restriction applies.")
        unresolved.append("The owner's personal immigration/work authorization must be checked separately.")
    raw_reasons = item.get("reasons") or []
    if isinstance(raw_reasons, str):
        raw_reasons = json.loads(raw_reasons)
    exclusions = [reasons.get(code, "A configured exclusion applies — the owner should inspect this assessment against the posting.")
                  for code in raw_reasons if item.get("decision") == "EXCLUDED"]
    return {"assessment": assessment, "decisionLabel": (
                {"SUITABLE": "Potential fit", "NEEDS_REVIEW": "Facts need checking", "EXCLUDED": "Outside the configured criteria"}
                .get(item.get("decision"), "No current assessment") if state == "CURRENT" else "No current assessment"),
            "relevance": relevance, "questions": list(dict.fromkeys(unresolved)),
            "exclusions": list(dict.fromkeys(exclusions)),
            "countryEvidence": country_evidence,
            "nextAction": "Inspect the posting and record your decision separately from the application's assessment. Unknown facts still need verification.",
            "failureEvidence": "Per-vacancy failure history is unavailable; absence of an assessment does not establish a failed or queued run."}


def cell_value(cell):
    return None if cell.get("isNull") else next(iter(cell.values()), None)


def read_source_report(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    query = event.get("queryStringParameters") or {}
    days = query.get("days", "30")
    geography = query.get("geography", "ALL")
    if days not in ("7", "30") or geography not in REPORT_GEOGRAPHIES:
        return response(400, {"error": "Choose a 7- or 30-day period and a supported geography"})
    try:
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=SOURCE_REPORT_SQL, parameters=[
                parameter("days", int(days)), parameter("geography", geography),
                parameter("cohort_limit", MAX_REPORT_OBSERVATIONS), parameter("employer_limit", MAX_REPORT_EMPLOYERS)])
        report = json.loads(cell_value(result["records"][0][0]))
        if report.pop("cohortExceeded"):
            return response(422, {"error": "The period exceeds the source report capacity."})
        counts = ("vacancies", "candidates", "shortlistDe", "shortlistAt", "channelOnly", "candidateV3",
                  "candidateLegacyV2", "candidateReview", "notCandidate", "candidateUnknown")
        rows = {item["channel"]: item for item in report["channels"]}
        report["channels"] = [
            {"channel": channel, "label": label, **{key: rows.get(channel, {}).get(key, 0) for key in counts}}
            for channel, label in SOURCE_REPORT_CHANNELS.items()]
        for employer in report["employers"]:
            employer["label"] = f"{employer.pop('employer_name')} ({employer.pop('namespace')})"
        budget = client.execute_statement(resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql="SELECT status::text FROM public.linkedin_enrichment_owner_status")
        report["enrichment"] = json.loads(cell_value(budget["records"][0][0])) if budget.get("records") else {}
        return bounded_report(report, "SOURCE_REPORT_TOO_LARGE")
    except Exception as error:
        return read_failure(error)


def read_market_analysis(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    try:
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=MARKET_ANALYSIS_SQL, parameters=[
                parameter("observation_limit", MAX_REPORT_OBSERVATIONS),
                parameter("board_limit", MAX_REPORT_EMPLOYERS)])
        report = json.loads(cell_value(result["records"][0][0]))
        if report.pop("observationLimitExceeded"):
            return response(422, {"error": "The two completed months exceed the report capacity."})
        report["coverage"] = "UNKNOWN"
        for month in report["months"]:
            month["sources"] = [
                {"channel": channel, "label": label, "vacancies": month["sources"].get(channel, 0),
                 "coverage": "UNKNOWN"}
                for channel, label in SOURCE_REPORT_CHANNELS.items()]
            month["geographies"] = [
                {"geography": key, "label": label, "vacancies": month["geographies"].get(key, 0)}
                for key, label in MARKET_GEOGRAPHIES.items()]
        return response(200, report)
    except Exception as error:
        return read_failure(error)



def bounded_text(value, size):
    if not isinstance(value,str) or len(value)<=size: return value
    return value[:size].rsplit(" ",1)[0] + "…"


def summary_item(item):
    """Useful bounded list data; full evidence is loaded by the exact context path.

    This is a display projection, never feedback validation or historical mutation.
    """
    result=dict(item)
    for key,size in (("title",255),("employer",180),("location",180),("advertisedLocation",180),
                     ("countryEvidence",400),("descriptionExcerpt",600)):
        if key in result:
            short=bounded_text(result[key],size)
            if short!=result[key]: result["summaryTruncated"]=True
            result[key]=short
            if key=="descriptionExcerpt" and short!=item[key]: result["descriptionTruncated"]=True
    dates=item.get("dateFacts") or {}
    result["dateFacts"]={key:dates[key] for key in ("version","publication","firstStoredAt","availability",
        "publicationDisagreement","evidenceLimitReached") if key in dates}
    # Date provenance can itself contain a long original wording/evidence fragment.
    for key in ("publication","availability"):
        if isinstance(result["dateFacts"].get(key),dict):
            result["dateFacts"][key]={k:bounded_text(v,240) for k,v in result["dateFacts"][key].items()
                if k in ("kind","value","field","precision","status","checkedAt","wording")}
    facts=item.get("sourceFacts") or {}
    result["sourceFacts"]={k:v for k,v in facts.items() if k in ("version","employer","salary","salaryStatus","contract","workload","arrangement")}
    for key in ("employer","contract","workload","arrangement"):
        if key in result["sourceFacts"]: result["sourceFacts"][key]=bounded_text(result["sourceFacts"][key],180)
    explanation=item.get("explanation") or {}
    result["explanation"]={k:([bounded_text(v,240) for v in value[:10]] if isinstance(value,list)
        else bounded_text(value,400)) for k,value in explanation.items()}
    result["detailsAvailable"]=True
    return result


def bounded_report(body, code):
    if len(response(200,body)["body"].encode("utf-8"))>MAX_BODY:
        return response(413,{"error":"Report exceeds the byte limit; narrow its selection. No counts were discarded.","code":code})
    return response(200,body)


def bounded_page(body, entries, more, offset, code, key="items"):
    # Never skip an entry: a too-large single diagnostic entry is an explicit 413.
    body[key]=list(entries)
    if not body[key]:
        body["nextOffset"]=None
        return bounded_report(body,code)
    while body[key]:
        returned=len(body[key]); has_more=more or returned<len(entries)
        body["nextOffset"]=offset+returned if has_more and offset+returned<=MAX_OFFSET else None
        if has_more and body["nextOffset"] is None: body["pageLimitReached"]=True
        else: body.pop("pageLimitReached",None)
        if len(response(200,body)["body"].encode("utf-8"))<=MAX_BODY: return response(200,body)
        body[key].pop()
    return response(413,{"error":"A diagnostic entry exceeds the byte limit; no entries were skipped.","code":code})


def read_page(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    query = event.get("queryStringParameters") or {}
    profile = query.get("profile", "alex-de")
    if profile not in ("alex-de", "alex-at"):
        return response(400, {"error": "Choose Germany or Austria"})
    source = query.get("source", "ALL")
    status = query.get("status", "ALL")
    cohort = query.get("cohort", "ALL" if "vacancyId" in query else "CURRENT")
    skills=query.get("skills","NORMAL")
    if source not in ("ALL", "LINKEDIN", "HIMALAYAS", "CAREER_BOARDS") or status not in (
            "CANDIDATES", "SHORTLIST", "ALL", "EXCLUDED", "UNASSESSED"):
        return response(400, {"error": "Choose a supported source and list scope"})
    try:
        if skills not in ("NORMAL","EXCLUDED"):
            raise ValueError("Unsupported Skills selection")
        expected=query.get("expectedCalculationId", "")
        if "expectedCalculationId" in query:
            integer(expected,1,9007199254740991)
        if "expectedCalculationId" in query and "vacancyId" not in query:
            raise ValueError("Calculation identity requires exact lookup")
        limit = integer(query.get("limit", "20"), 1, MAX_PAGE)
        offset = integer(query.get("offset", "0"), 0, MAX_OFFSET)
        vacancy_id = integer(query["vacancyId"], 1, 9007199254740991) if "vacancyId" in query else None
        filters = browse_filters(query, exact=vacancy_id is not None)
        if cohort not in (("ALL",) if vacancy_id is not None else ("CURRENT","HISTORICAL","DECISIONS")):
            raise ValueError("Unsupported website cohort")
        if vacancy_id is not None:
            if source != "ALL" or status != "ALL" or offset != 0:
                raise ValueError("Exact lookup requires the full observation scope")
            limit = 1
    except ValueError:
        return response(400, {"error": "Invalid vacancy filters, date range, pagination or exact lookup"})
    try:
        sql, filter_parameters = filtered_vacancy_sql(filters, cohort, (session_context(event)["issuer"], owner_subject(event)))
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=skills_browse_sql(VACANCY_LOOKUP_SQL) if vacancy_id is not None else sql,
            parameters=[{"name": "profile", "value": {"stringValue": profile}},
                        parameter("source", source), parameter("status", status),
                        {"name": "limit", "value": {"longValue": limit + 1}},
                        {"name": "offset", "value": {"longValue": offset}}] + owner_parameters(
                            event, client, os.environ["DB_READER_SECRET_ARN"], profile)
                       + ([parameter("vacancy_id", vacancy_id),parameter("rank_issuer",session_context(event)["issuer"]),
                           parameter("rank_subject",owner_subject(event))] if vacancy_id is not None else filter_parameters)
                       + [parameter("skills",skills),parameter("skills_exact","true" if vacancy_id is not None else "false"),
                          parameter("expected_calculation",expected)])
        records = result.get("records", [])
        if not records or any(len(row)<51 for row in records) or not cell_value(records[0][49]):
            raise ValueError("Missing Skills selection projection")
        cohort_state = cell_value(records[0][44]) if records and len(records[0])>44 else "UNAVAILABLE"
        if cohort in ("CURRENT","HISTORICAL") and cohort_state != "AVAILABLE":
            return response(503, {"error":"Current/archive classification is unavailable; existing decisions remain accessible.",
                                  "code":"COHORT_UNAVAILABLE"})
        items = [item for row in records if (item := decode_row(row))]
        # Comparisons and exclusion reasons already share the selection statement snapshot.
        for item in items:
            item.pop("_comparisonSource",None)
        if vacancy_id is None:
            items = [summary_item(item) for item in items]
        total = cell_value(records[0][24]) if records and len(records[0]) >= 25 else len(items)
        body = {"profile": profile, "source": source, "status": status, "cohort":cohort,
                "skills":skills,
                "skillsCounts":json.loads(cell_value(records[0][49])) if records and len(records[0])>49 else None,
                "offset":offset, "total": total, "items": items[:limit],
                "nextOffset": None,
                "enrichment": json.loads(cell_value(records[0][36]) or "{}") if records and len(records[0]) > 36 else {}}
        # Preserve the existing excerpt cap before reducing the number of cards.
        if len(response(200, body)["body"].encode("utf-8")) > MAX_BODY:
            for item in body["items"]:
                excerpt = item.get("descriptionExcerpt")
                if excerpt and len(excerpt) > 600:
                    item["descriptionExcerpt"] = excerpt[:600]
                    item["descriptionTruncated"] = True
        if len(response(200, {**body, "items": []})["body"].encode("utf-8")) > MAX_BODY:
            return response(413, {"error": "Vacancy response metadata exceeds the byte limit",
                                  "code": "VACANCY_METADATA_TOO_LARGE"})
        while body["items"]:
            returned = len(body["items"])
            has_more = len(items) > returned
            body["nextOffset"] = offset + returned if has_more and offset + returned <= MAX_OFFSET else None
            if has_more and body["nextOffset"] is None:
                body["pageLimitReached"] = True
            else:
                body.pop("pageLimitReached", None)
            if len(response(200, body)["body"].encode("utf-8")) <= MAX_BODY:
                return response(200, body)
            body["items"].pop()
        if items:
            return response(413, {"error": "A vacancy card exceeds the byte limit",
                                  "code": "VACANCY_CARD_TOO_LARGE"})
        return response(200, body)
    except PermissionError:
        return response(403, {"error": "Owner account or profile grant unavailable"})
    except Exception as error:
        return read_failure(error)


def read_linkedin(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    query = event.get("queryStringParameters") or {}
    profile = query.get("profile", "alex-de")
    if profile not in ("alex-de", "alex-at"):
        return response(400, {"error": "Choose Germany or Austria"})
    try:
        limit = integer(query.get("limit", "20"), 1, MAX_PAGE)
        offset = integer(query.get("offset", "0"), 0, MAX_OFFSET)
    except ValueError:
        return response(400, {"error": "Invalid pagination"})
    try:
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=LINKEDIN_SQL,
            parameters=[{"name": "profile", "value": {"stringValue": profile}},
                        {"name": "limit", "value": {"longValue": limit + 1}},
                        {"name": "offset", "value": {"longValue": offset}}])
        rows = result.get("records", [])
        items = []
        for row in rows[:limit]:
            vacancy_id, title, employer, job_id, decision, role, reasons, unknowns, direction, evidence, advertised_employer = (
                cell_value(cell) for cell in row)
            unknown_codes = json.loads(unknowns or "[]")[:20] if decision else [
                "ROLE_NOT_ESTABLISHED", "WORK_ELIGIBILITY_UNCONFIRMED", "SALARY_UNKNOWN"]
            items.append({"vacancyId": vacancy_id, "title": title,
                          "employer": None if employer == "Employer unknown" else employer,
                          "advertisedEmployer": advertised_employer,
                          "url": "https://www.linkedin.com/jobs/view/" + job_id + "/",
                          "decision": decision or "UNASSESSED",
                          "advertisedDirection": direction,
                          "directionEvidence": evidence,
                          "role": role or "UNKNOWN",
                          "reasons": json.loads(reasons or "[]")[:20],
                          "unknowns": unknown_codes})
        body = {"profile": profile, "items": items,
                "nextOffset": offset + limit if len(rows) > limit else None}
        return bounded_page(body, items, len(rows)>len(items), offset, "LINKEDIN_PAGE_TOO_LARGE")
    except Exception as error:
        return read_failure(error)


def read_yield(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    query = event.get("queryStringParameters") or {}
    profile = query.get("profile", "alex-de")
    if profile not in ("alex-de", "alex-at"):
        return response(400, {"error": "Choose Germany or Austria"})
    try:
        limit = integer(query.get("limit", "20"), 1, MAX_PAGE)
        offset = integer(query.get("offset", "0"), 0, MAX_OFFSET)
    except ValueError:
        return response(400, {"error": "Invalid pagination"})
    try:
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=YIELD_SQL,
            parameters=[{"name": "profile", "value": {"stringValue": profile}},
                        {"name": "limit", "value": {"longValue": limit + 1}},
                        {"name": "offset", "value": {"longValue": offset}}])
        records = result.get("records", [])
        keys = ("source", "profile", "profileVersion", "observed", "stored", "evaluated",
                "excluded", "countryUnknown", "roleUnmatched", "shortlisted", "exclusions",
                "unknowns", "crossSourceOverlap", "asOf")
        rows = []
        for record in records[:limit]:
            row = dict(zip(keys, (cell_value(cell) for cell in record)))
            for key in ("exclusions", "unknowns"):
                row[key] = json.loads(row[key] or "{}")
            rows.append(row)
        body = {"window": "All stored observations; current active sources and latest selected profile version",
                "policyVersion": "rules-v3", "countryEvidencePolicy": "country-v1",
                "rows": rows, "nextOffset": offset + limit if len(records) > limit else None}
        return bounded_page(body, rows, len(records)>len(rows), offset, "YIELD_PAGE_TOO_LARGE", "rows")
    except Exception as error:
        return read_failure(error)


def read_quality(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    profile = (event.get("queryStringParameters") or {}).get("profile", "alex-de")
    if profile not in ("alex-de", "alex-at"):
        return response(400, {"error": "Choose Germany or Austria"})
    try:
        result = client.execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=QUALITY_SQL,
            parameters=[{"name": "profile", "value": {"stringValue": profile}}] + owner_parameters(
                event, client, os.environ["DB_READER_SECRET_ARN"], profile))
        values = [cell_value(cell) for cell in result["records"][0]]
        keys = ("stored", "roleRelevant", "shortlisted", "stages", "exclusions", "unknowns",
                "feedbackVacancies", "feedback", "examples", "crossSourceOverlap", "profileVersion",
                "asOf", "previousVersion", "criteriaChanged", "comparisonSample", "currentEvaluated",
                "previousEvaluated", "matchedVacancies", "pairedFeedback", "currentShortlisted",
                "previousShortlisted", "currentInterested", "previousInterested", "sourceVersions")
        body = dict(zip(keys, values))
        body["profile"] = profile
        for key in ("stages", "exclusions", "unknowns", "feedback", "examples", "sourceVersions"):
            body[key] = json.loads(body[key])
        body["examples"] = [example for example in body["examples"] if
                            (url := urlsplit(example["url"] or "")).scheme == "https"
                            and url.hostname and not url.username and not url.password]
        body["policyVersion"] = "rules-v3"
        body["countryEvidencePolicy"] = "country-v1"
        comparison = {key: body[key] for key in ("previousVersion", "comparisonSample",
                      "currentEvaluated", "previousEvaluated", "matchedVacancies", "pairedFeedback")}
        if body["comparisonSample"] > 1000:
            summary = "More than 1,000 stored vacancies: version comparison is bounded to a partial sample."
        elif body["previousVersion"] is None:
            summary = "No earlier registered profile version exists for this country."
        elif not body["criteriaChanged"]:
            summary = "The latest two profile versions have the same criteria hash; there is no criteria change to compare."
        elif body["matchedVacancies"] < MIN_COMPARABLE_FEEDBACK:
            summary = "Too few vacancies have both versions on the same source snapshot and policy."
        elif body["pairedFeedback"] < MIN_COMPARABLE_FEEDBACK:
            summary = "Too few matched vacancies have owner decisions on both evaluation versions."
        else:
            summary = (f"On {body['matchedVacancies']} matched vacancies, shortlisted counts were "
                       f"{body['previousShortlisted']} before and {body['currentShortlisted']} now. "
                       f"Among {body['pairedFeedback']} with decisions on both versions, "
                       f"interested decisions were {body['previousInterested']} before and "
                       f"{body['currentInterested']} now. This is descriptive, not a measured improvement.")
        comparison["summary"] = summary
        comparison["descriptive"] = body["comparisonSample"] <= 1000 and body["previousVersion"] is not None \
            and body["criteriaChanged"] and body["matchedVacancies"] >= MIN_COMPARABLE_FEEDBACK \
            and body["pairedFeedback"] >= MIN_COMPARABLE_FEEDBACK
        body["comparison"] = comparison
        for key in ("previousVersion", "criteriaChanged", "comparisonSample", "currentEvaluated",
                    "previousEvaluated", "matchedVacancies", "pairedFeedback", "currentShortlisted",
                    "previousShortlisted", "currentInterested", "previousInterested"):
            del body[key]
        if len(json.dumps(body).encode("utf-8")) > MAX_BODY:
            return response(413, {"error":"Diagnostic response exceeds the byte limit; no aggregate counts were discarded.", "code":"QUALITY_TOO_LARGE"})
        return response(200, body)
    except PermissionError:
        return response(403, {"error": "Owner account or profile grant unavailable"})
    except Exception as error:
        return read_failure(error)


def feedback_input(event):
    body = event.get("body")
    if (event.get("isBase64Encoded") or not isinstance(body, str)
            or len(body.encode("utf-8")) > 2048):
        raise ValueError("Invalid feedback request")

    def unique_pairs(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate feedback field")
            result[key] = value
        return result

    data = json.loads(body, object_pairs_hook=unique_pairs)
    fields = {"requestId", "profile", "vacancyId", "context", "decision"}
    if not isinstance(data, dict) or set(data) not in (fields | {"reason"}, fields | {"reasons"}):
        raise ValueError("Invalid feedback fields")
    try:
        request_id = str(uuid.UUID(data["requestId"], version=4))
    except (ValueError, TypeError, AttributeError) as error:
        raise ValueError("Invalid feedback request identity") from error
    context = data["context"]
    if (data["requestId"] != request_id or data["profile"] not in ("alex-de", "alex-at")
            or type(data["vacancyId"]) is not int or data["vacancyId"] < 1
            or not isinstance(context, dict) or set(context) != {"version", "hash"}
            or context["version"] != "review-v1" or not isinstance(context["hash"], str)
            or len(context["hash"]) != 64 or any(c not in "0123456789abcdef" for c in context["hash"])
            or not isinstance(data["decision"], str) or data["decision"] not in REASONS
            ):
        raise ValueError("Invalid feedback decision or context")
    data["_reason_set_input"] = "reasons" in data
    if "reasons" in data:
        reasons = data["reasons"]
        if (not isinstance(reasons, list) or not all(isinstance(x, str) for x in reasons)
                or len(reasons) != len(set(reasons))):
            raise ValueError("Invalid reason set")
        allowed = REASONS[data["decision"]]
        if (data["decision"] == "INTERESTED" and reasons or
                data["decision"] == "NOT_INTERESTED" and len(reasons) != 1 or
                data["decision"] == "NEED_MORE_INFO" and not reasons or
                any(x not in allowed for x in reasons)):
            raise ValueError("Invalid reason set")
        data["reasons"] = [x for x in allowed if x is not None and x in reasons]
        data["reason"] = data["reasons"][0] if data["reasons"] else None
    else:
        if data["reason"] not in REASONS[data["decision"]] or (data["reason"] is not None and not isinstance(data["reason"], str)):
            raise ValueError("Invalid legacy reason")
        data["reasons"] = [data["reason"]] if data["reason"] else []
    return data


def parameter(name, value):
    if value is None:
        encoded = {"isNull": True}
    elif type(value) is int:
        encoded = {"longValue": value}
    else:
        encoded = {"stringValue": value}
    return {"name": name, "value": encoded}


def write_feedback(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    try:
        data = feedback_input(event)
    except (ValueError, TypeError, UnicodeError):
        return response(400, {"error": "Choose a valid decision and reason for this vacancy context"})
    request = parameter("request", data["requestId"])
    try:
        connection = {"resourceArn": os.environ["DB_CLUSTER_ARN"],
                      "secretArn": os.environ["DB_FEEDBACK_SECRET_ARN"], "database": "job_agent"}
        namespace = feedback_namespace(event, client, connection["secretArn"], data["profile"], "DECIDE")
        account_enabled = os.environ.get("ACCOUNT_FOUNDATION_ENABLED") == "true"
        parameters = [
            request, parameter("profile", data["profile"]),
            parameter("vacancy", data["vacancyId"]), parameter("context_hash", data["context"]["hash"]),
            parameter("owner", namespace),
            parameter("decision", data["decision"]), parameter("reason", data["reason"])]
        if data["_reason_set_input"]:
            parameters.append(parameter("selected_reasons", json.dumps(data["reasons"])))
        if account_enabled:
            parameters += [parameter("issuer", session_context(event)["issuer"]),
                           parameter("subject", owner_subject(event))]
        inserted = client.execute_statement(**connection,
            sql=(INSERT_FEEDBACK_ACCOUNT_SET_SQL if account_enabled else INSERT_FEEDBACK_SET_SQL) if data["_reason_set_input"] else (INSERT_FEEDBACK_ACCOUNT_SQL if account_enabled else INSERT_FEEDBACK_SQL),
            parameters=parameters)
        found = client.execute_statement(**connection, sql=READ_FEEDBACK_SQL, parameters=[request, parameter("owner", namespace)])
        records = found.get("records", [])
        if len(records) != 1:
            return response(409, {"error": "The displayed vacancy or profile context changed, or the request is unavailable; reload before a new decision"})
        values = [cell_value(cell) for cell in records[0]]
        expected = [data["vacancyId"], data["profile"], data["context"]["hash"], data["decision"], data["reason"]]
        stored_reasons = json.loads(values[7]) if len(values)>7 and values[7] else ([values[5]] if values[5] else [])
        if values[1:6] != expected or stored_reasons != data["reasons"]:
            return response(409, {"error": "Request identity was already used for another decision"})
        return response(201 if inserted.get("numberOfRecordsUpdated") == 1 else 200,
                        {"feedbackId": values[0], "decision": values[4], "reason": values[5], "reasons": stored_reasons,
                         "evaluationId": values[6], "reviewed": True, "context": data["context"]})
    except PermissionError:
        return response(403, {"error": "Owner account or profile grant unavailable"})
    except Exception:  # Do not log tokens, SQL, vacancy data or database diagnostics.
        return response(503, {"error": "Decision could not be confirmed; retry the same request"})


FEEDBACK_HISTORY_SQL = f"""
SELECT f.id,f.owner_decision,f.owner_reason,public.review_reason_set(f.owner_reason,f.owner_reasons)::text,
 to_char(f.recorded_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS"Z"')
FROM public.review_feedback f WHERE f.vacancy_id=:vacancy AND f.profile_id=:profile
 AND {feedback_owner_sql('f')}
 AND f.id<:before ORDER BY f.id DESC LIMIT 21
"""


def read_feedback_history(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    try:
        query = event.get("queryStringParameters") or {}
        if set(query) - {"profile", "vacancyId", "before", "history"} or query.get("profile") not in ("alex-de", "alex-at"):
            raise ValueError()
        for name in ("vacancyId", "before"):
            raw = query.get(name, "9223372036854775807")
            if not isinstance(raw, str) or not re.fullmatch(r"[1-9][0-9]{0,18}", raw):
                raise ValueError()
        vacancy = int(query["vacancyId"])
        before = int(query.get("before", "9223372036854775807"))
        if not 0 < vacancy <= 9223372036854775807 or not 0 < before <= 9223372036854775807:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        return response(400, {"error": "Invalid decision history selection"})
    try:
        secret = os.environ["DB_READER_SECRET_ARN"]
        records = client.execute_statement(resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=secret,
            database="job_agent", sql=FEEDBACK_HISTORY_SQL,
            parameters=[parameter("vacancy", vacancy), parameter("profile", query["profile"]),
                        parameter("before", before)] + owner_parameters(
                            event, client, secret, query["profile"])).get("records", [])
        items = []
        for row in records[:20]:
            value = [cell_value(x) for x in row]
            items.append({"feedbackId": value[0], "decision": value[1], "reason": value[2],
                          "reasons": json.loads(value[3]), "recordedAt": value[4]})
        return response(200, {"items": items, "nextBefore": items[-1]["feedbackId"] if len(records)>20 else None})
    except PermissionError:
        return response(403, {"error": "Owner account or profile grant unavailable"})
    except Exception:
        return response(503, {"error": "Decision history could not be loaded"})


# These exact parameterized statements are also executed by the runtime-role SQL tests.
SKILLS_READ_SQL = """SELECT public.skills_read(:issuer,:subject,:scope,:action,CAST(:args AS jsonb),:legacy_owner)::text"""
LLM_CARD_READ_SQL = "SELECT public.skill_llm_read(:issuer,:subject,:scope,:vacancy,:source,:offset,:limit)::text"
SKILLS_WRITE_SQL = """SELECT public.skills_inventory_write(:issuer,:subject,:scope,CAST(:request AS uuid),
 CAST(:expected AS uuid),CAST(:skill AS uuid),CAST(:payload AS jsonb))::text"""
SKILL_LEVELS = ("NOT_ASSESSED", "NONE", "BASIC", "GOOD", "EXCELLENT")
SKILL_SCOPES = ("alex-de", "alex-at", "ALL")



def skills_json(body):
    def unique(pairs):
        value = {}
        for key, item in pairs:
            if key in value:
                raise ValueError("Duplicate field")
            value[key] = item
        return value
    def invalid_constant(_value):
        raise ValueError("Non-finite number")
    return json.loads(body, object_pairs_hook=unique, parse_constant=invalid_constant)


def skills_uuid(value, request=False):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError("Invalid identity")
    if request and uuid.UUID(value).version != 4:
        raise ValueError("Invalid request identity")
    return value


def skills_write_input(event):
    body = event.get("body")
    if event.get("isBase64Encoded") or not isinstance(body, str) or len(body.encode("utf-8")) > 16000:
        raise ValueError("Invalid request")
    data = skills_json(body)
    if not isinstance(data, dict) or set(data) != {"action", "requestId", "profile", "expectedRevision", "skillId", "payload"}:
        raise ValueError("Invalid fields")
    if data["action"] != "skills_inventory" or data["profile"] not in SKILL_SCOPES:
        raise ValueError("Invalid action or profile")
    skills_uuid(data["requestId"], request=True)
    skills_uuid(data["expectedRevision"])
    skills_uuid(data["skillId"])
    payload = data["payload"]
    if not isinstance(payload, dict) or set(payload) != {"level", "years", "version", "languageLevel", "qualificationConfirmed", "evidence", "from", "dictionaryVersion"}:
        raise ValueError("Invalid assessment fields")
    if payload["level"] not in SKILL_LEVELS:
        raise ValueError("Invalid level")
    years = payload["years"]
    if years is not None and (type(years) not in (int, float) or not 0 <= years <= 100):
        raise ValueError("Invalid years")
    for key in ("version", "languageLevel"):
        if payload[key] is not None and (not isinstance(payload[key], str) or not 1 <= len(payload[key]) <= 80):
            raise ValueError("Invalid evidence")
    if payload["languageLevel"] not in (None, "A1", "A2", "B1", "B2", "C1", "C2"):
        raise ValueError("Invalid language evidence")
    if payload["qualificationConfirmed"] is not None and type(payload["qualificationConfirmed"]) is not bool:
        raise ValueError("Invalid qualification evidence")
    if (payload["languageLevel"] is not None or payload["qualificationConfirmed"] is not None) and payload["level"] != "NOT_ASSESSED":
        raise ValueError("Generic level cannot confirm language or qualification")
    if not isinstance(payload["evidence"], str) or len(payload["evidence"].encode("utf-8")) > 512:
        raise ValueError("Evidence exceeds UTF-8 limit")
    if not isinstance(payload["dictionaryVersion"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}", payload["dictionaryVersion"]):
        raise ValueError("Invalid dictionary version")
    previous = payload["from"]
    if not isinstance(previous, list) or len(previous) > 256:
        raise ValueError("Invalid remap")
    for value in previous:
        skills_uuid(value)
    if len(set(previous)) != len(previous):
        raise ValueError("Duplicate remap identity")
    payload["from"] = sorted(previous)
    return data


def skills_error(error, write=False):
    # Inspect only constant database categories. Never return/log database text or private evidence.
    message = getattr(error, "response", {}).get("Error", {}).get("Message", "")
    category = re.search(r"\bSKILLS_(ACTOR_DENIED|SCOPE_DENIED|CONFLICT|EXPLICIT_REMAP_REQUIRED|NOT_FOUND|NOT_ASSESSABLE|INPUT_INVALID|KIND_INPUT_INVALID|DUPLICATE_REMAP|REQUIRED_EVIDENCE|PAGE_INVALID)\b", message)
    code = category.group(0) if category else None
    if code in ("SKILLS_ACTOR_DENIED", "SKILLS_SCOPE_DENIED"):
        return response(403, {"code": "SKILLS_FORBIDDEN", "error": "Owner or profile capability is unavailable."})
    if code in ("SKILLS_CONFLICT", "SKILLS_EXPLICIT_REMAP_REQUIRED"):
        return response(409, {"code": "SKILLS_CONFLICT", "error": "Inventory or dictionary changed. Keep the saved request and reload before deciding how to continue."})
    if code == "SKILLS_REQUIRED_EVIDENCE":
        return response(400, {"code": code, "error": "A mandatory qualification needs explicit wording. A mandatory soft skill also needs an observable criterion."})
    if code == "SKILLS_NOT_FOUND":
        return response(404, {"code": code, "error": "Skill is unavailable."})
    if code:
        return response(400, {"code": "SKILLS_INVALID", "error": "Assessment does not match the skill category or remap contract."})
    if write:
        return response(503, {"code": "SKILLS_UNCONFIRMED", "error": "Save could not be confirmed. Retry only the same retained request."})
    return read_failure(error)


def skills_bounded(body, offset):
    # Paginate actual returned history/assessment rows rather than dropping evidence.
    # Each complete history row (including its original remap set) is retained.
    result = dict(body)
    while True:
        payload = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        if len(payload.encode("utf-8")) <= MAX_BODY:
            return response(200, payload)
        key = "previousAssessments" if "previousAssessments" in result else "items"
        rows = result.get(key)
        if not isinstance(rows, list) or len(rows) <= 1:
            raise ValueError("Skill entry exceeds response bound")
        result[key] = rows[:-1]
        result["nextOffset"] = offset + len(result[key])


def read_skills(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    query = event.get("queryStringParameters") or {}
    try:
        if set(query) - {"view", "profile", "action", "offset", "limit", "skillId", "vacancyId", "sourceId", "expectedCalculationId"} or query.get("view") != "skills":
            raise ValueError("Invalid query fields")
        scope = query.get("profile", "alex-de")
        action = query.get("action", "inventory")
        if scope not in SKILL_SCOPES or action not in ("inventory", "demand", "assessment", "history", "card", "priorities", "llm_card"):
            raise ValueError("Invalid scope or action")
        args = {"offset": integer(query.get("offset", "0"), 0, 1024 if action in ("card", "llm_card") else MAX_OFFSET), "limit": integer(query.get("limit", "20"), 1, MAX_PAGE)}
        if action in ("assessment", "history"):
            args["skillId"] = skills_uuid(query["skillId"])
        elif "skillId" in query:
            raise ValueError("Unexpected skill identity")
        if action in ("card", "llm_card"):
            if scope == "ALL": raise ValueError("Comparison requires one profile")
            args["vacancyId"] = integer(query["vacancyId"], 1, 9007199254740991)
            args["sourceId"] = integer(query["sourceId"], 1, 9007199254740991)
            if "expectedCalculationId" in query:
                if action != "card": raise ValueError("Unexpected calculation identity")
                integer(query["expectedCalculationId"],1,9007199254740991)
                args["expectedCalculationId"]=query["expectedCalculationId"]
        elif "vacancyId" in query or "sourceId" in query or "expectedCalculationId" in query:
            raise ValueError("Unexpected vacancy identity")
    except (ValueError, KeyError, TypeError):
        return response(400, {"code": "SKILLS_INVALID", "error": "Choose a supported skills scope, action and page."})
    try:
        records = client.execute_statement(resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql=(LLM_CARD_READ_SQL if action == "llm_card" else SKILLS_READ_SQL),
            parameters=[parameter("issuer", session_context(event)["issuer"]), parameter("subject", owner_subject(event)), parameter("scope", scope)] + (
                [parameter("vacancy", args["vacancyId"]), parameter("source", args["sourceId"]), parameter("offset", args["offset"]), parameter("limit", args["limit"])] if action == "llm_card" else
                [parameter("action", action), parameter("args", json.dumps(args)), parameter("legacy_owner", os.environ.get("LEGACY_FEEDBACK_OWNER_SUB", ""))])).get("records", [])
        if len(records) != 1:
            raise ValueError("Missing skills result")
        body = json.loads(cell_value(records[0][0]))
        body.update(scope=scope, action=action, offset=args["offset"])
        if action in ("inventory", "demand"):
            for item in body.get("items", []):
                if isinstance(item.get("assessment"), dict):
                    # Full original remap sets are fetched only in assessment/history.
                    item["assessment"] = {key: value for key, value in item["assessment"].items() if key != "from"}
        return skills_bounded(body, args["offset"])
    except Exception as error:
        return skills_error(error)


def write_skills(event, client):
    if not authorized(event):
        return response(403, {"error": "Owner access required"})
    try:
        data = skills_write_input(event)
    except (ValueError, KeyError, TypeError, UnicodeError):
        return response(400, {"code": "SKILLS_INVALID", "error": "Choose valid assessment fields and an explicit remap set."})
    if os.environ.get("PAGE_FEEDBACK_ENABLED") != "true":
        return response(403, {"code": "SKILLS_FORBIDDEN", "error": "Assessment writes are disabled."})
    try:
        result = client.execute_statement(resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_FEEDBACK_SECRET_ARN"],
            database="job_agent", sql=SKILLS_WRITE_SQL, parameters=[parameter("issuer", session_context(event)["issuer"]),
                parameter("subject", owner_subject(event)), parameter("scope", data["profile"]), parameter("request", data["requestId"]),
                parameter("expected", data["expectedRevision"]), parameter("skill", data["skillId"]), parameter("payload", json.dumps(data["payload"]))])
        records = result.get("records", [])
        if len(records) != 1:
            raise ValueError("Unconfirmed save")
        saved = json.loads(cell_value(records[0][0]))
        if (saved.get("saved") is not True or saved.get("requestId") != data["requestId"]
                or saved.get("skillId") != data["skillId"] or saved.get("payload") != data["payload"]):
            raise ValueError("Unconfirmed payload")
        skills_uuid(saved["revision"])
        return response(200 if saved.get("replayed") else 201, saved)
    except Exception as error:
        return skills_error(error, write=True)


SKILLS_V2_WRITE_SQL = """SELECT public.skills_match_write(:issuer,:subject,CAST(:request AS jsonb))::text"""
LLM_DICTIONARY_WRITE_SQL = "SELECT public.skill_llm_dictionary_write(:issuer,:subject,CAST(:request AS jsonb))::text"


def write_skills_v2(event, client, data):
    if not authorized(event) or os.environ.get("PAGE_FEEDBACK_ENABLED") != "true":
        return response(403, {"code": "SKILLS_FORBIDDEN", "error": "Assessment writes are unavailable."})
    try:
        keys = {"action", "profile", "requestId", "expectedRevision", "payload"}
        if data["action"] in ("skills_v2_assess","skills_v2_classify"):
            keys.add("skillId")
            skills_uuid(data["skillId"])
        if set(data) != keys or data["profile"] not in SKILL_SCOPES or not isinstance(data["payload"], dict):
            raise ValueError("Invalid assessment")
        skills_uuid(data["requestId"], request=True)
        skills_uuid(data["expectedRevision"])
        if data["action"] == "skills_llm_dictionary":
            payload = data["payload"]
            if data["profile"] == "ALL" or set(payload) != {"vacancyId", "sourceId", "extractionId", "nameKey", "decision", "targetSkillId"}:
                raise ValueError("Invalid discovery decision")
            for field in ("vacancyId", "sourceId"):
                if type(payload[field]) is not int or not 1 <= payload[field] <= 9007199254740991:
                    raise ValueError("Invalid source identity")
            integer(payload["extractionId"], 1, 9007199254740991)
            if not isinstance(payload["nameKey"], str) or not 1 <= len(payload["nameKey"]) <= 80 or payload["decision"] not in ("ACCEPT", "LINK", "REJECT"):
                raise ValueError("Invalid suggestion")
            if payload["decision"] == "LINK":
                skills_uuid(payload["targetSkillId"])
            elif payload["targetSkillId"] is not None:
                raise ValueError("Unexpected link identity")
    except (ValueError, KeyError, TypeError):
        return response(400, {"code": "SKILLS_INVALID", "error": "Invalid assessment request."})
    try:
        records = client.execute_statement(resourceArn=os.environ["DB_CLUSTER_ARN"],
            secretArn=os.environ["DB_FEEDBACK_SECRET_ARN"], database="job_agent",
            sql=(LLM_DICTIONARY_WRITE_SQL if data["action"] == "skills_llm_dictionary" else SKILLS_V2_WRITE_SQL),
            parameters=[parameter("issuer", session_context(event)["issuer"]), parameter("subject", owner_subject(event)),
                        parameter("request", json.dumps(data))]).get("records", [])
        if len(records) != 1:
            raise ValueError("Unconfirmed save")
        saved = json.loads(cell_value(records[0][0]))
        if saved.get("saved") is not True or json.dumps(saved.get("request"), sort_keys=True) != json.dumps(data, sort_keys=True):
            raise ValueError("Unconfirmed request")
        skills_uuid(saved["revision"])
        return response(200 if saved.get("replayed") else 201, saved)
    except Exception as error:
        return skills_error(error, write=True)


def write_page_request(event, client):
    try:
        body = event.get("body")
        if not event.get("isBase64Encoded") and isinstance(body, str) and len(body.encode("utf-8")) <= 16000:
            data = skills_json(body)
            if isinstance(data, dict) and data.get("action") == "skills_inventory":
                return write_skills(event, client)
            if isinstance(data, dict) and data.get("action") in ("skills_v2_assess", "skills_v2_activate", "skills_v2_override", "skills_v2_classify", "skills_llm_dictionary"):
                return write_skills_v2(event, client, data)
    except (ValueError, TypeError, UnicodeError):
        return response(400, {"error": "Invalid request fields"})
    return write_feedback(event, client)


def static_route(path, query, raw_query):
    if path != "/" or "asset" not in query:
        return path
    if query == {"asset": "brand-icon"}:
        return path  # Existing legacy navigation.
    if query.get("asset") != "favicon" or set(query) != {"asset", "v"}:
        return None
    # HTTP API v2 can fold repeated parameters. Accept only the two canonical fields.
    version = query["v"]
    if raw_query is not None and raw_query not in (
            f"asset=favicon&v={version}", f"v={version}&asset=favicon"):
        return None
    return "/favicon.svg"


def remote_static_response(path, query, raw_query=None):
    from frontend_static import StaticError, StaticReader, StaticS3, valid_version
    from botocore.config import Config

    path = static_route(path, query, raw_query)
    if path is None or (path != "/" and not valid_version(query.get("v"))):
        return response(404, {"code": "STATIC_VERSION_INVALID"})
    if path in ("/app.js", "/style.css") and set(query) != {"v"}:
        return response(404, {"code": "STATIC_VERSION_INVALID"})
    envelope = response(200, "")
    try:
        client = boto3.client("s3", config=Config(connect_timeout=2, read_timeout=4,
                                                 retries={"total_max_attempts": 1}))
        reader = StaticReader(StaticS3(client, os.environ["FRONTEND_RELEASE_BUCKET"]),
                              envelope["headers"]["Content-Security-Policy"])
        data, headers = reader.read(path, query.get("v"))
        envelope["body"] = data.decode("utf-8")
        envelope["headers"].update(headers)
        return envelope
    except StaticError as error:
        if path != "/" and str(error) == "STATIC_VERSION_UNAVAILABLE":
            return response(404, {"code": "STATIC_VERSION_UNAVAILABLE"})
    except Exception:
        logging.getLogger(__name__).warning("Remote frontend read unavailable")
    return response(503, {"code": "STATIC_UNAVAILABLE"})


def release_smoke():
    """A direct Lambda invocation can verify the deployed reader without leaking data."""
    try:
        result = boto3.client("rds-data").execute_statement(
            resourceArn=os.environ["DB_CLUSTER_ARN"], secretArn=os.environ["DB_READER_SECRET_ARN"],
            database="job_agent", sql="SELECT 1")
        return {"ok": result.get("records") == [[{"longValue": 1}]]}
    except Exception:
        return {"ok": False}


def handler(event, _context):
    if event == {"releaseProbe": "database"}:
        return release_smoke()
    path = event.get("rawPath", "/")
    if path in ("/", "/app.js", "/style.css"):
        if event.get("requestContext", {}).get("http", {}).get("method", "GET") != "GET":
            return response(404, {"error": "Not found"})
        return remote_static_response(path, event.get("queryStringParameters") or {}, event.get("rawQueryString"))
    if path == "/config":
        return response(200, {"feedbackEnabled": os.environ.get("PAGE_FEEDBACK_ENABLED") == "true"})
    if path == "/market-analysis":
        if not authorized(event):
            return response(403, {"error": "Owner access required"})
        return read_market_analysis(event, boto3.client("rds-data"))
    if path == "/source-report":
        if not authorized(event):
            return response(403, {"error": "Owner access required"})
        return read_source_report(event, boto3.client("rds-data"))
    if path == "/vacancies" and (event.get("queryStringParameters") or {}).get("view") == "skills":
        if not authorized(event):
            return response(403, {"error": "Owner access required"})
        return read_skills(event, boto3.client("rds-data"))
    if path == "/vacancies" and (event.get("queryStringParameters") or {}).get("history") == "decisions":
        return read_feedback_history(event, boto3.client("rds-data"))
    if path == "/vacancies":
        return read_page(event, boto3.client("rds-data"))
    if path == "/linkedin":
        return read_linkedin(event, boto3.client("rds-data"))
    if path == "/yield":
        return read_yield(event, boto3.client("rds-data"))
    if path == "/quality":
        return read_quality(event, boto3.client("rds-data"))
    if path == "/feedback" and event.get("requestContext", {}).get("http", {}).get("method") == "POST":
        if not authorized(event):
            return response(403, {"error": "Owner access required"})
        return write_page_request(event, boto3.client("rds-data"))
    return response(404, {"error": "Not found"})
