package com.alexs.jobagent.skills.llm;

import java.time.Duration;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Component;
import software.amazon.awssdk.services.secretsmanager.SecretsManagerClient;
import tools.jackson.databind.json.JsonMapper;

/** Lazy, optional task-role access. Normal batch startup never requires the provider secret. */
@Component
public class AdvisoryCredential {
    private final String arn;
    private final JsonMapper json;
    public AdvisoryCredential(@Value("${JOBAGENT_LLM_SECRET_ARN:}") String arn,JsonMapper json){this.arn=arn;this.json=json;}
    public String availableKey() {
        if(arn.isBlank())return null;
        try(var client=SecretsManagerClient.builder().overrideConfiguration(c->c.apiCallTimeout(Duration.ofSeconds(5))
                    .apiCallAttemptTimeout(Duration.ofSeconds(3))).build()) {
            String value=client.getSecretValue(r->r.secretId(arn)).secretString();
            if(value!=null&&value.stripLeading().startsWith("{"))value=json.readTree(value).path("api_key").asString();
            return value!=null&&value.matches("sk-ant-[A-Za-z0-9_-]{10,250}")?value:null;
        } catch(RuntimeException unavailable) {return null;}
    }
}
