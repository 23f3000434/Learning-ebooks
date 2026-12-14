# Performance Analysis and Troubleshooting on Linux

## Where we are

Chapters 1–6 covered the tools. This chapter combines them into a method for performance and failure analysis: the USE method (utilisation, saturation and errors for every resource), the first 60 seconds on a slow machine, CPU, memory, disk and network investigations, eBPF tools for safe deep visibility in production, troubleshooting playbooks and a worked incident. It applies Books 16–17 to live systems and complements Book 07.

Ideas this chapter uses:

- **Utilisation and saturation**: how busy a resource is, and how much work is queued waiting for it (Book 07, Chapter 1).
- **Load average**: the average number of runnable and uninterruptible tasks over 1, 5 and 15 minutes.
- **eBPF**: safe programs run inside the kernel to trace events with low overhead (Book 19, Chapter 7).

## The problem

An alert fires: "API latency p99 > 2 s". You SSH into a server. What do you run, in what order, and how do you interpret it? Without a method, engineers run `top`, see nothing obvious, and restart the service. With a method, the first 60 seconds narrow the problem to CPU, memory, disk, network, or the application — and the right tools take it from there.

## First principle: for every resource, check utilization, saturation and errors (the USE method)

Brendan Gregg's **USE method**:

| For each resource | Ask |
|---|---|
| **Utilization** | How busy is it (percent of time or capacity)? |
| **Saturation** | Is work queuing because it is overloaded? |
| **Errors** | Are there error events? |

Resources: CPUs, memory, disks, network interfaces, and software resources (thread pools, connection pools, file descriptors, locks). Saturation is often the key signal: a resource can be 70% utilized on average and still queue work in bursts.

For **services**, the complementary **RED method** (Rate, Errors, Duration — Book 07) tells you whether users are affected; USE tells you which resource is responsible.

## The first 60 seconds

