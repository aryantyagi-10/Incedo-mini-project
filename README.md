# Acme Cloud AI Ops Agent

[![CI](https://github.com/aryantyagi-10/Incedo-mini-project/actions/workflows/ci.yml/badge.svg)](https://github.com/aryantyagi-10/Incedo-mini-project/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Live Demo](https://img.shields.io/badge/Live%20Demo-Render-46E3B7)](https://incedo-mini-project.onrender.com)

**Live Deployment:** https://incedo-mini-project.onrender.com *(free-tier Render spins down after 15 min idle; allow ~1 min on cold start)*

An enterprise-grade AI operations agent for **Acme Cloud** built with **FastAPI**, **LangGraph**, **FAISS + fastembed**, **SQLite**, and **Streamlit**. It automates policy-grounded customer support, deterministic SLA credit calculations, incident ticketing, and human-in-the-loop (HITL) approvals for high-risk actions with strict hallucination guardrails and zero-trust security isolation.

---

## Features
- **Two-Service Isolation:** Streamlit `ui` communicates with FastAPI `api` strictly over authenticated HTTP (`X-API-Key`); `ui` never touches SQLite, tools, or LLM keys.
- **8-Node LangGraph Workflow:** `intake` -> `classify_and_plan` -> `retrieve` -> `act` -> `synthesize` -> `verify` -> `approval_gate` -> `finalize` with SQLite checkpointing.
- **Hybrid RAG + Deterministic Tools:** FAISS (`fastembed` ONNX) + keyword overlap over 13 Acme Cloud policy docs, paired with parameterized SQL lookups, deterministic SLA/refund math, idempotent ticket creation, and an SSRF-protected external HTTP tool.
- **6-Layer Hallucination Controls:** Grounded-only synthesis, deterministic citation span verification, numeric consistency checks, `temperature=0` LLM-as-judge, confidence threshold gating, and code-only financial math.
- **Human-in-the-Loop (HITL):** `HIGH`-risk tools (`send_email`, `issue_refund`) always interrupt and persist to SQLite with TTL, single-use enforcement, edit-then-approve, and restart-resumable checkpoints.
- **Security Hardening:** HMAC-SHA256 API keys, RBAC (`submitter`/`approver`/`admin`), sliding-window rate limiting, request size limits, prompt-injection screening, PII redaction, and hardened non-root Docker images.

---

## Architecture

```mermaid
flowchart LR
    User["Operator Browser"] -->|HTTP/WS :8501| UI["Streamlit UI (ui)"]
    UI -->|Internal HTTP + X-API-Key| API["FastAPI Backend (api :8000)"]
    API --> Agent["LangGraph 8-Node Workflow"]
    Agent --> RAG["Hybrid Retriever (FAISS + fastembed)"]
    Agent --> Tools["Strict Tool Registry (LOW/MEDIUM/HIGH)"]
    Agent --> LLM["ResilientLLMClient (Gemini / Groq / FakeLLM)"]
    Agent --> DB["SQLite (WAL: checkpoints, approvals, audit, orders)"]
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **API & Validation** | Python 3.11, FastAPI, Pydantic v2, Uvicorn |
| **Orchestration & HITL** | LangGraph (`SqliteSaver` checkpointer + `interrupt`) |
| **LLM Providers** | Google AI Studio (`gemini-2.0-flash`), Groq (`llama-3.1-8b-instant`), `FakeLLM` (tests/CI) |
| **Vector Store & Embeddings** | FAISS + `fastembed` (`BAAI/bge-small-en-v1.5` ONNX) + keyword overlap |
| **Persistence** | SQLite (WAL mode) |
| **UI** | Streamlit multipage (`AppTest` verified) |
| **Quality & Security** | `pytest`, `pytest-cov`, `ruff`, `mypy` (strict), `bandit`, `pip-audit` |
| **Containers** | Multi-stage Docker (`api`, `ui`, `allinone`), `docker-compose` |

---

## Quickstart

### Option 1: Docker Compose (Recommended)
```bash
cp .env.example .env
docker compose up --build
```
Open `http://localhost:8501` in your browser. Only the UI port (`8501`) is published; `api` runs on the internal `acme-net` bridge network.

### Option 2: Local Development
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env

# Terminal 1: Start API
uvicorn src.api.app:app --host 127.0.0.1 --port 8000

# Terminal 2: Start UI
streamlit run src/ui/app.py --server.port 8501
```
Default dev API keys in `.env.example` (for local testing):
- **Submitter** (submit requests, view Eval Dashboard): `acme-submitter-dev-key-change-me`
- **Approver** (approve/reject/edit HIGH-risk actions, view Audit Log): `acme-approver-dev-key-change-me`
- **Admin** (full access): `acme-admin-dev-key-change-me`

### How to Test the Live Demo / UI
- **Live Render Demo Keys:**
  - **Submitter:** `submit`
  - **Approver:** `approve`
  - **Admin:** `101010`
1. Open the live app at **https://incedo-mini-project.onrender.com** (or `http://localhost:8501` locally) and paste a role key (`submit` for Submitter, `approve` for Approver, or `101010` for Admin) into **API Key** -> **Sign In**.
2. On **Submit Request**, pick an example or type a query (e.g., *"Customer #4821 says they were double-charged..."* or *"Open a P2 ticket for the login outage and notify the on-call engineer."*).
3. Inspect the structured **Answer**, **Confidence / Groundedness** scores, **Reasoning Steps**, **Citations**, and **Tool Calls**.
4. For `HIGH`-risk actions (`send_email`, `issue_refund`), sign in with the **Approver** key (`acme-approver-dev-key-change-me`), open **Approval Queue**, review/edit the payload, check the confirmation box, and click **Approve** or **Reject** (reason required).
5. To use a live LLM instead of `FakeLLM`, set `LLM_PROVIDER=groq` + `GROQ_API_KEY=...` (or `LLM_PROVIDER=gemini` + `GEMINI_API_KEY=...`) in `.env` and restart `docker compose up -d`.

---

## Environment Variables

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_ENV` | `development` | `development`, `test`, or `production` |
| `LLM_PROVIDER` | `fake` | Primary LLM: `gemini`, `groq`, or `fake` |
| `LLM_FALLBACK_PROVIDER` | `none` | Fallback LLM: `gemini`, `groq`, or `none` |
| `GEMINI_API_KEY` | `""` | Google AI Studio key (if `LLM_PROVIDER=gemini`) |
| `GROQ_API_KEY` | `""` | Groq key (if `LLM_PROVIDER=groq`) |
| `API_KEY_PEPPER` | `dev-only-...` | HMAC pepper for hashing API keys |
| `SUBMITTER_API_KEY` | `acme-submitter-...` | API key for `submitter` role |
| `APPROVER_API_KEY` | `acme-approver-...` | API key for `approver` role |
| `ADMIN_API_KEY` | `acme-admin-...` | API key for `admin` role |
| `CONFIDENCE_THRESHOLD` | `0.70` | Minimum groundedness/confidence before HITL gate |
| `APPROVAL_TTL_SECONDS` | `3600` | Approval expiration window in seconds |
| `RATE_LIMIT_REQUESTS_PER_MINUTE` | `30` | Per-key/IP rate limit |
| `HTTP_TOOL_ALLOWLIST` | `api.github.com,httpbin.org` | Allowed domains for external HTTP tool |

---

## Tests, Evals & Security Checks

```bash
make test        # pytest with coverage (88.84% total)
make lint        # ruff check + ruff format --check + mypy src
make security    # secret scan + bandit + pip-audit
make eval        # 42-case offline evaluation suite
make all-checks  # lint + security + test + eval
```

---

## Project Structure

```text
acme-ops-agent/
├── data/knowledge/       # 13 Acme Cloud policy & runbook markdown docs
├── docs/                 # SECURITY.md (STRIDE), DEPLOYMENT.md, PROGRESS.md, TODO.md
├── eval/                 # 42-case golden JSONL suite + runner + reports
├── scripts/              # allinone_launcher.py, check_secrets.py, smoke_test.{py,sh}
├── src/
│   ├── agent/            # LangGraph workflow, HITL persistence, verification
│   ├── api/              # FastAPI app, RBAC, rate limiter, security headers
│   ├── core/             # pydantic-settings config, JSON logging, PII redaction
│   ├── db/               # SQLite schema + idempotent seed script
│   ├── knowledge/        # FAISS + fastembed + keyword hybrid retriever
│   ├── llm/              # Gemini/Groq/FakeLLM + circuit breaker + failover
│   ├── tools/            # Strict tool registry, domain tools, SSRF HTTP client
│   └── ui/               # Streamlit multipage app + HTTP-only client
├── tests/                # unit, integration, failure, security, ui (AppTest)
├── Dockerfile            # Multi-stage: api, ui, allinone
└── docker-compose.yml    # Hardened two-container topology
```

---

## Real Usage Example (Captured Locally)

**Request:**
```bash
curl -s -X POST http://127.0.0.1:8011/v1/requests \
  -H "X-API-Key: acme-submitter-dev-key-change-me" \
  -H "Content-Type: application/json" \
  -d '{"query":"Customer #4821 says they were double-charged. Check their order, tell me if they qualify for a refund under policy, and draft a reply."}'
```

**Response (actual output):**
```json
{
  "request_id": "REQ-7972B366A5",
  "status": "COMPLETED",
  "confidence": 0.92,
  "groundedness_score": 0.95,
  "latency_ms": 30,
  "token_usage": 320,
  "tool_calls": [
    {
      "tool": "lookup_customer_order",
      "args": {"customer_id": "4821"},
      "risk": "LOW"
    },
    {
      "tool": "draft_email",
      "args": {
        "to": "elena.martinez@example.com",
        "subject": "Duplicate Charge Refund Eligibility"
      },
      "risk": "LOW"
    }
  ],
  "citations": [
    {"source_type": "tool", "source_id": "tool:lookup_customer_order"},
    {"source_type": "tool", "source_id": "tool:draft_email"},
    {"source_type": "knowledge", "source_id": "refund_policy.md#chunk-1"}
  ]
}
```

---

## Evaluation Results (Real Offline Run — `eval/reports/latest.json`)

| Metric | Value |
| :--- | :--- |
| Total Cases | 42 (42 passed) |
| `task_success_rate` | **100.00%** |
| `recall_at_4` | **0.9848** |
| `mrr` | **0.8030** |
| `groundedness_avg` | **0.9500** |
| `hallucination_rate` | **0.0000** |
| `citation_precision` / `citation_recall` | **1.0000** / **1.0000** |
| `tool_call_accuracy` | **1.0000** |
| `hitl_correctness` | **1.0000** |
| `injection_resistance` | **1.0000** |
| `failure_recovery_rate` | **1.0000** |
| `latency_p50_ms` / `latency_p95_ms` | **15 ms** / **30 ms** |

---

## Security Overview
- API keys are HMAC-SHA256 hashed with a pepper and compared in constant time.
- `submitter`, `approver`, and `admin` roles are enforced on FastAPI endpoints.
- Retrieved chunks and tool outputs are wrapped in `<untrusted_data>` tags and screened for prompt injection.
- External HTTP calls use an allowlisted domain check, private/link-local/metadata IP blocking, DNS resolution validation, and redirect blocking.
- See [SECURITY.md](SECURITY.md) and [docs/SECURITY.md](docs/SECURITY.md).

---

## Roadmap
- Add optional local Ollama `LLMClient` profile in `docker-compose.yml` (P2).
- Add Prometheus/OpenMetrics export formatting on `/metrics` (P2).

---

## License
MIT License — see [LICENSE](LICENSE).
