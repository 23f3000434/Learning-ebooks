# Troubleshooting Production: A Symptom-by-Symptom Playbook

## Where we are

Chapter 7 prepared you for incidents and showed how to run them. This chapter is the hands-on part: for each common symptom (restarting containers, high latency, full disks, connection errors, TLS errors, broken deploys, slow databases), which commands to run and how to read them. Each check uses concepts from earlier books: exit codes and signals, cgroups (Book 17), DNS and TCP (Books 00 and 19), query internals (Book 21).

Ideas this chapter uses:

- **Exit code and signal**: a process's numeric result when it ends; 128 + N means it was killed by signal N (for example 137 = SIGKILL).
- **cgroup**: the Linux feature that limits a container's CPU and memory; its files show limits, usage and throttling.
- **USE method**: checking utilisation, saturation and errors for each resource (Chapter 1 of Book 07).

## The problem

At 02:10 the service starts failing. Dashboards show errors, but not why. In the next ten minutes, the person on call has to decide whether the cause is the code, the container, the host, the network, DNS, TLS, the disk or the database, and then fix it without making things worse. Engineers who do this well do not guess. They follow a short list of checks for each symptom, and each check has a command with an output they know how to read.

This chapter is that list. It assumes Linux hosts, Docker or containerd, and optionally Kubernetes (Chapter 6, and Book 32). The command outputs shown are **representative examples** of what you will see, written for this book. They were not captured from a single machine. Book 17 (operating systems) and Book 18 (Linux) explain the mechanisms behind every check.

## First principle: work from the symptom toward the resource — check what changed, then check saturation and errors for each resource on the request path (USE: utilisation, saturation, errors), and mitigate before you finish diagnosing

## Step 0: the first five minutes

Before investigating any specific symptom:

1. **What changed?** Look at deploys, configuration and feature-flag changes, infrastructure changes and certificate renewals in the last few hours. Most incidents follow a change, and rolling it back is the fastest fix (Chapter 7, and Book 32, Chapter 6).
2. **How big is it?** All users or some? One region, zone, node or pod? One endpoint? Errors, latency, or both?
3. **Get a host-level overview** (Book 18), about 60 seconds of commands, following Brendan Gregg's checklist:

```bash
uptime                      # load averages: 1, 5, 15 min — rising or falling?
dmesg -T | tail -20         # kernel: OOM kills, disk errors, TCP drops, segfaults
vmstat 1 5                  # r (run queue) > CPUs = CPU saturation; si/so = swapping; wa = I/O wait
mpstat -P ALL 1 3           # one CPU at 100% = single-threaded bottleneck
pidstat 1 3                 # which processes use CPU
iostat -xz 1 3              # %util, await (ms) per disk
free -m                     # available memory (not "free")
sar -n DEV 1 3              # network throughput per interface
sar -n TCP,ETCP 1 3         # active/passive opens, retransmits
top / htop                  # overall picture
```

## Symptom: the container keeps restarting

```bash
docker ps -a --format '{{.Names}}\t{{.Status}}'        # "Restarting (137) 5 seconds ago"
docker inspect api --format '{{.State.ExitCode}} {{.State.OOMKilled}} {{.State.Error}}'
docker logs --tail 100 api                              # logs from the last run
kubectl get pod api-7d9f -o jsonpath='{.status.containerStatuses[0].lastState}'   # Kubernetes
kubectl describe pod api-7d9f | sed -n '/Last State/,/Ready/p'
```

Read the **exit code**:

| Exit code | Meaning | Usual cause |
|---|---|---|
| 0 | Process exited normally | Main process finished (wrong command, or a script that does not stay in the foreground) |
| 1, 2… | Application error | Uncaught exception, bad configuration, missing environment variable; read the logs |
| 126 / 127 | Not executable / command not found | Wrong entrypoint, missing binary, Windows line endings in a script, wrong architecture image (`exec format error`) |
| 137 (128 + 9, SIGKILL) | Killed | **OOM killer** (`OOMKilled: true`), or killed after the stop grace period expired |
| 139 (128 + 11, SIGSEGV) | Segmentation fault | Native code crash (Book 24); incompatible native module (e.g. built for glibc, running on musl/Alpine) |
| 143 (128 + 15, SIGTERM) | Terminated | Normal stop during deploy or scale-down; a problem only if unexpected |

For **OOMKilled**:

```bash
dmesg -T | grep -i -A5 'killed process'
# [Thu Dec 11 02:09:58 2026] Memory cgroup out of memory: Killed process 48213 (node) total-vm:2342012kB, anon-rss:1046232kB ...
cat /sys/fs/cgroup/<container-cgroup>/memory.max        # the limit, e.g. 1073741824 (1 GiB)
cat /sys/fs/cgroup/<container-cgroup>/memory.events     # oom_kill counter
```

