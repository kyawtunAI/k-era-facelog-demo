from fastapi.testclient import TestClient

from main import app

client = TestClient(app)


def test_health_loads_models():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["models"] is True
