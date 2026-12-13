-- Read-only. Supply namespace, profile and the explicitly approved source_ids CSV.
-- Missing historical IDs/revisions remain null and are rejected by the operator.
WITH requested AS (
 SELECT unnest(string_to_array(:'source_ids',',')::bigint[]) source_id
)
SELECT jsonb_build_object('namespace',:'namespace','profile',:'profile','sources',
 jsonb_agg(jsonb_build_object('sourceId',r.source_id::text,'sourceRevision',w.source_revision,
 'previousCalculationId',c.id::text) ORDER BY r.source_id))
FROM requested r LEFT JOIN public.skill_public_requirements w ON w.source_id=r.source_id
LEFT JOIN LATERAL (
 SELECT x.id FROM public.skill_match_calculations x
 WHERE x.namespace=:'namespace' AND x.profile_id=:'profile' AND x.source_id=r.source_id
  AND x.source_revision=w.source_revision AND x.formula_version='v2.0'
 ORDER BY x.computed_at DESC,x.id DESC LIMIT 1
) c ON true;
