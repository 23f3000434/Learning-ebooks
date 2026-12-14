# How Languages Are Implemented, and Lexical Analysis

## Where we are

Book 24 used compilers and linkers as tools. This book opens them up: how source text becomes something a machine runs. Every engineer meets these ideas daily: parsing JSON and config files, regular expressions, linters, bundlers, TypeScript's type checker, the JVM's JIT and garbage collectors. Book 16, Chapter 2 showed the machine code a compiler produces. This book builds a small language, Tiny, step by step, starting with the first stage: splitting text into tokens.

How this book is built:

- Chapter 1: how languages are implemented, and lexical analysis.
- Chapter 2: parsing (grammars, recursive descent, Pratt parsing, ASTs).
- Chapter 3: semantic analysis (scopes, type checking, type inference).
- Chapter 4: interpreters and bytecode virtual machines.
- Chapter 5: intermediate representations, SSA and optimisation.
- Chapter 6: code generation, register allocation and JIT compilation.
- Chapter 7: garbage collection, and tools built on compilers.

Ideas this chapter uses:

- **Regular expression**: a pattern for matching text (Book 18, Chapter 2).
- **Finite state machine**: a model that reads input one symbol at a time and moves between a fixed set of states.
- **Machine code and assembly**: the instructions the CPU runs (Book 16, Chapter 2).

## The problem

Every day you use compilers and interpreters — TypeScript's `tsc`, Babel and SWC, the JVM's JIT, V8, CPython, `rustc`, Go, SQL query planners, regex engines, template engines, configuration languages, linters and formatters. When code is slow, an error message is confusing, a build takes 20 minutes, or you need a domain-specific language, knowing how language implementations work turns guesswork into engineering. This book builds a small language, **Tiny**, step by step, and connects each step to production compilers.

## First principle: a language implementation is a pipeline of transformations, each turning one representation of the program into a more structured or lower-level one

```text
source text
  │ lexer (scanner)            characters → tokens
  ▼
tokens
  │ parser                     tokens → syntax tree (AST)
  ▼
AST
  │ semantic analysis          name resolution, type checking → annotated AST / errors
  ▼
checked AST
  ├─► tree-walking interpreter   execute the AST directly
  ├─► bytecode compiler → VM     compact instructions for a virtual machine (CPython, Lua, JVM, V8 Ignition)
  └─► IR (SSA) → optimizer → code generator → machine code (GCC, Clang/LLVM, rustc, Go)
                                    └─► JIT: do this at run time for hot code (HotSpot, V8 TurboFan, PyPy)
```

The **front end** (lexing, parsing, semantic analysis) is language-specific; the **middle end** (IR optimizations) and **back end** (code generation) can be shared — LLVM serves C, C++, Rust, Swift, Zig, Julia and more.

## Compilers versus interpreters

The distinction is about **when** translation happens and **what** executes:

| Implementation | What runs | Examples |
|---|---|---|
| Ahead-of-time (AOT) compiler | Native machine code produced before running | C/C++ (GCC, Clang), Rust, Go, Swift, GraalVM Native Image |
| Bytecode VM (interpreter) | A loop executing compact virtual instructions | CPython, Ruby YARV, Lua, Erlang BEAM |
| JIT compiler | Bytecode interpreted first, hot code compiled to machine code at run time | JVM HotSpot, V8, .NET RyuJIT, PyPy, LuaJIT |
| Tree-walking interpreter | The AST itself | Early Ruby (MRI 1.8), many DSLs, template engines |
| Transpiler (source-to-source) | Another high-level language | TypeScript → JavaScript, Babel, Sass → CSS |

Many languages have several: Python has CPython (bytecode VM, plus an experimental JIT since 3.13), PyPy (tracing JIT), and Cython/mypyc (compile to C extensions).

## The Tiny language

```text
fn fib(n) {
    if n < 2 { return n; }
    return fib(n - 1) + fib(n - 2);
}

fn make_counter() {
    let count = 0;
    fn next() { count = count + 1; return count; }
    return next;                       // closures capture their environment
}

let c = make_counter();
c(); c();
print c();                             // 3
print fib(20);                         // 6765
print 1 + 2 * 3 - 4 / 2;               // 5
```

Integers, booleans, variables, arithmetic and comparison operators with precedence, `if`/`else`, `while`, functions, recursion and closures. The complete implementation in Python is about 300 lines; this book shows the important parts.

!!! challenge "Checkpoint: write a lexer"
    Write a lexer for Tiny (or a calculator language) that produces tokens for numbers, identifiers, keywords, operators (including two-character ones like `==` and `<=`) and strings with escapes, with line and column positions. You are ready to continue if `x <= 10 == "a\"b"` produces the right tokens and an unterminated string gives an error with its position.

## Lexical analysis

The **lexer** converts characters into **tokens**: the smallest meaningful units (keywords, identifiers, numbers, operators, punctuation), discarding whitespace and comments and recording **positions** for error messages.

```text
"let x = 42 + y;"
→ LET 'let' (1:1)   IDENT 'x' (1:5)   OP '=' (1:7)   NUMBER '42' (1:9)   OP '+' (1:12)   IDENT 'y' (1:14)   OP ';' (1:15)   EOF
```

### A regex-driven lexer

