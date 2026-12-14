# Incidents, Postmortems, Chaos Engineering and Platform Engineering

## The problem

At 21:40 on the first day of a festival sale, payment success drops from 97% to 61%. Fourteen engineers join a call. Three of them restart services, two roll back different deployments, nobody updates customers, and the payment provider is never contacted. The outage lasts 2 hours 10 minutes. A week later the same failure happens again, because the "lessons learned" were never turned into changes. Incidents are inevitable. Chaotic incident response and the failure to learn from incidents are not. And reliability at scale depends on giving every team a paved platform, so that each team does not have to rediscover it.

## First principle: respond to incidents with clear roles and a bias toward mitigation over diagnosis, learn from every significant incident through blameless analysis that produces tracked changes, test resilience deliberately before real failures do, and encode reliability into a shared platform

## Incident response

### Severity levels

Define severity levels before you need them, for example:

| Severity | Definition | Response |
|---|---|---|
| SEV1 | Critical journey unavailable or major data loss/security breach affecting many users | Immediate page, incident commander, exec and customer comms, all hands as needed |
| SEV2 | Significant degradation or partial outage (e.g. one region, one payment method) | Page owning team, incident commander, status page |
| SEV3 | Minor impact, workaround available | Handle in business hours, ticket |

When unsure, declare the higher severity. Downgrading later is cheap, and under-reacting is expensive.

### Roles

Based on the Incident Command System used by emergency services and adopted by Google, PagerDuty and others:

- **Incident commander (IC)**: coordinates and makes decisions. The IC does **not** debug, and keeps the big picture: what we know, what we are trying, who is doing what, when we next update.
- **Operations / subject-matter leads**: investigate and carry out mitigations, and report back to the IC.
- **Communications lead**: updates the status page, support teams, executives and affected customers on a regular schedule, for example every 30 minutes for a SEV1.
- **Scribe**: records a timestamped timeline of observations, decisions and actions in the incident channel. This is invaluable for the postmortem.

Small incidents combine roles. Large ones must separate them. The most common failure is everyone debugging and nobody coordinating.

### Mitigate first

**Restore service first, and find the root cause later.** Ordered roughly by speed and safety:

1. **Roll back** the most recent change: deploy, configuration change or feature flag. Check the change log first, because most incidents follow a change.
2. **Fail over or drain**: shift traffic away from a bad zone, region, cell or dependency (Chapter 4).
3. **Turn off the feature** with a kill switch.
4. **Shed load or degrade gracefully**: disable non-essential features, serve cached data, rate-limit expensive operations.
5. **Scale up** if the cause is capacity, remembering that scaling takes minutes.
6. **Restart**, as a last resort. It loses evidence, and it often masks rather than fixes the problem.

Preserve evidence where cheap: take a heap dump or thread dump from one bad instance before restarting it (Book 26), and keep logs and profiles from the incident window.

### Communication

Customers and internal stakeholders need **acknowledgement, impact and next update time**, not technical detail:

> "Since 21:40 IST, some UPI and card payments are failing. Orders are not charged when payment fails. We have identified a problem with a payment routing change and are rolling it back. Next update by 22:15 IST."

Use a status page (Atlassian Statuspage, incident.io, Instatus) and internal channels. Regulated industries have reporting obligations. In India, CERT-In's 2022 directions require reporting specified cyber incidents within **6 hours**, and the RBI imposes reporting requirements on payment system operators. Know these obligations before an incident.

### On-call health

- On-call rotations with at least 6–8 people per rotation, so that each person is on call no more than about one week in six to eight. Use follow-the-sun rotations for global teams where possible.
- Compensation or time off for on-call work. Track pages outside working hours.
- Shadowing and reverse-shadowing for new on-callers, with runbooks and regular training, such as "wheel of misfortune" sessions that replay past incidents.
- Escalation paths and a clear right to escalate without blame.

## Postmortems

A **postmortem** (or incident review) is written for every SEV1 and SEV2, and for near misses worth learning from. A **blameless** postmortem assumes that people acted reasonably given what they knew at the time. It asks how the **system** (tools, processes, information, incentives) allowed the failure, not who made the mistake. Blame makes people hide information, and that prevents learning.

A postmortem template:

