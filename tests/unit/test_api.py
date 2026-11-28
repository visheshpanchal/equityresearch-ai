from fastapi.testclient import TestClient

from equityresearch.api.app import create_app


def test_health_live() -> None:
    resp = TestClient(create_app()).get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}
