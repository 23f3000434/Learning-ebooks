# Inside the JVM: Class Loading, Bytecode, Memory Areas and Object Layout

## Where we are

Chapter 1 covered the language. This chapter covers what the JVM does with it: compiling to class files and bytecode (the stack VM of Book 25, Chapter 4), class loading and its delegation model, modules (JPMS), the runtime memory areas (heap, metaspace, stacks, code cache), and object layout (headers, compressed pointers, alignment).

Ideas this chapter uses:

- **Bytecode and stack VM**: a compact instruction set run by an interpreter (Book 25, Chapter 4).
- **Dynamic linking**: resolving references to code at load or run time (Book 24, Chapter 3).
- **Alignment and padding**: objects laid out at address multiples (Book 16, Chapter 1).

## The problem

`ClassNotFoundException` in production but not locally. `NoSuchMethodError` after a dependency upgrade. A service using 2 GB of memory with a 1 GB heap. A `Metaspace` OutOfMemoryError after many redeploys. Each of these is explained by how the JVM loads classes, links them, lays out memory and represents objects. This chapter covers what happens between `java -jar app.jar` and your `main` method, and where every byte of a Java process goes.

## First principle: the JVM is a specification-defined virtual machine that loads class files on demand, verifies and links them, executes their bytecode through an interpreter and JIT compilers, and manages a garbage-collected heap plus several non-heap memory regions

## From source to class file

`javac` compiles each class to a `.class` file containing:

- a magic number (`0xCAFEBABE`) and a class-file version (Java 21 = 65, Java 25 = 69);
- the **constant pool**: class names, method and field references, string literals and numeric constants, referenced by index;
- fields and methods with their descriptors (`(JLjava/lang/String;)V` means it takes a `long` and a `String` and returns `void`);
- bytecode for each method, with exception tables, line-number tables and local-variable tables (debug info);
- attributes such as generics signatures, annotations, nest members (for nested classes), record components and permitted subclasses.

Inspect with `javap`:

```java
public class Pricing {
    static long total(long[] cents, int discountPercent) {
        long sum = 0;
        for (long c : cents) sum += c;
        return sum - sum * discountPercent / 100;
    }
}
```

```text
$ javac Pricing.java && javap -c -p Pricing
static long total(long[], int);
  Code:
     0: lconst_0
     1: lstore_2               // sum = 0  (locals: 0 = cents, 1 = discountPercent, 2-3 = sum as long takes 2 slots)
     2: aload_0
     3: astore        4        // copy of the array for the enhanced for
     5: aload         4
     7: arraylength
     8: istore        5        // length
    10: iconst_0
    11: istore        6        // index
    13: iload         6
    15: iload         5
    17: if_icmpge     37       // loop exit
    20: aload         4
    22: iload         6
    24: laload                 // load cents[i]
    25: lstore        7
    27: lload_2
    28: lload         7
    30: ladd
    31: lstore_2               // sum += c
    32: iinc          6, 1
    35: goto          13
    37: lload_2
    38: lload_2
    39: iload_1
    40: i2l                    // widen int to long
    41: lmul
    42: ldc2_w        #7       // long 100l
    45: ldiv
    46: lsub
    47: lreturn
```

(Shape of the output; exact offsets and constant-pool indices depend on the compiler version.) The JVM is a **stack machine** (Book 25, Chapter 4): typed instructions (`l` for long, `i` for int, `a` for references) push and pop an operand stack, and locals live in numbered slots. The enhanced `for` is compiled into an index loop. Bytecode is not optimized much by `javac`: the JIT does the optimization at run time.

Method calls use five instructions:

| Instruction | Use |
|---|---|
| `invokestatic` | Static methods |
| `invokespecial` | Constructors, private methods, `super` calls |
| `invokevirtual` | Instance methods on classes (virtual dispatch through a vtable) |
| `invokeinterface` | Interface methods (dispatch through itables) |
| `invokedynamic` | Call sites linked at run time by a bootstrap method: lambdas, string concatenation, records' `equals`/`hashCode`/`toString`, pattern-matching `switch` |

## Class loading

Classes are loaded **lazily**, when first used. Loading has three phases:

