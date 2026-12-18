"""Lightweight regex-based secret scanner for pre-commit and CI."""

from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    "htmlcov",
    "node_modules",
}

SKIP_FILES = {
    ".env.example",
    "check_secrets.py",
}

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("Google AI Studio API Key", re.compile(r"AIza[0-9A-Za-z\-_]{35}")),
    ("Groq API Key", re.compile(r"gsk_[0-9A-Za-z]{20,}")),
    ("OpenAI-style Secret Key", re.compile(r"sk-[0-9A-Za-z]{20,}")),
    ("GitHub Token", re.compile(r"gh[pousr]_[0-9A-Za-z]{36}")),
    ("AWS Access Key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("Private Key Block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]


def scan_repo(root: pathlib.Path = ROOT) -> list[str]:
    """Scan tracked/source files for accidental hardcoded secrets."""
    findings: list[str] = []
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.name in SKIP_FILES or path.name == ".env":
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for label, pattern in PATTERNS:
            for match in pattern.finditer(text):
                line_no = text[: match.start()].count("\n") + 1
                rel = path.relative_to(root)
                findings.append(f"{rel}:{line_no}: potential {label}")
    return findings


def main() -> int:
    findings = scan_repo()
    if findings:
        print("Secret scan FAILED! Potential secrets detected:", file=sys.stderr)
        for item in findings:
            print(f"  - {item}", file=sys.stderr)
        return 1
    print("Secret scan passed: 0 findings.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
