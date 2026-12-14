# Relational Databases and SQL

## Where we are

Chapter 3 designed APIs as contracts. Behind almost every API is a database that stores data permanently and protects it with rules. This chapter teaches relational databases with PostgreSQL: tables, keys and constraints, the SQL you will use daily, NULL behaviour, SQL injection, connection pools and when other database types fit better. Book 21 later explains how databases work inside.

Ideas this chapter uses:

- **Table**: rows (records) with named, typed columns, like a strict spreadsheet.
- **Primary key and foreign key**: a primary key uniquely identifies a row; a foreign key in one table refers to a primary key in another, linking them.
- **Connection**: a TCP connection between the server and the database; opening one is expensive, so servers reuse a pool of them (Book 00, Chapter 4).

## The problem

We need to store data **permanently**, let many users read and write **at the same time** without corrupting it, find things **fast** among millions of records, and keep data **consistent** (an order must never point to a product that does not exist; money must never vanish). Writing this yourself with files is nearly impossible. A **database** does it for you.

## First principle: tables, relations, and guarantees

A **relational database** (PostgreSQL, MySQL, SQLite, SQL Server, Oracle) stores data in **tables** (rows and columns) with a fixed **schema**, links tables with **keys**, and gives strong guarantees through **transactions**. You talk to it with **SQL** (Structured Query Language), a declarative language: you say **what** you want; the database figures out **how** to get it.

This book uses **PostgreSQL** — the most popular choice for new applications in 2026: open source, extremely capable (JSON, full-text search, vectors via pgvector, geospatial via PostGIS), and offered by every cloud.

## Running PostgreSQL locally

```bash
docker run --name pg -e POSTGRES_PASSWORD=dev -p 5432:5432 -d postgres:17
docker exec -it pg psql -U postgres
```

Useful `psql` commands: `\l` (databases), `\c shop` (connect), `\dt` (tables), `\d products` (describe), `\q` (quit).

## Creating tables

```sql
CREATE DATABASE shop;
\c shop

CREATE TABLE users (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email       text NOT NULL UNIQUE,
  name        text NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE products (
  id           uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  name         text NOT NULL,
  price_paise  integer NOT NULL CHECK (price_paise > 0),
  stock        integer NOT NULL DEFAULT 0 CHECK (stock >= 0),
  created_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE orders (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id     uuid NOT NULL REFERENCES users(id),
  status      text NOT NULL DEFAULT 'pending'
              CHECK (status IN ('pending', 'paid', 'shipped', 'cancelled')),
  total_paise integer NOT NULL,
  created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE order_items (
  order_id    uuid NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
  product_id  uuid NOT NULL REFERENCES products(id),
  quantity    integer NOT NULL CHECK (quantity > 0),
  unit_price_paise integer NOT NULL,          -- price at time of purchase (prices change later!)
  PRIMARY KEY (order_id, product_id)
);
```

Key ideas:

- **Primary key**: uniquely identifies a row. UUIDs (v4 or time-ordered **UUIDv7**, better for index locality) or `bigint generated always as identity`.
- **Foreign key** (`REFERENCES`): the database guarantees the referenced row exists (**referential integrity**).
- **Constraints** (`NOT NULL`, `UNIQUE`, `CHECK`): rules enforced by the database itself — the last line of defense even if application code has bugs.
- **Data types**: `text`, `integer`, `bigint`, `numeric(12,2)` (exact decimals), `boolean`, `timestamptz` (always use with time zone), `uuid`, `jsonb`, arrays.

!!! tip "Money"
    Store money as integers in the smallest unit (paise, cents) or `numeric` — never as floating point (`0.1 + 0.2 ≠ 0.3`). Store the currency too if you have more than one.

## CRUD in SQL

```sql
-- Create
INSERT INTO users (email, name) VALUES ('asha@example.com', 'Asha') RETURNING id;

-- Read
SELECT id, name, price_paise FROM products
WHERE price_paise BETWEEN 100000 AND 500000 AND name ILIKE '%runner%'
ORDER BY price_paise DESC
LIMIT 20;

-- Update
UPDATE products SET stock = stock - 1 WHERE id = $1 AND stock > 0 RETURNING stock;

-- Delete
DELETE FROM products WHERE id = $1;
```

