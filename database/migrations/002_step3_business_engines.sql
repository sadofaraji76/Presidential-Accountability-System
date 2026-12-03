"""STEP 3 additive persistence migration / Uhamisho wa nyongeza wa Hatua ya 3.

Requires migration 001. Does not alter or weaken its constraints. Apply with
psql -v ON_ERROR_STOP=1 -f database/migrations/002_step3_business_engines.sql.
"""
BEGIN;
SET search_path = pas, public;

CREATE TYPE freshness_code AS ENUM ('GREEN', 'YELLOW', 'GREY', 'MISSING');
CREATE TYPE sla_pause_status AS ENUM ('REQUESTED', 'APPROVED', 'REJECTED', 'ENDED');
CREATE TYPE review_status AS ENUM ('OPEN', 'EVIDENCE_SUBMITTED', 'EXPLANATION', 'DISPUTED', 'IN_REVIEW', 'CONFIRMED', 'RESOLVED', 'LEGITIMATE_SHARED_REFERENCE');

CREATE TABLE engine_settings (
    setting_key text PRIMARY KEY,
    setting_value jsonb NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    updated_by text NOT NULL
);
INSERT INTO engine_settings(setting_key, setting_value, updated_by) VALUES
 ('freshness', '{"green_hours":48,"yellow_days":14}'::jsonb, 'migration:002'),
 ('red_flags', '{"gap_threshold_points":30,"minimum_spend_pct":50}'::jsonb, 'migration:002'),
 ('sla', '{"regional_start_days":8,"national_start_days":15}'::jsonb, 'migration:002');

-- Append-only submitted snapshots preserve original report time and provenance.
CREATE TABLE freshness_records (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    record_type text NOT NULL,
    record_id text NOT NULL,
    original_reported_at timestamptz NOT NULL,
    last_updated_at timestamptz NOT NULL,
    source_reference text NOT NULL,
    institution text NOT NULL,
    officer_ref text NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(record_type, record_id, last_updated_at)
);
CREATE INDEX freshness_records_lookup_idx ON freshness_records(record_type, record_id, last_updated_at DESC);
CREATE TRIGGER freshness_records_immutable BEFORE UPDATE OR DELETE ON freshness_records FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();
CREATE VIEW freshness_current AS
SELECT DISTINCT ON (record_type, record_id) r.*,
       CASE WHEN last_updated_at IS NULL THEN 'MISSING'::freshness_code
            WHEN clock_timestamp() - last_updated_at <= interval '48 hours' THEN 'GREEN'::freshness_code
            WHEN clock_timestamp() - last_updated_at < interval '14 days' THEN 'YELLOW'::freshness_code
            ELSE 'GREY'::freshness_code END AS freshness
FROM freshness_records r ORDER BY record_type, record_id, last_updated_at DESC, id DESC;

