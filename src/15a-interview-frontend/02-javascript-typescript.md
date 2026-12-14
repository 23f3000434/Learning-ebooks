# JavaScript and TypeScript

## Where we are

Chapter 1 covered markup, styling and accessibility. This chapter covers the language: JavaScript fundamentals (types, scope, closures, `this`, prototypes, the event loop, promises) and TypeScript (types, generics, narrowing, utility types). The source chapters are Book 01, Chapters 4–9.

Ideas this chapter uses:

- **Event loop**: the mechanism that runs callbacks from task and microtask queues when the call stack is empty (Book 01, Chapter 6).
- **Closure**: a function plus the variables of the scope it was created in (Book 01, Chapter 5).
- **Type narrowing**: TypeScript refining a union type after a check such as `typeof` or a discriminant (Book 01, Chapter 9).

## Language fundamentals

### Q1. What are the primitive types in JavaScript? [J]

`string`, `number`, `bigint`, `boolean`, `undefined`, `null`, `symbol`. Everything else is an object (including arrays and functions). Primitives are immutable and compared by value; objects are compared by reference. `typeof null` is `"object"` — a historical bug.

### Q2. `==` vs `===`? [J]

`===` compares without type conversion; `==` converts types first with surprising rules (`"" == 0` is true, `null == undefined` is true). Use `===` always, except the idiom `x == null` to check for both `null` and `undefined`, if your team allows it.

### Q3. `var`, `let` and `const`? [J]

`var` is function-scoped, hoisted and initialized to `undefined`, and can be redeclared. `let` and `const` are block-scoped and hoisted but in a "temporal dead zone" until their declaration runs (accessing them earlier throws). `const` prevents reassignment of the binding, not mutation of the object it points to. Default to `const`, use `let` when reassigning, avoid `var`.

### Q4. What is a closure? Give a practical example. [J/M]

A closure is a function together with the variables from the scope where it was created; it keeps access to them even after that scope has finished. Uses: data privacy, function factories, memoization, event handlers and callbacks that remember context.

```javascript
function createCounter() {
  let count = 0;                     // private
  return { increment: () => ++count, get: () => count };
}
```

A classic bug: `for (var i = 0; i < 3; i++) setTimeout(() => console.log(i))` prints 3,3,3 because all callbacks share one `var i`; `let` creates a new binding per iteration and prints 0,1,2.

### Q5. How does `this` work? [M]

`this` is determined by **how a function is called**: as a method (`obj.fn()`) → `obj`; plain call → `undefined` in strict mode (global object in sloppy mode); with `new` → the new object; with `call`/`apply`/`bind` → the given value. Arrow functions do not have their own `this`; they use `this` from the surrounding scope — which is why they are handy for callbacks inside methods.

### Q6. Explain prototypal inheritance. [M]

Every object has an internal link to a prototype object. Property lookups that fail on the object continue up the prototype chain. `class` syntax is mostly syntax over this: methods live on `ClassName.prototype`, and `extends` links prototypes. `Object.create(proto)` creates an object with a given prototype.

### Q7. Explain the event loop. [M]

JavaScript runs on a single thread with a call stack. Asynchronous work (timers, network, I/O) is handled by the browser or Node, which queue callbacks when ready. The event loop: run the current task to completion; then run **all microtasks** (promise callbacks, `queueMicrotask`, `MutationObserver`); then, in browsers, possibly render; then take the next **task** (macrotask: timers, I/O, user events).

```javascript
console.log(1);
setTimeout(() => console.log(2));
Promise.resolve().then(() => console.log(3));
console.log(4);
// 1, 4, 3, 2
```

Long synchronous work blocks rendering and input — break it up or move it to a Web Worker.

### Q8. Promises vs async/await; how do you handle errors? [J/M]

A promise represents a future value with states pending, fulfilled or rejected. `async/await` is syntax over promises that reads like synchronous code. Handle errors with `try/catch` around `await` (or `.catch()`); unhandled rejections crash Node processes and log errors in browsers. Run independent operations concurrently with `Promise.all` (fails fast), `Promise.allSettled` (all results), `Promise.race` / `Promise.any`. A common mistake is `await` inside a loop for independent requests, which serializes them.

### Q9. What is the difference between shallow and deep copies? [J/M]

A shallow copy (`{...obj}`, `Object.assign`, `arr.slice()`) copies top-level properties; nested objects are shared. A deep copy duplicates everything; use `structuredClone(obj)` (handles dates, maps, sets, cycles; not functions or class prototypes). `JSON.parse(JSON.stringify())` loses dates, `undefined`, functions and fails on cycles.

### Q10. What are `map`, `filter` and `reduce`? Implement `map`. [J]

Array methods that return new values without mutating: `map` transforms each item, `filter` keeps items passing a test, `reduce` accumulates into one value.

```javascript
Array.prototype.myMap = function (fn, thisArg) {
  const out = new Array(this.length);
  for (let i = 0; i < this.length; i++) if (i in this) out[i] = fn.call(thisArg, this[i], i, this);
  return out;
};
```

### Q11. Explain debounce vs throttle. [J/M]

Debounce delays running a function until calls have stopped for N ms (search-as-you-type, resize end). Throttle runs it at most once every N ms during continuous calls (scroll handlers, mouse move). Implementations are in Chapter 5.

### Q12. What are ES modules, and how do they differ from CommonJS? [M]

