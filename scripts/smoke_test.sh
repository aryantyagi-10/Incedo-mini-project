#!/usr/bin/env bash
set -euo pipefail

UI_URL="${UI_URL:-http://127.0.0.1:8501}"
echo "Checking Streamlit UI health at ${UI_URL}/_stcore/health ..."
curl -fsS "${UI_URL}/_stcore/health"
echo ""

if [ -n "${API_URL:-}" ]; then
  echo "Checking API readiness at ${API_URL}/health/ready ..."
  curl -fsS "${API_URL}/health/ready"
  echo ""
fi

echo "Smoke test passed."
