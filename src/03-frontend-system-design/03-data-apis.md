# Data, APIs and Client-Server Communication

## Where we are

Chapter 2 settled where rendering happens. This chapter is about the data that flows between client and server: which API style to use, how to paginate large lists, how to cache, how to make writes robust, how to push updates in real time and how to behave offline. It builds on the server-state ideas from Book 02, Chapter 3 and the real-time APIs from Book 01, Chapter 8.

Ideas this chapter uses:

- **Idempotency key**: a unique ID sent with a write so that repeating the request does not repeat the effect (Book 02, Chapter 4).
- **Stale-while-revalidate**: show cached data immediately, then refresh it in the background (Book 00, Chapter 6).
- **Cursor**: an opaque marker for "where the last page ended", used instead of page numbers for changing lists.

## The problem

The frontend's view of the world is a **copy** of server data that can become stale the moment it arrives, fetched over a network that is slow and sometimes fails. Designing how the client gets, caches, updates and synchronizes data is the heart of frontend system design.

## API styles from the client's view

| Style | How the client sees it | Strengths | Weaknesses |
|---|---|---|---|
| **REST** | Resources at URLs: `GET /products/7` | Simple, HTTP caching works, universal | Over-fetching / under-fetching; many requests per screen |
| **GraphQL** | One endpoint; client asks for exactly the fields it needs | Precise data, one request per screen, strong typing, normalized caches | HTTP caching harder; server complexity; query cost control |
| **tRPC / typed RPC** | Call server functions with end-to-end TypeScript types | Excellent DX in TS monorepos | Couples client and server; TS only |
| **Server Functions (RSC)** | Call `"use server"` functions directly | No API layer to maintain for your own UI | Framework-specific; still a public endpoint |
| **gRPC-web / Connect** | Generated clients from protobuf schemas | Efficient, typed, streaming | Tooling; less browser-native |

For most products: REST (or framework Server Functions) for your own web app via a BFF; GraphQL when many clients need flexible data from many services; public APIs as REST with OpenAPI.

### Over-fetching and under-fetching

- **Over-fetching**: the endpoint returns 60 fields; the card needs 5. Wasted bandwidth and parsing on slow phones.
- **Under-fetching**: the screen needs data from 4 endpoints → 4 requests, maybe sequential (waterfall).

Fixes: BFF endpoints shaped per screen, GraphQL, or sparse fieldsets (`?fields=id,name,price`) and includes (`?include=author`).

## Pagination

| Type | Request | Good for | Problems |
|---|---|---|---|
| **Offset** | `?offset=40&limit=20` | Tables with page numbers, jumping to page N | Slow for deep pages in databases; items shift when new ones are inserted → duplicates or skips |
| **Cursor** | `?after=eyJpZCI6...&limit=20` | Feeds, infinite scroll, real-time lists | Cannot jump to page N; cursor is opaque |
| **Keyset** (a kind of cursor) | `?createdBefore=2026-11-28T10:00Z&id<9123` | Large sorted datasets | Requires a stable unique sort order |

For feeds and infinite scroll, always use **cursor pagination**. The response includes `nextCursor` (null at the end).

## Client caching layers

```text
Component ─► in-memory query cache (TanStack Query / Apollo / RSC router cache)
          ─► browser HTTP cache (Cache-Control, ETag)
          ─► service worker cache (offline)
          ─► IndexedDB (persisted data)
          ─► CDN cache ─► origin server
```

Design questions:

- **What is the freshness requirement** of each data type? (Stock price: seconds. Product description: hours. Country list: forever.)
- **Stale-while-revalidate**: show cached data instantly, refresh in the background. The best default for perceived speed.
- **Invalidation**: after a mutation, which cached queries become wrong? Invalidate by key/tag, or update the cache directly from the mutation response.
- **Normalization**: store entities once by ID to keep all views consistent.
- **Memory limits**: evict unused data (gcTime), cap list sizes in long sessions.

!!! challenge "Checkpoint: paginate correctly"
    Implement offset pagination and cursor pagination over the same list of 100 items, then insert 3 new items at the top between loading page 1 and page 2. You are ready to continue if you can show the offset version repeating items on page 2 while the cursor version does not.

## Writes: making mutations robust

