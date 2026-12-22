package com.alexs.jobagent.source.service;

import static org.junit.jupiter.api.Assertions.*;

import com.alexs.jobagent.source.config.LinkedInEnrichmentConfig;
import com.alexs.jobagent.source.entity.EnrichmentBatchEntity.WorkEntity;
import com.alexs.jobagent.source.exception.LinkedInEnrichmentException;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.env.MockEnvironment;
import tools.jackson.databind.json.JsonMapper;

class BrightDataLinkedInAdapterTest {
    private static final Duration BUDGET = Duration.ofSeconds(3);
    private static final WorkEntity ONE = work("10001");
    private HttpServer server;
    private BrightDataLinkedInAdapter adapter;
    private final AtomicReference<String> body = new AtomicReference<>("{}");
    private final AtomicReference<String> sent = new AtomicReference<>();
    private final AtomicReference<String> path = new AtomicReference<>();
    private final AtomicInteger status = new AtomicInteger(200);
    private final AtomicInteger requests = new AtomicInteger();

    @BeforeEach
    void start() throws Exception {
        server = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        server.createContext("/", exchange -> {
            requests.incrementAndGet();
            path.set(exchange.getRequestURI().toString());
            sent.set(new String(exchange.getRequestBody().readAllBytes(), StandardCharsets.UTF_8));
            assertEquals("Bearer synthetic-token", exchange.getRequestHeaders().getFirst("Authorization"));
            byte[] bytes = body.get().getBytes(StandardCharsets.UTF_8);
            exchange.sendResponseHeaders(status.get(), bytes.length);
            try (var output = exchange.getResponseBody()) { output.write(bytes); }
        });
        server.start();
        var config = new LinkedInEnrichmentConfig(new MockEnvironment().withProperty("BRIGHTDATA_API_TOKEN", "synthetic-token"));
        adapter = new BrightDataLinkedInAdapter(config, new BoundedSourceHttpTransport(), new JsonMapper(),
                URI.create("http://127.0.0.1:" + server.getAddress().getPort()));
    }

    @AfterEach void stop() { server.stop(0); }
    private static WorkEntity work(String id) {
        return new WorkEntity(Long.parseLong(id), id, BrightDataLinkedInAdapter.canonicalUrl(id), "RUNNING", 1);
    }
    private static String postingJson(String id) {
        return "{\"job_posting_id\":\"" + id + "\",\"job_title\":\"Software Engineer\","
                + "\"job_summary\":\"Build Java backend APIs\",\"job_location\":\"Berlin (Hybrid)\","
                + "\"company_name\":\"Synthetic Employer\",\"job_posted_time\":\"2 days ago\","
                + "\"job_posted_date\":\"2026-11-25T00:00:00Z\",\"application_availability\":false}";
    }

    @Test void submissionSendsOnlyCanonicalPublicUrlsAndReturnsSnapshot() {
        body.set("{\"snapshot_id\":\"sd_synthetic\"}");
        assertEquals("sd_synthetic", adapter.submit(List.of(ONE), BUDGET));
        assertEquals("/datasets/v3/trigger?dataset_id=gd_lpfll7v5hcqtkxl6l&include_errors=true&notify=false", path.get());
        var input = new JsonMapper().readTree(sent.get());
        assertEquals(1, input.path("limit_per_input").asInt());
        assertEquals(1, input.path("input").get(0).size());
        assertEquals(ONE.url(), input.path("input").get(0).path("url").asText());
        var nonCanonical=List.of(new WorkEntity(1,"10001",ONE.url()+"?private=discard","RUNNING",1));
        assertThrows(LinkedInEnrichmentException.class, () -> adapter.submit(nonCanonical, BUDGET));
        assertEquals(1, requests.get());
    }

