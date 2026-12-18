"""Phase 5 integration tests: FastAPI endpoints, HITL approval flow, health & metrics."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from src.api.app import create_app
from src.core.config import Settings
from src.knowledge.retriever import HashingEmbedder
from src.llm.client import FakeLLM, ResilientLLMClient


@pytest.fixture()
def api_client(tmp_path: Path) -> TestClient:
    settings = Settings(
        app_env="test",
        sqlite_db_path=tmp_path / "api.db",
        vector_index_dir=tmp_path / "idx",
        retrieval_similarity_threshold=0.25,
        confidence_threshold=0.70,
        rate_limit_requests_per_minute=50,
    )
    app = create_app(
        settings=settings,
        embedder=HashingEmbedder(),
        llm_client=ResilientLLMClient(primary=FakeLLM()),
    )
    with TestClient(app) as client:
        yield client


@pytest.mark.integration
def test_health_and_metrics(api_client: TestClient) -> None:
    live = api_client.get("/health/live")
    assert live.status_code == 200
    assert live.json()["status"] == "ok"

    ready = api_client.get("/health/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["checks"]["database"] is True
    assert ready.json()["checks"]["vector_index"] is True

    metrics = api_client.get("/metrics")
    assert metrics.status_code == 200
    assert "requests_total" in metrics.json()


@pytest.mark.integration
def test_api_submit_and_hitl_approval_flow(api_client: TestClient) -> None:
    sub_headers = {"X-API-Key": "acme-submitter-dev-key-change-me"}
    apr_headers = {"X-API-Key": "acme-approver-dev-key-change-me"}

    who = api_client.get("/v1/auth/whoami", headers=sub_headers)
    assert who.status_code == 200
    assert who.json()["role"] == "submitter"

    # Submit P2 outage -> PENDING_APPROVAL
    resp = api_client.post(
        "/v1/requests",
        headers=sub_headers,
        json={"query": "Open a P2 ticket for the login outage and notify the on-call engineer."},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "PENDING_APPROVAL"
    approval_id = body["approval_id"]
    assert approval_id

    # Approver lists and inspects detail
    pending = api_client.get("/v1/approvals?status=PENDING", headers=apr_headers)
    assert pending.status_code == 200
    assert any(a["approval_id"] == approval_id for a in pending.json())

    detail = api_client.get(f"/v1/approvals/{approval_id}", headers=apr_headers)
    assert detail.status_code == 200

    # Reject without reason -> 400
    bad_rej = api_client.post(
        f"/v1/approvals/{approval_id}/decide",
        headers=apr_headers,
        json={"decision": "REJECTED", "reason": ""},
    )
    assert bad_rej.status_code == 400

    # Approve with edited payload
    approved = api_client.post(
        f"/v1/approvals/{approval_id}/decide",
        headers=apr_headers,
        json={
            "decision": "APPROVED",
            "reason": "Confirmed P2 outage",
            "edited_payload": {
                "to": "marcus.vance@acmecloud.internal",
                "subject": "P2 Login Outage",
                "body": "Please investigate login 502s immediately.",
            },
        },
    )
    assert approved.status_code == 200
    resumed = approved.json()
    assert resumed["status"] == "COMPLETED"
    assert any(
        tc["tool"] == "send_email" and tc["args"]["to"] == "marcus.vance@acmecloud.internal"
        for tc in resumed["tool_calls"]
    )

    # Audit log check
    audit = api_client.get("/v1/audit", headers=apr_headers)
    assert audit.status_code == 200
    assert len(audit.json()) >= 1
