-- PAS v2.0 database verification suite / Majaribio ya hifadhidata.
-- Run as the schema owner against a disposable PostgreSQL 16 + PostGIS database:
--   psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f database/tests/verify_schema.sql
-- Everything is rolled back, including the deliberate test-only chain tampering.

\set ON_ERROR_STOP on
BEGIN;
SET search_path = pas, public;

DO $$
DECLARE national_id bigint;
DECLARE region_id bigint;
DECLARE council_id bigint;
DECLARE ward_id bigint;
DECLARE village_id bigint;
DECLARE vault_id uuid;
DECLARE good_case bigint;
DECLARE bad_case bigint;
DECLARE timeout_case bigint;
DECLARE expected integer;
DECLARE chain_ok boolean;
DECLARE first_audit_id bigint;
BEGIN
    INSERT INTO areas(code, name_en, name_sw, level) VALUES ('TEST-NAT', 'National', 'Kitaifa', 'NATIONAL') RETURNING id INTO national_id;
    INSERT INTO areas(code, name_en, name_sw, level, parent_id) VALUES ('TEST-REG', 'Region', 'Mkoa', 'REGION', national_id) RETURNING id INTO region_id;
    INSERT INTO areas(code, name_en, name_sw, level, parent_id) VALUES ('TEST-COU', 'Council', 'Halmashauri', 'COUNCIL', region_id) RETURNING id INTO council_id;
    INSERT INTO areas(code, name_en, name_sw, level, parent_id) VALUES ('TEST-WARD', 'Ward', 'Kata', 'WARD', council_id) RETURNING id INTO ward_id;
    INSERT INTO areas(code, name_en, name_sw, level, parent_id) VALUES ('TEST-VIL', 'Village/Mtaa', 'Kijiji/Mtaa', 'VILLAGE', ward_id) RETURNING id INTO village_id;

    -- Invalid hierarchy is rejected / Mpangilio usio sahihi unakataliwa.
    BEGIN
        INSERT INTO areas(code, name_en, name_sw, level, parent_id) VALUES ('BAD-WARD', 'Bad Ward', 'Kata Mbaya', 'WARD', national_id);
        RAISE EXCEPTION 'FAIL: invalid parent level accepted / Ngazi batili imekubaliwa';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS: hierarchy parent levels enforced / Ngazi za wazazi zimethibitishwa';
    END;

    INSERT INTO daily_pillar_reports(area_id, report_date, pillar, value, source_reference, refreshed_at)
    VALUES
      (village_id, CURRENT_DATE, 'FUNDS_RECEIVED', '{"amount":120000,"currency":"TZS"}', 'ledger:received:1', clock_timestamp()),
      (village_id, CURRENT_DATE, 'FUNDS_SPENT', '{"amount":25000,"currency":"TZS"}', 'ledger:spent:1', clock_timestamp()),
      (village_id, CURRENT_DATE, 'PROJECTS', '{"active":2}', 'projects:daily:1', clock_timestamp()),
      (village_id, CURRENT_DATE, 'COMPLAINTS', '{"open":1}', 'cases:daily:1', clock_timestamp()),
      (village_id, CURRENT_DATE, 'BOTTLENECKS', '{"count":0}', 'sla:daily:1', clock_timestamp()),
      (village_id, CURRENT_DATE, 'MEETINGS', '{"held":1}', 'meetings:daily:1', clock_timestamp());
    IF (SELECT count(*) FROM daily_pillar_reports WHERE area_id = village_id) <> 6
       OR EXISTS (SELECT 1 FROM daily_pillar_reports WHERE area_id = village_id AND (source_reference IS NULL OR refreshed_at IS NULL)) THEN
        RAISE EXCEPTION 'FAIL: daily pillars / nguzo za kila siku';
    END IF;
    RAISE NOTICE 'PASS: six daily pillars carry source and refresh time / Nguzo sita zina chanzo na muda wa kusasishwa';

    INSERT INTO identity_vault(encrypted_name, encrypted_phone)
    VALUES (decode('010203', 'hex'), decode('aabbcc', 'hex')) RETURNING vault_ref INTO vault_id;
    INSERT INTO complaints(public_reference, area_id, vault_ref, title, description)
    VALUES ('PAS-TEST-GOOD', village_id, vault_id, 'Water point broken', 'The village water point is not working today.')
    RETURNING id INTO good_case;
    IF NOT EXISTS (SELECT 1 FROM complaints WHERE id = good_case AND vault_ref = vault_id) THEN
        RAISE EXCEPTION 'FAIL: opaque vault reference linkage';
    END IF;

    -- Ticket transitions progress without skipping; confirm before closing.
    PERFORM set_config('pas.actor_subject', 'test-citizen', true);
    PERFORM set_config('pas.actor_role', 'CITIZEN', true);
    UPDATE complaints SET status = 'IN_PROGRESS' WHERE id = good_case;
    UPDATE complaints SET status = 'PENDING_VERIFICATION' WHERE id = good_case;

    INSERT INTO ticket_verifications(complaint_id, method, confirmed, verifier_subject, verifier_role, notes)
    VALUES (good_case, 'CITIZEN', true, 'citizen-001', 'CITIZEN', 'Citizen confirmed restoration / Mwananchi amethibitisha huduma.');
    UPDATE complaints SET status = 'CLOSED_VERIFIED' WHERE id = good_case;
    SET CONSTRAINTS complaint_closure_requires_verification IMMEDIATE;
    IF (SELECT status FROM complaints WHERE id = good_case) <> 'CLOSED_VERIFIED'
       OR (SELECT count(*) FROM ticket_events WHERE complaint_id = good_case) <> 4 THEN
        RAISE EXCEPTION 'FAIL: valid lifecycle or preserved history';
    END IF;
    SET CONSTRAINTS complaint_closure_requires_verification DEFERRED;
    RAISE NOTICE 'PASS: valid four-state lifecycle, verified closure, full history / Mzunguko na historia vimethibitishwa';

    -- REOPEN keeps previous event and verification records.
    PERFORM set_config('pas.actor_role', 'WEO', true);
    UPDATE complaints SET status = 'REOPENED' WHERE id = good_case;
    UPDATE complaints SET status = 'IN_PROGRESS' WHERE id = good_case;
    IF (SELECT count(*) FROM ticket_events WHERE complaint_id = good_case) <> 6 THEN
        RAISE EXCEPTION 'FAIL: reopen history was not preserved / Historia ya REOPEN imepotea';
    END IF;
    RAISE NOTICE 'PASS: REOPEN preserves all prior history / REOPEN imehifadhi historia yote';

    -- Closure with no positive confirmation must fail at deferred constraint check.
    INSERT INTO complaints(public_reference, area_id, title, description)
    VALUES ('PAS-TEST-BAD-CLOSE', village_id, 'Unverified case', 'This case must not close without confirmation.')
    RETURNING id INTO bad_case;
    UPDATE complaints SET status = 'IN_PROGRESS' WHERE id = bad_case;
    UPDATE complaints SET status = 'PENDING_VERIFICATION' WHERE id = bad_case;
    BEGIN
        UPDATE complaints SET status = 'CLOSED_VERIFIED' WHERE id = bad_case;
        SET CONSTRAINTS complaint_closure_requires_verification IMMEDIATE;
        RAISE EXCEPTION 'FAIL: unverified closure accepted / Tiketi imefungwa bila uthibitisho';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS: unverified closure rejected / Kufunga bila uthibitisho kumekataliwa';
    END;
    SET CONSTRAINTS complaint_closure_requires_verification DEFERRED;
    IF (SELECT status FROM complaints WHERE id = bad_case) <> 'PENDING_VERIFICATION' THEN
        RAISE EXCEPTION 'FAIL: rejected closure changed ticket state';
    END IF;

    -- No skipped transitions / Hakuna kuruka hatua.
    BEGIN
        UPDATE complaints SET status = 'CLOSED_VERIFIED' WHERE id = bad_case;
        RAISE EXCEPTION 'FAIL: skipped transition accepted';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS: illegal state transition rejected / Hatua isiyo halali imekataliwa';
    END;

    -- 14-day expiry queues independent reviewer; citizen confirmation no longer qualifies.
    INSERT INTO complaints(public_reference, area_id, title, description)
    VALUES ('PAS-TEST-TIMEOUT', village_id, 'Pending review', 'Waits for an independent reviewer after timeout.')
    RETURNING id INTO timeout_case;
    UPDATE complaints SET status = 'IN_PROGRESS' WHERE id = timeout_case;
    UPDATE complaints SET status = 'PENDING_VERIFICATION', verification_due_at = clock_timestamp() - interval '15 days'
      WHERE id = timeout_case;
    expected := route_expired_verifications(clock_timestamp());
    IF expected <> 1 OR NOT (SELECT independent_review_due FROM complaints WHERE id = timeout_case)
       OR NOT EXISTS (SELECT 1 FROM independent_review_queue WHERE complaint_id = timeout_case) THEN
        RAISE EXCEPTION 'FAIL: timeout did not route to reviewer / Kesi haikupelekwa kwa mkaguzi';
    END IF;
    BEGIN
        INSERT INTO ticket_verifications(complaint_id, method, confirmed, verifier_subject, verifier_role)
        VALUES (timeout_case, 'CITIZEN', true, 'citizen-002', 'CITIZEN');
        RAISE EXCEPTION 'FAIL: citizen confirmation accepted after timeout';
    EXCEPTION WHEN check_violation THEN
        RAISE NOTICE 'PASS: 14-day timeout routes to independent reviewer / Siku 14 zimepeleka kesi kwa mkaguzi huru';
    END;
    INSERT INTO ticket_verifications(complaint_id, method, confirmed, verifier_subject, verifier_role, notes)
    VALUES (timeout_case, 'INDEPENDENT_REVIEWER', true, 'reviewer-001', 'AUDITOR', 'Independent review completed / Ukaguzi huru umekamilika.');
    UPDATE complaints SET status = 'CLOSED_VERIFIED' WHERE id = timeout_case;
    SET CONSTRAINTS complaint_closure_requires_verification IMMEDIATE;
    SET CONSTRAINTS complaint_closure_requires_verification DEFERRED;

    -- Identity access requires role + transaction-local attribute hook.
    BEGIN
        PERFORM record_identity_access(vault_id, 'Review case identity for this test');
        RAISE EXCEPTION 'FAIL: identity access passed without grant';
    EXCEPTION WHEN insufficient_privilege THEN
        RAISE NOTICE 'PASS: identity access hook denies missing grant / Ruhusa ya utambulisho imekataliwa bila idhini';
    END;
    PERFORM set_config('pas.identity_access', 'allowed', true);
    PERFORM set_config('pas.actor_role', 'AUDITOR', true);
    PERFORM set_config('pas.actor_subject', 'auditor-test', true);
    PERFORM record_identity_access(vault_id, 'Independent verification test purpose');
    IF NOT EXISTS (SELECT 1 FROM identity_vault_access_log WHERE vault_ref = vault_id) THEN
        RAISE EXCEPTION 'FAIL: authorized vault access was not logged';
    END IF;

    -- Document identity and hash are both single-use keys.
    INSERT INTO evidence_documents(complaint_id, doc_type, doc_no, sha256, source_reference, submitted_by)
    VALUES (good_case, 'INVOICE', 'INV-TEST-1', repeat('a',64), 'upload:test:1', 'user-1');
    BEGIN
        INSERT INTO evidence_documents(complaint_id, doc_type, doc_no, sha256, source_reference, submitted_by)
        VALUES (good_case, 'INVOICE', 'INV-TEST-1', repeat('b',64), 'upload:test:2', 'user-2');
        RAISE EXCEPTION 'FAIL: reused document number accepted';
    EXCEPTION WHEN unique_violation THEN
        RAISE NOTICE 'PASS: reused doc_type + doc_no rejected / Aina na namba ya hati iliyotumika zimekataliwa';
    END;
    BEGIN
        INSERT INTO evidence_documents(complaint_id, doc_type, doc_no, sha256, source_reference, submitted_by)
        VALUES (good_case, 'RECEIPT', 'REC-TEST-2', repeat('a',64), 'upload:test:3', 'user-3');
        RAISE EXCEPTION 'FAIL: reused SHA-256 accepted';
    EXCEPTION WHEN unique_violation THEN
        RAISE NOTICE 'PASS: reused SHA-256 rejected / SHA-256 iliyotumika imekataliwa';
    END;

    -- Append chain entries through the supported function; trigger owns hashes.
    PERFORM append_audit_log('tester', 'AUDITOR', 'TEST_EVENT', 'test', good_case, '{"ok":true}'::jsonb);
    SELECT valid INTO chain_ok FROM verify_audit_chain();
    IF NOT chain_ok THEN RAISE EXCEPTION 'FAIL: fresh audit chain not valid'; END IF;
    RAISE NOTICE 'PASS: trigger-populated audit chain verifies / Msururu wa audit umethibitishwa';

    -- Immutable UPDATE and DELETE are rejected / UPDATE na DELETE zimezuiwa.
    SELECT id INTO first_audit_id FROM audit_log ORDER BY id LIMIT 1;
    BEGIN
        UPDATE audit_log SET action = 'ALTERED' WHERE id = first_audit_id;
        RAISE EXCEPTION 'FAIL: audit UPDATE was accepted';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        RAISE NOTICE 'PASS: audit UPDATE rejected / UPDATE ya audit imekataliwa';
    END;
    BEGIN
        DELETE FROM audit_log WHERE id = first_audit_id;
        RAISE EXCEPTION 'FAIL: audit DELETE was accepted';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        RAISE NOTICE 'PASS: audit DELETE rejected / DELETE ya audit imekataliwa';
    END;
    BEGIN
        DELETE FROM ticket_events WHERE complaint_id = good_case;
        RAISE EXCEPTION 'FAIL: immutable event DELETE was accepted';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        RAISE NOTICE 'PASS: lifecycle history DELETE rejected / DELETE ya historia imekataliwa';
    END;
    BEGIN
        UPDATE evidence_documents SET source_reference = 'altered' WHERE doc_no = 'INV-TEST-1';
        RAISE EXCEPTION 'FAIL: immutable evidence UPDATE was accepted';
    EXCEPTION WHEN SQLSTATE '55000' THEN
        RAISE NOTICE 'PASS: evidence UPDATE rejected / UPDATE ya ushahidi imekataliwa';
    END;
END $$;

-- Deliberate test-only corruption: temporarily disable only the UPDATE/DELETE guard,
-- modify a row, and prove chain verification flags it. The outer transaction rolls back.
ALTER TABLE pas.audit_log DISABLE TRIGGER audit_log_immutable;
UPDATE pas.audit_log SET payload = '{"tampered":true}'::jsonb WHERE id = (SELECT min(id) FROM pas.audit_log);
ALTER TABLE pas.audit_log ENABLE TRIGGER audit_log_immutable;
DO $$
DECLARE chain_valid boolean;
DECLARE broken_id bigint;
BEGIN
    SELECT valid, broken_at_id INTO chain_valid, broken_id FROM pas.verify_audit_chain();
    IF chain_valid OR broken_id IS NULL THEN
        RAISE EXCEPTION 'FAIL: broken audit chain was not detected / Msururu ulioharibika haukutambuliwa';
    END IF;
    RAISE NOTICE 'PASS: broken audit chain detected / Msururu wa audit ulioharibika umetambuliwa';
END $$;

ROLLBACK;
\echo 'All PAS SQL checks passed / Majaribio yote ya SQL yamefaulu (test transaction rolled back).'
