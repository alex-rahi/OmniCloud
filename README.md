# OmniCloud
A multi-cloud enterprise architecture proof of concept with **OmniWorkspace**, a general-purpose application for tasks, structured records, lightweight notes, document uploads and administrative audit history.

**Status: local proof of concept; no live cloud deployment, cost or availability claim.**

## Run locally
Install Docker Compose, copy .env.example to .env, and replace both password placeholders with unique local-only secrets (use URL-safe characters for the PostgreSQL password). Then run:

```sh
docker compose up --build
```

Open http://localhost:3000. Sign in with BOOTSTRAP_EMAIL and BOOTSTRAP_PASSWORD. Use Workspace to create items, upload small files, and edit or delete non-document records. Admin users can add members and view the audit trail. The application stores items per user; messages represent private notes, not a real-time collaboration system.

In Cloud recovery, submit three unsuccessful AWS health probes to simulate Azure activation. Repeat for Azure to simulate GCP activation. Mark a standby data-not-ready to prevent promotion. Mark AWS healthy and explicitly approve failback. This is in-memory and resets when the backend restarts.

## Stack
Next.js / React / TypeScript / Tailwind, FastAPI, PostgreSQL with SQLite test mode, Redis integration, Docker Compose, provider storage adapters, Terraform AWS/Azure/GCP/Cloudflare blueprints, Helm, Argo CD examples, Prometheus/Grafana and an OpenTelemetry collector example.

## Validation
```sh
cd backend
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
cd ..
python scripts/validate.py
```
Manual GitHub Actions workflow offers additional Docker-free frontend and provider-schema validation. No workflows trigger on push; nothing provisions resources.

## Reference designs
- [Architecture](docs/architecture.md)
- [Deployment and release design](docs/deployment.md)
- [Security boundaries](docs/security.md)
- [Disaster recovery runbook](disaster-recovery/runbook.md)

Implemented: local API and UI, persistence adapters, basic admin roles, document storage interface, health endpoints, metrics endpoint, deterministic failover simulator.
Blueprints: managed cloud infrastructure, Cloudflare health pools, Kubernetes chart, Argo CD configuration, observability configuration.
Not implemented or live-tested: cross-cloud replication, real database promotion and fencing, actual multi-cloud routing, cloud ingress controllers, managed Redis resources, OIDC, distributed tracing instrumentation, signed image publishing, budget monitoring, and real load or recovery benchmarks.