Causes and fixes:

- **The runtime's heap is not sized for the container.** Set Node's `--max-old-space-size` or the JVM's `-XX:MaxRAMPercentage=75` so that the heap stays below the limit with room for off-heap memory (Book 07, Chapter 7, and Book 26).
- **A memory leak.** Memory rises steadily between restarts. Take heap snapshots and compare them (Book 07, Chapter 2).
- **A genuine need.** The working set really is larger than the limit. Raise the limit, and the request in Kubernetes, after measuring.

For a **crash loop** with `CrashLoopBackOff` in Kubernetes, the back-off delay doubles up to 5 minutes. Read the previous container's logs with `kubectl logs api-7d9f --previous`. If the container is killed by a failing **liveness probe** (the events show `Liveness probe failed`), the probe may be too strict for a slow start. Use a `startupProbe`, and do not make liveness depend on downstream services (Chapter 6).

## Symptom: high latency, CPU looks fine

Likely causes, from the most to the least common in containers:

**1. CPU throttling.** The container hits its CPU **limit** (the CFS quota) in short bursts, even though average usage looks low.

```bash
cat /sys/fs/cgroup/<container-cgroup>/cpu.max      # "200000 100000" = 2 CPUs worth of quota per 100 ms period
cat /sys/fs/cgroup/<container-cgroup>/cpu.stat
# usage_usec 8812345123
# nr_periods 912345
# nr_throttled 210877        <- 23% of periods throttled
# throttled_usec 3109822312
```

A multi-threaded runtime (the JVM, Go, or Node with a thread pool) can use 2 CPUs' worth of quota in the first 25 ms of a 100 ms period on an 8-core machine, then sit throttled for 75 ms. Requests arriving in that window wait. Fixes:

- remove CPU limits for latency-sensitive services, keeping the requests (Book 32, Chapter 1);
- raise the limit;
- reduce thread counts so they match the quota: `GOMAXPROCS`, which Go 1.25+ sets automatically from the cgroup limit, JVM `-XX:ActiveProcessorCount`, and the libuv thread pool size.

**2. Waiting on something else.** The process is blocked, not busy:

- connection-pool waits;
- slow database queries (Book 07, Chapter 3);
- DNS lookups (below);
- lock contention;
- a slow downstream service.

Traces show which span is slow (Book 07, Chapter 5). On the host, `pidstat -w 1` shows high voluntary context switches, and `offcputime` from bcc/bpftrace shows the stacks where threads wait (Book 18).

**3. Garbage collection or event-loop blocking.** Check GC pause metrics and event-loop delay (Book 07, Chapter 7).

**4. Noisy neighbours.** Other workloads on the same host saturate the disk, network or memory bandwidth. Check `iostat`, `sar -n DEV` and the CPU steal time (`st` in `vmstat`) on virtual machines.

!!! challenge "Checkpoint: read the 60-second checklist"
    Run the 60-second checklist (`uptime`, `dmesg -T | tail`, `vmstat 1 5`, `mpstat -P ALL 1 3`, `pidstat 1 3`, `iostat -xz 1 3`, `free -m`) on a Linux machine while running a CPU-heavy command such as `yes > /dev/null`. You are ready to continue if you can point to the CPU-bound process and explain what the `r` column in `vmstat` shows.

## Symptom: "No space left on device"

```bash
df -h            # which file system is full?
df -i            # inodes full? (millions of tiny files: sessions, cache, mail queue)
du -xh --max-depth=1 /var | sort -h | tail     # where is the space?
docker system df                               # images, containers, volumes, build cache
journalctl --disk-usage
```

A common trap: `df` says the disk is full, but `du` cannot find the files. A **deleted file is still held open** by a process. The space is only freed when the process closes the file, which often happens with a log file deleted by hand while the service keeps writing to it.

```bash
sudo lsof -nP +L1 | head        # open files with link count 0 (deleted)
# node  48213 app  23w  REG  259,1  41234567890  0  /var/log/app/app.log (deleted)
# free it without restarting: truncate through the process's fd
sudo truncate -s 0 /proc/48213/fd/23
```

Prevention:

- log to stdout and let the container runtime rotate logs (Docker `--log-opt max-size=50m --log-opt max-file=3`);
- use `logrotate` with `copytruncate` or a signal for applications that write files;
- prune images in CI and on hosts (`docker image prune --filter until=168h`);
- alert on disk usage **and** inode usage, with a `predict_linear` alert that fires when a disk will be full within hours (Book 32, Chapter 5);
- give logs and data separate file systems, so that full logs cannot stop the database.

## Symptom: intermittent connection errors or timeouts to another service

Work through the layers (Book 19, and Book 32, Chapter 2).

**DNS:**

