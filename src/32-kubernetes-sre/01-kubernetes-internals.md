# Kubernetes Internals: API Server, etcd, Controllers, Scheduler and Kubelet

## The problem

Book 08 showed how to deploy an application to Kubernetes. Production clusters fail in ways that the YAML does not explain:

- Pods stay `Pending` for minutes.
- A Deployment rollout hangs at 3 of 10 replicas.
- The API server slows down because a controller lists every object every second.
- etcd runs out of space and the cluster becomes read-only.
- A node becomes `NotReady` and its pods take five minutes to move.

Diagnosing these requires knowing the components inside Kubernetes and how they cooperate.

## First principle: Kubernetes is a database of desired state (etcd behind the API server) plus many independent control loops that watch that state and act to make reality match it — nothing talks to anything else directly; everything goes through the API

## Architecture

```text
                     ┌──────────────────── control plane ────────────────────┐
kubectl / CI / ───►  │  kube-apiserver  ◄──►  etcd (Raft cluster of 3 or 5)   │
controllers          │      ▲    ▲    ▲                                        │
                     │      │    │    └── kube-scheduler                      │
                     │      │    └─────── kube-controller-manager             │
                     │      └──────────── cloud-controller-manager            │
                     └──────┼──────────────────────────────────────────────────┘
                            │ watch / update (HTTPS)
          ┌─────────────────┼──────────────────────┐
          ▼                 ▼                      ▼
     node: kubelet ── container runtime (containerd/CRI-O) ── pods
           kube-proxy or eBPF dataplane (Cilium) · CNI plugin · CSI node plugin
```

### The API server

`kube-apiserver` is the only component that talks to etcd. Every request goes through a fixed pipeline:

1. **Authentication**: client certificates, bearer tokens, OIDC (cloud IAM integrations), service-account tokens.
2. **Authorization**: RBAC rules (Chapter 3).
3. **Admission control**:
   - **mutating admission** changes objects, for example injecting sidecars, setting defaults, or adding labels;
   - **validating admission** accepts or rejects them, for example Pod Security Admission, policy engines such as Kyverno and OPA Gatekeeper, or `ValidatingAdmissionPolicy` written in CEL (Book 25, Chapter 4).
4. **Validation and persistence** to etcd.

Every object has a `resourceVersion`, derived from etcd's revision. Updates use **optimistic concurrency**: an update carrying a stale `resourceVersion` fails with `409 Conflict`, and the client must re-read and retry (Book 21, Chapter 5). Server-side apply (`kubectl apply --server-side`) tracks which manager owns each field, so that different tools can manage different fields of the same object.

**Watches** are the key mechanism. Clients do not poll. They open a long-lived watch, starting from a resource version, and receive a stream of ADDED, MODIFIED and DELETED events. The API server serves watches from an in-memory **watch cache**, so thousands of watchers do not load etcd.

### etcd

**etcd** is a consistent key-value store replicated with **Raft** (Book 22, Chapter 3). Objects are stored under keys such as `/registry/pods/default/api-7d9f...`, serialized as Protobuf. Operational facts:

- Run 3 or 5 members. A majority is needed for writes, so 3 members tolerate 1 failure and 5 tolerate 2. Never run an even number.
- etcd is **latency-sensitive**. It `fsync`s every write, so it needs fast disks (local SSDs) and low network latency between members. A slow disk shows up as `wal_fsync_duration_seconds` p99 above ~10 ms, followed by leader elections and API timeouts.
- **Size limits**: the default backend quota is 2 GB, and up to 8 GB is recommended. Exceeding it raises a `NOSPACE` alarm, and the cluster rejects writes. etcd keeps old revisions until **compaction**. The API server compacts every 5 minutes, and periodic **defragmentation** reclaims the space.
- Objects are limited to about 1.5 MB. Do not store large data in ConfigMaps or Secrets.
- **Back up** with `etcdctl snapshot save` regularly. Restoring a snapshot is the disaster-recovery path for self-managed clusters. Managed services (EKS, GKE, AKS) operate etcd for you.

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://10.0.1.10:2379 --cacert=ca.crt --cert=etcd.crt --key=etcd.key \
  endpoint status --cluster -w table        # leader, DB size, raft term/index per member
etcdctl snapshot save /backup/etcd-$(date +%F).db
```

### Controllers and the reconciliation loop

A **controller** watches some object types and repeatedly drives the actual state toward the desired state:

```text
loop:
    desired = read spec from the API (via informer cache)
    actual  = observe the world (other objects, cloud APIs, node state)
    if actual != desired: take one step toward desired (create/update/delete)
    update status
