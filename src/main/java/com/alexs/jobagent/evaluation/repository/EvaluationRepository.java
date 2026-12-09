package com.alexs.jobagent.evaluation.repository;

import com.alexs.jobagent.evaluation.dto.LoadedProfileDTO;
import com.alexs.jobagent.evaluation.dto.VacancyEvaluationDTO;
import com.alexs.jobagent.evaluation.dto.EvaluationStatusDTO;
import com.alexs.jobagent.evaluation.dto.SelectedExtractionDTO;
import java.util.Arrays;
import java.util.List;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class EvaluationRepository {
    private final JdbcTemplate jdbc;
    private final JsonMapper json;

    public EvaluationRepository(JdbcTemplate jdbc, JsonMapper json) {
        this.jdbc = jdbc;
        this.json = json;
    }

    /** Called only while the service holds the vacancy lock, using Java's actual evaluation revision. */
    public void recordInput(long vacancyId, long sourceItemId, String revision, String originalUrl,
                            String applicationUrl, java.time.Instant expiresAt) {
        jdbc.update("INSERT INTO vacancy_evaluation_inputs(vacancy_id, source_item_id, input_fingerprint, "
                        + "original_url, application_url, expires_at) VALUES (?, ?, ?, ?, ?, ?) "
                        + "ON CONFLICT (vacancy_id) DO UPDATE SET source_item_id = EXCLUDED.source_item_id, "
                        + "input_fingerprint = EXCLUDED.input_fingerprint, original_url = EXCLUDED.original_url, "
                        + "application_url = EXCLUDED.application_url, expires_at = EXCLUDED.expires_at, refreshed_at = now()",
                vacancyId, sourceItemId, revision, originalUrl, applicationUrl,
                expiresAt == null ? null : java.sql.Timestamp.from(expiresAt));
    }

    /** Historical rows are never reassessed by the corrected intake after activation. */
    public boolean skipHistorical(long vacancyId, String namespace) {
        return Boolean.TRUE.equals(jdbc.queryForObject("SELECT (EXISTS(SELECT FROM public.telegram_intake_boundary) "
                + "OR ? = 'himalayas') AND NOT public.telegram_new_arrival(?)", Boolean.class, namespace, vacancyId));
    }

    public void registerProfile(LoadedProfileDTO loaded) {
        jdbc.update("INSERT INTO evaluation_profiles(profile_id, profile_version, criteria_hash) "
                        + "VALUES (?, ?, ?) ON CONFLICT (profile_id, profile_version) DO NOTHING",
                loaded.profile().profileId(), loaded.profile().version(), loaded.criteriaHash());
        requireProfile(loaded);
    }

    public void requireProfile(LoadedProfileDTO loaded) {
        List<String> stored = jdbc.queryForList("SELECT criteria_hash FROM evaluation_profiles WHERE profile_id = ? "
                        + "AND profile_version = ?", String.class,
                loaded.profile().profileId(), loaded.profile().version());
        if (!stored.isEmpty() && !stored.getFirst().equals(loaded.criteriaHash())) {
            throw new IllegalArgumentException("Profile version has different criteria; use a new version");
        }
    }

    public void requireRegisteredProfile(LoadedProfileDTO loaded) {
        requireProfile(loaded);
        Integer count = jdbc.queryForObject("SELECT count(*) FROM evaluation_profiles WHERE profile_id = ? "
                        + "AND profile_version = ? AND criteria_hash = ?", Integer.class,
                loaded.profile().profileId(), loaded.profile().version(), loaded.criteriaHash());
        if (count == null || count == 0) {
            throw new IllegalArgumentException("Profile version has not been evaluated");
        }
    }

    public boolean insert(VacancyEvaluationDTO result, LoadedProfileDTO profile, String policyVersion,
                          SelectedExtractionDTO extraction) {
        Object details = extraction == null ? "{}" : json.writeValueAsString(java.util.Map.of(
                "model", extraction.model(), "promptVersion", extraction.promptVersion(),
                "schemaVersion", extraction.schemaVersion(), "policyVersion", extraction.policyVersion(),
                "rejections", extraction.rejections(), "rejectedCount", extraction.rejectedCount()));
        return jdbc.update("INSERT INTO vacancy_evaluations(vacancy_id, source_item_id, vacancy_revision, profile_id, "
                        + "profile_version, criteria_hash, policy_version, decision, preference_rank, "
                        + "role_classification, reasons, unknowns, evidence, original_url, extraction_work_id, "
                        + "extraction_basis, extraction_details) "
                        + "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?::jsonb, ?::jsonb, "
                        + "?::jsonb, ?, ?, ?, ?::jsonb) ON CONFLICT ON CONSTRAINT vacancy_evaluation_identity DO NOTHING",
                result.vacancyId(), result.sourceItemId(), result.vacancyRevision(), profile.profile().profileId(),
                profile.profile().version(), profile.criteriaHash(), policyVersion, result.decision(),
                result.preferenceRank(), result.roleClassification(), json.writeValueAsString(result.reasons()),
                json.writeValueAsString(result.unknowns()), json.writeValueAsString(result.evidence()),
                result.originalUrl(), result.extractionWorkId(), result.extractionStatus(), details) == 1;
    }

    public boolean insert(VacancyEvaluationDTO result, LoadedProfileDTO profile, String policyVersion) {
        return insert(result, profile, policyVersion, null);
    }

    public void recordCountryEvidence(long vacancyId, String revision, LoadedProfileDTO profile,
                                      String policyVersion, Long extractionWorkId, String extractionBasis,
                                      String countryPolicy, String status, String evidence) {
        int updated = jdbc.update("UPDATE vacancy_evaluations SET country_evidence_policy = ?, "
                        + "country_eligibility = ?, country_evidence = ? WHERE vacancy_id = ? "
                        + "AND vacancy_revision = ? AND profile_id = ? AND profile_version = ? "
                        + "AND criteria_hash = ? AND policy_version = ? "
                        + "AND extraction_work_id IS NOT DISTINCT FROM ? AND extraction_basis = ?",
                countryPolicy, status, evidence, vacancyId, revision, profile.profile().profileId(),
                profile.profile().version(), profile.criteriaHash(), policyVersion,
                extractionWorkId, extractionBasis);
        if (updated != 1) {
            throw new IllegalStateException("Country evidence has no evaluation identity");
        }
    }

    public boolean countryConfirmed(VacancyEvaluationDTO current, LoadedProfileDTO profile,
                                    String policyVersion) {
        Integer count = jdbc.queryForObject("SELECT count(*) FROM vacancy_evaluations ev WHERE vacancy_id = ? "
                        + "AND vacancy_revision = ? AND profile_id = ? AND profile_version = ? "
                        + "AND criteria_hash = ? AND policy_version = CASE WHEN ? = 'rules-v3' "
                        + "AND (SELECT source_namespace FROM vacancies WHERE id = vacancy_id) = 'linkedin' "
                        + "THEN (SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=ev.source_item_id) WHEN ? = 'rules-v3' "
                        + "AND (SELECT source_namespace FROM vacancies WHERE id = vacancy_id) = 'himalayas' "
                        + "THEN 'rules-himalayas-facts-v1' ELSE ? END "
                        + "AND extraction_work_id IS NOT DISTINCT FROM ? AND extraction_basis = ? "
                        + "AND country_evidence_policy = CASE WHEN (SELECT source_namespace FROM vacancies WHERE id = vacancy_id) "
                        + "= 'linkedin' THEN 'country-linkedin-v1' WHEN (SELECT source_namespace FROM vacancies WHERE id = vacancy_id) "
                        + "= 'himalayas' THEN 'country-himalayas-facts-v1' ELSE 'country-v1' END AND country_eligibility = 'CONFIRMED'",
                Integer.class, current.vacancyId(), current.vacancyRevision(), profile.profile().profileId(),
                profile.profile().version(), profile.criteriaHash(), policyVersion, policyVersion, policyVersion,
                current.extractionWorkId(), current.extractionStatus());
        return count != null && count == 1;
    }

    public long idFor(long vacancyId, String revision, LoadedProfileDTO profile, String policyVersion) {
        Long id = jdbc.queryForObject("SELECT id FROM vacancy_evaluations WHERE vacancy_id = ? "
                        + "AND vacancy_revision = ? AND profile_id = ? AND profile_version = ? "
                        + "AND criteria_hash = ? AND policy_version = ? AND extraction_work_id IS NULL "
                        + "AND extraction_basis = 'NONE'", Long.class, vacancyId, revision,
                profile.profile().profileId(), profile.profile().version(), profile.criteriaHash(), policyVersion);
        if (id == null) {
            throw new IllegalStateException("Committed evaluation identity is missing");
        }
        return id;
    }

    public EvaluationStatusDTO status(long id) {
        return jdbc.query("SELECT id, vacancy_id, source_item_id, vacancy_revision, profile_id, profile_version, "
                        + "criteria_hash, policy_version, decision, reasons::text, unknowns::text, evidence::text "
                        + "FROM vacancy_evaluations WHERE id = ?",
                rs -> rs.next() ? new EvaluationStatusDTO(rs.getLong(1), rs.getLong(2), rs.getLong(3),
                        rs.getString(4), rs.getString(5), rs.getString(6), rs.getString(7), rs.getString(8),
                        rs.getString(9), strings(rs.getString(10)), strings(rs.getString(11)),
                        strings(rs.getString(12))) : null, id);
    }

    public VacancyEvaluationDTO current(long vacancyId, String revision, LoadedProfileDTO profile,
                                        String policyVersion, Long extractionWorkId, String extractionStatus) {
        return jdbc.query("SELECT e.vacancy_id, e.source_item_id, e.vacancy_revision, e.decision, e.preference_rank, "
                        + "e.role_classification, e.reasons::text, "
                        + "e.unknowns::text, e.evidence::text, e.original_url, e.extraction_work_id, e.extraction_basis, "
                        + "COALESCE((e.extraction_details->>'rejectedCount')::integer, 0), v.title "
                        + "FROM vacancy_evaluations e JOIN vacancies v ON v.id = e.vacancy_id "
                        + "WHERE e.vacancy_id = ? AND e.vacancy_revision = ? AND e.profile_id = ? "
                        + "AND e.profile_version = ? AND e.criteria_hash = ? AND e.policy_version = ? "
                        + "AND e.extraction_work_id IS NOT DISTINCT FROM ? AND e.extraction_basis = ?",
                rs -> rs.next() ? new VacancyEvaluationDTO(rs.getLong(1), rs.getLong(2), rs.getString(3),
                        rs.getString(4), rs.getInt(5), rs.getString(6), strings(rs.getString(7)),
                        strings(rs.getString(8)), strings(rs.getString(9)), rs.getString(10),
                        rs.getObject(11, Long.class), rs.getString(12), rs.getInt(13), rs.getString(14)) : null,
                vacancyId, revision, profile.profile().profileId(), profile.profile().version(),
                profile.criteriaHash(), policyVersion, extractionWorkId, extractionStatus);
    }

    public VacancyEvaluationDTO current(long vacancyId, String revision, LoadedProfileDTO profile,
                                        String policyVersion) {
        return current(vacancyId, revision, profile, policyVersion, null, "NONE");
    }

    private List<String> strings(String value) {
        return Arrays.asList(json.readValue(value, String[].class));
    }
}
