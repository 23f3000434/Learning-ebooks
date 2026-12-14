# Parsing: Grammars, Recursive Descent, Pratt Parsing and ASTs

## Where we are

Chapter 1 turned text into tokens. This chapter turns tokens into a tree: grammars, parse trees versus abstract syntax trees, recursive descent parsing, Pratt parsing for operator precedence, parser generators and error recovery. Parsers are everywhere: JSON, SQL (Book 21, Chapter 3), configuration formats and code tools.

Ideas this chapter uses:

- **Token**: a classified piece of source text with its position (Chapter 1).
- **Recursion**: functions that call themselves on smaller inputs (Book 20, Chapter 6).
- **Tree**: nodes with children, traversed recursively (Book 20, Chapter 4).

## The problem

`1 + 2 * 3` must mean `1 + (2 * 3)`; `a - b - c` must mean `(a - b) - c`; `if a { if b { } } else { }` must attach `else` to the right `if`. A parser turns the flat token list into a tree that encodes this structure. Parsers also produce most of the error messages programmers see, and their design decides whether an editor can keep giving completions while you are halfway through typing a line.

## First principle: a grammar defines which token sequences are valid programs and their structure; a parser recognizes that structure and builds a tree, with precedence and associativity decided by how rules nest

## Grammars

A **context-free grammar** has rules (productions) written in BNF or EBNF:

```text
program    → statement* EOF
statement  → "let" IDENT "=" expression ";"
           | "print" expression ";"
           | "if" expression block ( "else" ( if_stmt | block ) )?
           | "while" expression block
           | "fn" IDENT "(" params? ")" block
           | "return" expression ";"
           | IDENT "=" expression ";"
           | expression ";"
block      → "{" statement* "}"
expression → equality ( ("&&" | "||") equality )*
equality   → comparison ( ("==" | "!=") comparison )*
comparison → term ( ("<" | "<=" | ">" | ">=") term )*
term       → factor ( ("+" | "-") factor )*
factor     → unary ( ("*" | "/" | "%") unary )*
unary      → ("-" | "!") unary | call
call       → primary ( "(" arguments? ")" )*
primary    → NUMBER | "true" | "false" | IDENT | "(" expression ")"
```

Precedence is encoded by **nesting**: `term` is built from `factor`s, so `*` binds tighter than `+`. Associativity comes from the loop (`factor ( "+" factor )*` builds left-associative trees).

**Ambiguity** — two trees for one input — must be eliminated. The "dangling else" (`if a if b x else y`) is resolved by convention (else binds to the nearest if) or by requiring braces, as Tiny, Go, Rust and Swift do.

## Parse trees and abstract syntax trees

A **parse tree** (concrete syntax tree) mirrors the grammar, including every token and intermediate rule. An **AST** keeps only what matters for meaning:

```text
1 + 2 * 3 - 4
AST: Binary('-', Binary('+', Num(1), Binary('*', Num(2), Num(3))), Num(4))
```

Tiny's AST node types:

```python
from dataclasses import dataclass

@dataclass
class Num: value: int
@dataclass
class Bool: value: bool
@dataclass
class Var: name: str
@dataclass
class Unary: op: str; operand: object
@dataclass
class Binary: op: str; left: object; right: object
@dataclass
class Call: callee: object; args: list
@dataclass
class Let: name: str; value: object
@dataclass
class Assign: name: str; value: object
@dataclass
class Print: value: object
@dataclass
class If: cond: object; then: list; else_: list
@dataclass
class While: cond: object; body: list
@dataclass
class Return: value: object
@dataclass
class FnDecl: name: str; params: list; body: list
@dataclass
class ExprStmt: expr: object
```

