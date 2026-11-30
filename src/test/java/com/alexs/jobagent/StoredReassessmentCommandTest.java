package com.alexs.jobagent;

import com.alexs.jobagent.batch.command.StoredReassessmentCommand;
import com.alexs.jobagent.evaluation.dto.EvaluationBatchResultDTO;
import com.alexs.jobagent.evaluation.dto.SearchProfileDTO;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.evaluation.exception.StoredReassessmentDeadlineException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.mock.env.MockEnvironment;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class StoredReassessmentCommandTest {
    private final JsonMapper json = new JsonMapper();
    private final ProfileFileService profiles = new ProfileFileService(json);
    private final EvaluationService evaluations = mock(EvaluationService.class);
    @TempDir Path directory;

    private String profile(String id, String country) {
        return json.writeValueAsString(new SearchProfileDTO(id, "v2", country,
                List.of("Backend Engineer"), List.of(), List.of(), List.of(), List.of(), true, null));
    }

    private String[] args(String id) {
        return new String[]{StoredReassessmentCommand.MODE, "--configured-profile=" + id,
                "--after-id=0", "--limit=100", "--deadline-seconds=300"};
    }

    @Test
    void bothConfiguredProfilesUseReviewedPrivateJsonAndBoundedService() {
        for (String id : List.of("alex-de", "alex-at")) {
            reset(evaluations);
            String country = id.equals("alex-de") ? "DE" : "AT";
            String value = profile(id, country);
            var env = new MockEnvironment().withProperty(id.equals("alex-de")
                    ? "JOBAGENT_SCHEDULED_DE_PROFILE_JSON" : "JOBAGENT_SCHEDULED_AT_PROFILE_JSON", value);
            var loaded = profiles.loadJson(value);
            Instant deadline = Instant.now().plusSeconds(300);
            when(evaluations.evaluateBounded(loaded, 0, 100, RuleEvaluationPolicy.VERSION, deadline))
                    .thenReturn(new EvaluationBatchResultDTO(1, 1, 0, 7, false));
            StoredReassessmentCommand.run(StoredReassessmentCommand.parse(args(id)), env, profiles, evaluations, deadline);
            verify(evaluations).evaluateBounded(loaded, 0, 100, RuleEvaluationPolicy.VERSION, deadline);
            verifyNoMoreInteractions(evaluations);
        }
    }

    @Test
    void rootCommandRoutesOnlyToStoredEvaluationWithStartupDeadline() throws Exception {
        var flyway = mock(org.flywaydb.core.Flyway.class);
        var jdbc = mock(org.springframework.jdbc.core.JdbcTemplate.class);
        var context = mock(org.springframework.context.ApplicationContext.class);
        String value = profile("alex-de", "DE");
        var env = new MockEnvironment().withProperty("JOBAGENT_SCHEDULED_DE_PROFILE_JSON", value);
        var loaded = profiles.loadJson(value);
        Instant deadline = Instant.now().plusSeconds(300);
        when(context.getEnvironment()).thenReturn(env);
        when(context.getBean(StoredReassessmentCommand.DEADLINE_BEAN, Instant.class)).thenReturn(deadline);
        when(jdbc.queryForObject("SELECT COUNT(*) FROM agent_runs", Integer.class)).thenReturn(0);
        when(evaluations.evaluateBounded(loaded, 0, 100, RuleEvaluationPolicy.VERSION, deadline))
                .thenReturn(new EvaluationBatchResultDTO(0, 0, 0, 0, false));
        var runner = new JobAgentApplication().verifyDatabase(flyway, jdbc, null, json, null, null,
                null, "", null, "", null, null, null, profiles, evaluations, null, context);
        runner.run(args("alex-de"));
        verify(evaluations).evaluateBounded(loaded, 0, 100, RuleEvaluationPolicy.VERSION, deadline);
        verify(context).getEnvironment();
        verify(context).getBean(StoredReassessmentCommand.DEADLINE_BEAN, Instant.class);
        verifyNoMoreInteractions(context, evaluations);
    }

    @Test
    void missingMalformedAndMismatchedProfilesFailBeforeAnyEvaluation() {
        for (String value : List.of("", "{broken", profile("other", "DE"), profile("alex-de", "AT"))) {
            var env = new MockEnvironment().withProperty("JOBAGENT_SCHEDULED_DE_PROFILE_JSON", value);
            var options = StoredReassessmentCommand.parse(args("alex-de"));
            Instant deadline = Instant.now().plusSeconds(300);
            assertThrows(IllegalArgumentException.class, () ->
                    StoredReassessmentCommand.run(options, env, profiles, evaluations, deadline));
        }
        verifyNoInteractions(evaluations);
    }

    @Test
    void expectedVersionAndCriteriaAreCheckedBeforeMutations() {
        String value = profile("alex-de", "DE");
        var env = new MockEnvironment().withProperty("JOBAGENT_SCHEDULED_DE_PROFILE_JSON", value);
        for (String expectation : List.of("v1", "v2")) {
            var values = new ArrayList<>(List.of(args("alex-de")));
            values.add("--expected-profile-version=" + expectation);
            values.add("--expected-criteria-hash=" + "0".repeat(64));
            var options = StoredReassessmentCommand.parse(values.toArray(String[]::new));
            Instant deadline = Instant.now().plusSeconds(300);
            assertThrows(IllegalArgumentException.class, () ->
                    StoredReassessmentCommand.run(options, env, profiles, evaluations, deadline));
        }
        verifyNoInteractions(evaluations);
    }

    @Test
    void fileProfileKeepsLegacyDefaultsAndServiceContract() throws Exception {
        Path file = directory.resolve("private-profile.json");
        Files.writeString(file, profile("fictional", "DE"));
        var loaded = profiles.load(file.toString());
        when(evaluations.evaluate(loaded, 0, 100, RuleEvaluationPolicy.VERSION))
                .thenReturn(new EvaluationBatchResultDTO(0, 0, 0, 0, false));
        var options = StoredReassessmentCommand.parse(new String[]{StoredReassessmentCommand.MODE,
                "--profile-file=" + file});
        StoredReassessmentCommand.run(options, new MockEnvironment(), profiles, evaluations, null);
        verify(evaluations).evaluate(loaded, 0, 100, RuleEvaluationPolicy.VERSION);
        verifyNoMoreInteractions(evaluations);
    }

    @Test
    void preflightRejectsMixedSelectorsDuplicatesMissingAndOutOfBoundsArguments() {
        for (String invalid : List.of("--profile-file=/private/profile.json", "--limit=0", "--limit=501",
                "--deadline-seconds=59", "--deadline-seconds=601", "--after-id=-1", "--unknown=1")) {
            var values = new ArrayList<>(List.of(args("alex-de")));
            String key = invalid.substring(0, invalid.indexOf('='));
            values.removeIf(value -> value.startsWith(key + "="));
            values.add(invalid);
            String[] input = values.toArray(String[]::new);
            assertThrows(IllegalArgumentException.class, () -> StoredReassessmentCommand.parse(input));
        }
        for (String absent : List.of("--after-id=0", "--limit=100", "--deadline-seconds=300")) {
            var values = new ArrayList<>(List.of(args("alex-de")));
            values.remove(absent);
            String[] input = values.toArray(String[]::new);
            assertThrows(IllegalArgumentException.class, () -> StoredReassessmentCommand.parse(input));
        }
        var duplicate = new ArrayList<>(List.of(args("alex-de")));
        duplicate.add("--limit=100");
        String[] duplicated = duplicate.toArray(String[]::new);
        assertThrows(IllegalArgumentException.class, () -> StoredReassessmentCommand.parse(duplicated));
        verifyNoInteractions(evaluations);
    }

    @Test
    void storedWatchdogRequestsExitAndHardStopAndDeadlineMapsTo124() throws Exception {
        CountDownLatch orderly = new CountDownLatch(1);
        CountDownLatch forced = new CountDownLatch(1);
        Thread watchdog = JobAgentApplication.startProcessDeadline(Duration.ofMillis(10), Duration.ofMillis(20),
                orderly::countDown, forced::countDown, "stored-reassessment");
        assertTrue(orderly.await(2, TimeUnit.SECONDS));
        assertTrue(forced.await(2, TimeUnit.SECONDS));
        watchdog.join(1000);
        assertFalse(watchdog.isAlive());
        assertEquals(124, JobAgentApplication.exitCode(new StoredReassessmentDeadlineException()));
    }
}
