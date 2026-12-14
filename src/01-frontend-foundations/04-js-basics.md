# JavaScript Part 1: The Language Basics

## Where we are

Chapters 1–3 produced pages that look right but cannot change. JavaScript is the language the browser runs to make them interactive, and through Node.js it also runs servers (Book 05). This chapter teaches the language itself: values, variables, operators, functions and collections. The most important idea is the difference between primitive values and references, which explains many bugs in later chapters and in React.

Ideas this chapter uses:

- **Stack and heap**: small values and function calls live on the stack; objects live on the heap and variables hold references to them (Book 00, Chapter 2).
- **Floating-point numbers**: JavaScript numbers are 64-bit floats, so `0.1 + 0.2` is not exactly `0.3` (Book 00, Chapter 3).
- **UTC**: Coordinated Universal Time, the single global time standard; local times are UTC plus an offset such as +05:30 for India.

## Why JavaScript

JavaScript (JS) is the only programming language that runs natively in every web browser. With Node.js, Deno and Bun it also runs on servers. If you learn JS (and its typed version, TypeScript) deeply, you can build frontend, backend, mobile apps (React Native), desktop apps (Electron, Tauri) and AI applications. That is why this library uses it as the main language.

## Where to run it

- **Browser console**: open DevTools (F12) → Console, type code, press Enter.
- **Node.js**: save as `hello.js` and run `node hello.js`.

```javascript
console.log("Hello, world");
```

## Values and types

Every value in JS has a **type**. There are 8 types:

| Type | Examples | Notes |
|---|---|---|
| `number` | `42`, `3.14`, `-1`, `NaN`, `Infinity` | All are 64-bit floats |
| `bigint` | `9007199254740993n` | Integers of any size |
| `string` | `"hi"`, `'hi'`, `` `hi ${name}` `` | Text; immutable |
| `boolean` | `true`, `false` | |
| `undefined` | `undefined` | "No value assigned yet" |
| `null` | `null` | "Intentionally empty" |
| `symbol` | `Symbol("id")` | Unique identifiers (advanced) |
| `object` | `{}`, `[]`, functions, dates, maps... | Everything else |

The first seven are **primitives**: simple, immutable values. Objects are **reference** values (explained below).

```javascript
typeof 42          // "number"
typeof "hi"        // "string"
typeof undefined   // "undefined"
typeof null        // "object"   <- a famous historical bug; null is NOT an object
typeof []          // "object"   (use Array.isArray([]) to check arrays)
typeof function(){}// "function"
```

## Variables: let, const, var

```javascript
const pi = 3.14159;     // cannot be reassigned
let count = 0;          // can be reassigned
count = count + 1;

var old = "avoid";      // old style: function-scoped, hoisted; do not use in new code
```

**Rule: use `const` by default. Use `let` only when you need to reassign. Never use `var`.**

!!! warning "const does not mean immutable"
    `const` stops you from reassigning the *variable*. It does not freeze the *object* it points to.
    ```javascript
    const user = { name: "Asha" };
    user.name = "Ravi";      // allowed: changing the object
    user = {};               // TypeError: Assignment to constant variable
    ```

## Primitives vs references (crucial)

Primitives are copied **by value**. Objects are shared **by reference**.

```javascript
let a = 5;
let b = a;      // copy of the value
b = 10;
console.log(a); // 5  (unchanged)

const x = { score: 5 };
const y = x;    // copy of the REFERENCE: both point to the same object
y.score = 10;
console.log(x.score); // 10 (changed!)
```

```text
  x ──┐
      ├──► { score: 10 }     one object in memory, two names
  y ──┘
```

This single idea explains countless bugs, and it is why React requires **immutable updates** (you create a new object instead of changing the old one, so React can detect the change by comparing references). Book 02 builds on this.

Comparing objects compares references, not contents:

```javascript
{ a: 1 } === { a: 1 }   // false: two different objects
x === y                  // true: same object
```

