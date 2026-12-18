"""Phase 5 security tests: auth, RBAC, rate limiting, payload size limits, security headers."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from src.api.app import create_app
from src.core.config import Settings
from src.knowledge.retriever import HashingEmbedder
from src.llm.client import FakeLLM, ResilientLLMClient


@pytest.fixture()
def hardened_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_env="production",
        sqlite_db_path=tmp_path / "sec_api.db",
        vector_index_dir=tmp_path / "idx",
        rate_limit_requests_per_minute=3,
        max_request_bytes=1024,
    )
    app = create_app(
        settings=settings,
        embedder=HashingEmbedder(),
        llm_client=ResilientLLMClient(primary=FakeLLM()),
    )
    with TestClient(app) as client:
        yield client


@pytest.mark.security
def test_auth_and_rbac_enforcement(hardened_client: TestClient) -> None:
    # Missing key -> 401
    assert hardened_client.get("/v1/auth/whoami").status_code == 401
    # Wrong key -> 401
    assert (
        hardened_client.get("/v1/auth/whoami", headers={"X-API-Key": "wrong-key"}).status_code
        == 401
    )

    # Submitter cannot access approver/admin routes -> 403
    sub = {"X-API-Key": "acme-submitter-dev-key-change-me"}
    assert hardened_client.get("/v1/approvals", headers=sub).status_code == 403
    assert hardened_client.get("/v1/audit", headers=sub).status_code == 403


@pytest.mark.security
def test_security_headers_and_oversized_payload(hardened_client: TestClient) -> None:
    resp = hardened_client.get("/health/live")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.headers["x-frame-options"] == "DENY"
    assert resp.headers["content-security-policy"] == "default-src 'none'"
    assert "x-trace-id" in resp.headers

    # Oversized payload -> 413
    sub = {"X-API-Key": "acme-submitter-dev-key-change-me"}
    huge = {"query": "A" * 2048}
    r_big = hardened_client.post("/v1/requests", headers=sub, json=huge)
    assert r_big.status_code == 413


@pytest.mark.security
def test_rate_limiting_enforced(hardened_client: TestClient) -> None:
    sub = {"X-API-Key": "acme-submitter-dev-key-change-me"}
    for _ in range(3):
        r = hardened_client.get("/v1/auth/whoami", headers=sub)
        assert r.status_code == 200
    r4 = hardened_client.get("/v1/auth/whoami", headers=sub)
    assert r4.status_code == 429
    assert "retry-after" in r4.headers
