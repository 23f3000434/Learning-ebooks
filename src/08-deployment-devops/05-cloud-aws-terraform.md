# The Cloud, AWS Core Services and Infrastructure as Code

## Where we are

Chapter 4 automated deployments to servers. This chapter is about where those servers, networks and databases come from: the cloud. Using AWS as the example, it covers regions and zones, IAM (who can do what), VPC networking, the core services, a reference architecture for a containerised web app, infrastructure as code with Terraform, and cost management.

Ideas this chapter uses:

- **Availability zone**: a separate data centre (or group) within a region, with independent power and networking; spreading across zones survives one zone's failure.
- **Least privilege**: granting each identity only the permissions it needs (Book 05, Chapter 6).
- **Declarative configuration**: describing the desired end state and letting a tool work out the changes, rather than listing steps.

## The problem

A single VPS cannot survive a data-center failure, cannot scale on demand, and makes you manage backups, patches and hardware yourself. **Cloud providers** offer hundreds of managed building blocks — compute, databases, storage, networking, queues — billed by usage, across many regions. Knowing the core services and how they fit together lets you build production systems without running hardware.

## First principle: rent building blocks, and choose how much you manage

```text
 More control, more work                                          Less control, less work
 ─────────────────────────────────────────────────────────────────────────────────────►
  IaaS (VMs: EC2)  →  Containers (ECS/EKS)  →  Serverless containers (Fargate, Cloud Run)
                   →  PaaS (Elastic Beanstalk, Render, Railway, Fly.io, Heroku)
                   →  Functions (Lambda)  →  SaaS (managed auth, search, email)
```

**Shared responsibility model**: the provider secures the cloud (hardware, data centers, hypervisors); **you** secure what you put **in** the cloud (configuration, access, data, code, patching your VMs).

The big three: **AWS** (largest), **Microsoft Azure**, **Google Cloud (GCP)**. Concepts map across them. This chapter uses AWS names.

## Global infrastructure

- **Region**: a geographic area (e.g., `ap-south-1` Mumbai, `us-east-1` N. Virginia). Choose near users and for data-residency rules.
- **Availability Zone (AZ)**: one or more isolated data centers within a region, with independent power and networking. Run production across **at least two AZs**.
- **Edge locations**: CDN points of presence (CloudFront).

## Identity and Access Management (IAM) — the most important service

Every API call to AWS is authorized by IAM.

- **Users** (people, discouraged for daily use), **roles** (assumed by services, CI, or people via SSO), **policies** (JSON documents allowing/denying actions on resources).
- **Least privilege**: grant only the actions and resources needed.

```json
{
  "Version": "2012-10-17",
  "Statement": [{
    "Effect": "Allow",
    "Action": ["s3:PutObject", "s3:GetObject"],
    "Resource": "arn:aws:s3:::shop-uploads-prod/*"
  }]
}
```

Rules: enable MFA on the root account and lock it away; use **IAM Identity Center (SSO)** for humans; give workloads **roles** (EC2 instance profiles, ECS task roles, EKS IRSA/Pod Identity) instead of access keys; use OIDC from CI; turn on **CloudTrail** (audit log of every API call); separate **accounts** for prod, staging and dev with AWS Organizations.

## Networking: VPC

A **VPC** (Virtual Private Cloud) is your private network in a region.

```text
VPC 10.0.0.0/16 (ap-south-1)
 ├── AZ a: public subnet 10.0.1.0/24  (load balancer, NAT gateway)
 │         private subnet 10.0.11.0/24 (app containers)
 │         db subnet 10.0.21.0/24       (RDS)
 ├── AZ b: public 10.0.2.0/24 / private 10.0.12.0/24 / db 10.0.22.0/24
 Internet Gateway ◄── public subnets
 NAT Gateway (in public subnet) ◄── private subnets' outbound internet access
```

