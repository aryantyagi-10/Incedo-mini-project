# Acme Cloud Support Playbook

**Owner:** Support Operations

## Duplicate Charge Handling
1. Look up the customer's orders and payment records by `customer_id`.
2. Confirm two `succeeded` payments of identical amount for the same order or billing date within **90 days**.
3. Draft a polite reply confirming eligibility for a **100% refund** of the duplicate charge (processed in **5–7 business days** once approved).
4. Escalate the refund execution to a human **approver** via the Approval Queue.

## Outage Handling
- Verify severity using the Escalation Matrix (`P1` = 15m, `P2` = 30m).
- Create a tracking ticket with idempotency key and notify the Primary On-Call (**Maya Lin**).
