from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.modules.webhooks.service import process_razorpay_webhook

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/razorpay")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str | None = Header(default=None),
    x_razorpay_event_id: str | None = Header(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    """
    Receives Razorpay Test Mode webhook events.

    Deliberately has NO merchant-scoped auth dependency: Razorpay
    itself is the caller, and the ONLY trust mechanism is the HMAC
    signature over the exact raw request body, verified against
    RAZORPAY_WEBHOOK_SECRET (never a client-supplied merchant id,
    query parameter, or any other request field -- see
    app/modules/webhooks/service.py for how the merchant is actually
    resolved). The raw body (not a parsed/re-serialized version of it)
    is what gets signature-checked, since Razorpay signs the exact
    bytes it sent.
    """
    raw_body = await request.body()
    return process_razorpay_webhook(
        db,
        raw_body=raw_body,
        signature=x_razorpay_signature,
        webhook_secret=settings.RAZORPAY_WEBHOOK_SECRET,
        header_event_id=x_razorpay_event_id,
    )
