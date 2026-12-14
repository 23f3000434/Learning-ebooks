# Case Study: Design a Social News Feed

## Where we are

Chapter 6 designed one component. This case study designs a full page: a social news feed. It combines cursor pagination and caching (Chapter 3), virtualisation of long lists (Book 02, Chapter 10), image loading and layout stability (Book 04 previews), real-time "new posts" updates and optimistic posting with idempotency keys.

Ideas this chapter uses:

- **Virtualisation**: rendering only the rows near the viewport, so a list of thousands of items costs the same as a list of 30.
- **Cursor pagination**: loading the next page with a marker from the last item, stable while new items arrive (Chapter 3).
- **Placeholder (LQIP/blurhash)**: a tiny blurred preview shown while the real image loads.

Design the web client for a news feed like those in large social networks: an infinite, personalized list of posts with text, images and video, likes and comments, and new posts arriving in real time.

## Requirements

**Functional (core):**

1. Browse an infinite, personalized feed of posts.
2. Like/unlike and comment on posts.
3. Create a post with text and images.
4. See new posts arrive without reloading.

Out of scope (state it): stories, messaging, ads system internals, ranking algorithm.

**Non-functional:**

- Hundreds of millions of users; many on mid-range Android phones over 4G.
- Fast first view: LCP < 2.5 s at p75; smooth scrolling (no jank) even after 500+ posts.
- Interactions feel instant (INP < 200 ms).
- Accessible; internationalized (RTL included).
- Feed is behind login → no SEO need for the feed itself (individual public posts may need SEO).

## Architecture

```text
Browser
 ├─ App shell (server-rendered: header, nav, composer placeholder)
 ├─ Feed route
 │    ├─ FeedList (virtualized)
 │    │    └─ PostCard × N  (header, text, MediaGrid/VideoPlayer, ActionBar, CommentsPreview)
 │    ├─ NewPostsPill ("5 new posts ↑")
 │    └─ Composer (lazy-loaded editor + uploader)
 ├─ Data layer: normalized cache (posts, users), feed pages, mutation queue
 ├─ Real-time: one SSE/WebSocket connection per tab
 └─ Service worker: app shell + static assets cache
             │
             ▼
     BFF (feed API: aggregates ranking + posts + users + counts)  ── CDN for media
```

**Rendering strategy:** server-render the shell and the **first page** of the feed (streamed), so content appears without waiting for client JS; hydrate interactive parts (action buttons, composer) selectively; subsequent pages are fetched on the client.

## Data model

```typescript
type User = { id: string; name: string; handle: string; avatarUrl: string };
type Media = { id: string; type: "image" | "video"; url: string; width: number; height: number;
               blurhash?: string; posterUrl?: string };
type Post = {
  id: string; authorId: string; text: string; media: Media[];
  createdAt: string; likeCount: number; commentCount: number; likedByMe: boolean;
};

// Normalized client cache
type Store = {
  users: Record<string, User>;
  posts: Record<string, Post>;
  feed: { postIds: string[]; nextCursor: string | null; status: "idle" | "loading" | "error" };
  pendingNewPostIds: string[];   // arrived via real-time, not yet shown
};
```

Normalization means a like updates `posts[id]` once, and every place showing that post updates.

!!! challenge "Checkpoint: infinite scroll that stays fast"
    Build a feed of 5,000 mock posts with variable heights using a virtualisation library and an `IntersectionObserver` trigger to load the next page. You are ready to continue if the number of DOM nodes stays roughly constant while scrolling and returning from a post's detail page restores the scroll position.

## Interface (API)

```text
GET /api/feed?cursor=<opaque>&limit=10
→ { posts: Post[], users: User[], nextCursor: string | null }

POST /api/posts/:id/like        (Idempotency via PUT semantics)
DELETE /api/posts/:id/like
→ { likeCount, likedByMe }

POST /api/media/upload-url  { contentType, size }  → { uploadUrl, mediaId }   (pre-signed)
POST /api/posts  { text, mediaIds[] }   Idempotency-Key: <uuid>  → { post, author }

GET /api/posts/:id/comments?cursor=…&limit=20

Real-time (SSE): event: feed.new_posts  data: { count, latestPostId }
                 event: post.counts     data: { postId, likeCount, commentCount }
```

Why cursor pagination: posts are inserted at the top constantly; offset pagination would duplicate/skip items.

## Deep dives

### 1. Infinite scrolling and virtualization

