# Instruction Sets and Reading Assembly

## Where we are

Chapter 1 showed how data is stored. This chapter shows how code is stored and run: the instruction set architecture (x86-64 and ARM64), registers, reading compiler output, the stack and calling conventions, control flow, system calls and how source becomes a running program. You do not need to write assembly, but reading it lets you answer "what does the machine actually do?".

Ideas this chapter uses:

- **Compiler**: a program that translates source code into machine instructions (Book 25 covers how).
- **Register**: a small, very fast storage location inside the CPU, such as `rax` on x86-64.
- **Stack**: a memory region that grows and shrinks with function calls, holding return addresses and local variables (Book 00, Chapter 3).

## The problem

Every program you write — Java, Python, JavaScript, Go — ends up as machine instructions executed by the CPU. Engineers who can read those instructions can answer questions that are otherwise guesswork:

- Did the compiler vectorize this loop, or not?
- Why is this "simple" function slow — is it calling something unexpected?
- What does this crash address in a core dump mean?
- Is this atomic operation really one instruction?
- Did the JIT inline my method?

You do not need to write assembly. You need to **read** it well enough to check what the machine actually does.

## First principle: the ISA is the contract between software and hardware

An **Instruction Set Architecture (ISA)** defines what a CPU promises to software:

- The **registers** (small, very fast storage inside the CPU).
- The **instructions** (add, load, store, compare, branch, call...) and their exact behavior.
- How memory is **addressed**.
- The **memory ordering** rules between cores (Chapter 5).
- How privileged operations work (system calls, interrupts, page tables — Book 17).

The ISA is separate from the **microarchitecture** — how a particular chip implements it. Intel Core and AMD Zen are very different designs that both run the same x86-64 programs. Apple M-series, AWS Graviton and Qualcomm chips are different designs that all run ARM64 (AArch64) programs.

| ISA | Style | Where |
|---|---|---|
| **x86-64** (AMD64) | CISC: variable-length instructions (1–15 bytes), many addressing modes, instructions can operate on memory directly | Most servers, PCs |
| **ARM64** (AArch64) | RISC: fixed 4-byte instructions, load/store architecture (only loads and stores touch memory), 31 general registers | Phones, Apple Macs, AWS Graviton, many cloud servers |
| **RISC-V** | Open, modular RISC | Embedded, research, growing in industry |

Inside, modern x86 CPUs translate complex instructions into simpler internal **micro-operations (µops)**, so the CISC/RISC distinction is mostly about the encoding today.

## Registers

### x86-64

| 64-bit | 32-bit | Conventional use (System V ABI, Linux/macOS) |
|---|---|---|
| `rax` | `eax` | Return value |
| `rdi`, `rsi`, `rdx`, `rcx`, `r8`, `r9` | `edi`... | First six integer/pointer arguments, in order |
| `rsp` | | Stack pointer |
| `rbp` | | Frame pointer (optional) |
| `rbx`, `r12`–`r15` | | Callee-saved: a function must restore them before returning |
| `r10`, `r11` | | Scratch (caller-saved) |
| `rip` | | Instruction pointer (address of next instruction) |
| `xmm0`–`xmm15` (`ymm`, `zmm` wider) | | Floating-point arguments/returns and SIMD (Chapter 6) |
| `rflags` | | Condition flags: zero (ZF), sign (SF), carry (CF), overflow (OF) |

Writing to a 32-bit register (`eax`) **zeroes the upper 32 bits** of the 64-bit register — compilers use this constantly, so you will see `mov eax, 0` or `xor eax, eax` to clear `rax`.

Windows uses a different calling convention (arguments in `rcx`, `rdx`, `r8`, `r9`, plus 32 bytes of "shadow space" on the stack). Calling conventions are part of the **ABI (Application Binary Interface)** — the rules that let separately compiled code call each other.

### ARM64

| Register | Use |
|---|---|
| `x0`–`x7` | Arguments and return values (`x0` returns) |
| `x8` | Indirect result location; system call number on Linux |
| `x9`–`x15` | Scratch |
| `x19`–`x28` | Callee-saved |
| `x29` (fp), `x30` (lr) | Frame pointer, **link register** (return address) |
| `sp` | Stack pointer |
| `xzr` | Always zero |
| `w0`–`w30` | Lower 32 bits of `x0`–`x30` |
| `v0`–`v31` | Floating point and SIMD (NEON) |