1. **Optimistic updates** for low-risk, high-frequency actions (like, follow, reorder, mark read). Roll back and show an error if the server rejects.
2. **Pessimistic (wait for server)** for high-risk actions (payment, delete account, publish).
3. **Idempotency keys**: the client generates a UUID per logical action and sends it as a header; the server ignores duplicates. Makes retries safe for "create" actions (orders, payments, messages).
4. **Disable or debounce** repeated triggers; show pending state.
5. **Conflict handling**: if two clients edit the same thing, use version numbers / ETags (`If-Match`) so the server rejects stale writes (`409 Conflict` / `412 Precondition Failed`), then let the user resolve.

## Real-time updates

| Need | Choose |
|---|---|
| Updates every few minutes are fine | **Polling** (with `staleTime`, refetch on focus) |
| Server pushes events to the client (notifications, live scores, AI tokens, stock tickers) | **Server-Sent Events** — simple, HTTP-based, auto-reconnect |
| Two-way, low-latency, frequent messages (chat, multiplayer, collaborative editing presence) | **WebSocket** |
| Audio/video/peer-to-peer data | **WebRTC** |

Real-time design checklist:

- **Reconnection** with exponential backoff and jitter; show connection status.
- **Resync after reconnect**: events missed while disconnected must be fetched (send "last event ID / sequence number"; SSE supports `Last-Event-ID`).
- **Ordering and duplicates**: events may arrive out of order or twice; use sequence numbers and idempotent handling by ID.
- **Merging into the cache**: a `post.liked` event updates the cached post; a `post.created` event prepends to the feed (or shows a "5 new posts" pill instead of shifting content under the user's eyes).
- **Fan-out cost**: do not open a socket per widget; use one multiplexed connection per tab (or a SharedWorker across tabs).
- **Backpressure**: if events arrive faster than the UI can render (busy chat rooms, tickers), batch updates per animation frame.

## Offline and poor networks

Levels of offline support:

1. **Graceful degradation**: detect offline, show a banner, disable actions that need the network, keep showing cached data.
2. **Offline reading**: service worker caches the app shell and recently viewed data (IndexedDB).
3. **Offline writing**: queue mutations in IndexedDB (an **outbox**) and replay them when online (Background Sync). Needs idempotency keys and conflict handling.
4. **Local-first**: the local database is the primary copy; sync happens in the background using **CRDTs** or sync engines (Yjs, Automerge, Replicache/Zero, ElectricSQL, PowerSync). Great for collaborative and offline-heavy apps; complex.

Poor network design: small payloads, compression (Brotli), request priorities, skeletons, timeouts with retry, and avoiding chatty APIs.

## Data validation at the boundary

Every response from the network should be validated (Zod) before entering your cache — especially in large organizations where backend teams deploy independently. A schema mismatch should become a **logged, handled error**, not a white screen. Generate types from OpenAPI / GraphQL schemas to keep client and server contracts aligned, and use contract tests in CI.

## What comes next

Data, rendering and architecture are the core of a frontend design. Every design must also address qualities that cut across all features: performance budgets, accessibility, internationalisation, security and observability. Chapter 4 covers them.

!!! summary "Chapter summary"
    - REST, GraphQL, typed RPC and Server Functions each fit different situations; a BFF shapes data per screen.
    - Use cursor pagination for feeds; offset for page-numbered tables.
    - Design caching per data freshness; stale-while-revalidate as default; invalidate on mutation; normalize entities.
    - Optimistic for low-risk writes, pessimistic for high-risk; idempotency keys; version-based conflict detection.
    - Real-time: polling < SSE < WebSocket < WebRTC; handle reconnect, resync, ordering, duplicates and batching.
    - Offline: degrade → read → write queue → local-first.

!!! quiz "Quiz"
    1. A feed uses `?page=3&limit=20`. New posts are added constantly. What goes wrong while scrolling, and what should the API use instead?
    2. Liking a post: optimistic or pessimistic update? Transferring money: which one? Justify both.
    3. A WebSocket reconnects after 40 seconds offline. List three things the client must do to avoid missing or duplicating messages.
    4. Two tabs edit the same document title offline and both come online. Describe how version-based conflict detection works and what the user should see.
    5. When would GraphQL be a better fit than REST for a frontend, and what does it cost on the server side?
