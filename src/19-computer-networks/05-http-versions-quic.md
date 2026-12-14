# HTTP/1.1, HTTP/2, HTTP/3 and QUIC, gRPC and WebSockets on the Wire

## Where we are

Chapter 4 covered DNS and TLS. This chapter covers the application protocols built on them: HTTP/1.1 (text, keep-alive, head-of-line blocking), HTTP/2 (binary frames and multiplexed streams over one TCP connection), QUIC and HTTP/3 (streams over UDP with built-in TLS and connection migration), a comparison of connection costs, and gRPC and WebSockets on the wire. Book 00, Chapter 6 and Book 05, Chapter 8 used these protocols; here you see their framing.

Ideas this chapter uses:

- **Head-of-line blocking**: one delayed item holding up everything queued behind it.
- **Multiplexing**: carrying several independent streams over one connection.
- **TCP loss recovery**: lost segments block delivery of later bytes until retransmitted (Chapter 3).

## The problem

Switching a site to HTTP/2 made it faster for most users and slower for some on lossy mobile networks. A gRPC service behind an AWS Classic Load Balancer randomly failed. A long-lived gRPC connection sent all traffic to one backend pod after scaling up. A proxy buffered server-sent events until the connection closed. Each version of HTTP changes how bytes move, and the differences matter for performance, load balancing and debugging.

## First principle: the same request/response semantics, carried by different framing and transport designs

HTTP semantics — methods, status codes, headers, bodies, caching (Book 00, Chapter 6) — are the same in every version (RFC 9110). What changes is **how messages are encoded and multiplexed on connections**:

| Version | Framing | Transport | Multiplexing |
|---|---|---|---|
| HTTP/1.1 (1997) | Text, one message at a time per connection | TCP (+TLS) | None — one outstanding request per connection |
| HTTP/2 (2015) | Binary frames, compressed headers (HPACK) | TCP + TLS | Many streams on one connection |
| HTTP/3 (2022) | Binary frames, QPACK headers | **QUIC over UDP** (TLS 1.3 built in) | Independent streams, no TCP head-of-line blocking |

## HTTP/1.1

```text
GET /api/products?page=2 HTTP/1.1
Host: shop.example.com
Accept: application/json
Accept-Encoding: gzip, br
Connection: keep-alive

HTTP/1.1 200 OK
Content-Type: application/json
Content-Encoding: br
Content-Length: 1832
Cache-Control: private, max-age=60
```

Key mechanisms:

- **Persistent connections (keep-alive)**: default in 1.1; avoid a new TCP+TLS handshake per request.
- **Body framing**: either `Content-Length`, or `Transfer-Encoding: chunked` (size-prefixed chunks, used for streaming when the length is unknown).
- **No multiplexing**: a connection carries one request at a time. **Pipelining** (sending several requests before responses) exists but was never usable in practice — responses must come back in order, and many proxies broke it.
- So browsers open **up to 6 connections per host**, and sites used workarounds: domain sharding, bundling all JS into one file, image sprites, inlining. These workarounds are counterproductive with HTTP/2.

**Request smuggling**: when a front-end proxy and a back-end server disagree about where a request ends (`Content-Length` vs `Transfer-Encoding` conflicts), an attacker can hide a second request inside the first one's body and poison other users' responses. Modern proxies reject ambiguous messages; it remains a real vulnerability class (PortSwigger research, 2019 onward), and is one reason end-to-end HTTP/2 is preferred.

## HTTP/2

HTTP/2 keeps semantics but changes the wire format:

- A single TCP connection carries many concurrent **streams** (one per request/response), each split into **frames** (`HEADERS`, `DATA`, `SETTINGS`, `WINDOW_UPDATE`, `RST_STREAM`, `PING`, `GOAWAY`) that are interleaved.
- **HPACK** compresses headers using static and dynamic tables — repetitive headers like cookies and user agents shrink to a few bytes.
- **Per-stream flow control** with `WINDOW_UPDATE`, on top of TCP's.
- `RST_STREAM` cancels one request without closing the connection; `GOAWAY` tells the client to stop opening new streams (used for graceful shutdown and connection rotation).
- Prioritization existed but was complex and widely ignored; RFC 9218 replaced it with a simpler `Priority` header (urgency + incremental) also used by HTTP/3.
- Server push was removed from Chrome (2022) because it rarely helped; **103 Early Hints** (send `Link: preload` headers before the final response) replaced its main use case.

Benefits: one connection per origin, no 6-connection limit, no need for sharding or spriting, much smaller headers.

### TCP head-of-line blocking

