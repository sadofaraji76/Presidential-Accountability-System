"""Area-scope authorization: a user must not read areas outside their scope."""
from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_kpi_rejects_area_outside_user_scope(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["national_id"]},
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert response.status_code == 403


def test_picture_rejects_area_outside_user_scope(client: TestClient, core: dict) -> None:
    response = client.get(
        f"/api/v1/areas/{core['national_id']}/picture",
        headers=auth_header(client, core["users"]["veo"].phone),
    )
    assert response.status_code == 403


def test_auditor_can_view_national_kpi(client: TestClient, core: dict) -> None:
    response = client.get(
        "/api/v1/reports/kpi",
        params={"area_id": core["national_id"]},
        headers=auth_header(client, core["users"]["auditor"].phone),
    )
    assert response.status_code == 200