Real ASTs also store source spans on every node (for errors, debuggers and source maps). Tools that must preserve formatting and comments (formatters like Prettier and rustfmt, refactoring tools, codemods) use **concrete syntax trees** or ASTs with attached trivia (comments, whitespace) — Roslyn (C#) and rust-analyzer's rowan trees are examples of "lossless" syntax trees.

## Recursive descent

A **recursive descent parser** has one function per grammar rule; each function consumes tokens and calls the functions for sub-rules. It is the most common technique in production compilers (GCC and Clang for C/C++, rustc, Go, TypeScript, V8, Swift) because it is fast, easy to debug, and produces good error messages.

```python
class Parser:
    def __init__(self, tokens):
        self.toks, self.i = tokens, 0

    def peek(self): return self.toks[self.i]
    def advance(self):
        t = self.toks[self.i]; self.i += 1; return t
    def expect(self, text):
        t = self.advance()
        if t.text != text:
            raise SyntaxError(f"{t.line}:{t.col}: expected {text!r}, found {t.text or t.kind!r}")
        return t

    def statement(self):
        t = self.peek()
        if t.kind == "LET":
            self.advance(); name = self.advance().text; self.expect("=")
            value = self.expression(0); self.expect(";")
            return Let(name, value)
        if t.kind == "WHILE":
            self.advance(); cond = self.expression(0)
            return While(cond, self.block())
        # ... if, print, return, fn, assignment, expression statements
```

Recursive descent is **predictive** when one token of lookahead decides which rule applies (an **LL(1)** grammar). Tiny needs two tokens in one place: `x = 1;` (assignment) vs `x(1);` (expression statement) — it peeks at the token after the identifier.

Left recursion (`expr → expr "+" term`) makes naive recursive descent loop forever; it is rewritten as iteration (`term ("+" term)*`).

!!! challenge "Checkpoint: parse expressions"
    Write a Pratt parser for arithmetic with `+ - * / ^`, unary minus and parentheses, producing an AST you can print in prefix form. You are ready to continue if `-2 ^ 2` and `2 ^ 3 ^ 2` parse with correct precedence and associativity (`^` right-associative), and `1 + * 2` reports a clear error.

## Pratt parsing (precedence climbing)

Writing one function per precedence level is verbose. **Pratt parsing** (Vaughan Pratt, 1973) handles all binary operators with one loop driven by a precedence table:

```python
PRECEDENCE = {"||": 1, "&&": 2, "==": 3, "!=": 3, "<": 4, "<=": 4, ">": 4, ">=": 4,
              "+": 5, "-": 5, "*": 6, "/": 6, "%": 6}

def expression(self, min_prec):
    left = self.prefix()                       # a number, variable, unary op, parenthesized expr, call
    while True:
        op = self.peek().text
        prec = PRECEDENCE.get(op)
        if prec is None or prec <= min_prec:   # operator binds less tightly than our caller: stop
            return left
        self.advance()
        right = self.expression(prec)          # parse operands that bind more tightly
        left = Binary(op, left, right)

def prefix(self):
    t = self.advance()
    if t.kind == "NUMBER": node = Num(int(t.text))
    elif t.kind in ("TRUE", "FALSE"): node = Bool(t.kind == "TRUE")
    elif t.kind == "IDENT": node = Var(t.text)
    elif t.text in ("-", "!"): return Unary(t.text, self.expression(7))   # unary binds tighter than binary
    elif t.text == "(":
        node = self.expression(0); self.expect(")")
    else:
        raise SyntaxError(f"{t.line}:{t.col}: unexpected {t.text or t.kind!r}")
    while self.peek().text == "(":             # postfix: function calls
        self.advance(); args = []
        while self.peek().text != ")":
            args.append(self.expression(0))
            if self.peek().text == ",": self.advance()
        self.expect(")")
        node = Call(node, args)
    return node
```

Trace for `1 + 2 * 3 - 4`:

```text
expression(0): left = 1
  sees '+' (5 > 0): right = expression(5)
      left = 2; sees '*' (6 > 5): right = expression(6) → 3; left = 2*3
      sees '-' (5 ≤ 5): return 2*3
  left = 1 + (2*3)
  sees '-' (5 > 0): right = expression(5) → 4; left = (1 + 2*3) - 4
  sees ';': return
```

Using `prec <= min_prec` to stop makes operators **left-associative**; for right-associative operators (exponentiation, assignment), recurse with `prec - 1`. Pratt parsers are used in rust-analyzer, V8-style JavaScript parsers, Clang's expression parser (precedence climbing), and countless DSLs.

## Parser generators

Tools generate parsers from grammars:

| Family | Tools | Notes |
|---|---|---|
| **LR / LALR** (bottom-up, shift-reduce) | yacc, Bison, Lemon (SQLite's parser), tree-sitter (GLR variant) | Handle left recursion and large grammars; conflicts ("shift/reduce") must be resolved; error messages are harder |
| **LL(*)** / ALL(*) | ANTLR | Top-down; many target languages; widely used for DSLs and SQL dialects |
| **PEG** | pest, PEG.js/Peggy, CPython's parser (since 3.9) | Ordered choice, unlimited lookahead with memoization (packrat) |
| Parser combinators | nom, chumsky (Rust), parsec (Haskell), parsy (Python) | Parsers built as functions composed in code |

CPython switched from an LL(1) parser to a **PEG** parser in 3.9 (PEP 617) to allow grammar features (like parenthesized context managers) that LL(1) could not express. PostgreSQL uses Bison; SQLite uses Lemon.

## Error handling and recovery

A good parser reports errors precisely and keeps going:

```text
error: expected ';', found 'print'
  --> main.tiny:7:5
   |
 6 | let total = price * qty
   |                        - help: add ';' here
 7 | print total;
   | ^^^^^
```

Techniques:

- **Panic-mode recovery**: on error, skip tokens until a synchronization point (`;`, `}`, a statement keyword), record the error, resume — so one mistake does not produce a hundred errors.
- **Error productions**: anticipate common mistakes (missing semicolons, `=` vs `==`) with specific messages.
- **Error nodes in the tree**: IDE-oriented parsers (rust-analyzer, Roslyn, TypeScript, tree-sitter) always produce a tree, inserting "missing" or "error" nodes, so completion and navigation work while code is incomplete.

Rust's and Elm's compilers set the modern standard for error messages: they show the source, point to the exact span, explain the problem, and suggest a fix.

## Incremental parsing

Editors reparse on every keystroke. Incremental parsers reuse unchanged subtrees: **tree-sitter** (used by GitHub code navigation, Neovim, Zed, Helix) reparses only the edited region in microseconds to milliseconds, and its GLR algorithm tolerates errors. Roslyn and rust-analyzer use red-green trees (immutable "green" nodes shared between versions, with "red" wrappers that know their parents and positions).

## What comes next

A tree that parses may still be meaningless: undefined variables, adding a string to a function. Chapter 3 covers semantic analysis: scopes, name resolution, type checking and type inference.

!!! summary "Chapter summary"
    - Context-free grammars define syntax; precedence comes from rule nesting and associativity from loops or recursion direction; ambiguity must be removed.
    - ASTs keep meaning and source spans; lossless trees keep formatting for tools.
    - Recursive descent (one function per rule, LL(1) lookahead, left recursion rewritten as loops) powers most production compilers.
    - Pratt parsing handles operator precedence and associativity with one loop and a table.
    - Parser generators (LALR, ANTLR, PEG, combinators) suit DSLs and large grammars; CPython moved to PEG.
    - Good parsers recover from errors, produce trees with error nodes, give precise messages, and parse incrementally for editors.

!!! exercise "Exercises"
    1. Add right-associative exponentiation `**` to the Pratt parser so `2 ** 3 ** 2` parses as `2 ** (3 ** 2)`.
    2. Add panic-mode error recovery so a file with three syntax errors reports all three.
    3. Write a pretty-printer that turns a Tiny AST back into source with minimal parentheses (use precedence to decide).
    4. Write the same expression grammar in a parser generator (Lark, ANTLR, or pest) and compare error messages with your hand-written parser.
    5. Explore a tree-sitter grammar (e.g., tree-sitter-javascript) in the tree-sitter playground and observe how incomplete code is parsed.

!!! quiz "Quiz"
    1. What is the difference between a parse tree and an abstract syntax tree?
    2. Why does a naive recursive-descent parser loop forever on the grammar rule `expr → expr "+" term`, and how is it fixed?
    3. How does a Pratt parser handle precedence with "binding powers"?
    4. What is the "dangling else" ambiguity, and how do most languages resolve it?
    5. Why do many production compilers use hand-written parsers instead of parser generators?
