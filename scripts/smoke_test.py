"""End-to-end smoke test script for local, docker-compose, or allinone deployments."""

from __future__ import annotations

import os
import sys

import httpx


def main() -> int:
    ui_url = os.environ.get("UI_URL", "http://127.0.0.1:8501").rstrip("/")
    api_url = os.environ.get("API_URL", "").rstrip("/")
    api_key = os.environ.get("SUBMITTER_API_KEY", "acme-submitter-dev-key-change-me")

    with httpx.Client(timeout=15.0) as client:
        r_ui = client.get(f"{ui_url}/_stcore/health")
        if r_ui.status_code != 200:
            print(f"UI healthcheck failed: {r_ui.status_code}", file=sys.stderr)
            return 1
        print(f"UI healthy: {ui_url}/_stcore/health -> {r_ui.status_code}")

        if api_url:
            r_ready = client.get(f"{api_url}/health/ready")
            if r_ready.status_code != 200:
                print(f"API readiness failed: {r_ready.status_code}", file=sys.stderr)
                return 1
            print(f"API ready: {r_ready.json()}")

            r_req = client.post(
                f"{api_url}/v1/requests",
                headers={"X-API-Key": api_key},
                json={
                    "query": (
                        "Our API had 3 hours of downtime last month on the Pro plan. "
                        "What SLA credit are we liable for?"
                    )
                },
            )
            if r_req.status_code != 200:
                print(f"Sample request failed: {r_req.status_code} {r_req.text}", file=sys.stderr)
                return 1
            data = r_req.json()
            print(f"Sample request status={data['status']} confidence={data['confidence']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
