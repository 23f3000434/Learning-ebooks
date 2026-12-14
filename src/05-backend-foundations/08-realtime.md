# Real-Time Communication: Polling, Long Polling, Server-Sent Events and WebSockets

## Where we are

Chapter 7 covered work that happens after a request finishes. This chapter covers the opposite problem: the server must send data when something happens, but plain HTTP only lets the server answer requests (Book 00, Chapter 6). Book 01, Chapter 8 compared the browser APIs; this chapter implements polling, long polling, SSE and WebSockets on the server and shows how to scale them.

Ideas this chapter uses:

- **Long-lived connection**: a TCP connection kept open for minutes or hours; each one uses memory and a file descriptor on the server.
- **Pub/sub**: a messaging pattern where publishers send messages to a channel and all subscribers receive them; Redis provides it.
- **Heartbeat**: a small periodic message that keeps idle connections from being closed by proxies and detects dead peers.

## The problem

A chat message arrives, an order status changes, a build finishes, an AI model streams its answer, a stock price moves. Users expect to see it **now**, without pressing refresh. But HTTP was designed as request → response: the server can only answer when the client asks. Real-time features need a way for the server to deliver updates as they happen — reliably, securely, and for thousands or millions of connected users.

## First principle: the server cannot speak first in plain HTTP — every real-time technique is a way around that

There are four main techniques, from simplest to most capable:

```text
Short polling  "anything new?" every N s  → server answers at once (often "no")
Long polling   "anything new?"            → server waits until there is news (or a timeout)
SSE            one long HTTP request      → server streams events down it
WebSocket      upgraded HTTP connection   → both sides send messages at any time
```

| | Short polling | Long polling | Server-Sent Events | WebSocket |
|---|---|---|---|---|
| Direction | Client pulls | Client pulls, server holds | Server → client | Both ways |
| Latency | Up to the interval | Near real-time | Real-time | Real-time |
| Protocol | Plain HTTP | Plain HTTP | HTTP (`text/event-stream`) | `ws://` / `wss://` after HTTP Upgrade |
| Auto-reconnect | n/a | Your loop | **Built into `EventSource`** | You implement it |
| Data | Any | Any | UTF-8 text (send JSON) | Text or binary |
| Works through proxies/CDNs | Always | Mostly (watch timeouts) | Mostly (disable buffering) | Needs Upgrade support |
| Server cost | Many short requests | One held request per client | One open connection per client | One open connection per client |
| Complexity | Lowest | Low | Low | Highest |

### Choosing

| Situation | Choose |
|---|---|
| Updates every 30 s or more are fine, few users, or a status that rarely changes | **Short polling** |
| Server pushes events; the client sends occasional normal HTTP requests (notifications, feeds, dashboards, AI token streaming, job progress) | **SSE** |
| Frequent messages in both directions with low latency (chat, multiplayer, collaborative editing, live cursors) | **WebSocket** |
| Environments where streaming is blocked or unsupported | **Long polling** as a fallback |
| Audio/video or peer-to-peer | **WebRTC** (out of scope here) |

A common mistake is choosing WebSockets for everything. Many "real-time" features are one-way (server → client), and SSE is simpler: it is plain HTTP, so cookies, authentication middleware, HTTP/2 multiplexing, load balancers and logging all work as usual. Clients send actions with normal `POST` requests.

## Part 1: Short polling, done right

Polling is not shameful — it is simple, cacheable and robust. Do it efficiently.

### Client: poll with a server-state library

```typescript
// React + TanStack Query: refresh order status every 10 s while the tab is visible
const { data: order } = useQuery({
  queryKey: ["order", orderId],
  queryFn: () => api.getOrder(orderId),
  refetchInterval: (query) =>
    query.state.data?.status === "delivered" ? false : 10_000,   // stop polling when final
  // pause in hidden tabs (default)
  refetchIntervalInBackground: false,
});
```

Rules for good polling:

- **Stop** when the state is final (delivered, completed, failed).
- **Pause** when the tab is hidden; refetch on focus.
- **Back off** when nothing changes or the server returns errors (10 s → 20 s → 60 s), and add **jitter** so thousands of clients do not poll in lockstep.
- Respect `Retry-After` on `429` and `503`.

### Server: make "nothing changed" cheap with ETags

