# Next.js, Server Components and Rendering on the Server

## Where we are

Chapter 5 settled where state lives in a client application. But a purely client-rendered app sends an empty HTML page, then JavaScript, then fetches data: slow first loads and weak SEO (Book 00, Chapter 7). This chapter covers rendering on the server with Next.js: when HTML is generated, how React Server Components keep code off the client, and how caching and streaming work.

Ideas this chapter uses:

- **Hydration**: attaching event handlers to server-rendered HTML so it becomes interactive (Book 00, Chapter 7).
- **Serialisation**: turning values into a format (such as JSON) that can be sent over the network; functions and class instances cannot be serialised.
- **Waterfall**: requests that must wait for each other, adding round trips (Chapter 3).

## The problem with pure client-side apps

A **Single-Page Application (SPA)** sends an almost-empty HTML file plus a big JavaScript bundle. The browser must download, parse and run the JS, then fetch data, then render. Results:

- Slow first view (especially on mid-range phones and slow networks).
- Weak SEO and social previews (crawlers may see an empty page).
- Data waterfalls (JS loads → component mounts → fetch starts).
- Large bundles that grow with every feature.

**Server rendering** fixes these by doing work on the server, close to the data. **Next.js** (by Vercel) is the most popular React framework that does this. This chapter teaches the **App Router** model (Next.js 13+, current in versions 15/16).

## Rendering strategies (first principles)

When and where is the HTML produced?

| Strategy | When HTML is made | Where | Good for |
|---|---|---|---|
| **CSR** (client-side rendering) | In the browser, after JS runs | Client | Apps behind login, highly interactive tools |
| **SSR** (server-side rendering) | On each request | Server | Personalized or frequently changing pages |
| **SSG** (static site generation) | At build time | Build server | Docs, blogs, marketing pages |
| **ISR** (incremental static regeneration) | At build, then re-generated in the background after a time or on demand | Server | Product pages, content that changes occasionally |
| **Streaming SSR** | Server sends HTML in chunks as parts become ready | Server | Pages with fast and slow parts |
| **Partial Prerendering (PPR)** / static shell | Static shell prebuilt, dynamic holes streamed per request | Both | Mostly-static pages with personalized bits |

Book 03 covers choosing among these in system design. Here we see how Next.js implements them.

### Hydration

With SSR, the server sends real HTML (fast to see), then the browser downloads JS and **hydrates**: React attaches event handlers and state to the existing HTML so it becomes interactive. Until hydration finishes, buttons do nothing. Hydration costs time proportional to how much JS and how many components there are — which is why reducing client JS matters.

!!! warning "Hydration mismatch"
    If the HTML rendered on the server differs from what the client renders the first time (e.g., using `Date.now()`, `Math.random()`, `window` width, or locale-dependent formatting during render), React warns about a hydration mismatch and may re-render. Render the same thing on both sides; move browser-only values into effects or client-only components.

## React Server Components (RSC)

This is the biggest change in React's history. Understand it from first principles.

**Idea:** some components never need to be interactive. A product description, a blog post body, a table of orders — they just display data. Why send their code to the browser at all?

- **Server Components** run **only on the server** (at build time or per request). They can be `async`, read databases and files directly, use secrets, and use heavy libraries (markdown parsers, syntax highlighters) — **none of their code goes to the browser**. They output a serialized description of UI (the RSC payload) plus HTML.
- **Client Components** are regular React components that run on the server (for initial HTML) **and** in the browser (for interactivity). You mark the boundary with `"use client"` at the top of a file.

```text
               Server                                  Browser
  ┌────────────────────────────────┐
  │ Page (Server Component)        │   HTML + RSC payload   ┌─────────────────────────┐
  │  ├─ ProductInfo (Server)       │ ─────────────────────► │ static parts: just HTML │
  │  │   reads DB directly         │                        │                         │
  │  └─ AddToCartButton ("use      │   + JS for client      │ AddToCartButton hydrates│
  │      client")                  │     components only    │ (interactive)           │
  └────────────────────────────────┘                        └─────────────────────────┘
```

In the Next.js App Router, **components are Server Components by default**.

```tsx
// app/products/[id]/page.tsx — a Server Component
import { db } from "@/lib/db";
import { notFound } from "next/navigation";
import { AddToCartButton } from "./add-to-cart-button";

export default async function ProductPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const product = await db.product.findUnique({ where: { id } });   // direct DB access, on the server
  if (!product) notFound();

  return (
    <article>
      <h1>{product.name}</h1>
      <p>{product.description}</p>
      <p>₹{(product.pricePaise / 100).toFixed(2)}</p>
      <AddToCartButton productId={product.id} />   {/* client island */}
    </article>
  );
}
```

