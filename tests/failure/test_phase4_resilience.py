"""Phase 4 failure & resilience tests: circuit breaker, failover, malformed JSON repair, DLQ."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from src.agent.graph import OpsAgentService, _parse_with_repair
from src.agent.models import PlanOutput
from src.core.config import Settings
from src.db.database import get_connection
from src.db.seed import seed_database
from src.knowledge.retriever import HashingEmbedder, HybridRetriever
from src.llm.client import (
    CircuitBreaker,
    CircuitOpenError,
    FakeLLM,
    ResilientLLMClient,
    TransientLLMError,
)
from src.tools.builtin import build_tool_registry


@pytest.mark.failure
def test_circuit_breaker_opens_and_recovers() -> None:
    cb = CircuitBreaker(failure_threshold=2, recovery_seconds=0.05)
    assert cb.allow_request() is True
    cb.record_failure()
    cb.record_failure()
    assert cb.is_open is True
    assert cb.allow_request() is False


@pytest.mark.failure
def test_llm_failover_from_failing_primary_to_fallback() -> None:
    failing_primary = FakeLLM(fail_times=10)
    healthy_fallback = FakeLLM()
    client = ResilientLLMClient(primary=failing_primary, fallback=healthy_fallback)

    resp = client.generate_json("You are a planner", "Check Pro SLA")
    assert resp.provider == "fake"
    assert healthy_fallback.calls == 1

    # Exhaust primary circuit breaker
    client.primary_cb.record_failure()
    client.primary_cb.record_failure()
    client.primary_cb.record_failure()
    assert client.primary_cb.is_open is True

    no_fb = ResilientLLMClient(primary=failing_primary, fallback=None)
    no_fb.primary_cb = client.primary_cb
    with pytest.raises(CircuitOpenError):
        no_fb.generate_json("planner", "hello")


@pytest.mark.failure
def test_malformed_json_triggers_one_repair_then_failsafe() -> None:
    # First call succeeds on repair
    repair_llm = ResilientLLMClient(
        primary=FakeLLM(
            custom_handler=lambda _s, _u: json.dumps(
                {"intent": "repaired", "steps": ["s1"], "needs_retrieval": True, "tool_plan": []}
            )
        )
    )
    parsed, tokens = _parse_with_repair(repair_llm, "{not valid json", PlanOutput, 0)
    assert isinstance(parsed, PlanOutput)
    assert parsed.intent == "repaired"
    assert tokens > 0

    # Repair also returns garbage -> fail safe None
    bad_llm = ResilientLLMClient(primary=FakeLLM(custom_handler=lambda _s, _u: "still broken"))
    failed, _ = _parse_with_repair(bad_llm, "{not valid json", PlanOutput, 0)
    assert failed is None


@pytest.mark.failure
def test_dead_letter_recorded_on_unhandled_failure(tmp_path: Path) -> None:
    db_path = tmp_path / "dlq.db"
    seed_database(db_path)
    settings = Settings(sqlite_db_path=db_path, vector_index_dir=tmp_path / "idx")
    retriever = HybridRetriever(
        knowledge_dir=Path("data/knowledge"),
        index_dir=tmp_path / "idx",
        embedder=HashingEmbedder(),
    )
    retriever.build_index()
    registry = build_tool_registry(settings, retriever)

    def _boom(_s: str, _u: str) -> str:
        raise TransientLLMError("hard crash")

    llm = ResilientLLMClient(primary=FakeLLM(custom_handler=_boom))
    agent = OpsAgentService(settings=settings, retriever=retriever, registry=registry, llm=llm)
    try:
        resp = agent.run_request("Check customer #4821")
        assert resp.status == "FAILED"
        with get_connection(db_path) as conn:
            dlq = conn.execute("SELECT * FROM dead_letters").fetchall()
        assert len(dlq) == 1
    finally:
        agent.close()
