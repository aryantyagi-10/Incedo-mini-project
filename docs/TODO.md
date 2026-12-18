# TODO — What Should Be Done

## Immediate (Phase 8 — Full Tests, Lint, Security Scans, Docker)
- [ ] Run full pytest suite with coverage (`>=85%` overall, `>=90%` on verification/security/HITL)
- [ ] Run `ruff`, `mypy`, `bandit`, `pip-audit`, `check_secrets.py`
- [ ] Multi-stage `Dockerfile` (`api`, `ui`, `allinone`), `allinone` launcher, `docker-compose.yml`, `.dockerignore`
- [ ] Verify Docker build/compose/allinone (note: check Docker Desktop availability) + commit
- [ ] Phase 3: Tools layer (strict registry, schemas, deterministic refund/SLA tools, idempotent ticket tool, SSRF-safe external HTTP tool, tests)
- [ ] Phase 4: Agent workflow (LangGraph 8-node graph, `LLMClient` + `FakeLLM` + failover/circuit-breaker, hallucination guardrails, HITL checkpoint/resume)
- [ ] Phase 5: FastAPI backend + security hardening (RBAC, rate limiting, headers, health/ready, audit, approvals endpoints)
- [ ] Phase 6: Streamlit multipage UI + `AppTest` suite
- [ ] Phase 7: Evaluation framework (40+ golden JSONL cases, `eval/run.py`, `EVAL_REPORT.md`, regression gates)
- [ ] Phase 8: Full test suite (>=85% overall, >=90% security/verification/HITL), lint, bandit, pip-audit, Docker multi-stage + compose + allinone verification + RAM measurement
- [ ] Phase 9: Complete `README.md`, `SECURITY.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, `scripts/smoke_test.sh`, fresh-clone Docker verification
