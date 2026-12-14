# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## C: Memory, Pointers, Structs and Undefined Behaviour

**Checkpoint.** Pointer arithmetic is scaled by the pointed-to type's size.

1. The array lives in the function's stack frame, which is reused after return; the pointer dangles, and using it is undefined behaviour.
2. Signed overflow is undefined, so the compiler may assume `x + 1 < x` is always false and remove the check. Check before the operation (`x == INT_MAX`) or use builtins such as `__builtin_add_overflow`.
3. The first points to a string literal in read-only memory (modifying it is undefined); the second is a writable array copy on the stack.
4. It is undefined behaviour: the compiler may assume it never happens and optimise in surprising ways, and the value may leak data left by earlier code.
5. That pointers of incompatible types do not refer to the same memory, so it can reorder or cache loads; type punning through casts can then read stale values. Use `memcpy` or unions where allowed.

## Manual Memory Management, Allocators and Memory-Safety Bugs

**Checkpoint.** ASan shows where memory was allocated, freed and wrongly accessed.

1. The freed memory may be reused for another object controlled by the attacker, so the program operates on attacker-chosen data (such as a function pointer).
2. It allocates a new block, copies, and frees the old one; any other pointers to the old block now dangle.
3. C and C++ do not check bounds or lifetimes, so any mistake in a large codebase can corrupt memory, and attackers can turn corruption into code execution.
4. The allocator keeps freed memory for reuse or cannot return it because of fragmentation (Book 17, Chapter 4).
5. Fuzzers generate millions of unusual inputs guided by coverage; sanitizers turn silent memory corruption into immediate, reported failures.

## The Toolchain: Compiling, Linking, ELF, ABIs and Libraries

**Checkpoint.** `ldd` lists the runtime libraries; `nm` shows which symbols are defined (T) or undefined (U).

1. The linker found a declaration but no definition for `foo` in any object file or library given; it happens at link time.
2. No runtime library dependencies or version mismatches; they are larger, and security fixes to libraries require rebuilding.
3. The binary was built against a newer glibc than the server has. Build on the oldest target system (or in a matching container), or link statically (for example with musl).
4. Code that works at any load address, using relative addressing; libraries and ASLR load code at different addresses each time.
5. Compiled programs hard-code field offsets and struct sizes; changing them breaks the ABI, so old binaries read the wrong bytes.

## Rust: Ownership, Borrowing and Lifetimes

**Checkpoint.** Reallocation moves the elements, so an old reference would point to freed memory.

1. The `String` is moved; `s1` can no longer be used (no double free). `i32` implements `Copy`, so it is copied and both remain valid.
2. A mutation could invalidate what the shared references point to (reallocation, changed variants) and would race with readers.
3. The returned reference lives no longer than the shorter-lived of the two inputs.
4. For shared ownership with mutation in single-threaded code (such as graphs). Borrow rules are checked at run time; violating them panics.
5. `&str` accepts string literals, slices and `&String` (by automatic dereference), so the function is more general at no cost.

## Rust: Traits, Generics, Error Handling, Unsafe and FFI

**Checkpoint.** Errors as typed values make every failure path visible to the caller.

1. Generics are monomorphised (fast, inlinable, larger binaries); trait objects use dynamic dispatch (one copy of code, a vtable call, allows mixed types in collections).
2. Errors are explicit in signatures and must be handled; `?` returns the error early (converting it with `From`) or unwraps the success value.
3. Dereferencing raw pointers, calling unsafe functions, accessing mutable statics, implementing unsafe traits. Borrow checking and type checking still apply to everything else.
4. They compile to the same loops after inlining and monomorphisation, often with bounds checks removed.
5. That it is non-null, aligned, valid for the needed lifetime, and that ownership and freeing rules (who frees it, with which allocator) are followed; wrap it in a safe abstraction.

## Building Systems Software: A Key-Value Server from Syscalls to Production

**Checkpoint.** Acknowledge only after the WAL record is fsync'd; then a crash cannot lose an acknowledged write.

1. `write` may write fewer bytes than requested (full socket buffer, signals); the remainder must be written later.
2. Maximum message and value sizes, per-connection memory limits, read timeouts, and rejecting with an error before allocating memory.
3. Otherwise a crash can lose writes the client believes are saved. Group commit: batch many clients' writes into one fsync.
4. Fuzz it with malformed, truncated and huge inputs under sanitizers, plus property tests that round-trip encode and decode.
5. Resource limits and backpressure, metrics and logs, graceful shutdown on SIGTERM, configuration and health checks, and tested recovery from crashes.
