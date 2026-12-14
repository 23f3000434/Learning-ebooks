# The Path of a Packet Through Linux, and High-Performance Networking

## Where we are

Chapter 6 covered the network between machines. This final chapter goes inside a Linux host: the path of a packet from the network card through interrupts, offloads, queues, netfilter and connection tracking, and socket buffers to your program. Every queue can overflow and drop packets. It also covers eBPF and XDP, kernel bypass, and how to benchmark a network path properly, building on Book 17, Chapter 6.

Ideas this chapter uses:

- **Interrupt**: a hardware signal that makes the CPU run a kernel handler (Book 17, Chapter 1).
- **Ring buffer**: a fixed-size circular queue, used between the NIC and the kernel.
- **eBPF**: programs loaded into the kernel to observe or process events safely (Book 18, Chapter 7).

## The problem

A service handles 50,000 requests per second, and then latency rises while CPU is only 40% used: one core is at 100% handling network interrupts. A Kubernetes node drops packets with `nf_conntrack: table full`. A load test from one client machine cannot exceed 20,000 connections per second. A UDP-based metrics pipeline silently loses 5% of datagrams. All of these happen inside the Linux kernel's network stack, between the network card and your `read()` call.

## First principle: a packet passes through a fixed series of kernel stages, each with its own queue — and every queue can overflow

```text
receive path
NIC hardware queues (RX rings)  ──DMA──►  memory
   │ interrupt (or polling)
   ▼
NAPI softirq: driver polls packets, builds sk_buff structures      (ksoftirqd, per CPU)
   │  GRO merges consecutive TCP segments into bigger ones
   ▼
XDP hook (eBPF, earliest point, can drop/redirect at line rate)
   ▼
tc ingress (eBPF/qdisc classifiers)
   ▼
netfilter: PREROUTING (conntrack, DNAT)  → routing decision → INPUT (filter) 
   ▼
IP → TCP/UDP: find the socket, process ACKs/windows
   ▼
socket receive buffer  ──►  application read()/recv()/epoll wakeup

send path (reverse)
write() → socket send buffer → TCP (segmentation, cwnd) → IP routing → netfilter OUTPUT/POSTROUTING (SNAT)
→ qdisc (fq, fq_codel: queueing, pacing) → driver TX ring → NIC (TSO/GSO splits large segments)
```

Each stage has counters. Learning where to read them is most of high-performance network debugging.

## The NIC and interrupts

Modern NICs have **multiple receive and transmit queues**. **RSS (receive side scaling)** hashes each packet's addresses and ports to pick a queue, and each queue raises interrupts on a particular CPU. This spreads work across cores while keeping each flow on one core (no reordering).

```bash
ethtool -l ens5                  # number of queues (channels)
ethtool -g ens5                  # ring buffer sizes (current and maximum)
ethtool -S ens5 | grep -iE 'drop|miss|err|fifo'    # NIC-level drops
cat /proc/interrupts | grep ens5 # interrupts per queue per CPU
grep -E 'NET_RX|NET_TX' /proc/softirqs
```

Common problems:

| Symptom | Cause | Fix |
|---|---|---|
| One CPU at 100% in `si` (softirq) in `top`, others idle | All queues' interrupts on one CPU, or the NIC has one queue | Spread IRQ affinity (`irqbalance`, or set `/proc/irq/N/smp_affinity`), enable more queues (`ethtool -L ens5 combined 8`), **RPS/RFS** (software steering) for single-queue virtual NICs |
| `rx_missed_errors`, `rx_no_buffer_count` rising | Ring buffer overflows during bursts | Larger rings (`ethtool -G ens5 rx 4096`), more queues |
| High softirq CPU at high packet rates | Per-packet overhead | Bigger packets (GRO, jumbo frames), fewer packets (batching), XDP for filtering |

On cloud instances, network performance is also limited by the **instance type**: AWS documents baseline and burst bandwidth per type and enforces packets-per-second and connection-tracking allowances per interface (`ethtool -S` shows `bw_in_allowance_exceeded`, `pps_allowance_exceeded`, `conntrack_allowance_exceeded` on ENA). When those counters increase, the instance is too small for the traffic, regardless of CPU usage.

## Offloads

The kernel and NIC reduce per-packet work by handling large chunks:

| Offload | Direction | What it does |
|---|---|---|
| **TSO / GSO** (TCP/generic segmentation offload) | Send | The stack hands the NIC (or the last software layer) a 64 KB "super-packet"; it is split into MTU-sized packets at the end |
| **GRO / LRO** (generic/large receive offload) | Receive | Consecutive packets of a flow are merged into one large packet before TCP processing |
| Checksum offload | Both | NIC computes/verifies checksums |
| UDP GSO/GRO | Both | The same for UDP — important for QUIC performance |
| kTLS offload | Send | NIC encrypts TLS records (some NICs) |

`ethtool -k ens5` lists offloads. Because of offloads, `tcpdump` on the sending host may show packets larger than the MTU — they are split later; this is normal.

## Socket buffers and drops

