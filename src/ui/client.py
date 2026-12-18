"""HTTP-only API client for Streamlit UI (never imports agent, LLM, or DB modules)."""

from __future__ import annotations

import os
from typing import Any

import httpx


class ApiClientError(RuntimeError):
    """Raised when the API returns an error or is unreachable."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class OpsApiClient:
    """Thin authenticated HTTP client communicating with the FastAPI backend."""

    def __init__(
        self,
        base_url: str | None = None,
        timeout_seconds: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = (
            base_url or os.environ.get("API_BASE_URL", "http://127.0.0.1:8000")
        ).rstrip("/")
        self.timeout = timeout_seconds
        self._transport = transport

    def _request(
        self,
        method: str,
        path: str,
        api_key: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> Any:
        headers: dict[str, str] = {"Accept": "application/json"}
        if api_key:
            headers["X-API-Key"] = api_key
        try:
            with httpx.Client(
                base_url=self.base_url, timeout=self.timeout, transport=self._transport
            ) as client:
                resp = client.request(method, path, headers=headers, json=json_body)
        except httpx.TimeoutException as exc:
            raise ApiClientError("API request timed out. Please retry.") from exc
        except httpx.RequestError as exc:
            raise ApiClientError(f"API is currently unreachable: {type(exc).__name__}") from exc

        if resp.status_code >= 400:
            try:
                detail = resp.json().get("detail", resp.text)
            except Exception:
                detail = resp.text
            raise ApiClientError(f"API error ({resp.status_code}): {detail}", resp.status_code)
        return resp.json()

    def whoami(self, api_key: str) -> dict[str, Any]:
        return dict(self._request("GET", "/v1/auth/whoami", api_key=api_key))

    def submit_request(self, api_key: str, query: str) -> dict[str, Any]:
        return dict(
            self._request("POST", "/v1/requests", api_key=api_key, json_body={"query": query})
        )

    def list_approvals(
        self, api_key: str, status_filter: str | None = None
    ) -> list[dict[str, Any]]:
        suffix = f"?status={status_filter}" if status_filter else ""
        return list(self._request("GET", f"/v1/approvals{suffix}", api_key=api_key))

    def decide_approval(
        self,
        api_key: str,
        approval_id: str,
        decision: str,
        reason: str = "",
        edited_payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {"decision": decision, "reason": reason}
        if edited_payload is not None:
            body["edited_payload"] = edited_payload
        return dict(
            self._request(
                "POST", f"/v1/approvals/{approval_id}/decide", api_key=api_key, json_body=body
            )
        )

    def list_audit(self, api_key: str, limit: int = 50) -> list[dict[str, Any]]:
        return list(self._request("GET", f"/v1/audit?limit={limit}", api_key=api_key))

    def get_eval_report(self, api_key: str) -> dict[str, Any]:
        return dict(self._request("GET", "/v1/eval", api_key=api_key))

    def health_live(self) -> dict[str, Any]:
        return dict(self._request("GET", "/health/live"))

    def health_ready(self) -> dict[str, Any]:
        return dict(self._request("GET", "/health/ready"))
