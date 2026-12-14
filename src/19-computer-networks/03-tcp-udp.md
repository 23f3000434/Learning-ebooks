# TCP in Depth, and UDP

## Where we are

Chapter 2 showed how packets travel between networks, without guarantees. This chapter covers TCP in depth: the header, the three-way handshake, connection termination and TIME_WAIT, acknowledgements and retransmission, flow control, congestion control (Reno, CUBIC, BBR), Nagle and delayed ACKs, and common production problems. It also covers UDP and when to use it.

Ideas this chapter uses:

- **Round-trip time (RTT)**: the time for a packet to go and a reply to come back (Book 00, Chapter 4).
- **Bandwidth-delay product**: bandwidth × RTT, the amount of data "in flight" needed to fill a path.
- **Socket**: the kernel object a program uses to send and receive network data (Book 17, Chapter 6).

## The problem

Most backend performance and reliability problems that "look like the network" are TCP behaviour: a service that calls another 50 times per request is slow because each call opens a new connection; a server runs out of ports because of `TIME_WAIT`; a file transfer across continents uses 3% of the link because of window sizes; small messages are delayed by 40 ms because of Nagle's algorithm meeting delayed ACKs; idle database connections die silently behind a NAT. Knowing TCP's mechanisms turns these from mysteries into checklist items.

## First principle: TCP builds a reliable, ordered byte stream on top of unreliable packets, using sequence numbers, acknowledgements, retransmission and windows

IP delivers packets **best effort**: they can be lost, duplicated, reordered or corrupted. TCP provides:

- **Connection setup** between two endpoints (IP + port on each side).
- **Reliability**: every byte has a **sequence number**; the receiver **acknowledges** bytes received; missing data is **retransmitted**.
- **Ordering**: data is delivered to the application in order.
- **Flow control**: the sender never sends more than the receiver can buffer.
- **Congestion control**: the sender slows down when the network is overloaded.

The cost: handshake latency, head-of-line blocking (one lost packet holds back all later data), and per-connection state in the kernel.

## The TCP header

| Field | Purpose |
|---|---|
| Source port, destination port | Identify the processes (16 bits each) |
| Sequence number | Position of this segment's first byte in the stream |
| Acknowledgement number | Next byte the sender expects to receive (cumulative ACK) |
| Flags | `SYN` (open), `ACK`, `FIN` (close), `RST` (abort), `PSH`, `URG`, `ECE`/`CWR` (ECN) |
| Window | How many bytes the sender of this segment can accept (flow control) |
| Checksum | Detects corruption |
| Options | MSS, window scaling, SACK permitted, timestamps |

A connection is identified by the **4-tuple** (source IP, source port, destination IP, destination port). This matters for limits: a client can open ~28,000–64,000 connections to **one** server IP and port from one source IP (limited by its ephemeral port range), but unlimited connections to different destinations.

## Connection establishment: the three-way handshake

```text
client                                   server (listening)
  │ ── SYN, seq=x, options(MSS, wscale, SACK, TS) ──►   │   SYN queue
  │ ◄── SYN-ACK, seq=y, ack=x+1, options ────────────   │
  │ ── ACK, ack=y+1 ────────────────────────────────►    │   accept queue → accept()
  │       (client may send data with this ACK)           │
```

- Costs **one round trip** before the client can send data. From India to a US-East server (RTT ~200 ms), that is 200 ms before the first request byte — plus TLS (Chapter 4). This is why connection reuse matters so much.
- The server keeps half-open connections in a **SYN queue** and completed ones in an **accept queue** until the application calls `accept()`. If the accept queue overflows (`ListenOverflows` in `nstat`), new connections are dropped and clients retry after 1 s, 3 s... — visible as latency spikes of exactly ~1 second (Book 18, Chapter 5).
- **SYN floods** fill the SYN queue with fake handshakes; Linux defends with **SYN cookies** (`net.ipv4.tcp_syncookies=1`), encoding the state in the sequence number instead of storing it.
- **TCP Fast Open** lets repeat clients send data in the SYN using a cookie, saving a round trip; deployment is limited because middleboxes interfere.

### Connection setup failures and timeouts

If no SYN-ACK arrives, the client retransmits the SYN with exponential backoff (1 s, 2 s, 4 s, ...). Linux's default `tcp_syn_retries = 6` means a `connect()` to a black-holed address takes about **127 seconds** to fail. Every client must set an explicit **connect timeout** (typically 1–5 s inside a data center) — Book 06, Chapter 5.

!!! challenge "Checkpoint: watch a handshake"
    Capture an HTTP request with `tcpdump -nn -i any port 80` (or open a capture in Wireshark) to a plain-HTTP site. You are ready to continue if you can identify the SYN, SYN-ACK and ACK, the data packets with their sequence numbers, and the FIN exchange, and say which side ends up in TIME_WAIT.

