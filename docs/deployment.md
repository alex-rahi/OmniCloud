# Review-only infrastructure deployment

Each Terraform root uses a separate state and requires an explicit billable-resource opt-in. Keep the guard false. Use terraform init -backend=false and terraform validate only. Provider credentials are not needed for local simulation. No infrastructure is provisioned by CI.

Before an authorized real deployment, configure approved accounts/projects, remote encrypted state, network ranges, private connectivity, registry identities, database users, storage IAM, ingress controllers and TLS, Redis, external secrets, Cloudflare monitor Host/SNI, and independent fencing. Enable APIs required by each cloud. Review provider schemas and plans, then assign digest-pinned image references to Helm values. Configure Argo CD registered cluster names and approved manual synchronization. Do not use the example values for public production.

For release design: test and scan application source, build images once, sign immutable digests, replicate images to ECR/ACR/Artifact Registry with short-lived credentials, validate signatures, update GitOps digest references in a reviewed commit, manually sync, smoke-test, and rollback by reverting GitOps revision. This release workflow is documented rather than executing on push. The manual validation workflow may consume GitHub Actions minutes if a user chooses to run it.
