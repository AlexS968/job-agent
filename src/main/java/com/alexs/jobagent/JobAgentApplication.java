package com.alexs.jobagent;

import com.alexs.jobagent.source.dto.IngestionResultDTO;
import com.alexs.jobagent.batch.command.StoredReassessmentCommand;
import com.alexs.jobagent.evaluation.exception.StoredReassessmentDeadlineException;
import java.time.Instant;
import com.alexs.jobagent.source.dto.SyntheticInputDTO;
import com.alexs.jobagent.source.service.SyntheticIngestionService;
import com.alexs.jobagent.source.service.GreenhouseBatchService;
import com.alexs.jobagent.source.dto.GreenhouseBatchResultDTO;
import com.alexs.jobagent.source.dto.LeverBatchResultDTO;
import com.alexs.jobagent.source.service.LeverBatchService;
import com.alexs.jobagent.source.service.SearchPilotService;
import com.alexs.jobagent.source.service.SourceVerificationService;
import com.alexs.jobagent.source.service.SourceRegistryService;
import com.alexs.jobagent.source.service.SourceDiscoveryService;
import com.alexs.jobagent.source.service.LinkedInIntakeService;
import com.alexs.jobagent.source.service.LinkedInRepairService;
import com.alexs.jobagent.source.service.HimalayasIntakeService;
import com.alexs.jobagent.source.service.GmailCutoverService;
import com.alexs.jobagent.source.dto.SourceCandidateDTO;
import com.alexs.jobagent.source.dto.SearchPilotResultDTO;
import com.alexs.jobagent.outbox.dto.DispatchResultDTO;
import com.alexs.jobagent.outbox.service.LocalEventDispatcher;
import com.alexs.jobagent.outbox.service.OutboxService;
import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import com.alexs.jobagent.evaluation.service.ExtractionPilotService;
import com.alexs.jobagent.evaluation.service.ExtractionPolicy;
import com.alexs.jobagent.evaluation.service.ExtractionAwareEvaluationPolicy;
import com.alexs.jobagent.evaluation.exception.ExtractionValidationException;
import com.alexs.jobagent.evaluation.exception.PartialExtractionException;
import com.alexs.jobagent.evaluation.dto.VacancyEvaluationDTO;
import com.alexs.jobagent.batch.service.BatchPipelineService;
import com.alexs.jobagent.batch.service.ScheduledBatchService;
import java.time.Duration;
import java.time.LocalDate;
import java.io.IOException;
import java.io.InputStream;
import java.net.URI;
import java.util.Arrays;
import java.util.List;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.springframework.boot.CommandLineRunner;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.context.ApplicationContext;
import org.springframework.context.annotation.Bean;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.jdbc.core.JdbcTemplate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import tools.jackson.databind.json.JsonMapper;

@SpringBootApplication
public class JobAgentApplication {
    private static final Logger LOGGER = LoggerFactory.getLogger(JobAgentApplication.class);
    private static final String PROFILE_FILE_OPTION = "--profile-file=";
    private static final String LIMIT_OPTION = "--limit=";
    private static final String VACANCY_ID_OPTION = "--vacancy-id=";
    private static final String COMPARISON_OPTION = "--comparison=";
    private static final String GMAIL_CUTOVER_MODE = "--mode=gmail-cutover";
    private static final String EVENT_ID_OPTION = "--event-id=";

    public static void main(String[] args) {
        try {
            var options = Arrays.asList(args).contains(StoredReassessmentCommand.MODE)
                    ? StoredReassessmentCommand.parse(args) : null;
            Instant deadline = options != null && options.deadlineSeconds() != null
                    ? Instant.now().plusSeconds(options.deadlineSeconds()) : null;
            if (deadline != null) {
                startProcessDeadline(Duration.ofSeconds(options.deadlineSeconds()), Duration.ofSeconds(30),
                        () -> System.exit(124), () -> Runtime.getRuntime().halt(124), "stored-reassessment");
            } else if (Arrays.asList(args).contains("--mode=scheduled-batch") || Arrays.asList(args).contains(GMAIL_CUTOVER_MODE)) {
                startScheduledDeadline();
            }
            SpringApplication application = new SpringApplication(JobAgentApplication.class);
            if (deadline != null) {
                application.addInitializers(context -> context.getBeanFactory()
                        .registerSingleton(StoredReassessmentCommand.DEADLINE_BEAN, deadline));
            }
            try (ConfigurableApplicationContext context = application.run(args)) {
                // Closing the context releases the connection pool before the batch process exits.
            }
        } catch (Exception exception) {
            if (hasCause(exception, PartialExtractionException.class)) {
                LOGGER.error("Job Agent extraction completed partially; inspect preceding rejection diagnostics.");
                System.exit(exitCode(exception));
            }
            ExtractionValidationException validation = validationFailure(exception);
            if (validation != null) {
                LOGGER.error("Job Agent extraction validation failed: claim_index={}, category={}",
                        validation.claimIndex(), validation.category());
            } else {
                LOGGER.error("Job Agent run failed; inspect preceding diagnostics and configuration.");
            }
            System.exit(exitCode(exception));
        }
    }

