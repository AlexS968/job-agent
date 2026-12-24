package com.alexs.jobagent.skills.llm;

import com.alexs.jobagent.evaluation.requirements.dto.RequirementDocumentDTO.SourceDTO;
import java.time.Clock;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneId;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;

@Service
public class AdvisoryRefreshService {
    private final AdvisoryRepository repository;
    private final AdvisoryGateway gateway;
    private final AdvisoryCredential credential;
    private final AdvisoryComparison projector;
    private final AdvisoryContract contract;
    private final Clock clock;
    public AdvisoryRefreshService(AdvisoryRepository repository,AdvisoryGateway gateway,AdvisoryCredential credential,
                                  AdvisoryComparison projector,Clock clock) {
        this.repository=repository;this.gateway=gateway;this.credential=credential;this.projector=projector;this.contract=new AdvisoryContract();this.clock=clock;
    }
    public record Summary(int attempts,int comparisons,long pending,boolean credentialAvailable) {}
    public Summary refreshUntil(Instant deadline) {
        if(TransactionSynchronizationManager.isActualTransactionActive())throw new IllegalStateException("LLM_AMBIENT_TRANSACTION");
        Instant end=clock.instant().plusSeconds(120);if(deadline.isBefore(end))end=deadline;
        if(!clock.instant().plusSeconds(5).isBefore(end))return new Summary(0,0,0,false);
        repository.expire();
        int attempts=0;
        var today=LocalDate.now(clock.withZone(ZoneId.of("Europe/Berlin")));
        String key=null;
        Instant screeningEnd=clock.instant().plusSeconds(15);
        if(end.minusSeconds(45).isBefore(screeningEnd))screeningEnd=end.minusSeconds(45);
        while(clock.instant().isBefore(screeningEnd)&&repository.screenNext()) { /* drain bounded free screening */ }
        if(clock.instant().plusSeconds(35).isBefore(end)&&repository.enabled(today)&&repository.pending()>0)key=credential.availableKey();
        if(key!=null) {
            while(!Thread.currentThread().isInterrupted()&&clock.instant().plusSeconds(30).isBefore(end)) {
                var claim=repository.claim(LocalDate.now(clock.withZone(ZoneId.of("Europe/Berlin"))),gateway);
                if(claim==null)break;
                var response=gateway.send(claim.request(),key);attempts++;
                AdvisoryContract.Decoded decoded=null;
                if(response.content()!=null) {
                    try {
                        var source=claim.source();var identity=new SourceDTO(Long.toString(source.sourceId()),source.revision(),source.text());
                        if(identity.digest().equals(source.digest()))decoded=contract.decode(response.content(),identity,repository.dictionary());
                        else response=response.decodeFailure("SOURCE_DIGEST_MISMATCH");
                    }catch(AdvisoryContract.ContractFailure invalid){response=response.decodeFailure(invalid.reason);}
                    catch(RuntimeException internal){response=response.decodeFailure("INTERNAL_DECODER_ERROR");}
                }
                repository.finish(claim,response,decoded);
                if(response.providerFailure()||response.estimatedCost()==null||response.estimatedCost()>claim.request().reservation()||decoded==null)break;
            }
        }
        int comparisons=refreshComparisons(end);
        return new Summary(attempts,comparisons,repository.pending(),key!=null);
    }
    private int refreshComparisons(Instant end) {
        int count=0;
        while(!Thread.currentThread().isInterrupted()&&clock.instant().plusSeconds(5).isBefore(end)&&repository.compareNext(projector))count++;
        return count;
    }
}
