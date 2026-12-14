# Evolving Software: API and Schema Evolution, Refactoring and Legacy Code

## The problem

Designs are never finished. Requirements change, clients depend on old API fields, databases hold billions of rows in the old shape, and the most valuable code is often the oldest and least tested. Most professional work is changing existing systems safely: renaming a field used by three mobile app versions, splitting a table without downtime, refactoring a 3,000-line class that has no tests. This chapter covers the techniques.

## First principle: change systems in small, backward-compatible steps that are each safe to deploy and to roll back — expand first, migrate, then contract — and make behaviour verifiable before changing structure

## API evolution

Once an API has external consumers, especially mobile apps that users do not update, you cannot change it at will. Changes fall into two groups.

| Backward-compatible (safe) | Breaking |
|---|---|
| Adding an optional request field | Removing or renaming a field |
| Adding a response field (clients must ignore unknown fields) | Changing a field's type or meaning (`price` from rupees to paise) |
| Adding an endpoint | Making an optional request field required |
| Adding an enum value (**only** if clients handle unknown values) | Changing error codes or status codes clients rely on |
| Relaxing validation | Tightening validation |
| | Changing default behaviour, pagination or ordering |

**Robustness rules** for both sides:

- Servers never break existing clients.
- Clients ignore unknown fields and treat unknown enum values gracefully, for example with a fallback "unknown" case. Code generated from schemas must be configured to do this.

Versioning strategies:

| Strategy | Example | Notes |
|---|---|---|
| URL version | `/v1/orders`, `/v2/orders` | Visible and simple; whole-API granularity |
| Header or media type | `Accept: application/vnd.acme.v2+json` | Cleaner URLs; harder to test in browsers |
| Date-based versions | `Stripe-Version: 2024-06-20` | Stripe pins each account to a version and transforms responses through a chain of version-change modules, supporting years of versions |
| No versions, only additive evolution | GraphQL with `@deprecated` fields | Requires discipline and usage tracking |

Deprecation process:

1. Announce the deprecation, with a `Deprecation` and `Sunset` header (RFC 9745 / RFC 8594) and documentation.
2. Measure usage per client. Log the API version and client ID on every request.
3. Contact the remaining users.
4. Remove the old version after the sunset date, once usage reaches zero or an agreed threshold.

For mobile apps, keep a server-driven **minimum supported version** with a forced-update screen as a last resort.

**Contract testing** catches breaking changes before they deploy. In consumer-driven contracts (Pact), each consumer publishes the requests it makes and the fields it reads, and the provider's CI verifies them. Alternatively, compare OpenAPI specifications in CI (oasdiff, openapi-diff) and fail on breaking changes.

## Schema evolution for events and messages

Events live a long time in Kafka topics, data lakes and event stores, so their schemas must evolve compatibly. A **schema registry** (Confluent, Apicurio, AWS Glue) stores each version and enforces a compatibility mode:

| Mode | Guarantee | Allowed changes (Avro/Protobuf) |
|---|---|---|
| Backward | New consumers can read old data | Add fields with defaults, delete fields |
| Forward | Old consumers can read new data | Add fields, delete fields that have defaults |
| Full | Both | Add or delete fields with defaults only |

Protobuf rules: never reuse or renumber field tags; mark removed fields `reserved`; adding fields is safe because unknown fields are preserved; changing a type is generally unsafe.

```protobuf
message OrderPaid {
  string order_id = 1;
  int64 amount_minor = 2;
  string currency = 3;
  reserved 4;                    // was `string coupon` — never reuse tag 4
  reserved "coupon";
  optional string payment_method = 5;   // added later; old consumers ignore it
}
```

For JSON events without a registry, use explicit versions (`"schemaVersion": 3`), only add optional fields, and test old consumers against new events with **upcasters**: functions that convert old event versions to the current shape when reading.

## Database schema evolution without downtime

Application instances are deployed gradually (rolling updates, Book 08), so **old and new code run against the same database at the same time**. Every migration must work with both versions. The **expand–contract** (parallel change) pattern handles this.

Renaming `customers.phone` to `customers.phone_e164`:

