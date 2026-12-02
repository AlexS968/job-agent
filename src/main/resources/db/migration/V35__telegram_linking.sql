-- B1: operator-controlled Telegram linking. No transport privileges are installed here.
CREATE UNIQUE INDEX agent_accounts_one_active_tester ON public.agent_accounts ((role))
    WHERE role = 'TESTER' AND state = 'ACTIVE';

CREATE FUNCTION public.check_tester_grant_expiry()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_created timestamptz; v_role text;
BEGIN
    SELECT role, created_at INTO v_role, v_created FROM public.agent_accounts WHERE id = NEW.account_id;
    IF v_role = 'TESTER' AND (NEW.expires_at IS NULL
        OR NEW.expires_at > v_created + interval '31 days') THEN
        RAISE EXCEPTION 'Invalid tester grant expiry';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER tester_grant_expiry BEFORE INSERT OR UPDATE ON public.account_profile_grants
    FOR EACH ROW EXECUTE FUNCTION public.check_tester_grant_expiry();
REVOKE ALL ON FUNCTION public.check_tester_grant_expiry() FROM PUBLIC;

CREATE TABLE public.telegram_tester_requests (
    idempotency_key uuid PRIMARY KEY,
    request_fingerprint bytea NOT NULL CHECK (octet_length(request_fingerprint) = 32),
    account_id uuid NOT NULL UNIQUE REFERENCES public.agent_accounts(id),
    created_at timestamptz NOT NULL DEFAULT statement_timestamp()
);

CREATE TABLE public.telegram_account_links (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    account_id uuid NOT NULL REFERENCES public.agent_accounts(id),
    bot_id text NOT NULL CHECK (bot_id ~ '^[1-9][0-9]*$' AND length(bot_id) <= 19
        AND bot_id::numeric <= 9223372036854775807),
    purpose text NOT NULL CHECK (purpose IN ('OWNER_CONNECT', 'TESTER_CONNECT')),
    expected_telegram_user_id bigint NOT NULL CHECK (expected_telegram_user_id > 0),
    token_digest bytea NOT NULL UNIQUE CHECK (octet_length(token_digest) = 32),
    state text NOT NULL DEFAULT 'ISSUED' CHECK (state IN
        ('ISSUED', 'CAPTURED', 'CONFIRMED', 'CANCELLED', 'EXPIRED', 'LOCKED')),
    issued_at timestamptz NOT NULL DEFAULT statement_timestamp(),
    capture_deadline timestamptz NOT NULL,
    candidate_telegram_user_id bigint,
    candidate_private_chat_id bigint,
    captured_at timestamptz,
    confirmation_deadline timestamptz,
    code_verifier bytea,
    wrong_attempts integer NOT NULL DEFAULT 0 CHECK (wrong_attempts BETWEEN 0 AND 5),
    confirmed_identity_id bigint REFERENCES public.account_external_identities(id),
    finished_at timestamptz,
    CONSTRAINT telegram_link_shape CHECK (
        (state = 'ISSUED' AND candidate_telegram_user_id IS NULL
            AND candidate_private_chat_id IS NULL AND captured_at IS NULL
            AND confirmation_deadline IS NULL AND code_verifier IS NULL
            AND confirmed_identity_id IS NULL AND finished_at IS NULL AND wrong_attempts = 0)
        OR (state = 'CAPTURED' AND candidate_telegram_user_id IS NOT NULL
            AND candidate_private_chat_id IS NOT NULL AND captured_at IS NOT NULL
            AND confirmation_deadline IS NOT NULL AND code_verifier IS NOT NULL
            AND confirmed_identity_id IS NULL AND finished_at IS NULL AND wrong_attempts < 5)
        OR (state = 'CONFIRMED' AND candidate_telegram_user_id IS NOT NULL
            AND candidate_private_chat_id IS NOT NULL AND captured_at IS NOT NULL
            AND confirmation_deadline IS NOT NULL AND code_verifier IS NULL
            AND confirmed_identity_id IS NOT NULL AND finished_at IS NOT NULL)
        OR (state IN ('CANCELLED', 'EXPIRED', 'LOCKED') AND code_verifier IS NULL
            AND confirmed_identity_id IS NULL AND finished_at IS NOT NULL)),
    CONSTRAINT telegram_link_deadlines CHECK (capture_deadline = issued_at + interval '15 minutes'
        AND (confirmation_deadline IS NULL OR confirmation_deadline = captured_at + interval '30 minutes')),
    CONSTRAINT telegram_link_candidate CHECK (
        (candidate_telegram_user_id IS NULL AND candidate_private_chat_id IS NULL)
        OR (candidate_telegram_user_id IS NOT NULL AND candidate_private_chat_id IS NOT NULL
            AND candidate_telegram_user_id = expected_telegram_user_id
            AND candidate_private_chat_id = candidate_telegram_user_id))
);
CREATE UNIQUE INDEX telegram_one_open_link ON public.telegram_account_links(account_id)
    WHERE state IN ('ISSUED', 'CAPTURED');