1. **Loading**: a class loader finds the bytes (from a JAR, the module image, the network, or bytes generated at run time) and creates a `Class` object.
2. **Linking**:
   - **verification** checks that the bytecode is type-safe and cannot corrupt the VM (stack heights match, types agree, no jumps into the middle of instructions);
   - **preparation** allocates static fields with default values;
   - **resolution** turns symbolic references into direct ones (often lazily, on first execution).
3. **Initialization**: runs static initializers (`static { }` blocks and static field initializers) exactly once, thread-safely, on first active use.

The class-initialization guarantee is why the **holder idiom** is a correct lazy singleton:

```java
public final class Config {
    private Config() {}
    private static final class Holder {
        static final Config INSTANCE = load();          // runs on first access to Holder, exactly once, thread-safe
    }
    public static Config get() { return Holder.INSTANCE; }
}
```

### The class loader hierarchy

| Loader | Loads |
|---|---|
| Bootstrap | Core platform classes (`java.base`: `java.lang`, `java.util`, ...) |
| Platform | Other platform modules (`java.sql`, `java.net.http`, ...) |
| Application (system) | Your class path or module path |
| Custom loaders | Application servers, plugin systems, Spring Boot's `LaunchedClassLoader` (for nested JARs), hot-reload tools, OSGi |

Loaders **delegate to their parent first**, so core classes cannot be replaced. A class's identity is its **name plus its defining loader**: the same `com.acme.Order` loaded by two loaders gives two distinct types. Assigning one to the other fails with `ClassCastException: com.acme.Order cannot be cast to com.acme.Order`, a confusing message that always means two class loaders.

### Errors you will meet

| Error | Meaning | Usual cause |
|---|---|---|
| `ClassNotFoundException` | Code asked for a class by name (`Class.forName`, a loader) and it was not found | Missing dependency at run time, wrong scope (`provided`/`test`), shading problems |
| `NoClassDefFoundError` | A class that existed at compile time is missing at run time, **or** its static initializer failed earlier (`ExceptionInInitializerError` on first attempt) | Missing JAR; check the log for the first exception |
| `NoSuchMethodError` / `NoSuchFieldError` | The class was found, but not the member compiled against | **Version conflict**: two versions of a library, the older one won |
| `IncompatibleClassChangeError`, `AbstractMethodError` | Binary incompatibility between library versions | Same as above |
| `UnsupportedClassVersionError` | Class compiled for a newer Java than the runtime | Build with `--release 21` to target the runtime |
| `OutOfMemoryError: Metaspace` | Too much class metadata | Class-loader leak on redeploy, unbounded runtime class generation (proxies, scripting) |

Dependency conflicts are diagnosed with `mvn dependency:tree -Dverbose`, `gradle dependencyInsight --dependency jackson-databind`, and fixed with dependency management (BOMs) or exclusions. To see which JAR a class came from at run time, use `-verbose:class` or `Order.class.getProtectionDomain().getCodeSource()`.

## Modules (JPMS)

Java 9 introduced the module system: a `module-info.java` declares what a module `requires` and which packages it `exports`. The JDK itself is modular, which makes small custom runtimes possible:

```bash
jdeps --print-module-deps --ignore-missing-deps app.jar      # java.base,java.logging,java.net.http,java.sql
jlink --add-modules java.base,java.logging,java.net.http,java.sql \
      --strip-debug --no-header-files --no-man-pages --compress=zip-6 \
      --output /opt/jre-min                                   # a runtime of ~50-60 MB instead of ~300 MB
```

Most applications still run on the class path, so the module system's main effect on them is **strong encapsulation of JDK internals** since Java 16–17. Old libraries using reflection on `sun.*` or private JDK fields fail with `InaccessibleObjectException` and need `--add-opens` flags or an upgrade.

!!! challenge "Checkpoint: measure object sizes"
    Use JOL (Java Object Layout) to print the layout of `new Object()`, an `Integer`, a `long[10]` and a small class with a `boolean`, an `int` and a reference. You are ready to continue if you can explain the 12-byte header (with compressed class pointers), the alignment to 8 bytes, and why a `List<Integer>` of 1 million elements uses far more memory than an `int[1000000]`.

