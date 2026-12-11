"""V55 additive skills ACLs. No account/bootstrap/credential or AWS authority changes."""

MINIMUM_SCHEMA = 55
READER_FUNCTION = "public.skills_read(text,text,text,text,jsonb,text)"
WRITER_FUNCTION = "public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)"
APP_GRANTS = (
    'GRANT EXECUTE ON FUNCTION public.skills_digest_next() TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_digest_queued(uuid,uuid,text) TO job_agent_app;',
    'GRANT SELECT (singleton,source_ceiling,dictionary_version,policy_version,strength_version,constraint_version,digest_enabled,digest_timezone) ON public.skills_config TO job_agent_app;',
    'GRANT SELECT (version,payload) ON public.skill_dictionary_versions TO job_agent_app;',
    'GRANT SELECT (id,name,kind,aliases,active,created_version,lineage) ON public.skill_dictionary TO job_agent_app;',
    'GRANT SELECT (namespace,revision) ON public.skill_inventory_heads TO job_agent_app;',
    'GRANT SELECT (id,namespace,skill_id,payload,remap_from) ON public.skill_assessments TO job_agent_app;',
    'GRANT SELECT (namespace,skill_id,assessment_id) ON public.skill_inventory_current TO job_agent_app;',
    'GRANT SELECT (namespace,profile_id,requested_at) ON public.skill_refresh_requests TO job_agent_app;',
    'GRANT SELECT (source_id,source_revision,source_text,source_digest,status,document,derived_dictionary,derived_strength,derived_constraints,extractor_version,error_category,created_at) ON public.skill_public_requirements TO job_agent_app;',
    'GRANT SELECT (source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence) ON public.skill_public_facts TO job_agent_app;',
    'GRANT SELECT (namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;',
    'GRANT INSERT (source_id,source_revision,source_text,source_digest,status,extractor_version) ON public.skill_public_requirements TO job_agent_app;',
    'GRANT INSERT (source_id,skill_id,dictionary_version,strength_version,constraint_version,strength,role,evidence) ON public.skill_public_facts TO job_agent_app;',
    'GRANT INSERT (namespace,profile_id,source_id,inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;',
    'GRANT UPDATE (status,document,error_category,derived_dictionary,derived_strength,derived_constraints) ON public.skill_public_requirements TO job_agent_app;',
    'GRANT UPDATE (inventory_revision,dictionary_version,policy_version,strength_version,constraint_version,result,completed_at) ON public.skill_comparisons TO job_agent_app;',
    'GRANT DELETE ON public.skill_public_facts,public.skill_refresh_requests TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_refresh_scopes() TO job_agent_app;',
)



# Exact signatures only. None means migrator/owner-only, including private browse delegates.
EXECUTION_CONTRACT = (('public.telegram_browse_process(jsonb)', 'job_agent_telegram_worker'),
 ('public.telegram_browse_reconcile(jsonb)', 'job_agent_telegram_worker'),
 ('public.telegram_browse_claim(jsonb)', 'job_agent_telegram_worker'),
 ('public.telegram_browse_complete(jsonb)', 'job_agent_telegram_worker'),
 ('public.telegram_browse_process_v52(jsonb)', None),
 ('public.telegram_browse_reconcile_v52(jsonb)', None),
 ('public.telegram_browse_claim_v52(jsonb)', None),
 ('public.telegram_browse_complete_v52(jsonb)', None),
 ('public.skills_immutable_history()', None),
 ('public.skills_raw_immutable()', None),
 ('public.skills_actor(text,text,text,text)', None),
 ('public.skills_card_json(text,text,bigint)', None),
 ('public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)',
  'job_agent_feedback_writer'),
 ('public.skills_interest_sources(text,text,text)', None),
 ('public.skills_read(text,text,text,text,jsonb,text)', 'job_agent_page_reader'),
 ('public.skills_refresh_scopes()', 'job_agent_app'),
 ('public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer)', None),
 ('public.skills_digest_assessed(text,jsonb)', None),
 ('public.skills_digest_candidates(text)', None),
 ('public.skills_digest_fresh(uuid)', None),
 ('public.skills_digest_expire(uuid)', None),
 ('public.skills_digest_cancel(uuid)', None),
 ('public.skills_digest_next()', 'job_agent_app'),
 ('public.skills_digest_queued(uuid,uuid,text)', 'job_agent_app'),
 ('public.skills_digest_dispatch(jsonb,text)', None),
 ('public.skills_digest_resolve(uuid,uuid,uuid,text,text,bigint)', None))


def execution_boundary_sql():
    """Reject direct/PUBLIC and effective inherited access beyond the reviewed callers."""
    rows = ",".join("('%s',%s)" % (signature, "'%s'" % caller if caller else "NULL::text")
                    for signature, caller in EXECUTION_CONTRACT)
    return """WITH expected(signature,caller) AS (VALUES """ + rows + """),
    functions AS (SELECT e.*,p.oid,p.proowner,p.proacl FROM expected e
      LEFT JOIN pg_proc p ON p.oid=to_regprocedure(e.signature))
    SELECT NOT EXISTS(SELECT FROM functions f WHERE f.oid IS NULL OR
      EXISTS(SELECT FROM aclexplode(coalesce(f.proacl,acldefault('f',f.proowner))) a
       WHERE a.privilege_type='EXECUTE' AND a.grantee<>f.proowner
       AND (f.caller IS NULL OR a.grantee IS DISTINCT FROM to_regrole(f.caller) OR a.is_grantable)) OR
      EXISTS(SELECT FROM pg_roles r WHERE r.rolname IN
       ('job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker')
       AND r.rolname IS DISTINCT FROM f.caller AND has_function_privilege(r.oid,f.oid,'EXECUTE')))
    """


def upgrade(rds, cluster, migrator):
    """Use existing protected migrator access; never provision or rotate runtime roles."""
    import prepare_feedback as feedback
    feedback.verify_schema(rds, cluster, migrator, minimum=MINIMUM_SCHEMA)
    for role, signature in (("job_agent_page_reader", READER_FUNCTION),
                            ("job_agent_feedback_writer", WRITER_FUNCTION)):
        feedback.execute(rds, cluster, migrator,
                         f"GRANT EXECUTE ON FUNCTION {signature} TO {role}")

    state = feedback.execute(rds, cluster, migrator, "SELECT boundary::text FROM (" + execution_boundary_sql() + ") result(boundary)")
    if feedback.base.one_text(state) not in ("true", "t"):
        raise RuntimeError("Skills function execution boundary differs from V55")
