# Intermediate Projects (4–6)

## Where we are

Chapter 2's projects ran in the browser. These three projects add the server side: a full-stack notes app with authentication (Book 05, Chapter 6), a campus events platform with roles, search and notifications, and an e-commerce store with real payments, webhooks and idempotency (Book 05, Chapters 3 and 7). They also apply React and Next.js (Book 02).

Ideas this chapter uses:

- **Sessions and authorization**: who the user is and what they may do, checked on every request (Book 05, Chapter 6).
- **Idempotency keys and webhooks**: safe retries and provider notifications for payments (Book 05, Chapters 3 and 7).
- **Server state**: data fetched and cached with a query library or Server Components (Book 02, Chapters 3 and 6).

## Project 4: Full-Stack Notes App with Authentication

### Goal

A notes app where users sign up, log in, and create, tag, search and share Markdown notes. Your first complete full-stack application: React frontend, TypeScript API, PostgreSQL, authentication and tests.

### You will learn

REST API design, PostgreSQL schema and indexes, migrations, password hashing and sessions, authorization, validation, React with TanStack Query, full-text search, testing at all levels, Docker Compose, CI/CD.

### Scope

| MVP | Stretch |
|---|---|
| Sign up, log in, log out (sessions in HttpOnly cookies) | OAuth login (Google/GitHub) |
| Notes CRUD with Markdown preview; tags | Share a note by link (read-only), revocable |
| Search across title and body | Autosave with conflict detection (version numbers) |
| Pagination; sorting by updated time | Attachments via S3 presigned uploads |

### Architecture and data model

```text
React (Vite) + TanStack Query  ──HTTPS──►  Hono API (Node)  ──►  PostgreSQL
                                               │
                                          sessions table (or Redis)
```

```sql
CREATE TABLE users (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  email citext UNIQUE NOT NULL,
  password_hash text NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE notes (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id uuid NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title text NOT NULL,
  body text NOT NULL DEFAULT '',
  version int NOT NULL DEFAULT 1,
  search tsvector GENERATED ALWAYS AS (
    setweight(to_tsvector('english', title), 'A') || setweight(to_tsvector('english', body), 'B')) STORED,
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX notes_user_updated ON notes (user_id, updated_at DESC);
CREATE INDEX notes_search ON notes USING gin (search);
CREATE TABLE tags (note_id uuid REFERENCES notes(id) ON DELETE CASCADE, tag text, PRIMARY KEY (note_id, tag));
```

### The hard parts

**Authorization on every query** — the classic IDOR bug is fetching a note by ID without checking ownership:

```typescript
app.get("/api/notes/:id", requireUser, async (c) => {
  const user = c.get("user");
  const note = await db.query.notes.findFirst({
    where: and(eq(notes.id, c.req.param("id")), eq(notes.userId, user.id)),   // ownership in the query
  });
  if (!note) return c.json({ error: { code: "NOT_FOUND" } }, 404);            // 404, not 403: don't reveal existence
  return c.json(toNoteDto(note));
});
```

**Sessions done right**: Argon2id password hashing; random session IDs stored hashed in the database; cookie with `HttpOnly; Secure; SameSite=Lax`; rotate on login; delete on logout; rate-limit login attempts (Book 05, Chapter 6).

**Optimistic concurrency for autosave**: `UPDATE notes SET body=$1, version=version+1 WHERE id=$2 AND user_id=$3 AND version=$4` — zero rows updated means someone else saved first; show a conflict message.

**Search**: `WHERE user_id = $1 AND search @@ websearch_to_tsquery('english', $2) ORDER BY ts_rank(search, ...) DESC`.

### Milestones