`$1` is a **parameter placeholder**. Always pass values as parameters, never by string concatenation (SQL injection — below).

## Joins: combining tables

```sql
-- Orders with the customer's name
SELECT o.id, o.total_paise, u.name
FROM orders o
JOIN users u ON u.id = o.user_id
WHERE o.status = 'paid';

-- All users and their order count, including users with zero orders
SELECT u.id, u.name, COUNT(o.id) AS order_count
FROM users u
LEFT JOIN orders o ON o.user_id = u.id
GROUP BY u.id, u.name
ORDER BY order_count DESC;
```

| Join | Returns |
|---|---|
| `INNER JOIN` | Only rows with matches on both sides |
| `LEFT JOIN` | All rows from the left, matched rows from the right (NULLs if none) |
| `RIGHT JOIN` | Opposite of left (rarely used) |
| `FULL JOIN` | All rows from both sides |

## Aggregation

```sql
-- Revenue per day for the last 30 days
SELECT date_trunc('day', created_at) AS day,
       COUNT(*) AS orders,
       SUM(total_paise) / 100.0 AS revenue_rupees
FROM orders
WHERE status IN ('paid', 'shipped') AND created_at >= now() - interval '30 days'
GROUP BY day
ORDER BY day;

-- Products sold more than 100 units
SELECT product_id, SUM(quantity) AS units
FROM order_items
GROUP BY product_id
HAVING SUM(quantity) > 100;       -- HAVING filters groups; WHERE filters rows
```

## Subqueries, CTEs and window functions

```sql
-- CTE (WITH): name intermediate results for readability
WITH customer_totals AS (
  SELECT user_id, SUM(total_paise) AS spent
  FROM orders WHERE status = 'paid'
  GROUP BY user_id
)
SELECT u.name, ct.spent
FROM customer_totals ct JOIN users u ON u.id = ct.user_id
ORDER BY ct.spent DESC
LIMIT 10;

-- Window functions: calculations across related rows without collapsing them
SELECT user_id, id, created_at,
       ROW_NUMBER() OVER (PARTITION BY user_id ORDER BY created_at DESC) AS rn
FROM orders;
-- "latest order per user": wrap and filter rn = 1

SELECT day, revenue,
       SUM(revenue) OVER (ORDER BY day) AS running_total,
       AVG(revenue) OVER (ORDER BY day ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS avg_7d
FROM daily_revenue;
```

Window functions (`ROW_NUMBER`, `RANK`, `LAG`, `LEAD`, running sums, moving averages) are hugely useful and frequently asked in interviews.

## NULL

`NULL` means "unknown/missing". It is not equal to anything — not even NULL:

```sql
SELECT * FROM users WHERE phone = NULL;     -- returns nothing!
SELECT * FROM users WHERE phone IS NULL;    -- correct
SELECT COALESCE(phone, 'not given') FROM users;
```

!!! challenge "Checkpoint: query real data"
    Create tables `customers`, `orders` and `order_items` with keys and foreign keys, insert some rows, and write queries for: each customer's total spending, customers with no orders, and the top 3 products by revenue. You are ready to continue if your "customers with no orders" query uses a `LEFT JOIN` (or `NOT EXISTS`) and returns customers that an inner join would miss.

## SQL injection: the most important security rule in databases

```typescript
// NEVER: user input concatenated into SQL
const rows = await db.query(`SELECT * FROM users WHERE email = '${email}'`);
// email = "' OR '1'='1"  → returns every user
// email = "'; DROP TABLE users; --" → disaster

// ALWAYS: parameterized queries
const rows = await db.query("SELECT * FROM users WHERE email = $1", [email]);
```

