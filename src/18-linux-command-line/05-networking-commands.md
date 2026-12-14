# Networking from the Command Line

## Where we are

Chapter 4 administered the machine. This chapter covers diagnosing its network connections, testing one layer at a time from the bottom up: interfaces and addresses (`ip`), reachability and paths (`ping`, `mtr`), DNS (`dig`), ports and connections (`ss`), HTTP (`curl`), TLS (`openssl`), packet capture (`tcpdump`) and firewalls. Book 19 explains the protocols these tools test.

Ideas this chapter uses:

- **IP address, port and route**: where a packet goes and which program receives it (Book 00, Chapter 4).
- **DNS resolution**: turning a name into an address (Book 00, Chapter 5).
- **TLS handshake**: setting up encryption and verifying the server's certificate (Book 00, Chapter 6).

## The problem

"The service can't reach the database." Is it DNS? A firewall? The wrong IP? A full connection backlog? An expired certificate? A proxy? MTU? Each has a different fix, and guessing wastes hours. A dozen commands, used in the right order, answer the question in minutes. Book 19 explains the protocols; this chapter is the toolkit.

## First principle: test each layer from the bottom up — interface, address, route, name, port, protocol, application

```text
1. Is the interface up and addressed?          ip addr, ip link
2. Is there a route to the destination?         ip route get, ping, mtr
3. Does the name resolve correctly?             dig, getent hosts
4. Is the port reachable (TCP handshake)?       nc -zv, curl -v, ss
5. Does TLS succeed?                             openssl s_client, curl -v
6. Does the application respond correctly?      curl with headers, timing
7. What is actually on the wire?                 tcpdump
```

## Interfaces and addresses: ip

The `ip` command (iproute2) replaces old `ifconfig`, `route` and `netstat`:

```text
$ ip -br addr
lo               UNKNOWN        127.0.0.1/8 ::1/128
ens5             UP             10.0.3.17/24 fe80::8ff:ab12:cd34:ef56/64
docker0          DOWN           172.17.0.1/16

$ ip route
default via 10.0.3.1 dev ens5 proto dhcp src 10.0.3.17 metric 100
10.0.3.0/24 dev ens5 proto kernel scope link src 10.0.3.17
172.17.0.0/16 dev docker0 proto kernel scope link src 172.17.0.1 linkdown

$ ip route get 10.0.8.45
10.0.8.45 via 10.0.3.1 dev ens5 src 10.0.3.17 uid 1000
```

`ip route get` shows exactly which route, gateway, interface and source address the kernel will use for a destination — the first command to run when traffic goes the wrong way (VPNs, multiple interfaces, Docker networks overlapping with company ranges).

```bash
ip neigh                         # ARP/neighbour table (MAC addresses on the local network)
ip -s link show ens5             # packet, error and drop counters
ip link set ens5 mtu 9001        # jumbo frames (AWS VPC supports 9001)
```

## Reachability and paths

```bash
ping -c 4 10.0.8.45              # ICMP echo; many cloud firewalls block ICMP, so failure is not proof
mtr -rwc 100 api.example.com     # traceroute + ping per hop; finds where loss/latency starts
traceroute -T -p 443 api.example.com   # TCP-based traceroute (passes firewalls that drop ICMP/UDP)
tracepath api.example.com        # also discovers path MTU
```

Reading `mtr`: loss that appears at one hop and **continues to the destination** is real; loss only at an intermediate hop is usually that router de-prioritizing ICMP replies and can be ignored.

## DNS: dig and friends

```text
$ dig api.example.com +noall +answer
api.example.com.   60  IN  CNAME  api-lb-123.us-east-1.elb.amazonaws.com.
api-lb-123.us-east-1.elb.amazonaws.com. 60 IN A 52.4.11.20
api-lb-123.us-east-1.elb.amazonaws.com. 60 IN A 34.199.8.77
```