## Runtime memory areas

| Area | Contents | Shared? | Size control |
|---|---|---|---|
| **Heap** | All objects and arrays | All threads | `-Xms`, `-Xmx`, `-XX:MaxRAMPercentage` |
| **Metaspace** | Class metadata (methods, bytecode, constant pools) in native memory | All threads | `-XX:MaxMetaspaceSize` (unbounded by default) |
| **Code cache** | JIT-compiled machine code | All threads | `-XX:ReservedCodeCacheSize` (240 MB default with tiered compilation) |
| **Thread stacks** | One per platform thread: frames with locals and operand stacks | Per thread | `-Xss` (1 MB default on 64-bit Linux, reserved virtual memory; committed as used) |
| **Direct (off-heap) buffers** | `ByteBuffer.allocateDirect`, Netty pooled buffers | Process | `-XX:MaxDirectMemorySize` (defaults to the max heap size) |
| **GC data structures** | Card tables, remembered sets, mark bitmaps | Process | Depends on the collector (G1 remembered sets can be several % of heap) |
| **Other native** | JNI libraries, malloc arenas, compiler threads' memory, symbol tables | Process | Native Memory Tracking to see |

The real memory footprint of a Java process is the sum, not the heap:

```text
RSS ≈ heap (committed) + metaspace + code cache + threads × stack used + direct buffers + GC overhead + native libs
     e.g. 1024 MB heap + 150 MB metaspace + 60 MB code + 200 threads × ~0.5 MB + 128 MB direct + 80 MB GC + 60 MB other
        ≈ 1.6 GB
```

See it with Native Memory Tracking:

```bash
java -XX:NativeMemoryTracking=summary -jar app.jar &
jcmd <pid> VM.native_memory summary
# Java Heap (reserved=1048576KB, committed=1048576KB)
# Class (reserved=..., committed=152340KB)      # metaspace
# Thread (reserved=..., committed=103420KB)     # stacks
# Code (reserved=..., committed=61224KB)
# GC (reserved=..., committed=81920KB)
# Internal, Symbol, Other (direct buffers), ...
```

This is why containers need headroom: with a 2 GB container limit, a 75% heap (`-XX:MaxRAMPercentage=75` → 1.5 GB) can leave too little for everything else. Many services run better with 60–70% for heap (Chapter 6).

## Object layout

Every object has a **header** followed by its fields:

- the **mark word** (8 bytes): identity hash code, GC age bits, lock state;
- the **class pointer** (4 bytes with compressed class pointers, 8 without).

With **compressed oops** (enabled by default for heaps under 32 GB), references are 4 bytes. Objects are aligned to 8 bytes.

```text
class Point { int x; int y; }            header 12 + 4 + 4 = 20 → aligned to 24 bytes
class Order { long id; int qty; String sku; boolean paid; }
    header 12 + int 4 (fills the gap) + long 8 + ref 4 + boolean 1 = 29 → 32 bytes
Integer                                   header 12 + int 4 = 16 bytes for a 4-byte value
long[1000]                                header 16 (incl. length) + 8000 = 8016 bytes
ArrayList<Long> with 1000 elements        ArrayList 24 + Object[] ~4016 + 1000 Long × 16 = ~20 KB vs 8 KB for long[]
```

Field order in memory is chosen by the JVM (larger fields first, gaps filled), not by source order. Inspect real layouts with **JOL** (Java Object Layout):

```java
System.out.println(ClassLayout.parseClass(Order.class).toPrintable());
System.out.println(GraphLayout.parseInstance(myMap).toFootprint());     // total size of an object graph
```

Practical consequences:

- Boxed collections (`List<Long>`, `Map<Integer, Integer>`) cost 3–5× more memory than primitive arrays and scatter data across the heap, causing cache misses (Book 16, Chapter 4). Use primitive collections (fastutil, Eclipse Collections, HPPC) or arrays for large numeric data.
- **Compact object headers** (JEP 519, a product feature in Java 25 enabled with `-XX:+UseCompactObjectHeaders`) shrink the header to 8 bytes. Amazon reported 10–20% less heap and less CPU in services with many small objects.
- **Crossing 32 GB of heap** turns off compressed oops: every reference doubles to 8 bytes. A 31 GB heap can hold more objects than a 34 GB heap. Keep heaps under ~31 GB, or go well beyond.
- **Project Valhalla** (value classes, in preview builds as of 2026) will let objects without identity be flattened into arrays and fields like primitives.