## Operators

```javascript
// Math
5 + 2   // 7
5 - 2   // 3
5 * 2   // 10
5 / 2   // 2.5
5 % 2   // 1   (remainder)
2 ** 3  // 8   (power)

// Comparison: ALWAYS use === and !==
5 === 5      // true
5 === "5"    // false (different types)
5 == "5"     // true  (loose equality converts types: confusing, avoid)

// Logic
true && false   // false (AND)
true || false   // true  (OR)
!true           // false (NOT)
```

### Truthy and falsy

In conditions, every value is treated as true or false. The **falsy** values are exactly: `false`, `0`, `-0`, `0n`, `""` (empty string), `null`, `undefined`, `NaN`. **Everything else is truthy**, including `"0"`, `"false"`, `[]` and `{}`.

### Short-circuit, nullish coalescing and optional chaining

```javascript
const name = input || "Guest";   // "Guest" if input is ANY falsy value (incl. "" or 0)
const qty  = input ?? 1;         // 1 only if input is null or undefined (0 stays 0!)

const city = user?.address?.city;   // undefined instead of crashing if address is missing
const first = list?.[0];
user.onLogin?.();                   // call only if it exists
```

!!! tip "?? vs ||"
    Use `??` for defaults when `0`, `""` or `false` are valid values. `count || 10` turns a real count of 0 into 10 — a classic bug.

## Strings

```javascript
const name = "Asha";
const greeting = `Hello, ${name}! You have ${3 + 2} messages.`;   // template literal

"hello".length              // 5
"hello".toUpperCase()       // "HELLO"
"  hi  ".trim()             // "hi"
"a,b,c".split(",")          // ["a", "b", "c"]
"hello".includes("ell")     // true
"hello".startsWith("he")    // true
"hello".slice(1, 3)         // "el"
"hello".replaceAll("l", "L")// "heLLo"
"5".padStart(3, "0")        // "005"
```

Strings are **immutable**: methods return new strings; the original never changes.

## Numbers

```javascript
Number("42")          // 42
Number("42px")        // NaN
parseInt("42px", 10)  // 42
parseFloat("3.5kg")   // 3.5
(3.14159).toFixed(2)  // "3.14" (a string)
Math.round(2.5)       // 3
Math.max(1, 5, 3)     // 5
Math.random()         // 0 <= x < 1
Number.isNaN(x)       // the correct way to check NaN (NaN !== NaN!)

new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" }).format(123456.5)
// "₹1,23,456.50"
```

## Control flow

```javascript
if (score >= 90) {
  grade = "A";
} else if (score >= 75) {
  grade = "B";
} else {
  grade = "C";
}

const status = age >= 18 ? "adult" : "minor";   // ternary

switch (role) {
  case "admin":
    allow = true;
    break;              // without break, it "falls through" to the next case
  case "editor":
    allow = isOwner;
    break;
  default:
    allow = false;
}
```

### Loops

```javascript
for (let i = 0; i < 5; i++) { console.log(i); }

const fruits = ["apple", "mango", "banana"];
for (const fruit of fruits) { console.log(fruit); }        // values of an iterable

const user = { name: "Asha", age: 30 };
for (const key in user) { console.log(key, user[key]); }   // keys of an object

let n = 3;
while (n > 0) { n--; }
```

`break` exits a loop; `continue` skips to the next iteration.

!!! challenge "Checkpoint: predict the output"
    Without running it, predict the output of: `console.log(typeof null, 0 || "a", 0 ?? "a", "5" + 1, "5" - 1, [1,2] === [1,2])`. Then run it in the browser console. You are ready to continue if you predicted all six values and can explain each one.

## Functions

A **function** is a reusable block of code. Functions are **values** in JS: you can store them in variables, pass them to other functions, and return them. This makes JS a language with **first-class functions**.