    @Test void reorderedDuplicatesPartialResultsAndDatesRemainHonest() {
        body.set("[" + postingJson("10002") + "," + postingJson("10001") + "," + postingJson("10001") + "]");
        var results = adapter.download("sd_synthetic", List.of(ONE, work("10002"), work("10003")), BUDGET).items();
        assertEquals(List.of("10001", "10002", "10003"), results.stream().map(r -> r.jobId()).toList());
        assertEquals("RELATIVE_DERIVED", results.getFirst().posting().datePrecision());
        assertEquals(Boolean.FALSE, results.getFirst().posting().applicationAvailability());
        assertEquals("HYBRID", results.getFirst().posting().arrangement());
        assertEquals("UNAVAILABLE", results.getLast().status());
        assertEquals("MISSING_RESULT", results.getLast().reason());
    }

    @Test void conflictingDuplicateAndMalformedRecordDoNotContaminateOtherInputs() {
        body.set("[" + postingJson("10001") + "," + postingJson("10001").replace("Software Engineer", "Different title")
                + "," + postingJson("10002").replace("\"Build Java backend APIs\"", "42") + "," + postingJson("10003") + "]");
        var results = adapter.download("sd_synthetic", List.of(ONE, work("10002"), work("10003")), BUDGET).items();
        assertEquals("CONFLICTING_DUPLICATES", results.get(0).reason());
        assertEquals("MALFORMED_RECORD", results.get(1).reason());
        assertEquals("ACQUIRED", results.get(2).status());
    }

    @Test void unknownOrConflictingReturnedIdentityRejectsTheSnapshot() {
        for (String response : List.of("[" + postingJson("99999") + "]", "[" + postingJson("10001").replace("}",
                ",\"input\":{\"url\":\"https://www.linkedin.com/jobs/view/10002/\"}}") + "]", "{\"private\":\"do not log\"}")) {
            body.set(response);
            var inputs=List.of(ONE);
            var failure = assertThrows(LinkedInEnrichmentException.class,
                    () -> adapter.download("sd_synthetic", inputs, BUDGET));
            assertFalse(failure.getMessage().contains("private"));
        }
    }

    @Test void providerErrorsAreNotVacancyClosureAndHttpErrorsStaySecretSafe() {
        body.set("[{\"error_code\":\"dead_page\",\"input\":{\"url\":\""+ONE.url()+"\"}}]");
        assertEquals("UNAVAILABLE", adapter.download("sd_synthetic", List.of(ONE), BUDGET).items().getFirst().status());
        for (int code : List.of(401, 429, 500)) {
            status.set(code); body.set("synthetic-token private response");
            var failure = assertThrows(LinkedInEnrichmentException.class,
                    () -> adapter.progress("sd_synthetic", BUDGET));
            assertEquals(code, failure.httpStatus());
            assertFalse(failure.getMessage().contains("synthetic"));
        }
    }

    @Test void recoveryRequiresTheSameDatasetSnapshotAndExactInputSet() {
        body.set("{\"snapshot_id\":\"sd_synthetic\",\"dataset_id\":\"gd_lpfll7v5hcqtkxl6l\",\"status\":\"ready\"}");
        assertEquals("ready", adapter.progress("sd_synthetic", BUDGET));
        body.set("url\n\"" + ONE.url()+"\"\n");
        adapter.verifyInputs("sd_synthetic", List.of(ONE), BUDGET);
        assertTrue(path.get().endsWith("/input"));
        body.set("url\nhttps://www.linkedin.com/jobs/view/99999/\n");
        var inputs=List.of(ONE);
        assertThrows(LinkedInEnrichmentException.class, () -> adapter.verifyInputs("sd_synthetic", inputs, BUDGET));
        body.set("{\"snapshot_id\":\"sd_synthetic\",\"dataset_id\":\"other\",\"status\":\"ready\"}");
        assertThrows(LinkedInEnrichmentException.class, () -> adapter.progress("sd_synthetic", BUDGET));
    }

