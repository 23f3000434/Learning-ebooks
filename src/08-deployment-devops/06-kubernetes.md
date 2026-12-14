# Kubernetes

## Where we are

Chapter 5 provisioned cloud infrastructure. Running dozens of containers across many machines raises new problems: placing them, restarting them when they crash, scaling them and updating them without downtime. Kubernetes solves these by letting you declare the desired state while controllers make reality match. This chapter covers the core objects and a complete deployment; Book 32 explains the internals and operations in depth.

Ideas this chapter uses:

- **Container image**: the packaged application from Chapter 3.
- **Desired state and reconciliation**: you describe what should exist; a control loop repeatedly compares it with reality and fixes differences.
- **Health check**: an HTTP endpoint or command that tells whether a program is alive and ready to receive traffic (Chapter 2's load balancer idea).

## The problem

You have 30 services, each with several replicas, running on 20 machines. Machines fail; traffic changes hourly; you deploy many times a day. Someone (or something) must decide which container runs where, restart failed ones, scale them, route traffic to healthy instances, roll out new versions gradually, and provide config and secrets. Doing this by hand is impossible.

## First principle: declare the desired state; controllers make it so

**Kubernetes (K8s)** is a container orchestrator. You **declare** what you want ("3 replicas of image X, with 512 MB memory each, reachable at service Y"), and Kubernetes **controllers** continuously compare the actual state with the desired state and act to close the gap (the **reconciliation loop**). If a node dies, its pods are recreated elsewhere — automatically.

## Architecture

```text
Control plane (managed by EKS/GKE/AKS)          Worker nodes (VMs)
┌───────────────────────────────────┐           ┌──────────────────────────────┐
│ API server  ◄── kubectl, CI, Argo │           │ kubelet (runs pods)          │
│ etcd (cluster state, consensus)   │ ◄───────► │ container runtime (containerd)│
│ scheduler (places pods on nodes)  │           │ kube-proxy / CNI (networking)│
│ controller manager (reconcilers)  │           │ [pod] [pod] [pod]            │
└───────────────────────────────────┘           └──────────────────────────────┘
```

## Core objects

| Object | Purpose |
|---|---|
| **Pod** | Smallest unit: one or more containers sharing network and storage; ephemeral |
| **Deployment** | Manages replicas of stateless pods; rolling updates and rollbacks |
| **Service** | Stable virtual IP and DNS name load-balancing to matching pods |
| **Ingress / Gateway API** | HTTP routing from outside to services (hosts, paths, TLS) |
| **ConfigMap** | Non-secret configuration |
| **Secret** | Sensitive configuration (base64-encoded, not encrypted by default — enable encryption at rest / use external secret managers) |
| **StatefulSet** | Pods with stable identity and storage (databases, Kafka) |
| **DaemonSet** | One pod per node (log collectors, monitoring agents) |
| **Job / CronJob** | Run-to-completion tasks; scheduled tasks |
| **HorizontalPodAutoscaler** | Scale replicas by CPU, memory or custom metrics |
| **PersistentVolumeClaim** | Request storage |
| **Namespace** | Logical partition for teams/environments; scope for quotas and RBAC |

## A complete deployment of the API

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: shop-api
  namespace: shop
spec:
  replicas: 3
  selector:
    matchLabels: { app: shop-api }
  strategy:
    type: RollingUpdate
    rollingUpdate: { maxSurge: 1, maxUnavailable: 0 }    # never drop below desired capacity
  template:
    metadata:
      labels: { app: shop-api }
    spec:
      securityContext: { runAsNonRoot: true }
      containers:
        - name: api
          image: ghcr.io/acme/shop-api:81f2c3a
          ports: [{ containerPort: 3000 }]
          envFrom:
            - configMapRef: { name: shop-api-config }
            - secretRef: { name: shop-api-secrets }
          resources:
            requests: { cpu: "250m", memory: "256Mi" }    # used for scheduling
            limits:   { memory: "512Mi" }                  # exceeding memory → OOMKilled
          readinessProbe:                                  # receive traffic only when ready
            httpGet: { path: /health/ready, port: 3000 }
            periodSeconds: 5
          livenessProbe:                                   # restart if stuck
            httpGet: { path: /health/live, port: 3000 }
            initialDelaySeconds: 10
            periodSeconds: 10
          securityContext:
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
      terminationGracePeriodSeconds: 30
      topologySpreadConstraints:                           # spread across zones
        - maxSkew: 1
          topologyKey: topology.kubernetes.io/zone
          whenUnsatisfiable: ScheduleAnyway
          labelSelector: { matchLabels: { app: shop-api } }
---
apiVersion: v1
kind: Service
metadata: { name: shop-api, namespace: shop }
spec:
  selector: { app: shop-api }
  ports: [{ port: 80, targetPort: 3000 }]
---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: shop-api
  namespace: shop
  annotations: { cert-manager.io/cluster-issuer: letsencrypt }
spec:
  ingressClassName: nginx
  tls: [{ hosts: [api.example.com], secretName: shop-api-tls }]
  rules:
    - host: api.example.com
      http:
        paths:
          - path: /
            pathType: Prefix
            backend: { service: { name: shop-api, port: { number: 80 } } }
---
apiVersion: autoscaling/v2
kind: HorizontalPodAutoscaler
metadata: { name: shop-api, namespace: shop }
spec:
  scaleTargetRef: { apiVersion: apps/v1, kind: Deployment, name: shop-api }
  minReplicas: 3
  maxReplicas: 30
  metrics:
    - type: Resource
      resource: { name: cpu, target: { type: Utilization, averageUtilization: 60 } }
---
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata: { name: shop-api, namespace: shop }
spec:
  minAvailable: 2                     # node maintenance never takes more than 1 pod down
  selector: { matchLabels: { app: shop-api } }
```

```bash
kubectl apply -f deployment.yaml
kubectl -n shop get pods -o wide
kubectl -n shop describe pod <name>          # events: scheduling, probe failures, OOM kills
kubectl -n shop logs -f deploy/shop-api
kubectl -n shop rollout status deploy/shop-api
kubectl -n shop rollout undo deploy/shop-api  # rollback
kubectl -n shop exec -it <pod> -- sh
kubectl -n shop port-forward svc/shop-api 8080:80
kubectl top pods -n shop
```

## Probes, explained

- **Readiness**: "Can I receive traffic now?" Failing → removed from Service endpoints (not restarted). Use during startup and when temporarily overloaded.
- **Liveness**: "Am I hopelessly stuck?" Failing → container restarted. Keep it simple (no dependency checks!), or a database outage will restart every pod in a loop.
- **Startup**: protects slow-starting apps from liveness kills during boot.

!!! challenge "Checkpoint: deploy and break it"
    Deploy your API to a local cluster (kind or minikube) with a Deployment of 3 replicas, a Service, readiness and liveness probes, and resource requests. Delete one pod and watch it be replaced; then deploy an image tag that does not exist. You are ready to continue if the bad rollout leaves the old pods serving traffic and `kubectl rollout undo` restores the previous version.

## Resources: requests and limits

- **Requests**: guaranteed amount; the scheduler places pods based on requests.
- **Limits**: maximum. Exceeding the memory limit → the container is OOM-killed. Exceeding a CPU limit → throttled (slower, not killed). Many teams set memory limits but avoid CPU limits (to prevent throttling latency), relying on requests for fair sharing.
- Set Node's `--max-old-space-size` below the memory limit.

## Graceful shutdown in Kubernetes

On deletion, a pod gets SIGTERM and is removed from endpoints **at roughly the same time** — so a few requests may still arrive after SIGTERM. Pattern: on SIGTERM, fail readiness, keep serving for a few seconds (or use a `preStop` sleep), then stop accepting and drain in-flight requests within `terminationGracePeriodSeconds`.

## Packaging and delivery

- **Helm**: package manager for Kubernetes; charts are templated manifests with values per environment. Use it to install third-party software (ingress controllers, cert-manager, monitoring).
- **Kustomize**: patch-based overlays (base + staging/production overlays) without templates; built into kubectl.
- **GitOps** with **Argo CD** or **Flux**: the cluster pulls desired state from Git (Chapter 4).

## The ecosystem you will meet

| Need | Common tools |
|---|---|
| Ingress / gateway | ingress-nginx, Gateway API implementations (Envoy Gateway, Istio, Cilium), AWS Load Balancer Controller |
| TLS certificates | cert-manager (Let's Encrypt) |
| Secrets | External Secrets Operator (from AWS Secrets Manager/Vault), Sealed Secrets |
| Observability | Prometheus + Grafana (kube-prometheus-stack), Loki, Tempo, OpenTelemetry Collector |
| Autoscaling nodes | Cluster Autoscaler, **Karpenter** (AWS) |
| Event-driven autoscaling | **KEDA** (scale on queue length, Kafka lag, cron) |
| Policy & security | Pod Security Admission, Kyverno / OPA Gatekeeper, NetworkPolicies, image signing (Sigstore cosign) |
| Service mesh | Istio, Linkerd, Cilium |
| Progressive delivery | Argo Rollouts, Flagger |

## Running databases on Kubernetes?

Possible with operators (CloudNativePG for PostgreSQL, Strimzi for Kafka), but stateful systems add operational risk. Most teams use **managed databases** (RDS, Cloud SQL) and keep Kubernetes for stateless workloads — at least until they have strong platform expertise.

## When Kubernetes is worth it

✅ Many services and teams; need for standardized deployment, scaling and policies; multi-cloud/hybrid; a platform team to run it.

❌ A few services and a small team: the learning curve, upgrades (every ~4 months a new minor version), security hardening and add-on management cost more than they save. Use ECS/Fargate, Cloud Run, or a PaaS instead.

## What comes next

Your application can now be deployed, scaled and updated automatically. Production also requires the work that happens around deployments: backups and disaster recovery, incident response, routine operations and a full walkthrough of deploying a real application. Chapter 7 covers operating production.

!!! summary "Chapter summary"
    - Kubernetes reconciles declared desired state: controllers restart, reschedule and scale pods.
    - Core objects: Pod, Deployment, Service, Ingress/Gateway, ConfigMap, Secret, StatefulSet, Job/CronJob, HPA, PDB, Namespace.
    - Use readiness/liveness/startup probes correctly; requests and limits; graceful shutdown; spread across zones.
    - Package with Helm/Kustomize; deliver with GitOps; extend with cert-manager, External Secrets, KEDA, Karpenter, Prometheus.
    - Prefer managed databases; adopt Kubernetes when scale and team justify it.

!!! exercise "Exercises"
    1. Create a local cluster with `kind` or `minikube`, deploy your API with the manifests above (adapted), and scale it to 5 replicas.
    2. Break the readiness probe deliberately and observe that traffic stops going to that pod without restarts.
    3. Install the kube-prometheus-stack Helm chart and view your pods' CPU and memory in Grafana.

!!! quiz "Quiz"
    1. A pod is killed and restarted every 30 seconds while the app is still starting (it takes 45 seconds to start). Which probe is misconfigured and what fixes it?
    2. A liveness probe checks the database connection. The database has a 2-minute outage. What happens to every pod, and why is that bad?
    3. A pod has a memory limit of 512 MiB and uses 600 MiB. What happens? What happens if it exceeds its CPU limit?
    4. During a rolling update, users see errors as old pods terminate. Name two settings that make shutdown graceful.
    5. Your company runs three services with steady traffic and a small team. Is Kubernetes worth it? Give two factors that decide.