```javascript
// Function declaration (hoisted: usable before the line it is written on)
function add(a, b) {
  return a + b;
}

// Function expression
const multiply = function (a, b) { return a * b; };

// Arrow function (short, and handles `this` differently — see next chapter)
const square = (x) => x * x;            // implicit return
const greet = (name = "Guest") => {     // default parameter
  return `Hi ${name}`;
};

// Rest parameters: collect extra arguments into an array
function sum(...numbers) {
  return numbers.reduce((total, n) => total + n, 0);
}
sum(1, 2, 3, 4); // 10
```

A function without a `return` returns `undefined`.

### Pure functions

A **pure function**: (1) given the same inputs, always returns the same output, and (2) changes nothing outside itself (no **side effects**: no network, no global changes, no DOM changes).

```javascript
const price = (qty, unit) => qty * unit;        // pure

let total = 0;
function addToTotal(x) { total += x; }          // impure: changes outside state
```

Pure functions are easy to test, reason about, and reuse. Good programs push side effects to the edges and keep the core logic pure. React components are expected to be pure with respect to their inputs.

## Arrays

```javascript
const nums = [5, 1, 4];
nums.push(7);          // add to end  -> [5, 1, 4, 7]   (mutates)
nums.pop();            // remove end  -> returns 7      (mutates)
nums.unshift(0);       // add to start                  (mutates)
nums.shift();          // remove start                  (mutates)
nums.length            // 3
nums[0]                // 5
nums.at(-1)            // 4 (last item)
nums.includes(4)       // true
nums.indexOf(4)        // 2
```

### The big four array methods (use them every day)

```javascript
const products = [
  { name: "Pen",    price: 20,  inStock: true  },
  { name: "Book",   price: 350, inStock: false },
  { name: "Bag",    price: 900, inStock: true  },
];

// map: transform each item -> new array of same length
const names = products.map(p => p.name);              // ["Pen", "Book", "Bag"]

// filter: keep items that pass a test -> new, shorter array
const available = products.filter(p => p.inStock);    // Pen, Bag

// find: the first item that passes (or undefined)
const bag = products.find(p => p.name === "Bag");

// reduce: combine all items into one value
const total = products.reduce((sum, p) => sum + p.price, 0);  // 1270
```

They chain:

```javascript
const totalInStock = products
  .filter(p => p.inStock)
  .map(p => p.price)
  .reduce((a, b) => a + b, 0);    // 920
```

Others: `some` (any pass?), `every` (all pass?), `flatMap`, `findLast`, `sort`, `slice` (copy part), `splice` (mutating insert/remove), `join`, `Array.from`.

### Mutating vs non-mutating

`push`, `pop`, `splice`, `sort`, `reverse` **mutate** (change the original). In React and in functional code, prefer non-mutating versions:

```javascript
const added   = [...nums, 7];                 // instead of push
const removed = nums.filter(n => n !== 4);    // instead of splice
const sorted  = nums.toSorted((a, b) => a - b);   // ES2023: non-mutating sort
const reversed = nums.toReversed();
const replaced = nums.with(0, 99);            // copy with index 0 replaced
```

## Objects

```javascript
const user = {
  name: "Asha",
  age: 30,
  "favorite color": "blue",        // keys with spaces need quotes
  address: { city: "Pune" },
  greet() { return `Hi, I am ${this.name}`; },   // method
};

user.name                  // dot access
user["favorite color"]     // bracket access (needed for dynamic or odd keys)
const key = "age";
user[key]                  // 30

user.email = "a@x.com";    // add
delete user.age;           // remove

Object.keys(user)          // ["name", "favorite color", "address", "greet", "email"]
Object.values(user)
Object.entries(user)       // [["name","Asha"], ...]  great for looping
```

### Destructuring

```javascript
const { name, address: { city }, role = "member" } = user;  // pull fields out; default for role
const [first, second, ...rest] = [10, 20, 30, 40];         // arrays

function showUser({ name, age }) { /* ... */ }             // in parameters (very common in React)
```

### Spread: copying and merging

