"""Single-container supervisor for allinone mode: API on 127.0.0.1:8000, UI on 0.0.0.0:$PORT."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time


def main() -> int:
    port = os.environ.get("PORT", "8501")
    env = os.environ.copy()
    env.setdefault("API_HOST", "127.0.0.1")
    env.setdefault("API_PORT", "8000")
    env.setdefault("API_BASE_URL", "http://127.0.0.1:8000")

    api_cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "src.api.app:app",
        "--host",
        "127.0.0.1",
        "--port",
        "8000",
    ]
    ui_cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        "src/ui/app.py",
        "--server.port",
        port,
        "--server.address",
        "0.0.0.0",  # noqa: S104 - UI must listen publicly in allinone container
        "--server.headless",
        "true",
    ]

    api_proc = subprocess.Popen(api_cmd, env=env)  # noqa: S603
    time.sleep(2)
    ui_proc = subprocess.Popen(ui_cmd, env=env)  # noqa: S603

    def _shutdown(_signum: int, _frame: object) -> None:
        for proc in (ui_proc, api_proc):
            if proc.poll() is None:
                proc.terminate()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)

    while True:
        if api_proc.poll() is not None:
            ui_proc.terminate()
            return api_proc.returncode or 1
        if ui_proc.poll() is not None:
            api_proc.terminate()
            return ui_proc.returncode or 1
        time.sleep(1)


if __name__ == "__main__":
    raise SystemExit(main())