- **Public subnets**: resources reachable from the internet (load balancers).
- **Private subnets**: app servers and databases — no direct inbound internet access.
- **Security groups**: stateful firewalls per resource ("the DB accepts 5432 only from the app's security group").
- **NAT gateway** for outbound internet from private subnets (note: NAT data processing costs can surprise you; use VPC endpoints for S3/DynamoDB).

## Core services map

| Need | AWS service | Notes |
|---|---|---|
| Virtual machines | **EC2** | Instance types (t, m, c, r families; Graviton ARM is cheaper), auto scaling groups |
| Containers | **ECS** (simple AWS-native orchestrator) on **Fargate** (serverless) or EC2; **EKS** (managed Kubernetes) | ECS+Fargate is the simplest production container platform on AWS |
| Functions | **Lambda** | Event-driven, pay per request; limits on duration (15 min) |
| Load balancing | **ALB** (HTTP), **NLB** (TCP/UDP) | With ACM certificates |
| Relational DB | **RDS** (PostgreSQL, MySQL), **Aurora** | Multi-AZ, automated backups, read replicas, point-in-time recovery |
| Key-value / NoSQL | **DynamoDB** | Serverless, single-digit ms at any scale; design by access patterns |
| Cache | **ElastiCache** (Redis/Valkey, Memcached) | |
| Object storage | **S3** | Storage classes, lifecycle rules, versioning, block public access |
| CDN | **CloudFront** | + WAF, Shield for DDoS |
| DNS | **Route 53** | Health checks, latency/geo routing |
| Certificates | **ACM** | Free TLS for AWS load balancers/CloudFront |
| Queues & events | **SQS**, **SNS**, **EventBridge**, **Kinesis**, **MSK** (Kafka) | |
| Workflows | **Step Functions** | |
| Secrets & config | **Secrets Manager**, **SSM Parameter Store**, **KMS** (encryption keys) | |
| Observability | **CloudWatch** (logs, metrics, alarms), **X-Ray** / ADOT (traces) | |
| Container registry | **ECR** | |
| Email | **SES** | |
| AI | **Bedrock** (managed foundation models), SageMaker | Book 10 |

## A reference architecture: containerized web app on AWS

```text
 Users ─► Route 53 ─► CloudFront (+ WAF) ──static assets──► S3 (web build)
                          │
                          └─/api/*─► ALB (public subnets, HTTPS via ACM)
                                      │
                        ECS Fargate service "api" (private subnets, 2+ AZs, autoscaling)
                        ECS Fargate service "worker" (consumes SQS)
                                      │
             RDS PostgreSQL Multi-AZ (db subnets) · ElastiCache Redis · S3 uploads bucket
             Secrets Manager (DB password) · CloudWatch logs/alarms · SQS queues
```

!!! challenge "Checkpoint: infrastructure from code"
    Write Terraform for a VPC with public and private subnets in two availability zones, a security group allowing HTTPS only from the internet to a load balancer, and an S3 bucket with public access blocked. Run `terraform plan` and `apply`, then `destroy`. You are ready to continue if `plan` after `apply` shows no changes and nothing was created by clicking in the console.

## Infrastructure as Code (IaC)

Clicking in the console is fine for learning, but production infrastructure must be **code**: reviewable, versioned, repeatable across environments, and recoverable. Tools: **Terraform/OpenTofu** (multi-cloud, most popular), **AWS CDK** (TypeScript/Python), **Pulumi** (general-purpose languages), **CloudFormation**.

### Terraform basics

```hcl
# main.tf
terraform {
  required_providers { aws = { source = "hashicorp/aws", version = "~> 5.0" } }
  backend "s3" {                       # remote state with locking
    bucket = "acme-terraform-state"
    key    = "shop/prod/terraform.tfstate"
    region = "ap-south-1"
    use_lockfile = true
  }
}

provider "aws" { region = "ap-south-1" }

resource "aws_s3_bucket" "uploads" {
  bucket = "acme-shop-uploads-prod"
}

resource "aws_s3_bucket_public_access_block" "uploads" {
  bucket                  = aws_s3_bucket.uploads.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_db_instance" "main" {
  identifier              = "shop-prod"
  engine                  = "postgres"
  engine_version          = "17"
  instance_class          = "db.t4g.medium"
  allocated_storage       = 50
  multi_az                = true
  db_subnet_group_name    = aws_db_subnet_group.main.name
  vpc_security_group_ids  = [aws_security_group.db.id]
  username                = "shop"
  manage_master_user_password = true          # password stored in Secrets Manager
  backup_retention_period = 14
  deletion_protection     = true
  storage_encrypted       = true
}
```