CREATE UNIQUE INDEX telegram_one_active_identity_per_account
    ON public.account_external_identities(account_id)
    WHERE provider = 'TELEGRAM' AND state = 'ACTIVE';

CREATE TABLE public.telegram_link_audit (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_type text NOT NULL CHECK (event_type IN
        ('TESTER_CREATE', 'LINK_ISSUE', 'LINK_CAPTURE', 'LINK_CONFIRM', 'LINK_CANCEL',
         'OWNER_DISCONNECT', 'TESTER_REVOKE', 'LINK_EXPIRE')),
    link_id uuid REFERENCES public.telegram_account_links(id),
    account_id uuid REFERENCES public.agent_accounts(id),
    outcome text NOT NULL CHECK (outcome IN
        ('OK', 'REPLAY', 'NOT_FOUND', 'EXPIRED', 'CANCELLED', 'WRONG_STATE', 'LOCKED',
         'MISMATCH', 'IDENTITY_REVOKED', 'IDENTITY_IN_USE', 'ACCOUNT_SUSPENDED',
         'LIMIT_REACHED', 'CONFLICT', 'ALREADY_CAPTURED', 'WRONG_CODE')),
    occurred_at timestamptz NOT NULL DEFAULT statement_timestamp()
);

CREATE FUNCTION public.telegram_create_tester(p_key uuid, p_expiry timestamptz)
RETURNS TABLE(outcome text, account_id uuid, feedback_namespace text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_existing public.telegram_tester_requests%ROWTYPE; v_account uuid;
        v_fingerprint bytea; v_now timestamptz := statement_timestamp();
BEGIN
    IF p_key IS NULL OR p_expiry IS NULL THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    -- Canonical fixed profiles and capabilities; UTC instant is epoch microseconds.
    v_fingerprint := sha256(convert_to('v1|' || p_key::text || '|' ||
        (extract(epoch FROM p_expiry) * 1000000)::numeric(30,0)::text ||
        '|alex-at:BROWSE,DECIDE;alex-de:BROWSE,DECIDE', 'UTF8'));
    PERFORM pg_advisory_xact_lock(hashtextextended(p_key::text, 35));
    SELECT * INTO v_existing FROM public.telegram_tester_requests WHERE idempotency_key = p_key;
    IF FOUND THEN
        IF v_existing.request_fingerprint = v_fingerprint THEN
            RETURN QUERY SELECT 'REPLAY'::text, a.id, a.feedback_namespace::text
                FROM public.agent_accounts a WHERE a.id = v_existing.account_id;
        ELSE
            RETURN QUERY SELECT 'CONFLICT'::text, NULL::uuid, NULL::text;
        END IF;
        RETURN;
    END IF;
    IF p_expiry <= v_now OR p_expiry > v_now + interval '31 days' THEN
        RETURN QUERY SELECT 'EXPIRED'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.agent_accounts a WHERE a.role = 'TESTER' AND a.state = 'ACTIVE') THEN
        RETURN QUERY SELECT 'LIMIT_REACHED'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    BEGIN
        INSERT INTO public.agent_accounts(role, feedback_namespace, created_at)
        VALUES ('TESTER', 'acct_' || replace(gen_random_uuid()::text, '-', ''), v_now)
        RETURNING id INTO v_account;
    EXCEPTION WHEN unique_violation THEN
        RETURN QUERY SELECT 'LIMIT_REACHED'::text, NULL::uuid, NULL::text; RETURN;
    END;
    INSERT INTO public.account_profile_grants(account_id, profile_id, can_browse, can_decide, expires_at)
    VALUES (v_account, 'alex-at', true, true, p_expiry), (v_account, 'alex-de', true, true, p_expiry);
    INSERT INTO public.telegram_tester_requests VALUES (p_key, v_fingerprint, v_account, v_now);
    INSERT INTO public.telegram_link_audit(event_type, account_id, outcome)
        VALUES ('TESTER_CREATE', v_account, 'OK');
    RETURN QUERY SELECT 'OK'::text, a.id, a.feedback_namespace::text
        FROM public.agent_accounts a WHERE a.id = v_account;
