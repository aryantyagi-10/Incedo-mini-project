"""Streamlit multipage views (zero unsafe_allow_html, no secret caching)."""

from __future__ import annotations

import json
from typing import Any

import streamlit as st

from src.ui.client import ApiClientError, OpsApiClient

EXAMPLE_REQUESTS = [
    (
        "Customer #4821 says they were double-charged. Check their order, "
        "tell me if they qualify for a refund under policy, and draft a reply."
    ),
    (
        "Our API had 3 hours of downtime last month on the Pro plan. "
        "What SLA credit are we liable for?"
    ),
    "Open a P2 ticket for the login outage and notify the on-call engineer.",
    "What is the secret quantum recipe for mars colonization?",
]


def render_submit_page(client: OpsApiClient, api_key: str) -> None:
    st.header("Submit Operations Request")
    selected = st.selectbox("Example Requests", ["(Custom)"] + EXAMPLE_REQUESTS)
    default_text = "" if selected == "(Custom)" else selected
    query = st.text_area("Request", value=default_text, height=110, key="submit_query_input")

    if st.button("Submit Request", type="primary"):
        if not query.strip():
            st.warning("Please enter a request.")
            return
        try:
            with st.spinner("Running Acme Ops Agent..."):
                result = client.submit_request(api_key, query)
            st.session_state["last_result"] = result
        except ApiClientError as exc:
            st.error(str(exc))
            return

    stored_result: dict[str, Any] | None = st.session_state.get("last_result")
    if stored_result:
        st.subheader(f"Status: {stored_result.get('status')}")
        col1, col2, col3 = st.columns(3)
        col1.metric("Confidence", f"{float(stored_result.get('confidence', 0.0)):.2f}")
        col2.metric("Groundedness", f"{float(stored_result.get('groundedness_score', 0.0)):.2f}")
        col3.metric("Latency (ms)", str(stored_result.get("latency_ms", 0)))

        if stored_result.get("warnings"):
            for w in stored_result["warnings"]:
                st.warning(str(w))

        st.markdown("**Answer**")
        st.text(str(stored_result.get("answer", "")))

        with st.expander("Reasoning Steps"):
            for step in stored_result.get("reasoning_steps", []):
                st.text(f"- {step}")

        with st.expander("Citations"):
            for cit in stored_result.get("citations", []):
                st.text(f"[{cit.get('source_id')}] {cit.get('quote_span')}")

        with st.expander("Tool Calls"):
            st.json(stored_result.get("tool_calls", []))


def render_approval_queue_page(client: OpsApiClient, api_key: str, role: str) -> None:
    st.header("Approval Queue (HITL)")
    if role not in {"approver", "admin"}:
        st.info("Approver or Admin role is required to view and decide approvals.")
        return

    try:
        pending = client.list_approvals(api_key, status_filter="PENDING")
    except ApiClientError as exc:
        st.error(str(exc))
        if st.button("Retry"):
            st.rerun()
        return

    if not pending:
        st.success("No pending approvals.")
        return

    for item in pending:
        aid = str(item["approval_id"])
        with st.expander(
            f"{aid} — {item['action_type']} (Risk: {item['risk_level']})", expanded=True
        ):
            st.json(item["payload"])
            edited_str = st.text_area(
                "Edit Payload (JSON)",
                value=json.dumps(item["payload"], indent=2),
                key=f"edit_{aid}",
            )
            reason = st.text_input("Decision Reason (required for rejection)", key=f"reason_{aid}")
            confirm_high = st.checkbox(
                f"Confirm HIGH-risk execution for {aid}", key=f"confirm_{aid}"
            )

            c1, c2 = st.columns(2)
            if c1.button("Approve", key=f"approve_{aid}", type="primary"):
                if item["risk_level"] == "HIGH" and not confirm_high:
                    st.warning("Please check the HIGH-risk confirmation box first.")
                else:
                    try:
                        edited = json.loads(edited_str)
                        res = client.decide_approval(
                            api_key,
                            aid,
                            "APPROVED",
                            reason=reason or "Approved",
                            edited_payload=edited,
                        )
                        st.success(f"Approved {aid}: final status = {res.get('status')}")
                    except Exception as exc:
                        st.error(str(exc))

            if c2.button("Reject", key=f"reject_{aid}"):
                try:
                    res = client.decide_approval(api_key, aid, "REJECTED", reason=reason)
                    st.info(f"Rejected {aid}: final status = {res.get('status')}")
                except ApiClientError as exc:
                    st.error(str(exc))


def render_audit_page(client: OpsApiClient, api_key: str, role: str) -> None:
    st.header("History & Audit Log (PII-Redacted)")
    if role not in {"approver", "admin"}:
        st.info("Approver or Admin role is required to view audit logs.")
        return
    try:
        logs = client.list_audit(api_key)
    except ApiClientError as exc:
        st.error(str(exc))
        return
    if not logs:
        st.info("No audit entries yet.")
        return
    for entry in logs:
        st.text(
            f"[{entry.get('created_at')}] {entry.get('event_type')} | "
            f"trace={entry.get('trace_id')} | {entry.get('summary')}"
        )


def render_eval_page(client: OpsApiClient, api_key: str) -> None:
    st.header("Evaluation Dashboard")
    try:
        data = client.get_eval_report(api_key)
    except ApiClientError as exc:
        st.error(str(exc))
        return
    if not data.get("available"):
        st.info("No evaluation report found yet. Run `python -m eval.run --mode offline`.")
        return
    report = data["report"]
    st.json(report)


def render_status_page(client: OpsApiClient) -> None:
    st.header("System Status")
    try:
        live = client.health_live()
        ready = client.health_ready()
        st.success(f"API Live: {live.get('status')} (v{live.get('version')})")
        st.json(ready)
    except ApiClientError as exc:
        st.error(f"API Down / Unreachable: {exc}")
        if st.button("Retry Health Check"):
            st.rerun()
