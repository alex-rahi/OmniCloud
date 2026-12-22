# Multi-cloud recovery runbook (design only)

1. Cloudflare checks HTTPS /health/ready for AWS, Azure, GCP. The endpoint must be reachable from monitor regions and use the correct Host/SNI. Require independent corroboration and check database role before routing.
2. If active origin fails, stop writes using a durable fencing token/lease outside the failed region. If fencing cannot be proven, stay read-only or unavailable.
3. Verify destination PostgreSQL replication lag and reconcile immutable object checksums and session data. Reject a promotion if data freshness exceeds the approved RPO or if the old writer cannot be fenced.
4. Promote the standby via a provider-specific, separately reviewed operator procedure. Verify schema, database write permissions and storage accessibility; only then enable readiness and routing.
5. Confirm user workflows and track observed RTO/RPO. Cloudflare can route to its fallback pool when all pools are unhealthy; the standby application must reject all writes without a valid fencing lease. Do not depend on Cloudflare alone for write safety.
6. Failback requires explicit operator approval, reverse synchronization and fencing of the current writer. Do not assume zero data loss.

The local simulator uses a single process lock and three failed probes. It is intentionally not a distributed fencing service and never changes real DNS or databases. Cross-cloud replication is an architecture requirement, not an implemented managed-database feature.
