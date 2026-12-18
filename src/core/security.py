"""Core security utilities: PII redaction and constant-time API key hashing."""

from __future__ import annotations

import hashlib
import hmac
import re
from typing import Literal

Role = Literal["submitter", "approver", "admin"]

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?<!\d)(?:\+?1[-.\s]?)?\(?\d{3}\)?[-.\s]\d{3}[-.\s]\d{4}(?!\d)")
_CARD_RE = re.compile(r"\b(?:\d[ -]*?){13,19}\b")
_SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
_BEARER_RE = re.compile(r"(?i)(bearer\s+)[A-Za-z0-9\-._~+/]+=*")


def redact_pii(text: str) -> str:
    """Redact common PII and secrets (emails, phones, cards, SSNs, bearer tokens)."""
    if not text:
        return text
    redacted = _EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    redacted = _SSN_RE.sub("[REDACTED_SSN]", redacted)
    redacted = _PHONE_RE.sub("[REDACTED_PHONE]", redacted)
    redacted = _CARD_RE.sub("[REDACTED_CARD]", redacted)
    redacted = _BEARER_RE.sub(r"\1[REDACTED_TOKEN]", redacted)
    return redacted


def hash_api_key(raw_key: str, pepper: str) -> str:
    """Compute an HMAC-SHA256 hex digest for an API key using the configured pepper."""
    return hmac.new(
        key=pepper.encode("utf-8"),
        msg=raw_key.encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()


def verify_api_key(raw_key: str, expected_hash: str, pepper: str) -> bool:
    """Verify an API key against a stored HMAC-SHA256 digest in constant time."""
    if not raw_key or not expected_hash:
        return False
    candidate_hash = hash_api_key(raw_key, pepper)
    return hmac.compare_digest(candidate_hash, expected_hash)
