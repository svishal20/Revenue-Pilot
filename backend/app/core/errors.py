"""
Structured error handling.

Every error returned to a client follows the same envelope:

    {"error": {"code": "...", "message": "...", "request_id": "..."}}

Internal details (stack traces, SQL errors, provider errors) are logged
server-side with full context but never sent to the client.
"""
import uuid

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import get_logger, log_with_context

logger = get_logger("revenuepilot.errors")


class AppError(Exception):
    """Base class for domain errors that should map to a clean client response."""

    def __init__(self, code: str, message: str, status_code: int = status.HTTP_400_BAD_REQUEST):
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


class PolicyViolationError(AppError):
    def __init__(self, message: str):
        super().__init__(code="POLICY_VIOLATION", message=message, status_code=status.HTTP_400_BAD_REQUEST)


class RequiresApprovalError(AppError):
    """The action's current policy decision is REQUIRES_REVIEW and no approval was supplied."""

    def __init__(self, message: str):
        super().__init__(code="REQUIRES_APPROVAL", message=message, status_code=status.HTTP_400_BAD_REQUEST)


class InvalidActionStateError(AppError):
    """The action is in a status (e.g. DENIED, CANCELLED, FAILED) that cannot be executed."""

    def __init__(self, message: str):
        super().__init__(code="INVALID_ACTION_STATE", message=message, status_code=status.HTTP_409_CONFLICT)


class WebhookVerificationError(AppError):
    """A webhook's signature did not match -- the payload is never trusted or processed."""

    def __init__(self, message: str = "Webhook signature verification failed"):
        super().__init__(
            code="WEBHOOK_VERIFICATION_FAILED", message=message, status_code=status.HTTP_400_BAD_REQUEST
        )


class InvalidWebhookPayloadError(AppError):
    """A webhook's signature was valid but the payload could not be safely interpreted."""

    def __init__(self, message: str = "Webhook payload is malformed"):
        super().__init__(code="INVALID_WEBHOOK_PAYLOAD", message=message, status_code=status.HTTP_400_BAD_REQUEST)


class NotFoundError(AppError):
    def __init__(self, message: str = "Resource not found"):
        super().__init__(code="NOT_FOUND", message=message, status_code=status.HTTP_404_NOT_FOUND)


class UnauthorizedError(AppError):
    def __init__(self, message: str = "Not authenticated"):
        super().__init__(code="UNAUTHORIZED", message=message, status_code=status.HTTP_401_UNAUTHORIZED)


class ForbiddenError(AppError):
    def __init__(self, message: str = "Not authorized for this resource"):
        super().__init__(code="FORBIDDEN", message=message, status_code=status.HTTP_403_FORBIDDEN)


def _envelope(code: str, message: str, request_id: str) -> dict:
    return {"error": {"code": code, "message": message, "request_id": request_id}}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        request_id = str(uuid.uuid4())
        log_with_context(
            logger, 30, "app_error",
            request_id=request_id, code=exc.code, path=str(request.url.path),
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(exc.code, exc.message, request_id),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(request: Request, exc: RequestValidationError):
        request_id = str(uuid.uuid4())
        log_with_context(
            logger, 30, "validation_error",
            request_id=request_id, path=str(request.url.path), errors=exc.errors(),
        )
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=_envelope("VALIDATION_ERROR", "Request could not be validated.", request_id),
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(request: Request, exc: StarletteHTTPException):
        request_id = str(uuid.uuid4())
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope("HTTP_ERROR", str(exc.detail), request_id),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        request_id = str(uuid.uuid4())
        log_with_context(
            logger, 40, "unhandled_exception",
            request_id=request_id, path=str(request.url.path), error_type=type(exc).__name__,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=_envelope("INTERNAL_ERROR", "An unexpected error occurred.", request_id),
        )
