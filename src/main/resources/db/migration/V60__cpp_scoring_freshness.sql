-- Private interpretation correction only; no formula, capture or owner-data rewrite.
INSERT INTO public.skill_match_rules(version,rules)
 SELECT 'skill-requirements-v2.2',jsonb_set(rules,'{version}','"skill-requirements-v2.2"')
 FROM public.skill_match_rules WHERE version='skill-requirements-v2.1';
DO $upgrade$
DECLARE signature text; definition text; anchor text; expected integer;
BEGIN
 IF (SELECT count(*) FROM public.skill_match_rules WHERE version='skill-requirements-v2.2')<>1 THEN
  RAISE EXCEPTION 'V60_RULES_PREDECESSOR';
 END IF;
 FOR signature,expected IN SELECT * FROM (VALUES
  ('public.skills_match_classification(text,text)',1),
  ('public.skills_match_dependencies(text,jsonb)',1),
  ('public.skills_match_requirement_context(public.skill_match_calculations)',1)
 ) signatures(signature,expected) LOOP
  definition:=pg_get_functiondef(signature::regprocedure);
  anchor:='skill-requirements-v2.1';
  IF (length(definition)-length(replace(definition,anchor,'')))/length(anchor)<>expected THEN
   RAISE EXCEPTION 'V60_VERSION_PREDECESSOR: %',signature;
  END IF;
  definition:=replace(definition,anchor,'skill-requirements-v2.2');
  IF signature='public.skills_match_requirement_context(public.skill_match_calculations)' THEN
   definition:=replace(definition, 'SELECT c.dependencies',
    'SELECT c.requirement_snapshot->>''extractionVersion''=''skill-requirements-v2.2'' AND c.dependencies');
   IF strpos(definition,'c.requirement_snapshot->>''extractionVersion''')=0 THEN
    RAISE EXCEPTION 'V60_CONTEXT_PREDECESSOR';
   END IF;
  END IF;
  EXECUTE definition;
 END LOOP;
 signature:='public.skills_match_fresh(public.skill_match_calculations)';
 definition:=pg_get_functiondef(signature::regprocedure);
 anchor:='SELECT c.dependencies IS NOT NULL';
 IF (length(definition)-length(replace(definition,anchor,'')))/length(anchor)<>1 THEN
  RAISE EXCEPTION 'V60_FRESH_PREDECESSOR';
 END IF;
 EXECUTE replace(definition,anchor,
  'SELECT coalesce(c.requirement_snapshot->>''extractionVersion''=''skill-requirements-v2.2'',false) AND c.dependencies IS NOT NULL');
END $upgrade$;