```typescript
app.get("/api/orders/:id", requireUser, async (c) => {
  const order = await orders.findForUser(c.req.param("id"), c.get("user").id);
  if (!order) return c.json({ error: { code: "NOT_FOUND" } }, 404);

  // changes whenever the order changes
  const etag = `"${order.id}-${order.version}"`;
  // no body, tiny response
  if (c.req.header("If-None-Match") === etag) return c.body(null, 304);

  c.header("ETag", etag);
  // browser stores it but revalidates
  c.header("Cache-Control", "private, no-cache");
  return c.json(toOrderDto(order));
});
```

The browser sends `If-None-Match` automatically for cached responses, so unchanged polls cost a few bytes.

## Part 2: Long polling

The client asks for "anything after cursor X"; the server responds immediately if there is something, otherwise it **holds the request** until new data arrives or a timeout (for example 25 seconds), then the client immediately asks again.

```typescript
// server: wait for new messages after a sequence number
import { EventEmitter, once } from "node:events";
// single instance only; use Redis pub/sub with several servers (Part 5)
const bus = new EventEmitter();
bus.setMaxListeners(0);

app.get("/api/rooms/:id/messages/poll", requireUser, async (c) => {
  const roomId = c.req.param("id");
  await assertMember(c.get("user").id, roomId);
  const after = Number(c.req.query("after") ?? 0);

  let messages = await db.messages.listAfter(roomId, after);
  if (messages.length === 0) {
    // below proxy/load balancer idle timeouts
    const timeout = AbortSignal.timeout(25_000);
    try {
      // wake up when a message is posted
      await once(bus, `room:${roomId}`, { signal: timeout });
      messages = await db.messages.listAfter(roomId, after);
    } catch {
      return c.body(null, 204);                                  // timed out: nothing new
    }
  }
  return c.json({ messages, cursor: messages.at(-1)?.seq ?? after });
});

// when a message is created: bus.emit(`room:${roomId}`)
```

```typescript
// client: loop forever, always passing the last cursor so nothing is missed
async function pollLoop(
  roomId: string, onMessages: (m: Message[]) => void, signal: AbortSignal,
) {
  let cursor = 0, delay = 1000;
  while (!signal.aborted) {
    try {
      const url = `/api/rooms/${roomId}/messages/poll?after=${cursor}`;
      const res = await fetch(url, { signal });
      if (res.status === 200) {
        const body = await res.json();
        onMessages(body.messages);
        cursor = body.cursor;
      }
      delay = 1000;                                              // success: reset backoff
    } catch (err) {
      if (signal.aborted) return;
      await new Promise((r) => setTimeout(r, delay + Math.random() * 500));
      delay = Math.min(delay * 2, 30_000);                       // network error: back off
    }
  }
}
```

The **cursor** is what makes long polling reliable: messages that arrive between two polls are returned by the next one.

## Part 3: Server-Sent Events (SSE)

### The wire format

SSE is an ordinary HTTP response with `Content-Type: text/event-stream` that never ends. The server writes events as blocks of `field: value` lines separated by a blank line:

```text
HTTP/1.1 200 OK
Content-Type: text/event-stream
Cache-Control: no-cache

retry: 5000

id: 1042
event: order.updated
data: {"orderId":"B-1043","status":"shipped"}

: heartbeat (lines starting with ":" are comments, ignored by the browser)

id: 1043
event: notification
data: {"text":"Your refund was approved"}
```

| Field | Meaning |
|---|---|
| `data:` | The payload (several `data:` lines are joined with newlines) |
| `event:` | Event name; the client listens with `addEventListener(name, ...)`; default is `message` |
| `id:` | Event ID; after a reconnect the browser sends it back as the **`Last-Event-ID`** header |
| `retry:` | Reconnection delay in milliseconds |

### Server (Hono)

