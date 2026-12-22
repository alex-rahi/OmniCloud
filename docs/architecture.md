# Architecture

```mermaid
flowchart TD
 U[Users] --> CF[Cloudflare DNS / WAF / global health and routing]
 CF --> AWS[AWS ALB / EKS]
 CF --> AZ[Azure Application Gateway / AKS]
 CF --> GCP[GCP HTTPS LB / GKE]
 AWS --> ADB[PostgreSQL / S3 / Redis]
 AZ --> ZDB[PostgreSQL / Blob / Redis]
 GCP --> GDB[Cloud SQL / Cloud Storage / Redis]
 CI[GitHub Actions: test, scan, package] --> R[Cloud registries ECR / ACR / Artifact Registry]
 R -. images .-> AWS
 R -. images .-> AZ
 R -. images .-> GCP
 Git[Desired configuration] --> AR[Argo CD and Helm]
 AR -. delivery .-> AWS
 AR -. delivery .-> AZ
 AR -. delivery .-> GCP
```

The app is portable; managed database and object-storage semantics are not interchangeable. AWS is the proposed primary, Azure secondary, GCP tertiary. Terraform contains review-only baseline resources; ingress controller, cloud-managed Redis, cloud identity, private DNS and firewall integration require project-specific work. Application Gateway/ALB/GCP HTTPS load balancers are intended ingress endpoints, not provisioned by the baseline. Cloudflare connects to healthy origins; it is not an infrastructure provisioner or database failover controller.

Local Compose uses PostgreSQL, Redis and local file storage. Backend tests use SQLite to run without Docker. The frontend uses a relative API URL and Next.js rewrites. Auth uses password hashes and expiring opaque sessions. Real production should use externally managed OIDC, login rate limiting and secure session management.
