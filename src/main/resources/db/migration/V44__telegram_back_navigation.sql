-- Back is restricted to confirmed visits in the existing ID-only snapshot.
-- Only a fenced confirmed CARD delivery marks a member visited. Existing rows stay false.
ALTER TABLE public.telegram_browse_members ADD COLUMN visited boolean NOT NULL DEFAULT false;

-- A vanished visited member retains its ID/cursor, never a fabricated source context.
ALTER TABLE public.telegram_browse_navigation DROP CONSTRAINT telegram_browse_navigation_check;
ALTER TABLE public.telegram_browse_navigation ADD CONSTRAINT telegram_browse_navigation_check CHECK (
 (vacancy_id IS NULL AND context_hash IS NULL)
 OR (vacancy_id IS NOT NULL AND context_hash IS NOT NULL)
 OR (view='UNAVAILABLE' AND vacancy_id IS NOT NULL AND context_hash IS NULL
     AND list_id IS NOT NULL AND list_profile IS NOT NULL AND list_mode IS NOT NULL));


CREATE OR REPLACE FUNCTION public.telegram_list_counters(p_account uuid) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT jsonb_build_object('session',n.list_id,'position',CASE WHEN n.vacancy_id IS NOT NULL OR n.view='UNAVAILABLE' THEN n.list_position END,
  'total',n.list_total,'undecided',(
   SELECT count(*) FROM public.telegram_selection(n.list_profile,a.feedback_namespace,NULL,p_account) s
   WHERE s.list_mode=n.list_mode AND s.latest_decision IS NULL))
 FROM public.telegram_browse_navigation n JOIN public.agent_accounts a ON a.id=n.account_id
 LEFT JOIN public.telegram_decision_requests q ON q.request_id=n.pending_request
 WHERE n.account_id=p_account AND n.list_id IS NOT NULL AND n.profile_id=n.list_profile AND n.decision_filter=n.list_mode
 AND n.view IN ('CARD','REASONS','SAVE_PENDING','STALE','UNAVAILABLE','EMPTY','END')
 AND (n.pending_request IS NULL OR q.display_snapshot->>'listId'=n.list_id::text)
 AND (n.vacancy_id IS NULL OR EXISTS(SELECT FROM public.telegram_browse_members member
   WHERE member.account_id=p_account AND member.list_id=n.list_id AND member.ordinal=n.list_position AND member.vacancy_id=n.vacancy_id))
$$;

CREATE FUNCTION public.telegram_back_visited(p_account uuid,p_vacancy bigint) RETURNS boolean
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT EXISTS(SELECT FROM public.telegram_browse_navigation n
 JOIN public.telegram_browse_members m ON m.account_id=n.account_id AND m.list_id=n.list_id
 WHERE n.account_id=p_account AND n.list_profile=n.profile_id AND n.list_mode=n.decision_filter
 AND m.vacancy_id=p_vacancy AND m.visited)
$$;
REVOKE ALL ON FUNCTION public.telegram_back_visited(uuid,bigint) FROM PUBLIC;

CREATE FUNCTION public.telegram_back_directions(p_account uuid) RETURNS text[]
LANGUAGE sql STABLE SECURITY DEFINER SET search_path=pg_catalog,pg_temp AS $$
 SELECT array_remove(ARRAY[
  CASE WHEN EXISTS(SELECT FROM public.telegram_browse_members m WHERE m.account_id=n.account_id AND m.list_id=n.list_id
    AND m.visited AND (m.ordinal<n.list_position OR (n.view='END' AND m.ordinal=n.list_position))) THEN 'BACK' END,
  CASE WHEN EXISTS(SELECT FROM public.telegram_selection(n.profile_id,a.feedback_namespace,NULL,p_account,true) s
    JOIN public.telegram_browse_members m ON m.account_id=n.account_id AND m.list_id=n.list_id AND m.vacancy_id=s.vacancy_id
    WHERE s.list_mode=n.list_mode AND m.ordinal>n.list_position
      AND (s.latest_decision IS DISTINCT FROM 'NOT_INTERESTED' OR m.visited)) THEN 'NEXT' END],NULL)
 FROM public.telegram_browse_navigation n JOIN public.agent_accounts a ON a.id=n.account_id
 WHERE n.account_id=p_account AND public.telegram_list_counters(p_account) IS NOT NULL
$$;
REVOKE ALL ON FUNCTION public.telegram_back_directions(uuid) FROM PUBLIC;

