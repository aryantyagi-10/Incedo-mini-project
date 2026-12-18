"""Strict tool registry with Pydantic schemas, risk tiers, timeouts, and retries."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FuturesTimeoutError
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel
from tenacity import Retrying, retry_if_exception_type, stop_after_attempt, wait_exponential_jitter

RiskLevel = Literal["LOW", "MEDIUM", "HIGH"]


class ToolExecutionError(RuntimeError):
    """Raised when a tool fails validation, times out, or errors during execution."""


class TransientToolError(ToolExecutionError):
    """Retryable transient tool error (only retried for idempotent tools)."""


@dataclass(frozen=True)
class ToolSpec:
    """Registered tool metadata and execution policy."""

    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    handler: Callable[[BaseModel], BaseModel]
    risk_level: RiskLevel
    timeout_seconds: float = 10.0
    is_idempotent: bool = True
    max_retries: int = 2

    @property
    def requires_approval(self) -> bool:
        """HIGH-risk tools ALWAYS require human approval (enforced in code)."""
        return self.risk_level == "HIGH"


class ToolRegistry:
    """Allow-listed registry of schema-validated tools."""

    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool '{spec.name}' is already registered.")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        if name not in self._tools:
            raise ToolExecutionError(f"Unknown or non-allowlisted tool: '{name}'")
        return self._tools[name]

    def list_tools(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def execute(self, name: str, raw_args: dict[str, Any]) -> BaseModel:
        """Validate args, enforce timeout & idempotent retries, and validate output."""
        spec = self.get(name)
        validated_input = spec.input_model.model_validate(raw_args)

        def _run_once() -> BaseModel:
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(spec.handler, validated_input)
                try:
                    raw_out = future.result(timeout=spec.timeout_seconds)
                except FuturesTimeoutError as exc:
                    raise TransientToolError(
                        f"Tool '{name}' timed out after {spec.timeout_seconds}s"
                    ) from exc
            return spec.output_model.model_validate(raw_out)

        attempts = (spec.max_retries + 1) if spec.is_idempotent else 1
        retrying = Retrying(
            stop=stop_after_attempt(attempts),
            wait=wait_exponential_jitter(initial=0.1, max=1.0),
            retry=retry_if_exception_type(TransientToolError),
            reraise=True,
        )
        return retrying(_run_once)