```typescript
import { streamSSE } from "hono/streaming";

app.get("/api/events", requireUser, (c) => {
  const user = c.get("user");
  const lastId = Number(c.req.header("Last-Event-ID") ?? 0);       // resume after reconnect

  return streamSSE(c, async (stream) => {
    let open = true;
    stream.onAbort(() => { open = false; });                       // client went away

    let lastSent = lastId;
    const write = async (e: AppEvent) => {
      // already sent (replay/live overlap)
      if (e.id <= lastSent) return;
      lastSent = e.id;
      const data = JSON.stringify(e.payload);
      await stream.writeSSE({ id: String(e.id), event: e.type, data });
    };

    // 1. subscribe FIRST and buffer, so no event slips through
    //    between the replay query and going live
    const pending: AppEvent[] = [];
    let replaying = true;
    const unsubscribe = events.subscribe(user.id, (e) => {
      if (replaying) pending.push(e); else void write(e);
    });

    // 2. replay what the client missed while disconnected,
    //    then flush the events that arrived meanwhile
    for (const e of await events.listForUserAfter(user.id, lastId)) await write(e);
    while (pending.length > 0) await write(pending.shift()!);   // drain, including new arrivals
    replaying = false;                                          // from now on, write live events directly

    // 3. heartbeat keeps proxies from closing an idle connection and detects dead clients
    while (open) {
      await stream.writeSSE({ event: "ping", data: "" });
      await stream.sleep(20_000);
    }
    unsubscribe();
  });
});
```

Events are stored with increasing IDs (a table or a Redis Stream) so a reconnecting client can catch up from `Last-Event-ID`. If you only stream ephemeral data (live prices), you can skip replay and send the current state on connect instead.

### Client

```typescript
// same-origin: cookies are sent
const source = new EventSource("/api/events");

source.addEventListener("order.updated", (e) => {
  const update = JSON.parse((e as MessageEvent).data);
  queryClient.setQueryData(["order", update.orderId], (old: Order | undefined) =>
    old ? { ...old, status: update.status } : old);             // merge into the cache
});
source.addEventListener("notification", (e) =>
  showToast(JSON.parse((e as MessageEvent).data).text));
// EventSource retries by itself
source.onerror = () => setConnectionStatus("reconnecting");
source.onopen = () => setConnectionStatus("live");
// when leaving the page or logging out: source.close();
```

### SSE gotchas

| Gotcha | Fix |
|---|---|
| Proxies buffer the response, so events arrive in bursts | Nginx: `proxy_buffering off;` or send `X-Accel-Buffering: no`; avoid compressing the stream at proxies that buffer |
| Idle connections closed by load balancers (often after 60 s) | Heartbeat every 15–30 s |
| HTTP/1.1 allows only ~6 connections per domain per browser; each tab's SSE uses one | Serve over HTTP/2 or HTTP/3 (multiplexed); or share one connection across tabs (BroadcastChannel/SharedWorker) |
| `EventSource` cannot send custom headers (like `Authorization`) | Use cookies (same-origin or `withCredentials: true` with CORS), or a `fetch`-based SSE client library that reads the stream |
| Only GET, text only | Send actions with normal POST requests; JSON-encode payloads |
| Serverless platforms limit response duration | Use a platform that supports streaming, or a managed real-time service |

AI token streaming (Book 10) is SSE: the model provider streams events to your backend, and your backend forwards them to the browser.

!!! challenge "Checkpoint: an SSE endpoint that resumes"
    Build an SSE endpoint that emits an event with an increasing `id` every second. In the browser, disconnect the network for 10 seconds and reconnect. You are ready to continue if the client resumes from the last event it received (the server reads `Last-Event-ID`) without missing or repeating events.

## Part 4: WebSockets

### The handshake

A WebSocket starts as an HTTP request that asks to switch protocols:

```text
GET /ws HTTP/1.1
Host: chat.example.com
Upgrade: websocket
Connection: Upgrade
Origin: https://app.example.com
Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==
Sec-WebSocket-Version: 13
Cookie: session=...

HTTP/1.1 101 Switching Protocols
Upgrade: websocket
Connection: Upgrade
Sec-WebSocket-Accept: s3pPLMBiTxaQ9kYGzzhZRbK+xOo=
```

After `101`, the TCP (or TLS) connection carries WebSocket **frames** in both directions: text, binary, `ping`, `pong` and `close` (with a status code such as 1000 normal, 1001 going away, 1008 policy violation, 1011 server error). Always use `wss://` (TLS) in production.

### Design a message protocol

WebSockets give you a pipe, not an API. Define typed messages with a `type` field and validate every incoming one:

