package com.alexs.jobagent.source.repository;

import com.alexs.jobagent.source.dto.LinkedInPostingDTO;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import java.sql.Timestamp;
import java.time.Instant;
import java.time.LocalDate;
import java.util.List;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/** Mutations are fenced by the coordinator token inside the service's short transactions. */
@Repository
public class LinkedInEnrichmentRepository {
    private static final String EXHAUSTED = "EXHAUSTED";
    private static final String UNCERTAIN = "UNCERTAIN";
    private final JdbcTemplate jdbc;
    private final LinkedInBudgetRepository budgets;

    public LinkedInEnrichmentRepository(JdbcTemplate jdbc, LinkedInBudgetRepository budgets) { this.jdbc = jdbc; this.budgets = budgets; }

    public void enroll(long vacancyId, String jobId, String url, boolean skip) {
        jdbc.update("INSERT INTO linkedin_enrichment_work(vacancy_id,job_id,canonical_url,status,reason,salary_facts_eligible) "
                + "VALUES (?,?,?,?,?,true) ON CONFLICT (vacancy_id) DO NOTHING", vacancyId, jobId, url,
                skip ? "SKIPPED" : "PENDING", skip ? "EXPLICIT_OTHER_PROFESSION" : null);
    }

    public boolean salaryFactsEligible(long vacancyId) {
        return Boolean.TRUE.equals(jdbc.queryForObject("SELECT salary_facts_eligible FROM linkedin_enrichment_work WHERE vacancy_id=?", Boolean.class, vacancyId));
    }

    public boolean acquire(UUID token, Instant now) {
        int changed = jdbc.update("UPDATE linkedin_enrichment_control SET lease_token=?,lease_until=? "
                + "WHERE singleton AND (lease_until IS NULL OR lease_until < ?) AND halted_reason IS NULL "
                + "AND (pause_until IS NULL OR pause_until<=?)", token, time(now.plusSeconds(180)), time(now), time(now));
        if (changed == 0) { return false; }
        int abandoned = jdbc.update("UPDATE linkedin_enrichment_batches SET status='UNCERTAIN',reason='INTERRUPTED_SUBMISSION' "
                + "WHERE status='SUBMITTING'");
        if (abandoned > 0) {
            jdbc.update("UPDATE linkedin_enrichment_work SET status='UNCERTAIN',reason='INTERRUPTED_SUBMISSION' "
                    + "WHERE status='SUBMITTING'");
            halt("UNCERTAIN_SUBMISSION");
            release(token);
            return false;
        }
        return true;
    }