## Connection termination and TIME_WAIT

```text
active closer                          passive closer
  │ ── FIN ──────────────────────►       │   (CLOSE_WAIT until the app calls close())
  │ ◄── ACK ─────────────────────        │
  │ ◄── FIN ─────────────────────        │   (LAST_ACK)
  │ ── ACK ──────────────────────►       │   closed
  │ TIME_WAIT for 2×MSL (60 s on Linux)
```

The side that closes first enters **TIME_WAIT** for 60 seconds on Linux. It exists so that delayed packets from the old connection are not mistaken for a new connection with the same 4-tuple, and so the final ACK can be resent if lost.

Real problems and fixes:

| Problem | Cause | Fix |
|---|---|---|
| Thousands of `TIME_WAIT` sockets on a client, `EADDRNOTAVAIL` / "cannot assign requested address" | Opening and closing a new connection per request to the same destination exhausts ephemeral ports (each port is blocked for 60 s) | **Reuse connections** (HTTP keep-alive, connection pools); `net.ipv4.tcp_tw_reuse=1` (safe for outgoing connections); widen `ip_local_port_range` |
| Thousands of `CLOSE_WAIT` sockets | The application received FIN but never called `close()` — a **bug** (leaked connections) | Fix the code: close responses/streams in all paths |
| `TIME_WAIT` on a busy server | Server closes connections first | Usually harmless (only memory); let clients close, or use keep-alive |

Never enable the old `tcp_tw_recycle` (removed in Linux 4.12) — it broke clients behind NAT.

`RST` aborts a connection immediately. You see it when connecting to a closed port, when an application closes a socket with unread data, when a firewall or load balancer resets idle connections, or when a process crashes. "Connection reset by peer" in logs means the other side (or something in between) sent RST.

## Reliability: acknowledgements and retransmission

- **Cumulative ACKs**: `ack=5001` means "I have every byte up to 5000".
- **Selective ACKs (SACK)** report non-contiguous blocks received, so only missing segments are resent. Enabled by default everywhere.
- **Retransmission timeout (RTO)**: computed from smoothed RTT and its variance; minimum 200 ms on Linux. Each timeout doubles the RTO (exponential backoff).
- **Fast retransmit**: three duplicate ACKs (or SACK information) signal a lost segment, triggering retransmission without waiting for the timeout. Modern Linux uses **RACK-TLP** (time-based loss detection) for faster, more accurate recovery.

Loss is expensive: a tail loss (last packet of a response) can cost an RTO of 200 ms+ instead of microseconds. A service with 1% packet loss to a dependency can see its p99 latency jump by hundreds of milliseconds. `tcpretrans` (eBPF), `ss -ti` (`retrans:`), and `nstat` (`TcpRetransSegs`) show retransmissions.

## Flow control: the receive window

The receiver advertises a **window**: how many bytes beyond the last ACK it can accept. The sender may have at most that many unacknowledged bytes in flight.

The original 16-bit window field allows only 64 KB. **Window scaling** (an option in the SYN) multiplies it by up to 2^14, allowing windows up to 1 GB.

### The bandwidth-delay product

To keep a link full, the amount of data in flight must equal **bandwidth × round-trip time**:

```text
1 Gbit/s link, 150 ms RTT (Mumbai ↔ US East):
BDP = 125,000,000 bytes/s × 0.150 s = 18.75 MB in flight

With a 64 KB window: throughput = 64 KB / 0.150 s ≈ 437 KB/s ≈ 3.5 Mbit/s   (0.35% of the link)
```

Linux auto-tunes buffers up to `net.ipv4.tcp_rmem`/`tcp_wmem` maximums (often 6 MB receive / 4 MB send by default — enough for ~300 Mbit/s at 150 ms). Long-distance bulk transfers (cross-region replication, backups) may need larger maximums, or multiple parallel streams (which tools like `aws s3 cp`, `rclone` and `iperf3 -P` use).

A receiver that does not read fast enough advertises a **zero window**; the sender stops (and probes periodically). In `tcpdump` this appears as `win 0` — a sign the receiving application is the bottleneck, not the network.

## Congestion control

Flow control protects the receiver; **congestion control** protects the network. The sender keeps a **congestion window (cwnd)** and may have at most min(cwnd, receive window) bytes in flight.

### Slow start and the cost of new connections

A new connection starts with a small cwnd — **10 segments** (~14 KB) on Linux since 2013 (RFC 6928) — and **doubles it every round trip** while no loss occurs:

```text
RTT 1: 14 KB    RTT 2: 28 KB    RTT 3: 56 KB    RTT 4: 112 KB    RTT 5: 224 KB ...
```

So a fresh connection needs several round trips to transfer even a few hundred KB, regardless of bandwidth. This is why:

- Keeping **HTML and critical resources small** (the first 14 KB arrive in the first round trip) matters for page load (Book 04).
- **Reusing warm connections** (keep-alive, HTTP/2 multiplexing) is faster than new ones.
- Linux by default resets cwnd after idle periods (`tcp_slow_start_after_idle=1`); servers with bursty long-lived connections often disable it.

### Congestion avoidance algorithms

| Algorithm | Signal | Behaviour | Where |
|---|---|---|---|
| Reno / NewReno | Packet loss | Additive increase, halve on loss (AIMD) | Classic |
| **CUBIC** | Packet loss | Window grows as a cubic function of time since the last loss; better on high-BDP links | **Linux, Windows, macOS default** |
| **BBR** (v1, v2, v3) | Measured bottleneck bandwidth and minimum RTT | Paces sending at the estimated bottleneck rate instead of filling buffers until loss | Google (YouTube, google.com), available in Linux (`net.ipv4.tcp_congestion_control=bbr`) |
| DCTCP | ECN marks from switches | Reacts proportionally to congestion; very low queueing | Inside data centers |

Loss-based algorithms fill router buffers until packets drop, which causes **bufferbloat** — hundreds of milliseconds of queueing delay on home routers and mobile networks. BBR keeps queues short and handles random (non-congestion) loss better, which is why Google reported significant throughput and latency improvements on long and lossy paths. Enabling BBR on servers that send large responses to users over the internet (video, downloads, APIs to mobile clients) is a common tuning step (together with the `fq` queueing discipline for pacing).

**ECN** (Explicit Congestion Notification) lets routers mark packets instead of dropping them, signalling congestion without loss.

## Latency interactions: Nagle and delayed ACKs

- **Nagle's algorithm**: while unacknowledged data is in flight, buffer small writes and send them together. Saves packets for chatty protocols like Telnet.
- **Delayed ACK**: the receiver waits up to ~40 ms (Linux) hoping to piggyback the ACK on response data.

Together they cause the classic **40 ms stall**: a client writes a request in two small pieces (header, then body); Nagle holds the second piece until the first is ACKed; the server delays its ACK because it is waiting for the complete request. Fix: set **`TCP_NODELAY`** (disables Nagle) — almost every RPC framework, database driver, Redis client and HTTP library does this by default — or write each message with one `write()`/`writev()` call.

## Keepalives and idle connections

**TCP keepalive** sends probes on idle connections to detect dead peers and keep NAT/firewall state alive. Linux defaults are useless for that purpose: first probe after **2 hours** (`tcp_keepalive_time=7200`). Cloud NAT gateways and load balancers drop idle flows after 350 s (AWS NAT), 4 min (Azure), 60–350 s (various load balancers).

Result: a pooled database connection idle for 10 minutes is silently dropped by a NAT; the next query is sent into the void, retransmitted for ~15 minutes (default `tcp_retries2=15`), and the request hangs. Fixes:

- Enable keepalive with intervals below the shortest idle timeout on the path (e.g., time 60 s, interval 10 s, count 6) — per socket (`SO_KEEPALIVE`, `TCP_KEEPIDLE`, `TCP_KEEPINTVL`, `TCP_KEEPCNT`) or in drivers (`keepalives_idle` in libpq, `tcpKeepAlive` in JDBC drivers).
- Set **pool maximum idle time / max lifetime** shorter than infrastructure timeouts (HikariCP `maxLifetime`, `idleTimeout`).
- Use application-level heartbeats (HTTP/2 PING, gRPC keepalive, WebSocket ping).
- `TCP_USER_TIMEOUT` bounds how long unacknowledged data may remain before the connection is declared dead.

## Socket options worth knowing

| Option | Purpose |
|---|---|
| `TCP_NODELAY` | Disable Nagle (low-latency RPC) |
| `SO_KEEPALIVE` + `TCP_KEEPIDLE/INTVL/CNT` | Detect dead peers; keep NAT state |
| `TCP_USER_TIMEOUT` | Fail fast when data is not acknowledged |
| `SO_REUSEADDR` | Bind a listening port while old connections are in TIME_WAIT (servers set it to restart instantly) |
| `SO_REUSEPORT` | Several sockets share a port; kernel load-balances (Book 17, Chapter 6) |
| `SO_RCVBUF` / `SO_SNDBUF` | Buffer sizes (setting them disables auto-tuning — usually leave unset) |
| `SO_LINGER` with 0 | Close with RST instead of FIN (avoids TIME_WAIT; loses unsent data — use sparingly) |
| `TCP_FASTOPEN` | Data in SYN |
| `TCP_CONGESTION` | Per-socket congestion algorithm |

## UDP

**UDP** adds only ports and a checksum to IP: no connection, no reliability, no ordering, no flow or congestion control. Each `send` is one datagram.

Why use it:

| Use | Reason |
|---|---|
| DNS | One request, one response; retrying is cheaper than a handshake |
| Real-time media (VoIP, video calls, games) | Late data is useless; better to skip a lost packet than wait for retransmission |
| **QUIC / HTTP/3** | Implements its own reliability and congestion control in user space on top of UDP (Chapter 5) |
| Telemetry (StatsD, some syslog) | Fire-and-forget, low overhead |
| VPNs (WireGuard, OpenVPN UDP mode) | Avoid TCP-over-TCP meltdown |
| Service discovery, multicast | Broadcast/multicast only work with UDP |

UDP applications must handle loss, duplication, reordering and **their own congestion control** (or risk overwhelming networks), and keep datagrams below the path MTU (DNS keeps responses ≤ 1,232 bytes with EDNS to avoid fragmentation, falling back to TCP for larger ones). UDP is also used for **amplification DDoS attacks** (a small spoofed request triggers a large response to the victim: DNS, NTP, memcached — the 2018 memcached attack reached 1.7 Tbit/s), which is why open UDP services must be rate-limited or not exposed.

## Tuning checklist for servers

| Setting | Typical change | Why |
|---|---|---|
| `net.core.somaxconn`, app `listen()` backlog | 4096+ | Accept queue for bursts |
| `net.ipv4.tcp_max_syn_backlog` | 4096+ | SYN queue |
| `net.ipv4.ip_local_port_range` | `10000 65000` | More ephemeral ports for clients/proxies |
| `net.ipv4.tcp_tw_reuse` | 1 | Reuse TIME_WAIT ports for outgoing connections |
| `net.ipv4.tcp_congestion_control` + `net.core.default_qdisc` | `bbr` + `fq` | Better throughput/latency to internet clients |
| `net.ipv4.tcp_rmem` / `tcp_wmem` max | Raise for high-BDP transfers | Bigger windows |
| `net.ipv4.tcp_keepalive_time` | 60–300 | Detect dead peers, keep NAT state |
| `net.ipv4.tcp_slow_start_after_idle` | 0 | Keep cwnd on idle long-lived connections |
| `fs.file-max`, `nofile` | High | One FD per connection |

Change one setting at a time and measure; defaults are good for most workloads.

## What comes next

TCP carries bytes; applications need names and security. Chapter 4 covers DNS and TLS in depth: how names resolve, how caching and TTLs work, and how TLS 1.3 establishes encrypted, authenticated connections.

!!! summary "Chapter summary"
    - TCP provides reliable, ordered streams with sequence numbers, ACKs (cumulative + SACK), retransmission (RTO, fast retransmit, RACK), flow control and congestion control.
    - The handshake costs one RTT; SYN and accept queues can overflow; set connect timeouts because default SYN retries take ~2 minutes.
    - TIME_WAIT (60 s) protects new connections; per-request connections exhaust ephemeral ports — reuse connections. CLOSE_WAIT buildup is an application bug.
    - Throughput ≤ window / RTT; the bandwidth-delay product sets needed buffer sizes; window scaling and auto-tuning provide them.
    - Slow start begins at ~14 KB and doubles per RTT; CUBIC is the default, BBR paces by measured bandwidth and reduces bufferbloat.
    - Nagle + delayed ACK cause 40 ms stalls — use TCP_NODELAY; default keepalives (2 h) are too slow for NAT/LB idle timeouts.
    - UDP is minimal; DNS, media, QUIC and VPNs use it and must handle loss and congestion themselves.

!!! exercise "Exercises"
    1. Capture a full HTTP request with `tcpdump` and label the handshake, data, ACKs, window sizes, and FIN exchange. Compute the RTT from the SYN/SYN-ACK timestamps.
    2. Write a client that opens a new connection for each of 50,000 requests to a local server; watch `ss -tan state time-wait | wc -l` and the failure. Then use keep-alive.
    3. Use `tc qdisc add dev lo root netem delay 100ms loss 1%` and measure download throughput with CUBIC and BBR (`iperf3 -C`).
    4. Reproduce the Nagle/delayed-ACK 40 ms delay with a client that writes requests in two `write()` calls; fix it with `TCP_NODELAY`.
    5. Configure keepalives on a PostgreSQL client connection so it survives a 350-second NAT idle timeout; verify with `ss -to`.

!!! quiz "Quiz"
    1. A path has 100 Mbit/s bandwidth and 200 ms RTT. How much data must be in flight to fill it, and why might a default receive window limit throughput?
    2. A client opens thousands of short connections to one server and gets "cannot assign requested address". Why?
    3. Why can Nagle's algorithm combined with delayed ACKs add 40 ms or more of latency, and what fixes it?
    4. Why does packet loss on a long-distance path reduce TCP throughput so much with loss-based congestion control?
    5. When is UDP the right choice, and what must the application then handle?
