package com.alexs.jobagent;

import static org.junit.jupiter.api.Assertions.*;
import com.alexs.jobagent.skills.service.*;
import com.alexs.jobagent.source.service.*;
import com.alexs.jobagent.source.dto.*;
import java.time.*;
import java.util.*;
import org.junit.jupiter.api.*;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.testcontainers.postgresql.PostgreSQLContainer;
import tools.jackson.databind.json.JsonMapper;

@SpringBootTest
class SkillsPipelineIT {
    private static final PostgreSQLContainer POSTGRES=new PostgreSQLContainer("postgres:17.11-alpine")
        .withDatabaseName("skills_test").withUsername("test_user").withPassword("synthetic_test_secret_123");
    static { POSTGRES.start(); }
    @DynamicPropertySource static void database(DynamicPropertyRegistry r) {
        r.add("spring.datasource.url",POSTGRES::getJdbcUrl);r.add("spring.datasource.username",POSTGRES::getUsername);r.add("spring.datasource.password",POSTGRES::getPassword);
    }
    private static final Instant OBSERVED=Instant.parse("2026-12-10T12:00:00Z");
    private static final String ISSUER="https://cognito-idp.us-east-1.amazonaws.com/synthetic";
    @Autowired JdbcTemplate jdbc;
    @Autowired JsonMapper json;
    @Autowired GreenhouseIngestionService greenhouse;
    @Autowired LeverIngestionService lever;
    @Autowired SkillsRefreshService refresh;
    @Autowired SkillCaptureService capture;
    @Autowired com.alexs.jobagent.evaluation.service.EvaluationService evaluations;
    @Autowired com.alexs.jobagent.evaluation.service.ProfileFileService profiles;
    @Autowired PlatformTransactionManager manager;
    @BeforeEach void reset() {
        jdbc.execute("SET client_min_messages=warning");
        jdbc.execute("TRUNCATE skill_match_accounts,skill_inventory_heads,account_external_identities,agent_accounts,source_items,vacancies,employers,agent_runs RESTART IDENTITY CASCADE");
        jdbc.execute("TRUNCATE telegram_intake_boundary");
        jdbc.execute("SELECT telegram_start_corrected_intake()");
        jdbc.update("UPDATE skills_config SET source_ceiling=0,policy_version='matching-b-v3',dictionary_version='dictionary-b-v1',strength_version='strength-en-de-b-v2',constraint_version='constraints-en-de-b-v2' WHERE singleton");
    }
    @AfterEach void restoreProjectionAfterHistoricalV51Replay() {
        String definition=jdbc.queryForObject("SELECT pg_get_functiondef('skills_card_json(text,text,bigint)'::regprocedure)",String.class);
        if(definition.contains("dictionary-scanner-b-v2/rendered-text-b-v1"))jdbc.execute(definition.replace("dictionary-scanner-b-v2/rendered-text-b-v1","dictionary-scanner-b-v2/rendered-text-b-v2"));
    }
    private GreenhouseListingDTO job(String id,String text) {
        return new GreenhouseListingDTO(id,"Java backend engineer","Germany",text,"https://boards.greenhouse.io/example/jobs/"+id,OBSERVED.minusSeconds(86400),json.readTree("{\"id\":\""+id+"\",\"content\":"+json.writeValueAsString(text)+"}"));
    }
    private void ingest(String id,String text) { greenhouse.ingest(new GreenhouseBoardDTO("example","Synthetic employer"),job(id,text),OBSERVED); }
    private int count(String table) { return jdbc.queryForObject("SELECT count(*) FROM "+table,Integer.class); }
    private void owner() { jdbc.queryForObject("SELECT bootstrap_owner_account(?,?)",UUID.class,ISSUER,"skills-owner"); }
    private String state(long vacancy) { return jdbc.queryForObject("SELECT skills_read(?,?,'alex-de','card',jsonb_build_object('vacancyId',?))->>'state'",String.class,ISSUER,"skills-owner",vacancy); }
    @Autowired com.alexs.jobagent.evaluation.service.ExtractionInputService frozenV3Inputs;
    @Autowired com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy ruleRevisions;
    @Autowired com.alexs.jobagent.vacancy.service.VacancyReadService primaryRead;
    @Autowired SourceEvidenceService primarySource;
    private record PreservedPrimaryDTO(String sourceRows,String inputs,String evaluations,String revision,
        com.alexs.jobagent.evaluation.dto.ExtractionInputDTO frozenV3,String context) { }
    private PreservedPrimaryDTO primaryIdentity(long vacancy) {
        return new PreservedPrimaryDTO(
            jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(s) ORDER BY s.id)::text FROM source_items s JOIN vacancy_sources vs ON vs.source_item_id=s.id WHERE vs.vacancy_id=?",String.class,vacancy),
            jdbc.queryForObject("SELECT (to_jsonb(i)-'refreshed_at')::text FROM vacancy_evaluation_inputs i WHERE vacancy_id=?",String.class,vacancy),
            jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY e.id)::text FROM vacancy_evaluations e WHERE vacancy_id=?",String.class,vacancy),
            ruleRevisions.revision(primaryRead.read(vacancy),primarySource.latestForVacancy(vacancy)),frozenV3Inputs.load(vacancy),
            jdbc.queryForObject("SELECT telegram_review_card('alex-de','skills-owner',9223372036854775807,NULL,?,'ALL')->>'contextHash'",String.class,vacancy));
    }
    private static void assertUnchangedPrimary(PreservedPrimaryDTO before,PreservedPrimaryDTO after) {
        assertEquals(before.sourceRows(),after.sourceRows());assertEquals(before.inputs(),after.inputs());
        assertEquals(before.evaluations(),after.evaluations());assertEquals(before.revision(),after.revision());assertEquals(before.frozenV3(),after.frozenV3());
    }
    private com.alexs.jobagent.evaluation.dto.LoadedProfileDTO preservationProfile() {
        var dto=new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("alex-de","preservation-fixture-v1","DE",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        return profiles.loadJson(json.writeValueAsString(dto));
    }
    @Test void existingLeverDescriptionAndAllPrimaryIdentitiesSurviveSupplementaryCaptureSeparation() throws Exception {
        owner();jdbc.update("UPDATE skills_config SET source_ceiling=9223372036854775807");
        String primary="<p>Java backend engineer. Original primary description.</p>";
        var payload=json.createObjectNode().put("id","preserve-lever").put("text","Java Backend Engineer").put("hostedUrl","https://jobs.lever.co/example/preserve-lever").put("description",primary);
        payload.putObject("categories").put("location","Germany");
        payload.putArray("lists").addObject().put("text","Requirements").put("content","<li>Docker</li>");
        payload.put("additional","<h3>Preferred skills:</h3><ul><li>Go</li></ul>");
        var site=new LeverSiteDTO("global","example","Synthetic employer");
        // Explicit pre-B-01 primary fixture; not obtained from the changed adapter.
        lever.ingest(site,new LeverListingDTO("preserve-lever","Java Backend Engineer","Germany",null,primary,"https://jobs.lever.co/example/preserve-lever",null,payload),OBSERVED);
        long vacancy=jdbc.queryForObject("SELECT id FROM vacancies",Long.class);
        var profile=preservationProfile();evaluations.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        var before=primaryIdentity(vacancy);String fullInputBefore=jdbc.queryForObject("SELECT to_jsonb(i)::text FROM vacancy_evaluation_inputs i WHERE vacancy_id=?",String.class,vacancy);assertEquals(primary,before.frozenV3().sourceFields().get("description"));assertNotNull(before.context());
        jdbc.execute("TRUNCATE telegram_intake_boundary");
        jdbc.execute("SELECT telegram_start_corrected_intake()");
        jdbc.update("UPDATE skills_config SET source_ceiling=(SELECT max(id) FROM source_items)");
        // A later observation may legitimately change date/provenance context even in the pre-B-01 path.
        lever.ingest(site,new LeverListingDTO("preserve-lever","Java Backend Engineer","Germany",null,primary,"https://jobs.lever.co/example/preserve-lever",null,payload),OBSERVED.plusSeconds(3600));
        var expectedAfterObservation=primaryIdentity(vacancy);assertUnchangedPrimary(before,expectedAfterObservation);
        var transport=org.mockito.Mockito.mock(BoundedSourceHttpTransport.class);
        org.mockito.Mockito.when(transport.get(org.mockito.ArgumentMatchers.any(java.net.URI.class))).thenReturn(new BoundedSourceHttpTransport.Response(200,json.writeValueAsBytes(List.of(payload)),Map.of()));
        var parsed=new LeverSourceAdapter(transport,json,Clock.fixed(OBSERVED.plusSeconds(3600),ZoneOffset.UTC)).fetch(site).listings().getFirst();
        assertEquals(primary,parsed.description());assertTrue(parsed.skillsCaptureInput().content().contains("Docker"));
        assertEquals(com.alexs.jobagent.vacancy.dto.VacancyChangeDTO.UNCHANGED,lever.ingest(site,parsed,OBSERVED.plusSeconds(3600)).change());
        assertEquals(expectedAfterObservation,primaryIdentity(vacancy));assertEquals(fullInputBefore,jdbc.queryForObject("SELECT to_jsonb(i)::text FROM vacancy_evaluation_inputs i WHERE vacancy_id=?",String.class,vacancy));assertEquals(primary,primaryRead.read(vacancy).description());
        var replay=evaluations.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);assertEquals(0,replay.created());assertEquals(1,replay.alreadyCurrent());
        assertEquals(expectedAfterObservation,primaryIdentity(vacancy));assertEquals(0,count("skill_public_requirements"));assertEquals(0,count("extraction_work"));
        assertEquals(0,refresh.refreshUntil(Instant.now().plusSeconds(10)).publicReady());
    }
    @Test void existingEncodedGreenhouseDescriptionAndIdentitiesRemainUnchangedOnLaterObservation() throws Exception {
        owner();jdbc.update("UPDATE skills_config SET source_ceiling=9223372036854775807");
        String primary="&lt;h3&gt;Requirements:&lt;/h3&gt;&lt;ul&gt;&lt;li&gt;Java&lt;/li&gt;&lt;li&gt;Docker&lt;/li&gt;&lt;/ul&gt;";
        var payload=json.createObjectNode().put("id",9001).put("title","Java Backend Engineer").put("absolute_url","https://boards.greenhouse.io/example/jobs/9001").put("content",primary).put("updated_at",OBSERVED.minusSeconds(86400).toString());
        payload.putObject("location").put("name","Germany");var board=new GreenhouseBoardDTO("example","Synthetic employer");
        greenhouse.ingest(board,new GreenhouseListingDTO("9001","Java Backend Engineer","Germany",primary,"https://boards.greenhouse.io/example/jobs/9001",OBSERVED.minusSeconds(86400),payload),OBSERVED);
        long vacancy=jdbc.queryForObject("SELECT id FROM vacancies",Long.class);var profile=preservationProfile();evaluations.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        var before=primaryIdentity(vacancy);String fullInputBefore=jdbc.queryForObject("SELECT to_jsonb(i)::text FROM vacancy_evaluation_inputs i WHERE vacancy_id=?",String.class,vacancy);assertEquals(primary,before.frozenV3().sourceFields().get("description"));assertNotNull(before.context());
        jdbc.execute("TRUNCATE telegram_intake_boundary");
        jdbc.execute("SELECT telegram_start_corrected_intake()");
        jdbc.update("UPDATE skills_config SET source_ceiling=(SELECT max(id) FROM source_items)");
        greenhouse.ingest(board,new GreenhouseListingDTO("9001","Java Backend Engineer","Germany",primary,"https://boards.greenhouse.io/example/jobs/9001",OBSERVED.minusSeconds(86400),payload),OBSERVED.plusSeconds(3600));
        var expectedAfterObservation=primaryIdentity(vacancy);assertUnchangedPrimary(before,expectedAfterObservation);
        var transport=org.mockito.Mockito.mock(BoundedSourceHttpTransport.class);
        org.mockito.Mockito.when(transport.get(org.mockito.ArgumentMatchers.any(java.net.URI.class))).thenReturn(new BoundedSourceHttpTransport.Response(200,json.writeValueAsBytes(Map.of("jobs",List.of(payload))),Map.of()));
        var parsed=new GreenhouseSourceAdapter(transport,json,Clock.fixed(OBSERVED.plusSeconds(3600),ZoneOffset.UTC)).fetch(board).listings().getFirst();assertEquals(primary,parsed.description());
        assertTrue(SkillCaptureService.publicText(parsed.skillsCaptureInput().content()).contains("- Docker"));
        assertEquals(com.alexs.jobagent.vacancy.dto.VacancyChangeDTO.UNCHANGED,greenhouse.ingest(board,parsed,OBSERVED.plusSeconds(3600)).change());
        assertEquals(expectedAfterObservation,primaryIdentity(vacancy));assertEquals(fullInputBefore,jdbc.queryForObject("SELECT to_jsonb(i)::text FROM vacancy_evaluation_inputs i WHERE vacancy_id=?",String.class,vacancy));assertEquals(primary,primaryRead.read(vacancy).description());
        var replay=evaluations.evaluate(profile,0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);assertEquals(0,replay.created());assertEquals(1,replay.alreadyCurrent());
        assertEquals(expectedAfterObservation,primaryIdentity(vacancy));assertEquals(0,count("skill_public_requirements"));assertEquals(0,count("extraction_work"));
    }
    @Test void oversizedAndUnavailableSupplementarySectionsDoNotBreakTheLeverPageOrPrimaryPersistence() throws Exception {
        owner();
        var huge=json.createObjectNode().put("id","huge").put("text","Java Backend Engineer").put("hostedUrl","https://jobs.lever.co/example/huge").put("description","Original small primary description");
        huge.putArray("lists").addObject().put("text","Requirements").put("content","X".repeat(1_000_000));
        var unavailable=huge.deepCopy().put("id","unavailable").put("hostedUrl","https://jobs.lever.co/example/unavailable");
        unavailable.putArray("lists").addObject().put("text","Requirements").putObject("content").put("unexpected",true);
        var valid=huge.deepCopy().put("id","valid").put("hostedUrl","https://jobs.lever.co/example/valid");valid.putArray("lists").addObject().put("text","Requirements").put("content","<li>Java</li>");
        var transport=org.mockito.Mockito.mock(BoundedSourceHttpTransport.class);org.mockito.Mockito.when(transport.get(org.mockito.ArgumentMatchers.any(java.net.URI.class))).thenReturn(new BoundedSourceHttpTransport.Response(200,json.writeValueAsBytes(List.of(huge,unavailable,valid)),Map.of()));
        var site=new LeverSiteDTO("global","example","Synthetic employer");var page=new LeverSourceAdapter(transport,json,Clock.fixed(OBSERVED,ZoneOffset.UTC)).fetch(site);assertEquals(3,page.listings().size());
        for(var posting:page.listings())lever.ingest(site,posting,OBSERVED);
        assertEquals(3,count("vacancies WHERE description='Original small primary description'"));
        assertEquals(1,count("skill_public_requirements WHERE status='OVERSIZE' AND source_text IS NULL AND source_digest IS NULL"));
        assertEquals(1,count("skill_public_requirements WHERE status='FAILED' AND error_category='CAPTURE_INPUT_UNAVAILABLE' AND source_text IS NULL"));
        var result=refresh.refreshUntil(Instant.now().plusSeconds(10));assertEquals(1,result.publicReady());assertEquals(0,result.failed());
        assertEquals(1,count("skill_public_requirements WHERE status='READY'"));
    }

    @Test void documentedProviderAdaptersPersistTheCompleteRenderedRequirements() throws Exception {
        owner();
        var payload=json.createObjectNode().put("id","provider-1").put("text","Java Engineer").put("hostedUrl","https://jobs.lever.co/example/provider-1").put("description","<h3>Requirements:</h3><ul><li>Java</li></ul>");
        payload.putArray("lists").addObject().put("text","Requirements").put("content","<li>Docker</li>");
        payload.put("additional","<h3>Preferred skills:</h3><ul><li>Go</li></ul>");
        var transport=org.mockito.Mockito.mock(BoundedSourceHttpTransport.class);
        org.mockito.Mockito.when(transport.get(org.mockito.ArgumentMatchers.any(java.net.URI.class))).thenReturn(new BoundedSourceHttpTransport.Response(200,json.writeValueAsBytes(List.of(payload)),Map.of()));
        var site=new LeverSiteDTO("global","example","Synthetic employer");
        var posting=new LeverSourceAdapter(transport,json,Clock.fixed(OBSERVED,ZoneOffset.UTC)).fetch(site).listings().getFirst();
        assertEquals("<h3>Requirements:</h3><ul><li>Java</li></ul>",posting.description());
        lever.ingest(site,posting,OBSERVED);
        var gh=json.createObjectNode().put("id",4242).put("title","Java Engineer").put("absolute_url","https://boards.greenhouse.io/example/jobs/4242").put("content","&lt;h3&gt;Requirements:&lt;/h3&gt;&lt;ul&gt;&lt;li&gt;Java&lt;/li&gt;&lt;li&gt;Docker&lt;/li&gt;&lt;/ul&gt;");
        org.mockito.Mockito.when(transport.get(org.mockito.ArgumentMatchers.any(java.net.URI.class))).thenReturn(new BoundedSourceHttpTransport.Response(200,json.writeValueAsBytes(Map.of("jobs",List.of(gh))),Map.of()));
        var board=new GreenhouseBoardDTO("example","Synthetic employer");
        greenhouse.ingest(board,new GreenhouseSourceAdapter(transport,json,Clock.fixed(OBSERVED,ZoneOffset.UTC)).fetch(board).listings().getFirst(),OBSERVED);
        assertEquals("&lt;h3&gt;Requirements:&lt;/h3&gt;&lt;ul&gt;&lt;li&gt;Java&lt;/li&gt;&lt;li&gt;Docker&lt;/li&gt;&lt;/ul&gt;",jdbc.queryForObject("SELECT description FROM vacancies WHERE listing_id='4242'",String.class));
        var result=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(2,result.publicReady());assertEquals(0,result.failed());
        assertEquals(2,count("skill_public_facts f JOIN skill_dictionary d ON d.id=f.skill_id WHERE d.name='Docker' AND f.role='REQUIREMENT'"));
        for(var row:jdbc.queryForList("SELECT source_id,source_revision,source_text,document::text doc FROM skill_public_requirements")) {
            var source=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO(row.get("source_id").toString(),row.get("source_revision").toString(),row.get("source_text").toString());
            new com.alexs.jobagent.evaluation.requirements.service.RequirementContractValidator().parse(row.get("doc").toString(),source);
            assertTrue(source.text().contains("- Docker"));assertFalse(source.text().contains("&lt;"));
        }
        assertEquals(2,count("source_items WHERE raw_payload::text LIKE '%Docker%'"));
    }
    @Test void negatedFactsAndDemandAgreeWithPersistedCoveragePartitions() {
        owner();ingest("501","Requirements:\n- Java\nDocker not required");ingest("502","Requirements:\n- Java\nDocker not required");
        var result=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(2,result.publicReady());
        assertEquals(2,count("skill_public_facts WHERE role='NEGATED'"));
        assertEquals(2,count("skill_public_facts WHERE role='REQUIREMENT'"));
    }

    @Test void newSourceWritersScanAndCompareWithVersionedPendingInventory() {
        owner();ingest("1","<h3>Requirements:</h3><ul><li>Java</li></ul><h3>Tech stack:</h3><ul><li>Docker</li></ul>");
        lever.ingest(new LeverSiteDTO("global","example","Synthetic employer"),new LeverListingDTO("lever-1","Java engineer","Germany","remote","Required skills: Go, R, C", "https://jobs.lever.co/example/lever-1","https://jobs.lever.co/example/lever-1/apply",json.readTree("{\"id\":\"lever-1\"}")),OBSERVED);
        assertEquals(2,count("skill_public_requirements"));long vacancy=jdbc.queryForObject("SELECT id FROM vacancies WHERE listing_id='1'",Long.class);
        for(String profile:List.of("alex-de","alex-at")) {
            var dto=new com.alexs.jobagent.evaluation.dto.SearchProfileDTO(profile,"skills-synthetic-v1",profile.endsWith("de")?"DE":"AT",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
            evaluations.evaluate(profiles.loadJson(json.writeValueAsString(dto)),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        }
        assertEquals("PENDING",state(vacancy));
        var first=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(2,first.publicReady());assertEquals(4,first.comparisonsSaved());assertEquals(0,first.failed());
        assertEquals("CURRENT",state(vacancy));assertEquals(1,count("skill_public_facts WHERE role='MENTION'"));
        String raw=jdbc.queryForObject("SELECT document::text FROM skill_public_requirements WHERE source_id=(SELECT source_item_id FROM vacancy_evaluation_inputs WHERE vacancy_id=?)",String.class,vacancy);
        String payload="{\"level\":\"BASIC\",\"years\":null,\"version\":null,\"languageLevel\":null,\"qualificationConfirmed\":null,\"evidence\":\"Synthetic owner confirmation\",\"from\":[],\"dictionaryVersion\":\"dictionary-b-v1\"}";
        jdbc.queryForObject("SELECT skills_inventory_write(?,?,'alex-de',?::uuid,'00000000-0000-0000-0000-000000000000','78efb7c7-e1dd-4cfe-ae1f-a886914b2138',?::jsonb)::text",String.class,ISSUER,"skills-owner",UUID.randomUUID().toString(),payload);
        assertEquals("PENDING",state(vacancy));var second=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(0,second.publicReady());assertEquals(4,second.comparisonsSaved());assertEquals("CURRENT",state(vacancy));
        assertEquals(1,jdbc.queryForObject("SELECT(result->'summary'->'REQUIRED'->>'COVERED')::integer FROM skill_comparisons WHERE namespace='skills-owner' AND profile_id='alex-de' AND source_id=(SELECT source_item_id FROM vacancy_evaluation_inputs WHERE vacancy_id=?)",Integer.class,vacancy));
        assertEquals(raw,jdbc.queryForObject("SELECT document::text FROM skill_public_requirements WHERE source_id=(SELECT source_item_id FROM vacancy_evaluation_inputs WHERE vacancy_id=?)",String.class,vacancy));
        assertEquals(1,count("skill_assessments"));assertEquals(0,count("review_feedback"));assertEquals(0,refresh.refreshUntil(Instant.now().plusSeconds(30)).comparisonsSaved());
    }
    @Test void correctedInterpretationPersistsMentionsAndExcludesThemFromDemandAndCoverage() {
        owner();
        String text="Requirements:\nExperience building backend systems\n- Java\nYour tasks (day-to-day)\n- Docker";
        ingest("101",text);ingest("102",text);
        var profile=new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("alex-de","skills-corrected-v2","DE",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        evaluations.evaluate(profiles.loadJson(json.writeValueAsString(profile)),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        String expected="00000000-0000-0000-0000-000000000000";
        String payload="{\"level\":\"GOOD\",\"years\":null,\"version\":null,\"languageLevel\":null,\"qualificationConfirmed\":null,\"evidence\":\"Synthetic owner confirmation\",\"from\":[],\"dictionaryVersion\":\"dictionary-b-v1\"}";
        for(String name:List.of("Java","Docker")) {
            String skill=jdbc.queryForObject("SELECT id::text FROM skill_dictionary WHERE name=?",String.class,name);
            String response=jdbc.queryForObject("SELECT skills_inventory_write(?,?,'alex-de',?::uuid,?::uuid,?::uuid,?::jsonb)::text",String.class,ISSUER,"skills-owner",UUID.randomUUID().toString(),expected,skill,payload);
            expected=json.readTree(response).path("revision").asText();
        }
        var result=refresh.refreshUntil(Instant.now().plusSeconds(30));
        assertEquals(2,result.publicReady());assertEquals(0,result.failed());assertEquals(4,result.comparisonsSaved());
        assertEquals(2,count("skill_public_facts WHERE role='MENTION' AND strength='UNKNOWN'"));
        assertEquals(0,count("skill_public_facts f JOIN skill_dictionary d ON d.id=f.skill_id WHERE d.name='Docker' AND role='REQUIREMENT'"));
        assertEquals(2,count("skill_public_facts WHERE role='REQUIREMENT' AND strength='REQUIRED'"));
        assertEquals(4,count("skill_comparisons WHERE policy_version='matching-b-v3' AND(result->'summary'->'REQUIRED'->>'COVERED')::integer=1"));
        assertTrue(jdbc.queryForObject("SELECT bool_and((i->>'displayOnly')::boolean AND i->'outcome'='null'::jsonb) FROM skill_comparisons c CROSS JOIN LATERAL jsonb_array_elements(c.result->'items') i WHERE i->>'name'='Docker'",Boolean.class));
        // Valid legacy rows use the explicit existing legacy-owner rule; no fabricated review-v1 context.
        jdbc.update("INSERT INTO review_feedback(request_id,vacancy_id,evaluation_id,profile_id,profile_version,vacancy_revision,owner_decision) SELECT gen_random_uuid(),vacancy_id,id,profile_id,profile_version,vacancy_revision,'INTERESTED' FROM vacancy_evaluations WHERE profile_id='alex-de'");
        String demand=jdbc.queryForObject("SELECT skills_read(?,?,'alex-de','demand','{}','skills-owner')::text",String.class,ISSUER,"skills-owner");
        var items=json.readTree(demand).path("items");assertEquals(1,items.size());assertEquals("Java",items.get(0).path("name").asText());assertEquals(2,items.get(0).path("interested").asInt());
        String document=jdbc.queryForObject("SELECT document::text FROM skill_public_requirements ORDER BY source_id LIMIT 1",String.class);
        assertEquals(com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy.SCANNER,json.readTree(document).path("extractionVersion").asText());
        assertTrue(document.contains("Experience building backend systems"));
    }
    @Test void versionUpgradePreservesOldEvidenceAndBoundariesWithoutRescanningOrReusingItsCache() throws Exception {
        owner();ingest("101","Requirements:\n- Java\nYour tasks (day-to-day)\n- Docker");
        ingest("102","Required skills: Go");
        var ids=jdbc.queryForList("SELECT source_id FROM skill_public_requirements ORDER BY source_id",Long.class);
        long old=ids.getFirst();long pending=ids.get(1);
        var raw=jdbc.queryForObject("SELECT source_text FROM skill_public_requirements WHERE source_id=?",String.class,old);
        var revision=jdbc.queryForObject("SELECT source_revision FROM skill_public_requirements WHERE source_id=?",String.class,old);
        var input=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO(Long.toString(old),revision,raw);
        var scanner=new com.alexs.jobagent.evaluation.requirements.service.DictionaryRequirementScanner(new com.alexs.jobagent.skills.config.SkillDictionaryConfiguration().reviewedSkillDictionary());
        String oldDocument=json.writeValueAsString(scanner.scan(input)).replace("dictionary-scanner-b-v2","dictionary-scanner-b-v1");
        jdbc.update("DELETE FROM skill_public_requirements");
        jdbc.update("INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version,document,derived_dictionary,derived_strength,derived_constraints) VALUES(?,?,?,?,'READY','dictionary-scanner-b-v1/rendered-text-b-v1',?::jsonb,'dictionary-b-v1','strength-en-de-b-v1','constraints-en-de-b-v1')",old,revision,raw,input.digest(),oldDocument);
        String pendingRevision=jdbc.queryForObject("SELECT content_digest FROM source_items WHERE id=?",String.class,pending);
        jdbc.update("INSERT INTO skill_public_requirements(source_id,source_revision,source_text,source_digest,status,extractor_version) VALUES(?,?,'Required skills: Go',?,'PENDING','dictionary-scanner-b-v1/rendered-text-b-v1')",pending,pendingRevision,new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO(Long.toString(pending),pendingRevision,"Required skills: Go").digest());
        jdbc.update("INSERT INTO skill_comparisons(namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result) VALUES('skills-owner','alex-de',?,'00000000-0000-0000-0000-000000000000','dictionary-b-v1','matching-b-v1','strength-en-de-b-v1','constraints-en-de-b-v1','{}')",old);
        jdbc.execute("TRUNCATE telegram_intake_boundary");
        jdbc.execute("SELECT telegram_start_corrected_intake()");
        jdbc.update("UPDATE skills_config SET policy_version='matching-b-v1',strength_version='strength-en-de-b-v1',constraint_version='constraints-en-de-b-v1'");
        long floor=jdbc.queryForObject("SELECT source_ceiling FROM skills_config",Long.class);
        String boundary=jdbc.queryForObject("SELECT coalesce(jsonb_agg(to_jsonb(b)),'[]')::text FROM telegram_intake_boundary b",String.class);
        String before=jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w",String.class);
        try(var stream=getClass().getResourceAsStream("/db/migration/V51__corrected_dictionary_interpretation.sql")) {
            jdbc.execute(new String(Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8));
        }
        assertEquals("matching-b-v2",jdbc.queryForObject("SELECT policy_version FROM skills_config",String.class));
        assertEquals("STALE",jdbc.queryForObject("SELECT skills_card_json('skills-owner','alex-de',?)->>'state'",String.class,old));
        assertEquals("STALE",jdbc.queryForObject("SELECT skills_card_json('skills-owner','alex-de',?)->>'state'",String.class,pending));
        assertEquals(0,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        assertEquals(before,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w",String.class));
        assertEquals("matching-b-v1",jdbc.queryForObject("SELECT policy_version FROM skill_comparisons",String.class));
        ingest("103","Java preferred and Go required");
        var result=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(1,result.publicReady());assertEquals(0,result.failed());
        assertEquals(1,count("skill_public_facts WHERE strength='PREFERRED'"));assertEquals(1,count("skill_public_facts WHERE strength='REQUIRED'"));
        assertEquals(before,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w WHERE source_id IN(?,?)",String.class,old,pending));
        assertEquals(floor,jdbc.queryForObject("SELECT source_ceiling FROM skills_config",Long.class));
        assertEquals(boundary,jdbc.queryForObject("SELECT coalesce(jsonb_agg(to_jsonb(b)),'[]')::text FROM telegram_intake_boundary b",String.class));
        assertEquals(0,count("review_feedback"));
    }
    @Test void enrollmentFloorExcludesReplayButAllowsNewPostingWithOldPublicationDate() {
        jdbc.execute("TRUNCATE telegram_intake_boundary");
        jdbc.execute("SELECT telegram_start_corrected_intake()");
        jdbc.update("UPDATE skills_config SET source_ceiling=?",Long.MAX_VALUE);
        ingest("1","Required skills: Java");assertEquals(0,count("skill_public_requirements"));
        long ceiling=jdbc.queryForObject("SELECT max(id) FROM source_items",Long.class);jdbc.update("UPDATE skills_config SET source_ceiling=?",ceiling);
        ingest("1","Required skills: Java");assertEquals(0,count("skill_public_requirements"));
        ingest("2","Required skills: Java");assertEquals(1,count("skill_public_requirements"));
        ingest("2","Required skills: Java");assertEquals(1,count("skill_public_requirements"));
        assertEquals(ceiling,jdbc.queryForObject("SELECT source_ceiling FROM skills_config",Long.class));
        assertEquals(1,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
    }
    @Test void failedSupplementaryCaptureRollsBackSavepointOnlyAndNextSourceSucceeds() {
        jdbc.execute("CREATE FUNCTION synthetic_skills_failure() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN IF NEW.source_text LIKE '%FailSkill%' THEN RAISE EXCEPTION 'synthetic'; END IF; RETURN NEW;END$$");
        jdbc.execute("CREATE TRIGGER synthetic_skills_failure BEFORE INSERT ON skill_public_requirements FOR EACH ROW EXECUTE FUNCTION synthetic_skills_failure()");
        try { ingest("1","Required skills: Java, FailSkill");ingest("2","Required skills: Java");assertEquals(2,count("vacancies"));assertEquals(1,count("skill_public_requirements"));assertEquals(2,count("outbox_events")); }
        finally { jdbc.execute("DROP TRIGGER synthetic_skills_failure ON skill_public_requirements");jdbc.execute("DROP FUNCTION synthetic_skills_failure()"); }
    }
    @Test void publicFailureDoesNotStopFollowingWorkAndRawDocumentIsNotRescanned() {
        ingest("1","Required skills: Java");ingest("2","Required skills: Go");
        jdbc.execute("CREATE FUNCTION synthetic_facts_failure() RETURNS trigger LANGUAGE plpgsql AS $$BEGIN IF NEW.source_id=(SELECT min(source_id) FROM skill_public_requirements) THEN RAISE EXCEPTION 'synthetic';END IF;RETURN NEW;END$$");
        jdbc.execute("CREATE TRIGGER synthetic_facts_failure BEFORE INSERT ON skill_public_facts FOR EACH ROW EXECUTE FUNCTION synthetic_facts_failure()");
        try {var result=refresh.refreshUntil(Instant.now().plusSeconds(30));assertEquals(1,result.failed());assertEquals(1,result.publicReady());assertEquals(1,count("skill_public_requirements WHERE status='FAILED'"));}
        finally { jdbc.execute("DROP TRIGGER synthetic_facts_failure ON skill_public_facts");jdbc.execute("DROP FUNCTION synthetic_facts_failure()"); }
        assertEquals(1,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        String before=jdbc.queryForObject("SELECT document::text FROM skill_public_requirements ORDER BY source_id LIMIT 1",String.class);
        jdbc.update("UPDATE skill_public_requirements SET derived_dictionary=NULL");
        assertEquals(2,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        assertEquals(before,jdbc.queryForObject("SELECT document::text FROM skill_public_requirements ORDER BY source_id LIMIT 1",String.class));
        assertEquals(2,count("skill_public_facts"));
    }
    @Test void expiredBudgetDoesNotStartWorkAndOversizeIsHonest() {
        ingest("1","Required skills: Java");assertTrue(refresh.refreshUntil(Instant.EPOCH).budgetReached());assertEquals(1,count("skill_public_requirements WHERE status='PENDING'"));
        ingest("2","技".repeat(100001));assertEquals(1,count("skill_public_requirements WHERE status='OVERSIZE' AND source_text IS NULL AND document IS NULL"));
        assertEquals(1,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
    }
    @Test void activatedAccountGetsNewSnapshotWhileLegacyComparisonRemainsUnchanged() {
        owner();ingest("1","Required skills: Java");
        evaluations.evaluate(preservationProfile(),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        refresh.refreshUntil(Instant.now().plusSeconds(30));
        String old=jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(c) ORDER BY profile_id)::text FROM skill_comparisons c",String.class);
        long vacancy=jdbc.queryForObject("SELECT id FROM vacancies",Long.class);
        String revision="00000000-0000-0000-0000-000000000000";
        String activate=json.writeValueAsString(Map.of("action","skills_v2_activate","profile","ALL","requestId",UUID.randomUUID(),
            "expectedRevision",revision,"payload",Map.of("confirm",true)));
        revision=jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'revision'",String.class,ISSUER,"skills-owner",activate);
        assertEquals("PENDING",state(vacancy));refresh.refreshUntil(Instant.now().plusSeconds(30));
        String read="SELECT skills_read(?,?,'alex-de','card',jsonb_build_object('vacancyId',?))::text";
        var first=json.readTree(jdbc.queryForObject(read,String.class,ISSUER,"skills-owner",vacancy));
        assertEquals("CURRENT",first.path("state").asString());assertTrue(first.path("score").isNull());
        var payload=json.createObjectNode().put("scale","v2.0").put("source","self").put("level",3)
            .putNull("classification").putNull("fact").put("dictionaryVersion","dictionary-b-v1");
        payload.putArray("from");
        String assess=json.writeValueAsString(Map.of("action","skills_v2_assess","profile","alex-de","requestId",UUID.randomUUID(),
            "expectedRevision",revision,"skillId","78efb7c7-e1dd-4cfe-ae1f-a886914b2138","payload",payload));
        jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)::text",String.class,ISSUER,"skills-owner",assess);
        assertEquals("PENDING",state(vacancy));refresh.refreshUntil(Instant.now().plusSeconds(30));
        var second=json.readTree(jdbc.queryForObject(read,String.class,ISSUER,"skills-owner",vacancy));
        assertEquals(100d,second.path("score").asDouble(),1e-6);
        assertNotEquals(first.path("identity"),second.path("identity"));
        assertEquals(old,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(c) ORDER BY profile_id)::text FROM skill_comparisons c",String.class));
        assertEquals(2,count("skill_match_calculations WHERE profile_id='alex-de'"));
        var correction=Map.of("action","skills_v2_override","profile","alex-de","requestId",UUID.randomUUID(),
            "expectedRevision",second.path("inventoryRevision").asString(),"payload",Map.of(
                "vacancyId",vacancy,"sourceId",second.path("sourceId").asLong(),"identity",second.path("identity").asString(),"sourceRevision",second.path("sourceRevision").asString(),
                "alternative","78efb7c7-e1dd-4cfe-ae1f-a886914b2138","target",4,"importance","REQUIRED"));
        jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)::text",String.class,ISSUER,"skills-owner",json.writeValueAsString(correction));
        assertEquals("PENDING",state(vacancy));refresh.refreshUntil(Instant.now().plusSeconds(30));
        var corrected=json.readTree(jdbc.queryForObject(read,String.class,ISSUER,"skills-owner",vacancy));
        assertEquals(80d,corrected.path("score").asDouble(),1e-6);
        assertEquals(2,corrected.at("/items/0/alternatives/0/floor").asInt());
        assertTrue(corrected.at("/items/0/overrides/0/recordedAt").isString());

    }
    @Test void persistedWordedFloorsProjectMinorAndSevereCategories() {
        owner();
        ingest("1","Requirements: Java (good), 5+ years\nDuties: Java");
        ingest("2","Java expert required");
        evaluations.evaluate(preservationProfile(),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        String revision=jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'revision'",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_activate","profile","ALL","requestId",UUID.randomUUID(),
                "expectedRevision","00000000-0000-0000-0000-000000000000","payload",Map.of("confirm",true))));
        var payload=json.createObjectNode().put("scale","v2.0").put("source","self").put("level",2)
            .putNull("classification").putNull("fact").put("dictionaryVersion","dictionary-b-v1");
        payload.putArray("from");
        jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)::text",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_assess","profile","alex-de","requestId",UUID.randomUUID(),
                "expectedRevision",revision,"skillId","78efb7c7-e1dd-4cfe-ae1f-a886914b2138","payload",payload)));
        assertEquals(0,refresh.refreshUntil(Instant.now().plusSeconds(30)).failed());
        var rows=jdbc.queryForList("SELECT result->>'worst' state,result->>'category' category FROM skill_match_calculations WHERE profile_id='alex-de' ORDER BY source_id");
        assertEquals(2,rows.size());
        assertEquals("MINOR",rows.get(0).get("state"));assertEquals("yellow",rows.get(0).get("category"));
        assertEquals("SEVERE",rows.get(1).get("state"));assertEquals("orange",rows.get(1).get("category"));
    }

    private void installApplicationRole() throws Exception {
        jdbc.execute("DO $$BEGIN IF NOT EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_app') THEN CREATE ROLE job_agent_app LOGIN PASSWORD 'synthetic_app_secret_123';END IF;END$$");
        jdbc.execute("GRANT USAGE ON SCHEMA public TO job_agent_app");
        // These are pre-existing source/input read contracts; V50 adds no source-table privileges.
        String migration;
        try(var stream=getClass().getResourceAsStream("/db/migration/V50__dictionary_skill_inventory.sql")) {
            migration=new String(java.util.Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
        }
        jdbc.execute(migration.substring(migration.indexOf("DO $grants$")));
        try(var stream=getClass().getResourceAsStream("/db/migration/V57__versioned_skill_assessments.sql")) {
            String v2=new String(java.util.Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            jdbc.execute(v2.substring(v2.indexOf("DO $batch_grants$")));
        }
        try(var stream=getClass().getResourceAsStream("/db/migration/V58__scoped_skill_comparison_dependencies.sql")) {
            String correction=new String(java.util.Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            jdbc.execute(correction.substring(correction.indexOf("DO $batch_grants$"),correction.indexOf("END $batch_grants$;")+"END $batch_grants$;".length()));
        }
        try(var stream=getClass().getResourceAsStream("/db/migration/V61__advisory_llm_skills.sql")) {
            String advisory=new String(java.util.Objects.requireNonNull(stream).readAllBytes(),java.nio.charset.StandardCharsets.UTF_8);
            jdbc.execute(advisory.substring(advisory.indexOf("DO $grants$")));
        }
    }

    @Test void actualApplicationRoleCapturesAndRefreshesWithOnlyTheAdditiveContract() throws Exception {
        owner();ingest("1","Required skills: Java");
        long source=jdbc.queryForObject("SELECT id FROM source_items",Long.class);
        var profile=new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("alex-de","skills-app-v1","DE",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        evaluations.evaluate(profiles.loadJson(json.writeValueAsString(profile)),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        jdbc.update("DELETE FROM skill_public_requirements");
        installApplicationRole();
        try (var datasource=new org.springframework.jdbc.datasource.SingleConnectionDataSource(POSTGRES.getJdbcUrl(),"job_agent_app","synthetic_app_secret_123",true)) {
            var runtimeJdbc=new JdbcTemplate(datasource);var runtimeManager=new org.springframework.jdbc.datasource.DataSourceTransactionManager(datasource);
            var repo=new com.alexs.jobagent.skills.repository.SkillEvidenceRepository(runtimeJdbc);
            var service=new SkillCaptureService(repo,runtimeManager);
            new TransactionTemplate(runtimeManager).executeWithoutResult(tx->service.captureNew(source,"Required skills: Java"));
            assertEquals(1,count("skill_public_requirements"));
            var runtimeRefresh=new SkillsRefreshService(repo,new com.alexs.jobagent.skills.repository.SkillComparisonRepository(runtimeJdbc,json),
                new com.alexs.jobagent.skills.config.SkillDictionaryConfiguration().reviewedSkillDictionary(),Clock.systemUTC(),json,runtimeManager,
                new com.alexs.jobagent.skills.service.SkillScoreRefresh(runtimeJdbc,json,new com.alexs.jobagent.skills.config.SkillDictionaryConfiguration().reviewedSkillDictionary(),Clock.systemUTC()));
            var refreshed=runtimeRefresh.refreshUntil(Instant.now().plusSeconds(30));
            assertEquals(1,refreshed.publicReady());assertEquals(2,refreshed.comparisonsSaved());assertEquals(0,refreshed.failed());
            assertEquals(1,count("skill_public_facts"));assertEquals(2,count("skill_comparisons"));
            jdbc.update("INSERT INTO skill_match_accounts(namespace,activated_at) SELECT DISTINCT namespace,statement_timestamp() FROM skills_refresh_scopes()");
            var scored=runtimeRefresh.refreshUntil(Instant.now().plusSeconds(30));
            assertEquals(0,scored.failed());assertEquals(2,scored.comparisonsSaved());
            assertFalse(runtimeJdbc.queryForObject("SELECT has_table_privilege(current_user,'agent_accounts','SELECT')",Boolean.class));
            assertFalse(runtimeJdbc.queryForObject("SELECT has_column_privilege(current_user,'skill_public_requirements','source_text','UPDATE')",Boolean.class));
            assertThrows(org.springframework.dao.DataAccessException.class,()->runtimeJdbc.update("DELETE FROM skill_assessments"));
        }
    }

    @Test void reviewedFileAndInstalledPayloadAgreeAndExplicitLineageLoadsWithoutLevelTransfer() throws Exception {
        try(var stream=getClass().getResourceAsStream("/requirements/dictionary-b-v1.json")) {
            assertEquals(json.readTree(java.util.Objects.requireNonNull(stream)),json.readTree(jdbc.queryForObject("SELECT payload::text FROM skill_dictionary_versions WHERE version='dictionary-b-v1'",String.class)));
        }
        String fixture="""
        {"version":"synthetic-merge-v2","initialVersion":"synthetic-initial-v1","entries":[
        {"id":"aaaaaaaa-aaaa-4aaa-8aaa-000000000001","kind":"TECHNOLOGY","aliases":["First"],"reviewReference":"synthetic","active":false},
        {"id":"aaaaaaaa-aaaa-4aaa-8aaa-000000000002","kind":"TECHNOLOGY","aliases":["Second"],"reviewReference":"synthetic","active":false},
        {"id":"aaaaaaaa-aaaa-4aaa-8aaa-000000000003","kind":"TECHNOLOGY","aliases":["Merged"],"reviewReference":"synthetic","active":true}],
        "lineage":[{"action":"MERGE","version":"synthetic-merge-v2","reviewReference":"synthetic","from":["aaaaaaaa-aaaa-4aaa-8aaa-000000000001","aaaaaaaa-aaaa-4aaa-8aaa-000000000002"],"to":["aaaaaaaa-aaaa-4aaa-8aaa-000000000003"]}]}
        """;
        var dictionary=new com.alexs.jobagent.skills.config.SkillDictionaryConfiguration().readDictionary(json.readTree(fixture));
        var target=dictionary.resolve("First").orElseThrow();
        assertEquals(2,dictionary.predecessors(target).size());assertEquals("synthetic-merge-v2",dictionary.version());
        var old=com.alexs.jobagent.evaluation.requirements.model.SkillId.parse("aaaaaaaa-aaaa-4aaa-8aaa-000000000001");
        var inventory=new com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO("old",Map.of(old,com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.CapabilityDTO.level(com.alexs.jobagent.evaluation.requirements.dto.InventoryDTO.Level.EXCELLENT)));
        var source=new com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO("synthetic","revision","Required skills: First");
        var document=new com.alexs.jobagent.evaluation.requirements.service.DictionaryRequirementScanner(dictionary).scan(source);
        var result=new com.alexs.jobagent.evaluation.requirements.service.RequirementMatcher(dictionary,com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy.approvedB()).match(document,source,inventory);
        assertEquals("INVENTORY_REMAP_REQUIRED",result.groups().getFirst().reason());assertFalse(result.groups().getFirst().lineage().isEmpty());
        assertEquals(1,inventory.skills().size());assertFalse(inventory.skills().containsKey(target));
    }

    @Test void bothProfilesCanRefreshInTheSameBatchWithoutAnArtificialComparisonCap() {
        owner();for(int i=1;i<=26;i++) ingest(Integer.toString(i),"Required skills: Java");
        var profile=new com.alexs.jobagent.evaluation.dto.SearchProfileDTO("alex-de","skills-bulk-v1","DE",List.of("Java"),List.of("engineer"),List.of(),List.of(),List.of(),false,null);
        evaluations.evaluate(profiles.loadJson(json.writeValueAsString(profile)),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        var result=refresh.refreshUntil(Instant.now().plusSeconds(30));
        assertEquals(26,result.publicReady());assertEquals(52,result.comparisonsSaved());assertEquals(0,result.failed());
        assertEquals(26,count("skill_comparisons WHERE profile_id='alex-de'"));
        assertEquals(26,count("skill_comparisons WHERE profile_id='alex-at'"));
    }

    @Test void assessingSeededSkillLeavesPinnedCalculationsAndExclusionFresh() {
        owner();
        ingest("1","About You\nC++ required.\nJUnit preferred.");
        evaluations.evaluate(preservationProfile(),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        assertEquals(1,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        String revision=jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'revision'",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_activate","profile","ALL","requestId",UUID.randomUUID(),
                "expectedRevision","00000000-0000-0000-0000-000000000000","payload",Map.of("confirm",true))));
        String cpp="8b88cf4b-d8af-4f08-a828-01611591b657";
        String junit=jdbc.queryForObject("SELECT id::text FROM skill_dictionary WHERE name='JUnit'",String.class);
        revision=assessSeedFixture(revision,cpp,0);
        long source=jdbc.queryForObject("SELECT id FROM source_items",Long.class);
        long vacancy=jdbc.queryForObject("SELECT vacancy_id FROM vacancy_sources WHERE source_item_id=?",Long.class,source);
        assertEquals(1,refresh.refreshStoredUntil("skills-owner","alex-de",Set.of(source),Instant.now().plusSeconds(30)).comparisonsSaved());
        String calculation="SELECT to_jsonb(c)::text FROM skill_match_calculations c WHERE profile_id='alex-de'";
        String stored=jdbc.queryForObject(calculation,String.class);
        assertFalse(json.readTree(stored).at("/dependencies/skills").has(junit));
        String exclusion="SELECT skills_vacancy_exclusion('skills-owner','alex-de',?)::text";
        String decision=jdbc.queryForObject(exclusion,String.class,vacancy);
        assertTrue(json.readTree(decision).path("excluded").asBoolean());
        assertNotEquals(revision,assessSeedFixture(revision,junit,4));
        assertEquals(stored,jdbc.queryForObject(calculation,String.class));
        assertEquals(decision,jdbc.queryForObject(exclusion,String.class,vacancy));
        assertTrue(jdbc.queryForObject("SELECT skills_match_fresh(c) FROM skill_match_calculations c WHERE profile_id='alex-de'",Boolean.class));
        assertEquals(0,refresh.refreshStoredUntil("skills-owner","alex-de",Set.of(source),Instant.now().plusSeconds(30)).comparisonsSaved());
        assertEquals(1,count("skill_match_calculations"));
    }

    private String assessSeedFixture(String revision,String skill,int level) {
        var payload=json.createObjectNode().put("scale","v2.0").put("source","self").put("level",level)
            .putNull("classification").putNull("fact").put("dictionaryVersion","dictionary-b-v1");
        payload.putArray("from");
        return jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'revision'",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_assess","profile","alex-de","requestId",UUID.randomUUID(),
                "expectedRevision",revision,"skillId",skill,"payload",payload)));
    }

    @Test void boundedStoredCppRepairUsesRealExtractionAndPreservesPrimaryAndOwnerHistory() throws Exception {
        owner();
        ingest("1","About You\n7+ years of C++14 or newer");
        ingest("2","About You\nC++17 preferred");
        evaluations.evaluate(preservationProfile(),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        assertEquals(2,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        String revision=jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)->>'revision'",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_activate","profile","ALL","requestId",UUID.randomUUID(),
                "expectedRevision","00000000-0000-0000-0000-000000000000","payload",Map.of("confirm",true))));
        var payload=json.createObjectNode().put("scale","v2.0").put("source","self").put("level",0)
            .putNull("classification").putNull("fact").put("dictionaryVersion","dictionary-b-v1");
        payload.putArray("from");
        jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)::text",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_assess","profile","alex-de","requestId",UUID.randomUUID(),
                "expectedRevision",revision,"skillId","8b88cf4b-d8af-4f08-a828-01611591b657","payload",payload)));
        long source=jdbc.queryForObject("SELECT id FROM source_items ORDER BY id LIMIT 1",Long.class);
        long vacancy=jdbc.queryForObject("SELECT vacancy_id FROM vacancy_sources WHERE source_item_id=?",Long.class,source);
        var before=primaryIdentity(vacancy);
        String events=jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id)::text FROM skill_match_events e",String.class);
        String captured=jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w",String.class);
        var result=refresh.refreshStoredUntil("skills-owner","alex-de",Set.of(source),Instant.now().plusSeconds(30));
        assertEquals(1,result.comparisonsSaved());assertEquals(0,result.publicReady());
        assertEquals(1,count("skill_match_calculations"));
        assertTrue(jdbc.queryForObject("SELECT (skills_vacancy_exclusion('skills-owner','alex-de',?)->>'excluded')::boolean",Boolean.class,vacancy));
        assertEquals(0,refresh.refreshStoredUntil("skills-owner","alex-de",Set.of(source),Instant.now().plusSeconds(30)).comparisonsSaved());
        assertEquals(events,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id)::text FROM skill_match_events e",String.class));
        assertEquals(captured,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w",String.class));
        assertUnchangedPrimary(before,primaryIdentity(vacancy));
        // Packaged, standalone operator: no Boot/Flyway or scheduled batch startup.
        installApplicationRole();
        long second=jdbc.queryForObject("SELECT max(id) FROM source_items",Long.class);
        jdbc.update("""
            INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,
             formula_version,dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
            SELECT c.namespace,c.profile_id,w.source_id,w.source_revision,c.inventory_revision,c.formula_version,
             c.dictionary_version,jsonb_set(c.requirement_snapshot,'{extractionVersion}','"skill-requirements-v2.1"'),
             c.owner_snapshot,c.result,c.valid_since,jsonb_set(c.dependencies,'{policy}','"skill-requirements-v2.1"')
            FROM skill_match_calculations c CROSS JOIN skill_public_requirements w WHERE c.source_id=? AND w.source_id=?
            """,source,second);
        String oldId=jdbc.queryForObject("SELECT id::text FROM skill_match_calculations WHERE source_id=?",String.class,second);
        String secondRevision=jdbc.queryForObject("SELECT source_revision FROM skill_public_requirements WHERE source_id=?",String.class,second);
        var directory=java.nio.file.Files.createTempDirectory("skills-stored-operator-");
        var frozen=directory.resolve("frozen.json");
        java.nio.file.Files.writeString(frozen,json.writeValueAsString(Map.of("namespace","skills-owner","profile","alex-de",
            "sources",List.of(Map.of("sourceId",Long.toString(second),"sourceRevision",secondRevision,"previousCalculationId",oldId)))));
        String oldRow=jdbc.queryForObject("SELECT to_jsonb(c)::text FROM skill_match_calculations c WHERE id=?",String.class,Long.parseLong(oldId));
        for (int attempt=0;attempt<2;attempt++) {
            var report=directory.resolve("report-"+attempt+".json");
            var builder=new ProcessBuilder("python3","infra/batch/repair_skills_stored.py","--jar=target/job-agent-0.1.0-SNAPSHOT.jar",
                "--freeze="+frozen,"--report="+report,"--budget-seconds=30","--timeout-seconds=60");
            builder.environment().put("DB_URL",POSTGRES.getJdbcUrl());builder.environment().put("DB_USER","job_agent_app");
            builder.environment().put("DB_PASSWORD","synthetic_app_secret_123");
            var process=builder.redirectErrorStream(true).redirectOutput(directory.resolve("launcher-"+attempt+".log").toFile()).start();
            assertTrue(process.waitFor(70,java.util.concurrent.TimeUnit.SECONDS));
            assertEquals(0,process.exitValue(),()->"Operator evidence: "+directory);
            var receipt=json.readTree(java.nio.file.Files.readString(report));
            assertEquals("COMPLETE",receipt.path("status").asString());
            assertEquals(attempt==0?1:0,receipt.at("/operator/savedByThisCall").asInt());
        }
        var wrongProfile=directory.resolve("wrong-profile.json");
        java.nio.file.Files.writeString(wrongProfile,java.nio.file.Files.readString(frozen).replace("alex-de","alex-at"));
        var denied=directory.resolve("denied.json");
        var deniedBuilder=new ProcessBuilder("python3","infra/batch/repair_skills_stored.py","--jar=target/job-agent-0.1.0-SNAPSHOT.jar",
            "--freeze="+wrongProfile,"--report="+denied,"--budget-seconds=30","--timeout-seconds=60");
        deniedBuilder.environment().put("DB_URL",POSTGRES.getJdbcUrl());deniedBuilder.environment().put("DB_USER","job_agent_app");
        deniedBuilder.environment().put("DB_PASSWORD","synthetic_app_secret_123");
        var deniedProcess=deniedBuilder.redirectErrorStream(true).redirectOutput(directory.resolve("denied-launcher.log").toFile()).start();
        assertTrue(deniedProcess.waitFor(70,java.util.concurrent.TimeUnit.SECONDS));assertEquals(1,deniedProcess.exitValue());
        var deniedReceipt=json.readTree(java.nio.file.Files.readString(denied));
        assertEquals("PREVIOUS_CALCULATION_MISMATCH",deniedReceipt.at("/operator/reason").asString());
        assertEquals(3,count("skill_match_calculations"));
        assertEquals(oldRow,jdbc.queryForObject("SELECT to_jsonb(c)::text FROM skill_match_calculations c WHERE id=?",String.class,Long.parseLong(oldId)));
        assertEquals(events,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id)::text FROM skill_match_events e",String.class));
        assertEquals(captured,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(w) ORDER BY source_id)::text FROM skill_public_requirements w",String.class));
        assertFalse(jdbc.queryForObject("SELECT (skills_vacancy_exclusion('skills-owner','alex-de',?)->>'excluded')::boolean",Boolean.class,
            jdbc.queryForObject("SELECT vacancy_id FROM vacancy_sources WHERE source_item_id=?",Long.class,second)));
        System.out.println("Stored repair operator evidence: "+directory);
        Set<Long> emptySources=Set.of();
        Set<Long> oneSource=Set.of(source);
        Instant boundedDeadline=Instant.now().plusSeconds(30);
        Instant excessiveDeadline=Instant.now().plusSeconds(61);
        assertThrows(IllegalArgumentException.class,()->refresh.refreshStoredUntil("skills-owner","alex-de",emptySources,boundedDeadline));
        assertThrows(IllegalArgumentException.class,()->refresh.refreshStoredUntil("skills-owner","alex-de",oneSource,excessiveDeadline));
    }

    @Test void operatorInProcessReportsCurrentPartialAndScopeFailureWithoutChangingHistory() throws Exception {
        owner();ingest("1","About You\n7+ years of C++14 or newer");
        evaluations.evaluate(preservationProfile(),0,100,com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy.VERSION);
        assertEquals(1,refresh.refreshUntil(Instant.now().plusSeconds(30)).publicReady());
        jdbc.queryForObject("SELECT skills_match_write(?,?,?::jsonb)::text",String.class,ISSUER,"skills-owner",
            json.writeValueAsString(Map.of("action","skills_v2_activate","profile","ALL","requestId",UUID.randomUUID(),
                "expectedRevision","00000000-0000-0000-0000-000000000000","payload",Map.of("confirm",true))));
        long source=jdbc.queryForObject("SELECT id FROM source_items",Long.class);
        long vacancy=jdbc.queryForObject("SELECT id FROM vacancies",Long.class);
        jdbc.update("""
            INSERT INTO skill_match_calculations(namespace,profile_id,source_id,source_revision,inventory_revision,
             formula_version,dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,dependencies)
            SELECT 'skills-owner','alex-de',source_id,source_revision,(SELECT revision FROM skill_match_accounts WHERE namespace='skills-owner'),
             'v2.0','dictionary-b-v1','{"extractionVersion":"skill-requirements-v2.1"}','{}','{}',current_date,
             jsonb_set(skills_match_dependencies('skills-owner','[]')||'{"overrides":[]}'::jsonb,'{policy}','"skill-requirements-v2.1"')
            FROM skill_public_requirements
            """);
        String oldId=jdbc.queryForObject("SELECT id::text FROM skill_match_calculations",String.class);
        String revision=jdbc.queryForObject("SELECT source_revision FROM skill_public_requirements",String.class);
        String oldRow=jdbc.queryForObject("SELECT to_jsonb(c)::text FROM skill_match_calculations c",String.class);
        String events=jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id)::text FROM skill_match_events e",String.class);
        String capture=jdbc.queryForObject("SELECT to_jsonb(w)::text FROM skill_public_requirements w",String.class);
        var primary=primaryIdentity(vacancy);
        installApplicationRole();
        var directory=java.nio.file.Files.createTempDirectory("skills-operator-in-process-");
        var frozen=directory.resolve("frozen.json");
        java.nio.file.Files.writeString(frozen,json.writeValueAsString(Map.of("namespace","skills-owner","profile","alex-de",
            "sources",List.of(Map.of("sourceId",Long.toString(source),"sourceRevision",revision,"previousCalculationId",oldId)))));
        Map<String,String> environment=Map.of("DB_URL",POSTGRES.getJdbcUrl(),"DB_USER","job_agent_app","DB_PASSWORD","synthetic_app_secret_123");
        for (int attempt=0;attempt<2;attempt++) {
            var report=directory.resolve("complete-"+attempt+".json");
            String[] args={"--freeze="+frozen,"--report="+report,"--budget-seconds=30"};
            assertEquals(0,com.alexs.jobagent.skills.command.SkillsStoredRepairOperator.run(args,environment));
            var result=json.readTree(java.nio.file.Files.readString(report));
            assertEquals("COMPLETE",result.path("status").asString());
            assertEquals(attempt==0?1:0,result.path("savedByThisCall").asInt());
            assertEquals("CURRENT",result.at("/sources/0/status").asString());
        }
        assertEquals(2,count("skill_match_calculations"));
        assertEquals(oldRow,jdbc.queryForObject("SELECT to_jsonb(c)::text FROM skill_match_calculations c WHERE id=?",String.class,Long.parseLong(oldId)));
        assertEquals(events,jdbc.queryForObject("SELECT jsonb_agg(to_jsonb(e) ORDER BY request_id)::text FROM skill_match_events e",String.class));
        assertEquals(capture,jdbc.queryForObject("SELECT to_jsonb(w)::text FROM skill_public_requirements w",String.class));
        assertUnchangedPrimary(primary,primaryIdentity(vacancy));
        var wrongProfile=directory.resolve("other-profile.json");
        java.nio.file.Files.writeString(wrongProfile,java.nio.file.Files.readString(frozen).replace("alex-de","alex-at"));
        var denied=directory.resolve("denied.json");
        String[] deniedArgs={"--freeze="+wrongProfile,"--report="+denied};
        assertEquals(1,com.alexs.jobagent.skills.command.SkillsStoredRepairOperator.run(deniedArgs,environment));
        assertEquals("PREVIOUS_CALCULATION_MISMATCH",json.readTree(java.nio.file.Files.readString(denied)).path("reason").asString());
        // A changed source context must not turn a retained historical calculation into COMPLETE.
        jdbc.update("UPDATE vacancies SET content_digest=repeat('b',64) WHERE id=?",vacancy);
        var partial=directory.resolve("partial.json");String[] partialArgs={"--freeze="+frozen,"--report="+partial};
        assertEquals(3,com.alexs.jobagent.skills.command.SkillsStoredRepairOperator.run(partialArgs,environment));
        assertEquals("PARTIAL",json.readTree(java.nio.file.Files.readString(partial)).path("status").asString());
        assertEquals("INELIGIBLE_OR_CONTEXT_CHANGED",json.readTree(java.nio.file.Files.readString(partial)).at("/sources/0/status").asString());
        jdbc.update("UPDATE skill_match_accounts SET activated_at=NULL WHERE namespace='skills-owner'");
        var inactive=directory.resolve("inactive.json");String[] inactiveArgs={"--freeze="+frozen,"--report="+inactive};
        assertEquals(1,com.alexs.jobagent.skills.command.SkillsStoredRepairOperator.run(inactiveArgs,environment));
        assertEquals("SCOPE_NOT_ACTIVE",json.readTree(java.nio.file.Files.readString(inactive)).path("reason").asString());
        assertEquals(2,count("skill_match_calculations"));
        System.out.println("In-process operator evidence: "+directory);
    }

}
