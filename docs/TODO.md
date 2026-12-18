# TODO — What Should Be Done

## Immediate (Phase 6 — Streamlit UI)
- [ ] Multipage app (`app.py` + pages: Submit Request, Approval Queue, History & Audit, Evaluation Dashboard, System Status)
- [ ] API-key login validated via `/v1/auth/whoami` (keys in session state only, never logged)
- [ ] Safe rendering (no `unsafe_allow_html` with untrusted content) + friendly API-down banner
- [ ] `AppTest` UI tests (login, submit, approval flow, error states, XSS escaping) + commit
- [ ] Phase 3: Tools layer (strict registry, schemas, deterministic refund/SLA tools, idempotent ticket tool, SSRF-safe external HTTP tool, tests)
- [ ] Phase 4: Agent workflow (LangGraph 8-node graph, `LLMClient` + `FakeLLM` + failover/circuit-breaker, hallucination guardrails, HITL checkpoint/resume)
- [ ] Phase 5: FastAPI backend + security hardening (RBAC, rate limiting, headers, health/ready, audit, approvals endpoints)
- [ ] Phase 6: Streamlit multipage UI + `AppTest` suite
- [ ] Phase 7: Evaluation framework (40+ golden JSONL cases, `eval/run.py`, `EVAL_REPORT.md`, regression gates)
- [ ] Phase 8: Full test suite (>=85% overall, >=90% security/verification/HITL), lint, bandit, pip-audit, Docker multi-stage + compose + allinone verification + RAM measurement
- [ ] Phase 9: Complete `README.md`, `SECURITY.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, `scripts/smoke_test.sh`, fresh-clone Docker verification
