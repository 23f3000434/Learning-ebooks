# Links, Ethernet, IP Addressing, Subnetting, IPv6 and NAT

## Where we are

Book 18 gave you the command-line tools to test networks (`ip`, `ping`, `dig`, `ss`, `curl`, `tcpdump`). This book explains what those tools are testing. Book 00, Chapters 4–6 introduced the internet, DNS and HTTPS in outline. Here each layer is covered in depth, starting at the bottom: how frames move on a local link, and how IP addresses, subnets, IPv6, NAT and DHCP let packets find hosts.

How this book is built:

- Chapter 1: links, Ethernet, IP addressing, subnetting, IPv6 and NAT.
- Chapter 2: routing, BGP and how the internet is connected.
- Chapter 3: TCP in depth, and UDP.
- Chapter 4: DNS and TLS in depth.
- Chapter 5: HTTP/1.1, HTTP/2, HTTP/3 and QUIC, gRPC and WebSockets on the wire.
- Chapter 6: load balancers, proxies, CDNs, service meshes, VPNs and Kubernetes networking.
- Chapter 7: the path of a packet through Linux, and high-performance networking.

Ideas this chapter uses:

- **Layering**: each protocol solves one problem and relies on the layer below (Book 00, Chapter 4).
- **Binary and bit masks**: an address is a number, and a mask selects its leading bits (Book 16, Chapter 1).
- **`ip addr` and `ip route`**: the commands that show interfaces and routes (Book 18, Chapter 5).

## The problem

You are asked to design a VPC with public and private subnets for three availability zones, room for growth, and peering with two other networks that must not overlap. Or a Kubernetes cluster runs out of pod IPs. Or two offices cannot connect over a VPN because both use `192.168.1.0/24`. All require exact knowledge of IP addressing and of how packets reach the next machine.

Book 00, Chapter 4 introduced networks. This book goes layer by layer in depth.

## First principle: each layer solves one problem and relies on the layer below

```text
Application   HTTP, DNS, gRPC, SSH             what the programs say
Transport     TCP, UDP, QUIC                    process-to-process, reliability, ports
Network       IP (v4, v6), ICMP                 host-to-host across many networks (routing)
Link          Ethernet, Wi-Fi, (VPC fabric)     to the next device on the same network
Physical      copper, fibre, radio              bits as signals
```

Each layer **encapsulates** the one above: an HTTP request becomes the payload of a TCP segment, which becomes the payload of an IP packet, which becomes the payload of an Ethernet frame:

```text
| Ethernet header 14 B | IP header 20 B | TCP header 20–60 B | HTTP data ... | Ethernet FCS 4 B |
```

With a standard 1,500-byte Ethernet MTU, an IPv4 + TCP packet carries at most 1,460 bytes of data (1,500 − 20 − 20), fewer with TCP options (timestamps take 12 bytes, so 1,448 is common).

## The link layer: Ethernet

An **Ethernet frame** carries:

| Field | Size | Purpose |
|---|---|---|
| Destination MAC | 6 bytes | Hardware address of the next hop (e.g., `0a:1b:2c:3d:4e:5f`) |
| Source MAC | 6 bytes | Sender's hardware address |
| EtherType | 2 bytes | Payload protocol: `0x0800` IPv4, `0x86DD` IPv6, `0x0806` ARP, `0x8100` VLAN tag |
| Payload | 46–1,500 bytes (MTU) | The IP packet |
| Frame check sequence | 4 bytes | CRC-32 to detect corruption |

**MAC addresses** identify network interfaces on a local network. They are not routed; they matter only for the **next hop**.

### Switches

A **switch** forwards frames within one network (one **broadcast domain**). It learns which MAC address is reachable through which port by reading source addresses, storing them in a **MAC table**; frames to unknown or broadcast (`ff:ff:ff:ff:ff:ff`) destinations are flooded to all ports.

**VLANs** (802.1Q tags) split one physical switch into several isolated logical networks — the physical-world equivalent of separate subnets in a cloud VPC.

### ARP: from IP address to MAC address

To send an IP packet to `10.0.3.25` on the same subnet, the sender needs that host's MAC address. **ARP** broadcasts "who has 10.0.3.25?"; the owner replies with its MAC; the answer is cached:

