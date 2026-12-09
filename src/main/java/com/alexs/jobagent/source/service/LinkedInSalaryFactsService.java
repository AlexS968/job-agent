package com.alexs.jobagent.source.service;

import com.alexs.jobagent.source.repository.LinkedInSalaryFactsRepository;
import org.springframework.stereotype.Service;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.TransactionDefinition;
import org.springframework.transaction.support.TransactionTemplate;

/** Enrollment is authoritative; supplementary facts failures never requeue acquisition. */
@Service
public class LinkedInSalaryFactsService {
    private static final org.slf4j.Logger LOGGER = org.slf4j.LoggerFactory.getLogger(LinkedInSalaryFactsService.class);
    private final LinkedInSalaryFactsRepository repository;
    private final LinkedInSalaryFactsExtractor extractor;
    private final TransactionTemplate write;
    public LinkedInSalaryFactsService(LinkedInSalaryFactsRepository repository, LinkedInSalaryFactsExtractor extractor,
                                     PlatformTransactionManager transactions) {
        this.repository=repository; this.extractor=extractor;
        write=new TransactionTemplate(transactions);
        write.setPropagationBehavior(TransactionDefinition.PROPAGATION_NESTED);
    }
    public void storeNew(long sourceId, String raw) {
        try {
            String facts=extractor.extract(raw).toString();
            write.executeWithoutResult(status -> repository.insert(sourceId,facts));
        } catch (RuntimeException failure) {
            LOGGER.warn("LINKEDIN_SALARY_FACTS_STORE_FAILED");
        }
    }
}
