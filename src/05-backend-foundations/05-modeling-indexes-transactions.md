# Data Modeling, Indexes, Transactions and ORMs

## Where we are

Chapter 4 taught SQL on a few small tables. Real systems have millions of rows and many concurrent requests. This chapter covers modelling data so it stays correct, indexes that make queries fast (the B-tree from Book 00, Chapter 12), transactions that keep concurrent changes consistent, and the ORMs and migrations used to manage it all. Book 21 explains the internals behind each of these.

Ideas this chapter uses:

- **B-tree**: a sorted tree with many keys per node, so finding a value among millions takes only a few steps (Book 00, Chapter 12).
- **Race condition**: two operations interleaving so the result depends on timing (Book 00, Chapter 2).
- **Migration**: a versioned script that changes the database schema, applied in order in every environment.

## Part 1: Data modeling

### First principle: model the business, then the access patterns

Start by listing **entities** (users, products, orders), their **attributes**, and the **relationships** between them. Then check the model against the **queries** the app needs.

### Relationships

| Relationship | Example | How to model |
|---|---|---|
| One-to-one | user ↔ profile | Same table, or a table with a unique foreign key |
| One-to-many | user → orders | Foreign key on the "many" side (`orders.user_id`) |
| Many-to-many | products ↔ categories | A **join table** (`product_categories(product_id, category_id)`) |

### Normalization

**Normalization** means storing each fact **once**, to avoid inconsistencies:

