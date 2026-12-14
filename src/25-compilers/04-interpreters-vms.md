# Interpreters and Bytecode Virtual Machines

## Where we are

Chapter 3 checked programs. This chapter runs them: tree-walking interpreters, compiling to bytecode, stack versus register virtual machines, CPython's VM as a real example, and techniques that make interpreters fast (dispatch, inline caches, specialisation). The JVM (Book 26) and JavaScript engines start this way before JIT compilation (Chapter 6).

Ideas this chapter uses:

- **AST**: the tree form of a program (Chapter 2).
- **Stack**: last-in-first-out structure (Book 20, Chapter 3); many VMs evaluate expressions on one.
- **Instruction dispatch**: fetching the next instruction and jumping to its handler (Book 16, Chapter 3 explains why branches matter).

## The problem

Python, Ruby, Lua, PHP and JavaScript (before JIT compilation) execute through interpreters. Their performance characteristics — why a loop in Python is 50–100× slower than in C, why local variables are faster than globals, why `str.join` beats repeated `+=` — follow directly from how interpreters are built. Writing your own interpreter is also the practical way to implement configuration languages, rule engines, query languages and DSLs.

## First principle: an interpreter executes a program representation directly; the less work it does per executed operation — fewer pointer chases, type checks, dictionary lookups and dispatches — the faster it runs

## Tree-walking interpreters

The simplest design evaluates the AST recursively:

```python
def evaluate(e, env):
    match e:
        case Num(v) | Bool(v): return v
        case Var(name): return env.lookup(name)
        case Binary("&&", l, r): return evaluate(l, env) and evaluate(r, env)   # short-circuit
        case Binary(op, l, r):
            a, b = evaluate(l, env), evaluate(r, env)
            return BINOPS[op](a, b)
        case Call(callee, args):
            fn = evaluate(callee, env)
            values = [evaluate(a, env) for a in args]
            call_env = Env(fn.env)                  # lexical scoping: parent = defining environment
            for p, v in zip(fn.decl.params, values):
                call_env.define(p, v)
            try:
                run(fn.decl.body, call_env)
            except ReturnSignal as r:               # `return` unwinds to the call
                return r.value
            return None

def execute(s, env):
    match s:
        case Let(name, value): env.define(name, evaluate(value, env))
        case Assign(name, value): env.assign(name, evaluate(value, env))
        case Print(value): print(evaluate(value, env))
        case If(cond, then, else_): run(then if evaluate(cond, env) else else_, Env(env))
        case While(cond, body):
            while evaluate(cond, env):
                run(body, Env(env))
        case Return(value): raise ReturnSignal(evaluate(value, env))
        case FnDecl(name, _, _): env.define(name, Closure(s, env))
```

This runs the Tiny programs from Chapter 1 correctly (`fib(20)` = 6765, the counter closure prints 3). It is easy to write and debug, but slow: each operation walks pointers between tree nodes, dispatches on node type, and looks variables up by name through a chain of dictionaries.

## Bytecode

A **bytecode compiler** flattens the tree into a linear array of compact instructions for a virtual machine. Control flow becomes jumps; variables become numbered slots resolved at compile time.

```python
class Compiler:
    def __init__(self):
        self.code, self.consts, self.slots = [], [], {}
    def emit(self, op, arg=None):
        self.code.append((op, arg)); return len(self.code) - 1
    def slot(self, name):
        return self.slots.setdefault(name, len(self.slots))

    def stmt(self, s):
        match s:
            case Let(name, value) | Assign(name, value):
                self.expr(value); self.emit("STORE", self.slot(name))
            case Print(value):
                self.expr(value); self.emit("PRINT")
            case If(cond, then, else_):
                self.expr(cond)
                jf = self.emit("JUMP_IF_FALSE")              # target unknown yet
                for t in then: self.stmt(t)
                jend = self.emit("JUMP")
                self.code[jf] = ("JUMP_IF_FALSE", len(self.code))   # backpatch
                for t in else_: self.stmt(t)
                self.code[jend] = ("JUMP", len(self.code))
            case While(cond, body):
                top = len(self.code)
                self.expr(cond)
                jf = self.emit("JUMP_IF_FALSE")
                for t in body: self.stmt(t)
                self.emit("JUMP", top)
                self.code[jf] = ("JUMP_IF_FALSE", len(self.code))

    def expr(self, e):
        match e:
            case Num(v) | Bool(v):
                self.consts.append(v); self.emit("CONST", len(self.consts) - 1)
            case Var(name): self.emit("LOAD", self.slot(name))
            case Binary(op, l, r):
                self.expr(l); self.expr(r); self.emit(BIN_OPCODE[op])   # operands on the stack, then the op
```

For the program

```text
let i = 0; let total = 0;
while i < 10 { if i % 2 == 0 { total = total + i; } i = i + 1; }
print total;
```