```text
$ ip neigh
10.0.3.1 dev ens5 lladdr 0a:58:8c:11:22:01 REACHABLE      ← the default gateway
10.0.3.25 dev ens5 lladdr 0a:7d:41:9b:0c:3e STALE
```

For destinations on **other** subnets, the sender uses the MAC of its **default gateway** (router), and the router repeats the process on the next network. At each hop, the IP addresses stay the same (except with NAT) and the MAC addresses change.

IPv6 replaces ARP with **Neighbor Discovery** (ICMPv6).

In cloud VPCs, there is no real Ethernet broadcast: the provider's virtual network (AWS's Nitro/VPC mapping service, Google's Andromeda) answers ARP and delivers frames by encapsulating them in the provider's own network. Consequences: no layer-2 tricks such as gratuitous ARP for failover (use elastic IPs, secondary IP reassignment, or load balancers), and no multicast by default.

### MTU and fragmentation

Each link has a **maximum transmission unit**. Typical values: 1,500 (Ethernet, the internet), 9,001 (AWS within a VPC — "jumbo frames"), 8,896 (GCP configurable), 1,420–1,440 (inside WireGuard/VPN tunnels because of tunnel headers), 1,450 (VXLAN overlays without jumbo underlay).

If a packet is larger than a link's MTU, IPv4 routers may **fragment** it (unless the "don't fragment" bit is set, which TCP sets); IPv6 routers never fragment. **Path MTU discovery** relies on ICMP "fragmentation needed / packet too big" messages coming back to the sender. When firewalls block those ICMP messages, you get a **PMTU black hole**: small requests work, large ones hang (TLS handshakes with big certificate chains, large POST bodies, SSH working but `scp` stalling). Fixes: allow ICMP type 3 code 4 (IPv4) / ICMPv6 type 2, or **clamp TCP MSS** on the tunnel/router (`iptables ... -j TCPMSS --clamp-mss-to-pmtu`).

## IPv4 addressing

An IPv4 address is 32 bits, written as four decimal bytes: `10.0.3.17` = `00001010.00000000.00000011.00010001`.

### CIDR and subnet masks

A **prefix** `/n` means the first n bits identify the network; the rest identify hosts within it.

| CIDR | Mask | Addresses | Typical use |
|---|---|---|---|
| /32 | 255.255.255.255 | 1 | A single host (firewall rules, routes) |
| /30 | 255.255.255.252 | 4 | Point-to-point links |
| /28 | 255.255.255.240 | 16 | Smallest AWS subnet |
| /24 | 255.255.255.0 | 256 | Common subnet |
| /20 | 255.255.240.0 | 4,096 | Large subnet |
| /16 | 255.255.0.0 | 65,536 | Common VPC size |
| /8 | 255.0.0.0 | 16,777,216 | `10.0.0.0/8` private range |

Formula: a `/n` block contains 2^(32−n) addresses.

### Subnetting by hand

Is `10.0.3.200` in `10.0.3.128/25`?

```text
/25 → mask 255.255.255.128 → last byte mask 1000 0000
10.0.3.200 → last byte 1100 1000; AND with 1000 0000 → 1000 0000 = 128
network = 10.0.3.128 → yes, it is in 10.0.3.128/25 (range 10.0.3.128 – 10.0.3.255)
```

Splitting `10.0.0.0/16` into subnets: each step of one more prefix bit halves the size.

```text
10.0.0.0/16
├── 10.0.0.0/17     (10.0.0.0   – 10.0.127.255)
│   ├── 10.0.0.0/18
│   └── 10.0.64.0/18
└── 10.0.128.0/17   (10.0.128.0 – 10.0.255.255)
```

Every subnet reserves some addresses: traditionally the **network address** (first) and **broadcast address** (last). AWS reserves **5 per subnet** (network, VPC router, DNS, future use, broadcast), so a /24 gives 251 usable addresses and a /28 gives 11.

Tools: `ipcalc 10.0.3.128/25`, `sipcalc`, Python's `ipaddress` module:

```python
>>> import ipaddress
>>> net = ipaddress.ip_network("10.0.0.0/16")
>>> list(net.subnets(new_prefix=20))[:3]
[IPv4Network('10.0.0.0/20'), IPv4Network('10.0.16.0/20'), IPv4Network('10.0.32.0/20')]
>>> ipaddress.ip_address("10.0.3.200") in ipaddress.ip_network("10.0.3.128/25")
True
```

