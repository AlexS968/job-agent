-- Legacy rows retain their original assessment identity and remain unattributed.
ALTER TABLE review_feedback
    ALTER COLUMN evaluation_id DROP NOT NULL,
    ALTER COLUMN profile_version DROP NOT NULL,
    ALTER COLUMN vacancy_revision DROP NOT NULL,
    ADD COLUMN owner_subject varchar(128),
    ADD COLUMN source_item_id bigint REFERENCES source_items(id),
    ADD COLUMN context_version varchar(20),
    ADD COLUMN context_hash char(64),
    ADD COLUMN review_context jsonb;

ALTER TABLE review_feedback ADD CONSTRAINT review_feedback_context CHECK ((
    (context_version IS NULL AND owner_subject IS NULL AND source_item_id IS NULL
        AND context_hash IS NULL AND review_context IS NULL
        AND evaluation_id IS NOT NULL AND profile_version IS NOT NULL AND vacancy_revision IS NOT NULL)
    OR (context_version = 'review-v1' AND owner_subject ~ '^[A-Za-z0-9_-]{1,128}$'
        AND source_item_id IS NOT NULL AND context_hash ~ '^[0-9a-f]{64}$'
        AND jsonb_typeof(review_context) = 'object' AND octet_length(review_context::text) <= 2048
        AND review_context ?& ARRAY['version','owner','profile','vacancy','source','namespace','inputVersion',
            'contentDigest','profileVersion','criteriaHash','evaluation','revision','evaluationState',
            'inputFingerprint','displayHash','policyVersion','countryPolicy']
        AND review_context - ARRAY['version','owner','profile','vacancy','source','namespace','inputVersion',
            'contentDigest','profileVersion','criteriaHash','evaluation','revision','evaluationState',
            'inputFingerprint','displayHash','policyVersion','countryPolicy'] = '{}'::jsonb
        AND review_context->>'version' = context_version AND review_context->>'owner' = owner_subject
        AND review_context->>'profile' = profile_id AND review_context->>'vacancy' = vacancy_id::text
        AND review_context->>'source' = source_item_id::text
        AND review_context->'evaluation' = coalesce(to_jsonb(evaluation_id),'null'::jsonb)
        AND review_context->'revision' = coalesce(to_jsonb(vacancy_revision::text),'null'::jsonb)
        AND review_context->'profileVersion' = coalesce(to_jsonb(profile_version),'null'::jsonb)
        AND CASE WHEN profile_version IS NULL THEN review_context->'criteriaHash' = 'null'::jsonb
            ELSE review_context->>'criteriaHash' ~ '^[0-9a-f]{64}$' END
        AND review_context->>'displayHash' ~ '^[0-9a-f]{64}$'
        AND review_context->>'evaluationState' IN ('CURRENT','STALE','NOT_EVALUATED','INPUT_REFRESH_REQUIRED')
        AND ((evaluation_id IS NOT NULL AND vacancy_revision IS NOT NULL AND profile_version IS NOT NULL
                AND review_context->>'evaluationState' = 'CURRENT')
             OR (evaluation_id IS NULL AND vacancy_revision IS NULL AND review_context->>'evaluationState' <> 'CURRENT'))
        AND context_hash = encode(sha256(convert_to(review_context::text,'UTF8')),'hex'))
) IS TRUE);
CREATE INDEX review_feedback_owner_latest ON review_feedback(owner_subject,profile_id,vacancy_id,id DESC);
