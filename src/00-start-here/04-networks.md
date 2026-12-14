# Networks: How Computers Talk

## Where we are

Chapter 3 showed that all data is bytes. Now those bytes must travel between machines that may be on different continents, over links that sometimes drop or reorder data. This chapter explains how the internet splits data into packets, addresses machines and programs, and makes delivery reliable. Chapters 5–7 build directly on it.

Ideas this chapter uses:

- **Bytes and bits**: network speeds are quoted in bits per second, file sizes in bytes (Chapter 3); 1 byte = 8 bits.
- **Latency**: the time for data to travel from sender to receiver; limited by the speed of light in fibre (about 200,000 km/s).
- **Program / process**: a running program on a machine (Chapter 2). Several programs on one machine can use the network at the same time, which is why ports exist.

## The problem

Your laptop in Delhi wants a web page from a server in Virginia, USA. There is no single wire between them. The data has to cross your Wi-Fi router, your internet provider, undersea cables, and dozens of other machines — and arrive complete, in order, and to the right program. How?

## First principle: agreed rules, in layers

Two computers can only talk if they follow the same rules. A set of rules for communication is called a **protocol**. Networking uses many protocols stacked in **layers**. Each layer solves one problem and relies on the layer below it.

What each layer adds when your browser sends `GET /orders` to `api.example.com`:

- The **application** layer produces the bytes of the HTTP request: `GET /orders HTTP/1.1`, headers, body.
- The **transport** layer (TCP) splits those bytes into numbered segments and labels them with a source port (e.g. 52814) and a destination port (443), so the receiving machine knows which program gets them, and so lost segments can be detected and resent.
- The **network** layer (IP) wraps each segment in a packet with source and destination IP addresses (e.g. 192.168.1.23 → 93.184.215.14). Routers read only this address to forward the packet hop by hop toward its destination.
- The **link/physical** layer wraps each packet in a frame for the local medium (Wi-Fi, Ethernet, fibre) with hardware (MAC) addresses for the next hop only, and turns it into radio waves, electrical signals or light.

### The TCP/IP model (the one that matters in practice)

| Layer | Job | Examples |
|---|---|---|
| **Application** | What the data means | HTTP, HTTPS, DNS, SMTP (email), SSH, WebSocket |
| **Transport** | Deliver data to the right program, reliably or quickly | TCP, UDP, QUIC |
| **Internet (Network)** | Move packets from one machine to another across networks | IP (IPv4, IPv6), ICMP (ping) |
| **Link** | Move bits across one physical hop | Ethernet, Wi-Fi, fiber |

You may also hear about the **OSI model** with 7 layers. In interviews, "Layer 4" means transport (TCP/UDP) and "Layer 7" means application (HTTP). A "Layer 4 load balancer" looks only at IPs and ports; a "Layer 7 load balancer" can read HTTP paths and headers.

## Packets

Data is not sent as one big piece. It is chopped into small **packets** (usually up to ~1500 bytes each). Each packet has a **header** (from address, to address, and other info) and a **payload** (a piece of your data).

Why packets? Because many people share the same cables. Small packets let everyone's data interleave fairly, and if one packet is lost, only that piece needs re-sending.

## IP addresses

Every device on a network needs an address. This is the **IP address**.

- **IPv4**: 32 bits, written as four numbers 0–255: `142.250.183.14`. Only about 4.3 billion addresses — not enough for every device on Earth.
- **IPv6**: 128 bits, written in hex: `2404:6800:4009:82b::200e`. Practically unlimited.

### Public vs private addresses

Some IPv4 ranges are reserved for **private** networks (homes, offices, cloud VPCs) and are not reachable from the internet:

```text
10.0.0.0    – 10.255.255.255     (10.0.0.0/8)
172.16.0.0  – 172.31.255.255     (172.16.0.0/12)
192.168.0.0 – 192.168.255.255    (192.168.0.0/16)
127.0.0.1   = "localhost" = this machine itself
```

Your laptop at home probably has an address like `192.168.1.23`. Your router has one **public** IP from your internet provider.

### NAT (Network Address Translation)

How do 10 devices in your home share one public IP? Your router does **NAT**: when your laptop sends a packet out, the router replaces the private source address with its public address and remembers the mapping. When the reply comes back, it forwards it to your laptop.

