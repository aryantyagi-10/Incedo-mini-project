# TODO — What Should Be Done

## Immediate (Phase 4 — Agent Workflow, HITL & Hallucination Guard)
- [ ] `LLMClient` interface (`GeminiClient`, `GroqClient`, `FakeLLM`) + circuit breaker + failover
- [ ] LangGraph workflow (`intake`, `classify_and_plan`, `retrieve`, `act`, `synthesize`, `verify`, `approval_gate`, `finalize`)
- [ ] Hallucination controls (grounded-only prompt, citation span check, numeric/entity check, LLM-as-judge, confidence thresholds)
- [ ] SQLite checkpointing + HITL interrupt/resume/expire/reject/edit-then-approve
- [ ] Unit/integration/failure/security tests + commit
- [ ] Phase 3: Tools layer (strict registry, schemas, deterministic refund/SLA tools, idempotent ticket tool, SSRF-safe external HTTP tool, tests)
- [ ] Phase 4: Agent workflow (LangGraph 8-node graph, `LLMClient` + `FakeLLM` + failover/circuit-breaker, hallucination guardrails, HITL checkpoint/resume)
- [ ] Phase 5: FastAPI backend + security hardening (RBAC, rate limiting, headers, health/ready, audit, approvals endpoints)
- [ ] Phase 6: Streamlit multipage UI + `AppTest` suite
- [ ] Phase 7: Evaluation framework (40+ golden JSONL cases, `eval/run.py`, `EVAL_REPORT.md`, regression gates)
- [ ] Phase 8: Full test suite (>=85% overall, >=90% security/verification/HITL), lint, bandit, pip-audit, Docker multi-stage + compose + allinone verification + RAM measurement
- [ ] Phase 9: Complete `README.md`, `SECURITY.md`, `docs/SECURITY.md`, `docs/DEPLOYMENT.md`, `scripts/smoke_test.sh`, fresh-clone Docker verification