```tsx
// app/products/[id]/add-to-cart-button.tsx
"use client";
import { useTransition } from "react";
import { addToCart } from "./actions";

export function AddToCartButton({ productId }: { productId: string }) {
  const [pending, start] = useTransition();
  return (
    <button type="button" disabled={pending} onClick={() => start(() => addToCart(productId))}>
      {pending ? "Adding…" : "Add to cart"}
    </button>
  );
}
```

### Rules of the boundary

- Server Components **can** import and render Client Components.
- Client Components **cannot import** Server Components, but they **can receive them as `children` or props** (the server renders them and passes the result).
- Props passed from Server to Client Components must be **serializable** (strings, numbers, plain objects, arrays, Dates, Promises — not functions, except Server Functions).
- Hooks (`useState`, `useEffect`) and browser APIs work only in Client Components.
- Push `"use client"` **down** to the leaves (the button, not the whole page) to keep client JS small.

!!! danger "Server code must stay on the server"
    A Server Component may use secrets, but if you pass a secret as a prop to a Client Component, it is sent to the browser. Use the `server-only` package in modules that must never be imported by client code; it causes a build error if they are.

!!! challenge "Checkpoint: server and client components"
    Build a Next.js page where a Server Component reads a list of products (from a file or database) and renders it, and a small Client Component (`"use client"`) adds an "Add to cart" button with a counter. You are ready to continue if the product-listing code does not appear in the browser's JavaScript bundle (check the Sources panel) and the button works.

## Server Functions (Server Actions)

A function marked `"use server"` runs on the server but can be called from the client — React handles the network request. Used for mutations (forms, buttons).

```tsx
// app/products/[id]/actions.ts
"use server";
import { z } from "zod";
import { revalidatePath } from "next/cache";
import { getSession } from "@/lib/auth";
import { db } from "@/lib/db";

export async function addToCart(productId: string) {
  const session = await getSession();                       // ALWAYS authenticate
  if (!session) throw new Error("Not signed in");
  const id = z.string().uuid().parse(productId);            // ALWAYS validate
  await db.cartItem.upsert({
    where: { userId_productId: { userId: session.userId, productId: id } },
    create: { userId: session.userId, productId: id, qty: 1 },
    update: { qty: { increment: 1 } },
  });
  revalidatePath("/cart");                                  // refresh cached pages that show the cart
}
```

!!! danger "Server Functions are public API endpoints"
    Anyone can call a Server Function with any arguments, just like a public HTTP endpoint. **Authenticate, authorize, and validate inputs inside every Server Function.** Never assume it is only called from your button.

## File-based routing in the App Router

```text
app/
├── layout.tsx                 # root layout: <html>, <body>, shared shell
├── page.tsx                   # "/"
├── loading.tsx                # Suspense fallback for this segment
├── error.tsx                  # error boundary for this segment ("use client")
├── not-found.tsx
├── products/
│   ├── page.tsx               # "/products"
│   └── [id]/
│       ├── page.tsx           # "/products/123"  (dynamic segment)
│       └── actions.ts
├── (marketing)/               # route group: organizes files, not part of URL
│   └── about/page.tsx         # "/about"
├── dashboard/
│   ├── layout.tsx             # nested layout (sidebar) persists across dashboard pages
│   └── settings/page.tsx      # "/dashboard/settings"
└── api/
    └── webhooks/route.ts      # Route Handler: a raw HTTP endpoint (GET/POST functions)
```

- **Layouts** wrap pages and **persist** between navigations (they do not re-render or lose state).
- **`loading.tsx`** automatically wraps the page in Suspense → instant loading UI while data streams.
- **`error.tsx`** is an error boundary for the segment.
- **`route.ts`** defines HTTP handlers for webhooks, public APIs, file downloads.
- **Middleware/Proxy** (`middleware.ts`, renamed `proxy.ts` in Next.js 16) runs before requests for redirects, auth checks, rewrites, A/B tests.

### Navigation

```tsx
import Link from "next/link";
<Link href="/products/42">Red Runner</Link>      {/* client-side navigation, prefetches in viewport */}

"use client";
import { useRouter, usePathname, useSearchParams } from "next/navigation";
const router = useRouter(); router.push("/cart");
```

## Caching and revalidation (conceptual)

Next.js can cache at several levels: fetched data, rendered routes (static), and the client router cache. The exact defaults have changed across versions (Next.js 15 made fetch uncached by default; Next.js 16 introduced explicit **Cache Components** with a `"use cache"` directive and `cacheLife`/`cacheTag`). The concepts stay the same:

- **Static** (built once, served from CDN) when the output does not depend on the request.
- **Dynamic** (rendered per request) when it uses cookies, headers, search params, or uncached data.
- **Revalidate by time** (`cacheLife("hours")` / `revalidate = 3600`) or **on demand** (`revalidatePath`, `revalidateTag`/`updateTag`) after a mutation.

```tsx
// Next.js 16 style: opt in to caching explicitly
import { cacheLife, cacheTag } from "next/cache";

async function getCategories() {
  "use cache";
  cacheLife("hours");
  cacheTag("categories");
  return db.category.findMany();
}
// After an admin edits categories: revalidateTag("categories")
```

!!! tip "Always check the docs for your version"
    Next.js caching APIs change between major versions. The principles (static vs dynamic, time-based vs on-demand invalidation, cache tags) are stable; the function names are not. Read the official docs for the version in your `package.json`.

## Streaming with Suspense

```tsx
export default async function ProductPage({ params }: Props) {
  const { id } = await params;
  const product = await getProduct(id);          // fast, needed for the main content
  return (
    <>
      <ProductInfo product={product} />
      <Suspense fallback={<ReviewsSkeleton />}>
        <Reviews productId={id} />                {/* async Server Component; slow; streams in later */}
      </Suspense>
    </>
  );
}
```

The browser receives the page shell and product info immediately; the reviews HTML arrives later **in the same response** and slots into place. No client JS needed for that.

## Metadata, images and fonts

```tsx
export async function generateMetadata({ params }: Props) {
  const { id } = await params;
  const p = await getProduct(id);
  return { title: `${p.name} | ShopCo`, description: p.summary,
           openGraph: { images: [p.imageUrl] } };
}
```

- `next/image`: automatic resizing, modern formats, lazy loading, required width/height (no layout shift).
- `next/font`: self-hosts fonts with zero layout shift.

## When not to use Next.js

- A dashboard behind login with no SEO needs and a separate backend → a Vite SPA with TanStack Router/Query is simpler and cheaper to host (static files).
- You want to avoid vendor-specific features → React Router framework mode, TanStack Start, Astro (content sites), or Remix-style approaches.
- Content-heavy sites with little interactivity → **Astro** ("islands architecture") ships almost no JS by default.

## Deploying Next.js

- **Vercel**: zero-config, made by the Next.js team.
- **Self-hosting**: `next build && next start` on a VPS behind Nginx, or a Docker image with `output: "standalone"` (Book 08). Netlify, Cloudflare (via OpenNext adapters), AWS Amplify and others also support it.
- **Static export**: `output: "export"` for fully static sites (no server features).

## What comes next

You can now render React on the server or the client as needed. The next concern is how the UI looks and stays consistent across a large product: styling approaches and design systems. Chapter 7 covers them.

!!! summary "Chapter summary"
    - CSR, SSR, SSG, ISR, streaming and PPR differ in when and where HTML is made.
    - Hydration makes server HTML interactive; avoid mismatches.
    - Server Components run only on the server (no client JS; direct data access). Client Components (`"use client"`) handle interactivity. Push the boundary to the leaves.
    - Server Functions are public endpoints: authenticate, authorize, validate.
    - App Router: file-based routes, nested persistent layouts, loading/error files, route handlers, middleware/proxy.
    - Cache static things, render dynamic things per request, revalidate by time or by tag.

!!! exercise "Exercises"
    1. Create a Next.js app with a product list (Server Component reading from a JSON file or SQLite) and product pages with dynamic routes.
    2. Add a client "Add to cart" button calling a Server Function that validates input.
    3. Add a slow `Reviews` Server Component (artificial 2-second delay) inside Suspense; observe streaming in the Network tab.
    4. Use the bundle analyzer to compare client JS size before and after moving `"use client"` from the page to a single button.

!!! quiz "Quiz"
    1. Match each page to a rendering strategy (SSG, ISR, SSR, CSR): a marketing page, a product page whose price changes hourly, a personalised account dashboard, an internal admin tool behind login.
    2. A Server Component tries to pass `onSelect={() => ...}` to a Client Component. What error do you get, and why?
    3. A Server Function `deleteOrder(id)` is only called from a button visible to admins. Is it safe without an authorization check inside? Explain.
    4. Why is it better to place `"use client"` on a small `LikeButton` rather than on the whole page layout?
    5. A page shows a hydration mismatch warning: the server rendered "10:00" and the client rendered "10:01". What causes this and how do you fix it?
