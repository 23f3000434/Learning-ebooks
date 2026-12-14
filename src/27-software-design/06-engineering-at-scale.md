# Engineering at Scale: Codebases, Reviews, Documentation and Team Structure

## The problem

At 5 engineers, everyone knows the whole codebase. At 50, nobody does. At 500, a change in a shared library can break 300 services. Builds take 40 minutes, code review queues for days, and the same problem is solved six different ways. Design at scale is not only about classes and services. It is also about repository structure, build systems, review practices, documentation and team boundaries, which together decide how fast an organization can change its software.

## First principle: the structure of the organization and its tooling shapes the structure of the software, so design teams, repositories, ownership and feedback loops as deliberately as code

## Conway's law and team topologies

Melvin Conway (1968): "Organizations which design systems are constrained to produce designs which are copies of the communication structures of these organizations." Three teams building a compiler produce a three-pass compiler.

Use it deliberately (the **inverse Conway manoeuvre**): shape teams to match the architecture you want. *Team Topologies* (Skelton and Pais) names four team types:

| Team type | Purpose |
|---|---|
| **Stream-aligned** | Owns a slice of business value end to end (checkout, search, onboarding) |
| **Platform** | Provides internal services that reduce stream-aligned teams' cognitive load (deployment, observability, data platform) as self-service products |
| **Enabling** | Helps other teams adopt new capabilities (performance, security, testing), then moves on |
| **Complicated-subsystem** | Owns parts requiring deep specialist knowledge (video codec, pricing optimization, ML ranking) |

Interaction modes are collaboration (temporary, close work), X-as-a-service (a clear API and docs) and facilitating. Size teams to their **cognitive load**: a team that owns 14 services in 5 languages cannot operate any of them well.

**Ownership** must be explicit. Every service, module, data set and alert has an owning team, recorded in the code: `CODEOWNERS` files, service catalogs such as Backstage (`catalog-info.yaml`), and alert routing. Orphaned code decays.

## Monorepo or polyrepo

| | Monorepo (one repository for many projects) | Polyrepo (one repository per service/library) |
|---|---|---|
| Atomic cross-project changes | Yes: change a library and all its users in one commit | No: publish a version, then update each consumer |
| Dependency versions | One version of each dependency ("one version rule") | Each repo chooses; drift and diamond conflicts |
| Code discovery and reuse | Easy: search everything | Harder |
| Tooling needs | Build system that builds/tests only what changed; scalable VCS | Standard tools per repo |
| Access control | Coarser (path-based) | Per-repo |
| Examples | Google, Meta, Uber, Stripe (large parts), many JS orgs with Nx/Turborepo | Many organizations with microservices |

Monorepos need **build systems that understand the dependency graph**: Bazel, Buck2, Pants, Nx, Turborepo, Gradle with configuration and build caches. They compute affected targets and fetch results of identical builds from **remote caches**. A change to one service then builds and tests only that service and its dependents, not the whole repository.

```bash
# Nx: run tests only for projects affected by changes relative to main
npx nx affected -t test --base=origin/main

# Bazel: build and test everything depending on a changed library, with remote cache
bazel test --remote_cache=grpcs://cache.internal:443 $(bazel query 'rdeps(//..., //libs/money:money)')
```

Either approach works with good tooling. Problems come from mixing them badly, for example 200 repos with copy-pasted CI configuration and no dependency updates, or a monorepo with a naive build that runs everything on every change.

## Dependency management

- **Lockfiles** for reproducible builds: `package-lock.json`, `pnpm-lock.yaml`, `poetry.lock`/`uv.lock`, `Cargo.lock`, Gradle lockfiles.
- **Automated updates**: Renovate or Dependabot, with grouped minor updates and auto-merge when tests pass. Small, frequent updates are much cheaper than a yearly big-bang upgrade.
- **Semantic versioning** for libraries: MAJOR for breaking changes, MINOR for additive changes, PATCH for fixes. Breaking changes in internal libraries need migration codemods or deprecation periods.
- **Supply-chain security** (Book 09): pin versions, check vulnerabilities (OSV, `npm audit`, Trivy), produce SBOMs, verify provenance (Sigstore, SLSA), and review new dependencies for maintenance health and size.
- **Shared libraries vs duplication across services**: share stable technical code such as logging, auth clients and the RPC framework. Avoid sharing domain models between services, because that couples their release cycles.

## Code review

Code review catches defects, spreads knowledge and keeps the codebase consistent. Research at Microsoft and Google found that its main benefits are knowledge transfer and maintainability, more than bug finding.

Practices that make review effective:

- **Small changes.** Review quality drops sharply on large diffs. Aim for under ~400 changed lines. Stack dependent PRs (Graphite, `git town`, Sapling, or GitHub stacked PRs) instead of making one huge PR.
- **A clear description**: what changed, why, how it was tested, risks and rollout plan, plus screenshots for UI changes.
- **Automate the trivial**: formatting (Prettier, gofmt, Black/Ruff), linting, type checks, tests and security scans run in CI before human review. Humans should not comment on whitespace.
- **Review for**: correctness and edge cases, design fit (does it belong here, is it consistent), tests (do they test behaviour, would they catch a regression), readability and naming, security (input validation, authorization, secrets), performance in hot paths, and observability (logs, metrics for new failure modes).
- **Tone**: comment on code, not people. Distinguish blocking issues from suggestions ("nit:", "optional:"). Explain why. Approve with minor comments rather than forcing another round.
- **Turnaround**: review within hours, not days. Slow reviews push authors toward large PRs, which makes reviews slower still. Google's guideline is to respond within one business day at most.

