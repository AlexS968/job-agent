-- Provider work is independent of Gmail completion and historical report/feedback state.
CREATE TABLE linkedin_enrichment_control (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    lease_token uuid, lease_until timestamptz, halted_reason varchar(48), pause_until timestamptz,
    CHECK ((lease_token IS NULL) = (lease_until IS NULL))
);
INSERT INTO linkedin_enrichment_control(singleton) VALUES (true);
CREATE TABLE linkedin_enrichment_months (
    month date PRIMARY KEY CHECK (extract(day FROM month)=1),
    unique_postings integer NOT NULL DEFAULT 0 CHECK (unique_postings >= 0),
    input_attempts integer NOT NULL DEFAULT 0 CHECK (input_attempts >= 0),
    http_requests integer NOT NULL DEFAULT 0 CHECK (http_requests BETWEEN 0 AND 12000)
);
CREATE TABLE linkedin_enrichment_month_jobs (
    month date NOT NULL REFERENCES linkedin_enrichment_months(month), job_id varchar(32) NOT NULL,
    PRIMARY KEY(month,job_id)
);
CREATE TABLE linkedin_enrichment_batches (
    id uuid PRIMARY KEY,
    status varchar(24) NOT NULL CHECK (status IN ('SUBMITTING','RUNNING','APPLIED','UNCERTAIN','FAILED','EXHAUSTED')),
    snapshot_id varchar(128) UNIQUE,
    started_at timestamptz NOT NULL,
    next_read_at timestamptz NOT NULL,
    read_requests integer NOT NULL DEFAULT 0 CHECK (read_requests BETWEEN 0 AND 20),
    reason varchar(48), http_status integer,
    returned_records integer CHECK(returned_records BETWEEN 0 AND 20),
    record_errors integer CHECK(record_errors BETWEEN 0 AND returned_records),
    CHECK (snapshot_id IS NULL OR snapshot_id ~ '^s(d)?_[A-Za-z0-9_-]{1,110}$')
);
CREATE TABLE linkedin_enrichment_work (
    vacancy_id bigint PRIMARY KEY REFERENCES vacancies(id),
    job_id varchar(32) NOT NULL UNIQUE CHECK (job_id ~ '^[0-9]{4,32}$'),
    canonical_url text NOT NULL,
    status varchar(24) NOT NULL CHECK (status IN ('PENDING','SUBMITTING','RUNNING','ACQUIRED','UNAVAILABLE',
        'RETRYABLE_FAILURE','EXHAUSTED','UNCERTAIN','REVIEW','SKIPPED')),
    attempts integer NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 2),
    batch_id uuid REFERENCES linkedin_enrichment_batches(id),
    created_at timestamptz NOT NULL DEFAULT now(), next_attempt timestamptz NOT NULL DEFAULT now(), reason varchar(48)
);
CREATE INDEX linkedin_enrichment_due ON linkedin_enrichment_work(next_attempt,vacancy_id)
    WHERE status IN ('PENDING','RETRYABLE_FAILURE');
CREATE UNIQUE INDEX linkedin_enrichment_single_collection ON linkedin_enrichment_batches((true))
    WHERE status IN ('SUBMITTING','RUNNING','UNCERTAIN');
