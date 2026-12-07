"""
Verifies /api/health/db against a REAL, migrated+seeded PostgreSQL
database via dependency override (so this test doesn't depend on
whatever DATABASE_URL the ambient process happens to have). Skipped
(not silently passed) if Postgres is unreachable.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app

pytestmark = pytest.mark.db


def test_health_db_reports_ready_schema_and_merchant_count(seeded_test_db):
    engine = seeded_test_db
    TestSessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        response = client.get("/api/health/db")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["database"] == "reachable"
        assert body["schema_ready"] is True
        assert body["migration_version"] is not None
        assert body["merchant_count"] >= 1
    finally:
        app.dependency_overrides.pop(get_db, None)