END;
$$;

-- Helpers are private to the migration owner; callers never receive secret columns.
CREATE FUNCTION public.telegram_expire_link(p_link uuid)
RETURNS boolean LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_count integer;
BEGIN
    UPDATE public.telegram_account_links l SET state = 'EXPIRED', code_verifier = NULL,
        finished_at = statement_timestamp()
    WHERE l.id = p_link AND ((l.state = 'ISSUED' AND l.capture_deadline <= statement_timestamp())
        OR (l.state = 'CAPTURED' AND l.confirmation_deadline <= statement_timestamp()));
    GET DIAGNOSTICS v_count = ROW_COUNT;
    IF v_count > 0 THEN
        INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
        SELECT 'LINK_EXPIRE', l.id, l.account_id, 'EXPIRED'
        FROM public.telegram_account_links l WHERE l.id = p_link;
    END IF;
    RETURN v_count > 0;
END;
$$;

CREATE FUNCTION public.telegram_issue_link(p_account uuid, p_bot text, p_purpose text,
    p_user bigint, p_digest bytea)
RETURNS TABLE(outcome text, link_id uuid, capture_deadline timestamptz)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_account public.agent_accounts%ROWTYPE; v_open uuid; v_id uuid;
        v_now timestamptz := statement_timestamp();
BEGIN
    IF p_bot IS NULL OR p_bot !~ '^[1-9][0-9]*$' OR length(p_bot) > 19 THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    IF p_bot::numeric > 9223372036854775807 OR p_user IS NULL OR p_user <= 0
       OR p_digest IS NULL OR octet_length(p_digest) <> 32
       OR p_purpose NOT IN ('OWNER_CONNECT', 'TESTER_CONNECT') THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    SELECT * INTO v_account FROM public.agent_accounts WHERE id = p_account FOR UPDATE;
    IF NOT FOUND THEN RETURN QUERY SELECT 'NOT_FOUND'::text, NULL::uuid, NULL::timestamptz; RETURN; END IF;
    IF v_account.state <> 'ACTIVE' THEN
        RETURN QUERY SELECT 'ACCOUNT_SUSPENDED'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    IF (v_account.role = 'OWNER') IS DISTINCT FROM (p_purpose = 'OWNER_CONNECT') THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    SELECT l.id INTO v_open FROM public.telegram_account_links l
        WHERE l.account_id = p_account AND l.state IN ('ISSUED', 'CAPTURED') FOR UPDATE;
    IF v_open IS NOT NULL THEN
        PERFORM public.telegram_expire_link(v_open);
        IF EXISTS (SELECT 1 FROM public.telegram_account_links WHERE id = v_open AND state IN ('ISSUED','CAPTURED')) THEN
            RETURN QUERY SELECT 'CONFLICT'::text, NULL::uuid, NULL::timestamptz; RETURN;
        END IF;
    END IF;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE account_id = p_account AND provider = 'TELEGRAM' AND state = 'ACTIVE') THEN
        RETURN QUERY SELECT 'IDENTITY_IN_USE'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user AND state = 'REVOKED') THEN
        RETURN QUERY SELECT 'IDENTITY_REVOKED'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END IF;
    BEGIN
        INSERT INTO public.telegram_account_links(account_id, bot_id, purpose,
            expected_telegram_user_id, token_digest, issued_at, capture_deadline)
        VALUES (p_account, p_bot, p_purpose, p_user, p_digest, v_now, v_now + interval '15 minutes')
        RETURNING id INTO v_id;
    EXCEPTION WHEN unique_violation THEN
        RETURN QUERY SELECT 'CONFLICT'::text, NULL::uuid, NULL::timestamptz; RETURN;
    END;
    INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
        VALUES ('LINK_ISSUE', v_id, p_account, 'OK');
    RETURN QUERY SELECT 'OK'::text, v_id, v_now + interval '15 minutes';
