# Operating Production: Backups, Incidents, On-Call and a Full Deployment Walkthrough

## Where we are

Chapters 1–6 got applications deployed and running. Production systems also need what happens when things go wrong and the routine work that keeps them healthy: backups and disaster recovery, incident response and postmortems, a day-2 operations checklist, and a complete walkthrough deploying the ShopLite API from Book 05. Book 32 extends incident management and SRE practices.

Ideas this chapter uses:

- **RPO and RTO**: the maximum acceptable data loss (recovery point) and downtime (recovery time) after a failure.
- **Point-in-time recovery**: restoring a database to any moment by replaying its write-ahead log on top of a base backup (Book 21 explains the log).
- **Postmortem**: a written analysis of an incident focused on causes and fixes, not blame.

## Part 1: Backups and disaster recovery

### First principle: a backup you have not restored is a hope, not a backup

| Practice | Detail |
|---|---|
| **Automated backups** | Managed DBs: daily snapshots + continuous WAL archiving for **point-in-time recovery (PITR)**. Self-hosted PostgreSQL: pgBackRest or WAL-G to object storage |
| **3-2-1 rule** | 3 copies, 2 different media/services, 1 off-site (another region/account) |
| **Immutability** | Object Lock / backup vault locks so ransomware or a compromised admin cannot delete backups |
| **Encryption** | At rest and in transit; manage keys carefully (losing the key = losing the backup) |
| **Restore drills** | Monthly/quarterly: restore to a fresh instance, verify data, measure time (your real RTO) |
| **Beyond the database** | Object storage versioning, infrastructure code in Git, secrets backup, DNS records documented |

Define **RPO** and **RTO** per system (Book 06) and verify you meet them in drills.

### Disaster recovery strategies (cheapest to fastest)

1. **Backup and restore** in another region (hours).
2. **Pilot light**: minimal core (replicated DB) running in the DR region; scale up on disaster (tens of minutes).
3. **Warm standby**: scaled-down full copy running (minutes).
4. **Active-active multi-region** (near zero; most complex and expensive).

## Part 2: Incident response

### Severity levels (example)

| Sev | Definition | Response |
|---|---|---|
| SEV1 | Major outage or data loss/security breach affecting many users | Page immediately; incident commander; status page; all hands |
| SEV2 | Significant degradation or a critical feature down for some users | Page on-call; fix within hours |
| SEV3 | Minor issue, workaround exists | Ticket; fix in normal work |

### During an incident

1. **Acknowledge** the alert; open an incident channel; assign an **incident commander** (coordinates) separate from those fixing.
2. **Assess impact**: who and what is affected, since when (dashboards, recent deploys).
3. **Mitigate first**: roll back the last deploy, disable the feature flag, fail over, scale up, shed load, block abusive traffic. Restoring service matters more than understanding the root cause right now.
4. **Communicate** regularly: internal updates and an external **status page** for customers.
5. **Resolve and monitor**; then close.

!!! tip "The first question in any incident"
    "What changed?" Most incidents follow a deploy, configuration change, feature-flag change, traffic change or dependency change. Deploy markers on dashboards and an audit log of changes save precious minutes.

### Blameless postmortems

Within days, write a postmortem: summary, impact (users, duration, revenue), timeline, root cause and contributing factors (the "5 whys" or a causal analysis), what went well, what went poorly, and **action items with owners and dates**. "Blameless" means focusing on how the system allowed the failure — not who pressed the button — so people report problems honestly.

### On-call that does not burn people out

- Rotations of at least 5–8 people; follow-the-sun where possible.
- Every page actionable, with a **runbook** (what to check, how to mitigate).
- Track pages per shift; fix noisy alerts as a priority.
- Compensate and protect recovery time after night pages.

