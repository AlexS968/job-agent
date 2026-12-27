package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.Kind;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.model.SkillId;
import com.alexs.jobagent.skills.llm.AdvisoryRefreshProgress.Stage;
import com.alexs.jobagent.vacancy.service.CandidateAssessmentPolicy;
import java.sql.Timestamp;
import java.time.LocalDate;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@Repository
public class AdvisoryRepository {
    private final JdbcTemplate jdbc;
    private final TransactionTemplate tx;
    private final JsonMapper json;
    private final CandidateAssessmentPolicy candidate;
    public AdvisoryRepository(JdbcTemplate jdbc,PlatformTransactionManager manager,JsonMapper json,CandidateAssessmentPolicy candidate) {
        this.jdbc=jdbc;this.tx=new TransactionTemplate(manager);this.tx.setTimeout(8);this.json=json;this.candidate=candidate;
    }
    record Settings(boolean enabled,LocalDate priceThrough,long daily,long monthly,long request,Integer validationLimit) {
        boolean allows(LocalDate date){return enabled&&priceThrough!=null&&!priceThrough.isBefore(date);}
    }
    record Source(long workId,long sourceId,String revision,String digest,String title,String text,String candidateDecision,String channel) {}
    record Claim(Source source,UUID token,AdvisoryGateway.Prepared request,String day,String month) {}
    record Comparison(Source source,String namespace,String profile,UUID dictionaryRevision,UUID inventoryRevision,String document,String configuration) {}
    private Settings settings() {
        return jdbc.queryForObject("SELECT enabled,price_reviewed_through,daily_micro_usd,monthly_micro_usd,request_micro_usd,validation_attempt_limit FROM skill_llm_settings WHERE singleton",
            (rs,n)->new Settings(rs.getBoolean(1),rs.getObject(2,LocalDate.class),rs.getLong(3),rs.getLong(4),rs.getLong(5),rs.getObject(6,Integer.class)));
    }
    boolean enabled(LocalDate day){return settings().allows(day)&&admissionAllowed();}
    private boolean admissionAllowed() {
        return Boolean.FALSE.equals(jdbc.queryForObject("""
            SELECT EXISTS(SELECT FROM skill_llm_attempts a CROSS JOIN skill_llm_settings cfg WHERE
              a.estimated_micro_usd>a.reserved_micro_usd OR (a.outcome='CONFIGURATION_FAILED' AND
              (cfg.provider_resume_at IS NULL OR a.started_at>=cfg.provider_resume_at)))
            """,Boolean.class));
    }
    long pending(){return jdbc.queryForObject("SELECT count(*) FROM skill_llm_work WHERE status='PENDING' AND skill_llm_queue_state(id)='PENDING'",Long.class);}

    /** Free screening, including fallback for boards without a persisted candidate verdict. */
    boolean screenNext() {
        return Boolean.TRUE.equals(tx.execute(status->{
            lock();
            jdbc.update("""
                UPDATE skill_llm_work SET status=state.reason,reason=state.reason,finished_at=statement_timestamp()
                FROM (SELECT id,skill_llm_queue_state(id) reason FROM skill_llm_work WHERE status='PENDING') state
                WHERE skill_llm_work.id=state.id AND skill_llm_work.status='PENDING'
                  AND state.reason IN('PRE_ACTIVATION','EXPIRED','SUPERSEDED','DUPLICATE','INELIGIBLE')
                """);
            var rows=jdbc.query("""
                SELECT w.id,w.source_id,w.source_revision,w.source_digest,v.title,c.source_text,NULL,si.source_namespace
                FROM skill_llm_work w JOIN skill_public_requirements c ON c.source_id=w.source_id
                JOIN source_items si ON si.id=w.source_id JOIN vacancy_evaluation_inputs i ON i.source_item_id=si.id
                JOIN vacancies v ON v.id=i.vacancy_id AND v.content_digest=si.content_digest
                WHERE w.status='PENDING' AND skill_llm_queue_state(w.id)='SCREENING' ORDER BY w.id DESC LIMIT 20
                """,(rs,n)->source(rs));
            for(var source:rows) {
                String decision=(source.channel().equals("himalayas")?candidate.assessHimalayas(source.title(),source.text()):candidate.assess(source.title(),source.text())).decision();
                if("NOT_CANDIDATE".equals(decision))terminal(source.workId(),"INELIGIBLE","NOT_CANDIDATE");
                else jdbc.update("UPDATE skill_llm_work SET reason='DETERMINISTIC_ADMITTED' WHERE id=?",source.workId());
            }
            return !rows.isEmpty();
        }));
    }

