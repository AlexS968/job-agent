package com.alexs.jobagent.skills.service;

import java.net.URI;
import java.util.Objects;
import java.time.*;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import com.alexs.jobagent.skills.repository.SkillsDigestRepository;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.SendMessageRequest;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** A durable wake-up, not a delivery receipt. Disabled by default; no new queue or token access. */
@Service
public class SkillsDigestService {
    private static final org.slf4j.Logger LOG=org.slf4j.LoggerFactory.getLogger(SkillsDigestService.class);
    private final SkillsDigestRepository repository;
    private final PlatformTransactionManager manager;
    private final ObjectProvider<SqsClient> clients;
    private final Clock clock;
    private final JsonMapper json;
    private final boolean enabled;
    private final String queue;
    public SkillsDigestService(SkillsDigestRepository repository,PlatformTransactionManager manager,ObjectProvider<SqsClient> clients,
            Clock clock,JsonMapper json,@Value("${jobagent.skills.digest.enabled:false}") boolean enabled,
            @Value("${jobagent.skills.digest.queue-url:}") String queue) {
        this.repository=repository;this.manager=manager;this.clients=clients;this.clock=clock;this.json=json;this.enabled=enabled;this.queue=queue;
    }
    public String afterBatch(Instant deadline) {
        if(!enabled)return "DISABLED";
        if(TransactionSynchronizationManager.isActualTransactionActive())throw new IllegalStateException("DIGEST_REQUIRES_NO_AMBIENT_TRANSACTION");
        if(!time(deadline,20))return "DEFERRED";
        try {
            URI uri=URI.create(queue);
            if(!"https".equals(uri.getScheme())||uri.getHost()==null||!uri.getHost().matches("sqs\\.[a-z0-9-]+\\.amazonaws\\.com")
                ||uri.getUserInfo()!=null||uri.getPort()!=-1||uri.getRawQuery()!=null||uri.getFragment()!=null||!uri.getPath().endsWith(".fifo"))return "CONFIGURATION_REQUIRED";
            // Jackson returns a node (including JSON null/missing), or throws inside the transaction.
            // Guard TransactionTemplate's nullable API contract without a redundant null branch.
            JsonNode job=Objects.requireNonNull(tx(deadline).execute(status->json.readTree(repository.next())));
            String preparation=job.path("outcome").asText();
            if(!"READY".equals(preparation))return preparation;
            if(!time(deadline,12))return "DEFERRED";
            SqsClient client=clients.getIfAvailable();if(client==null)return "CONFIGURATION_REQUIRED";
            String result="UNCERTAIN";
            try {
                var response=client.sendMessage(SendMessageRequest.builder().queueUrl(queue).messageBody(job.path("body").asText())
                    .messageGroupId(job.path("group_id").asText()).messageDeduplicationId("skills:"+job.path("id").asText()+":"+job.path("generation").asText())
                    .overrideConfiguration(c->c.apiCallTimeout(Duration.ofSeconds(5)).apiCallAttemptTimeout(Duration.ofSeconds(5))).build());
                if(response!=null&&response.messageId()!=null&&!response.messageId().isBlank())result="CONFIRMED";
            } catch(RuntimeException failure) { LOG.warn("SKILLS_DIGEST_QUEUE_UNCERTAIN"); }
            // No SQS retry here. Repeated wake-ups are safe through the durable DB claims.
            if(time(deadline,3)) {
                String outcome=result;
                tx(deadline).executeWithoutResult(status->repository.queued(job.path("id").asText(),job.path("queue_claim").asText(),outcome));
            }
            return result;
        } catch(RuntimeException failure) {LOG.warn("SKILLS_DIGEST_DEFERRED");return "DEFERRED";}
    }
    private boolean time(Instant deadline,int seconds) {return !Thread.currentThread().isInterrupted()&&clock.instant().plusSeconds(seconds).isBefore(deadline);}
    private TransactionTemplate tx(Instant deadline) {
        var tx=new TransactionTemplate(manager);tx.setTimeout((int)Math.max(1,Math.min(5,Duration.between(clock.instant(),deadline).toSeconds())));return tx;
    }
}
