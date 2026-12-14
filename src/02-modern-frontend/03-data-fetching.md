# Data Fetching, Server State, Suspense and Error Boundaries

## Where we are

Chapter 2 covered state that belongs to the browser. Data from a server is different: it is owned elsewhere, can change without you knowing, and must be loaded, cached, refreshed and invalidated. Book 01, Chapter 6 showed raw `fetch` and its problems (races, retries, loading states). This chapter introduces server-state libraries, Suspense for loading states, error boundaries and live data.

Ideas this chapter uses:

- **Cache**: a stored copy of a response reused until it is considered stale (Book 00, Chapter 6).
- **Race condition**: an older response arriving after a newer one and overwriting it (Book 01, Chapter 6).
- **Polling, SSE and WebSocket**: three ways to keep data live, from repeated requests to a server push connection (Book 01, Chapter 8).

## First principle: server state is not client state

There are two very different kinds of data in a frontend app:

| | Client state | Server state |
|---|---|---|
| Owner | The browser | The server (database) |
| Examples | Is the menu open? Which tab? Form draft text | Products, user profile, orders, messages |
| Truth | Always correct locally | Your copy can be **stale** at any moment |
| Needs | Simple storage | Fetching, caching, deduping, refetching, invalidation, retries, pagination, optimistic updates |

Most "state management" pain in React apps comes from treating server state like client state — copying API data into Redux or `useState` and trying to keep it fresh by hand. The modern answer: use a **server-state library** (on the client) or **fetch on the server** (Server Components, loaders).

## TanStack Query (React Query)

TanStack Query is the most popular library for server state on the client. It is a **cache** keyed by **query keys**, with smart rules for when to refetch.

```bash
npm install @tanstack/react-query
```

```tsx
// main.tsx
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 30_000, retry: 2 } },
});

createRoot(root).render(
  <QueryClientProvider client={queryClient}>
    <App />
  </QueryClientProvider>
);
```

### Reading data: useQuery

```tsx
import { useQuery } from "@tanstack/react-query";

async function fetchProduct(id: string): Promise<Product> {
  const res = await fetch(`/api/products/${id}`);
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return ProductSchema.parse(await res.json());
}

function ProductPage({ id }: { id: string }) {
  const { data, isPending, isError, error, refetch, isFetching } = useQuery({
    queryKey: ["product", id],          // cache key: unique per resource
    queryFn: () => fetchProduct(id),
  });

  if (isPending) return <Spinner />;
  if (isError) return <ErrorBox message={error.message} onRetry={refetch} />;
  return (
    <article>
      <h1>{data.name}</h1>
      {isFetching && <small>Updating…</small>}
    </article>
  );
}
```

What you get for free:

- **Caching**: navigate away and back → instant render from cache.
- **Deduplication**: 5 components asking for `["product", "7"]` → 1 request.
- **Stale-while-revalidate**: show cached data immediately, refetch in the background if stale.
- **Refetch on window focus / reconnect**: data refreshes when the user returns to the tab.
- **Retries** with backoff; **cancellation**; **garbage collection** of unused cache.
- **Race safety**: responses for old keys never overwrite newer ones.

### staleTime vs gcTime

- **staleTime**: how long data is considered **fresh**. While fresh, no refetch happens. Default 0 (always stale → refetch on mount/focus). Set it according to how often the data really changes (e.g., 30 s for a product list, `Infinity` for static config).
- **gcTime** (garbage collection time): how long **unused** cached data is kept in memory. Default 5 minutes.

### Writing data: useMutation and invalidation

```tsx
function AddToCartButton({ productId }: { productId: string }) {
  const qc = useQueryClient();
  const mutation = useMutation({
    mutationFn: (qty: number) =>
      fetch("/api/cart", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ productId, qty }),
      }).then(r => { if (!r.ok) throw new Error("Failed"); return r.json(); }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cart"] }),   // mark cart stale → refetch
  });

  return (
    <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(1)}>
      {mutation.isPending ? "Adding…" : "Add to cart"}
    </button>
  );
}
```

### Optimistic updates

Update the UI **before** the server confirms, and roll back if it fails. Makes apps feel instant (likes, toggles, reordering).

```tsx
const toggleLike = useMutation({
  mutationFn: (postId: string) => api.toggleLike(postId),
  onMutate: async (postId) => {
    await qc.cancelQueries({ queryKey: ["post", postId] });
    const previous = qc.getQueryData<Post>(["post", postId]);
    qc.setQueryData<Post>(["post", postId], p => p && {
      ...p, liked: !p.liked, likes: p.likes + (p.liked ? -1 : 1) });
    return { previous };                               // context for rollback
  },
  onError: (_err, postId, ctx) => qc.setQueryData(["post", postId], ctx?.previous),
  onSettled: (_d, _e, postId) => qc.invalidateQueries({ queryKey: ["post", postId] }),
});
```

### Pagination and infinite scroll

