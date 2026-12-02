"""Domain exceptions.

Services raise these; :mod:`app.core.exceptions.handlers` turns them into a
consistent JSON error body::

    {"error": {"code": "...", "message": "...", "request_id": "..."}}

Keeping HTTP concerns out of the service layer means the interview state
machine stays unit-testable without a client.
"""

from __future__ import annotations

from typing import Any

__all__ = [
    "AppError",
    "ConflictError",
    "InvalidRequestError",
    "NotAvailableError",
    "NotFoundError",
    "UpstreamError",
]


class AppError(Exception):
    """Base class for expected, client-facing failures."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code
        self.details = details or {}


class InvalidRequestError(AppError):
    """The request is well-formed but violates a domain rule."""

    status_code = 400
    code = "invalid_request"


class NotFoundError(AppError):
    """The referenced resource does not exist (or its session expired)."""

    status_code = 404
    code = "not_found"


class ConflictError(AppError):
    """The request is valid but the resource is in the wrong state."""

    status_code = 409
    code = "conflict"


class NotAvailableError(AppError):
    """The capability is not configured on this deployment."""

    status_code = 501
    code = "not_available"


class UpstreamError(AppError):
    """An upstream dependency (LLM, STT) failed. Safe to retry."""

    status_code = 502
    code = "upstream_error"