ALTER TABLE public.telegram_browse_actions DROP CONSTRAINT telegram_browse_actions_action_check;
ALTER TABLE public.telegram_browse_actions ADD CONSTRAINT telegram_browse_actions_action_check CHECK
 (action IN ('MENU','SHOW','ASSESS','PROFILES','HELP','DETAILS','COLLAPSE','BACK','NEXT',
 'PROFILE_DE','PROFILE_AT','LANG_EN','LANG_DE','LANG_RU','MY_DECISIONS',
 'FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED',
 'CHOOSE_INTERESTED','CHOOSE_NOT_INTERESTED','CHOOSE_NEED_MORE_INFO',
 'CANCEL','RETRY','RESUME','REFRESH',
 'REASON_NULL','REASON_ROLE_MISMATCH','REASON_SENIORITY','REASON_LOCATION_OR_WORK_COUNTRY',
 'REASON_REMOTE_POLICY','REASON_SALARY','REASON_TECH_STACK','REASON_COMPANY_OR_BUSINESS_MODEL','REASON_OTHER',
 'REASON_WORK_COUNTRY_UNCONFIRMED','REASON_SALARY_UNKNOWN','REASON_REMOTE_POLICY_UNKNOWN','REASON_ROLE_DETAILS_UNKNOWN'));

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
  ELSE ARRAY['REASON_WORK_COUNTRY_UNCONFIRMED','REASON_SALARY_UNKNOWN','REASON_REMOTE_POLICY_UNKNOWN','REASON_ROLE_DETAILS_UNKNOWN','REASON_OTHER','CANCEL'] END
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
 DELETE FROM public.telegram_browse_actions WHERE account_id=p_account;
 FOREACH k IN ARRAY keys LOOP
   IF (k='PROFILE_DE' AND NOT profiles ? 'alex-de') OR (k='PROFILE_AT' AND NOT profiles ? 'alex-at') THEN CONTINUE; END IF;
   INSERT INTO public.telegram_browse_actions(account_id,generation,chat_id,profile_id,action,expires_at)
   VALUES(p_account,n.generation,n.chat_id,n.profile_id,k,n.action_deadline);
 END LOOP;
 SELECT jsonb_object_agg(action,'c:'||replace(id::text,'-','')) INTO actions
 FROM public.telegram_browse_actions WHERE account_id=p_account;
 IF p_card IS NOT NULL THEN
   p_card:=jsonb_set(p_card,'{sourceFacts}',public.source_facts_projection(p_card->'sourceFacts',n.expanded));
 END IF;
 result:=jsonb_build_object('view',n.view,'locale',locale,'profile',n.profile_id,'profiles',profiles,
   'counters',public.telegram_list_counters(p_account),'card',p_card,'expanded',n.expanded,'actions',actions,'filter',n.decision_filter,
   'notice',p_notice,'selectedDecision',q.decision,'selectedReason',q.reason,
   'pendingSummary',CASE WHEN n.view='MENU' AND q.state IN ('CHOOSING','PREPARED','SAVED') THEN q.display_snapshot||jsonb_build_object('decision',q.decision,'reason',q.reason) ELSE NULL END,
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

CREATE OR REPLACE FUNCTION public.telegram_browse_process(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fp bytea; v_account uuid; v_nav public.telegram_browse_navigation%ROWTYPE;
 v_old public.telegram_browse_receipts%ROWTYPE; v_action public.telegram_browse_actions%ROWTYPE;
 v_profiles jsonb; v_locale text; v_namespace text; v_card jsonb; v_screen jsonb;
 v_matching_list boolean; v_ordinal bigint; v_member bigint; v_actions jsonb; q public.telegram_decision_requests%ROWTYPE; v_submit uuid; v_notice text; v_reason text; v_key text; v_generation uuid; v_now timestamptz:=statement_timestamp();
BEGIN
 v_fp:=public.telegram_browse_fingerprint(p);
 IF v_fp IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 PERFORM pg_advisory_xact_lock(hashtextextended((p->>'bot_id')||':'||(p->>'update_id'),39));
 SELECT * INTO v_old FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id'
 AND update_id=(p->>'update_id')::bigint;
 IF FOUND THEN RETURN jsonb_build_object('outcome',CASE WHEN v_old.fingerprint=v_fp THEN 'REPLAY' ELSE 'CONFLICT' END); END IF;
 IF to_timestamp((p->>'received_at')::bigint)>v_now+interval '60 seconds'
 OR to_timestamp((p->>'received_at')::bigint)<v_now-interval '300 seconds'
 OR (p->>'kind'<>'CALLBACK' AND (to_timestamp((p->>'message_date')::bigint)<v_now-interval '300 seconds'
 OR to_timestamp((p->>'message_date')::bigint)>v_now+interval '60 seconds'))
 THEN RETURN jsonb_build_object('outcome','EXPIRED'); END IF;
 v_account:=public.telegram_browse_actor(p);
 IF v_account IS NULL THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
 SELECT ui_locale,feedback_namespace INTO v_locale,v_namespace FROM public.agent_accounts WHERE id=v_account FOR UPDATE;
 -- Re-resolve after taking the account lock used by suspension/revocation.
 IF public.telegram_browse_actor(p) IS DISTINCT FROM v_account THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
 SELECT jsonb_agg(g.profile_id ORDER BY g.profile_id) INTO v_profiles FROM public.account_profile_grants g
 WHERE g.account_id=v_account AND g.can_browse AND g.revoked_at IS NULL
 AND (g.expires_at IS NULL OR g.expires_at>v_now);
 INSERT INTO public.telegram_browse_navigation(account_id,bot_id,chat_id)
 VALUES(v_account,p->>'bot_id',(p->>'private_chat_id')::bigint) ON CONFLICT DO NOTHING;
 SELECT * INTO v_nav FROM public.telegram_browse_navigation WHERE account_id=v_account FOR UPDATE;
 v_key:=p->>'kind';
 IF v_key='CALLBACK' THEN
   SELECT * INTO v_action FROM public.telegram_browse_actions WHERE id=substring(p->>'action' FROM 3)::uuid;
   IF NOT FOUND OR v_action.account_id<>v_account OR v_action.generation<>v_nav.generation
   OR v_action.chat_id<>(p->>'private_chat_id')::bigint OR v_action.expires_at<=v_now
   OR v_nav.message_id IS DISTINCT FROM (p->>'message_id')::bigint
   OR v_nav.bot_id<>p->>'bot_id' OR v_action.profile_id IS DISTINCT FROM v_nav.profile_id
   THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
   IF EXISTS(SELECT FROM public.telegram_browse_receipts WHERE account_id=v_account AND state IN ('PENDING','SENDING'))
   THEN RETURN jsonb_build_object('outcome','BUSY'); END IF;
   IF v_nav.profile_id IS NOT NULL AND NOT v_profiles ? v_nav.profile_id
   THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   v_key:=v_action.action;
 ELSE
   -- /start and /help are explicit recovery: one new message, no replay of uncertain delivery.
   UPDATE public.telegram_browse_receipts SET state=CASE WHEN state='SENDING' THEN 'UNCERTAIN' ELSE 'FAILED_PERMANENT' END
   WHERE account_id=v_account AND state IN ('PENDING','SENDING');
   v_nav.message_id:=NULL;
 END IF;
 IF v_nav.profile_id IS NULL OR NOT v_profiles ? v_nav.profile_id THEN
   v_nav.profile_id:=CASE WHEN v_profiles ? 'alex-de' THEN 'alex-de' ELSE v_profiles->>0 END;
 END IF;
 IF v_nav.list_id IS NOT NULL AND v_nav.list_profile IS DISTINCT FROM v_nav.profile_id THEN
   PERFORM public.telegram_list_close(v_account);
   v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
 END IF;
 IF v_key IN ('PROFILE_DE','PROFILE_AT','MY_DECISIONS') THEN
   PERFORM public.telegram_list_close(v_account);
   v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
 END IF;
 IF v_key IN ('PROFILE_DE','PROFILE_AT') THEN
   v_nav.profile_id:=CASE WHEN v_key='PROFILE_DE' THEN 'alex-de' ELSE 'alex-at' END;
   IF NOT v_profiles ? v_nav.profile_id THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   v_key:='MENU';
 END IF;
 IF v_key LIKE 'LANG_%' THEN
   v_locale:=lower(right(v_key,2));
   UPDATE public.agent_accounts SET ui_locale=v_locale WHERE id=v_account;
   v_key:='HELP';
 END IF;

 IF v_key IN ('MENU','HELP','PROFILES','MY_DECISIONS') THEN
   v_nav.view:=CASE WHEN v_key='MY_DECISIONS' THEN 'DECISIONS' ELSE v_key END;
   v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   IF v_key='MENU' THEN
     SELECT request_id INTO v_nav.pending_request FROM public.telegram_decision_requests
     WHERE account_id=v_account AND profile_id=v_nav.profile_id AND bot_id=p->>'bot_id'
       AND chat_id=(p->>'private_chat_id')::bigint AND state IN ('CHOOSING','PREPARED','SAVED')
       AND (state<>'SAVED' OR request_id=v_nav.pending_request)
     ORDER BY CASE WHEN state='PREPARED' THEN 0 WHEN state='CHOOSING' THEN 1 ELSE 2 END,created_at DESC,request_id DESC LIMIT 1;
   END IF;
 ELSIF v_key IN ('SHOW','ASSESS','BACK','NEXT','DETAILS','COLLAPSE','FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED','REFRESH') THEN
   v_matching_list:=coalesce(v_nav.list_id IS NOT NULL AND v_nav.list_profile=v_nav.profile_id
     AND v_nav.list_mode=v_nav.decision_filter AND EXISTS(SELECT FROM public.telegram_browse_members member
       WHERE member.account_id=v_account AND member.list_id=v_nav.list_id AND member.ordinal=v_nav.list_position
         AND (member.vacancy_id=v_nav.vacancy_id OR (v_nav.view='UNAVAILABLE' AND v_nav.vacancy_id IS NULL))) OR (v_nav.list_id IS NOT NULL
     AND v_nav.list_profile=v_nav.profile_id AND v_nav.list_mode=v_nav.decision_filter
     AND v_nav.view='END' AND v_nav.vacancy_id IS NULL),false);
   IF v_key IN ('SHOW','ASSESS','BACK','NEXT','FILTER_INTERESTED','FILTER_NEED_MORE_INFO','FILTER_NOT_INTERESTED') THEN v_nav.pending_request:=NULL; END IF;
   IF v_key IN ('SHOW','ASSESS') THEN v_nav.decision_filter:=CASE WHEN v_key='SHOW' THEN 'NORMAL' ELSE 'ASSESSMENT' END; END IF;
   IF v_key LIKE 'FILTER_%' THEN v_nav.decision_filter:=substring(v_key FROM 8); END IF;
   IF v_key IN ('SHOW','ASSESS') OR v_key LIKE 'FILTER_%' THEN SELECT coalesce(max(id),0) INTO v_nav.ceiling FROM public.vacancies; END IF;
   IF v_key IN ('SHOW','ASSESS') THEN
     PERFORM public.telegram_list_open(v_account,v_nav.profile_id,v_namespace,v_nav.decision_filter);
     SELECT list_id,list_profile,list_mode,list_total,list_position INTO v_nav.list_id,v_nav.list_profile,v_nav.list_mode,v_nav.list_total,v_nav.list_position
     FROM public.telegram_browse_navigation WHERE account_id=v_account;
   END IF;
   IF v_key='BACK' AND v_matching_list THEN
     SELECT m.ordinal,m.vacancy_id INTO v_ordinal,v_member FROM public.telegram_browse_members m
     WHERE m.account_id=v_account AND m.list_id=v_nav.list_id AND m.visited
       AND (m.ordinal<v_nav.list_position OR (v_nav.view='END' AND m.ordinal=v_nav.list_position))
     ORDER BY m.ordinal DESC LIMIT 1;
     IF NOT FOUND THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
     v_nav.list_position:=v_ordinal;
     IF EXISTS(SELECT FROM public.telegram_selection(v_nav.profile_id,v_namespace,v_member,NULL,true) s
       WHERE s.list_mode=v_nav.list_mode) THEN
       v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,9223372036854775807,NULL,v_member,'ALL');
     END IF;
   ELSIF v_nav.decision_filter IN ('NORMAL','ASSESSMENT') AND v_key IN ('SHOW','ASSESS','NEXT') THEN
     SELECT member.ordinal,member.vacancy_id INTO v_ordinal,v_member
     FROM public.telegram_selection(v_nav.profile_id,v_namespace,NULL,v_account,true) a
     JOIN public.telegram_browse_members member ON member.account_id=v_account AND member.vacancy_id=a.vacancy_id
     WHERE member.list_id=v_nav.list_id AND a.list_mode=v_nav.decision_filter AND member.ordinal>v_nav.list_position
       AND (a.latest_decision IS DISTINCT FROM 'NOT_INTERESTED' OR member.visited)
     ORDER BY member.ordinal LIMIT 1;
     IF FOUND THEN
       v_nav.list_position:=v_ordinal;
       v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,9223372036854775807,NULL,v_member,'ALL');
     ELSE v_nav.list_position:=v_nav.list_total; v_card:=NULL; END IF;
   ELSE
     v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,v_nav.ceiling,
       CASE WHEN v_key='NEXT' THEN v_nav.vacancy_id ELSE NULL END,
       CASE WHEN v_key IN ('DETAILS','COLLAPSE','REFRESH') THEN v_nav.vacancy_id ELSE NULL END,
       CASE WHEN v_key IN ('DETAILS','COLLAPSE') OR (v_key='REFRESH' AND (v_nav.pending_request IS NOT NULL
         OR public.telegram_back_visited(v_account,v_nav.vacancy_id))) THEN 'ALL' ELSE v_nav.decision_filter END);
   END IF;
   IF v_key IN ('BACK','NEXT','REFRESH') AND v_nav.decision_filter IN ('NORMAL','ASSESSMENT') AND NOT v_matching_list THEN
     -- A recovered/pre-V43 card has no usable browsing list. It is not exhausted.
     PERFORM public.telegram_list_close(v_account);
     v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
     v_nav.view:='MENU'; v_notice:='REOPEN_LIST'; v_card:=NULL;
     v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSIF v_key='BACK' AND v_matching_list AND v_card IS NULL THEN
     v_nav.view:='UNAVAILABLE';
     v_nav.vacancy_id:=CASE WHEN EXISTS(SELECT FROM public.vacancies WHERE id=v_member) THEN v_member END;
     v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSIF v_key='REFRESH' AND v_matching_list AND v_card IS NULL THEN
     -- Keep the exact member/cursor. Only an explicit Next may skip it.
     v_nav.view:='UNAVAILABLE'; v_card:=NULL; v_nav.expanded:=false;
   ELSIF v_key IN ('DETAILS','COLLAPSE') AND (v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM v_nav.context_hash)
   THEN RETURN jsonb_build_object('outcome','STALE');
   ELSIF v_card IS NULL THEN
     v_nav.view:=CASE WHEN v_key IN ('SHOW','ASSESS') OR v_key LIKE 'FILTER_%' THEN 'EMPTY' ELSE 'END' END;
     v_nav.vacancy_id:=NULL; v_nav.context_hash:=NULL; v_nav.expanded:=false;
   ELSE
     v_nav.view:='CARD'; v_nav.vacancy_id:=(v_card->>'vacancyId')::bigint;
     v_nav.context_hash:=v_card->>'contextHash'; v_nav.expanded:=v_key='DETAILS';
   END IF;
 ELSIF v_key LIKE 'CHOOSE_%' THEN
   v_card:=public.telegram_review_card(v_nav.profile_id,v_namespace,9223372036854775807,NULL,v_nav.vacancy_id,'ALL');
   IF v_nav.list_id IS NOT NULL AND NOT EXISTS(SELECT FROM public.telegram_selection(v_nav.profile_id,v_namespace,v_nav.vacancy_id,NULL,true) a WHERE a.list_mode=v_nav.list_mode) THEN
     v_nav.view:='UNAVAILABLE'; v_card:=NULL;
   ELSIF v_nav.view<>'CARD' OR v_card IS NULL OR v_card->>'contextHash' IS DISTINCT FROM v_nav.context_hash THEN
     v_nav.view:='STALE'; v_notice:='STALE';
   ELSE
     INSERT INTO public.telegram_decision_requests(account_id,bot_id,chat_id,profile_id,vacancy_id,context_hash,review_context,display_snapshot,decision)
     VALUES(v_account,p->>'bot_id',(p->>'private_chat_id')::bigint,v_nav.profile_id,v_nav.vacancy_id,
       v_nav.context_hash,v_card->'reviewContext',jsonb_build_object('title',v_card->>'title','employer',v_card->>'employer','url',v_card->>'url',
        'listId',v_nav.list_id,'listMode',v_nav.list_mode),substring(v_key FROM 8)) RETURNING request_id INTO v_nav.pending_request;
     v_nav.view:='REASONS';
   END IF;
 ELSIF v_key LIKE 'REASON_%' OR v_key IN ('RETRY','RESUME','CANCEL') THEN
   SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=v_nav.pending_request AND account_id=v_account FOR UPDATE;
   IF NOT FOUND OR q.bot_id<>p->>'bot_id' OR q.chat_id<>(p->>'private_chat_id')::bigint
      OR q.profile_id<>v_nav.profile_id THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
   v_card:=public.telegram_review_card(q.profile_id,v_namespace,9223372036854775807,NULL,q.vacancy_id,'ALL');
   IF q.display_snapshot->>'listId' IS DISTINCT FROM v_nav.list_id::text THEN
     PERFORM public.telegram_list_close(v_account);
     v_nav.list_id:=NULL; v_nav.list_profile:=NULL; v_nav.list_mode:=NULL; v_nav.list_total:=0; v_nav.list_position:=0;
   ELSIF v_nav.list_id IS NOT NULL THEN
     SELECT ordinal INTO v_nav.list_position FROM public.telegram_browse_members WHERE account_id=v_account AND vacancy_id=q.vacancy_id;
   END IF;
   v_nav.vacancy_id:=q.vacancy_id; v_nav.context_hash:=q.context_hash;
   IF v_key LIKE 'REASON_%' THEN
     v_reason:=nullif(substring(v_key FROM 8),'NULL');
     IF q.state<>'CHOOSING' OR NOT public.telegram_decision_reason_valid(q.decision,v_reason) THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
     UPDATE public.telegram_decision_requests SET state='PREPARED',reason=v_reason WHERE request_id=q.request_id;
     v_submit:=q.request_id; v_nav.view:='SAVE_PENDING';
   ELSIF v_key='RETRY' THEN
     IF q.state NOT IN ('PREPARED','SAVED') THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
     v_submit:=q.request_id; v_nav.view:='SAVE_PENDING';
   ELSE
     IF v_key='CANCEL' AND q.state IN ('CHOOSING','PREPARED') THEN
       UPDATE public.telegram_decision_requests SET state='CANCELLED' WHERE request_id=q.request_id;
       v_notice:='CANCELLED';
     ELSIF q.state='SAVED' THEN v_notice:='SAVED'; END IF;
     IF v_key='RESUME' AND q.state='CHOOSING' THEN v_nav.view:='REASONS';
     ELSE v_nav.view:='CARD'; END IF;
     IF v_card IS NULL THEN v_nav.view:='ERROR';v_nav.vacancy_id:=NULL;v_nav.context_hash:=NULL;
     ELSE v_nav.context_hash:=v_card->>'contextHash'; END IF;
   END IF;
 ELSE RETURN jsonb_build_object('outcome','INVALID'); END IF;
 v_generation:=gen_random_uuid();
 UPDATE public.telegram_browse_navigation SET profile_id=v_nav.profile_id,generation=v_generation,
   view=v_nav.view,ceiling=v_nav.ceiling,vacancy_id=v_nav.vacancy_id,context_hash=v_nav.context_hash,
   list_id=v_nav.list_id,list_profile=v_nav.list_profile,list_mode=v_nav.list_mode,list_total=v_nav.list_total,list_position=v_nav.list_position,
   expanded=v_nav.expanded,message_id=v_nav.message_id,bot_id=p->>'bot_id',chat_id=(p->>'private_chat_id')::bigint,
   decision_filter=v_nav.decision_filter,pending_request=v_nav.pending_request,action_deadline=v_now+interval '24 hours'
 WHERE account_id=v_account;
 v_screen:=public.telegram_review_screen(v_account,v_card,v_notice);
 INSERT INTO public.telegram_browse_receipts(bot_id,update_id,account_id,fingerprint,received_at,generation,screen,message_id,pending_request)
 VALUES(p->>'bot_id',(p->>'update_id')::bigint,v_account,v_fp,to_timestamp((p->>'received_at')::bigint),v_generation,v_screen,v_nav.message_id,v_submit);
 RETURN jsonb_build_object('outcome','OK');
