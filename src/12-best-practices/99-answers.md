# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## From Idea to Plan

**Checkpoint.** Vague criteria ("works well") cannot be tested; concrete ones ("given an expired link, when the user opens it, then they see 'link expired' and a resend button") can.

1. Identify the one core job (request a pickup, get clean clothes back) and the target user; keep only features needed for that loop (booking, pricing, status, payment), and handle the rest manually or later; measure whether people use it.
2. Context and goals, non-goals, the proposed design, alternatives considered with trade-offs, risks and open questions. It catches design mistakes cheaply and aligns the team before code is written.
3. Something explicitly out of scope. It prevents scope creep and misunderstandings about what the project will not do.
4. Well-known tools have known failure modes, documentation and hiring pools, so the team spends effort on the product. New technology is justified when it solves a real problem the boring option cannot, and the team accepts the learning cost.
5. A minimal end-to-end version (frontend → API → database → deployed) with almost no features. It reduces integration and deployment risk early.

## Code Quality and Project Structure

**Checkpoint.** Tests first, then structure: refactoring without tests is just changing code and hoping.

1. Use names that state content and purpose, for example `invoiceRows`, `handlePaymentWebhook()`, `isEmailVerified`, and split or rename to `getUserAndRecordLogin()` (better: separate the read from the update).
2. Calls are unreadable (`f(true, false, true, ...)`), easy to get wrong, and the function probably does too many things. Use an options object with named fields, or split into separate functions for each behaviour.
3. Callers cannot distinguish error types to handle them (retry, show a message, return 404), and logs lack context. Use typed errors with codes and context.
4. Necessary for "why": business rules, non-obvious constraints, workarounds with links. A comment that explains "what" usually means names or structure should be improved.
5. Maintenance and security risk (abandoned, possible supply-chain attack), licence, size, and whether 20 lines of your own tested code is simpler. Usually write it yourself.

## Git Workflow, Pull Requests and Code Review

**Checkpoint.** Style comments should come from linters; reviewers' time is best spent on behaviour, design and risk.

1. Reviewers can understand the whole change, so they find real problems; large PRs get skimmed and approved. Small PRs also merge faster with fewer conflicts.
2. Merge small steps behind a feature flag (off for users), with tests, so `main` stays releasable; turn the flag on when ready.
3. For example: "This query runs inside the loop, so for 100 items we make 100 database calls. Could we load them with one `WHERE id IN (...)` query? (blocking)"
4. What changed and why, how it was tested, risks and rollout or rollback plan, screenshots for UI changes, and links to the issue or design document.
5. When several projects share code and change together (atomic changes across packages). It needs workspace tooling with affected-only builds and tests and caching (pnpm workspaces, Turborepo, Nx).

## A Practical Testing Strategy

**Checkpoint.** A test that sometimes fails trains people to ignore failures, which defeats the purpose of testing.

1. Add integration tests for API endpoints with a real database and contract tests between services, plus a few end-to-end tests of critical journeys; unit tests alone do not exercise how parts fit.
2. Tests through public behaviour survive refactoring and check what callers depend on; tests of internals break on harmless changes and can pass while behaviour is wrong.
3. Run tests in parallel (sharding), run only affected tests on pull requests (with full runs on main), replace slow sleeps with event-based waits, and use faster test databases or containers reused between tests.
4. That 85% of lines ran during tests. It does not say whether results were checked, whether edge cases and error paths were covered, or whether the important code was tested.
5. Evaluate over a dataset with graders (code checks and rubric-based judges), track pass rates over runs, and test deterministic parts (parsing, tools, guardrails) with normal unit tests.

## Configuration, Releases and Operating What You Ship

**Checkpoint.** A rollback you have never practised is a hope, not a plan.

1. Anyone with repository access (and history) gets the secret, and development secrets often work in other environments. Store secrets in a secret manager or the platform's environment settings; commit only an example file without values.
2. Old code inserting rows without the column fails, and the migration may lock or rewrite the table for a long time. Add the column as nullable (or with a constant default), backfill in batches, update code, then add the constraint (validated separately).
3. Each release changes less, so problems are easier to find and roll back, and the team stays practised at releasing.
4. Structured logs with request IDs, error tracking, basic metrics (rate, errors, latency) with an alert on errors, uptime checks, and a deploy marker.
5. Resources left running (old environments, unattached volumes, snapshots), data transfer (NAT, cross-region, egress), and scaled-up or misconfigured services (autoscaling minimums, log volume).

## Product Quality, Team Habits and Checklists

**Checkpoint.** Checklists stay useful only when they are short and contain items that actually catch problems.

1. Inaccessible patterns (div buttons, missing labels, broken focus) spread through every component; fixing them later means rewriting many screens, while correct primitives from the start make every screen accessible.
2. Loading, empty, error (with retry) and success, plus partial data and offline where relevant.
3. Compare the cost it adds to current and planned work (how often you touch that code, how many bugs it causes) with the cost of fixing it; pay it when it blocks work you are about to do, or schedule it with a clear benefit.
4. Data minimisation and purpose limitation (personal data sent to a third party without need or consent). Send a pseudonymous ID and only the needed event properties.
5. You must understand and review every line you merge; never paste secrets or confidential data into tools not approved for it; and keep tests and review standards the same for AI-written code.
