# Production Projects (9–10): SaaS and Platform

## Where we are

Chapter 4's projects focused on real-time and scale. These two add the remaining production concerns: Project 9 is a multi-tenant SaaS with organisations, roles, billing and tenant isolation (Book 09, Chapter 5); Project 10 is a production platform capstone on AWS with Terraform, containers, CI/CD, observability, security hardening and disaster recovery (Book 08).

Ideas this chapter uses:

- **Tenant isolation**: making sure one customer's data can never be read by another, enforced in queries and ideally in the database (row-level security).
- **Infrastructure as code**: Terraform describing every cloud resource (Book 08, Chapter 5).
- **SLO**: a measurable reliability target, such as 99.9% of requests succeeding over 30 days (Book 06, Chapter 5; Book 32, Chapter 5).

## Project 9: Multi-Tenant SaaS with Billing

### Goal

A business-to-business SaaS product — for example "a feedback and roadmap board for small software companies" or "appointment booking for clinics" — with organizations, team members and roles, subscription billing, background jobs, transactional email, an audit log and production operations. This is the closest thing to a real startup codebase and the most impressive portfolio project for full-stack roles.

### You will learn

Multi-tenancy, RBAC, invitations, subscription billing with webhooks, plan limits and feature gating, background jobs and scheduled tasks, transactional email, audit logs, row-level security, observability, infrastructure as code, staged environments, data export and deletion.

### Scope

| MVP | Stretch |
|---|---|
| Sign up creates an organization; invite members by email; roles: owner, admin, member | SSO (SAML/OIDC) for enterprise plans |
| The core product feature (e.g., feedback boards with voting and statuses) | Public API with API keys and per-key rate limits; webhooks to customers |
| Plans (Free/Pro) with limits; checkout and customer portal via Stripe or Razorpay subscriptions | Usage-based billing |
| Emails: invitations, notifications, weekly digest (scheduled job) | In-app notifications in real time |
| Audit log of important actions; org data export and deletion | Custom domains per tenant |

### Architecture

```text
Next.js app (UI + server actions) ──► API layer / services ──► PostgreSQL (tenant_id on every row, RLS)
        │                                     │
        │                                     ├──► job queue + workers (emails, digests, webhooks, exports)
        │                                     └──► billing provider (checkout, portal) ──webhooks──► billing service
        └── observability: OpenTelemetry → traces/metrics/logs; Sentry; uptime checks
Infrastructure as code (Terraform) for staging and production; CI/CD with preview environments
```

### The hard parts

**Tenant isolation everywhere.** Every tenant-owned table has `org_id`; every query is scoped; PostgreSQL **row-level security** is a second wall (Book 09, Chapter 5):

```sql
ALTER TABLE posts ENABLE ROW LEVEL SECURITY;
CREATE POLICY org_isolation ON posts
  USING (org_id = current_setting('app.org_id')::uuid)
  WITH CHECK (org_id = current_setting('app.org_id')::uuid);
```

```typescript
export async function withOrg<T>(orgId: string, fn: (tx: Tx) => Promise<T>) {
  return db.transaction(async (tx) => {
    await tx.execute(sql`SELECT set_config('app.org_id', ${orgId}, true)`);   // true = local to this transaction
    return fn(tx);
  });
}
```

Write a test that deliberately "forgets" the `org_id` filter and proves RLS still blocks cross-tenant reads. Make sure the application's database role is not the table owner and does not have `BYPASSRLS`, or the policies are ignored.

**RBAC as data plus one policy function**:

```typescript
const permissions = {
  owner:  ["billing:manage", "members:manage", "posts:moderate", "posts:create"],
  admin:  ["members:manage", "posts:moderate", "posts:create"],
  member: ["posts:create"],
} as const;

export function can(role: Role, action: Permission) { return permissions[role].includes(action); }
```

**Billing as a state machine driven by webhooks.** Store subscription status locally (`trialing`, `active`, `past_due`, `canceled`), update it only from verified, idempotent webhooks, and enforce plan limits in services ("Free plan: 3 boards"). Handle failed payments with a grace period and emails, never by deleting data.

**Invitations**: random single-use tokens (store a hash), expiring in 7 days, bound to the invited email; accepting adds the membership in a transaction.

**Jobs and schedules**: weekly digests per org at the org's local time; retries with backoff; dead-letter handling; idempotent handlers. Long exports run as jobs and email a download link (presigned URL, short expiry).

**Audit log**: append-only table (`actor_id, org_id, action, target, metadata, ip, created_at`) written in the same transaction as the action; visible to owners.

**Operations**: staging and production via Terraform; database migrations in CI; feature flags; dashboards per tenant for errors and latency; backups with a tested restore; runbooks.

### Milestones

1. Skeleton with orgs, auth, invitations, RLS and tests (week 1–2).
2. Core product feature (week 3–4).
3. Billing and plan limits (week 5).
4. Jobs, emails, audit log, export/delete (week 6).
5. Infrastructure as code, observability, load test, security review, launch (week 7–8).

