# Acme Cloud Security Incident Policy

**Owner:** Priya Nair, CISO (`priya.nair@acmecloud.internal`)

## Classification & Reporting
- Any suspected unauthorized access, credential leak, or data exfiltration must be classified as **P1** immediately.
- Internal security team notification must occur within **1 hour** of detection.
- Customer and regulatory breach notifications (including GDPR Article 33) must be issued within **72 hours** of confirmation.

## Containment Rules
- Revoke compromised API keys or tokens immediately.
- Preserve audit logs for at least **365 days** in immutable storage.
- Never share raw customer PII, secrets, or stack traces in external communications.
