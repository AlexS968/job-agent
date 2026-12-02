-- B2a stores only normalized command identity and bounded delivery state.
-- Receipt retention is indefinite until a separately reviewed policy exists.
CREATE TABLE public.telegram_update_receipts (
    bot_id text NOT NULL CHECK (bot_id ~ '^[1-9][0-9]*$' AND length(bot_id) <= 19
        AND bot_id::numeric <= 9223372036854775807),
    update_id bigint NOT NULL CHECK (update_id >= 0),
    command_kind text NOT NULL CHECK (command_kind IN ('START_LINK', 'STATUS')),
    command_fingerprint bytea NOT NULL CHECK (octet_length(command_fingerprint) = 32),
    telegram_user_id bigint NOT NULL CHECK (telegram_user_id > 0),
    private_chat_id bigint NOT NULL CHECK (private_chat_id = telegram_user_id),
    account_id uuid NOT NULL REFERENCES public.agent_accounts(id),
    link_id uuid REFERENCES public.telegram_account_links(id),
    result_code text NOT NULL CHECK (result_code IN
        ('OK', 'ALREADY_CAPTURED', 'EXPIRED', 'CANCELLED', 'LOCKED',
         'PENDING_CONFIRMATION', 'ACTIVE', 'GRANTS_EXPIRED')),
    message_key text NOT NULL CHECK (message_key IN
        ('CONNECTION_CODE', 'LINK_UNUSABLE', 'STATUS_PENDING_CONFIRMATION',
         'STATUS_ACTIVE', 'STATUS_GRANTS_EXPIRED')),
    ui_locale text NOT NULL CHECK (ui_locale IN ('en', 'de', 'ru')),
    reply_kind text NOT NULL CHECK (reply_kind IN ('CODE', 'ORDINARY')),
    delivery_state text NOT NULL DEFAULT 'PENDING' CHECK (delivery_state IN
        ('PENDING', 'SENDING', 'SENT', 'UNCERTAIN', 'FAILED_PERMANENT')),
    attempt_count integer NOT NULL DEFAULT 0 CHECK (attempt_count BETWEEN 0 AND 3),
    claim_id uuid,
    claimed_at timestamptz,
    claim_verifier bytea CHECK (claim_verifier IS NULL OR octet_length(claim_verifier) = 32),
    telegram_message_id bigint CHECK (telegram_message_id IS NULL OR telegram_message_id > 0),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    updated_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    PRIMARY KEY (bot_id, update_id),
    CONSTRAINT telegram_receipt_command_shape CHECK (
        (command_kind = 'START_LINK' AND link_id IS NOT NULL AND
            ((reply_kind = 'CODE' AND result_code = 'OK' AND message_key = 'CONNECTION_CODE')
             OR (reply_kind = 'ORDINARY' AND result_code IN
                ('ALREADY_CAPTURED', 'EXPIRED', 'CANCELLED', 'LOCKED')
                AND message_key = 'LINK_UNUSABLE')))
        OR (command_kind = 'STATUS' AND link_id IS NULL AND reply_kind = 'ORDINARY'
            AND ((result_code = 'PENDING_CONFIRMATION' AND message_key = 'STATUS_PENDING_CONFIRMATION')
              OR (result_code = 'ACTIVE' AND message_key = 'STATUS_ACTIVE')
              OR (result_code = 'GRANTS_EXPIRED' AND message_key = 'STATUS_GRANTS_EXPIRED')))),
    CONSTRAINT telegram_receipt_delivery_shape CHECK (
        (delivery_state = 'PENDING' AND claim_id IS NULL AND claimed_at IS NULL
            AND telegram_message_id IS NULL)
        OR (delivery_state = 'SENDING' AND claim_id IS NOT NULL AND claimed_at IS NOT NULL
            AND telegram_message_id IS NULL AND attempt_count > 0)
        OR (delivery_state = 'SENT' AND claim_id IS NOT NULL AND claimed_at IS NOT NULL
            AND telegram_message_id IS NOT NULL AND attempt_count > 0)
        OR (delivery_state IN ('UNCERTAIN', 'FAILED_PERMANENT')
            AND telegram_message_id IS NULL)),
    CONSTRAINT telegram_receipt_code_shape CHECK (
        (reply_kind = 'CODE' AND
            ((delivery_state = 'PENDING' AND attempt_count = 0 AND claim_verifier IS NOT NULL)
             OR (delivery_state <> 'PENDING' AND claim_verifier IS NULL)))
        OR (reply_kind = 'ORDINARY' AND claim_verifier IS NULL))
);

