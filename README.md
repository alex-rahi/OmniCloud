# OmniCloud
A multi-cloud enterprise architecture proof of concept with **OmniWorkspace**, a general-purpose application for tasks, structured records, lightweight notes, document uploads and administrative audit history.

**Status: local proof of concept; no live cloud deployment, cost or availability claim.**

## Multi-cloud architecture

The following diagrams show the **target architecture**, not a live deployment. Cloudflare monitors each origin's HTTPS readiness endpoint and selects an eligible pool in priority order. Database promotion and fencing must be completed independently before a standby becomes ready.

```mermaid
flowchart TB
    U["Users"] --> CF["Cloudflare<br/>DNS · CDN · WAF · Global Load Balancer"]
    CF -->|"Priority 1"| ALB
    CF -. "Priority 2 · Failover" .-> AG
    CF -. "Priority 3 · Failover" .-> GLB

    subgraph AWS["AWS · Primary"]
      direction TB
      ALB["Application Load Balancer"] --> EKS["EKS · Kubernetes"]
      EKS --> APPA["Next.js + FastAPI"]
      APPA --> RDS["RDS PostgreSQL"]
      APPA --> S3["S3 Object Storage"]
      APPA --> RA["ElastiCache · Redis"]
    end
    subgraph AZ["Microsoft Azure · Secondary"]
      direction TB
      AG["Application Gateway"] --> AKS["AKS · Kubernetes"]
      AKS --> APPZ["Next.js + FastAPI"]
      APPZ --> AZDB["Azure PostgreSQL"]
      APPZ --> BLOB["Blob Storage"]
      APPZ --> RZ["Azure Managed Redis"]
    end
    subgraph GCP["Google Cloud · Tertiary"]
      direction TB
      GLB["Cloud Load Balancing"] --> GKE["GKE · Kubernetes"]
      GKE --> APPG["Next.js + FastAPI"]
      APPG --> SQL["Cloud SQL PostgreSQL"]
      APPG --> GCS["Cloud Storage"]
      APPG --> RG["Memorystore · Redis"]
    end

    RDS -. "Proposed replication" .-> AZDB
    RDS -. "Proposed replication" .-> SQL
    EKS -. metrics .-> OBS["Prometheus · Grafana · OpenTelemetry"]
    AKS -. metrics .-> OBS
    GKE -. metrics .-> OBS

    classDef edge fill:#fff0d9,stroke:#e58a16,color:#6b3600
    classDef aws fill:#fff5e5,stroke:#d97706,color:#623800
    classDef azure fill:#e7f3ff,stroke:#1674c9,color:#103c6a
    classDef gcp fill:#e7f7ec,stroke:#22834b,color:#17482b
    classDef obs fill:#f0eaff,stroke:#7856b8,color:#43286e
    class CF edge
    class ALB,EKS,APPA,RDS,S3,RA aws
    class AG,AKS,APPZ,AZDB,BLOB,RZ azure
    class GLB,GKE,APPG,SQL,GCS,RG gcp
    class OBS obs
```

## Routing strategy and automatic failover

OmniCloud is designed around a **priority-based active-passive routing strategy with health-based automatic failover**. Cloudflare acts as the independent global traffic manager in front of AWS, Azure and Google Cloud (GCP).

A routing strategy is a policy that determines which destination receives incoming traffic. In an active-passive deployment, the primary environment receives production traffic while secondary and tertiary environments remain on standby until they are needed.

| Priority | Cloud provider | Ingress | Kubernetes | Normal operating role |
| --- | --- | --- | --- | --- |
| 1 | AWS | Application Load Balancer (ALB) | EKS | Active / primary |
| 2 | Azure | Application Gateway | AKS | Passive / secondary |
| 3 | GCP | HTTPS Load Balancer | GKE | Passive / tertiary |

### Health-based traffic steering

The intended traffic path is **End user → Cloudflare Global Load Balancer → selected cloud's application ingress → Kubernetes application workloads**.

Cloudflare determines which cloud origin should receive traffic. Each provider's application ingress distributes requests to its local application workloads. The application remains accessible through the same public hostname when the selected cloud origin changes.

The [Cloudflare Terraform blueprint](infrastructure/terraform/cloudflare/main.tf.json) defines origin pools in AWS → Azure → GCP order and sets the steering policy to `off` (ordered pool failover). The intended health monitor configuration is:

| Monitor setting | Configured value |
| --- | --- |
| Protocol | HTTPS |
| Request method | GET |
| Readiness endpoint | `/health/ready` |
| Expected HTTP response | 200 OK |
| Check interval | 60 seconds |
| Request timeout | 5 seconds |
| Retries | 2 additional attempts |
| Minimum healthy origins per pool | 1 |

