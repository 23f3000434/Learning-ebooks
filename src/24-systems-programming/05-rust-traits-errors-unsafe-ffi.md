# Rust: Traits, Generics, Error Handling, Unsafe and FFI

## Where we are

Chapter 4 covered ownership. This chapter covers the rest of Rust needed for systems work: structs and enums, traits, generics with static versus dynamic dispatch, error handling with `Result` and `?`, closures and iterators, `unsafe` and its contract, and FFI for calling C (linking from Chapter 3).

Ideas this chapter uses:

- **Interface**: a set of methods a type promises to implement; Rust's traits play this role.
- **Monomorphisation**: generating specialised code per concrete type at compile time.
- **Virtual dispatch**: calling through a table of function pointers chosen at run time.

## The problem

Ownership makes Rust safe; traits and generics make it expressive; its error handling makes failure paths visible; and `unsafe` plus FFI connect it to C libraries, operating systems and other languages. Understanding these is what turns "fighting the compiler" into writing production systems: libraries with clean APIs, services with precise errors, and native extensions for Python or Node.js.

## First principle: traits describe behaviour, generics are compiled into specialized code per type, errors are ordinary values in the type system, and `unsafe` marks the small regions where the programmer — not the compiler — guarantees the rules

## Structs, enums and pattern matching

```rust
#[derive(Debug, Clone, PartialEq)]
enum PaymentStatus {
    Pending,
    Authorized { auth_code: String },
    Captured { amount_cents: u64 },
    Failed { reason: String, retryable: bool },
}

fn describe(s: &PaymentStatus) -> String {
    match s {                                            // must cover every variant (exhaustive)
        PaymentStatus::Pending => "waiting".into(),
        PaymentStatus::Authorized { auth_code } => format!("authorized ({auth_code})"),
        PaymentStatus::Captured { amount_cents } => format!("captured {amount_cents}"),
        PaymentStatus::Failed { retryable: true, .. } => "failed, will retry".into(),
        PaymentStatus::Failed { reason, .. } => format!("failed: {reason}"),
    }
}
```

Enums with data (sum types) model states precisely: impossible states cannot be represented (no "captured with no amount"), and adding a variant makes the compiler flag every `match` that must handle it. `Option<T>` replaces null: a value is `Some(x)` or `None`, and you cannot use it without handling `None`. `Option<&T>` and `Option<Box<T>>` are the same size as a raw pointer (null is used as `None` internally).

## Traits

A **trait** defines behaviour types can implement:

```rust
trait Storage {
    fn get(&self, key: &str) -> Option<Vec<u8>>;
    fn put(&mut self, key: &str, value: Vec<u8>);
    fn contains(&self, key: &str) -> bool { self.get(key).is_some() }   // default method
}

struct MemoryStore { map: std::collections::HashMap<String, Vec<u8>> }

impl Storage for MemoryStore {
    fn get(&self, key: &str) -> Option<Vec<u8>> { self.map.get(key).cloned() }
    fn put(&mut self, key: &str, value: Vec<u8>) { self.map.insert(key.to_string(), value); }
}
```

Standard traits do much of the work: `Debug`, `Clone`, `PartialEq`/`Eq`, `Hash`, `Ord` (often `#[derive]`d), `Display`, `From`/`Into` (conversions), `Iterator`, `Drop`, `Default`, `Send`/`Sync`, and `serde`'s `Serialize`/`Deserialize` for JSON and other formats.

## Generics: static vs dynamic dispatch

```rust
// Static dispatch: monomorphized — a separate copy compiled for each concrete S, calls inlined
fn warm_cache<S: Storage>(store: &mut S, keys: &[&str]) {
    for k in keys { if !store.contains(k) { store.put(k, vec![]); } }
}

// Dynamic dispatch: one copy; calls go through a vtable (fat pointer: data + vtable)
fn warm_cache_dyn(store: &mut dyn Storage, keys: &[&str]) { /* same body */ }

let stores: Vec<Box<dyn Storage>> = vec![Box::new(mem), Box::new(disk)];   // heterogeneous collection
```

| | Generics (`impl Trait`, `<T: Trait>`) | Trait objects (`dyn Trait`) |
|---|---|---|
| Dispatch | Compile time; inlinable | Runtime via vtable (~1–3 ns, blocks inlining) |
| Code size | One copy per type (bloat, longer compile times) | One copy |
| Heterogeneous collections | No | Yes |

C++ templates work like Rust generics (monomorphization); Java and Go generics use different strategies (type erasure / GC shape stenciling with dictionaries).

!!! challenge "Checkpoint: errors as values"
    Write a Rust function that reads a config file, parses a port number, and returns `Result<u16, ConfigError>` with an error enum for I/O and parse failures, using `?` and `From` conversions. You are ready to continue if every failure path is a distinct error variant and `main` prints a helpful message for each.

