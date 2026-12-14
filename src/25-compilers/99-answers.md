# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How Languages Are Implemented, and Lexical Analysis

**Checkpoint.** Positions on tokens are what make good error messages possible later.

1. A compiler translates a program ahead of time into another form (often machine code); an interpreter executes it directly; a JIT compiles hot parts to machine code during execution.
2. It takes the longest possible token, so `<=` is one token rather than `<` then `=`, and `forx` is an identifier, not the keyword `for` followed by `x`.
3. Regular languages are recognised by finite automata with no memory of unbounded depth; matching nesting needs a stack.
4. Backtracking regex engines try exponentially many ways to split the input when the match fails. It is ReDoS (regular-expression denial of service); avoid nested quantifiers or use linear-time engines such as RE2.
5. Syntax highlighting, log parsing, tokenisers for LLMs (Book 10, Chapter 1), template engines, and command-line argument and shell word splitting (Book 18, Chapter 1).

## Parsing: Grammars, Recursive Descent, Pratt Parsing and ASTs

**Checkpoint.** Right-associativity comes from using a slightly lower binding power for the right operand.

1. A parse tree includes every grammar detail (parentheses, intermediate rules); an AST keeps only the meaningful structure.
2. The function for `expr` calls itself first without consuming input (left recursion). Rewrite as a loop: `expr → term ("+" term)*`.
3. Each operator has a left binding power; the parser keeps consuming operators whose binding power is higher than the current minimum, recursing with that operator's right binding power.
4. In `if a if b x else y`, which `if` owns the `else`? Most languages attach it to the nearest `if`.
5. Better error messages and recovery, easier debugging, and full control over performance and incremental parsing for editors.

## Semantic Analysis: Scopes, Name Resolution, Type Checking and Type Inference

**Checkpoint.** Errors reported before running are cheaper to fix than those found in production.

1. Lexical: names resolve by where code is written; dynamic: by the call stack at run time. Most languages use lexical scoping.
2. Arrays are covariant: a `Dog[]` can be assigned to an `Animal[]` variable and a `Cat` pushed into it; also `any` and type assertions bypass checks.
3. It infers the most general types for a whole program without annotations, using unification. It interacts poorly with subtyping, overloading and good error messages, so mainstream languages use local inference.
4. Any reference may be null, so missing checks crash at run time. Modern languages use option types (`Option<T>`, `T?`) checked by the compiler.
5. Unused variables or unreachable code, null or nil dereference analysis, taint analysis for injection, and complexity metrics.

## Interpreters and Bytecode Virtual Machines

**Checkpoint.** Stack VMs push operands and pop them for each operation.

1. Bytecode is compact and contiguous (cache-friendly) and avoids pointer-chasing through tree nodes and recursive calls.
2. Stack VMs have smaller, simpler instructions but execute more of them; register VMs execute fewer, larger instructions with less copying.
3. A call site remembers the type (shape) seen last time and the result of the lookup (such as the method's location); if the next object has the same shape, the lookup is skipped.
4. Each iteration dispatches several bytecodes, checks types dynamically, boxes integers as heap objects and updates reference counts, while C performs one machine add.
5. It rewrites generic bytecodes into type-specialised versions (for example adding two ints) after observing types, falling back if types change.

## Intermediate Representations, SSA and Optimization

**Checkpoint.** φ nodes appear where control flow merges, such as at a loop header.

1. Every variable is assigned exactly once. A φ node selects a value depending on which predecessor block control came from.
2. It removes call overhead and exposes the callee's code to optimisations in the caller's context (constants, dead branches, vectorisation).
3. Computations whose inputs do not change in the loop are moved before it. It is not allowed if the computation has side effects or might fault when the loop would not run.
4. The optimiser assumes UB never happens and transforms code accordingly; different optimisation levels make different assumptions visible.
5. Each optimisation can create or destroy opportunities for others, so the order and repetition of passes affects the final quality.

## Code Generation, Register Allocation and JIT Compilation

**Checkpoint.** Tiered JITs compile quickly with little optimisation first, then recompile hot methods with full optimisation.

1. The register allocator spills some values to the stack, adding loads and stores.
2. It optimises using real run-time profiles: actual types, hot paths and constants, inlining virtual calls speculatively.
3. Discarding optimised code and returning to the interpreter when a speculative assumption fails (for example a new type appears).
4. Code starts interpreted and compiles as it warms up. Warm-up traffic before receiving real requests, class data sharing, or AOT and profile caching (CRaC, Leyden) help.
5. When start-up time and memory matter more than peak throughput: serverless functions, command-line tools and small containers.

## Garbage Collection, and Tools Built on Compilers

**Checkpoint.** Most objects die young, so collecting only the young generation is cheap and frequent.

1. Objects in a cycle keep each other's counts above zero. Python adds a cycle-detecting collector; Swift requires programmers to use weak references.
2. Most objects die young. Collectors allocate new objects in a young generation collected often and cheaply, and promote survivors to an old generation collected rarely.
3. Free space is one contiguous region, so allocation is just bumping a pointer.
4. They record reference writes (such as old objects pointing to young ones, or changes during concurrent marking) so the collector does not miss live objects.
5. It lexes, parses and type-checks code incrementally as you type, keeping ASTs and symbol tables in memory to answer requests such as go-to-definition, completion and diagnostics.
