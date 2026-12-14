package com.alexs.jobagent.skills.service;

import com.alexs.jobagent.evaluation.requirements.dto.*;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.dto.MatchResultDTO.*;
import com.alexs.jobagent.evaluation.requirements.model.SkillDictionary;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.repository.*;
import com.alexs.jobagent.skills.dto.SkillComparisonWorkDTO;
import java.time.*;
import java.util.*;
import java.nio.charset.StandardCharsets;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import tools.jackson.databind.json.JsonMapper;

/** No HTTP/providers. Reads only enrolled immutable public text; private comparisons remain Java-authoritative. */
@Service
public class SkillsRefreshService {
    private static final org.slf4j.Logger LOG=org.slf4j.LoggerFactory.getLogger(SkillsRefreshService.class);
    private final SkillEvidenceRepository evidence;
    private final SkillComparisonRepository comparisons;
    private final SkillDictionary dictionary;
    private final SkillScoreRefresh scoring;
    private final Clock clock;
    private final JsonMapper json;
    private final TransactionTemplate transaction;
    public SkillsRefreshService(SkillEvidenceRepository evidence,SkillComparisonRepository comparisons,SkillDictionary dictionary,
            Clock clock,JsonMapper json,PlatformTransactionManager manager,SkillScoreRefresh scoring) {
        this.scoring=scoring;
        this.evidence=evidence;this.comparisons=comparisons;this.dictionary=dictionary;this.clock=clock;this.json=json;
        this.transaction=new TransactionTemplate(manager);
    }
    public record RefreshDTO(int publicReady,int comparisonsSaved,int failed,boolean budgetReached) { }
    private boolean time(Instant deadline) { return !Thread.currentThread().isInterrupted()&&clock.instant().isBefore(deadline); }
    private static void preserveCancellation(RuntimeException failure) {
        if(Thread.currentThread().isInterrupted()||failure instanceof java.util.concurrent.CancellationException)throw failure;
        for(Throwable cause=failure;cause!=null;cause=cause.getCause())if(cause instanceof InterruptedException) {
            Thread.currentThread().interrupt();throw failure;
        }
    }
    private static void checkInterrupted() {
        if(Thread.currentThread().isInterrupted())throw new java.util.concurrent.CancellationException("SKILLS_REFRESH_INTERRUPTED");
    }
    /** Explicit stored-only repair: one authorized scope, at most 200 frozen sources and 60 seconds.
     * Does not capture, activate, collect or call the legacy/public refresh path. */
    public RefreshDTO refreshStoredUntil(String namespace,String profile,Set<Long> sourceIds,Instant deadline) {
        checkInterrupted();
        if (TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("SKILLS_REFRESH_REQUIRES_NO_AMBIENT_TRANSACTION");
        }
        var sources=Set.copyOf(sourceIds);
        if (sources.isEmpty() || sources.size()>200 || sources.stream().anyMatch(id->id<=0)
            || deadline.isAfter(clock.instant().plusSeconds(60))) {
            throw new IllegalArgumentException("SKILLS_STORED_REPAIR_BOUNDS");
        }
        if (!dictionary.version().equals(evidence.configuredDictionary())) {
            throw new IllegalStateException("SKILLS_DICTIONARY_VERSION_MISMATCH");
        }
        int saved=0;
        var attempted=new HashSet<Long>();
        while (time(deadline) && attempted.size()<sources.size()) {
            var selected=Objects.requireNonNull(transaction.execute(tx ->
                Optional.ofNullable(scoring.nextStored(namespace,profile,id->{},attempted,sources))));
            if (selected.isEmpty()) break;
            if (selected.orElseThrow().saved()) saved++;
        }
        return new RefreshDTO(0,saved,0,!time(deadline));
    }

