# Rust: Ownership, Borrowing and Lifetimes

## Where we are

Chapter 3 finished the C toolchain. This chapter covers Rust's answer to C's memory bugs: every value has one owner, values move between owners, borrowing gives temporary access (either one mutable or many shared references), and lifetimes let the compiler prove that references never outlive their data. These rules eliminate use-after-free, double free and data races at compile time (Chapter 2; Book 23, Chapter 1).

Ideas this chapter uses:

- **Ownership in C**: a convention about who frees memory, checked only by people (Chapter 2).
- **Data race**: unsynchronised concurrent access with at least one write (Book 23, Chapter 1).
- **Stack and heap**: where values live (Chapter 2).

## The problem

Chapters 1–2 showed that use-after-free, double free, data races and dangling pointers cause most serious vulnerabilities in C and C++. Garbage-collected languages prevent them at the cost of a runtime, unpredictable pauses and higher memory use. Rust prevents them **at compile time** with no garbage collector, producing code as fast as C. The price is learning a set of rules the compiler enforces — ownership, borrowing and lifetimes — which formalize the conventions that careful C programmers already follow.

## First principle: every value has exactly one owner; when the owner goes out of scope the value is freed; you may have either one mutable reference or any number of shared references to it, never both — and the compiler checks all of this

## Ownership and moves

```rust
fn main() {
    let s1 = String::from("order-9001");   // s1 owns a heap buffer
    let s2 = s1;                           // ownership MOVES to s2; s1 is no longer usable
    // println!("{s1}");                   // compile error: borrow of moved value: `s1`
    println!("{s2}");
}                                          // s2 goes out of scope → buffer freed exactly once
```

A `String` is three words on the stack (pointer, length, capacity) pointing to heap data. Moving copies those three words and invalidates the source — no deep copy, no double free. Types that are cheap to copy and own no resources (`i32`, `f64`, `bool`, `char`, tuples of them) implement **`Copy`** and are copied instead of moved. Explicit deep copies use `.clone()`.

Passing a value to a function moves it; returning moves it out:

```rust
fn consume(s: String) { println!("{s}"); }          // s dropped at the end of consume
fn main() {
    let id = String::from("ord_1");
    consume(id);
    // consume(id);                                  // error: use of moved value
}
```

**Drop** runs deterministically when the owner goes out of scope — like C++ RAII. Files close, locks release and memory frees at a known point, in reverse order of declaration:

```rust
{
    let file = std::fs::File::create("out.txt")?;   // opened
    let guard = mutex.lock().unwrap();              // locked
    // ...
}   // guard dropped (unlock), then file dropped (close) — no finally blocks needed
```

## Borrowing

Moving everything would be impractical; **references** borrow a value without taking ownership:

```rust
fn total_len(items: &[String]) -> usize {          // shared borrow: read-only
    items.iter().map(|s| s.len()).sum()
}

fn add_tag(tags: &mut Vec<String>, tag: &str) {    // mutable borrow: exclusive
    tags.push(tag.to_string());
}

fn main() {
    let mut tags = vec![String::from("new")];
    add_tag(&mut tags, "sale");
    println!("{}", total_len(&tags));               // 7
}
```

The borrowing rules:

1. At any time, either **one** mutable reference (`&mut T`) **or** any number of shared references (`&T`).
2. References must never outlive the value they refer to.

Rule 1 ("aliasing XOR mutability") eliminates whole classes of bugs. The classic iterator invalidation bug in C++:

```cpp
std::vector<int> v = {1, 2, 3};
for (int &x : v) {
    if (x == 2) v.push_back(4);     // may reallocate: x and the iterator now dangle → undefined behaviour
}
```

The same in Rust does not compile:

```rust
let mut v = vec![1, 2, 3];
for x in &v {                       // shared borrow of v for the loop
    if *x == 2 { v.push(4); }       // error[E0502]: cannot borrow `v` as mutable because it is also borrowed as immutable
}
```

And data races are impossible: two threads cannot both hold `&mut` to the same data, and shared data must be wrapped in synchronized types (Chapter 5, Book 23).

## Lifetimes

Rule 2 is checked through **lifetimes** — regions of code where a reference is valid. Most are inferred. They become explicit when a function returns a reference derived from its inputs:

```rust
// The returned reference lives as long as the shorter of a and b
fn longer<'a>(a: &'a str, b: &'a str) -> &'a str {
    if a.len() >= b.len() { a } else { b }
}

fn main() {
    let outer = String::from("long string");
    let result;
    {
        let inner = String::from("short");
        result = longer(&outer, &inner);
    }                                   // inner dropped here
    // println!("{result}");            // error: `inner` does not live long enough
}
```

The equivalent C function returning a pointer into a freed buffer compiles silently and corrupts memory later.

Lifetimes in structs say "this struct holds a borrow and cannot outlive its source" — useful for zero-copy parsers:

```rust
struct Request<'a> {
    method: &'a str,          // slices into the original buffer: no allocation
    path: &'a str,
}

fn parse(buf: &str) -> Option<Request<'_>> {
    let mut parts = buf.split(' ');
    Some(Request { method: parts.next()?, path: parts.next()? })
}
```

`'static` means "valid for the whole program": string literals, leaked allocations, or owned data with no borrows (`T: 'static` bounds on `thread::spawn` require that the closure owns everything it uses).

!!! challenge "Checkpoint: fight the borrow checker"
    Write Rust code that pushes to a `Vec` while holding a reference to one of its elements, read the compiler error, and fix it two ways (end the borrow earlier, or store an index instead). You are ready to continue if you can explain why pushing might invalidate the reference (reallocation) and how the rule prevents a use-after-free.