    /** Serialize admission and accounting using a transaction advisory lock. Never call HTTP here. */
    Claim claim(LocalDate today,AdvisoryGateway gateway) {
        return tx.execute(status->{
            lock();
            Settings cfg=settings();
            if(!cfg.allows(today)||!admissionAllowed())return null;
            if(cfg.validationLimit()!=null&&jdbc.queryForObject("SELECT count(*) FROM skill_llm_attempts",Long.class)>=cfg.validationLimit())return null;
            while(true) {
            var candidates=jdbc.query("""
                SELECT w.id,w.source_id,w.source_revision,w.source_digest,v.title,c.source_text,a.decision,si.source_namespace
                FROM skill_llm_work w JOIN skill_public_requirements c ON c.source_id=w.source_id AND c.source_revision=w.source_revision AND c.source_digest=w.source_digest
                JOIN source_items si ON si.id=w.source_id AND si.content_digest=w.source_revision
                JOIN vacancy_evaluation_inputs i ON i.source_item_id=si.id
                JOIN vacancies v ON v.id=i.vacancy_id AND v.content_digest=si.content_digest
                LEFT JOIN vacancy_candidate_assessments a ON a.source_item_id=si.id
                  AND a.policy_version=CASE WHEN si.source_namespace='himalayas' THEN 'himalayas-java-backend-v1' ELSE 'java-backend-candidate-v3' END
                WHERE w.status='PENDING' AND skill_llm_queue_state(w.id)='PENDING'
                ORDER BY si.created_at DESC,w.source_id DESC,w.id DESC LIMIT 20 FOR UPDATE OF w SKIP LOCKED
                """,(rs,n)->source(rs));
            if(candidates.isEmpty())return null;
            for(var source:candidates) {
                if(!"PENDING".equals(jdbc.queryForObject("SELECT skill_llm_queue_state(?)",String.class,source.workId())))continue;
                AdvisoryGateway.Prepared prepared;
                try {prepared=gateway.prepare(source.text());}catch(IllegalArgumentException tooLarge){terminal(source.workId(),"FAILED","INPUT_BOUND");continue;}
                if(prepared.reservation()>cfg.request()){terminal(source.workId(),"FAILED","REQUEST_BUDGET_BOUND");continue;}
                String day="day:"+today,month="month:"+today.toString().substring(0,7);
                long monthly=balance(month),daily=balance(day);
                if(monthly+prepared.reservation()>cfg.monthly()||daily+prepared.reservation()>cfg.daily())return null;
                UUID claim=UUID.randomUUID();
                jdbc.update("UPDATE skill_llm_budget SET reserved_micro_usd=reserved_micro_usd+? WHERE period IN(?,?)",prepared.reservation(),day,month);
                jdbc.update("INSERT INTO skill_llm_attempts(claim,work_id,day_period,month_period,reserved_micro_usd) VALUES(?,?,?,?,?)",claim,source.workId(),day,month,prepared.reservation());
                jdbc.update("UPDATE skill_llm_work SET status='CLAIMED',configuration=?,claim=?,lease_until=statement_timestamp()+interval '60 seconds' WHERE id=?",prepared.configuration(),claim,source.workId());
                return new Claim(source,claim,prepared,day,month);
            }
            }
        });
    }
    private void lock(){jdbc.execute("SELECT pg_advisory_xact_lock(61003001)");}
    private long balance(String period){
        jdbc.update("INSERT INTO skill_llm_budget(period) VALUES(?) ON CONFLICT DO NOTHING",period);
        return jdbc.queryForObject("SELECT reserved_micro_usd FROM skill_llm_budget WHERE period=?",Long.class,period);
    }
    private void terminal(long work,String state,String reason) {
        jdbc.update("UPDATE skill_llm_work SET status=?,reason=?,finished_at=statement_timestamp() WHERE id=?",state,reason,work);
    }
    /** Expired claims are terminal. Their original reservations are retained. */
    void expire() {
        tx.executeWithoutResult(status->{
            lock();
            jdbc.update("""
                UPDATE skill_llm_attempts a SET outcome='UNCERTAIN',finished_at=statement_timestamp()
                FROM skill_llm_work w WHERE w.claim=a.claim AND w.status='CLAIMED' AND w.lease_until<=statement_timestamp()
                """);
            jdbc.update("""
                UPDATE skill_llm_work SET status='UNCERTAIN',reason='LEASE_EXPIRED',claim=NULL,lease_until=NULL,finished_at=statement_timestamp()
                WHERE status='CLAIMED' AND lease_until<=statement_timestamp()
                """);
        });
    }
    void finish(Claim claim,AdvisoryGateway.Result result,AdvisoryContract.Decoded decoded) {
        tx.executeWithoutResult(status->{
            lock();
            boolean retry=result.transientRejection()&&jdbc.queryForObject("SELECT count(*) FROM skill_llm_attempts WHERE work_id=?",Long.class,claim.source().workId())<3;
            String state=decoded!=null?(decoded.complete()?"READY":"PARTIAL"):retry?"PENDING":result.estimatedCost()!=null||result.configurationFailure()?"FAILED":"UNCERTAIN";
            String reason=retry?"TRANSIENT_RETRY":decoded!=null?(decoded.complete()?null:"PARTIAL_CONTRACT"):result.reason()==null?"CONTRACT_INVALID":result.reason();
            if(result.estimatedCost()!=null&&result.estimatedCost()>claim.request().reservation()){state="FAILED";reason="COST_BOUND_EXCEEDED";}
            boolean retainDocument=decoded!=null && !"COST_BOUND_EXCEEDED".equals(reason);
            String document=retainDocument?json.writeValueAsString(decoded):null;
            var retryAfter=result.retryAfter();
            long delay=retry?retryAfter.delaySeconds():0;
            Timestamp notBefore=retry&&retryAfter.notBefore()!=null?Timestamp.from(retryAfter.notBefore()):null;
            int changed=jdbc.update("""
                UPDATE skill_llm_work SET status=?,reason=?,document=?::jsonb,claim=NULL,lease_until=NULL,
                retry_after=CASE WHEN ? THEN GREATEST(statement_timestamp()+? * interval '1 second',?::timestamptz) ELSE NULL END,
                finished_at=CASE WHEN ? THEN NULL ELSE statement_timestamp() END
                WHERE id=? AND claim=? AND status='CLAIMED'
                """,state,reason,document,retry,delay,notBefore,retry,claim.source().workId(),claim.token());
            if(changed!=1)return;
            jdbc.update("""
                UPDATE skill_llm_attempts SET outcome=?,reason=?,estimated_micro_usd=?,input_tokens=?,output_tokens=?,provider_request_id=?,latency_millis=?,finished_at=statement_timestamp() WHERE claim=?
                """,result.configurationFailure()?"CONFIGURATION_FAILED":result.rateLimitRejected()?"PROVIDER_REJECTED":state,result.reason(),result.estimatedCost(),result.inputTokens(),result.outputTokens(),result.requestId(),result.latencyMillis(),claim.token());
            if(result.estimatedCost()!=null)jdbc.update("""
                UPDATE skill_llm_budget SET reserved_micro_usd=reserved_micro_usd+?,estimated_micro_usd=estimated_micro_usd+? WHERE period IN(?,?)
                """,result.estimatedCost()-claim.request().reservation(),result.estimatedCost(),claim.day(),claim.month());
        });
    }
    SkillDictionary dictionary() {
        var definitions=jdbc.query("SELECT id,kind,aliases::text FROM skill_dictionary WHERE active ORDER BY id",(rs,n)->{
            var aliases=new ArrayList<String>();json.readTree(rs.getString(3)).forEach(a->aliases.add(a.asString()));
            return new SkillDictionary.DefinitionDTO(SkillId.parse(rs.getString(1)),Kind.valueOf(rs.getString(2)),aliases,"owner-reviewed");
        });
        return new SkillDictionary("advisory",definitions,List.of());
    }
    record Resolved(String key,String id) {}
    Map<String,Resolved> resolved(long work) {
        var result=new HashMap<String,Resolved>();
        jdbc.query("""
            SELECT DISTINCT term->>'name' AS name,skill_llm_normalize(term->>'name') AS key,skill_llm_resolve(term->>'name')::text AS skill
            FROM skill_llm_work w CROSS JOIN LATERAL jsonb_array_elements(w.document->'groups') g
            CROSS JOIN LATERAL jsonb_array_elements(g->'terms') term WHERE w.id=?
            """,rs->{result.put(rs.getString(1),new Resolved(rs.getString(2),rs.getString(3)));},work);
        return result;
    }
    Map<String,JsonNode> assessments(String namespace) {
        var result=new HashMap<String,JsonNode>();
        jdbc.query("SELECT c.skill_id,e.request->'payload' FROM skill_match_current c JOIN skill_match_events e USING(namespace,request_id) WHERE c.namespace=?",
            rs->{result.put(rs.getString(1),json.readTree(rs.getString(2)));},namespace);
        return result;
    }
    Map<String,String> classifications(String namespace) {
        var result=new HashMap<String,String>();
        jdbc.query("SELECT c.skill_id,e.request#>>'{payload,classification}' FROM skill_match_classifications c JOIN skill_match_events e USING(namespace,request_id) WHERE c.namespace=?",
            rs->{if(rs.getString(2)!=null)result.put(rs.getString(1),rs.getString(2));},namespace);
        return result;
    }
    boolean compareNext(AdvisoryComparison projector, AdvisoryRefreshProgress progress) {
        progress.stage = Stage.LOCK;
        return Boolean.TRUE.equals(tx.execute(status -> {
            // Dictionary writers use the same transaction advisory lock.
            lock();
            progress.stage = Stage.SELECT;
            var rows = selectComparison(progress.cursor);
            if (rows.isEmpty()) return false;
            var item = rows.getFirst();
            progress.cursor = new Cursor(item.source().workId(), item.namespace(), item.profile());
            progress.stage = Stage.DOCUMENT;
            var decoded = projector.read(item);
            progress.stage = Stage.PROJECT;
            var result = decoded.groups().isEmpty() ? projector.empty(decoded)
                : projector.project(item.source(), decoded, dictionary(), assessments(item.namespace()),
                    classifications(item.namespace()), resolved(item.source().workId()));
            progress.stage = Stage.WRITE;
            saveComparison(item, result);
            progress.stage = Stage.COMMIT;
            return true;
        }));
    }

