---
status: accepted
date: 2026-12-05
decision-makers: Repository owner
---

# Deploy Airflow with the official Helm chart

## Context and Problem Statement

The Ambitie op Kot backend includes scheduled scraper workflows that must run in the Flux-managed homelab. Its local Airflow setup uses several cooperating processes and a separate PostgreSQL metadata database. A production deployment must protect credentials and administrative access and account for database migrations.

## Decision

Deploy Apache Airflow using its official Helm chart and the backend project's custom scraper image. The chart and its configuration are managed by Flux. Changing the scraper behavior or selecting a hosting platform for the frontend is outside this decision.

## Consequences

- The chart supplies a maintained composition of Airflow components, reducing the burden of coordinating hand-written workloads.
- Chart and Airflow upgrades must be evaluated together with the custom image and database migrations; chart defaults cannot be assumed safe for this installation.
- The custom image must be built and published before deployment, and its version must be coordinated with backend releases.

## Architectural Constraints

- Airflow metadata and application data use separate databases and credentials.
- Credentials and signing keys are not committed in plaintext.
- Airflow administrative access is not exposed without authentication.
- Database schema changes must be managed for both Airflow and the application.

## Verification

- [ ] Flux renders an Airflow release using the official chart and the custom scraper image.
- [ ] Rendered configuration identifies separate metadata and application databases.
- [ ] Configuration does not expose an unauthenticated Airflow administration interface or contain plaintext credentials.
- [ ] Airflow metadata and application schema migrations have explicit deployment procedures.

## Alternatives Considered

- Hand-written Kubernetes manifests would provide direct control, but would also make this repository responsible for maintaining compatibility between Airflow components and their lifecycle.

## More Information

Revisit this decision if the official chart no longer supports the required Airflow version or if operational constraints make its lifecycle unsuitable. No task-associated issue was supplied.
