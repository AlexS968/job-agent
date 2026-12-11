-- Presentation only: shared persisted Java comparison, no refresh, matching, or historical processing.
CREATE FUNCTION public.skills_comparison_view(p_namespace text,p_profile text,p_source bigint,
 p_details boolean DEFAULT false,p_offset integer DEFAULT 0,p_limit integer DEFAULT 20,p_bytes integer DEFAULT 24000)
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE answer jsonb; cached jsonb; items jsonb; total integer; shown integer;
BEGIN
 IF p_profile NOT IN('alex-de','alex-at') OR p_offset<0 OR p_offset>1024 OR p_limit<1 OR p_limit>20 OR p_bytes<1000 THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 answer:=public.skills_card_json(p_namespace,p_profile,p_source);
 IF answer->>'state'<>'CURRENT' THEN RETURN answer||jsonb_build_object('sourceId',p_source); END IF;
 IF NOT EXISTS(SELECT FROM public.skill_public_requirements w JOIN public.source_items s ON s.id=w.source_id
  JOIN public.skills_config cfg ON cfg.singleton
  WHERE w.source_id=p_source AND w.source_revision=s.content_digest
   AND w.derived_dictionary=cfg.dictionary_version AND w.derived_strength=cfg.strength_version AND w.derived_constraints=cfg.constraint_version) THEN
  RETURN jsonb_build_object('state','STALE','sourceId',p_source,'additionalRequirementsUnknown',true);
 END IF;
 SELECT c.result INTO cached FROM public.skill_comparisons c WHERE c.namespace=p_namespace AND c.profile_id=p_profile AND c.source_id=p_source;
 answer:=answer||jsonb_build_object('sourceId',p_source,'dictionaryVersion',(SELECT dictionary_version FROM public.skills_config WHERE singleton),
  'identity',(SELECT encode(sha256(convert_to(jsonb_build_array(c.namespace,c.profile_id,c.source_id,w.source_revision,
    c.inventory_revision,c.dictionary_version,c.policy_version,c.strength_version,c.constraint_version,c.completed_at)::text,'UTF8')),'hex')
   FROM public.skill_comparisons c JOIN public.skill_public_requirements w ON w.source_id=c.source_id
   WHERE c.namespace=p_namespace AND c.profile_id=p_profile AND c.source_id=p_source),
  'detailsTruncated',coalesce((cached->>'detailsTruncated')::boolean,false));
 IF NOT p_details THEN RETURN answer; END IF;
 total:=jsonb_array_length(coalesce(cached->'items','[]'));
 SELECT coalesce(jsonb_agg(value||jsonb_build_object('assessed',(
  SELECT jsonb_build_object('level',a.payload->'level','years',a.payload->'years','version',a.payload->'version',
   'languageLevel',a.payload->'languageLevel','qualificationConfirmed',a.payload->'qualificationConfirmed')
  FROM public.skill_inventory_current c JOIN public.skill_assessments a ON a.id=c.assessment_id
  WHERE c.namespace=p_namespace AND c.skill_id::text=value->>'skillId')) ORDER BY ord),'[]') INTO items
 FROM jsonb_array_elements(coalesce(cached->'items','[]')) WITH ORDINALITY t(value,ord)
 WHERE ord>p_offset AND ord<=p_offset+p_limit;
 shown:=jsonb_array_length(items);
 WHILE shown>0 AND octet_length((answer||jsonb_build_object('items',items))::text)>least(p_bytes,24000) LOOP
  items:=items-(shown-1);shown:=shown-1;
 END LOOP;
 RETURN answer||jsonb_build_object('items',items,'offset',p_offset,
  'nextOffset',CASE WHEN shown>0 AND p_offset+shown<total THEN p_offset+shown END,
  'pageTruncated',p_offset+shown<total,'detailsUnavailable',shown=0 AND p_offset<total);
END $$;
REVOKE ALL ON FUNCTION public.skills_comparison_view(text,text,bigint,boolean,integer,integer,integer) FROM PUBLIC;

