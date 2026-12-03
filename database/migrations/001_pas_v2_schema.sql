-- PAS v2.0 schema / Muundo wa hifadhidata PAS v2.0
-- PostgreSQL 16 + PostGIS. Apply once with psql -v ON_ERROR_STOP=1.
-- This is a first migration for a new database; it intentionally fails if objects already exist.

BEGIN;

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE SCHEMA pas;
SET search_path = pas, public;

-- Bilingual labels are documented alongside stable machine values.
CREATE TYPE area_level AS ENUM ('VILLAGE', 'WARD', 'COUNCIL', 'REGION', 'NATIONAL');
CREATE TYPE pillar_code AS ENUM (
    'FUNDS_RECEIVED', 'FUNDS_SPENT', 'PROJECTS', 'COMPLAINTS', 'BOTTLENECKS', 'MEETINGS'
);
CREATE TYPE ticket_status AS ENUM (
    'RECEIVED', 'IN_PROGRESS', 'PENDING_VERIFICATION', 'CLOSED_VERIFIED', 'REOPENED'
);
CREATE TYPE verification_method AS ENUM ('CITIZEN', 'INDEPENDENT_REVIEWER');

COMMENT ON TYPE area_level IS 'Ngazi tano / Five administrative levels, from Village/Mtaa to National.';
COMMENT ON TYPE pillar_code IS 'Nguzo sita za kila siku / Six daily pillars.';
COMMENT ON TYPE ticket_status IS 'Four lifecycle states plus REOPENED; all transitions are recorded.';

-- Ngazi tano / Five-level area hierarchy.
CREATE TABLE areas (
    id              bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    code            text NOT NULL UNIQUE,
    name_en         text NOT NULL,
    name_sw         text NOT NULL,
    level           area_level NOT NULL,
    parent_id       bigint REFERENCES areas(id) ON DELETE RESTRICT,
    boundary        geography(MultiPolygon, 4326),
    point           geography(Point, 4326),
    created_at      timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT area_parent_not_self CHECK (parent_id IS DISTINCT FROM id)
);
CREATE UNIQUE INDEX one_national_area ON areas ((level)) WHERE level = 'NATIONAL';
CREATE INDEX areas_parent_idx ON areas(parent_id);
CREATE INDEX areas_boundary_gix ON areas USING gist(boundary);

CREATE FUNCTION validate_area_hierarchy() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE parent_level area_level;
BEGIN
    IF NEW.level = 'NATIONAL' THEN
        IF NEW.parent_id IS NOT NULL THEN
            RAISE EXCEPTION 'National area has no parent / Eneo la kitaifa halina mzazi' USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END IF;
    IF NEW.parent_id IS NULL THEN
        RAISE EXCEPTION 'Non-national area requires parent / Eneo lisilo la kitaifa linahitaji mzazi' USING ERRCODE = '23514';
    END IF;
    SELECT level INTO parent_level FROM areas WHERE id = NEW.parent_id;
    IF parent_level IS NULL OR NOT (
        (NEW.level = 'REGION' AND parent_level = 'NATIONAL') OR
        (NEW.level = 'COUNCIL' AND parent_level = 'REGION') OR
        (NEW.level = 'WARD' AND parent_level = 'COUNCIL') OR
        (NEW.level = 'VILLAGE' AND parent_level = 'WARD')
    ) THEN
        RAISE EXCEPTION 'Invalid area parent level / Ngazi ya mzazi si sahihi' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER areas_validate_hierarchy
BEFORE INSERT OR UPDATE OF level, parent_id ON areas
FOR EACH ROW EXECUTE FUNCTION validate_area_hierarchy();

