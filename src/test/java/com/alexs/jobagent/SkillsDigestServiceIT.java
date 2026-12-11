package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;
import java.time.*;
import java.util.concurrent.atomic.AtomicBoolean;
import com.alexs.jobagent.skills.repository.SkillsDigestRepository;
import com.alexs.jobagent.skills.service.SkillsDigestService;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.testcontainers.postgresql.PostgreSQLContainer;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.*;
import tools.jackson.databind.json.JsonMapper;

/** Real transaction boundaries with an explicit synthetic repository probe; production SQL is tested under runtime roles in Python. */
@SpringBootTest
class SkillsDigestServiceIT {
    private static final PostgreSQLContainer POSTGRES=new PostgreSQLContainer("postgres:17.11-alpine").withDatabaseName("digest_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static {POSTGRES.start();}
    @DynamicPropertySource static void database(DynamicPropertyRegistry r) {r.add("spring.datasource.url",POSTGRES::getJdbcUrl);r.add("spring.datasource.username",POSTGRES::getUsername);r.add("spring.datasource.password",POSTGRES::getPassword);}
    @Autowired JdbcTemplate jdbc;
    @Autowired PlatformTransactionManager manager;
    @Autowired JsonMapper json;
    private final Instant now=Instant.parse("2026-12-11T18:00:00Z");
    private SqsClient sqs;
    private ObjectProvider<SqsClient> provider;
    private SkillsDigestRepository probe;
    private AtomicBoolean queueCompleted;
    private static final String JOB="""
      {"outcome":"READY","id":"11111111-1111-4111-8111-111111111111","generation":"22222222-2222-4222-8222-222222222222",
       "queue_claim":"33333333-3333-4333-8333-333333333333","body":"synthetic-body","group_id":"123:456"}
      """;
    @SuppressWarnings("unchecked")
    @BeforeEach void setUp() {
        jdbc.execute("CREATE TABLE IF NOT EXISTS synthetic_digest_probe(id integer PRIMARY KEY,outcome text)");jdbc.execute("TRUNCATE synthetic_digest_probe");
        sqs=mock(SqsClient.class);provider=mock(ObjectProvider.class);when(provider.getIfAvailable()).thenReturn(sqs);queueCompleted=new AtomicBoolean();
        probe=new SkillsDigestRepository(jdbc) {
            @Override public String next() {
                assertTrue(TransactionSynchronizationManager.isActualTransactionActive());jdbc.update("INSERT INTO synthetic_digest_probe(id) VALUES(1)");return JOB;
            }
            @Override public void queued(String id,String token,String outcome) {
                assertTrue(TransactionSynchronizationManager.isActualTransactionActive());jdbc.update("UPDATE synthetic_digest_probe SET outcome=?",outcome);queueCompleted.set(true);
            }
        };
    }
    private SkillsDigestService service(boolean enabled) {return new SkillsDigestService(probe,manager,provider,Clock.fixed(now,ZoneOffset.UTC),json,enabled,"https://sqs.us-east-1.amazonaws.com/123456789012/synthetic.fifo");}
    @Test void disabledAndExpiredBudgetDoNotPrepareOrCallSqs() {
        assertEquals("DISABLED",service(false).afterBatch(now.plusSeconds(1440)));
        assertEquals("DEFERRED",service(true).afterBatch(now));verifyNoInteractions(provider,sqs);
        assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM synthetic_digest_probe",Integer.class));
    }
    private SkillsDigestRepository returning(String payload) {
        return new SkillsDigestRepository(jdbc) {
            @Override public String next() {
                assertTrue(TransactionSynchronizationManager.isActualTransactionActive());
                jdbc.update("INSERT INTO synthetic_digest_probe(id) VALUES(1)");
                return payload;
            }
            @Override public void queued(String id,String token,String outcome) {
                fail("Non-READY preparation must not acknowledge a queue submission");
            }
        };
    }
    @Test void unavailableOrMalformedPreparationRollsBackBeforeAnyQueueCall() {
        for (String payload : java.util.Arrays.asList(null, "{")) {
            probe=returning(payload);
            assertEquals("DEFERRED",service(true).afterBatch(now.plusSeconds(1440)));
            assertEquals(0,jdbc.queryForObject("SELECT count(*) FROM synthetic_digest_probe",Integer.class));
        }
        verifyNoInteractions(provider,sqs);
    }
    @Test void realJsonNullMissingAndNonReadyNodesKeepExistingOutcomeContract() {
        record PreparationCase(String payload, String outcome) { }
        for (var sample : java.util.List.of(new PreparationCase("null", ""),
                new PreparationCase("", ""), new PreparationCase("{}", ""),
                new PreparationCase("{\"outcome\":\"DISABLED\"}", "DISABLED"),
                new PreparationCase("{\"outcome\":\"DEFERRED\"}", "DEFERRED"))) {
            jdbc.execute("TRUNCATE synthetic_digest_probe");
            probe=returning(sample.payload());
            assertEquals(sample.outcome(),service(true).afterBatch(now.plusSeconds(1440)),sample.payload());
            assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM synthetic_digest_probe",Integer.class));
        }
        verifyNoInteractions(provider,sqs);
    }
    @Test void preparationCommitsBeforeExternalSqsAndQueueAcknowledgementIsSeparate() {
        when(sqs.sendMessage(any(SendMessageRequest.class))).thenAnswer(call->{
            assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
            assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM synthetic_digest_probe",Integer.class));
            var request=(SendMessageRequest)call.getArgument(0);assertEquals("123:456",request.messageGroupId());assertTrue(request.messageDeduplicationId().startsWith("skills:"));
            assertEquals(Duration.ofSeconds(5),request.overrideConfiguration().orElseThrow().apiCallTimeout().orElseThrow());
            return SendMessageResponse.builder().messageId("synthetic-queue-ack").build();
        });
        assertEquals("CONFIRMED",service(true).afterBatch(now.plusSeconds(1440)));assertTrue(queueCompleted.get());
        assertEquals("CONFIRMED",jdbc.queryForObject("SELECT outcome FROM synthetic_digest_probe",String.class));verify(sqs,times(1)).sendMessage(any(SendMessageRequest.class));
    }
    @Test void uncertainSqsSubmissionIsRecordedWithoutTransportRetry() {
        when(sqs.sendMessage(any(SendMessageRequest.class))).thenThrow(new IllegalStateException("synthetic"));
        assertEquals("UNCERTAIN",service(true).afterBatch(now.plusSeconds(1440)));verify(sqs,times(1)).sendMessage(any(SendMessageRequest.class));
        assertEquals("UNCERTAIN",jdbc.queryForObject("SELECT outcome FROM synthetic_digest_probe",String.class));
    }
    @Test void missingQueueAcknowledgementRemainsUncertain() {
        when(sqs.sendMessage(any(SendMessageRequest.class))).thenReturn(SendMessageResponse.builder().build());
        assertEquals("UNCERTAIN",service(true).afterBatch(now.plusSeconds(1440)));
        assertEquals("UNCERTAIN",jdbc.queryForObject("SELECT outcome FROM synthetic_digest_probe",String.class));
        verify(sqs,times(1)).sendMessage(any(SendMessageRequest.class));
    }
    @Test void lostQueueCompletionDoesNotRollBackPreparationOrResend() {
        var broken=new SkillsDigestRepository(jdbc) {
            @Override public String next(){jdbc.update("INSERT INTO synthetic_digest_probe(id) VALUES(1)");return JOB;}
            @Override public void queued(String id,String token,String outcome){throw new IllegalStateException("synthetic");}
        };
        var service=new SkillsDigestService(broken,manager,provider,Clock.fixed(now,ZoneOffset.UTC),json,true,"https://sqs.us-east-1.amazonaws.com/123456789012/synthetic.fifo");
        assertEquals("DEFERRED",service.afterBatch(now.plusSeconds(1440)));assertEquals(1,jdbc.queryForObject("SELECT count(*) FROM synthetic_digest_probe",Integer.class));verify(sqs,times(1)).sendMessage(any(SendMessageRequest.class));
    }
}