```bash
dig @8.8.8.8 api.example.com             # ask a specific resolver (compare with your default)
dig +trace api.example.com               # follow delegation from the root servers
dig example.com MX / TXT / NS / AAAA     # other record types
dig -x 52.4.11.20                        # reverse lookup
getent hosts api.example.com             # resolve the way applications do (includes /etc/hosts, nsswitch)
resolvectl status                        # which DNS servers systemd-resolved uses per interface
cat /etc/resolv.conf                     # resolver config (in containers and Kubernetes pods too)
```

`dig` bypasses `/etc/hosts` and the system's name service switch; `getent` does not. When they disagree, an `/etc/hosts` entry or `nsswitch.conf` is involved.

In Kubernetes, pods resolve through CoreDNS with `ndots:5` in `/etc/resolv.conf`, so a name like `api.example.com` (fewer than 5 dots) is first tried with each search domain appended — several extra queries per lookup. Use fully qualified names with a trailing dot (`api.example.com.`) for external hosts in latency-sensitive code, or tune `ndots`.

## Ports and connections: ss

`ss` shows sockets (replacing `netstat`):

```text
$ ss -ltnp                                # listening TCP sockets with processes
State   Recv-Q  Send-Q   Local Address:Port   Peer Address:Port  Process
LISTEN  0       4096           0.0.0.0:22          0.0.0.0:*     users:(("sshd",pid=812,fd=3))
LISTEN  0       511          127.0.0.1:8080        0.0.0.0:*     users:(("node",pid=4211,fd=18))
LISTEN  129     128            0.0.0.0:5432        0.0.0.0:*     users:(("postgres",pid=990,fd=6))
```

Reading this:

- `node` listens on **127.0.0.1:8080** — only reachable from the same machine. "Connection refused" from other hosts or from a Docker container is explained: it must bind `0.0.0.0` (or the right interface). This is the most common "works locally, not in Docker" bug.
- For **listening** sockets, `Recv-Q` is the current accept queue length and `Send-Q` its maximum (the backlog). PostgreSQL shows `129` of `128`: the accept queue is **full**, so new connections are being dropped or delayed — the application is not calling `accept()` fast enough. Raise the backlog (`listen(fd, backlog)` and `net.core.somaxconn`) and fix the slow acceptor.

```bash
ss -tanp state established '( dport = :5432 )'   # established connections to PostgreSQL
ss -s                                            # summary: totals per state
ss -tan state time-wait | wc -l                  # TIME_WAIT count (Book 19)
ss -ti dst 10.0.8.45                             # TCP internals: rtt, cwnd, retransmits per connection
```

`lsof -i :8080` and `fuser 8080/tcp` also show which process holds a port.

### Testing a TCP port

```bash
nc -zv db.internal 5432          # succeeded / Connection refused / timed out
timeout 3 bash -c '</dev/tcp/db.internal/5432' && echo open   # when nc is not installed
```

The failure mode tells you a lot:

| Result | Meaning |
|---|---|
| Connected | Network path and listener are fine; problem is higher up |
| **Connection refused** (immediate) | Host reachable, nothing listening on that port/address (or a firewall actively rejecting) |
| **Timed out** (after seconds) | Packets dropped: security group, firewall, NACL, wrong route, host down |
| No route to host | Routing problem or ICMP unreachable from a firewall |
| Name resolution failure | DNS problem — go back to `dig` |

## HTTP: curl as a diagnostic tool

```bash
curl -v https://api.example.com/health                 # full request/response headers and TLS info
curl -sS -o /dev/null -w '%{http_code}\n' URL          # just the status code
curl -I URL                                            # HEAD request, headers only
curl -H 'Authorization: Bearer TOKEN' -H 'Content-Type: application/json' \
     -d '{"sku":"A1","qty":2}' https://api.example.com/orders      # POST JSON
curl --resolve api.example.com:443:10.0.3.50 https://api.example.com/   # force an IP, keep SNI/Host
curl -x http://proxy:3128 URL                          # through a proxy
curl --http2 / --http3 URL                             # protocol version
curl -L --max-redirs 5 URL                             # follow redirects
curl --retry 3 --retry-all-errors --max-time 10 URL    # resilience in scripts
```

