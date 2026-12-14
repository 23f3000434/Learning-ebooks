# Code Quality and Project Structure

## Where we are

Chapter 1 planned the right thing to build. This chapter is about building it so it can be changed safely for years: clear names, small focused functions, modules with clear boundaries, consistent error handling, types and validation at the edges (Book 01, Chapter 9), comments that explain why, automated formatting and linting, careful dependencies, and refactoring. Book 27 goes deeper into design principles and architecture.

Ideas this chapter uses:

- **Coupling**: how much one part of the code depends on the internals of another; low coupling makes changes local.
- **Cohesion**: how closely the contents of a module belong together; high cohesion means one module, one purpose.
- **Refactoring**: changing code's structure without changing its behaviour, protected by tests.

## The problem

Code is read many more times than it is written — by teammates, by your future self, and now by AI agents. Code that "works" but is hard to understand becomes slow and risky to change: every feature takes longer, bugs hide in tangled logic, and new team members are afraid to touch anything.

## First principle: optimize for the next person who has to change this code

Quality code is **easy to understand, easy to change safely, and hard to misuse**.

## Naming

Names are the most important documentation.

| Bad | Good | Why |
|---|---|---|
| `d`, `tmp`, `data2` | `deliveryDate`, `pendingOrders` | Says what it holds |
| `handle()`, `process()` | `sendRegistrationEmail()` | Says what it does |
| `flag` | `isCapacityFull` | Booleans read as questions |
| `getUser()` that also creates users | `getOrCreateUser()` | No hidden side effects |
| `amount` | `amountPaise` | Units in the name prevent bugs |

Use the vocabulary of the domain (the words your users use) consistently: if the business says "registration", do not call it "signup" in one file and "booking" in another.

## Functions

- **Do one thing** at one level of abstraction. A function that validates input, queries the database, formats an email and logs metrics is four functions.
- **Keep them short** enough to understand at a glance (often under 30–40 lines), but do not split mechanically.
- **Few parameters**; use an options object when there are more than three.
- **Return early** to avoid deep nesting.

```typescript
// Before: nested, mixed concerns
async function register(userId: string, eventId: string) {
  const event = await db.event.find(eventId);
  if (event) {
    if (event.startsAt > new Date()) {
      const count = await db.registration.count(eventId);
      if (!event.capacity || count < event.capacity) {
        await db.registration.create({ userId, eventId });
        await mailer.send(userId, `You're registered for ${event.title}`);
        return { ok: true };
      } else return { ok: false, error: "full" };
    } else return { ok: false, error: "started" };
  } else return { ok: false, error: "not found" };
}