```python
import re
from dataclasses import dataclass

TOKEN_SPEC = [
    ("NUMBER",   r"\d+"),
    ("IDENT",    r"[A-Za-z_][A-Za-z0-9_]*"),
    ("OP",       r"==|!=|<=|>=|&&|\|\||[+\-*/%<>=!(){},;]"),   # longer operators first
    ("NEWLINE",  r"\n"),
    ("SKIP",     r"[ \t\r]+|//[^\n]*"),                       # whitespace and line comments
    ("MISMATCH", r"."),
]
KEYWORDS = {"let", "fn", "if", "else", "while", "return", "print", "true", "false"}
MASTER = re.compile("|".join(f"(?P<{name}>{pattern})" for name, pattern in TOKEN_SPEC))

@dataclass
class Token:
    kind: str
    text: str
    line: int
    col: int

def lex(src):
    line, line_start, out = 1, 0, []
    for m in MASTER.finditer(src):
        kind, text, col = m.lastgroup, m.group(), m.start() - line_start + 1
        if kind == "NEWLINE":
            line, line_start = line + 1, m.end()
            continue
        if kind == "SKIP":
            continue
        if kind == "MISMATCH":
            raise SyntaxError(f"{line}:{col}: unexpected character {text!r}")
        if kind == "IDENT" and text in KEYWORDS:
            kind = text.upper()                   # keywords are identifiers with reserved spellings
        out.append(Token(kind, text, line, col))
    out.append(Token("EOF", "", line, 1))
    return out
```

Design points that apply to real lexers:

- **Maximal munch**: at each position, take the longest token that matches (`>=` not `>` then `=`; `iffy` is an identifier, not `if` + `fy`). Ordering alternatives longest-first implements it for operators; identifiers are matched whole and then checked against the keyword set.
- **Positions** (line, column, byte offset) travel with every token into the AST so errors can point at the source.
- **Context-sensitive tokens** complicate lexing: JavaScript's `/` may start a regex literal or be division depending on the previous token; Python's indentation produces INDENT/DEDENT tokens from a stack of indentation levels; C++'s `>>` closes two templates; string interpolation (`` `Hello ${name}` ``) requires the lexer to switch modes.

### How production lexers are built

Regular expressions describe tokens; lexer generators (lex, flex, re2c, logos in Rust) compile the combined patterns into a **deterministic finite automaton** (DFA) — a table-driven state machine that examines each character once. Most production compilers (GCC, Clang, rustc, Go, V8, TypeScript) use **hand-written lexers**: a loop with a `switch` on the current character, which is fast, flexible for context-sensitive cases, and gives better error messages.

```c
/* the core shape of a hand-written lexer */
switch (c = *p++) {
case ' ': case '\t': case '\r': continue;
case '\n': line++; continue;
case '0' ... '9': return lex_number(p - 1);
case 'a' ... 'z': case 'A' ... 'Z': case '_': return lex_identifier_or_keyword(p - 1);
case '=': return *p == '=' ? (p++, TOK_EQ_EQ) : TOK_ASSIGN;
case '"': return lex_string(p);
default: return error_token("unexpected character");
}
```

Performance matters for tools that process huge codebases: simdjson parses JSON at gigabytes per second by classifying characters with SIMD instructions; fast lexers avoid allocating a string per token (tokens are offsets into the source) and intern identifiers (each distinct name stored once, compared by pointer).

### Error recovery

A lexer should not stop at the first bad character in an IDE: it emits an error token and continues, so the parser and editor can keep working on the rest of the file.

## Where you meet lexing in daily work

- **Syntax highlighting** in editors uses lexers (TextMate grammars) or incremental parsers (tree-sitter — Chapter 7).
- **SQL injection** is a lexing problem: string concatenation lets user input become tokens of the query language; parameterized queries keep data out of the token stream (Book 09).
- **Log and config parsing**, CSV with quoted fields, and template engines all start with a small lexer.
- Regex engines are themselves compilers from a pattern language to automata (or to backtracking programs — Book 20, Chapter 6, on catastrophic backtracking).

## What comes next

Tokens are a flat list; programs have nested structure. Chapter 2 covers parsing: grammars, building abstract syntax trees with recursive descent and Pratt parsing, and error recovery.

!!! summary "Chapter summary"
    - Language implementations are pipelines: lex → parse → analyse → interpret, compile to bytecode, or compile through IR to machine code (AOT or JIT).
    - Front ends are language-specific; LLVM-style middle and back ends are shared.
    - Lexers turn characters into position-tagged tokens using maximal munch, keyword tables and special handling for context-sensitive tokens.
    - Generators compile token regexes into DFAs; production compilers mostly hand-write lexers for speed, flexibility and error messages.
    - Lexing concepts appear in editors, injection vulnerabilities, config parsing and regex engines.

!!! exercise "Exercises"
    1. Extend the Tiny lexer with string literals supporting `\n` and `\"` escapes, reporting unterminated strings with their starting position.
    2. Add block comments `/* ... */` (with an error for unterminated comments) and test line counting inside them.
    3. Rewrite the lexer as a hand-written character loop without regular expressions and compare speed on a 10 MB input.
    4. Look at Python's `tokenize` module output for a file with nested indentation; explain how INDENT and DEDENT tokens are produced.
    5. Find the lexer in an open-source compiler you use (e.g., TypeScript's `scanner.ts`, Go's `scanner.go`) and identify how it handles numbers and keywords.

!!! quiz "Quiz"
    1. What is the difference between a compiler, an interpreter and a JIT compiler?
    2. Why does a lexer use "maximal munch", and give an example where it matters?
    3. Why can regular expressions not match balanced parentheses?
    4. Why can a badly written regex such as `(a+)+$` take seconds on a short input, and what is this attack called?
    5. Where do you meet lexing in daily work outside compilers?