-- Nguzo sita za kila siku / Every value has provenance and refresh time.
CREATE TABLE daily_pillar_reports (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    area_id             bigint NOT NULL REFERENCES areas(id) ON DELETE RESTRICT,
    report_date         date NOT NULL DEFAULT CURRENT_DATE,
    pillar              pillar_code NOT NULL,
    value               jsonb NOT NULL,
    source_reference    text NOT NULL,
    refreshed_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    recorded_at         timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (area_id, report_date, pillar),
    CONSTRAINT pillar_value_object CHECK (jsonb_typeof(value) IN ('object', 'array', 'number', 'string', 'boolean'))
);
CREATE INDEX daily_pillar_date_idx ON daily_pillar_reports(report_date DESC, area_id);
COMMENT ON TABLE daily_pillar_reports IS
    'Funds received (Fedha zilizopokelewa), funds spent (zilizotumika), projects (miradi), complaints (malalamiko), bottlenecks (vikwazo), meetings (mikutano).';

-- Identity is kept in a separate, restricted table. Cases store only vault_ref.
CREATE TABLE identity_vault (
    vault_ref           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    encrypted_name      bytea NOT NULL,
    encrypted_phone     bytea,
    encrypted_attributes jsonb NOT NULL DEFAULT '{}'::jsonb,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at          timestamptz NOT NULL DEFAULT clock_timestamp()
);
COMMENT ON TABLE identity_vault IS 'Encrypted PII store / Hifadhi tofauti ya taarifa binafsi zilizosimbwa.';

-- This immutable log proves who was granted a vault access attempt and why.
CREATE TABLE identity_vault_access_log (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    vault_ref           uuid NOT NULL REFERENCES identity_vault(vault_ref) ON DELETE RESTRICT,
    actor_subject       text NOT NULL,
    actor_role          text NOT NULL,
    purpose             text NOT NULL CHECK (length(trim(purpose)) >= 10),
    requested_at        timestamptz NOT NULL DEFAULT clock_timestamp()
);

CREATE FUNCTION prevent_row_mutation() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'Immutable record: % is prohibited / Rekodi haiwezi kubadilishwa: % hairuhusiwi',
        TG_OP, TG_OP USING ERRCODE = '55000';
END $$;

CREATE TRIGGER identity_vault_access_immutable
BEFORE UPDATE OR DELETE ON identity_vault_access_log
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

ALTER TABLE identity_vault ENABLE ROW LEVEL SECURITY;
ALTER TABLE identity_vault FORCE ROW LEVEL SECURITY;
CREATE POLICY identity_vault_attribute_access ON identity_vault
    USING (
        current_setting('pas.identity_access', true) = 'allowed'
        AND current_setting('pas.actor_role', true) IN ('NATIONAL_OFFICER', 'AUDITOR', 'PRIVACY_OFFICER')
    )
    WITH CHECK (
        current_setting('pas.identity_access', true) = 'allowed'
        AND current_setting('pas.actor_role', true) IN ('NATIONAL_OFFICER', 'PRIVACY_OFFICER')
    );
COMMENT ON POLICY identity_vault_attribute_access ON identity_vault IS
    'App must set transaction-local pas.actor_role and pas.identity_access after authorization; use least-privilege DB roles.';

CREATE FUNCTION record_identity_access(p_vault_ref uuid, p_purpose text)
RETURNS bigint LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pas, pg_temp AS $$
DECLARE access_id bigint;
BEGIN
    IF current_setting('pas.identity_access', true) IS DISTINCT FROM 'allowed'
       OR current_setting('pas.actor_role', true) NOT IN ('NATIONAL_OFFICER', 'AUDITOR', 'PRIVACY_OFFICER') THEN
        RAISE EXCEPTION 'Identity access denied / Ufikiaji wa utambulisho umekataliwa' USING ERRCODE = '42501';
    END IF;
    IF length(trim(coalesce(p_purpose, ''))) < 10 THEN
        RAISE EXCEPTION 'A written purpose is required / Sababu iliyoandikwa inahitajika' USING ERRCODE = '22023';
    END IF;
    INSERT INTO identity_vault_access_log(vault_ref, actor_subject, actor_role, purpose)
    VALUES (p_vault_ref, coalesce(current_setting('pas.actor_subject', true), 'unknown'),
            current_setting('pas.actor_role', true), p_purpose)
    RETURNING id INTO access_id;
    RETURN access_id;
END $$;