CREATE TABLE sla_policies (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    category text NOT NULL UNIQUE,
    normal_days integer NOT NULL CHECK(normal_days > 0),
    emergency boolean NOT NULL DEFAULT false,
    institution text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE case_sla (
    complaint_id bigint PRIMARY KEY REFERENCES complaints(id) ON DELETE RESTRICT,
    category text NOT NULL,
    responsible_institution text NOT NULL,
    owner_ref text,
    started_at timestamptz NOT NULL,
    emergency boolean NOT NULL DEFAULT false,
    last_escalation_level text,
    updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE sla_pauses (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id bigint NOT NULL REFERENCES complaints(id) ON DELETE RESTRICT,
    status sla_pause_status NOT NULL DEFAULT 'REQUESTED',
    reason text NOT NULL CHECK(length(trim(reason)) >= 10),
    evidence_reference text NOT NULL,
    requested_by text NOT NULL,
    requested_by_role text NOT NULL,
    requested_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    approved_by text,
    approved_by_role text,
    approved_at timestamptz,
    started_at timestamptz,
    ended_at timestamptz,
    decision_note text,
    CHECK (approved_by IS NULL OR approved_by <> requested_by),
    CHECK ((status = 'APPROVED' AND approved_by IS NOT NULL AND approved_at IS NOT NULL AND started_at IS NOT NULL) OR status <> 'APPROVED'),
    CHECK (ended_at IS NULL OR (started_at IS NOT NULL AND ended_at >= started_at))
);
CREATE UNIQUE INDEX one_active_pause_per_case ON sla_pauses(complaint_id) WHERE status IN ('REQUESTED','APPROVED');
CREATE TABLE escalation_history (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    complaint_id bigint NOT NULL REFERENCES complaints(id) ON DELETE RESTRICT,
    from_level text,
    to_level text NOT NULL,
    accountable_seconds double precision NOT NULL,
    reason text NOT NULL,
    emergency boolean NOT NULL DEFAULT false,
    institution_snapshot text NOT NULL,
    escalated_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(complaint_id, to_level, emergency)
);
CREATE TRIGGER escalation_history_immutable BEFORE UPDATE OR DELETE ON escalation_history FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE FUNCTION guard_sla_pause_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF OLD.status <> 'REQUESTED' THEN RAISE EXCEPTION 'Pause decision is final / Uamuzi wa pause ni wa mwisho' USING ERRCODE='55000'; END IF;
 IF NEW.status NOT IN ('APPROVED','REJECTED') THEN RAISE EXCEPTION 'Invalid pause decision / Uamuzi batili' USING ERRCODE='23514'; END IF;
 IF NEW.status='APPROVED' AND (NEW.approved_by IS NULL OR NEW.approved_by=OLD.requested_by OR NEW.evidence_reference IS NULL OR NEW.decision_note IS NULL OR length(trim(NEW.decision_note)) < 10) THEN
   RAISE EXCEPTION 'Pause needs independent supervisor, evidence and written decision / Pause inahitaji msimamizi huru, ushahidi na uamuzi ulioandikwa' USING ERRCODE='23514';
 END IF;
 RETURN NEW;
END $$;
CREATE TRIGGER sla_pause_decision_guard BEFORE UPDATE ON sla_pauses FOR EACH ROW EXECUTE FUNCTION guard_sla_pause_update();

CREATE TABLE project_observations (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    project_ref text NOT NULL,
    institution text NOT NULL,
    budget numeric(20,2), expenditure numeric(20,2),
    reported_financial_pct numeric(5,2), reported_physical_pct numeric(5,2), verified_physical_pct numeric(5,2),
    evidence_refs jsonb NOT NULL DEFAULT '[]'::jsonb,
    source_reference text NOT NULL,
    observed_at timestamptz NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    CHECK (budget IS NULL OR budget >= 0), CHECK (expenditure IS NULL OR expenditure >= 0),
    CHECK (reported_financial_pct IS NULL OR reported_financial_pct BETWEEN 0 AND 100),
    CHECK (reported_physical_pct IS NULL OR reported_physical_pct BETWEEN 0 AND 100),
    CHECK (verified_physical_pct IS NULL OR verified_physical_pct BETWEEN 0 AND 100)
);
CREATE INDEX project_observations_project_time_idx ON project_observations(project_ref, observed_at DESC);
CREATE TRIGGER project_observations_immutable BEFORE UPDATE OR DELETE ON project_observations FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

CREATE TABLE review_alerts (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_type text NOT NULL,
    entity_type text NOT NULL,
    entity_ref text NOT NULL,
    status review_status NOT NULL DEFAULT 'OPEN',
    title_en text NOT NULL,
    title_sw text NOT NULL,
    details jsonb NOT NULL,
    detected_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    assigned_reviewer text,
    resolved_at timestamptz,
    resolved_by text
);
CREATE UNIQUE INDEX one_open_alert_per_rule_entity ON review_alerts(alert_type, entity_type, entity_ref)
 WHERE status NOT IN ('RESOLVED','LEGITIMATE_SHARED_REFERENCE');
CREATE TABLE review_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    alert_id bigint NOT NULL REFERENCES review_alerts(id) ON DELETE RESTRICT,
    actor_ref text NOT NULL,
    actor_role text NOT NULL,
    outcome review_status NOT NULL,
    note text NOT NULL CHECK(length(trim(note)) >= 10),
    evidence_reference text,
    created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER review_events_immutable BEFORE UPDATE OR DELETE ON review_events FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

-- Keep canonical document anti-reuse uniqueness in migration 001. Store each
-- submission/detection separately so legitimate shared references can be reviewed
-- without weakening the original unique constraints.
CREATE TABLE document_submissions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    doc_type text NOT NULL,
    doc_no text NOT NULL,
    sha256 char(64) NOT NULL CHECK(sha256 ~ '^[0-9a-f]{64}$'),
    source_institution text NOT NULL,
    project_ref text,
    transaction_ref text,
    metadata jsonb NOT NULL DEFAULT '{}'::jsonb,
    source_reference text NOT NULL,
    submitted_by text NOT NULL,
    submitted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    canonical_document_id bigint REFERENCES evidence_documents(id) ON DELETE RESTRICT
);
CREATE TABLE document_detections (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    submission_id bigint NOT NULL REFERENCES document_submissions(id) ON DELETE RESTRICT,
    matched_document_id bigint NOT NULL REFERENCES evidence_documents(id) ON DELETE RESTRICT,
    detection_type text NOT NULL CHECK(detection_type IN ('EXACT_HASH','DOC_NUMBER_REUSE','CROSS_PROJECT_REUSE','CROSS_INSTITUTION_REUSE')),
    status review_status NOT NULL DEFAULT 'OPEN',
    detected_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE(submission_id, matched_document_id, detection_type)
);
CREATE TABLE document_reviews (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    detection_id bigint NOT NULL REFERENCES document_detections(id) ON DELETE RESTRICT,
    actor_ref text NOT NULL,
    actor_role text NOT NULL,
    outcome review_status NOT NULL,
    note text NOT NULL CHECK(length(trim(note)) >= 10),
    evidence_reference text,
    reviewed_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TRIGGER document_reviews_immutable BEFORE UPDATE OR DELETE ON document_reviews FOR EACH ROW EXECUTE FUNCTION prevent_row_mutation();

-- Make alert workflow changes auditable through the existing immutable hash chain.
CREATE FUNCTION audit_review_alert_event() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM append_audit_log(coalesce(current_setting('pas.actor_subject',true),'system'),
  coalesce(current_setting('pas.actor_role',true),'SYSTEM'), 'REVIEW_ALERT_CREATED','review_alert',NEW.id,NEW.details);
 RETURN NEW;
END $$;
CREATE TRIGGER review_alert_audit AFTER INSERT ON review_alerts FOR EACH ROW EXECUTE FUNCTION audit_review_alert_event();

COMMIT;
