# Git Workflow, Pull Requests and Code Review

## Where we are

Chapter 2 made code readable and changeable. This chapter covers how a team combines changes safely: trunk-based branching with small pull requests, good commits, pull request descriptions, kind and rigorous code review, issue tracking, documentation that lives with the code and monorepos. It builds on Git fundamentals from Book 00, Chapter 10.

Ideas this chapter uses:

- **Branch and merge**: parallel lines of commits joined back together (Book 00, Chapter 10).
- **CI check**: an automated build and test run on every pull request (Book 08, Chapter 4).
- **Feature flag**: a switch that hides unfinished work in `main` until it is ready (Book 03, Chapter 2).

## The problem

When several people (and agents) change the same codebase, chaos follows without shared habits: giant branches that cannot be merged, commit messages like "fix" and "final2", broken main branches, and reviews that either rubber-stamp everything or block for weeks. Good collaboration practices keep the codebase always releasable and make history useful.

## First principle: keep main always working, and integrate small changes often

## Branching strategy

**Trunk-based development** with short-lived branches is the default for most teams today:

```text
main ─●───●───●───●───●───●──►   (always deployable; protected)
       \     /  \   /
        ●───●    ●─●             feature branches live hours to a few days
```

- Branch from `main`, keep the branch small, open a PR early, merge within a day or two.
- Unfinished features hide behind **feature flags** rather than living on long branches (Chapter 5).
- Long-lived release branches are only for products that ship versioned releases (mobile apps, libraries, on-premise software).

Protect `main`: require PRs, passing CI and at least one approval; disallow force pushes.

## Commits

- **Atomic commits**: each commit does one logical thing and leaves the code working.
- **Messages explain why**, not only what. A common convention is **Conventional Commits**, which also enables automatic changelogs and version bumps:

```text
feat(registrations): enforce capacity with row lock

Two students could register for the last seat concurrently because we counted
registrations outside the transaction. Lock the event row (SELECT ... FOR UPDATE)
and count inside the transaction.

Closes #142
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`, `perf`, `ci`, `build`.

- Rebase or squash noisy local commits ("wip", "typo") before merging; keep shared history intact (never rewrite `main`).

## Pull requests

A good PR is **small, focused and well described**. Studies and experience agree: review quality drops sharply beyond a few hundred changed lines.

```markdown
## What
Enforce event capacity during registration using a row lock.

## Why
Bug #142: two users got the last seat. Root cause: count happened outside the transaction.

## How
- Registration now runs in a transaction that locks the event row.
- Added a concurrency test that fires 20 parallel registrations for 5 seats.

## Testing
- Unit + integration tests pass; manual test on staging with 50 parallel requests.

## Risks / rollout
Slightly longer transaction; negligible at current load. No migration.

## Screenshots
(n/a — backend only)
```

Tips:

- Separate refactoring PRs from behavior changes.
- Use **stacked PRs** for large features (each builds on the previous, each reviewable alone).
- Self-review your diff before requesting review; you will catch half the issues.
- Draft PRs early for direction feedback on big changes.

!!! challenge "Checkpoint: review a real pull request"
    Review a pull request (yours or an open-source one) using the review checklist in this chapter. Write at least five comments, marking each as blocking or non-blocking, and phrasing each as an observation or question. You are ready to continue if each comment explains why, and at least one comment concerns behaviour or tests rather than style.

## Code review

Code review spreads knowledge, catches defects and keeps the codebase consistent.

### As a reviewer

| Focus first (high value) | Then | Leave to tools |
|---|---|---|
| Correctness, edge cases, error handling | Readability, naming | Formatting |
| Security (authz, validation, secrets) | Tests: do they test behavior? | Lint rules |
| Design: right place, right abstraction, simpler option? | Consistency with patterns | Import order |
| Data migrations, performance hot paths, API compatibility | Documentation | |

- Review within a working day; slow reviews kill flow.
- Be specific and kind; explain the reason; suggest alternatives. Label comment severity:

```text
blocking: This endpoint doesn't check that the event belongs to the coordinator's club,
so any coordinator can edit any event. Can we use requireClubRole(event.clubId)?

suggestion: Could we name this `registrationsRemaining` instead of `rem`?

nit: extra blank line.

question: Why a 30-minute cutoff? (If it's a business rule, a comment would help.)
```

- Approve when the change makes the codebase better overall, even if it is not how you would have written it.

### As an author

- Do not take comments personally; the code is being reviewed, not you.
- Respond to every comment (fixed, or explain why not); resolve disagreements by talking, not long threads.
- Thank reviewers; learn the patterns behind repeated comments.

### Reviewing AI-generated code

Hold it to the same standard, with extra attention to: weakened or missing tests, invented APIs, missing authorization checks, unnecessary dependencies, inconsistent patterns, and large diffs the author cannot explain. The PR author is accountable for every line (Book 11, Chapter 5).

## Issues and project tracking

- Every non-trivial change starts from an issue with context and acceptance criteria.
- Use labels (bug, feature, tech-debt, priority) and a simple board (To do → In progress → In review → Done).
- Bug reports include: steps to reproduce, expected vs actual, environment, logs/screenshots.

## Documentation that lives with the code

| Document | Contents |
|---|---|
| **README.md** | What it is, screenshots, quick start (one command if possible), configuration, how to test and deploy, links |
| **CONTRIBUTING.md** | Branching, commit conventions, how to run checks, review process |
| **docs/adr/** | Architecture decision records |
| **docs/runbooks/** | How to handle operational tasks and incidents |
| **CLAUDE.md / AGENTS.md** | Instructions for AI coding agents (also useful to humans) |
| **CHANGELOG.md** | User-visible changes per release (can be generated from commits) |
| **API docs** | Generated from OpenAPI schemas |

## Monorepos

Many teams keep frontend, backend and shared packages in one repository (pnpm workspaces, Turborepo, Nx). Benefits: atomic changes across packages, shared tooling and types. Costs: build tooling and CI must be smart (only test what changed). For student and small-team projects, a simple monorepo with `apps/web`, `apps/api` and `packages/shared` works well.

## What comes next

Code review catches many problems, but people miss things. Automated tests catch regressions on every change. Chapter 4 gives a practical testing strategy: what to test at which level, how to write good tests and how to run them in CI.

!!! summary "Chapter summary"
    - Trunk-based development: small, short-lived branches; protected, always-deployable main; flags for unfinished work.
    - Atomic commits with messages explaining why (Conventional Commits).
    - Small, well-described PRs; self-review; separate refactors from behavior changes.
    - Review for correctness, security and design first; be fast, specific and kind; label severity.
    - Track work in issues with acceptance criteria; keep README, ADRs, runbooks and agent instructions in the repo.

!!! exercise "Exercises"
    1. Set up branch protection, a PR template and a CONTRIBUTING.md on one of your repositories.
    2. Rewrite your last ten commit messages (on a practice branch) in Conventional Commits style with "why" explanations.
    3. Review a classmate's PR (or an open-source PR) using severity labels; then ask for feedback on your review.

!!! quiz "Quiz"
    1. Why do small pull requests (under about 400 lines) get better reviews than large ones?
    2. A feature takes three weeks. How do you merge it to `main` daily without exposing it to users?
    3. Rewrite this review comment to be useful: "This is wrong."
    4. What should a pull request description contain?
    5. When does a monorepo help a team, and what tooling does it need?
