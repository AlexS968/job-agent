package com.alexs.jobagent.skills.service;

import com.alexs.jobagent.skills.repository.SkillEvidenceRepository;
import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import com.alexs.jobagent.evaluation.requirements.service.RequirementsPolicy;
import org.jsoup.Jsoup;
import com.alexs.jobagent.source.dto.SkillsCaptureInputDTO;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

/** Supplementary public evidence is enlisted with the source, with real savepoint isolation. */
@Service
public class SkillCaptureService {
    private static final org.slf4j.Logger LOG=org.slf4j.LoggerFactory.getLogger(SkillCaptureService.class);
    private final SkillEvidenceRepository repository;
    private final TransactionTemplate nested;
    public SkillCaptureService(SkillEvidenceRepository repository,PlatformTransactionManager manager) {
        this.repository=repository;this.nested=new TransactionTemplate(manager);nested.setPropagationBehavior(TransactionDefinition.PROPAGATION_NESTED);
    }
    public void captureNew(long source,String description) {
        captureInput(source,SkillsCaptureInputDTO.content(description));
    }
    public void captureInput(long source,SkillsCaptureInputDTO input) {
        try {
            nested.executeWithoutResult(status->{
                String revision=repository.eligibleRevision(source);if(revision==null||repository.captured(source))return;
                SkillsCaptureInputDTO available=input==null?SkillsCaptureInputDTO.unavailable():input;
                String text=available.state()==SkillsCaptureInputDTO.State.CONTENT?publicText(available.content()):null;
                String state=switch(available.state()) {
                    case OVERSIZE -> "OVERSIZE";
                    case UNAVAILABLE -> "FAILED";
                    case CONTENT -> text==null||text.isBlank()?"NO_SOURCE_TEXT":"PENDING";
                };
                if(text!=null&&text.length()>RequirementsPolicy.MAX_INPUT_CHARACTERS) {text=null;state="OVERSIZE";}
                String digest=state.equals("OVERSIZE")||state.equals("FAILED")?null:new SourceDTO(Long.toString(source),revision,text).digest();
                repository.capture(source,revision,text,digest,state,RequirementsPolicy.CAPTURE);
            });
        } catch(RuntimeException failure) { LOG.warn("SKILLS_CAPTURE_FAILED"); }
    }
    public static String publicText(String raw) {
        if(raw==null)return null;
        if(raw.length()>1_000_000)return " ".repeat(RequirementsPolicy.MAX_INPUT_CHARACTERS+1);
        if(!raw.matches("(?is).*<(?:p|div|li|h[1-6]|br|script|style)(?:[ >\\t\\r\\n/]).*"))return raw;
        var doc=Jsoup.parse(raw);doc.select("script,style").remove();
        for(var item:doc.select("li")) item.prependText("- ");
        for(var block:doc.select("p,div,li,h1,h2,h3,h4,h5,h6,br,section")) {block.before("\n");block.after("\n");}
        return doc.wholeText();
    }
}
