from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root():
    response = client.get("/")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "running"


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["app"] == "RevenuePilot"
    assert "demo_mode" in body


def test_health_db_returns_structured_response_regardless_of_db_state():
    """
    Works whether or not Postgres is reachable from this process's
    configured DATABASE_URL — the response shape must always be a
    well-formed status envelope, and must never include credentials.
    """
    response = client.get("/api/health/db")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] in {"ok", "error"}
    assert "database" in body
    # No connection string, password, or host ever appears in the response.
    serialized = str(body)
    assert "password" not in serialized.lower()
    assert "postgresql://" not in serialized and "postgresql+psycopg2://" not in serialized


def test_unknown_route_returns_structured_error_envelope():
    response = client.get("/api/does-not-exist")
    assert response.status_code == 404
    body = response.json()
    assert "error" in body
    assert body["error"]["code"] == "HTTP_ERROR"
    assert "request_id" in body["error"]
