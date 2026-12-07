"""
Fixtures for tests that require a real PostgreSQL database.

These tests run against TEST_DATABASE_URL (see .env.example), never
against the dev DATABASE_URL, so they're free to create/drop the full
schema and reseed without touching real dev data.

If PostgreSQL is unreachable, tests using `postgres_available` are
SKIPPED with an explicit, visible reason — never silently marked as
passed. This distinction matters: a skip is reported separately from a
pass in pytest's summary line, so "ran but nothing verified" is always
visible in the test output.
"""
import os
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]
TEST_DATABASE_URL = get_settings().TEST_DATABASE_URL


def _postgres_reachable(url: str) -> bool:
    try:
        engine = create_engine(url)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        engine.dispose()
        return True
    except Exception:  # noqa: BLE001 — any failure means "not reachable"
        return False


@pytest.fixture(scope="session")
def postgres_available() -> bool:
    reachable = _postgres_reachable(TEST_DATABASE_URL)
    if not reachable:
        pytest.skip(
            f"PostgreSQL test database unreachable at {TEST_DATABASE_URL!r} "
            "(credentials/host redacted-by-omission — see TEST_DATABASE_URL in .env). "
            "Start PostgreSQL and create the test database to run DB-dependent tests. "
            "This is a SKIP, not a pass: these tests have not verified anything."
        )
    return True


def _run_alembic(command: str) -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    return subprocess.run(
        [sys.executable, "-m", "alembic", command, "head" if command == "upgrade" else "base"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="session")
def migrated_test_db(postgres_available):
    """
    Runs the REAL alembic CLI (as a subprocess, isolated from this test
    process's cached Settings) against TEST_DATABASE_URL: upgrade head,
    then at teardown downgrade base — proving the actual migration path
    works, not just that SQLAlchemy can create tables from models.
    """
    result = _run_alembic("upgrade")
    assert result.returncode == 0, f"alembic upgrade head failed:\n{result.stderr}"
    yield TEST_DATABASE_URL
    result = _run_alembic("downgrade")
    assert result.returncode == 0, f"alembic downgrade base failed:\n{result.stderr}"


def _run_seed() -> subprocess.CompletedProcess:
    env = {**os.environ, "DATABASE_URL": TEST_DATABASE_URL}
    return subprocess.run(
        [sys.executable, "-m", "app.seed.seed_database"],
        cwd=str(BACKEND_DIR),
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.fixture(scope="session")
def seeded_test_db(migrated_test_db):
    """Runs the real seed script once (as a subprocess) against the migrated test DB."""
    result = _run_seed()
    assert result.returncode == 0, f"seed script failed:\n{result.stdout}\n{result.stderr}"
    engine = create_engine(TEST_DATABASE_URL)
    yield engine
    engine.dispose()
