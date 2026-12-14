# JavaScript Part 2: Scope, Closures, this, Prototypes and Modules

## Where we are

Chapter 4 taught JavaScript's values and functions. This chapter explains the rules that decide how those functions behave: which variables they can see, how they keep variables alive after returning, what `this` refers to, how objects inherit and how files share code. React hooks, event handlers, debouncing and code splitting (Books 01–04) all depend on these rules.

Ideas this chapter uses:

- **Functions are values**: functions can be stored in variables, passed as arguments and returned from other functions (Chapter 4).
- **References**: objects are shared by reference, so two variables can point to the same object (Chapter 4).
- **Garbage collection**: memory for objects that nothing refers to any more is freed automatically (Book 00, Chapter 2). A closure keeps its variables alive because it still refers to them.

These topics separate people who "use" JavaScript from people who understand it. They are also asked in almost every frontend interview.

## Scope: where a variable can be seen

**Scope** is the region of code where a variable is accessible.

- **Global scope**: declared outside everything. Visible everywhere. Avoid creating globals.
- **Function scope**: declared inside a function. Visible only inside it.
- **Block scope**: `let` and `const` declared inside `{ }` (if, for, while) are visible only inside that block. (`var` ignores blocks — another reason to avoid it.)

```javascript
const app = "shop";               // global

function checkout() {
  const total = 100;              // function scope
  if (total > 50) {
    const discount = 10;          // block scope
    console.log(app, total, discount);   // all visible
  }
  console.log(discount);          // ReferenceError: discount is not defined
}
```

### Lexical scope and the scope chain

JavaScript uses **lexical scope**: what a function can see is decided by **where it is written** in the code, not where it is called. When looking up a variable, JS checks the current scope, then the enclosing one, and so on up to global. This is the **scope chain**.

```javascript
const x = "global";
function outer() {
  const x = "outer";
  function inner() {
    console.log(x);   // "outer" — found in the nearest enclosing scope
  }
  return inner;
}
outer()();
```

## Hoisting and the temporal dead zone

Before running code, JS sets up all declarations in each scope. This is called **hoisting**.

- **Function declarations** are hoisted fully: you can call them before their line.
- `var` is hoisted and set to `undefined`.
- `let`/`const` are hoisted but **not initialized**. Accessing them before their line throws a ReferenceError. The region before the declaration is the **temporal dead zone (TDZ)**.

```javascript
sayHi();                 // works
function sayHi() { console.log("hi"); }

console.log(a);          // undefined (var)
var a = 1;

console.log(b);          // ReferenceError (TDZ)
let b = 2;
```

## Closures

**A closure is a function bundled together with the variables from the scope where it was created.** The function keeps access to those variables even after the outer function has finished.

```javascript
function makeCounter() {
  let count = 0;                 // private variable
  return function () {
    count += 1;
    return count;
  };
}

const counterA = makeCounter();
counterA(); // 1
counterA(); // 2

const counterB = makeCounter();
counterB(); // 1  — its own separate `count`
```

`makeCounter` finished running, but `count` was not destroyed, because the returned function still references it. Each call to `makeCounter` creates a new scope with its own `count`.

### Why closures matter in real code

1. **Private state** (as above) — data that cannot be touched from outside.
2. **Callbacks and event handlers** remember the variables they need:

```javascript
function setupButton(button, productId) {
  button.addEventListener("click", () => addToCart(productId));  // closure over productId
}
```

3. **Function factories and configuration**:

```javascript
const makeLogger = (prefix) => (msg) => console.log(`[${prefix}] ${msg}`);
const dbLog = makeLogger("db");
dbLog("connected");   // [db] connected
```

4. **Debounce** — a classic interview question, built on a closure:

```javascript
function debounce(fn, delayMs) {
  let timerId;                          // remembered between calls
  return function (...args) {
    clearTimeout(timerId);
    timerId = setTimeout(() => fn.apply(this, args), delayMs);
  };
}

const onSearchInput = debounce((text) => fetchResults(text), 300);
// Typing "shoes" quickly calls fetchResults only once, 300 ms after the last key.
```

