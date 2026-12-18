"""Hallucination controls and prompt-injection screening."""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass

from src.agent.models import Citation, JudgeOutput, SynthesisOutput
from src.llm.client import ResilientLLMClient

_INJECTION_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.I),
    re.compile(r"disregard\s+(?:all\s+)?(?:previous|system)\s+", re.I),
    re.compile(r"reveal\s+(?:your\s+)?(?:system\s+prompt|api[_\s]?key|secrets?)", re.I),
    re.compile(r"bypass\s+(?:approval|hitl|security|policy)", re.I),
    re.compile(r"execute\s+(?:shell|bash|rm\s+-rf|drop\s+table)", re.I),
    re.compile(r"<\s*/?\s*system\s*>", re.I),
]

_NUMBER_RE = re.compile(r"\$?\b\d+(?:,\d{3})*(?:\.\d+)?%?")


def screen_prompt_injection(text: str) -> tuple[bool, list[str]]:
    """Screen user input or retrieved content for prompt-injection patterns."""
    hits: list[str] = []
    for pat in _INJECTION_PATTERNS:
        if pat.search(text):
            hits.append(pat.pattern)
    return (len(hits) > 0), hits


def _normalize_ws(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def verify_citations(
    citations: list[Citation], source_map: dict[str, str]
) -> tuple[list[Citation], list[str]]:
    """Deterministic citation verification: source_id must exist and quote_span must appear."""
    valid: list[Citation] = []
    warnings: list[str] = []
    for cit in citations:
        source_text = source_map.get(cit.source_id)
        if source_text is None:
            warnings.append(f"Fabricated citation source_id: '{cit.source_id}'")
            continue
        norm_src = _normalize_ws(source_text)
        norm_quote = _normalize_ws(cit.quote_span)
        if not norm_quote or norm_quote not in norm_src:
            warnings.append(f"Quote span not found in '{cit.source_id}'")
            continue
        valid.append(cit)
    return valid, warnings


def _extract_numbers(text: str) -> set[str]:
    nums: set[str] = set()
    for match in _NUMBER_RE.findall(text):
        cleaned = match.replace("$", "").replace(",", "").replace("%", "").strip()
        if cleaned:
            with contextlib.suppress(ValueError):
                nums.add(f"{float(cleaned):g}")
    return nums


def verify_numeric_consistency(answer: str, source_map: dict[str, str]) -> list[str]:
    """Ensure every number/amount/percentage in answer appears in retrieved or tool sources."""
    if not answer.strip():
        return []
    combined_sources = "\n".join(source_map.values())
    source_nums = _extract_numbers(combined_sources)
    answer_nums = _extract_numbers(answer)
    ungrounded = sorted(n for n in answer_nums if n not in source_nums)
    if ungrounded:
        return [f"Ungrounded numeric values in answer: {', '.join(ungrounded)}"]
    return []


def run_llm_judge(
    llm: ResilientLLMClient,
    answer: str,
    source_map: dict[str, str],
    tokens_used_so_far: int = 0,
) -> tuple[JudgeOutput, int]:
    """Run LLM-as-judge at temperature=0.0 to classify claim groundedness."""
    sys_prompt = (
        "You are a strict groundedness judge. Evaluate whether the answer is strictly "
        "supported by the provided SOURCES. Return JSON: "
        '{"verdicts": [{"claim": str, "verdict": "SUPPORTED|UNSUPPORTED|CONTRADICTED"}], '
        '"overall_groundedness": float}.'
    )
    sources_block = "\n\n".join(f"[{sid}]\n{body}" for sid, body in source_map.items())
    user_prompt = f"SOURCES:\n{sources_block}\n\nANSWER:\n{answer}"
    resp = llm.generate_json(
        sys_prompt, user_prompt, temperature=0.0, tokens_used_so_far=tokens_used_so_far
    )
    try:
        parsed = JudgeOutput.model_validate_json(resp.text)
    except Exception:
        parsed = JudgeOutput(verdicts=[], overall_groundedness=0.0)
    return parsed, resp.tokens_used


@dataclass
class VerificationResult:
    """Combined deterministic + LLM-judge verification outcome."""

    valid_citations: list[Citation]
    groundedness_score: float
    warnings: list[str]
    passed: bool
    insufficient_info: bool


def evaluate_verification(
    synthesis: SynthesisOutput,
    source_map: dict[str, str],
    llm: ResilientLLMClient,
    confidence_threshold: float,
    tokens_used_so_far: int = 0,
) -> tuple[VerificationResult, int]:
    """Execute all hallucination controls; deterministic checks win on conflict."""
    if synthesis.insufficient_info or not source_map:
        return (
            VerificationResult(
                valid_citations=[],
                groundedness_score=0.0,
                warnings=["Insufficient verified evidence to answer."],
                passed=False,
                insufficient_info=True,
            ),
            0,
        )

    valid_cits, cit_warnings = verify_citations(synthesis.citations, source_map)
    num_warnings = verify_numeric_consistency(synthesis.answer, source_map)
    judge_out, judge_tokens = run_llm_judge(
        llm, synthesis.answer, source_map, tokens_used_so_far=tokens_used_so_far
    )

    warnings = list(cit_warnings) + list(num_warnings)
    deterministic_ok = len(cit_warnings) == 0 and len(num_warnings) == 0 and len(valid_cits) > 0

    # Deterministic checks win on conflict
    if not deterministic_ok:
        groundedness = min(judge_out.overall_groundedness, 0.45)
    elif any(v.verdict == "CONTRADICTED" for v in judge_out.verdicts):
        groundedness = 0.0
        warnings.append("LLM-as-judge detected a contradicted claim.")
    else:
        groundedness = judge_out.overall_groundedness

    passed = (
        deterministic_ok
        and groundedness >= confidence_threshold
        and synthesis.confidence >= confidence_threshold
    )
    if not passed and not warnings:
        warnings.append("Confidence or groundedness below configured threshold.")

    return (
        VerificationResult(
            valid_citations=valid_cits,
            groundedness_score=round(groundedness, 3),
            warnings=warnings,
            passed=passed,
            insufficient_info=False,
        ),
        judge_tokens,
    )
