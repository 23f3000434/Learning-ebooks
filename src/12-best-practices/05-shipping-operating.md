# Configuration, Releases and Operating What You Ship

## Where we are

Chapter 4 made changes safe before merging. This chapter makes them safe after: configuration kept outside the code, environments, zero-downtime database migrations (Book 05, Chapter 5), small reversible releases with feature flags, an observability baseline, incident response, backups that are tested, cost awareness and a security baseline. It condenses Books 07–09 into the minimum every project needs.

Ideas this chapter uses:

- **Twelve-factor configuration**: configuration in environment variables, separate from code (Book 05, Chapter 1).
- **Expand–contract migration**: changing a schema in backward-compatible steps so old and new code both work during deploys (Book 05, Chapter 5).
- **RPO and RTO**: maximum acceptable data loss and downtime (Book 08, Chapter 7).

## The problem

Code on your laptop has no users. Shipping means configuring environments, migrating databases without downtime, releasing safely, and then keeping the system healthy: noticing problems before users complain, recovering from failures, and controlling cost. Projects that skip this become fragile: "it works on my machine", 2 a.m. outages nobody can diagnose, and lost data with no backup.

## First principle: make releases boring — small, frequent, reversible and observable

## Configuration (twelve-factor style)

- **Configuration lives in the environment**, not in code: database URLs, API keys, feature settings, per-environment values.
- **Validate configuration at startup** and fail fast:

```typescript
// src/config.ts
import { z } from "zod";

const Env = z.object({
  NODE_ENV: z.enum(["development", "test", "production"]),
  DATABASE_URL: z.string().url(),
  SESSION_SECRET: z.string().min(32),
  EMAIL_FROM: z.string().email(),
  LOG_LEVEL: z.enum(["debug", "info", "warn", "error"]).default("info"),
});

export const config = Env.parse(process.env);    // throws with a clear message if anything is missing
```

- Commit a `.env.example` with every variable (no real values); keep real secrets in a secret manager (Book 09).
- Use the same build artifact in every environment; only configuration differs.

## Environments

| Environment | Purpose |
|---|---|
| **Local** | Development; Docker Compose for databases and services; seed data |
| **Preview** | One per pull request (Vercel, Netlify, Render and others do this automatically); for review and E2E tests |
| **Staging** | Production-like; final checks; realistic (anonymized) data |
| **Production** | Real users; locked-down access; monitored |

Keep environments as similar as practical ("dev/prod parity"): same database engine and major version, same container image.

## Database migrations

- All schema changes go through versioned migration files in the repository (Drizzle, Prisma, Knex, Flyway, Alembic). Never change production schemas by hand.
- Migrations run automatically in the deploy pipeline, before the new code starts.
- **Zero-downtime changes use expand → migrate → contract**:

```text
Rename column full_name → display_name without downtime:
1. Expand:   add display_name (nullable); code writes BOTH columns, reads old
2. Migrate:  backfill display_name in batches
3. Switch:   code reads display_name (still writes both)
4. Contract: stop writing full_name; later, drop the column
Each step is a separate deploy; each is backward compatible with the previous code.
```

- Beware locking operations on large tables (adding a column with a volatile default on older engines, building indexes without `CONCURRENTLY` in PostgreSQL, changing column types).
- Test migrations against a copy of production-sized data before running them.

!!! challenge "Checkpoint: a rollback drill"
    Deploy a small change to staging, then roll it back using your normal process, and time it. You are ready to continue if the rollback takes under 10 minutes, needs no manual file editing, and you verified the old version is running (for example by a version endpoint).

## Releases

- **Continuous delivery**: every merge to `main` produces a deployable artifact; deploy automatically or with one click.
- **Small releases** are easier to verify and roll back.
- **Feature flags** separate deployment (code is in production) from release (users see it). Use them for gradual rollouts, beta users, kill switches and A/B tests. Remove flags once a feature is fully launched — stale flags are technical debt.

```typescript
if (await flags.isEnabled("qr-attendance", { userId: user.id, clubId })) {
  return renderQrAttendance();
}
```