CREATE TABLE linkedin_enrichment_inputs (
    batch_id uuid NOT NULL REFERENCES linkedin_enrichment_batches(id),
    vacancy_id bigint NOT NULL REFERENCES linkedin_enrichment_work(vacancy_id),
    job_id varchar(32) NOT NULL, canonical_url text NOT NULL,
    attempt integer NOT NULL CHECK (attempt BETWEEN 1 AND 2), outcome varchar(24), reason varchar(48),
    PRIMARY KEY(batch_id,vacancy_id)
);
CREATE TABLE linkedin_enrichment_evidence (
    vacancy_id bigint PRIMARY KEY REFERENCES linkedin_enrichment_work(vacancy_id),
    source_item_id bigint NOT NULL UNIQUE REFERENCES source_items(id),
    batch_id uuid NOT NULL REFERENCES linkedin_enrichment_batches(id),
    acquired_at timestamptz NOT NULL, provider_timestamp timestamptz,
    company_name varchar(255), application_url varchar(2048),
    description_excerpt text NOT NULL CHECK (length(description_excerpt)<=8000),
    description_truncated boolean NOT NULL,
    description_source varchar(24) NOT NULL DEFAULT 'SUMMARY_FALLBACK'
        CHECK (description_source IN ('FORMATTED_DESCRIPTION','SUMMARY_FALLBACK')),
    posted_date_reported varchar(120), posted_relative varchar(120),
    date_precision varchar(40) NOT NULL CHECK (date_precision IN ('UNKNOWN','RELATIVE_DERIVED','PROVIDER_REPORTED_UNVERIFIED')),
    working_arrangement varchar(12) NOT NULL CHECK (working_arrangement IN ('REMOTE','HYBRID','ONSITE','UNKNOWN')),
    application_availability boolean,
    availability_status varchar(12) NOT NULL DEFAULT 'UNVERIFIED' CHECK (availability_status='UNVERIFIED')
);
-- Owner-confirmed provider accounting is separate from local operational counters.
CREATE TABLE linkedin_enrichment_budget_checkpoints (
    id uuid PRIMARY KEY, sequence bigint GENERATED ALWAYS AS IDENTITY UNIQUE,
    digest char(64) NOT NULL, confirmed_at timestamptz NOT NULL, valid_until timestamptz NOT NULL,
    renewal_at timestamptz NOT NULL, included_credits integer NOT NULL CHECK(included_credits BETWEEN 0 AND 5000),
    used_credits integer NOT NULL CHECK(used_credits >= 0), left_credits integer NOT NULL CHECK(left_credits >= 0),
    other_reserved integer NOT NULL CHECK(other_reserved >= 0), other_use_reconciled boolean NOT NULL,
    evidence_source varchar(24) NOT NULL CHECK(evidence_source IN ('CONTROL_PANEL','ACCOUNT_API_EXPORT')),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    CHECK(confirmed_at < valid_until AND valid_until <= renewal_at)
);
CREATE TABLE linkedin_enrichment_paid_approvals (
    id uuid PRIMARY KEY, checkpoint_id uuid NOT NULL REFERENCES linkedin_enrichment_budget_checkpoints(id),
    approved_at timestamptz NOT NULL, valid_until timestamptz NOT NULL,
    record_limit integer NOT NULL CHECK(record_limit BETWEEN 1 AND 1000000),
    money_limit_micro_usd bigint NOT NULL CHECK(money_limit_micro_usd > 0),
    price_ceiling_micro_usd bigint NOT NULL CHECK(price_ceiling_micro_usd > 0),
    CHECK(approved_at < valid_until)
);
CREATE TABLE linkedin_enrichment_budget_reservations (
    batch_id uuid PRIMARY KEY REFERENCES linkedin_enrichment_batches(id),
    checkpoint_id uuid NOT NULL REFERENCES linkedin_enrichment_budget_checkpoints(id),
    approval_id uuid REFERENCES linkedin_enrichment_paid_approvals(id),
    free_records integer NOT NULL CHECK(free_records BETWEEN 0 AND 10),
    paid_records integer NOT NULL CHECK(paid_records BETWEEN 0 AND 10),
    paid_micro_usd bigint NOT NULL CHECK(paid_micro_usd >= 0),
    state varchar(16) NOT NULL DEFAULT 'HELD' CHECK(state IN ('HELD','RECONCILED')),
    accounted_records integer CHECK(accounted_records >= 0),
    accounted_paid_records integer CHECK(accounted_paid_records >= 0),
    accounted_micro_usd bigint CHECK(accounted_micro_usd >= 0),
    reconciled_by uuid REFERENCES linkedin_enrichment_budget_checkpoints(id),
    CHECK((state='HELD' AND accounted_records IS NULL AND accounted_paid_records IS NULL AND accounted_micro_usd IS NULL AND reconciled_by IS NULL)
       OR (state='RECONCILED' AND accounted_records IS NOT NULL AND accounted_paid_records IS NOT NULL
           AND accounted_micro_usd IS NOT NULL AND reconciled_by IS NOT NULL AND accounted_paid_records<=accounted_records)),
    CHECK(free_records + paid_records BETWEEN 1 AND 10),
    CHECK((paid_records = 0 AND approval_id IS NULL AND paid_micro_usd = 0) OR (paid_records > 0 AND approval_id IS NOT NULL))
);
CREATE TABLE linkedin_enrichment_owner_notices (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, reason varchar(48) NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz
);
CREATE UNIQUE INDEX linkedin_enrichment_one_open_notice ON linkedin_enrichment_owner_notices(reason)
    WHERE resolved_at IS NULL;
