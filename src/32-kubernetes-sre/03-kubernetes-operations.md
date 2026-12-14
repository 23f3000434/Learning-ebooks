# Operating Kubernetes: Autoscaling, Security, Upgrades and Multi-Tenancy

## The problem

A cluster that works in a demo needs much more to run production for many teams:

- capacity that follows traffic without manual work;
- isolation, so that one team's mistake cannot take down another;
- security against compromised containers and leaked credentials;
- upgrades every few months without outages;
- a cloud bill that does not double every quarter.

These are the day-2 operations of Kubernetes, and they decide whether a platform is an asset or a liability.

## First principle: run Kubernetes as a product with guardrails — automate scaling on the right signals, grant least privilege to every identity, enforce policies at admission, upgrade continuously in small steps, and make cost and ownership visible per team

## Autoscaling

Kubernetes has three layers of autoscaling, and they must work together:

| Autoscaler | Scales | Based on |
|---|---|---|
| **Horizontal Pod Autoscaler (HPA)** | Number of pod replicas | CPU/memory utilization relative to **requests**, or custom/external metrics |
| **Vertical Pod Autoscaler (VPA)** | Pod requests/limits | Observed usage history; recommends or applies right-sizing |
| **Cluster Autoscaler / Karpenter** | Number and type of nodes | Pending pods that do not fit; underutilized nodes |

### HPA

```yaml
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: { name: checkout }
spec:
  scaleTargetRef: { apiVersion: apps/v1, kind: Deployment, name: checkout }
  minReplicas: 6                       # enough for zone failure tolerance at baseline
  maxReplicas: 60
  metrics:
    - type: Resource
      resource: { name: cpu, target: { type: Utilization, averageUtilization: 60 } }
    - type: Pods
      pods:
        metric: { name: http_requests_in_flight }     # from Prometheus Adapter
        target: { type: AverageValue, averageValue: "40" }
  behavior:
    scaleUp:   { stabilizationWindowSeconds: 0,   policies: [{ type: Percent, value: 100, periodSeconds: 30 }] }
    scaleDown: { stabilizationWindowSeconds: 300, policies: [{ type: Percent, value: 10,  periodSeconds: 60 }] }
```

The HPA computes desired = ceil(current × currentMetric / target). For example, 10 pods at 90% CPU with a 60% target gives 15 pods. Practical points:

- **Utilization is measured relative to requests.** Requests that are too high make the HPA scale too late, and requests that are too low make it scale too eagerly. Right-size requests first, with VPA recommendations or Goldilocks.
- **CPU is a lagging proxy** for many services. Concurrency (requests in flight), queue length or request rate often track load better. Use custom metrics through Prometheus Adapter, or **KEDA**, which scales on Kafka lag, SQS depth, cron schedules, Prometheus queries and more, including scaling to zero for event-driven workers.
- **Scale up fast and down slowly**, to avoid flapping (Book 30, Chapter 5).
- **Readiness and startup time** decide how quickly new capacity helps. A JVM service that needs 60 s to warm up (Book 26) needs earlier scaling, or scheduled pre-scaling before known peaks.
- Do not use HPA and VPA on the same metric for the same workload.

### Node autoscaling

The **Cluster Autoscaler** adds nodes to predefined node groups when pods are Pending, and removes underutilized nodes after draining them while respecting PodDisruptionBudgets. **Karpenter**, which originated on AWS and is now also available for Azure, provisions nodes directly. It chooses instance types that fit the pending pods, uses Spot capacity with fallback to on-demand, and continuously **consolidates** workloads onto fewer or cheaper nodes.

```yaml
apiVersion: karpenter.sh/v1
kind: NodePool
metadata: { name: general }
spec:
  template:
    spec:
      requirements:
        - { key: karpenter.sh/capacity-type, operator: In, values: [spot, on-demand] }
        - { key: kubernetes.io/arch, operator: In, values: [amd64, arm64] }       # Graviton often 20–40% cheaper per unit of work
        - { key: karpenter.k8s.aws/instance-category, operator: In, values: [c, m, r] }
      nodeClassRef: { group: karpenter.k8s.aws, kind: EC2NodeClass, name: default }
  disruption:
    consolidationPolicy: WhenEmptyOrUnderutilized
    consolidateAfter: 5m
  limits: { cpu: "2000" }
```

Node provisioning takes about 1–3 minutes, including the instance boot, the image pull and the pod start. For sudden spikes, keep headroom: low-priority **placeholder pods** reserve capacity and are preempted when real pods need it.

**Spot and preemptible instances** cost 60–90% less and can be reclaimed with about 2 minutes' notice. Use them for stateless, replicated workloads spread across many instance types. Handle the termination notices (the AWS Node Termination Handler, or Karpenter's built-in interruption handling) by draining nodes gracefully.

## Security

### Identity and RBAC

