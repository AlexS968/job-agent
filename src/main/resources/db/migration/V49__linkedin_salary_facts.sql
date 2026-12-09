ALTER TABLE public.linkedin_enrichment_work ADD COLUMN salary_facts_eligible boolean NOT NULL DEFAULT false;

-- Add a separately versioned source-fact contract; never extract or update historical rows.
ALTER TABLE public.source_item_facts DROP CONSTRAINT source_item_facts_facts_check;
ALTER TABLE public.source_item_facts ADD CONSTRAINT source_item_facts_facts_check CHECK (
 jsonb_typeof(facts)='object' AND facts->>'version' IS NOT NULL
 AND facts->>'version' IN ('himalayas-facts-v1','linkedin-salary-facts-v2')
 AND octet_length(facts::text)<=64000);

-- V43 selection and V45 card are the exact prior definitions. Fail closed on any
-- unexpected token cardinality, rather than installing a partially revised contract.
DO $migration$
DECLARE fn regproc; definition text; revised text; expected integer[];
 old_tokens text[]:=ARRAY[
  $t$'rules-linkedin-location-v1'$t$,
  $t$si.input_version = 'linkedin-posting-content-v1'$t$,
  $t$si.input_version='linkedin-posting-content-v1'$t$,
  $t$IN ('linkedin-alert-v1','linkedin-posting-content-v1')$t$,
  $t$facts.facts AS source_facts$t$];
 new_tokens text[]:=ARRAY[
  $t$(SELECT CASE WHEN policy_source.input_version='linkedin-posting-content-v2' THEN 'rules-linkedin-salary-v2' ELSE 'rules-linkedin-location-v1' END FROM public.source_items policy_source WHERE policy_source.id=e.source_item_id)$t$,
  $t$si.input_version IN ('linkedin-posting-content-v1','linkedin-posting-content-v2')$t$,
  $t$si.input_version IN ('linkedin-posting-content-v1','linkedin-posting-content-v2')$t$,
  $t$IN ('linkedin-alert-v1','linkedin-posting-content-v1','linkedin-posting-content-v2')$t$,
  $t$CASE WHEN si.input_version='linkedin-posting-content-v2' THEN CASE WHEN facts.facts->>'version'='linkedin-salary-facts-v2' THEN facts.facts ELSE jsonb_build_object('version','linkedin-salary-facts-v2','salaryStatus','UNAVAILABLE') END ELSE facts.facts END AS source_facts$t$];
 i integer; actual integer; target integer;
 projection_old text:=$t$'version',f->>'version',$t$;
 projection_new text:=$t$'version',f->>'version','salaryStatus',CASE WHEN f->>'salaryStatus' IN ('ABSENT','STATED','AMBIGUOUS','CONFLICTING','UNAVAILABLE') THEN f->>'salaryStatus' END,$t$;
 basis_old text:=$t$'qualifier',CASE WHEN f->'salary'->>'qualifier'='AT_LEAST' THEN 'AT_LEAST' END$t$;
 basis_new text:=$t$'qualifier',CASE WHEN f->'salary'->>'qualifier'='AT_LEAST' THEN 'AT_LEAST' END,'basis',CASE WHEN f->'salary'->>'basis'='BASE' THEN 'BASE' END$t$;
BEGIN
 FOREACH fn IN ARRAY ARRAY['public.telegram_selection'::regproc,'public.telegram_review_card'::regproc] LOOP
  expected:=CASE WHEN fn='public.telegram_selection'::regproc THEN ARRAY[1,0,0,1,0] ELSE ARRAY[2,1,1,2,1] END;
  definition:=pg_get_functiondef(fn);
  FOR i IN 1..array_length(old_tokens,1) LOOP
   actual:=(length(definition)-length(replace(definition,old_tokens[i],'')))/length(old_tokens[i]);
   IF actual<>expected[i] THEN RAISE EXCEPTION 'V49 unexpected prior definition: %, token %, expected %, actual %',fn,i,expected[i],actual; END IF;
  END LOOP;
  revised:=definition;
  FOR i IN 1..array_length(old_tokens,1) LOOP revised:=replace(revised,old_tokens[i],new_tokens[i]); END LOOP;
  FOR i IN 1..array_length(new_tokens,1) LOOP
   target:=CASE WHEN i IN (2,3) THEN expected[2]+expected[3] ELSE expected[i] END;
   actual:=(length(revised)-length(replace(revised,new_tokens[i],'')))/length(new_tokens[i]);
   IF actual<>target THEN RAISE EXCEPTION 'V49 unexpected rewritten definition: %, token %',fn,i; END IF;
   IF i>1 AND position(old_tokens[i] IN revised)>0 THEN RAISE EXCEPTION 'V49 obsolete fragment remains: %, token %',fn,i; END IF;
  END LOOP;
  EXECUTE revised;
 END LOOP;
 definition:=pg_get_functiondef('public.source_facts_projection'::regproc);
 IF (length(definition)-length(replace(definition,projection_old,'')))/length(projection_old)<>1
 OR (length(definition)-length(replace(definition,basis_old,'')))/length(basis_old)<>1 THEN
  RAISE EXCEPTION 'V49 unexpected prior facts projection';
 END IF;
 revised:=replace(replace(definition,projection_old,projection_new),basis_old,basis_new);
 IF position(projection_new IN revised)=0 OR position(basis_new IN revised)=0 THEN
  RAISE EXCEPTION 'V49 unexpected rewritten facts projection';
 END IF;
 EXECUTE revised;
END $migration$;
