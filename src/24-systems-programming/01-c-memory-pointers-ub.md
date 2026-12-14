# C: Memory, Pointers, Structs and Undefined Behaviour

## Where we are

Book 23 covered concurrency in many languages, most of which manage memory for you. Systems programming is writing software where you control memory and talk to the OS directly: databases, runtimes, network servers and tools. Books 16 and 17 explained the machine and the kernel; this book uses them from C and Rust. C shows exactly what the machine does and how memory bugs happen; Rust shows how a compiler can prevent most of those bugs. It starts with C's view of memory.

How this book is built:

- Chapter 1: C memory, pointers, structs and undefined behaviour.
- Chapter 2: manual memory management, allocators and memory-safety bugs.
- Chapter 3: the toolchain (compiling, linking, ELF, ABIs, libraries).
- Chapter 4: Rust ownership, borrowing and lifetimes.
- Chapter 5: Rust traits, generics, errors, unsafe and FFI.
- Chapter 6: building a key-value server from system calls to production.

Ideas this chapter uses:

- **Address and byte layout**: memory is an array of bytes; types are interpretations (Book 16, Chapter 1).
- **Stack and heap**: function-call frames versus dynamically allocated memory (Book 17, Chapter 4).
- **Alignment and padding**: fields placed at addresses that are multiples of their size (Book 16, Chapter 1).

## The problem

The Linux kernel, CPython, PostgreSQL, Redis, nginx, SQLite, OpenSSL, Git, embedded firmware and most language runtimes are written in C. Reading and modifying such code, understanding crash dumps, writing native extensions, and reasoning about performance all require C's model of memory. C gives direct control — and makes a whole class of bugs possible that higher-level languages prevent.

## First principle: in C, every object is a sequence of bytes at an address, and the language trusts you completely about what those bytes mean and whether you may touch them

## A process's memory, as C sees it

```text
high addresses
┌──────────────────────┐
│ stack                │  local variables, return addresses; grows down; ~8 MB limit (ulimit -s)
│        ↓             │
│                      │
│        ↑             │
│ heap                 │  malloc/free; grows up (brk) and mmap regions
├──────────────────────┤
│ .bss                 │  zero-initialized globals and statics
│ .data                │  initialized globals and statics
│ .rodata              │  string literals, const data (read-only)
│ .text                │  machine code (read-only, executable)
└──────────────────────┘
low addresses
```

```c
#include <stdio.h>
#include <stdlib.h>

int counter = 7;                // .data
static int zeroed;              // .bss
const char *msg = "hello";      // pointer in .data → bytes in .rodata

int main(void) {
    int local = 42;             // stack
    int *heap = malloc(sizeof *heap);   // heap
    printf("text  %p\ndata  %p\nbss   %p\nrodata %p\nheap  %p\nstack %p\n",
           (void *)main, (void *)&counter, (void *)&zeroed, (void *)msg, (void *)heap, (void *)&local);
    free(heap);
}
```

```text
text   0x5603a1a00189
data   0x5603a1a03010
bss    0x5603a1a03018
rodata 0x5603a1a01004
heap   0x5603a2e7a2a0
stack  0x7ffd4c1b6e4c
```

(Addresses vary each run because of ASLR — address space layout randomization, a security defence.)

## Types and sizes

C's integer sizes are platform-dependent; on 64-bit Linux and macOS (LP64): `char` 1, `short` 2, `int` 4, `long` 8, `long long` 8, pointers 8 bytes. On 64-bit Windows (LLP64), `long` is **4** bytes — a common portability bug. Use `<stdint.h>` fixed-width types (`int32_t`, `uint64_t`) and `size_t` for sizes and indexes.

Integer pitfalls (Book 16, Chapter 1 covers representation):

```c
unsigned int a = 3, b = 5;
printf("%u\n", a - b);           // 4294967294: unsigned wrap-around
for (size_t i = n - 1; i >= 0; i--) { }   // infinite loop: size_t is never negative

int x = INT_MAX;
x + 1;                           // signed overflow: UNDEFINED BEHAVIOUR (not guaranteed to wrap)

if (len - 1 < sizeof buf) ...    // if len == 0 (size_t), len - 1 is huge → check passes the wrong way
```

## Pointers

A pointer holds an address plus a static type describing what is there:

```c
int values[4] = {10, 20, 30, 40};
int *p = values;            // array decays to a pointer to its first element
printf("%d\n", *(p + 2));   // 30: pointer arithmetic scales by sizeof(int)
printf("%d\n", p[2]);       // identical: p[i] is defined as *(p + i)
printf("%zu %zu\n", sizeof values, sizeof p);   // 16 8 — arrays are not pointers
```

Functions receive arrays as pointers, losing their length — which is why C APIs pass lengths separately (`memcpy(dst, src, n)`) and why so many buffer overflows exist.

```c
void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }   // pass by pointer to modify

struct node { int value; struct node *next; };               // self-referential structures

int (*cmp)(const void *, const void *) = compare_ints;        // function pointer
qsort(values, 4, sizeof values[0], cmp);
```

`const` placement: `const char *p` (pointer to constant chars — can't modify the chars), `char *const p` (constant pointer — can't repoint), `const char *const p` (both).

### Strings

A C string is a `char` array terminated by a zero byte. `strlen` walks until the zero — O(n) and dangerous if the zero is missing. `strcpy`, `strcat`, `sprintf` and `gets` write without bounds checks and are the source of countless vulnerabilities; use `snprintf` (check its return value for truncation), `strlcpy` where available, or length-carrying string types (many codebases define their own, like Redis's `sds` or Git's `strbuf`).

## Structs, alignment and padding

```c
#include <stddef.h>
struct order {
    char     status;      // offset 0, size 1
                          // 7 bytes padding
    uint64_t id;          // offset 8
    uint16_t qty;         // offset 16
                          // 2 bytes padding
    uint32_t price;       // offset 20
};                        // sizeof = 24

printf("%zu %zu %zu\n", offsetof(struct order, id), offsetof(struct order, price), sizeof(struct order));
// 8 20 24
```

Each field is aligned to its size (up to the platform maximum); the struct's size is rounded up to its largest alignment so arrays of it stay aligned. Ordering fields from largest to smallest minimizes padding (Book 21, Chapter 1 showed the same effect in PostgreSQL rows). `pahole` (from dwarves) prints layouts with holes for real binaries. Never `fwrite` structs to files or networks expecting another compiler, platform or version to read them: padding, alignment and endianness differ — serialize field by field.

**Unions** overlay members at the same address (tagged unions implement sum types in C: `struct value { enum kind k; union { int64_t i; double d; char *s; } u; }`). **Bit fields** pack flags but have implementation-defined layout.

!!! challenge "Checkpoint: pointers by hand"
    Write a C program that prints the address and size of a local `int`, an `int` array element, a struct and its fields (using `offsetof`), and walks an array with pointer arithmetic. You are ready to continue if you can predict every printed offset and size before running, and explain why `p + 1` advances by `sizeof(*p)` bytes.

## Undefined behaviour

The C standard leaves many operations **undefined**: the program has no meaning, and compilers may assume they never happen. Common sources:

| Undefined behaviour | Example |
|---|---|
| Out-of-bounds access | `int a[4]; a[4] = 1;` |
| Use after free, double free | `free(p); *p = 1;` |
| Null pointer dereference | `*(int *)NULL` |
| Signed integer overflow | `INT_MAX + 1` |
| Uninitialized reads | `int x; if (x) ...` |
| Data races | Chapter 1 of Book 23 |
| Violating strict aliasing | Accessing a `float` through an `int *` |
| Shifting by ≥ width | `1u << 32` on 32-bit unsigned |
| Modifying a string literal | `char *s = "abc"; s[0] = 'x';` |

Because compilers optimize assuming UB never happens, UB can delete code:

```c
int check(int x) {
    if (x + 100 < x)            // intended overflow check
        return -1;              // compiler: signed overflow is UB, so x + 100 < x is always false → removed
    return x + 100;
}
```

```c
void process(struct req *r) {
    int len = r->len;           // dereference first...
    if (r == NULL) return;      // ...so the compiler concludes r != NULL and deletes this check
    ...
}
```

A real case: in 2009, a Linux kernel TUN driver bug (CVE-2009-1897) had exactly this shape — a pointer dereferenced before its NULL check; GCC removed the check, turning a crash into an exploitable vulnerability. The kernel now builds with `-fno-delete-null-pointer-checks` (and `-fno-strict-aliasing`, `-fwrapv`-like options) to reduce such surprises.

Defences:

- Compile with warnings: `-Wall -Wextra -Wpedantic -Wconversion -Wshadow` and treat warnings as errors in CI.
- **Sanitizers** in tests: `-fsanitize=address,undefined` (Chapter 2).
- Static analysis: clang-tidy, Clang Static Analyzer, Coverity, CodeQL, cppcheck.
- Check arithmetic explicitly: `__builtin_add_overflow(a, b, &result)` (GCC/Clang), `ckd_add` in C23.
- Use `memcpy` for type punning (compilers optimize it to a register move).

## Error handling in C

C has no exceptions. Conventions: return codes (`-1` and `errno`, or negative error numbers in the kernel), output parameters, and the `goto cleanup` pattern that releases resources on every path:

```c
int copy_file(const char *src, const char *dst) {
    int ret = -1;
    FILE *in = NULL, *out = NULL;
    char *buf = NULL;

    if (!(in = fopen(src, "rb"))) goto cleanup;
    if (!(out = fopen(dst, "wb"))) goto cleanup;
    if (!(buf = malloc(1 << 16))) goto cleanup;

    size_t n;
    while ((n = fread(buf, 1, 1 << 16, in)) > 0)
        if (fwrite(buf, 1, n, out) != n) goto cleanup;
    if (ferror(in)) goto cleanup;
    ret = 0;

cleanup:
    free(buf);
    if (out && fclose(out) != 0) ret = -1;     // fclose can fail (buffered write errors)
    if (in) fclose(in);
    return ret;
}
```

Every unchecked return value is a potential bug: `malloc` returning NULL, short `write`s, `close` failing on NFS. Compilers can warn with `__attribute__((warn_unused_result))`.

## Why C is still used, and its replacements

C remains the lingua franca: every language's FFI speaks the C ABI (Chapter 3), operating system interfaces are C, and C compilers exist for every processor. But memory-safety bugs dominate security vulnerabilities in C and C++ codebases: Microsoft and Google (Chromium) have each reported that about **70%** of their serious security bugs are memory-safety issues. Government agencies (CISA, NSA, 2023–2024) now recommend memory-safe languages for new code. Android's share of memory-safety vulnerabilities fell from 76% in 2019 to 24% in 2024 as new code shifted to Rust and Kotlin. The rest of this book covers how to write C safely enough, and how Rust removes these bug classes at compile time.

## What comes next

C lets you allocate and free memory yourself, which is where its most serious bugs come from. Chapter 2 covers manual memory management, how allocators work, and the tools that find memory-safety bugs.

!!! summary "Chapter summary"
    - A C process has text, rodata, data, bss, heap and stack regions; ASLR randomizes their addresses.
    - Integer sizes vary by platform (LP64 vs LLP64); use fixed-width types; unsigned wrap and signed overflow (UB) cause real bugs.
    - Pointers carry addresses and types; arrays decay to pointers and lose lengths; C strings rely on terminators and unsafe functions cause overflows.
    - Structs have alignment padding; order fields by size; never serialize raw structs.
    - Undefined behaviour lets compilers delete checks; use warnings, sanitizers, static analysis and checked arithmetic.
    - C error handling uses return codes and goto-cleanup; check every result.
    - Memory-safety bugs cause ~70% of serious vulnerabilities in large C/C++ codebases, driving adoption of memory-safe languages.

!!! exercise "Exercises"
    1. Run the memory-layout program several times with and without ASLR (`setarch -R ./a.out` on Linux) and compare addresses.
    2. Reorder the fields of `struct order` to minimize size, verify with `offsetof` and `pahole`.
    3. Compile the `check(x)` overflow function at `-O0` and `-O2` and compare the assembly in Compiler Explorer (godbolt.org); rewrite it with `__builtin_add_overflow`.
    4. Write a function that safely concatenates two strings into a fixed buffer with `snprintf`, detecting truncation.
    5. Find a `goto cleanup` pattern in a real C project (e.g., Git, Redis, the Linux kernel) and explain how it handles each failure path.

!!! quiz "Quiz"
    1. What is wrong with returning a pointer to a local array from a C function?
    2. Why might a compiler delete an overflow check like `if (x + 1 < x)` for a signed `int`?
    3. What is the difference between `char *s = "hi";` and `char s[] = "hi";`?
    4. Why is reading an uninitialised local variable dangerous, not merely "random"?
    5. What does `strict aliasing` let the compiler assume, and how can it break code?
