"""Errors raised by the framework-free core. app/errors.py turns them into the API error shape.

    raise EchoError("not_found", "No document with id D99.")
    raise EchoError("duplicate", "...", details={"existing_document_id": "D04"})

Codes are the ones in docs/API-CONTRACT.md section 2 (bad_request, not_found, duplicate, ...).
"""
from __future__ import annotations

from typing import Any


class EchoError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details