    private static void startScheduledDeadline() {
        startScheduledDeadline(Duration.ofMinutes(25), Duration.ofSeconds(30),
                () -> System.exit(124), () -> Runtime.getRuntime().halt(124));
    }

    static Thread startScheduledDeadline(Duration limit, Duration grace, Runnable orderlyExit, Runnable forcedExit) {
        return startProcessDeadline(limit, grace, orderlyExit, forcedExit, "scheduled-batch");
    }

    static Thread startProcessDeadline(Duration limit, Duration grace, Runnable orderlyExit, Runnable forcedExit, String mode) {
        return Thread.ofPlatform().daemon().name(mode + "-deadline").start(() -> {
            try {
                Thread.sleep(limit);
                if ("scheduled-batch".equals(mode)) {
                    LOGGER.error("Scheduled batch reached its 25-minute process deadline");
                } else {
                    LOGGER.error("Stored reassessment process deadline reached");
                }
                Thread.ofPlatform().daemon().name(mode + "-hard-stop").start(() -> {
                    try {
                        Thread.sleep(grace);
                        forcedExit.run();
                    } catch (InterruptedException interrupted) {
                        Thread.currentThread().interrupt();
                    }
                });
                orderlyExit.run();
            } catch (InterruptedException interrupted) {
                Thread.currentThread().interrupt();
            }
        });
    }

    static int exitCode(Throwable exception) {
        if (hasCause(exception, StoredReassessmentDeadlineException.class)) {
            return 124;
        }
        return hasCause(exception, PartialExtractionException.class) ? 2 : 1;
    }

    private static boolean hasCause(Throwable exception, Class<? extends Throwable> expected) {
        for (Throwable cause = exception; cause != null; cause = cause.getCause()) {
            if (expected.isInstance(cause)) {
                return true;
            }
        }
        return false;
    }

    private static ExtractionValidationException validationFailure(Throwable exception) {
        for (Throwable cause = exception; cause != null; cause = cause.getCause()) {
            if (cause instanceof ExtractionValidationException validation) {
                return validation;
            }
        }
        return null;
    }

    @Bean
    CommandLineRunner verifyDatabase(Flyway flyway, JdbcTemplate jdbc,
                                     SyntheticIngestionService ingestion, JsonMapper json,
                                     LocalEventDispatcher dispatcher, OutboxService outbox,
                                     GreenhouseBatchService greenhouse,
                                     @Value("${GREENHOUSE_BOARDS:}") String boards,
                                     LeverBatchService lever,
                                     @Value("${LEVER_SITES:}") String leverSites,
                                     SearchPilotService searchPilot,
                                     SourceVerificationService verifier, SourceRegistryService registry,
                                     ProfileFileService profiles, EvaluationService evaluations,
                                     ExtractionPilotService extraction, ApplicationContext context) {
        return args -> {
            flyway.validate();
            Integer count = jdbc.queryForObject("SELECT COUNT(*) FROM agent_runs", Integer.class);
            LOGGER.info("Database ready; agent_runs rows: {}", count);
            executeMode(args, ingestion, json, dispatcher, outbox, greenhouse, boards, lever, leverSites,
                    searchPilot, verifier, registry, profiles, evaluations, extraction, context);
        };
    }

