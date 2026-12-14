# Secrets, Supply Chain, Container and Cloud Security

## Where we are

Chapters 3–5 secured your own code. Most of what runs in production is not your code: npm packages, base images, CI actions, cloud services and their configuration. This chapter covers secrets management, software supply chain security (signing, SBOMs, provenance), container and Kubernetes security, cloud security (IAM, network, logging) and zero trust. It builds on Docker (Book 08, Chapter 3), Kubernetes (Book 08, Chapter 6) and AWS IAM (Book 08, Chapter 5).

Ideas this chapter uses:

- **Secret**: any value that grants access (API keys, database passwords, signing keys); anyone holding it is treated as the owner.
- **SBOM**: a software bill of materials, listing every component and version in an artifact.
- **Signature verification**: checking that an artifact was produced by a trusted builder and not modified (Chapter 2).

## Part 1: Secrets management

### The problem

Leaked secrets (cloud keys, database passwords, API tokens) are one of the most common causes of breaches. Bots scan public GitHub commits for keys **within minutes** of a push. Secrets also leak through logs, error messages, Docker images, CI output, screenshots and chat messages.

### Rules

1. **Never commit secrets** — use `.env` files ignored by Git locally, and secret managers in deployed environments (AWS Secrets Manager / SSM Parameter Store, GCP Secret Manager, Azure Key Vault, HashiCorp Vault, Doppler, 1Password Secrets Automation).
2. **Scan for secrets**: pre-commit hooks (gitleaks, trufflehog), GitHub secret scanning and push protection, CI scans.
3. **Prefer no secrets at all**: workload identity (IAM roles for services, OIDC federation for CI) instead of long-lived access keys.
4. **Short-lived and scoped**: dynamic database credentials (Vault), tokens with minimal permissions and expiry.
5. **Rotate**: on a schedule and immediately after a leak or staff change. Design apps to reload secrets without redeploying when possible.
6. **If a secret leaks**: revoke/rotate it **first**, then investigate usage (cloud audit logs), then clean history (rewriting Git history does not un-leak it — forks and caches exist).

## Part 2: Software supply chain security

### The problem

Your application is mostly other people's code: hundreds of npm packages, base images, GitHub Actions, build tools. Attackers increasingly target this chain:

- **Malicious packages** and **typosquatting** (`reqeusts`, `expresss`).
- **Compromised maintainers** publishing malicious versions of popular packages (real incidents have hit packages with millions of weekly downloads, including self-spreading npm worms that stole tokens and republished infected packages).
- **Dependency confusion**: a public package with the same name as your internal package gets installed instead.
- **Compromised CI actions** or build systems injecting code into artifacts.
- **Protestware/abandonment**: maintainers sabotaging or abandoning packages.

### Defenses