-- Ticket record holds a random reference, never direct identity fields.
CREATE TABLE complaints (
    id                      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    public_reference        text NOT NULL UNIQUE,
    area_id                 bigint NOT NULL REFERENCES areas(id) ON DELETE RESTRICT,
    vault_ref               uuid REFERENCES identity_vault(vault_ref) ON DELETE RESTRICT,
    title                   text NOT NULL CHECK (length(trim(title)) >= 4),
    description             text NOT NULL CHECK (length(trim(description)) >= 10),
    status                  ticket_status NOT NULL DEFAULT 'RECEIVED',
    independent_review_due  boolean NOT NULL DEFAULT false,
    verification_due_at     timestamptz,
    created_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_at              timestamptz NOT NULL DEFAULT clock_timestamp(),
    closed_at               timestamptz,
    CONSTRAINT closed_timestamp_matches_status CHECK (
        (status = 'CLOSED_VERIFIED' AND closed_at IS NOT NULL) OR
        (status <> 'CLOSED_VERIFIED' AND closed_at IS NULL)
    )
);
CREATE INDEX complaints_area_status_idx ON complaints(area_id, status);
CREATE INDEX complaints_verification_due_idx ON complaints(verification_due_at)
    WHERE status = 'PENDING_VERIFICATION' AND independent_review_due = false;
COMMENT ON COLUMN complaints.vault_ref IS 'Opaque reference only / Rejea fiche tu; hakuna jina wala simu kwenye tiketi.';

