package com.alexs.jobagent.batch.command;

import com.alexs.jobagent.evaluation.service.EvaluationService;
import com.alexs.jobagent.evaluation.service.ProfileFileService;
import com.alexs.jobagent.evaluation.service.RuleEvaluationPolicy;
import java.time.Instant;
import java.util.HashMap;
import java.util.Map;
import java.util.Set;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.core.env.Environment;

/** Inbound adapter only: private profile selection and bounded stored evaluation. */
public final class StoredReassessmentCommand {
    public static final String MODE = "--mode=evaluate-rules";
    public static final String DEADLINE_BEAN = "storedReassessmentDeadline";
    private static final Logger LOGGER = LoggerFactory.getLogger(StoredReassessmentCommand.class);
    private static final Set<String> OPTIONS = Set.of("--profile-file", "--configured-profile", "--after-id",
            "--limit", "--deadline-seconds", "--expected-profile-version", "--expected-criteria-hash");

    private StoredReassessmentCommand() { }

    public record OptionsDTO(String file, String configuredProfile, long afterId, int limit,
                             Integer deadlineSeconds, String expectedVersion, String expectedCriteria) { }

    /** Called before Spring startup too; never reads profiles or touches the database. */
    public static OptionsDTO parse(String[] args) {
        Map<String, String> values = new HashMap<>();
        int modes = 0;
        for (String arg : args) {
            if (MODE.equals(arg)) {
                modes++;
            } else {
                int split = arg.indexOf('=');
                if (split < 1 || split == arg.length() - 1 || !OPTIONS.contains(arg.substring(0, split))
                        || values.putIfAbsent(arg.substring(0, split), arg.substring(split + 1)) != null) {
                    throw invalid();
                }
            }
        }
        String file = values.get("--profile-file");
        String configured = values.get("--configured-profile");
        if (modes != 1 || (file == null) == (configured == null)
                || configured != null && !Set.of("alex-de", "alex-at").contains(configured)) {
            throw invalid();
        }
        if (configured != null && !values.keySet().containsAll(Set.of("--after-id", "--limit", "--deadline-seconds"))) {
            throw invalid();
        }
        long after = number(values.getOrDefault("--after-id", "0"), 0, Long.MAX_VALUE);
        int limit = (int) number(values.getOrDefault("--limit", "100"), 1, 500);
        Integer seconds = values.containsKey("--deadline-seconds")
                ? (int) number(values.get("--deadline-seconds"), 60, 600) : null;
        String version = values.get("--expected-profile-version");
        String criteria = values.get("--expected-criteria-hash");
        if ((version == null) != (criteria == null) || version != null && (configured == null
                || !version.matches("[A-Za-z0-9][A-Za-z0-9._-]{0,39}") || !criteria.matches("[0-9a-f]{64}"))) {
            throw invalid();
        }
        return new OptionsDTO(file, configured, after, limit, seconds, version, criteria);
    }

    private static long number(String value, long minimum, long maximum) {
        try {
            if (!value.matches("[0-9]{1,19}")) {
                throw invalid();
            }
            long parsed = Long.parseLong(value);
            if (parsed < minimum || parsed > maximum) {
                throw invalid();
            }
            return parsed;
        } catch (NumberFormatException invalid) {
            throw invalid();
        }
    }

    private static IllegalArgumentException invalid() {
        return new IllegalArgumentException("Invalid stored reassessment arguments");
    }

    public static void run(OptionsDTO options, Environment environment, ProfileFileService profiles,
                           EvaluationService evaluations, Instant deadline) {
        var profile = options.configuredProfile() == null ? profiles.load(options.file())
                : profiles.loadJson(environment.getProperty("alex-de".equals(options.configuredProfile())
                    ? "JOBAGENT_SCHEDULED_DE_PROFILE_JSON" : "JOBAGENT_SCHEDULED_AT_PROFILE_JSON"));
        if (options.configuredProfile() != null) {
            String country = "alex-de".equals(options.configuredProfile()) ? "DE" : "AT";
            if (!options.configuredProfile().equals(profile.profile().profileId())
                    || !country.equals(profile.profile().workCountry())
                    || options.expectedVersion() != null && (!options.expectedVersion().equals(profile.profile().version())
                        || !options.expectedCriteria().equals(profile.criteriaHash()))) {
                throw new IllegalArgumentException("Configured profile identity does not match reviewed reassessment");
            }
        }
        if (options.deadlineSeconds() != null && deadline == null) {
            throw new IllegalStateException("Stored reassessment startup deadline is unavailable");
        }
        var result = deadline == null
                ? evaluations.evaluate(profile, options.afterId(), options.limit(), RuleEvaluationPolicy.VERSION)
                : evaluations.evaluateBounded(profile, options.afterId(), options.limit(), RuleEvaluationPolicy.VERSION, deadline);
        if (options.configuredProfile() == null) {
            LOGGER.info("Evaluation: policy={}, examined={}, created={}, already_current={}, last_vacancy_id={}, more_available={}",
                    RuleEvaluationPolicy.VERSION, result.examined(), result.created(), result.alreadyCurrent(),
                    result.lastVacancyId(), result.moreAvailable());
        } else {
            LOGGER.info("Stored reassessment: profile={}, version={}, criteria={}, after_id={}, limit={}, deadline_seconds={}, "
                    + "examined={}, created={}, already_current={}, last_vacancy_id={}, more_available={}",
                    profile.profile().profileId(), profile.profile().version(), profile.criteriaHash(), options.afterId(),
                    options.limit(), options.deadlineSeconds(), result.examined(), result.created(), result.alreadyCurrent(),
                    result.lastVacancyId(), result.moreAvailable());
        }
    }
}