END;
$$;

CREATE FUNCTION public.telegram_capture_link(p_bot text, p_digest bytea,
    p_user bigint, p_chat bigint)
RETURNS TABLE(outcome text, link_id uuid, confirmation_code text)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_link public.telegram_account_links%ROWTYPE; v_account public.agent_accounts%ROWTYPE;
        v_code text; v_now timestamptz := statement_timestamp();
BEGIN
    IF p_bot IS NULL OR p_bot !~ '^[1-9][0-9]*$' OR length(p_bot) > 19 THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    IF p_bot::numeric > 9223372036854775807 OR p_user IS NULL OR p_user <= 0
       OR p_chat IS NULL OR p_chat <> p_user OR p_digest IS NULL OR octet_length(p_digest) <> 32 THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    SELECT * INTO v_link FROM public.telegram_account_links l WHERE l.token_digest = p_digest;
    IF NOT FOUND THEN RETURN QUERY SELECT 'NOT_FOUND'::text, NULL::uuid, NULL::text; RETURN; END IF;
    IF v_link.bot_id <> p_bot OR v_link.expected_telegram_user_id <> p_user THEN
        RETURN QUERY SELECT 'MISMATCH'::text, NULL::uuid, NULL::text; RETURN;
    END IF;
    SELECT * INTO v_account FROM public.agent_accounts WHERE id = v_link.account_id FOR UPDATE;
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = v_link.id FOR UPDATE;
    IF (v_account.role = 'OWNER') IS DISTINCT FROM (v_link.purpose = 'OWNER_CONNECT') THEN
        RETURN QUERY SELECT 'MISMATCH'::text, v_link.id, NULL::text; RETURN;
    END IF;
    IF v_account.state <> 'ACTIVE' THEN
        RETURN QUERY SELECT 'ACCOUNT_SUSPENDED'::text, v_link.id, NULL::text; RETURN;
    END IF;
    IF public.telegram_expire_link(v_link.id) THEN
        RETURN QUERY SELECT 'EXPIRED'::text, v_link.id, NULL::text; RETURN;
    END IF;
    IF v_link.state = 'CAPTURED' THEN
        RETURN QUERY SELECT 'ALREADY_CAPTURED'::text, v_link.id, NULL::text; RETURN;
    END IF;
    IF v_link.state <> 'ISSUED' THEN
        RETURN QUERY SELECT CASE WHEN v_link.state IN ('CANCELLED','LOCKED','EXPIRED')
            THEN v_link.state ELSE 'WRONG_STATE' END::text, v_link.id, NULL::text; RETURN;
    END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(p_bot || ':' || p_user::text, 35));
    PERFORM id FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user
        ORDER BY id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user AND state = 'REVOKED') THEN
        RETURN QUERY SELECT 'IDENTITY_REVOKED'::text, v_link.id, NULL::text; RETURN;
    END IF;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user AND state = 'ACTIVE') THEN
        RETURN QUERY SELECT 'IDENTITY_IN_USE'::text, v_link.id, NULL::text; RETURN;
    END IF;
    v_code := replace(gen_random_uuid()::text, '-', '') || replace(gen_random_uuid()::text, '-', '');
    UPDATE public.telegram_account_links SET state = 'CAPTURED',
        candidate_telegram_user_id = p_user, candidate_private_chat_id = p_chat,
        captured_at = v_now, confirmation_deadline = v_now + interval '30 minutes',
        code_verifier = sha256(convert_to(v_link.id::text || ':' || v_code, 'UTF8'))
    WHERE id = v_link.id;
    INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
        VALUES ('LINK_CAPTURE', v_link.id, v_link.account_id, 'OK');
    RETURN QUERY SELECT 'OK'::text, v_link.id, v_code;
