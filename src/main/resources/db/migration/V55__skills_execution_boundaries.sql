-- Restrict only the exact A+B function contracts; preserve data, defaults and memberships.
-- PUBLIC, named default grants and parent-role grants are independent access paths.
-- Owner-only delegates remain usable from the SECURITY DEFINER public entry points.
DO $acl$
DECLARE item record; fn regprocedure; owner_id oid; grantee record; runtime record;
BEGIN
 FOR item IN SELECT * FROM (VALUES
 ('public.telegram_browse_process(jsonb)','job_agent_telegram_worker'),
 ('public.telegram_browse_reconcile(jsonb)','job_agent_telegram_worker'),
 ('public.telegram_browse_claim(jsonb)','job_agent_telegram_worker'),
 ('public.telegram_browse_complete(jsonb)','job_agent_telegram_worker'),
 ('public.telegram_browse_process_v52(jsonb)',NULL::text),
 ('public.telegram_browse_reconcile_v52(jsonb)',NULL::text),
 ('public.telegram_browse_claim_v52(jsonb)',NULL::text),
 ('public.telegram_browse_complete_v52(jsonb)',NULL::text),
 ('public.skills_immutable_history()',NULL::text),
 ('public.skills_raw_immutable()',NULL::text),
 ('public.skills_actor(text,text,text,text)',NULL::text),
 ('public.skills_card_json(text,text,bigint)',NULL::text),
 ('public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)','job_agent_feedback_writer'),
 ('public.skills_interest_sources(text,text,text)',NULL::text),
 ('public.skills_read(text,text,text,text,jsonb,text)','job_agent_page_reader'),
 ('public.skills_refresh_scopes()','job_agent_app'),
 ('public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)',NULL::text),
 ('public.skills_digest_assessed(text,jsonb)',NULL::text),
 ('public.skills_digest_candidates(text)',NULL::text),
 ('public.skills_digest_fresh(uuid)',NULL::text),
 ('public.skills_digest_expire(uuid)',NULL::text),
 ('public.skills_digest_cancel(uuid)',NULL::text),
 ('public.skills_digest_next()','job_agent_app'),
 ('public.skills_digest_queued(uuid,uuid,text)','job_agent_app'),
 ('public.skills_digest_dispatch(jsonb,text)',NULL::text),
 ('public.skills_digest_resolve(uuid,uuid,uuid,text,text,bigint)',NULL::text)
 ) expected(signature,caller) LOOP
  fn:=to_regprocedure(item.signature);
  IF fn IS NULL THEN RAISE EXCEPTION 'V55_MISSING_FUNCTION: %',item.signature; END IF;
  SELECT proowner INTO owner_id FROM pg_proc WHERE oid=fn;
  IF EXISTS(SELECT FROM pg_roles WHERE oid=owner_id AND rolname IN
    ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')) THEN
   RAISE EXCEPTION 'V55_UNEXPECTED_RUNTIME_OWNER: %',item.signature;
  END IF;
  EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM PUBLIC',fn);
  FOR grantee IN SELECT DISTINCT r.rolname FROM pg_proc p
   CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
   JOIN pg_roles r ON r.oid=a.grantee
   WHERE p.oid=fn AND a.privilege_type='EXECUTE' AND a.grantee<>owner_id
     AND r.rolname IS DISTINCT FROM item.caller LOOP
   EXECUTE format('REVOKE EXECUTE ON FUNCTION %s FROM %I',fn,grantee.rolname);
  END LOOP;
  IF item.caller IS NOT NULL AND to_regrole(item.caller) IS NOT NULL THEN
   EXECUTE format('REVOKE GRANT OPTION FOR EXECUTE ON FUNCTION %s FROM %I',fn,item.caller);
   EXECUTE format('GRANT EXECUTE ON FUNCTION %s TO %I',fn,item.caller);
  END IF;
  IF EXISTS(SELECT FROM pg_proc p
    CROSS JOIN LATERAL aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
    WHERE p.oid=fn AND a.privilege_type='EXECUTE' AND a.grantee<>owner_id
    AND (item.caller IS NULL OR a.grantee IS DISTINCT FROM to_regrole(item.caller) OR a.is_grantable)) THEN
   RAISE EXCEPTION 'V55_UNEXPECTED_EXECUTE_GRANT: %',item.signature;
  END IF;
  -- Revoking a child grant cannot deny owner/allowed-caller membership. Fail closed;
  -- do not change unrelated role membership or remove the intended caller's access.
  FOR runtime IN SELECT oid,rolname FROM pg_roles WHERE rolname IN
   ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')
   AND rolname IS DISTINCT FROM item.caller LOOP
   IF has_function_privilege(runtime.oid,fn,'EXECUTE') THEN
    RAISE EXCEPTION 'V55_INHERITED_EXECUTE: % %',runtime.rolname,item.signature;
   END IF;
  END LOOP;
 END LOOP;
END $acl$;
