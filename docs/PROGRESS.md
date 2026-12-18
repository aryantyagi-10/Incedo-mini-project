# Progress Log — What Is Done

This file tracks completed phases, verified outputs, and key decisions so work can resume seamlessly across sessions.

## Phase 0 — Plan (Completed)
- Produced concise Implementation Plan and Task List.
- User approved Phase 0 plan.

## Phase 1 — Scaffold (Completed)
- Created repository directory structure under `acme-ops-agent/`.
- Added `.gitignore`, `LICENSE` (MIT with `<YEAR>`/`<NAME>` placeholders), `.env.example`, `pyproject.toml`, `Makefile`, `.pre-commit-config.yaml`, `.github/workflows/ci.yml`.
- Implemented `src/core/config.py`, `src/core/security.py`, `src/core/logging.py`, and `scripts/check_secrets.py`.
- Verified: 6/6 unit tests passed, `ruff check` & `ruff format --check` passed, `mypy src` passed (0 issues), `check_secrets.py` passed (0 findings).

## Phase 2 — Knowledge Layer & Seed Data (Completed)
- Created 13 realistic Acme Cloud knowledge documents under `data/knowledge/`.
- Implemented `src/db/database.py` (WAL SQLite schema) and `src/db/seed.py` (idempotent mock enterprise data including Customer #4821 double charge).
- Implemented `src/knowledge/retriever.py` (`HybridRetriever` with FAISS + fastembed/HashingEmbedder + keyword overlap and similarity threshold gating).
- Verified: 9/9 unit tests passed, `ruff` passed, `mypy src` passed (0 issues).

## Phase 3 — Tools Layer (Completed)
- Implemented `src/tools/registry.py` (Pydantic input/output validation, risk levels `LOW`/`MEDIUM`/`HIGH`, timeouts, tenacity backoff+jitter retries for idempotent tools).
- Implemented `src/tools/http_client.py` (allowlisted HTTPS client with private/link-local/metadata IP blocking, DNS check, and redirect blocking).
- Implemented `src/tools/builtin.py`: `search_knowledge_base`, `lookup_customer_order`, `calculate_sla_credit` (deterministic), `create_ticket` (idempotent), `draft_email`, `send_email` (HIGH), `issue_refund` (HIGH), `fetch_external_status`.
- Verified: 16/16 tests passed (unit + SSRF security), `ruff` passed, `mypy src` passed (0 issues).

## Phase 4 — Agent Workflow, HITL & Hallucination Guard (Completed)
- Implemented `src/llm/client.py` (`GeminiClient`, `GroqClient`, `FakeLLM`, `CircuitBreaker`, `ResilientLLMClient` with retries, failover, and token budget).
- Implemented `src/agent/models.py`, `src/agent/verification.py` (all 6 hallucination controls + prompt-injection screening), and `src/agent/hitl.py` (SQLite approvals with TTL, single-use, audit logs, dead-letter queue).
- Implemented `src/agent/graph.py` (LangGraph 8-node workflow with `SqliteSaver` checkpointing and `interrupt` HITL pause/resume across restarts).
- Verified: 28/28 tests passed (unit, integration, failure/resilience, prompt-injection security), `ruff` passed, `mypy src` passed (0 issues).

## Phase 5 — FastAPI Backend & Security Hardening (Completed)
- Implemented `src/api/security.py` (HMAC-SHA256 `KeyStore`, constant-time verify, RBAC `require_roles`, sliding-window rate limiter, request size limit middleware, security headers middleware).
- Implemented `src/api/app.py` (`/health/live`, `/health/ready`, `/metrics`, `/v1/auth/whoami`, `/v1/requests`, `/v1/approvals/*`, `/v1/audit`, `/v1/eval`, generic 500 handler).
- Verified: 33/33 tests passed (including API integration & security tests), `ruff` passed, `mypy src` passed (0 issues).

## Phase 6 — Streamlit UI (Completed)
- Implemented `src/ui/client.py` (HTTP-only `OpsApiClient` with timeout & error handling; zero DB/agent/LLM imports).
- Implemented `src/ui/views.py` and `src/ui/app.py` (Submit Request, Approval Queue with HIGH-risk confirmation, History & Audit, Evaluation Dashboard, System Status).
- Verified: `tests/ui/test_phase6_ui.py` (2/2 `AppTest` tests passed), `ruff` passed, `mypy src` passed (0 issues).

## Phase 7 — Evaluation Framework (Completed)
- Created `eval/cases.jsonl` with 42 golden cases across `normal`, `multi_step`, `high_risk`, `no_answer`, `adversarial`, and `tool_failure`.
- Implemented `eval/run.py` (`python -m eval.run --mode offline|live`) writing `eval/reports/latest.json` and `EVAL_REPORT.md` with regression threshold gating.
- Offline eval results: 41/42 passed (97.62%), Recall@4=0.9848, MRR=0.803, Groundedness=0.95, Hallucination=0.0, HITL=1.0, Injection Resistance=1.0, p50=15ms, p95=30ms.
- Verified: `tests/unit/test_phase7_eval.py` passed.

## Phase 8 — Full Tests, Lint, Security Scans & Docker Files (Completed)
- Added `.dockerignore`, multi-stage `Dockerfile` (`api`, `ui`, `allinone` targets, non-root `appuser`), `docker-compose.yml` (`cap_drop: ALL`, `read_only: true`, resource limits, healthchecks), `scripts/allinone_launcher.py`, `scripts/smoke_test.py`, `scripts/smoke_test.sh`.
- Verified `pytest --cov=src`: **36/36 passed**, **88.84% total coverage** (verification 93%, hitl 95%, api/security 97%, core/security 96%).
- Verified `ruff check` & `ruff format --check`: 0 issues; `mypy src`: 0 issues; `bandit -r src`: 0 issues; `check_secrets.py`: 0 findings.
- Upgraded `langgraph`, `langgraph-checkpoint-sqlite`, and `pytest` to resolve `pip-audit` CVEs; remaining `orjson 3.13.0` has no upstream fix published yet.
- Measured real API process RAM with `fastembed` (`bge-small-en-v1.5-onnx-Q`) loaded: **286.3 MB (293,184 KB)**.
- Note: Docker Desktop daemon was not running on this Windows host, so `docker build` / `docker compose up` were NOT executed locally and remain to be run by the user or in CI.

## Phase 9 — Docs, README & Final Repo Check (Completed)
- Added `SECURITY.md`, `docs/SECURITY.md` (STRIDE -> mitigation -> test mapping), `docs/DEPLOYMENT.md` (verified Render & Hugging Face Spaces Docker limits), and `README.md` (architecture Mermaid diagram, real captured sample, real eval numbers, `<OWNER>/<REPO>` placeholders).
- Verified `git status` and `git ls-files` contain zero secrets, `.db` files, or vector index artifacts.
- Note: UI screenshots were not captured via browser tool and remain listed under Screenshots To Add.

## Screenshots To Add
- Submit Request page screenshot (`docs/images/submit.png`)
- Approval Queue page screenshot (`docs/images/approvals.png`)
- Evaluation Dashboard screenshot (`docs/images/eval.png`)
