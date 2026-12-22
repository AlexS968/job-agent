package com.alexs.jobagent.skills.llm;

import java.time.Duration;
import java.util.function.Consumer;
import org.junit.jupiter.api.Test;
import software.amazon.awssdk.auth.credentials.DefaultCredentialsProvider;
import software.amazon.awssdk.core.client.config.ClientOverrideConfiguration;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.regions.providers.DefaultAwsRegionProviderChain;
import software.amazon.awssdk.services.secretsmanager.SecretsManagerClient;
import software.amazon.awssdk.services.secretsmanager.SecretsManagerClientBuilder;
import software.amazon.awssdk.services.secretsmanager.model.GetSecretValueRequest;
import software.amazon.awssdk.services.secretsmanager.model.GetSecretValueResponse;
import tools.jackson.databind.json.JsonMapper;
import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class AdvisoryCredentialTest {
    private static final String ARN="arn:aws:secretsmanager:us-east-1:123456789012:secret:synthetic";
    private static final String KEY="sk-ant-synthetic_key_0000";
    private final JsonMapper json=new JsonMapper();

    @Test void disabledCredentialNeverResolvesRegionOrCreatesClient() {
        try(var credentials=mockStatic(DefaultCredentialsProvider.class);
            var regions=mockStatic(DefaultAwsRegionProviderChain.class);
            var secrets=mockStatic(SecretsManagerClient.class)) {
            assertNull(new AdvisoryCredential(" ",json).availableKey());
            credentials.verifyNoInteractions();regions.verifyNoInteractions();secrets.verifyNoInteractions();
        }
    }

    @Test @SuppressWarnings("unchecked") void defaultResolutionUsesExactSecretAndClosesResourcesForEveryOutcome() {
        var credentialBuilder=mock(DefaultCredentialsProvider.Builder.class);
        var credentials=mock(DefaultCredentialsProvider.class);
        when(credentialBuilder.build()).thenReturn(credentials);
        var regionBuilder=mock(DefaultAwsRegionProviderChain.Builder.class);
        var regions=mock(DefaultAwsRegionProviderChain.class);
        when(regionBuilder.build()).thenReturn(regions);when(regions.getRegion()).thenReturn(Region.US_EAST_1);
        var builder=mock(SecretsManagerClientBuilder.class);
        var client=mock(SecretsManagerClient.class);
        when(builder.credentialsProvider(credentials)).thenReturn(builder);
        when(builder.region(Region.US_EAST_1)).thenReturn(builder);
        when(builder.overrideConfiguration(any(Consumer.class))).thenAnswer(call->{
            Consumer<ClientOverrideConfiguration.Builder> configure=call.getArgument(0);
            var config=ClientOverrideConfiguration.builder();configure.accept(config);
            assertEquals(Duration.ofSeconds(5),config.build().apiCallTimeout().orElseThrow());
            assertEquals(Duration.ofSeconds(3),config.build().apiCallAttemptTimeout().orElseThrow());
            return builder;
        });
        when(builder.build()).thenReturn(client);
        var response=new java.util.concurrent.atomic.AtomicReference<String>();
        when(client.getSecretValue(any(Consumer.class))).thenAnswer(call->{
            Consumer<GetSecretValueRequest.Builder> request=call.getArgument(0);
            var requested=GetSecretValueRequest.builder();request.accept(requested);
            assertEquals(ARN,requested.build().secretId());
            return GetSecretValueResponse.builder().secretString(response.get()).build();
        });
        try(var credentialFactory=mockStatic(DefaultCredentialsProvider.class);
            var regionFactory=mockStatic(DefaultAwsRegionProviderChain.class);
            var clientFactory=mockStatic(SecretsManagerClient.class)) {
            credentialFactory.when(DefaultCredentialsProvider::builder).thenReturn(credentialBuilder);
            regionFactory.when(DefaultAwsRegionProviderChain::builder).thenReturn(regionBuilder);
            clientFactory.when(SecretsManagerClient::builder).thenReturn(builder);
            var credential=new AdvisoryCredential(ARN,json);
            response.set(KEY);assertEquals(KEY,credential.availableKey());
            response.set(" {\"api_key\":\""+KEY+"\"}");assertEquals(KEY,credential.availableKey());
            for(String value:new String[]{null,"invalid","{}","{broken"}) {
                response.set(value);assertNull(credential.availableKey());
            }
            doThrow(new IllegalStateException("synthetic unavailable")).when(client).getSecretValue(any(Consumer.class));
            assertNull(credential.availableKey());
            verify(client,times(7)).close();verify(credentials,times(7)).close();
            verify(builder,times(7)).credentialsProvider(credentials);verify(builder,times(7)).region(Region.US_EAST_1);
            verify(regions,times(7)).getRegion();
        }
    }
}