-- NULL means invalid. The digest participates only for START_LINK; STATUS
-- requires a NULL digest. UTF-8 bytes are SHA-256 of this exact canonical text:
-- v1|bot|update|kind|lowercase-digest-hex-or-dash|user|chat.
CREATE FUNCTION public.telegram_command_fingerprint(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint)
RETURNS bytea LANGUAGE plpgsql IMMUTABLE SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF p_bot IS NULL OR p_bot !~ '^[1-9][0-9]*$' OR length(p_bot) > 19 THEN RETURN NULL; END IF;
    IF p_bot::numeric > 9223372036854775807 OR p_update IS NULL OR p_update < 0
       OR p_user IS NULL OR p_user <= 0 OR p_chat IS NULL OR p_chat <> p_user
       OR p_kind IS NULL OR p_kind NOT IN ('START_LINK','STATUS')
       OR (p_kind = 'START_LINK' AND (p_digest IS NULL OR octet_length(p_digest) <> 32))
       OR (p_kind = 'STATUS' AND p_digest IS NOT NULL) THEN RETURN NULL; END IF;
    RETURN sha256(convert_to('v1|' || p_bot || '|' || p_update::text || '|' || p_kind
        || '|' || CASE WHEN p_digest IS NULL THEN '-' ELSE encode(p_digest, 'hex') END
        || '|' || p_user::text || '|' || p_chat::text, 'UTF8'));
END;
$$;