    public boolean owned(UUID token, Instant now) {
        return Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS (SELECT FROM linkedin_enrichment_control "
                + "WHERE singleton AND lease_token=? AND lease_until>?)", Boolean.class, token, time(now.plusSeconds(9))));
    }

    public boolean acquireAccounting(UUID token, Instant now) {
        return jdbc.update("UPDATE linkedin_enrichment_control SET lease_token=?,lease_until=? WHERE singleton "
                + "AND (lease_until IS NULL OR lease_until<?)", token,time(now.plusSeconds(180)),time(now))==1;
    }

    public boolean acquireReview(UUID token, Instant now) {
        return jdbc.update("UPDATE linkedin_enrichment_control SET lease_token=?,lease_until=? WHERE singleton "
                + "AND (lease_until IS NULL OR lease_until<?) AND (pause_until IS NULL OR pause_until<=?)",
                token,time(now.plusSeconds(180)),time(now),time(now))==1;
    }

    public void requireOwner(UUID token, Instant now) {
        var found = jdbc.queryForList("SELECT singleton FROM linkedin_enrichment_control WHERE lease_token=? "
                + "AND lease_until>? FOR UPDATE", Boolean.class, token, time(now));
        if (found.isEmpty()) { throw new IllegalStateException("Enrichment claim is no longer owned"); }
    }

    public void release(UUID token) {
        jdbc.update("UPDATE linkedin_enrichment_control SET lease_token=NULL,lease_until=NULL WHERE lease_token=?", token);
    }

    public void halt(String reason) {
        jdbc.update("UPDATE linkedin_enrichment_control SET halted_reason=? WHERE singleton", reason);
    }

    public EnrichmentBatchEntity active() {
        List<UUID> ids = jdbc.queryForList("SELECT id FROM linkedin_enrichment_batches WHERE status='RUNNING' "
                + "ORDER BY started_at LIMIT 1", UUID.class);
        return ids.isEmpty() ? null : batch(ids.getFirst());
    }

    public EnrichmentBatchEntity batch(UUID id) {
        var rows = jdbc.query("SELECT id,status,snapshot_id,started_at,next_read_at,read_requests "
                + "FROM linkedin_enrichment_batches WHERE id=?", (rs,n) -> new EnrichmentBatchEntity(
                        rs.getObject(1,UUID.class),rs.getString(2),rs.getString(3),rs.getTimestamp(4).toInstant(),
                        rs.getTimestamp(5).toInstant(),rs.getInt(6), List.of()), id);
        if (rows.isEmpty()) { throw new IllegalArgumentException("Unknown enrichment batch"); }
        var row = rows.getFirst();
        var items = jdbc.query("SELECT i.vacancy_id,i.job_id,i.canonical_url,w.status,w.attempts "
                + "FROM linkedin_enrichment_inputs i JOIN linkedin_enrichment_work w USING(vacancy_id) "
                + "WHERE i.batch_id=? ORDER BY i.vacancy_id", (rs,n) -> new WorkEntity(rs.getLong(1),
                rs.getString(2),rs.getString(3),rs.getString(4),rs.getInt(5)), id);
        return new EnrichmentBatchEntity(row.id(),row.status(),row.snapshotId(),row.startedAt(),row.nextReadAt(),row.readRequests(),items);
    }

    public EnrichmentBatchEntity reserve(UUID token, Instant now, LocalDate month, int invocationSlots) {
        requireOwner(token, now);
        if (Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS (SELECT FROM linkedin_enrichment_batches "
                + "WHERE status IN ('SUBMITTING','RUNNING','UNCERTAIN'))", Boolean.class))) { return null; }
        jdbc.update("INSERT INTO linkedin_enrichment_months(month) VALUES (?) ON CONFLICT DO NOTHING", month);
        int http = jdbc.queryForObject("SELECT http_requests FROM linkedin_enrichment_months WHERE month=? FOR UPDATE",Integer.class,month);
        if (http >= 12000) { return null; }
        var allowance = budgets.allowance(now);
        if (allowance == null) { return null; }
        int available = Math.min(invocationSlots, allowance.maximumInputs());
        if (available<=0) { return null; }
        var items = jdbc.query("SELECT vacancy_id,job_id,canonical_url,status,attempts FROM linkedin_enrichment_work "
                + "WHERE status IN ('PENDING','RETRYABLE_FAILURE') AND attempts<2 AND next_attempt<=? "
                + "ORDER BY next_attempt,vacancy_id LIMIT ? FOR UPDATE SKIP LOCKED", (rs,n)->new WorkEntity(
                        rs.getLong(1),rs.getString(2),rs.getString(3),rs.getString(4),rs.getInt(5)),time(now),available);
        if (items.isEmpty()) { return null; }
        UUID id = UUID.randomUUID();
        jdbc.update("INSERT INTO linkedin_enrichment_batches(id,status,started_at,next_read_at) VALUES (?,'SUBMITTING',?,?)",
                id,time(now),time(now));
        budgets.reserve(id, items.size(), allowance);
        int distinct = 0;
        for (var item : items) {
            distinct += jdbc.update("INSERT INTO linkedin_enrichment_month_jobs(month,job_id) VALUES (?,?) ON CONFLICT DO NOTHING",month,item.jobId());
            jdbc.update("INSERT INTO linkedin_enrichment_inputs(batch_id,vacancy_id,job_id,canonical_url,attempt) VALUES (?,?,?,?,?)",
                    id,item.vacancyId(),item.jobId(),item.url(),item.attempts()+1);
            jdbc.update("UPDATE linkedin_enrichment_work SET status='SUBMITTING',attempts=attempts+1,batch_id=?,reason=NULL WHERE vacancy_id=?",
                    id,item.vacancyId());
        }
        jdbc.update("UPDATE linkedin_enrichment_months SET unique_postings=unique_postings+?,input_attempts=input_attempts+? WHERE month=?",
                distinct,items.size(),month);
        return batch(id);
    }

    public boolean request(UUID token, UUID batchId, Instant now, LocalDate month, boolean read) {
        requireOwner(token,now);
        if (!owned(token, now)) { return false; }
        jdbc.update("INSERT INTO linkedin_enrichment_months(month) VALUES (?) ON CONFLICT DO NOTHING",month);
        if (read && jdbc.queryForObject("SELECT read_requests FROM linkedin_enrichment_batches WHERE id=?",Integer.class,batchId)>=20) {
            finish(batchId,EXHAUSTED,"READ_LIMIT",0,now);
            return false;
        }
        if (jdbc.update("UPDATE linkedin_enrichment_months SET http_requests=http_requests+1 WHERE month=? AND http_requests<12000",month)==0) {
            return false;
        }
        if (read) { jdbc.update("UPDATE linkedin_enrichment_batches SET read_requests=read_requests+1 WHERE id=?",batchId); }
        return true;
    }

    public void attach(UUID id, String snapshotId) {
        jdbc.update("UPDATE linkedin_enrichment_batches SET status='RUNNING',snapshot_id=?,reason=NULL WHERE id=?",snapshotId,id);
        jdbc.update("UPDATE linkedin_enrichment_work SET status='RUNNING',reason=NULL WHERE batch_id=? AND status<>'ACQUIRED'",id);
    }

    public void defer(UUID id, Instant next, String reason) {
        jdbc.update("UPDATE linkedin_enrichment_batches SET next_read_at=?,reason=? WHERE id=?",time(next),reason,id);
    }

    public void finish(UUID id, String batchStatus, String reason, int http, Instant now) {
        jdbc.update("UPDATE linkedin_enrichment_batches SET status=?,reason=?,http_status=? WHERE id=?",batchStatus,reason,http==0?null:http,id);
        String workStatus = switch (batchStatus) {
            case UNCERTAIN -> UNCERTAIN;
            case EXHAUSTED -> EXHAUSTED;
            default -> "REVIEW";
        };
        jdbc.update("UPDATE linkedin_enrichment_work SET status=?,reason=?,next_attempt=? WHERE batch_id=? AND status IN ('SUBMITTING','RUNNING')",
                workStatus,reason,time(now.plusSeconds(3600)),id);
        if (UNCERTAIN.equals(batchStatus)) { halt("UNCERTAIN_SUBMISSION"); }
    }

    public void notSubmitted(UUID id, Instant now) {
        finish(id, "FAILED", "REQUEST_BUDGET", 0, now);
        jdbc.update("UPDATE linkedin_enrichment_work SET status=CASE WHEN attempts<2 THEN 'RETRYABLE_FAILURE' "
                + "ELSE 'EXHAUSTED' END WHERE batch_id=? AND status='REVIEW'", id);
    }

    public void rejected(UUID id, String reason, int http, Instant now) {
        finish(id,"FAILED",reason,http,now);
        if (http==429) {
            jdbc.update("UPDATE linkedin_enrichment_control SET pause_until=? WHERE singleton",time(now.plusSeconds(3600)));
            jdbc.update("UPDATE linkedin_enrichment_work SET status=CASE WHEN attempts<2 THEN 'RETRYABLE_FAILURE' ELSE 'EXHAUSTED' END "
                    + "WHERE batch_id=? AND status='REVIEW'",id);
        } else { halt("PROVIDER_CONFIGURATION_REVIEW"); }
    }

    public void readFailure(UUID id, String reason, int http, Instant now) {
        defer(id,now.plusSeconds(3600),reason);
        if (http==429) { jdbc.update("UPDATE linkedin_enrichment_control SET pause_until=? WHERE singleton",time(now.plusSeconds(3600))); }
        if (http==401 || http==403) { halt("PROVIDER_CONFIGURATION_REVIEW"); }
        if (http==404) { finish(id,EXHAUSTED,"SNAPSHOT_UNAVAILABLE",http,now); }
    }

    public void downloadReceipt(UUID batch, int records, int errors) {
        int recorded=jdbc.update("UPDATE linkedin_enrichment_batches SET returned_records=?,record_errors=? WHERE id=? AND returned_records IS NULL",
                records,errors,batch);
        if (recorded==0 && !Boolean.TRUE.equals(jdbc.queryForObject("SELECT returned_records=? AND record_errors=? FROM linkedin_enrichment_batches WHERE id=?",
                Boolean.class,records,errors,batch))) {
            throw new com.alexs.jobagent.source.exception.LinkedInEnrichmentException("SNAPSHOT_RECORD_COUNTS_CHANGED",0);
        }
    }

    public boolean lockWork(UUID batchId, long vacancyId) {
        return !jdbc.queryForList("SELECT vacancy_id FROM linkedin_enrichment_work WHERE vacancy_id=? AND batch_id=? "
                + "AND status='RUNNING' FOR UPDATE",Long.class,vacancyId,batchId).isEmpty();
    }

    public void outcome(UUID batch, long vacancy, String status, String reason, Instant now) {
        jdbc.update("UPDATE linkedin_enrichment_inputs SET outcome=?,reason=? WHERE batch_id=? AND vacancy_id=? AND outcome IS NULL",
                status,reason,batch,vacancy);
        jdbc.update("UPDATE linkedin_enrichment_work SET status=CASE WHEN ?='RETRYABLE_FAILURE' AND attempts>=2 "
                + "THEN 'EXHAUSTED' ELSE ? END,reason=?,next_attempt=? WHERE vacancy_id=? AND batch_id=? AND status='RUNNING'",
                status,status,reason,time(now.plusSeconds(3600)),vacancy,batch);
    }

    public void evidence(UUID batch, long vacancy, long source, LinkedInPostingDTO value, Instant now) {
        jdbc.update("INSERT INTO linkedin_enrichment_evidence(vacancy_id,source_item_id,batch_id,acquired_at,provider_timestamp, "
                + "company_name,application_url,description_excerpt,description_truncated,posted_date_reported,posted_relative, "
                + "date_precision,working_arrangement,application_availability,description_source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                vacancy,source,batch,time(now),value.providerTimestamp()==null?null:time(value.providerTimestamp()),
                value.company(),value.applicationUrl(),value.description().substring(0,Math.min(8000,value.description().length())),
                value.description().length()>8000,value.postedDate(),value.postedRelative(),value.datePrecision(),
                value.arrangement(),value.applicationAvailability(),value.descriptionSource());
    }

    public String status(LocalDate month) {
        return jdbc.queryForObject("SELECT json_build_object('work',(SELECT coalesce(json_object_agg(status,n),'{}'::json) "
                + "FROM (SELECT status,count(*) n FROM linkedin_enrichment_work GROUP BY status) counts),"
                + "'month',?::text,'usage',(SELECT row_to_json(usage) FROM (SELECT unique_postings,input_attempts,http_requests "
                + "FROM linkedin_enrichment_months WHERE month=?) usage),'halt',(SELECT halted_reason FROM linkedin_enrichment_control),"
                + "'budget',(SELECT status FROM linkedin_enrichment_owner_status),"
                + "'batches',(SELECT coalesce(json_agg(b),'[]'::json) FROM (SELECT id,status,snapshot_id,started_at,next_read_at,reason,http_status,read_requests,returned_records,record_errors "
                + "FROM linkedin_enrichment_batches ORDER BY started_at DESC LIMIT 10) b))::text",String.class,month.toString(),month);
    }

    public void clearHalt() {
        if (Boolean.TRUE.equals(jdbc.queryForObject("SELECT EXISTS (SELECT FROM linkedin_enrichment_batches WHERE status IN ('SUBMITTING','UNCERTAIN'))",Boolean.class))) {
            throw new IllegalStateException("Reconcile uncertain submission before releasing the provider gate");
        }
        jdbc.update("UPDATE linkedin_enrichment_control SET halted_reason=NULL WHERE singleton");
    }

    private static Timestamp time(Instant value) { return Timestamp.from(value); }
}