    private void executeMode(String[] args, SyntheticIngestionService ingestion, JsonMapper json,
                             LocalEventDispatcher dispatcher, OutboxService outbox,
                             GreenhouseBatchService greenhouse, String boards,
                             LeverBatchService lever, String leverSites, SearchPilotService searchPilot,
                             SourceVerificationService verifier, SourceRegistryService registry,
                             ProfileFileService profiles, EvaluationService evaluations,
                             ExtractionPilotService extraction, ApplicationContext context) throws IOException {
        String[] modes = Arrays.stream(args).filter(arg -> arg.startsWith("--mode=")).toArray(String[]::new);
        if (modes.length == 0) {
            return;
        }
        if (modes.length != 1) {
            throw new IllegalArgumentException("Unsupported batch mode");
        }
        switch (modes[0]) {
            case "--mode=synthetic" -> runSynthetic(args, ingestion, json);
            case "--mode=dispatch" -> runDispatch(args, dispatcher);
            case "--mode=replay-failed" -> runReplay(args, outbox);
            case "--mode=sqs-produce" -> new SqsBatchCommands(context).produce(args);
            case "--mode=sqs-consume" -> new SqsBatchCommands(context).consume(args);
            case "--mode=sqs-evaluate" -> new SqsBatchCommands(context).evaluate(args);
            case "--mode=sqs-evaluation-status" -> new SqsBatchCommands(context).evaluationStatus(args);
            case "--mode=sqs-status" -> new SqsBatchCommands(context).status(args);
            case "--mode=batch-pipeline" -> runBatchPipeline(args, context, profiles);
            case "--mode=scheduled-batch" -> runScheduledBatch(args, context, profiles);
            case "--mode=greenhouse" -> runGreenhouse(args, greenhouse, boards);
            case "--mode=lever" -> runLever(args, lever, leverSites);
            case "--mode=search-dry-run" -> runSearchDryRun(args, searchPilot);
            case "--mode=search-pilot" -> runSearchPilot(args, searchPilot);
            case "--mode=verify-source" -> runVerifySource(args, verifier);
            case "--mode=review-discovery" -> runReviewDiscovery(args, registry);
            case "--mode=verify-discovery" -> runVerifyDiscovery(args, verifier);
            case "--mode=review-sources" -> runReviewSources(args, registry);
            case "--mode=activate-source" -> runActivateSource(args, registry);
            case "--mode=import-active-sources" -> runImportActiveSources(args, registry);
            case "--mode=source-discovery-once" -> runSourceDiscoveryOnce(args, context, registry);
            case GMAIL_CUTOVER_MODE -> {
                requireOnlyOptions(args, GMAIL_CUTOVER_MODE);
                LOGGER.info("Gmail cutover: {}", context.getBean(GmailCutoverService.class).run());
            }
            case "--mode=linkedin-repair", "--mode=linkedin-geography-repair" -> runLinkedInRepair(args, context);
            case "--mode=linkedin-intake" -> runLinkedInIntake(args, context);
            case "--mode=linkedin-enrichment-budget" -> {
                requireOnlyOptions(args, "--mode=linkedin-enrichment-budget", "--confirm-budget-reviewed", "--confirm-paid-budget-reviewed");
                if (!Arrays.asList(args).contains("--confirm-budget-reviewed")) {
                    throw new IllegalArgumentException("Explicit provider accounting review is required");
                }
                var checkpoint=context.getBean(com.alexs.jobagent.source.service.LinkedInBudgetService.class)
                        .confirm(Arrays.asList(args).contains("--confirm-paid-budget-reviewed"));
                LOGGER.info("Owner-reviewed enrichment budget checkpoint recorded: {}",checkpoint);
            }
            case "--mode=linkedin-enrichment-once" -> {
                requireOnlyOptions(args, "--mode=linkedin-enrichment-once");
                var enrichment = context.getBean(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class);
                LOGGER.info("LinkedIn enrichment: {}", enrichment.runUntil(java.time.Instant.now().plusSeconds(150)));
            }
            case "--mode=linkedin-enrichment-resume-reviewed" -> {
                requireOnlyOptions(args, "--mode=linkedin-enrichment-resume-reviewed", "--confirm-account-reviewed");
                if (!java.util.Arrays.asList(args).contains("--confirm-account-reviewed")) {
                    throw new IllegalArgumentException("Explicit account review confirmation is required");
                }
                context.getBean(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class).resumeReviewedConfiguration();
                LOGGER.info("LinkedIn enrichment configuration gate reviewed; no collection submitted");
            }
            case "--mode=linkedin-enrichment-status" -> {
                requireOnlyOptions(args, "--mode=linkedin-enrichment-status");
                String ledger = context.getBean(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class).status();
                LOGGER.info("LinkedIn enrichment ledger: {}", ledger);
            }
            case "--mode=linkedin-enrichment-reconcile" -> {
                requireOnlyOptions(args, "--mode=linkedin-enrichment-reconcile", "--batch-id=", "--snapshot-id=");
                context.getBean(com.alexs.jobagent.source.service.LinkedInEnrichmentService.class).reconcile(
                        java.util.UUID.fromString(option(args, "--batch-id=")),
                        option(args, "--snapshot-id="));
                LOGGER.info("LinkedIn enrichment snapshot association verified; no new collection submitted");
            }
            case "--mode=himalayas-intake" -> runHimalayasIntake(args, context);
            case "--mode=himalayas-facts-backfill" -> {
                requireOnlyOptions(args, "--mode=himalayas-facts-backfill", "--after-id=", LIMIT_OPTION);
                var result = context.getBean(com.alexs.jobagent.source.service.HimalayasFactsService.class)
                        .backfill(optionalLong(args, "--after-id=", 0),
                                Math.toIntExact(optionalLong(args, LIMIT_OPTION, 100)));
                LOGGER.info("Himalayas facts backfill: examined={}, last_source_item_id={}, failed={}",
                        result.examined(), result.lastSourceItemId(), result.failed());
            }
            case "--mode=evaluation-input-refresh" -> {
                requireOnlyOptions(args, "--mode=evaluation-input-refresh", "--after-id=", LIMIT_OPTION);
                var refreshed = evaluations.refreshInputs(optionalLong(args, "--after-id=", 0),
                        Math.toIntExact(optionalLong(args, LIMIT_OPTION, 100)));
                LOGGER.info("Evaluation input refresh: examined={}, refreshed={}, unavailable={}, last_vacancy_id={}, more_available={}",
                        refreshed.examined(), refreshed.refreshed(), refreshed.unavailable(),
                        refreshed.lastVacancyId(), refreshed.moreAvailable());
            }
            case "--mode=evaluate-rules" -> {
                var options = StoredReassessmentCommand.parse(args);
                Instant deadline = options.deadlineSeconds() == null ? null
                        : context.getBean(StoredReassessmentCommand.DEADLINE_BEAN, Instant.class);
                StoredReassessmentCommand.run(options, context.getEnvironment(), profiles, evaluations, deadline);
            }
            case "--mode=shortlist" -> runShortlist(args, profiles, evaluations);
            case "--mode=evaluate-extraction" -> runEvaluateExtraction(args, profiles, evaluations);
            case "--mode=shortlist-extraction" -> runShortlistExtraction(args, profiles, evaluations);
            case "--mode=extract-plan" -> runExtractionPlan(args, extraction);
            case "--mode=extract-status" -> runExtractionStatus(args, extraction);
            case "--mode=extract-recover" -> runExtractionRecovery(args, extraction);
            case "--mode=extract-primary" -> runExtraction(args, extraction, false);
            case "--mode=extract-compare" -> runExtraction(args, extraction, true);
            default -> throw new IllegalArgumentException("Unsupported batch mode");
        }
    }