// After: guard clauses, clear steps, side effects separated
async function register(userId: string, eventId: string): Promise<Result<Registration, RegisterError>> {
  const event = await db.event.find(eventId);
  if (!event) return err("EVENT_NOT_FOUND");
  if (event.startsAt <= new Date()) return err("EVENT_STARTED");

  const registration = await createRegistrationWithinCapacity(userId, event);   // transaction + lock
  if (!registration) return err("EVENT_FULL");

  await jobs.enqueue("send-registration-email", { registrationId: registration.id });
  return ok(registration);
}
```

## Modules and structure

Organize code **by feature** (what it does for users) rather than only by technical type. Feature folders keep related code together and make deletion easy.

```text
src/
├── features/
│   ├── events/
│   │   ├── events.routes.ts       (HTTP layer: parse, validate, call service, respond)
│   │   ├── events.service.ts      (business rules)
│   │   ├── events.repo.ts         (database access)
│   │   ├── events.schemas.ts      (Zod schemas, types)
│   │   └── events.test.ts
│   └── registrations/ ...
├── lib/        (shared utilities: db client, logger, errors, auth helpers)
├── jobs/       (background job handlers)
└── config.ts   (validated environment configuration)
```

Principles behind it:

- **Separation of concerns**: HTTP, business logic and data access in different layers, so business rules can be tested without HTTP or a real database.
- **Dependencies point inward**: routes depend on services, services on repositories — not the other way round.
- **High cohesion, low coupling**: things that change together live together; modules talk through small, explicit interfaces.
- **Avoid premature abstraction**: duplicate code twice before extracting the third time ("rule of three"). The wrong abstraction is worse than duplication.

!!! challenge "Checkpoint: refactor one function"
    Find the longest function in one of your projects. Write tests for its current behaviour, then split it into smaller functions with clear names, keeping the tests green. You are ready to continue if the tests pass unchanged and each new function can be described in one sentence without "and".

## Errors

- **Fail fast and loudly** on programmer errors and invalid configuration (crash at startup if `DATABASE_URL` is missing).
- **Handle expected failures explicitly**: not found, validation errors, conflicts. Use typed error results or custom error classes, and map them to HTTP responses in one place.
- **Never swallow errors** (`catch {}`); at minimum log with context and rethrow or return an error.
- **Add context** when rethrowing: `throw new Error("Failed to import roster for club 42", { cause: err })`.
- User-facing messages are friendly and safe; logs contain the technical details.

## Types and validation

- Use TypeScript in `strict` mode; avoid `any` (use `unknown` and narrow).
- **Parse, don't validate**: validate external data at the boundary once (Zod schema → typed value) and pass typed values inward.
- Make illegal states unrepresentable: `status: "draft" | "published" | "cancelled"` instead of three booleans.
- Use branded or distinct types for IDs and units when mix-ups are costly.

## Comments and documentation

- Code says **what** and **how**; comments explain **why** (business rules, workarounds, non-obvious decisions, links to tickets or ADRs).
- Delete commented-out code — Git remembers it.
- Document public functions and modules others use (TSDoc for libraries).

```typescript
// Registrations close 30 minutes before start because the venue requires a final
// headcount for security clearance (agreed with the admin office, see ADR 007).
const REGISTRATION_CUTOFF_MINUTES = 30;
```

## Automated consistency

Let tools enforce style so humans review substance:

| Tool | Purpose |
|---|---|
| **Formatter** (Prettier, Biome) | One formatting style; no debates |
| **Linter** (ESLint, Biome) | Catch bugs and bad patterns (unused vars, floating promises, missing awaits) |
| **Type checker** (`tsc --noEmit`) | Type errors fail CI |
| **Pre-commit hooks** (lint-staged + Husky, or lefthook) | Fast checks before commit |
| **EditorConfig** | Consistent whitespace across editors |

## Dependencies

- Each dependency is code you did not review, a security risk and future upgrade work. Ask: can the standard library or platform do this? Is it maintained? How big is it?
- Pin versions with a lock file; update regularly in small steps (Renovate/Dependabot).
- Wrap important third-party services behind your own small interface (`sendEmail()`, `chargeCard()`), so switching providers touches one file.

## Refactoring

Refactoring means improving structure without changing behavior — safely, with tests.

- **Boy Scout rule**: leave code a little better than you found it, in small steps within normal work.
- Refactor in separate commits or PRs from behavior changes, so reviewers can follow.
- Common moves: rename, extract function, inline, move to the right module, replace conditionals with lookup tables or polymorphism, introduce a parameter object.

## Code smells to watch for

| Smell | Typical fix |
|---|---|
| Very long function or file | Extract functions/modules by responsibility |
| Same change needed in many places ("shotgun surgery") | Consolidate the concept in one module |
| Many boolean flags controlling behavior | Separate functions or a strategy/union type |
| Magic numbers and strings | Named constants or configuration |
| Deep nesting | Guard clauses, extraction |
| Comments explaining confusing code | Rewrite the code to be clear |
| God objects/services that know everything | Split by domain responsibility |

## What comes next

Good code still has to be combined with other people's changes without breaking `main`. Chapter 3 covers branching, commits, pull requests, code review, issue tracking and documentation that lives with the code.

!!! summary "Chapter summary"
    - Optimize for the next reader: clear names with domain vocabulary and units; small, single-purpose functions; guard clauses.
    - Organize by feature with separated layers; avoid premature abstraction.
    - Fail fast on bugs, handle expected failures explicitly, never swallow errors.
    - Strict TypeScript; validate at boundaries; make illegal states unrepresentable.
    - Comments explain why; formatters, linters and type checks enforce consistency automatically.
    - Be deliberate about dependencies; refactor continuously in small, tested steps.

!!! exercise "Exercises"
    1. Take a 200+ line file from an old project and refactor it using this chapter: names, guard clauses, extraction, feature structure. Keep tests passing.
    2. Set up Prettier/Biome, ESLint with type-aware rules, `tsc --noEmit` and a pre-commit hook on a project; fix all warnings.
    3. Find three "why" comments your code is missing and add them.

!!! quiz "Quiz"
    1. Improve these names: `data2`, `handle()`, `flag`, `getUserData()` that also updates the last login time.
    2. A function takes 9 parameters, 4 of them booleans. What problems does this cause, and how would you redesign it?
    3. Why is "throw generic `Error('failed')` everywhere" a problem for callers and for operations?
    4. When is a comment necessary, and when is it a sign of unclear code?
    5. A utility package with 3 GitHub stars would save you 20 lines of code. What do you consider before adding it?
