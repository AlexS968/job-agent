package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.mock;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import org.springframework.transaction.PlatformTransactionManager;
import tools.jackson.databind.json.JsonMapper;

class LinkedInBudgetServiceTest {
    private final JsonMapper json=new JsonMapper();
    private final LinkedInBudgetService budgets=new LinkedInBudgetService(new MockEnvironment(),json,new SourceContentDigest(json),
            Clock.fixed(Instant.parse("2026-11-28T12:00:00Z"),ZoneOffset.UTC),null,null,mock(PlatformTransactionManager.class));
    private static final String CHECKPOINT="""
        {"id":"00000000-0000-0000-0000-000000000001","confirmed_at":"2026-11-28T11:00:00Z",
         "valid_until":"2026-11-30T00:00:00Z","renewal_at":"2026-12-01T00:00:00Z",
         "included_credits":5000,"used_credits":7,"left_credits":4993,"other_reserved":100,
         "other_use_reconciled":true,"evidence_source":"ACCOUNT_API_EXPORT","settlements":[]}
        """;

    @Test void confirmedRemainingAndOtherAccountUseRemainSeparateFromLocalCounters() {
        var checkpoint=budgets.parse(CHECKPOINT,false);
        assertEquals(4993,checkpoint.left());assertEquals(7,checkpoint.used());
        assertEquals(100,checkpoint.otherReserved());assertNull(checkpoint.paidApproval());
        assertEquals(checkpoint.digest(),budgets.parse(CHECKPOINT,false).digest());
    }

    @Test void unknownOrInconsistentMetadataAndAccidentalCredentialsAreRejectedWithoutEchoingInput() {
        for (String input:new String[]{null,"{bad json}",CHECKPOINT.replace("4993","5000"),
                CHECKPOINT.replace("\"other_use_reconciled\":true", "\"other_use_reconciled\":null"),
                CHECKPOINT.replace("\"settlements\":[]","\"api_key\":\"synthetic-secret\",\"settlements\":[]"),
                CHECKPOINT.replace("2026-11-30T00:00:00Z","2026-12-02T00:00:00Z")}) {
            var failure=assertThrows(IllegalArgumentException.class,()->budgets.parse(input,false));
            assertFalse(failure.getMessage().contains("synthetic-secret"));
            assertFalse(failure.getMessage().contains("bad json"));
        }
    }

    @Test void paidContinuationRequiresExplicitReviewMoneyCapPriceAndExpiry() {
        String approval="""
            ,"paid_approval":{"id":"00000000-0000-0000-0000-000000000002",
            "approved_at":"2026-11-28T11:00:00Z","valid_until":"2026-11-29T11:00:00Z",
            "record_limit":100,"money_limit_micro_usd":150000,"price_ceiling_micro_usd":1500}
            """;
        String input=CHECKPOINT.strip().replace("\"settlements\":[]}","\"settlements\":[]"+approval+"}");
        assertThrows(IllegalArgumentException.class,()->budgets.parse(input,false));
        var paid=budgets.parse(input,true).paidApproval();
        assertEquals(100,paid.records());assertEquals(150000,paid.moneyMicroUsd());
        String belowPrice=input.replace("150000","100");
        String nonIntegralMoney=input.replace("150000","1.5");
        assertThrows(IllegalArgumentException.class,()->budgets.parse(belowPrice,true));
        assertThrows(IllegalArgumentException.class,()->budgets.parse(nonIntegralMoney,true));
    }
    @Test void settlementRequiresFinalIdentityAndBoundedNonnegativeAccounting() {
        String settlement="""
          {"batch_id":"00000000-0000-0000-0000-000000000003","snapshot_id":"sd_synthetic",
           "records":2,"paid_records":1,"paid_micro_usd":1500,"provider_final":true,"accounting_final":true}
          """;
        String input=CHECKPOINT.replace("\"settlements\":[]","\"settlements\":["+settlement+"]");
        var parsed=budgets.parse(input,false).settlements().getFirst();
        assertEquals("sd_synthetic",parsed.snapshotId());assertEquals(2,parsed.records());
        assertEquals(1,parsed.paidRecords());assertEquals(1500,parsed.paidMicroUsd());
        String noJob=input.replace("\"sd_synthetic\"","null");
        assertNull(budgets.parse(noJob,false).settlements().getFirst().snapshotId());
        for (String invalid:new String[]{
                input.replace("\"provider_final\":true","\"provider_final\":false"),
                input.replace("\"accounting_final\":true","\"accounting_final\":false"),
                input.replace("\"sd_synthetic\"","\"sd_/unsafe\""),
                input.replace("\"paid_records\":1","\"paid_records\":3"),
                input.replace("\"records\":2","\"records\":-1"),
                input.replace("1500","1000000000001"),
                input.replace("00000000-0000-0000-0000-000000000003","not-a-uuid"),
                CHECKPOINT.replace("\"settlements\":[]","\"settlements\":["+settlement+","+settlement+"]")}) {
            assertThrows(IllegalArgumentException.class,()->budgets.parse(invalid,false));
        }
    }

    @Test void malformedOversizedAndInconsistentCheckpointEvidenceCannotAuthorizeBudget() {
        for (String invalid:new String[]{"null","[]"," ".repeat(64001),
                CHECKPOINT.replace("2026-11-28T11:00:00Z","2026-11-29T11:00:00Z"),
                CHECKPOINT.replace("2026-11-30T00:00:00Z","2026-11-27T00:00:00Z"),
                CHECKPOINT.replace("2026-11-30T00:00:00Z","2027-01-30T00:00:00Z").replace("2026-12-01T00:00:00Z","2027-02-01T00:00:00Z"),
                CHECKPOINT.replace("ACCOUNT_API_EXPORT","UNVERIFIED_SOURCE"),
                CHECKPOINT.replace("\"other_reserved\":100","\"other_reserved\":4994"),
                CHECKPOINT.replace("\"used_credits\":7","\"used_credits\":7.0"),
                CHECKPOINT.replace("\"settlements\":[]","\"settlements\":{}"),
                CHECKPOINT.replace("2026-11-28T11:00:00Z","invalid-date"),
                CHECKPOINT.replace("00000000-0000-0000-0000-000000000001","x".repeat(129))}) {
            assertThrows(IllegalArgumentException.class,()->budgets.parse(invalid,false));
        }
        String duplicates=CHECKPOINT.replace("\"settlements\":[]","\"settlements\":["+"{},".repeat(200)+"{}]");
        assertThrows(IllegalArgumentException.class,()->budgets.parse(duplicates,false));
        assertFalse(budgets.parse(CHECKPOINT.replace("\"other_use_reconciled\":true","\"other_use_reconciled\":false"),false).otherUseReconciled());
    }

}
