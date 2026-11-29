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
        assertThrows(IllegalArgumentException.class,()->budgets.parse(input.replace("150000","100"),true));
        assertThrows(IllegalArgumentException.class,()->budgets.parse(input.replace("150000","1.5"),true));
    }
}