### Special ranges

| Range | Purpose |
|---|---|
| `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16` | **Private** (RFC 1918) — not routed on the internet |
| `100.64.0.0/10` | Carrier-grade NAT shared space (also used by Tailscale, some Kubernetes setups) |
| `127.0.0.0/8` | Loopback |
| `169.254.0.0/16` | Link-local; `169.254.169.254` is the **cloud instance metadata** service (target of SSRF attacks — Book 09) |
| `0.0.0.0/0` | "Everything" (default route; "any" in firewall rules) |
| `224.0.0.0/4` | Multicast |
| `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24` | Documentation examples |

### Designing address plans

A realistic plan for a production VPC:

```text
VPC 10.20.0.0/16 (65,536 addresses) in eu-west-1
  public   10.20.0.0/22, 10.20.4.0/22, 10.20.8.0/22        (3 AZs, load balancers, NAT gateways)
  private  10.20.32.0/19, 10.20.64.0/19, 10.20.96.0/19     (3 AZs, apps and Kubernetes pods: 8,192 each)
  data     10.20.128.0/22, 10.20.132.0/22, 10.20.136.0/22  (3 AZs, databases, caches)
  reserved 10.20.160.0/19 and above for future use
```

Rules learned from real outages and migrations:

- **Never overlap** with networks you might connect to: other VPCs, on-premises offices, partner networks, VPN users' home networks (`192.168.0.0/24`, `192.168.1.0/24` are taken by most home routers). Overlapping ranges cannot be peered or routed without NAT. Keep a central registry (an IPAM tool or a simple spreadsheet).
- **Size Kubernetes subnets for pods, not nodes**: AWS VPC CNI gives every pod a VPC IP; a cluster of 100 nodes × 50 pods needs 5,000+ addresses plus headroom for rolling deploys. Running out of IPs blocks scaling.
- Leave room to add subnets later; resizing subnets in place is usually impossible.

!!! challenge "Checkpoint: subnet by hand"
    Split `10.20.0.0/16` into subnets for a VPC: four `/20` subnets for applications and four `/24` subnets for databases, with no overlap. Write each network address, broadcast address and usable host count. You are ready to continue if your answers match `ipcalc` (or Python's `ipaddress` module) and you can explain how many `/24`s fit in a `/20`.

## IPv6

IPv4's 4.3 billion addresses ran out (IANA's free pool in 2011; regional registries afterwards). IPv6 uses **128-bit** addresses:

```text
2001:0db8:0000:0000:0000:ff00:0042:8329
→ 2001:db8::ff00:42:8329       (leading zeros dropped; one run of zero groups becomes ::)
```

| Concept | IPv6 |
|---|---|
| Typical subnet | **/64** (18 quintillion addresses per subnet); hosts often self-configure (SLAAC) |
| Typical allocation to a site/VPC | /48 or /56 |
| Loopback | `::1` |
| Link-local | `fe80::/10` (every interface has one) |
| Unique local (private-like) | `fc00::/7` |
| Global unicast | `2000::/3` |
| No broadcast | Multicast and Neighbor Discovery instead |
| No NAT needed | Every device can have a globally routable address; firewalls provide protection |
| Header | Fixed 40 bytes; extension headers; no router fragmentation |

Practical notes:

- Clouds support dual-stack (IPv4 + IPv6) VPCs and IPv6-only subnets; **AWS charges for every public IPv4 address** since February 2024, which pushes designs toward IPv6 and fewer public IPv4s.
- Mobile networks are largely IPv6; significant shares of users reach Google over IPv6 (around half in recent years).
- URLs need brackets: `http://[2001:db8::1]:8080/`.
- Applications must not assume an address fits in a 32-bit integer or a `VARCHAR(15)`; use proper types (`inet` in PostgreSQL).
- Programs should bind to `::` with dual-stack sockets or both families, and use `getaddrinfo` / "Happy Eyeballs" connection logic (try IPv6 and IPv4 in parallel) as browsers and modern HTTP clients do.

## NAT

**Network Address Translation** rewrites addresses in packets as they pass through a router.

**Source NAT (SNAT / masquerading)**: many private hosts share one public IP for outbound connections. The NAT device records each mapping in a translation table:

