# Resilient Cloud Architecture: Zones, Regions, Disaster Recovery and Cost

## The problem

On 20 October 2025, a DNS automation failure for DynamoDB's regional endpoint in AWS us-east-1 cascaded across many AWS services for over half a day. Thousands of companies' applications went down, including some that believed they were "multi-AZ". Earlier outages followed the same pattern: AWS Kinesis in 2020, Google Cloud's global outage in June 2025, triggered by a bad policy change reaching its API-management service,, and the CrowdStrike update that crashed millions of Windows machines in July 2024. Each was caused by a shared dependency that the redundancy did not cover. Designing for failure in the cloud means knowing which failures each architecture survives, what that costs, and which hidden dependencies remain.

## First principle: resilience comes from independent failure domains — replicate across them, remove shared dependencies between them, and match the investment (recovery time and data loss targets) to the business cost of downtime

## Failure domains

| Domain | Typical failures | Protection |
|---|---|---|
| Process / container | Crash, memory leak, bad request | Restarts, multiple replicas, health checks |
| Host / node | Hardware failure, kernel panic, maintenance | Replicas on different hosts (anti-affinity) |
| Rack / cell | Power, top-of-rack switch | Spread across racks (cloud handles within AZ), cells |
| **Availability zone** (AZ) | Data-centre power/cooling/network event | Replicas in ≥ 2–3 AZs; zone-redundant data stores |
| **Region** | Control-plane or regional service failure, large network event, operator error | Multi-region architecture |
| Cloud provider / global service | Global IAM, DNS, CDN, or control-plane failure | Multi-provider for critical paths; static fallbacks |
| Software / config change | Bad deploy or config push everywhere at once | Staged rollouts, cell isolation, fast rollback (most common cause of outages) |

The last row matters most. Most major outages are caused by **changes**: deployments, configuration pushes, certificate expiries and automation errors. Correlated change is the failure mode that replicas do not protect against. So you need staged rollouts (Chapter 3 and Book 08), **cells** (below), and separation of control-plane changes from data-plane availability.

## Recovery objectives

- **RTO** (recovery time objective): the maximum acceptable time to restore service.
- **RPO** (recovery point objective): the maximum acceptable data loss, measured in time.

They come from the business. One hour of checkout downtime might cost ₹2 crore in lost sales. Then compare costs:

| Strategy | RTO | RPO | Relative cost |
|---|---|---|---|
| **Backup and restore** to another region | Hours to a day | Hours (since last backup; minutes with continuous log shipping) | Low |
| **Pilot light** (data replicated; minimal core infrastructure running; scale up on failover) | Tens of minutes to hours | Seconds to minutes | Low–medium |
| **Warm standby** (scaled-down full copy running) | Minutes | Seconds | Medium |
| **Active–active multi-region** | Near zero (traffic shifts) | Zero to seconds (depends on replication mode) | High (2× infrastructure + complexity) |

Most systems need different strategies for different components. Checkout and payments might be active–active, while analytics can use backup and restore.

## Multi-AZ: the baseline for production

Within a region, design every tier to survive the loss of one AZ:

- **Compute**: replicas spread across 3 AZs (topology spread constraints, Chapter 1), with enough capacity that the remaining zones carry the full load. Provision at least N × 3/2 with three zones (Book 30, Chapter 3).
- **Load balancing**: cross-zone load balancers with health checks.
- **Databases**: synchronous standby in another AZ (RDS/Aurora Multi-AZ, Cloud SQL HA), or quorum-replicated stores such as Aurora, DynamoDB, Spanner and CockroachDB, which tolerate zone loss automatically. Failover typically takes about 30–120 s for primary–standby setups. Applications must reconnect and retry (connection pools with validation, DNS TTL awareness).
- **Caches and queues**: Redis with replicas in other zones (ElastiCache Multi-AZ, Memorystore HA), Kafka with rack-aware replica placement and `min.insync.replicas = 2` across zones (Book 22).
- **Storage**: S3 and GCS standard classes are multi-AZ. Block volumes are zonal (Chapter 2).

