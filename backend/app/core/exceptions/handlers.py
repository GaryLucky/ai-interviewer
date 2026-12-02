"""Translates exceptions into the shared JSON error envelope."""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import AppError

__all__ = ["register_exception_handlers"]

logger = logging.getLogger(__name__)


def _envelope(request: Request, code: str, message: str, details: dict | None = None) -> dict:
    body: dict = {
        "error": {
            "code": code,
            "message": message,
            "request_id": getattr(request.state, "request_id", None),
        }
    }
    if details:
        body["error"]["details"] = details
    return body


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        # 4xx are expected outcomes of user behaviour, not incidents.
        level = logging.WARNING if exc.status_code < 500 else logging.ERROR
        logger.log(level, "%s: %s", exc.code, exc.message, extra={"request_id": _rid(request)})
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(request, exc.code, exc.message, exc.details),
        )

    @app.exception_handler(RequestValidationError)
    async def _handle_validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        # FastAPI's default body is a bare list; wrap it so clients only ever
        # parse one error shape.
        return JSONResponse(
            status_code=422,
            content=_envelope(
                request,
                "validation_error",
                "请求参数不合法。",
                {"errors": jsonable_encoder(exc.errors(), custom_encoder={Exception: str})},
            ),
        )

    @app.exception_handler(Exception)
    async def _handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error", extra={"request_id": _rid(request)})
        return JSONResponse(
            status_code=500,
            content=_envelope(request, "internal_error", "服务器内部错误。"),
        )


def _rid(request: Request) -> str | None:
    return getattr(request.state, "request_id", None)