```tsx
const q = useInfiniteQuery({
  queryKey: ["feed"],
  queryFn: ({ pageParam }) => fetchFeed({ cursor: pageParam }),
  initialPageParam: null as string | null,
  getNextPageParam: (lastPage) => lastPage.nextCursor ?? undefined,
});
// q.data.pages.flatMap(p => p.items); q.fetchNextPage(); q.hasNextPage
```

Cursor-based pagination ("give me items after this ID") is preferred over page numbers for feeds, because new items do not shift pages (Book 05/06).

### Prefetching

Fetch data **before** the user needs it — on hover over a link, or when a route is likely next:

```tsx
<Link to={`/products/${p.id}`}
      onMouseEnter={() => qc.prefetchQuery({ queryKey: ["product", p.id], queryFn: () => fetchProduct(p.id) })}>
```

Other server-state libraries: **SWR** (by Vercel, simpler), **RTK Query** (Redux Toolkit), **Apollo Client**/**urql**/**Relay** (GraphQL).

## Suspense: declarative loading states

**Suspense** lets a component "wait" for something (code or data), while React shows a **fallback** from the nearest `<Suspense>` boundary above it.

```tsx
import { Suspense, lazy } from "react";

const Settings = lazy(() => import("./Settings"));   // code-split component

function App() {
  return (
    <Suspense fallback={<PageSkeleton />}>
      <Settings />
    </Suspense>
  );
}
```

With data: TanStack Query's `useSuspenseQuery`, React's `use(promise)`, and framework loaders/Server Components all integrate with Suspense:

```tsx
function ProductDetails({ id }: { id: string }) {
  const { data } = useSuspenseQuery({ queryKey: ["product", id], queryFn: () => fetchProduct(id) });
  return <h1>{data.name}</h1>;      // no isPending checks: data is guaranteed here
}

<Suspense fallback={<DetailsSkeleton />}>
  <ProductDetails id={id} />
</Suspense>
```

### Designing loading states with boundaries

You choose **where** to put Suspense boundaries — that decides which parts of the page load together:

```tsx
<Layout>
  <Suspense fallback={<HeaderSkeleton />}><UserMenu /></Suspense>
  <Suspense fallback={<ProductSkeleton />}>
    <ProductDetails id={id} />
    <Suspense fallback={<ReviewsSkeleton />}>
      <Reviews id={id} />                {/* slower: streams in later, doesn't block details */}
    </Suspense>
  </Suspense>
</Layout>
```

!!! tip "Skeletons over spinners"
    A **skeleton** (grey shapes of the final layout) reduces perceived waiting and prevents layout shift. Match skeleton sizes to real content.

!!! warning "Avoid waterfalls"
    If `ProductDetails` fetches, renders, and only then `Reviews` starts fetching, the requests run **sequentially** (a waterfall). Start independent fetches in parallel: prefetch at the route level, use loaders, or start promises higher up and pass them down.

!!! challenge "Checkpoint: cache a list and a detail"
    Using TanStack Query, build a list page and a detail page for posts from a public API. Navigate list → detail → list. You are ready to continue if returning to the list shows data instantly from cache, a background refetch happens, and the Network tab shows no duplicate requests when two components use the same query key.

## Error boundaries

If a component throws during rendering, React unmounts the whole tree — a blank white screen. An **error boundary** catches errors in its subtree and shows a fallback instead.

```tsx
import { ErrorBoundary } from "react-error-boundary";

<ErrorBoundary
  fallbackRender={({ error, resetErrorBoundary }) => (
    <div role="alert">
      <p>Something went wrong loading reviews.</p>
      <button type="button" onClick={resetErrorBoundary}>Try again</button>
    </div>
  )}
  onError={(error, info) => reportToSentry(error, info)}
>
  <Suspense fallback={<ReviewsSkeleton />}>
    <Reviews id={id} />
  </Suspense>
</ErrorBoundary>
```

Error boundaries catch errors during **rendering** (and suspended data that rejects). They do **not** catch errors in event handlers or async code you run yourself — handle those with try/catch and show an error state.

Place boundaries like Suspense: around **independent sections**, so one broken widget does not kill the page, plus one at the top as a last resort.

## Polling and live data

Some screens must stay fresh without the user refreshing: order tracking, dashboards, job progress, notifications, chat. There are three approaches on the client (Book 05 Chapter 8 builds the server side of each):

| Approach | How it feels | Use when |
|---|---|---|
| **Polling** | Refetch every N seconds | Updates every 10–60 s are fine; simplest and most robust |
| **Server-Sent Events** | Server pushes events down one long HTTP response | One-way live updates: notifications, progress, feeds, AI streaming |
| **WebSocket** | Two-way persistent connection | Chat, collaboration, multiplayer |

### Polling with TanStack Query

```tsx
const { data: job } = useQuery({
  queryKey: ["export-job", jobId],
  queryFn: () => api.getExportJob(jobId),
  // poll every 2 s while running; stop when finished (return false)
  refetchInterval: (query) => {
    const status = query.state.data?.status;
    return status === "done" || status === "failed" ? false : 2_000;
  },
  refetchIntervalInBackground: false,   // default: pause while the tab is hidden
});
```