END $$;

CREATE OR REPLACE FUNCTION public.telegram_browse_claim(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; a uuid; n public.telegram_browse_navigation%ROWTYPE;
 f bytea:=public.telegram_browse_fingerprint(p); v_card jsonb; v_namespace text; v_result text; q public.telegram_decision_requests%ROWTYPE;
BEGIN
 IF f IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 SELECT account_id INTO a FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','NOT_FOUND'); END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=a FOR UPDATE;
 SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=a FOR UPDATE;
 SELECT * INTO r FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint FOR UPDATE;
 IF r.fingerprint<>f THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 IF r.state='SENDING' THEN
   UPDATE public.telegram_browse_receipts SET state='UNCERTAIN' WHERE bot_id=r.bot_id AND update_id=r.update_id;
   RETURN jsonb_build_object('outcome','UNCERTAIN');
 END IF;
 IF r.state<>'PENDING' THEN RETURN jsonb_build_object('outcome',r.state); END IF;
 IF public.telegram_browse_actor(p) IS DISTINCT FROM a OR n.generation<>r.generation
 OR NOT EXISTS(SELECT FROM public.account_profile_grants g WHERE g.account_id=a AND g.profile_id=n.profile_id
 AND g.can_browse AND g.revoked_at IS NULL AND (g.expires_at IS NULL OR g.expires_at>statement_timestamp()))
 OR r.received_at<statement_timestamp()-interval '300 seconds' THEN
   UPDATE public.telegram_browse_receipts SET state='FAILED_PERMANENT' WHERE bot_id=r.bot_id AND update_id=r.update_id;
   RETURN jsonb_build_object('outcome','SILENT');
 END IF;

 IF r.pending_request IS NOT NULL AND r.screen->>'view'='SAVE_PENDING' THEN
   -- This is a separate transaction from process/preparation. A failed INSERT
   -- rolls back this claim, leaving the exact prepared UUID/payload recoverable.
   v_result:=public.telegram_decision_apply(p,r.pending_request);
   IF v_result NOT IN ('SAVED','STALE','DENIED','CONFLICT') THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
   SELECT * INTO q FROM public.telegram_decision_requests WHERE request_id=r.pending_request AND account_id=a;
   IF NOT FOUND THEN RETURN jsonb_build_object('outcome','SILENT'); END IF;
   IF v_result<>'SAVED' THEN
     UPDATE public.telegram_decision_requests SET state=v_result WHERE request_id=q.request_id AND state='PREPARED';
   END IF;
   SELECT feedback_namespace INTO v_namespace FROM public.agent_accounts WHERE id=a;
   v_card:=public.telegram_review_card(q.profile_id,v_namespace,9223372036854775807,NULL,q.vacancy_id,'ALL');
   UPDATE public.telegram_browse_navigation SET
     view=CASE WHEN v_result='SAVED' AND v_card IS NOT NULL THEN 'CARD' ELSE CASE WHEN v_result='SAVED' THEN 'ERROR' ELSE v_result END END,
     vacancy_id=CASE WHEN v_card IS NULL THEN NULL ELSE q.vacancy_id END,
     context_hash=CASE WHEN v_card IS NULL THEN NULL ELSE v_card->>'contextHash' END
   WHERE account_id=a;
   -- A deleted/unsupported card can still have an exact saved result.
   IF v_result='SAVED' AND v_card IS NULL THEN
     UPDATE public.telegram_browse_navigation SET view='ERROR' WHERE account_id=a;
   END IF;
   r.screen:=public.telegram_review_screen(a,v_card,v_result);
   UPDATE public.telegram_browse_receipts SET screen=r.screen WHERE bot_id=r.bot_id AND update_id=r.update_id;
   SELECT * INTO n FROM public.telegram_browse_navigation WHERE account_id=a;
 END IF;
 -- Membership is stable; authorization and source contents are not. Never advance on claim.
 IF n.vacancy_id IS NOT NULL AND n.view IN ('CARD','REASONS','UNAVAILABLE') THEN
   SELECT feedback_namespace INTO v_namespace FROM public.agent_accounts WHERE id=a;
   v_card:=public.telegram_review_card(n.profile_id,v_namespace,9223372036854775807,NULL,n.vacancy_id,'ALL');
   IF n.list_id IS NOT NULL AND n.decision_filter=n.list_mode AND NOT EXISTS(
     SELECT FROM public.telegram_selection(n.profile_id,v_namespace,n.vacancy_id,NULL,
       n.pending_request IS NOT NULL OR public.telegram_back_visited(a,n.vacancy_id)) admission WHERE admission.list_mode=n.list_mode) THEN
     UPDATE public.telegram_browse_navigation SET view='UNAVAILABLE' WHERE account_id=a;
     r.screen:=public.telegram_review_screen(a,NULL);
   ELSIF v_card IS NULL OR (n.view<>'UNAVAILABLE' AND v_card->>'contextHash' IS DISTINCT FROM n.context_hash)
     OR (n.view<>'UNAVAILABLE' AND v_card->'decision' IS DISTINCT FROM r.screen->'card'->'decision') THEN
     UPDATE public.telegram_browse_receipts SET state='FAILED_PERMANENT' WHERE bot_id=r.bot_id AND update_id=r.update_id;
     RETURN jsonb_build_object('outcome','STALE');
   ELSE
     IF n.view='UNAVAILABLE' THEN UPDATE public.telegram_browse_navigation SET view='CARD',context_hash=v_card->>'contextHash' WHERE account_id=a; END IF;
     r.screen:=public.telegram_review_screen(a,v_card,r.screen->>'notice');
   END IF;
 ELSE
   r.screen:=public.telegram_review_screen(a,nullif(r.screen->'card','null'::jsonb),r.screen->>'notice');
 END IF;
 UPDATE public.telegram_browse_receipts SET screen=r.screen WHERE bot_id=r.bot_id AND update_id=r.update_id;
 IF r.attempts>=3 THEN RETURN jsonb_build_object('outcome','FAILED_PERMANENT'); END IF;
 r.claim:=gen_random_uuid();
 UPDATE public.telegram_browse_receipts SET state='SENDING',attempts=attempts+1,claim=r.claim WHERE bot_id=r.bot_id AND update_id=r.update_id;
 RETURN jsonb_build_object('outcome','OK','claim',r.claim,'screen',r.screen,'message_id',r.message_id);
END $$;

CREATE OR REPLACE FUNCTION public.telegram_browse_complete(p jsonb) RETURNS jsonb
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE r public.telegram_browse_receipts%ROWTYPE; a uuid; v_request jsonb:=p-'claim'-'result'-'delivered_message_id';
 f bytea:=public.telegram_browse_fingerprint(v_request); v_state text; v_message bigint;
BEGIN
 IF f IS NULL OR p->>'result' IS NULL OR p->>'result' NOT IN ('DELIVERED','PROVEN_NOT_DELIVERED','AMBIGUOUS','PERMANENT')
 OR p->>'claim' IS NULL THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 IF p->>'result'='DELIVERED' THEN
   IF jsonb_typeof(p->'delivered_message_id')<>'number' OR p->>'delivered_message_id' !~ '^[1-9][0-9]*$'
   THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
   v_message:=(p->>'delivered_message_id')::bigint;
 END IF;
 SELECT account_id INTO a FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint;
 IF NOT FOUND THEN RETURN jsonb_build_object('outcome','NOT_FOUND'); END IF;
 PERFORM 1 FROM public.agent_accounts WHERE id=a FOR UPDATE;
 PERFORM 1 FROM public.telegram_browse_navigation WHERE account_id=a FOR UPDATE;
 SELECT * INTO r FROM public.telegram_browse_receipts WHERE bot_id=p->>'bot_id' AND update_id=(p->>'update_id')::bigint FOR UPDATE;
 IF r.fingerprint<>f THEN RETURN jsonb_build_object('outcome','CONFLICT'); END IF;
 IF r.state<>'SENDING' OR r.claim IS DISTINCT FROM (p->>'claim')::uuid THEN RETURN jsonb_build_object('outcome','STALE'); END IF;
 IF p->>'result'='DELIVERED' AND r.message_id IS NOT NULL AND r.message_id<>v_message THEN RETURN jsonb_build_object('outcome','INVALID'); END IF;
 v_state:=CASE p->>'result' WHEN 'DELIVERED' THEN 'SENT' WHEN 'AMBIGUOUS' THEN 'UNCERTAIN'
 WHEN 'PERMANENT' THEN 'FAILED_PERMANENT' ELSE CASE WHEN r.attempts<3 THEN 'PENDING' ELSE 'FAILED_PERMANENT' END END;
 UPDATE public.telegram_browse_receipts SET state=v_state,claim=CASE WHEN v_state='PENDING' THEN NULL ELSE claim END
 WHERE bot_id=r.bot_id AND update_id=r.update_id;
 IF v_state='SENT' THEN UPDATE public.telegram_browse_navigation SET message_id=v_message
   WHERE account_id=a AND generation=r.generation;
   -- Receipt identity plus current generation/snapshot prevent late or replayed visits.
   UPDATE public.telegram_browse_members m SET visited=true
   FROM public.telegram_browse_navigation n
   WHERE n.account_id=a AND n.generation=r.generation AND m.account_id=n.account_id AND m.list_id=n.list_id
     AND r.screen->>'view'='CARD' AND r.screen->'counters'->>'session'=m.list_id::text
     AND r.screen->'counters'->>'position'=m.ordinal::text
     AND r.screen->'card'->>'vacancyId'=m.vacancy_id::text;
 END IF;
 RETURN jsonb_build_object('outcome',v_state);
EXCEPTION WHEN invalid_text_representation OR numeric_value_out_of_range THEN RETURN jsonb_build_object('outcome','INVALID');
END $$;

-- New private helpers receive no inherited/default runtime execution.
DO $$ DECLARE r text; f regprocedure;
BEGIN
 FOREACH r IN ARRAY ARRAY['PUBLIC','job_agent_app','job_agent_page_reader','job_agent_feedback_writer','job_agent_telegram_worker'] LOOP
  IF r='PUBLIC' OR EXISTS(SELECT FROM pg_catalog.pg_roles WHERE rolname=r) THEN
   FOREACH f IN ARRAY ARRAY['public.telegram_back_visited(uuid,bigint)'::regprocedure,'public.telegram_back_directions(uuid)'::regprocedure] LOOP
    EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %s',f,CASE WHEN r='PUBLIC' THEN 'PUBLIC' ELSE quote_ident(r) END);
   END LOOP;
  END IF;
 END LOOP;
END $$;
