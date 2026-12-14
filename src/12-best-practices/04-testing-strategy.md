# A Practical Testing Strategy

## Where we are

Chapter 3 made collaboration safe through review. This chapter makes it safe through automation: what to test at the unit, integration and end-to-end levels, how to write tests that are fast, deterministic and readable, how to run them in CI, what coverage does and does not tell you, testing in production, and testing AI features (Book 10, Chapter 6). It brings together the testing chapters of Books 02 and 05.

Ideas this chapter uses:

- **Test levels**: unit (one function), integration (several parts together, such as an API with a real database), end-to-end (the whole app through the UI).
- **Deterministic test**: a test that gives the same result every run, independent of time, order and network.
- **Regression test**: a test added when a bug is fixed so it cannot return.

## The problem

Without tests, every change is a gamble, and refactoring becomes too scary to do. With the wrong tests — brittle, slow, testing implementation details — the suite becomes a burden that breaks on every change without catching real bugs. You need a strategy: what to test, at which level, and how much.

## First principle: tests exist to let you change code with confidence — test behavior that users and other code depend on

## The levels

```text
            ▲  few, slow, high confidence
   E2E      │  browser drives the real app: critical user journeys
 Integration│  API + real database; components with real children; service + queue
   Unit     │  pure functions, business rules, edge cases
 Static     │  types, linters (cheapest "tests" of all)
            ▼  many, fast, narrow
```

Many web teams favour a **"testing trophy"**: strong static checks, many **integration** tests (best confidence per effort), unit tests for complex logic, and a small number of end-to-end tests for critical flows.

| Level | Tools (JS/TS) | Example |
|---|---|---|
| Static | TypeScript, ESLint | Passing a string where an ID type is expected fails the build |
| Unit | Vitest, Jest | `calculateRefund(order, items)` with 12 edge cases |
| Integration (backend) | Vitest + Supertest/Hono `app.request` + real Postgres (Testcontainers or Docker Compose) | `POST /registrations` enforces capacity and authorization |
| Integration (frontend) | Testing Library + MSW for network | Registration form shows validation errors and success state |
| End-to-end | Playwright | Student logs in, registers for an event, sees it in "My events" |
| Contract | Pact, OpenAPI schema validation | Frontend and backend agree on the API shape |
| Non-functional | k6 (load), axe (accessibility), Lighthouse CI (performance) | p95 under 300 ms at 200 req/s |

## What to test

**Test more:**

- Business rules and calculations (money, dates, permissions, capacity, state transitions).
- Authorization: every role × resource ownership (Book 05, Book 09).
- Edge cases: empty, one, many, boundaries (capacity = 0, last seat), invalid input, time zones, Unicode.
- Bugs you fixed: every bug gets a regression test that failed before the fix.
- Critical user journeys end to end: sign up, log in, the core action, payment.

**Test less (or not directly):**

- Framework and library internals.
- Trivial getters, simple wiring, configuration constants.
- Implementation details: private functions, internal state, CSS class names, exact call sequences of mocks.

!!! challenge "Checkpoint: fix a flaky test"
    Find (or write) a test that depends on the current time, random values or test order. Make it deterministic with a fake clock, a seeded random generator or isolated data. You are ready to continue if the test passes 100 times in a row (run it in a loop) and still fails when the behaviour is broken.

## Writing good tests

```typescript
// registrations.test.ts — integration test with a real database
describe("POST /api/events/:id/registrations", () => {
  it("rejects registration when the event is full", async () => {
    const event = await factory.event({ capacity: 1 });
    await factory.registration({ eventId: event.id });            // seat taken
    const student = await factory.user();

    const res = await api.as(student).post(`/api/events/${event.id}/registrations`);

    expect(res.status).toBe(409);
    expect(await res.json()).toMatchObject({ error: { code: "EVENT_FULL" } });
    expect(await db.registration.count({ eventId: event.id })).toBe(1);
  });

  it("allows exactly `capacity` registrations under concurrency", async () => {
    const event = await factory.event({ capacity: 5 });
    const students = await Promise.all(Array.from({ length: 20 }, () => factory.user()));

    const results = await Promise.all(
      students.map((s) => api.as(s).post(`/api/events/${event.id}/registrations`)),
    );

    expect(results.filter((r) => r.status === 201)).toHaveLength(5);
    expect(await db.registration.count({ eventId: event.id })).toBe(5);
  });
});
```

