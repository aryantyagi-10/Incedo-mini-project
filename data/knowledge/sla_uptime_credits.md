# Acme Cloud SLA & Uptime Credits Policy

**Effective Date:** January 1, 2026  
**Owner:** Reliability Engineering

## 1. Monthly Uptime Guarantees
Acme Cloud calculates Monthly Uptime Percentage over a 30-day (43,200-minute) billing month:
`Uptime % = ((43,200 - Downtime Minutes) / 43,200) * 100`

- **Starter Plan ($49/month):** Target uptime 99.5%. **No financial SLA credits** are provided on Starter.
- **Pro Plan ($299/month):** Guaranteed **99.9% Monthly Uptime** (up to 43.2 minutes of downtime per month allowed).
- **Enterprise Plan ($1,499/month):** Guaranteed **99.99% Monthly Uptime** (up to 4.32 minutes of downtime per month allowed).

## 2. Pro Plan SLA Credit Tiers
| Monthly Uptime % | Downtime Equivalent (30-day month) | Service Credit (% of Monthly Fee) |
| :--- | :--- | :--- |
| 99.90% – 100.00% | <= 43.2 minutes | 0% ($0.00) |
| 99.00% – 99.89% | > 43.2 min up to 432 min (7.2 hours) | **10% credit** ($29.90 on $299/mo) |
| 95.00% – 98.99% | > 432 min up to 2,160 min (36 hours) | **25% credit** ($74.75 on $299/mo) |
| Below 95.00% | > 2,160 minutes | **50% credit** ($149.50 on $299/mo) |

## 3. Enterprise Plan SLA Credit Tiers
| Monthly Uptime % | Service Credit (% of Monthly Fee) |
| :--- | :--- |
| 99.99% – 100.00% | 0% ($0.00) |
| 99.50% – 99.98% | **15% credit** ($224.85 on $1,499/mo) |
| Below 99.50% | **30% credit** ($449.70 on $1,499/mo) |

## 4. Claim Window & Exclusions
- Credits must be requested within **30 days** of the end of the affected billing month.
- Scheduled maintenance announced at least **72 hours** in advance is excluded from downtime calculations.