**Zonal isolation**: in the most resilient designs (AWS calls this "static stability"), each zone's traffic is served by resources in that zone. When a zone is impaired, you evacuate it by shifting traffic away (AWS ARC zonal shift) without depending on control-plane actions such as launching new instances, which may themselves be impaired during the event. Pre-provision the capacity for this, rather than relying on autoscaling during a failure.

## Multi-region architectures

### Why go multi-region

There are four reasons:

1. To survive regional failures, for very high availability targets.
2. **Latency**: serve users from nearby regions, for example Mumbai and Singapore for Asian users.
3. **Data residency**: keep data in required jurisdictions, such as Indian payment data under RBI rules or EU personal data.
4. Isolation and blast-radius reduction.

The costs are real: duplicated infrastructure, cross-region data transfer charges, consistency trade-offs, and much more operational complexity.

### Data is the hard part

Stateless compute is easy to run in several regions. Data is not:

| Approach | Behaviour | Examples |
|---|---|---|
| **Single-writer, async replicas** | One primary region; read replicas elsewhere; failover promotes a replica, losing unreplicated writes (RPO = replication lag) | Aurora Global Database (typical lag < 1 s, managed failover), Cloud SQL cross-region replicas, PostgreSQL streaming replication |
| **Multi-writer, last-writer-wins / CRDT** | Each region accepts writes; conflicts resolved automatically | DynamoDB Global Tables, Cosmos DB multi-region writes, Cassandra multi-DC (Book 22, Chapter 7) |
| **Globally consistent (consensus across regions)** | Strongly consistent reads and writes; write latency includes cross-region round trips | Spanner, CockroachDB, YugabyteDB, Aurora DSQL |
| **Partitioned by home region** | Each user/tenant lives in one region; global directory routes requests | Data residency architectures; many SaaS products |

Choose per data type:

- **Strong consistency** where correctness requires it: account balances, inventory reservations, unique usernames.
- **Eventual consistency with conflict handling** where availability and latency matter more: carts, preferences, social interactions.
- **Home-region partitioning** where residency or simplicity matters.

### Traffic management

- **DNS-based routing** (Route 53, Cloud DNS, Azure Traffic Manager): latency, geolocation, weighted and failover policies with health checks. Failover is limited by DNS TTLs and by clients that cache records longer than their TTL.
- **Anycast global load balancers** (Google Cloud global LB, AWS Global Accelerator, Cloudflare, Azure Front Door): one IP address announced worldwide, with traffic entering the provider network near the user and steered to healthy regions within seconds.
- **CDNs and edge compute** serve static and cacheable content, and some dynamic logic, close to users (Book 19, Chapter 6).

### Cells and shuffle sharding

A **cell-based architecture** divides the system into independent copies of the full stack (cells), each serving a subset of customers. A thin routing layer maps customers to cells. A bad deployment, a poison-pill request or overload affects only one cell, so deploy to one cell first. AWS uses cells widely, for example in Route 53 and Lambda, and so do Slack and DoorDash.

**Shuffle sharding** assigns each customer to a random combination of a few workers out of many. For example, with 8 workers and 2 per customer, there are C(8, 2) = 28 combinations. A customer whose traffic crashes its workers affects only the customers who share that exact pair. Each other customer has at most one worker affected and keeps working through the other.

## Avoiding hidden shared dependencies

A multi-region design can still fail together because of:

- a **global control plane**: identity provider, global DNS zone, CI/CD system, secrets manager or feature-flag service in one region;
- **the same deployment** pushed to all regions at once;
- **shared certificates** expiring simultaneously, or a single root of trust;
- **bootstrap dependencies**: failover runbooks that need the console of the failed region, or credentials stored only there;
- **third-party services**: payment gateways, SMS providers, or an observability vendor in one region.

Mitigations:

- inventory dependencies per region, including SaaS;
- deploy regions sequentially, with bake times;
- keep failover tooling and credentials outside the primary region;
- give clients fallbacks, such as cached configuration and default feature-flag values when the flag service is down;
- **test failover regularly**, with game days (Chapter 6). An untested failover plan usually fails when it is first used in a real event.

## Serverless and managed services

Using managed services shifts operational work to the provider:

- databases: RDS, Aurora, Cloud SQL, DynamoDB, Firestore;
- queues: SQS, Pub/Sub;
- functions: Lambda, Cloud Run, Azure Functions;
- object storage.