Timing breakdown — the fastest way to see where latency goes:

```bash
curl -sS -o /dev/null -w @- https://api.example.com/health <<'EOF'
   dns:  %{time_namelookup}s
   tcp:  %{time_connect}s
   tls:  %{time_appconnect}s
  ttfb:  %{time_starttransfer}s
 total:  %{time_total}s
EOF
```

```text
   dns:  0.004s
   tcp:  0.071s
   tls:  0.152s
  ttfb:  0.910s
 total:  0.912s
```

The values are cumulative from the start of the request. Here the network and TLS are fine (~150 ms); the server took ~760 ms to produce the first byte — an application problem, not a network one. `--resolve` lets you test a specific backend behind a load balancer while keeping the correct hostname for TLS.

## TLS: openssl

```bash
openssl s_client -connect api.example.com:443 -servername api.example.com </dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName
```

```text
subject=CN = api.example.com
issuer=C = US, O = Let's Encrypt, CN = R11
notBefore=Nov  1 00:12:03 2026 GMT
notAfter=Jan 30 00:12:02 2027 GMT
X509v3 Subject Alternative Name:
    DNS:api.example.com, DNS:www.api.example.com
```

```bash
openssl s_client -connect host:443 -servername host -showcerts    # full chain the server sends
openssl s_client -connect host:443 -tls1_2                         # test protocol support
openssl x509 -in cert.pem -noout -text                             # inspect a certificate file
openssl verify -CAfile chain.pem cert.pem                          # verify a chain
```

Common TLS failures: expired certificate (`notAfter`), name mismatch (hostname not in SAN), **missing intermediate certificate** (works in browsers that cache intermediates, fails in `curl`, Java and mobile apps), client too old for the server's TLS version, and corporate proxies that intercept TLS with their own CA (add it to the trust store). `-servername` matters: without SNI, the server may present a default certificate.

!!! challenge "Checkpoint: break down a request"
    Use `curl -w` with `time_namelookup`, `time_connect`, `time_appconnect`, `time_starttransfer` and `time_total` on three websites. You are ready to continue if you can state, for each, how long DNS, TCP connect, TLS and server processing took, and explain which is largest.

## Packet capture: tcpdump

When everything else is inconclusive, look at the packets:

```bash
sudo tcpdump -i any -nn 'host 10.0.8.45 and port 5432'          # all traffic with the DB
sudo tcpdump -i ens5 -nn 'tcp[tcpflags] & (tcp-syn|tcp-rst) != 0' # only SYN and RST packets
sudo tcpdump -i any -nn -A 'port 80 and host api.internal'       # print payloads as ASCII (plain HTTP)
sudo tcpdump -i any -w capture.pcap 'port 443'                   # save for Wireshark
sudo tcpdump -i any -nn -c 50 'udp port 53'                      # DNS queries and answers
```

Reading a failed handshake:

```text
10:42:01.120 IP 10.0.3.17.51544 > 10.0.8.45.5432: Flags [S], seq 3913…, win 62727, options [mss 8961,…]
10:42:02.141 IP 10.0.3.17.51544 > 10.0.8.45.5432: Flags [S], seq 3913…   ← SYN retransmitted after 1 s
10:42:04.189 IP 10.0.3.17.51544 > 10.0.8.45.5432: Flags [S], seq 3913…   ← again after 2 s: no reply at all
```

SYNs with no reply = packets dropped (security group, firewall). An immediate `Flags [R.]` reply = nothing listening or an active reject. A completed handshake followed by long silence = an application issue. Open the `.pcap` in **Wireshark** for protocol decoding, TCP stream graphs, and retransmission analysis. In Kubernetes, capture inside a pod's network namespace with `nsenter` (Book 17) or `kubectl debug` with a tools image.

