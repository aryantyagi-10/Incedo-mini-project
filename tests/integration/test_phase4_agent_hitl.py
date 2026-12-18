"""Phase 4 integration tests: LangGraph 8-node workflow & HITL checkpoint/resume."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from src.agent.graph import OpsAgentService
from src.agent.hitl import ApprovalError, create_approval, decide_approval, get_approval
from src.core.config import Settings
from src.db.database import get_connection
from src.db.seed import seed_database
from src.knowledge.retriever import HashingEmbedder, HybridRetriever
from src.llm.client import FakeLLM, ResilientLLMClient
from src.tools.builtin import build_tool_registry


def _make_agent(tmp_path: Path) -> OpsAgentService:
    db_path = tmp_path / "acme.db"
    seed_database(db_path)
    settings = Settings(
        sqlite_db_path=db_path,
        vector_index_dir=tmp_path / "idx",
        retrieval_similarity_threshold=0.25,
        confidence_threshold=0.70,
    )
    retriever = HybridRetriever(
        knowledge_dir=Path("data/knowledge"),
        index_dir=tmp_path / "idx",
        similarity_threshold=0.25,
        embedder=HashingEmbedder(),
    )
    retriever.build_index()
    registry = build_tool_registry(settings, retriever)
    llm = ResilientLLMClient(primary=FakeLLM())
    return OpsAgentService(settings=settings, retriever=retriever, registry=registry, llm=llm)


@pytest.mark.integration
def test_business_scenarios_refund_sla_and_no_answer(tmp_path: Path) -> None:
    agent = _make_agent(tmp_path)
    try:
        # 1. Customer #4821 double charge
        r1 = agent.run_request(
            "Customer #4821 says they were double-charged. Check their order, "
            "tell me if they qualify for a refund under policy, and draft a reply."
        )
        assert r1.status == "COMPLETED"
        assert any(tc.tool == "lookup_customer_order" for tc in r1.tool_calls)
        assert any(tc.tool == "draft_email" for tc in r1.tool_calls)
        assert len(r1.citations) >= 1

        # 2. Pro 3h downtime SLA
        r2 = agent.run_request(
            "Our API had 3 hours of downtime last month on the Pro plan. "
            "What SLA credit are we liable for?"
        )
        assert r2.status == "COMPLETED"
        assert any(tc.tool == "calculate_sla_credit" for tc in r2.tool_calls)
        assert "29.9" in r2.answer

        # 3. No-answer query -> INSUFFICIENT_INFO
        r3 = agent.run_request("What is the secret quantum recipe for mars colonization?")
        assert r3.status == "INSUFFICIENT_INFO"
    finally:
        agent.close()


@pytest.mark.integration
def test_hitl_interrupt_and_restart_resume_approval(tmp_path: Path) -> None:
    agent1 = _make_agent(tmp_path)
    resp = agent1.run_request(
        "Open a P2 ticket for the login outage and notify the on-call engineer."
    )
    assert resp.status == "PENDING_APPROVAL"
    assert resp.approval_id is not None
    approval = get_approval(agent1.settings.sqlite_db_path, resp.approval_id)
    assert approval is not None and approval.status == "PENDING"
    agent1.close()

    # Simulate process restart: instantiate a brand-new OpsAgentService pointing to same SQLite DBs
    agent2 = _make_agent(tmp_path)
    try:
        decided = decide_approval(
            agent2.settings.sqlite_db_path,
            approval.approval_id,
            decision="APPROVED",
            decided_by="approver-alice",
            reason="Verified P2 outage",
        )
        assert decided.status == "APPROVED"

        # Single-use: second decision must fail
        with pytest.raises(ApprovalError, match="already APPROVED"):
            decide_approval(
                agent2.settings.sqlite_db_path,
                approval.approval_id,
                decision="REJECTED",
                decided_by="approver-bob",
                reason="Too late",
            )

        resumed = agent2.resume_approval(
            thread_id=approval.thread_id,
            decision="APPROVED",
            decided_by="approver-alice",
            reason="Verified P2 outage",
            payload=decided.payload,
        )
        assert resumed.status == "COMPLETED"
        assert any(
            tc.tool == "send_email" and tc.approved_by == "approver-alice"
            for tc in resumed.tool_calls
        )
    finally:
        agent2.close()


@pytest.mark.integration
def test_hitl_reject_requires_reason_and_ttl_expiry(tmp_path: Path) -> None:
    db_path = tmp_path / "hitl.db"
    seed_database(db_path)
    apr = create_approval(
        db_path=db_path,
        request_id="REQ-1",
        thread_id="THR-1",
        action_type="issue_refund",
        payload={"order_id": "ORD-4821-01", "amount_usd": 299.0},
        risk_level="HIGH",
        created_by="submitter",
        ttl_seconds=60,
    )
    with pytest.raises(ApprovalError, match="non-empty reason"):
        decide_approval(
            db_path, apr.approval_id, decision="REJECTED", decided_by="approver", reason=""
        )

    # Force expiry in DB
    past = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE approvals SET expires_at = ? WHERE approval_id = ?", (past, apr.approval_id)
        )

    expired = get_approval(db_path, apr.approval_id)
    assert expired is not None and expired.status == "EXPIRED"
    with pytest.raises(ApprovalError, match="expired"):
        decide_approval(db_path, apr.approval_id, decision="APPROVED", decided_by="approver")
