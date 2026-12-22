"""V55 additive skills ACLs. No account/bootstrap/credential or AWS authority changes."""

MINIMUM_SCHEMA = 59
READER_FUNCTION = "public.skills_read(text,text,text,text,jsonb,text)"
WRITER_FUNCTION = "public.skills_inventory_write(text,text,text,uuid,uuid,uuid,jsonb)"
RANK_FUNCTION = "public.skills_match_order(text,text,text)"
V2_WRITER_FUNCTION = "public.skills_match_write(text,text,jsonb)"
APP_GRANTS = (
 'GRANT EXECUTE ON FUNCTION public.skills_match_dependency_hash(jsonb) TO job_agent_app;',
    'GRANT SELECT (namespace,skill_id,request_id) ON public.skill_match_classifications TO job_agent_app;',
    'GRANT SELECT (namespace,profile_id,last_source) ON public.skill_match_refresh_progress TO job_agent_app;',
    'GRANT INSERT (namespace,profile_id,last_source) ON public.skill_match_refresh_progress TO job_agent_app;',
    'GRANT UPDATE (last_source) ON public.skill_match_refresh_progress TO job_agent_app;',
    'GRANT SELECT (id,dependencies,requirement_snapshot,owner_snapshot,result,valid_since,computed_at,dependency_hash) ON public.skill_match_calculations TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_match_fence(text,uuid) TO job_agent_app;',
    'GRANT INSERT (dependencies) ON public.skill_match_calculations TO job_agent_app;',
    'GRANT SELECT (id,title,content_digest) ON public.vacancies TO job_agent_app;',
    'GRANT SELECT (vacancy_id,source_item_id) ON public.vacancy_evaluation_inputs TO job_agent_app;',
    'GRANT SELECT (id,source_namespace,input_version,content_digest) ON public.source_items TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_match_dependencies(text,jsonb) TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_match_fresh(public.skill_match_calculations) TO job_agent_app;',
    'GRANT EXECUTE ON FUNCTION public.skills_match_population(text,text,bigint,uuid,boolean) TO job_agent_app;',
    'GRANT SELECT (namespace,revision,activated_at) ON public.skill_match_accounts TO job_agent_app;',
    'GRANT SELECT (namespace,skill_id,request_id) ON public.skill_match_current TO job_agent_app;',
    'GRANT SELECT (namespace,request_id,request,created_at,revision) ON public.skill_match_events TO job_agent_app;',
    'GRANT SELECT (namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,valid_through) ON public.skill_match_calculations TO job_agent_app;',
    'GRANT INSERT (namespace,profile_id,source_id,source_revision,inventory_revision,formula_version,dictionary_version,requirement_snapshot,owner_snapshot,result,valid_since,valid_through) ON public.skill_match_calculations TO job_agent_app;',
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
EXECUTION_CONTRACT = (
 ("public.skills_vacancy_exclusions(text,text,bigint[])",None),
 ("public.skills_vacancy_exclusion(text,text,bigint)",None),
 ("public.telegram_selection_before_skills(text,text,bigint,uuid,boolean)",None),
 ("public.telegram_selection(text,text,bigint,uuid,boolean)",None),
 ("public.skills_match_dependency_hash(jsonb)","job_agent_app"),
 ("public.skills_match_classification(text,text)",None),
 ("public.skills_match_fence(text,uuid)", "job_agent_app"),
 ("public.skills_match_dependencies(text,jsonb)", "job_agent_app"),
 ("public.skills_match_fresh(public.skill_match_calculations)", "job_agent_app"),
 ("public.skills_match_population(text,text,bigint,uuid,boolean)", "job_agent_app"),
 ("public.skills_match_requirement_context(public.skill_match_calculations)", None),
 ("public.skills_comparison_view_before_dependencies(text,text,bigint,boolean,integer,integer,integer)", None),
(RANK_FUNCTION, "job_agent_page_reader"),
 ("public.skills_match_ranking(text,text)",None), (V2_WRITER_FUNCTION, 'job_agent_feedback_writer'),
 ('public.telegram_browse_process(jsonb)', 'job_agent_telegram_worker'),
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


ADVISORY_EXECUTION_CONTRACT = (
    ("public.skill_llm_normalize(text)","job_agent_app"),
    ("public.skill_llm_resolve(text)","job_agent_app"),
    ("public.skill_llm_queue_state(bigint)","job_agent_app"),
    ("public.skill_llm_activation_fence()",None),
    ("public.skill_llm_enqueue()",None),
    ("public.skill_llm_current_source(text,text,bigint,bigint)",None),
    ("public.skill_llm_effective_extraction(bigint,bigint)","job_agent_app"),
    ("public.skill_llm_read(text,text,text,bigint,bigint,integer,integer)","job_agent_page_reader"),
    ("public.skill_llm_dictionary_write(text,text,jsonb)","job_agent_feedback_writer"),
)
ADVISORY_APP_GRANTS = (
    'GRANT SELECT (created_at) ON public.source_items TO job_agent_app;',
    'GRANT SELECT (source_item_id,policy_version,decision) ON public.vacancy_candidate_assessments TO job_agent_app;',
    'GRANT SELECT (singleton,enabled,source_ceiling,price_reviewed_through,daily_micro_usd,monthly_micro_usd,request_micro_usd,dictionary_revision,validation_attempt_limit,first_activated_at,provider_resume_at) ON public.skill_llm_settings TO job_agent_app;',
    'GRANT SELECT (id,source_id,source_revision,source_digest,configuration,status,reason,claim,lease_until,retry_after,document,created_at,finished_at) ON public.skill_llm_work TO job_agent_app;',
    'GRANT SELECT (period,reserved_micro_usd,estimated_micro_usd) ON public.skill_llm_budget TO job_agent_app;',
    'GRANT SELECT (claim,work_id,day_period,month_period,reserved_micro_usd,outcome,reason,estimated_micro_usd,input_tokens,output_tokens,provider_request_id,latency_millis,started_at,finished_at) ON public.skill_llm_attempts TO job_agent_app;',
    'GRANT SELECT (namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title,computed_at) ON public.skill_llm_comparisons TO job_agent_app;',
    'GRANT UPDATE (configuration,status,reason,claim,lease_until,retry_after,document,finished_at) ON public.skill_llm_work TO job_agent_app;',
    'GRANT INSERT (period) ON public.skill_llm_budget TO job_agent_app;',
    'GRANT UPDATE (reserved_micro_usd,estimated_micro_usd) ON public.skill_llm_budget TO job_agent_app;',
    'GRANT INSERT (claim,work_id,day_period,month_period,reserved_micro_usd) ON public.skill_llm_attempts TO job_agent_app;',
    'GRANT UPDATE (outcome,reason,estimated_micro_usd,input_tokens,output_tokens,provider_request_id,latency_millis,finished_at) ON public.skill_llm_attempts TO job_agent_app;',
    'GRANT INSERT (namespace,profile_id,work_id,dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title) ON public.skill_llm_comparisons TO job_agent_app;',
    'GRANT UPDATE (dictionary_revision,inventory_revision,result,context_source_id,context_source_revision,context_title,computed_at) ON public.skill_llm_comparisons TO job_agent_app;',
)


def execution_boundary_sql():
    """Reject direct/PUBLIC and effective inherited access beyond the reviewed callers."""
    rows = ",".join("('%s',%s)" % (signature, "'%s'" % caller if caller else "NULL::text")
                    for signature, caller in EXECUTION_CONTRACT + ADVISORY_EXECUTION_CONTRACT)
    return """WITH expected(signature,caller) AS (VALUES """ + rows + """),
    functions AS (SELECT e.*,p.oid,p.proowner,p.proacl FROM expected e
      LEFT JOIN pg_proc p ON p.oid=to_regprocedure(e.signature))
    SELECT NOT EXISTS(SELECT FROM functions f WHERE (f.oid IS NULL AND (f.signature NOT LIKE 'public.skill_llm_%' OR to_regclass('public.skill_llm_settings') IS NOT NULL)) OR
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
                            ("job_agent_feedback_writer", WRITER_FUNCTION),
                            ("job_agent_feedback_writer", V2_WRITER_FUNCTION), ("job_agent_page_reader", RANK_FUNCTION)):
        feedback.execute(rds, cluster, migrator,
                         f"GRANT EXECUTE ON FUNCTION {signature} TO {role}")

    state = feedback.execute(rds, cluster, migrator, "SELECT boundary::text FROM (" + execution_boundary_sql() + ") result(boundary)")
    if feedback.base.one_text(state) not in ("true", "t"):
        raise RuntimeError("Skills function execution boundary differs from the skills ACL contract")
