# DevOps, Cloud and Security

## Where we are

Chapter 4 covered distributed design. This chapter covers the operational questions: Linux and containers, deployment, cloud (AWS examples), observability and reliability, and security. The source chapters are Books 08 and 09, with depth in Books 17, 18 and 32.

Ideas this chapter uses:

- **Container image and layers**: a packaged filesystem built in cached layers (Book 08, Chapter 3).
- **SLO and error budget**: a reliability target and the failures it allows (Book 08, Chapter 7; Book 32, Chapter 5).
- **Least privilege**: give each identity only the permissions it needs (Book 09, Chapter 1).

## Linux, containers and deployment

### Q1. A server is slow. What Linux commands do you use to investigate? [M]

`uptime` / `top` / `htop` (load, CPU, memory, top processes); `free -h` (memory, swap); `df -h` and `du` (disk space); `iostat`, `vmstat` (I/O wait, CPU breakdown); `ss -tlnp` (listening sockets, connections); `journalctl -u service` and log files; `dmesg` (kernel messages such as out-of-memory kills); `ps aux --sort=-%mem`; `strace` or `perf` for deeper investigation. Start with the USE method: utilization, saturation and errors for each resource.

### Q2. What is a container, and how does it differ from a virtual machine? [J/M]

A container is a process (or group) isolated with Linux kernel features — namespaces (what it can see: processes, network, filesystem) and cgroups (what it can use: CPU, memory) — packaged with its dependencies in an image. Containers share the host kernel, so they start fast and are lightweight. A VM virtualizes hardware and runs its own kernel, giving stronger isolation at higher overhead.

### Q3. How do you write a good Dockerfile? [M]

Small, pinned base images (slim/distroless); multi-stage builds (build tools in one stage, only runtime artifacts in the final image); order layers for cache efficiency (copy lock files and install dependencies before copying source); `.dockerignore`; run as a non-root user; no secrets in the image; a health check; one process per container; and image scanning in CI.

### Q4. Explain Kubernetes core objects. [M]

**Pod**: one or more containers scheduled together. **Deployment**: manages ReplicaSets for stateless pods with rolling updates. **Service**: stable virtual IP and DNS name load-balancing across pods. **Ingress / Gateway API**: HTTP routing from outside. **ConfigMap / Secret**: configuration. **StatefulSet**: stable identity and storage for stateful workloads. **HorizontalPodAutoscaler**: scales replicas by metrics. **Namespace**: logical isolation. Probes: liveness (restart if dead), readiness (receive traffic only when ready), startup.

### Q5. What deployment strategies do you know? [M]

**Rolling** (replace instances gradually — default); **blue/green** (run the new version alongside, switch traffic at once, instant rollback); **canary** (send a small percentage of traffic to the new version, watch metrics, then increase); **feature flags** (deploy dark, release by configuration). All require backward-compatible database migrations.

### Q6. What does a good CI/CD pipeline include? [J/M]

On every pull request: install with lock file, lint, type-check, unit and integration tests, build, security scans (dependencies, secrets, images), preview deployment. On merge to main: build an immutable versioned artifact once, deploy to staging, run smoke/E2E tests, deploy to production (automatically or with approval) using a safe strategy, monitor and roll back automatically on failing health checks. Keep it fast and reliable.

### Q7. What is infrastructure as code? Why use it? [J/M]

Defining infrastructure (networks, databases, clusters, permissions) in version-controlled code (Terraform/OpenTofu, Pulumi, CloudFormation, CDK). Benefits: reproducible environments, code review for infrastructure changes, history and rollback, drift detection, and documentation. Practices: remote state with locking, modules, separate state per environment, plan on PR and apply on merge.

## Cloud (AWS examples)

### Q8. Design a highly available web app on AWS. [M]

Route 53 → CloudFront (CDN, WAF) → Application Load Balancer across at least two availability zones → stateless app tier (ECS Fargate, EKS or EC2 Auto Scaling) in private subnets → RDS (Multi-AZ, automated backups, read replicas) and ElastiCache → S3 for files; NAT gateways or VPC endpoints for outbound access; Secrets Manager; CloudWatch/OpenTelemetry for observability; infrastructure as code; least-privilege IAM roles.

### Q9. Explain VPC basics: subnets, route tables, security groups, NACLs. [M]

A VPC is a private network. Public subnets route to an internet gateway; private subnets reach the internet through NAT (or not at all). Route tables decide where traffic goes. Security groups are stateful firewalls attached to resources (allow rules only; reference other security groups). Network ACLs are stateless subnet-level rules (allow and deny). Keep databases in private subnets reachable only from the app's security group.

### Q10. How do you manage secrets and credentials in the cloud? [M]

Store secrets in a secret manager (AWS Secrets Manager, SSM Parameter Store, Vault), inject at runtime, never in code or images; use IAM roles for workloads instead of access keys; OIDC federation for CI/CD; least privilege; rotation; audit access with CloudTrail; secret scanning in repositories.

### Q11. How do you control cloud costs? [M]

