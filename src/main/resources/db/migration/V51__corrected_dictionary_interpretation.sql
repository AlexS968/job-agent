-- New captures use corrected v2 interpretation. Preserve all raw evidence, history and enrollment boundaries.
-- No rescan/backfill is performed; incompatible old captures remain stored and explicitly stale.
UPDATE public.skills_config SET policy_version='matching-b-v2',
 strength_version='strength-en-de-b-v2',constraint_version='constraints-en-de-b-v2' WHERE singleton;

CREATE OR REPLACE FUNCTION public.skills_card_json(p_namespace text,p_profile text,p_source bigint) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT CASE
 WHEN w.source_id IS NULL THEN jsonb_build_object('state','NO_EVIDENCE','additionalRequirementsUnknown',true)
 WHEN w.extractor_version<>'dictionary-scanner-b-v2/rendered-text-b-v1'
  OR w.document IS NOT NULL AND w.document->>'extractionVersion' IS DISTINCT FROM 'dictionary-scanner-b-v2'
 THEN jsonb_build_object('state','STALE','additionalRequirementsUnknown',true)
 WHEN w.status<>'READY' THEN jsonb_build_object('state',w.status,'additionalRequirementsUnknown',true)
 WHEN c.source_id IS NULL OR c.inventory_revision IS DISTINCT FROM coalesce(h.revision,'00000000-0000-0000-0000-000000000000'::uuid)
   OR c.dictionary_version IS DISTINCT FROM cfg.dictionary_version OR c.policy_version IS DISTINCT FROM cfg.policy_version
   OR c.strength_version IS DISTINCT FROM cfg.strength_version OR c.constraint_version IS DISTINCT FROM cfg.constraint_version
 THEN jsonb_build_object('state','PENDING','additionalRequirementsUnknown',true)
 ELSE jsonb_build_object('state','CURRENT','summary',c.result->'summary','additionalRequirementsUnknown',c.result->'additionalRequirementsUnknown',
  'observedIncompleteGroups',c.result->'observedIncompleteGroups','sourceStatus',c.result->'status','inventoryRevision',coalesce(h.revision,'00000000-0000-0000-0000-000000000000'::uuid))
 END
 FROM public.skills_config cfg
 LEFT JOIN public.skill_public_requirements w ON w.source_id=p_source
 LEFT JOIN public.skill_inventory_heads h ON h.namespace=p_namespace
 LEFT JOIN public.skill_comparisons c ON c.namespace=p_namespace AND c.profile_id=p_profile AND c.source_id=p_source
 WHERE cfg.singleton
$$;
