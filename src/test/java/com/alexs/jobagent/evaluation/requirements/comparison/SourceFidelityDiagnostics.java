package com.alexs.jobagent.evaluation.requirements.comparison;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.*;
import com.alexs.jobagent.evaluation.requirements.service.*;
import com.alexs.jobagent.skills.config.SkillDictionaryConfiguration;
import com.alexs.jobagent.skills.scoring.ScoringRequirements;
import com.alexs.jobagent.skills.service.SkillCaptureService;
import java.nio.charset.StandardCharsets;
import java.util.*;
import tools.jackson.databind.JsonNode;

/** Read-only source fidelity audit; all output is numeric or an opaque case ID. */
final class SourceFidelityDiagnostics {
    private final com.alexs.jobagent.evaluation.requirements.model.SkillDictionary dictionary=new SkillDictionaryConfiguration().reviewedSkillDictionary();
    private final RequirementLexicons lexicons=new RequirementLexicons(dictionary);
    private final DictionaryRequirementScanner scanner=new DictionaryRequirementScanner(dictionary);
    private final ScoringRequirements v2=new ScoringRequirements(dictionary);
    private final SkillsReplay replay=new SkillsReplay(dictionary);
    record Scan(int lines,int nonblankLines,int maxSegment,String status,String termination,Integer terminationSegmentLength,int groups,int v2Required,int v2Preferred,int v2Mentioned,int v2Unresolved,String v2Visibility){}
    record CaseReport(String id,String origin,boolean readyCapture,boolean revisionMatches,boolean localDigestMatches,String provenance,int originalLines,int originalMaxSegment,
                      Scan sourceEquivalent,Scan prepared,Scan corrected,boolean sourceTextChanged){}
    record Report(List<CaseReport> cases,Map<String,Long> originalStatuses,Map<String,Long> correctedStatuses,Map<String,Long> sourceEquivalentStatuses){}
    private static Map<String, JsonNode> indexSources(JsonNode sources, JsonNode extension) {
        var originals = new HashMap<String, JsonNode>();
        for (var rows : List.of(sources, extension)) {
            for (var row : rows) {
                if (originals.put(row.path("case").asText(), row) != null) {
                    throw new IllegalArgumentException("FIDELITY_DUPLICATE_ID");
                }
            }
        }
        return originals;
    }

    Report inspect(JsonNode sources,JsonNode extension,PrivateGoldReplay.Dataset old,PrivateGoldReplay.Dataset corrected){
        var originals = indexSources(sources, extension);
        if(originals.size()!=old.cases().size()||old.cases().size()!=corrected.cases().size())throw new IllegalArgumentException("FIDELITY_COUNT");
        var current=new HashMap<String,ModelComparisonRunner.Case>();corrected.cases().forEach(c->current.put(c.id(),c));var result=new ArrayList<CaseReport>();
        var a=new TreeMap<String,Long>();var b=new TreeMap<String,Long>();var c=new TreeMap<String,Long>();
        for(var item:old.cases()){
            var original = originals.get(item.id());
            var next = current.get(item.id());
            if (original == null || next == null) {
                throw new IllegalArgumentException("FIDELITY_ID");
            }
            String raw = original.path("txt").asText();
            String origin = original.path("origin").asText();
            boolean ready = origin.equals("skills") && original.path("capture").asText().equals("READY");
            if(!Set.of("skills","stored","enriched").contains(origin))throw new IllegalArgumentException("FIDELITY_ORIGIN");
            boolean revision=item.fixture().source().revision().equals(original.path("rev").asText());boolean digest=ExperimentFiles.sha(raw.getBytes(StandardCharsets.UTF_8)).equals(original.path("sha256").asText());
            if(!revision||!digest||!next.fixture().source().revision().equals(item.fixture().source().revision())||!next.fixture().source().sourceItem().equals(item.fixture().source().sourceItem()))throw new IllegalArgumentException("FIDELITY_IDENTITY");
            String equivalent=ready?raw:SkillCaptureService.publicText(raw);
            String provenance=ready?"LOCAL_READY_CAPTURE":"NO_PRODUCTION_CAPTURE_LOCAL_TRANSFORM_ONLY";
            var first=scan(item,equivalent,original.path("title").asText());var prepared=scan(item,item.fixture().source().text(),item.frozen().title());var fixed=scan(next,next.fixture().source().text(),next.frozen().title());
            a.merge(prepared.status(),1L,Long::sum);b.merge(fixed.status(),1L,Long::sum);c.merge(first.status(),1L,Long::sum);
            result.add(new CaseReport(item.id(),origin,ready,revision,digest,provenance,(int)raw.lines().count(),maxSegment(raw),first,prepared,fixed,!next.fixture().source().text().equals(item.fixture().source().text())));
        }
        return new Report(List.copyOf(result),a,b,c);
    }
    Scan scan(ModelComparisonRunner.Case item,String text,String title){
        var source=new SourceDTO(item.fixture().source().sourceItem(),item.fixture().source().revision(),text);var document=scanner.scan(source);
        String reason="NONE";Integer length=null;
        if(document.status()==Status.TRUNCATED){
            // Locate the first prefix that reproduces TRUNCATED through the actual scanner.
            int start=0;int priorGroups=0;
            while(start<text.length()) {
                int end=start;while(end<text.length()&&text.charAt(end)!='\n'&&text.charAt(end)!='\r'&&text.charAt(end)!=';')end++;
                var prefix=scanner.scan(new SourceDTO(source.sourceItem(),source.revision(),text.substring(0,end)));
                if(prefix.status()==Status.TRUNCATED){String line=text.substring(start,end).strip();length=line.length();
                    if(lexicons.heading(line))throw new IllegalStateException("FIDELITY_TERMINATION_UNEXPECTED_HEADING");
                    if(priorGroups>=RequirementsPolicy.MAX_GROUPS)reason="MAX_GROUPS";
                    else if(length>RequirementsPolicy.MAX_QUOTE)reason="MAX_QUOTE_SEGMENT";
                    else reason="NODE_OR_OUTPUT_BOUND";
                    break;
                }
                priorGroups=prefix.groups().size();start=end+1;
            }
            if(length==null)throw new IllegalStateException("FIDELITY_TERMINATION_NOT_FOUND");
        }else if(document.status()==Status.OVERSIZE)reason="MAX_INPUT";
        var frozen=item.frozen();var v2Input=new SkillsReplay.Frozen(title,text,frozen.assessments(),frozen.classifications(),frozen.corrections(),frozen.date(),frozen.freshness());
        var snapshot=v2.extract(title,text,frozen.classifications());var visibility=replay.control(v2Input).decision();var groups=snapshot.groups();
        int required=(int)groups.stream().filter(g->g.importance()==com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.REQUIRED).count();
        int preferred=(int)groups.stream().filter(g->g.importance()==com.alexs.jobagent.skills.scoring.SkillMatchCalculator.Importance.PREFERRED).count();
        return new Scan((int)text.lines().count(),(int)text.lines().filter(line->!line.isBlank()).count(),maxSegment(text),document.status().name(),reason,length,document.groups().size(),required,preferred,groups.size()-required-preferred,snapshot.unresolved().size(),visibility.name());
    }
    static int maxSegment(String text){return Arrays.stream(text.split("[;\\r\\n]",-1)).map(String::strip).mapToInt(String::length).max().orElse(0);}
}