## Error handling

Rust has no exceptions for recoverable errors. Functions return `Result<T, E>`, and the `?` operator propagates errors:

```rust
use std::fs;
use std::num::ParseIntError;

#[derive(Debug, thiserror::Error)]
enum ConfigError {
    #[error("cannot read config file {path}: {source}")]
    Io { path: String, #[source] source: std::io::Error },
    #[error("invalid port: {0}")]
    BadPort(#[from] ParseIntError),
    #[error("port {0} out of range 1-65535")]
    OutOfRange(u32),
}

fn load_port(path: &str) -> Result<u16, ConfigError> {
    let text = fs::read_to_string(path)
        .map_err(|e| ConfigError::Io { path: path.into(), source: e })?;
    let port: u32 = text.trim().parse()?;                  // ParseIntError → ConfigError via #[from]
    u16::try_from(port).ok().filter(|p| *p != 0).ok_or(ConfigError::OutOfRange(port))
}
```

Conventions:

- **Libraries** define precise error enums (with `thiserror`) so callers can match on cases.
- **Applications** often use `anyhow::Result` with `.context("loading config")` to build readable error chains.
- **`panic!`** (and `unwrap`/`expect`) is for bugs and impossible states, not expected failures; it unwinds the thread (or aborts with `panic = "abort"`).
- Errors are visible in signatures: you can see which functions can fail and how — unlike unchecked exceptions.

## Closures and iterators

Closures capture their environment by reference, mutable reference or move (`move ||`), represented by the traits `Fn`, `FnMut` and `FnOnce`. Iterator adapters (`map`, `filter`, `flat_map`, `take_while`, `zip`, `chunks`, `windows`) are lazy and compile into loops. Rayon's `par_iter` turns them parallel (Book 23, Chapter 6).

## Smart pointers and memory

| Type | Meaning |
|---|---|
| `Box<T>` | Single owner, heap allocated (recursive types, trait objects, large values) |
| `Rc<T>` / `Arc<T>` | Shared ownership, reference counted (non-atomic / atomic) |
| `Weak<T>` | Non-owning reference that breaks cycles |
| `Cell<T>`, `RefCell<T>` | Interior mutability for single-threaded code |
| `Mutex<T>`, `RwLock<T>`, atomics | Interior mutability across threads |
| `Cow<'a, T>` | Borrow when possible, clone on write |

## Unsafe Rust

`unsafe` blocks allow five extra operations: dereferencing raw pointers, calling `unsafe` functions (including FFI), accessing mutable statics, implementing `unsafe` traits (`Send`/`Sync` manually), and accessing union fields. Everything else — the borrow checker, type checking — still applies.

The idea is **encapsulation**: unsafe code lives inside small modules that provide **safe APIs**, documented with the invariants they rely on (`// SAFETY: ...` comments). The standard library's `Vec`, `HashMap` and `Arc` are built on unsafe code this way.

```rust
/// Returns the element at `i` without bounds checking.
/// # Safety
/// The caller must guarantee `i < v.len()`.
unsafe fn get_unchecked_u32(v: &[u32], i: usize) -> u32 {
    // SAFETY: the caller promises i is in bounds.
    unsafe { *v.as_ptr().add(i) }
}
```

Tools for unsafe code: **Miri** (an interpreter that detects undefined behaviour — out-of-bounds, use-after-free, aliasing violations, data races — in tests: `cargo +nightly miri test`), sanitizers, `cargo-geiger` to count unsafe usage in dependencies, and fuzzing (`cargo fuzz`).

## FFI: calling C from Rust

```rust
use std::ffi::{CStr, CString};
use std::os::raw::{c_char, c_int};

extern "C" {
    fn strlen(s: *const c_char) -> usize;                          // from libc
    fn getenv(name: *const c_char) -> *const c_char;
}

fn env_var(name: &str) -> Option<String> {
    let c_name = CString::new(name).ok()?;                          // adds the NUL terminator; rejects interior NULs
    // SAFETY: c_name is a valid NUL-terminated string; getenv returns NULL or a valid C string
    let ptr = unsafe { getenv(c_name.as_ptr()) };
    if ptr.is_null() { return None; }
    // SAFETY: ptr is non-null and NUL-terminated; we copy it immediately
    Some(unsafe { CStr::from_ptr(ptr) }.to_string_lossy().into_owned())
}
```

`bindgen` generates Rust declarations from C headers; `cc` compiles C code in `build.rs`; `-sys` crates (e.g., `openssl-sys`, `libsqlite3-sys`) wrap native libraries, with safe wrapper crates on top.