Consequence: devices behind NAT can make outgoing connections easily, but outsiders cannot start connections *to* them. This is why hosting a server at home needs **port forwarding** or a tunnel (Book 08).

### CIDR notation

`10.0.0.0/16` means "the first 16 bits are fixed, the rest can vary." That gives 2^(32−16) = 65,536 addresses (10.0.0.0 to 10.0.255.255). `/24` gives 256 addresses. You will use this constantly when designing cloud networks (AWS VPC subnets).

## Ports

An IP address gets a packet to the right **machine**. A **port** gets it to the right **program** on that machine. A port is a number from 0 to 65535.

| Port | Common use |
|---|---|
| 22 | SSH (remote login) |
| 53 | DNS |
| 80 | HTTP |
| 443 | HTTPS |
| 5432 | PostgreSQL |
| 3306 | MySQL |
| 6379 | Redis |
| 27017 | MongoDB |
| 3000, 5173, 8000, 8080 | common development servers |

A **socket** is the combination `IP:port` plus protocol. A TCP connection is uniquely identified by four values: source IP, source port, destination IP, destination port.

!!! tip "Ports below 1024"
    On Linux, only the root user can listen on ports below 1024. That is why apps listen on port 3000 or 8080, and a reverse proxy like Nginx (running with permission) listens on 80/443 and forwards traffic to them.

## Routing

The internet is a **network of networks**. Each big network (an internet provider, Google, AWS) is called an **Autonomous System (AS)**. **Routers** pass packets hop by hop toward their destination. Each router only decides the **next hop**, using its routing table. Between big networks, routes are shared using a protocol called **BGP**.

You can see the hops yourself:

```bash
traceroute google.com     # macOS/Linux
tracert google.com        # Windows
```

!!! challenge "Checkpoint: find your addresses"
    Find your computer's private IP address (`ipconfig` on Windows, `ipconfig getifaddr en0` on macOS, `ip addr` on Linux) and your public IP address (search "what is my IP" in a browser). Then run `ping -c 4 google.com` (or `ping google.com` on Windows) and note the average time. You are ready to continue if you can explain why the two IP addresses are different and what the ping time measures.

## TCP: reliable delivery

IP alone is **unreliable**: packets can be lost, duplicated, or arrive out of order. **TCP** (Transmission Control Protocol) builds a reliable, ordered stream of bytes on top of IP.

### How TCP gives reliability

1. **Connection setup: the three-way handshake.**

```text
Client                         Server
  |  ---- SYN (seq=100) ---->    |   "I want to talk. My numbers start at 100."
  |  <--- SYN-ACK (seq=300,      |   "OK. Mine start at 300. I got your 100."
  |        ack=101) ---------    |
  |  ---- ACK (ack=301) ---->    |   "Got yours."
  |   connection established     |
```

This costs **one full round trip** before any data is sent. On a 200 ms link, that is 200 ms of pure waiting. This is one reason why reusing connections (keep-alive) and putting servers closer to users (CDNs) matter so much.

2. **Sequence numbers.** Every byte is numbered, so the receiver can put packets back in order and detect gaps.
3. **Acknowledgements (ACKs).** The receiver confirms what it got. If the sender gets no ACK within a timeout, it **retransmits**.
4. **Flow control.** The receiver says how much buffer space it has (the "window"), so a fast sender does not overwhelm a slow receiver.
5. **Congestion control.** TCP starts slowly (**slow start**) and speeds up until it detects loss, then backs off, so it does not overload the network. This is why a brand-new connection is slower than a "warm" one.
6. **Connection close.** FIN/ACK exchange.

### UDP: fast, no promises

**UDP** (User Datagram Protocol) just sends packets. No handshake, no ordering, no retransmission.

Used when speed matters more than perfection: video calls, online games, live streaming, DNS lookups. If a video frame is lost, it is better to skip it than to wait.

### QUIC and HTTP/3

**QUIC** is a newer transport protocol built on top of UDP (created by Google, now a standard). It does reliability itself, combines the connection handshake with the encryption handshake (faster start), and avoids **head-of-line blocking** (one lost packet in TCP stalls everything behind it; QUIC keeps independent streams). HTTP/3 runs on QUIC. Most big sites support it in 2026.