Run these ten commands in order (adapted from Netflix's performance team checklist):

```bash
uptime                     # 1. load averages: rising or falling?
dmesg -T | tail -20        # 2. kernel errors: OOM kills, I/O errors, TCP drops, hardware
vmstat 1 5                 # 3. run queue, memory, swap, I/O wait, context switches
mpstat -P ALL 1 3          # 4. per-CPU balance (one hot CPU = single-threaded bottleneck or IRQs)
pidstat 1 3                # 5. per-process CPU
iostat -xz 1 3             # 6. disk utilization, queue, latency
free -m                    # 7. memory and available memory
sar -n DEV 1 3             # 8. network throughput per interface
sar -n TCP,ETCP 1 3        # 9. TCP connections/s and retransmissions
top                        # 10. overview, sanity check
```

(`mpstat`, `pidstat`, `iostat` and `sar` are in the `sysstat` package — install it on every server image.)

### Reading vmstat

```text
$ vmstat 1
procs -----------memory---------- ---swap-- -----io---- -system-- ------cpu-----
 r  b   swpd   free   buff  cache   si   so    bi    bo   in   cs us sy id wa st
14  0      0 1204332 82012 9120336    0    0     4   120 9812 21004 88 10  2  0  0
```

| Column | Meaning | Concern |
|---|---|---|
| `r` | Runnable tasks (running + waiting for CPU) | Consistently > number of CPUs = CPU saturation |
| `b` | Tasks blocked in uninterruptible sleep (usually I/O) | > 0 consistently = I/O waits |
| `si`/`so` | Swap in/out | Any sustained value = memory pressure |
| `us`/`sy` | User/system CPU | High `sy` = syscall or kernel overhead (small I/O, context switches, locks) |
| `wa` | CPU idle waiting for I/O | High with `b` > 0 = disk bottleneck |
| `st` | Stolen by the hypervisor | High = noisy neighbours or a burstable instance out of credits |

The example: 14 runnable tasks, 88% user CPU, nothing idle — CPU-bound (assuming fewer than 14 CPUs). Next step: which process (`pidstat`) and which code (`perf`).

### Reading iostat

```text
$ iostat -xz 1
Device   r/s    w/s   rkB/s    wkB/s  r_await w_await aqu-sz  %util
nvme1n1 812.0 4120.0 13120.0 98410.0    0.21    18.40  76.10  99.80
```

| Column | Meaning |
|---|---|
| `r/s`, `w/s` | Read/write operations per second |
| `rkB/s`, `wkB/s` | Throughput |
| `r_await`, `w_await` | Average time per request **including queueing** (ms) |
| `aqu-sz` | Average queue size — saturation |
| `%util` | Percent of time the device had requests — on SSDs/NVMe (which serve many requests in parallel), 100% does **not** necessarily mean saturated; use latency and queue size |

Here writes take 18 ms each with a queue of 76 — the disk is saturated with writes. Next: which process (`iotop`, `pidstat -d 1`) and which files (`biotop`, `opensnoop` below).

## CPU investigations

```bash
top -H -p PID                        # threads of a process (find the hot thread)
pidstat -t -p PID 1                  # per-thread CPU over time
perf top -p PID                      # live hottest functions
perf record -F 99 -g -p PID -- sleep 30 && perf report    # sampled profile
```

`perf` needs symbols: compiled languages need debug info or frame pointers; JIT runtimes need perf maps (`node --perf-basic-prof`, JVM via async-profiler, Python 3.12+ `-X perf`). Generate flame graphs as described in Book 16, Chapter 8.

High system CPU: `perf top` shows kernel functions; `strace -c -p PID` (briefly — it slows the process) or `perf trace -s -p PID` shows which syscalls dominate.

## Memory investigations

```bash
free -m                                    # available memory
ps aux --sort=-rss | head                  # largest processes by resident memory
smem -tk -s pss                            # proportional memory per process
cat /proc/PID/smaps_rollup                 # breakdown: anonymous, file-backed, swap
cat /proc/pressure/memory                  # stall time due to memory
grep -E 'oom|Killed process' /var/log/kern.log; journalctl -k | grep -i oom
slabtop                                    # kernel memory (dentry/inode caches)
```

Runtime-specific memory tools: `jcmd PID GC.heap_info` and Native Memory Tracking (JVM, Book 26), heap snapshots (Node.js), `pprof` heap profiles (Go), `tracemalloc`/`memray` (Python).

## Disk investigations

```bash
iotop -oPa                       # processes doing I/O (accumulated)
pidstat -d 1                     # per-process read/write rates
lsof -p PID                      # files a process has open
```

## Network investigations

```bash
ss -s                            # connection counts by state
ss -tin                          # per-connection RTT, congestion window, retransmissions
nstat -az | grep -iE 'retrans|drop|overflow|listen'   # kernel network counters
sar -n EDEV 1                    # interface errors and drops
```

Counters worth knowing: `TcpExtListenOverflows` / `ListenDrops` (accept queue full — app not accepting fast enough), `TcpRetransSegs` (packet loss or congestion), `TcpExtTCPTimeouts`. Book 19 explains them.

## eBPF tools: production-safe deep visibility

The BCC tools (`bpfcc-tools` package; names end in `-bpfcc` on Ubuntu) and `bpftrace` trace kernel events with low overhead:

| Tool | Shows | Typical question |
|---|---|---|
| `execsnoop` | Every new process | "What is spawning thousands of short-lived processes?" |
| `opensnoop` | Every file open, with errors | "Which config file is it actually reading?" "Why ENOENT?" |
| `biolatency` | Histogram of disk I/O latency | "Are disk latencies bimodal?" |
| `biotop`, `biosnoop` | Disk I/O by process / per request | "Who is hammering the disk?" |
| `ext4slower`, `xfsslower` | File system operations slower than N ms | "Which file reads are slow?" |
| `tcpconnect`, `tcpaccept` | New TCP connections | "Who connects to what?" |
| `tcpretrans` | Each TCP retransmission with addresses | "Which peer is losing packets?" |
| `tcplife` | Connection lifespans and bytes | "Are connections being reused?" |
| `runqlat` | Run queue latency histogram | "Do threads wait for CPU?" |
| `offcputime` | Where threads block, with stacks | "Why is it slow but not using CPU?" |
| `profile` | CPU stack sampling | Flame graphs without perf setup |
| `cachestat` | Page cache hit ratio | "Is the working set cached?" |
| `oomkill` | OOM kill events with details | "What was killed and why?" |

```text
$ sudo opensnoop-bpfcc -x -p 4211          # only failed opens of PID 4211
PID    COMM      FD ERR PATH
4211   node      -1   2 /app/config/production.local.json
4211   node      -1   2 /app/node_modules/sharp/build/Release/sharp-linux-x64.node
```

The second line explains a crash on startup in one command: a native module is missing for this platform.

`bpftrace` one-liners for custom questions:

```bash
# count system calls by process
sudo bpftrace -e 'tracepoint:raw_syscalls:sys_enter { @[comm] = count(); }'
# histogram of read() sizes for a process
sudo bpftrace -e 'tracepoint:syscalls:sys_exit_read /pid == 4211/ { @bytes = hist(args->ret); }'
```

!!! challenge "Checkpoint: the first 60 seconds"
    Run the first-60-seconds command list from this chapter (`uptime`, `dmesg -T | tail`, `vmstat 1`, `mpstat -P ALL 1`, `pidstat 1`, `iostat -xz 1`, `free -m`, `sar -n DEV 1`, `sar -n TCP,ETCP 1`, `top`) on a machine while generating load with `stress-ng` (CPU, then memory, then I/O). You are ready to continue if you can identify the saturated resource in each case from the output alone.

## Troubleshooting playbooks

| Symptom | Investigate | Common causes |
|---|---|---|
| High load average, low CPU use | `vmstat` `b` column, `ps -eo stat,pid,cmd \| grep ^D` | Tasks in D state: slow disk, NFS hang |
| One CPU at 100%, others idle | `mpstat -P ALL`, `top -H` | Single-threaded bottleneck (Node.js main thread, Redis), interrupt affinity |
| High `st` (steal) | `vmstat`, cloud metrics | Burstable instance out of CPU credits; noisy neighbour |
| Latency spikes every ~100 ms in containers | cgroup `cpu.stat` `nr_throttled` | CPU limit throttling (Book 17) |
| Memory grows until OOM kill | runtime heap metrics, `smaps_rollup` | Leak, unbounded cache, allocator fragmentation, heap > container limit |
| Disk full | `df -h`, `df -i`, `du -x`, `lsof +L1` | Logs, deleted-open files, Docker data, WAL |
| Slow disk | `iostat -x`, `biolatency` | Saturated volume (cloud IOPS limit), fsync-heavy workload, failing disk |
| Connection errors under load | `ss -s`, `nstat` listen drops, FD count | Backlog full, FD limit, connection pool exhaustion, ephemeral port exhaustion |
| Intermittent timeouts to a dependency | `tcpretrans`, `mtr`, `curl -w` | Packet loss, DNS latency, overloaded dependency |
| Process won't start | `journalctl -u`, `strace -f`, `opensnoop` | Missing file, permission, port in use, missing library |

## A worked incident

Alert: p99 latency of the `search` service rose from 120 ms to 1.8 s at 09:40.

1. `uptime`: load 31 on a 16-CPU instance, rising.
2. `vmstat 1`: `r` ≈ 30, `us` 92%, no swap, no `wa` → CPU saturated.
3. `pidstat 1`: the `search` Java process uses 1,480% CPU.
4. `top -H -p PID`: many threads named `GC Thread#n` busy → garbage collection.
5. `jcmd PID GC.heap_info` and GC logs: heap 95% full after each collection; full GCs every few seconds.
6. A deploy at 09:35 added an in-memory cache without a size limit; it fills the heap.
7. Mitigation: roll back. Fix: bound the cache (size and TTL), add a heap-usage alert.

Each step used the previous step's result to choose the next tool.

## What comes next

Book 18 is complete: you can operate and troubleshoot Linux systems from the command line. Book 19 explains the networks those systems communicate over in depth: links and IP, routing and BGP, TCP and UDP, DNS and TLS, HTTP versions and QUIC, load balancers and the Linux network stack.

!!! summary "Chapter summary"
    - Use USE (utilization, saturation, errors) per resource and RED per service.
    - The first 60 seconds: `uptime`, `dmesg`, `vmstat`, `mpstat`, `pidstat`, `iostat`, `free`, `sar -n DEV/TCP`, `top`.
    - Read vmstat (`r`, `b`, `si/so`, `us/sy/wa/st`) and iostat (`await`, `aqu-sz`; `%util` is misleading on SSDs).
    - Drill down with `perf`, runtime profilers, `smem`/`smaps`, `iotop`, `ss`/`nstat`.
    - eBPF tools (`execsnoop`, `opensnoop`, `biolatency`, `tcpretrans`, `runqlat`, `offcputime`) answer specific questions safely in production.
    - Keep symptom → cause playbooks; let each command's result choose the next.

!!! summary "Book 18 summary"
    You can now explain how the shell expands and runs commands, process text with grep, sed, awk, sort and jq, write robust Bash scripts, administer users, packages, systemd services, logs, timers and SSH, diagnose networks layer by layer with ip, ss, dig, curl, openssl and tcpdump, manage disks, LVM, RAID and backups, and analyze performance with the USE method, sysstat, perf and eBPF tools. Next: **Book 19 — Computer Networks in Depth**.

!!! exercise "Exercises"
    1. Install `sysstat` and `bpfcc-tools` on a VM. Run the 60-second checklist while running `stress-ng --cpu 8`, then `--vm 2 --vm-bytes 90%`, then `--hdd 4`. Write down what changes in each case.
    2. Use `opensnoop` to find every file read by `nginx -t` and by a Node.js app on startup.
    3. Use `biolatency` while running a `fio` random-write job; compare histograms for queue depth 1 and 64.
    4. Create a CPU-throttled container (`--cpus=0.5`) running a busy service; find the evidence of throttling from the host.
    5. Write your own one-page incident playbook for the services you run, using this chapter's table as a starting point.

!!! quiz "Quiz"
    1. Load average is 16 on an 8-core machine but CPU is 30% used. What does this suggest?
    2. `vmstat` shows high `si`/`so` columns. What is happening and what is the impact?
    3. `iostat` shows a disk at 100% `%util`. Why does that not necessarily mean the NVMe drive is saturated?
    4. How do you find which process is causing high disk I/O?
    5. Why are eBPF tools often safer for production investigation than `strace`?