ARM's `bl` (branch with link) puts the return address in `x30` instead of pushing it on the stack; `ret` jumps to `x30`.

## Reading your first assembly

Compile C to assembly with `-S`, or use **Compiler Explorer** (godbolt.org), which shows source and assembly side by side for dozens of compilers and languages.

```c
long sum(const long *a, long n) {
    long s = 0;
    for (long i = 0; i < n; i++)
        s += a[i];
    return s;
}
```

`gcc -O1 -S -masm=intel sum.c` (Intel syntax: destination first) produces:

```text
sum:
        test    rsi, rsi            ; n <= 0 ?  (AND n with itself, sets flags)
        jle     .L4                 ; if so, jump to return 0
        mov     rax, rdi            ; rax = pointer to current element
        lea     rdx, [rdi+rsi*8]    ; rdx = a + n*8 = end pointer
        mov     ecx, 0              ; s = 0  (writing ecx zeroes all of rcx)
.L3:
        add     rcx, QWORD PTR [rax]; s += *p   (load from memory and add)
        add     rax, 8              ; p++  (8 bytes per long)
        cmp     rax, rdx            ; p == end ?
        jne     .L3                 ; if not, loop
.L1:
        mov     rax, rcx            ; return value in rax
        ret
.L4:
        mov     ecx, 0
        jmp     .L1
```

What to notice:

- The compiler turned `a[i]` with an index into a **moving pointer** (`rax += 8`) — a standard optimization (strength reduction).
- `lea` ("load effective address") computes an address **without** touching memory; compilers use it for arithmetic like `rdi + rsi*8`.
- The loop is 4 instructions. At `-O2`/`-O3` GCC will unroll it and use SIMD registers to add 2 or 4 values per instruction (Chapter 6).
- Comparisons set flags (`cmp`, `test`); conditional jumps (`jne`, `jle`) read them.