```bash
nstat -az | grep -iE 'RcvbufErrors|SndbufErrors|InErrors|ListenOverflows|ListenDrops|TCPBacklogDrop|PruneCalled'
ss -tmn                  # per-socket memory: skmem:(r...,rb...,t...,tb...)
cat /proc/net/udp        # UDP sockets with drop counters (last column)
netstat -su              # UDP: "receive buffer errors"
```

**UDP drops**: when the application does not read datagrams fast enough, the socket's receive buffer fills and new datagrams are dropped (`RcvbufErrors`). There is no retransmission — metrics, logs or DNS responses vanish silently. Fixes: increase the buffer (`SO_RCVBUF`, limited by `net.core.rmem_max`), read faster (more threads, `recvmmsg` to receive many datagrams per call, `SO_REUSEPORT` to spread across sockets), or use TCP.

**TCP accept queue overflow** (`ListenOverflows`): see Chapter 3 and Book 18.

## Netfilter and connection tracking

**Netfilter** hooks (PREROUTING, INPUT, FORWARD, OUTPUT, POSTROUTING) run iptables or nftables rules. **conntrack** records every connection (or UDP flow) passing through NAT or stateful rules:

```bash
sudo conntrack -S                              # per-CPU statistics: found, insert_failed, drop
sudo conntrack -C                              # current entry count
sysctl net.netfilter.nf_conntrack_max          # limit
sysctl net.netfilter.nf_conntrack_tcp_timeout_established   # default 5 days (432000 s)
dmesg | grep conntrack                         # "nf_conntrack: table full, dropping packet"
```

Each entry uses ~300 bytes; the default maximum scales with memory and is often 65,536–262,144. A Kubernetes node or NAT host handling many short connections (each lingers in TIME_WAIT-equivalent states) can fill it, causing random connection failures. Fixes: raise `nf_conntrack_max` (and the hash table size), shorten timeouts for closed states, reuse connections, and exempt high-volume traffic that does not need tracking with `NOTRACK` rules (e.g., DNS on a busy resolver).