    private void runLinkedInRepair(String[] args, ApplicationContext context) {
        requireOnlyOptions(args, args[0]);
        String selected = context.getEnvironment().getProperty("JOBAGENT_LINKEDIN_REPAIR_IDS");
        if (selected == null || selected.length() > 650) {
            throw new IllegalArgumentException("Set a private LinkedIn repair sample");
        }
        var sample = Arrays.asList(selected.strip().split(",", -1));
        var service = context.getBean(LinkedInRepairService.class);
        var result = "--mode=linkedin-geography-repair".equals(args[0])
                ? service.repairGeography(sample) : service.repair(sample);
        LOGGER.info("LinkedIn repair: {}", result);
        if (result.reviewRequired() > 0) {
            throw new IllegalStateException("LinkedIn repair has messages requiring review");
        }
    }

    private void runHimalayasIntake(String[] args, ApplicationContext context) {
        requireOnlyOptions(args, "--mode=himalayas-intake");
        var result = context.getBean(HimalayasIntakeService.class).run();
        LOGGER.info("Himalayas intake: requests={}, fetched={}, distinct={}, role_relevant={}, created={}, updated={}, "
                        + "unchanged={}, failed_rows={}, failed_filters={}",
                result.requests(), result.fetched(), result.distinct(), result.roleRelevant(), result.created(),
                result.updated(), result.unchanged(), result.failed(), result.failedFilters());
        if (result.failed() > 0 || !result.failedFilters().isEmpty()) {
            throw new IllegalStateException("Himalayas intake completed with failures");
        }
    }

    private void runLinkedInIntake(String[] args, ApplicationContext context) {
        requireOnlyOptions(args, "--mode=linkedin-intake", "--max-messages=", "--after-date=", "--before-date=");
        long maximum = optionalLong(args, "--max-messages=", 10);
        if (maximum < 1 || maximum > 20) {
            throw new IllegalArgumentException("LinkedIn message limit must be between 1 and 20");
        }
        var result = context.getBean(LinkedInIntakeService.class).run((int) maximum,
                optionalDate(args, "--after-date="), optionalDate(args, "--before-date="));
        LOGGER.info("LinkedIn intake: messages={}, replayed={}, observed_cards={}, created={}, updated={}, review_required={}",
                result.messages(), result.replayed(), result.cards(), result.created(), result.updated(),
                result.reviewRequired());
        if (result.reviewRequired() > 0) {
            throw new IllegalStateException("LinkedIn intake has messages requiring review");
        }
    }

    private static LocalDate optionalDate(String[] args, String prefix) {
        List<String> values = Arrays.stream(args).filter(arg -> arg.startsWith(prefix)).toList();
        if (values.isEmpty()) {
            return null;
        }
        if (values.size() != 1) {
            throw new IllegalArgumentException("Invalid LinkedIn date window");
        }
        try {
            return LocalDate.parse(values.getFirst().substring(prefix.length()));
        } catch (java.time.format.DateTimeParseException invalid) {
            throw new IllegalArgumentException("Invalid LinkedIn date window");
        }
    }

    private void runExtractionPlan(String[] args, ExtractionPilotService extraction) {
        requireOnlyOptions(args, "--mode=extract-plan", VACANCY_ID_OPTION, COMPARISON_OPTION);
        long id = Long.parseLong(option(args, VACANCY_ID_OPTION));
        boolean comparison = comparisonOption(args);
        if (args.length != 3) {
            throw new IllegalArgumentException("Invalid extraction planning arguments");
        }
        var input = extraction.plan(id, comparison);
        LOGGER.info("Extraction plan: vacancy={}, source={}, revision={}, model={}, fields={}", id,
                input.sourceItemId(), input.revision(), comparison ? ExtractionPolicy.COMPARISON_MODEL
                        : ExtractionPolicy.PRIMARY_MODEL, input.sourceFields().keySet());
    }