| Layer | Practice |
|---|---|
| **Choosing dependencies** | Prefer few, popular, well-maintained packages; check maintainers, release history, downloads; use the platform/standard library where possible; OpenSSF Scorecard |
| **Installing** | Lock files committed; `npm ci` in CI; disable or review install scripts (`npm config set ignore-scripts true` with explicit allow-lists, pnpm's `onlyBuiltDependencies`); scoped private registries to prevent dependency confusion |
| **Updating** | Renovate/Dependabot with grouped updates, a **minimum release age** (e.g., wait a few days before adopting new versions — most malicious versions are detected and removed quickly), review changelogs for major updates |
| **Scanning** | `npm audit`, OSV-Scanner, Snyk, Socket (behavioral analysis of packages), GitHub Dependabot alerts |
| **CI/CD** | Pin third-party actions to commit SHAs; least-privilege `GITHUB_TOKEN` permissions; no secrets exposed to pull requests from forks; protected branches and environments; ephemeral runners |
| **Artifacts** | Generate an **SBOM** (CycloneDX/SPDX) per build; sign images (Sigstore **cosign**); verify signatures at deploy (admission policies); build provenance (**SLSA** levels) |
| **Runtime** | Least privilege so a compromised dependency can do limited damage; egress restrictions; monitoring |

## Part 3: Container security

- **Minimal base images** (distroless, slim) → fewer vulnerabilities and no shell for attackers.
- **Rebuild regularly** to pick up base image patches; scan images in CI and in registries (Trivy, Grype, ECR scanning).
- **Run as non-root**, drop Linux capabilities, `readOnlyRootFilesystem`, `allowPrivilegeEscalation: false`, seccomp profiles (Kubernetes Pod Security Standards "restricted").
- **No secrets in images or build args**; use runtime injection.
- **Never mount the Docker socket** into containers (it gives root on the host).
- **Resource limits** to contain runaway or abused containers.
- Runtime detection (Falco) for suspicious behavior (shells spawned in containers, unexpected network connections).

!!! challenge "Checkpoint: find leaked secrets"
    Run a secret scanner (gitleaks or trufflehog) over a repository's full history, and an image scanner (Trivy or Grype) over one of your images. You are ready to continue if you have a list of findings with an action for each (rotate, remove, upgrade, accept with reason).

## Part 4: Kubernetes security essentials

- **RBAC** with least privilege; no cluster-admin for apps or CI; separate namespaces per team/app.
- **Network Policies**: default deny; allow only required pod-to-pod traffic.
- **Pod Security Admission** (restricted profile) or Kyverno/OPA policies: block privileged pods, hostPath mounts, root containers, unsigned images.
- **Secrets**: enable encryption at rest; sync from external secret managers; limit who can read Secrets (reading a Secret = having it).
- **Keep clusters updated**; restrict API server access (private endpoint or IP allow-lists); audit logs.
- Workload identity (IRSA/Pod Identity on EKS, Workload Identity on GKE) instead of node-wide cloud credentials.

## Part 5: Cloud security

The most common cloud breaches are **misconfigurations** and **stolen credentials**, not exotic attacks.

| Area | Practice |
|---|---|
| **Identity** | SSO + MFA for humans; no root usage; roles over keys; least-privilege policies (use IAM Access Analyzer); permission boundaries; review unused permissions |
| **Accounts** | Separate accounts for prod/staging/dev/security logs; guardrails with Service Control Policies (e.g., deny disabling CloudTrail, deny public S3) |
| **Storage** | S3 Block Public Access at the account level; encryption by default; bucket policies reviewed; presigned URLs for sharing |
| **Network** | Private subnets for apps and data; security groups with minimal ingress; no 0.0.0.0/0 on SSH/DB ports — use SSM Session Manager instead of SSH bastions; VPC endpoints |
| **Instance metadata** | Enforce IMDSv2 (mitigates SSRF credential theft) |
| **Logging & detection** | CloudTrail in all regions to a separate locked account; GuardDuty; Security Hub / Config rules; alerts on root login, IAM changes, unusual API calls |
| **Data** | KMS encryption; backups in separate accounts; deletion protection; data classification |
| **Posture management** | CSPM tools (AWS Security Hub, Prowler, Wiz, Orca) continuously check configuration against benchmarks (CIS) |
| **Cost as a security signal** | Sudden cost spikes may indicate compromised credentials used for crypto mining |

## Part 6: Zero trust (concept)

Traditional "castle and moat" security trusted anything inside the corporate network. **Zero trust** removes implicit trust based on network location: every request is authenticated, authorized and encrypted, based on identity and device posture — whether it comes from inside or outside. In practice: SSO with strong MFA for all internal tools, identity-aware proxies (instead of VPN-only access), mTLS between services, least privilege, and continuous monitoring.

## What comes next

The last chapter covers two topics: a new class of applications with their own risks (LLM and agent applications), and how to build security into the whole development lifecycle so it does not depend on heroics. Chapter 7 covers both.

!!! summary "Chapter summary"
    - Secrets: never in code; secret managers; scanning; workload identity; short-lived and rotated; revoke first when leaked.
    - Supply chain: careful dependency choice, lock files, controlled install scripts, delayed updates, scanning, pinned CI actions, SBOMs, signed artifacts, provenance.
    - Containers: minimal images, non-root, read-only, no secrets, scanned and rebuilt.
    - Kubernetes: RBAC, network policies, pod security, protected secrets, workload identity.
    - Cloud: identity hygiene, account separation and guardrails, no public storage, private networks, IMDSv2, CloudTrail/GuardDuty, posture management.
    - Zero trust: trust identities and devices, not networks.

!!! exercise "Exercises"
    1. Add gitleaks as a pre-commit hook and a CI step; test it with a fake key.
    2. Configure Renovate with a minimum release age and grouped updates for your project.
    3. Run Prowler (or Security Hub) against a test AWS account and fix three high-severity findings.
    4. Write a Kubernetes NetworkPolicy that allows only the API pods to reach the database pods.

!!! quiz "Quiz"
    1. A secret was committed and pushed 6 months ago, then removed. What is the correct response, in order?
    2. A GitHub Action is referenced as `uses: some-org/action@v2`. What supply chain risk does this carry, and what is safer?
    3. A container runs as root with `--privileged`. What can an attacker who exploits the app do?
    4. An S3 bucket with customer files is accidentally made public. Which two AWS controls would have prevented it?
    5. Explain zero trust in one sentence, and give one concrete change it implies for an internal admin tool.
