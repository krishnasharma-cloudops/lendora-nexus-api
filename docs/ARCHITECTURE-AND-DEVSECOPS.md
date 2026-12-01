# Lendora Nexus — Cloud architecture and DevSecOps design

## Business use case

A fictional FinTech company operates a digital lending portal. Customers submit loan information, attach simulated document references and track status. Operations staff review submissions and record decisions. Security, reliable deployments and monitoring are essential because a real lending system handles sensitive financial data. This lab uses synthetic data only and does not implement production KYC, identity or loan eligibility.

## Architecture: deployed lab versus target design

```mermaid
flowchart TD
    A[Restricted demo user] --> B[Frontend VM / Nginx]
    B -->|Private HTTP 8000| C[Backend VM / FastAPI]
    C -->|Verified TLS 5432| D[PostgreSQL]
    C --> E[Application logs / health]
```

This is the manual VM lab described by the three READMEs. Local mode uses Node's built-in dev proxy and SQLite instead. A production-oriented **proposed** Azure design adds Application Gateway WAF with HTTPS, hub/spoke VNets with peering, Azure Bastion, isolated frontend/backend/database subnets, internal load balancer where appropriate, managed PostgreSQL with private DNS, Key Vault, managed identities and RBAC. Use authenticated HTTPS between service tiers in a real deployment; the private HTTP hop here is only a synthetic lab simplification.

Example private CIDRs: hub 10.10.0.0/16 (Bastion subnet 10.10.1.0/26), spoke 10.20.0.0/16 (frontend 10.20.1.0/24, backend 10.20.2.0/24, delegated PostgreSQL 10.20.3.0/24, gateway 10.20.4.0/24). Choose non-overlapping ranges. Allow only necessary flows. The manual READMEs use a simpler 10.0.0.0/16 layout; do not mix IP examples blindly.

## Proposed Terraform structure

```text
infrastructure/
  modules/{resource-group,network,nsg,compute,storage,key-vault,postgresql,monitoring}/
  environments/{dev,test,prod}/
    main.tf
    variables.tf
    outputs.tf
    backend.tf
    terraform.tfvars.example
```

This is an architecture proposal, not included runnable Terraform for the new three-tier split. The earlier LoanFlow infrastructure repo was designed for a combined app on port 8080 and is not a drop-in deployment for this project. Adapt and validate it before use. Use environment-specific state keys, a restricted Azure Storage state container, locking via blob leases and least privilege. Never commit state, secret tfvars or saved plans.

### Infrastructure pipeline (design)

Git checkout → terraform init → fmt -check → validate → TFLint → tfsec (or maintained equivalent) → plan → Infracost → approval → apply exact approved plan → verification. Configure Azure DevOps workload identity federation, private agents as needed, state RBAC, protected environment checks and cost controls. No automatic apply or Azure resource creation is configured in this package.

### Application pipeline

Git commit → source checkout → dependency checks → tests → static build / backend package → SonarQube quality gate (planned) → publish artifact → deploy to dev → smoke tests → test → manual approval → production → monitor/rollback. The included per-repository GitHub Actions workflows run syntax/build/API/SQL checks; they do not deploy cloud resources. Azure DevOps build-only examples in the dashboard and API repos illustrate artifact generation. SonarQube needs an actual server, scanner, token and quality-gate enforcement; it is not run by default. No claim of production deployment or compliance.

### Observability / AI-assisted engineering

Use health checks, application logs (`journalctl -u lendora-api`), Nginx access/error logs and PostgreSQL diagnostics. For Azure monitoring, configure Azure Monitor Agent and data collection rules, guest metrics for memory, Log Analytics, alerts and retention; the manual lab does not create these automatically. Use Google Antigravity to explore sanitized Terraform/pipeline errors; never share real applicant data, secrets, state files or unredacted logs. Review, test and approve any AI-generated changes.

## Interview statement

"I work professionally on Azure and AWS cloud infrastructure, Terraform, CI/CD, Linux operations and monitoring. To demonstrate these skills I created Lendora Nexus, a personal three-tier digital lending demo with a working local dashboard, API and synthetic database. The proposed production design uses Azure landing zones, hub-and-spoke networking, WAF, private PostgreSQL and secure Terraform pipelines. The cloud rollout and full production security controls still require validation." Keep employer work separate from this portfolio project.
