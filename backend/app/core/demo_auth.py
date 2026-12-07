"""
================================================================================
 !!! DEVELOPMENT-ONLY IDENTITY PROVIDER — THIS IS NOT PRODUCTION AUTHENTICATION !!!
================================================================================

Real authentication (login, password verification, JWT issuance and
validation, session/token expiry) does not exist yet — it is a later
phase. Until then, every merchant-scoped endpoint in this API needs
*some* notion of "which merchant is making this request", and this
module is the single, deliberately isolated place that answers that
question.

It ALWAYS resolves to the same fixed seeded demo merchant
(app.core.constants.DEMO_MERCHANT_ID), no matter what the client sends.
Concretely:
  - A query parameter like `?merchant_id=<anything>` is never read here.
  - A header, cookie, or request body field claiming to be a merchant id
    is never read here.
  - There is currently no way for a client to make a request "as" any
    merchant other than the fixed demo merchant.

WHY THIS IS SAFE FOR NOW: every router in this codebase gets the
current merchant EXCLUSIVELY through the `get_current_merchant`
dependency below — never by reading a client-supplied merchant id from
anywhere else. That is the actual isolation mechanism (see each
service function, which always filters by `merchant.id` from this
dependency). This module being "fake" doesn't weaken isolation between
merchants; it just means every request is currently authenticated as
the same one merchant.

HOW THIS GETS REPLACED LATER: when real authentication is built, only
this function's body changes — decode the session/JWT, look up the
authenticated user, return their real merchant id instead of the fixed
demo one. Every router and service already depends on the
`CurrentMerchant` returned here, not on this module's internals, so
no other file needs to change.
"""
import uuid
from dataclasses import dataclass

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.constants import DEMO_MERCHANT_ID
from app.db.session import get_db
from app.models.merchant import Merchant


@dataclass(frozen=True)
class CurrentMerchant:
    """The authenticated merchant context for the current request."""
    id: uuid.UUID
    business_name: str


def get_current_merchant(db: Session = Depends(get_db)) -> CurrentMerchant:
    """
    FastAPI dependency. Every merchant-scoped router depends on this —
    and ONLY this — to determine which merchant's data a request may
    see. It deliberately takes no request-derived input (no query
    params, headers, or body) precisely so nothing the client sends can
    influence which merchant is resolved.
    """
    merchant = db.get(Merchant, uuid.UUID(DEMO_MERCHANT_ID))
    if merchant is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Demo merchant is not seeded. Run `python -m app.seed.seed_database` first.",
        )
    return CurrentMerchant(id=merchant.id, business_name=merchant.business_name)