```text
private 10.20.33.14:51544 → 52.4.11.20:443
   NAT rewrites source to  203.0.113.7:40001 → 52.4.11.20:443   (table: 40001 ↔ 10.20.33.14:51544)
reply 52.4.11.20:443 → 203.0.113.7:40001 → rewritten back → 10.20.33.14:51544
```

Consequences:

- **Inbound connections are impossible** without explicit port forwarding (DNAT) — which is why NAT is often (incorrectly) treated as a firewall.
- **Port exhaustion**: one public IP has ~64,000 ports per destination IP and port. A NAT gateway handling many connections to the **same** destination (one popular API, one S3 endpoint) can run out. AWS NAT Gateway supports 55,000 simultaneous connections per destination per public IP and reports `ErrorPortAllocation` when exhausted; fixes are more public IPs on the NAT gateway, connection reuse (keep-alive, pooling), or VPC endpoints that avoid NAT entirely for AWS services.
- **Idle timeouts**: NAT devices forget mappings after inactivity (AWS NAT Gateway: 350 seconds for TCP). A long-lived idle connection (database pool, gRPC stream) silently dies; the next request hangs until TCP retransmissions time out. Fix: TCP keepalives shorter than the NAT timeout (Chapter 3).
- **Cost**: cloud NAT gateways charge per GB processed — routing large S3 or container-image traffic through NAT is a classic surprise on cloud bills. Use gateway/interface VPC endpoints.
- Peer-to-peer applications (WebRTC, games, Tailscale) need **NAT traversal**: STUN to discover the public mapping, hole punching, and TURN relays when direct paths fail.

**Destination NAT (DNAT)**: rewrite the destination — port forwarding, Kubernetes Services implemented with iptables/IPVS (Chapter 6), load balancers.

Linux implements NAT through **conntrack** (connection tracking) in netfilter; its table size (`nf_conntrack_max`) is a real limit on busy NAT hosts and Kubernetes nodes (`nf_conntrack: table full, dropping packet` in `dmesg`) — Chapter 7.

## DHCP

Hosts usually get addresses automatically: **DHCP** clients broadcast a request; a server offers an address, gateway, DNS servers and lease time. In clouds, the provider's DHCP assigns the instance's private IP (fixed for the life of the network interface). Static configuration is used for infrastructure that must not change; reservations map MAC addresses to fixed IPs on physical networks.

## What comes next

Addresses identify hosts; routing decides how packets reach them across many networks. Chapter 2 covers routing tables, longest prefix match, and BGP, the protocol that connects the networks of the internet.

!!! summary "Chapter summary"
    - Layers encapsulate each other; MTU 1,500 leaves 1,460 bytes of TCP payload; MSS and PMTU black holes cause "large requests hang" bugs.
    - Ethernet delivers frames by MAC address to the next hop; switches learn MAC tables; VLANs isolate; ARP maps IPs to MACs on the local subnet; clouds virtualize all of this.
    - CIDR: /n has 2^(32−n) addresses; AWS reserves 5 per subnet. Plan non-overlapping ranges with room for pods and growth.
    - IPv6: 128-bit addresses, /64 subnets, no NAT required, dual-stack is common and public IPv4 now costs money.
    - NAT lets private hosts share public IPs, blocks inbound connections, and brings port exhaustion, idle timeouts and per-GB costs.

!!! exercise "Exercises"
    1. Split `10.50.0.0/16` into public, private and data subnets across 3 availability zones with private subnets large enough for 6,000 pods each. Verify with Python's `ipaddress`.
    2. Determine by hand whether `172.31.47.9` is in `172.31.32.0/20`, then check with `ipcalc`.
    3. Use `tcpdump -e` to see MAC addresses in frames to a host on your subnet and to an internet host; explain which MAC appears in each case.
    4. Create a WireGuard or Docker overlay network and measure the path MTU with `tracepath`; explain the value.
    5. Calculate how many concurrent connections to a single external API one NAT public IP can sustain, and how keep-alive changes the picture.

!!! quiz "Quiz"
    1. How many usable host addresses does a `/26` have, and why not 64? How many does AWS allow in a `/26` subnet?
    2. What does ARP do, and what happens when a host sends a packet to an address outside its subnet?
    3. Why can two VPCs both using `10.0.0.0/16` not be peered directly?
    4. Explain how NAT lets 50 devices at home share one public IPv4 address, and one thing it breaks.
    5. Why does IPv6 not need NAT for address shortage, and what replaces ARP?