```typescript
// shared/protocol.ts
import { z } from "zod";

export const ClientMessage = z.discriminatedUnion("type", [
  z.object({ type: z.literal("subscribe"), roomId: z.string().uuid() }),
  z.object({ type: z.literal("send"), roomId: z.string().uuid(),
             clientMessageId: z.string().uuid(), text: z.string().min(1).max(4000) }),
  z.object({ type: z.literal("typing"), roomId: z.string().uuid() }),
]);
export type ClientMessage = z.infer<typeof ClientMessage>;

export type ServerMessage =
  | { type: "message"; roomId: string; seq: number;
      author: string; text: string; sentAt: string }
  | { type: "ack"; clientMessageId: string; seq: number }
  | { type: "typing"; roomId: string; userId: string }
  | { type: "error"; code: string; message: string };
```

### Server (Node with the `ws` library alongside Hono)

```typescript
import { serve } from "@hono/node-server";
import { WebSocketServer, WebSocket } from "ws";

const server = serve({ fetch: app.fetch, port: 3000 });          // HTTP API as usual
// reject huge frames
const wss = new WebSocketServer({ noServer: true, maxPayload: 64 * 1024 });

const ALLOWED_ORIGINS = new Set(["https://app.example.com"]);

server.on("upgrade", async (req, socket, head) => {
  // 1. Origin check: browsers allow any site to open a WebSocket to you (no CORS here)
  if (!ALLOWED_ORIGINS.has(req.headers.origin ?? "")) return reject(socket, 403);
  // 2. Authenticate the handshake (session cookie, or a short-lived ticket)
  const user = await sessions.userFromCookieHeader(req.headers.cookie);
  if (!user) return reject(socket, 401);

  wss.handleUpgrade(req, socket, head, (ws) => onConnection(ws, user));
});

function reject(socket: import("node:stream").Duplex, status: number) {
  const reason = status === 401 ? "Unauthorized" : "Forbidden";
  socket.write(`HTTP/1.1 ${status} ${reason}\r\n\r\n`);
  socket.destroy();
}

type Conn = WebSocket & { isAlive?: boolean; rooms?: Set<string> };

function onConnection(ws: Conn, user: User) {
  ws.isAlive = true;
  ws.rooms = new Set();
  ws.on("pong", () => { ws.isAlive = true; });

  ws.on("message", async (raw, isBinary) => {
    if (isBinary)
      return send(ws, { type: "error", code: "BINARY_NOT_SUPPORTED", message: "Send JSON" });
    let parsed: ClientMessage;
    try {
      parsed = ClientMessage.parse(JSON.parse(raw.toString()));   // validate EVERY message
    } catch {
      return send(ws, { type: "error", code: "BAD_MESSAGE", message: "Invalid message" });
    }

    switch (parsed.type) {
      case "subscribe":
        // authorize per room, not just per connection
        if (!(await rooms.isMember(user.id, parsed.roomId)))
          return send(ws, { type: "error", code: "FORBIDDEN", message: "Not a member" });
        ws.rooms!.add(parsed.roomId);
        break;
      case "send": {
        if (!ws.rooms!.has(parsed.roomId))
          return send(ws, { type: "error", code: "NOT_SUBSCRIBED", message: "Join first" });
        if (!(await rateLimit.allow(`ws:${user.id}`, 20, 10)))     // 20 messages per 10 s
          return send(ws, { type: "error", code: "RATE_LIMITED", message: "Slow down" });
        // persist first (idempotent on clientMessageId)
        const saved = await messages.create(user.id, parsed);
        send(ws, { type: "ack", clientMessageId: parsed.clientMessageId, seq: saved.seq });
        await broadcast(parsed.roomId, { type: "message", ...toMessageDto(saved) });
        break;
      }
      case "typing":
        if (ws.rooms!.has(parsed.roomId))
          await broadcast(parsed.roomId, {
            type: "typing", roomId: parsed.roomId, userId: user.id,
          });
        break;
    }
  });
}

function send(ws: WebSocket, msg: ServerMessage) {
  if (ws.readyState !== WebSocket.OPEN) return;
  // backpressure: drop slow consumers
  if (ws.bufferedAmount > 1_000_000) return ws.close(1013, "Client too slow");
  ws.send(JSON.stringify(msg));
}

// single server; see Part 5 for many
async function broadcast(roomId: string, msg: ServerMessage) {
  for (const client of wss.clients as Set<Conn>) {
    if (client.rooms?.has(roomId)) send(client, msg);
  }
}

// Heartbeat: detect dead connections (laptop closed, network switched) that never sent "close"
setInterval(() => {
  for (const ws of wss.clients as Set<Conn>) {
    if (!ws.isAlive) { ws.terminate(); continue; }
    ws.isAlive = false;
    ws.ping();
  }
}, 30_000);
```

