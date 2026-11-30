package com.alexs.jobagent.evaluation.exception;

public class StoredReassessmentDeadlineException extends RuntimeException {
    public StoredReassessmentDeadlineException() {
        super("Stored reassessment deadline reached");
    }
}
