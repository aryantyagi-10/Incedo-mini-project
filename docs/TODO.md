# TODO — What Should Be Done

## Immediate (Phase 5 — FastAPI Backend & Security Hardening)
- [ ] Auth (hashed API keys, constant-time compare, RBAC: submitter/approver/admin)
- [ ] Rate limiting per key/IP, request size limits, strict CORS, security headers, no stack traces
- [ ] Endpoints: `/v1/auth/whoami`, `/v1/requests`, `/v1/approvals/*`, `/v1/audit`, `/v1/eval`, `/health/live`, `/health/ready`, `/metrics`
- [ ] Integration & security tests + commit
- [ ] Phase 3: Tools layer (strict registry, schemas, deterministic refund/SLA tools, idempotent ticket tool, SSRF-safe external HTTP tool, tests)
- [ ] Phase 4: Agent workflow (LangGraph 8-node graph, `LLMClient` + `FakeLLM` + failover/circuit-breaker, hallucination guardrails, HITL checkpoint/resume)
- [ ] Phase 5: FastAPI backend + security hardening (RBAC, rate limiting, headers, health/ready, audit, approvals endpoints)
- [ ] Phase 6: Streamlit multipage UI + `AppTest` suite
- [ ] Phase 7: Evaluation framework (40+ golden JSONL cases, `eval/run.py`, `EVAL_REPORT.md`, regression gates)
- [ ] Phase 8: Full test suite (>=85% overall, >=90% security/verification/HITL), lint, bandit, pip-audit, Docker multi-stage + compose + allinone verification + RAM measurement
- [ ] Phase 9: Complete `README.md`, `SECURITY.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, `scripts/smoke_test.sh`, fresh-clone Docker verification