AI-assisted review catches common issues, and AI-written code needs the same review as human code, with extra attention to plausible-looking but wrong logic, hallucinated APIs and missing edge cases (Book 11).

## Documentation that stays useful

Documentation decays unless it is close to the code and has an owner. The **Diátaxis** framework separates four kinds, which should not be mixed:

| Kind | Purpose | Example |
|---|---|---|
| Tutorials | Learning by doing | "Build your first service on our platform" |
| How-to guides | Accomplish a specific task | "Rotate the database credentials" |
| Reference | Precise technical description | API reference generated from OpenAPI, configuration options |
| Explanation | Understanding and background | "Why we use event sourcing for the ledger" |

Practical setup:

- **README per service or module**: purpose, owner, how to run locally, how to test, how to deploy, dashboards and runbooks.
- **Docs as code**: Markdown in the repository, reviewed in PRs, published automatically (MkDocs, Docusaurus, Backstage TechDocs).
- **ADRs** for decisions and **C4 diagrams** for structure (Chapter 4).
- **Runbooks** for every alert: what it means, how to diagnose, how to mitigate (Book 08).
- **Design documents (RFCs)** for significant changes: context, goals and non-goals, proposed design, alternatives, risks, rollout and testing plan, open questions. Circulate the document before implementing. A one-hour review of a design document saves weeks of building the wrong thing.

## Coding standards and consistency

Consistency reduces cognitive load more than any individual style choice. Encode standards in tools rather than in wiki pages:

- formatters and linters with shared configuration (enforced in CI and pre-commit hooks);
- architecture tests (Chapter 4);
- **golden paths**, also called paved roads: service templates with logging, metrics, tracing, health checks, CI/CD and security defaults built in. A new service starts correct (Backstage software templates, cookiecutter, `create-*` tools).
- error-handling, logging and API conventions (for example Google's API Improvement Proposals, Zalando's REST guidelines) adopted once and referenced.

## Measuring engineering effectiveness

The **DORA metrics** (from the *Accelerate* research) correlate with organizational performance:

| Metric | Elite performers (approximate) |
|---|---|
| Deployment frequency | On demand, multiple times per day |
| Lead time for changes (commit → production) | Less than a day |
| Change failure rate | ~5–15% |
| Time to restore service | Less than an hour |

These measure the delivery system, not individuals. Using them to rank engineers destroys their value, because people optimize the number instead of the outcome. The SPACE framework adds satisfaction, collaboration and flow. Improvement levers include small batches, trunk-based development, fast CI (under ~10 minutes), automated testing and deployment, feature flags, and loosely coupled architecture.

## Trunk-based development

Engineers integrate small changes into the main branch at least daily. Unfinished work is hidden behind feature flags or built through branch-by-abstraction. There are no long-lived feature branches. This avoids painful merges, keeps CI meaningful and enables continuous delivery. It requires fast, reliable tests and review turnaround measured in hours.

**Branch by abstraction** replaces a component gradually on trunk:

1. Introduce an interface in front of the old implementation.
2. Build the new implementation behind it.
3. Switch callers to it with a flag.
4. Delete the old implementation.

!!! summary "Chapter summary"
    - Conway's law ties software structure to team structure; design teams (stream-aligned, platform, enabling, complicated-subsystem) and explicit ownership deliberately, sized to cognitive load.
    - Monorepos give atomic changes and one version of dependencies but need graph-aware builds with remote caching (Bazel, Nx, Turborepo); polyrepos need strong automation.
    - Manage dependencies with lockfiles, automated small updates, semantic versioning, supply-chain checks, and no shared domain models between services.
    - Effective code review: small stacked PRs, clear descriptions, automated trivia, focus on correctness, design, tests, security and observability, kind tone, fast turnaround.
    - Documentation by Diátaxis type, docs as code, ADRs, C4, runbooks and design documents reviewed before building.
    - Encode standards in tools and golden paths; measure delivery with DORA (not individuals); practise trunk-based development with feature flags and branch by abstraction.

!!! summary "Book 27 summary"
    You can now reason about design in terms of complexity, coupling, cohesion and information hiding; apply SOLID and design patterns where they solve real problems and recognize anti-patterns; model domains with value objects, entities, aggregates, events and bounded contexts; choose among layered, hexagonal, modular-monolith, microservice, event-driven and serverless architectures against quality attributes and document them with C4 and ADRs; evolve APIs, event schemas and databases without downtime and refactor legacy code safely; and organize repositories, reviews, documentation and teams so large codebases stay healthy. Next: **Book 28 — Big Data and Data Engineering**.

!!! exercise "Exercises"
    1. Draw your organization's teams and the services they own; identify mismatches with Conway's law and propose a change.
    2. Set up a small monorepo with Nx or Turborepo (or Bazel) containing two apps and a shared library; make CI test only affected projects with a remote cache.
    3. Configure Renovate for a repository with grouped updates and auto-merge for patch versions.
    4. Write a design document (RFC) for a real feature with goals, non-goals, alternatives, rollout and risks; get it reviewed before coding.
    5. Measure the four DORA metrics for your team from CI/CD and incident data over the last quarter and choose one improvement.