END;
$$;

CREATE FUNCTION public.telegram_confirm_link(p_link uuid, p_bot text, p_purpose text,
    p_user bigint, p_code text)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_link public.telegram_account_links%ROWTYPE; v_account public.agent_accounts%ROWTYPE;
        v_identity bigint; v_now timestamptz := statement_timestamp();
BEGIN
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    SELECT * INTO v_account FROM public.agent_accounts WHERE id = v_link.account_id FOR UPDATE;
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link FOR UPDATE;
    IF v_account.state <> 'ACTIVE' THEN RETURN 'ACCOUNT_SUSPENDED'; END IF;
    IF public.telegram_expire_link(p_link) THEN RETURN 'EXPIRED'; END IF;
    IF v_link.state <> 'CAPTURED' THEN
        RETURN CASE WHEN v_link.state IN ('CANCELLED','LOCKED','EXPIRED')
            THEN v_link.state ELSE 'WRONG_STATE' END;
    END IF;
    IF v_link.bot_id IS DISTINCT FROM p_bot OR v_link.purpose IS DISTINCT FROM p_purpose
       OR v_link.expected_telegram_user_id IS DISTINCT FROM p_user
       OR v_link.candidate_telegram_user_id IS DISTINCT FROM p_user THEN RETURN 'MISMATCH'; END IF;
    PERFORM pg_advisory_xact_lock(hashtextextended(p_bot || ':' || p_user::text, 35));
    PERFORM id FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user
        ORDER BY id FOR UPDATE;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user AND state = 'REVOKED') THEN
        RETURN 'IDENTITY_REVOKED';
    END IF;
    IF EXISTS (SELECT 1 FROM public.account_external_identities
        WHERE provider = 'TELEGRAM' AND issuer = p_bot AND telegram_user_id = p_user AND state = 'ACTIVE') THEN
        RETURN 'IDENTITY_IN_USE';
    END IF;
    IF p_code IS NULL OR length(p_code) <> 64 OR
       sha256(convert_to(p_link::text || ':' || p_code, 'UTF8')) <> v_link.code_verifier THEN
        UPDATE public.telegram_account_links SET wrong_attempts = wrong_attempts + 1,
            state = CASE WHEN wrong_attempts = 4 THEN 'LOCKED' ELSE state END,
            code_verifier = CASE WHEN wrong_attempts = 4 THEN NULL ELSE code_verifier END,
            finished_at = CASE WHEN wrong_attempts = 4 THEN v_now ELSE finished_at END
        WHERE id = p_link;
        INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
            VALUES ('LINK_CONFIRM', p_link, v_account.id,
                CASE WHEN v_link.wrong_attempts = 4 THEN 'LOCKED' ELSE 'WRONG_CODE' END);
        RETURN CASE WHEN v_link.wrong_attempts = 4 THEN 'LOCKED' ELSE 'WRONG_CODE' END;
    END IF;
    BEGIN
        INSERT INTO public.account_external_identities(account_id, provider, issuer,
            telegram_user_id, private_chat_id)
        VALUES (v_account.id, 'TELEGRAM', p_bot, p_user, p_user) RETURNING id INTO v_identity;
    EXCEPTION WHEN unique_violation THEN RETURN 'IDENTITY_IN_USE';
    END;
    UPDATE public.telegram_account_links SET state = 'CONFIRMED', code_verifier = NULL,
        confirmed_identity_id = v_identity, finished_at = v_now WHERE id = p_link;
    INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
        VALUES ('LINK_CONFIRM', p_link, v_account.id, 'OK');
    RETURN 'OK';
