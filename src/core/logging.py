"""Structured JSON logging with trace ID propagation and automatic PII redaction."""

from __future__ import annotations

import contextvars
import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from src.core.security import redact_pii

_TRACE_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="-")


def set_trace_id(trace_id: str) -> contextvars.Token[str]:
    """Bind a trace_id to the current async/thread context."""
    return _TRACE_ID_CTX.set(trace_id)


def reset_trace_id(token: contextvars.Token[str]) -> None:
    """Reset the context trace_id using its token."""
    _TRACE_ID_CTX.reset(token)


def get_trace_id() -> str:
    """Return the active trace_id or '-' if unset."""
    return _TRACE_ID_CTX.get()


class JsonRedactingFormatter(logging.Formatter):
    """Format log records as single-line JSON with PII redaction."""

    def format(self, record: logging.LogRecord) -> str:
        message = redact_pii(record.getMessage())
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "trace_id": getattr(record, "trace_id", get_trace_id()),
            "message": message,
        }
        if record.exc_info and record.exc_info[1] is not None:
            payload["error_type"] = type(record.exc_info[1]).__name__
            payload["error"] = redact_pii(str(record.exc_info[1]))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    """Configure root logger with JSON redacting stdout handler."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonRedactingFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)


def get_logger(name: str) -> logging.Logger:
    """Return a module logger."""
    return logging.getLogger(name)