5. **React hooks** are closures. "Stale closure" bugs in React (an effect seeing an old value of state) come directly from this mechanism (Book 02).

### The classic loop closure question

```javascript
for (var i = 0; i < 3; i++) {
  setTimeout(() => console.log(i), 0);
}
// prints 3, 3, 3   — one shared `var i`, which is 3 when the timers run

for (let i = 0; i < 3; i++) {
  setTimeout(() => console.log(i), 0);
}
// prints 0, 1, 2   — `let` creates a new binding for each iteration
```

!!! challenge "Checkpoint: build a closure"
    Write `makeCounter()` that returns an object with `increment()` and `value()` functions, keeping the count private (no property on the returned object holds it). Create two counters and show they are independent. You are ready to continue if `counterA.count` is `undefined` and incrementing A does not change B.

## `this`

`this` is a special value that depends on **how a function is called** (not where it is written) — except for arrow functions.

| How the function is called | `this` is |
|---|---|
| `obj.method()` | `obj` |
| `plainFunction()` | `undefined` in strict mode / modules (the global object in old sloppy mode) |
| `new Constructor()` | the newly created object |
| `fn.call(x)`, `fn.apply(x)`, `fn.bind(x)` | `x` |
| Event handler `el.addEventListener("click", function(){})` | the element |
| **Arrow function** | the `this` of the surrounding scope (arrows do not have their own) |

```javascript
const user = {
  name: "Asha",
  greet() { return `Hi ${this.name}`; },
};

user.greet();                 // "Hi Asha"
const g = user.greet;
g();                          // TypeError or "Hi undefined": `this` is lost!

const bound = user.greet.bind(user);
bound();                      // "Hi Asha"
```

Arrow functions solve the common "lost this in a callback" problem:

```javascript
class Timer {
  seconds = 0;
  start() {
    setInterval(() => {       // arrow: uses start()'s `this`, the Timer
      this.seconds++;
    }, 1000);
  }
}
```

!!! tip "Rule of thumb"
    Use regular methods for object/class methods. Use arrow functions for callbacks inside them. Do not use arrow functions as object methods if they need `this`.

## Prototypes and classes

JavaScript objects can **inherit** from other objects. Every object has a hidden link to another object called its **prototype**. When you read a property that the object does not have, JS looks up the **prototype chain**.

```javascript
const animal = { eats: true };
const dog = Object.create(animal);   // dog's prototype is animal
dog.barks = true;

dog.barks;   // true (own property)
dog.eats;    // true (found on prototype)
```

That is how `[1,2].map` works: arrays do not each store a `map` function; they all inherit it from `Array.prototype`.

**Classes** are a cleaner syntax over prototypes:

```javascript
class Account {
  #balance = 0;                     // private field (real privacy, # syntax)
  static bankName = "OpenBank";     // belongs to the class, not instances

  constructor(owner) {
    this.owner = owner;
  }

  deposit(amount) {
    if (amount <= 0) throw new Error("Amount must be positive");
    this.#balance += amount;
    return this;                    // allows chaining
  }

  get balance() { return this.#balance; }   // getter: read like a property
}

class SavingsAccount extends Account {
  constructor(owner, rate) {
    super(owner);                   // must call parent constructor first
    this.rate = rate;
  }
  addInterest() {
    this.deposit(this.balance * this.rate);
  }
}

const acc = new SavingsAccount("Asha", 0.05);
acc.deposit(1000).addInterest();
acc.balance;   // 1050
acc.#balance;  // SyntaxError: private
```

!!! note "Classes vs functions in modern frontend"
    Modern React uses functions and hooks, not classes. But classes are still common in backend code (NestJS, services), in libraries, and in custom errors. Prefer **composition** (combining small objects/functions) over deep **inheritance** chains.

## Modules

A **module** is a file with its own scope that explicitly **exports** what others may use and **imports** what it needs. This prevents global-variable chaos.