END;
$$;

CREATE FUNCTION public.telegram_cancel_link(p_link uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_link public.telegram_account_links%ROWTYPE;
BEGIN
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    PERFORM 1 FROM public.agent_accounts WHERE id = v_link.account_id FOR UPDATE;
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link FOR UPDATE;
    IF public.telegram_expire_link(p_link) THEN RETURN 'EXPIRED'; END IF;
    IF v_link.state = 'CANCELLED' THEN RETURN 'REPLAY'; END IF;
    IF v_link.state NOT IN ('ISSUED','CAPTURED') THEN
        RETURN CASE WHEN v_link.state IN ('LOCKED','EXPIRED') THEN v_link.state
            ELSE 'WRONG_STATE' END;
    END IF;
    UPDATE public.telegram_account_links SET state = 'CANCELLED', code_verifier = NULL,
        finished_at = statement_timestamp() WHERE id = p_link;
    INSERT INTO public.telegram_link_audit(event_type, link_id, account_id, outcome)
        VALUES ('LINK_CANCEL', p_link, v_link.account_id, 'OK');
    RETURN 'OK';
END;
$$;

-- Recover when issuance output (including the public link ID) was lost.
-- The raw token cannot be recovered; cancellation is the only supported path.
CREATE FUNCTION public.telegram_cancel_open_link(p_account uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_link uuid;
BEGIN
    PERFORM 1 FROM public.agent_accounts WHERE id = p_account FOR UPDATE;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    SELECT id INTO v_link FROM public.telegram_account_links
        WHERE account_id = p_account AND state IN ('ISSUED','CAPTURED') FOR UPDATE;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    RETURN public.telegram_cancel_link(v_link);
END;
$$;

CREATE FUNCTION public.telegram_disconnect_owner(p_account uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_role text; v_count integer; v_links integer; v_bot text; v_user bigint;
BEGIN
    SELECT role INTO v_role FROM public.agent_accounts WHERE id = p_account FOR UPDATE;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    IF v_role <> 'OWNER' THEN RETURN 'MISMATCH'; END IF;
    UPDATE public.telegram_account_links SET state = 'CANCELLED', code_verifier = NULL,
        finished_at = statement_timestamp()
        WHERE account_id = p_account AND state IN ('ISSUED','CAPTURED');
    GET DIAGNOSTICS v_links = ROW_COUNT;
    SELECT issuer, telegram_user_id INTO v_bot, v_user
        FROM public.account_external_identities
        WHERE account_id = p_account AND provider = 'TELEGRAM' AND state = 'ACTIVE';
    IF FOUND THEN
        PERFORM pg_advisory_xact_lock(hashtextextended(v_bot || ':' || v_user::text, 35));
        PERFORM id FROM public.account_external_identities
            WHERE provider = 'TELEGRAM' AND issuer = v_bot AND telegram_user_id = v_user
            ORDER BY id FOR UPDATE;
    END IF;
    UPDATE public.account_external_identities SET state = 'REVOKED', revoked_at = statement_timestamp()
        WHERE account_id = p_account AND provider = 'TELEGRAM' AND state = 'ACTIVE';
    GET DIAGNOSTICS v_count = ROW_COUNT;
    INSERT INTO public.telegram_link_audit(event_type, account_id, outcome)
        VALUES ('OWNER_DISCONNECT', p_account, CASE WHEN v_count + v_links > 0 THEN 'OK' ELSE 'REPLAY' END);
    RETURN CASE WHEN v_count + v_links > 0 THEN 'OK' ELSE 'REPLAY' END;
END;
$$;

CREATE FUNCTION public.telegram_revoke_tester(p_account uuid)
RETURNS text LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_role text; v_state text; v_bot text; v_user bigint;
BEGIN
    SELECT role, state INTO v_role, v_state FROM public.agent_accounts WHERE id = p_account FOR UPDATE;
    IF NOT FOUND THEN RETURN 'NOT_FOUND'; END IF;
    IF v_role <> 'TESTER' THEN RETURN 'MISMATCH'; END IF;
    IF v_state = 'SUSPENDED' THEN RETURN 'REPLAY'; END IF;
    UPDATE public.telegram_account_links SET state = 'CANCELLED', code_verifier = NULL,
        finished_at = statement_timestamp()
        WHERE account_id = p_account AND state IN ('ISSUED','CAPTURED');
    SELECT issuer, telegram_user_id INTO v_bot, v_user
        FROM public.account_external_identities
        WHERE account_id = p_account AND provider = 'TELEGRAM' AND state = 'ACTIVE';
    IF FOUND THEN
        PERFORM pg_advisory_xact_lock(hashtextextended(v_bot || ':' || v_user::text, 35));
        PERFORM id FROM public.account_external_identities
            WHERE provider = 'TELEGRAM' AND issuer = v_bot AND telegram_user_id = v_user
            ORDER BY id FOR UPDATE;
    END IF;
    UPDATE public.account_external_identities SET state = 'REVOKED', revoked_at = statement_timestamp()
        WHERE account_id = p_account AND provider = 'TELEGRAM' AND state = 'ACTIVE';
    UPDATE public.account_profile_grants SET revoked_at = statement_timestamp()
        WHERE account_id = p_account AND revoked_at IS NULL;
    UPDATE public.agent_accounts SET state = 'SUSPENDED' WHERE id = p_account;
    INSERT INTO public.telegram_link_audit(event_type, account_id, outcome)
        VALUES ('TESTER_REVOKE', p_account, 'OK');
    RETURN 'OK';
END;
$$;

CREATE FUNCTION public.telegram_inspect_link(p_link uuid)
RETURNS TABLE(outcome text, state text, capture_deadline timestamptz,
    confirmation_deadline timestamptz, attempts_remaining integer)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE v_link public.telegram_account_links%ROWTYPE;
BEGIN
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link;
    IF NOT FOUND THEN
        RETURN QUERY SELECT 'NOT_FOUND'::text, NULL::text, NULL::timestamptz,
            NULL::timestamptz, NULL::integer; RETURN;
    END IF;
    PERFORM 1 FROM public.agent_accounts WHERE id = v_link.account_id FOR UPDATE;
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link FOR UPDATE;
    PERFORM public.telegram_expire_link(p_link);
    SELECT * INTO v_link FROM public.telegram_account_links WHERE id = p_link;
    RETURN QUERY SELECT 'OK'::text, v_link.state, v_link.capture_deadline,
        v_link.confirmation_deadline, 5 - v_link.wrong_attempts;
END;
$$;

CREATE FUNCTION public.telegram_connection_status(p_bot text, p_user bigint, p_chat bigint)
RETURNS TABLE(connection_state text)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT CASE WHEN i.id IS NOT NULL AND EXISTS
        (SELECT 1 FROM public.account_profile_grants g WHERE g.account_id = a.id
         AND g.can_browse AND g.revoked_at IS NULL AND g.expires_at > statement_timestamp())
        THEN 'ACTIVE'
        WHEN i.id IS NOT NULL AND EXISTS
        (SELECT 1 FROM public.account_profile_grants g WHERE g.account_id = a.id
         AND g.can_browse AND g.revoked_at IS NULL AND g.expires_at IS NULL)
        THEN 'ACTIVE'
        WHEN i.id IS NOT NULL AND EXISTS
        (SELECT 1 FROM public.account_profile_grants g WHERE g.account_id = a.id
         AND g.can_browse AND g.revoked_at IS NULL AND g.expires_at <= statement_timestamp())
        THEN 'GRANTS_EXPIRED'
        ELSE 'PENDING_CONFIRMATION' END::text
    FROM public.agent_accounts a
    LEFT JOIN public.account_external_identities i ON i.account_id = a.id
        AND i.provider = 'TELEGRAM' AND i.state = 'ACTIVE'
        AND i.issuer = p_bot AND i.telegram_user_id = p_user AND i.private_chat_id = p_chat
    LEFT JOIN public.telegram_account_links l ON l.account_id = a.id
        AND l.bot_id = p_bot AND l.expected_telegram_user_id = p_user
        AND l.candidate_telegram_user_id = p_user AND l.candidate_private_chat_id = p_chat
        AND l.state = 'CAPTURED' AND l.confirmation_deadline > statement_timestamp()
    WHERE a.state = 'ACTIVE' AND p_user > 0 AND p_chat = p_user
      AND ((i.id IS NOT NULL AND EXISTS
          (SELECT 1 FROM public.account_profile_grants g WHERE g.account_id = a.id
           AND g.can_browse AND g.revoked_at IS NULL)) OR (i.id IS NULL AND l.id IS NOT NULL
             AND NOT EXISTS (SELECT 1 FROM public.account_external_identities existing
                 WHERE existing.provider = 'TELEGRAM' AND existing.issuer = p_bot
                   AND existing.telegram_user_id = p_user
                   AND existing.private_chat_id = p_chat)))
    ORDER BY CASE WHEN i.id IS NOT NULL THEN 0 ELSE 1 END, a.id
    LIMIT 1;
$$;

-- V34's inherited batch defaults require explicit revocation on every new object.
REVOKE ALL ON public.telegram_tester_requests, public.telegram_account_links,
    public.telegram_link_audit FROM PUBLIC;
REVOKE ALL ON SEQUENCE public.telegram_link_audit_id_seq FROM PUBLIC;
DO $$
DECLARE role_name text; function_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON TABLE public.telegram_tester_requests, '
                || 'public.telegram_account_links, public.telegram_link_audit FROM %I', role_name);
            EXECUTE format('REVOKE ALL ON SEQUENCE public.telegram_link_audit_id_seq FROM %I', role_name);
            FOR function_name IN
                SELECT p.oid::regprocedure::text FROM pg_catalog.pg_proc p
                JOIN pg_catalog.pg_namespace n ON n.oid = p.pronamespace
                WHERE n.nspname = 'public' AND
                    (p.proname LIKE 'telegram_%' OR p.proname = 'check_tester_grant_expiry')
            LOOP
                EXECUTE format('REVOKE ALL ON FUNCTION %s FROM %I', function_name, role_name);
            END LOOP;
        END IF;
    END LOOP;
END;
$$;
REVOKE ALL ON FUNCTION public.telegram_create_tester(uuid,timestamptz),
    public.telegram_expire_link(uuid), public.telegram_issue_link(uuid,text,text,bigint,bytea),
    public.telegram_capture_link(text,bytea,bigint,bigint),
    public.telegram_confirm_link(uuid,text,text,bigint,text), public.telegram_cancel_link(uuid),
    public.telegram_cancel_open_link(uuid),
    public.telegram_disconnect_owner(uuid), public.telegram_revoke_tester(uuid),
    public.telegram_inspect_link(uuid), public.telegram_connection_status(text,bigint,bigint)
    FROM PUBLIC;
-- B2 grants only capture/status to its isolated worker role after role/secret review.