| Step | Deploy | Database | Code |
|---|---|---|---|
| 1 Expand | Migration | Add nullable `phone_e164` | — |
| 2 Dual write | App v2 | — | Write both columns; read old |
| 3 Backfill | Batch job | Fill `phone_e164` from `phone` in batches of ~10,000 rows, throttled | — |
| 4 Switch reads | App v3 | — | Read new column (fallback to old if null); still write both |
| 5 Stop old writes | App v4 | — | Write only new column |
| 6 Contract | Migration (days later, after rollback window) | Drop `phone` | — |

Each step can be deployed and rolled back on its own. Operational details for large tables, especially in PostgreSQL (Book 21, Chapter 7):

- Adding a nullable column, or a column with a constant default (PostgreSQL 11+), is instant. Adding `NOT NULL` validation scans the table: add a `CHECK (col IS NOT NULL) NOT VALID` constraint, then `VALIDATE CONSTRAINT`, which does not block writes.
- Create indexes with `CREATE INDEX CONCURRENTLY`.
- Set `lock_timeout` (for example `SET lock_timeout = '3s'`) in migrations. Otherwise an `ALTER TABLE` waiting behind a long query blocks every query that comes after it.
- Backfill in batches with sleeps between them, and watch replication lag.
- Use tools for online schema changes on huge MySQL tables (gh-ost, pt-online-schema-change) and for PostgreSQL (pg-osc, pgroll).

Migration tools are Flyway, Liquibase, Alembic, Prisma Migrate, Atlas, golang-migrate and Rails migrations. Run migrations as a separate step before deploying application code, never concurrently from every pod at startup without a lock.

## Feature flags

Feature flags **decouple deployment from release**. Code ships dark and is enabled gradually, by percentage, tenant or region, without redeploying (Book 08). Types of flags:

- **Release flags**: short-lived. Remove them within weeks.
- **Operational kill switches**: long-lived, such as "disable recommendations if the ML service is down".
- **Experiment flags**: A/B tests.
- **Permission flags**: entitlements per plan.

Flags carry debt. Every flag doubles the number of code paths. Track an owner and an expiry date for each one, and fail CI or alert on stale flags. Knight Capital lost $440 million in 45 minutes in 2012, partly because a repurposed old flag activated dead code on one server that had not been updated.

## Refactoring

**Refactoring** is changing code's structure without changing its behaviour, in small verified steps (Martin Fowler). It is a daily activity, not a separate project.

Core refactorings, which IDEs automate safely:

| Refactoring | When |
|---|---|
| Rename (variable, function, class, module) | A name no longer matches meaning |
| Extract function / method | A block has a nameable purpose; long function |
| Inline function / variable | Indirection that does not help |
| Extract class / module | A class has several responsibilities |
| Move function | Feature envy: it uses another module's data |
| Introduce parameter object | Several parameters travel together |
| Replace conditional with polymorphism (or with pattern matching) | Repeated type switches |
| Replace primitive with value object | Validation and formatting of a primitive scattered |
| Split phase | One function parses and computes and formats: separate into stages |
| Replace loop with pipeline | Clearer collection transformations |

Rules:

- Refactor with tests passing at every step, and commit often.
- Do not mix refactoring and behaviour changes in the same commit or PR: "make the change easy, then make the easy change" (Kent Beck).
- Refactor code you are about to change (the "boy-scout rule"). Do not refactor code nobody touches.
- **Large-scale refactoring** across a codebase uses automated codemods (OpenRewrite, jscodeshift, ast-grep, Book 25, Chapter 7) and incremental migration with both old and new APIs supported temporarily, as in expand–contract.

## Working with legacy code

Michael Feathers defines legacy code as **code without tests**. To change it safely:

1. **Identify the change point**: the code that must change.
2. **Find test points**: places where you can observe behaviour, such as return values, database state, emitted messages or logs.
3. **Break dependencies** just enough to get the code under test, using seams.
4. **Write characterization tests** that record what the code currently does, including bugs. They are not about what it should do.
5. **Make the change**, then refactor under the protection of the tests.

### Seams

A **seam** is a place where you can change behaviour without editing the code at that point:

```java
// untestable: constructs its dependencies and reads the clock directly
public class InvoiceJob {
    public void run() {
        var db = new PostgresConnection(System.getenv("DB_URL"));
        var today = LocalDate.now();
        for (var c : db.query("select * from customers where billing_day = ?", today.getDayOfMonth())) {
            new SmtpMailer().send(c.email(), render(c, today));
        }
    }
}

// introduce seams with minimal edits: parameterize constructor, keep the old no-arg constructor for callers
public class InvoiceJob {
    private final CustomerSource customers;
    private final Mailer mailer;
    private final Clock clock;

    public InvoiceJob() {                                     // existing callers unchanged
        this(new PgCustomerSource(System.getenv("DB_URL")), new SmtpMailer(), Clock.systemDefaultZone());
    }
    InvoiceJob(CustomerSource customers, Mailer mailer, Clock clock) { ... }   // tests use this

    public void run() {
        var today = LocalDate.now(clock);
        for (var c : customers.billingOn(today.getDayOfMonth())) mailer.send(c.email(), render(c, today));
    }
}
```

### Characterization and approval tests

```python
def test_invoice_render_characterization(snapshot):
    customer = Customer(id=42, name="Asha Rao", plan="pro", seats=12, country="IN")
    output = render_invoice(customer, date(2026, 3, 1))
    assert output == snapshot          # first run records the current output; later runs detect any change
```

**Approval or snapshot testing** (ApprovalTests, Jest snapshots, syrupy) records complex outputs such as rendered documents, JSON or SQL, and flags any difference. Combine it with many generated inputs to cover behaviour broadly before refactoring.

**Golden master testing at system level**: record production inputs and outputs, such as request/response pairs, and replay them against the refactored version. **Shadow traffic** sends a copy of real traffic to the new implementation and compares its responses without returning them to users. GitHub's **Scientist** library does this inside code: run the old and new code paths, return the old result, and log any mismatch.

### Rewrites

Big-bang rewrites are risky. The old system encodes years of undocumented behaviour, the rewrite chases a moving target, and value arrives only at the end. Netscape's rewrite of its browser (1998–2000) is the famous cautionary example. Prefer the strangler fig (Chapter 4). Rewrite only bounded parts with clear behaviour specifications, verified by shadow comparisons.

## Technical debt

**Technical debt** is the future cost of design shortcuts. Ward Cunningham, who coined the term, meant deliberate shortcuts taken to learn quickly, which must then be repaid. Make debt visible and managed:

- Record significant debt as tickets with **impact** ("adds ~2 days to every pricing change"; "caused 3 incidents this quarter") rather than complaints.
- Use data to find **hotspots**: files with both high change frequency and high complexity. `git log` change counts combined with complexity metrics (Adam Tornhill's CodeScene approach) show that a small fraction of files usually causes most of the maintenance cost. Fix those first.

```bash
# change frequency per file over the last year
git log --since="1 year ago" --name-only --pretty=format: | grep -v '^$' | sort | uniq -c | sort -rn | head -20
```

- Budget for it continuously, for example 15–20% of each sprint, or attach refactoring to feature work in the same area, rather than waiting for a "cleanup quarter" that never comes.

!!! summary "Chapter summary"
    - APIs evolve additively; clients ignore unknown fields and enum values; version via URL, header or dates; deprecate with headers, usage tracking and sunset dates; catch breaks with contract tests and spec diffs.
    - Event schemas evolve under registry-enforced compatibility; never reuse Protobuf tags; use upcasters for JSON events.
    - Database changes use expand → dual-write → backfill → switch reads → contract, with lock timeouts, concurrent indexes, NOT VALID constraints and throttled backfills.
    - Feature flags separate deploy from release but need owners and expiry dates.
    - Refactor in small, tested steps separate from behaviour changes; use automated codemods for large changes.
    - For legacy code: find change and test points, create seams, write characterization/approval tests, compare with shadow traffic or Scientist; prefer strangler-fig over rewrites; manage technical debt by hotspot data and continuous budgets.

!!! exercise "Exercises"
    1. Add a breaking change to an OpenAPI spec and configure oasdiff in CI to fail the build; then make the change backward compatible.
    2. Perform an expand–contract rename of a column on a table with 5 million rows in PostgreSQL, keeping a load generator running and measuring errors.
    3. Write characterization tests for an untested legacy function using generated inputs and snapshots, then refactor it.
    4. Use Scientist (or write a small equivalent) to compare an old and a new implementation of a calculation in production-like traffic.
    5. Compute change-frequency hotspots for a repository with `git log` and cross-reference them with file length or complexity; pick one to improve.
