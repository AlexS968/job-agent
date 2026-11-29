package com.alexs.jobagent.source.exception;

/** Only fixed categories/statuses cross the adapter boundary; no provider body, token or HTTP cause. */
public class LinkedInEnrichmentException extends RuntimeException {
    private final int httpStatus;

    public LinkedInEnrichmentException(String category, int httpStatus) {
        super(category);
        this.httpStatus = httpStatus;
    }

    public int httpStatus() {
        return httpStatus;
    }
}