- **Trigger loading** with an IntersectionObserver sentinel ~1–2 screens before the end (prefetch distance), not scroll events.
- **Virtualize**: after hundreds of posts, keep only the posts near the viewport in the DOM. Posts have **variable heights** (text length, media) → use a virtualizer that measures items after render, and reserve media space with known aspect ratios to avoid jumps.
- **Preserve scroll position** when navigating to a post and back: keep the feed cache and virtualizer offsets in memory (or restore by post ID anchor).
- **Memory**: cap cached pages in very long sessions; drop media elements far off-screen.
- **Accessibility**: use `role="feed"` with `article` items having `aria-posinset`/`aria-setsize` (or -1 if unknown); keyboard shortcuts (J/K to move between posts); provide a way to reach the footer.

### 2. Media performance

- Images served by an image CDN with `srcset` per width and AVIF/WebP; dimensions known from the API → no layout shift.
- Show a **blurhash/LQIP** placeholder, then the real image.
- **Lazy-load** below-the-fold media; eager-load and prioritize (`fetchpriority="high"`) the first post's image (LCP).
- **Video**: no autoplay with sound; autoplay muted only when ≥50% visible (IntersectionObserver), pause when out of view; adaptive streaming (HLS) with a poster image; load the player code lazily.

### 3. New posts in real time

Inserting new posts at the top while the user reads would shift content (terrible UX and CLS). Instead: receive `feed.new_posts` events → store IDs in `pendingNewPostIds` → show a **"5 new posts" pill** → on click, prepend and scroll to top. Count updates (`post.counts`) patch cached posts in place, batched per animation frame.

### 4. Likes: optimistic updates

Click → immediately toggle `likedByMe` and adjust `likeCount` in the cache → send request → on failure, roll back and show a toast. Rapid repeated clicks: keep the **final intended state** and send only that (debounce per post), avoiding request storms and flip-flopping.

### 5. Creating a post

- **Composer** code is lazy-loaded on focus (rich text, mention autocomplete, emoji picker are heavy).
- **Drafts** persisted to localStorage/IndexedDB so a crash or accidental navigation does not lose text.
- **Image upload**: client-side validation (type, size) → optional client-side resize/compress (canvas/WebAssembly) → request pre-signed URL → upload directly to object storage with progress → create post with `mediaIds`.
- **Idempotency key** so a retried submit never creates duplicate posts. Show the new post optimistically at the top with a "Posting…" state.

### 6. Performance budget for first load

- Server-rendered first page; critical CSS inline; JS for the feed route split from composer, comments, video player.
- Preconnect to the media CDN; preload the LCP image.
- Defer analytics and non-critical widgets until idle.

### 7. Error handling and offline

- Feed page fetch fails → keep shown posts, show "Couldn't load more. Retry" at the bottom.
- Offline → banner; cached feed still scrollable (service worker + persisted cache of the last N posts); likes queued in an outbox and replayed when online.
- Error boundary per PostCard: one malformed post never breaks the feed.

### 8. Security and safety

- Post text rendered as text (escaped); links auto-detected by parsing into React nodes, with `rel="noopener noreferrer nofollow ugc"`.
- Rich content (if any HTML) sanitized on the server **and** client.
- Media URLs from trusted CDN domains only (CSP `img-src`).

### 9. Observability

Track feed-specific metrics: time to first post, scroll depth, posts viewed, frames dropped during scroll, like failure rate, real-time connection drops — segmented by device class.

## Trade-offs summary

| Decision | Choice | Trade-off |
|---|---|---|
| First page | Server-rendered and streamed | Server cost vs much faster first view on slow devices |
| Pagination | Cursor | No jumping to page N (not needed for feeds) |
| New posts | "New posts" pill | Slight delay to see new content vs stable reading |
| Real-time | SSE (server → client) | Likes/comments sent via HTTP; WebSocket only if two-way needed |
| List rendering | Virtualization with measured heights | Complexity; find-in-page limits |
| Likes | Optimistic with rollback | Rare visible rollbacks |


## What comes next

The news feed is mostly read-heavy with occasional writes. The next case studies are dominated by real-time, two-way interaction: a chat application and a collaborative document editor. Chapter 8 designs both.

!!! quiz "Quiz"
    1. New posts arrive while the user is reading. Why show a "5 new posts" pill instead of inserting them at the top immediately?
    2. Feed items have variable heights (text, images, videos). What problem does that cause for virtualisation, and how is it solved?
    3. A user posts with a photo on a flaky network and the request times out. Explain how an idempotency key prevents a duplicate post when the client retries.
    4. Images in the feed cause layout shift. Give two fixes.
    5. How would you decide which posts to prefetch or pre-render, and what is the risk of prefetching too much?
