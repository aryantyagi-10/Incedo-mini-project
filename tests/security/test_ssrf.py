"""Phase 3 security tests: SSRF protection on external HTTP tool."""

from __future__ import annotations

import socket

import httpx
import pytest
from src.tools.http_client import SSRFBlockedError, safe_http_get, validate_external_url


@pytest.mark.security
def test_ssrf_blocks_non_https_and_unlisted_domains() -> None:
    allowed = {"api.github.com"}
    with pytest.raises(SSRFBlockedError, match="Only HTTPS"):
        validate_external_url("http://api.github.com/zen", allowed)

    with pytest.raises(SSRFBlockedError, match="not in HTTP_TOOL_ALLOWLIST"):
        validate_external_url("https://evil.example.com/steal", allowed)


@pytest.mark.security
def test_ssrf_blocks_private_and_metadata_ips(monkeypatch: pytest.MonkeyPatch) -> None:
    allowed = {"169.254.169.254", "127.0.0.1", "api.github.com"}

    with pytest.raises(SSRFBlockedError, match="Direct IP"):
        validate_external_url("https://169.254.169.254/latest/meta-data/", allowed)

    with pytest.raises(SSRFBlockedError, match="Direct IP"):
        validate_external_url("https://127.0.0.1/admin", allowed)

    # Simulate DNS rebinding returning a private IP for an allowlisted domain
    def _fake_getaddrinfo(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    with pytest.raises(SSRFBlockedError, match="Resolved IP"):
        validate_external_url("https://api.github.com/zen", allowed)


@pytest.mark.security
def test_ssrf_blocks_redirects(monkeypatch: pytest.MonkeyPatch) -> None:
    def _fake_getaddrinfo(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.114.6", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    transport = httpx.MockTransport(
        lambda request: httpx.Response(302, headers={"Location": "http://169.254.169.254/"})
    )
    with pytest.raises(SSRFBlockedError, match="redirects"):
        safe_http_get("https://api.github.com/zen", {"api.github.com"}, transport=transport)