CREATE OR REPLACE FUNCTION public.skills_read(p_issuer text,p_subject text,p_scope text,p_action text,p_args jsonb,p_legacy text DEFAULT '')
RETURNS jsonb LANGUAGE plpgsql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
DECLARE ns text; rev uuid; cfg public.skills_config; answer jsonb; off integer; lim integer; skill uuid; src bigint; v bigint; total integer;
BEGIN
 ns:=public.skills_actor(p_issuer,p_subject,p_scope,'BROWSE');
 IF p_action NOT IN('demand','inventory','assessment','history','card','card_summary') OR p_args IS NULL OR jsonb_typeof(p_args)<>'object'
 OR EXISTS(SELECT FROM jsonb_object_keys(p_args) k WHERE k NOT IN('offset','limit','skillId','vacancyId','sourceId')) THEN RAISE EXCEPTION 'SKILLS_INPUT_INVALID'; END IF;
 off:=coalesce((p_args->>'offset')::integer,0); lim:=coalesce((p_args->>'limit')::integer,20);
 IF off<0 OR off>(CASE WHEN p_action='card' THEN 1024 ELSE 1000 END) OR lim<1 OR lim>20 THEN RAISE EXCEPTION 'SKILLS_PAGE_INVALID'; END IF;
 SELECT * INTO cfg FROM public.skills_config WHERE singleton;
 SELECT coalesce((SELECT revision FROM public.skill_inventory_heads WHERE namespace=ns),'00000000-0000-0000-0000-000000000000'::uuid) INTO rev;
 IF p_action='demand' THEN
  WITH interested AS MATERIALIZED(SELECT * FROM public.skills_interest_sources(ns,p_scope,p_legacy)),
  by_vacancy AS (
   SELECT f.skill_id,i.vacancy_id,max(CASE f.strength WHEN 'REQUIRED' THEN 3 WHEN 'PREFERRED' THEN 2 ELSE 1 END) strength
   FROM interested i JOIN public.skill_public_facts f ON f.source_id=i.source_id
   WHERE f.dictionary_version=cfg.dictionary_version AND f.strength_version=cfg.strength_version AND f.constraint_version=cfg.constraint_version AND f.role='REQUIREMENT'
   GROUP BY f.skill_id,i.vacancy_id
  ), counted AS (
   SELECT skill_id,count(*) observations,count(*) FILTER(WHERE strength=3) required,
    count(*) FILTER(WHERE strength=2) preferred,count(*) FILTER(WHERE strength=1) unknown FROM by_vacancy GROUP BY skill_id HAVING count(*)>=2
  ), page AS (
   SELECT d.id,d.name,d.kind,c.observations,c.required,c.preferred,c.unknown,a.payload
   FROM counted c JOIN public.skill_dictionary d ON d.id=c.skill_id
   LEFT JOIN public.skill_inventory_current current ON current.namespace=ns AND current.skill_id=d.id
   LEFT JOIN public.skill_assessments a ON a.id=current.assessment_id
   WHERE d.active ORDER BY c.observations DESC,d.name,d.id OFFSET off LIMIT lim+1
  ), numbered AS(SELECT *,row_number()OVER(ORDER BY observations DESC,name,id) AS n FROM page)
  SELECT jsonb_build_object('sample',(SELECT count(DISTINCT vacancy_id) FROM interested),
   'withEvidence',(SELECT count(DISTINCT i.vacancy_id) FROM interested i JOIN public.skill_public_requirements w ON w.source_id=i.source_id AND w.status='READY'),
   'items',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',id,'name',name,'kind',kind,'interested',observations,
    'required',required,'preferred',preferred,'unknown',unknown,'assessment',payload) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
   'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'scope',p_scope,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
 ELSIF p_action='inventory' THEN
  WITH demand AS (
   SELECT f.skill_id,count(DISTINCT i.vacancy_id) AS n FROM public.skills_interest_sources(ns,p_scope,p_legacy) i
   JOIN public.skill_public_facts f ON f.source_id=i.source_id AND f.role='REQUIREMENT' AND f.dictionary_version=cfg.dictionary_version AND f.strength_version=cfg.strength_version AND f.constraint_version=cfg.constraint_version GROUP BY f.skill_id
  ), page AS (
   SELECT d.id,d.name,d.kind,d.active,coalesce(dem.n,0) demand,a.payload,jsonb_array_length(d.lineage)>0 remap_needed
   FROM public.skill_dictionary d LEFT JOIN demand dem ON dem.skill_id=d.id
   LEFT JOIN public.skill_inventory_current current ON current.namespace=ns AND current.skill_id=d.id
   LEFT JOIN public.skill_assessments a ON a.id=current.assessment_id
   WHERE d.active OR current.skill_id IS NOT NULL ORDER BY coalesce(dem.n,0) DESC,d.name,d.id OFFSET off LIMIT lim+1
  ), numbered AS(SELECT *,row_number()OVER(ORDER BY demand DESC,name,id) n FROM page)
  SELECT jsonb_build_object('items',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',id,'name',name,'kind',kind,'active',active,
   'demand',demand,'assessment',payload,'lineageAvailable',remap_needed) ORDER BY n)FROM numbered WHERE n<=lim),'[]'::jsonb),
   'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
 ELSIF p_action IN('assessment','history') THEN
  skill:=(p_args->>'skillId')::uuid;
  IF skill IS NULL OR NOT EXISTS(SELECT FROM public.skill_dictionary WHERE id=skill) THEN RAISE EXCEPTION 'SKILLS_NOT_FOUND'; END IF;
  IF p_action='history' THEN
   WITH page AS(SELECT a.* FROM public.skill_assessments a WHERE a.namespace=ns AND a.skill_id=skill ORDER BY id DESC OFFSET off LIMIT lim+1),
   numbered AS(SELECT *,row_number()OVER(ORDER BY id DESC) n FROM page)
   SELECT jsonb_build_object('items',coalesce((SELECT jsonb_agg(jsonb_build_object('payload',payload,'createdAt',created_at,'revision',revision,
    'previousRevision',previous_revision,'remapFrom',remap_from) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
    'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END) INTO answer;
  ELSE
   WITH RECURSIVE ancestors(id) AS (
    SELECT (x->>'from')::uuid FROM public.skill_dictionary d CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x WHERE d.id=skill
    UNION SELECT (x->>'from')::uuid FROM ancestors a JOIN public.skill_dictionary d ON d.id=a.id CROSS JOIN LATERAL jsonb_array_elements(d.lineage) x
   ), prior AS (
    SELECT c.skill_id,d.name,a.payload FROM ancestors old JOIN public.skill_inventory_current c ON c.namespace=ns AND c.skill_id=old.id
    JOIN public.skill_assessments a ON a.id=c.assessment_id JOIN public.skill_dictionary d ON d.id=c.skill_id
   ), page AS(SELECT * FROM prior ORDER BY name,skill_id OFFSET off LIMIT lim+1),numbered AS(SELECT *,row_number()OVER(ORDER BY name,skill_id) n FROM page)
   SELECT jsonb_build_object('skill',(SELECT jsonb_build_object('skillId',id,'name',name,'kind',kind,'active',active) FROM public.skill_dictionary WHERE id=skill),
    'assessment',(SELECT a.payload FROM public.skill_inventory_current c JOIN public.skill_assessments a ON a.id=c.assessment_id WHERE c.namespace=ns AND c.skill_id=skill),
    'remapFrom',(SELECT coalesce(jsonb_agg(skill_id ORDER BY skill_id),'[]'::jsonb) FROM prior),
    'previousAssessments',coalesce((SELECT jsonb_agg(jsonb_build_object('skillId',skill_id,'name',name,'assessment',payload) ORDER BY n) FROM numbered WHERE n<=lim),'[]'::jsonb),
    'nextOffset',CASE WHEN(SELECT count(*) FROM numbered)>lim THEN off+lim END,'inventoryRevision',rev,'dictionaryVersion',cfg.dictionary_version) INTO answer;
  END IF;
 ELSE
  IF p_scope='ALL' THEN RAISE EXCEPTION 'SKILLS_SCOPE_DENIED'; END IF;
  v:=(p_args->>'vacancyId')::bigint;
  IF v IS NULL OR v<1 OR NOT EXISTS(SELECT FROM public.vacancies WHERE id=v) THEN RAISE EXCEPTION 'SKILLS_NOT_FOUND'; END IF;
  SELECT si.id INTO src FROM public.vacancy_sources vs JOIN public.source_items si ON si.id=vs.source_item_id
   JOIN public.vacancies vacancy ON vacancy.id=vs.vacancy_id
   WHERE vs.vacancy_id=v ORDER BY (si.content_digest IS NOT DISTINCT FROM vacancy.content_digest) DESC,si.id DESC LIMIT 1;
  IF p_args ? 'sourceId' AND src IS DISTINCT FROM(p_args->>'sourceId')::bigint THEN RETURN jsonb_build_object('state','CONTEXT_CHANGED'); END IF;
  answer:=public.skills_comparison_view(ns,p_scope,src,p_action='card',off,lim);
 END IF;
 RETURN answer;
END $$;

CREATE OR REPLACE FUNCTION public.telegram_review_screen(p_account uuid,p_card jsonb,p_notice text DEFAULT NULL) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE n public.telegram_browse_navigation%ROWTYPE; q public.telegram_decision_requests%ROWTYPE;
 keys text[]; k text; profiles jsonb; actions jsonb; locale text; result jsonb;
BEGIN
 SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=p_account;
 SELECT ui_locale INTO locale FROM public.agent_accounts WHERE id=p_account;
 SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=n.pending_request AND account_id=p_account;
 IF p_notice IS NULL AND q.state='SAVED' AND n.vacancy_id=q.vacancy_id THEN p_notice:='SAVED'; END IF;
 SELECT jsonb_agg(profile_id ORDER BY profile_id) INTO profiles FROM public.account_profile_grants
 WHERE account_id=p_account AND can_browse AND revoked_at IS NULL AND (expires_at IS NULL OR expires_at>statement_timestamp());
 keys:=CASE n.view
 WHEN 'CARD' THEN ARRAY[CASE WHEN n.expanded THEN 'COLLAPSE' ELSE 'DETAILS' END,
  'CHOOSE_INTERESTED','CHOOSE_NOT_INTERESTED','CHOOSE_NEED_MORE_INFO','BACK','NEXT','MENU']
 WHEN 'REASONS' THEN CASE q.decision WHEN 'INTERESTED' THEN ARRAY['REASON_NULL','CANCEL']
  WHEN 'NOT_INTERESTED' THEN ARRAY['REASON_ROLE_MISMATCH','REASON_SENIORITY','REASON_LOCATION_OR_WORK_COUNTRY',
   'REASON_REMOTE_POLICY','REASON_SALARY','REASON_TECH_STACK','REASON_COMPANY_OR_BUSINESS_MODEL','REASON_OTHER','CANCEL']
  ELSE ARRAY['REASON_WORK_COUNTRY_UNCONFIRMED','REASON_SALARY_UNKNOWN','REASON_REMOTE_POLICY_UNKNOWN','REASON_ROLE_DETAILS_UNKNOWN','REASON_OTHER','SAVE_REASONS','CANCEL'] END
 WHEN 'UNAVAILABLE' THEN ARRAY['BACK','NEXT','MENU']
 WHEN 'END' THEN ARRAY['BACK','SHOW','ASSESS','MENU']
 WHEN 'SAVE_PENDING' THEN ARRAY['RETRY','CANCEL']
 WHEN 'FAILED' THEN ARRAY['RETRY','CANCEL','MENU']
 WHEN 'STALE' THEN ARRAY['REFRESH','CANCEL','MENU']
 WHEN 'DENIED' THEN ARRAY['CANCEL','MENU']
 WHEN 'CONFLICT' THEN ARRAY['CANCEL','MENU']
 WHEN 'DECISIONS' THEN ARRAY['FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','SHOW','ASSESS','MENU']
 WHEN 'PROFILES' THEN ARRAY['PROFILE_DE','PROFILE_AT','MENU']
 WHEN 'HELP' THEN ARRAY['LANG_EN','LANG_DE','LANG_RU','MENU']
 ELSE ARRAY['SHOW','ASSESS','PROFILES','MY_DECISIONS','HELP','MENU'] END;
 -- Missing snapshots retain Next's existing reopen-list path, but never invent Back.
 IF n.view IN ('CARD','UNAVAILABLE','END') THEN
   IF public.telegram_list_counters(p_account) IS NOT NULL THEN
     IF NOT 'BACK'=ANY(public.telegram_back_directions(p_account)) THEN keys:=array_remove(keys,'BACK'); END IF;
     IF NOT 'NEXT'=ANY(public.telegram_back_directions(p_account)) THEN keys:=array_remove(keys,'NEXT'); END IF;
   ELSE keys:=array_remove(keys,'BACK'); END IF;
 END IF;
 IF n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN
   keys:=keys||CASE WHEN q.state='PREPARED' THEN ARRAY['RETRY'] ELSE ARRAY['RESUME'] END;
 END IF;
 IF n.view='REASONS' AND q.decision='NEED_MORE_INFO' AND NOT public.review_reasons_valid(q.decision,q.reasons->>0,q.reasons) THEN keys:=array_remove(keys,'SAVE_REASONS'); END IF;
 DELETE FROM public.telegram_browse_actions WHERE account_id=p_account;
 FOREACH k IN ARRAY keys LOOP
   IF (k='PROFILE_DE' AND NOT profiles ? 'alex-de') OR (k='PROFILE_AT' AND NOT profiles ? 'alex-at') THEN CONTINUE; END IF;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(p_account,n.generation,n.chat_id,n.profile_id,k,n.action_deadline);
 END LOOP;
 SELECT jsonb_object_agg(action,'c:'||replace(id::text,'-','')) INTO actions
 FROM public.telegram_browse_actions WHERE account_id=p_account;
 IF p_card IS NOT NULL THEN
   -- Stored receipt cards never authorize reuse of an old private comparison.
   p_card:=p_card-'comparison';
   p_card:=jsonb_set(p_card,'{sourceFacts}',public.source_facts_projection(p_card->'sourceFacts',n.expanded));
   IF n.view='CARD' AND EXISTS(SELECT FROM public.agent_accounts a JOIN public.account_profile_grants g ON g.account_id=a.id
    WHERE a.id=p_account AND a.state='ACTIVE' AND a.role='OWNER' AND g.profile_id=n.profile_id AND g.can_browse
     AND g.revoked_at IS NULL AND(g.expires_at IS NULL OR g.expires_at>statement_timestamp())) THEN
    p_card:=p_card||jsonb_build_object('comparison',public.skills_comparison_view(
     (SELECT feedback_namespace FROM public.agent_accounts WHERE id=p_account),n.profile_id,
     (p_card->'reviewContext'->>'source')::bigint,n.expanded,0,6,
     greatest(1000,least(7000,30000-octet_length(p_card::text)))));
   END IF;
 END IF;
 result:=jsonb_build_object('view',n.view,'locale',locale,'profile',n.profile_id,'profiles',profiles,
   'counters',public.telegram_list_counters(p_account),'card',p_card,'expanded',n.expanded,'actions',actions,'filter',n.decision_filter,
   'notice',p_notice,'selectedDecision',q.decision,'selectedReason',q.reason,'selectedReasons',public.review_reason_set(q.reason,q.reasons),
   'pendingSummary',CASE WHEN n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN q.display_snapshot||jsonb_build_object('decision',q.decision,'reason',q.reason,'reasons',public.review_reason_set(q.reason,q.reasons)) ELSE NULL END,
   'recovery',CASE WHEN n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN q.state ELSE NULL END);
 IF octet_length(result::text)>32000 THEN
   UPDATE public.telegram_browse_navigation SET view='ERROR',vacancy_id=NULL,context_hash=NULL WHERE account_id=p_account;
   DELETE FROM public.telegram_browse_actions WHERE account_id=p_account;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(p_account,n.generation,n.chat_id,n.profile_id,'MENU',n.action_deadline);
   SELECT jsonb_build_object('MENU','c:'||replace(id::text,'-','')) INTO actions FROM public.telegram_browse_actions WHERE account_id=p_account;
   result:=jsonb_build_object('view','ERROR','locale',locale,'profile',n.profile_id,'profiles',profiles,
     'card',jsonb_build_object('url',p_card->>'url'),'expanded',false,'actions',actions);
 END IF;
 RETURN result;
END $$;