CREATE VIEW linkedin_enrichment_owner_status WITH (security_barrier=true) AS
SELECT jsonb_build_object(
  'pending', (SELECT count(*) FROM linkedin_enrichment_work WHERE status IN ('PENDING','RETRYABLE_FAILURE')),
  'oldestPendingAt', (SELECT min(created_at) FROM linkedin_enrichment_work WHERE status IN ('PENDING','RETRYABLE_FAILURE')),
  'notices', (SELECT coalesce(jsonb_agg(n ORDER BY id),'[]') FROM
      (SELECT id,reason,created_at FROM linkedin_enrichment_owner_notices WHERE resolved_at IS NULL ORDER BY id LIMIT 8) n),
  'checkpoint', (SELECT jsonb_build_object('confirmedAt',confirmed_at,'validUntil',valid_until,
      'renewalAt',renewal_at,'providerConfirmedLeft',left_credits,'otherReserved',other_reserved,
      'otherUseReconciled',other_use_reconciled) FROM linkedin_enrichment_budget_checkpoints ORDER BY sequence DESC LIMIT 1),
  'heldRecords', (SELECT coalesce(sum(free_records+paid_records),0) FROM linkedin_enrichment_budget_reservations WHERE state='HELD'),
  'paidHeldMicroUsd', (SELECT coalesce(sum(paid_micro_usd),0) FROM linkedin_enrichment_budget_reservations WHERE state='HELD')
) AS status;

-- Immutable acquired evidence; application only inserts. Corrections require new, reviewed versioning.
DO $$ BEGIN
    IF EXISTS (SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN
        GRANT SELECT,INSERT,UPDATE ON linkedin_enrichment_control,linkedin_enrichment_months,
            linkedin_enrichment_batches,linkedin_enrichment_work TO job_agent_app;
        GRANT SELECT,INSERT ON linkedin_enrichment_month_jobs,linkedin_enrichment_evidence,linkedin_enrichment_inputs TO job_agent_app;
        REVOKE UPDATE,DELETE,TRUNCATE ON linkedin_enrichment_evidence,linkedin_enrichment_month_jobs,linkedin_enrichment_inputs FROM job_agent_app;
        GRANT SELECT,INSERT ON linkedin_enrichment_budget_checkpoints,linkedin_enrichment_paid_approvals,
            linkedin_enrichment_budget_reservations,linkedin_enrichment_owner_notices TO job_agent_app;
        REVOKE UPDATE,DELETE,TRUNCATE ON linkedin_enrichment_budget_checkpoints,linkedin_enrichment_paid_approvals,
            linkedin_enrichment_budget_reservations,linkedin_enrichment_owner_notices FROM job_agent_app;
        GRANT UPDATE(state,accounted_records,accounted_paid_records,accounted_micro_usd,reconciled_by)
            ON linkedin_enrichment_budget_reservations TO job_agent_app;
        GRANT UPDATE(resolved_at) ON linkedin_enrichment_owner_notices TO job_agent_app;
        GRANT USAGE,SELECT ON SEQUENCE linkedin_enrichment_budget_checkpoints_sequence_seq,
            linkedin_enrichment_owner_notices_id_seq TO job_agent_app;
        REVOKE INSERT,UPDATE,DELETE ON linkedin_enrichment_owner_status FROM job_agent_app;
        GRANT SELECT ON linkedin_enrichment_owner_status TO job_agent_app;
        GRANT UPDATE(outcome,reason) ON linkedin_enrichment_inputs TO job_agent_app;
        REVOKE DELETE,TRUNCATE ON linkedin_enrichment_control,linkedin_enrichment_months,
            linkedin_enrichment_batches,linkedin_enrichment_work FROM job_agent_app;
    END IF;
END $$;