```markdown
# Postmortem: Payment failures during festival sale (SEV1) — 2026-10-18

## Summary
Between 21:40 and 23:50 IST, 39% of payment attempts failed. ~182,000 orders affected; no customers were
charged for failed orders. Cause: a payment-routing configuration change sent 60% of UPI traffic to a
secondary gateway whose rate limit (2,000 TPS) was below sale-time demand (5,200 TPS).

## Impact
- Payment success rate: 97% → 61% for 130 minutes. Estimated GMV loss ₹X crore. Error budget: 310% of monthly budget consumed.

## Timeline (IST)
- 20:55 Routing config change merged and applied globally (no canary for config).
- 21:40 Gateway B starts returning HTTP 429; retries amplify load (3 retries × 2 layers).
- 21:52 Burn-rate page fires (14.4× over 1h/5m).
- 22:10 IC declared SEV1; status page updated.
- 23:20 Routing change identified; rollback started (config tooling required manual approval chain).
- 23:50 Success rate recovered.

## Contributing factors
- Configuration changes bypassed the canary process applied to code.
- Gateway B's rate limit was not in our capacity model; no load test at sale volume for the new routing.
- Retries at two layers multiplied load on a throttling dependency.
- 12 minutes from first errors to page; 30 more minutes before the IC was declared.
- Change log did not include config changes, slowing diagnosis.

## What went well
- Idempotency keys prevented double charges during retries.
- Burn-rate alert fired with correct severity.

## Action items
| Action | Owner | Priority | Due |
|---|---|---|---|
| Route config changes through progressive rollout with automated analysis | Payments platform | P0 | 2026-11-01 |
| Add gateway rate limits to capacity model; load-test routing at 2× peak | Payments SRE | P0 | 2026-11-08 |
| Retry budget (10%) and single-layer retries for gateway calls | Payments API | P1 | 2026-11-15 |
| Include config and flag changes in the deploy annotation feed | Observability | P1 | 2026-11-15 |
| One-click rollback for routing config | Payments platform | P1 | 2026-11-30 |
```

Practices:

- **Contributing factors, not a single root cause.** Complex systems fail through combinations of factors (Richard Cook, *How Complex Systems Fail*).
- **Action items with owners and dates**, tracked to completion. Review completion rates. Postmortems whose actions are never done are theatre.
- **Share widely.** Organization-wide postmortem reviews and searchable archives spread lessons. Public postmortems, such as those from Cloudflare, GitHub and AWS, are excellent learning material, and a good way to practise reading them.
- Look for **patterns across incidents**: repeated contributing factors such as configuration changes, retries or missing load tests deserve systemic investment.

## Chaos engineering

**Chaos engineering** tests resilience by deliberately injecting failures under controlled conditions. It verifies that the system tolerates failures as designed, before a real incident finds out that it does not. Netflix pioneered it with Chaos Monkey, which randomly terminates instances, and later the Simian Army and the discipline described in *Chaos Engineering* (Rosenthal and Jones).

The method:

1. **Define steady state**: measurable normal behaviour, such as SLIs.
2. **Hypothesize**: "If one AZ's nodes are lost, checkout success stays above 99.5% and recovers within 2 minutes."
3. **Inject a realistic failure**: terminate instances or pods, add latency or packet loss, make a dependency return errors, fill a disk, exhaust CPU, cut a zone off, expire a certificate.
4. **Observe** against steady state, with **abort conditions** that stop the experiment automatically if impact exceeds limits.
5. **Learn and fix**, then automate the experiment so that it runs continuously.

Start in staging, with a small **blast radius**: one instance or one percent of traffic. Expand to production gradually, once observability and abort mechanisms are trusted.

Tools:

- Chaos Mesh and LitmusChaos (Kubernetes);
- AWS Fault Injection Service, Azure Chaos Studio;
- Gremlin;
- Toxiproxy for dependency failures in tests;
- application-level fault injection through feature flags.

**Game days** are scheduled exercises where teams practise failure scenarios such as region failover, database restore or loss of a key dependency, with real tooling and runbooks. They regularly reveal stale runbooks, missing permissions, quotas in the failover region (Chapter 4) and untested assumptions. **Disaster-recovery tests** should restore from backups into a fresh environment on a schedule. A backup that has never been restored is not a backup (Book 08).

## Platform engineering

As organizations grow, each team running its own Kubernetes manifests, CI pipelines, observability setup and security controls does not scale. **Platform engineering** builds an **internal developer platform** (IDP): a product, offered by a platform team to stream-aligned teams (Book 27, Chapter 6), that provides **golden paths**. These are opinionated, supported ways to build, deploy and operate services, with reliability and security built in.

