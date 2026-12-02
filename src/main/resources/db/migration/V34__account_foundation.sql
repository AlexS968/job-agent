CREATE TABLE agent_accounts (
    id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    role varchar(12) NOT NULL CHECK (role IN ('OWNER', 'TESTER')),
    state varchar(12) NOT NULL DEFAULT 'ACTIVE' CHECK (state IN ('ACTIVE', 'SUSPENDED')),
    feedback_namespace varchar(128) NOT NULL UNIQUE
        CHECK (feedback_namespace ~ '^[A-Za-z0-9_-]{1,128}$'),
    ui_locale varchar(2) NOT NULL DEFAULT 'en' CHECK (ui_locale IN ('en', 'de', 'ru')),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX agent_accounts_one_owner ON agent_accounts ((role)) WHERE role = 'OWNER';

CREATE TABLE account_external_identities (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    account_id uuid NOT NULL REFERENCES agent_accounts(id),
    provider varchar(12) NOT NULL CHECK (provider IN ('COGNITO', 'TELEGRAM')),
    issuer varchar(255) NOT NULL,
    subject varchar(128),
    telegram_user_id bigint,
    private_chat_id bigint,
    state varchar(12) NOT NULL DEFAULT 'ACTIVE' CHECK (state IN ('ACTIVE', 'REVOKED')),
    created_at timestamptz NOT NULL DEFAULT now(),
    revoked_at timestamptz,
    CONSTRAINT account_identity_shape CHECK (
        (provider = 'COGNITO' AND subject IS NOT NULL AND subject ~ '^[A-Za-z0-9_-]{1,128}$'
            AND telegram_user_id IS NULL AND private_chat_id IS NULL)
        OR (provider = 'TELEGRAM' AND subject IS NULL
            AND telegram_user_id IS NOT NULL AND private_chat_id IS NOT NULL
            AND telegram_user_id > 0 AND private_chat_id > 0)),
    CONSTRAINT account_identity_revocation CHECK (
        (state = 'ACTIVE' AND revoked_at IS NULL)
        OR (state = 'REVOKED' AND revoked_at IS NOT NULL))
);

-- Retain uniqueness after revocation: reassignment needs an explicit reviewed operation.
CREATE UNIQUE INDEX account_cognito_identity ON account_external_identities (issuer, subject)
    WHERE provider = 'COGNITO';
CREATE UNIQUE INDEX account_telegram_user ON account_external_identities (issuer, telegram_user_id)
    WHERE provider = 'TELEGRAM';
CREATE UNIQUE INDEX account_telegram_chat ON account_external_identities (issuer, private_chat_id)
    WHERE provider = 'TELEGRAM';

CREATE FUNCTION prevent_account_identity_change()
RETURNS trigger LANGUAGE plpgsql SET search_path = pg_catalog, pg_temp AS $$
BEGIN
    IF TG_TABLE_NAME = 'agent_accounts' THEN
        IF NEW.id IS DISTINCT FROM OLD.id OR NEW.role IS DISTINCT FROM OLD.role
           OR NEW.feedback_namespace IS DISTINCT FROM OLD.feedback_namespace THEN
            RAISE EXCEPTION 'Account identity is immutable';
        END IF;
    ELSIF NEW.account_id IS DISTINCT FROM OLD.account_id
          OR NEW.provider IS DISTINCT FROM OLD.provider
          OR NEW.issuer IS DISTINCT FROM OLD.issuer
          OR NEW.subject IS DISTINCT FROM OLD.subject
          OR NEW.telegram_user_id IS DISTINCT FROM OLD.telegram_user_id
          OR NEW.private_chat_id IS DISTINCT FROM OLD.private_chat_id THEN
        RAISE EXCEPTION 'External identity is immutable';
    END IF;
    RETURN NEW;
END;
$$;
CREATE TRIGGER agent_account_identity_immutable BEFORE UPDATE ON agent_accounts
    FOR EACH ROW EXECUTE FUNCTION prevent_account_identity_change();
CREATE TRIGGER external_account_identity_immutable BEFORE UPDATE ON account_external_identities
    FOR EACH ROW EXECUTE FUNCTION prevent_account_identity_change();
REVOKE ALL ON FUNCTION prevent_account_identity_change() FROM PUBLIC;

CREATE TABLE account_profile_grants (
    account_id uuid NOT NULL REFERENCES agent_accounts(id),
    profile_id varchar(80) NOT NULL CHECK (profile_id IN ('alex-de', 'alex-at')),
    can_browse boolean NOT NULL DEFAULT false,
    can_decide boolean NOT NULL DEFAULT false,
    expires_at timestamptz,
    revoked_at timestamptz,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (account_id, profile_id),
    CONSTRAINT account_grant_capability CHECK (NOT can_decide OR can_browse)
);

CREATE FUNCTION account_actor_for_cognito(p_issuer text, p_subject text,
    p_profile text, p_capability text)
RETURNS TABLE(account_id uuid, feedback_namespace varchar(128))
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT a.id, a.feedback_namespace
    FROM public.agent_accounts a
    JOIN public.account_external_identities i ON i.account_id = a.id
    JOIN public.account_profile_grants g ON g.account_id = a.id
    WHERE a.role = 'OWNER' AND a.state = 'ACTIVE'
      AND i.provider = 'COGNITO' AND i.state = 'ACTIVE'
      AND i.issuer = p_issuer AND i.subject = p_subject
      AND g.profile_id = p_profile AND g.revoked_at IS NULL
      AND (g.expires_at IS NULL OR g.expires_at > statement_timestamp())
      AND ((p_capability = 'BROWSE' AND g.can_browse)
        OR (p_capability = 'DECIDE' AND g.can_decide));
$$;

CREATE FUNCTION account_actor_for_telegram(p_bot text, p_user bigint,
    p_chat bigint, p_profile text, p_capability text)
RETURNS TABLE(account_id uuid, feedback_namespace varchar(128))
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    SELECT a.id, a.feedback_namespace
    FROM public.agent_accounts a
    JOIN public.account_external_identities i ON i.account_id = a.id
    JOIN public.account_profile_grants g ON g.account_id = a.id
    WHERE a.state = 'ACTIVE' AND i.provider = 'TELEGRAM' AND i.state = 'ACTIVE'
      AND i.issuer = p_bot AND i.telegram_user_id = p_user AND i.private_chat_id = p_chat
      AND g.profile_id = p_profile AND g.revoked_at IS NULL
      AND (g.expires_at IS NULL OR g.expires_at > statement_timestamp())
      AND ((p_capability = 'BROWSE' AND g.can_browse)
        OR (p_capability = 'DECIDE' AND g.can_decide));
$$;

REVOKE ALL ON FUNCTION account_actor_for_cognito(text,text,text,text) FROM PUBLIC;
REVOKE ALL ON FUNCTION account_actor_for_telegram(text,bigint,bigint,text,text) FROM PUBLIC;

CREATE FUNCTION bootstrap_owner_account(p_issuer text, p_subject text)
RETURNS uuid LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
DECLARE owner_id uuid;
BEGIN
    IF p_issuer IS NULL OR length(p_issuer) > 255 OR p_issuer !~ '^https://cognito-idp[.]'
       OR p_subject IS NULL OR p_subject !~ '^[A-Za-z0-9_-]{1,128}$' THEN
        RAISE EXCEPTION 'Invalid verified owner identity';
    END IF;
    SELECT id INTO owner_id FROM public.agent_accounts WHERE role = 'OWNER' FOR UPDATE;
    IF owner_id IS NULL THEN
        INSERT INTO public.agent_accounts(role, feedback_namespace)
        VALUES ('OWNER', p_subject) RETURNING id INTO owner_id;
    ELSIF NOT EXISTS (SELECT 1 FROM public.agent_accounts
                      WHERE id = owner_id AND state = 'ACTIVE' AND feedback_namespace = p_subject) THEN
        RAISE EXCEPTION 'Owner identity differs from existing account';
    END IF;
    INSERT INTO public.account_external_identities(account_id, provider, issuer, subject)
    VALUES (owner_id, 'COGNITO', p_issuer, p_subject)
    ON CONFLICT DO NOTHING;
    IF NOT EXISTS (SELECT 1 FROM public.account_external_identities
                   WHERE account_id = owner_id AND provider = 'COGNITO'
                     AND issuer = p_issuer AND subject = p_subject AND state = 'ACTIVE') THEN
        RAISE EXCEPTION 'Owner binding differs from verified identity';
    END IF;
    INSERT INTO public.account_profile_grants(account_id, profile_id, can_browse, can_decide)
    VALUES (owner_id, 'alex-de', true, true), (owner_id, 'alex-at', true, true)
    ON CONFLICT (account_id, profile_id) DO NOTHING;
    IF (SELECT count(*) FROM public.account_profile_grants
        WHERE account_id = owner_id AND profile_id IN ('alex-de', 'alex-at')
          AND can_browse AND can_decide AND expires_at IS NULL AND revoked_at IS NULL) <> 2 THEN
        RAISE EXCEPTION 'Owner grants differ from reviewed baseline';
    END IF;
    RETURN owner_id;
END;
$$;
REVOKE ALL ON FUNCTION bootstrap_owner_account(text,text) FROM PUBLIC;

-- Bootstrap grants broad defaults to the batch role. These account objects are
-- private; remove every effective direct/default table and sequence grant.
REVOKE ALL ON agent_accounts, account_external_identities, account_profile_grants FROM PUBLIC;
REVOKE ALL ON SEQUENCE account_external_identities_id_seq FROM PUBLIC;
DO $$
DECLARE role_name text;
BEGIN
    FOREACH role_name IN ARRAY ARRAY['job_agent_app','job_agent_page_reader','job_agent_feedback_writer'] LOOP
        IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = role_name) THEN
            EXECUTE format('REVOKE ALL ON TABLE public.agent_accounts, public.account_external_identities, '
                || 'public.account_profile_grants FROM %I', role_name);
            EXECUTE format('REVOKE ALL ON SEQUENCE public.account_external_identities_id_seq FROM %I', role_name);
        END IF;
    END LOOP;
END;
$$;