Billing alerts and budgets; tagging for cost allocation; right-sizing based on metrics; autoscaling and scheduling non-production environments off; Savings Plans/reserved capacity for steady workloads and spot for interruptible work; storage lifecycle policies; reducing data transfer (CDN, VPC endpoints, same-AZ traffic); reviewing managed service pricing models; regular cost reviews.

!!! challenge "Checkpoint: explain an incident"
    Explain aloud a real or realistic incident: what users saw, how it was detected, how you found the cause (with which signals), the fix, and the follow-ups. You are ready to continue if your story includes a timeline, specific metrics or log evidence, and a follow-up that prevents recurrence rather than only "be more careful".

## Observability and reliability

### Q12. What are the three pillars of observability? [J/M]

**Logs** (discrete events with context — structured JSON with request IDs), **metrics** (numeric time series for dashboards and alerts — rates, errors, latency, saturation), and **traces** (the path of one request across services, with timing per span). OpenTelemetry standardizes collecting all three. Correlate them with shared IDs.

### Q13. What are SLIs, SLOs, SLAs and error budgets? [M/S]

An **SLI** is a measured indicator (percentage of requests succeeding under 300 ms). An **SLO** is the target (99.9% over 30 days). An **SLA** is a contractual promise with penalties, usually looser than the SLO. The **error budget** is the allowed unreliability (0.1% ≈ 43 minutes per month); while budget remains, teams ship faster; when it is spent, they prioritize reliability. Alert on burn rate rather than raw thresholds.

### Q14. How do you run an incident? [M]

Detect (alert), declare with a severity, assign an incident commander, communicate on a dedicated channel and status page, mitigate first (rollback, feature flag, failover, scale), then find the root cause; after resolution, write a blameless postmortem with timeline, contributing causes and action items with owners.

## Security

### Q15. Name the OWASP Top 10 risks you consider most important for APIs. [M]

Broken access control (especially object-level authorization / IDOR); security misconfiguration; software supply chain failures; cryptographic failures; injection; insecure design; authentication failures; integrity failures (unsigned updates, unsafe deserialization, CI/CD); insufficient logging and alerting; SSRF. For APIs also: excessive data exposure and unrestricted resource consumption (OWASP API Security Top 10).

### Q16. What is SSRF and how do you prevent it? [M/S]

Server-side request forgery: the server fetches a user-supplied URL, and an attacker points it at internal services or cloud metadata endpoints (stealing credentials). Prevent with destination allow-lists, resolving DNS and blocking private, loopback, link-local and metadata IP ranges (re-checking after redirects), disabling unnecessary schemes, egress proxies, and IMDSv2 on AWS.

### Q17. How do you secure the software supply chain? [M/S]

Lock files and `npm ci`; minimal, well-maintained dependencies; automated updates with a minimum release age; vulnerability scanning; restricted install scripts; private registry scoping to prevent dependency confusion; pin CI actions to commit SHAs with least-privilege tokens; SBOMs; signed artifacts (Sigstore) verified at deploy.

### Q18. How do you protect against brute force and credential stuffing? [M]

Rate limiting per account, IP and device; progressive delays or temporary lockouts (careful about lockout abuse); bot detection and CAPTCHAs on suspicious traffic; breached-password checks; MFA and passkeys; generic error messages; monitoring and alerting on login failure spikes.

### Q19. Encryption at rest vs in transit? Hashing vs encryption? [J/M]

In transit: TLS between clients and services and between services. At rest: disk, database and object storage encryption with keys managed in a KMS; application-level encryption for especially sensitive fields. Hashing is one-way (passwords with Argon2id; integrity with SHA-256); encryption is reversible with a key (AES-GCM for data); encoding (Base64) is not security at all.

### Q20. How would you design audit logging? [M/S]

Record security-relevant events (logins, permission changes, data exports, admin actions) with actor, action, target, time, IP and request ID; write them in the same transaction as the action or via a reliable outbox; store them append-only and separately from application logs with restricted access and retention policies; make them searchable for investigations; never include secrets or unnecessary personal data.

## What comes next

Book 15B is complete. Book 15C covers AI engineering and agents, forward deployed engineering scenarios, coding interview patterns and behavioural interviews.

!!! summary "Book 15B summary"
    You have model answers for HTTP, API design, authentication and authorization; databases, SQL, indexing, transactions, replication and sharding; Node.js internals, caching, queues, delivery guarantees and performance; distributed systems concepts and a repeatable system design method with case outlines; and DevOps, cloud, observability, reliability and security. Practise system design cases aloud with a timer. Next: **Book 15C — AI, Forward Deployed, Coding and Behavioral**.

!!! quiz "Quiz"
    1. A container is OOM-killed every few hours. How do you investigate?
    2. Explain blue-green versus canary deployment and when you would choose each.
    3. Why should alerts be based on symptoms (SLO burn rate) rather than causes (CPU at 80%)?
    4. A Lambda function times out connecting to RDS after being placed in a VPC. What are likely causes?
    5. How do you store and rotate a database password for a service running on Kubernetes in AWS?
