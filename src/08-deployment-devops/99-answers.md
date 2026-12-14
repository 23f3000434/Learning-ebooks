# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Linux Servers: Your First Production Machine

**Checkpoint.** Test from another machine: a refused password login proves the setting, not the config file.

1. Internet-facing SSH gets constant automated guessing; keys cannot be guessed and removing passwords eliminates that attack (and credential reuse risks).
2. A vulnerability in the app gives the attacker full control of the server; and it can modify system files. Run as an unprivileged user under systemd, and let nginx (or capabilities) handle ports 80/443.
3. Is the app listening on the expected address and port (`ss -tlnp`, and on `0.0.0.0` not `127.0.0.1`)? Does the firewall (ufw/security group) allow the port? Does DNS point to this server's IP?
4. Resolvers cached the old record until its TTL expired (and some ignore TTLs). Lower TTLs before migrations (Book 00, Chapter 5).
5. It shows every step that automation must do. By hand it is slow, error-prone and unrepeatable, with no audit trail or quick rollback.

## Reverse Proxies, Nginx and HTTPS

**Checkpoint.** Automatic renewal matters most: certificates now last 90 days or less.

1. The app sees nginx's connection, not the client's. nginx must set `X-Forwarded-For` (and `X-Real-IP`), and the app must trust the proxy and read those headers (for example Express `trust proxy`).
2. `try_files $uri $uri/ /index.html;` in the location serving the SPA.
3. WebSockets start with an HTTP Upgrade request; nginx does not forward hop-by-hop headers by default, so it must pass `Upgrade` and `Connection: upgrade` (and use HTTP/1.1 to the backend).
4. About 21 are accepted immediately (1 plus the burst of 20 with `nodelay`), and the remaining ~19 are rejected (503 by default, or the configured status such as 429).
5. So it cannot be reached directly from the internet, bypassing nginx's HTTPS, headers and rate limits.

## Docker and Containers

**Checkpoint.** Copy `package.json` and the lock file first, install, then copy the source.

1. Copying all files first means any change invalidates that layer and every layer after it, including `npm ci`. Copy `package.json` and `package-lock.json`, run `npm ci`, then `COPY . .`.
2. `latest` is mutable; you cannot tell what is running, deploys are not reproducible and rollbacks are unclear. Use immutable tags (commit SHA) or digests.
3. `db` (the service name, resolved by Compose's internal DNS). Inside the API container, `localhost` is the API container itself.
4. A volume for the data directory (`/var/lib/postgresql/data`); without it data lives in the container's writable layer, which is deleted with the container.
5. A minimal base image (distroless or slim), running as a non-root user, no secrets in layers (use runtime secrets), and regular rebuilds and vulnerability scanning; also a read-only filesystem where possible.

## CI/CD: Automated Testing, Building and Releasing

**Checkpoint.** The SHA links what is running to exactly one commit, which makes rollbacks and debugging precise.

1. Rebuilding can produce a different artifact (new dependency versions, base image changes), so production would run something never tested. Promote the tested artifact.
2. It needs enough traffic for statistical confidence and thresholds agreed in advance; 0.4% versus 0.3% may be noise with little traffic. If the difference is significant and exceeds the threshold, roll back; otherwise continue.
3. The data is gone; old code expecting the column fails too. Use expand–contract migrations (Book 05, Chapter 5): never remove columns in the same release that stops using them, and back up before destructive changes.
4. Blue-green: instant switch and instant rollback, with the full new environment tested before traffic. Rolling: no duplicate environment needed (cheaper), gradually replacing instances.
5. Smaller, more frequent deploys (trunk-based development, feature flags), more automated testing in CI, and progressive delivery with automated rollback.

## The Cloud, AWS Core Services and Infrastructure as Code

**Checkpoint.** A clean second `plan` proves the code fully describes what exists.

1. Roles provide short-lived credentials rotated automatically, and nothing secret is stored on disk or in code. The policy should allow only the needed actions (for example `s3:GetObject`) on that bucket's ARN.
2. So they cannot be reached directly from the internet. Outbound traffic goes through a NAT gateway (or VPC endpoints for AWS services), which allows outgoing connections only.
3. Both modify infrastructure from the same starting state, causing conflicting changes or corrupted state. Use remote state with locking (for example S3 with state locking), and run applies from CI.
4. Use VPC gateway endpoints for S3 (and interface endpoints for other AWS services) so that traffic skips the NAT, and reduce or cache outbound traffic (for example pulling images from a registry in the same region).
5. For small teams and early products, when speed matters more than control: the platform handles servers, scaling, TLS and deploys, at a higher unit price and with fewer options.

## Kubernetes

**Checkpoint.** A failed rollout stalls instead of replacing healthy pods, because new pods never become Ready.

1. The liveness probe starts checking before the app is ready. Add a `startupProbe` (or a long enough `initialDelaySeconds`) so liveness only begins after startup.
2. All pods fail liveness and are restarted repeatedly, adding load and making recovery slower, though restarting cannot fix the database. Liveness should check only the process itself; readiness may consider dependencies lightly.
3. Memory over the limit: the container is OOM-killed (exit code 137) and restarted. CPU over the limit: the container is throttled (slowed), not killed.
4. A `preStop` delay (so endpoints are removed before shutdown) and handling SIGTERM by finishing in-flight requests within `terminationGracePeriodSeconds`; readiness should fail during shutdown.
5. Probably not yet; a PaaS or managed containers (ECS, Cloud Run) are simpler. Deciding factors: the number of services and teams, the need for portability or custom scheduling, and whether you have people to operate the platform.

## Operating Production: Backups, Incidents, On-Call and a Full Deployment Walkthrough

**Checkpoint.** Real numbers replace assumptions: many teams discover restores take hours longer than expected.

1. Up to 21.5 hours of data (everything since 02:00). With point-in-time recovery (continuous WAL archiving), you can restore to just before 23:30, losing seconds to minutes.
2. Backups fail silently (empty files, missing permissions, incompatible versions, missing encryption keys); only a tested restore proves the data can be recovered within the needed time.
3. An incident commander, who coordinates: decides what is tried, assigns tasks, keeps a timeline and handles communication.
4. Automate renewal (ACME/cert-manager); alert from an external probe 14 and 7 days before expiry; add certificate expiry to the inventory with an owner.
5. A compromised account, ransomware or a regional outage could destroy both production and backups if they share an account or region.

## Troubleshooting Production: A Symptom-by-Symptom Playbook

**Checkpoint.** `r` is the number of runnable processes; values above the number of CPUs mean processes are waiting for CPU.

1. The orchestrator killing it after the stop grace period expired (during a deploy or a failed liveness probe), or someone/something running `kill -9`. Check events and the previous container's logs.
2. CPU throttling: the container hits its CFS quota in bursts. Remove or raise the CPU limit (keeping requests), or reduce thread pools to match the quota.
3. A deleted file still held open by a process (often a log file). Find it with `lsof +L1` and truncate it through `/proc/<pid>/fd/<n>` (or make the process reopen its logs).
4. DNS resolution (timeouts and retries, for example with `ndots` search domains). Confirm with `dig` timings or by resolving the name with a trailing dot / checking `/etc/resolv.conf`.
5. The new code calls a different action or resource (for example `PutObject` on a new prefix) that the role's policy does not allow; check the denied action in the error or CloudTrail.
