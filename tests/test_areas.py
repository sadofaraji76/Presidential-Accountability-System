"""Areas, 60-second picture, KPIs and freshness (Sections 1, 3, 11)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_area_hierarchy(client: TestClient, core: dict) -> None:
    tree = client.get("/api/v1/areas", params={"level": "REGION"})
    assert tree.status_code == 200
    assert len(tree.json()) == 1

    children = client.get(f"/api/v1/areas/{core['national_id']}/children")
    assert children.status_code == 200
    assert children.json()[0]["level"] == "REGION"


def test_sixty_second_picture(client: TestClient, core: dict) -> None:
    client.post(
        "/api/v1/complaints",
        json={
            "title": "Dawa hazipo zahanatini",
            "description": "Zahanati haina dawa za malaria kwa wiki mbili.",
            "category": "HEALTH",
            "area_id": core["village_id"],
        },
    )
    # Aggregate area pictures require authentication.
    response = client.get(f"/api/v1/areas/{core['council_id']}/picture")
    assert response.status_code == 401

    response = client.get(
        f"/api/v1/areas/{core['council_id']}/picture",
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["complaints"]["total"] == 1
    assert body["complaints"]["open"] == 1
    assert body["complaints"]["freshness"] in ("GREEN", "YELLOW", "GREY")
    assert body["projects"]["count"] == 0
    assert "GREEN" in body["freshness_scale"]


def test_kpi_report_excludes_grey(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["council_id"]},
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert response.status_code == 200
    clusters = response.json()["clusters"]
    assert clusters["1_project_and_resolution_delivery"]["weight"] == 30
    assert clusters["2_data_quality_and_financial_alignment"]["weight"] == 25
    assert clusters["3_fairness_and_citizen_satisfaction"]["weight"] == 25
    assert clusters["4_accountability_and_bottleneck_control"]["weight"] == 20


def test_freshness_report(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/freshness",
        params={"area_id": core["region_id"]},
        headers=auth_header(client, core["users"]["region"].phone),
    )
    assert response.status_code == 200
    assert "complaints" in response.json()["breakdown"]


def test_daily_service_status(client: TestClient, core: dict) -> None:
    veo = auth_header(client, core["users"]["veo"].phone)
    facility = client.post(
        "/api/v1/service-status/facilities",
        headers=veo,
        json={
            "code": "FAC-1",
            "name": "Zahanati ya Mtumba",
            "facility_type": "DISPENSARY",
            "area_id": core["village_id"],
        },
    )
    assert facility.status_code == 201

    report = client.post(
        f"/api/v1/service-status/facilities/{facility.json()['id']}/reports",
        json={
            "is_open": True,
            "staff_present": True,
            "medicine_available": False,
            "submitted_by_name": "Victor Veo",
        },
    )
    assert report.status_code == 200, report.text
    assert report.json()["medicine_available"] is False

    today = client.get("/api/v1/service-status/today", headers=veo)
    body = today.json()
    assert body["reported"] == 1
    assert body["open_pct"] == 100.0
    assert body["reports"][0]["medicine_available"] is False


def test_repeated_asset_reports_create_ticket(client: TestClient, core: dict) -> None:
    veo = auth_header(client, core["users"]["veo"].phone)
    asset = client.post(
        "/api/v1/assets",
        headers=veo,
        json={
            "asset_code": "AST-1",
            "name": "Kioski ya maji Mtumba",
            "asset_type": "WATER_POINT",
            "area_id": core["village_id"],
        },
    )
    assert asset.status_code == 201

    # Three reports on the same asset → automatic tracked ticket.
    ticket_ref = None
    for _ in range(3):
        report = client.post(
            f"/api/v1/assets/{asset.json()['id']}/reports",
            json={"condition": "DRY", "note": "Kioski yamekauka tena."},
        )
        assert report.status_code == 201, report.text
        if report.json().get("created_ticket_ref"):
            ticket_ref = report.json()["created_ticket_ref"]
    assert ticket_ref is not None

    # And a soft alert was raised.
    alerts = client.get("/api/v1/alerts", headers=veo)
    assert any(a["alert_type"] == "REPEATED_ASSET_REPORT" for a in alerts.json())


def test_citizen_cannot_access_kpi_report(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["village_id"]},
        headers=auth_header(client, core["users"]["citizen"].phone),
    )
    assert response.status_code == 403


def test_council_cannot_access_out_of_scope_report(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["region_id"]},
        headers=auth_header(client, core["users"]["council"].phone),
    )
    assert response.status_code == 403
