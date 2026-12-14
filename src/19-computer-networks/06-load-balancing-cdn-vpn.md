# Load Balancers, Proxies, CDNs, Service Meshes, VPNs and Kubernetes Networking

## Where we are

Chapter 5 covered application protocols end to end. This chapter covers the boxes in between: L4 load balancers (forwarding packets) versus L7 load balancers and reverse proxies (terminating connections), CDNs, service meshes, Kubernetes networking (Services, kube-proxy, CNI, Ingress) and VPNs and private connectivity. It deepens Book 06, Chapter 2 and Book 08, Chapter 6.

Ideas this chapter uses:

- **Termination**: a proxy ending the client's connection and opening a new one to the backend, so it can read and change requests.
- **Health check**: a probe a load balancer uses to decide whether a backend gets traffic (Book 06, Chapter 2).
- **Overlay network**: a virtual network carried inside packets of another network, such as VXLAN.

## The problem

Between a user and your code there are often five to ten network components: DNS, a CDN edge, a cloud load balancer, an ingress controller, a Kubernetes Service, a sidecar proxy, and maybe a NAT gateway on the way out. Each can terminate connections, rewrite headers, time out, buffer, retry or drop traffic. Book 06 used load balancers and CDNs as design building blocks; this chapter explains how they work at the network level so you can configure and debug them.

## First principle: every middlebox either forwards packets (L3/L4) or terminates connections and creates new ones (L7) — and that choice decides what it can see and do

| Layer | Works on | Can do | Cannot do |
|---|---|---|---|
| L3/L4 (network/transport) | IP addresses and TCP/UDP ports | Very fast, protocol-agnostic, can preserve client IP, can pass TLS through | Route by URL/host/header, retry per request, balance per HTTP request |
| L7 (application) | HTTP requests, gRPC calls | Route by host/path/header, TLS termination, retries, rate limiting, auth, compression, per-request balancing | Pass through end-to-end TLS (unless it re-encrypts), handle non-HTTP protocols |

## L4 load balancing

An L4 load balancer chooses a backend per **connection** (or per flow for UDP):