AT&T syntax (GCC's default, used in Linux tools like `objdump` and `gdb` by default) reverses operand order and adds sizes and `%`/`$` sigils: `addq (%rax), %rcx` means the same as Intel `add rcx, QWORD PTR [rax]`. Pass `-M intel` to `objdump` or `set disassembly-flavor intel` in gdb if you prefer Intel syntax.

### Addressing modes

x86 memory operands have the form `[base + index*scale + displacement]`, with scale 1, 2, 4 or 8. This maps directly to array and struct access:

| C | Assembly operand |
|---|---|
| `*p` | `[rdi]` |
| `p->field` (field at offset 16) | `[rdi+16]` |
| `a[i]` (8-byte elements) | `[rdi+rsi*8]` |
| `a[i].field` (16-byte structs, field at offset 4) | needs `i*16`: compiler shifts, then `[rdi+rax+4]` |

## The stack and function calls

The **stack** is a region of memory that grows **downward** (toward lower addresses). Each function call gets a **stack frame** with its return address, saved registers and local variables.

```c
long square(long x) { return x * x; }
long f(long a) { return square(a) + 1; }
```

At `-O0` (no optimization), so you can see the full mechanics:

```text
f:
        push    rbp                 ; save caller's frame pointer (rsp -= 8)
        mov     rbp, rsp            ; set up our frame pointer
        sub     rsp, 16             ; reserve space for locals
        mov     QWORD PTR [rbp-8], rdi   ; spill argument a to the stack
        mov     rax, QWORD PTR [rbp-8]
        mov     rdi, rax            ; first argument for square
        call    square              ; push return address, jump
        add     rax, 1              ; result of square is in rax
        leave                       ; rsp = rbp; pop rbp
        ret                         ; pop return address into rip
```

At `-O2`, the compiler **inlines** `square` and the whole function becomes:

```text
f:
        imul    rdi, rdi            ; a * a
        lea     rax, [rdi+1]        ; + 1
        ret
```

Three things to learn from this:

1. **Unoptimized code is not representative.** Always benchmark and inspect optimized builds.
2. **Inlining** removes call overhead and, more importantly, lets the compiler optimize across function boundaries. It is the most important optimization in every compiler and JIT (V8, HotSpot).
3. The **stack frame layout** explains real bugs: a buffer overflow in a local array can overwrite the saved return address and redirect execution — the basis of classic exploits. Defenses include stack canaries (`-fstack-protector`), non-executable stacks, ASLR and control-flow integrity (Book 09).

### The red zone and alignment

The System V ABI requires `rsp` to be 16-byte aligned at each `call` instruction (SIMD loads need it). It also defines a 128-byte **red zone** below `rsp` that leaf functions can use without adjusting `rsp` — which is why kernel code is compiled with `-mno-red-zone` (interrupts would overwrite it).

!!! challenge "Checkpoint: read a function"
    Compile `int sum(int *a, int n)` (a loop adding elements) with `-O0` and `-O2` on Compiler Explorer (godbolt.org) or locally with `gcc -S`. You are ready to continue if you can point to the loop, the register holding the running sum, and explain two differences between the two optimisation levels.

## Control flow: branches, conditional moves, switch tables

```c
int max(int a, int b) { return a > b ? a : b; }
```

```text
max:
        cmp     edi, esi
        mov     eax, esi
        cmovge  eax, edi            ; conditional move: no branch at all
        ret
```

`cmov` avoids a branch, which avoids **branch misprediction** (Chapter 3). Compilers choose between branches and conditional moves based on their cost model; you can sometimes help by writing branch-free code.

A `switch` over dense values compiles to a **jump table**: an array of addresses indexed by the value, so dispatch is one indirect jump regardless of the number of cases. Interpreters (Book 25) use this for bytecode dispatch.

## System calls: crossing into the kernel

User programs cannot touch hardware directly. To read a file or send a packet they make a **system call** — a special instruction that switches the CPU to kernel mode and jumps to a fixed kernel entry point.

```text
; write(1, msg, 14) on Linux x86-64, without libc
        mov     eax, 1          ; syscall number for write
        mov     edi, 1          ; fd 1 = stdout
        lea     rsi, [rip+msg]  ; buffer
        mov     edx, 14         ; length
        syscall                 ; enter the kernel
```

On ARM64 Linux, the number goes in `x8` and the instruction is `svc #0`. A system call costs roughly 50–200 ns on modern hardware (more with some security mitigations), which is why high-performance I/O batches work (`writev`, `io_uring` — Book 17). You can watch every system call a program makes with `strace`:

```text
$ strace -c ls > /dev/null
% time     seconds  usecs/call     calls    errors syscall
------ ----------- ----------- --------- --------- ----------------
 23.53    0.000040           4        10           mmap
 14.12    0.000024           3         7           openat
 ...
```

## From source to running program

```text
source.c ──compiler──► assembly ──assembler──► object file (.o) ──linker──► executable ──loader──► process
```

- **Object files** contain machine code plus **relocations** (places where addresses must be filled in) and **symbols** (names of functions and globals).
- The **linker** combines object files and libraries, resolves symbols and fixes addresses. **Static linking** copies library code into the executable; **dynamic linking** loads shared libraries (`.so`, `.dylib`, `.dll`) at run time through the **PLT/GOT** indirection tables.
- The **loader** (part of the kernel plus the dynamic linker `ld-linux.so`) maps the executable's segments into memory and starts it.

Tools to inspect each stage:

| Tool | Shows |
|---|---|
| `file a.out` | Format and architecture (`ELF 64-bit LSB pie executable, x86-64`) |
| `objdump -d -M intel a.out` | Disassembly |
| `nm a.out` | Symbols (`T` = function in text section, `U` = undefined/imported) |
| `readelf -h -l -S a.out` | ELF headers, segments, sections |
| `ldd a.out` | Shared libraries it needs |
| `gdb` | Step through instructions (`stepi`), inspect registers (`info registers`), disassemble (`disas`) |

Book 25 (compilers) and Book 24 (systems programming) go deeper into linking and loading.

## Reading assembly from other languages

You can apply the same skill to managed runtimes:

| Language | How to see generated machine code |
|---|---|
| C, C++, Rust, Go, Zig | Compiler Explorer; `objdump -d`; `go build -gcflags=-S`; `cargo asm` (cargo-show-asm) |
| Java (HotSpot JIT) | `-XX:+UnlockDiagnosticVMOptions -XX:+PrintAssembly` with the hsdis plugin; JITWatch |
| JavaScript (V8) | `node --print-opt-code --code-comments` (prints optimized code from TurboFan) |
| .NET | `DOTNET_JitDisasm=MethodName` |
| Python (CPython) | Bytecode only: `python -m dis` (the interpreter is the machine code) |

Example — Java bytecode (`javap -c`) is not machine code but a stack-based instruction set for the JVM:

```text
$ javap -c Sum.class
  static long sum(long[]);
       0: lconst_0
       1: lstore_1
       2: iconst_0
       3: istore_3
       4: iload_3
       5: aload_0
       6: arraylength
       7: if_icmpge     22
      10: lload_1
      11: aload_0
      12: iload_3
      13: laload
      14: ladd
      ...
```

The JIT compiler later turns hot bytecode into machine code similar to the C example above, with the bounds check (`arraylength` comparison) often removed when it can prove the index is in range (Book 26).

## A practical workflow for "what does the machine do?"

1. Reduce the question to a small function.
2. Put it in Compiler Explorer with your real compiler and flags (`-O2`, `-march=native` or your production target).
3. Look for: calls you did not expect, loops (backward jumps), SIMD registers (`xmm`/`ymm`/`zmm`, `v` on ARM), divisions (`div`/`idiv` are slow: 20–90 cycles for 64-bit on older CPUs), and memory loads in hot loops.
4. Change one thing and compare.
5. Confirm with a benchmark (Chapter 8) — assembly tells you *what*, measurements tell you *how fast*.

## Common mistakes

| Mistake | Better |
|---|---|
| Reading `-O0` assembly to judge performance | Inspect the build you ship (`-O2`/`-O3`, same `-march`) |
| Assuming fewer instructions means faster | Memory access and branch prediction dominate; measure |
| Confusing AT&T and Intel operand order | Check the syntax; `mov %rax, %rbx` copies rax into rbx in AT&T |
| Assuming the ISA defines speed | The microarchitecture (cache sizes, pipeline width) decides speed |
| Ignoring the ABI when mixing languages (FFI) | Follow the calling convention; use `extern "C"` and fixed-width types |

## What comes next

You can now see the instructions. Chapter 3 shows how a modern core runs them: many at once, in a pipeline, out of order, guessing which way branches go, and why that makes some code much faster than other code with the same instruction count.

!!! summary "Chapter summary"
    - The ISA (x86-64, ARM64, RISC-V) is the contract: registers, instructions, addressing, memory ordering, privilege. Microarchitecture is the implementation.
    - Calling conventions (ABIs) say where arguments and return values go; System V x86-64 uses `rdi, rsi, rdx, rcx, r8, r9` and returns in `rax`; ARM64 uses `x0`–`x7`.
    - Stack frames hold return addresses and locals; buffer overflows on the stack can overwrite return addresses.
    - Optimized code inlines calls, turns indexes into pointers, uses conditional moves and jump tables; always inspect optimized builds.
    - System calls cross into the kernel and cost hundreds of nanoseconds; `strace` shows them.
    - Compiler Explorer, `objdump`, `gdb`, `javap`, and JIT print flags let you see what any language really runs.

!!! exercise "Exercises"
    1. In Compiler Explorer, compile the `sum` function with GCC at `-O0`, `-O2`, and `-O3 -march=x86-64-v3`. Describe each version: loop structure, registers, SIMD use.
    2. Compile the same function for ARM64 (`armv8-a clang`). Identify the load instruction, the loop counter and the return.
    3. Write a function with a `switch` over 0–9 and find the jump table in the assembly.
    4. Run `strace -f -c` on `curl https://example.com`. Which system calls dominate? Why?
    5. Use `objdump -d` and `nm` on a small C program linked dynamically and statically (`-static`). Compare file sizes and the `printf` symbol.

!!! quiz "Quiz"
    1. In the System V x86-64 calling convention, where do the first integer arguments and the return value go?
    2. What does `call` push on the stack, and what does `ret` do?
    3. Why might an optimised loop contain no branch for `if (x > max) max = x;`?
    4. What happens at the instruction level when a program calls `write()`?
    5. Why does an `-O0` build of a loop run much slower than `-O2`, even though both do the same arithmetic?