1. Skeleton: monorepo (`apps/web`, `apps/api`), Docker Compose Postgres, CI, deploy.
2. Auth with tests (sign up, log in, wrong password, rate limit, logout).
3. Notes CRUD with authorization tests (own vs other user's note).
4. Frontend with TanStack Query: list, editor, optimistic updates.
5. Tags, search, pagination; sharing (stretch).

### Definition of done

Integration tests for every endpoint including "other user's note → 404"; E2E test for sign up → create note → search; deployed frontend and API with HTTPS; README with architecture.

### Talking points

Session vs JWT trade-offs; preventing IDOR; full-text search vs LIKE; optimistic concurrency.

---

!!! challenge "Checkpoint: secure Project 4"
    Finish Project 4 and test its security: try to read and edit another user's notes by changing IDs, submit the forms with `curl` bypassing client validation, and log out then reuse the old cookie. You are ready to continue if every attempt fails with the correct status code and you have tests for these cases.

## Project 5: Campus Events Platform

### Goal

The project used as the running example in Book 12: clubs create events, students register, attendance is taken by QR code. Real users are easy to find in any college, and the problems (concurrency, roles, offline check-in) are genuinely interesting.

### You will learn

Next.js App Router with Server Components and Server Actions, OAuth, role-based access control, transactions and locking, background jobs and email, signed tokens, PWA/offline, accessibility, product thinking with real users.

### Scope

| MVP | Stretch |
|---|---|
| Google login (college accounts only) | Waitlist with automatic promotion when someone cancels |
| Clubs with coordinator role; events CRUD | Calendar export (.ics) and reminders 24 h before |
| Registration with capacity; "My events" | Analytics for coordinators (registrations vs attendance) |
| QR check-in by coordinators; attendance CSV export | Offline check-in that syncs later |

### Data model

```text
users(id, email, name)            clubs(id, slug, name)
club_members(club_id, user_id, role: 'coordinator' | 'member')
events(id, club_id, title, starts_at, venue, capacity NULL, status)
registrations(id, event_id, user_id, status: 'registered' | 'waitlisted' | 'cancelled',
              checked_in_at NULL, UNIQUE(event_id, user_id))
```

### The hard parts

**Capacity under concurrency** — when 800 students register within minutes for 200 seats:

```typescript
export async function registerForEvent(userId: string, eventId: string) {
  return db.transaction(async (tx) => {
    const [event] = await tx.execute(sql`SELECT id, capacity, starts_at FROM events WHERE id = ${eventId} FOR UPDATE`);
    if (!event || event.starts_at <= new Date()) return { error: "EVENT_CLOSED" as const };

    const [{ count }] = await tx.execute(
      sql`SELECT count(*)::int AS count FROM registrations WHERE event_id = ${eventId} AND status = 'registered'`);
    const status = event.capacity === null || count < event.capacity ? "registered" : "waitlisted";

    await tx.execute(sql`
      INSERT INTO registrations (event_id, user_id, status) VALUES (${eventId}, ${userId}, ${status})
      ON CONFLICT (event_id, user_id) DO NOTHING`);
    return { status };
  });
}
```

The row lock serializes registrations per event; the unique constraint prevents double registration even if the UI double-submits.

**Unforgeable QR codes that work offline**: the QR encodes a signed token `registrationId.eventId.signature` (HMAC with a server secret, or an Ed25519 signature so the scanner app can verify with only the public key). The coordinator's scanner verifies the signature locally, records check-ins in IndexedDB, and syncs when online. Duplicate scans are idempotent on the server.

**Authorization by role**: a helper `requireClubRole(clubId, "coordinator")` used in every Server Action that modifies club data — and tests proving a coordinator of club A cannot edit club B's events.

**Emails as background jobs**: registration confirmations and reminders are queued (Inngest, BullMQ, or a hosted queue), retried on failure, and never block the request.

### Definition of done

Concurrency test (20 parallel registrations for 5 seats → exactly 5 registered); role tests; E2E for register and check-in; accessible on mobile; used by at least one real club.

### Talking points

Row locks vs optimistic approaches; signed tokens for offline verification; designing with real users; what changed after the first real event.

---

## Project 6: E-Commerce Store with Payments

### Goal

A small but complete online store: catalog with search and filters, cart, checkout with a real payment provider in test mode, order management, and an admin panel. E-commerce covers most of what web engineering involves.

### You will learn

Rendering strategies for SEO and speed (static/ISR for catalog, dynamic for cart), image optimization, payment integration with webhooks and idempotency, inventory consistency, admin RBAC, emails, Core Web Vitals, security for payments.

### Scope

| MVP | Stretch |
|---|---|
| Catalog: categories, product pages, search, filters, pagination | Product variants (size/color) with per-variant stock |
| Cart (guest and logged-in; merge on login) | Coupons with rules and usage limits |
| Checkout with Razorpay or Stripe (test mode) | Reviews and ratings with moderation |
| Order history; admin: products, stock, orders | Search with typo tolerance (Meilisearch/Typesense) |

### Architecture

```text
Next.js storefront ── catalog pages: static + revalidate on product change (ISR/tags)
     │                cart/checkout: dynamic, per-user
     ├── API / Server Actions ──► PostgreSQL (products, inventory, carts, orders, payments)
     ├── Payment provider (hosted checkout) ──webhook──► /api/webhooks/payments
     ├── Object storage + image CDN for product photos
     └── Job queue: order emails, stock alerts
```

### The hard parts

**Never trust the client for prices.** The server computes totals from the database at checkout; the client sends only product IDs and quantities.

**Payment flow with webhooks** — the order is confirmed only when the provider's signed webhook says payment succeeded, not when the browser redirects back:

```typescript
app.post("/api/webhooks/payments", async (c) => {
  const raw = await c.req.text();
  if (!verifySignature(raw, c.req.header("x-signature"), WEBHOOK_SECRET)) return c.text("bad signature", 400);
  const event = JSON.parse(raw);

  await db.transaction(async (tx) => {
    // idempotency: providers retry webhooks; process each event once
    const inserted = await tx.insert(webhookEvents).values({ id: event.id }).onConflictDoNothing().returning();
    if (inserted.length === 0) return;

    if (event.type === "payment.succeeded") {
      await tx.update(orders).set({ status: "paid", paidAt: new Date() })
        .where(and(eq(orders.id, event.orderId), eq(orders.status, "pending_payment")));
      await enqueue(tx, "send-order-confirmation", { orderId: event.orderId });   // outbox pattern
    }
  });
  return c.text("ok");
});
```

**Inventory**: reserve stock when creating the pending order (`UPDATE inventory SET reserved = reserved + $q WHERE product_id = $p AND stock - reserved >= $q`; zero rows → out of stock); release reservations for orders unpaid after 30 minutes with a scheduled job; decrement stock on payment.

**Performance**: product pages statically generated and revalidated when products change; responsive images from a CDN; LCP < 2.5 s on mobile.

### Definition of done

Webhook signature and idempotency tests; overselling test (parallel orders for the last unit); E2E checkout in test mode; Core Web Vitals in budget; admin routes protected and tested.

### Talking points

Why webhooks and not redirects confirm payment; idempotency; inventory reservation; ISR and cache invalidation; securing an admin panel.

## What comes next

Intermediate projects serve a few users. Chapter 4's production projects add real-time communication and high scale: a chat with presence and a URL shortener with analytics (Books 05–07).

!!! summary "Chapter summary"
    - Project 4: a complete full-stack app with sessions, ownership checks, full-text search and optimistic concurrency.
    - Project 5: real users, roles, row-locked capacity, signed offline QR codes and background jobs.
    - Project 6: payments with signed, idempotent webhooks, server-side pricing, inventory reservation and fast catalog pages.

!!! quiz "Quiz"
    1. In Project 6, why must the order be marked paid from the payment provider's webhook, not the success redirect?
    2. Project 5 has organisers and students. Give an example of an authorization rule that needs ownership as well as a role.
    3. How do you prevent duplicate orders when a user double-clicks "Pay"?
    4. Which parts of Project 6 should be cached at the CDN and which must never be?
    5. What would you load-test in Project 6 before a sale, and what result would make you change the design?
