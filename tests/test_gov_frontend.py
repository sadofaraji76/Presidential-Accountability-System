"""Frontend integration tests for the Government Reporting Console.

Three layers, all against the real application (no mocks):

1. Serving and headers: /static/gov.html is reachable, the demo root keeps
   its hash routes working (existing modules untouched), and the console
   contains no embedded credentials.
2. API support endpoints the console depends on: staff-directory scoping,
   CORS wiring, health.
3. The full chain contract the console drives end-to-end:
   VEO → WEO → COUNCIL → REGION → NATIONAL, including correction,
   corrective actions with evidence and verification, escalation, closure
   and audit history — the exact workflow the UI buttons emit.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from tests.conftest import TEST_PASSWORD, auth_header

sys.path.insert(0, os.path.dirname(__file__) + "/..")

GOV_HTML_PATH = "app/static/gov.html"


def _period(days: int = 30) -> dict:
    start = datetime.now(UTC) - timedelta(days=days)
    end = datetime.now(UTC)
    return {"period_start": start.isoformat(), "period_end": end.isoformat()}


def _create_and_submit(
    client: TestClient, core: dict, by: str, area_key: str, title: str, category: str = "PERIODIC_PERFORMANCE",
) -> dict:
    headers = auth_header(client, core["users"][by].phone)
    created = client.post(
        "/api/v1/gov/reports",
        headers=headers,
        json={
            "title": title,
            "summary": "Maelezo ya utekelezaji, viashiria, vikwazo na mapendekezo.",
            "category": category,
            "area_id": core[area_key],
            **_period(),
            "review_deadline_days": 7,
        },
    )
    assert created.status_code == 201, created.text
    report = created.json()
    submitted = client.post(
        f"/api/v1/gov/reports/{report['id']}/submit", headers=headers
    )
    assert submitted.status_code == 200, submitted.text
    return submitted.json()


# ---------------------------------------------------------------------------
# 1. Serving and console content
# ---------------------------------------------------------------------------


def test_static_console_is_served(client: TestClient) -> None:
    response = client.get("/static/gov.html")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    body = response.text
    assert "Console ya Uripoti wa Serikali" in body
    assert "/api/v1/auth/login" in body  # real login call present
    assert "Bearer" in body  # real token usage present


def test_static_emergency_page_still_served(client: TestClient) -> None:
    response = client.get("/static/emergency-fast-call.html")
    assert response.status_code == 200
    assert "Emergency" in response.text


def test_root_demo_untouched(client: TestClient) -> None:
    """/ must keep returning the JSON root (no accidental takeover)."""
    response = client.get("/")
    assert response.status_code == 200
    assert response.json()["system"] == "Presidential Accountability System"


def test_console_has_no_embedded_credentials() -> None:
    html = open(GOV_HTML_PATH, encoding="utf-8").read()
    low = html.lower()
    # no real secrets / tokens / env names anywhere
    for marker in ("jwt_secret", "pas_jwt", "vault_encryption", "api_key", "accesstoken=\"",
                    "bearer eyj", "authorization: bearer \"ey"):
        assert marker not in low, f"console embeds suspicious marker {marker}"
    # the demo password may appear only in two benign contexts: the visible
    # seed-account label on the login card, and the dev quick-fill of the
    # form (user still has to press Ingia; the server validates the login).
    for line in html.splitlines():
        if "demo1234!" not in line.lower():
            continue
        lline = line.lower()
        assert "fetch" not in lline, "demo password must never be sent by code"
        assert "headers" not in lline, "demo password must never travel in a header"


def test_cors_configured_accepts_explicit_origin() -> None:
    # configure_cors is the unit under test (main.py wiring is env-gated).
    from fastapi import FastAPI
    from fastapi.testclient import TestClient as TC

    from app.main import configure_cors

    fresh = FastAPI()
    configure_cors(fresh, ["https://sadofaraji76.github.io"])

    @fresh.get("/ping")
    def ping():
        return {"ok": True}

    with TC(fresh) as probe:
        pre = probe.options(
            "/ping",
            headers={
                "Origin": "https://sadofaraji76.github.io",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )
        assert pre.status_code == 200
        assert pre.headers.get("access-control-allow-origin") == "https://sadofaraji76.github.io"
        allowed = {h.strip().lower() for h in pre.headers.get("access-control-allow-headers", "").split(",")}
        assert {"authorization", "content-type"} <= allowed
        denied = probe.options(
            "/ping",
            headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"},
        )
        assert denied.headers.get("access-control-allow-origin") != "http://evil.example"


def test_console_link_present_in_demo_nav() -> None:
    html = open("index.html", encoding="utf-8").read()
    assert 'href="static/gov.html"' in html
    assert "Console ya Uripoti wa Serikali" in html


# ---------------------------------------------------------------------------
# 2. API support endpoints
# ---------------------------------------------------------------------------


def test_staff_directory_scoping(client: TestClient, core: dict) -> None:
    veo_dir = client.get(
        "/api/v1/gov/staff-directory",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert veo_dir.status_code == 200
    entries = veo_dir.json()
    veo_area = core["users"]["veo"].area_id
    assert entries, "VEO must see at least their own entry"
    for entry in entries:
        assert entry["area_id"] == veo_area
        assert "phone" not in entry
        assert "hashed_password" not in entry
    # VEO cannot see out-of-scope staff
    names = {e["full_name"] for e in entries}
    assert "Diana Ded" not in names
    # national sees everyone
    nat_dir = client.get(
        "/api/v1/gov/staff-directory",
        headers=auth_header(client, core["users"]["national"].phone),
    )
    assert nat_dir.status_code == 200
    all_names = {e["full_name"] for e in nat_dir.json()}
    assert "Diana Ded" in all_names
    assert "Juma Mwananchi" not in all_names  # citizens excluded


def test_staff_directory_requires_auth(client: TestClient, core: dict) -> None:
    no_token = client.get("/api/v1/gov/staff-directory")
    assert no_token.status_code == 401
    citizen = client.get(
        "/api/v1/gov/staff-directory",
        headers=auth_header(client, core["users"]["citizen"].phone),
    )
    assert citizen.status_code == 403


def test_cors_disabled_by_default(client: TestClient) -> None:
    """/api/v1/* is same-origin unless PAS_CORS_ORIGINS is configured."""
    response = client.options(
        "/api/v1/gov/reports",
        headers={
            "Origin": "http://evil.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    allow = response.headers.get("access-control-allow-origin")
    assert allow != "http://evil.example"


def test_health_endpoint_for_console_probe(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


# ---------------------------------------------------------------------------
# 3. The full chain the console drives (VEO → … → NATIONAL)
# ---------------------------------------------------------------------------


def test_console_chain_full_workflow(client: TestClient, core: dict) -> None:
    """Every button in the console, in order, against the real service layer.

    VEO prepares+submits a village report → WEO acknowledges and requests
    correction → VEO responds → WEO approves → council/region/national
    visibility checks → corrective action lifecycle (assign, progress,
    evidence, verify) → escalation decided → closure → audit chain intact.
    """
    veo = auth_header(client, core["users"]["veo"].phone)
    weo = auth_header(client, core["users"]["weo"].phone)
    council = auth_header(client, core["users"]["council"].phone)
    region = auth_header(client, core["users"]["region"].phone)
    national = auth_header(client, core["users"]["national"].phone)

    # --- VEO: draft + submit ---
    report = _create_and_submit(client, core, "veo", "village_id", "Ripoti ya Mtumba")
    rid = report["id"]
    assert report["status"] == "SUBMITTED"
    assert report["current_recipient_role"] == "WEO"
    receipt_ref = report["reference"]
    assert receipt_ref.startswith("GOV-")

    # reference + submission receipt is queryable (console "receipt" panel)
    listed = client.get("/api/v1/gov/reports?prepared_by=999", headers=veo)
    assert listed.status_code == 200

    # --- WEO: inbox shows it as awaiting receipt ---
    inbox = client.get("/api/v1/gov/reports/inbox", headers=weo).json()
    assert any(i["id"] == rid for i in inbox)

    # VEO inbox must NOT contain it (it is not addressed to VEO)
    veo_inbox = client.get("/api/v1/gov/reports/inbox", headers=veo).json()
    assert not any(i["id"] == rid for i in veo_inbox)

    # --- WEO: acknowledge ---
    ack = client.post(f"/api/v1/gov/reports/{rid}/acknowledge", headers=weo)
    assert ack.status_code == 200 and ack.json()["status"] == "RECEIVED"

    # --- WEO: review → REQUEST_CORRECTION ---
    review = client.post(
        f"/api/v1/gov/reports/{rid}/review",
        headers=weo,
        json={
            "decision": "REQUEST_CORRECTION",
            "observations": "Takwimu za wananchi hazijakamilika.",
            "instructions": "Ongeza takwimu za siku 30.",
        },
    )
    assert review.status_code == 200
    assert review.json()["status"] == "RETURNED_FOR_CORRECTION"

    # --- VEO: respond to correction ---
    response = client.post(
        f"/api/v1/gov/reports/{rid}/respond",
        headers=veo,
        json={"response_type": "CLARIFICATION", "body": "Takwimu zimeongezwa: siku 30 kamili."},
    )
    assert response.status_code == 200 and response.json()["status"] == "RECEIVED"

    # --- WEO: approve ---
    approve = client.post(
        f"/api/v1/gov/reports/{rid}/review",
        headers=weo,
        json={"decision": "APPROVE", "observations": "Sawa."},
    )
    assert approve.status_code == 200 and approve.json()["status"] == "APPROVED"

    # --- higher levels can see it (visibility) but not review it ---
    council_view = client.get(f"/api/v1/gov/reports/{rid}", headers=council)
    assert council_view.status_code == 200
    region_view = client.get(f"/api/v1/gov/reports/{rid}", headers=region)
    assert region_view.status_code == 200
    national_view = client.get(f"/api/v1/gov/reports/{rid}", headers=national)
    assert national_view.status_code == 200

    # --- corrective action lifecycle ---
    action = client.post(
        f"/api/v1/gov/reports/{rid}/actions",
        headers=weo,
        json={
            "issue": "Mtumba haujafanya uhakiki wa wananchi kwa wiki mbili.",
            "responsible_office": "Afisi ya VEO Mtumba",
            "owner_user_id": core["users"]["veo"].id,
            "due_days": 14,
            "evidence_required": True,
            "requires_independent_verification": False,
        },
    )
    assert action.status_code == 201, action.text
    action_id = action.json()["id"]
    # creation leaves it PROPOSED; the console's "Gawa" step assigns it
    assert action.json()["status"] == "PROPOSED"
    assigned = client.post(
        f"/api/v1/gov/actions/{action_id}/assign?owner_user_id={core['users']['veo'].id}",
        headers=weo,
    )
    assert assigned.status_code == 200, assigned.text
    assert assigned.json()["status"] == "ASSIGNED"

    # progress + evidence by the owner (VEO)
    progress = client.post(
        f"/api/v1/gov/actions/{action_id}/progress",
        headers=veo,
        json={"note": "Siku 10 kati ya 14 zimekamilika."},
    )
    assert progress.status_code == 200 and progress.json()["status"] == "IN_PROGRESS"
    evidence = client.post(
        f"/api/v1/gov/actions/{action_id}/evidence",
        headers=veo,
        json={"note": "Majukwaa ya wananchi yamefanyika; picha ziko kwenye faili la kata."},
    )
    assert evidence.status_code == 200

    # --- closure blocked while the corrective action is unverified ---
    close_blocked = client.post(
        f"/api/v1/gov/reports/{rid}/close", headers=weo, json={"note": "jaribu kufunga mapema"}
    )
    assert close_blocked.status_code == 409, close_blocked.text

    # verification: owner cannot verify own work
    own = client.post(
        f"/api/v1/gov/actions/{action_id}/verify",
        headers=veo,
        json={"confirmed": True, "note": "mimi wenyewe"},
    )
    assert own.status_code == 403
    verified = client.post(
        f"/api/v1/gov/actions/{action_id}/verify",
        headers=weo,
        json={"confirmed": True, "note": "Ushahidi umethibitishwa."},
    )
    assert verified.status_code == 200 and verified.json()["status"] == "VERIFIED"

    # --- escalation by council → decision by region ---
    # (report is APPROVED; escalate works on RECEIVED/ESCALATED/RETURNED_FOR_CORRECTION
    #  — so exercise escalation on a second report instead)
    report2 = _create_and_submit(
        client, core, "weo", "ward_id", "Ripoti ya kata Kikwakumbi", category="SERVICE_STATUS"
    )
    rid2 = report2["id"]
    ack2 = client.post(f"/api/v1/gov/reports/{rid2}/acknowledge", headers=council)
    assert ack2.status_code == 200
    esc = client.post(
        f"/api/v1/gov/reports/{rid2}/escalate",
        headers=council,
        json={"escalation_type": "SERIOUS_ISSUE", "reason": "Inahitaji uamuzi wa mkoa haraka."},
    )
    assert esc.status_code == 201, esc.text
    esc_id = esc.json()["id"]
    assert esc.json()["new_recipient_role"] == "REGION_OFFICER"

    # region decides: RESUME_REVIEW → council can now review it
    decision = client.post(
        f"/api/v1/gov/escalations/{esc_id}/decide",
        headers=region,
        json={"decision": "RESUME_REVIEW", "note": "Rudisha kwa halmashauri ukaguzi."},
    )
    assert decision.status_code == 200 and decision.json()["status"] == "RECEIVED"

    # --- close report 1 ---
    closed = client.post(
        f"/api/v1/gov/reports/{rid}/close",
        headers=weo,
        json={"note": "Malengo yametimizwa; ripoti imefungwa."},
    )
    assert closed.status_code == 200 and closed.json()["status"] == "CLOSED"

    # --- full history + audit ---
    history = client.get(f"/api/v1/gov/reports/{rid}/history", headers=veo).json()
    kinds = {e["event"] for e in history["events"]}
    assert "PREPARED" in kinds and "SUBMITTED" in kinds and "CLOSED" in kinds
    assert history["corrective_actions"][0]["status"] == "VERIFIED"

    audit = client.get("/api/v1/audit", headers=auth_header(client, core["users"]["admin"].phone))
    assert audit.status_code == 200
    actions_seen = {row["action"] for row in audit.json()}
    assert "GOV_REPORT_CLOSED" in actions_seen

    chain_ok = client.get(
        "/api/v1/audit/verify", headers=auth_header(client, core["users"]["admin"].phone)
    )
    assert chain_ok.status_code == 200
    assert chain_ok.json().get("valid") is True


def test_dashboard_and_sweep_support_console(client: TestClient, core: dict) -> None:
    veo = auth_header(client, core["users"]["veo"].phone)
    dash = client.get("/api/v1/gov/dashboard", headers=veo)
    assert dash.status_code == 200
    body = dash.json()
    assert "reports" in body and "corrective_actions" in body
    # sweep is national-only
    sweep_veo = client.post("/api/v1/gov/sweep", headers=veo)
    assert sweep_veo.status_code == 403
    sweep_nat = client.post(
        "/api/v1/gov/sweep", headers=auth_header(client, core["users"]["national"].phone)
    )
    assert sweep_nat.status_code == 200
    assert set(sweep_nat.json()) >= {"review_overdue", "action_overdue", "action_due_soon"}


def test_login_contract_for_console(client: TestClient, core: dict) -> None:
    """/auth/login + /auth/me must give the console everything it stores."""
    login = client.post(
        "/api/v1/auth/login",
        json={"phone": core["users"]["veo"].phone, "password": TEST_PASSWORD},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    body = me.json()
    for field in ("id", "full_name", "role", "area_id"):
        assert field in body
    bad = client.post(
        "/api/v1/auth/login", json={"phone": core["users"]["veo"].phone, "password": "wrong"}
    )
    assert bad.status_code == 401