| | TCP | UDP | QUIC |
|---|---|---|---|
| Reliable | Yes | No | Yes |
| Ordered | Yes (one stream) | No | Yes (per stream) |
| Setup cost | 1 RTT (+TLS) | 0 | 1 RTT incl. TLS (0-RTT on resume) |
| Used by | HTTP/1.1, HTTP/2, databases, SSH | DNS, games, video calls | HTTP/3 |

(RTT = round-trip time: the time for a message to go and the reply to come back.)

## Bandwidth vs latency

These are different, and confusing them causes bad decisions.

- **Bandwidth** = how many bits per second a link can carry. Example: 100 Mbps.
- **Latency** = how long one piece of data takes to travel from sender to receiver. Example: 40 ms.

!!! simple "In simple words"
    A worked example: a 20 KB file over a 100 Mbps link takes 20,000 × 8 / 100,000,000 = 1.6 ms to transmit, but if the server is 40 ms away, the request still takes at least 80 ms (one round trip) plus the TCP and TLS handshakes. Doubling bandwidth saves 0.8 ms; halving the distance saves 40 ms. For web pages, which load many small files, **latency usually matters more than bandwidth**.

The speed of light in fiber is about 200,000 km/s. Delhi to Virginia is about 12,000 km, so one way takes at least 60 ms, a round trip at least 120 ms — and that is the physics limit. You cannot optimize past physics; you can only move the server closer (CDN, edge, multi-region).

## Firewalls

A **firewall** allows or blocks traffic based on rules (source IP, destination port, protocol). For example: "allow port 443 from anywhere; allow port 22 only from my office IP; block everything else." In AWS these are called **Security Groups** (Book 08/09).

## Useful network commands

```bash
ping google.com                 # is it reachable? what is the round-trip time?
traceroute google.com           # which hops does it pass through?
curl -v https://example.com     # make an HTTP request and see details
nslookup example.com            # DNS lookup
dig example.com                 # detailed DNS lookup
ifconfig  or  ip addr           # your machine's IP addresses
lsof -i :3000                   # which program is using port 3000? (macOS/Linux)
ss -tulpn                       # listening ports (Linux)
nc -zv example.com 443          # can I open a TCP connection to this port?
```

## Summary

## What comes next

You now know how packets find a machine by IP address and a program by port, and how TCP makes delivery reliable. But people do not type IP addresses; they type names like `example.com`. Chapter 5 explains DNS, the system that turns names into addresses.

!!! summary "Chapter summary"
    - Networking is layered: application (HTTP) → transport (TCP/UDP/QUIC) → internet (IP) → link (Wi-Fi/Ethernet).
    - Data travels as packets. IP addresses find machines; ports find programs.
    - Private IPs (10.x, 172.16–31.x, 192.168.x) live behind NAT.
    - TCP is reliable and ordered but needs a handshake (1 RTT). UDP is fast with no guarantees. QUIC is modern reliable-over-UDP used by HTTP/3.
    - Latency ≠ bandwidth. Latency is limited by physics; move servers closer.
    - Firewalls/security groups decide which traffic is allowed.

!!! exercise "Exercises"
    1. Run `ping` to a nearby site and a far-away one (e.g., a site hosted in another continent). Compare times.
    2. Run `traceroute` to google.com. How many hops?
    3. How many addresses does `10.0.1.0/24` contain? What about `/28`?
    4. Start any dev server on port 3000, then use `lsof -i :3000` to find its PID.
    5. Explain to a friend why a bigger internet plan does not always make websites load faster.

!!! quiz "Quiz"
    1. A server in Virginia is about 12,000 km from a user in Delhi. Light in fibre travels about 200,000 km/s. What is the minimum round-trip time? If loading a page needs 4 round trips before the first byte arrives (DNS, TCP, TLS, request), what is the minimum time to first byte?
    2. Your laptop's IP is `192.168.1.20`. Can a server on the internet open a connection directly to it? Explain what NAT does.
    3. Two programs on the same machine both try to listen on TCP port 8080. What happens to the second one, and why?
    4. For a live video call, TCP or UDP? Explain what TCP would do with a lost packet and why that is bad here.
    5. One TCP packet is lost while an HTTP/2 connection carries three different files. What happens to the other two files, and how does QUIC change this?
