"""FastAPI backend application for Acme Cloud AI Ops Agent."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from src.agent.graph import OpsAgentService
from src.agent.hitl import (
    ApprovalError,
    ApprovalRecord,
    decide_approval,
    get_approval,
    list_approvals,
    list_audit_logs,
)
from src.agent.models import AgentResponse
from src.api.security import (
    AuthenticatedPrincipal,
    KeyStore,
    RequestSizeLimitMiddleware,
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
    get_principal,
    require_roles,
)
from src.core.config import Settings, get_settings
from src.core.logging import configure_logging, get_logger, reset_trace_id, set_trace_id
from src.db.database import get_connection
from src.db.seed import seed_database
from src.knowledge.retriever import Embedder, HybridRetriever
from src.llm.client import ResilientLLMClient, build_llm_client
from src.tools.builtin import build_tool_registry

logger = get_logger(__name__)


class SubmitRequestBody(BaseModel):
    query: str = Field(min_length=1, max_length=4000)


class DecideApprovalBody(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]
    reason: str = Field(default="", max_length=1000)
    edited_payload: dict[str, Any] | None = None


def create_app(
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    llm_client: ResilientLLMClient | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        seed_database(cfg.sqlite_db_path)
        retriever = HybridRetriever(
            knowledge_dir=cfg.knowledge_dir,
            index_dir=cfg.vector_index_dir,
            similarity_threshold=cfg.retrieval_similarity_threshold,
            embedder=embedder,
        )
        retriever.load_or_build()
        registry = build_tool_registry(cfg, retriever)
        llm = llm_client or build_llm_client(cfg)
        agent = OpsAgentService(settings=cfg, retriever=retriever, registry=registry, llm=llm)

        app.state.settings = cfg
        app.state.retriever = retriever
        app.state.agent = agent
        app.state.keystore = KeyStore(cfg)
        app.state.rate_limiter = SlidingWindowRateLimiter(cfg.rate_limit_requests_per_minute)
        app.state.started_at = time.monotonic()
        app.state.requests_total = 0
        logger.info("Acme Ops API started (env=%s, llm=%s)", cfg.app_env, cfg.llm_provider)
        try:
            yield
        finally:
            agent.close()
            logger.info("Acme Ops API shut down cleanly")

    app = FastAPI(
        title="Acme Cloud AI Ops Agent API",
        version=cfg.app_version,
        lifespan=lifespan,
        docs_url="/docs" if cfg.app_env != "production" else None,
        redoc_url=None,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["X-API-Key", "Content-Type"],
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestSizeLimitMiddleware, max_bytes=cfg.max_request_bytes)

    @app.exception_handler(Exception)
    async def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        trace_id = getattr(request.state, "trace_id", "-")
        logger.error("Unhandled API exception: %s", type(exc).__name__, exc_info=exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error", "trace_id": trace_id},
        )

    @app.middleware("http")
    async def _trace_middleware(request: Request, call_next: Any) -> Any:
        tid = f"TRC-{uuid.uuid4().hex[:10].upper()}"
        request.state.trace_id = tid
        token = set_trace_id(tid)
        try:
            response = await call_next(request)
            response.headers["X-Trace-Id"] = tid
            return response
        finally:
            reset_trace_id(token)

    @app.get("/health/live")
    def health_live() -> dict[str, str]:
        return {"status": "ok", "version": cfg.app_version}

    @app.get("/health/ready")
    def health_ready(request: Request) -> JSONResponse:
        db_ok = False
        try:
            with get_connection(cfg.sqlite_db_path) as conn:
                conn.execute("SELECT 1").fetchone()
            db_ok = True
        except Exception:
            db_ok = False

        retriever: HybridRetriever = request.app.state.retriever
        index_ok = retriever.is_ready
        llm_ok = bool(cfg.llm_provider)

        ready = db_ok and index_ok and llm_ok
        code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE
        return JSONResponse(
            status_code=code,
            content={
                "status": "ready" if ready else "degraded",
                "checks": {"database": db_ok, "vector_index": index_ok, "llm_config": llm_ok},
                "version": cfg.app_version,
            },
        )

    @app.get("/metrics")
    def metrics(request: Request) -> dict[str, Any]:
        pending = len(list_approvals(cfg.sqlite_db_path, status="PENDING"))
        uptime = round(time.monotonic() - float(request.app.state.started_at), 2)
        return {
            "requests_total": int(request.app.state.requests_total),
            "approvals_pending": pending,
            "uptime_seconds": uptime,
        }

    @app.get("/v1/auth/whoami")
    def whoami(principal: AuthenticatedPrincipal = Depends(get_principal)) -> dict[str, str]:
        return {"role": principal.role, "key_id": principal.key_id}

    @app.post("/v1/requests", response_model=AgentResponse)
    def submit_request(
        body: SubmitRequestBody,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(
            require_roles("submitter", "approver", "admin")
        ),
    ) -> AgentResponse:
        request.app.state.requests_total += 1
        agent: OpsAgentService = request.app.state.agent
        trace_id = str(getattr(request.state, "trace_id", ""))
        return agent.run_request(body.query, actor_role=principal.role, trace_id=trace_id)

    @app.get("/v1/approvals", response_model=list[ApprovalRecord])
    def get_approvals_list(
        status_filter: str | None = Query(default=None, alias="status"),
        _principal: AuthenticatedPrincipal = Depends(require_roles("approver", "admin")),
    ) -> list[ApprovalRecord]:
        return list_approvals(cfg.sqlite_db_path, status=status_filter)

    @app.get("/v1/approvals/{approval_id}", response_model=ApprovalRecord)
    def get_approval_detail(
        approval_id: str,
        _principal: AuthenticatedPrincipal = Depends(require_roles("approver", "admin")),
    ) -> ApprovalRecord:
        rec = get_approval(cfg.sqlite_db_path, approval_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="Approval not found.")
        return rec

    @app.post("/v1/approvals/{approval_id}/decide", response_model=AgentResponse)
    def decide_approval_endpoint(
        approval_id: str,
        body: DecideApprovalBody,
        request: Request,
        principal: AuthenticatedPrincipal = Depends(require_roles("approver", "admin")),
    ) -> AgentResponse:
        try:
            updated = decide_approval(
                db_path=cfg.sqlite_db_path,
                approval_id=approval_id,
                decision=body.decision,
                decided_by=f"{principal.role}:{principal.key_id}",
                reason=body.reason,
                edited_payload=body.edited_payload,
            )
        except ApprovalError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        agent: OpsAgentService = request.app.state.agent
        return agent.resume_approval(
            thread_id=updated.thread_id,
            decision=updated.status,
            decided_by=updated.decided_by or principal.role,
            reason=updated.decision_reason or "",
            payload=updated.payload,
        )

    @app.get("/v1/audit")
    def get_audit_trail(
        limit: int = Query(default=50, ge=1, le=200),
        _principal: AuthenticatedPrincipal = Depends(require_roles("approver", "admin")),
    ) -> list[dict[str, Any]]:
        return list_audit_logs(cfg.sqlite_db_path, limit=limit)

    @app.get("/v1/eval")
    def get_latest_eval(
        _principal: AuthenticatedPrincipal = Depends(
            require_roles("submitter", "approver", "admin")
        ),
    ) -> dict[str, Any]:
        if not cfg.eval_report_path.exists():
            return {"available": False, "report": None}
        data = json.loads(cfg.eval_report_path.read_text(encoding="utf-8"))
        return {"available": True, "report": data}

    return app


app = create_app()
