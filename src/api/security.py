"""API security dependencies, RBAC, rate limiting, size limits, and security headers."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, Response, status
from fastapi.security import APIKeyHeader
from starlette.middleware.base import BaseHTTPMiddleware

from src.core.config import Settings
from src.core.security import Role, hash_api_key, verify_api_key

_API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    """Authenticated caller identity (no raw key stored)."""

    role: Role
    key_id: str


class KeyStore:
    """In-memory store of HMAC-SHA256 hashed API keys mapped to roles."""

    def __init__(self, settings: Settings) -> None:
        self._pepper = settings.api_key_pepper
        self._entries: list[tuple[str, Role, str]] = [
            (hash_api_key(settings.submitter_api_key, self._pepper), "submitter", "key-submitter"),
            (hash_api_key(settings.approver_api_key, self._pepper), "approver", "key-approver"),
            (hash_api_key(settings.admin_api_key, self._pepper), "admin", "key-admin"),
        ]

    def authenticate(self, raw_key: str | None) -> AuthenticatedPrincipal | None:
        if not raw_key:
            return None
        for expected_hash, role, key_id in self._entries:
            if verify_api_key(raw_key, expected_hash, self._pepper):
                return AuthenticatedPrincipal(role=role, key_id=key_id)
        return None


class SlidingWindowRateLimiter:
    """Per-key/IP sliding-window rate limiter."""

    def __init__(self, max_requests_per_minute: int) -> None:
        self.limit = max_requests_per_minute
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, bucket: str) -> bool:
        now = time.monotonic()
        window = self._hits[bucket]
        while window and (now - window[0]) > 60.0:
            window.popleft()
        if len(window) >= self.limit:
            return False
        window.append(now)
        return True


def get_principal(
    request: Request,
    api_key: str | None = Depends(_API_KEY_HEADER),
) -> AuthenticatedPrincipal:
    """Authenticate caller via X-API-Key and enforce per-key/IP rate limit."""
    keystore: KeyStore = request.app.state.keystore
    limiter: SlidingWindowRateLimiter = request.app.state.rate_limiter

    principal = keystore.authenticate(api_key)
    if principal is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key.",
        )

    client_ip = request.client.host if request.client else "unknown"
    bucket = f"{principal.key_id}:{client_ip}"
    if not limiter.check(bucket):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": "60"},
        )
    return principal


def require_roles(
    *allowed_roles: Role,
) -> Callable[[AuthenticatedPrincipal], AuthenticatedPrincipal]:
    """Dependency factory enforcing RBAC roles on API endpoints."""

    def _checker(
        principal: AuthenticatedPrincipal = Depends(get_principal),
    ) -> AuthenticatedPrincipal:
        if principal.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{principal.role}' is not permitted for this action.",
            )
        return principal

    return _checker


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach strict security headers to every HTTP response."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'"
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized request payloads before parsing."""

    def __init__(self, app: Callable[..., Awaitable[None]], max_bytes: int) -> None:
        super().__init__(app)
        self.max_bytes = max_bytes

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        content_len = request.headers.get("content-length")
        if content_len and content_len.isdigit() and int(content_len) > self.max_bytes:
            return Response(
                content='{"detail":"Request payload too large."}',
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                media_type="application/json",
            )
        body = await request.body()
        if len(body) > self.max_bytes:
            return Response(
                content='{"detail":"Request payload too large."}',
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                media_type="application/json",
            )
        return await call_next(request)