CREATE FUNCTION public.telegram_process_update(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint)
RETURNS TABLE(outcome text, message_key text, ui_locale text,
    confirmation_code text, claim_capability uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fingerprint bytea; v_existing public.telegram_update_receipts%ROWTYPE;
        v_result text; v_link uuid; v_code text; v_account uuid; v_locale text;
        v_message text; v_reply text; v_capability uuid;
BEGIN
    v_fingerprint := public.telegram_command_fingerprint(p_bot,p_update,p_kind,p_digest,p_user,p_chat);
    IF v_fingerprint IS NULL THEN
        RETURN QUERY SELECT 'INVALID'::text,NULL::text,NULL::text,NULL::text,NULL::uuid; RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(p_bot || ':' || p_update::text, 36));
    SELECT * INTO v_existing FROM public.telegram_update_receipts r
        WHERE r.bot_id = p_bot AND r.update_id = p_update FOR UPDATE;
    IF FOUND THEN
        RETURN QUERY SELECT CASE WHEN v_existing.command_fingerprint = v_fingerprint
            THEN 'REPLAY' ELSE 'CONFLICT' END::text,
            NULL::text,NULL::text,NULL::text,NULL::uuid;
        RETURN;
    END IF;
    IF p_kind = 'START_LINK' THEN
        SELECT c.outcome,c.link_id,c.confirmation_code INTO v_result,v_link,v_code
            FROM public.telegram_capture_link(p_bot,p_digest,p_user,p_chat) c;
        IF v_result = 'OK' THEN
            v_message := 'CONNECTION_CODE'; v_reply := 'CODE';
        ELSIF v_result IN ('ALREADY_CAPTURED','EXPIRED','CANCELLED','LOCKED') THEN
            v_message := 'LINK_UNUSABLE'; v_reply := 'ORDINARY';
        ELSE
            RETURN QUERY SELECT 'SILENT'::text,NULL::text,NULL::text,NULL::text,NULL::uuid;
            RETURN;
        END IF;
        SELECT l.account_id INTO v_account FROM public.telegram_account_links l WHERE l.id = v_link;
    ELSE
        SELECT s.connection_state INTO v_result
            FROM public.telegram_connection_status(p_bot,p_user,p_chat) s;
        IF v_result IS NULL THEN
            RETURN QUERY SELECT 'SILENT'::text,NULL::text,NULL::text,NULL::text,NULL::uuid;
            RETURN;
        END IF;
        v_message := 'STATUS_' || v_result; v_reply := 'ORDINARY';
        IF v_result = 'PENDING_CONFIRMATION' THEN
            SELECT l.account_id INTO v_account FROM public.telegram_account_links l
                JOIN public.agent_accounts a ON a.id=l.account_id
                WHERE l.bot_id=p_bot AND l.candidate_telegram_user_id=p_user
                  AND l.candidate_private_chat_id=p_chat AND l.state='CAPTURED'
                  AND l.confirmation_deadline > statement_timestamp() AND a.state='ACTIVE'
                ORDER BY l.id LIMIT 1;
        ELSE
            SELECT i.account_id INTO v_account FROM public.account_external_identities i
                JOIN public.agent_accounts a ON a.id=i.account_id
                WHERE i.provider='TELEGRAM' AND i.state='ACTIVE' AND a.state='ACTIVE'
                  AND i.issuer=p_bot AND i.telegram_user_id=p_user AND i.private_chat_id=p_chat;
        END IF;
    END IF;
    SELECT CASE WHEN a.ui_locale IN ('en','de','ru') THEN a.ui_locale ELSE 'en' END
        INTO v_locale FROM public.agent_accounts a WHERE a.id=v_account AND a.state='ACTIVE';
    IF v_locale IS NULL THEN
        RETURN QUERY SELECT 'SILENT'::text,NULL::text,NULL::text,NULL::text,NULL::uuid;
        RETURN;
    END IF;
    IF v_reply='CODE' THEN v_capability := gen_random_uuid(); END IF;
    INSERT INTO public.telegram_update_receipts(bot_id,update_id,command_kind,command_fingerprint,
        telegram_user_id,private_chat_id,account_id,link_id,result_code,message_key,
        ui_locale,reply_kind,claim_verifier)
    VALUES (p_bot,p_update,p_kind,v_fingerprint,p_user,p_chat,v_account,v_link,
        v_result,v_message,v_locale,v_reply,
        CASE WHEN v_capability IS NULL THEN NULL ELSE
            sha256(convert_to(p_bot || ':' || p_update::text || ':' || v_capability::text,'UTF8')) END);
    RETURN QUERY SELECT 'OK'::text,v_message,v_locale,v_code,v_capability;
END;
$$;