Trade-offs:

| Benefit | Cost |
|---|---|
| No servers to patch or scale; built-in multi-AZ | Less control; provider limits and quotas |
| Pay per use; scale to zero | Can be expensive at steady high volume |
| Faster delivery | Vendor-specific APIs (lock-in); harder local testing |

A reasonable default for most teams is managed data stores and queues, with containers or functions for compute. Self-host only where you have scale, expertise or requirements that justify it.

**Quotas and limits** are a production concern: Lambda concurrency, API rate limits, IP addresses per subnet, load balancer counts. Monitor quota usage and request increases ahead of growth and failover. A disaster-recovery region with default quotas cannot absorb the production load.

## Cloud networking at scale

- **VPC design**: non-overlapping CIDR ranges across all VPCs, regions and on-premises networks, planned years ahead, because peering and routing require it. Use subnets per AZ and tier (public, private, data), with large enough pod address space (Chapter 2).
- **Connectivity**: VPC peering for a few VPCs; transit gateways or hubs (AWS Transit Gateway, Azure Virtual WAN, GCP Network Connectivity Center) for many; **PrivateLink** or Private Service Connect to expose services privately without full network connectivity; Direct Connect, Interconnect or ExpressRoute for dedicated links to data centres.
- **Egress control and cost**: NAT gateways charge per GB processed. Route traffic to cloud services through **VPC endpoints** (S3 gateway endpoints are free), and inspect egress with firewalls where compliance requires it.
- **Zero trust**: authenticate and authorize every request by identity (mTLS, OIDC), not by network location. Use identity-aware proxies for internal tools instead of VPNs (Book 09).

## Cost-aware architecture

Cost is an architectural property, not something to fix afterwards:

- **Data transfer**:
  - inter-region transfer costs about $0.02/GB on AWS;
  - internet egress costs about $0.09/GB at the first tier;
  - cross-AZ transfer is charged in both directions.

  Chatty cross-region and cross-zone designs can cost more than their compute. Keep traffic local, compress it, and cache it at the edge.
- **Commitments**: Savings Plans, Reserved Instances and committed-use discounts for the steady baseline (30–70% off), Spot for flexible work, on-demand for peaks.
- **Storage lifecycle**: tier old objects to infrequent-access and archive classes, delete orphaned snapshots and volumes, and set retention.
- **Right-size managed services**: database instance classes and provisioned IOPS are frequent sources of waste.
- **Unit economics**: cost per order, per active user or per API call, tracked over time, connects engineering decisions to business value (FinOps Foundation practices).

!!! summary "Chapter summary"
    - Failure domains range from process to provider; the most common outage cause is correlated change, so staged rollouts and cells matter as much as replicas.
    - Set RTO and RPO from business impact and choose backup/restore, pilot light, warm standby or active–active per component.
    - Multi-AZ is the production baseline: spread compute with N+zone capacity, zone-redundant databases, caches and queues, and static stability with zonal shift.
    - Multi-region is for regional resilience, latency and residency; data strategy decides it (single writer, multi-writer with conflict resolution, global consensus, or home-region partitioning); route with DNS or anycast load balancers; isolate blast radius with cells and shuffle sharding.
    - Remove hidden shared dependencies (global control planes, simultaneous deploys, certificates, failover tooling, third parties) and test failover regularly.
    - Prefer managed services with attention to quotas; design networks with planned CIDRs, transit hubs, PrivateLink and zero trust; treat data transfer, commitments, storage lifecycle and unit economics as architectural concerns.

!!! exercise "Exercises"
    1. Write RTO and RPO targets for five components of a system you know, justified by business impact, and choose a recovery strategy for each.
    2. Draw your system's dependency graph across zones and regions, and mark every shared dependency that could cause a correlated failure.
    3. Simulate an AZ failure in a test environment (cordon one zone's nodes, fail over the database) and measure the impact on error rate and latency.
    4. Design a multi-region architecture for a payments service with Indian data-residency requirements and explain the consistency choice for each data type.
    5. Estimate the monthly data-transfer cost of your architecture (cross-AZ, cross-region, NAT, egress) and propose two changes to reduce it.