the compiler emits:

```text
 0 CONST 0        ; 0
 1 STORE 0        ; i
 2 CONST 1        ; 0
 3 STORE 1        ; total
 4 LOAD 0         ; loop top: i
 5 CONST 2        ; 10
 6 LT
 7 JUMP_IF_FALSE 24
 8 LOAD 0
 9 CONST 3        ; 2
10 MOD
11 CONST 4        ; 0
12 EQ
13 JUMP_IF_FALSE 19
14 LOAD 1
15 LOAD 0
16 ADD
17 STORE 1        ; total = total + i
18 JUMP 19        ; (end of then-branch; the empty else jumps to the next instruction)
19 LOAD 0
20 CONST 5        ; 1
21 ADD
22 STORE 0        ; i = i + 1
23 JUMP 4
24 LOAD 1
25 PRINT          ; 20
26 HALT
```

And the VM is a loop with a dispatch on the opcode:

```python
def vm(code, consts, nslots):
    stack, slots, pc = [], [None] * nslots, 0
    while True:
        op, arg = code[pc]; pc += 1
        if op == "CONST": stack.append(consts[arg])
        elif op == "LOAD": stack.append(slots[arg])
        elif op == "STORE": slots[arg] = stack.pop()
        elif op == "JUMP": pc = arg
        elif op == "JUMP_IF_FALSE":
            if not stack.pop(): pc = arg
        elif op == "PRINT": print(stack.pop())
        elif op == "HALT": return
        else:                                   # binary operators
            b, a = stack.pop(), stack.pop()
            stack.append(VM_BIN[op](a, b))
```

Measured on the same loop with 1,000,000 iterations (all running inside CPython 3.13 on one machine):

