# Routing, BGP and How the Internet Is Connected

## Where we are

Chapter 1 explained addresses and the local link. This chapter explains how packets travel between networks: routing tables and longest prefix match, static versus dynamic routing, the structure of the internet (autonomous systems, transit and peering), BGP in depth, anycast (used by CDNs and DNS from Book 00, Chapter 5), data-centre networks, and routing failures that caused real outages.

Ideas this chapter uses:

- **Prefix**: an address range such as `203.0.113.0/24` (Chapter 1).
- **Next hop**: the neighbouring router a packet is sent to next.
- **Autonomous system (AS)**: a network under one administration with its own routing policy, identified by an AS number.

## The problem

On 4 October 2021, Facebook, Instagram and WhatsApp disappeared from the internet for about six hours. Their servers were running. A configuration change withdrew the **BGP** routes that told the rest of the internet how to reach Facebook's networks — including its DNS servers — and engineers could not even reach their own internal tools to fix it. In 2008, Pakistan Telecom accidentally announced YouTube's address space and took YouTube offline worldwide for two hours.

Routing decides how every packet crosses the internet, inside data centers and inside your VPC. You do not need to run backbone routers to benefit from understanding it: cloud networking (route tables, transit gateways, VPNs, peering), Kubernetes networking, anycast CDNs and multi-region failover all build on these ideas.

## First principle: each router forwards each packet to the next hop using the most specific matching route; routing protocols build those tables

Routers do not know complete paths. Each one looks up the destination address in its **routing table** and forwards the packet to a next hop. The packet's **TTL** (time to live, called hop limit in IPv6) decrements at each router; at 0 the packet is dropped and an ICMP "time exceeded" is sent back — which is exactly how `traceroute` discovers the path.

## Longest prefix match

A routing table can contain overlapping routes. The router chooses the **most specific** (longest prefix) one:

```text
Destination        Next hop / target
0.0.0.0/0          internet gateway          (default route)
10.20.0.0/16       local                     (the VPC itself)
10.30.0.0/16       peering connection pcx-1
10.30.5.0/24       transit gateway tgw-9     ← more specific than 10.30.0.0/16
192.168.0.0/16     VPN gateway vgw-2
```

A packet to `10.30.5.9` matches `0.0.0.0/0`, `10.30.0.0/16` and `10.30.5.0/24`; it goes to `tgw-9` because /24 is the longest match. A packet to `10.30.7.1` goes to the peering connection. Everything not matched more specifically goes to the internet gateway.

The same rule explains a classic incident: someone adds a more specific route (or a VPN client pushes `0.0.0.0/1` and `128.0.0.0/1`, which together beat `0.0.0.0/0`) and traffic silently takes a different path.

On Linux, `ip route get <address>` performs this lookup and shows the result (Book 18, Chapter 5). Linux also supports **policy routing** (`ip rule`), where the routing table depends on source address or marks — used by Kubernetes CNIs, VPNs and multi-homed hosts.

Hardware routers perform longest-prefix lookups at line rate using specialized memory (TCAM) or trie data structures; the full IPv4 internet routing table has about **1 million prefixes** (2025), and the IPv6 table over 200,000.

## Static versus dynamic routing

- **Static routes** are configured by hand (or by IaC). Cloud route tables are mostly static, managed in Terraform.
- **Dynamic routing protocols** let routers exchange reachability and adapt to failures:

| Protocol | Type | Where |
|---|---|---|
| OSPF, IS-IS | Interior gateway protocols (link-state): every router learns the full topology of its network and computes shortest paths (Dijkstra) | Inside an organization's or data center's network |
| **BGP** | Exterior gateway protocol (path-vector): networks announce which prefixes they can reach and the path of networks to them | **Between** networks on the internet; increasingly also inside data centers |

## The structure of the internet

The internet is a network of about **75,000 autonomous systems (ASes)** — networks under one administrative control, each with an **AS number** (ASN): ISPs, cloud providers, large companies, universities. Examples: AS15169 (Google), AS16509 (Amazon), AS32934 (Meta), AS13335 (Cloudflare).

ASes connect in two economic relationships:

| Relationship | Meaning |
|---|---|
| **Transit** | A customer pays a provider to carry its traffic to the whole internet |
| **Peering** | Two networks exchange traffic between their own customers without payment, often at **Internet Exchange Points (IXPs)** such as DE-CIX Frankfurt, AMS-IX, or NIXI in India |

**Tier 1** networks reach the entire internet through peering alone (no transit). Large content networks (Google, Meta, Netflix, Cloudflare, Amazon) peer directly with thousands of ISPs and place caches inside ISP networks, so most of their traffic never crosses a transit provider — a major reason their latency is low.

