# Data at the Bit Level: Integers, Floating Point and Memory Layout

## Where we are

Part I (Books 00–15C) taught you to build and run products. Part II goes underneath them, into the computer science that explains why things behave as they do: why a loop over an array is 10× faster than one over a linked list, why `0.1 + 0.2 != 0.3`, and why adding threads can make a program slower. Book 00, Chapter 3 introduced bits, bytes, the CPU and memory in outline. This book makes that precise, starting with how data is stored as bits.

How this book is built:

- Chapter 1: data at the bit level (integers, floating point, memory layout).
- Chapter 2: instruction sets and reading assembly.
- Chapter 3: inside the CPU core (pipelines, branch prediction, out-of-order execution).
- Chapter 4: the memory hierarchy (caches, locality, TLB).
- Chapter 5: multicore (coherence, memory ordering, atomics, NUMA).
- Chapter 6: data parallelism (SIMD, GPUs).
- Chapter 7: storage and I/O hardware.
- Chapter 8: measuring what the hardware does.

Ideas this chapter uses:

- **Bit and byte**: a bit is 0 or 1; a byte is 8 bits, giving 256 values (Book 00, Chapter 3).
- **Binary and hexadecimal**: base-2 and base-16 notation; one hex digit is exactly 4 bits, so `0xFF` is one byte of all ones.
- **Address**: the number identifying a byte in memory (Book 00, Chapter 3).

## The problem

Most production bugs that look "impossible" come from not knowing how numbers are stored:

- A Java `int` counter of video views goes negative after 2,147,483,647.
- `0.1 + 0.2 === 0.3` is `false` in JavaScript, Python, Java and C.
- A payment service loses a cent because amounts were stored as `double`.
- A file written on one machine is read back with the bytes reversed on another.
- A struct of three fields takes 24 bytes instead of 13, and a hot array of millions of them does not fit in cache.
- A JavaScript ID from a database (`9007199254740993`) silently becomes `9007199254740992`.

All of these follow directly from a few rules about how hardware stores data. This chapter teaches those rules precisely.

## First principle: memory is an array of bytes; types are only interpretations

Memory is a long array of bytes, each with an address. A byte is 8 bits and holds a value from 0 to 255. Nothing in memory says "this is an integer" or "this is text". The **type** in your program decides how to interpret a group of bytes.

The same 4 bytes in memory, `00 00 28 42`, mean (on a little-endian machine, where they form the 32-bit pattern `0x42280000`):

| Interpretation | Value |
|---|---|
| 32-bit unsigned integer | 1,109,917,696 |
| 32-bit IEEE 754 float | 42.0 |
| Four ASCII characters | NUL, NUL, `(`, `B` |

You can see this yourself in C:

```c
#include <stdio.h>
#include <string.h>
#include <stdint.h>

int main(void) {
    float f = 42.0f;
    uint32_t bits;
    memcpy(&bits, &f, sizeof bits);          /* copy the raw bytes, no conversion */
    printf("float %f has bits 0x%08X\n", f, bits);

    unsigned char *p = (unsigned char *)&bits;
    printf("bytes in memory: %02X %02X %02X %02X\n", p[0], p[1], p[2], p[3]);
    return 0;
}
```

```text
$ gcc -O2 bits.c -o bits && ./bits
float 42.000000 has bits 0x42280000
bytes in memory: 00 00 28 42
```

The value is `0x42280000`, but memory holds `00 00 28 42` — the least significant byte first. That is **little-endian** order, explained below.

## Unsigned integers

An n-bit unsigned integer represents values 0 to 2ⁿ − 1 using plain binary:

| Bits | Range | Typical names |
|---|---|---|
| 8 | 0 – 255 | `uint8_t`, `byte` (unsigned in C, signed in Java) |
| 16 | 0 – 65,535 | `uint16_t`, `char` in Java (UTF-16 unit) |
| 32 | 0 – 4,294,967,295 | `uint32_t`, `unsigned int` |
| 64 | 0 – 18,446,744,073,709,551,615 | `uint64_t`, `size_t` on 64-bit systems |

Arithmetic is **modulo 2ⁿ**: in 8 bits, `250 + 10 = 4` because 260 mod 256 = 4. The extra carry bit is discarded. The hardware sets a **carry flag** that compilers can check, but C, Java and most languages ignore it unless you ask.

### Real failure: unsigned underflow

```c
size_t n = strlen(s);            /* size_t is unsigned */
for (size_t i = n - 1; i >= 0; i--) {   /* i >= 0 is ALWAYS true for unsigned */
    putchar(s[i]);
}
```

