import logging
from urllib.parse import urlparse

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging import configure_logging
from app.routers import (
    agent,
    analytics,
    audit,
    campaigns,
    customers,
    dashboard,
    execution,
    health,
    offers,
    opportunities,
    orders,
    payments,
    policies,
    products,
    webhooks,
)

settings = get_settings()

configure_logging(level=logging.INFO)

app = FastAPI(
    title=settings.APP_NAME,
    description="AI Merchant Growth Agent — analyze, recommend, approve, execute, measure, audit.",
    version="0.1.0",
)

def _allowed_origins(frontend_url: str) -> list[str]:
    """
    Only the configured frontend origin is allowed -- no wildcard in
    any environment that touches real (even test-mode) payment
    credentials. The one deliberate exception: when FRONTEND_URL points
    at localhost/127.0.0.1 (local development only), both hostname
    spellings are allowed on that same port, since browsers treat them
    as different origins but a developer may open either interchangeably.
    A production FRONTEND_URL (a real domain) never matches this branch,
    so production stays a single exact origin.
    """
    parsed = urlparse(frontend_url)
    origins = {frontend_url}
    if parsed.hostname in ("localhost", "127.0.0.1") and parsed.port:
        origins.add(f"{parsed.scheme}://localhost:{parsed.port}")
        origins.add(f"{parsed.scheme}://127.0.0.1:{parsed.port}")
    return sorted(origins)


def _dev_localhost_origin_regex(frontend_url: str) -> str | None:
    """
    Local development only. Vite picks a different port each run if its
    default is already in use (58204, 58205, ...), which would otherwise
    require FRONTEND_URL to be updated by hand every time it changes.
    When ENVIRONMENT is "local" and FRONTEND_URL points at localhost/
    127.0.0.1, additionally allow *any* localhost/127.0.0.1 port over
    http via CORSMiddleware's allow_origin_regex (checked as an OR
    alongside the exact allow_origins list, never a replacement for it).
    Returns None in every other environment, so staging/production keep
    exactly the single configured origin with no regex matching at all.
    """
    if settings.ENVIRONMENT != "local":
        return None
    if urlparse(frontend_url).hostname not in ("localhost", "127.0.0.1"):
        return None
    return r"^http://(localhost|127\.0\.0\.1):\d+$"


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(settings.FRONTEND_URL),
    allow_origin_regex=_dev_localhost_origin_regex(settings.FRONTEND_URL),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(health.router)
app.include_router(dashboard.router)
app.include_router(customers.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(payments.router)
app.include_router(opportunities.router)
app.include_router(campaigns.router)
app.include_router(offers.router)
app.include_router(policies.router)
app.include_router(execution.router)
app.include_router(audit.router)
app.include_router(agent.router)
app.include_router(analytics.router)
app.include_router(webhooks.router)


@app.get("/")
def root():
    return {"service": settings.APP_NAME, "status": "running"}
