from fastapi.testclient import TestClient
from app.main import app
from app.registry import OPERATIONS


def test_openapi_documents_every_operation():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
        assert response.status_code == 200
        spec = response.json()

    documented = {
        (method.upper(), path.removeprefix("/api"))
        for path, item in spec["paths"].items() if path.startswith("/api")
        for method in item if method in {"get", "post", "put", "delete", "patch"}
    }
    registered = {(op.method, op.path) for op in OPERATIONS}
    assert documented == registered
    assert len(documented) == 131


def test_authentication_and_disabled_reboot():
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/devices").status_code == 401
        assert client.get("/api/devices", headers={"X-API-Key": "wrong"}).status_code == 401
        reboot = client.post("/api/server/reboot", headers={"X-API-Key": "pawhere-local-admin-key"})
        assert reboot.status_code == 403


def test_v2_and_v3_swagger_sections_keep_routes_unchanged():
    expected_v2_paths = {
        "/devices",
        "/device/{unique_id}/location",
        "/device/{unique_id}/history",
        "/device/{unique_id}/history/latlng",
        "/devices/current-locations",
        "/devices/history/latlng-lite",
        "/devices/history/summary-only",
    }
    with TestClient(app) as client:
        spec = client.get("/openapi.json").json()

    actual_v2_paths = {
        path for path in spec["paths"] if not path.startswith("/api") and path != "/"
    }
    assert actual_v2_paths == expected_v2_paths
    for path in expected_v2_paths:
        assert spec["paths"][path]["get"]["tags"] == ["V2 of PAWhere API"]

    for path, item in spec["paths"].items():
        if path.startswith("/api"):
            for operation in item.values():
                assert all(tag.startswith("V3 of PAWhere API — ") for tag in operation["tags"])

    assert "V2 of PAWhere API" in spec["info"]["description"]
    assert "V3 of PAWhere API" in spec["info"]["description"]


def test_v2_summary_uses_original_last_month_field(monkeypatch):
    from app import compatibility

    async def fake_devices(request):
        return [{"id": 1, "name": "Partner Device", "uniqueId": "PARTNER-001"}]

    async def fake_history(request, unique_id, from_time, to_time):
        return []

    monkeypatch.setattr(compatibility, "devices", fake_devices)
    monkeypatch.setattr(compatibility, "history", fake_history)

    with TestClient(app) as client:
        response = client.get(
            "/devices/history/summary-only",
            headers={"X-API-Key": "pawhere-local-admin-key"},
        )

    assert response.status_code == 200
    summary = response.json()["devices"][0]["summary"]
    assert list(summary) == ["today", "yesterday", "last_7_days", "last_month", "last_year"]
    assert "last_30_days" not in summary