ES modules (`import`/`export`) are static — imports are known at parse time, enabling tree shaking — asynchronous, strict by default, and use live bindings. CommonJS (`require`/`module.exports`) is dynamic and synchronous, used historically in Node. Modern Node supports both; new code should use ESM. Dynamic `import()` loads modules on demand (code splitting).

### Q13. What are `Map`, `Set`, `WeakMap` and when to use them? [M]

`Map` is a key-value collection with any key type, insertion order and a size; better than objects for dynamic keys. `Set` stores unique values. `WeakMap`/`WeakSet` hold keys weakly (objects only), so entries do not prevent garbage collection — useful for caching data associated with DOM nodes or objects without leaks.

### Q14. What causes memory leaks in frontend apps? [M]

Event listeners, intervals and subscriptions not removed when components unmount; references kept in global caches or closures; detached DOM nodes still referenced; growing arrays or maps that are never cleared. Find them with the DevTools Memory panel (heap snapshots, compare before and after) and fix with cleanup functions (`removeEventListener`, `AbortController`, effect cleanups).

### Q15. What is event delegation and event propagation? [J]

Events go through capture (window down to target), target, and bubble (back up). **Delegation** attaches one listener to a common ancestor and uses `event.target.closest(selector)` to handle events from many children, including ones added later — fewer listeners, simpler dynamic lists. `stopPropagation()` stops further propagation; `preventDefault()` cancels the default action (following a link, submitting a form).

### Q16. How do you cancel a fetch request? [M]

Create an `AbortController`, pass `signal` to `fetch`, and call `controller.abort()`; the promise rejects with an `AbortError`. Use it for search-as-you-type (cancel stale requests), component unmounts and timeouts (`AbortSignal.timeout(5000)`).

!!! challenge "Checkpoint: predict the output"
    Write five small snippets mixing `setTimeout`, `Promise.resolve().then` and `async`/`await` with `console.log`, predict the order on paper, then run them. You are ready to continue if all five predictions are correct and you can explain each with tasks and microtasks.

## TypeScript

### Q17. Why use TypeScript? [J]

It catches type errors before runtime, documents code through types, enables reliable refactoring and editor autocomplete, and scales large codebases and teams. It compiles to JavaScript; types are erased at runtime — so external data still needs runtime validation (Zod).

### Q18. `interface` vs `type`? [J/M]

Both describe object shapes. `interface` can be extended and **merged** by redeclaration (useful for augmenting library types); `type` aliases can express unions, intersections, mapped and conditional types, and tuples. Many teams use `type` by default and `interface` for public, extendable object contracts. Consistency matters more than the choice.

### Q19. `any` vs `unknown` vs `never`? [M]

`any` turns off type checking (avoid). `unknown` accepts any value but forces you to narrow before use — the safe choice for external data. `never` is the type with no values: functions that never return, and the result of exhaustive narrowing — useful for exhaustiveness checks:

```typescript
type Shape = { kind: "circle"; r: number } | { kind: "square"; size: number };
function area(s: Shape) {
  switch (s.kind) {
    case "circle": return Math.PI * s.r ** 2;
    case "square": return s.size ** 2;
    default: { const _exhaustive: never = s; return _exhaustive; }   // compile error if a case is missing
  }
}
```

### Q20. What are generics? [M]

Type parameters that let functions and types work with many types while preserving relationships: `function first<T>(arr: T[]): T | undefined`. Constraints restrict them: `<T extends { id: string }>`. They power typed collections, API clients (`get<User>("/me")`) and hooks.

### Q21. Explain utility types like `Partial`, `Pick`, `Omit`, `Record`, `ReturnType`. [M]

`Partial<T>` makes all properties optional; `Required<T>` the opposite; `Pick<T, K>` selects properties; `Omit<T, K>` removes them; `Record<K, V>` builds an object type with keys K; `ReturnType<typeof fn>` and `Parameters<typeof fn>` extract function types; `Awaited<T>` unwraps promises. Example: `type UserUpdate = Partial<Omit<User, "id" | "createdAt">>`.

### Q22. What is a discriminated union and why is it useful? [M]

A union of object types sharing a literal "tag" property (`status: "loading" | "success" | "error"`). Checking the tag narrows the type, so you can only access `data` when `status === "success"`. It models UI states and API results precisely and makes illegal states unrepresentable.

### Q23. How do you type API responses safely? [M/S]

Types do not exist at runtime, so define a schema (Zod/Valibot) and infer the type from it: `const User = z.object({...}); type User = z.infer<typeof User>;` then parse responses at the boundary. Or generate types and clients from an OpenAPI schema or use end-to-end typed RPC (tRPC, server functions). Never cast unknown JSON with `as User`.


## What comes next

Chapter 3 covers the frameworks built on this language: React (rendering, state, effects, hooks) and Next.js (Server Components, rendering modes and caching).

!!! quiz "Quiz"
    1. What does this print, and why? `for (var i = 0; i < 3; i++) setTimeout(() => console.log(i));` How do you fix it?
    2. Order these: `console.log('a'); setTimeout(() => console.log('b')); Promise.resolve().then(() => console.log('c')); console.log('d');`
    3. What is the difference between `==` and `===`? Give one surprising `==` result.
    4. Write a TypeScript type for a function that takes an object and a key of that object and returns the value at that key.
    5. Explain `unknown` versus `any`, and when to use each.
