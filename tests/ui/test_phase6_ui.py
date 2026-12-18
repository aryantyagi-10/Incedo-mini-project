"""Phase 6 UI tests using Streamlit AppTest: login, submit, approval, errors, XSS escaping."""

from __future__ import annotations

import pathlib

import httpx
import pytest
from src.ui.client import OpsApiClient
from streamlit.testing.v1 import AppTest


def _make_mock_client(fail_mode: bool = False, xss_answer: bool = False) -> OpsApiClient:
    def _handler(request: httpx.Request) -> httpx.Response:
        if fail_mode:
            raise httpx.ConnectError("Connection refused")
        path = request.url.path
        key = request.headers.get("X-API-Key", "")

        if path == "/health/live":
            return httpx.Response(200, json={"status": "ok", "version": "0.1.0"})
        if path == "/health/ready":
            return httpx.Response(200, json={"status": "ready", "checks": {"database": True}})
        if path == "/v1/auth/whoami":
            if key == "approver-key":
                return httpx.Response(200, json={"role": "approver", "key_id": "k-apr"})
            if key == "submitter-key":
                return httpx.Response(200, json={"role": "submitter", "key_id": "k-sub"})
            return httpx.Response(401, json={"detail": "Invalid API key"})
        if path == "/v1/requests":
            ans = (
                "<script>alert('xss')</script> Pro SLA credit is $29.90."
                if xss_answer
                else "Pro SLA credit is $29.90."
            )
            return httpx.Response(
                200,
                json={
                    "request_id": "REQ-1",
                    "status": "COMPLETED",
                    "summary": "SLA credit $29.90",
                    "answer": ans,
                    "reasoning_steps": ["intake", "verify"],
                    "citations": [
                        {"source_id": "sla_uptime_credits.md#chunk-1", "quote_span": "10% credit"}
                    ],
                    "tool_calls": [],
                    "confidence": 0.92,
                    "groundedness_score": 0.95,
                    "warnings": [],
                    "latency_ms": 12,
                },
            )
        if path == "/v1/approvals":
            return httpx.Response(
                200,
                json=[
                    {
                        "approval_id": "APR-99",
                        "action_type": "send_email",
                        "risk_level": "HIGH",
                        "payload": {
                            "to": "maya.lin@acmecloud.internal",
                            "subject": "P2",
                            "body": "Outage",
                        },
                    }
                ],
            )
        if path == "/v1/approvals/APR-99/decide":
            return httpx.Response(200, json={"status": "COMPLETED"})
        return httpx.Response(404, json={"detail": "Not found"})

    return OpsApiClient(base_url="http://testserver", transport=httpx.MockTransport(_handler))


@pytest.mark.ui
def test_ui_login_submit_and_xss_escaping() -> None:
    # Ensure no unsafe_allow_html=True exists anywhere in src/ui
    for py_file in pathlib.Path("src/ui").rglob("*.py"):
        assert "unsafe_allow_html=True" not in py_file.read_text(encoding="utf-8")

    at = AppTest.from_file(str(pathlib.Path("src/ui/app.py").resolve()))
    at.session_state["_test_api_client"] = _make_mock_client(xss_answer=True)
    at.run()

    # Invalid login
    at.text_input(key="login_api_key").set_value("bad-key")
    at.button[0].click().run()
    assert len(at.error) >= 1

    # Valid submitter login
    at.text_input(key="login_api_key").set_value("submitter-key")
    at.button[0].click().run()
    assert at.session_state["user_role"] == "submitter"

    # Submit request & check XSS payload rendered safely in st.text (not HTML)
    at.text_area(key="submit_query_input").set_value("Check Pro 3h downtime SLA")
    for btn in at.button:
        if btn.label == "Submit Request":
            btn.click().run()
            break
    assert at.session_state["last_result"]["status"] == "COMPLETED"
    assert any("<script>alert('xss')</script>" in t.value for t in at.text)


@pytest.mark.ui
def test_ui_approval_flow_and_api_down_banner() -> None:
    at = AppTest.from_file(str(pathlib.Path("src/ui/app.py").resolve()))
    at.session_state["_test_api_client"] = _make_mock_client()
    at.session_state["api_key"] = "approver-key"
    at.session_state["user_role"] = "approver"
    at.run()

    # Navigate to Approval Queue
    at.sidebar.radio[0].set_value("Approval Queue").run()
    assert len(at.expander) >= 1

    # Clicking Approve without confirmation checkbox shows warning
    for btn in at.button:
        if btn.label == "Approve":
            btn.click().run()
            break
    assert any("confirmation" in w.value.lower() for w in at.warning)

    # Check confirmation and approve
    at.checkbox(key="confirm_APR-99").check().run()
    for btn in at.button:
        if btn.label == "Approve":
            btn.click().run()
            break
    assert any("Approved APR-99" in s.value for s in at.success)

    # API down state on System Status
    at.session_state["_test_api_client"] = _make_mock_client(fail_mode=True)
    at.sidebar.radio[0].set_value("System Status").run()
    assert any("unreachable" in e.value.lower() for e in at.error)
