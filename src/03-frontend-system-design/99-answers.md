# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## What Frontend System Design Is, and a Framework for It

**Checkpoint.** "Fast" is not a requirement; "LCP under 2.5 s at p75 on 4G" is.

1. Requirements and scope. You may design for the wrong features (for example, no posting or stories), ignore constraints (SEO, offline, devices) and run out of time on details that do not matter.
2. "Public product pages must rank in search" pushes towards SSR/SSG. "Messages must appear within 1 second for both participants" pushes towards WebSocket rather than polling.
3. When a user changes their name or avatar, one entity updates and every post displaying it updates consistently; it also avoids duplicate data in memory.
4. A server layer owned by the frontend team that shapes APIs for specific screens. It combines several backend calls into one (fewer round trips), and keeps secrets and tokens on the server.
5. Requirement clarification, breadth of concerns covered, depth in the important areas, trade-off reasoning, and communication (also user focus).

## Rendering Strategy and Application Architecture

**Checkpoint.** Static and cached strategies are cheapest; personalised pages need per-request rendering or client fetching.

1. Every data request now travels from the edge to the distant database, often several times per page, instead of within one data centre. Edge rendering helps only when the data is also near the edge (or cached there).
2. Building 2 million pages takes too long and pages go stale between builds. Use ISR or cached SSR with revalidation by time or by tag when prices change.
3. Server Components or islands (no JavaScript for static parts), selective or lazy hydration (hydrate only what is visible or interacted with), and streaming (hydrate parts as they arrive).
4. One deployable unit with enforced internal boundaries gives most of the modularity benefit without the runtime cost, version skew and duplicated dependencies of independent frontends.
5. Code can be deployed dark and released gradually, then turned off instantly if it misbehaves. Risk: accumulated old flags create untested combinations and dead code unless they are removed.

## Data, APIs and Client-Server Communication

**Checkpoint.** With offsets, inserted rows shift every later page; a cursor (for example "items older than ID 57") is stable.

1. Newly inserted posts shift the offsets, so items repeat (or are skipped if posts are deleted). Use cursor (keyset) pagination.
2. Like: optimistic (low risk, easy to roll back, users expect instant feedback). Money transfer: pessimistic (wait for confirmation; showing success that may be wrong is unacceptable), with an idempotency key.
3. Resync from the last received message ID or sequence number, deduplicate by message ID, keep ordering by sequence (sort or buffer gaps), and show connection status while reconnecting.
4. Each write sends the version it was based on; the server rejects writes based on an old version (conflict). The user sees a conflict message with both values and chooses (or the app merges automatically for mergeable fields).
5. When screens need data from many related entities with different shapes per screen (avoiding over- and under-fetching). It costs query complexity limits, caching difficulty and the risk of expensive queries (N+1 resolvers).

## Cross-Cutting Concerns: Performance, Accessibility, i18n, Security, Observability

**Checkpoint.** Items like "fast" or "accessible" fail this test; "INP under 200 ms" or "every control reachable with Tab" pass.

1. Word order and plural rules differ by language (some have several plural forms). Use ICU message format with placeholders and plural rules (`{count, plural, one {# item} other {# items}}`) and let translators control the sentence.
2. The browser blocks the script. Review it, then allow the specific domain (or use nonces/hashes); keep third-party scripts minimal because they can do anything your own code can.
3. The source map for that build, uploaded privately to your error-tracking service. Public source maps reveal your original source code.
4. INP (Interaction to Next Paint). RUM tools report INP with the slow interaction's target element and, with long-animation-frame data, the responsible script.
5. Version skew. Keep old assets available for a while after deploy, catch chunk-load errors and reload the page (or prompt the user), and use content-hashed file names.

## Micro-Frontends and Large-Scale Frontend Organization

**Checkpoint.** Route-level splits by business domain minimise coordination; shared state should be tiny (user, cart count).

