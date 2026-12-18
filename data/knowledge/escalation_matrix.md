# Acme Cloud Incident Escalation Matrix

**Owner:** Site Reliability Engineering (SRE)

## Severity Definitions & Response SLAs
| Severity | Impact | Initial Response SLA | Escalation Path |
| :--- | :--- | :--- | :--- |
| **P1 (Critical)** | Complete production outage, data loss risk, or security breach | **15 minutes** | Primary On-Call -> VP Engineering (David Kim) + CISO (Priya Nair) |
| **P2 (High)** | Major feature degraded (e.g., login outage, API 5xx > 5%) affecting multiple customers | **30 minutes** | Primary On-Call (Maya Lin) -> Secondary On-Call (Marcus Vance) |
| **P3 (Medium)** | Single-customer issue or non-critical bug with workaround | **4 hours** | Support Tier 2 -> Product Engineering |
| **P4 (Low)** | Minor UI defect, documentation request, or general question | **1 business day** | Support Tier 1 |

## Notification Rules
- **P1 and P2 incidents** require creating a tracking ticket immediately and notifying the **Primary On-Call engineer** via `#inc-ops` and email.
- If Primary On-Call does not acknowledge within **10 minutes** (P1) or **20 minutes** (P2), escalate to Secondary On-Call.