- **Rollback plan** for every release: previous image ready to redeploy, migrations backward compatible, flags to turn features off.
- **Versioning**: semantic versioning (MAJOR.MINOR.PATCH) for libraries and public APIs; changelogs for users.

## Observability baseline

Every project you deploy should have at least:

| Signal | Minimum |
|---|---|
| **Structured logs** | JSON logs with request ID, user ID, route, status, duration; no secrets or personal data |
| **Error tracking** | Sentry or similar for frontend and backend, with release tags and source maps |
| **Metrics** | Request rate, error rate, latency percentiles (RED); CPU, memory, DB connections; queue depth |
| **Uptime checks** | External check of the health endpoint and the main page every minute |
| **Alerts** | Site down, error rate spike, latency spike, disk or database almost full, failed backups — routed to someone who will act |
| **Dashboards** | One overview dashboard per service |

Add tracing (OpenTelemetry) when you have multiple services or complex request paths (Book 07).

## Incidents

When something breaks in production:

1. **Detect**: alert or user report.
2. **Triage**: how many users, how bad? Declare an incident if serious; one person coordinates.
3. **Mitigate first**: roll back, turn off the flag, scale up, block the abusive traffic. Restore service before finding the root cause.
4. **Communicate**: status page or message to affected users; regular updates.
5. **Resolve and verify**.
6. **Blameless postmortem**: timeline, impact, root causes (usually several), what went well, action items with owners. Focus on improving systems, not blaming people.

Write **runbooks** for predictable operations: "database disk almost full", "rotate API key", "restore from backup", "payment webhook failures".

## Backups and recovery

- Automated backups with point-in-time recovery for databases; copies in another region or account.
- **Test restores regularly** — an untested backup is not a backup.
- Know your **RPO** (how much data you can lose) and **RTO** (how long recovery can take) and design to meet them.
- Back up object storage (versioning, replication) and configuration (infrastructure as code).

## Cost awareness

- Set **billing alerts and budgets** on every cloud account from day one.
- Tag resources by project and environment; review the bill monthly.
- Turn off or scale down idle environments; right-size instances; use managed free tiers wisely.
- Watch per-request costs for expensive operations (AI calls, SMS, video processing) and cap them per user.

## Security baseline for every project

- HTTPS everywhere; security headers; secure cookies.
- Authentication via a proven library or provider; authorization checks on every endpoint and object.
- Input validation with schemas; parameterized queries; output encoding.
- Secrets in a manager; secret scanning in CI; dependency updates and audits.
- Rate limiting on login, signup, password reset and costly endpoints.
- Least-privilege cloud and database credentials; backups; audit logs for admin actions.

(Book 09 covers each in depth.)

## What comes next

Releases and operations keep the product running. The final chapter covers the qualities users notice and the habits teams need to keep everything good: accessibility, performance budgets, privacy, UX writing, technical debt, teamwork, responsible AI use and checklists.

!!! summary "Chapter summary"
    - Configuration in the environment, validated at startup; same artifact everywhere; preview, staging and production environments.
    - Versioned migrations; expand–migrate–contract for zero-downtime changes; test on realistic data.
    - Small, frequent releases with feature flags and a rollback plan.
    - Observability baseline: structured logs, error tracking, RED metrics, uptime checks, actionable alerts, dashboards.
    - Incidents: mitigate first, communicate, then run blameless postmortems; write runbooks.
    - Tested backups with known RPO/RTO; billing alerts; a security baseline on every project.

!!! exercise "Exercises"
    1. Add validated configuration, `.env.example`, structured logging, Sentry and an uptime check to a deployed project.
    2. Perform a zero-downtime column rename with expand–migrate–contract across four deploys.
    3. Restore your production database backup into a new instance and verify the data. Time it — that is your real RTO.

!!! quiz "Quiz"
    1. A secret is in a `.env` file committed to the repository "only for development". What are the risks and the correct setup?
    2. A release adds a NOT NULL column without a default to a 50-million-row table. What can go wrong, and how do you do it safely?
    3. Why are small, frequent releases less risky than large, rare ones?
    4. What is the minimum observability every project should have before launch?
    5. Your cloud bill doubled this month with no traffic change. List three places to look.
