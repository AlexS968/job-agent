-- Extend only the configurable cumulative pilot ceiling. Preserve all settings and history.
DO $$
BEGIN
 IF NOT EXISTS(SELECT FROM pg_catalog.pg_constraint
  WHERE conrelid='public.skill_llm_settings'::regclass
   AND conname='skill_llm_settings_validation_attempt_limit_check'
   AND contype='c'
   AND pg_catalog.pg_get_constraintdef(oid)='CHECK (((validation_attempt_limit >= 1) AND (validation_attempt_limit <= 3)))') THEN
  RAISE EXCEPTION 'UNEXPECTED_ADVISORY_VALIDATION_CEILING';
 END IF;
END $$;
ALTER TABLE public.skill_llm_settings
 DROP CONSTRAINT skill_llm_settings_validation_attempt_limit_check,
 ADD CONSTRAINT skill_llm_settings_validation_attempt_limit_check CHECK (validation_attempt_limit BETWEEN 1 AND 12);
