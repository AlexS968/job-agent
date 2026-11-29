-- V29 already invalidates vacancy/source/link changes. Only the separately stored
-- card role-location evidence was missing. Historical evaluations remain immutable.
CREATE FUNCTION invalidate_linkedin_card_evaluation_input() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE c record;
BEGIN
    -- Visit old and new identities, including moves/removal, under the same vacancy
    -- lock used by evaluation. The unchanged replay guard lives on the trigger.
    FOR c IN
        SELECT DISTINCT changed.vacancy_id, changed.source_item_id, changed.linkedin_job_id
        FROM (VALUES
            (CASE WHEN TG_OP <> 'INSERT' THEN OLD.vacancy_id END,
             CASE WHEN TG_OP <> 'INSERT' THEN OLD.source_item_id END,
             CASE WHEN TG_OP <> 'INSERT' THEN OLD.linkedin_job_id END),
            (CASE WHEN TG_OP <> 'DELETE' THEN NEW.vacancy_id END,
             CASE WHEN TG_OP <> 'DELETE' THEN NEW.source_item_id END,
             CASE WHEN TG_OP <> 'DELETE' THEN NEW.linkedin_job_id END)
        ) changed(vacancy_id, source_item_id, linkedin_job_id)
        WHERE changed.vacancy_id IS NOT NULL ORDER BY changed.vacancy_id
    LOOP
        PERFORM id FROM vacancies WHERE id = c.vacancy_id FOR UPDATE;
        DELETE FROM vacancy_evaluation_inputs i USING source_items current_source, source_items observation
        WHERE i.vacancy_id = c.vacancy_id AND i.source_item_id = current_source.id
          AND observation.id = c.source_item_id
          AND observation.listing_namespace = 'linkedin'
          AND observation.listing_id = c.linkedin_job_id
          AND current_source.listing_namespace = 'linkedin'
          AND current_source.listing_id = c.linkedin_job_id
          AND (current_source.input_version = 'linkedin-alert-v1' AND current_source.id = c.source_item_id
            OR current_source.input_version = 'linkedin-posting-content-v1'
              AND observation.fetched_at <= current_source.fetched_at
              AND NOT EXISTS (
                SELECT 1 FROM gmail_alert_cards newer JOIN source_items newer_source ON newer_source.id = newer.source_item_id
                WHERE newer.vacancy_id = c.vacancy_id AND newer.linkedin_job_id = c.linkedin_job_id
                  AND newer_source.listing_namespace = 'linkedin' AND newer_source.listing_id = c.linkedin_job_id
                  AND newer_source.fetched_at <= current_source.fetched_at
                  AND (newer_source.fetched_at, newer_source.id) > (observation.fetched_at, observation.id)));
    END LOOP;
    RETURN NULL;
END $$;
CREATE TRIGGER linkedin_card_input_inserted AFTER INSERT OR DELETE ON gmail_alert_cards
FOR EACH ROW EXECUTE FUNCTION invalidate_linkedin_card_evaluation_input();
CREATE TRIGGER linkedin_card_input_updated AFTER UPDATE ON gmail_alert_cards
FOR EACH ROW WHEN (
    ROW(OLD.vacancy_id, OLD.source_item_id, OLD.linkedin_job_id, coalesce(OLD.advertised_location, OLD.direction_evidence))
    IS DISTINCT FROM
    ROW(NEW.vacancy_id, NEW.source_item_id, NEW.linkedin_job_id, coalesce(NEW.advertised_location, NEW.direction_evidence)))
EXECUTE FUNCTION invalidate_linkedin_card_evaluation_input();