1. A modular monolith or monorepo with clear boundaries. Micro-frontends solve organisational scale (many teams needing independent deploys); for one team they add runtime overhead, duplication and complexity with no benefit.
2. Larger downloads (two copies of React) and broken behaviour where components or hooks from one React instance are used by another (context and hooks fail across instances).
3. Iframes give strong isolation (styles, scripts, failures) but poor performance, layout and accessibility integration. Module Federation shares dependencies and renders natively in one page but gives weak isolation (a crash or CSS leak can affect others).
4. A shared store couples teams' release cycles and internal data shapes; URL and events form a small, versioned contract.
5. The shell and routing, shared design system, build and deployment pipelines, observability, performance budgets and governance of shared dependencies.

## Case Study: Design an Autocomplete / Typeahead Component

**Checkpoint.** Either abort the previous request or ignore responses whose query no longer equals the input.

1. Debounce: send only after the user pauses, which avoids requests for every intermediate prefix. Throttle would send requests during fast typing that are immediately obsolete.
2. Typically one request for "laptop" if the user typed continuously. Deleting back to "lap" uses the cached result if "lap" was requested earlier; otherwise one new request.
3. `role="combobox"`, `aria-expanded` (list open), `aria-controls` (which listbox), `aria-activedescendant` (which option is highlighted) and `aria-autocomplete="list"`; the list has `role="listbox"` and options `role="option"` with `aria-selected`.
4. Different products need different looks; the hook provides tested behaviour (state, keyboard, ARIA, fetching) and teams supply markup, while the default UI covers the common case.
5. Never build HTML strings from the name. Split the text into parts and render them as text nodes (for example wrapping the match in `<mark>` via elements), so names cannot inject markup (XSS).

## Case Study: Design a Social News Feed

**Checkpoint.** DOM size should not grow with the number of posts loaded; that is the point of virtualisation.

1. Inserting content above the user's reading position moves the content they are reading (layout shift) and loses their place. A pill lets them choose when to load the new posts.
2. The virtualiser cannot know row positions without heights. Estimate heights, measure rows as they render (for example with `ResizeObserver`), and correct positions; reserve image space with known aspect ratios.
3. The client generates a key once per post attempt and sends it with every retry. The server stores the result for that key and returns it for repeats instead of creating another post.
4. Send image dimensions (or aspect ratio) with the API data and set width/height or `aspect-ratio`; use placeholders of the final size.
5. Prefetch the next page when the user nears the end, and media for posts just below the viewport. Too much prefetching wastes data on mobile networks and competes with content the user is waiting for.

## Case Studies: Chat Application and Collaborative Document Editor

**Checkpoint.** The client-generated message ID makes duplicates detectable; the outbox keeps the message until acknowledged.

1. Detect the gap (103–104 missing), request the missing range from the server, and display messages in sequence order (buffering 105 or showing it with a gap indicator until filled).
2. OT transforms each incoming operation against concurrent operations (usually with a central server ordering them) so positions are adjusted. CRDTs give every character a unique, ordered identity so concurrent inserts merge deterministically without transformation; all replicas converge.
3. Chat sends and receives frequently in both directions (messages, typing indicators, read receipts); WebSocket gives one bidirectional low-latency channel. SSE is one-way.
4. Duplicate notifications and duplicate connections (double load), and inconsistent unread state. Use one shared connection through a SharedWorker or a leader tab with BroadcastChannel.
5. Anchor comments to relative positions (CRDT item IDs or positions that are transformed with edits) instead of absolute character offsets.

## Case Studies: E-commerce Product Page and Checkout, Plus Practice Problems

**Checkpoint.** The plan should separate cacheable content from per-request data and name the freshness limit explicitly.

1. Serve the static page (description, images) and fetch price and stock on the client or stream them from the server with a short cache (or no cache), showing a skeleton for that region.
2. The client can be modified; prices, discounts, taxes and stock must be computed from server data to prevent tampering and stale prices.
3. Redirect parameters can be forged or the redirect can be lost. Confirm payment from the provider's signed webhook (and/or by querying the provider's API) on the server.
4. Disable the button while submitting, and send one idempotency key per checkout attempt; the server stores the result for that key and returns it for repeats.
5. Adaptive bitrate streaming (choosing quality from bandwidth to avoid stalls) and buffering/preloading strategy; also accessibility of controls and captions, or memory use for long sessions.