```

Properties of this design:

- **Level-triggered, not edge-triggered.** Controllers act on the current state, not on individual events. If a controller misses an event or restarts, the next reconcile still converges. This is why Kubernetes heals itself.
- **Informers** maintain a local cache of watched objects and trigger handlers that enqueue object keys into a **work queue**. The queue has rate limiting and exponential backoff for retries. Reads come from the cache, not from the API server.
- **Ownership and garbage collection**: objects carry `ownerReferences`. When a Deployment is deleted, the garbage collector deletes its ReplicaSets, which in turn delete their Pods. **Finalizers** delay deletion until a controller finishes cleanup, for example releasing a cloud load balancer. An object stuck in `Terminating` usually has a finalizer whose controller is not running.

The chain behind `kubectl apply -f deployment.yaml`:

```text
1. API server stores Deployment (replicas: 3, image v2)
2. Deployment controller sees it → creates ReplicaSet "api-v2" (replicas 0→ scaled per strategy), scales "api-v1" down gradually
3. ReplicaSet controller sees desired 3 > actual 0 → creates 3 Pod objects (no node assigned)
4. Scheduler sees unscheduled Pods → chooses nodes → writes spec.nodeName (a "binding")
5. Kubelet on each chosen node sees a Pod bound to it → pulls image, creates containers via CRI
6. Kubelet reports status (Running, Ready when readiness probe passes)
7. EndpointSlice controller adds Ready Pod IPs to the Service's EndpointSlices
8. kube-proxy / Cilium on every node programs routing so Service traffic reaches the new Pods
9. Deployment controller sees new Pods Ready → continues the rolling update (maxSurge/maxUnavailable)
```

No component calls another. Each one watches the API and writes its own piece. Debugging a stuck rollout means finding **which step** has not happened:

- `kubectl describe` shows events;
- `kubectl get rs`, `pods -o wide` and `endpointslices` show the state at each step;
- the `status.conditions` of the Deployment show progress or a `ProgressDeadlineExceeded` failure.

### Custom resources and operators

**CustomResourceDefinitions** (CRDs) add new object types to the API. An **operator** is a controller for a custom resource that encodes operational knowledge, such as how to provision, back up, fail over and upgrade a PostgreSQL cluster. Examples are CloudNativePG, the Strimzi Kafka operator, cert-manager and Prometheus Operator. They are built with Kubebuilder or Operator SDK (Go, controller-runtime), or kopf in Python.

The rules for writing operators follow from the reconciliation model:

- reconcile idempotently;
- never assume an event will arrive;
- record progress in `status`;
- use finalizers for external resources;
- requeue with backoff on errors.

## The scheduler

`kube-scheduler` assigns each unscheduled pod to a node in two phases:

1. **Filtering** (predicates) removes nodes that cannot run the pod:
   - insufficient CPU or memory **requests** (the scheduler uses requests, never actual usage, Book 08);
   - node selectors and required affinity;
   - **taints** the pod does not tolerate;
   - port conflicts, volume topology (a zonal disk in zone A needs a node in zone A), and pod count limits.
2. **Scoring** ranks the remaining nodes:
   - spreading or packing resources (`LeastAllocated` vs `MostAllocated`);
   - preferred affinity;
   - **topology spread constraints**;
   - image locality.

```yaml
spec:
  topologySpreadConstraints:
    - maxSkew: 1
      topologyKey: topology.kubernetes.io/zone        # spread replicas evenly across zones
      whenUnsatisfiable: DoNotSchedule
      labelSelector: { matchLabels: { app: api } }
  affinity:
    podAntiAffinity:
      preferredDuringSchedulingIgnoredDuringExecution:
        - weight: 100
          podAffinityTerm:
            topologyKey: kubernetes.io/hostname        # prefer different nodes
            labelSelector: { matchLabels: { app: api } }
  tolerations:
    - { key: "dedicated", operator: "Equal", value: "gpu", effect: "NoSchedule" }
  priorityClassName: business-critical               # may preempt lower-priority pods when full
```

Diagnosing `Pending` pods: `kubectl describe pod` shows the scheduler's reason, for example:

```text
Events:
  Warning  FailedScheduling  0/12 nodes are available: 4 Insufficient memory,
           6 node(s) had untolerated taint {dedicated: gpu}, 2 node(s) didn't match pod topology spread constraints.