```javascript
const updated = { ...user, name: "Ravi" };      // shallow copy with one field changed
const merged  = { ...defaults, ...options };    // later keys win
const copyArr = [...arr];
```

!!! warning "Spread is a SHALLOW copy"
    `{ ...user }` copies the top level only. `copy.address` still points to the **same** address object. To deep copy, use `structuredClone(user)`.

## Map and Set

```javascript
const visits = new Map();
visits.set("/home", 10);
visits.get("/home");          // 10
visits.has("/about");         // false
visits.size;                  // 1

const tags = new Set(["js", "css", "js"]);   // {"js", "css"} — duplicates removed
[...new Set(array)]           // quick deduplicate
```

Use `Map` instead of plain objects when keys are dynamic, not strings, or you add/remove often.

## Dates (and why they are hard)

```javascript
const now = new Date();
now.toISOString();            // "2026-11-28T10:15:00.000Z" (UTC) — store and send this
Date.now();                   // milliseconds since 1970-01-01 UTC (a number)

new Intl.DateTimeFormat("en-IN", { dateStyle: "medium", timeStyle: "short",
  timeZone: "Asia/Kolkata" }).format(now);   // "28 Nov 2026, 3:45 pm"
```

!!! tip "Rules for time"
    Store and transmit times in **UTC** (ISO 8601 strings or epoch milliseconds). Convert to the user's time zone **only when displaying**. The new **Temporal** API (now shipping in browsers) fixes most of `Date`'s problems; until it is everywhere, libraries like `date-fns` or `dayjs` help.

## Errors

```javascript
function divide(a, b) {
  if (b === 0) throw new Error("Cannot divide by zero");
  return a / b;
}

try {
  divide(4, 0);
} catch (err) {
  console.error(err.message);
} finally {
  console.log("runs either way");
}

class ValidationError extends Error {
  constructor(field, message) {
    super(message);
    this.name = "ValidationError";
    this.field = field;
  }
}
```

Throw errors for situations the caller cannot ignore; catch them where you can actually do something (show a message, retry, log).

## What comes next

You know JavaScript's values, functions and collections. The next layer explains rules that surprise even experienced developers: where variables are visible (scope), how functions remember variables (closures), what `this` means, how objects inherit, and how code is split into modules. Chapter 5 covers them.

!!! summary "Chapter summary"
    - 7 primitives + objects. Primitives copy by value; objects share by reference.
    - `const` by default, `let` when needed, never `var`. Always `===`.
    - Know falsy values; use `??` and `?.`.
    - Functions are values; prefer pure functions.
    - Master `map`, `filter`, `find`, `reduce`, destructuring, and spread. Prefer non-mutating updates.
    - Use Map/Set; store time in UTC; throw and catch errors deliberately.

!!! exercise "Exercises"
    1. Predict, then check: `[] == false`, `null ?? "x"`, `0 || "x"`, `0 ?? "x"`, `typeof NaN`.
    2. Given an array of orders `{id, userId, amount}`, compute total amount per user using `reduce` into an object.
    3. Write `updateCity(user, city)` that returns a **new** user object with a new city, without changing the original (nested!).
    4. Format the number 2500000 as Indian rupees and as US dollars with `Intl.NumberFormat`.

!!! quiz "Quiz"
    1. What does `[1, 2, 3].map(parseInt)` return, and why?
    2. `const a = { tags: ["x"] }; const b = { ...a }; b.tags.push("y");` What is `a.tags` now? How would you copy so that `a` stays unchanged?
    3. What is the difference between `value || 10` and `value ?? 10` when `value` is `0`? Which is correct for a "quantity" field?
    4. `[10, 9, 1].sort()` returns `[1, 10, 9]`. Why, and how do you sort numbers correctly?
    5. A user in India picks "1 March 2026, 00:30". Your code does `new Date("2026-03-01").toISOString()` for comparisons and gets the wrong day. Explain the time-zone mistake and the safe approach.
