"""Phase 3 unit tests: strict tool registry, schemas, risk levels, idempotency, timeouts."""

from __future__ import annotations

import socket
import time
from pathlib import Path

import httpx
import pytest
from pydantic import BaseModel, ValidationError
from src.core.config import Settings
from src.db.seed import seed_database
from src.knowledge.retriever import HashingEmbedder, HybridRetriever
from src.tools.builtin import (
    CalculateSLAOutput,
    CreateTicketOutput,
    DraftEmailOutput,
    ExternalStatusOutput,
    IssueRefundOutput,
    LookupCustomerOutput,
    SearchKBOutput,
    SendEmailOutput,
    build_tool_registry,
    compute_sla_credit,
)
from src.tools.registry import ToolExecutionError, ToolRegistry, ToolSpec, TransientToolError


@pytest.fixture()
def tool_registry(tmp_path: Path) -> ToolRegistry:
    db_path = tmp_path / "tools.db"
    seed_database(db_path)
    settings = Settings(sqlite_db_path=db_path, vector_index_dir=tmp_path / "idx")
    retriever = HybridRetriever(
        knowledge_dir=Path("data/knowledge"),
        index_dir=tmp_path / "idx",
        similarity_threshold=0.25,
        embedder=HashingEmbedder(),
    )
    retriever.build_index()
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"zen": "Keep it logically awesome."})
    )
    return build_tool_registry(settings, retriever, http_transport=transport)


@pytest.mark.unit
def test_sla_credit_deterministic_tiers() -> None:
    # Pro 3 hours (180 min) -> 99.58% uptime -> 10% of $299 = $29.90
    pro_3h = compute_sla_credit("Pro", 180.0)
    assert pro_3h.uptime_percent == 99.58
    assert pro_3h.credit_percent == 10
    assert pro_3h.credit_amount_usd == 29.90

    # Starter never gets financial credit
    starter = compute_sla_credit("Starter", 500.0)
    assert starter.credit_percent == 0
    assert starter.credit_amount_usd == 0.0

    # Enterprise < 99.5% -> 30% of $1499 = $449.70
    ent = compute_sla_credit("Enterprise", 300.0)
    assert ent.credit_percent == 30
    assert ent.credit_amount_usd == 449.70


@pytest.mark.unit
def test_all_registered_tools_and_risk_levels(
    tool_registry: ToolRegistry, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _fake_getaddrinfo(*_args: object, **_kwargs: object) -> list[tuple[object, ...]]:
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("140.82.114.6", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", _fake_getaddrinfo)
    assert tool_registry.get("send_email").requires_approval is True
    assert tool_registry.get("issue_refund").requires_approval is True
    assert tool_registry.get("create_ticket").risk_level == "MEDIUM"
    assert tool_registry.get("search_knowledge_base").risk_level == "LOW"

    kb = tool_registry.execute("search_knowledge_base", {"query": "refund double-charged"})
    assert isinstance(kb, SearchKBOutput)
    assert len(kb.chunks) > 0

    cust = tool_registry.execute("lookup_customer_order", {"customer_id": "4821"})
    assert isinstance(cust, LookupCustomerOutput)
    assert cust.found is True
    assert cust.duplicate_charge_detected is True

    sla = tool_registry.execute("calculate_sla_credit", {"plan": "Pro", "downtime_minutes": 180})
    assert isinstance(sla, CalculateSLAOutput)
    assert sla.credit_amount_usd == 29.90

    draft = tool_registry.execute(
        "draft_email",
        {
            "to": "elena@example.com",
            "subject": "Refund",
            "body": "Your duplicate charge qualifies.",
        },
    )
    assert isinstance(draft, DraftEmailOutput)
    assert draft.drafted is True

    ext = tool_registry.execute("fetch_external_status", {"url": "https://api.github.com/zen"})
    assert isinstance(ext, ExternalStatusOutput)
    assert ext.status_code == 200


@pytest.mark.unit
def test_ticket_and_refund_idempotency(tool_registry: ToolRegistry) -> None:
    t1 = tool_registry.execute(
        "create_ticket",
        {
            "title": "Login outage",
            "severity": "P2",
            "description": "Users seeing 502 on /login",
            "idempotency_key": "tkt-key-1",
        },
    )
    t2 = tool_registry.execute(
        "create_ticket",
        {
            "title": "Login outage",
            "severity": "P2",
            "description": "Users seeing 502 on /login",
            "idempotency_key": "tkt-key-1",
        },
    )
    assert isinstance(t1, CreateTicketOutput) and isinstance(t2, CreateTicketOutput)
    assert t1.ticket_id == t2.ticket_id
    assert t1.deduplicated is False
    assert t2.deduplicated is True

    r1 = tool_registry.execute(
        "issue_refund",
        {"order_id": "ORD-4821-01", "amount_usd": 299.0, "idempotency_key": "ref-key-1"},
    )
    r2 = tool_registry.execute(
        "issue_refund",
        {"order_id": "ORD-4821-01", "amount_usd": 299.0, "idempotency_key": "ref-key-1"},
    )
    assert isinstance(r1, IssueRefundOutput) and isinstance(r2, IssueRefundOutput)
    assert r2.deduplicated is True

    eml = tool_registry.execute(
        "send_email",
        {
            "to": "maya.lin@acmecloud.internal",
            "subject": "P2 Alert",
            "body": "Login outage ticket created.",
            "idempotency_key": "eml-key-1",
        },
    )
    assert isinstance(eml, SendEmailOutput)
    assert eml.sent is True


@pytest.mark.unit
def test_tool_validation_unknown_and_timeout(tool_registry: ToolRegistry) -> None:
    with pytest.raises(ToolExecutionError):
        tool_registry.execute("rm_rf_shell", {})

    with pytest.raises(ValidationError):
        tool_registry.execute("lookup_customer_order", {"customer_id": "4821; DROP TABLE orders;"})

    # Custom registry for timeout & retry test
    class _In(BaseModel):
        x: int

    class _Out(BaseModel):
        y: int

    attempts = {"count": 0}

    def _flaky(inp: _In) -> _Out:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise TransientToolError("transient")
        return _Out(y=inp.x + 1)

    def _slow(_inp: _In) -> _Out:
        time.sleep(0.5)
        return _Out(y=0)

    reg = ToolRegistry()
    reg.register(
        ToolSpec(
            name="flaky",
            description="flaky",
            input_model=_In,
            output_model=_Out,
            handler=_flaky,  # type: ignore[arg-type]
            risk_level="LOW",
            is_idempotent=True,
            max_retries=2,
        )
    )
    reg.register(
        ToolSpec(
            name="slow",
            description="slow",
            input_model=_In,
            output_model=_Out,
            handler=_slow,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=0.05,
            is_idempotent=False,
        )
    )
    res = reg.execute("flaky", {"x": 5})
    assert isinstance(res, _Out) and res.y == 6

    with pytest.raises(TransientToolError, match="timed out"):
        reg.execute("slow", {"x": 1})
