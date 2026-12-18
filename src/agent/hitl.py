"""SQLite-backed HITL approval queue, audit log, and dead-letter persistence."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel

from src.core.security import redact_pii
from src.db.database import get_connection

ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "EXPIRED"]


class ApprovalRecord(BaseModel):
    """Persisted HITL approval item."""

    approval_id: str
    request_id: str
    thread_id: str
    action_type: str
    payload: dict[str, Any]
    status: ApprovalStatus
    risk_level: str
    created_by: str
    decided_by: str | None = None
    decision_reason: str | None = None
    created_at: str
    expires_at: str
    decided_at: str | None = None


class ApprovalError(ValueError):
    """Raised on invalid approval state transitions (expired, already decided, missing reason)."""


def create_approval(
    db_path: Path,
    request_id: str,
    thread_id: str,
    action_type: str,
    payload: dict[str, Any],
    risk_level: str,
    created_by: str,
    ttl_seconds: int = 3600,
) -> ApprovalRecord:
    """Create a pending single-use, TTL-bound approval record."""
    now = datetime.now(UTC)
    expires = now + timedelta(seconds=ttl_seconds)
    approval_id = f"APR-{uuid.uuid4().hex[:10].upper()}"
    payload_str = json.dumps(payload)
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO approvals (
                approval_id, request_id, thread_id, action_type, payload_json,
                status, risk_level, created_by, created_at, expires_at
            )
            VALUES (?, ?, ?, ?, ?, 'PENDING', ?, ?, ?, ?)
            """,
            (
                approval_id,
                request_id,
                thread_id,
                action_type,
                payload_str,
                risk_level,
                created_by,
                now.isoformat(),
                expires.isoformat(),
            ),
        )
    return ApprovalRecord(
        approval_id=approval_id,
        request_id=request_id,
        thread_id=thread_id,
        action_type=action_type,
        payload=payload,
        status="PENDING",
        risk_level=risk_level,
        created_by=created_by,
        created_at=now.isoformat(),
        expires_at=expires.isoformat(),
    )


def _row_to_approval(row: Any) -> ApprovalRecord:
    return ApprovalRecord(
        approval_id=str(row["approval_id"]),
        request_id=str(row["request_id"]),
        thread_id=str(row["thread_id"]),
        action_type=str(row["action_type"]),
        payload=json.loads(str(row["payload_json"])),
        status=row["status"],
        risk_level=str(row["risk_level"]),
        created_by=str(row["created_by"]),
        decided_by=row["decided_by"],
        decision_reason=row["decision_reason"],
        created_at=str(row["created_at"]),
        expires_at=str(row["expires_at"]),
        decided_at=row["decided_at"],
    )


def get_approval(db_path: Path, approval_id: str) -> ApprovalRecord | None:
    """Fetch a single approval record by ID, marking EXPIRED if TTL elapsed."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
        ).fetchone()
        if row is None:
            return None
        rec = _row_to_approval(row)
        if rec.status == "PENDING" and datetime.now(UTC) > datetime.fromisoformat(rec.expires_at):
            conn.execute(
                "UPDATE approvals SET status = 'EXPIRED' WHERE approval_id = ?", (approval_id,)
            )
            rec.status = "EXPIRED"
        return rec


def list_approvals(db_path: Path, status: str | None = None) -> list[ApprovalRecord]:
    """List approval records ordered newest first."""
    with get_connection(db_path) as conn:
        if status:
            rows = conn.execute(
                "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC", (status,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM approvals ORDER BY created_at DESC").fetchall()
    return [_row_to_approval(r) for r in rows]


def decide_approval(
    db_path: Path,
    approval_id: str,
    decision: Literal["APPROVED", "REJECTED"],
    decided_by: str,
    reason: str = "",
    edited_payload: dict[str, Any] | None = None,
) -> ApprovalRecord:
    """Approve, reject, or edit-then-approve a pending approval (single-use + TTL enforced)."""
    rec = get_approval(db_path, approval_id)
    if rec is None:
        raise ApprovalError(f"Approval '{approval_id}' not found.")
    if rec.status == "EXPIRED":
        raise ApprovalError(f"Approval '{approval_id}' has expired.")
    if rec.status != "PENDING":
        raise ApprovalError(f"Approval '{approval_id}' is already {rec.status}.")
    if decision == "REJECTED" and not reason.strip():
        raise ApprovalError("Rejection requires a non-empty reason.")

    final_payload = edited_payload if edited_payload is not None else rec.payload
    now = datetime.now(UTC).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE approvals
            SET status = ?, payload_json = ?, decided_by = ?, decision_reason = ?, decided_at = ?
            WHERE approval_id = ? AND status = 'PENDING'
            """,
            (decision, json.dumps(final_payload), decided_by, reason.strip(), now, approval_id),
        )
    updated = get_approval(db_path, approval_id)
    if updated is None:
        raise ApprovalError(f"Approval '{approval_id}' disappeared.")
    return updated


def record_audit_log(
    db_path: Path,
    trace_id: str,
    request_id: str,
    actor_role: str,
    event_type: str,
    summary: str,
    details: dict[str, Any],
) -> None:
    """Write a PII-redacted audit log entry to SQLite."""
    audit_id = f"AUD-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now(UTC).isoformat()
    safe_summary = redact_pii(summary)
    safe_details = redact_pii(json.dumps(details))
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (
                audit_id, trace_id, request_id, actor_role, event_type,
                summary, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                audit_id,
                trace_id,
                request_id,
                actor_role,
                event_type,
                safe_summary,
                safe_details,
                now,
            ),
        )


def list_audit_logs(db_path: Path, limit: int = 50) -> list[dict[str, Any]]:
    """Return recent PII-redacted audit logs."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(r) for r in rows]


def record_dead_letter(
    db_path: Path,
    request_id: str,
    trace_id: str,
    error_message: str,
    payload: dict[str, Any],
) -> None:
    """Persist permanently failed workflow runs to dead_letters table."""
    letter_id = f"DLQ-{uuid.uuid4().hex[:10].upper()}"
    now = datetime.now(UTC).isoformat()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO dead_letters (
                letter_id, request_id, trace_id, error_message, payload_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                letter_id,
                request_id,
                trace_id,
                redact_pii(error_message),
                redact_pii(json.dumps(payload)),
                now,
            ),
        )
