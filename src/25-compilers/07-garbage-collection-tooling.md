# Garbage Collection, and Tools Built on Compilers

## Where we are

Chapter 6 covered generating code. This final chapter covers the runtime service that most languages provide: garbage collection (reachability, reference counting, mark-sweep, copying and generational collectors, concurrent collection, collectors in Java, Go, JavaScript and Python), and tools built on compiler techniques (linters, formatters, language servers, transpilers and bundlers). The JVM's collectors are covered in more depth in Book 26.

Ideas this chapter uses:

- **Heap allocation**: memory for objects whose lifetime is not tied to a function call (Book 24, Chapter 2).
- **Root set**: references in stacks, registers and globals from which reachable objects are found.
- **Pause time vs throughput**: how long the application stops versus total work done (Book 07, Chapter 7).

## The problem

A Java service has 300 ms pauses every few minutes. A Go service uses twice the memory its live data needs. A Node.js process leaks memory through closures. Choosing and tuning a garbage collector, or deciding that a language without one is required, needs an accurate model of how collectors work. And beyond running programs, compiler technology powers the tools engineers use all day: language servers, formatters, linters, codemods and bundlers.

## First principle: a garbage collector frees memory that the program can no longer reach from its roots; collectors differ in how they find reachable objects, when they do the work, and how much they pause the program

## Reachability

**Roots** are references the program can use directly: local variables and stack slots in every thread, registers, global/static variables, and runtime-internal handles. An object is **live** if it is reachable from roots by following references; everything else is garbage, even if it still references other garbage (cycles included).

## Reference counting

Each object counts references to it; when the count drops to zero, it is freed immediately (and its references are decremented recursively).

- Pros: immediate, predictable reclamation; simple; memory returned promptly.
- Cons: every pointer copy updates a count (expensive, especially atomically across threads — Book 23, Chapter 3); **cycles are never freed** without an extra cycle detector; freeing a large structure can cause a long cascade.

Used by CPython (plus a generational cycle collector for container objects), Swift and Objective-C (ARC — compiler-inserted retain/release; cycles broken with `weak`/`unowned`), Rust's `Rc`/`Arc`, C++ `shared_ptr`, and COM.

## Tracing collectors

Tracing collectors start from roots and mark everything reachable.

**Mark-sweep**: mark reachable objects, then sweep the heap, adding unmarked objects to free lists. Does not move objects, so fragmentation accumulates.

**Mark-compact**: after marking, slide live objects together, updating references. No fragmentation; allocation becomes a pointer bump; compaction costs time.