## Firewalls

```bash
sudo nft list ruleset                       # nftables (modern)
sudo iptables -L -n -v --line-numbers       # iptables (legacy, still common)
sudo iptables -t nat -L -n -v               # NAT rules (Docker, Kubernetes kube-proxy)
sudo ufw status verbose                     # Ubuntu's simple frontend
sudo firewall-cmd --list-all                # RHEL's firewalld
```

On cloud servers, host firewalls are only one layer; **security groups and network ACLs** often block traffic first (Book 08, Chapter 5). Docker inserts its own iptables rules that can bypass `ufw` rules for published ports — a well-known surprise.

## Bandwidth and throughput

```bash
iperf3 -s                                   # on the server
iperf3 -c server -P 4 -t 30                 # client: 4 parallel streams for 30 s
iperf3 -c server -u -b 1G                   # UDP at 1 Gbit/s, shows loss and jitter
nload / iftop / bmon                        # live per-interface bandwidth
sar -n DEV 1                                # interface throughput history (sysstat)
```

## A troubleshooting walk-through

"Orders service cannot connect to `payments.internal:8443` since the deploy."

```bash
getent hosts payments.internal        # 1. resolves to 10.0.9.20 — DNS fine
ip route get 10.0.9.20                # 2. via 10.0.3.1 on ens5 — routing fine
nc -zv payments.internal 8443         # 3. "Connection timed out" — packets are dropped
sudo tcpdump -nn host 10.0.9.20 -c 5  # 4. SYNs leave, nothing comes back
# 5. Check the cloud security group of payments: it allows 8443 only from the OLD orders subnet.
#    The deploy moved orders to a new subnet. Update the rule → connection succeeds.
curl -v https://payments.internal:8443/health   # 6. confirm TLS and app respond
```

Six commands, each eliminating one layer.

## What comes next

Networks move data; disks keep it. Chapter 6 covers storage administration: partitions, file systems, growing disks online, LVM, RAID, encryption and backups.

!!! summary "Chapter summary"
    - Debug bottom-up: interface, route, DNS, TCP port, TLS, application, then packets.
    - `ip addr/route/route get/neigh/-s link` for interfaces and routing; `mtr` and TCP traceroute for paths.
    - `dig` (with `@server`, `+trace`) and `getent hosts` for DNS; know Kubernetes `ndots`.
    - `ss -ltnp` reveals bind addresses and full accept queues; `nc -zv` distinguishes refused from timed out.
    - `curl -v`, `-w` timing, `--resolve` and `-x` diagnose HTTP; `openssl s_client` diagnoses certificates and chains.
    - `tcpdump` (and Wireshark) is the ground truth; check host firewalls and cloud security groups.

!!! exercise "Exercises"
    1. Run a server bound to `127.0.0.1` inside a Docker container and try to reach it from the host. Diagnose with `ss` inside the container, then fix the bind address.
    2. Use the `curl -w` timing template against five public websites; explain which part dominates for each.
    3. Capture a full HTTP (not HTTPS) request and response with `tcpdump -A`, and identify the TCP handshake, data and teardown.
    4. Find a website with an incomplete certificate chain (or create one locally) and show how `curl` and a browser behave differently.
    5. Use `dig +trace` to follow the resolution of a domain from the root servers and explain each step.

!!! quiz "Quiz"
    1. `curl https://api.example.com` hangs. Describe your layer-by-layer checks.
    2. What does `ss -tlnp` show, and how do you find which process is listening on port 8080?
    3. `dig` returns the correct IP but the application connects to an old one. What could cause this?
    4. How do you check a server's certificate chain and expiry date with `openssl`?
    5. Write a `tcpdump` command to capture traffic to port 443 on host 10.0.0.5 into a file.
