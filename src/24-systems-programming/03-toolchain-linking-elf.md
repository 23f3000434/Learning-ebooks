# The Toolchain: Compiling, Linking, ELF, ABIs and Libraries

## Where we are

Chapter 2 covered memory at run time. This chapter covers how a program is built and loaded: the four stages (preprocess, compile, assemble, link), object files and symbols, static and dynamic linking, the ELF format, ABIs and shared library versioning. It explains the program start-up you traced in Book 17, Chapter 1.

Ideas this chapter uses:

- **Symbol**: a named function or variable that one object file defines or needs.
- **Dynamic loader**: the program (`ld.so`) that maps shared libraries and resolves symbols at start-up (Book 17, Chapter 1).
- **ABI**: the binary-level contract (calling convention, data layout) between compiled code (Book 16, Chapter 2).

## The problem

`undefined reference to 'curl_easy_init'`. `error while loading shared libraries: libssl.so.3: cannot open shared object file`. A binary built on Ubuntu 24.04 fails on an older server with `GLIBC_2.38 not found`. A Python wheel crashes with a segfault because two copies of a library are loaded. These are toolchain problems, and every engineer who builds native code, containers or language extensions meets them.

## First principle: source files are compiled separately into object files with unresolved symbols; the linker (at build time) and the dynamic loader (at run time) connect those symbols to definitions

## The four stages

```bash
gcc -E hello.c -o hello.i      # 1. preprocess: expand #include, #define, #if → pure C
gcc -S hello.i -o hello.s      # 2. compile: C → assembly
gcc -c hello.s -o hello.o      # 3. assemble: assembly → object file (machine code + symbols + relocations)
gcc hello.o -o hello           # 4. link: objects + libraries → executable
```

### Preprocessing

The preprocessor does text substitution. `#include` pastes whole files: a C++ file including standard headers can grow to 100,000+ lines after preprocessing, which is why C/C++ builds are slow and why **precompiled headers**, **C++20 modules**, `ccache` (caching compiler outputs) and include hygiene matter. Macros have no types or scopes:

```c
#define SQUARE(x) x * x
SQUARE(a + 1)          // expands to a + 1 * a + 1 — wrong; write ((x) * (x)), or better, a static inline function
```

Include guards (`#ifndef FOO_H / #define FOO_H / #endif` or `#pragma once`) prevent double inclusion.

### Compilation and optimization

The compiler (GCC, Clang/LLVM, MSVC) parses, type-checks, converts to an intermediate representation, optimizes and emits machine code (Book 25 covers how). Optimization levels:

| Flag | Meaning |
|---|---|
| `-O0` | No optimization (debugging; every variable in memory) |
| `-O1`, `-O2` | Standard optimizations; `-O2` is the usual release level |
| `-O3` | More aggressive inlining and vectorization; sometimes faster, sometimes larger and slower |
| `-Os`, `-Oz` | Optimize for size |
| `-g` | Emit DWARF debug info (works with optimization; ship separately for production) |
| `-march=native` | Use all instructions of the build machine (binary may not run on older CPUs); `-march=x86-64-v3` targets AVX2-era CPUs portably |
| `-flto` | Link-time optimization: optimize across translation units |
| PGO (`-fprofile-generate`/`-fprofile-use`) | Profile-guided optimization: 5–20% speedups common (Chrome, Firefox, CPython, Go 1.21+ support PGO) |

## Object files and symbols

An object file contains sections (`.text`, `.data`, `.rodata`, `.bss`), a **symbol table** (names defined or needed) and **relocations** (places where addresses must be filled in later).

```text
$ nm main.o
                 U curl_easy_init        ← U: undefined, needed from elsewhere
0000000000000000 T main                  ← T: defined in text
                 U printf
0000000000000000 D version               ← D: initialized data
0000000000000004 b counter               ← b: local (static) bss
```

C++ **name mangling** encodes namespaces and parameter types into symbol names (`_ZN5shop5Order5totalEv` for `shop::Order::total()`), enabling overloading. `c++filt` or `nm -C` demangles. `extern "C"` disables mangling for functions callable from C and other languages.

## Static linking

The linker (`ld`, `gold`, LLVM `lld`, `mold`) combines object files, resolves each undefined symbol to exactly one definition, lays out sections and applies relocations.

**Static libraries** (`libfoo.a`) are archives of object files; the linker copies in only the objects needed to resolve undefined symbols, **scanning libraries in command-line order**:

