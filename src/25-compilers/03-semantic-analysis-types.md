# Semantic Analysis: Scopes, Name Resolution, Type Checking and Type Inference

## Where we are

Chapter 2 produced an AST. This chapter checks that it makes sense: scopes and name resolution (closures from Book 01, Chapter 5 are a scoping rule), types and type checking, type inference (Hindley-Milner and the local inference used by TypeScript, Rust and Kotlin), soundness and its gaps, and other static analyses such as linters.

Ideas this chapter uses:

- **Scope**: the region of code where a name refers to a particular declaration (Book 01, Chapter 5).
- **Static vs dynamic typing**: checking types before running versus while running (Book 01, Chapter 9).
- **Symbol table**: a map from names to their declarations, nested by scope.

## The problem

`let total = price * qty;` parses fine even if `qty` was never declared, `price` is a string, or `total` shadows an outer variable by accident. The parser checks shape; **semantic analysis** checks meaning: every name refers to a declaration, every operation is applied to compatible types, functions are called with the right arguments. This phase is what TypeScript, mypy, the Rust borrow checker and Java's compiler spend most of their time doing, and it produces the errors that catch bugs before running code.

## First principle: semantic analysis walks the AST with a model of the program's environment — which names exist where, and what type each expression has — and reports every inconsistency

## Scopes and name resolution

A **scope** is a region where a name binding is visible. **Lexical (static) scoping** — used by almost all modern languages — decides visibility from the program text: a function sees the variables of the blocks that enclose its **definition**, not of its caller.

Name resolution builds a **symbol table**: a stack of scopes mapping names to declarations.

```python
class Scope:
    def __init__(self, parent=None):
        self.names, self.parent = {}, parent

class Resolver:
    def __init__(self):
        self.scope, self.errors = Scope(), []

    def declare(self, name, node):
        if name in self.scope.names:
            self.errors.append(f"'{name}' already declared in this scope")
        self.scope.names[name] = node

    def resolve_name(self, name, depth=0, scope=None):
        scope = scope or self.scope
        while scope:
            if name in scope.names:
                return depth                      # how many scopes up: lets the VM find it quickly
            scope, depth = scope.parent, depth + 1
        self.errors.append(f"undefined variable '{name}'")

    def block(self, stmts):
        self.scope = Scope(self.scope)            # enter a new scope
        for s in stmts:
            self.stmt(s)
        self.scope = self.scope.parent            # leave it
```

Resolution produces, for each variable use, a reference to its declaration (or a "distance" in scopes, or a slot index). Later phases use it to load variables in O(1) instead of searching by name at run time — CPython's compiler decides at compile time whether each name is local (`LOAD_FAST`, an array index), a closure cell (`LOAD_DEREF`), or global (`LOAD_GLOBAL`, a dictionary lookup).

Other checks done here: use before declaration, assignment to constants, `return` outside a function, `break` outside a loop, unreachable code, unused variables (warnings), duplicate definitions.

### Closures

A closure is a function together with the variables it captures from enclosing scopes. In Tiny's `make_counter`, `next` captures `count`. Implementations:

