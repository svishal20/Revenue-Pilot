from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health():
    """Liveness check. Never touches the DB — must always succeed if the process is up."""
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "environment": settings.ENVIRONMENT,
        "demo_mode": settings.DEMO_MODE,
    }


@router.get("/api/health/db")
def health_db(db: Session = Depends(get_db)):
    """
    Readiness check for the database connection.

    Deliberately does not raise on failure — returns a structured status
    instead, so a missing DB doesn't take down the whole health surface.
    Never returns the connection string or any credential — only a
    boolean-shaped, already-safe view of DB state (Settings.secrets_configured
    follows the same pattern for the same reason).
    """
    try:
        db.execute(text("SELECT 1"))

        # Alembic version — proves migrations actually ran, not just that
        # *a* database is reachable.
        try:
            migration_version = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
        except Exception:  # noqa: BLE001 — table may not exist yet on a brand-new DB
            migration_version = None

        try:
            merchant_count = db.execute(text("SELECT count(*) FROM merchants")).scalar()
        except Exception:  # noqa: BLE001 — table may not exist yet if migrations haven't run
            merchant_count = None

        return {
            "status": "ok",
            "database": "reachable",
            "migration_version": migration_version,
            "schema_ready": migration_version is not None,
            "merchant_count": merchant_count,
        }
    except Exception as exc:  # noqa: BLE001 — intentionally broad for a health probe
        return {"status": "error", "database": "unreachable", "detail": type(exc).__name__}
