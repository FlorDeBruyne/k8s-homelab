# Ambitie op Kot deployment

The Flux resources are an inactive deployment scaffold, not a validated production release. The API has zero replicas, the Airflow Helm release is suspended, and the application migration job is suspended. Applying the manifests would nevertheless create the namespace, ingress, Helm repository, and both database resources. Do not apply until their effect on existing routing and storage has been reviewed. The Airflow chart decision is recorded in [ADR-0001](../adrs/0001-deploy-airflow-with-official-helm-chart.md).

## Required inputs

- The backend repository's manually dispatched `Publish container images` workflow builds `ghcr.io/supavit-bv/ambitie-op-kot-backend` and `ghcr.io/supavit-bv/ambitie-op-kot-airflow` from the repository default branch. Dispatch it only after publication is authorized and the changes are reviewed and pushed. Both matrix jobs must succeed for the same source revision; their summaries report the pushed image digests. Source-SHA tags can still be overwritten and are not a substitute for digests.
- Replace `:required` in the API deployment and migration job with the same verified backend digest (`@sha256:...`). Set the Airflow chart's `defaultAirflowDigest` to the verified Airflow digest. Do not invent a digest or activate workloads while either placeholder remains. Confirm the images support the cluster nodes' architecture; the workflow currently builds for the hosted runner's native architecture only.
- Confirm GHCR package visibility and permissions. If packages remain private, configure a namespace-scoped read-only image pull secret for both the API pod and the Airflow chart before activation.
- The application database is intended to start empty in its own CloudNativePG cluster. Verify backups and restore procedures before migrations and subsequent releases.
- Provide the following Kubernetes Secrets in `ambitie-op-kot` using the cluster's approved encrypted secret process. Do not put plaintext credentials in Git, command history, or logs.
  - `ambitie-op-kot-api-config`: `DATABASE_URL` for the `ambitie-op-kot-database-rw.ambitie-op-kot.svc.cluster.local` service and `ambitie_op_kot` database, the production `CLERK_FRONTEND_API_URL`, `ENVIRONMENT`, and any required `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`, and `S3_REGION`.
  - `ambitie-op-kot-database-auth`: `username` and `password`, with username `ambitie_op_kot`, for CloudNativePG bootstrap.
  - `airflow-application-database`: `DATABASE_URL` pointing to the application database with a suitably scoped scraper account.
  - `airflow-metadata-database-auth`: `username` and `password`, with username `airflow`, for CloudNativePG bootstrap.
  - `airflow-metadata-connection`: `connection`, a SQLAlchemy PostgreSQL connection URL for the dedicated metadata cluster's read-write service and the `airflow` database. URL-encode credentials where needed.
  - `airflow-fernet-key`: `fernet-key`; `airflow-jwt-secret`: `jwt-secret`; `airflow-api-secret`: `api-secret-key`. Generate independent strong secrets using approved secret handling, and retain the Fernet key securely for recovery.
- Select and test a backup and restore policy for both databases. Both clusters use a single instance and have no backup configuration in these manifests.
- Helm 3.19.4 rendered Airflow chart 1.19.0 with the configured values, including the DAG processor, scheduler, API server, migration job, secret references, and separate 10 GiB Longhorn log claims for scheduler and triggerer. Runtime compatibility with the custom Airflow 3.3.2 image and cluster execution remain unverified.
- Confirm authentication and network controls for any future Airflow access. No public Airflow ingress is configured; do not enable unauthenticated all-admin access. The chart's default user-creation job is disabled.

## Activation order

1. Review the full rendered manifests, secret references, registry access, capacity, and storage. Validate the chart with its pinned version and custom values in a non-production environment.
2. Apply the prerequisites through the approved Flux process. Confirm both database clusters are ready and connectivity is correct. Provision the scraper database role and its required permissions separately; the manifests do not create it. Keep the API scaled to zero and the Airflow release suspended.
3. Back up the application database, then execute a uniquely named one-off job based on the migration template with suspension removed. Confirm `alembic upgrade head` succeeded against the intended database before starting the API or enabling DAGs. A completed Kubernetes Job is not rerun by changing its image; create a new uniquely named migration job for each release. Avoid Flux reconciling a temporary unsuspension of the template.
4. Set API replicas to the desired count in Git. Confirm `/health` and application behavior internally before exposing traffic.
5. Resume the Helm release in Git. The chart's metadata migration hook runs during installation or upgrade; inspect its result and verify the components and both DAGs. DAGs are configured paused at creation: explicitly unpause only after application migration and scraper permissions are verified. Existing DAG pause state is stored in metadata and is not reset by this setting.
6. Configure the existing Cloudflare tunnel's public hostname `api.jongondernemend.be` to reach the cluster nginx ingress, preserving the hostname; verify DNS, TLS, and the route before switching live traffic. The manifests do not change the remotely managed tunnel.
7. Set the Vercel frontend's `NEXT_PUBLIC_API_URL` to `https://api.jongondernemend.be`, redeploy the frontend, and verify browser requests and Clerk authentication. If `API_URL_INTERNAL` is configured, make sure it also points to a reachable production API. Only `https://jongondernemend.be` is allowed by the committed CORS configuration; add other verified origins explicitly if needed.

Airflow's chart defaults and task logging, resource limits, authentication, backup retention, and outbound scraper access need operational review before production. A successful Kustomize render does not prove that the Helm chart renders, that images exist, that secrets match, or that migration, routing, authentication, or scheduled scrapes work.