```bash
gcc main.o -lfoo -lbar      # main needs foo; foo needs bar → works
gcc main.o -lbar -lfoo      # bar scanned before anything needed it → "undefined reference" to bar's symbols
```

Common link errors:

| Error | Cause |
|---|---|
| `undefined reference to 'x'` | Missing library or object, wrong library order, C/C++ name mangling mismatch (missing `extern "C"`), declared but never defined |
| `multiple definition of 'x'` | A non-`static` function or variable defined in a header included in several files (use `static inline`, or declare `extern` in the header and define once) |
| `relocation R_X86_64_32 ... recompile with -fPIC` | Linking non-position-independent code into a shared library |

**mold** and **lld** link large binaries several times faster than GNU ld — a big win for C++ and Rust build times.

!!! challenge "Checkpoint: inspect a binary"
    Build a small program that uses a function from your own static library and one from `libm`. Inspect it with `nm`, `readelf -d`, `ldd` and `objdump -d`. You are ready to continue if you can show which symbols were resolved at link time, which libraries are loaded at run time, and where `main` is.

## Dynamic linking

**Shared libraries** (`.so` on Linux, `.dylib` on macOS, `.dll` on Windows) are loaded at run time and shared between processes (one copy in physical memory via the page cache):

```bash
gcc -fPIC -shared -o libgreet.so greet.c          # position-independent code
gcc main.c -L. -lgreet -o main                     # link against it
LD_LIBRARY_PATH=. ./main                           # tell the loader where to find it (for testing)
```

At startup, the kernel loads the executable and the **dynamic loader** (`/lib64/ld-linux-x86-64.so.2`, named in the ELF `PT_INTERP` header), which:

1. Reads the `DT_NEEDED` entries (required libraries).
2. Searches `DT_RPATH`/`DT_RUNPATH` (embedded paths, e.g., `$ORIGIN/../lib`), `LD_LIBRARY_PATH`, the cache from `/etc/ld.so.conf` (`ldconfig`), then default directories.
3. Maps each library, applies relocations, runs initializers.
4. Resolves function calls lazily through the **PLT/GOT** (procedure linkage table / global offset table) — or eagerly with `-z now` (BIND_NOW, safer with full RELRO).

```text
$ ldd ./main
    linux-vdso.so.1 (0x00007ffc...)
    libgreet.so => ./libgreet.so (0x00007f...)
    libc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x00007f...)
    /lib64/ld-linux-x86-64.so.2 (0x00007f...)
```

(`ldd` may execute code from the binary; use `objdump -p` or `readelf -d` on untrusted binaries.)

`LD_PRELOAD=/path/libx.so` loads a library first so its symbols override others — how allocators are swapped (Chapter 2), and how some profilers and interposers work (also an attack vector).

### Versioning and compatibility

- **SONAME**: `libssl.so.3` — the major version in the name; incompatible changes bump it. Programs link against the SONAME, so `libssl.so.3.0.13` and `3.0.14` are interchangeable.
- **Symbol versioning** (glibc): each symbol carries a version (`memcpy@GLIBC_2.14`). A binary built against a newer glibc may require versions absent on older systems: `version 'GLIBC_2.38' not found`. Build on the **oldest** platform you support (manylinux images for Python wheels, old-distribution containers), or link statically with **musl** (Alpine), or use `zig cc` to target an older glibc.
- **Static vs dynamic trade-offs**:

| | Static | Dynamic |
|---|---|---|
| Deployment | Single file, no dependency issues (Go's default, Rust with musl) | Requires matching libraries on the target |
| Security updates | Rebuild and redeploy every binary | Update the shared library once |
| Memory | Each process has its own copy | Shared pages across processes |
| Startup | Slightly faster (no symbol resolution) | Loader work |
| Licensing | LGPL requires relinkability | Easier for LGPL |

## ELF in brief

**ELF** (Executable and Linkable Format) is used by Linux and most Unix-like systems (macOS uses Mach-O, Windows uses PE/COFF).

```text
$ readelf -h ./main | grep -E 'Type|Machine|Entry'
  Type:                              DYN (Position-Independent Executable file)
  Machine:                           Advanced Micro Devices X86-64
  Entry point address:               0x1060

$ readelf -lW ./main | grep LOAD
  LOAD  0x000000 0x0000000000000000 ... R   0x1000
  LOAD  0x001000 0x0000000000001000 ... R E 0x1000      ← code: readable + executable
  LOAD  0x002000 0x0000000000002000 ... R   0x1000      ← read-only data
  LOAD  0x002db8 0x0000000000003db8 ... RW  0x1000      ← data
```

- **Sections** (`.text`, `.data`, `.symtab`, `.debug_*`) are for linkers and debuggers; **segments** (program headers) tell the kernel what to map with which permissions.
- The entry point is `_start` (from the C runtime, `crt1.o`), which sets up and calls `main`.
- `strip` removes symbols and debug info (smaller binaries); keep separate debug files (`objcopy --only-keep-debug`, debuginfod servers) to symbolize production crashes and profiles.

Tools: `readelf`, `objdump -d` (disassemble), `nm`, `ldd`, `strings`, `file`, `size`, `patchelf` (change RPATH/interpreter), Bloaty (what makes a binary large).

## ABIs and calling conventions

The **ABI** (application binary interface) defines how compiled code interoperates: calling convention, register usage, struct layout and alignment, name mangling, exception handling, and system call conventions. On x86-64 Linux (System V ABI): the first six integer/pointer arguments go in `rdi, rsi, rdx, rcx, r8, r9`, floating-point arguments in `xmm0–7`, the return value in `rax`; `rbx, rbp, r12–r15` are callee-saved (Book 16, Chapter 2). Windows x64 uses a different convention (`rcx, rdx, r8, r9` + shadow space).

**C has a stable ABI; C++ and Rust do not** (across compiler versions and settings). That is why libraries exposed to other languages (and plugins) use a C interface, and why Python extensions, Node.js addons and JNI all bind through C functions (Chapter 5).

## Build systems

| Tool | Notes |
|---|---|
| Make | Rules with dependencies and timestamps; ubiquitous, easy to get wrong for large projects |
| **CMake** | Generates Make/Ninja/IDE projects; de facto standard for C/C++ libraries (`find_package`, targets with usage requirements) |
| **Ninja** | Fast low-level executor used by CMake, Meson, Chromium |
| Meson | Python-like language, Ninja backend (GNOME, systemd, Mesa) |
| **Bazel** / Buck2 | Hermetic, reproducible, remote caching and execution; monorepos at Google, Meta, Uber |
| Cargo | Rust's integrated package manager and build tool |
| Package managers | vcpkg, Conan (C/C++); system packages (`apt`, `brew`) |

Best practices: out-of-source builds, warnings as errors in CI, sanitizer and release configurations, `compile_commands.json` for editors and clang-tidy, caching (ccache/sccache), reproducible builds (fixed timestamps, `-ffile-prefix-map`), and pinned toolchain versions.

## What comes next

C gives full control and full responsibility. Rust gives the same control with a compiler that checks memory safety. Chapter 4 covers Rust's ownership, borrowing and lifetimes.

!!! summary "Chapter summary"
    - Building is preprocess → compile → assemble → link; headers paste text; caching and modules fight slow C/C++ builds.
    - Optimization flags, LTO and PGO change performance substantially; keep `-g` debug info separately for production.
    - Object files have symbols and relocations; C++ mangles names; `extern "C"` makes C-callable symbols.
    - Static linking resolves symbols from archives in command-line order; know the common link errors; mold and lld link fast.
    - Dynamic linking uses the loader, DT_NEEDED, RUNPATH, PLT/GOT and LD_PRELOAD; SONAMEs and glibc symbol versions govern compatibility — build on the oldest target or link statically with musl.
    - ELF sections vs segments; inspect binaries with readelf, objdump, nm and Bloaty.
    - C has a stable ABI, so it is the interoperability layer; choose a build system (CMake + Ninja, Bazel, Cargo) with caching and reproducibility.

!!! exercise "Exercises"
    1. Run the four stages by hand for a small program and inspect each output; count the lines of `hello.i`.
    2. Create a static and a shared library from the same source; link a program against each, and compare binary size and `ldd` output.
    3. Reproduce an "undefined reference" caused by library order, and a "multiple definition" caused by a function defined in a header; fix both.
    4. Build a binary on a new Linux distribution and run it in an older one's container; read the GLIBC error; rebuild against musl or with `zig cc` targeting an older glibc.
    5. Use `readelf -lW` and `objdump -d` to find `main` in a binary and match its instructions to the source in Compiler Explorer.

!!! quiz "Quiz"
    1. What does "undefined reference to `foo`" mean, and at which stage does it happen?
    2. Why do static binaries simplify deployment, and what do they cost?
    3. A program fails on a server with "GLIBC_2.34 not found". Why, and how do you avoid it?
    4. What is position-independent code, and why do shared libraries and ASLR need it?
    5. Why can changing a struct's field order in a shared library break programs without recompiling them?