**Copying (semispace)**: copy live objects from one half of memory to the other (Cheney's algorithm — a breadth-first traversal, Book 20, Chapter 5), then discard the old half. Cost proportional to **live** data, not heap size; wastes half the space; excellent for areas where most objects die.

**The generational hypothesis**: most objects die young (temporary strings, request objects, iterators). Generational collectors split the heap: a small **young generation** collected frequently with a fast copying collector, and an **old generation** collected rarely. Objects surviving several young collections are **promoted**. To collect the young generation without scanning the old one, the runtime tracks old-to-young references with a **write barrier** (code the compiler inserts on every reference store) and a **card table** / remembered set.

!!! challenge "Checkpoint: observe GC"
    Run a Java program that allocates many short-lived objects with `-Xlog:gc`, then switch between G1 and ZGC (or run a Node program with `--trace-gc`). You are ready to continue if you can report the number of collections, the pause times and the heap sizes, and explain why young collections are frequent and short.

## Concurrent and incremental collection

Stopping all threads ("stop the world") to collect a large heap causes long pauses. **Concurrent** collectors trace while the application runs. The difficulty: the application keeps changing references during marking. The **tri-colour invariant** (white: not yet seen; grey: seen, children not yet scanned; black: fully scanned) must hold — a black object must never point to a white one that is otherwise unreachable — maintained by barriers:

- **Write barriers** (snapshot-at-the-beginning in G1, or incremental update) record reference changes during marking.
- **Read/load barriers** (ZGC, Shenandoah) check and fix references when loaded, allowing objects to be **moved concurrently** while the application runs.

## Collectors in production runtimes

| Runtime | Collector | Design | Typical pauses |
|---|---|---|---|
| JVM | **G1** (default since Java 9) | Region-based generational; concurrent marking; evacuates regions with the most garbage first; pause-time goal (`-XX:MaxGCPauseMillis`, default 200 ms) | Tens of ms |
| JVM | **ZGC** (generational since Java 21; default mode since 23) | Concurrent marking and relocation with colored pointers and load barriers | Sub-millisecond, independent of heap size (multi-TB heaps) |
| JVM | Shenandoah | Concurrent compaction with load barriers | Low ms |
| JVM | Parallel GC | Stop-the-world, multi-threaded, generational | Longer pauses, highest throughput (batch jobs) |
| Go | Concurrent mark-sweep, non-moving, non-generational; pacer targets `GOGC` (100 = collect when heap grows 100% over live) and `GOMEMLIMIT` | Pauses usually well under 1 ms; CPU cost tuned by GOGC; Go 1.25 added an experimental "Green Tea" collector with better locality |
| V8 (Node.js, Chrome) | Orinoco: generational; parallel scavenger for the young generation; concurrent marking and parallel compaction for the old | Mostly short; long pauses with very large heaps |
| .NET | Generational (gen0/1/2 + large object heap), workstation/server modes, background GC | Short to moderate |
| CPython | Reference counting + generational cycle collector (incremental in 3.14) | Cascading frees; cycle collection pauses |
| BEAM (Erlang/Elixir) | **Per-process** copying collectors | Tiny, isolated pauses; no global stop |

## GC tuning in practice

The trade-off triangle: **throughput** (fraction of CPU not spent on GC), **latency** (pause lengths), and **memory footprint**. Improving one costs another; more heap headroom reduces GC frequency.

**JVM**:

```bash
java -Xms8g -Xmx8g \                         # fixed heap size: avoid resize pauses
     -XX:+UseZGC \                           # low-latency service (Java 21+: generational ZGC)
     -Xlog:gc*:file=gc.log:time,uptime,level,tags \
     -XX:+HeapDumpOnOutOfMemoryError -XX:HeapDumpPath=/dumps \
     -jar app.jar
```

In containers, set heap as a fraction of the container limit (`-XX:MaxRAMPercentage=75`) and leave room for metaspace, thread stacks, direct buffers and native memory (Native Memory Tracking: `-XX:NativeMemoryTracking=summary`, `jcmd <pid> VM.native_memory`) — a container OOM kill with a "fine" heap usually means non-heap memory was forgotten.

**Go**:

```bash
GOGC=200 GOMEMLIMIT=3500MiB ./server      # collect less often; but never exceed ~3.5 GiB (container limit 4 GiB)
GODEBUG=gctrace=1 ./server                # one line per GC: heap sizes, CPU%, pause times
```

`GOMEMLIMIT` (Go 1.19+) makes the GC work harder as the heap approaches the limit, preventing OOM kills in containers while allowing a high `GOGC` when memory is plentiful.

**Node.js**: `--max-old-space-size=3072` (MB) sets the old-generation limit; heap snapshots in Chrome DevTools find leaks; `--trace-gc` logs collections.

The most effective GC tuning is usually **allocating less**: reuse buffers, avoid boxing (primitive collections), avoid temporary objects in hot loops, stream rather than materialize large data, and use object pools only for genuinely expensive objects.

### Memory leaks in garbage-collected languages

GC frees unreachable objects; leaks are objects that remain **reachable** but are no longer needed:

| Leak | Example |
|---|---|
| Unbounded caches and maps | A static `Map` keyed by request ID that is never cleaned |
| Listeners and callbacks never removed | Event emitters holding closures that capture large objects |
| Closures capturing more than intended | A timer callback keeping a whole request context alive |
| ThreadLocals in pooled threads | Java ThreadLocals on Tomcat worker threads |
| Long-lived references to short-lived objects | Adding request objects to a global list for "debugging" |
| Class loader leaks | Redeploying web apps in the same JVM |

Diagnose with heap dumps (Eclipse MAT's dominator tree and "leak suspects", Chrome DevTools heap snapshot comparison, `pprof` heap profiles in Go) taken at two points in time: the objects whose counts grow, and their **retention paths** to GC roots, show the leak.

## Tools built on compiler technology

| Tool category | How it uses compiler techniques | Examples |
|---|---|---|
| **Language servers** (LSP) | Incremental parsing, name resolution and type checking on every keystroke; serve completion, go-to-definition, rename, diagnostics to any editor | rust-analyzer, typescript-language-server/tsserver, pyright/basedpyright, gopls, clangd |
| **Formatters** | Parse to a lossless tree, then pretty-print with a layout algorithm (Wadler/Oppen-style) | Prettier, Black and Ruff format, rustfmt, gofmt |
| **Linters and static analyzers** | AST and type-aware rules, dataflow and taint analysis | ESLint, Ruff (Rust, 10–100× faster than older Python linters), Clippy, staticcheck, Semgrep, CodeQL (queries over a database of the program) |
| **Transpilers and bundlers** | Parse, transform ASTs, generate code and source maps | Babel, SWC, esbuild, TypeScript, Vite/Rolldown, Rspack |
| **Codemods and refactoring** | Match AST patterns, rewrite while preserving formatting | jscodeshift, ts-morph, LibCST, Comby, OpenRewrite (Java) |
| **Syntax-aware search** | Structural queries | tree-sitter queries, ast-grep |
| **Query engines** | SQL parsing, planning, optimization, code generation | PostgreSQL planner, DuckDB, Apache Calcite, DataFusion (Book 21) |
| **ML compilers** | Graph IRs, fusion, tiling, code generation for GPUs | XLA, TorchInductor (generates Triton kernels), TVM, MLIR |

A codemod with ast-grep (rewriting a deprecated API across a codebase):

```bash
ast-grep --pattern 'axios.get($URL, { params: $P })' \
         --rewrite 'http.get($URL, { query: $P })' \
         --lang ts --update-all src/
```

Why the newest tools are fast: written in Rust or Go instead of JavaScript or Python, parallel across files, with incremental and cached analysis — esbuild bundles 10–100× faster than older JavaScript bundlers; Ruff and uv brought similar gains to Python tooling.

## Building your own language: what to reuse

If you need a DSL or a new language today:

- Parsing: a hand-written Pratt/recursive-descent parser, or tree-sitter for editor support.
- Execution: a tree-walking interpreter for small DSLs; compile to bytecode, Wasm or LLVM IR (or Cranelift) for performance; or embed an existing language.
- Tooling: implement an LSP server early (libraries: `tower-lsp` in Rust, `vscode-languageserver` in Node.js, `pygls` in Python); a formatter; good error messages with spans.
- Memory management: reuse the host language's GC (JVM via Truffle/GraalVM — which turns an AST interpreter into a JIT-compiled implementation through partial evaluation; .NET; JavaScript), or reference counting for simple cases.

## What comes next

Book 25 is complete: you know how languages are lexed, parsed, checked, interpreted, optimised, compiled and garbage-collected. Book 26 applies this to the most widely used managed runtime in industry: Java and the JVM, covering the language, bytecode, the JIT, garbage collectors, concurrency and performance.

!!! summary "Chapter summary"
    - GC frees objects unreachable from roots; reference counting is immediate but costly and misses cycles; tracing collectors use mark-sweep, mark-compact or copying.
    - Generational collection exploits short object lifetimes using write barriers and card tables; concurrent collectors maintain the tri-colour invariant with write or load barriers and can move objects concurrently (ZGC, Shenandoah).
    - Production collectors: G1 and ZGC (JVM), Go's concurrent pacer with GOGC and GOMEMLIMIT, V8's Orinoco, .NET generations, CPython refcounting + cycles, BEAM per-process GC.
    - Tune for throughput, latency or footprint; size heaps for containers including non-heap memory; allocate less; find leaks via heap dumps, dominators and retention paths.
    - Compiler techniques power LSP servers, formatters, linters, bundlers, codemods, query engines and ML compilers; reuse parsers, backends, LSP libraries and host runtimes when building languages.

!!! summary "Book 25 summary"
    You can now explain and build each stage of a language implementation: lexing with maximal munch and positions, parsing with grammars, recursive descent and Pratt parsers, ASTs and error recovery; name resolution, closures, type checking and Hindley–Milner inference; tree-walking interpreters, bytecode compilers and VMs and how CPython and other VMs are made fast; IRs, SSA and the optimizations visible in real LLVM output; instruction selection, register allocation, tiered JITs with speculation and deoptimization, and WebAssembly; garbage collectors and their tuning; and the developer tools built on these techniques. Next: **Book 26 — Java and the JVM in Depth**.

!!! exercise "Exercises"
    1. Run a Java service under load with G1 and then ZGC; compare p99 latency, throughput and CPU from GC logs.
    2. Run a Go service with `GODEBUG=gctrace=1`, vary `GOGC` (50, 100, 400) and set `GOMEMLIMIT`; plot memory and GC CPU.
    3. Create a Node.js memory leak with an event listener that captures a large array; find it by comparing two heap snapshots.
    4. Write a minimal LSP server for Tiny that reports parse errors as diagnostics, using `pygls` or `tower-lsp`, and connect it to VS Code or Neovim.
    5. Use ast-grep or jscodeshift to rename a function and update all call sites across a sample codebase, preserving formatting.

!!! quiz "Quiz"
    1. Why can reference counting not collect cycles, and how do Python and Swift deal with it?
    2. What is the generational hypothesis, and how do collectors exploit it?
    3. Why do copying collectors make allocation very fast?
    4. What do write barriers do in a concurrent or generational collector?
    5. How does a language server use compiler stages to power an editor?