**iptables scaling**: kube-proxy in iptables mode creates rules per Service and endpoint, evaluated sequentially; with tens of thousands of Services, rule updates take seconds to minutes and per-packet evaluation grows. **IPVS mode** (hash tables), **nftables mode** (kube-proxy's newer backend) and **eBPF datapaths** (Cilium) scale far better.

!!! challenge "Checkpoint: find the drops"
    On a Linux machine, read `nstat -az | grep -i -E "drop|overflow|retrans"`, `ss -tmi` for one busy connection, and `ethtool -S <interface>` for drop counters. Generate load with `iperf3`. You are ready to continue if you can name which counters would show NIC ring overflow, socket receive-buffer overflow and TCP retransmissions.

## eBPF and XDP

**eBPF** lets you attach verified programs to kernel hooks. For networking:

- **XDP** (eXpress Data Path): runs in the driver before an `sk_buff` is even allocated. It can drop, pass, rewrite or redirect packets at tens of millions of packets per second per server. Used for DDoS mitigation (Cloudflare drops attack traffic with XDP), load balancing (Meta's **Katran** is an XDP L4 load balancer), and firewalls.
- **tc eBPF**: programmable classification and rewriting on ingress and egress, with full packet metadata.
- **Socket-level eBPF** (sockops, sk_msg): accelerate local connections (Cilium can short-circuit pod-to-pod traffic on the same node).
- **Observability**: the BCC tools in Book 18 (`tcpretrans`, `tcplife`, `tcpconnect`) read kernel events with eBPF.

**Cilium** uses eBPF to implement Kubernetes Services, NetworkPolicies (including L7 policies), encryption and observability (**Hubble** shows every flow and dropped packet with reasons), replacing iptables entirely.

## Kernel bypass

For extreme packet rates, some systems skip the kernel stack entirely:

| Technology | How | Used by |
|---|---|---|
| **DPDK** | User-space drivers poll NIC queues directly; dedicated cores spin | Telecom, software routers, some load balancers and firewalls |
| **AF_XDP** | Sockets that receive packets straight from XDP into user-space memory | Middle ground: keeps the kernel driver |
| **RDMA** (InfiniBand, RoCE) | NICs read/write remote memory directly, bypassing both kernels and CPUs | HPC, ML training clusters (GPU-to-GPU across servers), storage |
| **io_uring** with zero-copy send/receive | Batched asynchronous syscalls, fewer copies | High-performance servers on standard stacks |

Typical web services do not need kernel bypass: a well-configured Linux stack handles millions of packets per second per server. Bypass adds operational cost (dedicated cores, custom stacks, no standard tools).

## Benchmarking a network path properly

```bash
iperf3 -c HOST -P 8 -t 30                  # throughput (TCP)
iperf3 -c HOST -u -b 2G -l 1400            # UDP, loss and jitter
sockperf ping-pong -i HOST -p 11111        # latency (request/response round trips)
netperf -H HOST -t TCP_RR                  # transactions per second with 1-byte request/response
wrk -t8 -c400 -d30s --latency http://HOST/ # HTTP load (Book 07)
```

Rules: run the load generator on a **different machine** from the system under test, check that the client is not the bottleneck (its CPU, ephemeral ports, connection-tracking limits), warm up connections, report percentiles not averages, and compare with the instance's documented network limits.

## A worked investigation

A metrics collector (UDP, StatsD protocol) receives 400,000 datagrams/s and dashboards show gaps.

1. `netstat -su` → `receive buffer errors` increasing by ~20,000/s: the socket buffer overflows (5% loss).
2. `ss -uamn sport = :8125` shows `rb212992` (208 KB buffer) — the default, filled by a 50 ms pause.
3. `top -H` shows the collector's single reading thread at 100% CPU.
4. Fixes: raise `net.core.rmem_max` and set `SO_RCVBUF` to 16 MB (absorbs pauses), use `SO_REUSEPORT` with 4 reader threads (spreads load across cores), read with `recvmmsg` in batches of 64 (fewer syscalls).
5. Result: `receive buffer errors` flat; CPU per datagram reduced by ~60%.

## Map of counters

| Question | Where to look |
|---|---|
| Does the NIC drop? | `ethtool -S` (`rx_missed`, `*_allowance_exceeded`), `ip -s link` |
| Is softirq processing a bottleneck? | `top` `si`, `/proc/softirqs`, `/proc/net/softnet_stat` (2nd column = drops, 3rd = time squeeze) |
| Is conntrack full? | `conntrack -S`, `dmesg` |
| Are firewalls dropping? | `iptables -L -v` counters, `nft list ruleset` counters, Cilium/Hubble drops |
| Are listen queues overflowing? | `nstat` `ListenOverflows`, `ss -ltn` Recv-Q |
| Are sockets overflowing? | `nstat` `RcvbufErrors`, `netstat -su` |
| Are there retransmissions? | `nstat` `TcpRetransSegs`, `tcpretrans`, `ss -ti` |

## What comes next

Book 19 is complete: you understand networks from Ethernet frames to load balancers and the kernel's packet path. Book 20 turns to algorithms and data structures in depth: complexity, the core structures, graphs, dynamic programming and the patterns used in interviews and real systems.

!!! summary "Chapter summary"
    - A packet passes NIC rings, NAPI softirq, GRO, XDP, tc, netfilter/conntrack, routing, TCP/UDP and socket buffers; every queue has drop counters.
    - Spread interrupts with RSS, IRQ affinity and RPS; watch NIC and cloud allowance counters; instance size limits bandwidth, packets per second and tracked connections.
    - Offloads (TSO/GSO, GRO, checksum, UDP GSO) reduce per-packet costs.
    - UDP drops silently when receive buffers overflow — size buffers, batch reads, spread with SO_REUSEPORT.
    - conntrack tables fill on busy NAT/Kubernetes nodes; iptables rule chains scale poorly — IPVS, nftables and eBPF (Cilium) scale better.
    - XDP and eBPF provide programmable fast paths; DPDK, AF_XDP and RDMA bypass the kernel for specialized needs.

!!! summary "Book 19 summary"
    You can now explain and debug networks from Ethernet frames and ARP to subnet plans, IPv6 and NAT; routing tables, BGP and anycast; TCP handshakes, TIME_WAIT, windows, congestion control, Nagle and keepalives; UDP; DNS resolution and caching; the TLS 1.3 handshake and certificate operations; HTTP/1.1, HTTP/2, HTTP/3 and QUIC; gRPC and WebSockets on the wire; L4 and L7 load balancing, CDNs, service meshes, Kubernetes networking and VPNs; and the Linux network stack with its queues, counters, conntrack, eBPF and XDP. Next: **Book 20 — Data Structures and Algorithms in Depth**.

!!! exercise "Exercises"
    1. On a Linux VM, display the NIC's queues, ring sizes and interrupt distribution; run `iperf3 -P 8` and watch `/proc/interrupts` and `top` (`si`).
    2. Write a UDP receiver that sleeps 100 ms every second while a sender transmits 100,000 datagrams/s; measure drops with `netstat -su`, then fix them with buffer size and batching.
    3. Fill the conntrack table on a test VM (lower `nf_conntrack_max` to 1,000, then open many connections) and observe the kernel message and failures.
    4. Install Cilium in a kind or minikube cluster and use Hubble to observe flows and a NetworkPolicy drop.
    5. Write a minimal XDP program (with `xdp-tools` or libbpf examples) that drops UDP packets to one port, and measure its effect with a packet generator.

!!! quiz "Quiz"
    1. A service behind a NAT gateway or busy firewall sees random connection failures at high connection rates. Which kernel table may be full, and how do you check?
    2. What do GRO and TSO do, and why can they confuse `tcpdump` output?
    3. What is the listen backlog, and what happens when it overflows during a traffic spike?
    4. When is kernel bypass (DPDK) or XDP worth its complexity?
    5. Why should network benchmarks use several parallel streams and report both throughput and latency?
