package com.alexs.jobagent.source.dto;

/** Supplementary input only; never used as the primary posting description or revision basis. */
public record SkillsCaptureInputDTO(String content, State state) {
    public static final int MAX_CONTENT_CHARACTERS = 1_000_000;
    public enum State { CONTENT, OVERSIZE, UNAVAILABLE }
    public SkillsCaptureInputDTO {
        java.util.Objects.requireNonNull(state);
        if(state!=State.CONTENT && content!=null)throw new IllegalArgumentException("CAPTURE_STATE_CONTENT");
        if(content!=null && content.length()>MAX_CONTENT_CHARACTERS)throw new IllegalArgumentException("CAPTURE_CONTENT_BOUND");
    }
    public static SkillsCaptureInputDTO content(String content) {
        return content!=null && content.length()>MAX_CONTENT_CHARACTERS ? oversized() : new SkillsCaptureInputDTO(content,State.CONTENT);
    }
    public static SkillsCaptureInputDTO oversized() {return new SkillsCaptureInputDTO(null,State.OVERSIZE);}
    public static SkillsCaptureInputDTO unavailable() {return new SkillsCaptureInputDTO(null,State.UNAVAILABLE);}
}