### Definition of done

Cross-tenant isolation tests (with and without RLS); RBAC matrix tests; webhook idempotency tests; Terraform for two environments; dashboards and alerts; privacy features (export and delete); at least one external user organization.

### Talking points

Tenant isolation strategies (shared schema + RLS vs schema-per-tenant vs database-per-tenant); billing state machines; designing roles; how you operate it.

---

!!! challenge "Checkpoint: prove tenant isolation"
    In Project 9, write automated tests that log in as a user of tenant A and attempt to read, list, update and export tenant B's data through every endpoint. Then enable row-level security and remove the tenant filter from one query on purpose. You are ready to continue if every test fails safely and the deliberate bug still returns no cross-tenant rows.

## Project 10: Production Platform Capstone on AWS

### Goal

Take one of your previous projects (4, 6, 7 or 9 work best) and run it like a production platform on AWS: infrastructure as code, containers, a managed database, zero-downtime deployments, autoscaling, observability with SLOs, security hardening, disaster recovery and cost control. This project demonstrates DevOps and platform skills (Books 07–09).

### You will learn

AWS networking (VPC, subnets, security groups), ECS Fargate or EKS, RDS, ElastiCache, S3 and CloudFront, IAM least privilege, Secrets Manager, Terraform modules and remote state, GitHub Actions with OIDC, blue/green or rolling deploys, autoscaling, OpenTelemetry, SLOs and error budgets, backups and DR drills, cost management.

### Target architecture

```text
Route 53 ──► CloudFront (static assets, caching, WAF) ──► ALB (HTTPS, ACM cert)
                                                            │
                     private subnets: ECS Fargate services (web, api, worker) — autoscaling
                                                            │
                     RDS PostgreSQL (Multi-AZ, encrypted, PITR)   ElastiCache Redis   SQS
S3 (uploads, backups)   Secrets Manager   CloudWatch / OTel collector → traces, metrics, logs
GitHub Actions ──OIDC──► deploy role (no long-lived keys) ──► ECR images ──► ECS deploy
```

(Using Kubernetes instead: EKS with the AWS Load Balancer Controller, External Secrets, HPA, and Argo CD for GitOps — Book 08, Chapter 6.)

### The hard parts

**Terraform structure**: modules (`network`, `database`, `service`, `cdn`), environments as separate state (`envs/staging`, `envs/prod`), remote state in S3 with locking, plan on PR and apply on merge with approval for production.

**Zero-downtime deploys**: health checks with proper readiness (database reachable), connection draining, rolling or blue/green deployments with automatic rollback on alarm, and backward-compatible migrations (expand–migrate–contract).

**Security hardening**: no public database; least-privilege task roles; secrets from Secrets Manager injected at runtime; WAF rules and rate limits; image scanning in CI; CloudTrail and GuardDuty enabled; IMDSv2; S3 Block Public Access.

**SLOs**: for example "99.9% of API requests succeed and 99% complete in < 400 ms over 30 days". Build burn-rate alerts (fast and slow windows) instead of noisy threshold alerts.

**Disaster recovery drill**: delete (in staging!) the database and restore from point-in-time backup; recreate the environment from Terraform in another region. Record actual RPO and RTO.

**Cost**: tag everything; set budgets and alerts; right-size tasks after load testing; use Fargate Spot for workers; schedule staging to scale to zero at night. Document monthly cost per environment.

### Definition of done

Everything created by Terraform (no console clicking); CI/CD with OIDC; zero-downtime deploy demonstrated during a load test; SLO dashboard and burn-rate alerts; DR drill report; security checklist; cost report; architecture diagram and runbooks in the repository. Destroy what you do not need after the demo to avoid charges.

### Talking points

Network design; why OIDC instead of access keys; how deploys stay zero-downtime with migrations; SLOs and error budgets; your DR drill results; cost decisions.

## What comes next

The final chapter's projects apply Books 10–11: a chat-with-your-documents RAG application and a tool-using agent that performs real work safely.

!!! summary "Chapter summary"
    - Project 9: a multi-tenant SaaS with tenant isolation (RLS), RBAC, webhook-driven billing, jobs, audit logs and privacy features.
    - Project 10: run a project on AWS with Terraform, containers, OIDC deploys, zero-downtime releases, SLOs, hardening, DR drills and cost control.

!!! quiz "Quiz"
    1. How should a subscription webhook (`invoice.payment_failed`) affect a tenant's access, and why must the handler be idempotent?
    2. In Project 10, what must be true for you to claim "zero-downtime deployments"?
    3. Define one SLO for Project 10 and its burn-rate alert.
    4. How would you test your disaster-recovery plan, and what two numbers do you report?
    5. Which costs dominate a small AWS deployment, and how would you reduce them?
