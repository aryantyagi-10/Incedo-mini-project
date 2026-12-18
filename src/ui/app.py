"""Streamlit multipage entrypoint for Acme Cloud AI Ops Agent."""

from __future__ import annotations

import streamlit as st

from src.ui.client import ApiClientError, OpsApiClient
from src.ui.views import (
    render_approval_queue_page,
    render_audit_page,
    render_eval_page,
    render_status_page,
    render_submit_page,
)


def get_api_client() -> OpsApiClient:
    """Return OpsApiClient, allowing test injection via session_state."""
    injected = st.session_state.get("_test_api_client")
    if isinstance(injected, OpsApiClient):
        return injected
    return OpsApiClient()


def main() -> None:
    st.set_page_config(page_title="Acme Cloud AI Ops Agent", layout="wide")
    client = get_api_client()

    st.sidebar.title("Acme Cloud Ops")
    if "api_key" not in st.session_state:
        st.session_state["api_key"] = ""
    if "user_role" not in st.session_state:
        st.session_state["user_role"] = None

    if not st.session_state["user_role"]:
        st.title("Acme Cloud AI Ops Agent — Sign In")
        key_input = st.text_input("API Key", type="password", key="login_api_key")
        if st.button("Sign In", type="primary"):
            try:
                info = client.whoami(key_input)
                st.session_state["api_key"] = key_input
                st.session_state["user_role"] = info["role"]
                st.rerun()
            except ApiClientError as exc:
                st.error(f"Authentication failed: {exc}")
        render_status_page(client)
        return

    role = str(st.session_state["user_role"])
    api_key = str(st.session_state["api_key"])
    st.sidebar.success(f"Role: {role}")
    if st.sidebar.button("Sign Out"):
        st.session_state["api_key"] = ""
        st.session_state["user_role"] = None
        st.session_state.pop("last_result", None)
        st.rerun()

    page = st.sidebar.radio(
        "Navigation",
        [
            "Submit Request",
            "Approval Queue",
            "History & Audit",
            "Evaluation Dashboard",
            "System Status",
        ],
    )

    if page == "Submit Request":
        render_submit_page(client, api_key)
    elif page == "Approval Queue":
        render_approval_queue_page(client, api_key, role)
    elif page == "History & Audit":
        render_audit_page(client, api_key, role)
    elif page == "Evaluation Dashboard":
        render_eval_page(client, api_key)
    else:
        render_status_page(client)


if __name__ == "__main__":
    main()