## Strings

Since Java 9, **compact strings** store Latin-1 text with one byte per character (a `byte[]` plus a coder flag); UTF-16 is used only when needed. String literals are **interned** in a JVM-wide table; `String.intern()` adds others (rarely worth it). G1's **string deduplication** (`-XX:+UseStringDeduplication`) shares the backing arrays of equal strings found during GC: useful when a heap holds millions of duplicate strings, such as values parsed from JSON or CSV.

## Startup sequence

What happens on `java -jar app.jar`:

1. The launcher parses options and loads `libjvm`; the VM initializes the heap, GC, JIT compiler threads and core classes from the `lib/modules` image (and the CDS archive, if any).
2. It reads `Main-Class` from the JAR manifest, loads it through the application class loader, and initializes it.
3. `main` runs. Thousands of classes load on demand (a Spring Boot service loads 10,000–20,000 classes), first interpreted, then JIT-compiled as they get hot.

Startup and warm-up improvements (Book 25, Chapter 6):

- **Class Data Sharing (CDS)**: stores preparsed class metadata in an archive mapped into memory. A default archive ships with the JDK; `-XX:ArchiveClassesAtExit=app.jsa` creates one for the application.
- **AOT cache** (Project Leyden): Java 24 caches loaded and linked classes, and Java 25 adds method profiles. Create it with a training run (`-XX:AOTCacheOutput=app.aot` in 25), then run with `-XX:AOTCache=app.aot`. Reported startup improvements are 40% or more for frameworks such as Spring.
- **CRaC**: checkpoint a warmed JVM and restore it in milliseconds. Supported by Azul and some other builds; Spring has support.
- **GraalVM Native Image**: ahead-of-time compilation to a native executable.

## What comes next

Chapter 3 covers running many threads on the JVM: the Java Memory Model, locks, atomics, concurrent collections, executors and virtual threads.

!!! summary "Chapter summary"
    - Class files hold a constant pool, method bytecode for a typed stack machine and metadata; `javap -c -p` shows them; five invoke instructions cover static, special, virtual, interface and dynamic calls.
    - Classes load lazily through delegating loaders, then verify, prepare, resolve and initialize exactly once; class identity includes the loader.
    - ClassNotFound, NoClassDefFound, NoSuchMethodError and UnsupportedClassVersionError each point to specific dependency or build problems.
    - JPMS encapsulates JDK internals and enables `jlink` runtimes; most apps still use the class path.
    - Process memory is heap plus metaspace, code cache, thread stacks, direct buffers, GC structures and native memory; measure with NMT.
    - Objects carry 12-byte headers (8 with compact headers), are 8-byte aligned and use compressed oops under 32 GB; boxed collections are memory-expensive; compact strings, CDS and AOT caches reduce footprint and startup time.

!!! exercise "Exercises"
    1. Compile a class with a lambda, a string concatenation and a record; find the `invokedynamic` instructions with `javap -c -p -v` and their bootstrap methods.
    2. Reproduce `NoSuchMethodError` by compiling against version 2 of a small library and running with version 1 on the class path.
    3. Use JOL to print the layout of three of your domain classes, then reorder or retype fields and observe the effect.
    4. Run a Spring Boot service with Native Memory Tracking and account for every region of its RSS.
    5. Measure startup time of a Spring Boot application with no cache, with an AppCDS archive and with a Java 25 AOT cache.

!!! quiz "Quiz"
    1. What causes `ClassNotFoundException` versus `NoClassDefFoundError`?
    2. Why can two classes with the same name in different class loaders not be cast to each other?
    3. What lives in metaspace, and what causes metaspace leaks?
    4. Why does `-Xmx` not limit the total memory of a Java process?
    5. What does the bytecode for `i++` on a local variable look like, and why is it a single instruction?