With parameters, the database treats input strictly as **data**, never as SQL code. ORMs and query builders parameterize for you — but raw SQL helpers (`sql.raw`, `$queryRawUnsafe`) and dynamic `ORDER BY`/column names still need allow-lists.

## Using PostgreSQL from Node.js

```typescript
// src/lib/db.ts — a connection pool
import pg from "pg";
export const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL, max: 10 });

// repository
export async function findById(id: string) {
  const { rows } = await pool.query(
    "SELECT id, name, price_paise AS \"pricePaise\", stock FROM products WHERE id = $1", [id]);
  return rows[0] ?? null;
}
```

A **connection pool** keeps a few open connections and reuses them. Opening a connection per request is slow (TCP + TLS + auth), and PostgreSQL handles a limited number of connections (each is a process). Size pools carefully: total connections across all app instances must stay below the database's limit; use **PgBouncer** or a cloud pooler when you have many instances or serverless functions.

## SQL vs NoSQL

| Type | Examples | Model | Good for |
|---|---|---|---|
| **Relational** | PostgreSQL, MySQL, SQLite | Tables, joins, transactions | Most applications; default choice |
| **Document** | MongoDB, Firestore, DynamoDB (also key-value) | JSON documents | Flexible schemas, data read as whole documents, massive scale with simple access patterns |
| **Key-value** | Redis, Valkey, DynamoDB | Key → value | Caching, sessions, counters, rate limits |
| **Wide-column** | Cassandra, ScyllaDB, Bigtable | Partitioned rows | Huge write volumes, time series |
| **Search** | Elasticsearch, OpenSearch, Typesense, Meilisearch | Inverted indexes | Full-text search, faceting |
| **Graph** | Neo4j | Nodes and edges | Relationship-heavy queries (social graphs, fraud) |
| **Time series** | TimescaleDB, InfluxDB, ClickHouse | Time-ordered data | Metrics, IoT, analytics |
| **Vector** | pgvector, Pinecone, Qdrant, Weaviate | Embeddings | Semantic search, RAG (Book 10) |
| **Analytical (OLAP)** | ClickHouse, BigQuery, Snowflake, DuckDB | Columnar | Aggregations over billions of rows |

!!! tip "Default to PostgreSQL"
    Start with PostgreSQL. It handles relational data, JSON documents (`jsonb`), full-text search, vectors and geospatial queries well enough for most products. Add specialized databases when you have a measured need.

## What comes next

You can now store and query data. To make that data correct and fast at scale, you need to model it well, index it for your queries, and use transactions to keep it consistent when many requests run at once. Chapter 5 covers data modelling, indexes, transactions and ORMs.

!!! summary "Chapter summary"
    - Relational databases store data in tables with schemas, keys, constraints and transactions; PostgreSQL is the default.
    - Use constraints and foreign keys so the database enforces correctness.
    - Know SELECT/INSERT/UPDATE/DELETE, joins, GROUP BY/HAVING, CTEs and window functions.
    - NULL needs `IS NULL`. Money as integers or `numeric`. Times as `timestamptz`.
    - Always use parameterized queries. Use connection pools sized to database limits.
    - Choose other database types for specific needs, not by default.

!!! exercise "Exercises"
    1. Create the schema above, insert sample data, and write queries: top 5 customers by spend; products never ordered; monthly revenue.
    2. Find each user's most recent order using a window function.
    3. Try a SQL injection against a deliberately vulnerable query in a local test app, then fix it with parameters.

!!! quiz "Quiz"
    1. `SELECT * FROM users WHERE deleted_at = NULL;` returns no rows even though many users have `deleted_at` empty. Why, and what is the fix?
    2. Show how `"SELECT * FROM users WHERE email = '" + email + "'"` can be exploited, and the correct code.
    3. Write a query returning each order with a running total of revenue per customer, ordered by date (use a window function).
    4. The app has 20 server instances, each with a pool of 20 connections, and PostgreSQL allows 100 connections. What goes wrong, and what are two fixes?
    5. Why store `created_at` as `timestamptz` rather than `timestamp` or a string?