Every request to the API server has an identity: a user from OIDC or cloud IAM, or a **ServiceAccount** for workloads. **RBAC** grants verbs on resources through Roles (namespaced) and ClusterRoles, bound to identities with RoleBindings and ClusterRoleBindings.

```yaml
apiVersion: rbac.authorization.k8s.io/v1
kind: Role
metadata: { name: deployer, namespace: shop }
rules:
  - apiGroups: ["apps"]
    resources: ["deployments"]
    verbs: ["get", "list", "watch", "update", "patch"]
  - apiGroups: [""]
    resources: ["pods", "pods/log"]
    verbs: ["get", "list", "watch"]
---
apiVersion: rbac.authorization.k8s.io/v1
kind: RoleBinding
metadata: { name: ci-deployer, namespace: shop }
subjects: [{ kind: ServiceAccount, name: ci, namespace: shop }]
roleRef: { kind: Role, name: deployer, apiGroup: rbac.authorization.k8s.io }
```

Rules:

- Avoid `cluster-admin` bindings except for break-glass accounts.
- Avoid wildcards.
- Treat `create pods`, `get secrets`, `impersonate`, `escalate`/`bind`, and `nodes/proxy` as highly privileged. Creating a pod in a namespace effectively grants access to every Secret and ServiceAccount in that namespace.
- Audit permissions with `kubectl auth can-i --list --as=system:serviceaccount:shop:ci`, and with tools such as rbac-lookup and KubiScan.

**Workload identity** gives pods cloud credentials without static keys:

- AWS uses IAM Roles for Service Accounts (IRSA) or EKS Pod Identity;
- GKE uses Workload Identity Federation;
- Azure uses Workload Identity.

All of them exchange the pod's projected ServiceAccount token, an OIDC JWT, for short-lived cloud credentials scoped to one role. Never put long-lived cloud access keys in Secrets.

### Pod security

**Pod Security Admission** enforces the Pod Security Standards per namespace:

- `privileged`: unrestricted;
- `baseline`: blocks known privilege escalations such as host namespaces, privileged containers and hostPath;
- `restricted`: also requires non-root users, drops all capabilities, enforces a seccomp profile and disallows privilege escalation.

```yaml
# namespace labels
pod-security.kubernetes.io/enforce: restricted
pod-security.kubernetes.io/audit: restricted
---
# a compliant container
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: { drop: ["ALL"] }
  seccompProfile: { type: RuntimeDefault }
```

These settings close the container-escape paths behind most real Kubernetes compromises, together with patched nodes and kernels (Book 17, Chapter 8).

### Policy as code and supply chain

Policy engines enforce organization rules at admission:

- **Kyverno** policies are written as YAML;
- **OPA Gatekeeper** policies are written in Rego;
- built-in **ValidatingAdmissionPolicy** rules are written in CEL.

Typical rules:

- images only from the approved registry, with **signatures verified** (Sigstore cosign, Book 09);
- no `:latest` tags;
- required resource requests and labels (team, cost centre);
- no public LoadBalancer Services without an annotation;
- required probes.

**Runtime security**: Falco and Tetragon (eBPF) detect suspicious behaviour in running containers, such as shells spawned in containers, unexpected outbound connections or writes to sensitive paths. Scan images in CI and in registries, and rebuild images regularly for base-image patches.

### Secrets

Kubernetes Secrets are only base64-encoded, which is not encryption. Protect them as follows:

- enable **encryption at rest** in etcd with a KMS provider;
- restrict access with RBAC;
- prefer external secret managers (AWS Secrets Manager, GCP Secret Manager, Vault) synced through the **External Secrets Operator** or mounted with the **Secrets Store CSI driver**;
- in GitOps, store **encrypted** secrets (SOPS, Sealed Secrets) or references, never plaintext;
- rotate secrets, and use short-lived dynamic credentials where possible (Vault database secrets).

## Multi-tenancy

Most organizations share clusters among teams. Isolation tools, from soft to hard:

| Mechanism | Isolates |
|---|---|
| Namespaces per team/app | Names, RBAC scope, quotas, policies |
| **ResourceQuota** and **LimitRange** | Total CPU/memory/objects per namespace; default requests/limits |
| NetworkPolicies | Network access between tenants |
| Pod Security Admission | Privileged workloads |
| Node pools with taints | Workloads on separate machines (e.g. untrusted or GPU workloads) |
| Sandboxed runtimes (gVisor, Kata Containers) | Kernel attack surface for untrusted code |
| Virtual clusters (vcluster) | Separate control planes per tenant on shared nodes |
| Separate clusters | Strongest isolation; more overhead |

A common pattern is a few large shared clusters per environment and region for internal teams with namespaces and guardrails, plus separate clusters for regulated or untrusted workloads. Hierarchical namespace tools and platform portals (Chapter 6) automate onboarding.

## GitOps and delivery