    public RefreshDTO refreshUntil(Instant deadline) {
        checkInterrupted();
        if(TransactionSynchronizationManager.isActualTransactionActive()) throw new IllegalStateException("SKILLS_REFRESH_REQUIRES_NO_AMBIENT_TRANSACTION");
        if(!time(deadline))return new RefreshDTO(0,0,0,true);
        if(!dictionary.version().equals(evidence.configuredDictionary())) throw new IllegalStateException("SKILLS_DICTIONARY_VERSION_MISMATCH");
        int ready=0,saved=0,failed=0;long after=0;
        while(time(deadline)) {
            long[] selected={after};
            try {
                Boolean found=transaction.execute(tx->{
                    var work=evidence.next(selected[0],dictionary.version(),RequirementLexicons.STRENGTH_VERSION,RequirementLexicons.CONSTRAINT_VERSION);
                    if(work==null)return false;selected[0]=work.sourceId();
                    var source=new SourceDTO(Long.toString(work.sourceId()),work.sourceRevision(),work.text());
                    var document=work.document()==null?new DictionaryRequirementScanner(dictionary).scan(source):new RequirementContractValidator().parse(work.document(),source);
                    var result=new RequirementMatcher(dictionary,RequirementsPolicy.approvedB()).match(document,source,new InventoryDTO("public",Map.of()));
                    var facts=new LinkedHashMap<String,GroupResultDTO>();
                    collect(result.groups(),facts);
                    evidence.clearFacts(work.sourceId());
                    for(var item:facts.entrySet()) {
                        var leaf=(LeafDTO)item.getValue().requirement();var id=dictionary.resolve(leaf.name()).orElseThrow();
                        evidence.fact(work.sourceId(),id.value().toString(),dictionary.version(),result.strengthVersion(),result.constraintVersion(),item.getValue().strength().name(),role(item.getValue()),json.writeValueAsString(leaf));
                    }
                    evidence.ready(work.sourceId(),json.writeValueAsString(document),dictionary.version(),result.strengthVersion(),result.constraintVersion());
                    return true;
                });
                if(!Boolean.TRUE.equals(found))break;ready++;
            } catch(RuntimeException failure) {
                preserveCancellation(failure);failed++;LOG.warn("SKILLS_PUBLIC_REFRESH_FAILED");
                if(selected[0]>after) {
                    long source=selected[0];
                    try { transaction.executeWithoutResult(tx->evidence.failed(source)); }
                    catch(RuntimeException trackingFailure) { preserveCancellation(trackingFailure);LOG.warn("SKILLS_REFRESH_FAILURE_RECORD_FAILED"); }
                }
            }
            if(selected[0]<=after)break;after=selected[0];
        }
        checkInterrupted();
        if(!time(deadline))return new RefreshDTO(ready,saved,failed,true);
        List<String[]> scopes;
        try {scopes=comparisons.scopes();}
        catch(RuntimeException failure) {preserveCancellation(failure);LOG.warn("SKILLS_SCOPE_READ_DEFERRED");return new RefreshDTO(ready,saved,failed+1,!time(deadline));}
        for(var scope:scopes) {
            checkInterrupted();
            if(!time(deadline))break;
            long cursor=0;
            try {
                if(scoring.active(scope[0])) {
                    var attempted=new java.util.HashSet<Long>();
                    while(time(deadline)) {
                        long position=cursor;
                        boolean oldestLane=attempted.size()%2==0;
                        long[] selected={position};
                        var attempt = scoredAttempt(scope, position, selected, attempted);
                        if (!attempt.found()) {
                            break;
                        }
                        saved += attempt.saved();
                        failed += attempt.failed();
                        cursor=selected[0];
                        long finished=cursor;
                        if(oldestLane)transaction.executeWithoutResult(tx->scoring.progress(scope[0],scope[1],finished));
                    }
                } else {
                    while(time(deadline)) {
                        var inventory=comparisons.inventory(scope[0]);
                        var work=comparisons.next(scope[0],scope[1],cursor,inventory.revision(),dictionary.version(),RequirementsPolicy.approvedB().version(),RequirementLexicons.STRENGTH_VERSION,RequirementLexicons.CONSTRAINT_VERSION);
                        if(work==null)break;cursor=work.sourceId();
                        var attempt = comparisonAttempt(work, inventory);
                        saved += attempt.saved();
                        failed += attempt.failed();
                    }
                }
                checkInterrupted();
            } catch(RuntimeException failure) {preserveCancellation(failure);failed++;LOG.warn("SKILLS_SCOPE_REFRESH_DEFERRED");}
        }
        return new RefreshDTO(ready,saved,failed,!time(deadline));
    }
    private record RefreshAttempt(boolean found, int saved, int failed) {}

    private RefreshAttempt scoredAttempt(String[] scope, long position, long[] selected, Set<Long> attempted) {
        try {
            var selection = Objects.requireNonNull(transaction.execute(tx ->
                Optional.ofNullable(scoring.next(scope[0], scope[1], id -> selected[0] = id, attempted))));
            if (selection.isEmpty()) {
                return new RefreshAttempt(false, 0, 0);
            }
            return new RefreshAttempt(true, selection.orElseThrow().saved() ? 1 : 0, 0);
        } catch (RuntimeException failure) {
            preserveCancellation(failure);
            if (selected[0] == position) {
                throw failure;
            }
            LOG.warn("SKILLS_SCORE_REFRESH_DEFERRED");
            return new RefreshAttempt(true, 0, 1);
        }
    }

