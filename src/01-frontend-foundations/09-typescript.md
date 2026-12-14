# TypeScript: JavaScript With Types

## Where we are

Chapters 4–8 used plain JavaScript, where a misspelled property or a missing `null` check is only discovered when the code runs, often in production. TypeScript adds a type checker that finds these mistakes while you type. Every later book (React, Node.js backends, AI tools) uses TypeScript, so this chapter is the foundation for all of them.

Ideas this chapter uses:

- **Object shapes**: JavaScript objects are bags of named properties (Chapter 4); a type describes which properties exist and what values they hold.
- **External data**: data from APIs, forms and files can contain anything; it is only "typed" after you check it.
- **Compile step**: TypeScript code is converted to plain JavaScript before running; the types are removed in the process (erased).

## The problem

JavaScript lets you do this:

```javascript
function total(items) {
  return items.reduce((sum, i) => sum + i.price * i.qty, 0);
}
total([{ price: 100, quantity: 2 }]);   // NaN — typo: "quantity" vs "qty"
```

No error until it runs — maybe in production, in front of a customer. In a large codebase with many developers, these mistakes multiply: renamed fields, missing null checks, wrong argument order.

**TypeScript (TS)** adds **static types** to JavaScript. A **type checker** reads your code *before* it runs and reports mistakes like the one above. In 2026, TypeScript is the default for professional JavaScript projects, frontend and backend.

## First principle: types describe the shape of data

A **type** is a description of what a value can be. TypeScript checks that every use of a value matches its type. Then the types are **erased**: the output is plain JavaScript. Types have **zero runtime cost** — and zero runtime protection (more on that below).

```typescript
type Item = { price: number; qty: number };

function total(items: Item[]): number {
  return items.reduce((sum, i) => sum + i.price * i.qty, 0);
}

total([{ price: 100, quantity: 2 }]);
// Error: Object literal may only specify known properties,
// and 'quantity' does not exist in type 'Item'.
```

## Setup

```bash
npm install -D typescript
npx tsc --init        # creates tsconfig.json
npx tsc --noEmit      # type-check only
```

Modern tools (Vite, Next.js, Bun, Deno, and Node 22.6+/23 with type stripping) run `.ts` files directly. Turn on strict mode — always:

```json
{
  "compilerOptions": {
    "strict": true,
    "noUncheckedIndexedAccess": true,
    "target": "ES2022",
    "module": "ESNext",
    "moduleResolution": "Bundler"
  }
}
```

## Basic types

```typescript
let id: number = 5;
let name: string = "Asha";
let active: boolean = true;
let tags: string[] = ["a", "b"];
let pair: [string, number] = ["age", 30];     // tuple: fixed length and types
let anything: unknown;                         // could be anything; must check before use
let nothing: null = null;
let notSet: undefined = undefined;
```

**Type inference**: you usually do not need to write types for variables. TS figures them out:

```typescript
const count = 5;               // inferred: 5 (literal), widening to number for let
const user = { name: "Asha", age: 30 };   // inferred: { name: string; age: number }
```

Write types on **function parameters**, **public APIs**, and **data from outside** (API responses). Let inference handle the rest.

## Object types: type vs interface

```typescript
type User = {
  id: string;
  name: string;
  email?: string;            // optional
  readonly createdAt: Date;  // cannot be reassigned
};

interface Product {
  id: string;
  title: string;
  price: number;
}
interface DigitalProduct extends Product {
  downloadUrl: string;
}
```

`type` and `interface` are nearly interchangeable for objects. Common team rule: use `type` by default (it can also describe unions and more); use `interface` when you want extension/merging. Be consistent.

## Union types and narrowing

A **union** means "one of these":

```typescript
type Status = "idle" | "loading" | "success" | "error";   // string literal union
let s: Status = "loading";
s = "done";   // Error: '"done"' is not assignable to type 'Status'

function format(value: string | number) {
  if (typeof value === "number") {
    return value.toFixed(2);        // here TS knows value is number
  }
  return value.toUpperCase();       // here TS knows value is string
}
```

