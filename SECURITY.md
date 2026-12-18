# Security Policy

## Reporting a Vulnerability

If you discover a security vulnerability in **Acme Cloud AI Ops Agent**, please report it responsibly:

1. **Do not** open a public GitHub issue for security vulnerabilities.
2. Email the maintainers or use GitHub Private Vulnerability Reporting on `<OWNER>/<REPO>` (replace with your repository).
3. Include a clear description, reproduction steps, and potential impact.

We aim to acknowledge reports within **48 hours** and provide a remediation timeline within **5 business days**.

## Security Controls Summary
- Never commit `.env` files or API keys (`scripts/check_secrets.py` + pre-commit hook).
- All `HIGH`-risk actions (`send_email`, `issue_refund`) require authenticated human approval (`approver` or `admin` role).
- See [docs/SECURITY.md](docs/SECURITY.md) for the full STRIDE threat model and test mapping.