| Implementation | Time |
|---|---|
| Tiny tree-walking interpreter | 4.48 s |
| Tiny bytecode VM | 1.40 s |
| The same loop written directly in Python (CPython's own bytecode VM in C) | 0.053 s |

Flattening into bytecode with slot-resolved variables gave 3.2× over the tree walker; implementing the VM in C instead of in an interpreted language gives another ~25×. Each layer of interpretation multiplies costs.

!!! challenge "Checkpoint: read real bytecode"
    Use Python's `dis` module on a function with a loop and a function call, and `javap -c` on a small Java method. You are ready to continue if you can trace how `a + b * c` is evaluated on the stack instruction by instruction in both.

## Stack versus register VMs

| | Stack VM | Register VM |
|---|---|---|
| Operands | Implicit, on an operand stack | Explicit virtual registers in each instruction |
| `a = b + c` | `LOAD b; LOAD c; ADD; STORE a` (4 instructions) | `ADD a, b, c` (1 instruction) |
| Instruction size | Small | Larger |
| Dispatch count | More | Fewer (≈ 30–50% fewer instructions in studies of Lua) |
| Examples | JVM, CPython, .NET CIL, WebAssembly, Ruby YARV | Lua 5, Dalvik/ART (Android), V8 Ignition (register machine with an accumulator), Erlang BEAM |

Lua's move from a stack VM to a register VM in 5.0 made it noticeably faster; Android's Dalvik chose registers for fewer instructions on slow devices.

## CPython's VM as a real example

```python
import dis
def f(a, b):
    total = 0
    for x in range(a):
        total += x * b
    return total
dis.dis(f)
```

```text
  3           LOAD_CONST               1 (0)
              STORE_FAST               2 (total)
  4           LOAD_GLOBAL              1 (range + NULL)
              LOAD_FAST                0 (a)
              CALL                     1
              GET_ITER
      L1:     FOR_ITER                10 (to L2)
              STORE_FAST               3 (x)
  5           LOAD_FAST_LOAD_FAST     35 (total, x)
              LOAD_FAST                1 (b)
              BINARY_OP                5 (*)
              BINARY_OP               13 (+=)
              STORE_FAST               2 (total)
              JUMP_BACKWARD           12 (to L1)
  4   L2:     END_FOR
              POP_TOP
  6           LOAD_FAST                2 (total)
              RETURN_VALUE
```

(Output from CPython 3.13.) Observations:

- Locals are array slots (`LOAD_FAST`); globals and builtins (`range`) need dictionary lookups (`LOAD_GLOBAL`) — why hoisting a global into a local speeds up hot loops in older Pythons.
- `BINARY_OP` must check operand types at run time on every execution: Python integers are heap objects with arbitrary precision, so `x * b` involves type dispatch, overflow handling and possibly allocation.
- **Superinstructions** (`LOAD_FAST_LOAD_FAST`) combine common pairs to reduce dispatch.
- Since 3.11, the **specializing adaptive interpreter** (PEP 659) rewrites instructions in place after observing types: `BINARY_OP` becomes `BINARY_OP_MULTIPLY_INT` if operands are always ints, `LOAD_ATTR` becomes `LOAD_ATTR_INSTANCE_VALUE` with a cached offset — the main reason Python 3.11 was ~25% faster than 3.10. CPython 3.13 adds an experimental copy-and-patch JIT on top of these specialized traces.

## Making interpreters fast

| Technique | Idea |
|---|---|
| **Dispatch optimization** | Replace `switch` with computed goto (`goto *labels[op]`, "threaded code") so each instruction ends with its own indirect jump — better branch prediction (CPython, Ruby, Lua use it where supported); tail-call dispatch (a function per opcode with guaranteed tail calls — Python 3.14's new interpreter option with Clang 19) |
| **Compact values** | NaN-boxing (pack ints, pointers and booleans inside the bit patterns of IEEE doubles — LuaJIT, JavaScriptCore, SpiderMonkey) or pointer tagging (small integers in tagged pointers — V8's Smis, OCaml); avoids allocating boxed numbers |
| **Inline caches** | Cache the result of a dynamic lookup (method or property location for the last seen type) at the instruction; check the type and reuse (Smalltalk, Self, V8, CPython 3.11+) |
| **Hidden classes / shapes** | Objects with the same property layout share a shape, so property access becomes "check shape, load at fixed offset" (V8, SpiderMonkey, PyPy) — why adding properties in different orders or deleting them slows JavaScript |
| **Superinstructions and quickening** | Combine frequent sequences; rewrite instructions after first execution |
| **Register allocation of the VM state** | Keep `pc`, stack pointer and frame pointer in machine registers |
| **JIT compilation** | Compile hot bytecode to machine code (Chapter 6) |

## Interpreters you might build

| Need | Approach |
|---|---|
| Configuration with logic (pricing rules, feature flags, policies) | Embed an existing language: Lua, Starlark (Bazel's Python dialect), CEL (Google's Common Expression Language, used in Kubernetes admission policies and Envoy), Rego (Open Policy Agent), Jsonnet, CUE |
| Query language over your data | Lexer + Pratt parser + tree-walking evaluator — often enough, because the expensive part is data access, not interpretation |
| Sandboxed user code | WebAssembly runtimes (Wasmtime, Wasmer), V8 isolates (Cloudflare Workers), QuickJS, Lua with restricted libraries; enforce time and memory limits |
| Very hot DSL | Compile to bytecode, to Wasm, or to closures ("closure compilation": convert each AST node to a native-language closure once, avoiding dispatch on node types at run time) |

Embedding an existing, well-tested language is almost always better than inventing one: you get tooling, documentation and security hardening for free. When you do build one, include resource limits (instruction counts, memory, recursion depth) from the beginning.

## What comes next

Interpreters run code directly. Compilers can first improve it. Chapter 5 covers intermediate representations, SSA form and the classic optimisations.

!!! summary "Chapter summary"
    - Tree-walking interpreters evaluate ASTs directly: simple but slow (pointer chasing, node dispatch, name lookups).
    - Bytecode compilers flatten ASTs into linear instructions with jumps (backpatched) and slot-resolved variables; VMs run them in a dispatch loop — 3.2× faster than tree walking in the measured example, with ~25× more from implementing the VM in C.
    - Stack VMs (JVM, CPython, Wasm) have compact code; register VMs (Lua, Dalvik, Ignition) execute fewer instructions.
    - CPython: fast locals, dictionary-based globals, dynamic type checks per operation, superinstructions, specializing adaptive interpreter (3.11+), experimental JIT (3.13+).
    - Speed-ups: threaded or tail-call dispatch, NaN-boxing and tagging, inline caches, hidden classes, quickening, and JIT compilation.
    - For DSLs, embed Lua, Starlark, CEL, Rego or Wasm before inventing a language; always enforce resource limits.

!!! exercise "Exercises"
    1. Add `&&`/`||` with short-circuit evaluation and unary operators to the Tiny bytecode compiler using conditional jumps.
    2. Add functions to the bytecode VM: a `CALL n` instruction, call frames with their own slots, and `RETURN`.
    3. Rewrite the VM in C (or Rust) with a `switch` and then with computed goto; measure the speedup on the 1,000,000-iteration loop.
    4. Use `dis` on a function before and after hoisting a global function into a local variable; time both on Python 3.10 and 3.13.
    5. Embed CEL or Lua in a service to evaluate pricing rules supplied as configuration, with a timeout and memory cap.

!!! quiz "Quiz"
    1. Why is a bytecode interpreter usually faster than a tree-walking interpreter?
    2. What are the trade-offs between stack-based and register-based VMs?
    3. What is an inline cache, and why does it speed up dynamic languages?
    4. Why is a Python loop doing `total += x` about 50–100× slower than the same loop in C?
    5. What does CPython 3.11+'s specialising interpreter do?