-- Full, append-only lifecycle history / Historia kamili isiyofutika.
CREATE TABLE ticket_events (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id        bigint NOT NULL REFERENCES complaints(id) ON DELETE RESTRICT,
    from_status         ticket_status,
    to_status           ticket_status NOT NULL,
    actor_subject       text NOT NULL,
    actor_role          text NOT NULL,
    note                text NOT NULL DEFAULT '',
    occurred_at         timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ticket_events_case_time_idx ON ticket_events(complaint_id, occurred_at, id);
CREATE TRIGGER ticket_events_immutable
BEFORE UPDATE OR DELETE ON ticket_events
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TABLE ticket_verifications (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id        bigint NOT NULL REFERENCES complaints(id) ON DELETE RESTRICT,
    method              verification_method NOT NULL,
    confirmed           boolean NOT NULL,
    verifier_subject    text NOT NULL,
    verifier_role       text NOT NULL,
    notes               text NOT NULL DEFAULT '',
    verified_at         timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE INDEX ticket_verifications_case_idx ON ticket_verifications(complaint_id, confirmed);
CREATE TRIGGER ticket_verifications_immutable
BEFORE UPDATE OR DELETE ON ticket_verifications
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE FUNCTION validate_verification_actor() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE needs_independent boolean;
BEGIN
    SELECT independent_review_due INTO needs_independent FROM complaints WHERE id = NEW.complaint_id;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'Complaint not found / Tiketi haipo' USING ERRCODE = '23503';
    END IF;
    IF NEW.method = 'CITIZEN' AND NEW.verifier_role <> 'CITIZEN' THEN
        RAISE EXCEPTION 'Citizen verification requires citizen role / Uthibitisho wa mwananchi unahitaji jukumu la mwananchi' USING ERRCODE = '42501';
    END IF;
    IF NEW.method = 'INDEPENDENT_REVIEWER' AND NEW.verifier_role NOT IN ('AUDITOR', 'INDEPENDENT_REVIEWER') THEN
        RAISE EXCEPTION 'Independent reviewer role required / Jukumu la mkaguzi huru linahitajika' USING ERRCODE = '42501';
    END IF;
    IF needs_independent AND NEW.confirmed AND NEW.method <> 'INDEPENDENT_REVIEWER' THEN
        RAISE EXCEPTION 'Timeout requires independent reviewer / Muda ukiisha, mkaguzi huru anahitajika' USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER ticket_verification_actor_guard
BEFORE INSERT ON ticket_verifications
FOR EACH ROW EXECUTE FUNCTION validate_verification_actor();

CREATE TABLE independent_review_queue (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id        bigint NOT NULL UNIQUE REFERENCES complaints(id) ON DELETE RESTRICT,
    queued_at           timestamptz NOT NULL DEFAULT clock_timestamp(),
    queue_reason        text NOT NULL
);
CREATE TRIGGER independent_review_queue_immutable
BEFORE UPDATE OR DELETE ON independent_review_queue
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE FUNCTION validate_complaint_transition() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    NEW.updated_at := clock_timestamp();
    IF TG_OP = 'INSERT' THEN
        IF NEW.status <> 'RECEIVED' THEN
            RAISE EXCEPTION 'New tickets must start RECEIVED / Tiketi mpya lazima ianze RECEIVED' USING ERRCODE = '23514';
        END IF;
        NEW.closed_at := NULL;
        RETURN NEW;
    END IF;
    IF NEW.status = OLD.status THEN
        RETURN NEW;
    END IF;
    IF NOT (
        (OLD.status = 'RECEIVED' AND NEW.status = 'IN_PROGRESS') OR
        (OLD.status = 'IN_PROGRESS' AND NEW.status = 'PENDING_VERIFICATION') OR
        (OLD.status = 'PENDING_VERIFICATION' AND NEW.status IN ('IN_PROGRESS', 'CLOSED_VERIFIED')) OR
        (OLD.status = 'CLOSED_VERIFIED' AND NEW.status = 'REOPENED') OR
        (OLD.status = 'REOPENED' AND NEW.status = 'IN_PROGRESS')
    ) THEN
        RAISE EXCEPTION 'Invalid ticket transition: % -> % / Hatua ya tiketi si halali', OLD.status, NEW.status
            USING ERRCODE = '23514';
    END IF;
    IF NEW.status = 'PENDING_VERIFICATION' THEN
        NEW.verification_due_at := coalesce(NEW.verification_due_at, clock_timestamp() + interval '14 days');
    END IF;
    IF NEW.status = 'CLOSED_VERIFIED' THEN
        NEW.closed_at := clock_timestamp();
    ELSE
        NEW.closed_at := NULL;
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER complaints_transition_guard
BEFORE INSERT OR UPDATE OF status ON complaints
FOR EACH ROW EXECUTE FUNCTION validate_complaint_transition();

CREATE FUNCTION append_ticket_event() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE old_state ticket_status;
BEGIN
    IF TG_OP = 'INSERT' THEN
        INSERT INTO ticket_events(complaint_id, from_status, to_status, actor_subject, actor_role, note)
        VALUES (NEW.id, NULL, NEW.status,
                coalesce(current_setting('pas.actor_subject', true), 'system'),
                coalesce(current_setting('pas.actor_role', true), 'SYSTEM'), 'Ticket created / Tiketi imeundwa');
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        INSERT INTO ticket_events(complaint_id, from_status, to_status, actor_subject, actor_role, note)
        VALUES (NEW.id, OLD.status, NEW.status,
                coalesce(current_setting('pas.actor_subject', true), 'system'),
                coalesce(current_setting('pas.actor_role', true), 'SYSTEM'),
                coalesce(current_setting('pas.action_note', true), 'Status transition / Mabadiliko ya hali'));
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER complaints_event_insert AFTER INSERT ON complaints
FOR EACH ROW EXECUTE FUNCTION append_ticket_event();
CREATE TRIGGER complaints_event_status AFTER UPDATE OF status ON complaints
FOR EACH ROW EXECUTE FUNCTION append_ticket_event();

CREATE FUNCTION require_verified_closure() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE verified boolean;
DECLARE reviewer_verified boolean;
BEGIN
    -- Deferred constraint trigger checks the final transaction state.
    IF EXISTS (SELECT 1 FROM complaints WHERE id = NEW.id AND status = 'CLOSED_VERIFIED') THEN
        SELECT coalesce(bool_or(confirmed AND method IN ('CITIZEN', 'INDEPENDENT_REVIEWER')), false),
               coalesce(bool_or(confirmed AND method = 'INDEPENDENT_REVIEWER'), false)
          INTO verified, reviewer_verified
          FROM ticket_verifications WHERE complaint_id = NEW.id;
        IF NOT verified THEN
            RAISE EXCEPTION 'Verified confirmation required before closure / Uthibitisho unahitajika kabla ya kufunga' USING ERRCODE = '23514';
        END IF;
        IF EXISTS (SELECT 1 FROM complaints WHERE id = NEW.id AND independent_review_due)
           AND NOT reviewer_verified THEN
            RAISE EXCEPTION 'Independent reviewer confirmation required / Uthibitisho wa mkaguzi huru unahitajika' USING ERRCODE = '23514';
        END IF;
    END IF;
    RETURN NULL;
END $$;
CREATE CONSTRAINT TRIGGER complaint_closure_requires_verification
AFTER INSERT OR UPDATE OF status ON complaints
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION require_verified_closure();

-- 14-day non-response routing / Baada ya siku 14 bila majibu, peleka kwa mkaguzi huru.
CREATE FUNCTION route_expired_verifications(p_now timestamptz DEFAULT clock_timestamp())
RETURNS integer LANGUAGE plpgsql AS $$
DECLARE routed_count integer;
BEGIN
    WITH due AS (
        SELECT id FROM complaints
         WHERE status = 'PENDING_VERIFICATION'
           AND independent_review_due = false
           AND verification_due_at IS NOT NULL
           AND verification_due_at <= p_now
         FOR UPDATE
    ), queued AS (
        INSERT INTO independent_review_queue(complaint_id, queue_reason)
        SELECT id, 'No verification response within 14 days / Hakuna uthibitisho ndani ya siku 14'
        FROM due ON CONFLICT (complaint_id) DO NOTHING
        RETURNING complaint_id
    )
    UPDATE complaints c SET independent_review_due = true, updated_at = p_now
      WHERE c.id IN (SELECT complaint_id FROM queued);
    GET DIAGNOSTICS routed_count = ROW_COUNT;
    RETURN routed_count;
END $$;

-- Evidence/document registry with independent uniqueness checks: type+number and SHA-256.
CREATE TABLE evidence_documents (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id        bigint REFERENCES complaints(id) ON DELETE RESTRICT,
    doc_type            text NOT NULL CHECK (length(trim(doc_type)) > 0),
    doc_no              text NOT NULL CHECK (length(trim(doc_no)) > 0),
    sha256              char(64) NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    source_reference    text NOT NULL,
    submitted_by        text NOT NULL,
    submitted_at        timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT evidence_document_identity_unique UNIQUE (doc_type, doc_no),
    CONSTRAINT evidence_document_hash_unique UNIQUE (sha256)
);
CREATE TRIGGER evidence_documents_immutable
BEFORE UPDATE OR DELETE ON evidence_documents
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();
COMMENT ON TABLE evidence_documents IS 'One use per document number and SHA-256 / Hati haiwezi kutumika tena.';

-- Hash chained, append-only audit log / Msururu wa hash usiobadilika.
CREATE TABLE audit_log (
    id                  bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at          timestamptz NOT NULL DEFAULT clock_timestamp(),
    actor               text NOT NULL,
    actor_role          text NOT NULL,
    action              text NOT NULL,
    entity              text NOT NULL,
    entity_id           bigint,
    payload             jsonb NOT NULL DEFAULT '{}'::jsonb,
    prev_hash           char(64) NOT NULL,
    row_hash            char(64) NOT NULL
);
CREATE INDEX audit_log_entity_idx ON audit_log(entity, entity_id, id);

CREATE FUNCTION audit_digest(
    p_prev char(64), p_id bigint, p_created_at timestamptz, p_actor text,
    p_actor_role text, p_action text, p_entity text, p_entity_id bigint, p_payload jsonb
) RETURNS char(64) LANGUAGE sql IMMUTABLE STRICT AS $$
    SELECT encode(digest(convert_to(
        p_prev || '|' || p_id::text || '|' || p_created_at::text || '|' || p_actor || '|' ||
        p_actor_role || '|' || p_action || '|' || p_entity || '|' ||
        coalesce(p_entity_id::text, '') || '|' || encode(digest(convert_to(p_payload::text, 'UTF8'), 'sha256'), 'hex'),
        'UTF8'), 'sha256'), 'hex')::char(64)
$$;

CREATE FUNCTION populate_audit_hashes() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE last_hash char(64);
BEGIN
    -- Serialize writers so concurrent transactions cannot fork the chain.
    PERFORM pg_advisory_xact_lock(706153020);
    SELECT row_hash INTO last_hash FROM audit_log ORDER BY id DESC LIMIT 1;
    NEW.prev_hash := coalesce(last_hash, repeat('0', 64)::char(64));
    NEW.row_hash := audit_digest(NEW.prev_hash, NEW.id, NEW.created_at, NEW.actor,
        NEW.actor_role, NEW.action, NEW.entity, NEW.entity_id, NEW.payload);
    RETURN NEW;
END $$;
CREATE TRIGGER audit_log_hash_insert
BEFORE INSERT ON audit_log
FOR EACH ROW EXECUTE FUNCTION populate_audit_hashes();
CREATE TRIGGER audit_log_immutable
BEFORE UPDATE OR DELETE ON audit_log
FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE FUNCTION verify_audit_chain() RETURNS TABLE(valid boolean, broken_at_id bigint, entries bigint)
LANGUAGE plpgsql STABLE AS $$
DECLARE r record;
DECLARE expected_prev char(64) := repeat('0', 64)::char(64);
DECLARE expected_hash char(64);
DECLARE seen bigint := 0;
BEGIN
    FOR r IN SELECT * FROM audit_log ORDER BY id LOOP
        seen := seen + 1;
        expected_hash := audit_digest(expected_prev, r.id, r.created_at, r.actor,
            r.actor_role, r.action, r.entity, r.entity_id, r.payload);
        IF r.prev_hash IS DISTINCT FROM expected_prev OR r.row_hash IS DISTINCT FROM expected_hash THEN
            RETURN QUERY SELECT false, r.id, seen;
            RETURN;
        END IF;
        expected_prev := r.row_hash;
    END LOOP;
    RETURN QUERY SELECT true, NULL::bigint, seen;
END $$;

CREATE FUNCTION append_audit_log(
    p_actor text, p_actor_role text, p_action text, p_entity text,
    p_entity_id bigint, p_payload jsonb DEFAULT '{}'::jsonb
) RETURNS bigint LANGUAGE plpgsql AS $$
DECLARE new_id bigint;
BEGIN
    INSERT INTO audit_log(actor, actor_role, action, entity, entity_id, payload, prev_hash, row_hash)
    VALUES (p_actor, p_actor_role, p_action, p_entity, p_entity_id, coalesce(p_payload, '{}'::jsonb), repeat('0', 64), repeat('0', 64))
    RETURNING id INTO new_id;
    RETURN new_id;
END $$;

CREATE FUNCTION audit_ticket_status() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'INSERT' THEN
        PERFORM append_audit_log(
            coalesce(current_setting('pas.actor_subject', true), 'system'),
            coalesce(current_setting('pas.actor_role', true), 'SYSTEM'),
            'TICKET_CREATED', 'complaint', NEW.id,
            jsonb_build_object('reference', NEW.public_reference, 'status', NEW.status));
    ELSIF NEW.status IS DISTINCT FROM OLD.status THEN
        PERFORM append_audit_log(
            coalesce(current_setting('pas.actor_subject', true), 'system'),
            coalesce(current_setting('pas.actor_role', true), 'SYSTEM'),
            'TICKET_STATUS_CHANGED', 'complaint', NEW.id,
            jsonb_build_object('from', OLD.status, 'to', NEW.status));
    END IF;
    RETURN NULL;
END $$;
CREATE TRIGGER complaints_audit_insert AFTER INSERT ON complaints
FOR EACH ROW EXECUTE FUNCTION audit_ticket_status();
CREATE TRIGGER complaints_audit_status AFTER UPDATE OF status ON complaints
FOR EACH ROW EXECUTE FUNCTION audit_ticket_status();

COMMIT;