All HTTP/2 streams share one TCP byte stream. If **one packet is lost**, TCP holds back all later data until it is retransmitted — even data belonging to other streams. With HTTP/1.1's six connections, a loss stalls only one of them. On lossy networks (mobile, congested Wi-Fi), HTTP/2 can therefore perform **worse** than HTTP/1.1. This motivated QUIC.

### HTTP/2 security issue: Rapid Reset

In October 2023, attackers exploited HTTP/2 by opening streams and immediately cancelling them with `RST_STREAM`, forcing servers to do work per stream without being limited by concurrent stream limits. Google, Cloudflare and AWS mitigated attacks of 200–400 million requests per second. Servers and proxies were patched to limit stream resets; keep HTTP servers and proxies updated.

## QUIC and HTTP/3

**QUIC** is a transport protocol implemented in user space on top of **UDP**, with TLS 1.3 integrated:

| Feature | Effect |
|---|---|
| **Combined transport + TLS handshake** | New connection in **1 RTT**; resumed connection can send data in **0 RTT** |
| **Independent streams** | A lost packet blocks only the streams whose data it carried |
| **Connection IDs** instead of the 4-tuple | Connections survive IP changes (**connection migration**: Wi-Fi → mobile data without reconnecting) |
| Always encrypted, including most transport headers | Middleboxes cannot inspect or "optimize" it, so the protocol can evolve |
| Modern loss recovery and congestion control in user space | Faster iteration (Google, Meta and Cloudflare tune their own stacks) |

HTTP/3 maps HTTP semantics onto QUIC streams, with **QPACK** header compression (designed for out-of-order delivery).

### How clients discover HTTP/3

A client first connects over TCP (HTTP/1.1 or 2). The server advertises HTTP/3 with an **`Alt-Svc: h3=":443"; ma=86400`** response header, or more efficiently with a DNS **HTTPS record** (`alpn="h3,h2"`), letting the client try QUIC on the first connection. Browsers race QUIC against TCP and fall back if UDP is blocked (some corporate networks block UDP 443).

### Adoption and trade-offs

- Supported by all major browsers, and served by Google, Meta, Cloudflare, Akamai, Fastly, AWS CloudFront and others; roughly a third of web traffic seen by large CDNs uses HTTP/3.
- Benefits are largest on **high-latency or lossy** networks (mobile users, long distances).
- Costs: QUIC uses more CPU than kernel TCP (user-space processing, per-packet encryption, less mature offloads such as UDP GSO/GRO), operational tooling is less mature (encrypted headers, need for `SSLKEYLOGFILE` to debug), and load balancers must route by connection ID to support migration.
- Typical deployment: HTTP/3 at the CDN or edge load balancer, HTTP/1.1 or HTTP/2 from the edge to origin servers.

!!! challenge "Checkpoint: compare versions"
    Use `curl --http1.1`, `--http2` and `--http3` (if your curl supports it) against a site supporting all three, with `-w` timing and `-v`. You are ready to continue if you can show which version was negotiated (ALPN) and compare connection setup time.

## Comparison of connection costs

For a client 100 ms RTT from the server:

| Scenario | Round trips before the first response byte | Time |
|---|---|---|
| HTTP/1.1 or 2 over TLS 1.2, new connection | TCP 1 + TLS 2 + request 1 = 4 | ~400 ms |
| HTTP/1.1 or 2 over TLS 1.3, new connection | TCP 1 + TLS 1 + request 1 = 3 | ~300 ms |
| HTTP/3, new connection | QUIC+TLS 1 + request 1 = 2 | ~200 ms |
| HTTP/3 with 0-RTT resumption | Request in first flight = 1 | ~100 ms |
| Any version, reused connection | Request 1 | ~100 ms |

Connection reuse remains the biggest win regardless of version.

## gRPC on the wire

**gRPC** runs over **HTTP/2**: each RPC is one HTTP/2 stream.

```text
:method POST
:path /shop.v1.OrderService/CreateOrder
content-type: application/grpc
te: trailers
grpc-timeout: 2S
[DATA frames: 5-byte prefix (compressed flag + length) + protobuf message]
trailers: grpc-status: 0, grpc-message: ...
```

Consequences:

- Requires end-to-end **HTTP/2 with trailers**. Proxies or load balancers that only speak HTTP/1.1 to backends break gRPC; browsers cannot use raw gRPC (they cannot read trailers) and use **gRPC-Web** or Connect via a proxy.
- Four call types: unary, server streaming, client streaming, bidirectional streaming.
- **Deadlines** propagate in `grpc-timeout`; status codes (`UNAVAILABLE`, `DEADLINE_EXCEEDED`, `RESOURCE_EXHAUSTED`...) are separate from HTTP status.

### Load balancing long-lived HTTP/2 connections

