"""Phase 1 unit tests: config, PII redaction, key hashing, JSON logging, secret scanner."""

from __future__ import annotations

import json
import logging
from io import StringIO

import pytest
from scripts.check_secrets import scan_repo
from src.core.config import Settings
from src.core.logging import JsonRedactingFormatter, reset_trace_id, set_trace_id
from src.core.security import hash_api_key, redact_pii, verify_api_key


@pytest.mark.unit
def test_settings_defaults_and_lists() -> None:
    settings = Settings(_env_file=None)
    assert settings.llm_provider == "fake"
    assert "http://localhost:8501" in settings.cors_origin_list
    assert "api.github.com" in settings.allowed_http_domains


@pytest.mark.unit
def test_settings_invalid_log_level() -> None:
    with pytest.raises(ValueError, match="Unsupported LOG_LEVEL"):
        Settings(log_level="VERBOSE")


@pytest.mark.unit
def test_pii_redaction() -> None:
    raw = "Contact jane.doe@acme.com or 555-123-4567, SSN 123-45-6789, Bearer abc.def.ghi"
    redacted = redact_pii(raw)
    assert "jane.doe@acme.com" not in redacted
    assert "555-123-4567" not in redacted
    assert "123-45-6789" not in redacted
    assert "abc.def.ghi" not in redacted
    assert "[REDACTED_EMAIL]" in redacted
    assert "[REDACTED_PHONE]" in redacted
    assert "[REDACTED_SSN]" in redacted
    assert "[REDACTED_TOKEN]" in redacted


@pytest.mark.unit
def test_api_key_hashing_and_verification() -> None:
    pepper = "test-pepper"
    digest = hash_api_key("secret-key-123", pepper)
    assert digest != "secret-key-123"
    assert verify_api_key("secret-key-123", digest, pepper) is True
    assert verify_api_key("wrong-key", digest, pepper) is False
    assert verify_api_key("", digest, pepper) is False


@pytest.mark.unit
def test_json_logging_includes_trace_id_and_redacts_pii() -> None:
    formatter = JsonRedactingFormatter()
    token = set_trace_id("trace-xyz-999")
    try:
        record = logging.LogRecord(
            name="test.logger",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="User alice@example.com logged in",
            args=(),
            exc_info=None,
        )
        formatted = formatter.format(record)
    finally:
        reset_trace_id(token)

    data = json.loads(formatted)
    assert data["trace_id"] == "trace-xyz-999"
    assert data["level"] == "INFO"
    assert "alice@example.com" not in data["message"]
    assert "[REDACTED_EMAIL]" in data["message"]
    _ = StringIO()  # keep import clean if needed


@pytest.mark.unit
def test_secret_scanner_clean_on_repo() -> None:
    findings = scan_repo()
    assert findings == []
