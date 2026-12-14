package com.alexs.jobagent.skills.command;

import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.repository.SkillComparisonRepository;
import com.alexs.jobagent.skills.repository.SkillEvidenceRepository;
import com.alexs.jobagent.skills.scoring.SkillMatchPolicy;
import com.alexs.jobagent.skills.service.SkillScoreRefresh;
import com.alexs.jobagent.skills.service.SkillsRefreshService;
import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import java.nio.file.*;
import java.time.*;
import java.util.*;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.jdbc.datasource.DataSourceTransactionManager;
import tools.jackson.databind.json.JsonMapper;

/** Explicit operator adapter. No Boot startup, Flyway, collection or account activation. */
public final class SkillsStoredRepairOperator {
    private SkillsStoredRepairOperator() { }
    public record SourceDTO(String sourceId,String sourceRevision,String previousCalculationId) { }
    public record FreezeDTO(String namespace,String profile,List<SourceDTO> sources) { }
    private static final JsonMapper JSON=new JsonMapper();
    private static final String STATUS="status";
    private static final String REPORT_OPTION="--report";
    private static final String FREEZE_OPTION="--freeze";

    public static void main(String[] args) {
        System.exit(run(args,System.getenv()));
    }

    /** Same adapter as the process entry point, with explicit inputs and a returned exit code. */
    public static int run(String[] args,Map<String,String> environment) {
        Path report=null;
        int exit=1;
        boolean reportCreated=false;
        var result=new LinkedHashMap<String,Object>();
        result.put(STATUS,"FAILED");
        try {
            var options=options(args);
            report=Path.of(options.get(REPORT_OPTION));
            // Never replace a previous run's report, or the frozen input itself.
            Files.createFile(report);
            reportCreated=true;
            Path freeze=Path.of(options.get(FREEZE_OPTION));
            byte[] frozen=readFreeze(freeze);
            var input=JSON.readValue(frozen,FreezeDTO.class);
            validate(input);
            int seconds=Integer.parseInt(options.getOrDefault("--budget-seconds","45"));
            if (seconds<1 || seconds>60) throw new IllegalArgumentException("INVALID_BUDGET");
            result.put("namespace",input.namespace());result.put("profile",input.profile());
            result.put("extractionVersion",SkillMatchPolicy.EXTRACTION_VERSION);
            result.put("freezeSha256",HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(frozen)));
            var config=new HikariConfig();
            config.setJdbcUrl(requiredEnv(environment,"DB_URL"));
            config.setUsername(requiredEnv(environment,"DB_USER"));
            config.setPassword(requiredEnv(environment,"DB_PASSWORD"));
            config.setMaximumPoolSize(1);config.setMinimumIdle(0);
            config.setConnectionTimeout(10000);config.setInitializationFailTimeout(-1);
            config.setConnectionInitSql("SET statement_timeout='15000'");
            config.addDataSourceProperty("connectTimeout","10");
            config.addDataSourceProperty("socketTimeout","20");
            try (var dataSource=new HikariDataSource(config)) {
                var jdbc=new JdbcTemplate(dataSource);
                result.putAll(execute(input,jdbc,seconds));
                exit=result.get("status").equals("COMPLETE")?0:3;
            }
        } catch (Exception failure) {
            // No SQL messages, credentials, retained text or owner payloads in the report.
            result.put(STATUS,"FAILED");result.put("error","SKILLS_STORED_REPAIR_FAILED");
            result.put("errorType",failure.getClass().getSimpleName());
            result.put("committedWritesUnknown",true);
            if (Set.of("FREEZE_TOO_LARGE","INVALID_BUDGET","INVALID_OPTIONS","INVALID_FREEZE",
                "MISSING_DATABASE_CONFIG","SCOPE_NOT_ACTIVE","PREVIOUS_CALCULATION_MISMATCH",
                "SKILLS_DICTIONARY_VERSION_MISMATCH","SKILLS_EXTRACTION_VERSION_MISMATCH")
                .contains(Objects.toString(failure.getMessage(),""))) result.put("reason",failure.getMessage());
        }
        if (reportCreated) {
            try { Files.writeString(report,JSON.writeValueAsString(result)+"\n"); }
            catch (Exception failure) { exit=1; }
        }
        return exit;
    }

    static Map<String,String> options(String[] args) {
        var values=new HashMap<String,String>();
        for (String arg:args) {
            int split=arg.indexOf('=');
            if (split<0 || split==arg.length()-1
                || !Set.of(FREEZE_OPTION,REPORT_OPTION,"--budget-seconds").contains(arg.substring(0,split))
                || values.putIfAbsent(arg.substring(0,split),arg.substring(split+1))!=null) {
                throw new IllegalArgumentException("INVALID_OPTIONS");
            }
        }
        if (!values.keySet().containsAll(Set.of(FREEZE_OPTION,REPORT_OPTION))) throw new IllegalArgumentException("INVALID_OPTIONS");
        return values;
    }

    static void validate(FreezeDTO input) {
        if (input==null || input.namespace()==null || input.namespace().isBlank() || input.namespace().length()>256
            || input.profile()==null || !Set.of("alex-de","alex-at").contains(input.profile()) || input.sources()==null
            || input.sources().isEmpty() || input.sources().size()>200) throw new IllegalArgumentException("INVALID_FREEZE");
        var ids=new HashSet<String>();
        for (var source:input.sources()) {
            if (source==null || !positive(source.sourceId()) || !positive(source.previousCalculationId())
                || source.sourceRevision()==null || !source.sourceRevision().matches("[0-9a-f]{64}")
                || !ids.add(source.sourceId())) throw new IllegalArgumentException("INVALID_FREEZE");
        }
    }
    private static boolean positive(String value) {
        if (value==null || !value.matches("[1-9]\\d{0,18}")) return false;
        try { return Long.parseLong(value)>0; } catch (NumberFormatException failure) { return false; }
    }
    private static String requiredEnv(Map<String,String> environment,String name) {
        String value=environment.get(name);
        if (value==null || value.isBlank()) throw new IllegalArgumentException("MISSING_DATABASE_CONFIG");
        return value;
    }

    private static byte[] readFreeze(Path freeze) throws java.io.IOException {
        try (var input=Files.newInputStream(freeze)) {
            byte[] frozen=input.readNBytes(65537);
            if (frozen.length>65536) throw new IllegalArgumentException("FREEZE_TOO_LARGE");
            return frozen;
        }
    }

    private static Set<Long> previousSources(FreezeDTO input,JdbcTemplate jdbc) {
        var ids=new LinkedHashSet<Long>();
        // Validate every frozen historical identity before the first insert.
        for (var source:input.sources()) {
            boolean previous=Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT EXISTS(SELECT FROM skill_match_calculations WHERE id=? AND namespace=? AND profile_id=?
                 AND source_id=? AND source_revision=? AND formula_version='v2.0')
                """,Boolean.class,Long.parseLong(source.previousCalculationId()),input.namespace(),input.profile(),
                Long.parseLong(source.sourceId()),source.sourceRevision()));
            if (!previous) throw new IllegalStateException("PREVIOUS_CALCULATION_MISMATCH");
            ids.add(Long.parseLong(source.sourceId()));
        }
        return ids;
    }

    private static String sourceStatus(boolean fresh,boolean eligible) {
        if (fresh) return "CURRENT";
        return eligible?"PENDING":"INELIGIBLE_OR_CONTEXT_CHANGED";
    }

    private static Map<String,Object> execute(FreezeDTO input,JdbcTemplate jdbc,int seconds) {
        String ns=input.namespace();
        String profile=input.profile();
        boolean scope=Boolean.TRUE.equals(jdbc.queryForObject("""
            SELECT EXISTS(SELECT FROM skills_refresh_scopes() s JOIN skill_match_accounts a USING(namespace)
             WHERE s.namespace=? AND s.profile_id=? AND a.activated_at IS NOT NULL)
            """,Boolean.class,ns,profile));
        if (!scope) throw new IllegalStateException("SCOPE_NOT_ACTIVE");
        var ids=previousSources(input,jdbc);
        var clock=Clock.systemUTC();
        var dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
        var service=new SkillsRefreshService(new SkillEvidenceRepository(jdbc),new SkillComparisonRepository(jdbc,JSON),
            dictionary,clock,JSON,new DataSourceTransactionManager(Objects.requireNonNull(jdbc.getDataSource())),
            new SkillScoreRefresh(jdbc,JSON,dictionary,clock));
        var refreshed=service.refreshStoredUntil(ns,profile,ids,clock.instant().plusSeconds(seconds));
        var rows=new ArrayList<Map<String,Object>>();
        int current=0;
        for (var source:input.sources()) {
            long id=Long.parseLong(source.sourceId());
            boolean eligible=Boolean.TRUE.equals(jdbc.queryForObject("""
                SELECT EXISTS(SELECT FROM skill_public_requirements w JOIN source_items si ON si.id=w.source_id
                 JOIN vacancy_evaluation_inputs i ON i.source_item_id=si.id JOIN vacancies v ON v.id=i.vacancy_id
                 CROSS JOIN LATERAL skills_match_population(?,?,v.id) p
                 WHERE w.source_id=? AND w.source_revision=? AND w.status='READY'
                  AND si.content_digest=w.source_revision AND v.content_digest=w.source_revision
                  AND EXISTS(SELECT FROM skills_refresh_scopes() WHERE namespace=? AND profile_id=?)
                  AND EXISTS(SELECT FROM skill_match_accounts WHERE namespace=? AND activated_at IS NOT NULL))
                """,Boolean.class,profile,ns,id,source.sourceRevision(),ns,profile,ns));
            var calculations=jdbc.queryForList("""
                SELECT c.id::text FROM skill_match_calculations c WHERE c.namespace=? AND c.profile_id=?
                 AND c.source_id=? AND c.source_revision=? AND c.formula_version='v2.0'
                 AND c.dictionary_version=(SELECT dictionary_version FROM skills_config WHERE singleton)
                 AND c.valid_since<=(statement_timestamp() AT TIME ZONE 'UTC')::date AND skills_match_fresh(c)
                ORDER BY c.computed_at DESC,c.id DESC LIMIT 1
                """,String.class,ns,profile,id,source.sourceRevision());
            boolean fresh=eligible && !calculations.isEmpty();
            if (fresh) current++;
            var row=new LinkedHashMap<String,Object>();
            row.put("sourceId",source.sourceId());row.put("previousCalculationId",source.previousCalculationId());
            row.put(STATUS,sourceStatus(fresh,eligible));
            row.put("calculationId",fresh?calculations.getFirst():null);rows.add(row);
        }
        return Map.of(STATUS,current==input.sources().size()?"COMPLETE":"PARTIAL",
            "requested",input.sources().size(),"savedByThisCall",refreshed.comparisonsSaved(),
            "current",current,"budgetReached",refreshed.budgetReached(),"sources",rows);
    }
}
