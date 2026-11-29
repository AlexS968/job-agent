package com.alexs.jobagent.source.service;

import com.alexs.jobagent.source.dto.LinkedInBudgetCheckpointDTO;
import com.alexs.jobagent.source.dto.LinkedInBudgetCheckpointDTO.PaidApprovalDTO;
import com.alexs.jobagent.source.dto.LinkedInBudgetCheckpointDTO.SettlementDTO;
import com.alexs.jobagent.source.repository.LinkedInBudgetRepository;
import com.alexs.jobagent.source.repository.LinkedInEnrichmentRepository;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import org.springframework.core.env.Environment;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** A reviewed manual accounting handoff; runtime never receives an Admin/Finance API key. */
@Service
public class LinkedInBudgetService {
    private static final String VALID_UNTIL = "valid_until";
    private static final String OTHER_USE_RECONCILED = "other_use_reconciled";
    private static final String PAID_APPROVAL = "paid_approval";
    private static final String SNAPSHOT_ID = "snapshot_id";
    private static final String ACCOUNTING_FINAL = "accounting_final";
    private static final String PROVIDER_FINAL = "provider_final";
    private final Environment environment;
    private final JsonMapper json;
    private final SourceContentDigest digests;
    private final Clock clock;
    private final LinkedInBudgetRepository budgets;
    private final LinkedInEnrichmentRepository work;
    private final TransactionTemplate transaction;

    public LinkedInBudgetService(Environment environment, JsonMapper json, SourceContentDigest digests,
            Clock clock, LinkedInBudgetRepository budgets, LinkedInEnrichmentRepository work,
            PlatformTransactionManager manager) {
        this.environment=environment; this.json=json; this.digests=digests; this.clock=clock;
        this.budgets=budgets; this.work=work; this.transaction=new TransactionTemplate(manager);
    }

    public UUID confirm(boolean paidExplicitlyReviewed) {
        if (TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("Budget confirmation owns its transaction");
        }
        var checkpoint=parse(environment.getProperty("JOBAGENT_BRIGHTDATA_BUDGET_JSON"),paidExplicitlyReviewed);
        UUID token=UUID.randomUUID();
        transaction.executeWithoutResult(s -> {
            if (!work.acquireAccounting(token,clock.instant())) {
                throw new IllegalStateException("Enrichment worker is active; accounting was not changed");
            }
            work.requireOwner(token,clock.instant());
            budgets.confirm(checkpoint,clock.instant());
            work.release(token);
        });
        return checkpoint.id();
    }

    LinkedInBudgetCheckpointDTO parse(String raw, boolean paidExplicitlyReviewed) {
        if (raw==null || raw.getBytes(java.nio.charset.StandardCharsets.UTF_8).length>64000) { throw invalid(); }
        JsonNode node;
        try { node=json.readTree(raw); } catch (RuntimeException malformed) { throw invalid(); }
        keys(node,Set.of("id","confirmed_at",VALID_UNTIL,"renewal_at","included_credits","used_credits",
                "left_credits","other_reserved",OTHER_USE_RECONCILED,"evidence_source","settlements",PAID_APPROVAL));
        Instant confirmed=instant(node,"confirmed_at");
        Instant valid=instant(node,VALID_UNTIL);
        Instant renewal=instant(node,"renewal_at");
        if (confirmed.isAfter(clock.instant().plusSeconds(60)) || !valid.isAfter(confirmed) || valid.isAfter(renewal)
                || Duration.between(confirmed,valid).compareTo(Duration.ofDays(35))>0) { throw invalid(); }
        int included=(int)number(node,"included_credits",5000);
        int used=(int)number(node,"used_credits",5001);
        int left=(int)number(node,"left_credits",5000);
        int other=(int)number(node,"other_reserved",5000);
        if (Math.abs(included-used-left)>1 || left>included || other>left || !node.path(OTHER_USE_RECONCILED).isBoolean()) { throw invalid(); }
        String source=text(node,"evidence_source");
        if (!Set.of("CONTROL_PANEL","ACCOUNT_API_EXPORT").contains(source)) { throw invalid(); }
        var settlements=settlements(node);
        var paid=paidApproval(node,confirmed,valid,paidExplicitlyReviewed);
        return new LinkedInBudgetCheckpointDTO(id(node,"id"),digests.digest(node,Set.of()),confirmed,valid,renewal,
                included,used,left,other,node.path(OTHER_USE_RECONCILED).asBoolean(),source,java.util.List.copyOf(settlements),paid);
    }

