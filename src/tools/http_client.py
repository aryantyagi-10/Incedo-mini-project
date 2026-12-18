"""SSRF-protected allowlisted HTTP client for external read-only tool calls."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

import httpx


class SSRFBlockedError(ValueError):
    """Raised when a URL violates scheme, allowlist, or IP safety rules."""


def _is_unsafe_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_external_url(url: str, allowed_domains: set[str]) -> str:
    """Validate URL scheme, allowlisted hostname, and resolved non-private IP addresses."""
    parsed = urlparse(url.strip())
    if parsed.scheme != "https":
        raise SSRFBlockedError("Only HTTPS URLs are permitted.")
    hostname = (parsed.hostname or "").lower()
    if not hostname:
        raise SSRFBlockedError("URL missing hostname.")
    if hostname not in allowed_domains:
        raise SSRFBlockedError(f"Domain '{hostname}' is not in HTTP_TOOL_ALLOWLIST.")

    # Reject literal private/link-local/loopback IPs immediately
    ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address | None = None
    try:
        ip_obj = ipaddress.ip_address(hostname)
    except ValueError:
        ip_obj = None
    if ip_obj is not None and _is_unsafe_ip(hostname):
        raise SSRFBlockedError(f"Direct IP '{hostname}' is blocked by SSRF policy.")

    # Resolve DNS and check every returned IP
    try:
        addr_infos = socket.getaddrinfo(hostname, parsed.port or 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SSRFBlockedError(f"DNS resolution failed for '{hostname}': {exc}") from exc

    for info in addr_infos:
        resolved_ip = str(info[4][0])
        if _is_unsafe_ip(resolved_ip):
            raise SSRFBlockedError(f"Resolved IP '{resolved_ip}' is blocked by SSRF policy.")

    return url


def safe_http_get(
    url: str,
    allowed_domains: set[str],
    timeout_seconds: float = 5.0,
    transport: httpx.BaseTransport | None = None,
) -> tuple[int, str]:
    """Perform an SSRF-checked HTTPS GET with redirects disabled."""
    checked_url = validate_external_url(url, allowed_domains)
    with httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=False,
        transport=transport,
    ) as client:
        resp = client.get(checked_url, headers={"Accept": "application/json, text/plain"})
        if 300 <= resp.status_code < 400:
            raise SSRFBlockedError("HTTP redirects are blocked by SSRF policy.")
        resp.raise_for_status()
        return resp.status_code, resp.text[:4000]