    private void runExtractionStatus(String[] args, ExtractionPilotService extraction) {
        if (args.length != 1 && args.length != 3) {
            throw new IllegalArgumentException("Invalid extraction status arguments");
        }
        requireOnlyOptions(args, "--mode=extract-status", VACANCY_ID_OPTION, COMPARISON_OPTION);
        var budget = extraction.budget();
        LOGGER.info("Extraction pilot: accounted_micro_usd={}, observed_micro_usd={}, active_work={}, "
                + "halted_reason={}, attempts={}, primary_distinct={}, comparison_distinct={}, "
                + "claimed={}, succeeded={}, partial={}, failed={}, uncertain={}, expired_claims={}",
                budget.reservedMicroUsd(), budget.observedMicroUsd(), budget.activeWorkId(),
                budget.haltedReason(), budget.attempts(), budget.primaryDistinct(),
                budget.comparisonDistinct(), budget.claimed(), budget.succeeded(), budget.partial(), budget.failed(),
                budget.uncertain(), budget.expiredClaims());
        if (args.length == 3) {
            long id = Long.parseLong(option(args, VACANCY_ID_OPTION));
            boolean comparison = comparisonOption(args);
            var work = extraction.current(id, comparison);
            if (work == null) {
                LOGGER.info("Extraction work: vacancy={}, status=NOT_FOUND", id);
            } else {
                LOGGER.info("Extraction work: vacancy={}, work={}, status={}, source={}, revision={}, "
                                + "accepted={}, rejected={}, rejections={}",
                        id, work.workId(), work.status(), work.sourceItemId(), work.revision(),
                        work.acceptedCount(), work.rejectedCount(), work.rejections());
            }
        }
    }

    private void runExtractionRecovery(String[] args, ExtractionPilotService extraction) {
        requireOnlyOptions(args, "--mode=extract-recover", "--work-id=", "--confirm-no-inflight=",
                "--billing-reviewed=");
        if (args.length != 4) {
            throw new IllegalArgumentException("Invalid extraction recovery arguments");
        }
        long workId = Long.parseLong(option(args, "--work-id="));
        extraction.recoverGlobalClaim(workId, "yes".equals(option(args, "--confirm-no-inflight=")),
                "yes".equals(option(args, "--billing-reviewed=")));
        LOGGER.info("Extraction global claim recovered for work={}; reservation retained", workId);
    }

    void runExtraction(String[] args, ExtractionPilotService extraction, boolean comparison) {
        String mode = comparison ? "--mode=extract-compare" : "--mode=extract-primary";
        requireOnlyOptions(args, mode, VACANCY_ID_OPTION, "--live-confirm=", "--pricing-reviewed-on=",
                "--replay-uncertain=");
        if (args.length < 4 || args.length > 5) {
            throw new IllegalArgumentException("Invalid live extraction arguments");
        }
        boolean live = "yes".equals(option(args, "--live-confirm="));
        boolean replay = Arrays.stream(args).anyMatch("--replay-uncertain=yes"::equals);
        var result = extraction.extract(Long.parseLong(option(args, VACANCY_ID_OPTION)), comparison,
                replay, live, option(args, "--pricing-reviewed-on="));
        LOGGER.info("Extraction: work={}, status={}, model={}, source={}, revision={}, reused={}, "
                        + "accepted={}, rejected={}, rejections={}",
                result.workId(), result.status(), result.model(), result.sourceItemId(), result.revision(),
                result.reused(), result.acceptedCount(), result.rejectedCount(), result.rejections());
        if ("PARTIAL".equals(result.status())) {
            throw new PartialExtractionException();
        }
        if ("FAILED".equals(result.status())) {
            throw new IllegalStateException("Extraction has no validated claims");
        }
    }

    private boolean comparisonOption(String[] args) {
        String value = option(args, COMPARISON_OPTION);
        if (!"true".equals(value) && !"false".equals(value)) {
            throw new IllegalArgumentException("Comparison option must be true or false");
        }
        return Boolean.parseBoolean(value);
    }

    private void runVerifySource(String[] args, SourceVerificationService verifier) {
        List<String> urls = Arrays.stream(args).filter(arg -> arg.startsWith("--candidate-url="))
                .map(arg -> arg.substring("--candidate-url=".length())).toList();
        if (urls.isEmpty() || urls.size() > SourceVerificationService.MAX_CANDIDATES
                || args.length != urls.size() + 5) {
            throw new IllegalArgumentException("Verification requires one to five candidates and four metadata arguments");
        }
        String origin = option(args, "--origin=");
        String domain = option(args, "--official-domain=");
        String page = option(args, "--official-page-url=");
        String name = option(args, "--employer-name=");
        var candidates = urls.stream().map(url -> new SourceCandidateDTO(url, origin, domain, page, name)).toList();
        var results = verifier.verify(candidates);
        results.forEach(result -> LOGGER.info("Source verification: outcome={}, reason={}, identity={}, requests={}, evidence={}",
                result.outcome(), result.reason(), result.identity(), result.requests(), result.evidenceHash()));
        if (results.stream().anyMatch(result -> !"VERIFIED".equals(result.outcome()))) {
            throw new IllegalStateException("Source verification requires review or retry");
        }
    }

    private void runReviewDiscovery(String[] args, SourceRegistryService registry) {
        requireOnlyOptions(args, "--mode=review-discovery", "--after-id=");
        if (args.length > 2) {
            throw new IllegalArgumentException("Unsupported discovery review arguments");
        }
        long afterId = args.length == 2 ? Long.parseLong(option(args, "--after-id=")) : 0;
        var page = registry.discoveryCandidates(afterId);
        page.forEach(candidate -> {
            URI url = URI.create(candidate.candidateUrl());
            LOGGER.info("Discovery candidate: id={}, host={}, outcome={}, reason={}, identity={}, first_seen={}, last_seen={}",
                    candidate.id(), url.getHost(), candidate.verificationOutcome(),
                    candidate.verificationReason(), candidate.identity(), candidate.firstSeenAt(),
                    candidate.lastSeenAt());
        });
        if (!page.isEmpty()) {
            LOGGER.info("Discovery review cursor: after_id={}", page.getLast().id());
        }
    }