```bash
terraform init
terraform plan        # show what will change — review this like code
terraform apply
```

Concepts: **providers** (APIs), **resources** (things to create), **data sources** (read existing things), **variables/outputs**, **modules** (reusable groups, e.g., the community VPC module), **state** (Terraform's record of what exists — store remotely with locking, never edit by hand, protect it since it may contain secrets).

Practices: run `plan` in CI on PRs and `apply` after merge; separate state per environment; use modules for repeated patterns; tag all resources (owner, env, cost center); prevent destruction of critical resources (`prevent_destroy`, deletion protection).

## Cost management

Cloud bills grow silently. Habits:

- **Budgets and alerts** from day one (AWS Budgets).
- **Tag** everything; review Cost Explorer by tag monthly.
- **Right-size**: most instances are over-provisioned; check utilization.
- **Commitments** (Savings Plans, Reserved Instances) for steady baseline usage; **Spot** instances for interruptible workers (up to ~70–90% cheaper).
- Watch hidden costs: NAT gateway data, cross-AZ and internet egress, idle load balancers, unattached volumes, old snapshots, verbose logs (CloudWatch ingestion), and expensive managed services left running in dev.
- Turn off non-production environments at night.

## Choosing a platform (honest guidance)

| Stage | Good choice |
|---|---|
| Learning, side projects, early startup | A VPS with Docker Compose, or PaaS (Render, Railway, Fly.io); Vercel/Netlify for frontends; managed Postgres (Neon, Supabase, RDS) |
| Growing product, small team | AWS ECS Fargate or Google Cloud Run + managed DB + IaC |
| Many services, platform team, multi-cloud needs | Kubernetes (EKS/GKE/AKS) with GitOps |

Do not adopt Kubernetes because it is popular; adopt it when its benefits outweigh its operational cost.

## What comes next

Cloud services and Terraform give you machines, networks and managed databases. Running many containers across many machines, with scaling, self-healing and rolling updates, needs an orchestrator. Chapter 6 introduces Kubernetes.

!!! summary "Chapter summary"
    - Cloud = rented managed building blocks; shared responsibility for security.
    - Regions and AZs; production spans ≥ 2 AZs.
    - IAM least privilege, roles over keys, SSO, MFA, CloudTrail, separate accounts.
    - VPC with public/private/db subnets and security groups.
    - Core AWS services for compute, data, storage, networking, messaging, secrets and observability.
    - Infrastructure as code with Terraform: plan/apply in CI, remote locked state, modules.
    - Manage costs actively; choose the simplest platform that fits.

!!! exercise "Exercises"
    1. With Terraform, create a private S3 bucket with versioning and a lifecycle rule; destroy it afterwards.
    2. Draw the VPC and service architecture for your API on AWS; list every security group rule.
    3. Set an AWS Budget alert at a small amount on your account.

!!! quiz "Quiz"
    1. An application on EC2 needs to read one S3 bucket. Why is an IAM role better than an access key in an environment variable, and what should the policy allow?
    2. Why are databases placed in private subnets, and how do they reach the internet for updates (if needed)?
    3. Two engineers run `terraform apply` at the same time on the same state. What can go wrong, and what prevents it?
    4. A monthly bill shows ₹40,000 of NAT gateway data processing. Name two ways to reduce it.
    5. When is a PaaS (for example Render, Railway or Cloud Run) a better choice than building on raw AWS services?
