package com.alexs.jobagent.source.service;

import com.alexs.jobagent.source.entity.SourceItemEntity;
import com.alexs.jobagent.source.repository.SourceObservationRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import tools.jackson.databind.json.JsonMapper;

@Service
public class SourceObservationService {
    private final SourceObservationRepository repository;
    private final SourceDateNormalizer normalizer;
    private final JsonMapper json;

    public SourceObservationService(SourceObservationRepository repository, SourceDateNormalizer normalizer, JsonMapper json) {
        this.repository = repository; this.normalizer = normalizer; this.json = json;
    }

    public void recordObservation(SourceItemEntity snapshot) {
        if (!TransactionSynchronizationManager.isActualTransactionActive()) {
            throw new IllegalStateException("Observation metadata requires the source transaction");
        }
        repository.append(snapshot, json.writeValueAsString(normalizer.normalize(snapshot.inputVersion(),
                json.readTree(snapshot.rawPayload()), snapshot.fetchedAt())));
    }
}
