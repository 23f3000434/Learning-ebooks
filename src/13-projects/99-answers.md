# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How to Use the Projects

**Checkpoint.** Deploying early exposes configuration, build and hosting problems while the project is still small.

1. It proves you can finish, deploy, handle real-world issues and document decisions, which is what jobs require; unfinished projects prove none of that.
2. What it is and for whom, a live link and screenshots, an architecture diagram, how to run it, key decisions and trade-offs, tests and quality measures, and what you would do next.
3. Write a minimal reproduction, read the error and documentation carefully, form and test hypotheses one by one, then ask for help with what you tried (Book 00, Chapter 11).
4. Deployment problems (environment variables, builds, CORS, databases) appear early when they are easy to fix, and every later change is tested in a real environment.
5. Lighthouse and Core Web Vitals, test coverage of critical paths, API latency percentiles from a load test, accessibility audit results, and uptime or error rates.

## Beginner Projects (1–3)

**Checkpoint.** Measured scores in the README turn "I care about quality" into evidence.

1. Store a version number with the data, validate on load, migrate old versions, and fall back safely if parsing fails.
2. Tab to every control, Enter/Space to toggle and activate, a visible focus indicator, and focus moved sensibly after adding or deleting a task.
3. Loading, error with a retry button, cached or last-known data where available, and empty state for no results.
4. One listener on the list handles clicks for all current and future items, which is simpler and avoids re-attaching listeners on every render.
5. Lighthouse scores (performance, accessibility), LCP/CLS values, page weight in KB, and number of accessibility issues found by axe (zero).

## Intermediate Projects (4–6)

**Checkpoint.** Security tests belong in the test suite so they keep passing as the code changes.

1. The redirect can be forged or lost; the signed webhook (or a server-side status query) is the authoritative confirmation.
2. Organisers can edit events, but only events they created (or their club's events); a role check alone would let any organiser edit any event.
3. Disable the button while submitting and send an idempotency key per checkout attempt; the server returns the first result for repeated keys.
4. Cache static assets and product pages (with revalidation); never cache cart, checkout, account or other personalised responses.
5. Checkout and product listing under realistic concurrent load; database lock contention on stock or p95 latency above target would require changes such as atomic stock reservation or caching.

## Production Projects (7–8): Real-Time and High-Scale

**Checkpoint.** Reconnect with resync by last sequence number is what makes "no lost messages" true.

1. Messages carry per-conversation sequence numbers; on reconnect the client sends its last sequence number and the server returns everything after it.
2. Record clicks asynchronously: push events to a queue or stream and aggregate later; the redirect path only reads the mapping (from cache) and returns.
3. For example under 20 ms at p99 server-side for cached links; verify with an open-loop load test (k6 constant arrival rate) at the target rate and with server metrics.
4. A shared counter store (Redis) with a token bucket or sliding window per user, enforced at the API or gateway.
5. Load-test results (requests per second, p50/p99 latency), cache hit ratio, reconnect and message-delivery test results, and cost per month.

## Production Projects (9–10): SaaS and Platform

**Checkpoint.** Database-enforced isolation is a second line of defence that holds even when application code has a bug.

1. Mark the subscription past due, notify the owner, and restrict or downgrade access after a grace period; webhooks can be delivered more than once or out of order, so processing must be idempotent and check event ordering.
2. A load test running during deploys shows no failed requests: rolling updates with readiness checks, graceful shutdown, backward-compatible migrations and connection draining.
3. For example 99.9% of API requests succeed over 30 days; page when the 1-hour error rate exceeds 14.4 × 0.1% = 1.44% and the 5-minute rate also exceeds it.
4. Restore the database from backup into a new environment and bring up the stack from Terraform; report actual RTO (time to recover) and RPO (age of the restored data).
5. NAT gateways, load balancers, managed databases and idle compute. Use VPC endpoints, right-size or schedule non-production environments, and use smaller instances or serverless options where traffic is low.

## AI Projects (11–12)

**Checkpoint.** Two numbers (retrieval and answer quality) show where to improve; one number hides it.

1. Store access-control metadata (owner, team) with every chunk and filter retrieval by the requesting user's permissions before generation.
2. Task success rate on a fixed set of realistic tasks with checkable outcomes, run several times, plus cost and steps per task.
3. Creating events with other people, changing or deleting existing events, and anything sending invitations, because they affect others and are hard to undo; reading the calendar needs no confirmation.
4. Stream the answer, use prompt caching for repeated context, retrieve fewer but better chunks (reranking), use a faster model for simple questions, and run retrieval steps in parallel.
5. A real task end to end, the tool calls and approvals, a failure being handled safely, the evaluation results, and a short explanation of the safety design.
