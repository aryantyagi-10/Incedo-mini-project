# =============================================================================
# Multi-stage Dockerfile: targets `api`, `ui`, and `allinone`
# =============================================================================
FROM python:3.11.11-slim AS builder

WORKDIR /build
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md ./
COPY src/ src/
COPY eval/ eval/
RUN python -m pip install --no-cache-dir --upgrade pip \
    && pip wheel --no-cache-dir --wheel-dir /wheels .

# -----------------------------------------------------------------------------
FROM python:3.11.11-slim AS base

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOME=/tmp

RUN groupadd --gid 10001 appgroup \
    && useradd --uid 10001 --gid appgroup --shell /bin/false --create-home appuser \
    && mkdir -p /app/data/db /app/data/index /app/eval/reports \
    && chown -R appuser:appgroup /app

COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels acme-ops-agent \
    && rm -rf /wheels

COPY --chown=appuser:appgroup src/ src/
COPY --chown=appuser:appgroup data/knowledge/ data/knowledge/
COPY --chown=appuser:appgroup eval/ eval/
COPY --chown=appuser:appgroup scripts/allinone_launcher.py scripts/allinone_launcher.py

USER appuser

# -----------------------------------------------------------------------------
FROM base AS api
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready')"
CMD ["python", "-m", "uvicorn", "src.api.app:app", "--host", "0.0.0.0", "--port", "8000"]

# -----------------------------------------------------------------------------
FROM base AS ui
ENV PORT=8501
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8501\")}/_stcore/health')"
CMD ["sh", "-c", "python -m streamlit run src/ui/app.py --server.port ${PORT:-8501} --server.address 0.0.0.0 --server.headless true"]

# -----------------------------------------------------------------------------
FROM base AS allinone
ENV PORT=8501
EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8501\")}/_stcore/health')"
CMD ["python", "scripts/allinone_launcher.py"]
