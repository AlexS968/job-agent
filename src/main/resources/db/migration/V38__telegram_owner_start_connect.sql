-- Owner connection by Start: possession of the operator-issued link plus the exact expected
-- Telegram user/private chat replaces the out-of-band confirmation code for OWNER_CONNECT
-- links only. TESTER_CONNECT keeps the code flow. Capture and confirmation run in the same
-- transaction, so a failure rolls both back. CREATE OR REPLACE preserves the V36 ACLs.
ALTER TABLE public.telegram_update_receipts DROP CONSTRAINT telegram_receipt_command_shape;
ALTER TABLE public.telegram_update_receipts ADD CONSTRAINT telegram_receipt_command_shape CHECK (
    (command_kind = 'START_LINK' AND link_id IS NOT NULL AND
        ((reply_kind = 'CODE' AND result_code = 'OK' AND message_key = 'CONNECTION_CODE')
         OR (reply_kind = 'ORDINARY' AND result_code IN
            ('ALREADY_CAPTURED', 'EXPIRED', 'CANCELLED', 'LOCKED')
            AND message_key = 'LINK_UNUSABLE')
         OR (reply_kind = 'ORDINARY' AND result_code = 'ACTIVE' AND message_key = 'STATUS_ACTIVE')
         OR (reply_kind = 'ORDINARY' AND result_code = 'GRANTS_EXPIRED'
            AND message_key = 'STATUS_GRANTS_EXPIRED')))
    OR (command_kind = 'STATUS' AND link_id IS NULL AND reply_kind = 'ORDINARY'
        AND ((result_code = 'PENDING_CONFIRMATION' AND message_key = 'STATUS_PENDING_CONFIRMATION')
          OR (result_code = 'ACTIVE' AND message_key = 'STATUS_ACTIVE')
          OR (result_code = 'GRANTS_EXPIRED' AND message_key = 'STATUS_GRANTS_EXPIRED'))));

CREATE OR REPLACE FUNCTION public.telegram_process_update(p_bot text, p_update bigint,
    p_kind text, p_digest bytea, p_user bigint, p_chat bigint)
RETURNS TABLE(outcome text, message_key text, ui_locale text,
    confirmation_code text, claim_capability uuid)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_fingerprint bytea; v_existing public.telegram_update_receipts%ROWTYPE;
        v_result text; v_link uuid; v_code text; v_account uuid; v_locale text;
        v_message text; v_reply text; v_capability uuid; v_purpose text; v_confirm text;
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
            SELECT l.purpose INTO v_purpose FROM public.telegram_account_links l WHERE l.id = v_link;
            IF v_purpose = 'OWNER_CONNECT' THEN
                v_confirm := public.telegram_confirm_link(v_link,p_bot,v_purpose,p_user,v_code);
                IF v_confirm IS DISTINCT FROM 'OK' THEN
                    RAISE EXCEPTION 'Owner link confirmation failed';
                END IF;
                SELECT s.connection_state INTO v_result
                    FROM public.telegram_connection_status(p_bot,p_user,p_chat) s;
                IF v_result IS NULL OR v_result NOT IN ('ACTIVE','GRANTS_EXPIRED') THEN
                    RAISE EXCEPTION 'Owner link status unavailable';
                END IF;
                v_message := 'STATUS_' || v_result; v_reply := 'ORDINARY'; v_code := NULL;
            ELSE
                v_message := 'CONNECTION_CODE'; v_reply := 'CODE';
            END IF;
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
                WHERE l.bot_id=p_bot AND l.expected_telegram_user_id=p_user
                  AND l.candidate_telegram_user_id=p_user AND l.candidate_private_chat_id=p_chat
                  AND l.state='CAPTURED' AND l.confirmation_deadline > statement_timestamp()
                  AND a.state='ACTIVE'
                ORDER BY a.id,l.id LIMIT 1;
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

CREATE OR REPLACE FUNCTION public.telegram_claim_reply(p_bot text, p_update bigint,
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
        IF v_receipt.command_kind='STATUS' OR v_receipt.result_code IN ('ACTIVE','GRANTS_EXPIRED') THEN
            SELECT s.connection_state INTO v_state
                FROM public.telegram_connection_status(p_bot,p_user,p_chat) s;
            IF v_receipt.command_kind='START_LINK' AND (v_state IS NULL OR v_state NOT IN ('ACTIVE','GRANTS_EXPIRED')) THEN
                v_state := NULL;
            END IF;
            IF v_state IS NOT NULL THEN
                v_message := 'STATUS_' || v_state;
                IF v_state='PENDING_CONFIRMATION' THEN
                    SELECT l.account_id INTO v_account FROM public.telegram_account_links l
                        JOIN public.agent_accounts a ON a.id=l.account_id
                        WHERE l.bot_id=p_bot AND l.expected_telegram_user_id=p_user
                          AND l.candidate_telegram_user_id=p_user AND l.candidate_private_chat_id=p_chat
                          AND l.state='CAPTURED' AND l.confirmation_deadline>statement_timestamp()
                          AND a.state='ACTIVE' ORDER BY a.id,l.id LIMIT 1;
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
        result_code=CASE WHEN command_kind='STATUS' OR result_code IN ('ACTIVE','GRANTS_EXPIRED')
            THEN v_state ELSE result_code END,
        message_key=v_message,ui_locale=v_locale,updated_at=statement_timestamp()
        WHERE r.bot_id=p_bot AND r.update_id=p_update;
    RETURN QUERY SELECT 'OK'::text,v_claim,v_message,v_locale;
END;
$$;

