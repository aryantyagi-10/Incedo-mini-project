# Acme Cloud API Rate Limits

**Owner:** Platform Engineering

## Rate Limit Quotas
- **Starter Plan:** **60 requests/minute** (burst up to 120 req for 10 seconds).
- **Pro Plan:** **600 requests/minute** (burst up to 1,200 req for 10 seconds).
- **Enterprise Plan:** **5,000 requests/minute** (burst up to 10,000 req for 10 seconds).

## Exceeding Limits
- Requests exceeding quota receive HTTP `429 Too Many Requests` with a `Retry-After` header in seconds.
