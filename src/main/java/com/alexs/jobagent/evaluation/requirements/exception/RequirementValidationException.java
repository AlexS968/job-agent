package com.alexs.jobagent.evaluation.requirements.exception;

/** Constant public-safe code; never incorporates source text or provider content. */
public final class RequirementValidationException extends IllegalArgumentException {
    public RequirementValidationException(String category) { super(category); }
}
