package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import com.alexs.jobagent.source.dto.GreenhouseBoardDTO;
import com.alexs.jobagent.source.dto.GreenhouseListingDTO;
import com.alexs.jobagent.source.service.GreenhouseIngestionService;
import com.alexs.jobagent.vacancy.service.CandidateAssessmentPolicy;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.sql.Timestamp;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.time.temporal.ChronoUnit;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.datasource.SingleConnectionDataSource;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

@SpringBootTest
class AdvisoryPipelineIT {
    private static final PostgreSQLContainer POSTGRES=new PostgreSQLContainer("postgres:17.11-alpine")
        .withDatabaseName("advisory_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static {POSTGRES.start();}
    @DynamicPropertySource static void database(DynamicPropertyRegistry r) {
        // Start on the previous release, then migrate the persisted comparison in place.
        r.add("spring.flyway.target",()->"62");
        r.add("spring.datasource.url",POSTGRES::getJdbcUrl);r.add("spring.datasource.username",POSTGRES::getUsername);r.add("spring.datasource.password",POSTGRES::getPassword);
    }
    private static final String DESCRIPTION = "Requirements:\nJava required\nNewDB required\nNewJava preferred\nOtherDB preferred\nJUnit 5 preferred";
    private static final String ATTEMPTS_SQL = "SELECT jsonb_agg(to_jsonb(a) ORDER BY claim)::text FROM skill_llm_attempts a";
    private static final String BUDGET_SQL = "SELECT jsonb_agg(to_jsonb(b) ORDER BY period)::text FROM skill_llm_budget b";
    private static final String DICTIONARY_REVISION_SQL = "SELECT dictionary_revision::text FROM skill_llm_settings";
    private static final String RESUME_SQL = "UPDATE skill_llm_settings SET provider_resume_at=clock_timestamp()";
    private static final String RETRY_TIME_SQL = "SELECT retry_after FROM skill_llm_work WHERE id=?";
    private static final String RESERVED_SQL = "SELECT reserved_micro_usd FROM skill_llm_budget WHERE period=?";
    private static final String RETRY_AFTER = "retry-after";
    private static final String PROVIDER_REJECTED = "PROVIDER_REJECTED";
    private static final String CONFIGURATION_FAILED = "CONFIGURATION_FAILED";
    private static final String ISSUER="https://cognito-idp.us-east-1.amazonaws.com/synthetic";
    private static final String SUBJECT="advisory-owner";
    private static final String JAVA="78efb7c7-e1dd-4cfe-ae1f-a886914b2138";
    @Autowired JdbcTemplate db;
    @Autowired JsonMapper json;
    @Autowired GreenhouseIngestionService greenhouse;
    @Autowired EvaluationService evaluations;
    @Autowired ProfileFileService profiles;
    @Autowired CandidateAssessmentPolicy candidate;
    public record V2Group(String operator, List<AdvisoryContract.Term> terms) {}
    public record V2Document(List<V2Group> groups, boolean complete, int rejectedGroups,
                             List<AdvisoryContract.Diagnostic> diagnostics) {}

    @Test void previousApplicationMapperShapeRoundTripsNamedOpenBranch() {
        var source = new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO(
            "1", "rev", "Experience with Java or equivalent");
        var output = """
            {"complete":true,"groups":[{"role":"QUALIFICATION","operator":"OR","openAlternative":true,
            "importance":"REQUIRED","importanceQuote":"Experience with Java",
            "terms":[{"name":"Java","kind":"TECHNOLOGY","quote":"Experience with Java or equivalent"}]}]}
            """;
        var current = new AdvisoryContract().decode(output, source);
        assertTrue(current.complete());
        assertEquals("REQUIRED", current.groups().getFirst().importance());
        assertTrue(current.groups().getFirst().open());
        var previous = json.readValue(json.writeValueAsString(current), V2Document.class);
        assertEquals("SINGLE", previous.groups().getFirst().operator());
        assertEquals(current.groups().getFirst().terms(), previous.groups().getFirst().terms());
        var historical = json.readValue(json.writeValueAsString(previous), AdvisoryContract.Decoded.class);
        var group = historical.groups().getFirst();
        assertNull(group.importance());
        assertFalse(group.open());
        assertEquals(current.groups().getFirst().terms(), group.terms());
    }

    public record PreviousDiagnostic(int groupIndex,String reason) {}
    public record PreviousDecoded(List<AdvisoryContract.Group> groups,boolean complete,int rejectedGroups,List<PreviousDiagnostic> diagnostics) {}

    @Test void previousDocumentShapeReadsExtendedDiagnosticsWithApplicationMapper() {
        String text="Java required.";
        var source=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO("1","rev",text);
        String providerOutput="""
            {"complete":true,"groups":[
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"REQUIRED","terms":[{"name":"Java","kind":"TECHNOLOGY","quote":"Java required.","cue":"required"}]},
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"REQUIRED","terms":[{"name":"invented","kind":"TECHNOLOGY","quote":"invented requirement","cue":null}]}]}
            """;
        var current=new AdvisoryContract().decode(providerOutput,source);
        assertEquals(1,current.groups().size());assertFalse(current.complete());assertEquals(1,current.rejectedGroups());
        String stored=json.writeValueAsString(current);
        var diagnostic=json.readTree(stored).at("/diagnostics/0");
        assertEquals(1,diagnostic.path("groupIndex").asInt());assertEquals(0,diagnostic.path("termIndex").asInt());
        assertEquals("QUOTE_NOT_EXACT",diagnostic.path("reason").asString());assertEquals("SINGLE",diagnostic.path("operator").asString());
        assertEquals(1,diagnostic.path("termCount").asInt());
        var previous=json.readValue(stored,PreviousDecoded.class);
        assertEquals(current.groups(),previous.groups());assertEquals(text,previous.groups().getFirst().terms().getFirst().evidence().text());
        assertEquals(current.complete(),previous.complete());assertEquals(current.rejectedGroups(),previous.rejectedGroups());
        assertEquals(List.of(new PreviousDiagnostic(1,"QUOTE_NOT_EXACT")),previous.diagnostics());
        var recovered=new AdvisoryContract().decode(providerOutput.replace("\"cue\":\"required\"","\"cue\":\"incorrect\""),
            source);
        var previousRecovered=json.readValue(json.writeValueAsString(recovered),PreviousDecoded.class);
        assertEquals(List.of(new PreviousDiagnostic(0,"WARNING_CUE_DROPPED"),new PreviousDiagnostic(1,"QUOTE_NOT_EXACT")),
            previousRecovered.diagnostics());
        assertNull(previousRecovered.groups().getFirst().terms().getFirst().strengthEvidence());
        assertNull(previousRecovered.groups().getFirst().terms().getFirst().section());
        assertFalse(previousRecovered.complete());
        assertEquals(1,previousRecovered.rejectedGroups());
    }

    private void ingest(String id,String text) {ingest(id,text,"Java backend engineer");}
    private void ingest(String id,String text,String title) {
        var observed=Instant.now();
        greenhouse.ingest(new GreenhouseBoardDTO("test-board","Synthetic employer"),new GreenhouseListingDTO(id,title,"Germany",text,
          "https://boards.greenhouse.io/test-board/jobs/"+id,observed,json.createObjectNode().put("id",id).put("content",text).put("title",title)),observed);
        var profile=new SearchProfileDTO("alex-de","advisory-fixture-v1","DE",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        evaluations.evaluate(profiles.loadJson(json.writeValueAsString(profile)),0,100,RuleEvaluationPolicy.VERSION);
    }
    private String scalar(String sql){return db.queryForObject(sql,String.class);}
    private long count(String table){return db.queryForObject("SELECT count(*) FROM "+table,Long.class);}
    private JsonNode get(long vacancy,long source) {
        return new TransactionTemplate(new DataSourceTransactionManager(db.getDataSource())).execute(tx->{
            db.execute("SET LOCAL ROLE job_agent_page_reader");
            return json.readTree(db.queryForObject("SELECT skill_llm_read(?,?,'alex-de',?,?,0,20)::text",String.class,ISSUER,SUBJECT,vacancy,source));
        });
    }
    private JsonNode decide(long vacancy,long source,String name,String action,String target) {
        var request=json.createObjectNode().put("action","skills_llm_dictionary").put("profile","alex-de").put("requestId",UUID.randomUUID().toString())
          .put("expectedRevision",scalar(DICTIONARY_REVISION_SQL));
        request.putObject("payload").put("vacancyId",vacancy).put("sourceId",source).put("extractionId",get(vacancy,source).path("extractionId").asString())
          .put("nameKey",name).put("decision",action).put("targetSkillId",target);
        return new TransactionTemplate(new DataSourceTransactionManager(db.getDataSource())).execute(tx->{
            db.execute("SET LOCAL ROLE job_agent_feedback_writer");
            var first=json.readTree(db.queryForObject("SELECT skill_llm_dictionary_write(?,?,?::jsonb)::text",String.class,ISSUER,SUBJECT,request.toString()));
            var again=json.readTree(db.queryForObject("SELECT skill_llm_dictionary_write(?,?,?::jsonb)::text",String.class,ISSUER,SUBJECT,request.toString()));
            assertTrue(first.path("saved").asBoolean());assertTrue(again.path("replayed").asBoolean());assertEquals(first.path("revision"),again.path("revision"));return first;
        });
    }
    private void installRuntimeRole() throws Exception {
        db.execute("CREATE ROLE job_agent_app LOGIN PASSWORD 'synthetic_app_secret_123';CREATE ROLE job_agent_page_reader;CREATE ROLE job_agent_feedback_writer;GRANT USAGE ON SCHEMA public TO job_agent_app,job_agent_page_reader,job_agent_feedback_writer");
        for(String filename:List.of("V50__dictionary_skill_inventory.sql","V57__versioned_skill_assessments.sql","V58__scoped_skill_comparison_dependencies.sql","V61__advisory_llm_skills.sql")) {
            String anchor=filename.startsWith("V57")||filename.startsWith("V58")?"$batch_grants$":"$grants$";
            try(var stream=getClass().getResourceAsStream("/db/migration/"+filename)) {
                String migration=new String(java.util.Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
                db.execute(migration.substring(migration.indexOf("DO "+anchor),migration.indexOf("END "+anchor+";")+anchor.length()+5));
            }
        }
    }
    @Test
    @ExtendWith(OutputCaptureExtension.class)
    void boundedBatchDiscoveryAndReassessmentUseStoredEvidence(@TempDir Path previousMigrations,
                                                              CapturedOutput output) throws Exception {
        initializeBeforeUpgrade(previousMigrations);
        ingest("0",DESCRIPTION+"\nPre-activation source.");
        long historical=db.queryForObject("SELECT id FROM source_items",Long.class);
        assertEquals(1,count("skill_llm_work"));
        var real = new AdvisoryGateway(json);
        var gateway = syntheticGateway(real);
        var credential=mock(AdvisoryCredential.class);
        when(credential.availableKey()).thenReturn("synthetic-key");
        installRuntimeRole();
        try(var datasource=new SingleConnectionDataSource(POSTGRES.getJdbcUrl(),"job_agent_app","synthetic_app_secret_123",true)) {
            var runtimeJdbc=new JdbcTemplate(datasource);
            var repository=new AdvisoryRepository(runtimeJdbc,new DataSourceTransactionManager(datasource),json,candidate);
            var scoring=new SkillScoreRefresh(runtimeJdbc,json,new SkillDictionaryConfiguration().reviewedSkillDictionary(),Clock.systemUTC());
            var projector=new AdvisoryComparison(scoring,json);
            var service=new AdvisoryRefreshService(repository,gateway,credential,projector,Clock.systemUTC());
            assertEquals(0,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
            verifyNoInteractions(credential);
            verifyActivationFence(historical);
            var capture = verifyDictionaryUpgrade(previousMigrations, service, repository, gateway, historical);
            long source = verifyRecapture(capture, service, gateway);
            verifyValidationCeiling(service, gateway);
            verifyAccountingAndRetries(repository, runtimeJdbc, gateway, real);
            verifyLegacyRecovery(capture, source, service, repository, projector, output);
            verify(gateway,times(2)).send(any(),anyString());
        }
    }

    private void initializeBeforeUpgrade(Path previousMigrations) throws IOException {
        // Validate the deployed V61 migration set against the current V62 database using the old startup contract.
        try(var files=Files.list(Path.of("src/main/resources/db/migration"))) {
            for(var migration:files.filter(path->path.getFileName().toString().startsWith("V")
                    &&!path.getFileName().toString().startsWith("V62__")
                    &&!path.getFileName().toString().startsWith("V63__")).toList()) {
                Files.copy(migration,previousMigrations.resolve(migration.getFileName()));
            }
        }
        Flyway.configure().dataSource(POSTGRES.getJdbcUrl(),POSTGRES.getUsername(),POSTGRES.getPassword())
            .locations("filesystem:"+previousMigrations).load().validate();
        db.queryForObject("SELECT bootstrap_owner_account(?,?)",UUID.class,ISSUER,SUBJECT);
        db.execute("SELECT telegram_start_corrected_intake()");
        db.update("UPDATE skills_config SET source_ceiling=0");
        db.update("INSERT INTO skill_match_accounts(namespace,activated_at) SELECT DISTINCT namespace,statement_timestamp() FROM skills_refresh_scopes()");
    }

    private AdvisoryGateway syntheticGateway(AdvisoryGateway real) {
        var gateway = mock(AdvisoryGateway.class);
        when(gateway.prepare(anyString())).thenAnswer(call->real.prepare(call.getArgument(0)));
        String content="""
            {"complete":true,"groups":[
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"REQUIRED","terms":[{"name":"Java","kind":"TECHNOLOGY","quote":"Java required","cue":"required"}]},
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"REQUIRED","terms":[{"name":"NewDB","kind":"TECHNOLOGY","quote":"NewDB required","cue":"required"}]},
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"PREFERRED","terms":[{"name":"NewJava","kind":"TECHNOLOGY","quote":"NewJava preferred","cue":"preferred"}]},
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"PREFERRED","terms":[{"name":"OtherDB","kind":"TECHNOLOGY","quote":"OtherDB preferred","cue":"preferred"}]},
             {"role":"QUALIFICATION","operator":"SINGLE","importance":"PREFERRED","terms":[{"name":"JUnit 5","kind":"TECHNOLOGY","quote":"JUnit 5 preferred","cue":"preferred"}]}]}
            """;
        when(gateway.send(any(),anyString())).thenReturn(new AdvisoryGateway.Result(content,null,7L,20,10,"req_synthetic",1,null));
        return gateway;
    }

    private void verifyActivationFence(long historical) throws InterruptedException, ExecutionException, TimeoutException {
        // An intake transaction begun before activation may deliver its capture after the cutoff.
        var inserted=new CountDownLatch(1);
        var activated=new CountDownLatch(1);
        try(var concurrency=Executors.newSingleThreadExecutor()) {
            var delayed=concurrency.submit(()->new TransactionTemplate(new DataSourceTransactionManager(db.getDataSource())).execute(tx->{
                long delayedSource=db.queryForObject("""
                    INSERT INTO source_items(source_namespace,source_item_id,listing_namespace,listing_id,original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest)
                    SELECT source_namespace,source_item_id||'-delayed',listing_namespace,listing_id||'-delayed',original_url,fetched_at,raw_payload,input_version,normalization_version,input_digest,content_digest
                    FROM source_items WHERE id=? RETURNING id
                    """,Long.class,historical);
                inserted.countDown();
                try {if(!activated.await(10,TimeUnit.SECONDS))throw new IllegalStateException("Fixture activation timeout");}
                catch(InterruptedException error){Thread.currentThread().interrupt();throw new IllegalStateException(error);}
                db.update("INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version) SELECT id,content_digest,'Java required',?,'PENDING','synthetic' FROM source_items WHERE id=?",AdvisoryContract.sha("Java required"),delayedSource);
                return delayedSource;
            }));
            try {
                assertTrue(inserted.await(10,TimeUnit.SECONDS));
                db.update("UPDATE skill_llm_settings SET enabled=true,price_reviewed_through=current_date+1,validation_attempt_limit=1");
            } finally {activated.countDown();}
            assertEquals("PRE_ACTIVATION",scalar("SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id="+delayed.get(15,TimeUnit.SECONDS)));
        }
    }

    private record Capture(long vacancy, long source, String extraction, JsonNode evidence,
                           String attemptsBefore, String budgetBefore) {}

    private Capture verifyDictionaryUpgrade(Path previousMigrations, AdvisoryRefreshService service,
                                            AdvisoryRepository repository, AdvisoryGateway gateway, long historical) throws IOException {
        ingest("1",DESCRIPTION);
        long source=db.queryForObject("SELECT max(id) FROM source_items",Long.class),vacancy=db.queryForObject("SELECT max(id) FROM vacancies",Long.class);
        assertEquals(1,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
        assertEquals("PRE_ACTIVATION",scalar("SELECT status FROM skill_llm_work WHERE source_id="+historical));
        assertEquals("CURRENT",get(vacancy,source).path("state").asString());
        assertEquals(1,count("skill_llm_attempts"));
        var evidenceA=get(vacancy,source);
        String extraction=evidenceA.path("extractionId").asString();
        String attemptsBefore=scalar(ATTEMPTS_SQL);
        String budgetBefore=scalar(BUDGET_SQL);
        String stored=scalar("SELECT document::text FROM skill_llm_work WHERE id="+extraction);
        verifyNormalizedDocument(stored);
        String revision=scalar(DICTIONARY_REVISION_SQL);
        var beforeDictionary=repository.dictionary();
        assertEquals(19,beforeDictionary.aliases().size());
        assertEquals("NEW",evidenceA.at("/items/4/alternatives/0/suggestionState").asString());
        assertFalse(evidenceA.path("comparisonStale").asBoolean());
        migrateToV63(previousMigrations);
        var expanded=repository.dictionary();
        assertEquals(245,expanded.aliases().size());
        assertEquals("REQUIRED",contextualJavaStrength(beforeDictionary));
        assertEquals("UNKNOWN",contextualJavaStrength(expanded));
        assertNotEquals(revision,scalar(DICTIONARY_REVISION_SQL));
        verifyExpandedProjection(service, vacancy, source, extraction, evidenceA);
        assertEquals(stored,scalar("SELECT document::text FROM skill_llm_work WHERE id="+extraction));
        assertEquals(attemptsBefore,scalar(ATTEMPTS_SQL));
        assertEquals(budgetBefore,scalar(BUDGET_SQL));
        verify(gateway,times(1)).send(any(),anyString());
        return new Capture(vacancy, source, extraction, evidenceA, attemptsBefore, budgetBefore);
    }

    private void verifyNormalizedDocument(String stored) {
        var document = json.readTree(stored);
        assertEquals(5, document.path("groups").size());
        for (int i = 0; i < 2; i++) {
            var group = document.path("groups").get(i);
            assertEquals("SINGLE", group.path("operator").asString());
            assertEquals("REQUIRED", group.path("importance").asString());
            assertFalse(group.hasNonNull("importanceQuote"));
        }
        assertTrue(document.path("diagnostics").isEmpty());
        assertEquals("QUALIFICATION", document.at("/groups/0/role").asString());
    }

    private void migrateToV63(Path previousMigrations) throws IOException {
        String v62="V62__advisory_validation_ceiling.sql";
        Files.copy(Path.of("src/main/resources/db/migration",v62),previousMigrations.resolve(v62));
        var previous=Flyway.configure().dataSource(db.getDataSource())
            .locations("filesystem:"+previousMigrations).load();
        var migration=Flyway.configure().dataSource(db.getDataSource()).load();
        assertEquals(1,migration.migrate().migrationsExecuted);
        previous.validate();
    }

    private void verifyExpandedProjection(AdvisoryRefreshService service, long vacancy, long source,
                                          String extraction, JsonNode evidenceA) {
        var staleDictionary=get(vacancy,source);
        assertTrue(staleDictionary.path("comparisonStale").asBoolean());
        assertEquals("PENDING_REFRESH",staleDictionary.at("/items/4/matchState").asString());
        assertEquals(0,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
        var refreshed=get(vacancy,source);
        assertFalse(refreshed.path("comparisonStale").asBoolean());
        assertEquals(extraction,refreshed.path("extractionId").asString());
        assertEquals(JAVA,refreshed.at("/items/0/alternatives/0/skillId").asString());
        assertEquals(evidenceA.at("/items/0/importance"),refreshed.at("/items/0/importance"));
        var junit=refreshed.at("/items/4/alternatives/0");
        assertEquals("KNOWN",junit.path("suggestionState").asString());
        assertEquals(scalar("SELECT id::text FROM skill_dictionary WHERE name='JUnit'"),junit.path("skillId").asString());
        assertEquals("UNKNOWN",junit.path("matchState").asString());
        assertEquals("PREFERRED",junit.path("strength").asString());
        assertTrue(junit.path("constraints").isEmpty());
        assertEquals("JUnit 5 preferred",junit.at("/evidence/text").asString());
    }

    private long verifyRecapture(Capture capture, AdvisoryRefreshService service, AdvisoryGateway gateway) {
        long vacancy = capture.vacancy();
        long source = capture.source();
        String extraction = capture.extraction();
        var evidenceA = capture.evidence();
        String newTitle="Senior Java backend engineer";
        ingest("1",DESCRIPTION,newTitle);
        long recaptured=db.queryForObject("SELECT max(id) FROM source_items",Long.class);
        assertNotEquals(source,recaptured);
        assertEquals(vacancy,db.queryForObject("SELECT vacancy_id FROM vacancy_sources WHERE source_item_id=?",Long.class,recaptured));
        assertEquals("DUPLICATE",scalar("SELECT skill_llm_queue_state(id) FROM skill_llm_work WHERE source_id="+recaptured));
        assertNull(scalar("SELECT configuration FROM skill_llm_work WHERE source_id="+recaptured));
        assertTrue(scalar("SELECT configuration FROM skill_llm_work WHERE id="+extraction)
            .startsWith(AdvisoryConfiguration.VERSION + ":"));
        var evidenceB=get(vacancy,recaptured);
        assertEquals("CURRENT",evidenceB.path("state").asString());
        assertEquals(extraction,evidenceB.path("extractionId").asString());
        assertEquals(recaptured,evidenceB.path("sourceId").asLong());
        assertNotEquals(evidenceA.path("sourceRevision"),evidenceB.path("sourceRevision"));
        assertTrue(evidenceB.path("comparisonStale").asBoolean());
        assertEquals("PENDING_REFRESH",evidenceB.path("items").get(0).path("matchState").asString());
        source=recaptured;
        String newId = assessNewSkill(vacancy, source);
        assertEquals(0,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
        var compared=get(vacancy,source);
        assertEquals("CURRENT",compared.path("state").asString());
        assertFalse(compared.path("comparisonStale").asBoolean());
        assertEquals(recaptured,db.queryForObject("SELECT context_source_id FROM skill_llm_comparisons WHERE profile_id='alex-de' AND work_id=?::bigint",Long.class,extraction));
        assertEquals(newTitle,db.queryForObject("SELECT context_title FROM skill_llm_comparisons WHERE profile_id='alex-de' AND work_id=?::bigint",String.class,extraction));
        assertEquals(compared.path("sourceRevision").asString(),db.queryForObject("SELECT context_source_revision FROM skill_llm_comparisons WHERE profile_id='alex-de' AND work_id=?::bigint",String.class,extraction));
        assertEquals(capture.attemptsBefore(),scalar(ATTEMPTS_SQL));
        assertEquals(capture.budgetBefore(),scalar(BUDGET_SQL));
        assertEquals("DUPLICATE",scalar("SELECT status FROM skill_llm_work WHERE source_id="+recaptured));
        verifyDictionaryDecisions(compared, newId);
        verify(gateway,times(1)).send(any(),anyString());
        return source;
    }

    private String assessNewSkill(long vacancy, long source) {
        String newId=decide(vacancy,source,"newdb","ACCEPT",null).path("skillId").asString();
        decide(vacancy,source,"newjava","LINK",JAVA);
        decide(vacancy,source,"otherdb","REJECT",null);
        assertEquals("dictionary-b-v1",scalar("SELECT dictionary_version FROM skills_config"));
        var assessment=json.createObjectNode().put("action","skills_v2_assess").put("profile","alex-de").put("skillId",newId)
          .put("requestId",UUID.randomUUID().toString()).put("expectedRevision",scalar("SELECT revision::text FROM skill_match_accounts"));
        var payload=assessment.putObject("payload").put("scale","v2.0").put("level",3).put("source","self").put("dictionaryVersion","dictionary-b-v1");
        payload.putNull("classification").putNull("fact").putArray("from");
        assertEquals("true",db.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'saved'",String.class,ISSUER,SUBJECT,assessment.toString()));
        var stale=get(vacancy,source);
        assertEquals("CURRENT",stale.path("state").asString());
        assertTrue(stale.path("comparisonStale").asBoolean());
        assertEquals("PENDING_REFRESH",stale.path("items").get(1).path("matchState").asString());
        assertEquals(newId,stale.path("items").get(1).path("alternatives").get(0).path("skillId").asString());
        return newId;
    }

    private void verifyDictionaryDecisions(JsonNode compared, String newId) {
        var terms=compared.path("items");
        assertEquals(newId,terms.get(1).path("alternatives").get(0).path("skillId").asString());
        assertEquals("MET",terms.get(1).path("alternatives").get(0).path("matchState").asString());
        assertEquals(JAVA,terms.get(2).path("alternatives").get(0).path("skillId").asString());
        assertEquals("REJECTED",terms.get(3).path("alternatives").get(0).path("suggestionState").asString());
    }

    private void verifyValidationCeiling(AdvisoryRefreshService service, AdvisoryGateway gateway) {
        ingest("2",DESCRIPTION+"\nA second synthetic vacancy.");
        assertEquals(0,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
        assertEquals(1,count("skill_llm_work WHERE status='PENDING'"));
        String history = scalar(ATTEMPTS_SQL);
        String ledger = scalar(BUDGET_SQL);
        String fence = "SELECT first_activated_at::text FROM skill_llm_settings";
        String activated = scalar(fence);
        assertNotNull(activated);
        assertEquals(1, db.update("""
            UPDATE skill_llm_settings SET validation_attempt_limit=NULL,
              daily_micro_usd=100000, monthly_micro_usd=1500000, request_micro_usd=50000,
              price_reviewed_through=greatest(current_date+1, DATE '2027-03-31')
            WHERE singleton AND validation_attempt_limit=1
            """));
        assertEquals(history, scalar(ATTEMPTS_SQL));
        assertEquals(ledger, scalar(BUDGET_SQL));
        assertEquals(activated, scalar(fence));
        assertEquals(1,service.refreshUntil(Instant.now().plusSeconds(90)).attempts());
        assertEquals(2,count("skill_llm_attempts"));
        assertEquals(2,count("skill_llm_work WHERE status='READY'"));
        assertEquals("14",scalar("SELECT estimated_micro_usd::text FROM skill_llm_budget WHERE period LIKE 'day:%'"));
        verify(gateway,times(2)).send(any(),anyString());
    }

    private static void screenPending(AdvisoryRepository repository) {
        while (repository.screenNext()) { /* drain the synthetic queue */ }
    }

    private void verifyAccountingAndRetries(AdvisoryRepository repository, JdbcTemplate runtimeJdbc,
                                            AdvisoryGateway gateway, AdvisoryGateway real)
            throws InterruptedException, ExecutionException, TimeoutException {
        ingest("3",DESCRIPTION+"\nThird synthetic vacancy.");
        ingest("4",DESCRIPTION+"\nFourth synthetic vacancy.");
        screenPending(repository);
        long reservation=real.prepare(DESCRIPTION+"\nFourth synthetic vacancy.").reservation();
        db.update("UPDATE skill_llm_settings SET daily_micro_usd=?",14+reservation);
        var day=LocalDate.now(ZoneId.of("Europe/Berlin"));
        var secondDataSource=new DriverManagerDataSource(POSTGRES.getJdbcUrl(),"job_agent_app","synthetic_app_secret_123");
        var secondRepo=new AdvisoryRepository(new JdbcTemplate(secondDataSource),new DataSourceTransactionManager(secondDataSource),json,candidate);
        verifyConcurrentAdmission(repository, secondRepo, gateway, day, reservation);
        verifyRetryCeiling(repository, secondRepo, gateway, day, runtimeJdbc);
        verifyProviderSuspension(repository, gateway, day);
        verifyRetryHeaders(repository, gateway, day);
        verifyPaidTruncation(repository, gateway, day);
    }

    private void verifyPaidTruncation(AdvisoryRepository repository, AdvisoryGateway gateway, LocalDate day) {
        ingest("13", DESCRIPTION + "\nSynthetic truncated output.");
        screenPending(repository);
        var claim = repository.claim(day,gateway);
        assertNotNull(claim);
        var result = AdvisoryGatewayTest.truncated(json);
        var periods = List.of(claim.day(),claim.month());
        var budgets = periods.stream().map(this::budget).toList();
        repository.finish(claim,result,null);
        repository.finish(claim,result,null);
        assertTerminalRejection(claim,"FAILED");
        assertNull(scalar("SELECT document::text FROM skill_llm_work WHERE id="+claim.source().workId()));
        for (int i = 0; i < periods.size(); i++) {
            var after = budget(periods.get(i));
            assertEquals(budgets.get(i).reserved() - claim.request().reservation() + result.estimatedCost(), after.reserved());
            assertEquals(budgets.get(i).estimated() + result.estimatedCost(), after.estimated());
        }
    }

    private record Budget(long reserved, long estimated) {}

    private Budget budget(String period) {
        return db.queryForObject("SELECT reserved_micro_usd,estimated_micro_usd FROM skill_llm_budget WHERE period=?",
            (rs,index) -> new Budget(rs.getLong(1),rs.getLong(2)),period);
    }

    private void verifyConcurrentAdmission(AdvisoryRepository repository, AdvisoryRepository secondRepo,
                                           AdvisoryGateway gateway, LocalDate day, long reservation)
            throws InterruptedException, ExecutionException, TimeoutException {
        try(var concurrency=Executors.newFixedThreadPool(2)) {
            var start=new CountDownLatch(1);
            var a=concurrency.submit(()->{start.await();return repository.claim(day,gateway);});
            var b=concurrency.submit(()->{start.await();return secondRepo.claim(day,gateway);});
            start.countDown();
            int admitted=(a.get(15,TimeUnit.SECONDS)!=null?1:0)+(b.get(15,TimeUnit.SECONDS)!=null?1:0);
            assertEquals(1,admitted);
        }
        assertEquals(3,count("skill_llm_attempts"));
        assertEquals(1,count("skill_llm_work WHERE status='CLAIMED'"));
        db.update("UPDATE skill_llm_work SET lease_until=statement_timestamp()-interval '1 second' WHERE status='CLAIMED'");
        repository.expire();
        assertEquals(1,count("skill_llm_work WHERE status='UNCERTAIN'"));
        assertEquals(Long.toString(14+reservation),scalar("SELECT reserved_micro_usd::text FROM skill_llm_budget WHERE period LIKE 'day:%'"));
        assertNull(repository.claim(day,gateway));
        db.update("UPDATE skill_llm_settings SET daily_micro_usd=300000");
    }

    private void verifyRetryCeiling(AdvisoryRepository repository, AdvisoryRepository secondRepo,
                                    AdvisoryGateway gateway, LocalDate day, JdbcTemplate runtimeJdbc) {
        db.update("UPDATE skill_llm_settings SET validation_attempt_limit=3");
        assertNull(repository.claim(day,gateway));
        db.update("UPDATE skill_llm_settings SET validation_attempt_limit=4");
        var retryClaim=repository.claim(day,gateway);
        assertNotNull(retryClaim);
        assertEquals(4,count("skill_llm_attempts"));
        assertNull(secondRepo.claim(day,gateway));
        long work=retryClaim.source().workId();
        var before=db.queryForObject("SELECT clock_timestamp()",Timestamp.class).toInstant();
        finishRejection(repository,retryClaim,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.RATE_LIMIT,Map.of(RETRY_AFTER,List.of("7200"))),true);
        assertEquals(PROVIDER_REJECTED,scalar("SELECT outcome FROM skill_llm_attempts WHERE claim='"+retryClaim.token()+"'"));
        assertFalse(db.queryForObject(RETRY_TIME_SQL,Timestamp.class,work).toInstant().isBefore(before.plusSeconds(7200)));
        assertEquals("VALIDATION_LIMIT",runtimeJdbc.queryForObject("SELECT skill_llm_queue_state(?)",String.class,work));
        makeRetryDue(work);
        assertNull(repository.claim(day,gateway));
        // The separate synthetic retry scenarios below deliberately exercise the pre-existing nullable test configuration.
        db.update("UPDATE skill_llm_settings SET validation_attempt_limit=NULL");
        var secondRetry=repository.claim(day,gateway);
        assertNotNull(secondRetry);
        assertEquals(work,secondRetry.source().workId());
        before=db.queryForObject("SELECT clock_timestamp()",Timestamp.class).toInstant();
        finishRejection(repository,secondRetry,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.RATE_LIMIT,Map.of(RETRY_AFTER,List.of("later"))),true);
        assertFalse(db.queryForObject(RETRY_TIME_SQL,Timestamp.class,work).toInstant().isBefore(before.plusSeconds(3600)));
        assertNull(repository.claim(day,gateway));
        makeRetryDue(work);
        var finalRetry=repository.claim(day,gateway);
        assertNotNull(finalRetry);
        assertEquals(work,finalRetry.source().workId());
        finishRejection(repository,finalRetry,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.RATE_LIMIT,Map.of()),true);
        assertEquals(3L,db.queryForObject("SELECT count(*) FROM skill_llm_attempts WHERE work_id=?",Long.class,work));
        assertTerminalRejection(finalRetry,PROVIDER_REJECTED);
        assertNull(repository.claim(day,gateway));
    }

    private void verifyProviderSuspension(AdvisoryRepository repository, AdvisoryGateway gateway, LocalDate day) {
        ingest("5",DESCRIPTION+"\nSynthetic confirmed billing rejection.");
        screenPending(repository);
        var billingClaim=repository.claim(day,gateway);
        assertNotNull(billingClaim);
        finishRejection(repository,billingClaim,AdvisoryGatewayTest.reject(json,402,AdvisoryGatewayTest.BILLING,Map.of()),true);
        assertTerminalRejection(billingClaim,CONFIGURATION_FAILED);
        ingest("6",DESCRIPTION+"\nSynthetic ambiguous billing rejection.");
        screenPending(repository);
        assertFalse(repository.enabled(day));
        assertNull(repository.claim(day,gateway));
        db.update(RESUME_SQL);
        var ambiguousClaim=repository.claim(day,gateway);
        assertNotNull(ambiguousClaim);
        finishRejection(repository,ambiguousClaim,AdvisoryGatewayTest.reject(json,402,"{}",Map.of()),false);
        assertTerminalRejection(ambiguousClaim,CONFIGURATION_FAILED);
        assertFalse(repository.enabled(day));
        ingest("7",DESCRIPTION+"\nSynthetic provider spending limit.");
        screenPending(repository);
        assertNull(repository.claim(day,gateway));
        db.update(RESUME_SQL);
        var spendClaim=repository.claim(day,gateway);
        assertNotNull(spendClaim);
        finishRejection(repository,spendClaim,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.SPEND_LIMIT,Map.of(RETRY_AFTER,List.of("10"))),true);
        assertTerminalRejection(spendClaim,CONFIGURATION_FAILED);
        assertFalse(repository.enabled(day));
    }

    private void verifyRetryHeaders(AdvisoryRepository repository, AdvisoryGateway gateway, LocalDate day) {
        ingest("8",DESCRIPTION+"\nSynthetic provider retry veto.");
        screenPending(repository);
        assertNull(repository.claim(day,gateway));
        db.update(RESUME_SQL);
        var vetoClaim=repository.claim(day,gateway);
        assertNotNull(vetoClaim);
        finishRejection(repository,vetoClaim,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.RATE_LIMIT,Map.of("x-should-retry",List.of("false"))),true);
        assertTerminalRejection(vetoClaim,PROVIDER_REJECTED);
        assertTrue(repository.enabled(day));
        assertNull(repository.claim(day,gateway));

        ingest("9",DESCRIPTION+"\nSynthetic date based delay.");
        screenPending(repository);
        var dateClaim=repository.claim(day,gateway);
        assertNotNull(dateClaim);
        var requested=Instant.now().plusSeconds(7200).truncatedTo(ChronoUnit.SECONDS);
        String date=DateTimeFormatter.RFC_1123_DATE_TIME.format(requested.atZone(ZoneOffset.UTC));
        finishRejection(repository,dateClaim,AdvisoryGatewayTest.reject(json,429,AdvisoryGatewayTest.RATE_LIMIT,Map.of(RETRY_AFTER,List.of(date))),true);
        assertFalse(db.queryForObject(RETRY_TIME_SQL,Timestamp.class,dateClaim.source().workId()).toInstant().isBefore(requested));
        assertNull(repository.claim(day,gateway));
        verify(gateway,times(2)).send(any(),anyString());
    }

    private void verifyLegacyRecovery(Capture capture, long source, AdvisoryRefreshService service,
                                      AdvisoryRepository repository, AdvisoryComparison projector, CapturedOutput output) {
        String extraction = capture.extraction();
        long vacancy = capture.vacancy();
        // Initialize an old-format PARTIAL document in the isolated fixture, retaining its accepted evidence.
        db.update("""
            UPDATE skill_llm_work SET status='PARTIAL',reason='PARTIAL_CONTRACT',
              configuration='advisory-requirements-v4:claude-haiku-5-5:'||repeat('0',64),
              document=jsonb_set(document,'{groups}',(SELECT jsonb_agg(g-'role' ORDER BY i)
                  FROM jsonb_array_elements(document->'groups') WITH ORDINALITY AS entries(g,i)))||?::jsonb
            WHERE id=?::bigint
            """,
            "{\"complete\":false,\"rejectedGroups\":1,\"diagnostics\":[{\"groupIndex\":5,\"reason\":\"GROUP_INVALID\"}]}",extraction);
        String legacyDocument=db.queryForObject("SELECT document::text FROM skill_llm_work WHERE id=?::bigint",String.class,extraction);
        var legacy=json.readValue(legacyDocument,AdvisoryContract.Decoded.class);
        assertEquals(5,legacy.groups().size());
        assertFalse(legacy.complete());
        assertEquals(1,legacy.rejectedGroups());
        var legacyDiagnostic=legacy.diagnostics().getFirst();
        assertEquals(5,legacyDiagnostic.groupIndex());
        assertEquals("GROUP_INVALID",legacyDiagnostic.reason());
        assertNull(legacyDiagnostic.termIndex());
        assertNull(legacyDiagnostic.operator());
        assertNull(legacyDiagnostic.termCount());
        db.update("UPDATE skill_llm_comparisons SET inventory_revision=gen_random_uuid() WHERE work_id=?::bigint",extraction);
        db.update("UPDATE skill_llm_settings SET enabled=false");
        String legacyAttempts=scalar(ATTEMPTS_SQL);
        String legacyBudget=scalar(BUDGET_SQL);
        verifyLegacyCard(service, vacancy, source);
        verifyProjectionRefresh(repository,projector,extraction,vacancy,source);
        verifyPartialRecovery(service);
        assertTrue(output.getAll().contains("completed=4 failed=2 lastRejected=DOCUMENT invalidDocuments=2 invalidAnchors=0"));
        assertTrue(output.getAll().contains("completed=0 failed=2 lastRejected=DOCUMENT invalidDocuments=2 invalidAnchors=0"));
        assertEquals(legacyDocument,db.queryForObject("SELECT document::text FROM skill_llm_work WHERE id=?::bigint",String.class,extraction));
        assertEquals(legacyAttempts,scalar(ATTEMPTS_SQL));
        assertEquals(legacyBudget,scalar(BUDGET_SQL));
    }

    private void verifyLegacyCard(AdvisoryRefreshService service, long vacancy, long source) {
        var legacyRefresh=service.refreshUntil(Instant.now().plusSeconds(90));
        assertEquals(0,legacyRefresh.attempts());
        assertTrue(legacyRefresh.comparisons()>0);
        var legacyCard=get(vacancy,source);
        assertEquals("CURRENT",legacyCard.path("state").asString());
        assertEquals("PARTIAL",legacyCard.path("extractionState").asString());
        assertEquals(1,legacyCard.path("rejectedGroups").asInt());
        assertEquals(5,legacyCard.path("items").size());
        assertFalse(legacyCard.path("comparisonStale").asBoolean());
        assertEquals("MODEL",legacyCard.at("/items/0/importanceOrigin").asString());
        assertEquals("MODEL",legacyCard.at("/items/0/alternatives/0/strengthOrigin").asString());
        assertTrue(legacyCard.at("/items/0/alternatives/0/interpretation").isNull());
    }

    private void verifyPartialRecovery(AdvisoryRefreshService service) {
        // Three independent historical captures, with two granted profiles for each.
        long first = historicalPartial("10", 11);
        long middle = historicalPartial("11", 16);
        long last = historicalPartial("12", 15);
        var second = new SearchProfileDTO("alex-at","advisory-fixture-v1","DE",List.of("Java"),
            List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        evaluations.evaluate(profiles.loadJson(json.writeValueAsString(second)),0,100,RuleEvaluationPolicy.VERSION);
        service.refreshUntil(Instant.now().plusSeconds(90));
        assertEquals(6, db.update("""
            UPDATE skill_llm_comparisons SET result=result-'projectionVersion',dictionary_revision=gen_random_uuid()
            WHERE work_id BETWEEN ? AND ?
            """, first, last));

        // Corrupt only the synthetic middle input. Neither profile may advance on that document.
        db.update("UPDATE skill_llm_work SET document=jsonb_set(document,'{groups}','{}') WHERE id=?", middle);
        String stale = projections(middle);
        var mixed = service.refreshUntil(Instant.now().plusSeconds(90));
        assertEquals(0, mixed.attempts());
        assertEquals(4, mixed.comparisons());
        assertEquals(2, mixed.failed());
        assertFalse(mixed.deadlineReached());
        assertEquals(stale, projections(middle));
        verifyEmpty(first, 11);
        verifyEmpty(last, 15);
        String committed = projections(first);
        verifyInvalidOffset(service, middle, stale);

        db.update("UPDATE skill_llm_work SET document=jsonb_set(document,'{groups}','[]') WHERE id=?", middle);
        var retry = service.refreshUntil(Instant.now().plusSeconds(90));
        assertEquals(2, retry.comparisons());
        assertEquals(0, retry.failed());
        verifyEmpty(middle, 16);
        assertEquals(committed, projections(first));
        assertEquals(0, service.refreshUntil(Instant.now().plusSeconds(90)).comparisons());
    }

    private void verifyInvalidOffset(AdvisoryRefreshService service, long middle, String stale) {
        // An offset beyond the historical source must fail before projection.
        db.update("""
            UPDATE skill_llm_work w SET document=jsonb_set(w.document,'{groups}',jsonb_build_array(
              jsonb_build_object('operator','SINGLE','terms',jsonb_build_array(jsonb_build_object(
                'name','Rust','kind','TECHNOLOGY','constraints','[]'::jsonb,
                'evidence',jsonb_build_object('start',0,'end',length(c.source_text)+1,'text',c.source_text))))))
            FROM skill_public_requirements c WHERE w.id=? AND c.source_id=w.source_id
            """, middle);
        var rejected = service.refreshUntil(Instant.now().plusSeconds(90));
        assertEquals(2, rejected.failed());
        assertEquals(0, rejected.comparisons());
        assertEquals(stale, projections(middle));
    }

    private long historicalPartial(String id, int rejected) {
        ingest(id, "Java required. Synthetic comparison case " + id + ".");
        return db.queryForObject("""
            UPDATE skill_llm_work SET status='PARTIAL',
                configuration='advisory-requirements-v2:claude-haiku-5-5:'||repeat('0',64),
                document=jsonb_build_object(
                'groups','[]'::jsonb,'complete',false,'rejectedGroups',?::int,
                'diagnostics','[{"groupIndex":0,"reason":"GROUP_INVALID"}]'::jsonb)
            WHERE id=(SELECT max(id) FROM skill_llm_work) AND status='PENDING' RETURNING id
            """, Long.class, rejected);
    }

    private String projections(long work) {
        return db.queryForObject("""
            SELECT jsonb_agg(to_jsonb(x) ORDER BY profile_id)::text FROM skill_llm_comparisons x WHERE work_id=?
            """, String.class, work);
    }

    private void verifyEmpty(long work, int rejected) {
        assertEquals(2, db.queryForObject("""
            SELECT count(*) FROM skill_llm_comparisons x JOIN skill_llm_work w ON w.id=x.work_id
            CROSS JOIN skill_llm_settings cfg WHERE work_id=? AND w.status='PARTIAL'
            AND x.dictionary_revision=cfg.dictionary_revision AND x.result->>'projectionVersion'='3'
            AND x.result->>'complete'='false' AND x.result->'items'='[]'::jsonb
            AND x.result->'rejectedGroups'=w.document->'rejectedGroups' AND (x.result->>'rejectedGroups')::int=?
            """, Integer.class, work, rejected));
    }

    private void verifyProjectionRefresh(AdvisoryRepository repository,AdvisoryComparison projector,String extraction,
                                         long vacancy,long source) {
        String revision=scalar(DICTIONARY_REVISION_SQL);
        String calculations=scalar("SELECT jsonb_agg(to_jsonb(c) ORDER BY source_id)::text FROM skill_match_calculations c");
        String exclusion="SELECT skills_vacancy_exclusion(namespace,'alex-de',"+vacancy+")::text FROM skills_refresh_scopes() WHERE profile_id='alex-de'";
        String visible=scalar(exclusion);
        String where=" WHERE profile_id='alex-de' AND work_id="+extraction;
        String projection="SELECT result::text FROM skill_llm_comparisons"+where;
        String expected=scalar(projection);
        assertEquals(AdvisoryComparison.PROJECTION_VERSION,json.readTree(expected).path("projectionVersion").asInt());
        assertFalse(repository.compareNext(projector, new AdvisoryRefreshProgress()));

        db.update("UPDATE skill_llm_comparisons SET result=result||'{\"projectionVersion\":2}'::jsonb"+where);
        assertTrue(repository.compareNext(projector, new AdvisoryRefreshProgress()));
        assertEquals(expected,scalar(projection));
        db.update("UPDATE skill_llm_comparisons SET result=result-'projectionVersion'"+where);
        assertTrue(repository.compareNext(projector, new AdvisoryRefreshProgress()));
        assertEquals(expected,scalar(projection));
        assertFalse(repository.compareNext(projector, new AdvisoryRefreshProgress()));

        db.update("UPDATE skill_llm_comparisons SET result=result||'{\"projectionVersion\":\"invalid\",\"validThrough\":\"bad\"}'::jsonb"+where);
        assertTrue(repository.compareNext(projector, new AdvisoryRefreshProgress()));
        assertEquals(expected,scalar(projection));
        assertFalse(repository.compareNext(projector, new AdvisoryRefreshProgress()));

        db.update("UPDATE skill_llm_comparisons SET result=result||'{\"projectionVersion\":99999999999999999999}'::jsonb,context_title='stale'"+where);
        String newer=scalar(projection);
        assertTrue(get(vacancy,source).path("comparisonStale").asBoolean());
        assertFalse(repository.compareNext(projector, new AdvisoryRefreshProgress()));
        assertEquals(newer,scalar(projection));
        assertEquals("stale",scalar("SELECT context_title FROM skill_llm_comparisons"+where));
        assertEquals(revision,scalar(DICTIONARY_REVISION_SQL));
        assertEquals(calculations,scalar("SELECT jsonb_agg(to_jsonb(c) ORDER BY source_id)::text FROM skill_match_calculations c"));
        assertEquals(visible,scalar(exclusion));
    }

    private String contextualJavaStrength(com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary) {
        // The same quoted evidence can become ambiguous when a second skill becomes recognizable.
        String text="Java required with Kafka";
        var source=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO("1","rev",text);
        var decoded=new AdvisoryContract().decode("""
            {"complete":true,"groups":[{"role":"QUALIFICATION","operator":"SINGLE","importance":"REQUIRED","terms":[
              {"name":"Java","kind":"TECHNOLOGY","quote":"Java required with Kafka","cue":"required"}]}]}
            """,source);
        var term=decoded.groups().getFirst().terms().getFirst();
        var leaf=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.LeafDTO(
            com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind.TECHNOLOGY,
            term.name(),term.evidence(),term.section(),term.strengthEvidence(),term.constraints(),true);
        return new com.alexs.jobagent.evaluation.requirements.service.RequirementLexicons(dictionary)
            .advisoryStrength(leaf,source).strength().name();
    }

    private void makeRetryDue(long work) {
        db.update("UPDATE skill_llm_work SET retry_after=statement_timestamp()-interval '1 second' WHERE id=?",work);
    }
    private void finishRejection(AdvisoryRepository repository,AdvisoryRepository.Claim claim,AdvisoryGateway.Result result,boolean release) {
        long dayReserved=db.queryForObject(RESERVED_SQL,Long.class,claim.day());
        long monthReserved=db.queryForObject(RESERVED_SQL,Long.class,claim.month());
        var ledgerBefore=db.queryForList("SELECT estimated_micro_usd FROM skill_llm_budget WHERE period IN(?,?) ORDER BY period",Long.class,claim.day(),claim.month());
        repository.finish(claim,result,null);
        long released=release?claim.request().reservation():0;
        assertEquals(dayReserved-released,db.queryForObject(RESERVED_SQL,Long.class,claim.day()));
        assertEquals(monthReserved-released,db.queryForObject(RESERVED_SQL,Long.class,claim.month()));
        assertEquals(ledgerBefore,db.queryForList("SELECT estimated_micro_usd FROM skill_llm_budget WHERE period IN(?,?) ORDER BY period",Long.class,claim.day(),claim.month()));
        assertEquals(release?0L:null,db.queryForObject("SELECT estimated_micro_usd FROM skill_llm_attempts WHERE claim=?",Long.class,claim.token()));
    }
    private void assertTerminalRejection(AdvisoryRepository.Claim claim,String outcome) {
        assertEquals(outcome,db.queryForObject("SELECT outcome FROM skill_llm_attempts WHERE claim=?",String.class,claim.token()));
        assertEquals("FAILED",db.queryForObject("SELECT status FROM skill_llm_work WHERE id=?",String.class,claim.source().workId()));
        assertNull(db.queryForObject(RETRY_TIME_SQL,Timestamp.class,claim.source().workId()));
    }
}