    @Test void htmlIsPlainTextAndUnsafeApplicationLinksAreNotRetained() {
        body.set("[{\"job_posting_id\":\"10001\",\"job_title\":\"Java Engineer\","
                + "\"job_description_formatted\":\"<p>Java backend</p><script>secret()</script>\",\"apply_link\":\"https://127.0.0.1/private\"}]");
        var result = adapter.download("sd_synthetic", List.of(ONE), BUDGET).items().getFirst().posting();
        assertEquals("Java backend", result.description());
        assertNull(result.applicationUrl());
        assertEquals("UNKNOWN", result.datePrecision());
        assertNull(result.postedDate());
    }
    @Test void fullFormattedDescriptionWinsOverShortSummary() {
        body.set("["+postingJson("10001").replace("Build Java backend APIs", "Short summary")
                .replace("}", ",\"job_description_formatted\":\"<section><p>Build Java backend APIs using Kafka.</p><script>doNotRun()</script></section>\"}")+"]");
        var posting=adapter.download("sd_synthetic",List.of(ONE),BUDGET).items().getFirst().posting();
        assertEquals("Build Java backend APIs using Kafka.",posting.description());
        assertEquals("FORMATTED_DESCRIPTION",posting.descriptionSource());
        assertFalse(posting.description().contains("doNotRun"));
        assertFalse(posting.description().contains("<"));
    }

    @Test void emptyInvalidAndScriptOnlyHtmlFallBackToExplicitSummaryProvenance() {
        for (String formatted : List.of("\"\"", "null", "42", "\"<script>doNotRun()</script><style>p{color:red}</style>\"")) {
            body.set("["+postingJson("10001").replace("}",",\"job_description_formatted\":"+formatted+"}")+"]");
            var posting=adapter.download("sd_synthetic",List.of(ONE),BUDGET).items().getFirst().posting();
            assertEquals("Build Java backend APIs",posting.description());
            assertEquals("SUMMARY_FALLBACK",posting.descriptionSource());
        }
    }

    @Test void returnedRowsErrorsAndDistinctInputsAreNotInterchangeableAccountingUnits() {
        body.set("["+postingJson("10001")+","+postingJson("10001")+",{\"error_code\":\"dead_page\",\"input\":{\"url\":\""+
                work("10002").url()+"\"}}]");
        var receipt=adapter.download("sd_synthetic",List.of(ONE,work("10002")),BUDGET);
        assertEquals(3,receipt.returnedRecords());assertEquals(1,receipt.recordErrors());
        assertEquals(2,receipt.items().size());
        assertEquals("ACQUIRED",receipt.items().getFirst().status());
        assertEquals("UNAVAILABLE",receipt.items().getLast().status());
    }

    @Test void applicationUrlBoundariesRemainHttpsAsciiAndNonLocalWithoutRecursiveHostMatching() {
        String longHost="a.".repeat(600)+"example.com";
        String longPath="https://careers.example.com/"+"x".repeat(1900);
        for (String link:List.of("https://"+longHost+"/apply",longPath,"https://careers.example.com/apply")) {
            body.set("["+postingJson("10001").replace("}",",\"apply_link\":\""+link+"\"}")+"]");
            assertEquals(link,adapter.download("sd_synthetic",List.of(ONE),BUDGET).items().getFirst().posting().applicationUrl());
        }
        for (String link:List.of("http://careers.example.com/", "https://localhost/", "https://a.local/",
                "https://a.internal/", "https://a.localhost/", "https://127.0.0.1/", "https://123.456/",
                "https://user:private@careers.example.com/", "https://careers.example.com:443/", "https://a..example.com/",
                "https://"+"a.".repeat(700)+"/", "https://١٢.example.com/", "not a URL")) {
            body.set("["+postingJson("10001").replace("}",",\"apply_link\":\""+link+"\"}")+"]");
            assertNull(adapter.download("sd_synthetic",List.of(ONE),BUDGET).items().getFirst().posting().applicationUrl());
        }
        String tooLong="https://careers.example.com/"+"x".repeat(2048);
        body.set("["+postingJson("10001").replace("}",",\"apply_link\":\""+tooLong+"\"}")+"]");
        assertEquals("REVIEW",adapter.download("sd_synthetic",List.of(ONE),BUDGET).items().getFirst().status());
        for (String id:List.of("١٠٠٠١","１０００１","1","1000/../private")) {
            assertThrows(IllegalArgumentException.class,()->BrightDataLinkedInAdapter.canonicalUrl(id));
        }
    }

