package com.alexs.jobagent.source.repository;

import com.alexs.jobagent.source.dto.LinkedInBudgetCheckpointDTO;
import com.alexs.jobagent.source.entity.EnrichmentAllowanceEntity;
import java.sql.Timestamp;
import java.time.Instant;
import java.util.Objects;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

/** All mutations join the coordinator-fenced transaction. No provider accounting is fabricated. */
@Repository
public class LinkedInBudgetRepository {
    private static final String BUDGET_EXHAUSTED = "BUDGET_EXHAUSTED";
    private final JdbcTemplate jdbc;
    public LinkedInBudgetRepository(JdbcTemplate jdbc) { this.jdbc = jdbc; }

    // Caller owns the coordinator row lock for this transaction; accounting evidence is immutable.
    public EnrichmentAllowanceEntity allowance(Instant now) {
        var rows = jdbc.queryForList("SELECT * FROM linkedin_enrichment_budget_checkpoints ORDER BY sequence DESC LIMIT 1");
        if (rows.isEmpty()) { notice("CHECKPOINT_REQUIRED"); return null; }
        var c = rows.getFirst();
        if (!((Timestamp)c.get("valid_until")).toInstant().isAfter(now.plusSeconds(150))) {
            notice("CHECKPOINT_EXPIRED"); return null;
        }
        if (!Boolean.TRUE.equals(c.get("other_use_reconciled"))) {
            if (jdbc.queryForObject("SELECT count(*) FROM linkedin_enrichment_owner_notices WHERE reason='ACCOUNTING_MISMATCH' AND resolved_at IS NULL",Integer.class)==0) {
                notice("UNACCOUNTED_USAGE");
            }
            return null;
        }
        long held = jdbc.queryForObject("SELECT coalesce(sum(free_records),0) FROM linkedin_enrichment_budget_reservations WHERE state='HELD'",Long.class);
        // API credit totals are rounded; retain a two-credit safety margin instead of claiming exactness.
        int free = (int)Math.max(0, ((Number)c.get("left_credits")).longValue()
                - ((Number)c.get("other_reserved")).longValue() - 2 - held);
        var approvals = jdbc.queryForList("SELECT * FROM linkedin_enrichment_paid_approvals WHERE approved_at<=? AND valid_until>? ORDER BY approved_at DESC,id DESC LIMIT 1",
                time(now),time(now.plusSeconds(150)));
        UUID approval = null;
        long price = 0;
        int paid = 0;
        if (!approvals.isEmpty()) {
            var p = approvals.getFirst();
            approval = (UUID)p.get("id");
            var used = jdbc.queryForMap("SELECT coalesce(sum(CASE WHEN state='HELD' THEN paid_records ELSE accounted_paid_records END),0) records,"
                    + "coalesce(sum(CASE WHEN state='HELD' THEN paid_micro_usd ELSE accounted_micro_usd END),0) money "
                    + "FROM linkedin_enrichment_budget_reservations WHERE approval_id=? OR (state='HELD' AND paid_records>0)",approval);
            price = ((Number)p.get("price_ceiling_micro_usd")).longValue();
            long records = ((Number)p.get("record_limit")).longValue()-((Number)used.get("records")).longValue();
            long money = ((Number)p.get("money_limit_micro_usd")).longValue()-((Number)used.get("money")).longValue();
            paid = (int)Math.clamp(Math.min(records,money/price),0,1000000);
        }
        if (free+paid == 0) { notice(BUDGET_EXHAUSTED); return null; }
        return new EnrichmentAllowanceEntity((UUID)c.get("id"),free,approval,paid,price);
    }

    public void reserve(UUID batch, int count, EnrichmentAllowanceEntity allowance) {
        int free = Math.min(count,allowance.freeRecords());
        int paid = count-free;
        if (count<1 || count>10 || paid>allowance.paidRecords()) {
            throw new IllegalStateException("Budget reservation exceeds reviewed allocation");
        }
        jdbc.update("INSERT INTO linkedin_enrichment_budget_reservations(batch_id,checkpoint_id,approval_id,free_records,paid_records,paid_micro_usd) VALUES(?,?,?,?,?,?)",
                batch,allowance.checkpointId(),paid==0?null:allowance.approvalId(),free,paid,Math.multiplyExact(paid,allowance.priceCeilingMicroUsd()));
        if (count >= allowance.freeRecords()+allowance.paidRecords()) { notice(BUDGET_EXHAUSTED); }
    }

