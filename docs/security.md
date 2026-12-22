# Security boundaries

- Never commit secrets, Terraform state or real credentials. Use scoped workload identity and provider-managed secret stores.
- Private clusters, encrypted storage, restricted ingress and least privilege are target controls; the sample network policy is only a starting point.
- OIDC and SSO, external secret operator, per-tenant rate limiting, database migrations, backups, distributed fencing and production security testing are required before public deployment.
- Local password authentication is a demo. The browser stores the token only in memory. Uploads are limited to 1 MiB and served as attachments. Document cleanup and malware scanning are not implemented.
- Platform configuration is review-only; do not run apply with the approval guard enabled. No automated publish, apply or release workflow exists.
