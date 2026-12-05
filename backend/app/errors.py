"""B1 · One error shape for every failure (docs/API-CONTRACT.md section 2):

    {"error": {"code": "...", "message": "...", "retry_after_s": null}}

Codes: bad_request 400, unauthorized 401, not_found 404, duplicate 409, too_large 413,
unsupported_type 415, no_text 422, rate_limited 429, provider_busy 503, internal 500.
Internal errors never leak stack traces, keys or document text; the details go to the server log.

Status: built.
"""
from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

log = logging.getLogger("echo.api")

STATUS = {
    "bad_request": 400, "unauthorized": 401, "not_found": 404, "duplicate": 409, "too_large": 413,
    "unsupported_type": 415, "no_text": 422, "rate_limited": 429, "provider_busy": 503, "internal": 500,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, *, retry_after_s: int | None = None,
                 details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code if code in STATUS else "internal"
        self.status = STATUS[self.code]
        self.message = message
        self.retry_after_s = retry_after_s
        self.details = details


def error_response(code: str, message: str, status: int, retry_after_s: int | None = None,
                   details: dict[str, Any] | None = None) -> JSONResponse:
    body: dict[str, Any] = {"code": code, "message": message, "retry_after_s": retry_after_s}
    if details:
        body["details"] = details
    headers = {"Retry-After": str(retry_after_s)} if retry_after_s else None
    return JSONResponse({"error": body}, status_code=status, headers=headers)


def _validation_message(exc: RequestValidationError) -> str:
    errors = exc.errors()
    if not errors:
        return "Invalid request."
    first = errors[0]
    where = ".".join(str(p) for p in first.get("loc", ()) if p not in ("body", "query", "path", "header"))
    return f"{where}: {first.get('msg', 'invalid value')}" if where else str(first.get("msg", "Invalid request."))


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return error_response(exc.code, exc.message, exc.status, exc.retry_after_s, exc.details)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response("bad_request", _validation_message(exc), 400)

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            return error_response("not_found", "Not found.", 404)
        if exc.status_code == 405:
            return error_response("bad_request", "This method is not allowed here.", 405)
        code = {401: "unauthorized", 413: "too_large", 429: "rate_limited"}.get(exc.status_code, "bad_request")
        return error_response(code, str(exc.detail), exc.status_code)

    from core.errors import EchoError
    from core.llm import BadModelOutput, ProviderBusy, ProviderRejected
    from core.parse import ParseError

    @app.exception_handler(EchoError)
    async def _echo(_: Request, exc: EchoError) -> JSONResponse:
        code = exc.code if exc.code in STATUS else "internal"
        return error_response(code, exc.message, STATUS[code], details=exc.details)

    @app.exception_handler(ParseError)
    async def _parse(_: Request, exc: ParseError) -> JSONResponse:
        return error_response(exc.code, exc.message, STATUS.get(exc.code, 400))

    @app.exception_handler(ProviderBusy)
    async def _busy(_: Request, exc: ProviderBusy) -> JSONResponse:
        return error_response("provider_busy", str(exc), 503, exc.retry_after_s)

    @app.exception_handler(ProviderRejected)
    async def _rejected(_: Request, exc: ProviderRejected) -> JSONResponse:
        log.error("AI provider rejected a request: %s", exc)
        return error_response("provider_busy", "The AI provider refused the request. The team needs to check "
                              "its Adaption key, model or credits.", 503)

    @app.exception_handler(BadModelOutput)
    async def _bad_output(_: Request, exc: BadModelOutput) -> JSONResponse:
        log.error("unusable model output: %s", exc)
        return error_response("internal", "The AI reply could not be used. Please try again.", 500)

    @app.exception_handler(Exception)
    async def _crash(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return error_response("internal", "Something went wrong on the server. Please try again.", 500)
