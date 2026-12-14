# Kubernetes Networking and Storage

## The problem

Requests between two services time out intermittently. DNS lookups inside pods take 5 seconds. A Service works from one namespace but not another. A database pod cannot start because its volume is attached to a node in a different zone. Kubernetes networking and storage are built from layers of Linux networking and cloud integrations. Debugging them requires knowing exactly which layer does what.

## First principle: every pod gets its own IP on a flat network, Services are stable virtual addresses implemented by per-node packet rewriting, and storage is attached to pods through a standard interface whose physical constraints (zones, access modes) still apply

## The network model

Kubernetes requires that:

1. every pod has a unique IP address;
2. pods can reach all other pods without NAT, across nodes;
3. agents on a node can reach all pods on that node.

How this is implemented is left to **CNI plugins** (Container Network Interface):

| Plugin | Approach |
|---|---|
| AWS VPC CNI | Pods get real VPC IP addresses from ENIs attached to nodes; native VPC routing; IP address exhaustion is a planning concern (prefix delegation helps) |
| Azure CNI, GKE VPC-native | Similar cloud-native addressing (alias IP ranges) |
| **Cilium** | eBPF dataplane: routing, Services, network policies and observability in the kernel without iptables; widely adopted (default in GKE Dataplane V2) |
| Calico | BGP routing or overlay; mature network policy; eBPF mode available |
| Flannel | Simple VXLAN overlay |

Inside a node, each pod has its own network namespace connected by a **veth pair** to the host (Book 17, Chapter 8, and Book 19, Chapter 7). Traffic between nodes is either routed natively, as with VPC routes or BGP, or encapsulated in an **overlay** such as VXLAN or Geneve. Encapsulation adds headers, so the pod MTU must be smaller than the node MTU. A mismatch shows up as connections that hang on large responses while small requests work. That symptom points to MTU or fragmentation problems.

## Services

A **Service** gives a stable virtual IP (ClusterIP) and a DNS name to a changing set of pods selected by labels. The EndpointSlice controller tracks the IPs of Ready pods. Every node then implements the virtual IP:

- **kube-proxy in iptables mode**: NAT rules (`KUBE-SERVICES` → `KUBE-SVC-…` → `KUBE-SEP-…`) choose a random backend for each **new connection**, using statistical probabilities, and DNAT to the pod IP. Rule evaluation is linear, which becomes slow with tens of thousands of Services.
- **kube-proxy in IPVS mode**: kernel load balancing with hash tables, which scales better and offers more balancing algorithms. In nftables mode (GA in 1.33), a modern replacement for iptables.
- **Cilium eBPF**: translates Service addresses at socket connect time or in the packet path, with no iptables or conntrack overhead for many paths.

```bash
# see how a Service is implemented on a node (iptables mode)
sudo iptables -t nat -L KUBE-SERVICES -n | grep my-api
sudo iptables -t nat -L KUBE-SVC-XXXXXXXXXXXXXXXX -n     # one rule per endpoint with probability
```

Service types:

| Type | Exposure |
|---|---|
| ClusterIP | Inside the cluster only (default) |
| NodePort | A port (30000–32767) on every node forwards to the Service |
| LoadBalancer | Cloud controller provisions an external L4 load balancer (NLB, Azure LB, GCP LB) |
| Headless (`clusterIP: None`) | DNS returns pod IPs directly; used by StatefulSets and client-side load balancing |
| ExternalName | DNS CNAME to an external name |

**Load-balancing caveat for long-lived connections**: kube-proxy balances **connections**, not requests. HTTP/2 and gRPC clients keep one connection open and send every request over it, so all of a client's traffic goes to one pod, even after new pods are added. Fixes:

- client-side load balancing over headless Service DNS (gRPC's `round_robin` policy, with periodic re-resolution);
- an L7 proxy or service mesh that balances requests;
- server-side maximum connection age (`MaxConnectionAge` in gRPC) to force periodic reconnection.

`externalTrafficPolicy: Local` on LoadBalancer and NodePort Services preserves the client source IP and avoids an extra hop. The load balancer must then send traffic only to nodes that run ready pods, and traffic can become uneven.

## DNS in the cluster

**CoreDNS** serves records such as `my-api.payments.svc.cluster.local`. A pod's `/etc/resolv.conf` contains search domains and `ndots:5`:

```text
search payments.svc.cluster.local svc.cluster.local cluster.local ec2.internal
options ndots:5
```

With `ndots:5`, a name with fewer than 5 dots, such as `api.stripe.com`, is first tried with each search domain appended: `api.stripe.com.payments.svc.cluster.local`, and so on. Each lookup has A and AAAA variants, so one external hostname can cause **8 or more DNS queries**, most returning NXDOMAIN. Under load this overwhelms CoreDNS, and the known race in conntrack when A and AAAA queries share a UDP socket has caused the infamous 5-second DNS timeouts. Mitigations:

- use fully qualified names with a trailing dot (`api.stripe.com.`) in configuration;
- set `dnsConfig: { options: [{ name: ndots, value: "2" }] }` on pods that call external services;
- run **NodeLocal DNSCache**, a caching DNS agent on every node;
- scale CoreDNS with the cluster, and monitor its latency and errors.

## Ingress and the Gateway API

North–south HTTP traffic enters through:

- **Ingress**: an older, limited API, with controllers such as ingress-nginx (in maintenance mode; its retirement was announced for 2026), the AWS Load Balancer Controller, Traefik and HAProxy;
- **Gateway API**: the successor, GA since 2023, with role-oriented resources. Infrastructure teams own `GatewayClass` and `Gateway`, and application teams own `HTTPRoute` and `GRPCRoute`. It supports header matching, traffic splitting, cross-namespace routing and TLS configuration in a portable way. Implementations include Envoy Gateway, Istio, Cilium, NGINX Gateway Fabric, Kong, and the cloud providers' gateways.

```yaml
apiVersion: gateway.networking.k8s.io/v1
kind: HTTPRoute
metadata: { name: checkout, namespace: shop }
spec:
  parentRefs: [{ name: public-gateway, namespace: infra }]
  hostnames: ["shop.example.com"]
  rules:
    - matches: [{ path: { type: PathPrefix, value: /api/checkout } }]
      backendRefs:
        - { name: checkout-v1, port: 8080, weight: 90 }
        - { name: checkout-v2, port: 8080, weight: 10 }     # canary 10%
```

## Network policies

By default, every pod can talk to every other pod. **NetworkPolicies**, which the CNI enforces (Calico, Cilium and cloud CNIs with policy support), restrict traffic by labels, namespaces and ports. Start with default-deny for each namespace and then allow what is needed. This limits lateral movement after a compromise (Book 09).

```yaml
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: default-deny, namespace: payments }
spec: { podSelector: {}, policyTypes: [Ingress, Egress] }
---
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata: { name: api-allow, namespace: payments }
spec:
  podSelector: { matchLabels: { app: payments-api } }
  policyTypes: [Ingress, Egress]
  ingress:
    - from: [{ namespaceSelector: { matchLabels: { kubernetes.io/metadata.name: shop } }, podSelector: { matchLabels: { app: checkout } } }]
      ports: [{ port: 8080 }]
  egress:
    - to: [{ podSelector: { matchLabels: { app: payments-db } } }]
      ports: [{ port: 5432 }]
    - to: [{ namespaceSelector: {}, podSelector: { matchLabels: { k8s-app: kube-dns } } }]
      ports: [{ port: 53, protocol: UDP }, { port: 53, protocol: TCP }]      # don't forget DNS
```

Cilium and Calico add L7 policies (allowing specific HTTP paths), DNS-based egress rules (`toFQDNs: api.stripe.com`) and cluster-wide policies.

## Service meshes

A **service mesh** adds a proxy layer that handles service-to-service traffic. It is implemented as Envoy sidecars (classic Istio, Linkerd's Rust proxy), as per-node proxies with an optional L7 layer (Istio's **ambient mode**), or in eBPF (Cilium). It provides:

- **mutual TLS** with automatic certificate rotation and workload identity (SPIFFE), which supports zero-trust networking;
- L7 load balancing per request (fixing the gRPC problem), retries, timeouts and circuit breaking;
- traffic shifting for canaries;
- uniform metrics and traces for every service.

The costs are added latency (typically sub-millisecond to a few milliseconds per hop), resource overhead for sidecars, operational complexity, and confusing failures when misconfigured. Adopt a mesh when mTLS everywhere, consistent traffic policy or observability across many services justify it. Many organizations get most of the value from libraries and the Gateway API alone.

## Debugging network problems

```bash
kubectl get svc,endpointslices -n shop -l app=checkout          # are there Ready endpoints?
kubectl run -it --rm netshoot --image=nicolaka/netshoot -- bash # debugging toolbox pod
  dig checkout.shop.svc.cluster.local                           # DNS resolution
  curl -v http://checkout.shop:8080/healthz                     # Service path
  curl -v http://10.42.3.17:8080/healthz                        # direct pod IP (bypasses Service)
  mtr / tcpdump -i any port 8080                                # path and packets
kubectl debug -it pod/checkout-7d9f --image=nicolaka/netshoot --target=app   # ephemeral container in the pod's namespaces
cilium hubble observe --namespace shop --verdict DROPPED        # policy drops (Cilium)
```

Work layer by layer, from the outside in:

1. DNS.
2. Service to endpoints: are the pods Ready, and do the selectors match?
3. Network policy.
4. Pod to pod across nodes: CNI routes, security groups, MTU.
5. The application itself: is it listening on `0.0.0.0`, not on `127.0.0.1`?

## Storage

### Volumes, PersistentVolumes and claims

- **Ephemeral volumes**: `emptyDir` (scratch space that lives with the pod, optionally in memory), ConfigMap and Secret projections, and projected service-account tokens.
- **PersistentVolumeClaim** (PVC): a request for storage of a size, **access mode** and **StorageClass**. A provisioner (a CSI driver) dynamically creates a **PersistentVolume** (PV), for example an EBS volume, a GCE Persistent Disk, Azure Disk, or a Ceph RBD image.

| Access mode | Meaning | Typical backing |
|---|---|---|
| ReadWriteOnce (RWO) | Mounted read-write by one node | Block volumes (EBS, PD) |
| ReadWriteOncePod | One pod only | Block volumes, strict single-writer |
| ReadOnlyMany (ROX) | Many nodes read-only | Shared file systems, snapshots |
| ReadWriteMany (RWX) | Many nodes read-write | NFS, EFS, Azure Files, CephFS |

```yaml
apiVersion: storage.k8s.io/v1
kind: StorageClass
metadata: { name: gp3-encrypted }
provisioner: ebs.csi.aws.com
parameters: { type: gp3, iops: "6000", throughput: "250", encrypted: "true" }
volumeBindingMode: WaitForFirstConsumer     # create the volume in the zone where the pod is scheduled
allowVolumeExpansion: true
reclaimPolicy: Retain                       # keep the disk if the PVC is deleted (safer for databases)
```

### Zones and storage topology

Block volumes are **zonal**. An EBS volume in `ap-south-1a` can attach only to nodes in `ap-south-1a`. Consequences:

- `volumeBindingMode: WaitForFirstConsumer` delays volume creation until the pod is scheduled, so the volume is created in the pod's zone. With `Immediate`, a volume can be created in a zone with no capacity, and the pod stays Pending forever.
- A StatefulSet pod whose volume is in zone A **cannot move** to zone B when zone A fails. Zone resilience for stateful systems must come from **application-level replication** across zones, with a replica per zone and its own volume, as in database replication (Book 21) or Kafka rack awareness. It cannot come from moving disks.
- Attach and detach operations take time, typically tens of seconds to minutes, which slows failover of stateful pods.

### StatefulSets

StatefulSets give pods stable names (`db-0`, `db-1`), stable network identities through a headless Service (`db-0.db.shop.svc`), and per-pod PVCs from `volumeClaimTemplates` that persist across rescheduling. Pods are created, updated and deleted in order (configurable). They are the basis for running databases, Kafka, ZooKeeper and Elasticsearch on Kubernetes, usually through **operators** that handle bootstrapping, failover, backup and upgrades (Chapter 1). Whether to run databases on Kubernetes at all is covered in Book 08. The answer depends on team expertise and operator maturity, and managed databases remain the simpler choice for most teams.

### Snapshots and backups

CSI **VolumeSnapshots** take point-in-time copies of volumes, but crash-consistent snapshots of a running database may need application coordination. **Velero** backs up Kubernetes objects and volumes for cluster migration and disaster recovery. For databases, prefer the database's own backups with point-in-time recovery (Book 21, Chapter 6) over volume snapshots, and test restores.

!!! summary "Chapter summary"
    - Pods get unique, routable IPs via CNI plugins (VPC-native, Cilium eBPF, Calico, overlays); overlays require MTU care.
    - Services are virtual IPs implemented per node by kube-proxy (iptables, IPVS, nftables) or eBPF; they balance connections, so HTTP/2 and gRPC need client-side or L7 balancing.
    - Cluster DNS with `ndots:5` multiplies queries for external names; use FQDNs, lower ndots and NodeLocal DNSCache.
    - Gateway API supersedes Ingress with role-oriented, portable routing; NetworkPolicies (default deny, allow DNS) restrict lateral movement; meshes add mTLS, L7 policy and telemetry at a cost.
    - Debug network issues layer by layer with netshoot, ephemeral containers, endpoints and policy-drop observation.
    - Storage uses PVCs, StorageClasses and CSI drivers with access modes; block volumes are zonal (WaitForFirstConsumer; zone resilience via application replication); StatefulSets give stable identity and storage, usually via operators; back up with database tools and Velero, and test restores.

!!! exercise "Exercises"
    1. In a kind cluster with Cilium (or kube-proxy iptables), trace how a ClusterIP Service is implemented on a node.
    2. Measure the number of DNS queries a pod makes for an external hostname with `ndots:5` versus `ndots:2` using CoreDNS query logs.
    3. Demonstrate gRPC load imbalance across three pods behind a ClusterIP Service, then fix it with headless DNS and round-robin.
    4. Apply default-deny NetworkPolicies to a namespace and add the minimum allow rules for an app with a database and external API.
    5. Create a StatefulSet with `volumeClaimTemplates` in a multi-zone cluster and observe what happens to a pod and its volume when its zone's nodes are cordoned.
