# Code Generation, Register Allocation and JIT Compilation

## Where we are

Chapter 5 optimised IR. This chapter turns it into machine code: instruction selection, register allocation (graph colouring and linear scan), instruction scheduling, ahead-of-time versus just-in-time compilation, tiered compilation, speculation and deoptimisation in JITs such as HotSpot (Book 26) and V8.

Ideas this chapter uses:

- **Registers and calling conventions**: few, fast storage slots and the rules for using them (Book 16, Chapter 2).
- **Profiling information**: counts of which code runs and which types appear (Chapter 4).
- **Pipeline and instruction latency**: how the CPU overlaps instructions (Book 16, Chapter 3).

## The problem

A JavaScript function runs 50× faster after being called a few thousand times — then suddenly slows down when it receives a different object shape. A Java service is slow for the first minute after every deploy. A Go binary's hot loop spills variables to memory. These behaviours come from how compilers select instructions, assign registers, and — in JIT compilers — speculate on types at run time and back out when speculation fails.

## First principle: the back end maps IR operations onto real instructions and maps unlimited virtual values onto a small set of registers; a JIT does this at run time, using observed behaviour to specialize code and falling back when assumptions break

## Instruction selection

Each IR operation must become one or more machine instructions, and good selection combines several IR operations into one instruction:

```text
IR:    %addr = add i64 %base, %offset_times_8
       %v    = load i64, ptr %addr
x86-64: mov rax, [rdi + rsi*8]          ; one instruction with a scaled-index addressing mode
ARM64:  ldr x0, [x0, x1, lsl #3]
```

