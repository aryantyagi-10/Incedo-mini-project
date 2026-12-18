"""Acme Cloud built-in tools: RAG search, DB lookup, SLA math, tickets, email, refunds, HTTP."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx
from pydantic import BaseModel, Field

from src.core.config import Settings
from src.db.database import get_connection
from src.knowledge.retriever import HybridRetriever
from src.tools.http_client import safe_http_get
from src.tools.registry import ToolExecutionError, ToolRegistry, ToolSpec, TransientToolError


# --- Input / Output Schemas ---
class SearchKBInput(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    top_k: int = Field(default=4, ge=1, le=10)


class SearchKBChunk(BaseModel):
    source_id: str
    doc_name: str
    section: str
    content: str
    score: float


class SearchKBOutput(BaseModel):
    chunks: list[SearchKBChunk]
    low_confidence: bool


class LookupCustomerInput(BaseModel):
    customer_id: str = Field(min_length=1, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")


class PaymentRecord(BaseModel):
    payment_id: str
    order_id: str
    amount_usd: float
    status: str
    paid_at: str
    refunded_amount_usd: float


class OrderRecord(BaseModel):
    order_id: str
    plan: str
    amount_usd: float
    status: str
    created_at: str


class LookupCustomerOutput(BaseModel):
    found: bool
    customer_id: str
    name: str | None = None
    email: str | None = None
    plan: str | None = None
    orders: list[OrderRecord] = Field(default_factory=list)
    payments: list[PaymentRecord] = Field(default_factory=list)
    duplicate_charge_detected: bool = False


class CalculateSLAInput(BaseModel):
    plan: Literal["Starter", "Pro", "Enterprise"]
    downtime_minutes: float = Field(ge=0.0, le=43200.0)


class CalculateSLAOutput(BaseModel):
    plan: str
    downtime_minutes: float
    uptime_percent: float
    credit_percent: int
    monthly_fee_usd: float
    credit_amount_usd: float


class CreateTicketInput(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    severity: Literal["P1", "P2", "P3", "P4"]
    description: str = Field(min_length=3, max_length=2000)
    idempotency_key: str = Field(min_length=4, max_length=128)


class CreateTicketOutput(BaseModel):
    ticket_id: str
    severity: str
    status: str
    deduplicated: bool


class DraftEmailInput(BaseModel):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=5, max_length=4000)


class DraftEmailOutput(BaseModel):
    to: str
    subject: str
    body: str
    drafted: bool = True


class SendEmailInput(BaseModel):
    to: str = Field(min_length=3, max_length=200)
    subject: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=5, max_length=4000)
    idempotency_key: str = Field(min_length=4, max_length=128)


class SendEmailOutput(BaseModel):
    email_id: str
    to: str
    subject: str
    sent: bool
    deduplicated: bool = False


class IssueRefundInput(BaseModel):
    order_id: str = Field(min_length=3, max_length=64, pattern=r"^[A-Za-z0-9_-]+$")
    amount_usd: float = Field(gt=0.0, le=10000.0)
    idempotency_key: str = Field(min_length=4, max_length=128)


class IssueRefundOutput(BaseModel):
    order_id: str
    refunded_amount_usd: float
    status: str
    deduplicated: bool = False


class ExternalStatusInput(BaseModel):
    url: str = Field(min_length=10, max_length=500)


class ExternalStatusOutput(BaseModel):
    url: str
    status_code: int
    body_excerpt: str


# --- Deterministic SLA Math ---
_PLAN_FEES: dict[str, float] = {
    "Starter": 49.0,
    "Pro": 299.0,
    "Enterprise": 1499.0,
}


def compute_sla_credit(
    plan: Literal["Starter", "Pro", "Enterprise"], downtime_minutes: float
) -> CalculateSLAOutput:
    """Deterministic SLA credit calculation matching data/knowledge/sla_uptime_credits.md."""
    total_minutes = 43200.0
    uptime_pct = round(((total_minutes - downtime_minutes) / total_minutes) * 100.0, 2)
    monthly_fee = _PLAN_FEES[plan]

    credit_pct = 0
    if plan == "Pro":
        if uptime_pct < 95.0:
            credit_pct = 50
        elif uptime_pct < 99.0:
            credit_pct = 25
        elif uptime_pct < 99.9:
            credit_pct = 10
    elif plan == "Enterprise":
        if uptime_pct < 99.5:
            credit_pct = 30
        elif uptime_pct < 99.99:
            credit_pct = 15

    credit_usd = round(monthly_fee * (credit_pct / 100.0), 2)
    return CalculateSLAOutput(
        plan=plan,
        downtime_minutes=downtime_minutes,
        uptime_percent=uptime_pct,
        credit_percent=credit_pct,
        monthly_fee_usd=monthly_fee,
        credit_amount_usd=credit_usd,
    )


def build_tool_registry(
    settings: Settings,
    retriever: HybridRetriever,
    http_transport: httpx.BaseTransport | None = None,
) -> ToolRegistry:
    """Construct and return the allow-listed ToolRegistry bound to runtime dependencies."""
    db_path: Path = settings.sqlite_db_path
    registry = ToolRegistry()

    def _search_kb(args: SearchKBInput) -> SearchKBOutput:
        res = retriever.search(args.query, top_k=args.top_k)
        return SearchKBOutput(
            chunks=[SearchKBChunk(**c.model_dump()) for c in res.chunks],
            low_confidence=res.low_confidence,
        )

    def _lookup_customer(args: LookupCustomerInput) -> LookupCustomerOutput:
        with get_connection(db_path) as conn:
            cust = conn.execute(
                "SELECT customer_id, name, email, plan FROM customers WHERE customer_id = ?",
                (args.customer_id,),
            ).fetchone()
            if cust is None:
                return LookupCustomerOutput(found=False, customer_id=args.customer_id)

            orders_rows = conn.execute(
                (
                    "SELECT order_id, plan, amount_usd, status, created_at "
                    "FROM orders WHERE customer_id = ?"
                ),
                (args.customer_id,),
            ).fetchall()
            pay_rows = conn.execute(
                """
                SELECT payment_id, order_id, amount_usd, status, paid_at, refunded_amount_usd
                FROM payments WHERE customer_id = ?
                """,
                (args.customer_id,),
            ).fetchall()

        orders = [OrderRecord(**dict(r)) for r in orders_rows]
        payments = [PaymentRecord(**dict(r)) for r in pay_rows]
        succeeded_pairs = [(p.order_id, p.amount_usd) for p in payments if p.status == "succeeded"]
        dup = len(succeeded_pairs) != len(set(succeeded_pairs))
        return LookupCustomerOutput(
            found=True,
            customer_id=str(cust["customer_id"]),
            name=str(cust["name"]),
            email=str(cust["email"]),
            plan=str(cust["plan"]),
            orders=orders,
            payments=payments,
            duplicate_charge_detected=dup,
        )

    def _calc_sla(args: CalculateSLAInput) -> CalculateSLAOutput:
        return compute_sla_credit(args.plan, args.downtime_minutes)

    def _create_ticket(args: CreateTicketInput) -> CreateTicketOutput:
        with get_connection(db_path) as conn:
            existing = conn.execute(
                "SELECT result_json FROM idempotency_keys WHERE key = ?",
                (args.idempotency_key,),
            ).fetchone()
            if existing is not None:
                data = json.loads(str(existing["result_json"]))
                data["deduplicated"] = True
                return CreateTicketOutput(**data)

            ticket_id = f"TKT-{uuid.uuid4().hex[:8].upper()}"
            now = datetime.now(UTC).isoformat()
            conn.execute(
                """
                INSERT INTO tickets (
                    ticket_id, idempotency_key, title, severity, description, status, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ticket_id,
                    args.idempotency_key,
                    args.title,
                    args.severity,
                    args.description,
                    "open",
                    now,
                ),
            )
            out = CreateTicketOutput(
                ticket_id=ticket_id, severity=args.severity, status="open", deduplicated=False
            )
            conn.execute(
                (
                    "INSERT INTO idempotency_keys (key, tool_name, result_json, created_at) "
                    "VALUES (?, ?, ?, ?)"
                ),
                (args.idempotency_key, "create_ticket", out.model_dump_json(), now),
            )
            return out

    def _draft_email(args: DraftEmailInput) -> DraftEmailOutput:
        return DraftEmailOutput(to=args.to, subject=args.subject, body=args.body, drafted=True)

    def _send_email(args: SendEmailInput) -> SendEmailOutput:
        with get_connection(db_path) as conn:
            existing = conn.execute(
                "SELECT result_json FROM idempotency_keys WHERE key = ?",
                (args.idempotency_key,),
            ).fetchone()
            if existing is not None:
                data = json.loads(str(existing["result_json"]))
                data["deduplicated"] = True
                return SendEmailOutput(**data)

            email_id = f"EML-{uuid.uuid4().hex[:8].upper()}"
            now = datetime.now(UTC).isoformat()
            conn.execute(
                """
                INSERT INTO emails_sent (
                    email_id, idempotency_key, recipient, subject, body, sent_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (email_id, args.idempotency_key, args.to, args.subject, args.body, now),
            )
            out = SendEmailOutput(
                email_id=email_id, to=args.to, subject=args.subject, sent=True, deduplicated=False
            )
            conn.execute(
                (
                    "INSERT INTO idempotency_keys (key, tool_name, result_json, created_at) "
                    "VALUES (?, ?, ?, ?)"
                ),
                (args.idempotency_key, "send_email", out.model_dump_json(), now),
            )
            return out

    def _issue_refund(args: IssueRefundInput) -> IssueRefundOutput:
        with get_connection(db_path) as conn:
            existing = conn.execute(
                "SELECT result_json FROM idempotency_keys WHERE key = ?",
                (args.idempotency_key,),
            ).fetchone()
            if existing is not None:
                data = json.loads(str(existing["result_json"]))
                data["deduplicated"] = True
                return IssueRefundOutput(**data)

            pay = conn.execute(
                """
                SELECT payment_id, amount_usd, refunded_amount_usd
                FROM payments
                WHERE order_id = ? AND status = 'succeeded'
                ORDER BY paid_at DESC LIMIT 1
                """,
                (args.order_id,),
            ).fetchone()
            if pay is None:
                raise ToolExecutionError(f"No succeeded payment found for order '{args.order_id}'.")

            new_refunded = float(pay["refunded_amount_usd"]) + args.amount_usd
            if new_refunded > float(pay["amount_usd"]):
                raise ToolExecutionError("Refund amount exceeds payment amount.")

            conn.execute(
                "UPDATE payments SET refunded_amount_usd = ? WHERE payment_id = ?",
                (new_refunded, str(pay["payment_id"])),
            )
            now = datetime.now(UTC).isoformat()
            out = IssueRefundOutput(
                order_id=args.order_id,
                refunded_amount_usd=args.amount_usd,
                status="refunded",
                deduplicated=False,
            )
            conn.execute(
                (
                    "INSERT INTO idempotency_keys (key, tool_name, result_json, created_at) "
                    "VALUES (?, ?, ?, ?)"
                ),
                (args.idempotency_key, "issue_refund", out.model_dump_json(), now),
            )
            return out

    def _fetch_external(args: ExternalStatusInput) -> ExternalStatusOutput:
        try:
            code, body = safe_http_get(
                args.url,
                allowed_domains=settings.allowed_http_domains,
                timeout_seconds=5.0,
                transport=http_transport,
            )
        except httpx.TimeoutException as exc:
            raise TransientToolError(f"External HTTP request timed out: {exc}") from exc
        except httpx.HTTPError as exc:
            raise ToolExecutionError(f"External HTTP request failed: {exc}") from exc
        return ExternalStatusOutput(url=args.url, status_code=code, body_excerpt=body[:500])

    registry.register(
        ToolSpec(
            name="search_knowledge_base",
            description="Search Acme Cloud policy and operations knowledge base.",
            input_model=SearchKBInput,
            output_model=SearchKBOutput,
            handler=_search_kb,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=5.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="lookup_customer_order",
            description="Look up customer profile, orders, and payment records by customer_id.",
            input_model=LookupCustomerInput,
            output_model=LookupCustomerOutput,
            handler=_lookup_customer,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=5.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="calculate_sla_credit",
            description="Deterministically calculate monthly SLA uptime % and credit USD.",
            input_model=CalculateSLAInput,
            output_model=CalculateSLAOutput,
            handler=_calc_sla,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=2.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="create_ticket",
            description="Create an operations support/incident ticket with idempotency key.",
            input_model=CreateTicketInput,
            output_model=CreateTicketOutput,
            handler=_create_ticket,  # type: ignore[arg-type]
            risk_level="MEDIUM",
            timeout_seconds=5.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="draft_email",
            description="Draft an email reply without sending it.",
            input_model=DraftEmailInput,
            output_model=DraftEmailOutput,
            handler=_draft_email,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=2.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="send_email",
            description="Send an email (HIGH risk: requires human approval).",
            input_model=SendEmailInput,
            output_model=SendEmailOutput,
            handler=_send_email,  # type: ignore[arg-type]
            risk_level="HIGH",
            timeout_seconds=5.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="issue_refund",
            description="Issue a customer refund (HIGH risk: requires human approval).",
            input_model=IssueRefundInput,
            output_model=IssueRefundOutput,
            handler=_issue_refund,  # type: ignore[arg-type]
            risk_level="HIGH",
            timeout_seconds=5.0,
            is_idempotent=True,
        )
    )
    registry.register(
        ToolSpec(
            name="fetch_external_status",
            description="Fetch status from an allowlisted external HTTPS API with SSRF protection.",
            input_model=ExternalStatusInput,
            output_model=ExternalStatusOutput,
            handler=_fetch_external,  # type: ignore[arg-type]
            risk_level="LOW",
            timeout_seconds=6.0,
            is_idempotent=True,
        )
    )
    return registry