- **1NF**: each column holds one value (no comma-separated lists in a column).
- **2NF/3NF**: every non-key column depends on the key, the whole key, and nothing but the key. (Do not store the customer's email in every order row; reference the user.)

Benefits: no update anomalies (change an email in one place), smaller data, clear integrity.

### Denormalization (on purpose)

Sometimes you **copy** data for speed or history:

- `order_items.unit_price_paise` copies the price **at purchase time** — this is not duplication; it is a different fact (historical price).
- `posts.comment_count` stores a counter instead of counting rows on every read (keep it updated in the same transaction or asynchronously).
- Read models / materialized views for dashboards.

Denormalize deliberately, and know how the copy stays correct.

### Common modeling patterns

- **Soft delete**: `deleted_at timestamptz` instead of deleting rows (for recovery, audit). Remember to filter it everywhere (and consider partial unique indexes: `UNIQUE (email) WHERE deleted_at IS NULL`).
- **Audit columns**: `created_at`, `updated_at`, `created_by`.
- **Status fields** with CHECK constraints or enums, and an **events/history table** for state changes (`order_events(order_id, from_status, to_status, at, actor)`).
- **Multi-tenancy**: a `tenant_id` (organization) column on every tenant-owned table, included in every query and index; optionally enforced with **Row-Level Security** in PostgreSQL.
- **JSONB** for genuinely flexible attributes (product specifications differ per category), while keeping core fields as real columns.
- **Polymorphic associations** (a comment on a post *or* a photo): prefer separate foreign key columns with a CHECK that exactly one is set, over a generic `(target_type, target_id)` without referential integrity.

## Part 2: Indexes — how databases find data fast

### The problem

Without an index, `SELECT * FROM users WHERE email = 'asha@example.com'` must read **every row** (a **sequential scan**). With 10 million users, that is slow.

### First principle: an index is a sorted lookup structure

A database index is a separate data structure that maps column values to the locations of the rows containing them. The default **B-tree** index keeps values sorted in a balanced tree, so finding a value takes about log₂(n) steps: ~24 steps for 10 million rows instead of 10 million.

```sql
CREATE INDEX idx_orders_user_id ON orders (user_id);
CREATE UNIQUE INDEX idx_users_email ON users (lower(email));      -- expression index; also enforces uniqueness
CREATE INDEX idx_orders_user_created ON orders (user_id, created_at DESC);   -- composite
CREATE INDEX idx_orders_pending ON orders (created_at) WHERE status = 'pending';  -- partial
```

### Composite indexes and the leftmost-prefix rule

An index on `(user_id, created_at)` is sorted by `user_id`, then by `created_at` within each user. It helps:

- `WHERE user_id = $1` ✅
- `WHERE user_id = $1 ORDER BY created_at DESC LIMIT 20` ✅ (perfect: no sort needed)
- `WHERE created_at > $1` ❌ (cannot skip to the second column efficiently)

Put **equality** filter columns first, then range/sort columns.

### Index types in PostgreSQL

| Type | Use for |
|---|---|
| **B-tree** (default) | Equality, ranges, sorting, prefix `LIKE 'abc%'` |
| **GIN** | Full-text search (`tsvector`), JSONB containment, arrays, trigram search (`pg_trgm` for `ILIKE '%abc%'`) |
| **GiST** | Geospatial (PostGIS), ranges, nearest-neighbor |
| **BRIN** | Huge, naturally ordered tables (time series) — tiny index |
| **HNSW / IVFFlat** (pgvector) | Vector similarity search |

### The cost of indexes

Indexes speed up reads but **slow down writes** (every insert/update must update each index) and use disk and memory. Do not index every column. Index for your real query patterns, and remove unused indexes (`pg_stat_user_indexes`).

### Reading query plans with EXPLAIN

```sql
EXPLAIN ANALYZE
SELECT * FROM orders WHERE user_id = 'f3c...' ORDER BY created_at DESC LIMIT 20;
```

```text
Limit  (actual time=0.031..0.045 rows=20 loops=1)
  ->  Index Scan using idx_orders_user_created on orders  (actual time=0.030..0.041 rows=20)
        Index Cond: (user_id = 'f3c...'::uuid)
Planning Time: 0.1 ms   Execution Time: 0.07 ms
```

Look for: `Seq Scan` on big tables (missing index?), large differences between estimated and actual rows (stale statistics → `ANALYZE`), expensive `Sort` nodes, nested loops over many rows. Book 07 goes deeper into query optimization.

!!! challenge "Checkpoint: see an index work"
    Create a table with 1 million rows (use `generate_series`), run `EXPLAIN ANALYZE` on a query filtering by a non-indexed column, add an index, and run it again. You are ready to continue if the plan changes from a sequential scan to an index scan and you can quote the before and after execution times.

## Part 3: Transactions and ACID

### The problem

Placing an order involves several writes: create the order, create items, decrease stock, record payment. If the server crashes in the middle, we could decrease stock without creating an order. Two customers buying the last item at the same moment could both succeed.

### First principle: a transaction is all-or-nothing, isolated work

**ACID** guarantees:

| Property | Meaning |
|---|---|
| **Atomicity** | All statements in the transaction succeed, or none do (rollback) |
| **Consistency** | Constraints hold before and after |
| **Isolation** | Concurrent transactions do not see each other's half-done work (to a configurable degree) |
| **Durability** | Once committed, data survives crashes (written to the write-ahead log) |

```typescript
async function placeOrder(userId: string, items: { productId: string; qty: number }[]) {
  const client = await pool.connect();
  try {
    await client.query("BEGIN");
    let total = 0;
    const { rows: [order] } = await client.query(
      "INSERT INTO orders (user_id, total_paise) VALUES ($1, 0) RETURNING id", [userId]);

    for (const item of items) {
      // Atomic conditional decrement: fails if not enough stock, even under concurrency
      const { rows } = await client.query(
        `UPDATE products SET stock = stock - $2
         WHERE id = $1 AND stock >= $2
         RETURNING price_paise`, [item.productId, item.qty]);
      if (rows.length === 0) throw new ConflictError(`Not enough stock for ${item.productId}`);
      const price = rows[0].price_paise;
      total += price * item.qty;
      await client.query(
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price_paise) VALUES ($1,$2,$3,$4)",
        [order.id, item.productId, item.qty, price]);
    }

    await client.query("UPDATE orders SET total_paise = $2 WHERE id = $1", [order.id, total]);
    await client.query("COMMIT");
    return order.id;
  } catch (err) {
    await client.query("ROLLBACK");
    throw err;
  } finally {
    client.release();
  }
}
```

### Concurrency anomalies and isolation levels

| Anomaly | What happens |
|---|---|
| **Dirty read** | Reading another transaction's uncommitted data |
| **Non-repeatable read** | Reading the same row twice gives different values |
| **Phantom read** | Re-running a query returns new rows |
| **Lost update** | Two transactions read-modify-write the same value; one overwrite is lost |
| **Write skew** | Two transactions read overlapping data, write different rows, together violating a rule (two doctors both go off-call, leaving none) |

| Level (PostgreSQL) | Prevents |
|---|---|
| **Read Committed** (default) | Dirty reads |
| **Repeatable Read** | + non-repeatable reads, phantoms (snapshot isolation) |
| **Serializable** | All anomalies, including write skew (may abort transactions with serialization errors → retry) |

### Practical tools against race conditions

1. **Atomic statements**: `UPDATE ... SET stock = stock - 1 WHERE stock > 0` instead of read-then-write in application code.
2. **Constraints**: `UNIQUE`, `CHECK (stock >= 0)` — the database rejects invalid states.
3. **Row locks**: `SELECT ... FOR UPDATE` locks rows until commit (pessimistic locking). Use `SKIP LOCKED` for job queues.
4. **Optimistic locking**: `version` column; `UPDATE ... WHERE id = $1 AND version = $2`; zero rows updated → conflict.
5. **Serializable isolation** with retry for complex invariants.
6. **Advisory locks** for application-level mutual exclusion.

!!! warning "Keep transactions short"
    Never call slow external APIs (payment providers, email, AI models) while holding a transaction open. Locks are held, connections are tied up, and everything slows down. Do external calls before or after, and use patterns like the outbox (Book 06) to connect them reliably.

## Part 4: ORMs, query builders and migrations

### Options

| Tool | Style |
|---|---|
| **Raw SQL** (`pg`, `postgres.js`) | Full control; you write SQL |
| **Query builders** (Kysely, Knex) | Build SQL with typed functions |
| **Drizzle ORM** | SQL-like, TypeScript-first, lightweight; schema in TS |
| **Prisma** | Schema file, generated typed client, great DX; migrations |
| **TypeORM / MikroORM / Sequelize** | Class-based traditional ORMs |

```typescript
// Drizzle example
import { pgTable, uuid, text, integer, timestamp } from "drizzle-orm/pg-core";
import { eq, desc } from "drizzle-orm";

export const products = pgTable("products", {
  id: uuid("id").primaryKey().defaultRandom(),
  name: text("name").notNull(),
  pricePaise: integer("price_paise").notNull(),
  stock: integer("stock").notNull().default(0),
  createdAt: timestamp("created_at", { withTimezone: true }).notNull().defaultNow(),
});

const latest = await db.select().from(products).orderBy(desc(products.createdAt)).limit(20);
const one = await db.query.products.findFirst({ where: eq(products.id, id) });
```

ORMs speed development and give types, but **know the SQL they generate**: enable query logging, watch for the **N+1 problem** (loading 50 orders, then running 50 separate queries for their items — use joins or batched `IN` queries / includes), and drop to raw SQL for complex queries.

### Migrations

Schema changes are made with **migration files** — versioned scripts committed to Git and applied in order to every environment:

```text
migrations/
├── 0001_create_users.sql
├── 0002_create_products.sql
└── 0003_add_orders.sql
```

Tools: Drizzle Kit, Prisma Migrate, node-pg-migrate, Flyway, Atlas, golang-migrate.

**Safe migrations in production** (zero downtime):

- Adding a nullable column or a column with a default: safe in modern PostgreSQL.
- Adding an index on a big table: use `CREATE INDEX CONCURRENTLY` (does not block writes).
- Renaming or removing a column used by running code: use **expand–contract**: (1) add the new column, (2) deploy code writing both, (3) backfill in batches, (4) deploy code reading the new one, (5) remove the old column later.
- Adding `NOT NULL` or foreign keys to large tables: add as `NOT VALID`, then `VALIDATE CONSTRAINT` separately.
- Always test migrations on a copy of production-size data; have a rollback plan; take backups.

## What comes next

Your backend can now store data safely and quickly. The next question is who is allowed to do what: verifying identity (authentication) and checking permissions on every request (authorization). Chapter 6 covers both.

!!! summary "Chapter summary"
    - Model entities and relationships; normalize by default; denormalize deliberately (historical prices, counters).
    - Indexes are sorted lookup structures: choose by query patterns; composite indexes follow the leftmost-prefix rule; check with EXPLAIN ANALYZE.
    - Transactions give ACID; use atomic statements, constraints, row locks or optimistic locking against races; keep transactions short.
    - ORMs help but watch generated SQL and N+1 queries.
    - Migrations are versioned; use expand–contract and concurrent index creation for zero downtime.

!!! exercise "Exercises"
    1. Model a course platform: users, courses, lessons, enrollments, progress, reviews. Draw the ER diagram and write the SQL.
    2. Insert 1 million rows into `orders` (use `generate_series`) and compare EXPLAIN ANALYZE before and after adding a composite index.
    3. Simulate two concurrent purchases of the last item from two psql sessions with and without the conditional UPDATE.
    4. Write an expand–contract plan to rename `users.name` to `users.full_name` without downtime.

!!! quiz "Quiz"
    1. An index exists on `(country, city)`. Which of these can use it efficiently: `WHERE country = 'IN'`, `WHERE city = 'Pune'`, `WHERE country = 'IN' AND city = 'Pune'`? Explain the leftmost-prefix rule.
    2. Two requests read stock = 1, both check `stock > 0`, and both decrement. Show two ways to prevent overselling.
    3. An order stores a `product_id` but the product's price changes next week. Why should the order line store the price at purchase time? Which principle is this?
    4. A page lists 50 orders and an ORM loads each order's customer lazily. How many queries run, what is this called, and how do you fix it?
    5. You need to rename the column `name` to `full_name` with zero downtime while old and new app versions run. Describe the expand–contract steps.