**GitOps** (Book 08) makes Git the source of truth for cluster state. Argo CD or Flux continuously reconciles the cluster to match the repositories, and reports drift. At scale:

- Use **ApplicationSets** (Argo CD) or Kustomize overlays to template applications across clusters and environments.
- Use **progressive delivery** with Argo Rollouts or Flagger. These run canary steps with automated analysis of metrics (error rate, latency) and roll back automatically on failure:

```yaml
strategy:
  canary:
    steps:
      - setWeight: 5
      - pause: { duration: 5m }
      - analysis: { templates: [{ templateName: success-rate-above-99-5 }] }
      - setWeight: 25
      - pause: { duration: 10m }
      - setWeight: 100
```

- Keep application configuration and platform configuration in separate repositories with separate owners. Changes reach production through pull requests, with review and audit trails.

## Upgrades

Kubernetes releases a minor version about every 4 months and supports each one for about 14 months. Managed services offer extended support at extra cost. Falling behind makes upgrades harder and eventually forces them. A routine upgrade process:

1. **Read the release notes and deprecation guide.** Removed APIs are the main risk: a manifest using a removed `apiVersion` stops applying. Detect them with `kubectl-convert`, Pluto or kubent, and with API server metrics (`apiserver_requested_deprecated_apis`).
2. **Upgrade add-ons for compatibility**: CNI, CSI drivers, ingress and gateway controllers, cert-manager, operators and service mesh.
3. **Upgrade the control plane** one minor version at a time (managed services do this in place).
4. **Upgrade nodes** by surging new nodes or node pools. Cordon and drain old nodes while respecting PodDisruptionBudgets. Workloads must tolerate pod restarts, so a single-replica Deployment with a PDB of `minAvailable: 1` will block the drain forever.
5. **Validate in staging clusters first.** Automated conformance and smoke tests help.

Treat nodes as cattle. Regular node replacement, for example with weekly Karpenter drift replacement or node image upgrades, keeps kernels patched and proves that workloads tolerate disruption.

## Cost management

Kubernetes makes waste easy to hide. Large requests reserve capacity that is never used. The main levers:

- **Measure efficiency**: requested vs used CPU and memory per namespace (OpenCost, Kubecost, cloud cost tools). Clusters commonly run at 20–40% actual utilization of their requested capacity.
- **Right-size requests** with VPA recommendations, then let bin-packing and consolidation (Karpenter) reduce node counts.
- **Choose cheaper compute**: Spot for tolerant workloads, ARM instances (Graviton, Axion, Cobalt), savings plans and committed-use discounts for the steady baseline.
- **Scale to zero** for development environments outside working hours, and for event-driven workers (KEDA).
- **Watch network costs**: cross-zone traffic is billed (around $0.01/GB each way on AWS), and NAT gateway data processing adds up. Topology-aware routing (`trafficDistribution: PreferClose`) keeps traffic within a zone where replicas exist.
- **Show costs to teams**: allocate cost to namespaces through labels, and publish it (Book 28, Chapter 6 — FinOps).

!!! summary "Chapter summary"
    - HPA scales replicas on utilization relative to requests or custom metrics (KEDA for events and scale-to-zero); scale up fast, down slowly; VPA right-sizes requests; Cluster Autoscaler or Karpenter add and consolidate nodes, using Spot and ARM with headroom for fast spikes.
    - Secure with least-privilege RBAC (pod creation ≈ secret access), workload identity instead of static keys, Pod Security Admission (restricted), admission policies (Kyverno, Gatekeeper, CEL) with signature verification, runtime detection (Falco, Tetragon) and external, encrypted secrets.
    - Multi-tenancy combines namespaces, quotas, network policies, pod security, dedicated node pools, sandboxes, virtual clusters and separate clusters.
    - GitOps with ApplicationSets and progressive delivery (Argo Rollouts, Flagger) automates safe releases.
    - Upgrade continuously: detect deprecated APIs, upgrade add-ons, control plane one minor at a time, surge-and-drain nodes respecting PDBs.
    - Control cost with efficiency measurement, right-sizing, consolidation, Spot/ARM/commitments, scale-to-zero, zone-aware routing and cost allocation.

!!! exercise "Exercises"
    1. Configure HPA on a service using a requests-in-flight metric through Prometheus Adapter or KEDA and load-test scale-up and scale-down behaviour.
    2. Install Karpenter (or Cluster Autoscaler) in a test cluster, create Pending pods, and measure time to schedule; add placeholder pods and measure again.
    3. Audit RBAC in a cluster for identities that can create pods or read secrets cluster-wide, and reduce them.
    4. Enforce the `restricted` Pod Security Standard on a namespace and fix every workload that fails.
    5. Run an upgrade rehearsal: find deprecated APIs with Pluto, upgrade a kind cluster by one minor version, and drain nodes while a load test runs.