Key ideas in this code:

- **Authenticate the handshake and check `Origin`.** Browsers send cookies with WebSocket handshakes and do not apply CORS to them, so without an Origin check any website could open a socket as your user (cross-site WebSocket hijacking, Book 09).
- **Authorize every subscription and action**, not only the connection.
- **Validate and size-limit every message**; rate-limit per user.
- **Persist first, then broadcast**: the database is the source of truth; the socket is a fast notification channel.
- **Heartbeats** find dead connections; **backpressure** protects the server from slow clients.

If you cannot use cookies (for example a separate API domain), issue a **short-lived, single-use ticket** from an authenticated HTTP endpoint (`POST /api/ws-ticket` → valid for 30 s) and pass it in the connection URL. Never put long-lived tokens in URLs — they end up in logs.

### Client with reconnection and resync

```typescript
class RealtimeClient {
  private ws?: WebSocket;
  private attempt = 0;
  // highest seq seen, per room
  private lastSeq = new Map<string, number>();
  // "roomId:seq" (trim in very long sessions)
  private seen = new Set<string>();
  private closedByUser = false;

  constructor(private url: string, private onMessage: (m: ServerMessage) => void) {}

  connect() {
    this.closedByUser = false;
    this.ws = new WebSocket(this.url);
    this.ws.onopen = async () => {
      this.attempt = 0;
      for (const [roomId, seq] of this.lastSeq) {
        this.ws!.send(JSON.stringify({ type: "subscribe", roomId }));
        // catch up over HTTP (the endpoint returns the same { type: "message", ... } shape)
        const res = await fetch(`/api/rooms/${roomId}/messages?after=${seq}`);
        const missed = await res.json();
        missed.messages.forEach((m: ServerMessage) => this.handle(m));
      }
    };
    this.ws.onmessage = (e) => this.handle(JSON.parse(e.data));
    this.ws.onclose = () => {
      if (this.closedByUser) return;
      // backoff + jitter
      const delay = Math.min(30_000, 1000 * 2 ** this.attempt++) * (0.5 + Math.random());
      setTimeout(() => this.connect(), delay);
    };
  }

  private handle(m: ServerMessage) {
    if (m.type === "message") {
      const key = `${m.roomId}:${m.seq}`;
      // duplicate: arrived live AND in the resync
      if (this.seen.has(key)) return;
      this.seen.add(key);
      this.lastSeq.set(m.roomId, Math.max(m.seq, this.lastSeq.get(m.roomId) ?? 0));
    }
    // the UI inserts messages sorted by seq
    this.onMessage(m);
  }

  subscribe(roomId: string, fromSeq: number) {
    this.lastSeq.set(roomId, fromSeq);
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: "subscribe", roomId }));
    }
  }

  close() { this.closedByUser = true; this.ws?.close(1000); }
}
```

The same three rules apply to every real-time client: **reconnect with backoff and jitter, resync what was missed using a cursor, and deduplicate by ID**. Show the connection state in the UI ("Reconnecting…").

Libraries such as Socket.IO add rooms, automatic reconnection, acknowledgements and fallbacks on top of WebSockets (with their own protocol, so both sides must use it). They are a reasonable choice when you want those features ready-made.

## Part 5: Scaling real-time connections

Real-time connections are **long-lived state** on a specific server, which changes how you scale.

```text
            ┌──► server A  (users 1, 7, 9)  ─┐
clients ──► LB ─► server B  (users 2, 3)      ├──► Redis pub/sub (or NATS, Kafka)
            └──► server C  (users 4, 5, 8)  ─┘      channel "room:42"
User 1 sends to room 42 → A saves it → publishes to "room:42"
                         → A, B and C each deliver it to their local members
```

| Concern | Practice |
|---|---|
| **Fan-out across servers** | Publish every event to a broker (Redis pub/sub, Redis Streams, NATS, Kafka); each server subscribes and delivers to its own connections |
| **Connection limits** | Each connection uses memory and a file descriptor; raise `ulimit -n`; measure memory per connection; cap connections per server |
| **Load balancers and proxies** | Enable WebSocket Upgrade support (Book 08: `proxy_set_header Upgrade` / `Connection "upgrade"`); set idle timeouts above your heartbeat interval |
| **Deploys** | Draining servers close connections (code 1001); clients reconnect with jitter to avoid a "thundering herd"; resync makes it safe |
| **Autoscaling** | Scale on connection count and memory, not only CPU; new servers only receive new connections, so rebalance slowly |
| **Presence** | Keys with TTLs refreshed by heartbeats (`presence:user:42` expires after 60 s) |
| **Managed options** | Ably, Pusher, AWS API Gateway WebSocket APIs, AWS AppSync, Cloudflare Durable Objects, Supabase Realtime, Firebase — useful when you do not want to operate connection infrastructure |