!!! challenge "Checkpoint: restore, do not just back up"
    Take a backup of a database you run (for example with `pg_dump` or your provider's snapshot), restore it into a new database, and verify row counts and one recent record. Time the restore. You are ready to continue if you know your actual restore time and the age of the newest data in the backup (your real RTO and RPO).

## Part 3: Day-2 operations checklist

| Area | Practice |
|---|---|
| Patching | Automatic OS/security updates; regular base-image rebuilds; dependency update bots (Renovate/Dependabot) |
| Capacity | Monthly review of utilization, growth and cost; load tests before big events |
| Certificates & domains | Automated renewal plus expiry monitoring; domain auto-renew with locked registrar account |
| Secrets | Rotation schedule; immediate rotation after staff departures or leaks |
| Access | Least privilege, regular access reviews, SSO, break-glass accounts audited |
| Data lifecycle | Retention policies; deletion on user request (privacy laws); archival |
| Documentation | Architecture diagram, service catalog (owner, on-call, runbooks, dashboards), onboarding guide |
| Dependencies | Track third-party SLAs and status pages; plan for their outages |

## Part 4: Full walkthrough — deploying "ShopLite" (Book 05) to production

Two paths: a budget single-server deployment and a scalable cloud deployment.

### Path A: one VPS with Docker Compose (small product, low cost)

```text
VPS (Ubuntu LTS, 4 vCPU/8 GB) — hardened (Chapter 1)
 ├── Caddy (HTTPS automatic) :443 → api :3000, web static files
 ├── docker compose: api (2 replicas), worker, redis
 ├── Managed PostgreSQL (Neon / Supabase / RDS) — backups & PITR handled
 ├── Object storage: Cloudflare R2 or S3 for uploads
 └── Monitoring: Uptime check (external), Sentry, Grafana Cloud agent (metrics/logs)
```

Steps:

1. Provision VPS, harden it, install Docker.
2. Create a managed Postgres database; allow connections only from the VPS IP; enforce TLS.
3. CI pipeline (Chapter 4): test → build image → push to GHCR → SSH deploy step: `docker compose pull && docker compose up -d --remove-orphans` then run migrations (`docker compose run --rm api node dist/migrate.js`) before switching traffic.
4. Caddyfile for `api.example.com` and `shop.example.com`.
5. Secrets in a root-only `.env` on the server (or pulled from a secret manager at deploy time).
6. External uptime monitor on `/health/ready`; Sentry DSN configured; alerts to your phone.
7. Restore drill for the database within the first week.

Cost: roughly $20–60/month. Handles a lot more traffic than most new products get.

### Path B: AWS with ECS Fargate (growing product)

```text
Route 53 → CloudFront (+WAF) → S3 (web) and ALB (/api) → ECS Fargate services (api, worker) in private subnets
RDS PostgreSQL Multi-AZ · ElastiCache Redis · S3 uploads · SQS for jobs · Secrets Manager · CloudWatch + OTel
All defined in Terraform; deployed by GitHub Actions via OIDC role; blue-green/canary with CodeDeploy or rolling ECS deploys
```

Steps:

1. Terraform: VPC (community module), ECR repository, RDS, ElastiCache, S3 buckets, ALB with ACM certificate, ECS cluster/services/task definitions (with task roles), CloudFront distribution, Route 53 records, alarms.
2. CI: build and push to ECR → register a new task definition with the image tag → update the ECS service → wait for stability → smoke tests.
3. Run migrations as a one-off ECS task before updating the service.
4. Autoscaling policies on CPU and request count per target; worker autoscaling on SQS queue depth.
5. Dashboards and alarms: ALB 5xx rate and latency, ECS CPU/memory, RDS CPU/connections/free storage, queue age.
6. AWS Budgets alert; tag everything.

### Production readiness review (use before any launch)

- [ ] Health checks (liveness/readiness), graceful shutdown, multiple instances across AZs.
- [ ] HTTPS everywhere, HSTS, security headers, secrets not in code or images.
- [ ] Database backups with tested restore; migrations backward compatible.
- [ ] Logs, metrics, traces, error tracking, dashboards, actionable alerts with runbooks.
- [ ] Rate limits, timeouts on all outbound calls, body size limits.
- [ ] Load tested at expected peak × safety factor.
- [ ] Rollback tested; feature flags for risky features.
- [ ] Cost budget and alerts.
- [ ] Owner and on-call defined; status page ready.
- [ ] Security review done (Book 09) and dependencies scanned.

The next chapter turns operations into a concrete troubleshooting playbook, symptom by symptom.


## What comes next

This chapter covered preparing for failures and responding to them. The last chapter is the practical companion: when something breaks, which commands to run and how to read their output, symptom by symptom. Chapter 8 is a troubleshooting playbook.

!!! quiz "Quiz"
    1. Nightly backups run at 02:00. The database is corrupted at 23:30. What is the data loss, and how does point-in-time recovery change it?
    2. Why is a backup that has never been restored not considered a backup?
    3. During an incident, three engineers each try different fixes at once. What role is missing, and what does it do?
    4. Write three action items from a postmortem where an expired TLS certificate caused a 2-hour outage.
    5. Why should backups be stored in a different account or region from the production database?