!!! challenge "Checkpoint: trace a path"
    Run `mtr` (or `traceroute`) to three distant sites and look up the AS of each hop's address (`whois` or an online BGP lookup). You are ready to continue if you can name the networks your packets crossed and explain why latency jumps at particular hops.

## BGP in depth

A BGP router opens TCP sessions (port 179) with neighbouring routers and exchanges **announcements**: "prefix 157.240.0.0/16 is reachable via AS path 32934" or withdrawals of previous announcements.

Each route carries attributes; a BGP router picks the best route per prefix roughly in this order:

1. Highest **local preference** (the operator's own policy — e.g., prefer cheaper peering over paid transit).
2. Shortest **AS path** (fewest networks to traverse).
3. Lowest origin type, lowest **MED** (a hint from a neighbour about which entry point it prefers).
4. eBGP over iBGP routes, lowest IGP cost to the next hop ("hot-potato" routing: hand traffic to another network as early as possible).
5. Tie-breakers (router IDs).

Important consequences:

- **BGP chooses by policy and AS-path length, not by latency or bandwidth.** Internet paths are often not the fastest possible, which is why CDNs and cloud "premium tier" networks (Google's, AWS Global Accelerator, Cloudflare Argo) carry traffic over their own backbones.
- **Paths are asymmetric**: the route from A to B can differ from B to A.
- **Convergence takes time**: after a failure, announcements and withdrawals propagate over seconds to minutes; during this period packets can be lost or loop.
- **Trust is weak by default**: any network can announce any prefix. Mistakes or attacks cause **route leaks** and **hijacks** (YouTube 2008; the 2018 hijack of Amazon Route 53 addresses to steal cryptocurrency from MyEtherWallet users).

Defences:

| Mechanism | What it does |
|---|---|
| **RPKI** (Resource Public Key Infrastructure) + Route Origin Validation | Cryptographically signed statements of which AS may originate a prefix; routers drop invalid origins. Major networks have deployed it widely since ~2019–2021 |
| Prefix filters and max-prefix limits | Accept only expected prefixes from customers and peers |
| ASPA (emerging) | Validates the AS path, not just the origin |
| BGP monitoring | Services (e.g., Cloudflare Radar, RIPE RIS, BGPStream) alert on unexpected announcements of your prefixes |

You can look at real BGP data: `bgp.tools`, `bgp.he.net`, RIPEstat, or `whois -h whois.radb.net 157.240.0.0`.

### The 2021 Facebook outage, mechanically

1. A maintenance command meant to assess backbone capacity accidentally disconnected Facebook's data centers from each other; an audit tool failed to stop it.
2. Facebook's DNS servers were designed to **withdraw their BGP anycast announcements** when they could not reach the data centers (a sensible health-check behaviour for a single site).
3. All DNS sites withdrew at once, so `facebook.com` could not be resolved anywhere.
4. Internal tools and even physical access systems depended on the same network and DNS, slowing recovery.

Lessons that apply to any system: health-check-driven withdrawal needs a "never withdraw everything" safeguard; out-of-band management access must not depend on the production network; and change tooling needs safety checks that work.

## BGP and anycast in your systems

**Anycast**: the same IP prefix is announced from many locations; BGP delivers each user to the "nearest" one (by routing policy). Used by:

- DNS root servers and public resolvers (`8.8.8.8`, `1.1.1.1`).
- CDNs (Cloudflare announces the same addresses from 300+ cities).
- Cloud global load balancers (Google Cloud's global external load balancer, AWS Global Accelerator).
- DDoS mitigation: attack traffic is spread across every location instead of concentrating at one.

Anycast works best for short, stateless exchanges (DNS over UDP) and for TCP when routes are stable; a route change mid-connection can move a TCP flow to a different site, which is why anycast TCP services are carefully engineered (consistent hashing, connection-aware load balancers).

Inside data centers, **BGP is also used as the internal routing protocol** in large leaf–spine fabrics (as described by Microsoft and Meta, and in RFC 7938), and Kubernetes CNIs such as **Calico** and **Cilium** can announce pod and service IPs via BGP to physical routers. MetalLB uses BGP or ARP to expose Kubernetes `LoadBalancer` services on bare metal.

## Data center networks

Modern data centers use a **leaf–spine (Clos) topology**:

```text
        spine1     spine2     spine3     spine4
         │ \ \ \   / / / │ ...  every leaf connects to every spine
        leaf1   leaf2   leaf3   leaf4 ... (top-of-rack switches)
        │││     │││     │││
       servers servers servers
```

- Any server reaches any other in at most leaf → spine → leaf: predictable latency.
- **ECMP** (equal-cost multipath) spreads flows across all spines by hashing packet headers (addresses, ports), so one flow stays on one path (no reordering) while many flows use all paths.
- Adding spines adds bandwidth; adding leaves adds racks.

East–west traffic (server to server) dominates in microservice and big-data systems, which is why this design replaced older tree-shaped networks with oversubscribed cores.

## Routing in the cloud

Cloud networks expose routing through **route tables** attached to subnets:

| Construct (AWS name; others similar) | Purpose |
|---|---|
| Internet gateway | Route `0.0.0.0/0` for public subnets (instances with public IPs) |
| NAT gateway | Route `0.0.0.0/0` for private subnets (outbound only, Chapter 1) |
| VPC peering | Direct, non-transitive connection between two VPCs |
| **Transit gateway** / Cloud Router / Virtual WAN hub | Hub that routes between many VPCs, VPNs and on-premises links (transitive, with its own route tables) |
| Site-to-site VPN | IPsec tunnels to on-premises, with static routes or BGP |
| Direct Connect / Interconnect / ExpressRoute | Private physical links to the cloud, routed with BGP |
| VPC endpoints / PrivateLink | Reach AWS services or other accounts' services privately without NAT or internet |
| Gateway Load Balancer, route to an appliance | Insert firewalls or inspection appliances into paths |

Peering is **non-transitive**: if A peers with B and B with C, A cannot reach C through B. With dozens of VPCs, full-mesh peering becomes unmanageable, so organizations use transit gateways (hub and spoke) and centrally managed IP plans (Chapter 1).

Hybrid connectivity to offices and data centers almost always uses **BGP** over VPN or dedicated links, so that routes update automatically on failure. Understanding BGP attributes (AS-path prepending, local preference, MED) lets you choose which link is primary and which is backup.

## Troubleshooting routing

| Symptom | Check |
|---|---|
| Traffic takes an unexpected path | `ip route get`, cloud route tables (effective routes), more specific routes from VPN/peering |
| Works one way, not the other | Asymmetric routing with stateful firewalls dropping return traffic; check both directions' route tables |
| Some destinations unreachable from one region | BGP/route propagation, overlapping CIDRs |
| Latency jumped for one ISP's users | Internet routing change: compare `mtr` from different networks; looking glasses; RIPE Atlas probes |
| Your public prefix unreachable | BGP announcements (bgp.tools), RPKI validity, upstream filters |

## What comes next

IP delivers packets, but packets can be lost, duplicated or reordered. Chapter 3 covers TCP, which builds a reliable, ordered byte stream on top of IP, and UDP, which does not.

!!! summary "Chapter summary"
    - Routers forward hop by hop using longest prefix match; TTL limits loops and powers traceroute.
    - Interior protocols (OSPF, IS-IS) compute shortest paths within a network; BGP exchanges reachability between ~75,000 autonomous systems using policy and AS-path length.
    - Internet paths follow business relationships (transit, peering at IXPs), are often asymmetric and not latency-optimal.
    - BGP trusts announcements by default; leaks and hijacks happen; RPKI and filtering reduce risk. The 2021 Facebook outage shows how routing, DNS and recovery tooling interact.
    - Anycast delivers users to the nearest site for DNS, CDNs, global load balancers and DDoS absorption.
    - Data centers use leaf–spine fabrics with ECMP; clouds expose routing through route tables, gateways, non-transitive peering, transit hubs and BGP-based hybrid links.

!!! exercise "Exercises"
    1. Given a route table with `0.0.0.0/0`, `10.0.0.0/8`, `10.1.0.0/16` and `10.1.2.0/24`, state where packets to `10.1.2.5`, `10.1.9.9`, `10.9.0.1` and `8.8.8.8` go.
    2. Look up your ISP's ASN and its upstream providers and peers on bgp.he.net or bgp.tools.
    3. Use RIPEstat or bgp.tools to check the RPKI status of the prefixes announcing `1.1.1.1` and `github.com`.
    4. Run `mtr` to the same website from your home network and from a cloud VM; compare paths and latency.
    5. Design hub-and-spoke routing for 10 VPCs and one office using a transit gateway; list the route tables and routes needed.

!!! quiz "Quiz"
    1. A router has routes for `10.0.0.0/8`, `10.1.0.0/16` and `0.0.0.0/0`. Where does it send a packet for `10.1.2.3`?
    2. What happened in a BGP route leak or hijack, and why can it take down large services?
    3. How does anycast route users to the nearest server, and why is it used for DNS?
    4. Why do data centres use leaf-spine topologies with ECMP?
    5. Why is BGP described as a "path-vector" protocol driven by policy, not shortest distance?
