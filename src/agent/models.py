"""Structured Pydantic models for agent planning, synthesis, verification, and API output."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RequestStatus = Literal[
    "COMPLETED",
    "PENDING_APPROVAL",
    "REJECTED",
    "INSUFFICIENT_INFO",
    "FAILED",
]


class Citation(BaseModel):
    """Per-claim citation linking an answer claim to a verified source span."""

    claim: str
    source_type: Literal["knowledge", "tool"]
    source_id: str
    quote_span: str


class ToolCallRecord(BaseModel):
    """Audit record of a tool invocation."""

    tool: str
    args: dict[str, Any]
    result_summary: str
    risk: Literal["LOW", "MEDIUM", "HIGH"]
    approved_by: str | None = None


class PlannedToolCall(BaseModel):
    """Single planned tool invocation."""

    tool: str
    args: dict[str, Any] = Field(default_factory=dict)


class PlanOutput(BaseModel):
    """Structured planner output."""

    intent: str = "general"
    steps: list[str] = Field(default_factory=list)
    needs_retrieval: bool = True
    tool_plan: list[PlannedToolCall] = Field(default_factory=list)
    proposed_high_risk_action: PlannedToolCall | None = None


class SynthesisOutput(BaseModel):
    """Structured synthesizer output."""

    summary: str
    answer: str
    citations: list[Citation] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    insufficient_info: bool = False


class JudgeClaimVerdict(BaseModel):
    """LLM-as-judge verdict for a single claim."""

    claim: str
    verdict: Literal["SUPPORTED", "UNSUPPORTED", "CONTRADICTED"]


class JudgeOutput(BaseModel):
    """LLM-as-judge groundedness assessment."""

    verdicts: list[JudgeClaimVerdict] = Field(default_factory=list)
    overall_groundedness: float = Field(default=0.0, ge=0.0, le=1.0)


class AgentResponse(BaseModel):
    """Final validated structured response returned by the agent and API."""

    request_id: str
    status: RequestStatus
    summary: str
    answer: str
    reasoning_steps: list[str] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    tool_calls: list[ToolCallRecord] = Field(default_factory=list)
    actions_proposed: list[dict[str, Any]] = Field(default_factory=list)
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    groundedness_score: float = Field(default=0.0, ge=0.0, le=1.0)
    warnings: list[str] = Field(default_factory=list)
    latency_ms: int = 0
    token_usage: int = 0
    trace_id: str = ""
    approval_id: str | None = None
