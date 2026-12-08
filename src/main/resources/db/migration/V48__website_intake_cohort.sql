-- Read-only website cohort classification; activation and historical data are untouched.
CREATE FUNCTION public.website_vacancy_cohort(p_vacancy bigint) RETURNS text
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT CASE WHEN NOT EXISTS(SELECT FROM public.telegram_intake_boundary) THEN 'UNAVAILABLE'
             WHEN p_vacancy IS NULL THEN 'AVAILABLE'
             WHEN public.telegram_new_arrival(p_vacancy) THEN 'CURRENT'
             ELSE 'HISTORICAL' END
$$;
REVOKE ALL ON FUNCTION public.website_vacancy_cohort(bigint) FROM PUBLIC;
DO $$ BEGIN
 IF EXISTS(SELECT FROM pg_roles WHERE rolname='job_agent_page_reader') THEN
  GRANT EXECUTE ON FUNCTION public.website_vacancy_cohort(bigint) TO job_agent_page_reader;
 END IF;
END $$;
