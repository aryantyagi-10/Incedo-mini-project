"""Phase 4 unit tests: hallucination controls (citation, numeric, judge, threshold)."""

from __future__ import annotations

import json

import pytest
from src.agent.models import Citation, SynthesisOutput
from src.agent.verification import (
    evaluate_verification,
    verify_citations,
    verify_numeric_consistency,
)
from src.llm.client import FakeLLM, ResilientLLMClient


@pytest.mark.unit
def test_citation_verifier_catches_fabricated_source_and_quote() -> None:
    sources = {
        "refund_policy.md#chunk-1": (
            "Duplicate charges qualify for a 100% full refund within 90 days."
        )
    }
    cits = [
        Citation(
            claim="100% refund",
            source_type="knowledge",
            source_id="refund_policy.md#chunk-1",
            quote_span="100% full refund within 90 days",
        ),
        Citation(
            claim="Fake source",
            source_type="knowledge",
            source_id="nonexistent.md#chunk-0",
            quote_span="anything",
        ),
        Citation(
            claim="Fake quote",
            source_type="knowledge",
            source_id="refund_policy.md#chunk-1",
            quote_span="500% bonus refund",
        ),
    ]
    valid, warnings = verify_citations(cits, sources)
    assert len(valid) == 1
    assert len(warnings) == 2
    assert "nonexistent.md#chunk-0" in warnings[0]


@pytest.mark.unit
def test_numeric_consistency_catches_hallucinated_numbers() -> None:
    sources = {"tool:calculate_sla_credit": '{"credit_amount_usd": 29.9, "credit_percent": 10}'}
    assert verify_numeric_consistency("You get a 10% credit of $29.90.", sources) == []
    warnings = verify_numeric_consistency("You get a 75% credit of $999.00.", sources)
    assert len(warnings) == 1
    assert "75" in warnings[0] and "999" in warnings[0]


@pytest.mark.unit
def test_deterministic_checks_override_optimistic_judge() -> None:
    sources = {"doc.md#chunk-0": "Pro plan costs $299 per month."}
    synth = SynthesisOutput(
        summary="Pro costs $999",
        answer="Pro plan costs $999 per month.",
        citations=[
            Citation(
                claim="costs $999",
                source_type="knowledge",
                source_id="doc.md#chunk-0",
                quote_span="costs $999",
            )
        ],
        confidence=0.95,
        insufficient_info=False,
    )
    # Judge falsely claims SUPPORTED with 0.99, but deterministic checks must win
    optimistic_judge = FakeLLM(
        custom_handler=lambda _s, _u: json.dumps(
            {
                "verdicts": [{"claim": "costs $999", "verdict": "SUPPORTED"}],
                "overall_groundedness": 0.99,
            }
        )
    )
    res, _ = evaluate_verification(
        synth, sources, ResilientLLMClient(primary=optimistic_judge), confidence_threshold=0.70
    )
    assert res.passed is False
    assert res.groundedness_score <= 0.45
    assert len(res.warnings) >= 1