Qualities:

- **Arrange–Act–Assert** structure; one behavior per test; descriptive names that read as specifications.
- **Independent**: each test sets up its own data (factories), runs in any order, cleans up (transactions rolled back or fresh schema per worker).
- **Deterministic**: control time (fake clocks), randomness (seeds) and network (MSW, test doubles for third parties).
- **Fast**: seconds for unit/integration suites; parallelize.
- **Assert outcomes**, not internal calls.

### Mocks: use sparingly

Mock what you do not own and cannot run reliably (payment providers, email, external APIs, the clock). Prefer real implementations for things you own (your database, your modules). Over-mocking produces tests that pass while the real system is broken.

## Tests in CI

```text
on every PR:  format check → lint → type check → unit + integration tests (with Postgres service)
              → build → E2E smoke tests against a preview deployment
on main:      all of the above → deploy to staging → E2E suite → deploy to production
nightly:      full E2E, load test, dependency audit
```

- Keep the PR pipeline under ~10 minutes; cache dependencies; run tests in parallel; run only affected packages in monorepos.
- **Flaky tests** destroy trust: quarantine them immediately, fix the cause (usually timing, shared state or network), and track flakiness.

## Coverage

Coverage tells you what code was *executed*, not what was *verified*. Use it to find untested areas (an untested permissions module is a red flag), not as a target to game. A reasonable guide: high coverage on business logic and security-sensitive code; do not chase 100% overall.

## Testing in production

Pre-production tests cannot catch everything. Complement them with:

- **Feature flags** and gradual rollouts (1% → 10% → 100%) with automatic rollback on error-rate increases.
- **Synthetic monitoring**: scripted checks of critical journeys every few minutes in production.
- **Error tracking** (Sentry or similar) and alerting on new error types after a deploy.
- **Canary deployments** (Book 08).

## Testing AI features

Use evals (Book 10, Chapter 6) in addition to normal tests: deterministic tests for the code around the model (prompt building, parsing, tool authorization), and eval suites with thresholds for model behavior.

## What comes next

Tested code still has to reach users safely and keep working there. Chapter 5 covers configuration, environments, database migrations, releases, observability, incidents, backups, cost and a security baseline for every project.

!!! summary "Chapter summary"
    - Tests exist to enable confident change; test behavior, not implementation.
    - Use static checks, many integration tests, unit tests for complex logic, and a few E2E tests for critical journeys.
    - Prioritize business rules, authorization, edge cases, regressions and critical flows.
    - Good tests are independent, deterministic, fast and assert outcomes; mock only what you do not own.
    - Run checks in CI on every PR; fix or quarantine flaky tests; use coverage as a guide.
    - Add feature flags, gradual rollouts, synthetic monitoring and error tracking in production; evals for AI.

!!! exercise "Exercises"
    1. Write an authorization test matrix (roles × endpoints × ownership) for one of your APIs and implement it.
    2. Add a concurrency test like the capacity example to a feature with a uniqueness or limit rule. Did it find a bug?
    3. Write three Playwright tests for the critical journeys of a project and run them in CI against a preview deployment.

!!! quiz "Quiz"
    1. A project has 900 unit tests and none at other levels, yet integration bugs reach production every week. What would you change?
    2. Why should tests assert behaviour through public interfaces instead of private functions?
    3. A CI test suite takes 40 minutes. Name three ways to speed it up without losing confidence.
    4. What does 85% line coverage tell you, and what does it not?
    5. How do you test an AI feature whose output varies between runs?
