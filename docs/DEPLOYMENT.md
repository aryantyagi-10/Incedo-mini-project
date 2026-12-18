# Deployment Guide (Free Docker Hosting — Docs Only)

> **Important:** Do NOT deploy automatically. Follow these steps only when ready to deploy.

Both targets use the **`allinone`** Docker target (`Dockerfile --target allinone`), where `scripts/allinone_launcher.py` runs FastAPI privately on `127.0.0.1:8000` and Streamlit publicly on `0.0.0.0:$PORT`. The API is never exposed externally.

---

## 1. Render (Free Docker Web Service)

- **Verified Free-Tier Limits:**
  - **RAM / CPU:** 512 MB RAM, 0.1 CPU (fits our measured ~286 MB API RSS + Streamlit).
  - **Monthly Allowance:** 750 free instance hours/month per workspace.
  - **Spin-Down & Cold Starts:** Spins down after **15 minutes** of inactivity; cold start takes ~1 minute.
  - **Filesystem:** Ephemeral disk (wiped on restart/spin-down). Startup automatically re-seeds SQLite and rebuilds the knowledge index.
  - **WebSockets:** Supported natively for Streamlit.

- **Configuration:**
  1. Create a new **Web Service** on Render connected to your GitHub repo.
  2. **Environment:** `Docker`
  3. **Docker Build Target:** `allinone` (or set `DOCKER_BUILD_TARGET=allinone` / use a wrapper Dockerfile).
  4. **Health Check Path:** `/_stcore/health`
  5. **Environment Variables:**
     - `APP_ENV=production`
     - `LLM_PROVIDER=gemini` (or `groq`, or `fake` for demo)
     - `GEMINI_API_KEY=<your-key>` (if using Gemini)
     - `API_KEY_PEPPER=<strong-random-hex>`
     - `SUBMITTER_API_KEY=<strong-random-key>`
     - `APPROVER_API_KEY=<strong-random-key>`
     - `ADMIN_API_KEY=<strong-random-key>`

---

## 2. Hugging Face Spaces (Docker SDK)

- **Verified Free-Tier Specs (`CPU Basic`):**
  - **RAM / CPU / Disk:** 16 GB RAM, 2 vCPUs, 50 GB ephemeral storage.
  - **Inactivity Sleep:** Pauses after **48 hours** of no traffic (~30–60s cold start).
  - **Port:** Default `7860` (`PORT=7860` or `app_port: 8501` in Space `README.md` YAML frontmatter).
  - **Non-Root:** HF Spaces runs containers as non-root; our `Dockerfile` uses `appuser` (UID `10001`) and `HOME=/tmp`.

- **Configuration:**
  1. Create a Space with **SDK: Docker**.
  2. Set `PORT=8501` (or `app_port: 8501` in Space `README.md` frontmatter).
  3. Add Secrets in Space Settings (`API_KEY_PEPPER`, `SUBMITTER_API_KEY`, `APPROVER_API_KEY`, `ADMIN_API_KEY`, `GEMINI_API_KEY` / `GROQ_API_KEY`).

---

## 3. Post-Deploy Smoke Test

Run [`scripts/smoke_test.sh`](../scripts/smoke_test.sh) against your deployed URL:

```bash
UI_URL="https://your-service.onrender.com" bash scripts/smoke_test.sh
```