```

Common fixes:

- reduce inflated requests;
- add capacity, or let the cluster autoscaler add nodes (Chapter 3);
- fix selectors and tolerations;
- relax spread constraints;
- check PersistentVolume zone topology.

**Priority and preemption** let critical pods evict lower-priority ones when the cluster is full. **PodDisruptionBudgets** limit voluntary evictions, such as drains and autoscaler scale-downs, so that a minimum number of replicas stays available.

## The kubelet and the container runtime

The **kubelet** on each node:

- watches pods bound to its node;
- talks to the container runtime through the **CRI** (Container Runtime Interface). The runtime is containerd or CRI-O, which run containers with runc using namespaces and cgroups (Book 17, Chapter 8). Docker Engine has not been used directly since Kubernetes 1.24.
- sets up storage through CSI and networking through CNI;
- runs **probes**: liveness, readiness and startup;
- enforces resource limits through cgroups;
- reports node and pod status, and sends **heartbeats** (Lease objects every 10 s);
- performs **eviction** under node pressure (memory, disk, PIDs).

### Node failure timeline

When a node dies:

1. Its kubelet stops renewing its Lease.
2. After `node-monitor-grace-period` (40 s by default), the node controller marks the node `NotReady` (or `Unknown`) and adds `node.kubernetes.io/unreachable` taints.
3. Pods tolerate that taint for `tolerationSeconds` (300 s by default, added automatically). After that they are evicted, and their controllers create replacements on healthy nodes.

So with defaults, replacement pods for a dead node start about **5–6 minutes** later, which is a long time for some services. Mitigations:

- enough replicas across nodes and zones, so the remaining replicas carry the load during that window;
- shorter `tolerationSeconds` for critical stateless workloads (for example 30–60 s);
- for StatefulSets, care: Kubernetes does not automatically create a replacement pod with the same identity while the old node might still be running it, to avoid split-brain (Book 22). Operators or manual action resolve this.

### Resource management on nodes

- **QoS classes**: **Guaranteed** (requests = limits for every container), **Burstable**, and **BestEffort**. Under memory pressure, the kubelet evicts BestEffort pods first, then Burstable pods using more than their requests.
- **Memory limits are hard.** Exceeding one triggers the kernel OOM killer inside the container's cgroup, and the container is restarted with exit code 137 and reason `OOMKilled`.
- **CPU limits throttle** through the CFS quota. Throttling raises tail latency even when the node has idle CPU. Many teams set CPU requests and no CPU limits for latency-sensitive services, and watch `container_cpu_cfs_throttled_periods_total`.
- Reserve resources for system daemons (`kube-reserved`, `system-reserved`) and configure eviction thresholds. Otherwise the node itself becomes unstable under load.

!!! summary "Chapter summary"
    - The API server is the hub: authentication, RBAC, mutating/validating admission, optimistic concurrency via resourceVersion, server-side apply, and watches served from a cache.
    - etcd stores all state with Raft (3 or 5 members), needs fast fsync, has size quotas with compaction and defragmentation, and must be backed up.
    - Controllers are level-triggered reconciliation loops using informers and work queues; ownership, garbage collection and finalizers manage lifecycles; a Deployment rollout is a chain of independent controllers; operators extend the pattern with CRDs.
    - The scheduler filters by requests, selectors, taints and topology, then scores by spreading, affinity and topology spread; describe events explain Pending pods; priorities, preemption and PDBs control disruption.
    - The kubelet runs pods via CRI, probes and cgroups, sends Lease heartbeats, and evicts under pressure; node failure replacement takes ~5–6 minutes by default; QoS classes, hard memory limits and CPU throttling shape runtime behaviour.

!!! exercise "Exercises"
    1. Create a kind or minikube cluster, run `kubectl get --raw /metrics` on the API server and `etcdctl endpoint status`; identify the etcd leader and database size.
    2. Trace a Deployment rollout step by step with `kubectl get rs,pods,endpointslices -w` in separate terminals and match each change to the controller responsible.
    3. Write a small controller with Kubebuilder or kopf that reconciles a custom `Website` resource into a Deployment and Service, using a finalizer.
    4. Make pods Pending in three different ways (insufficient requests, taints, topology spread) and fix each from the scheduler's event message.
    5. Stop the kubelet on a worker node and time how long until its pods run elsewhere; then shorten `tolerationSeconds` and repeat.