Checking the type to let TS know which branch you are in is called **narrowing**. You narrow with `typeof`, `instanceof`, `in`, equality checks, and `Array.isArray`.

### Discriminated unions (the most useful TS pattern)

Model states where each state has exactly the fields that make sense:

```typescript
type RequestState<T> =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "success"; data: T }
  | { status: "error"; error: string };

function render(state: RequestState<User[]>) {
  switch (state.status) {
    case "idle":    return "Press load";
    case "loading": return "Loading…";
    case "success": return `${state.data.length} users`;   // data exists only here
    case "error":   return `Failed: ${state.error}`;
    default: {
      const _exhaustive: never = state;    // compile error if we forget a case
      return _exhaustive;
    }
  }
}
```

This makes **impossible states impossible**. Compare with `{ loading: boolean; error?: string; data?: T }`, which allows nonsense like `loading: true` with an error *and* data at the same time.

## Functions

```typescript
function greet(name: string, greeting = "Hello"): string {
  return `${greeting}, ${name}`;
}

const add = (a: number, b: number): number => a + b;

type Handler = (event: MouseEvent) => void;      // function type

function log(message: string, ...rest: unknown[]): void { console.log(message, ...rest); }

async function getUser(id: string): Promise<User> { /* ... */ }
```

!!! challenge "Checkpoint: model states that cannot go wrong"
    Define a type `RequestState` for loading data that can be `idle`, `loading`, `success` (with `data`) or `error` (with `message`), as a discriminated union. Write a `render(state)` function with a `switch` on the tag. You are ready to continue if accessing `state.data` outside the `success` case is a compile error, and adding a new state makes the compiler complain until you handle it.

## Generics: types with parameters

A **generic** is a type that takes another type as input, like a function takes a value.

```typescript
function first<T>(items: T[]): T | undefined {
  return items[0];
}
first([1, 2, 3]);        // T = number → returns number | undefined
first(["a", "b"]);       // T = string

type ApiResponse<T> = { data: T; error: null } | { data: null; error: string };

// Constrain: T must have an id
function byId<T extends { id: string }>(items: T[]): Map<string, T> {
  return new Map(items.map(i => [i.id, i]));
}
```

## Utility types

TS includes helpers that transform types:

```typescript
type User = { id: string; name: string; email: string; password: string };

type PublicUser   = Omit<User, "password">;           // remove fields
type UserPreview  = Pick<User, "id" | "name">;         // keep fields
type UserUpdate   = Partial<Omit<User, "id">>;         // all optional (for PATCH)
type FullUser     = Required<User>;                    // all required
type Frozen       = Readonly<User>;
type RolePerms    = Record<"admin" | "editor", string[]>;  // object with these keys

type Fn = (a: number) => Promise<string>;
type R  = Awaited<ReturnType<Fn>>;                     // string
type P  = Parameters<Fn>;                              // [a: number]
```

## any vs unknown

- `any` turns off type checking. It spreads silently and defeats the point of TS. **Avoid it.**
- `unknown` means "I do not know yet". You must narrow it before using it. **Use this for outside data.**

```typescript
function parse(json: string): unknown {
  return JSON.parse(json);
}
const v = parse('{"a":1}');
v.a;                        // Error: 'v' is of type 'unknown'
if (typeof v === "object" && v !== null && "a" in v) { /* safe */ }
```

## The runtime gap: validate external data

TypeScript types disappear at runtime. If your API returns `{ "price": "100" }` (a string) while your type says `price: number`, TS cannot know. Data from **APIs, forms, URLs, localStorage, environment variables, AI model outputs** must be **validated at runtime**.

Use a schema library — **Zod** (most popular), Valibot, ArkType — that both validates at runtime *and* produces the TS type:

```typescript
import { z } from "zod";

const ProductSchema = z.object({
  id: z.string(),
  title: z.string().min(1),
  price: z.number().int().nonnegative(),       // paise
  tags: z.array(z.string()).default([]),
});
type Product = z.infer<typeof ProductSchema>;  // the TS type, derived from the schema

const res = await fetch("/api/products/1");
const product = ProductSchema.parse(await res.json());   // throws if shape is wrong
// product is now fully typed AND verified
```