Typical capabilities:

| Capability | Example implementation |
|---|---|
| Service catalog and ownership | Backstage software catalog (`catalog-info.yaml`), scorecards |
| Service templates | Backstage scaffolder templates creating a repo with CI, Dockerfile, Helm/Kustomize, dashboards, SLOs, alerts |
| Self-service infrastructure | Crossplane compositions, Terraform modules behind a portal, operators for databases and queues |
| CI/CD and progressive delivery | Shared pipelines, Argo CD/Rollouts |
| Observability by default | OpenTelemetry auto-instrumentation, standard dashboards and SLO templates |
| Security by default | Admission policies, signed images, secret management, workload identity |
| Cost visibility | Per-team cost dashboards |
| Documentation | TechDocs alongside code |

Principles:

- **Treat the platform as a product.** Interview its users (developers), measure adoption and satisfaction, and remove friction. A platform that teams avoid has failed, however elegant it is.
- **Paved roads, not walls.** Make the right way the easiest way, and allow justified deviations.
- **Thinnest viable platform**: build only what reduces cognitive load for many teams, and buy or adopt open-source components.
- **Measure outcomes**: time to first deployment for a new service, DORA metrics across teams, incident rates and SLO attainment, platform NPS.

With a good platform, a new service gets CI/CD, canary deployments, SLO-based alerting, dashboards, security policies and cost tracking on day one. Most of the practices in this book then become defaults rather than per-team projects.

## Where SRE fits in a career

Reliability expertise is a large part of what distinguishes senior engineers who can be trusted with critical systems:

- reading production signals fluently;
- designing systems that degrade gracefully;
- leading incidents calmly;
- writing postmortems that change organizations;
- building platforms that make many teams reliable.

The path combines everything in this library: operating systems and networking (Books 17–19), databases and distributed systems (Books 21–22), performance (Books 04, 07, 16, 26), security (Book 09), and the deployment, Kubernetes and cloud practices of Books 08 and 32.

!!! summary "Chapter summary"
    - Define severity levels; respond with an incident commander, operations leads, a communications lead and a scribe; mitigate first (rollback, failover, kill switch, shed load, scale, restart last) while preserving evidence; communicate impact and next-update times; know regulatory reporting (CERT-In 6 hours).
    - Keep on-call sustainable with large rotations, compensation, training and escalation paths.
    - Write blameless postmortems with timelines, contributing factors, what went well and owned, dated action items tracked to completion; share and look for cross-incident patterns.
    - Chaos engineering tests hypotheses about resilience with controlled failure injection, abort conditions and growing blast radius; game days and restore tests validate runbooks, permissions, quotas and backups.
    - Platform engineering provides golden paths (catalog, templates, self-service infrastructure, delivery, observability, security, cost) as a product measured by adoption and outcomes.

!!! summary "Book 32 summary"
    You can now explain how Kubernetes works inside — API server pipeline, etcd, level-triggered controllers, scheduler and kubelet — and diagnose Pending pods, stuck rollouts and node failures; reason about pod networking, Services, cluster DNS, Gateway API, network policies, meshes and zonal storage; operate clusters with autoscaling, least privilege, pod security, admission policies, multi-tenancy, GitOps, continuous upgrades and cost control; design multi-AZ and multi-region cloud architectures from RTO/RPO with cells and without hidden shared dependencies; run SRE with SLOs, error budgets and burn-rate alerting; and lead incidents, write postmortems, run chaos experiments and build internal developer platforms. This completes the Part II computer-science and engineering core of the library.

!!! exercise "Exercises"
    1. Write a severity matrix and incident roles document for your team, then run a 60-minute tabletop exercise replaying a past incident.
    2. Write a blameless postmortem for a real or public incident (e.g. a Cloudflare or GitHub postmortem) using the template, with contributing factors and action items.
    3. Run a chaos experiment in staging with Chaos Mesh or LitmusChaos: kill pods and inject 300 ms latency into a dependency; verify SLO impact against your hypothesis.
    4. Perform a disaster-recovery game day: restore your main database from backup into a new environment and measure actual RTO and RPO.
    5. Create a Backstage software template that scaffolds a new service with CI, Kubernetes manifests, an SLO definition and a dashboard.
