# CI/CD: Automated Testing, Building and Releasing

## Where we are

Chapter 3 made the app a reproducible image. This chapter automates the path from a commit to production: continuous integration (tests, linting, builds on every change), continuous delivery (deploying the same image through environments), deployment strategies that limit damage (rolling, blue-green, canary), rollbacks and GitOps. It builds on Git workflows from Book 00, Chapter 10 and tests from Books 02 and 05.

Ideas this chapter uses:

- **Pipeline**: an automated sequence of jobs (test, build, scan, deploy) triggered by repository events.
- **Artifact**: the output of a build, such as a container image, that is promoted unchanged between environments.
- **DORA metrics**: deployment frequency, lead time for changes, change failure rate and time to restore service, which measure delivery performance.

## The problem

Manual releases are slow, error-prone and scary: someone forgets to run tests, builds from the wrong branch, or skips a migration. Teams that release rarely release big batches of changes — harder to test and harder to roll back. High-performing teams deploy **small changes many times per day**, safely. Automation makes that possible.

## First principle: every change goes through the same automated path to production

- **Continuous Integration (CI)**: every push/pull request is automatically built and tested; changes merge to the main branch frequently.
- **Continuous Delivery (CD)**: every change that passes CI is **deployable**; release to production is one click.
- **Continuous Deployment**: every change that passes all checks goes to production automatically.

```text
 commit ─► PR ─► CI: install → lint → typecheck → unit/integration tests → build image → scan
              ─► review + preview environment
 merge to main ─► build & push image (tagged with commit SHA) ─► deploy to staging ─► smoke/E2E tests
              ─► deploy to production (progressive: canary → full) ─► verify metrics ─► done (or auto-rollback)
```

## The DORA metrics

Research (DORA, *Accelerate*) identified four metrics that predict software delivery performance:

| Metric | Elite teams (approx.) |
|---|---|
| **Deployment frequency** | On demand (multiple per day) |
| **Lead time for changes** (commit → production) | Less than a day |
| **Change failure rate** | Low (single-digit to ~15%) |
| **Time to restore service** | Less than an hour |

Speed and stability are not trade-offs: small, frequent, automated releases improve both.

## GitHub Actions: a complete pipeline

```yaml
# .github/workflows/ci.yml
name: CI
on:
  pull_request:
  push:
    branches: [main]

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:17
        env: { POSTGRES_PASSWORD: test, POSTGRES_DB: test }
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres" --health-interval 5s --health-retries 10
      redis:
        image: redis:7
        ports: ["6379:6379"]
    env:
      DATABASE_URL: postgres://postgres:test@localhost:5432/test
      REDIS_URL: redis://localhost:6379
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with: { node-version: 22, cache: npm }
      - run: npm ci
      - run: npm run lint
      - run: npm run typecheck
      - run: npm run migrate
      - run: npm test -- --coverage

  build:
    needs: test
    if: github.ref == 'refs/heads/main'
    runs-on: ubuntu-latest
    permissions: { contents: read, packages: write, id-token: write }
    outputs:
      image: ghcr.io/${{ github.repository }}:${{ github.sha }}
    steps:
      - uses: actions/checkout@v4
      - uses: docker/setup-buildx-action@v3
      - uses: docker/login-action@v3
        with: { registry: ghcr.io, username: ${{ github.actor }}, password: ${{ secrets.GITHUB_TOKEN }} }
      - uses: docker/build-push-action@v6
        with:
          push: true
          tags: ghcr.io/${{ github.repository }}:${{ github.sha }}
          cache-from: type=gha
          cache-to: type=gha,mode=max
      - name: Scan image
        uses: aquasecurity/trivy-action@0.28.0
        with:
          image-ref: ghcr.io/${{ github.repository }}:${{ github.sha }}
          severity: CRITICAL,HIGH
          exit-code: "1"

  deploy-staging:
    needs: build
    runs-on: ubuntu-latest
    environment: staging
    steps:
      - run: ./scripts/deploy.sh staging ${{ needs.build.outputs.image }}
      - run: ./scripts/smoke-test.sh https://staging.example.com

  deploy-production:
    needs: [build, deploy-staging]
    runs-on: ubuntu-latest
    environment: production          # requires manual approval configured in repo settings
    steps:
      - run: ./scripts/deploy.sh production ${{ needs.build.outputs.image }}
```

(Pin third-party actions to versions you trust — ideally to full commit SHAs, Book 09.)

### Pipeline best practices

1. **Fast feedback**: PR checks in under ~10 minutes. Parallelize jobs; cache dependencies; run only affected tests in monorepos.
2. **Build once, deploy many**: the same image (tagged by commit SHA) goes to staging and production. Never rebuild per environment; configuration comes from the environment.
3. **Immutable, traceable artifacts**: every running version maps to a commit.
4. **Secrets** in the CI system's secret store, scoped per environment; prefer **OIDC federation** (CI gets short-lived cloud credentials) over long-lived access keys.
5. **Protected main branch**: required reviews and status checks; no direct pushes.
6. **Migrations as a pipeline step** before (or as part of) deployment — and backward compatible so old and new code can run during the rollout.
7. **Flaky tests are bugs**: quarantine and fix them; a pipeline nobody trusts gets bypassed.