When `i` is 0, `i--` wraps to 18,446,744,073,709,551,615 and the loop reads far outside the string. If `s` is empty, `n - 1` already wraps on the first iteration. Compilers warn about this with `-Wextra` (`comparison of unsigned expression >= 0 is always true`).

## Signed integers: two's complement

Every modern CPU represents signed integers in **two's complement**. In n bits, the top bit has weight **−2ⁿ⁻¹** instead of +2ⁿ⁻¹. For 8 bits:

```text
bit weights:  -128  64  32  16   8   4   2   1
 0000 0101  =                        4 +     1  =    5
 1111 1011  = -128 +64 +32 +16 + 8     + 2 + 1  =   -5
 1000 0000  = -128                              = -128   (most negative)
 0111 1111  =        64 +32 +16 + 8 + 4 + 2 + 1 =  127   (most positive)
 1111 1111  = -128 +64 +32 +16 + 8 + 4 + 2 + 1  =   -1
```

Rules that follow:

- Range is −2ⁿ⁻¹ to 2ⁿ⁻¹ − 1. For 32 bits: −2,147,483,648 to 2,147,483,647. The range is **asymmetric**: there is one more negative number than positive.
- To negate: invert all bits and add 1. `5 = 0000 0101` → invert `1111 1010` → add 1 → `1111 1011 = −5`.
- Addition and subtraction use **the same circuit** as unsigned arithmetic. The CPU does not know or care whether the bits are signed; only comparisons, division, multiplication of the high half, and right shifts differ.
- Negating the most negative value gives itself: `-(-128)` in 8 bits is `-128`. In Java, `Math.abs(Integer.MIN_VALUE)` returns `-2147483648`.

### Overflow in different languages

| Language | What happens on `int` overflow |
|---|---|
| C / C++ (signed) | **Undefined behavior** — the compiler may assume it never happens and optimize accordingly |
| C / C++ (unsigned) | Wraps modulo 2ⁿ (defined) |
| Java, C#, Go | Wraps silently (two's complement); `Math.addExact` throws on overflow |
| Rust | Panics in debug builds; wraps in release unless you use `checked_add`, `wrapping_add`, `saturating_add` |
| Python | Integers grow without limit (arbitrary precision) |
| JavaScript | `number` is a 64-bit float (see below); `BigInt` is arbitrary precision |

Undefined behavior in C is not theoretical. This function is meant to detect overflow:

```c
int will_overflow(int x) {
    return x + 1 < x;      /* "if adding 1 made it smaller, it overflowed" */
}
```

With `gcc -O2`, it compiles to `return 0;` — because signed overflow "cannot happen", `x + 1 < x` is always false. Correct C uses `__builtin_add_overflow(x, 1, &result)` or checks `x == INT_MAX` before adding.

### Real failure: the binary search bug

