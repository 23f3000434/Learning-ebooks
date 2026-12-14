# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Links, Ethernet, IP Addressing, Subnetting, IPv6 and NAT

**Checkpoint.** A `/20` contains 16 `/24`s (2⁴).

1. 62 (64 minus network and broadcast addresses). AWS reserves 5 addresses per subnet, leaving 59.
2. ARP finds the MAC address for an IP on the local link. For a destination outside the subnet, the host sends the frame to the default gateway's MAC address (resolved by ARP), with the final destination IP unchanged.
3. Overlapping address ranges make routing ambiguous: a packet to `10.0.1.5` could belong to either side.
4. The router rewrites source address and port for outgoing connections and keeps a translation table to map replies back. It breaks unsolicited inbound connections (peer-to-peer, hosting) without port forwarding or traversal techniques.
5. IPv6 has 2¹²⁸ addresses, enough for every device to have a global address. Neighbor Discovery Protocol (ICMPv6) replaces ARP.

## Routing, BGP and How the Internet Is Connected

**Checkpoint.** Large latency jumps usually match long physical links (crossing oceans) or congested exchange points.

1. To the next hop for `10.1.0.0/16`, the longest (most specific) matching prefix.
2. A network announced prefixes it did not own (or should not re-announce), and other networks accepted them, sending traffic to the wrong place. Because BGP trusts announcements by default, traffic for major services can be blackholed. RPKI route-origin validation and filtering reduce this.
3. Many servers announce the same prefix from different locations; BGP routes each user to the topologically nearest announcement. DNS queries are short and stateless, so anycast gives low latency and absorbs attacks.
4. Every leaf connects to every spine, giving many equal-cost paths; ECMP spreads flows across them for high bandwidth and resilience, with predictable hop counts.
5. Routes carry the full AS path, and each AS chooses routes by its business policy (customer, peer, provider preferences) rather than by metric distance.

## TCP in Depth, and UDP

**Checkpoint.** The side that closes first (sends the first FIN) enters TIME_WAIT.

1. 100 Mbit/s × 0.2 s = 20 Mbit = 2.5 MB. A receive window smaller than that (for example 64 KB without window scaling) caps throughput at window ÷ RTT (64 KB / 0.2 s ≈ 320 KB/s).
2. Ephemeral ports are exhausted, many held in TIME_WAIT by the client. Reuse connections (keep-alive, pooling), widen the port range, or enable `tcp_tw_reuse`.
3. Nagle holds small writes until earlier data is acknowledged, while the receiver delays ACKs hoping to piggyback them. Set `TCP_NODELAY` for latency-sensitive protocols, or write whole messages at once.
4. Loss-based algorithms halve the window on loss, and recovery grows the window by about one segment per RTT; with long RTTs recovery takes a long time. BBR models bandwidth and RTT instead.
5. When late data is useless (voice, video, games), for simple request-response (DNS), or when building a custom transport (QUIC). The application handles loss, ordering, congestion and message size.

## DNS and TLS in Depth

**Checkpoint.** Cached answers count down the TTL; when it reaches zero, the resolver asks the authoritative server again.

1. Resolvers cached the record for up to the TTL (and some ignore TTLs). Lower the TTL (for example to 60 s) at least one old-TTL period before the migration, then change the record.
2. TLS 1.3: 1 RTT for TCP plus 1 RTT for TLS (2 RTT total). TLS 1.2: 1 for TCP plus 2 for TLS (3 RTT).
3. The server does not send the intermediate certificate(s), so clients without them cached cannot build a chain to a trusted root. Serve the full chain.
4. 0-RTT data can be replayed by an attacker, so a request such as "transfer money" could run twice. Accept only idempotent requests in 0-RTT.
5. The client also presents a certificate, so both sides authenticate. It is used between services (service meshes, zero trust) and for B2B APIs.

## HTTP/1.1, HTTP/2, HTTP/3 and QUIC, gRPC and WebSockets on the Wire

**Checkpoint.** ALPN in the TLS handshake decides HTTP/1.1 versus HTTP/2; HTTP/3 is discovered via the `Alt-Svc` header or DNS HTTPS records.

1. All streams share one TCP connection, so a lost packet stalls every stream until retransmitted. QUIC handles loss per stream, so other streams continue.
2. It opens several connections, defeating multiplexing and HPACK compression, and repeats handshakes and congestion-control ramp-ups.
3. Connections are identified by connection IDs, not the IP and port four-tuple, so the client can continue from a new address after path validation.
4. gRPC uses HTTP/2 features such as trailers and long-lived bidirectional streams that browsers do not expose to JavaScript; browsers need gRPC-Web through a proxy, or Connect.
5. The client sends `GET` with `Upgrade: websocket`, `Connection: Upgrade` and a key; the server replies `101 Switching Protocols`. Proxies that do not support upgrades or that time out idle connections break it.

## Load Balancers, Proxies, CDNs, Service Meshes, VPNs and Kubernetes Networking

**Checkpoint.** Health checks remove failed backends; retries on idempotent requests cover the gap before detection.

1. It sees only IP addresses and ports, not HTTP paths, because it does not terminate or parse the connection.
2. Use `X-Forwarded-For` (or the PROXY protocol at L4). Trust only the value added by your own proxies, since clients can send fake headers.
3. Balancing happens per connection, and each client holds one long-lived connection with many requests multiplexed on it, so load follows connections, not requests. Use L7 (per-request) balancing or client-side balancing.
4. kube-proxy (iptables or IPVS) or an eBPF CNI rewrites packets to the virtual IP into the address of a chosen ready pod; the CNI routes the packet to that pod's node.
5. mTLS, retries, timeouts, traffic splitting and per-request metrics without code changes; it costs latency per hop, CPU and memory per pod, and operational complexity.

## The Path of a Packet Through Linux, and High-Performance Networking

**Checkpoint.** NIC ring overflow appears in `ethtool -S` (rx missed or dropped); socket buffer overflow in `nstat` (`TcpExtTCPRcvQDrop`, `UdpRcvbufErrors`); retransmissions in `TcpRetransSegs`.

1. The conntrack table (`nf_conntrack`). Check `conntrack -S` or `/proc/sys/net/netfilter/nf_conntrack_count` against `nf_conntrack_max` and look for "table full" in `dmesg`.
2. They combine (receive) or split (transmit) segments in the NIC or kernel to reduce per-packet overhead, so `tcpdump` may show packets larger than the MTU.
3. The queue of completed connections waiting for `accept()`. When it overflows, new SYNs or ACKs are dropped and clients retry after a delay (often 1 s or more), causing latency spikes.
4. For packet-processing workloads at millions of packets per second (load balancers, DDoS filtering, telecom) where per-packet kernel costs dominate; not for typical web services.
5. One stream may be limited by one core or by TCP windowing; parallel streams reveal the path's capacity. Throughput alone hides latency and loss problems that affect real request performance.