!!! tip "One schema, many uses"
    The same Zod schema can validate forms on the frontend, validate request bodies on the backend, generate API docs, and define structured output for LLMs (Book 10). Sharing schemas between frontend and backend removes a whole class of bugs.

## Typing the DOM and events

```typescript
const input = document.querySelector<HTMLInputElement>("#email");
if (input) input.value = "a@b.com";       // must handle null

const form = document.getElementById("signup") as HTMLFormElement;  // assertion: "trust me"

button.addEventListener("click", (e: MouseEvent) => { /* ... */ });
```

!!! warning "Type assertions (as) can lie"
    `as` tells TS "trust me". If you are wrong, you get runtime errors TS cannot catch. Prefer narrowing (`if (el instanceof HTMLFormElement)`) over `as` when possible. Never use `as any` to silence errors.

## Other useful features

```typescript
// Literal "as const": readonly, narrowest types
const ROLES = ["admin", "editor", "viewer"] as const;
type Role = (typeof ROLES)[number];          // "admin" | "editor" | "viewer"

// satisfies: check a value matches a type without losing its specific inferred type
const routes = {
  home: "/",
  product: "/products/:id",
} satisfies Record<string, string>;

// Template literal types
type EventName = `on${Capitalize<"click" | "hover">}`;   // "onClick" | "onHover"

// keyof and indexed access
type UserKeys = keyof User;                   // "id" | "name" | "email" | "password"
type EmailType = User["email"];               // string
```

## Enums: prefer unions

TypeScript has `enum`, but many teams avoid it because it generates extra runtime code and does not work with the new "type stripping" mode in Node. Use string literal unions or `as const` objects instead:

```typescript
const OrderStatus = { Pending: "pending", Paid: "paid", Shipped: "shipped" } as const;
type OrderStatus = (typeof OrderStatus)[keyof typeof OrderStatus];
```

## How to adopt TypeScript

1. Start with `strict: true` from day one in new projects.
2. Type function boundaries; let inference do the inside.
3. Validate all external data with a schema.
4. Model states with discriminated unions.
5. Ban `any` with a lint rule (`@typescript-eslint/no-explicit-any`); use `unknown`.
6. Treat type errors as real bugs, not annoyances.

## What comes next

TypeScript, like JSX and modern CSS, needs to be transformed before browsers can run it efficiently. Real projects also need dependency management, linting and formatting. Chapter 10 explains npm, bundlers like Vite, ESLint, Prettier and the rest of the toolchain.

!!! summary "Chapter summary"
    - TS checks types before running; types are erased at runtime.
    - Use `strict` mode. Let inference work; annotate boundaries.
    - Unions + narrowing; discriminated unions make impossible states impossible.
    - Generics for reusable typed code; utility types to transform types.
    - Prefer `unknown` over `any`. Validate external data at runtime with Zod.
    - Prefer literal unions / `as const` over enums.

!!! exercise "Exercises"
    1. Convert your to-do app to TypeScript with `strict: true`.
    2. Model a payment flow with a discriminated union: `pending`, `authorized` (with authCode), `captured` (with amount), `failed` (with reason).
    3. Write a generic `groupBy<T, K extends string>(items: T[], key: (t: T) => K): Record<K, T[]>`.
    4. Fetch from a public API and validate the response with Zod; break the schema on purpose to see the error.

!!! quiz "Quiz"
    1. `const data: User = await res.json();` compiles, but the app crashes on `data.email.toLowerCase()`. Why did TypeScript not catch it, and what is the fix?
    2. What is the difference between `any` and `unknown`? Show what each allows you to do with `value.foo`.
    3. Write the type of a function `first` that returns the first element of any array, keeping the element type.
    4. Given `type User = { id: string; name: string; email: string; role: "admin" | "member" }`, write the types for: an update payload where every field is optional except `id`; a public profile with only `id` and `name`.
    5. How do you make a `switch` over a union fail to compile when a new member is added and not handled?