Already built in, and worth knowing:

- `refetchOnWindowFocus` (on by default) refetches stale queries when the user returns to the tab — often enough "freshness" without any polling.
- `refetchOnReconnect` refetches after the network comes back.
- Requests are deduplicated: ten components using the same query key poll once, not ten times.

Good polling habits: poll only while the data can still change, only while visible, and slow down when nothing changes. Polling a list every second from every open tab is how a small app overloads its own API.

### Pushing live events into the cache

With SSE or WebSockets, the server tells you **what changed**; TanStack Query stays the single place your components read from. Either write the new data into the cache, or mark the affected queries stale so they refetch:

```tsx
// Mounted once near the root, e.g. in the authenticated layout
function useLiveUpdates() {
  const queryClient = useQueryClient();

  useEffect(() => {
    const source = new EventSource("/api/events");          // reconnects automatically

    source.addEventListener("order.updated", (e) => {
      type OrderUpdate = { id: string; status: OrderStatus };
      const update = JSON.parse((e as MessageEvent).data) as OrderUpdate;
      // Small, complete change: write it directly into the cached order
      queryClient.setQueryData<Order>(["order", update.id], (old) =>
        old ? { ...old, status: update.status } : old);
      // Lists that show this order: mark stale, refetch if on screen
      queryClient.invalidateQueries({ queryKey: ["orders"] });
    });

    source.addEventListener("notification", () => {
      queryClient.invalidateQueries({ queryKey: ["notifications"] });
    });

    // After a reconnect, events may have been missed: refetch everything that is on screen
    source.onopen = () => queryClient.invalidateQueries({ refetchType: "active" });

    return () => source.close();                             // close on unmount / logout
  }, [queryClient]);
}
```

Rules that keep live data correct:

- **One connection per tab**, shared by the whole app — not one per component.
- **The server response is the truth**: events update or invalidate the cache; they do not live in separate component state.
- **Resync after reconnect** (refetch, or resume from the last event ID) — events sent while you were offline are lost otherwise.
- **Ignore duplicates and stale events** by comparing IDs or versions.
- **Show connection status** ("Live", "Reconnecting…") on screens where freshness matters.
- **Do not move content under the user's eyes**: for feeds, show a "5 new posts" button instead of inserting items above what they are reading, and announce important updates to screen readers (Chapter 8).

## Where data fetching is going (2026)

The trend is to fetch data **as early as possible, as close to the data as possible**:

1. **Route loaders** (React Router, TanStack Router): start fetching when navigation begins, in parallel with loading the route's code.
2. **React Server Components** (Next.js App Router, others): components run on the server and read the database or APIs directly; the browser receives the rendered result. No client-side fetching code at all for initial data.
3. **Client-side server-state libraries** remain essential for highly interactive client data: infinite feeds, polling dashboards, optimistic UIs, offline.

We cover Server Components in the Next.js chapter.

## What comes next

You can now read server data reliably. Writing data back is the other half: forms with validation, submission, server errors and optimistic updates. Chapter 4 covers forms in React.

!!! summary "Chapter summary"
    - Server state (remote, can be stale) ≠ client state (local UI). Treat them differently.
    - TanStack Query: query keys, caching, dedupe, background refetch, retries, mutations, invalidation, optimistic updates, infinite queries, prefetching.
    - `staleTime` controls freshness; `gcTime` controls memory.
    - Suspense shows fallbacks while code/data loads; you design loading states by placing boundaries.
    - Error boundaries contain render errors; event-handler errors need try/catch.
    - Fetch early and in parallel; avoid waterfalls.
    - Live data: poll with `refetchInterval` (stop when final, pause when hidden), or push SSE/WebSocket events into the cache with `setQueryData` / `invalidateQueries`; resync after reconnect.

!!! exercise "Exercises"
    1. Build a product list and detail page with TanStack Query; observe cache behavior with the Devtools (`@tanstack/react-query-devtools`).
    2. Add an optimistic "favorite" toggle with rollback; simulate failure by making the API fail 50% of the time.
    3. Build an infinite feed with `useInfiniteQuery` and IntersectionObserver.
    4. Wrap independent sections in Suspense + ErrorBoundary; throw an error in one section and confirm the rest still works.
    5. Show a background job's progress first by polling with `refetchInterval`, then with SSE events written into the cache. Compare the number of requests in the Network panel.

!!! quiz "Quiz"
    1. With the default `staleTime: 0`, what happens when the user switches back to the browser tab showing a query's data? What `staleTime` would you set for a list of countries?
    2. A page fetches the user, then (after it arrives) the user's orders, then each order's items. Draw the request timeline and explain how to remove the waterfall.
    3. An error thrown inside an `onClick` handler is not caught by the nearest error boundary. Why, and how should it be handled?
    4. A query key is `["orders"]` but the component also filters by status. What bug appears, and what is the correct key?
    5. A live order-status screen polls every 3 seconds. Give three improvements so it stops wasting requests.
