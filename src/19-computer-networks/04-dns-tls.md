# DNS and TLS in Depth

## Where we are

Chapter 3 covered TCP. This chapter covers the two protocols that run before almost every request: DNS (the resolution path, record types, caching and TTLs, DNSSEC, encrypted DNS, failures) and TLS (the TLS 1.3 handshake, certificates and chains, session resumption, 0-RTT, mutual TLS and common failures). It goes deeper than Book 00, Chapters 5–6 and uses the cryptography of Book 09, Chapter 2.

Ideas this chapter uses:

- **Recursive resolver**: the server that looks up names on your behalf and caches results (Book 00, Chapter 5).
- **Certificate and certificate authority**: a signed statement that a public key belongs to a domain, and the trusted signer (Book 00, Chapter 6).
- **Key exchange**: two parties agreeing on a shared secret over a public network (Book 09, Chapter 2; Book 30, Chapter 6).

## The problem

Two of the most common causes of large outages are DNS and certificates: a DNS change that takes hours to "propagate", a resolver overloaded by retries, a certificate that expired on a Saturday, an intermediate certificate missing from a server, a TLS handshake that adds 300 ms for users far away. Book 00 introduced both; this chapter explains the mechanisms you need to design and debug them.

## Part 1: DNS

### First principle: a hierarchical, delegated, cached database answered over (mostly) UDP

No single server knows all names. Authority is **delegated** down a tree, and answers are **cached** at many levels for a time set by the record's **TTL**.

```text
.                         root (13 named root server identities, ~1,900+ anycast instances)
└── com.                  TLD servers (Verisign)
    └── example.com.      authoritative servers for the zone (e.g., Route 53, Cloudflare, NS1)
        └── api.example.com.  A 203.0.113.10  TTL 60
```

### The actors

| Role | What it does | Examples |
|---|---|---|
| **Stub resolver** | Library in the OS/application that asks a recursive resolver | glibc `getaddrinfo`, systemd-resolved, browser DNS |
| **Recursive resolver** | Walks the tree on behalf of clients and caches results | ISP resolvers, `8.8.8.8`, `1.1.1.1`, corporate resolvers, Route 53 Resolver in a VPC (`VPC CIDR + 2`), CoreDNS in Kubernetes (which forwards) |
| **Authoritative server** | Holds the zone's records and answers definitively | Route 53, Cloud DNS, Cloudflare DNS, BIND, PowerDNS |

A full resolution with an empty cache: stub → recursive; recursive → root (referral to `.com` servers) → `.com` TLD (referral to `example.com` name servers, with **glue** addresses) → authoritative (answer). With warm caches, most lookups are answered from the recursive resolver's cache in a few milliseconds.

### Record types you use

| Type | Contains | Notes |
|---|---|---|
| A / AAAA | IPv4 / IPv6 address | |
| CNAME | Alias to another name | Cannot coexist with other records at the same name, so not allowed at the zone apex (`example.com`) — providers offer ALIAS/ANAME/"CNAME flattening" instead |
| NS | Name servers for a zone | Delegation |
| SOA | Zone metadata, including the **negative-caching TTL** | |
| MX | Mail servers with priorities | |
| TXT | Free text | SPF, DKIM, DMARC, domain verification (Google, ACME DNS-01 challenges) |
| SRV | Service host and port | Used by some protocols (SIP, XMPP, Kubernetes headless services) |
| CAA | Which certificate authorities may issue for the domain | Reduces mis-issuance risk |
| HTTPS / SVCB | Connection hints: ALPN (h2, h3), ports, IP hints, ECH keys | Lets browsers use HTTP/3 on first connection |
| PTR | Reverse DNS (IP → name) | Mail server reputation, logs |

### TTLs and "propagation"

DNS does not propagate; **caches expire**. If a record had TTL 86,400 (1 day), resolvers that cached it may keep the old value for up to a day after you change it. Operational practice:

1. Days before a migration, **lower the TTL** (e.g., to 60 s) and wait for the old TTL to pass.
2. Make the change; traffic moves within about a minute (some clients and resolvers ignore TTLs or impose minimums — keep the old endpoint working for a while).
3. Raise the TTL again afterwards.

**Negative caching**: an `NXDOMAIN` (name does not exist) answer is cached for the SOA's negative TTL. Querying a name *before* creating it can cause the "doesn't exist" answer to stick for minutes or hours.