Sticky sessions are not required when all servers share state through the broker and the database.

## Part 6: Testing and observing real-time features

- **Integration tests**: start the server, connect with a `ws` client in the test, send messages, assert received messages; test unauthorized handshakes (wrong Origin, no cookie) and forbidden subscriptions.
- **Reconnect tests**: drop the connection mid-stream and assert the client catches up without duplicates.
- **Load tests**: k6 can open thousands of WebSocket connections; measure delivery latency (send timestamp → receive), connection count per server, memory and broker throughput (Book 07).
- **Metrics**: open connections, connects/disconnects per minute, messages in/out per second, delivery latency, send-buffer drops, heartbeat timeouts.

## Common mistakes

| Mistake | Better |
|---|---|
| WebSockets for one-way updates | SSE (or polling) is simpler |
| Treating the socket as the source of truth | Persist first; socket is a notification channel; resync from the database |
| No reconnection or resync logic | Backoff with jitter, cursor-based catch-up, deduplication by ID |
| Authenticating only at connect time and never re-checking | Authorize every subscription and action; close sockets on logout or permission change |
| No `Origin` check on WebSocket handshakes | Allow-list origins (cross-site WebSocket hijacking) |
| No heartbeats | Ping/pong or SSE comments every 15–30 s |
| Unbounded messages and buffers | `maxPayload`, rate limits, `bufferedAmount` checks |
| Polling every second from every tab | Longer intervals, pause when hidden, ETags, or switch to SSE |
| Forgetting proxy settings | Disable buffering for SSE; enable Upgrade for WebSockets; tune idle timeouts |

## What comes next

You have built every major backend feature. The last chapter makes it trustworthy and observable: testing at each level, basic metrics, logs and traces, and a complete production-style API that combines Chapters 1–8.

!!! summary "Chapter summary"
    - HTTP is request–response; polling, long polling, SSE and WebSockets work around it with increasing capability and complexity.
    - Short polling: stop when final, pause when hidden, back off with jitter, and use ETags/304 to make "no change" cheap.
    - Long polling: hold the request until data or timeout; always pass a cursor.
    - SSE: `text/event-stream`, event IDs and `Last-Event-ID` for resume, built-in reconnect, heartbeats, no proxy buffering, HTTP/2.
    - WebSockets: HTTP Upgrade then frames both ways; design a typed protocol, validate and rate-limit every message, check Origin and authenticate the handshake, authorize every action, heartbeats, backpressure.
    - Clients: reconnect with backoff and jitter, resync with cursors, deduplicate by ID, show connection status.
    - Scale with a pub/sub broker, connection-aware autoscaling, graceful draining and correct proxy timeouts.

!!! exercise "Exercises"
    1. Build an order-status page three ways — short polling with ETags, SSE, and WebSocket — and compare code size, network traffic (DevTools) and update latency.
    2. Add `Last-Event-ID` replay to an SSE endpoint. Kill the server mid-stream, restart it, and verify the client receives every missed event exactly once.
    3. Build the WebSocket chat server above, then try to connect from a page on another origin. Confirm the Origin check rejects it.
    4. Run two server instances with Redis pub/sub and verify that users connected to different instances receive each other's messages.

!!! quiz "Quiz"
    1. A server instance can hold 50,000 open WebSocket connections. You have 4 instances behind a load balancer. User A on instance 1 sends a message to user B on instance 3. How does it get there?
    2. 10,000 clients poll every 2 seconds and 99% of responses are "no change". What is the request rate, and how do ETags and `304` reduce the cost?
    3. Why must every WebSocket message be validated and rate-limited like an HTTP request?
    4. An SSE stream works locally but behind the company's reverse proxy events arrive in bursts every 30 seconds. What is happening?
    5. During a deploy, all instances restart and 200,000 WebSocket clients reconnect at once. What goes wrong, and how do you prevent it?