CREATE FUNCTION public.telegram_reconcile_update(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint)
RETURNS TABLE(outcome text, delivery_state text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fingerprint bytea; v_stored bytea; v_state text;
BEGIN
    v_fingerprint := public.telegram_command_fingerprint(p_bot,p_update,p_kind,p_digest,p_user,p_chat);
    IF v_fingerprint IS NULL THEN RETURN QUERY SELECT 'INVALID'::text,NULL::text; RETURN; END IF;
    SELECT r.command_fingerprint,r.delivery_state INTO v_stored,v_state
        FROM public.telegram_update_receipts r WHERE r.bot_id=p_bot AND r.update_id=p_update;
    IF NOT FOUND THEN RETURN QUERY SELECT 'NOT_FOUND'::text,NULL::text; RETURN; END IF;
    IF v_stored <> v_fingerprint THEN RETURN QUERY SELECT 'CONFLICT'::text,NULL::text; RETURN; END IF;
    RETURN QUERY SELECT 'FOUND'::text,v_state;
END;
$$;

CREATE FUNCTION public.telegram_claim_reply(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint, p_capability uuid)
RETURNS TABLE(outcome text, claim_id uuid, message_key text, ui_locale text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fingerprint bytea; v_receipt public.telegram_update_receipts%ROWTYPE;
        v_state text; v_account uuid; v_locale text; v_message text; v_claim uuid;
BEGIN
    v_fingerprint := public.telegram_command_fingerprint(p_bot,p_update,p_kind,p_digest,p_user,p_chat);
    IF v_fingerprint IS NULL THEN
        RETURN QUERY SELECT 'INVALID'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
    END IF;
    SELECT * INTO v_receipt FROM public.telegram_update_receipts r
        WHERE r.bot_id=p_bot AND r.update_id=p_update FOR UPDATE;
    IF NOT FOUND THEN RETURN QUERY SELECT 'NOT_FOUND'::text,NULL::uuid,NULL::text,NULL::text; RETURN; END IF;
    IF v_receipt.command_fingerprint <> v_fingerprint THEN
        RETURN QUERY SELECT 'CONFLICT'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
    END IF;
    IF v_receipt.delivery_state='SENDING' THEN
        UPDATE public.telegram_update_receipts r SET delivery_state='UNCERTAIN',
            claim_verifier=NULL,updated_at=statement_timestamp()
            WHERE r.bot_id=p_bot AND r.update_id=p_update;
        RETURN QUERY SELECT 'UNCERTAIN'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
    END IF;
    IF v_receipt.delivery_state<>'PENDING' THEN
        RETURN QUERY SELECT v_receipt.delivery_state,NULL::uuid,NULL::text,NULL::text; RETURN;
    END IF;
    IF v_receipt.reply_kind='CODE' THEN
        IF p_capability IS NULL THEN
            UPDATE public.telegram_update_receipts r SET delivery_state='UNCERTAIN',
                claim_verifier=NULL,updated_at=statement_timestamp()
                WHERE r.bot_id=p_bot AND r.update_id=p_update;
            RETURN QUERY SELECT 'UNCERTAIN'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
        IF sha256(convert_to(p_bot || ':' || p_update::text || ':' || p_capability::text,'UTF8'))
           <> v_receipt.claim_verifier THEN
            RETURN QUERY SELECT 'MISMATCH'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
        IF NOT EXISTS (SELECT 1 FROM public.telegram_account_links l
            JOIN public.agent_accounts a ON a.id=l.account_id
            WHERE l.id=v_receipt.link_id AND l.account_id=v_receipt.account_id
              AND l.bot_id=p_bot AND l.expected_telegram_user_id=p_user
              AND l.candidate_private_chat_id=p_chat AND l.state='CAPTURED'
              AND l.confirmation_deadline>statement_timestamp() AND a.state='ACTIVE') THEN
            UPDATE public.telegram_update_receipts r SET delivery_state='FAILED_PERMANENT',
                claim_verifier=NULL,updated_at=statement_timestamp()
                WHERE r.bot_id=p_bot AND r.update_id=p_update;
            RETURN QUERY SELECT 'SILENT'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
        v_message := 'CONNECTION_CODE'; v_locale := v_receipt.ui_locale;
    ELSE
        IF p_capability IS NOT NULL THEN
            RETURN QUERY SELECT 'MISMATCH'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
        IF v_receipt.command_kind='STATUS' THEN
            SELECT s.connection_state INTO v_state
                FROM public.telegram_connection_status(p_bot,p_user,p_chat) s;
            IF v_state IS NOT NULL THEN
                v_message := 'STATUS_' || v_state;
                IF v_state='PENDING_CONFIRMATION' THEN
                    SELECT l.account_id INTO v_account FROM public.telegram_account_links l
                        WHERE l.bot_id=p_bot AND l.candidate_telegram_user_id=p_user
                          AND l.candidate_private_chat_id=p_chat AND l.state='CAPTURED'
                          AND l.confirmation_deadline>statement_timestamp() ORDER BY l.id LIMIT 1;
                ELSE
                    SELECT i.account_id INTO v_account FROM public.account_external_identities i
                        WHERE i.provider='TELEGRAM' AND i.state='ACTIVE' AND i.issuer=p_bot
                          AND i.telegram_user_id=p_user AND i.private_chat_id=p_chat;
                END IF;
            END IF;
        ELSE
            SELECT l.account_id INTO v_account FROM public.telegram_account_links l
                JOIN public.agent_accounts a ON a.id=l.account_id
                WHERE l.id=v_receipt.link_id AND l.bot_id=p_bot
                  AND l.expected_telegram_user_id=p_user AND a.state='ACTIVE'
                  AND l.state IN ('CAPTURED','EXPIRED','CANCELLED','LOCKED');
            v_message := 'LINK_UNUSABLE';
        END IF;
        IF v_account IS DISTINCT FROM v_receipt.account_id OR v_message IS NULL THEN
            UPDATE public.telegram_update_receipts r SET delivery_state='FAILED_PERMANENT',
                updated_at=statement_timestamp() WHERE r.bot_id=p_bot AND r.update_id=p_update;
            RETURN QUERY SELECT 'SILENT'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
        SELECT CASE WHEN a.ui_locale IN ('en','de','ru') THEN a.ui_locale ELSE 'en' END
            INTO v_locale FROM public.agent_accounts a WHERE a.id=v_account AND a.state='ACTIVE';
        IF v_locale IS NULL THEN
            UPDATE public.telegram_update_receipts r SET delivery_state='FAILED_PERMANENT',
                updated_at=statement_timestamp() WHERE r.bot_id=p_bot AND r.update_id=p_update;
            RETURN QUERY SELECT 'SILENT'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
        END IF;
    END IF;
    IF v_receipt.attempt_count >= 3 THEN
        UPDATE public.telegram_update_receipts r SET delivery_state='FAILED_PERMANENT',
            claim_verifier=NULL,updated_at=statement_timestamp()
            WHERE r.bot_id=p_bot AND r.update_id=p_update;
        RETURN QUERY SELECT 'LIMIT_REACHED'::text,NULL::uuid,NULL::text,NULL::text; RETURN;
    END IF;
    v_claim := gen_random_uuid();
    UPDATE public.telegram_update_receipts r SET delivery_state='SENDING',claim_id=v_claim,
        claimed_at=statement_timestamp(),attempt_count=attempt_count+1,claim_verifier=NULL,
        result_code=CASE WHEN command_kind='STATUS' THEN v_state ELSE result_code END,
        message_key=v_message,ui_locale=v_locale,updated_at=statement_timestamp()
        WHERE r.bot_id=p_bot AND r.update_id=p_update;
    RETURN QUERY SELECT 'OK'::text,v_claim,v_message,v_locale;
END;
$$;

CREATE FUNCTION public.telegram_complete_reply(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint, p_claim uuid,
    p_result text, p_message bigint)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fingerprint bytea; v_receipt public.telegram_update_receipts%ROWTYPE;
        v_next text;
BEGIN
    v_fingerprint := public.telegram_command_fingerprint(p_bot,p_update,p_kind,p_digest,p_user,p_chat);
    IF v_fingerprint IS NULL OR p_claim IS NULL OR p_result IS NULL OR p_result NOT IN
        ('DELIVERED','PROVEN_NOT_DELIVERED','AMBIGUOUS','PERMANENT')
       OR (p_result='DELIVERED' AND (p_message IS NULL OR p_message<=0))
       OR (p_result<>'DELIVERED' AND p_message IS NOT NULL) THEN RETURN 'INVALID'; END IF;
    SELECT * INTO v_receipt FROM public.telegram_update_receipts r
        WHERE r.bot_id=p_bot AND r.update_id=p_update FOR UPDATE;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    IF v_receipt.command_fingerprint<>v_fingerprint THEN RETURN 'CONFLICT'; END IF;
    IF v_receipt.delivery_state<>'SENDING' OR v_receipt.claim_id IS DISTINCT FROM p_claim THEN
        RETURN 'STALE';
    END IF;
    v_next := CASE WHEN p_result='DELIVERED' THEN 'SENT'
        WHEN p_result='PROVEN_NOT_DELIVERED' AND v_receipt.reply_kind='ORDINARY'
            AND v_receipt.attempt_count<3 THEN 'PENDING'
        WHEN p_result='PROVEN_NOT_DELIVERED' AND v_receipt.reply_kind='ORDINARY'
            THEN 'FAILED_PERMANENT'
        WHEN p_result='PERMANENT' THEN 'FAILED_PERMANENT'
        ELSE 'UNCERTAIN' END;
    UPDATE public.telegram_update_receipts r SET delivery_state=v_next,
        telegram_message_id=CASE WHEN v_next='SENT' THEN p_message ELSE NULL END,
        claim_id=CASE WHEN v_next='PENDING' THEN NULL ELSE claim_id END,
        claimed_at=CASE WHEN v_next='PENDING' THEN NULL ELSE claimed_at END,
        updated_at=statement_timestamp()
        WHERE r.bot_id=p_bot AND r.update_id=p_update;
    RETURN v_next;
END;
$$;

CREATE FUNCTION public.telegram_receipt_stats()
RETURNS TABLE(receipt_count bigint, oldest_at timestamptz, total_bytes bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT count(*),min(created_at),pg_total_relation_size('public.telegram_update_receipts'::regclass)
    FROM public.telegram_update_receipts;
$$;

-- V34/V35 objects showed that bootstrap may install broad defaults. Remove them.
REVOKE ALL ON public.telegram_update_receipts FROM PUBLIC;
-- Historical trigger functions are not callable as ordinary functions, but their
-- inherited PUBLIC EXECUTE ACL would violate the worker's exact function allowlist.
DO $$
DECLARE function_name text;
BEGIN
    FOREACH function_name IN ARRAY ARRAY[
        'public.invalidate_vacancy_evaluation_input()',
        'public.invalidate_source_evaluation_input()',
        'public.invalidate_linked_evaluation_input()',
        'public.invalidate_linkedin_card_evaluation_input()'] LOOP
        IF to_regprocedure(function_name) IS NOT NULL THEN
            EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC',function_name);
        END IF;
    END LOOP;
END;
$$;
DO $$
DECLARE role_name text; function_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
        IF EXISTS (SELECT 1 FROM pg_catalog.pg_roles WHERE rolname=role_name) THEN
            EXECUTE format('REVOKE ALL ON TABLE public.telegram_update_receipts FROM %I',role_name);
            FOR function_name IN
                SELECT p.oid::regprocedure::text FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
                WHERE n.nspname='public' AND p.proname IN
                    ('telegram_command_fingerprint','telegram_process_update',
                     'telegram_reconcile_update','telegram_claim_reply',
                     'telegram_complete_reply','telegram_receipt_stats')
            LOOP
                EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %I',function_name,role_name);
            END LOOP;
        END IF;
    END LOOP;
END;
$$;
REVOKE ALL ON FUNCTION public.telegram_command_fingerprint(text,bigint,text,bytea,bigint,bigint),
    public.telegram_process_update(text,bigint,text,bytea,bigint,bigint),
    public.telegram_reconcile_update(text,bigint,text,bytea,bigint,bigint),
    public.telegram_claim_reply(text,bigint,text,bytea,bigint,bigint,uuid),
    public.telegram_complete_reply(text,bigint,text,bytea,bigint,bigint,uuid,text,bigint),
    public.telegram_receipt_stats() FROM PUBLIC;
