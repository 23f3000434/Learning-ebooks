# Intermediate Representations, SSA and Optimization

## Where we are

Chapter 4 executed programs directly. This chapter covers how compilers improve programs before running them: intermediate representations (such as LLVM IR), static single assignment form, the classic optimisations (constant folding, dead code elimination, inlining, loop optimisations), pass pipelines, and how undefined behaviour from Book 24, Chapter 1 gives optimisers freedom.

Ideas this chapter uses:

- **Control-flow graph**: basic blocks (straight-line code) connected by jumps.
- **Dataflow analysis**: computing facts (such as which values are constant) across a program.
- **Inlining**: replacing a call with the body of the called function.

## The problem

Write a loop that sums `i * 2` for `i` below `n`, compile it with `-O2`, and the loop disappears: the compiler computes the answer with a closed-form formula. Write `3 * 4` and it becomes `12`. Call a small function in a hot loop and the call vanishes. Knowing what optimizers can and cannot do tells you which code changes matter (and which are pointless micro-optimizations), why undefined behaviour is dangerous, and how to read compiler output when performance surprises you.

## First principle: compilers optimize a simple, explicit intermediate representation in which every value has one definition, so that facts about values (constants, ranges, uses) are easy to compute and transformations are easy to prove correct

## Intermediate representations

An **IR** sits between the AST and machine code. Good IRs are:

- **Explicit**: every operation, temporary and control-flow edge is visible (no nested expressions, no implicit conversions).
- **Language-independent and target-independent**: one optimizer serves many front ends and back ends.

Common forms:

| IR form | Example | Used in |
|---|---|---|
| Three-address code | `t1 = a * b; t2 = t1 + c` | Classic textbooks, many compilers' early stages |
| **Control-flow graph (CFG)** of basic blocks | Straight-line blocks connected by branches | Almost all optimizers |
| **SSA** (static single assignment) | Each variable assigned exactly once; φ (phi) nodes merge values at joins | LLVM IR, GCC GIMPLE (SSA form), Go's SSA backend, V8 TurboFan/Maglev, HotSpot C2 (sea of nodes), Rust MIR is CFG-based (not SSA), Cranelift |
| Sea of nodes | Data and control dependencies in one graph without fixed block order | HotSpot C2, V8 TurboFan (V8 moved away from it in 2023–2025 toward a CFG IR, Turboshaft) |
| Multi-level IR | Dialects at several abstraction levels | MLIR (TensorFlow, PyTorch compilers, hardware design) |

A **basic block** is a maximal sequence of instructions with one entry and one exit (no jumps in or out except at the ends). The CFG's edges are the possible jumps between blocks.

## SSA form

In **SSA**, every variable is assigned exactly once. Where control flow merges, a **φ (phi) function** selects the value according to which predecessor block was executed.

```c
int sum_to(int n) {
    int total = 0;
    for (int i = 0; i < n; i++)
        total += i * 2;
    return total;
}
```

In SSA (written by hand in LLVM-like syntax, before loop optimizations):

```llvm
entry:
  br label %loop.header

loop.header:
  %i     = phi i32 [ 0, %entry ], [ %i.next, %loop.body ]       ; i = 0 on entry, i.next from the loop
  %total = phi i32 [ 0, %entry ], [ %total.next, %loop.body ]
  %cond  = icmp slt i32 %i, %n
  br i1 %cond, label %loop.body, label %exit

loop.body:
  %twice      = mul nsw i32 %i, 2
  %total.next = add nsw i32 %total, %twice
  %i.next     = add nsw i32 %i, 1
  br label %loop.header

exit:
  ret i32 %total
```

Why SSA helps: each use of a value points to exactly one definition (**def-use chains** are trivial), so questions like "is this value constant?", "is it used at all?", "is it the same as that other value?" are simple to answer, and many optimizations become linear-time passes.

Front ends usually do not produce SSA directly. Clang first emits every local as a stack slot (`alloca`, loads and stores); the **mem2reg** pass promotes them to SSA registers, inserting φ nodes at **dominance frontiers** (the classic Cytron et al. algorithm, 1991).

Real Clang output at `-O0` for `square_plus` (with value names kept):

```c
int square_plus(int x) { int y = 3 * 4; return x * x + y; }
```

```llvm
define i32 @square_plus(i32 noundef %x) {
entry:
  %x.addr = alloca i32, align 4               ; every variable lives in memory at -O0
  %y = alloca i32, align 4
  store i32 %x, ptr %x.addr, align 4
  store i32 12, ptr %y, align 4               ; 3 * 4 already folded by the front end
  %0 = load i32, ptr %x.addr, align 4
  %1 = load i32, ptr %x.addr, align 4
  %mul = mul nsw i32 %0, %1
  %2 = load i32, ptr %y, align 4
  %add = add nsw i32 %mul, %2
  ret i32 %add
}
```

and at `-O2`:

```llvm
define i32 @square_plus(i32 noundef %x) {
entry:
  %mul = mul nsw i32 %x, %x
  %add = add nuw nsw i32 %mul, 12
  ret i32 %add
}
```

`nsw` ("no signed wrap") records that signed overflow is undefined in C, which lets later passes assume it does not happen (Book 24, Chapter 1).

!!! challenge "Checkpoint: watch the optimiser work"
    On Compiler Explorer, compile a C function with a constant loop bound, an unused variable and a small helper call at `-O0` and `-O2`, and view the LLVM IR (`-emit-llvm`). You are ready to continue if you can point to the effects of constant folding, dead-code elimination and inlining, and find a φ (phi) node in the IR.

## The classic optimizations

| Optimization | What it does | Example |
|---|---|---|
| **Constant folding / propagation** | Evaluate operations on known constants; replace variables with their constant values | `y = 3 * 4; return x + y` → `return x + 12` |
| **Dead code elimination (DCE)** | Remove instructions whose results are unused, and unreachable blocks | `if (DEBUG) {...}` with `DEBUG = 0` disappears |
| **Common subexpression elimination / GVN** | Compute identical expressions once (global value numbering) | `a*b + a*b` → `t = a*b; t + t` |
| **Copy propagation** | Replace uses of copies with the original | |
| **Inlining** | Replace a call with the callee's body | Removes call overhead and, more importantly, exposes the body to all other optimizations with the caller's constants |
| **Loop-invariant code motion (LICM)** | Hoist computations that do not change inside a loop | `for (...) x[i] = a * b + i` → compute `a * b` once |
| **Strength reduction / induction variables** | Replace expensive operations with cheaper ones derived from loop variables | `i * 2` each iteration → add 2 each iteration |
| **Loop unrolling** | Repeat the loop body to reduce branches and enable vectorization | |
| **Vectorization** | Turn scalar loops into SIMD (Book 16, Chapter 6) | `for i: c[i] = a[i] + b[i]` → 8 additions per instruction |
| **Scalar evolution / loop deletion** | Compute a loop's final values in closed form | The `sum_to` loop below |
| **Tail-call elimination** | Turn tail recursion into a loop | |
| **Escape analysis** | Allocate objects that do not escape on the stack (or in registers) | JVM, Go, V8 |
| **Devirtualization** | Replace virtual/interface calls with direct calls when the target is known | C++ `final`, JIT speculation |
| **Alias analysis** | Determine whether two pointers may refer to the same memory | Enables reordering and vectorization; C's `restrict`, Rust's `&mut` uniqueness give the compiler this information |

Real Clang `-O2` output for `sum_to` (from the machine used to write this book):

```llvm
define i32 @sum_to(i32 noundef %n) {
entry:
  %cmp4 = icmp sgt i32 %n, 0
  br i1 %cmp4, label %for.body.preheader, label %for.cond.cleanup
for.body.preheader:
  %0 = shl nuw i32 %n, 1                ; 2n
  %1 = add nsw i32 %n, -1               ; n - 1
  %2 = add nsw i32 %n, -2               ; n - 2
  %3 = mul i32 %1, %2
  %4 = and i32 %3, -2
  %5 = add i32 %0, %4
  %6 = add i32 %5, -2                   ; 2n + (n-1)(n-2) - 2 = n(n-1)
  br label %for.cond.cleanup
for.cond.cleanup:
  %total.0.lcssa = phi i32 [ 0, %entry ], [ %6, %for.body.preheader ]
  ret i32 %total.0.lcssa
}
```

The loop is gone: **scalar evolution** recognized `total` as a polynomial in the iteration count and replaced the loop with the closed form n(n − 1) — O(n) became O(1). The final ARM64 assembly is six arithmetic instructions and a return.

## Pass pipelines and phase ordering

Optimizers run many passes in a pipeline, repeatedly: inlining exposes constants, which enables folding, which deletes branches, which makes more functions small enough to inline. LLVM's `-O2` pipeline runs over a hundred passes. Choosing the order ("phase ordering") is a known hard problem; production pipelines are tuned empirically. You can view them: `clang -O2 -mllvm -debug-pass-manager` or `opt -passes='...' -print-after-all`.

## Undefined behaviour and optimization

Optimizers exploit language rules aggressively:

- `nsw`/`nuw` flags from signed-overflow UB let `i + 1 > i` fold to `true` and let loop counters be widened to 64 bits.
- Strict aliasing lets the compiler assume an `int *` and a `float *` never point to the same memory.
- Dereferencing a pointer lets the compiler assume it is non-null (Book 24, Chapter 1's deleted NULL check).
- Rust passes `noalias` for `&mut` references to LLVM — uniqueness guarantees that C code needs `restrict` to express — enabling better optimization of safe code.

These are why "it worked at -O0 but not at -O2" usually means the program has UB.

## LLVM

LLVM is the most widely used compiler infrastructure: Clang (C, C++, Objective-C), rustc, Swift, Zig, Julia, Kotlin/Native, Flang (Fortran), and many GPU and ML compilers use it.

```text
front end (Clang, rustc, ...) → LLVM IR → optimizer (opt passes) → back end (instruction selection,
register allocation, scheduling) → machine code for x86-64, AArch64, RISC-V, WebAssembly, NVPTX (GPUs), ...
```

Generating LLVM IR for Tiny from Python with `llvmlite`:

```python
from llvmlite import ir

i64 = ir.IntType(64)
module = ir.Module(name="tiny")
fn = ir.Function(module, ir.FunctionType(i64, [i64]), name="square_plus")
builder = ir.IRBuilder(fn.append_basic_block("entry"))
x = fn.args[0]
result = builder.add(builder.mul(x, x), ir.Constant(i64, 12))
builder.ret(result)
print(module)        # textual LLVM IR; llvmlite.binding can JIT-compile and run it
```

A Tiny-to-LLVM compiler maps each AST node to builder calls, each local variable to an `alloca` (letting mem2reg build SSA), and each `if`/`while` to basic blocks and branches — then LLVM provides optimization and machine code for every target.

Alternatives: **Cranelift** (fast compilation for JITs and debug builds; used by Wasmtime and as an optional rustc backend), **GCC** (GIMPLE and RTL; `libgccjit`), **QBE** (small and simple), and **MLIR** for domain-specific compilers (ML: XLA, IREE, Triton).

## Reading compiler output

- **Compiler Explorer** (godbolt.org): paste code, choose compilers and flags, see assembly with source-line colouring; compare GCC/Clang/MSVC, Rust, Go and more.
- `clang -S -emit-llvm -O2 file.c`, `rustc --emit=llvm-ir -O`, `go build -gcflags=-S`, `javap -c` (Java bytecode), `node --print-opt-code` (V8 optimized code).
- Optimization remarks explain decisions: `clang -O2 -Rpass=loop-vectorize -Rpass-missed=loop-vectorize` reports which loops were vectorized and why others were not ("loop not vectorized: cannot identify array bounds"); `-Rpass-missed=inline` reports inlining failures. Go's `-gcflags=-m` prints inlining and escape-analysis decisions:

```text
$ go build -gcflags=-m ./...
./orders.go:14:6: can inline total
./orders.go:22:13: inlining call to total
./orders.go:30:9: &Order{...} escapes to heap
./orders.go:41:14: make([]int, 0, 16) does not escape
```

Practical takeaways: write clear code and let the optimizer handle constant folding, strength reduction and simple loop transformations; help it where it cannot see — keep hot loops free of opaque calls, give it aliasing information (`restrict`, Rust references), avoid unnecessary heap escapes, keep data contiguous — and verify with remarks and profiles instead of guessing.

## What comes next

Optimised IR must become real machine instructions. Chapter 6 covers instruction selection, register allocation, scheduling, and just-in-time compilation as used by the JVM and JavaScript engines.

!!! summary "Chapter summary"
    - IRs make operations, temporaries and control flow explicit; CFGs of basic blocks underlie most optimizers.
    - SSA gives each value one definition with φ nodes at merges, making def-use reasoning and many optimizations simple; mem2reg builds SSA from stack slots.
    - Key optimizations: constant folding, DCE, CSE/GVN, inlining, LICM, strength reduction, unrolling, vectorization, scalar evolution, escape analysis, devirtualization and alias analysis — real Clang output turned a summation loop into n(n − 1).
    - Pass pipelines repeat passes because each enables others; UB rules (nsw, aliasing, non-null) feed the optimizer, so UB changes program behaviour under optimization.
    - LLVM (and Cranelift, GCC, MLIR) provide shared middle and back ends; llvmlite lets small languages emit LLVM IR.
    - Read compiler output with Compiler Explorer, IR dumps and optimization remarks before micro-optimizing.

!!! exercise "Exercises"
    1. Compile `sum_to` with `clang -O0`, `-O1` and `-O2` (`-S -emit-llvm`) and identify which optimizations happened at each level.
    2. Use `-Rpass-missed=loop-vectorize` on a loop that is not vectorized (e.g., with a possible aliasing problem), then fix it with `restrict` and confirm vectorization.
    3. Run `go build -gcflags=-m` on a Go project and find three heap escapes; change code to keep one on the stack and measure allocations with `testing.B`.
    4. Write a constant-folding and dead-code-elimination pass over the Tiny AST, and show the before/after trees for a program with `if false { ... }`.
    5. Use `llvmlite` to compile Tiny arithmetic functions to LLVM IR, JIT them, and compare speed with the bytecode VM.

!!! quiz "Quiz"
    1. What does SSA form require, and what is a φ node for?
    2. Why is inlining called the "mother of all optimisations"?
    3. How does loop-invariant code motion work, and when is it not allowed?
    4. Why can enabling optimisation change the behaviour of a C program with undefined behaviour?
    5. Why does phase ordering matter in optimisation pipelines?