- **NAT mode**: the balancer rewrites destination addresses and keeps connection state (most cloud network load balancers, Linux IPVS, Kubernetes kube-proxy).
- **Direct server return (DSR)**: the balancer forwards requests; backends reply **directly** to clients, so response traffic (usually the bulk) bypasses the balancer. Used by very high-scale systems (Meta's Katran, GitHub's GLB, Google's Maglev).
- **Consistent hashing** (Maglev hashing, rendezvous hashing) maps flows to backends so that adding or removing a balancer or backend moves only a small fraction of flows, and multiple balancer instances agree without sharing state. This is how stateless L4 balancer fleets behind ECMP routers work.

Cloud examples: AWS Network Load Balancer, Google Cloud's passthrough Network Load Balancer, Azure Load Balancer.

### Preserving the client IP

When a load balancer or proxy terminates connections, the backend sees the **proxy's** IP. Ways to pass the real client IP:

| Mechanism | Layer | Notes |
|---|---|---|
| `X-Forwarded-For`, `X-Forwarded-Proto`, standardized `Forwarded` header | L7 HTTP | Only trust values set by **your own** proxies; strip client-supplied copies, otherwise anyone can spoof their IP (affects rate limiting, audit logs, geo rules) |
| **PROXY protocol** (v1 text, v2 binary) | L4 | The balancer prepends a header with the original addresses; the backend must be configured to expect it (Nginx `listen ... proxy_protocol`) |
| Direct pass-through (NLB with client IP preservation, DSR) | L3/L4 | Backend sees the real source IP; return routing must work |

## L7 load balancing and reverse proxies

An L7 proxy (Nginx, HAProxy, Envoy, Traefik, Caddy, AWS ALB, GCP HTTP(S) LB, Cloudflare) terminates the client connection, parses each HTTP request, picks a backend, and sends the request over its own pool of backend connections.

### Balancing algorithms

| Algorithm | Behaviour | Good for |
|---|---|---|
| Round robin / weighted | Rotate through backends | Uniform requests and backends |
| **Least outstanding requests** / least connections | Prefer the backend with the fewest active requests | Variable request durations (the usual best default) |
| **Power of two choices** | Pick 2 random backends, use the less loaded one | Large fleets; near-optimal with little coordination (Envoy's default `LEAST_REQUEST`) |
| Consistent hashing (by user, session, key) | Same key → same backend | Cache affinity, sticky sessions, sharded in-memory state |
| Latency-aware / EWMA | Prefer backends with lower recent latency | Heterogeneous backends (Finagle, Linkerd) |

Round robin with slow requests concentrated on one backend produces hot spots; least-request balancing adapts.

### Health checks and outlier detection

- **Active health checks**: the balancer polls `/healthz` on each backend; failing backends are removed. A **readiness** check should fail when the instance cannot serve (dependencies missing, warming up, draining); it should not fail just because a non-critical dependency is down (or the whole fleet goes unhealthy at once).
- **Passive health checks / outlier detection**: remove backends that return many 5xx or time out (Envoy `outlier_detection`), with a maximum ejection percentage so the balancer never ejects everything.
- **Slow start**: ramp traffic to new instances gradually (JIT warm-up, cold caches).
- **Connection draining / deregistration delay**: when removing a backend, stop new requests but let in-flight ones finish (AWS target group deregistration delay, default 300 s).

### Timeouts and retries at the proxy

Every L7 proxy has several timeouts — connect, request header, idle, upstream response — and they must be consistent along the chain:

```text
client timeout  >  CDN/edge timeout  >  load balancer idle timeout  >  ingress timeout  >  app's own deadline
```

If an inner hop's timeout is longer than an outer one's, the outer hop gives up first and the inner work is wasted. If the **backend's keep-alive idle timeout is shorter than the proxy's**, the proxy reuses a connection the backend just closed and gets intermittent `502`s — the classic fix is to set the backend's keep-alive timeout longer than the load balancer's idle timeout (e.g., Node.js `server.keepAliveTimeout = 65_000` behind an ALB with a 60 s idle timeout).

Proxy-level retries (Envoy `retry_policy`, Nginx `proxy_next_upstream`) must be limited to idempotent requests and budgeted, or they multiply load during incidents (Book 06, Chapter 5).

### Error codes from proxies

| Code | Typical meaning at a proxy |
|---|---|
| 502 Bad Gateway | Backend closed the connection, sent an invalid response, or the connection failed |
| 503 Service Unavailable | No healthy backends, or overload protection/circuit breaker triggered |
| 504 Gateway Timeout | Backend did not respond within the proxy's timeout |
| 499 (Nginx) | Client closed the connection before the response |
| 413 / 414 / 431 | Request body / URL / headers too large for proxy limits |

Proxy access logs record upstream address, upstream response time and status separately from the client-facing status — the first place to look when users see 5xx.

## CDNs

A **content delivery network** runs reverse proxies in hundreds of locations (points of presence, PoPs), reached via anycast or DNS steering (Chapter 2, Chapter 4).

What a CDN does:

1. **Terminates TCP/TLS/QUIC near the user** — the expensive handshake round trips happen over a short distance (e.g., 10 ms to a Mumbai PoP instead of 200 ms to US-East).
2. **Caches responses** according to `Cache-Control`, `s-maxage`, `Surrogate-Control`, cache keys (URL, selected headers, cookies) — Book 04, Chapter 5.
3. **Carries cache misses over its own optimized backbone** with warm, long-lived connections to your origin, often with **tiered caching / origin shield** (one regional cache fetches from the origin and others fetch from it, reducing origin load).
4. **Absorbs attacks**: DDoS mitigation (anycast spreads traffic), WAF rules, bot management, rate limiting.
5. **Runs code at the edge**: Cloudflare Workers, CloudFront Functions/Lambda@Edge, Fastly Compute, Akamai EdgeWorkers — redirects, auth checks, A/B assignment, personalization, even full applications.

Key operational concepts: **cache hit ratio** (and byte hit ratio), **purge/invalidation** (by URL, tag/surrogate key, or everything), **stale-while-revalidate** and **stale-if-error** (serve stale content while refreshing or during origin outages), and **cache key design** (accidentally including a session cookie or a random query parameter destroys the hit ratio; forgetting `Vary: Accept-Encoding` or an auth header can serve one user's content to another — a real class of data-leak incidents).

!!! challenge "Checkpoint: proxy and observe"
    Run nginx as a reverse proxy in front of two copies of a small app, with health checks and least-connections balancing, and log the upstream address and response time per request. You are ready to continue if stopping one backend causes no failed requests after the health check notices, and the logs show where each request went.

## Service meshes

A **service mesh** adds a proxy to every service instance (sidecar — Envoy in Istio, linkerd2-proxy in Linkerd) or per node (Istio ambient mode's ztunnel, Cilium's eBPF + Envoy) and configures all of them from a central control plane.

It provides, without application code changes:

- **mTLS** between all services with automatic certificate rotation (Chapter 4).
- **L7 load balancing** per request (fixes the gRPC pinning problem from Chapter 5).
- **Retries, timeouts, circuit breaking, outlier detection** as configuration.
- **Traffic shifting** for canaries (send 5% to v2), mirroring, fault injection.
- **Uniform telemetry**: request rates, errors, latencies and traces for every hop.
- **Authorization policies** ("only `orders` may call `payments` on `POST /charges`").

Costs: added latency per hop (typically sub-millisecond to a few milliseconds per proxy), CPU and memory per sidecar, operational complexity, and a powerful component whose misconfiguration can break all traffic. Adopt a mesh when you have many services and need mTLS and consistent traffic policy; small systems do fine with libraries and a good ingress.

## Kubernetes networking

Kubernetes' model (Book 08, Chapter 6 introduced the objects):

1. Every **pod** gets its own IP; pods can reach each other directly without NAT.
2. A **CNI plugin** implements this: overlay networks (VXLAN/Geneve encapsulation — Flannel, Calico in overlay mode), routed networks (Calico BGP), cloud-native addressing (AWS VPC CNI gives pods real VPC IPs), or eBPF-based datapaths (Cilium).
3. A **Service** gets a stable virtual IP (ClusterIP) and DNS name. **kube-proxy** programs iptables or IPVS rules on every node to DNAT traffic for the ClusterIP to one of the pod IPs (chosen per **connection**); Cilium replaces kube-proxy with eBPF lookups. `headless` Services return pod IPs directly in DNS.
4. **NodePort** exposes a Service on every node's port; **LoadBalancer** asks the cloud for an external L4 load balancer; **Ingress** and the newer **Gateway API** configure L7 proxies (NGINX Ingress, Envoy Gateway, cloud controllers) for HTTP routing.
5. **NetworkPolicies** (enforced by the CNI) restrict which pods may talk to which — default-deny per namespace is the hardened baseline.

Network issues specific to Kubernetes:

| Issue | Cause |
|---|---|
| Uneven load across pods for gRPC/HTTP/2 | Services balance per connection (Chapter 5) |
| Intermittent 5 s DNS delays | conntrack race with parallel A/AAAA lookups over UDP (older kernels), CoreDNS overload, `ndots:5` |
| `conntrack table full` drops | Many short connections through kube-proxy/NAT; raise `nf_conntrack_max`, reuse connections |
| Client IP lost | `externalTrafficPolicy: Cluster` SNATs traffic between nodes; `Local` preserves IP but can unbalance |
| Pod IP exhaustion | VPC CNI subnets too small (Chapter 1) |

## VPNs and private connectivity

| Technology | How it works | Use |
|---|---|---|
| **IPsec** | Encrypts IP packets (ESP) after key exchange (IKEv2); widely supported by routers and clouds | Site-to-site VPNs between offices and cloud VPCs |
| **WireGuard** | Small, modern protocol: static public keys, Noise-based handshake, UDP transport, ChaCha20-Poly1305; in the Linux kernel since 5.6 | Server-to-server tunnels, remote access, basis of Tailscale |
| **OpenVPN** | TLS-based, user space, TCP or UDP | Legacy remote access |
| **Mesh/overlay VPNs** (Tailscale, ZeroTier, Netbird) | WireGuard tunnels between every pair of devices with NAT traversal and identity-based ACLs | Developer and admin access without a central VPN concentrator |
| **Zero-trust access proxies** (Cloudflare Access, Google IAP, AWS Verified Access, Teleport) | Per-request authentication and authorization to individual apps instead of network-level access | Replacing "VPN gives you the whole network" |

A minimal WireGuard configuration:

```ini
# /etc/wireguard/wg0.conf on server A
[Interface]
PrivateKey = <A's private key>
Address = 10.99.0.1/24
ListenPort = 51820

[Peer]
PublicKey = <B's public key>
AllowedIPs = 10.99.0.2/32, 10.60.0.0/16     # traffic for these ranges goes to B (cryptokey routing)
Endpoint = b.example.com:51820
PersistentKeepalive = 25                      # keep NAT mappings alive
```

`wg-quick up wg0` brings it up; `wg show` displays peers, handshakes and transfer counters. Remember the reduced MTU inside tunnels (Chapter 1).

## Network security building blocks

| Control | Layer | Example |
|---|---|---|
| Security groups (stateful, per interface) | L3/L4 | Allow 5432 only from the app's security group |
| Network ACLs (stateless, per subnet) | L3/L4 | Coarse subnet-level deny rules |
| Host firewalls | L3/L4 | nftables, ufw |
| NetworkPolicies | L3/L4 (L7 with Cilium) | Pod-to-pod rules |
| WAF | L7 | Block SQL injection patterns, bad bots, rate limits |
| DDoS protection | L3–L7 | AWS Shield, Cloudflare, Google Cloud Armor |
| Egress controls | L3–L7 | Egress proxies and allow-lists to stop data exfiltration and SSRF (Book 09) |
| mTLS and identity-aware proxies | L7 | Zero trust: authenticate every request, not the network location |

## What comes next

The final chapter goes inside one Linux machine: the path a packet takes from the network card through the kernel to your program, where it can be dropped, and how high-performance systems avoid those costs.

!!! summary "Chapter summary"
    - L4 balancers forward connections (NAT or DSR, consistent hashing, client IP preservation, TLS pass-through); L7 proxies terminate connections and route, retry and balance per request.
    - Prefer least-request or power-of-two-choices balancing; combine active health checks, outlier detection, slow start and draining.
    - Align timeouts along the chain; backend keep-alive timeouts must exceed the proxy's idle timeout; limit and budget proxy retries; learn what 502/503/504/499 mean.
    - CDNs terminate near users, cache by carefully designed keys, use their backbone and origin shields, absorb attacks and run edge code.
    - Service meshes add mTLS, L7 balancing, retries, telemetry and policy at the cost of latency and complexity.
    - Kubernetes networking: pod IPs via CNI, Services via kube-proxy/eBPF (per-connection), Ingress/Gateway for L7, NetworkPolicies for isolation.
    - VPN options range from IPsec and WireGuard to mesh VPNs and zero-trust access proxies.

!!! exercise "Exercises"
    1. Put HAProxy or Envoy in front of three backend servers; compare round robin and least-request with requests of random duration (10–500 ms). Plot latency.
    2. Reproduce intermittent 502s by setting a backend keep-alive timeout shorter than the proxy's, then fix it.
    3. Configure a CDN (e.g., Cloudflare free plan or CloudFront) in front of a small site; measure hit ratio and TTFB from two continents before and after.
    4. Write a Kubernetes NetworkPolicy that allows only `orders` pods to reach `payments` on port 8443, and verify both allowed and blocked traffic.
    5. Set up WireGuard between two VMs in different clouds; measure throughput with `iperf3` and the MTU with `tracepath`.

!!! quiz "Quiz"
    1. Why can an L4 load balancer not route `/api` and `/images` to different backends?
    2. A backend sees every request coming from the load balancer's IP. How do you get the client's real IP, and what security care is needed?
    3. Why does long-lived gRPC traffic often end up unbalanced behind an L4 load balancer?
    4. How does a Kubernetes Service ClusterIP reach a pod?
    5. What does a service mesh sidecar add, and what does it cost?
