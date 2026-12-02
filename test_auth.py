"""Auth: register, login, role guard, and RBAC visibility."""

from fastapi.testclient import TestClient

from tests.conftest import auth_header


def test_register_and_login(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Halima Mwananchi",
            "phone": "+255712345678",
            "password": "NenoSiri123",
            "role": "CITIZEN",
            "area_id": core["village_id"],
        },
    )
    assert response.status_code == 201, response.text

    login_response = client.post(
        "/api/v1/auth/login",
        json={"phone": "+255712345678", "password": "NenoSiri123"},
    )
    assert login_response.status_code == 200, login_response.text
    token = login_response.json()["access_token"]
    assert token

    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["full_name"] == "Halima Mwananchi"


def test_register_duplicate_phone_rejected(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Mtu Mwingine",
            "phone": core["users"]["citizen"].phone,
            "password": "NenoSiri123",
        },
    )
    assert response.status_code == 409


def test_staff_account_requires_area(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "VEO Bila Eneo",
            "phone": "+255799000001",
            "password": "NenoSiri123",
            "role": "VEO",
        },
    )
    assert response.status_code == 422


def test_login_wrong_password(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"phone": core["users"]["citizen"].phone, "password": "Wrong!"},
    )
    assert response.status_code == 401


def test_citizen_cannot_create_projects(client: TestClient, core: dict) -> None:
    response = client.post(
        "/api/v1/projects",
        headers=auth_header(client, core["users"]["citizen"].phone),
        json={"code": "PRJ-1", "name": "Mradi wa maji", "area_id": core["village_id"]},
    )
    assert response.status_code == 403


def test_protected_endpoint_requires_token(client: TestClient) -> None:
    response = client.get("/api/v1/complaints")
    assert response.status_code == 401