    public void confirm(LinkedInBudgetCheckpointDTO c, Instant now) {
        var duplicates = jdbc.queryForList("SELECT digest FROM linkedin_enrichment_budget_checkpoints WHERE id=?",String.class,c.id());
        if (!duplicates.isEmpty()) {
            if (!duplicates.getFirst().equals(c.digest())) { throw new IllegalArgumentException("Checkpoint identity has conflicting contents"); }
            allowance(now);
            return;
        }
        var latest = jdbc.queryForList("SELECT confirmed_at FROM linkedin_enrichment_budget_checkpoints ORDER BY sequence DESC LIMIT 1",Timestamp.class);
        if (!latest.isEmpty() && c.confirmedAt().isBefore(latest.getFirst().toInstant())) {
            throw new IllegalArgumentException("Checkpoint would rewind accounting evidence");
        }
        boolean consistent = true;
        for (var s : c.settlements()) {
            var row = jdbc.queryForMap("SELECT b.status,b.snapshot_id,r.state,r.free_records,r.paid_records,r.paid_micro_usd FROM linkedin_enrichment_batches b "
                    + "JOIN linkedin_enrichment_budget_reservations r ON r.batch_id=b.id WHERE b.id=? FOR UPDATE",s.batchId());
            if (!s.providerFinal() || !s.accountingFinal() || !Objects.equals(s.snapshotId(),row.get("snapshot_id")) || !"HELD".equals(row.get("state"))
                    || !java.util.Set.of("APPLIED","FAILED","EXHAUSTED").contains(row.get("status"))) {
                throw new IllegalArgumentException("Settlement does not identify a closed unreconciled snapshot");
            }
            int reserved = ((Number)row.get("free_records")).intValue()+((Number)row.get("paid_records")).intValue();
            consistent &= s.records()<=reserved && s.paidRecords()<=((Number)row.get("paid_records")).intValue()
                    && s.paidMicroUsd()<=((Number)row.get("paid_micro_usd")).longValue();
        }
        boolean reconciled = c.otherUseReconciled() && consistent;
        jdbc.update("INSERT INTO linkedin_enrichment_budget_checkpoints(id,digest,confirmed_at,valid_until,renewal_at,included_credits,used_credits,left_credits,other_reserved,other_use_reconciled,evidence_source) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                c.id(),c.digest(),time(c.confirmedAt()),time(c.validUntil()),time(c.renewalAt()),c.included(),c.used(),c.left(),c.otherReserved(),reconciled,c.evidenceSource());
        for (var s : c.settlements()) {
            jdbc.update("UPDATE linkedin_enrichment_budget_reservations SET state='RECONCILED',accounted_records=?,accounted_paid_records=?,accounted_micro_usd=?,reconciled_by=? WHERE batch_id=? AND state='HELD'",
                    s.records(),s.paidRecords(),s.paidMicroUsd(),c.id(),s.batchId());
        }
        if (c.paidApproval()!=null) {
            var p=c.paidApproval();
            jdbc.update("INSERT INTO linkedin_enrichment_paid_approvals(id,checkpoint_id,approved_at,valid_until,record_limit,money_limit_micro_usd,price_ceiling_micro_usd) VALUES(?,?,?,?,?,?,?)",
                    p.id(),c.id(),time(p.approvedAt()),time(p.validUntil()),p.records(),p.moneyMicroUsd(),p.priceMicroUsd());
        }
        resolveNotices(c,now,reconciled,consistent);
    }

    private void resolveNotices(LinkedInBudgetCheckpointDTO c,Instant now,boolean reconciled,boolean consistent) {
        if (reconciled) {
            var available=allowance(now);
            if (available!=null) {
                jdbc.update("UPDATE linkedin_enrichment_owner_notices SET resolved_at=? WHERE resolved_at IS NULL",time(now));
            } else {
                String unresolved=c.validUntil().isAfter(now.plusSeconds(150))?BUDGET_EXHAUSTED:"CHECKPOINT_EXPIRED";
                jdbc.update("UPDATE linkedin_enrichment_owner_notices SET resolved_at=? WHERE resolved_at IS NULL AND reason<>?",time(now),unresolved);
            }
        } else { notice(consistent ? "UNACCOUNTED_USAGE" : "ACCOUNTING_MISMATCH"); }
    }

    public void notice(String reason) {
        jdbc.update("INSERT INTO linkedin_enrichment_owner_notices(reason) VALUES(?) ON CONFLICT(reason) WHERE resolved_at IS NULL DO NOTHING",reason);
    }
    private static Timestamp time(Instant instant) { return Timestamp.from(instant); }
}