    record Cursor(long work, String namespace, String profile) {}

    private List<Comparison> selectComparison(Cursor after) {
        // Direct and duplicate resolution both require a saved extraction with this digest.
        // Resolve once per source. Only stale keys need the population check.
        return jdbc.query("""
            WITH candidates AS MATERIALIZED (
                SELECT si.id AS source_id,si.content_digest AS revision,si.source_namespace,c.source_digest,
                       v.title,v.id AS vacancy_id,skill_llm_effective_extraction(v.id,si.id) AS work_id
                FROM skill_llm_work w JOIN skill_public_requirements c ON c.source_id=w.source_id
                    AND c.source_revision=w.source_revision AND c.source_digest=w.source_digest
                JOIN source_items si ON si.id=w.source_id AND si.content_digest=w.source_revision
                JOIN vacancy_evaluation_inputs i ON i.source_item_id=si.id
                JOIN vacancies v ON v.id=i.vacancy_id AND v.content_digest=si.content_digest
                WHERE w.status IN('READY','PARTIAL','PENDING','DUPLICATE')
                  AND EXISTS(SELECT FROM skill_llm_work saved WHERE saved.source_digest=w.source_digest
                             AND saved.status IN('READY','PARTIAL'))
            ), stale AS MATERIALIZED (
                SELECT a.*,s.namespace,s.profile_id,cfg.dictionary_revision,h.revision AS inventory_revision
                FROM candidates a
                CROSS JOIN skills_refresh_scopes() s JOIN skill_match_accounts h ON h.namespace=s.namespace AND h.activated_at IS NOT NULL
                CROSS JOIN skill_llm_settings cfg
                LEFT JOIN skill_llm_comparisons x ON x.work_id=a.work_id AND x.namespace=s.namespace AND x.profile_id=s.profile_id
                CROSS JOIN LATERAL (SELECT CASE WHEN jsonb_typeof(x.result->'projectionVersion')='number'
                    THEN (x.result->>'projectionVersion')::numeric ELSE 0 END AS version) projection
                WHERE (a.work_id,s.namespace,s.profile_id) > (?,?,?)
                 AND projection.version<=?
                 AND (projection.version<? OR x.dictionary_revision IS DISTINCT FROM cfg.dictionary_revision OR x.inventory_revision IS DISTINCT FROM h.revision
                 OR x.context_source_id IS DISTINCT FROM a.source_id OR x.context_source_revision IS DISTINCT FROM a.revision
                 OR x.context_title IS DISTINCT FROM a.title
                 OR (x.result->>'validThrough') < to_char(statement_timestamp() AT TIME ZONE 'UTC','YYYY-MM-DD')
                 OR (x.result->>'validThrough') !~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}$')
            )
            SELECT a.work_id,a.source_id,a.revision,a.source_digest,a.title,c.source_text,NULL,a.source_namespace,
                   a.namespace,a.profile_id,a.dictionary_revision,a.inventory_revision,effective.document::text,effective.configuration
            FROM stale a JOIN skill_llm_work effective ON effective.id=a.work_id
            JOIN skill_public_requirements c ON c.source_id=a.source_id AND c.source_revision=a.revision AND c.source_digest=a.source_digest
            WHERE EXISTS(SELECT FROM skills_match_population(a.profile_id,a.namespace,a.vacancy_id,NULL,true))
            ORDER BY a.work_id,a.namespace,a.profile_id LIMIT 1
            """, (rs,n) -> new Comparison(source(rs),rs.getString(9),rs.getString(10),rs.getObject(11,UUID.class),
                rs.getObject(12,UUID.class),rs.getString(13),rs.getString(14)), after.work(), after.namespace(), after.profile(),
            AdvisoryComparison.PROJECTION_VERSION, AdvisoryComparison.PROJECTION_VERSION);
    }