Applications cache too. The JVM caches successful lookups for 30 seconds by default when no security manager is installed (`networkaddress.cache.ttl`), but some older configurations cached forever — a classic cause of services not following a failover. Long-lived connection pools never re-resolve: after DNS changes, existing connections still go to the old addresses until they are closed. HTTP clients and database drivers need a maximum connection lifetime for DNS-based failover to work.

### DNS in system design

- **Load distribution**: multiple A records (clients pick one, often the first) — coarse, no health awareness on its own.
- **Health-checked failover and weighted/latency/geo routing**: managed DNS (Route 53 routing policies, Cloudflare load balancing, NS1) answers differently based on health checks and client location (using the resolver's location, or the client subnet with EDNS Client Subnet).
- **Service discovery**: Kubernetes Services (`orders.default.svc.cluster.local`), Consul DNS, AWS Cloud Map.
- **Private zones**: names resolvable only inside a VPC.

DNS-based routing is limited by caching: failover takes at least the TTL, and clients behind one resolver all get the same answer. Anycast (Chapter 2) and load balancers (Chapter 6) react faster.

### DNS reliability and performance problems

| Problem | Cause | Mitigation |
|---|---|---|
| Lookups add latency to every request | No local caching, short TTLs, Kubernetes `ndots:5` search expansion (Book 18) | Node-local DNS cache (NodeLocal DNSCache), FQDNs with trailing dot, connection reuse |
| Resolver overloaded during an incident | Retries from every client multiply query volume | Caching, rate limits, sane client retry policies |
| UDP packet loss | Default resolver timeout 5 s → visible 5 s latency spikes | `options timeout:1 attempts:2`, `single-request-reopen` for conntrack races in older kernels/Kubernetes |
| Single DNS provider outage | Dyn DDoS (2016) took down many major sites | Secondary DNS provider for critical domains |
| Domain hijack or expiry | Registrar account compromise, forgotten renewal | Registrar lock, auto-renew, MFA, monitoring |

### DNS security

- **DNSSEC** signs zone data so resolvers can verify answers have not been forged (protecting against cache poisoning). Adoption is moderate; misconfigured DNSSEC causes outages (validating resolvers return SERVFAIL).
- **Cache poisoning**: forging responses to a resolver. Defences: random source ports and query IDs (the 2008 Kaminsky attack forced this everywhere), DNSSEC, 0x20 case randomization.
- **Encrypted DNS**: DNS over TLS (DoT, port 853), DNS over HTTPS (DoH), DNS over QUIC — prevent on-path observers from seeing or altering queries. Browsers support DoH; enterprises often enforce their own resolvers.
- **Email authentication** lives in DNS: SPF (which servers may send for the domain), DKIM (public keys for signatures), DMARC (policy and reports). Missing these sends your transactional email to spam.
- **Subdomain takeover**: a CNAME pointing to a deleted cloud resource (an S3 bucket, a Heroku app) can be claimed by an attacker who then serves content on your subdomain. Remove dangling records when deleting resources.

!!! challenge "Checkpoint: trace a resolution"
    Run `dig +trace www.example.com` and `dig www.example.com` twice, noting the TTL. You are ready to continue if you can name the root, TLD and authoritative servers in the trace, and explain why the TTL decreases between the two cached queries.

## Part 2: TLS

### First principle: authenticate the server with a certificate chain to a trusted root, agree on fresh keys with Diffie-Hellman, then encrypt and authenticate every record

TLS provides three things: **confidentiality** (encryption), **integrity** (tampering detected), and **authentication** (you are talking to the holder of the certificate for this name). Book 09, Chapter 2 introduced the cryptographic building blocks; here is the protocol.

### The TLS 1.3 handshake

TLS 1.3 (2018) completes in **one round trip**:

```text
client                                                    server
ClientHello ─────────────────────────────────────────────►
  supported versions, cipher suites,
  key_share (client's ephemeral ECDHE public key, e.g., X25519 or X25519MLKEM768),
  SNI (server name), ALPN (h2, http/1.1)
                                                ◄──────── ServerHello: chosen suite, server key_share
                                                          {EncryptedExtensions}  (ALPN result)
                                                          {Certificate}          (chain)
                                                          {CertificateVerify}    (signature over the handshake)
                                                          {Finished}
{Finished} ──────────────────────────────────────────────►
HTTP request (encrypted) ────────────────────────────────►
```

- Both sides compute the same shared secret from the two ephemeral key shares (**ECDHE**). Because keys are ephemeral, recording traffic and later stealing the server's private key does not decrypt it: **forward secrecy**.
- Everything after ServerHello, including the certificate, is encrypted.
- `CertificateVerify` proves the server holds the private key matching the certificate.
- The cipher suites are few and all modern AEADs: `TLS_AES_128_GCM_SHA256`, `TLS_AES_256_GCM_SHA384`, `TLS_CHACHA20_POLY1305_SHA256`.
- **Post-quantum key exchange**: hybrid `X25519MLKEM768` (combining X25519 with ML-KEM) is enabled by default in current Chrome, Firefox, Cloudflare and recent OpenSSL/BoringSSL versions, protecting today's traffic against future quantum decryption ("harvest now, decrypt later").

TLS 1.2 needed **two** round trips for a full handshake and allowed weak options (RSA key exchange without forward secrecy, CBC modes). Disable TLS 1.0/1.1 everywhere; prefer 1.3.

Latency budget for a new HTTPS connection: TCP handshake (1 RTT) + TLS 1.3 (1 RTT) = 2 RTTs before the request — 400 ms from India to US-East. QUIC/HTTP/3 combines them into 1 RTT (Chapter 5). This is why TLS termination close to users (CDNs, regional load balancers) matters so much.

### Resumption and 0-RTT

Returning clients can **resume** with a pre-shared key (session ticket) issued in a previous connection, skipping certificate verification work. TLS 1.3 also allows **0-RTT early data**: the client sends its request in the first flight. 0-RTT data can be **replayed** by an attacker, so servers should accept it only for idempotent requests (GET without side effects); CDNs expose this as an option.

### Certificates and the PKI

An X.509 certificate binds a **public key** to **names** (in the Subject Alternative Name extension), signed by a **certificate authority (CA)**. Validation by the client:

1. Build a **chain**: server certificate → intermediate CA(s) → a **root** in the client's trust store (OS, browser, or language runtime — Java and Node.js ship their own).
2. Verify each signature, validity dates (`notBefore`/`notAfter`), and key usage.
3. Check that the requested hostname matches a SAN entry (wildcards cover one label: `*.example.com` matches `api.example.com`, not `a.b.example.com` or `example.com`).
4. Check revocation where enforced (OCSP, CRLs; browsers rely mostly on their own pushed revocation lists; OCSP stapling lets servers attach a fresh signed status).

Facts that shape operations:

- Servers must send the **intermediate** certificates; missing intermediates is the most common chain error (Book 18, Chapter 5).
- **Certificate lifetimes are shrinking**: public TLS certificates are limited to 398 days today, and the CA/Browser Forum has approved a schedule reducing the maximum to **200 days in March 2026, 100 days in March 2027, and 47 days in March 2029**. Manual renewal is no longer viable; use **ACME** automation (Let's Encrypt, ZeroSSL, Google Trust Services; certbot, cert-manager in Kubernetes, Caddy, cloud-managed certificates in AWS ACM and GCP).
- **Certificate Transparency (CT)** logs publicly record every issued certificate; browsers require it. Monitor CT logs (crt.sh, Cloudflare and Facebook monitors) to detect certificates issued for your domains that you did not request.
- **CAA records** restrict which CAs may issue for your domain.
- Key types: ECDSA P-256 keys are smaller and faster than RSA-2048 and widely supported; many sites serve both.

### Mutual TLS (mTLS)

In mTLS, the **client** also presents a certificate, and the server verifies it. Uses: service-to-service authentication in service meshes (Istio, Linkerd issue short-lived workload certificates automatically, often with SPIFFE IDs like `spiffe://cluster.local/ns/shop/sa/orders`), zero-trust internal networks, B2B APIs, IoT devices. mTLS proves **which workload** is calling; authorization policies then decide what it may do.

### Where TLS terminates

```text
client ──TLS──► CDN edge ──TLS──► load balancer ──TLS or plain──► service ──mTLS──► other service
```

Each termination point decrypts traffic and must be trusted with it. Decide deliberately where traffic is re-encrypted; compliance regimes (PCI DSS, HIPAA) usually require encryption in transit inside the network too. Terminate at the load balancer and re-encrypt to backends, or pass TLS through (L4 load balancing) when end-to-end encryption to the application is required.

### Other TLS features you will encounter

| Feature | Purpose |
|---|---|
| **SNI** | Client sends the hostname so one IP can serve many certificates; visible to observers |
| **ECH** (Encrypted Client Hello) | Encrypts SNI and other ClientHello fields using keys published in DNS HTTPS records; deployed by Cloudflare and supported in Chrome and Firefox |
| **ALPN** | Negotiates the application protocol (h2, http/1.1) inside the handshake |
| **HSTS** | HTTP header telling browsers to always use HTTPS for the domain (and preload lists) |
| **Session tickets / keys rotation** | Resumption keys must be rotated or forward secrecy weakens |
| **kTLS** | Kernel performs record encryption, enabling `sendfile` with TLS (Book 17) |

### Debugging TLS

| Symptom | Likely cause |
|---|---|
| `certificate has expired` | Renewal automation failed; monitor expiry dates |
| `unable to get local issuer certificate` | Missing intermediate on the server, or CA missing from the client's trust store (corporate proxy CA, custom internal CA) |
| `hostname mismatch` / `ERR_CERT_COMMON_NAME_INVALID` | Name not in SAN; wrong certificate served (SNI missing) |
| `handshake failure` / `no shared cipher` / `protocol version` | Old client or server; TLS version or algorithm mismatch |
| Works in browser, fails in Java/Python | Different trust store; missing intermediate (browsers fetch them) |
| Slow first request, fast afterwards | Handshake RTTs; consider resumption, HTTP/3, edge termination |

Tools: `openssl s_client` and `curl -v` (Book 18), `testssl.sh` for a full server audit, SSL Labs' online test, and Wireshark with `SSLKEYLOGFILE` (browsers and curl can export session keys so you can decrypt your own captured traffic for debugging).

## What comes next

With connections established and secured, applications exchange messages. Chapter 5 covers how HTTP/1.1, HTTP/2 and HTTP/3 over QUIC carry the same requests differently, and how gRPC and WebSockets work on the wire.

!!! summary "Chapter summary"
    - DNS is a delegated, cached hierarchy: stub → recursive resolver → root → TLD → authoritative. Changes take effect as caches expire; lower TTLs before migrations; watch negative caching and application-level caches and pools.
    - Know record types including CNAME restrictions at the apex, CAA, TXT (SPF/DKIM/DMARC) and HTTPS/SVCB.
    - DNS routing (weighted, latency, geo, failover) is limited by caching; DNS failures cause many outages — use caches, short client timeouts, secondary providers, registrar locks, and remove dangling records.
    - TLS 1.3: one-RTT handshake with ephemeral ECDHE (now hybrid post-quantum), encrypted certificates, AEAD ciphers; resumption and replay-prone 0-RTT.
    - Certificates chain to trusted roots; send intermediates; lifetimes are shrinking toward 47 days — automate with ACME; monitor CT logs; use CAA.
    - mTLS authenticates workloads; choose termination points deliberately; SNI, ECH, ALPN, HSTS and kTLS round out the picture.

!!! exercise "Exercises"
    1. Use `dig +trace` for three domains and draw the delegation chain for each, noting TTLs at every level.
    2. Lower a test record's TTL, change it, and measure from several public resolvers (`dig @8.8.8.8`, `@1.1.1.1`, `@9.9.9.9`) when each sees the change.
    3. Capture a TLS 1.3 handshake in Wireshark (with `SSLKEYLOGFILE` from curl) and identify ClientHello, key shares, ALPN, and encrypted extensions.
    4. Set up cert-manager with Let's Encrypt (staging) in a local Kubernetes cluster, or certbot on a VM, and confirm automatic renewal.
    5. Configure mTLS between two services using a private CA (e.g., `step-ca` or OpenSSL); show a request rejected without a client certificate.

!!! quiz "Quiz"
    1. You change a DNS record with TTL 86,400 seconds. Why do some users still see the old address a day later, and how should you plan migrations?
    2. How many round trips does a new TLS 1.3 connection over TCP need before the first request byte is sent, compared with TLS 1.2?
    3. A certificate is valid but some clients fail with "unable to get local issuer certificate". What is wrong?
    4. Why is 0-RTT data in TLS 1.3 dangerous for non-idempotent requests?
    5. What does mutual TLS add, and where is it used?