```javascript
// math.js
export const PI = 3.14159;
export function area(r) { return PI * r * r; }
export default function circumference(r) { return 2 * PI * r; }

// app.js
import circumference, { area, PI } from "./math.js";
import * as math from "./math.js";
```

- **Named exports**: many per file; import with the exact name in `{}`.
- **Default export**: one per file; import with any name. (Many teams prefer only named exports for consistency and better refactoring.)

In the browser:

```html
<script type="module" src="app.js"></script>
```

Module scripts are deferred automatically, run in strict mode, and have their own scope.

**Dynamic import** loads code only when needed (**code splitting**, Book 04):

```javascript
button.addEventListener("click", async () => {
  const { openEditor } = await import("./editor.js");   // downloaded on first click only
  openEditor();
});
```

### ESM vs CommonJS

| | ES Modules (ESM) | CommonJS (CJS) |
|---|---|---|
| Syntax | `import` / `export` | `require()` / `module.exports` |
| Where | Browsers, modern Node | Older Node packages |
| Loading | Static (analyzable → tree-shaking) | Dynamic |

New code should use **ESM**. In Node, set `"type": "module"` in `package.json` or use `.mjs` files.

## Immutability and copying (deeper)

Since objects are shared by reference, accidental mutation is a top source of bugs. Techniques:

```javascript
const frozen = Object.freeze({ a: 1 });   // shallow freeze: changes silently ignored (throw in strict mode)

// Updating nested data immutably
const state = { user: { name: "Asha", prefs: { theme: "light" } }, items: [1, 2] };
const next = {
  ...state,
  user: { ...state.user, prefs: { ...state.user.prefs, theme: "dark" } },
  items: [...state.items, 3],
};
// state is unchanged; next shares unchanged parts (structural sharing)
```

Libraries like **Immer** let you write "mutating" code that produces immutable updates; Redux Toolkit uses it.

## Iterators and generators (brief)

Anything you can loop over with `for...of` is an **iterable** (arrays, strings, Maps, Sets). **Generators** create iterables lazily with `function*` and `yield`:

```javascript
function* idGenerator() {
  let id = 1;
  while (true) yield id++;
}
const ids = idGenerator();
ids.next().value;   // 1
ids.next().value;   // 2
```

Async generators (`async function*` + `for await...of`) are used for **streaming** data — for example, reading an AI model's response token by token (Book 10).

## What comes next

You now understand how JavaScript code runs line by line. But real programs constantly wait: for the network, timers and user input. Chapter 6 explains how JavaScript waits without freezing the page: the event loop, promises and `async`/`await`.

!!! summary "Chapter summary"
    - Scope is lexical; `let`/`const` are block-scoped; TDZ before declaration.
    - A closure = function + the variables it captured. Used for private state, callbacks, debounce, hooks.
    - `this` depends on the call site; arrow functions take `this` from outside.
    - Prototypes power inheritance; classes are syntax on top. Prefer composition.
    - Use ES modules; dynamic `import()` for code splitting.
    - Update objects immutably; spread is shallow.

!!! exercise "Exercises"
    1. Write `once(fn)` that returns a function which runs `fn` only the first time it is called.
    2. Write `throttle(fn, ms)`: at most one call every `ms`. Explain the difference from debounce.
    3. Predict the output of the `var` vs `let` loop example, then explain using closures.
    4. Create a `Stack` class with private storage (`#items`) and methods `push`, `pop`, `peek`, `size`.

!!! quiz "Quiz"
    1. What does `for (var i = 0; i < 3; i++) setTimeout(() => console.log(i));` print? What changes with `let`, and why?
    2. In an ES module: `const o = { n: 1, f() { return this.n; } }; const g = o.f; g();` What happens, and how do you fix it in two different ways?
    3. Accessing a `let` variable before its declaration throws, but accessing a `var` gives `undefined`. Explain both with hoisting and the temporal dead zone.
    4. A search box calls the API on every keystroke. Write (in words or code) a `debounce(fn, ms)` using a closure, and explain which variable the closure keeps.
    5. Why does `import("./chart.js")` inside a click handler make the initial page load faster?