- **Environment chains** (Tiny's tree-walking interpreter): each call creates an environment whose parent is the environment where the function was defined.
- **Upvalues / cells** (Lua, CPython): captured variables are moved into heap-allocated cells shared by the enclosing function and the closure; uncaptured locals stay in fast stack slots.
- **Closure conversion** (compiled languages): the closure becomes a struct of captured values plus a function pointer — Rust closures are anonymous structs implementing `Fn`/`FnMut`/`FnOnce`, and the compiler decides capture by reference or by move.

A classic closure bug comes from capturing a variable rather than a value:

```javascript
var fns = [];
for (var i = 0; i < 3; i++) fns.push(() => i);
fns.map(f => f());        // [3, 3, 3] — one `var i` shared by all closures
// with `let i`, each iteration gets a fresh binding: [0, 1, 2]
```

## Types

A **type system** classifies values and expressions so that some errors are rejected before or during execution.

| Dimension | Options | Examples |
|---|---|---|
| When checked | **Static** (compile time) / **dynamic** (run time) | Java, Rust, Go, TypeScript / Python, JavaScript, Ruby |
| Strictness | Strong (few implicit conversions) / weak (many) | Python is dynamic but strong (`"1" + 1` is an error); JavaScript is weak (`"1" + 1 === "11"`) |
| Equivalence | **Nominal** (by declared name) / **structural** (by shape) | Java, Rust, C# / TypeScript, Go interfaces, OCaml objects |
| Annotations | Explicit / inferred | Java (mostly explicit) / Haskell, OCaml, Rust and TypeScript locals (inferred) |
| Gradual | Mix typed and untyped code | TypeScript, Python type hints (mypy, pyright), Sorbet for Ruby |

### Type checking as a tree walk

A type checker computes the type of each expression bottom-up and checks each use against expectations:

```python
INT, BOOL = "Int", "Bool"

def check(e, env):                               # env: name -> type
    match e:
        case Num(_):  return INT
        case Bool(_): return BOOL
        case Var(name):
            if name not in env: raise TypeError(f"undefined variable {name}")
            return env[name]
        case Binary(op, l, r):
            lt, rt = check(l, env), check(r, env)
            if op in ("+", "-", "*", "/", "%"):
                expect(lt, INT, l); expect(rt, INT, r); return INT
            if op in ("<", "<=", ">", ">="):
                expect(lt, INT, l); expect(rt, INT, r); return BOOL
            if op in ("==", "!="):
                expect(rt, lt, r); return BOOL
            if op in ("&&", "||"):
                expect(lt, BOOL, l); expect(rt, BOOL, r); return BOOL
        case Unary("-", x): expect(check(x, env), INT, x); return INT
        case Unary("!", x): expect(check(x, env), BOOL, x); return BOOL

def expect(actual, expected, node):
    if actual != expected:
        raise TypeError(f"expected {expected}, found {actual}")
```

`if 1 + true { }` is rejected: `+` expects `Int` on both sides. Statements are checked similarly: an `if` condition must be `Bool`, a `return` value must match the function's declared result type, every call's arguments must match parameter types.

Real type checkers add: subtyping (a `Dog` where an `Animal` is expected), generics (instantiate `List<T>` with `T = Order`), overloading, implicit conversions, nullability (Kotlin, TypeScript's `strictNullChecks`, C# nullable references), and **flow-sensitive typing** (narrowing):

```typescript
function total(x: number | string[]) {
  if (typeof x === "number") return x;          // x: number here
  return x.length;                               // x: string[] here
}
```

!!! challenge "Checkpoint: write a type checker"
    Add a type checker to your Tiny AST for integers, booleans and functions: report using an undefined variable, adding a boolean to an integer, and calling a function with the wrong number of arguments, each with a source position. You are ready to continue if all three errors are reported before execution and valid programs pass.

## Type inference

Writing every type is tedious; **type inference** computes types from usage. Local inference (`let x = 5` → `Int`) is easy. **Hindley–Milner** inference (ML, OCaml, Haskell; the basis of Rust's local inference) infers the most general types for whole functions without annotations, using **type variables** and **unification**:

1. Give every unknown a fresh type variable.
2. Walk the code, generating **constraints** ("these two types must be equal").
3. Solve constraints by **unification**, binding type variables to types.
4. Remaining free type variables become generic parameters.

```python
@dataclass(frozen=True)
class TCon: name: str                              # Int, Bool
@dataclass(frozen=True)
class TFun: params: tuple; result: object          # (params) -> result
@dataclass(eq=False)
class TVar: id: int; ref: object = None            # unknown, solved by unification

def prune(t):                                      # follow solved variables
    while isinstance(t, TVar) and t.ref is not None:
        t = t.ref
    return t

def unify(a, b):
    a, b = prune(a), prune(b)
    if a is b: return
    if isinstance(a, TVar):
        if occurs(a, b): raise TypeError("infinite type")   # e.g. t = (t) -> Int
        a.ref = b; return
    if isinstance(b, TVar): return unify(b, a)
    if isinstance(a, TCon) and isinstance(b, TCon) and a == b: return
    if isinstance(a, TFun) and isinstance(b, TFun) and len(a.params) == len(b.params):
        for x, y in zip(a.params, b.params): unify(x, y)
        return unify(a.result, b.result)
    raise TypeError(f"type mismatch: {show(a)} vs {show(b)}")
```

Inferring `fn twice(f, x) { return f(f(x)); }`:

```text
f : t0, x : t1
f(x)      → unify(t0, (t1) -> t2)
f(f(x))   → unify(t0, (t2) -> t3)  ⇒ (t1) -> t2 = (t2) -> t3 ⇒ t1 = t2, t2 = t3
result:   twice : ((a) -> a, a) -> a       — generic in a, with no annotations written
```

Running the implementation prints `((t3) -> t3, t3) -> t3`; and `unify(Int, Bool)` raises `type mismatch: Int vs Bool`. The **occurs check** prevents infinite types such as `t = List<t>`.

Production inference engines extend this with type classes/traits (Rust's trait solver), subtyping (much harder to infer — why TypeScript and Scala infer locally and require annotations on function signatures), bidirectional checking (types flow from annotations into expressions, e.g., lambda parameter types from the expected function type), and good error messages (unification errors are notoriously hard to explain; Elm and Rust track where each constraint came from).

## Soundness and its gaps

A **sound** type system guarantees that well-typed programs never perform type-incorrect operations at run time. Many practical systems are intentionally unsound:

| Language | Known unsoundness |
|---|---|
| TypeScript | `any`, bivariant method parameters, type assertions (`as`), unchecked array indexing (`noUncheckedIndexedAccess` off by default) |
| Java | Covariant arrays (`Object[] a = new String[1]; a[0] = 1;` → `ArrayStoreException` at run time); unchecked generic casts (type erasure) |
| Python (mypy/pyright) | Annotations are not enforced at run time; `Any` spreads silently |
| C | Casts, `void *`, unions |

Rust and Haskell aim for soundness in safe code; escape hatches (`unsafe`, `unsafeCoerce`) are explicit.

## Beyond types: other static analyses

The same machinery (walk the tree or a control-flow graph with an abstract model) powers:

- **Definite assignment**: Java and C# reject reads of possibly unassigned locals.
- **Exhaustiveness checking** of `match`/`switch` over enums (Rust, Swift, Kotlin `when`, TypeScript with `never`).
- **Borrow checking** (Rust): a dataflow analysis over the control-flow graph computing where borrows are live (non-lexical lifetimes) and rejecting conflicting accesses (Book 24, Chapter 4).
- **Nullness and taint analysis**: tracking whether values may be null, or derived from untrusted input reaching dangerous sinks (SQL, shell) — used by security scanners such as CodeQL and Semgrep.
- **Linters**: ESLint, Clippy, Ruff, staticcheck — rules over ASTs and types.

## What comes next

A checked AST can now be run. Chapter 4 covers interpreters: tree-walking interpreters, bytecode, stack and register virtual machines, CPython's VM as a real example, and how to make interpreters fast.

!!! summary "Chapter summary"
    - Semantic analysis checks meaning: names, scopes, types and other rules, producing errors and annotations for later phases.
    - Lexical scoping and symbol tables resolve names at compile time, enabling fast variable access; closures capture environments via chains, cells/upvalues or closure conversion.
    - Type systems differ by checking time, strictness, nominal vs structural equivalence, annotations and gradual typing.
    - Type checking computes expression types bottom-up and checks uses; flow-sensitive narrowing refines types per branch.
    - Hindley–Milner inference uses type variables, constraints and unification with an occurs check to infer generic types.
    - Many practical type systems are deliberately unsound; the same analysis machinery drives definite assignment, exhaustiveness, borrow checking, taint analysis and linters.

!!! exercise "Exercises"
    1. Implement the resolver for Tiny so it reports undefined variables and duplicate declarations with line numbers before execution.
    2. Add optional type annotations to Tiny (`let x: Int = 1; fn add(a: Int, b: Int) -> Int`) and implement the checker for statements and calls.
    3. Extend the unification code to infer types for Tiny functions without annotations and print each function's inferred type.
    4. Write three TypeScript snippets that type-check but fail at run time, each exploiting a different unsoundness.
    5. Use CodeQL or Semgrep to find a taint flow from an HTTP parameter to a SQL query in a sample vulnerable application.

!!! quiz "Quiz"
    1. What is the difference between lexical and dynamic scoping, and which do most languages use?
    2. Give an example where TypeScript's type system is unsound.
    3. What does Hindley-Milner inference do, and why is it rare in mainstream languages?
    4. Why is `null` called the "billion-dollar mistake", and how do modern languages handle absence instead?
    5. Name two static analyses besides type checking that tools run on ASTs.