Techniques: tree pattern matching over expression DAGs (LLVM's SelectionDAG, its newer GlobalISel), tiling with costs (choose the cheapest set of instruction "tiles" covering the IR), and peephole rules. ISA features matter: fused multiply-add, conditional moves (`cmov`/`csel` to avoid branch mispredictions), SIMD, bit-manipulation instructions (`popcnt`, `tzcnt`).

## Register allocation

IR has unlimited virtual registers; x86-64 has 16 general-purpose registers (32 with APX), ARM64 has 31. The **register allocator** decides which values live in registers at each point and which are **spilled** to the stack.

**Liveness**: a value is live from its definition to its last use. Two values that are live at the same time **interfere** and need different registers.

| Approach | Idea | Used by |
|---|---|---|
| **Graph colouring** (Chaitin, 1982) | Build an interference graph; colour it with k colours (k = number of registers); spill when impossible | GCC (IRA), classic optimizing compilers |
| **Linear scan** (Poletto & Sarkar, 1999) | Sort live intervals; assign registers in one pass, spilling the interval ending furthest away | JITs where compile time matters: HotSpot C1, V8 Maglev, LuaJIT-style designs |
| Greedy / priority-based | Allocate highest-priority intervals first, split live ranges | LLVM's default "greedy" allocator |
| SSA-based allocation | Interference graphs of SSA programs are chordal → colourable optimally in polynomial time | Research and some production compilers (libFirm, Cranelift's regalloc2 uses related ideas) |

Constraints complicate it: calling conventions fix argument and return registers and declare which registers a call may clobber (caller-saved vs callee-saved — Book 16, Chapter 2); some instructions require specific registers (x86 division uses `rdx:rax`).

When code has more simultaneously live values than registers, spills add loads and stores in hot loops. Symptoms in assembly: many `mov [rsp+N], reg` / `mov reg, [rsp+N]` inside a loop. Remedies: reduce live values (split complex loops), avoid huge functions with many temporaries, let the compiler inline less in some cases.

## Instruction scheduling and the rest of the back end

- **Scheduling** reorders instructions to hide latencies (start a load early, interleave independent multiplies) and fill pipeline slots — important for in-order cores, less so for big out-of-order cores (Book 16, Chapter 3).
- **Prologue/epilogue** insertion: set up and tear down stack frames, save callee-saved registers.
- **Emission**: encode instructions to bytes, resolve labels, emit relocations and debug info (DWARF line tables, unwind tables for exceptions and profilers).

!!! challenge "Checkpoint: watch a JIT warm up"
    Write a Java method doing numeric work, call it in a loop, and time each batch of 100,000 calls; run with `-XX:+PrintCompilation`. (Or in Node, use `--trace-opt --trace-deopt`.) You are ready to continue if early batches are slower, the log shows the method compiled at higher tiers, and you can explain the speedup.

## Ahead-of-time versus just-in-time

| | AOT | JIT |
|---|---|---|
| When | Before running | While running, for hot code |
| Information available | Static only (plus PGO profiles) | **Actual types, values, call targets and branch frequencies** |
| Startup | Fast | Slow (interpret first, compile later — "warm-up") |
| Peak performance | Very good | Can exceed AOT for dynamic languages and virtual-heavy code |
| Memory | Code only | Compiler + profiling data + generated code |
| Examples | C, C++, Rust, Go, Swift, GraalVM Native Image | HotSpot, V8, SpiderMonkey, JavaScriptCore, .NET, PyPy, LuaJIT |

## Tiered compilation

Modern VMs run code through tiers, compiling more aggressively as it proves hot:

**HotSpot (JVM)**:

```text
tier 0: interpreter (collects profiles: types at call sites, branch counts)
tier 3: C1 compiler with full profiling           (fast compile)
tier 4: C2 optimizing compiler using the profiles (slow compile, fast code)
```

Thresholds are on the order of thousands of invocations or loop iterations. **On-stack replacement (OSR)** switches a long-running loop from interpreted to compiled code mid-execution.

**V8 (Chrome, Node.js)**: Ignition (bytecode interpreter) → Sparkplug (fast baseline compiler, no optimization) → Maglev (mid-tier optimizing compiler, SSA, fast) → TurboFan/Turboshaft (top-tier optimizing compiler).

## Speculative optimization and deoptimization

The key JIT technique for dynamic languages: **speculate** based on observed behaviour, guard the assumption, and **deoptimize** when it fails.

```javascript
function area(shape) { return shape.width * shape.height; }
for (let i = 0; i < 1e6; i++) area({ width: i, height: 2 });   // always the same hidden class, always small ints
```

Profiling shows `shape` always has the same **hidden class** (shape) and `width`/`height` are always small integers. TurboFan compiles:

```text
check shape.map == Map#42        → else deoptimize
load width  from offset 12       (fixed offset: no dictionary lookup)
load height from offset 16
check both are Smis (tagged small ints) → else deoptimize
multiply with overflow check     → on overflow, deoptimize
```

If later code calls `area({ height: 2, width: 3 })` (properties added in a different order → a different hidden class) or passes a floating-point width, the guard fails: the VM **deoptimizes** — reconstructs the interpreter frame from the optimized frame's state (using metadata recorded at compile time) and continues in the interpreter. If deopts repeat, the function is reoptimized with more general assumptions (polymorphic inline caches handle 2–4 shapes; beyond that, "megamorphic" access falls back to slower generic lookups).

Practical JavaScript performance rules follow directly:

- Initialize objects with the same properties in the same order (constructors, classes, object literals with fixed fields).
- Do not `delete` properties or add them conditionally on hot objects.
- Keep arrays homogeneous (all small ints, all doubles, or all objects); avoid holes.
- Keep hot functions monomorphic (called with one shape) where possible.
- Inspect with `node --trace-opt --trace-deopt script.js`.

JVM equivalents: **class hierarchy analysis** (if only one implementation of an interface is loaded, calls are devirtualized and inlined; loading a second class triggers deoptimization), uncommon traps for never-taken branches, and escape analysis that removes allocations (scalar replacement).

### Tracing JITs

Instead of compiling methods, a **tracing JIT** records the actual path executed through a hot loop (a trace), compiles that linear trace with guards, and links traces together. LuaJIT (famously fast) and PyPy (via its meta-tracing RPython framework — it traces the *interpreter* running the program) use this approach. CPython 3.13's experimental JIT compiles specialized micro-op traces using **copy-and-patch**: pre-compiled machine code templates for each micro-op are stitched together and patched with constants at run time — fast to compile, modest speedups so far.

## Warm-up, and how production systems manage it

JIT warm-up means the first requests after a deploy run slowly (interpreted, profiling) and compilation competes for CPU. Mitigations:

- **Warm-up traffic** before joining the load balancer (replay representative requests; readiness probes that pass only after warm-up).
- **Gradual traffic ramp** (slow start in load balancers — Book 19).
- **Class data sharing / AOT caches**: JDK CDS archives; Project Leyden's AOT cache (JDK 24+, JEP 483) stores loaded and linked classes, with later JEPs adding method profiles and compiled code, cutting startup time substantially; CRaC (checkpoint/restore of a warmed JVM); V8 code caching (Node.js snapshots).
- **AOT compilation**: GraalVM Native Image compiles Java ahead of time — millisecond startup and low memory (good for CLIs and serverless), at some cost in peak throughput and with restrictions on reflection and dynamic class loading.

## WebAssembly

**WebAssembly (Wasm)** is a portable, sandboxed, stack-based bytecode with a compact binary format and fast validation, designed as a compilation target: C, C++, Rust, Go, Zig, C# and others compile to it. Engines (V8's Liftoff baseline compiler + TurboFan, Wasmtime with Cranelift, Wasmer) compile Wasm to machine code quickly at load time. Uses: performance-critical browser code (Figma, Photoshop on the web, Google Earth), plugin and extension systems (Envoy filters, database UDFs), edge functions (Cloudflare Workers, Fastly Compute), and portable sandboxed server components via **WASI** and the component model.

## What comes next

Running programs also need memory management. The final chapter covers garbage collection algorithms and the tools built on compiler technology: linters, formatters, language servers and bundlers.

!!! summary "Chapter summary"
    - Instruction selection tiles IR onto instructions, exploiting addressing modes, conditional moves and SIMD.
    - Register allocation maps virtual values to few registers using liveness and interference (graph colouring, linear scan, greedy); spills in hot loops cost performance.
    - Scheduling, prologues/epilogues and emission (with debug and unwind info) complete the back end.
    - AOT compiles before running; JITs compile hot code using run-time profiles, in tiers (HotSpot interpreter → C1 → C2; V8 Ignition → Sparkplug → Maglev → TurboFan).
    - Speculation with guards and deoptimization makes dynamic languages fast; hidden classes and monomorphism explain JavaScript performance rules; tracing JITs (LuaJIT, PyPy) and copy-and-patch (CPython) are alternatives.
    - Manage warm-up with warm-up traffic, slow start, CDS/Leyden/CRaC, snapshots or AOT (Native Image); WebAssembly is a portable, sandboxed compilation target.

!!! exercise "Exercises"
    1. Compile a function with many simultaneously live variables in a loop at `-O2` and find spill instructions in the assembly on Compiler Explorer.
    2. Run a Node.js benchmark where a hot function receives objects with two different property orders; observe deopts with `--trace-deopt` and fix it.
    3. Measure JVM warm-up: request latency over the first 60 seconds of a Spring Boot service, then with a CDS/AOT cache, then as a GraalVM native image.
    4. Use `-XX:+UnlockDiagnosticVMOptions -XX:+PrintCompilation` to watch methods move through JVM tiers.
    5. Compile a Rust function to WebAssembly, run it in Node.js and in Wasmtime, and compare its speed with a JavaScript implementation.

!!! quiz "Quiz"
    1. What happens when a program has more live values than registers?
    2. Why can a JIT sometimes produce faster code than an ahead-of-time compiler?
    3. What is deoptimisation, and when does it happen?
    4. Why do Java services often have slow first requests after deployment, and how is this mitigated?
    5. When is ahead-of-time compilation (GraalVM Native Image, for example) preferable to a JIT?