    @Test void malformedProgressInputsAndRecordFieldsStopSafely() {
        for (String response:List.of("not JSON","null","{\"snapshot_id\":\"sd_other\",\"dataset_id\":\"gd_lpfll7v5hcqtkxl6l\",\"status\":\"ready\"}",
                "{\"snapshot_id\":\"sd_synthetic\",\"dataset_id\":\"gd_lpfll7v5hcqtkxl6l\",\"status\":\"unknown\"}")) {
            body.set(response);
            assertThrows(LinkedInEnrichmentException.class,()->adapter.progress("sd_synthetic",BUDGET));
        }
        var inputs=List.of(ONE);
        for(String csv:List.of("wrong\n"+ONE.url(),"url\n"+ONE.url()+"\n"+ONE.url(),"url")) {
            body.set(csv);
            assertThrows(LinkedInEnrichmentException.class,()->adapter.verifyInputs("sd_synthetic",inputs,BUDGET));
        }
        for(String response:List.of("[42]", "["+postingJson("10001").replace("}",",\"input\":[]}")+"]",
                "["+postingJson("10001").replace("}",",\"url\":\"https://www.linkedin.com/jobs/view/10002/\"}")+"]")) {
            body.set(response);
            assertThrows(LinkedInEnrichmentException.class,()->adapter.download("sd_synthetic",inputs,BUDGET));
        }
        body.set("{\"snapshot_id\":\"not-valid\"}");
        assertThrows(LinkedInEnrichmentException.class,()->adapter.submit(inputs,BUDGET));
        assertThrows(LinkedInEnrichmentException.class,()->adapter.submit(inputs,Duration.ZERO));
        assertThrows(LinkedInEnrichmentException.class,()->adapter.progress("../unsafe",BUDGET));
    }

    @Test void structuralSkillsCapturePreservesHeadingAndLongPlainLinesWithoutScripts() {
        var html=tools.jackson.databind.node.JsonNodeFactory.instance.stringNode("<h3>Requirements:</h3><ul><li>Java required</li></ul><script>hidden secret</script>");
        var captured=BrightDataLinkedInAdapter.structuredCapture(html);
        String text=com.alexs.jobagent.skills.service.SkillCaptureService.publicText(captured.content());
        assertTrue(text.lines().anyMatch(line->line.strip().equals("Requirements:")));
        assertTrue(text.contains("Java required"));assertFalse(text.contains("hidden secret"));
        String plain="X".repeat(3000)+"\nPreferred skills:\nDocker";
        assertEquals(plain,BrightDataLinkedInAdapter.structuredCapture(tools.jackson.databind.node.JsonNodeFactory.instance.stringNode(plain)).content());
    }
    @Test void structuredAboutYouProducesTheExpectedMandatoryCppBlocker() {
        var html=tools.jackson.databind.node.JsonNodeFactory.instance.stringNode("<h3>About You</h3><ul><li>7+ years of C++14 or newer</li></ul>");
        String text=com.alexs.jobagent.skills.service.SkillCaptureService.publicText(BrightDataLinkedInAdapter.structuredCapture(html).content());
        var dictionary=new com.alexs.jobagent.skills.config.SkillDictionaryConfiguration().reviewedSkillDictionary();
        var extracted=new com.alexs.jobagent.skills.scoring.ScoringRequirements(dictionary).extract("Software engineer",text,java.util.Map.of());
        var group=extracted.groups().stream().filter(g->g.alternatives().stream().anyMatch(a->a.name().equals("C++"))).findFirst().orElseThrow();
        assertEquals(com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.REQUIRED,group.importance());
        var term=group.alternatives().getFirst();
        assertEquals(com.alexs.jobagent.skills.scoring.SkillMatchCalculator.State.BLOCKER,com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Alternative.numeric(term.id(),0,term.target(),term.floor()).state());
    }
}