## FFI: exposing Rust to C and other languages

```rust
#[no_mangle]
pub extern "C" fn checksum(data: *const u8, len: usize) -> u32 {
    if data.is_null() { return 0; }
    // SAFETY: caller guarantees data points to len readable bytes
    let bytes = unsafe { std::slice::from_raw_parts(data, len) };
    bytes.iter().fold(0u32, |acc, b| acc.wrapping_mul(31).wrapping_add(*b as u32))
}
```

Build as `crate-type = ["cdylib"]` and generate a header with `cbindgen`. Rules at the boundary: only C-compatible types (`#[repr(C)]` structs, raw pointers, integers), no panics across the boundary (catch with `std::panic::catch_unwind` or use `extern "C-unwind"`), explicit ownership transfer (provide a `free` function for anything Rust allocates; never free Rust memory with C's `free`).

Higher-level binding generators make this easy:

| Target | Tool |
|---|---|
| Python | **PyO3** + **maturin** (build wheels): pydantic-core, Polars, ruff, uv, cryptography, tokenizers |
| Node.js | **napi-rs**, Neon: SWC, Rspack, Biome, Lightning CSS |
| C++ | `cxx` (safe interop for both directions) |
| WebAssembly | `wasm-bindgen`, `wasm-pack` |
| Mobile (Swift/Kotlin) | UniFFI (Mozilla) |

```rust
// PyO3: a Python function implemented in Rust
use pyo3::prelude::*;

#[pyfunction]
fn count_words(text: &str) -> usize { text.split_whitespace().count() }

#[pymodule]
fn fasttext_utils(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(count_words, m)?)?;
    Ok(())
}
// maturin develop → import fasttext_utils; fasttext_utils.count_words("a b c") == 3
```

This pattern — Python or JavaScript APIs with Rust cores — is now how many of the fastest developer tools and data libraries are built.

## Cargo and the ecosystem

```toml
[package]
name = "orders"
version = "0.1.0"
edition = "2024"

[dependencies]
tokio = { version = "1", features = ["full"] }
serde = { version = "1", features = ["derive"] }
thiserror = "2"

[profile.release]
lto = "thin"
codegen-units = 1
panic = "abort"
```

`cargo build --release`, `cargo test`, `cargo clippy` (lints), `cargo fmt`, `cargo doc`, `cargo bench` (with criterion), `cargo audit` / `cargo deny` (vulnerable or disallowed dependencies), `cargo tree` (dependency graph). Editions (2015, 2018, 2021, 2024) allow language evolution without breaking old code — crates of different editions link together.

## What comes next

The final chapter combines everything: building a real key-value server, from system calls and protocol design to durability, testing, performance and production readiness.

!!! summary "Chapter summary"
    - Enums with data and exhaustive `match` make invalid states unrepresentable; `Option` replaces null.
    - Traits define behaviour with default methods; standard traits and derives cover common needs.
    - Generics monomorphize (fast, larger code); `dyn Trait` uses vtables (flexible, heterogeneous).
    - Errors are `Result` values propagated with `?`; libraries use precise error types (thiserror), applications use context-rich chains (anyhow); panics are for bugs.
    - Smart pointers (Box, Rc/Arc, Weak, RefCell, Mutex, Cow) express ownership patterns.
    - `unsafe` enables five operations inside small, documented, safely-wrapped regions; test with Miri, sanitizers and fuzzing.
    - FFI uses C ABI types, CString/CStr, bindgen/cbindgen; PyO3, napi-rs, cxx, wasm-bindgen and UniFFI bind Rust to other ecosystems; Cargo provides the integrated toolchain.

!!! exercise "Exercises"
    1. Model an order's lifecycle (created, paid, shipped, delivered, cancelled, refunded) as an enum with data, and write transition functions that make invalid transitions impossible to express.
    2. Implement the `Storage` trait for an in-memory store and a file-backed store; benchmark generic vs `dyn` dispatch in a hot loop.
    3. Write a config loader with a `thiserror` error enum, and a binary that uses `anyhow` with context; print an error chain for a missing file.
    4. Write an unsafe function with a deliberate out-of-bounds read and catch it with `cargo miri test`.
    5. Build a Python extension with PyO3 and maturin that parses a CSV column of numbers faster than pure Python; measure the speedup.

!!! quiz "Quiz"
    1. What is the trade-off between `fn f<T: Trait>(x: T)` and `fn f(x: &dyn Trait)`?
    2. Why does Rust use `Result` instead of exceptions, and what does `?` do?
    3. What does `unsafe` allow, and what does it not turn off?
    4. Why are Rust iterators with closures often as fast as hand-written loops?
    5. What must Rust code ensure when receiving a pointer from a C library?