    private void saveComparison(Comparison item, Map<String,Object> result) {
        int changed = jdbc.update("""
                INSERT INTO skill_llm_comparisons(namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,
                 context_source_id,context_source_revision,context_title) VALUES(?,?,?,?,?,?::jsonb,?,?,?)
                ON CONFLICT(namespace,profile_id,work_id) DO UPDATE SET dictionary_revision=excluded.dictionary_revision,
                 inventory_revision=excluded.inventory_revision,result=excluded.result,context_source_id=excluded.context_source_id,
                 context_source_revision=excluded.context_source_revision,context_title=excluded.context_title,computed_at=statement_timestamp()
                WHERE CASE WHEN jsonb_typeof(skill_llm_comparisons.result->'projectionVersion')='number'
                    THEN (skill_llm_comparisons.result->>'projectionVersion')::numeric ELSE 0 END <= ?
                """,item.namespace(),item.profile(),item.source().workId(),item.dictionaryRevision(),item.inventoryRevision(),json.writeValueAsString(result),
                item.source().sourceId(),item.source().revision(),item.source().title(),AdvisoryComparison.PROJECTION_VERSION);
        if (changed != 1) throw new IllegalStateException("ADVISORY_PROJECTION_CONFLICT");
    }

    private static Source source(java.sql.ResultSet rs)throws java.sql.SQLException {
        return new Source(rs.getLong(1),rs.getLong(2),rs.getString(3),rs.getString(4),rs.getString(5),rs.getString(6),rs.getString(7),rs.getString(8));
    }
}