    private RefreshAttempt comparisonAttempt(SkillComparisonWorkDTO work, InventoryDTO inventory) {
        try {
            var source = new SourceDTO(Long.toString(work.sourceId()), work.sourceRevision(), work.text());
            var document = new RequirementContractValidator().parse(work.document(), source);
            var result = new RequirementMatcher(dictionary, RequirementsPolicy.approvedB()).match(document, source, inventory);
            String projection = projection(result);
            int inserted = Objects.requireNonNull(transaction.execute(tx -> comparisons.save(work, inventory.revision(), dictionary.version(),
                result.matchingVersion(), result.strengthVersion(), result.constraintVersion(), projection)));
            return new RefreshAttempt(true, inserted, 0);
        } catch (RuntimeException failure) {
            preserveCancellation(failure);
            LOG.warn("SKILLS_PRIVATE_REFRESH_FAILED");
            return new RefreshAttempt(true, 0, 1);
        }
    }

    private String role(GroupResultDTO group) { return group.reason().equals("NEGATED_REQUIREMENT")?"NEGATED":group.displayOnly()?"MENTION":"REQUIREMENT"; }
    private void collect(List<GroupResultDTO> groups,Map<String,GroupResultDTO> facts) {
        for(var group:groups) {
            if(group.requirement() instanceof LeafDTO leaf) {
                var id=dictionary.resolve(leaf.name());if(id.isEmpty())continue;
                String key=id.get()+":"+role(group);var previous=facts.get(key);
                if(previous==null||priority(group.strength())>priority(previous.strength())) facts.put(key,group);
            } else collect(group.children(),facts);
        }
    }
    private static int priority(Strength strength) { return switch(strength){case REQUIRED->3;case PREFERRED->2;case UNKNOWN->1;}; }
    private String projection(MatchResultDTO result) {
        var flattened=new ArrayList<Map<String,Object>>();
        for(var group:result.groups()) flatten(group,null,flattened);
        var items=new ArrayList<Map<String,Object>>();int bytes=0;boolean truncated=false;
        for(var item:flattened) {
            int size=json.writeValueAsBytes(item).length;
            if(bytes+size>230000){truncated=true;break;}items.add(item);bytes+=size;
        }
        return json.writeValueAsString(Map.of("summary",result.summary(),"observedIncompleteGroups",result.observedIncompleteGroups(),
            "additionalRequirementsUnknown",result.additionalRequirementsUnknown(),"status",result.status(),"items",items,"detailsTruncated",truncated));
    }
    /** Flat bounded detail nodes keep one large alternative tree from becoming one oversized page item. */
    private void flatten(GroupResultDTO group,Integer parent,List<Map<String,Object>> output) {
        int index=output.size();var item=project(group);item.put("index",index);item.put("parent",parent);output.add(item);
        for(var child:group.children()) flatten(child,index,output);
    }
    private Map<String,Object> project(GroupResultDTO group) {
        var item=new LinkedHashMap<String,Object>();item.put("strength",group.strength());item.put("outcome",group.outcome());
        item.put("displayOnly",group.displayOnly());item.put("incomplete",group.incomplete());item.put("reason",group.reason());item.put("actualLevel",group.actualLevel());
        if(group.requirement() instanceof LeafDTO leaf) {
            item.put("name",clip(leaf.name(),160));item.put("kind",leaf.kind());item.put("sourceExcerpt",clip(leaf.evidence().text(),160));
            item.put("evidenceStart",leaf.evidence().start());item.put("evidenceEnd",leaf.evidence().end());
            item.put("excerptTruncated",!clip(leaf.evidence().text(),160).equals(leaf.evidence().text()));
            item.put("skillId",dictionary.resolve(leaf.name()).map(id->id.value().toString()).orElse(null));item.put("lineageAvailable",!group.lineage().isEmpty());
            item.put("constraints",leaf.constraints().stream().map(c->Map.of("kind",c.kind(),"sourceExcerpt",clip(c.evidence().text(),80),"excerptTruncated",!clip(c.evidence().text(),80).equals(c.evidence().text()))).toList());
        } else {
            item.put("operator",((GroupDTO)group.requirement()).operator());item.put("childCount",group.children().size());
        }
        return item;
    }
    private static String clip(String value,int maximumBytes) {
        if(value.getBytes(StandardCharsets.UTF_8).length<=maximumBytes)return value;
        int end=0,used=0;while(end<value.length()) {int cp=value.codePointAt(end),length=new String(Character.toChars(cp)).getBytes(StandardCharsets.UTF_8).length;
            if(used+length>maximumBytes)break;used+=length;end+=Character.charCount(cp);}return value.substring(0,end);
    }
}