    private void runVerifyDiscovery(String[] args, SourceVerificationService verifier) {
        requireOnlyOptions(args, "--mode=verify-discovery", "--candidate-id=", "--origin=",
                "--official-domain=", "--official-page-url=", "--employer-name=");
        if (args.length != 6) {
            throw new IllegalArgumentException("Discovery verification requires candidate ID and official-page evidence");
        }
        long id = Long.parseLong(option(args, "--candidate-id="));
        var result = verifier.verifyStored(id, option(args, "--origin="),
                option(args, "--official-domain="), option(args, "--official-page-url="),
                option(args, "--employer-name="));
        LOGGER.info("Discovery verification: candidate_id={}, outcome={}, reason={}, identity={}, requests={}, evidence={}",
                id, result.outcome(), result.reason(), result.identity(), result.requests(), result.evidenceHash());
        if (!"VERIFIED".equals(result.outcome())) {
            throw new IllegalStateException("Discovery candidate requires review or retry");
        }
    }

    private void runReviewSources(String[] args, SourceRegistryService registry) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported review arguments");
        }
        registry.sources().forEach(source -> LOGGER.info(
                "Registry source: id={}, platform={}, region={}, source_id={}, employer_domain={}, status={}, active={}, verified_at={}",
                source.id(), source.platform(), source.region(), source.sourceId(), source.employerDomain(),
                source.status(), source.active(), source.verifiedAt()));
        registry.attempts().forEach(attempt -> LOGGER.info(
                "Verification evidence: observed_at={}, origin={}, outcome={}, reason={}, identity={}, requests={}, evidence={}",
                attempt.observedAt(), attempt.origin(), attempt.outcome(), attempt.reason(), attempt.identity(),
                attempt.requests(), attempt.evidenceHash()));
    }

    private void runActivateSource(String[] args, SourceRegistryService registry) {
        if (args.length != 2 || !args[1].startsWith("--source-id=")) {
            throw new IllegalArgumentException("A source ID is required");
        }
        long id = Long.parseLong(args[1].substring("--source-id=".length()));
        if (!registry.activate(id)) {
            throw new IllegalStateException("Source is not eligible for activation");
        }
        LOGGER.info("Source activated: id={}", id);
    }

    private void runImportActiveSources(String[] args, SourceRegistryService registry) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported import arguments");
        }
        var result = registry.importActive();
        LOGGER.info("Active source import: sources={}, created={}, updated={}, unchanged={}, failures={}",
                result.sources(), result.created(), result.updated(), result.unchanged(), result.failures());
        if (result.failures() > 0) {
            throw new IllegalStateException("Active source import had failures");
        }
    }

    private void runSourceDiscoveryOnce(String[] args, ApplicationContext context,
                                        SourceRegistryService registry) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported discovery arguments");
        }
        var discovery = context.getBean(SourceDiscoveryService.class).run();
        if (!discovery.enabled()) {
            throw new IllegalStateException("Source discovery is disabled");
        }
        var imported = registry.importActive();
        LOGGER.info("One-off source coverage: attempts={}, leads={}, confirmed={}, activated={}, "
                        + "review={}, retryable={}, sources={}, listings_created={}, listings_updated={}, "
                        + "failures={}, monthly_limit={}",
                discovery.attempts(), discovery.leads(), discovery.confirmed(), discovery.activated(),
                discovery.review(), discovery.retryable(), imported.sources(), imported.created(),
                imported.updated(), discovery.failures() + imported.failures(), discovery.monthlyLimitReached());
        if (discovery.failures() + imported.failures() > 0) {
            throw new IllegalStateException("One-off source coverage had failures");
        }
    }

    void runBatchPipeline(String[] args, ApplicationContext context, ProfileFileService profiles) {
        requireOnlyOptions(args, "--mode=batch-pipeline", "--max-events=", "--duration-seconds=",
                "--shortlist-limit=");
        if (args.length != 4) {
            throw new IllegalArgumentException("Batch pipeline requires explicit bounds");
        }
        int events = Math.toIntExact(Long.parseLong(option(args, "--max-events=")));
        long seconds = Long.parseLong(option(args, "--duration-seconds="));
        int reportLimit = Math.toIntExact(Long.parseLong(option(args, "--shortlist-limit=")));
        var profile = profiles.loadJson(context.getEnvironment().getProperty("JOBAGENT_EVALUATION_PROFILE_JSON"));
        var result = context.getBean(BatchPipelineService.class).run(profile, events,
                Duration.ofSeconds(seconds), reportLimit);
        LOGGER.info("Batch pipeline: outcome={}, sources={}, created={}, updated={}, unchanged={}, "
                        + "published={}, evaluated={}, duplicates={}, stale={}, failed={}, "
                        + "outbox_ready={}, outbox_future={}, outbox_active={}, outbox_expired={}, outbox_failed={}, "
                        + "sqs_visible={}, sqs_in_flight={}, sqs_delayed={}, suitable={}, needs_review={}",
                result.outcome(), result.imported().sources(), result.imported().created(),
                result.imported().updated(), result.imported().unchanged(), result.published(),
                result.evaluated(), result.duplicates(), result.stale(), result.failed(),
                result.outbox().ready(), result.outbox().futureRetries(), result.outbox().activeClaims(),
                result.outbox().expiredClaims(), result.outbox().terminalFailures(), result.queue().visible(),
                result.queue().inFlight(), result.queue().delayed(), result.shortlist().suitable().size(),
                result.shortlist().needsReview().size());
        result.shortlist().suitable().forEach(item -> logEvaluation("SUITABLE", item));
        result.shortlist().needsReview().forEach(item -> logEvaluation("NEEDS_REVIEW", item));
        if ("FAILED".equals(result.outcome()) || "TIME_LIMIT".equals(result.outcome())) {
            throw new IllegalStateException("Batch pipeline stopped with failures or time limit");
        }
    }

    private void runScheduledBatch(String[] args, ApplicationContext context, ProfileFileService profiles) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Scheduled batch takes no command options");
        }
        var de = profiles.loadJson(context.getEnvironment().getProperty("JOBAGENT_SCHEDULED_DE_PROFILE_JSON"));
        var at = profiles.loadJson(context.getEnvironment().getProperty("JOBAGENT_SCHEDULED_AT_PROFILE_JSON"));
        context.getBean(ScheduledBatchService.class).run(List.of(de, at));
    }

    private void runEvaluateExtraction(String[] args, ProfileFileService profiles, EvaluationService evaluations) {
        runEvaluation(args, profiles, evaluations, "--mode=evaluate-extraction",
                ExtractionAwareEvaluationPolicy.VERSION);
    }

    private void runEvaluation(String[] args, ProfileFileService profiles, EvaluationService evaluations,
                               String mode, String version) {
        if (args.length < 2 || args.length > 4) {
            throw new IllegalArgumentException("Evaluation requires a profile file and optional cursor/limit");
        }
        requireOnlyOptions(args, mode, PROFILE_FILE_OPTION, "--after-id=", LIMIT_OPTION);
        var profile = profiles.load(option(args, PROFILE_FILE_OPTION));
        long after = optionalLong(args, "--after-id=", 0);
        int limit = Math.toIntExact(optionalLong(args, LIMIT_OPTION, 100));
        var result = evaluations.evaluate(profile, after, limit, version);
        LOGGER.info("Evaluation: policy={}, examined={}, created={}, already_current={}, last_vacancy_id={}, more_available={}",
                version,
                result.examined(), result.created(), result.alreadyCurrent(), result.lastVacancyId(),
                result.moreAvailable());
    }

    private void runShortlist(String[] args, ProfileFileService profiles, EvaluationService evaluations) {
        runShortlistMode(args, profiles, evaluations, "--mode=shortlist", RuleEvaluationPolicy.VERSION);
    }

    private void runShortlistExtraction(String[] args, ProfileFileService profiles, EvaluationService evaluations) {
        runShortlistMode(args, profiles, evaluations, "--mode=shortlist-extraction",
                ExtractionAwareEvaluationPolicy.VERSION);
    }

    private void runShortlistMode(String[] args, ProfileFileService profiles, EvaluationService evaluations,
                                  String mode, String version) {
        if (args.length < 2 || args.length > 3) {
            throw new IllegalArgumentException("Shortlist requires a profile file and optional limit");
        }
        requireOnlyOptions(args, mode, PROFILE_FILE_OPTION, LIMIT_OPTION);
        var profile = profiles.load(option(args, PROFILE_FILE_OPTION));
        int limit = Math.toIntExact(optionalLong(args, LIMIT_OPTION, 20));
        var report = evaluations.shortlist(profile, limit, version);
        LOGGER.info("Shortlist: policy={}, suitable={}, needs_review={}", version,
                report.suitable().size(), report.needsReview().size());
        report.suitable().forEach(item -> logEvaluation("SUITABLE", item));
        report.needsReview().forEach(item -> logEvaluation("NEEDS_REVIEW", item));
    }

    private void logEvaluation(String group, VacancyEvaluationDTO item) {
        if (LOGGER.isInfoEnabled()) {
            String sourceLinks = "";
            if (item.sourceAttribution() != null) {
                sourceLinks = ", source=" + item.sourceAttribution();
                if (item.applicationLink() != null) {
                    sourceLinks += ", apply_url=" + item.applicationLink();
                }
            }
            LOGGER.info("{} vacancy: id={}, title={}, rank={}, role={}, url={}{}, extraction={}, work={}, rejected={}, reasons={}, unknowns={}, evidence={}",
                    group, item.vacancyId(), safeSourceUrl(item.title()), item.preferenceRank(), item.roleClassification(),
                    safeSourceUrl(item.originalUrl()), sourceLinks, item.extractionStatus(), item.extractionWorkId(),
                    item.rejectedCount(),
                    item.reasons(), item.unknowns(), item.evidence());
        }
    }

    private static String safeSourceUrl(String url) {
        String oneLine = url.replaceAll("[\\p{Cntrl}]", " ");
        return oneLine.substring(0, Math.min(oneLine.length(), 500));
    }

    private long optionalLong(String[] args, String prefix, long fallback) {
        List<String> values = Arrays.stream(args).filter(arg -> arg.startsWith(prefix)).toList();
        if (values.isEmpty()) {
            return fallback;
        }
        if (values.size() != 1) {
            throw new IllegalArgumentException("Invalid batch arguments");
        }
        return Long.parseLong(values.getFirst().substring(prefix.length()));
    }

    private void requireOnlyOptions(String[] args, String mode, String... prefixes) {
        for (String argument : args) {
            if (mode.equals(argument)) {
                continue;
            }
            if (Arrays.stream(prefixes).noneMatch(argument::startsWith)) {
                throw new IllegalArgumentException("Unsupported evaluation arguments");
            }
        }
    }

    private String option(String[] args, String prefix) {
        List<String> values = Arrays.stream(args).filter(arg -> arg.startsWith(prefix)).toList();
        if (values.size() != 1) {
            throw new IllegalArgumentException("Invalid verification arguments");
        }
        return values.getFirst().substring(prefix.length());
    }

    private void runSearchDryRun(String[] args, SearchPilotService pilot) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported search arguments");
        }
        LOGGER.info("Search query set: version={}, count={}", SearchPilotService.QUERY_VERSION,
                pilot.plannedQueries().size());
        pilot.plannedQueries().forEach(query -> LOGGER.info("Planned search: {}", query.query()));
    }

    private void runSearchPilot(String[] args, SearchPilotService pilot) {
        if (args.length != 1 || System.getenv("TAVILY_API_KEY") == null
                || System.getenv("TAVILY_API_KEY").isBlank()) {
            throw new IllegalArgumentException("Search pilot requires local TAVILY_API_KEY");
        }
        SearchPilotResultDTO result;
        try {
            result = pilot.run();
        } catch (IllegalStateException exhausted) {
            if (exhausted.getMessage() != null && exhausted.getMessage().startsWith("Search pilot budget exhausted")) {
                LOGGER.error("Search pilot budget exhausted; no further request sent");
            }
            throw exhausted;
        }
        LOGGER.info("Search pilot: queries={}, outbound_attempts={}, remaining_budget={}, unverified_candidates={}, failures={}, cancelled={}",
                result.queries(), result.attempts(), result.remaining(), result.unverifiedUrls().size(),
                result.failures(), result.cancelled());
        result.unverifiedUrls().forEach(url -> LOGGER.info("UNVERIFIED candidate URL: {}", url));
        if (result.failures() > 0) {
            throw new IllegalStateException("Search pilot had failed queries");
        }
    }

    private void runLever(String[] args, LeverBatchService lever, String sites) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported lever arguments");
        }
        LeverBatchResultDTO result = lever.run(sites);
        if (result.failed() > 0 || result.rejected() > 0) {
            throw new IllegalStateException("Lever invocation had failed or rejected work");
        }
    }

    private void runGreenhouse(String[] args, GreenhouseBatchService greenhouse, String boards) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported greenhouse arguments");
        }
        GreenhouseBatchResultDTO result = greenhouse.run(boards);
        if (result.failed() > 0 || result.rejected() > 0) {
            throw new IllegalStateException("Greenhouse invocation had failed or rejected work");
        }
    }

    private void runDispatch(String[] args, LocalEventDispatcher dispatcher) {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported dispatch arguments");
        }
        DispatchResultDTO result = dispatcher.dispatch(20);
        LOGGER.info("Dispatch invocation: completed={}, deferred={}, failed={}",
                result.completed(), result.deferred(), result.failed());
        LOGGER.info("Backlog snapshot: ready={}, future_retries={}, active_claims={}, expired_claims={}, terminal_failures={}",
                result.backlog().ready(), result.backlog().futureRetries(), result.backlog().activeClaims(),
                result.backlog().expiredClaims(), result.backlog().terminalFailures());
        if (result.failed() > 0) {
            throw new IllegalStateException("Dispatch has failed events");
        }
    }

    private void runReplay(String[] args, OutboxService outbox) {
        if (args.length != 2 || !args[1].startsWith(EVENT_ID_OPTION)) {
            throw new IllegalArgumentException("A failed event ID is required");
        }
        UUID eventId = UUID.fromString(args[1].substring(EVENT_ID_OPTION.length()));
        if (!outbox.replayFailed(eventId)) {
            throw new IllegalStateException("Event is not in FAILED state");
        }
        LOGGER.info("Failed event queued for replay: event_id={}", eventId);
    }

    private void runSynthetic(String[] args, SyntheticIngestionService ingestion, JsonMapper json) throws IOException {
        if (args.length != 1) {
            throw new IllegalArgumentException("Unsupported batch mode");
        }
        try (InputStream fixture = JobAgentApplication.class.getResourceAsStream("/synthetic/source-item.json")) {
            if (fixture == null) {
                throw new IllegalStateException("Synthetic fixture is unavailable");
            }
            SyntheticInputDTO input = json.readValue(fixture, SyntheticInputDTO.class);
            IngestionResultDTO result = ingestion.ingest(input);
            LOGGER.info("Synthetic ingestion complete: run_id={}, source_created={}, vacancy_created={}",
                    result.runId(), result.sourceCreated(), result.vacancyCreated());
        }
    }
}