## Working with the borrow checker

Common situations and idiomatic solutions:

| Situation | Solution |
|---|---|
| Need multiple owners of the same data | `Rc<T>` (single thread) / `Arc<T>` (multi-thread): reference counted |
| Need to mutate through a shared reference | Interior mutability: `Cell`, `RefCell` (runtime-checked borrows; panics on violation), `Mutex`/`RwLock`/atomics across threads |
| Graphs and cyclic structures | Indices into a `Vec` (arena style), `Rc` + `Weak` for back-references, or crates like `slotmap` |
| Function needs to keep data beyond the call | Take ownership (`String`, `Vec<T>`) instead of a reference; or `Arc` |
| Borrow conflicts within one function | Restructure: narrow the borrow's scope, split structs into fields (disjoint field borrows are allowed), compute values before mutating |
| Long-lived references in structs cause lifetime spread | Store owned data or indices; borrow at the edges |

```rust
use std::sync::{Arc, Mutex};
use std::thread;

let orders = Arc::new(Mutex::new(Vec::new()));
let handles: Vec<_> = (0..4).map(|i| {
    let orders = Arc::clone(&orders);
    thread::spawn(move || orders.lock().unwrap().push(format!("order-{i}")))
}).collect();
for h in handles { h.join().unwrap(); }
println!("{}", orders.lock().unwrap().len());      // 4
```

`Send` (safe to move to another thread) and `Sync` (safe to share references between threads) are marker traits the compiler derives automatically; `Rc` is neither, so using it across threads is a compile error rather than a race.

## Slices, strings and zero-cost abstractions

- `&[T]` and `&str` are **fat pointers** (pointer + length): bounds are always known, and indexing is checked (out of bounds → panic, not memory corruption). The optimizer removes checks it can prove unnecessary (e.g., iterating with `.iter()`).
- `String` owns UTF-8 text; `&str` borrows it. Indexing by byte position must land on a character boundary.
- Iterators compile to the same loops you would write by hand ("zero-cost abstractions"):

```rust
let revenue: u64 = orders.iter()
    .filter(|o| o.status == Status::Paid)
    .map(|o| o.total_cents)
    .sum();
// compiles to a tight loop, often auto-vectorized
```

## What Rust does not prevent

- **Logic errors**, deadlocks (two mutexes locked in opposite orders), and memory **leaks** (`Rc` cycles, `std::mem::forget`, `Box::leak` are safe — leaking is not undefined behaviour).
- Integer overflow panics in debug builds but **wraps** in release builds by default (use `checked_add`, `saturating_add`, or enable `overflow-checks = true` in release).
- Panics (index out of bounds, `unwrap` on `None`) crash the thread — safe, but still crashes.
- Bugs in `unsafe` code (Chapter 5).

## Adoption and evidence

Rust is used in the Linux kernel (drivers, since 6.1), Android (Bluetooth, Keystore, ultra-wideband stacks), Windows (kernel components, DirectWrite), AWS (Firecracker microVMs behind Lambda and Fargate; S3 components), Cloudflare (Pingora proxy, which replaced nginx and handles a large share of their traffic), Discord, Dropbox (sync engine), Microsoft Azure, and many CLI tools (ripgrep, fd, uv, ruff). Google reported that Rust code in Android had a vulnerability rate far below that of C/C++ code, and its Rust teams are as productive as Go teams and about twice as productive as C++ teams in their internal comparison (2024).

## What comes next

Ownership covers memory. Real programs also need abstraction, error handling and occasionally direct control. Chapter 5 covers traits, generics, error handling, `unsafe` and calling C from Rust.

!!! summary "Chapter summary"
    - Every value has one owner; assignment and argument passing move ownership; `Copy` types copy; `clone` deep-copies; `Drop` frees resources deterministically (RAII).
    - Borrowing: one `&mut` or many `&` at a time — preventing iterator invalidation and data races at compile time.
    - Lifetimes guarantee references never outlive their data; most are inferred; explicit ones express relationships between inputs and outputs and enable zero-copy structs.
    - Work with the borrow checker using Rc/Arc, interior mutability, indices for graphs, owned data, narrower borrows and disjoint field borrows; Send/Sync encode thread safety.
    - Slices are bounds-checked fat pointers; iterators are zero-cost.
    - Rust does not prevent logic errors, deadlocks, leaks or release-mode overflow wrapping; adoption across kernels, browsers, clouds and tools is growing with measurable security gains.

!!! exercise "Exercises"
    1. Write the vector-modification-during-iteration example in C++ (run with ASan) and in Rust; read both diagnostics.
    2. Implement `longest_word<'a>(text: &'a str) -> &'a str` and write a caller that the borrow checker rejects; explain why.
    3. Build a tree with parent back-pointers twice: with `Rc<RefCell<Node>>` + `Weak`, and with an arena (`Vec<Node>` + indices); compare ergonomics.
    4. Write a zero-copy HTTP request-line parser returning `Request<'a>` with borrowed fields, and benchmark it against a version that allocates `String`s.
    5. Share a counter between 8 threads using `Arc<Mutex<u64>>` and then `Arc<AtomicU64>`; try using `Rc` and read the compiler error.

!!! quiz "Quiz"
    1. What happens to `s1` after `let s2 = s1;` when `s1` is a `String`, and why is it different for an `i32`?
    2. Why does Rust forbid a mutable reference while shared references exist?
    3. What does the lifetime in `fn longest<'a>(x: &'a str, y: &'a str) -> &'a str` express?
    4. When would you use `Rc<RefCell<T>>`, and what check moves to run time?
    5. Why is `&str` preferred over `&String` for function parameters?
