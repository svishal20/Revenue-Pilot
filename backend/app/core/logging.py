"""
Structured logging setup.

Emits one JSON object per log line so it's easy to pipe into any log
aggregator. Fields that could ever contain secrets (api keys, payment
credentials) are never accepted as log fields by convention — callers
pass structured context (request_id, merchant_id, tool_name, etc.),
never raw settings objects or headers.
"""
import logging
import sys
from datetime import datetime, timezone
from typing import Any

# Field names that must never appear in a log record's extra context.
# This is a defensive backstop, not the only control — callers should
# simply never pass secrets in, but if one slips through, redact it.
_REDACTED_KEYS = {
    "razorpay_key_secret",
    "razorpay_webhook_secret",
    "ai_api_key",
    "jwt_secret",
    "password",
    "password_hash",
    "authorization",
}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        import json

        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        extra = getattr(record, "context", None)
        if isinstance(extra, dict):
            for key, value in extra.items():
                if key.lower() in _REDACTED_KEYS:
                    payload[key] = "[REDACTED]"
                else:
                    payload[key] = value
        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: int = logging.INFO) -> None:
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def log_with_context(logger: logging.Logger, level: int, message: str, **context: Any) -> None:
    """Helper so call sites pass structured fields instead of building strings."""
    logger.log(level, message, extra={"context": context})
