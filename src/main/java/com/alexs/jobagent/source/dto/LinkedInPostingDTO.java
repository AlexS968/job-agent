package com.alexs.jobagent.source.dto;

import java.time.Instant;

/** Provider claims, not verified employer identity or legal work authorization. */
public record LinkedInPostingDTO(String jobId, String title, String company, String location,
                                String description, String applicationUrl, Instant providerTimestamp,
                                String postedDate, String postedRelative, String datePrecision,
                                String arrangement, Boolean applicationAvailability, String descriptionSource,
                                SkillsCaptureInputDTO skillsCaptureInput) {
    public LinkedInPostingDTO(String jobId,String title,String company,String location,String description,String applicationUrl,
            Instant providerTimestamp,String postedDate,String postedRelative,String datePrecision,String arrangement,
            Boolean applicationAvailability,String descriptionSource) {
        this(jobId,title,company,location,description,applicationUrl,providerTimestamp,postedDate,postedRelative,datePrecision,
            arrangement,applicationAvailability,descriptionSource,SkillsCaptureInputDTO.content(description));
    }
}
