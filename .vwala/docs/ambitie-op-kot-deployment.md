# Ambitie op Kot deployment

The Flux resources are not a validated production release. The API manifest requests one replica; the Airflow Helm release is configured for reconciliation and the application migration job is suspended. Applying the manifests can create or change the namespace, API workload, ingress, Helm repository, and both database resources, and can install Airflow and run its metadata migration. Do not apply until their effect on existing workloads, routing, and storage has been reviewed. The Airflow chart decision is recorded in [ADR-0001](../adrs/0001-deploy-airflow-with-official-helm-chart.md).

## Required inputs

- GitHub Actions run `47582219081` published both images from source revision `326ec6742773b2205cba141280ceb279ab17b37e`. The API deployment and migration job pin `ghcr.io/supavit-bv/ambitie-op-kot-backend@sha256:ae389f96a53e1bdc1b9a2a76edab4c30e260e48b892b2efecd7294befd160582`; the Airflow release pins `ghcr.io/supavit-bv/ambitie-op-kot-airflow@sha256:e975ad442fba5752ebe46f81798aa923e69aa8e9b99417749dc663df8f1e6be1`.
- For future releases, the backend repository's manually dispatched `Publish container images` workflow builds both images from the repository default branch. Dispatch it only after publication is authorized and the changes are reviewed and pushed. Both matrix jobs must succeed for the same source revision; their summaries report the pushed image digests. Update both backend references and the Airflow chart's `defaultAirflowDigest` with the verified digests. Source-SHA tags can still be overwritten and are not a substitute for digests. Confirm the images support the cluster nodes' architecture; the workflow currently builds for the hosted runner's native architecture only.
- Both GHCR packages are private and anonymous pulls failed. The API deployment, migration job, and Airflow chart reference the namespace-scoped `ambitie-op-kot-ghcr` image pull secret. Its encrypted manifest is included in Kustomize; verify that its credentials can read both packages.
- The application database is intended to start empty in its own CloudNativePG cluster. Verify backups and restore procedures before migrations and subsequent releases.
- Provide the following Kubernetes Secrets in `ambitie-op-kot` using the cluster's approved encrypted secret process. Do not put plaintext credentials in Git, command history, or logs.
  - `ambitie-op-kot-api-config`: `DATABASE_URL` for the `ambitie-op-kot-database-rw.ambitie-op-kot.svc.cluster.local` service and `ambitie_op_kot` database, the production `CLERK_FRONTEND_API_URL`, `ENVIRONMENT`, and any required `S3_ENDPOINT_URL`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET_NAME`, and `S3_REGION`.
  - `ambitie-op-kot-database-auth`: `username` and `password`, with username `ambitie_op_kot`, for CloudNativePG bootstrap.
  - `airflow-application-database`: `DATABASE_URL` pointing to the application database with a suitably scoped scraper account. The secret also contains `username` and `password`; the URL must use the same credentials.
  - `airflow-metadata-database-auth`: `username` and `password`, with username `airflow`, for CloudNativePG bootstrap.
  - `airflow-metadata-connection`: `connection`, a SQLAlchemy PostgreSQL connection URL for the dedicated metadata cluster's read-write service and the `airflow` database. URL-encode credentials where needed.
  - `airflow-fernet-key`: `fernet-key`; `airflow-jwt-secret`: `jwt-secret`; `airflow-api-secret`: `api-secret-key`. Generate independent strong secrets using approved secret handling, and retain the Fernet key securely for recovery.
- Select and test a backup and restore policy for both databases. Both clusters use a single instance and have no backup configuration in these manifests.
- Helm 3.19.4 rendered Airflow chart 1.19.0 with the configured values and the pinned Airflow image digest, including the DAG processor, scheduler, API server, migration job, secret references, and separate 10 GiB Longhorn log claims for scheduler and triggerer. Runtime compatibility with the custom Airflow 3.3.2 image and cluster execution remain unverified.
- Airflow chart 1.19.0 configures FAB authentication by default, and the pinned image has been checked for the FAB provider. No public Airflow ingress is configured; do not enable unauthenticated all-admin access. The chart's default user-creation job is disabled.

The five Airflow runtime secret manifest paths are included in Kustomize. Inclusion does not validate their names, keys, values, encryption, or presence in the cluster. Review those separately through the approved secret process without exposing their contents.

## Airflow release readiness

The Airflow chart runs metadata migrations as a post-install and post-upgrade Helm hook. Flux skips waiting for workload readiness during both actions so that the hook can run while Airflow init containers wait for migrations. Helm still waits for the hook to complete, but a successful HelmRelease does not establish that the Airflow workloads are ready or healthy.

After an install or upgrade, inspect `kubectl -n ambitie-op-kot describe helmrelease airflow` for the action and hook result, then check `kubectl -n ambitie-op-kot get deployments,statefulsets,pods` and investigate any unready workloads. A successful migration hook Job is deleted by the chart, so its absence from `kubectl get jobs` does not prove that it failed to run. If the hook fails, inspect the Job and its pod logs without exposing credentials. Verify the API server and scheduler independently before using Airflow.

## Scraper database role

The two scraper loaders at published backend revision `326ec6742773b2205cba141280ceb279ab17b37e` read and insert or update `events`, `hotspots`, and `hotspot_sources`. They do not delete records or migrate the schema. Their source and relevant migration blobs were compared with that GitHub revision. Reassess grants for each new image and verify the actual migrated schema before applying them.

After an approved application migration, provision a dedicated login role whose name and password match `airflow-application-database`. Prefer the installed CloudNativePG version's declarative role management with its supported password Secret if that process is approved; verify its version-specific requirements and reconciliation behavior first. Otherwise, an authorized database administrator can create a non-superuser login role and set its password using an interactive `psql` `\password` prompt over a protected connection. Do not pass passwords in SQL files, command arguments, shell history, or logs. Review database statement logging and secret access before provisioning. Do not use the application owner as the scraper.

As the table owner or a suitably authorized administrator, after confirming the role, schema, tables and actual sequence names, apply grants equivalent to the following, replacing `scraper` with the chosen role identifier:

```sql
GRANT CONNECT ON DATABASE ambitie_op_kot TO scraper;
GRANT USAGE ON SCHEMA public TO scraper;
GRANT SELECT, INSERT, UPDATE ON TABLE public.events, public.hotspots, public.hotspot_sources TO scraper;
GRANT USAGE ON SEQUENCE public.events_id_seq, public.hotspots_id_seq, public.hotspot_sources_id_seq TO scraper;
```

Inspect effective privileges, including `PUBLIC` and role memberships. Do not grant table ownership, schema creation, deletion, or blanket future-object privileges without a separate requirement. Verify inserts and updates against a disposable migrated database with the scraper identity; sequence names and grants may need adjustment if the actual schema differs.

## Airflow administrator bootstrap

The chart defaults to FAB authentication and a ClusterIP API service, while the release disables the chart's create-user job. Do not enable that job with its defaults: its arguments include a default password. ClusterIP is reachable from within the cluster, and port-forwarding is not authentication. Review network controls and restrict Kubernetes access to Secrets, pod execution, port-forwarding and logs before starting Airflow.

For a one-time bootstrap after an explicitly approved release activation and successful metadata migration, an authorized operator can generate a strong unique password in 1Password and save it there. Do not put it in a Kubernetes manifest, a shell command, an environment variable, a terminal recording, or logs. This manual procedure uses the password manager as the credential store; it does not create a Kubernetes Secret or an automated user-provisioning job.

1. In a non-production environment, verify the pinned provider's `airflow users create --help` and confirm that omitting both `--password` and `--use-random-password` prompts twice without echoing. The upstream FAB CLI uses an interactive password prompt, but this exact image and runtime have not been tested for bootstrap.
2. Verify the migration job completed, the API server is ready, the effective `core.auth_manager` is FAB, and the API service is ClusterIP with no public ingress. Review any image environment overrides and FAB configuration, including anonymous access; do not print secret-bearing configuration.
3. From a trusted interactive terminal, replace the non-secret identity fields below with the intended administrator's details and run the command. Enter the password from 1Password at both prompts; do not paste it into the command line. The operator needs `pods/exec` permission and access to the API server container.

   ```sh
   kubectl -n ambitie-op-kot exec -it deploy/airflow-api-server -c api-server -- airflow users create --username ADMIN_USERNAME --firstname FIRST_NAME --lastname LAST_NAME --role Admin --email ADMIN_EMAIL
   ```

4. Confirm the command succeeded and check the account and role without displaying credentials. If the account already exists, do not assume the supplied password was applied: verify ownership and use the provider's interactive `users reset-password` procedure only with authorization.
5. Bind the port-forward to localhost only: `kubectl -n ambitie-op-kot port-forward --address 127.0.0.1 service/airflow-api-server 8080:8080`. Verify an unauthenticated browser cannot access administrative resources, then sign in and confirm the intended role. Test wrong-password denial too. Close the forward after use. This HTTP connection is local to the operator's machine; protect the workstation and Kubernetes connection and do not forward on a shared interface.

The chart's migration hook runs before its optional user-creation hook, but deployment, bootstrap, authentication, and scraper execution remain unvalidated against this image and cluster. Interactive terminal or session recording, compromised workstation, Kubernetes exec access, or permissive network policy can expose the system; the absence of a public ingress is not a substitute for these controls.

## Private registry secret

Use a dedicated GitHub account with only read access to both private GHCR packages, and a classic personal access token with only the `read:packages` scope. Ensure the account has been granted access to both packages and authorize the token for organization SSO if required. A token scope alone does not grant package access. Store and rotate the token in the approved password manager; do not place credentials in shell arguments, history, logs, unencrypted Git files, or this repository.

Create a SOPS-encrypted Kubernetes Secret named `ambitie-op-kot-ghcr` in namespace `ambitie-op-kot`, with type `kubernetes.io/dockerconfigjson` and a `.dockerconfigjson` entry containing Docker registry authentication for `ghcr.io`. The Docker configuration JSON uses an `auths` object keyed by `ghcr.io`, with `auth` set to the base64 encoding of the GitHub username, a colon, and the token. Base64 is not encryption. Generate and enter that value through a secure local process without exposing it in command arguments, history, logs, editor backups, or unencrypted repository files.

Use the repository's SOPS + Age process: with the authorized Age key available and a secure editor configured without swap or backup files, run `sops apps/ambitie-op-kot/ghcr-pull-secret.sops.yaml` from the repository root to create the file using the root `.sops.yaml` policy. Enter the Secret metadata and type and put the Docker configuration JSON under `stringData: .dockerconfigjson`; SOPS encrypts `stringData` on save. Verify the file contains only encrypted secret values, then add its path to `apps/ambitie-op-kot/kustomization.yaml` for Flux to decrypt with `sops-age`. Review the encrypted manifest and its inclusion before committing; never commit or print decrypted content. Provision the secret before enabling either workload. See the repository README's Secrets section for the existing SOPS and Flux setup.

## Activation order

1. Review the full rendered manifests, secret references, registry access, capacity, and storage. Validate the chart with its pinned version and custom values in a non-production environment.
2. Before reconciling the unsuspended Airflow release, confirm prerequisites through the approved Flux process after reviewing the already configured API replica and the impact on any running workload. Confirm both database clusters are ready and connectivity is correct.
3. Back up the application database, then execute a uniquely named one-off job based on the migration template with suspension removed. Confirm `alembic upgrade head` succeeded against the intended database before enabling DAGs. A completed Kubernetes Job is not rerun by changing its image; create a new uniquely named migration job for each release. Avoid Flux reconciling a temporary unsuspension of the template. Provision and verify the scraper role and grants separately after migration.
4. Confirm the already configured API replica, `/health`, and application behavior internally before exposing traffic.
5. After reviewing the authentication bootstrap and network controls, apply the reviewed GitOps change only when explicitly approved. The Airflow release is configured to reconcile; the chart's metadata migration hook runs during installation or upgrade. Inspect its result, bootstrap the administrator as above, and verify authentication, components and both DAGs. DAGs are configured paused at creation: explicitly unpause only after application migration and scraper permissions are verified. Existing DAG pause state is stored in metadata and is not reset by this setting.
6. Configure the existing Cloudflare tunnel's public hostname `api.jongondernemend.be` to reach the cluster nginx ingress, preserving the hostname; verify DNS, TLS, and the route before switching live traffic. The manifests do not change the remotely managed tunnel.
7. Set the Vercel frontend's `NEXT_PUBLIC_API_URL` to `https://api.jongondernemend.be`, redeploy the frontend, and verify browser requests and Clerk authentication. If `API_URL_INTERNAL` is configured, make sure it also points to a reachable production API. Only `https://jongondernemend.be` is allowed by the committed CORS configuration; add other verified origins explicitly if needed.

Airflow's chart defaults and task logging, resource limits, authentication, backup retention, and outbound scraper access need operational review before production. A successful Kustomize render does not prove that the Helm chart renders, that images exist, that secrets match, or that migration, routing, authentication, or scheduled scrapes work.