An L4 (TCP) load balancer balances **connections**, not requests. A gRPC client opens one HTTP/2 connection and sends all RPCs over it — so all its traffic goes to **one backend**, and new pods added during scale-up receive nothing from existing clients. This is one of the most common gRPC production problems in Kubernetes (a plain `Service` is L4).

Fixes:

- **L7 load balancing** that understands HTTP/2 and balances per request: Envoy, Linkerd, Istio, NGINX `grpc_pass`, AWS ALB with gRPC, GCP's HTTP(S) load balancers.
- **Client-side load balancing**: the client resolves all backend addresses (headless Service DNS, xDS) and opens connections to each, balancing per RPC (`round_robin` policy in gRPC clients).
- **Maximum connection age** on servers (`MaxConnectionAge` in gRPC servers) so clients periodically reconnect and rebalance.

The same applies to any long-lived connection: HTTP/2 between services, WebSockets, database connections.

## WebSockets on the wire

A WebSocket starts as an HTTP/1.1 request with `Upgrade: websocket` and receives `101 Switching Protocols` (Book 05, Chapter 8). Afterwards, the TCP connection carries **frames**: a small header (FIN bit, opcode — text, binary, close, ping, pong — payload length, and a **mask** that browsers must apply to client-to-server frames to prevent cache-poisoning attacks on transparent proxies).

WebSockets over HTTP/2 (RFC 8441, extended CONNECT) and HTTP/3 (RFC 9220) exist and let a WebSocket share a multiplexed connection, but most deployments still use HTTP/1.1 upgrades. Proxies must support the upgrade and long idle timeouts.

**Server-Sent Events** are a plain long-lived HTTP response, so they work naturally over HTTP/2 and HTTP/3 (many streams per connection, no 6-connection limit) — another reason to prefer SSE for one-way updates.

## Practical checklist

- Enable HTTP/2 (and HTTP/3 at the edge) for browsers; remove HTTP/1.1-era workarounds (sharding, sprites, giant bundles).
- Keep connections warm and reused between services; set sensible keep-alive and idle timeouts that agree across clients, proxies and servers (the server's idle timeout should be **longer** than the client's, or the client will reuse a connection the server is closing and get resets).
- Use L7 or client-side balancing for gRPC and other long-lived multiplexed connections.
- Ensure proxies support HTTP/2 to backends when needed, trailers for gRPC, upgrades and long timeouts for WebSockets, and no buffering for SSE.
- Use 103 Early Hints and the `Priority` header instead of server push.

## What comes next

Requests rarely go straight from client to server: load balancers, proxies, CDNs, service meshes and VPNs sit in between. Chapter 6 covers what each middlebox can see and do.

!!! summary "Chapter summary"
    - HTTP semantics are version-independent; framing and transport differ.
    - HTTP/1.1: text, keep-alive, one request at a time per connection, six connections per host, request smuggling risks.
    - HTTP/2: binary frames, HPACK, many streams on one TCP connection, GOAWAY/RST_STREAM; suffers TCP head-of-line blocking on loss; Rapid Reset showed new DoS vectors.
    - HTTP/3 runs on QUIC over UDP: 1-RTT (0-RTT resumed) setup, independent streams, connection migration, encrypted transport; discovered via Alt-Svc or DNS HTTPS records.
    - gRPC needs end-to-end HTTP/2 with trailers; L4 balancing pins traffic to one backend — use L7 or client-side balancing and max connection age.
    - WebSockets upgrade from HTTP/1.1 and use masked frames; SSE fits HTTP/2 and HTTP/3 naturally.

!!! exercise "Exercises"
    1. Use `curl --http1.1`, `--http2` and `--http3` (with a curl build that supports it) against a site such as cloudflare.com and compare timing with `-w`.
    2. In Chrome DevTools, enable the Protocol column on the Network tab for five large websites and note which use h2 and h3.
    3. Deploy a gRPC server with 3 replicas behind a Kubernetes ClusterIP Service and a client sending steady load; observe the per-pod distribution. Then add client-side round-robin or a mesh and compare.
    4. Use `nghttp -nv https://example.com` to see HTTP/2 frames (SETTINGS, HEADERS, DATA, WINDOW_UPDATE).
    5. Configure mismatched idle timeouts (client 120 s, server 60 s) on a keep-alive connection pool and reproduce intermittent connection resets; then fix the ordering.

!!! quiz "Quiz"
    1. HTTP/2 removed HTTP-level head-of-line blocking. Why does it still suffer under packet loss, and how does HTTP/3 fix it?
    2. Why is domain sharding harmful with HTTP/2?
    3. How does QUIC keep a connection alive when a phone switches from Wi-Fi to mobile data?
    4. Why does gRPC require HTTP/2, and what does that mean for browser clients?
    5. What does the WebSocket upgrade handshake look like, and why do proxies sometimes break WebSockets?