For years, the standard binary search in many libraries (including Java's `Arrays.binarySearch` before 2006) computed the midpoint as:

```java
int mid = (low + high) / 2;   // overflows when low + high > 2^31 - 1
```

With arrays of more than about a billion elements, `low + high` overflows to a negative number and the program crashes with `ArrayIndexOutOfBoundsException`. The fix:

```java
int mid = low + (high - low) / 2;   // or: (low + high) >>> 1  (unsigned shift)
```

### Sign extension and shifts

Converting a narrower signed integer to a wider one copies the sign bit into the new high bits (**sign extension**): the 8-bit `1111 1011` (−5) becomes the 32-bit `0xFFFFFFFB` (still −5). Converting unsigned values pads with zeros (**zero extension**).

Java's `byte` is signed, which causes a classic bug when processing binary data:

```java
byte b = (byte) 0xF0;          // -16
int wrong = b;                 // -16 (0xFFFFFFF0) after sign extension
int right = b & 0xFF;          // 240 (0x000000F0)
```

Right shifts come in two kinds:

| Shift | Fills high bits with | Java | C |
|---|---|---|---|
| Arithmetic | Copies of the sign bit (keeps negative numbers negative) | `>>` | `>>` on signed (implementation-defined before C23, arithmetic in practice) |
| Logical | Zeros | `>>>` | `>>` on unsigned |

`-16 >> 2` is `-4`; `-16 >>> 2` in Java is `1073741820`.

!!! challenge "Checkpoint: decode bytes by hand"
    Write the bytes of the 32-bit integer −2 and of the float 0.1 in hexadecimal by hand, then check with Python (`struct.pack('<i', -2).hex()` and `struct.pack('<f', 0.1).hex()`). You are ready to continue if both match and you can explain why the little-endian output appears "reversed".

## Byte order: endianness

A 32-bit value `0x0A0B0C0D` occupies 4 bytes. Which byte goes at the lowest address?

| Order | Bytes at addresses 0, 1, 2, 3 | Used by |
|---|---|---|
| **Little-endian** | `0D 0C 0B 0A` | x86-64, ARM (in practice), RISC-V — almost all machines you use |
| **Big-endian** | `0A 0B 0C 0D` | Network protocols ("network byte order"), Java class files, many file formats, older SPARC/PowerPC |

Endianness matters whenever bytes leave a single program: files, network packets, shared memory between machines. The rule: **choose an explicit byte order in every binary format and convert at the boundary**.

```c
#include <arpa/inet.h>
uint32_t port_be = htonl(8080);   /* host to network (big-endian) order */
```

```java
ByteBuffer buf = ByteBuffer.allocate(4).order(ByteOrder.LITTLE_ENDIAN);
buf.putInt(0x0A0B0C0D);           // writes 0D 0C 0B 0A
```

```javascript
const view = new DataView(new ArrayBuffer(4));
view.setUint32(0, 0x0a0b0c0d, true);   // true = little-endian
```

You can inspect bytes of any file with `xxd`:

```text
$ printf '\x0d\x0c\x0b\x0a' > n.bin && xxd n.bin
00000000: 0d0c 0b0a                                ....
$ python3 -c "import struct; print(hex(struct.unpack('<I', open('n.bin','rb').read())[0]))"
0xa0b0c0d
```

## Floating point: IEEE 754

Integers cannot represent 3.75 or 6.02 × 10²³. Floating point represents numbers in binary scientific notation:

**value = (−1)^sign × 1.fraction × 2^(exponent − bias)**

| Format | Total bits | Sign | Exponent | Fraction | Bias | Precision |
|---|---|---|---|---|---|---|
| `float` (binary32) | 32 | 1 | 8 | 23 | 127 | about 7 decimal digits |
| `double` (binary64) | 64 | 1 | 11 | 52 | 1023 | about 15–17 decimal digits |
| `half` (binary16) | 16 | 1 | 5 | 10 | 15 | about 3 digits (ML) |
| `bfloat16` | 16 | 1 | 8 | 7 | 127 | about 2–3 digits, float32 range (ML) |

### Decoding 42.0 by hand

42 in binary is `101010` = `1.01010 × 2⁵`.

- Sign: 0 (positive).
- Exponent: 5 + 127 = 132 = `1000 0100`.
- Fraction: the bits after the leading 1: `01010` followed by zeros (the leading 1 is implicit and not stored).

```text
0 10000100 01010000000000000000000
= 0100 0010 0010 1000 0000 ... = 0x42280000
```

That matches the C output at the start of the chapter.

### Why 0.1 + 0.2 ≠ 0.3

0.1 in binary is a repeating fraction: `0.0001100110011001100…` — exactly like 1/3 = 0.333… in decimal. A double keeps 52 fraction bits and **rounds** the rest. So the stored 0.1 is actually:

```text
0.1000000000000000055511151231257827021181583404541015625
```

and 0.2 is `0.200000000000000011102230246251565404236316680908203125`. Their sum rounds to `0.3000000000000000444089209850062616169452667236328125`, while the double nearest to 0.3 is `0.299999999999999988897769753748434595763683319091796875`. They differ in the last bit:

```text
$ python3 -c "print(0.1 + 0.2, (0.1+0.2).hex(), (0.3).hex())"
0.30000000000000004 0x1.3333333333334p-2 0x1.3333333333333p-2
```

Rules that follow:

1. **Never compare floats with `==`** after arithmetic. Compare with a tolerance appropriate to the magnitude: `abs(a - b) <= 1e-9 * max(abs(a), abs(b))`.
2. **Never store money in floats.** Use integer minor units (`amount_cents: bigint`), or a decimal type (`BigDecimal` in Java, `NUMERIC` in PostgreSQL, `decimal.Decimal` in Python).
3. **Order of operations changes results.** `(a + b) + c` can differ from `a + (b + c)`. Summing a million small numbers into a large total loses precision; sorting ascending first or using Kahan (compensated) summation reduces error. This is also why parallel sums (in Spark, GPUs) can give slightly different answers from run to run.

### Precision depends on magnitude

Floats have a fixed number of significant bits, so the gap between neighbouring representable numbers grows with magnitude:

| Near | Gap between doubles |
|---|---|
| 1 | 2.2 × 10⁻¹⁶ (this is "machine epsilon") |
| 1,000,000 | 1.2 × 10⁻¹⁰ |
| 2⁵³ = 9,007,199,254,740,992 | **2** — odd integers can no longer be represented |

This is why JavaScript (whose `number` is a double) has `Number.MAX_SAFE_INTEGER = 2⁵³ − 1`:

```javascript
9007199254740993 === 9007199254740992   // true
JSON.parse('{"id": 9007199254740993}').id   // 9007199254740992 — silently wrong
```

Real consequence: Twitter's API returns tweet IDs both as numbers and as strings (`id_str`) because 64-bit IDs lose precision in JavaScript. **Send 64-bit IDs to browsers as strings**, or use `BigInt`.

`float` (32-bit) is worse: integers above 2²⁴ = 16,777,216 are not all representable. A `float` counter stops increasing at 16,777,216 because adding 1 rounds back to the same value.

### Special values

| Bits | Meaning | Example |
|---|---|---|
| Exponent all 1s, fraction 0 | ±Infinity | `1.0 / 0.0` |
| Exponent all 1s, fraction ≠ 0 | NaN (Not a Number) | `0.0 / 0.0`, `sqrt(-1)` |
| Exponent all 0s, fraction ≠ 0 | Subnormal numbers (tiny values near 0, reduced precision) | `5e-324` |
| Exponent all 0s, fraction 0 | +0 and −0 | `-0.0 == 0.0` is true, but `1/-0.0` is `-Infinity` |

NaN is not equal to anything, including itself: `NaN == NaN` is false. A NaN in data propagates through every calculation and can break sorting (comparators become inconsistent). Check with `Number.isNaN`, `Double.isNaN`, `math.isnan`.

**Subnormals can be 10–100× slower** on some CPUs because they are handled by microcode. Audio and physics code sometimes sets "flush to zero" mode to avoid this.

### Rounding and conversion

The default rounding mode is **round to nearest, ties to even**. This is why `round(2.5)` is 2 in Python 3 (banker's rounding), while `Math.round(2.5)` in Java and JavaScript is 3 (they round half up). Converting a double to an integer **truncates** toward zero in C and Java: `(int) -2.7` is `-2`.

## Text is also numbers

Characters are integers mapped by an encoding (Book 00, Chapter 3 covered Unicode and UTF-8). Two hardware-level consequences:

- **UTF-8 length ≠ character count.** `"é"` is 2 bytes; `"😀"` is 4 bytes, 2 UTF-16 code units (`"😀".length === 2` in JavaScript and Java) and 1 code point. Limits like `VARCHAR(255)` count characters in PostgreSQL but **bytes** in some other systems (MySQL's index length limits count bytes; `utf8mb4` uses up to 4 per character).
- **Comparisons and sorting** of text depend on collation, not just numeric code points.

## Memory layout: alignment and padding

CPUs load data fastest when a value's address is a multiple of its size (**natural alignment**): a 4-byte `int` at an address divisible by 4, an 8-byte `double` at an address divisible by 8. Compilers insert **padding** to keep fields aligned.

```c
#include <stdio.h>
#include <stddef.h>

struct Bad  { char a; double b; char c; };   /* 1 + 7 pad + 8 + 1 + 7 pad = 24 */
struct Good { double b; char a; char c; };   /* 8 + 1 + 1 + 6 pad          = 16 */

int main(void) {
    printf("Bad: %zu bytes (b at offset %zu)\n", sizeof(struct Bad), offsetof(struct Bad, b));
    printf("Good: %zu bytes\n", sizeof(struct Good));
}
```

```text
Bad: 24 bytes (b at offset 8)
Good: 16 bytes
```

The trailing padding in `Good` exists so that in an array of `Good`, every element's `double` stays 8-byte aligned. Ordering fields from largest to smallest minimizes padding. For an array of 10 million structs, that is 240 MB versus 160 MB — and fewer bytes means fewer cache misses (Chapter 4).

You can inspect layouts with `pahole` (from the `dwarves` package) on compiled binaries:

```text
$ pahole -C Bad ./a.out
struct Bad {
        char                       a;                    /*     0     1 */
        /* XXX 7 bytes hole, try to pack */
        double                     b;                    /*     8     8 */
        char                       c;                    /*    16     1 */
        /* size: 24, cachelines: 1, members: 3 */
        /* padding: 7 */
};
```

The same applies in managed languages. In Java, every object has a header (12 bytes with compressed class pointers on 64-bit HotSpot) and is aligned to 8 bytes, so an `Integer` takes 16 bytes to store a 4-byte value, and an `ArrayList<Integer>` of 1 million values uses roughly 20 MB versus 4 MB for an `int[]`. The tool **JOL** (Java Object Layout) prints real layouts; Book 26 covers this.

Misaligned access works on x86 (with a small penalty, larger if it crosses a cache line) but is slower or faults on some ARM configurations and is never allowed for atomic operations. Network protocol parsers that cast a byte buffer to a struct pointer at an odd offset are a classic source of crashes on non-x86 hardware; use `memcpy` instead.

## Bit manipulation you will actually use

| Operation | Expression | Use |
|---|---|---|
| Test bit k | `(x >> k) & 1` | Flags, bitmaps |
| Set bit k | `x \| (1 << k)` | Permissions (`rwx`), feature flags |
| Clear bit k | `x & ~(1 << k)` | |
| Lowest set bit | `x & -x` | Fenwick trees, iterating set bits |
| Clear lowest set bit | `x & (x - 1)` | Counting bits, power-of-two test |
| Is power of two | `x != 0 && (x & (x - 1)) == 0` | Hash table sizes |
| Modulo a power of two | `x & (n - 1)` instead of `x % n` | Hash bucket index (`HashMap` uses this) |
| Count set bits | `__builtin_popcount(x)`, `Integer.bitCount(x)` | One CPU instruction (`POPCNT`) on modern x86 |

Real uses: Unix permissions `0o755` are three 3-bit fields; Java's `HashMap` sizes tables as powers of two so it can compute `hash & (n - 1)`; Redis bitmaps store a "user active on day N" flag in 1 bit per user (100 million users = 12.5 MB per day); Bloom filters (Book 20) are bit arrays.

## Common mistakes

| Mistake | Consequence | Fix |
|---|---|---|
| `int` for counts that can exceed 2³¹ (bytes, views, IDs) | Negative values, crashes | 64-bit types (`long`, `int64`, `BIGINT`) |
| Floats for money | Lost cents, failed reconciliations | Integer minor units or decimal types |
| `==` on computed floats | Flaky logic | Tolerance comparisons |
| 64-bit IDs as JSON numbers to JavaScript | Silent precision loss | Send as strings |
| Ignoring byte order in binary formats | Corrupted data across platforms | Explicit endianness at boundaries |
| Signed overflow checks after the fact in C | Removed by the optimizer | Builtins or pre-checks |
| Treating Java `byte` as unsigned | Negative values after widening | `b & 0xFF` |
| Careless field order in hot structs | Wasted memory and cache | Order fields largest to smallest |

## What comes next

Data is stored as bits; programs are too. Chapter 2 shows the instructions the CPU actually runs, how to read the assembly your compiler produces, and how function calls and system calls work at that level.

!!! summary "Chapter summary"
    - Memory is bytes; types are interpretations. Endianness decides byte order (little-endian on almost all CPUs, big-endian on the network).
    - Unsigned arithmetic is modulo 2ⁿ; signed integers use two's complement with an asymmetric range; overflow is undefined in C, wraps in Java/Go, panics in debug Rust.
    - IEEE 754 floats store sign, exponent and fraction; most decimals are rounded; precision shrinks as magnitude grows (doubles lose integers above 2⁵³).
    - Never use floats for money or `==` on computed floats; watch NaN, −0 and subnormals.
    - Alignment rules add padding; field order changes struct size; object headers make boxed values expensive.
    - Bit tricks (masks, power-of-two modulo, popcount) appear in hash tables, permissions, bitmaps and Bloom filters.

!!! exercise "Exercises"
    1. Write a program in your main language that prints the raw bits of `0.1`, `-0.0`, `NaN` and `1e-320` and explain each field.
    2. Find the smallest positive integer `n` such that `(float) n + 1 == (float) n`. Explain why.
    3. Sum the numbers `1/i` for i = 1 to 10 million in ascending order and in descending order using `float`. Explain why the results differ, then implement Kahan summation.
    4. Write a function that parses a big-endian 32-bit length prefix followed by a UTF-8 string from a byte buffer, in two languages.
    5. Reorder the fields of a struct with `char`, `int64`, `int16`, `char`, `int32` to minimize size; verify with `sizeof` and `pahole`.

!!! quiz "Quiz"
    1. What is the result of adding 1 to a signed 32-bit integer holding 2,147,483,647, and why is it undefined behaviour in C but defined in Java?
    2. Why can a 64-bit double represent every 32-bit integer exactly but not every 64-bit integer? What is JavaScript's `Number.MAX_SAFE_INTEGER`?
    3. A struct has fields `char a; int64 b; char c;`. What is its likely size on x86-64, and how would you reorder it?
    4. How many bytes does the UTF-8 encoding of "₹" take, and why does `"₹".length` in JavaScript return 1 while it is 3 bytes?
    5. Write an expression to test whether an unsigned integer `x` is a power of two.
