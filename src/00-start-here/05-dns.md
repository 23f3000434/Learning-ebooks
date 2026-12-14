# DNS: Turning Names into IP Addresses

## Where we are

Chapter 4 showed that machines find each other by IP address and programs by port. Humans use names instead, and the IP behind a name can change. This chapter explains DNS: the distributed, cached lookup system that turns `example.com` into an IP address, and how its caching (TTL) affects deployments and outages.

Ideas this chapter uses:

- **IP address**: the numeric address of a machine on the internet, IPv4 (`93.184.215.14`) or IPv6 (Chapter 4).
- **UDP**: the simple, connectionless transport most DNS queries use, because a lookup is one small question and one small answer (Chapter 4).
- **Cache**: a stored copy of a result kept so the slow work is not repeated. DNS is fast mainly because of caching at many levels.

## The problem

Computers find each other by IP address (`142.250.183.14`). Humans remember names (`google.com`). Also, a company may change servers, use hundreds of IPs, or serve different IPs in different countries. We need a system that turns names into addresses — and lets the owners change them at any time.

That system is the **Domain Name System (DNS)**.

## First principle: a distributed, cached, hierarchical lookup

No single computer could store every domain name on Earth and answer billions of questions per second. So DNS is:

- **Hierarchical**: the name is split into parts, and each part is managed by a different authority.
- **Distributed**: thousands of servers each own a small piece.
- **Cached**: answers are remembered for a set time (**TTL**), so most lookups never travel far.

## Structure of a domain name

Read a domain name **right to left**:

```text
          www . shop . example . com .
           |     |       |      |   |
           |     |       |      |   +-- root (the invisible final dot)
           |     |       |      +------ Top-Level Domain (TLD): com, org, in, io, dev
           |     |       +------------- Second-level domain: the name you buy
           |     +--------------------- subdomain (you create it freely)
           +--------------------------- subdomain
```

You **buy** (actually rent, yearly) `example.com` from a **registrar** (Namecheap, Cloudflare, GoDaddy, AWS Route 53...). Then you can create any subdomains you want for free: `api.example.com`, `app.example.com`, `staging.api.example.com`.

## The servers involved

1. **Stub resolver** — a small piece of your operating system that asks questions.
2. **Recursive resolver** — usually run by your internet provider, or a public one like `1.1.1.1` (Cloudflare) or `8.8.8.8` (Google). It does the hard work of finding the answer and caches it.
3. **Root name servers** — 13 named root server identities (run on hundreds of machines worldwide). They know where each TLD's servers are.
4. **TLD name servers** — e.g., the `.com` servers. They know which name servers are responsible for each `.com` domain.
5. **Authoritative name servers** — the final source of truth for a domain (for example Cloudflare DNS, AWS Route 53). They hold your actual records.

## A full lookup, step by step

You type `www.example.com` in a browser.

```text
1. Browser cache: "Do I already know www.example.com?"  -> no
2. OS cache (and /etc/hosts file)                       -> no
3. Ask the recursive resolver (e.g., 1.1.1.1)
      Resolver cache?                                    -> no, so it goes out:
4. Resolver -> Root server:   "www.example.com?"
   Root     -> "I don't know, but .com is handled by a.gtld-servers.net"
5. Resolver -> .com TLD server: "www.example.com?"
   TLD      -> "example.com is handled by ns1.cloudflare.com"
6. Resolver -> ns1.cloudflare.com: "www.example.com?"
   Authoritative -> "www.example.com is 93.184.215.14, TTL 300 seconds"
7. Resolver caches the answer for 300 s, returns it to your OS, which returns it to the browser.
```

The first lookup may take 20–100 ms. The next lookup from anyone using the same resolver within 300 seconds takes about 1 ms.

!!! challenge "Checkpoint: trace a lookup"
    Run `dig +trace example.com` (or `nslookup -debug example.com` on Windows). Identify in the output the root servers, the `.com` TLD servers and the authoritative servers. Then run `dig example.com` twice and compare the TTL values. You are ready to continue if you can explain why the TTL number decreased between the two runs.

## DNS record types

A **record** is one entry in a domain's DNS. The most important types:

| Type | Meaning | Example |
|---|---|---|
| **A** | Name → IPv4 address | `api.example.com → 203.0.113.10` |
| **AAAA** | Name → IPv6 address | `api.example.com → 2001:db8::10` |
| **CNAME** | Name → another name (alias) | `www.example.com → example.netlify.app` |
| **MX** | Mail server for the domain | `example.com → mail.provider.com (priority 10)` |
| **TXT** | Free text; used for verification and email security | `"v=spf1 include:_spf.google.com ~all"` |
| **NS** | Which servers are authoritative for this domain | `example.com → ns1.cloudflare.com` |
| **CAA** | Which certificate authorities may issue SSL certificates | `0 issue "letsencrypt.org"` |
| **SRV** | Service location (host + port) | used by some protocols |