## Branching strategies

| Strategy | How | Fit |
|---|---|---|
| **Trunk-based development** | Short-lived branches (hours to 1–2 days) merged to `main` frequently; incomplete features behind flags | Recommended for most teams; enables CI/CD |
| **GitHub flow** | Feature branch → PR → merge to main → deploy | Simple, close to trunk-based |
| **Git flow** | develop, release, hotfix branches | Versioned software with scheduled releases; heavy for web apps |

## Environments

- **Local** (Docker Compose), **preview** (per pull request — Vercel/Netlify do this for frontends; ephemeral backend environments in Kubernetes namespaces), **staging** (production-like, shared), **production**.
- Keep them as similar as possible (same images, infrastructure code, config shape); differences only in scale and secrets.
- Seed staging with realistic but **anonymized** data — never copy raw production personal data into lower environments.

!!! challenge "Checkpoint: a pipeline from commit to staging"
    Create a GitHub Actions workflow that, on every pull request, installs dependencies with caching, runs lint and tests, and builds the Docker image; and on merge to `main`, pushes the image tagged with the commit SHA and deploys it to a staging environment. You are ready to continue if a failing test blocks the merge and the staging deployment shows the exact SHA that was merged.

## Deployment strategies

| Strategy | How | Rollback | Cost/complexity |
|---|---|---|---|
| **Recreate** | Stop old, start new | Redeploy old | Downtime; only for dev |
| **Rolling update** | Replace instances a few at a time, health-checking each | Roll back progressively | Default in Kubernetes/ECS; old and new versions run together briefly |
| **Blue-green** | Run the full new version (green) beside old (blue), switch traffic at once | Switch back instantly | Double capacity during deploy |
| **Canary** | Send a small % of traffic to the new version, watch metrics, increase gradually | Shift traffic back | Needs traffic splitting + good metrics; best risk reduction |
| **Feature flags** | Deploy code dark; enable per user/percentage | Flip the flag | Flag management discipline |

**Automated canary analysis**: compare error rate and latency of canary vs baseline; abort automatically on regression (Argo Rollouts, Flagger, AWS CodeDeploy, Spinnaker).

### Database changes and deployments

Because old and new code run at the same time during rolling/canary deploys, every schema change must work with **both** versions: the **expand–contract** pattern (Book 05). Never deploy a migration that drops or renames something the current code uses.

## Rollbacks and roll-forwards

- Keep previous images; rollback = deploy the previous tag (one command or button).
- Practice rollbacks — an untested rollback path fails when you need it.
- Data migrations may not be reversible; prefer **roll-forward** fixes for data issues, and keep migrations additive.

## GitOps

In **GitOps**, the desired state of every environment (which image version, how many replicas, config) lives in a Git repository; an agent in the cluster (**Argo CD**, **Flux**) continuously makes reality match Git. Deploying = merging a PR that changes the image tag. Benefits: audit trail, easy rollback (git revert), drift detection.

## What comes next

Pipelines deploy images to servers. Running many servers, networks, databases and load balancers by clicking in a console does not scale and cannot be reviewed. Chapter 5 covers the cloud (with AWS as the example) and infrastructure as code with Terraform.

!!! summary "Chapter summary"
    - CI builds and tests every change; CD makes every passing change deployable or deploys it automatically.
    - DORA metrics: deploy frequently, short lead time, low change failure rate, fast recovery.
    - Pipelines: lint, typecheck, test against real services, build one immutable image per commit, scan, deploy staging, verify, deploy production with approval or automation.
    - Trunk-based development with feature flags.
    - Rolling, blue-green, canary strategies; backward-compatible migrations; practiced rollbacks; GitOps for declarative environments.

!!! exercise "Exercises"
    1. Create the GitHub Actions pipeline above for your API (tests with Postgres service, image build, scan).
    2. Add a deploy job that SSHes to your VPS and runs `docker compose pull && docker compose up -d` with the new image tag.
    3. Simulate a bad release (an endpoint returns 500) and practice rolling back within 5 minutes.

!!! quiz "Quiz"
    1. Why should the same image built once be deployed to staging and production, instead of building again for production?
    2. A canary at 5% shows error rate 0.4% versus 0.3% for the stable version. What should automated analysis decide, and what information does it need?
    3. A deploy included a database migration that dropped a column. Why can rolling back the code not fix this, and what process prevents it?
    4. Blue-green versus rolling deployment: give one advantage of each.
    5. A team deploys once a month with a 30% change failure rate. Which DORA practices would you change first?