A successful readiness response indicates that the application is available to serve requests. An unexpected response code, such as HTTP 503, or a timeout indicates a failed check. Cloudflare evaluates origin and pool health and diverts traffic from an unhealthy active pool to the next healthy pool in order. The configured interval is not a guaranteed recovery time.

### Failover sequence

1. **Normal operation:** Cloudflare sends application traffic to AWS while monitoring all configured origins.
2. **Failure detection:** The AWS readiness endpoint fails its configured health criteria.
3. **Standby readiness:** The disaster recovery process must independently verify data availability, fence the old database writer, and safely promote the standby database as needed.
4. **Secondary activation:** If Azure is ready, Cloudflare can direct traffic to Azure instead of AWS.
5. **Tertiary activation:** If Azure is unavailable, the next ready origin is GCP.
6. **Recovery and failback:** Returning traffic to a recovered primary must be coordinated with database readiness and safe writer ownership.

```mermaid
flowchart TD
    CF[Cloudflare Global Load Balancer] --> A{AWS pool healthy?}
    A -->|Yes| AWS[AWS primary]
    A -->|No| B{Azure pool healthy?}
    B -->|Yes| AZ[Azure secondary]
    B -->|No| C{GCP pool healthy?}
    C -->|Yes| GCP[GCP tertiary]
    C -->|No| FAIL[All pools unhealthy / last-resort fallback]
```

**Last-resort behavior:** GCP is also the configured Cloudflare fallback pool. If every pool is unhealthy, traffic may still be sent to GCP regardless of its monitor status; requests may fail. The fallback designation does not make an unavailable application healthy. A production implementation must ensure applications reject unsafe requests and coordinate failback before making a recovered writer eligible.

### Routing strategy comparison

| Strategy | Description |
| --- | --- |
| Active-passive | One active environment serves normal traffic; standby environments take over when eligible. |
| Active-active | Multiple environments serve production traffic simultaneously. |
| Round-robin | Cycles through available destinations. |
| Weighted | Allocates traffic according to configured relative weights. |
| Latency-based | Selects destinations based on measured latency. |
| Geographic | Selects destinations according to user location and geographic rules. |

Active-passive routing is the chosen design for OmniCloud because it provides a deterministic failover order and simplifies single-writer database ownership compared with active-active multi-cloud writes. It requires prepared standby infrastructure and a separate data recovery strategy.

### Local failover simulation versus target deployment

The [Python failover simulator](backend/app/failover.py) models the same priority order locally. Three consecutive failed health probes trigger simulated failover; loss of active data readiness can also trigger an immediate switch. The next destination must be healthy and data-ready, and failback requires explicit approval in the simulator. The simulator does not call cloud APIs, and its three-probe threshold is separate from the Cloudflare monitor's retry settings.

Cloudflare handles external health monitoring and traffic steering, but does not automatically provision standby infrastructure, replicate databases or promote a database writer. The Cloudflare configuration is a review-only infrastructure blueprint, with billable provisioning disabled by default. Live cross-cloud failover and recovery have not been deployed or validated.

Reference: [Cloudflare pool health and failover](https://developers.cloudflare.com/load-balancing/understand-basics/health-details/) · [OmniCloud disaster recovery runbook](disaster-recovery/runbook.md).

## CI/CD and GitOps delivery

```mermaid
flowchart TD
    DEV["Developer"] --> GIT["GitHub · Source Code"]
    GIT --> CI["GitHub Actions · Test · Scan · Build"]
    CI --> IMG["Docker Images · Immutable Digests"]
    IMG --> ECR["Amazon ECR"]
    IMG --> ACR["Azure ACR"]
    IMG --> GAR["Google Artifact Registry"]
    CI --> CONFIG["Reviewed GitOps Configuration"]
    CONFIG --> ARGO["Argo CD · Helm"]
    ARGO --> EKS["AWS EKS"]
    ARGO --> AKS["Azure AKS"]
    ARGO --> GKE["Google GKE"]
    ECR -. Image pull .-> EKS
    ACR -. Image pull .-> AKS
    GAR -. Image pull .-> GKE
    TF["Terraform · Infrastructure as Code"] -. Provisioning .-> EKS
    TF -. Provisioning .-> AKS
    TF -. Provisioning .-> GKE
    TF -. Provisioning .-> CF["Cloudflare · Load Balancing"]
```

The image publishing and infrastructure provisioning paths are proposed release steps; the repository's manual validation workflow does not execute them.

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