    private static java.util.List<SettlementDTO> settlements(JsonNode node) {
        var settlements=new ArrayList<SettlementDTO>();
        var ids=new HashSet<UUID>();
        JsonNode input=node.path("settlements");
        if (!input.isArray() || input.size()>200) { throw invalid(); }
        for (JsonNode entry:input) {
            keys(entry,Set.of("batch_id",SNAPSHOT_ID,"records","paid_records","paid_micro_usd",PROVIDER_FINAL,ACCOUNTING_FINAL));
            UUID id=id(entry,"batch_id");
            if (!ids.add(id)) { throw invalid(); }
            String snapshot=entry.path(SNAPSHOT_ID).isNull()?null:text(entry,SNAPSHOT_ID);
            if (snapshot!=null && !snapshot.matches("s(d)?_[A-Za-z0-9_-]{1,110}")) { throw invalid(); }
            int records=(int)number(entry,"records",1000000);
            int paidRecords=(int)number(entry,"paid_records",1000000);
            if (paidRecords>records || !entry.path(PROVIDER_FINAL).isBoolean() || !entry.path(PROVIDER_FINAL).asBoolean()
                    || !entry.path(ACCOUNTING_FINAL).isBoolean() || !entry.path(ACCOUNTING_FINAL).asBoolean()) { throw invalid(); }
            settlements.add(new SettlementDTO(id,snapshot,records,paidRecords,number(entry,"paid_micro_usd",1000000000000L),true,true));
        }
        return java.util.List.copyOf(settlements);
    }

    private static PaidApprovalDTO paidApproval(JsonNode node,Instant confirmed,Instant valid,boolean paidExplicitlyReviewed) {
        PaidApprovalDTO paid=null;
        if (!node.path(PAID_APPROVAL).isMissingNode() && !node.path(PAID_APPROVAL).isNull()) {
            if (!paidExplicitlyReviewed) { throw new IllegalArgumentException("Separate explicit paid budget review is required"); }
            var p=node.path(PAID_APPROVAL);
            keys(p,Set.of("id","approved_at",VALID_UNTIL,"record_limit","money_limit_micro_usd","price_ceiling_micro_usd"));
            Instant approved=instant(p,"approved_at");
            Instant until=instant(p,VALID_UNTIL);
            int records=(int)number(p,"record_limit",1000000);
            long money=number(p,"money_limit_micro_usd",1000000000000L);
            long price=number(p,"price_ceiling_micro_usd",1000000000000L);
            if (approved.isAfter(confirmed) || !until.isAfter(approved) || until.isAfter(valid) || records==0 || price==0 || money<price) { throw invalid(); }
            paid=new PaidApprovalDTO(id(p,"id"),approved,until,records,money,price);
        }
        return paid;
    }

    private static void keys(JsonNode node, Set<String> accepted) {
        if (node==null || !node.isObject()) { throw invalid(); }
        for (var property:node.properties()) {
            if (!accepted.contains(property.getKey())) { throw invalid(); }
        }
    }
    private static String text(JsonNode node,String name) {
        if (!node.path(name).isTextual() || node.path(name).asText().length()>128) { throw invalid(); }
        return node.path(name).asText();
    }
    private static UUID id(JsonNode node,String name) {
        try { return UUID.fromString(text(node,name)); } catch (RuntimeException malformed) { throw invalid(); }
    }
    private static Instant instant(JsonNode node,String name) {
        try { return Instant.parse(text(node,name)); } catch (RuntimeException malformed) { throw invalid(); }
    }
    private static long number(JsonNode node,String name,long maximum) {
        var value=node.path(name);
        if (!value.isIntegralNumber() || !value.asText().matches("\\d{1,13}")) { throw invalid(); }
        long result=Long.parseLong(value.asText());
        if (result>maximum) { throw invalid(); }
        return result;
    }
    private static IllegalArgumentException invalid() { return new IllegalArgumentException("Invalid reviewed budget metadata"); }
}