```bash
dig +short api.internal.example.com          # resolves? to what?
dig api.internal.example.com | grep -E 'status|Query time'     # NXDOMAIN? SERVFAIL? slow?
cat /etc/resolv.conf                         # nameserver, search domains, ndots
```

Intermittent 5-second delays usually mean DNS timeouts and retries: an overloaded resolver, a dropped UDP packet, or the conntrack race in Kubernetes (Book 32, Chapter 2).

**TCP connection:**

```bash
nc -vz -w 3 db.internal 5432                 # can we connect at all?
ss -tan state syn-sent                       # stuck SYNs = firewall/security group dropping, or host down
ss -s                                        # totals: many TIME-WAIT? many ESTAB?
ss -tanp | awk '{print $1}' | sort | uniq -c # connection states
sar -n ETCP 1 5                              # retrans/s rising = packet loss or congestion
```

**Ephemeral port or conntrack exhaustion** on high-throughput clients that open many short connections:

```bash
cat /proc/sys/net/ipv4/ip_local_port_range        # 32768 60999 -> ~28k ports per destination IP:port
ss -tan state time-wait | wc -l                   # thousands of TIME-WAIT sockets
dmesg | grep -i conntrack                         # "nf_conntrack: table full, dropping packet"
cat /proc/sys/net/netfilter/nf_conntrack_count /proc/sys/net/netfilter/nf_conntrack_max
```

The fix is almost always **connection reuse**: keep-alive agents and pools (Book 07, Chapter 7). Tuning kernel limits comes second.

**"Too many open files"** (`EMFILE`):

```bash
cat /proc/48213/limits | grep 'open files'     # soft/hard limit for the process, e.g. 1024
ls /proc/48213/fd | wc -l                      # current count
```

Raise the limit (`LimitNOFILE=65536` in the systemd unit, `--ulimit nofile=65536:65536` for Docker), and look for leaked sockets or files if the count keeps climbing.

**Packet loss or MTU.** Small requests work but large responses hang. This is typical of overlay networks and VPNs (Book 32, Chapter 2).

```bash
ping -M do -s 1472 db.internal     # 1472 + 28 header bytes = 1500; "message too long" means the path MTU is smaller
tracepath db.internal              # discovers the path MTU
```

## Symptom: TLS and certificate errors

```bash
openssl s_client -connect api.example.com:443 -servername api.example.com </dev/null 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
# subject=CN=api.example.com
# issuer=C=US, O=Let's Encrypt, CN=R11
# notBefore=Oct 14 03:12:40 2026 GMT
# notAfter=Jan 12 03:12:39 2027 GMT
# X509v3 Subject Alternative Name: DNS:api.example.com
curl -vI https://api.example.com 2>&1 | grep -E 'SSL|subject|expire|issuer|error'
```

| Error | Cause |
|---|---|
| `certificate has expired` | Renewal failed (check cert-manager/certbot logs, DNS/HTTP challenge, rate limits) |
| `unable to get local issuer certificate` | Server sends leaf only, missing intermediate chain; or client trust store outdated (old base image) |
| `hostname mismatch` / `no alternative certificate subject name matches` | Wrong certificate for the name, missing SNI (`-servername`), wrong DNS target |
| `wrong version number` | Speaking TLS to a plain-HTTP port or vice versa |
| `certificate is not yet valid` | Clock skew on client or server — check `timedatectl`, NTP/chrony |

Prevention:

- automate renewal (ACME, cert-manager, cloud-managed certificates);
- **alert at 14 and 7 days before expiry** from an external probe;
- keep base images updated so their trust stores are current.

Certificate lifetimes are getting shorter. Let's Encrypt plans to move from 90-day to 45-day certificates by 2028, and the CA/Browser Forum's schedule caps all public TLS certificates at 47 days from 2029. Manual renewal is no longer viable.

## Symptom: the deploy succeeded but the service is broken

1. **Roll back first**, by redeploying the previous image tag or with `kubectl rollout undo deployment/api`. Debug afterwards.
2. Compare the old and new versions:
   - the image digest (not just the tag);
   - environment variables and secrets;
   - configuration maps;
   - database migrations that ran.

   A migration that is not backward compatible is the classic case where rolling back the code does not fix the problem. That is why migrations use expand-and-contract (Chapter 4, and Book 12).
3. Check that health checks test what matters. A `/healthz` that returns 200 while the database connection fails lets a broken deploy pass the rollout. Make readiness check critical dependencies **lightly** (with short timeouts and cached results), and keep liveness local to the process.
4. Check the **environment differences** between staging and production: data volume, feature flags, secrets, network policies, IAM permissions. `AccessDenied` errors after a deploy usually mean the new code calls an API that the role does not allow.

## Symptom: the database is slow (seen from the application)

From the application host:

```bash
# connection pool saturation (application metrics): pool wait time > 0, active == max
# database side (PostgreSQL):
psql -c "SELECT state, wait_event_type, wait_event, count(*) FROM pg_stat_activity GROUP BY 1,2,3 ORDER BY 4 DESC;"
psql -c "SELECT pid, now()-query_start AS dur, left(query,80) FROM pg_stat_activity WHERE state <> 'idle' ORDER BY dur DESC LIMIT 10;"
psql -c "SELECT * FROM pg_locks WHERE NOT granted;"      # who is waiting for locks
```

What to look for:

- many sessions `idle in transaction`: the application holds transactions open while doing other work;
- `Lock` waits behind one long transaction or a migration;
- `IO` waits from a cold cache or missing indexes.

Book 07, Chapter 3, and Book 21 cover the fixes. The emergency mitigation for a runaway query is `SELECT pg_cancel_backend(pid)`, then `pg_terminate_backend(pid)` if needed. Record what you cancelled.

## Building the habit

- **Write runbooks from real incidents.** For each alert, record the symptom, the commands, how to read them, the mitigation and the escalation path (Book 32, Chapter 5).
- **Practise on purpose.** Break a staging environment deliberately: fill a disk, set a tiny memory limit, block a port with a security group, expire a test certificate, kill the DNS resolver. Then diagnose each failure with this playbook. Chaos experiments formalise this (Book 32, Chapter 6).
- **Make the information easy to reach**: dashboards per service with the USE and RED metrics, deploy markers, links to logs and traces, and a debug container image (`nicolaka/netshoot`) available in every cluster.

## What comes next

Book 08 is complete. You can deploy, operate and troubleshoot production systems. Production systems also face attackers, and every layer you built (APIs, auth, containers, cloud) has security risks. Book 09 covers security.

!!! summary "Chapter summary"
    - Start every incident with what changed, the scope, and a 60-second host overview (uptime, dmesg, vmstat, mpstat, pidstat, iostat, free, sar).
    - Restarting containers: read exit codes (137 = SIGKILL/OOM, 139 = segfault, 127 = not found), check OOM events and cgroup limits, size runtime heaps to the container, use previous logs and startup probes.
    - Latency without CPU usage: check cgroup CPU throttling (`cpu.stat`), off-CPU waits, GC/event-loop pauses and noisy neighbours.
    - Full disks: check blocks and inodes, find deleted-but-open files with `lsof +L1`, rotate logs, prune images, alert predictively.
    - Connection problems: test DNS, TCP, ephemeral ports and conntrack, file-descriptor limits and MTU layer by layer; fix with connection reuse first.
    - TLS: inspect certificates with `openssl s_client`, recognise common errors (expiry, missing intermediates, SNI, clock skew), automate renewal and alert well before expiry.
    - Broken deploys: roll back first, compare digests, configuration and migrations, make readiness meaningful; slow databases: inspect `pg_stat_activity` and locks.
    - Turn incidents into runbooks and practise failures deliberately.

!!! summary "Book 08 summary"
    You can take an application from a laptop to production: harden and operate Linux servers, configure reverse proxies with HTTPS, containerize with Docker and Compose, automate testing and delivery with CI/CD and safe release strategies, build on AWS with infrastructure as code, run workloads on Kubernetes when justified, operate production responsibly with backups, incident response, postmortems and readiness reviews, and troubleshoot failures systematically — restarts and OOM kills, CPU throttling, full disks, connection and DNS problems, TLS errors, bad deploys and slow databases. Next: **Book 09 — Security.**

!!! exercise "Exercises"
    1. Run the 60-second checklist on a server you use and write down what each output tells you about its health.
    2. Start a container with `--memory=128m` running a program that allocates steadily; observe exit code 137, the `OOMKilled` flag and the kernel log line.
    3. Give a container `--cpus=0.5`, run a CPU-heavy benchmark, and read `nr_throttled` and `throttled_usec` from its `cpu.stat`.
    4. Delete a log file while a process is still writing to it, confirm with `df` and `lsof +L1` that the space is not freed, and free it without a restart.
    5. Write a runbook for your service's most likely failure using the structure of this chapter, then test it in a staging game day.

!!! quiz "Quiz"
    1. A container exits with code 137 and `OOMKilled: false`. What else could have sent SIGKILL?
    2. A service's p99 latency doubled, CPU usage is 30% and `cpu.stat` shows `nr_throttled` at 40% of periods. What is happening and what are two fixes?
    3. `df -h` shows 100% used, but `du` finds only 60% used. What is the most likely cause and how do you free the space without restarting?
    4. A client gets intermittent 5-second delays only on the first request to a new hostname. Which layer do you suspect, and which command confirms it?
    5. After a deploy, requests fail with `AccessDenied` from S3. Nothing changed in Terraform. What is the likely cause?