!!! warning "CNAME at the root"
    You cannot put a CNAME on the bare (apex) domain `example.com` because it conflicts with the NS and SOA records that must exist there. Providers offer workarounds called **ALIAS**, **ANAME** or "CNAME flattening" (Cloudflare), or Route 53 **Alias** records.

## TTL (Time To Live)

Each record has a **TTL** in seconds. It tells resolvers how long they may cache the answer.

- Long TTL (e.g., 86400 = 1 day): fewer lookups, faster for users, but changes take up to a day to spread.
- Short TTL (e.g., 60): changes spread fast, more lookups.

!!! tip "Before a migration, lower your TTL"
    Planning to move your site to a new server? A day or two before, lower the TTL to 60 seconds. Wait for the old TTL to expire. Then change the IP. Users switch over within a minute. Afterwards, raise the TTL again.

## DNS in system design

DNS is not only for finding addresses. It is also a tool:

- **Load distribution**: return several A records; clients pick one (round-robin DNS).
- **Geo-routing**: return a different IP based on where the user is (users in India get the Mumbai server). AWS Route 53 calls this geolocation/latency-based routing.
- **Failover**: health checks remove a dead server's IP from answers.
- **CDNs** use DNS to send you to the nearest edge server.

Limitation: because of caching, DNS changes are slow to take effect, and clients may keep using an old IP. So DNS is used for coarse routing; fine-grained routing happens in load balancers.

## DNS security (short version)

- Plain DNS is unencrypted, so your network provider can see which sites you look up. **DNS over HTTPS (DoH)** and **DNS over TLS (DoT)** encrypt it.
- **DNSSEC** signs records so resolvers can verify answers were not forged.
- **Email security records** in TXT: **SPF** (which servers may send mail for your domain), **DKIM** (signature on emails), **DMARC** (what to do with mail that fails). If you send email from your app, you must set these or your mail lands in spam (Book 08).

## Try it yourself

```bash
dig example.com                 # A record
dig example.com AAAA            # IPv6
dig example.com MX              # mail servers
dig example.com NS              # authoritative servers
dig +trace example.com          # see the full root -> TLD -> authoritative walk
dig @1.1.1.1 example.com        # ask a specific resolver
cat /etc/hosts                  # local overrides on macOS/Linux
```

!!! example "The hosts file"
    `/etc/hosts` lets you override DNS on your machine. Adding the line `127.0.0.1 myapp.local` makes `http://myapp.local` point to your own computer. Useful for local development.

## Summary

## What comes next

You can now turn a name into an IP address and connect to it. The next question is what the browser and server actually say to each other once connected. Chapter 6 explains HTTP, the request/response language of the web, and HTTPS, which secures it.

!!! summary "Chapter summary"
    - DNS turns names into IP addresses. It is hierarchical, distributed and cached.
    - Lookup path: browser cache → OS → recursive resolver → root → TLD → authoritative.
    - Key records: A, AAAA, CNAME, MX, TXT, NS, CAA.
    - TTL controls caching; lower it before migrations.
    - DNS is also used for load distribution, geo-routing, failover and CDNs.
    - SPF, DKIM and DMARC records are required for reliable email.

!!! exercise "Exercises"
    1. Run `dig +trace` on your favorite website and identify the root, TLD and authoritative steps.
    2. Find the MX records of a big email provider's domain.
    3. Add a line to your hosts file so `hello.test` points to `127.0.0.1`, run a local server, and open `http://hello.test:<port>`.
    4. Explain why changing a DNS record does not take effect instantly for everyone.

!!! quiz "Quiz"
    1. Your API `api.example.com` must move to a new server IP tomorrow at 10:00. Its A record has a TTL of 86,400 seconds. What should you do, and when, so that users switch within about 5 minutes?
    2. Can you create a CNAME record for the bare domain `example.com`? Why or why not, and what do DNS providers offer instead?
    3. List, in order, the places a first-time DNS lookup for `shop.example.in` goes through, starting from the browser.
    4. Emails from `noreply@yourcompany.com` land in spam. Which three DNS records should you check, and what does each prove?
    5. `dig www.example.com` shows `www.example.com CNAME example.netlify.app` and then an A record. Explain what happened during resolution.
