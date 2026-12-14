# Data: Bits, Bytes, Text and Formats

## Where we are

Chapter 2 showed that a computer only stores, computes on and moves numbers. This chapter shows how those numbers represent everything you care about: integers, prices, text in any language, files and images. These rules explain many real bugs, such as prices that are off by a fraction of a paisa and names that display as garbage characters.

Ideas this chapter uses:

- **Memory address**: every byte in RAM has a number (its address), and the CPU reads and writes bytes by address (Chapter 2).
- **File**: a named sequence of bytes kept by the operating system on disk.
- **Format**: an agreement about what the bytes in a file or message mean. The same bytes can be read as a number, as text or as part of an image, depending on the agreed format.

## The problem

Everything on a computer is numbers. But we work with text, images, JSON, and emojis. How do we get from numbers to "Hello 👋"? And why does a 4K video use more space than a text file? Knowing this helps you debug weird characters (`Ã©` instead of `é`), choose data formats, and estimate storage costs in system design.

## Bits and bytes

A **bit** is the smallest unit of data: a 0 or a 1. Physically it is something with two states — a voltage high or low, a magnet pointing one way or the other.

A **byte** is 8 bits. One byte can hold 2⁸ = 256 different values (0 to 255).

| Unit | Size | Rough example |
|---|---|---|
| 1 byte (B) | 8 bits | one English letter |
| 1 kilobyte (KB) | 1,000 bytes | a short text message |
| 1 megabyte (MB) | 1,000 KB | a high-quality photo (2–5 MB) |
| 1 gigabyte (GB) | 1,000 MB | about 1 hour of HD video |
| 1 terabyte (TB) | 1,000 GB | a laptop SSD |
| 1 petabyte (PB) | 1,000 TB | large company data warehouse |

!!! note "1000 or 1024?"
    Strictly, KB = 1000 bytes and KiB (kibibyte) = 1024 bytes. Operating systems and RAM often use 1024. For system design estimates, using 1000 is fine.

**Bits vs bytes in networking:** network speeds are measured in **bits** per second. A "100 Mbps" connection moves 100 mega*bits* per second = 12.5 mega*bytes* per second. Lowercase **b** = bits, uppercase **B** = bytes.

## Binary, decimal and hexadecimal

We count in **decimal** (base 10): digits 0–9. Computers use **binary** (base 2): digits 0 and 1.

```text
Decimal 13 in binary:
  13 = 8 + 4 + 0 + 1
     = 1×8 + 1×4 + 0×2 + 1×1
     = 1101 (binary)
```

**Hexadecimal** (base 16) uses digits 0–9 and A–F (A=10 ... F=15). One hex digit = exactly 4 bits, so one byte = exactly 2 hex digits. That is why programmers love hex: it is a short way to write bytes.

```text
Byte 1111 1111 (binary) = 255 (decimal) = FF (hex)
Color #FF8800 = red FF (255), green 88 (136), blue 00 (0) = orange
```

You will see hex in colors (`#2f5bea`), memory addresses (`0x7ffeefbff5c8`), hashes (`a94a8fe5ccb19ba6...`), and UUIDs.

## Integers and floating-point numbers

- **Integers** are whole numbers. A 32-bit integer can store about −2.1 billion to +2.1 billion. A 64-bit integer goes up to about 9.2 × 10¹⁸.
- **Floating-point** numbers store decimals in a scientific-notation style (a sign, a fraction, and an exponent). Most languages use 64-bit "double" floats (IEEE 754).

!!! warning "Floats are not exact"
    In JavaScript (and most languages): `0.1 + 0.2` gives `0.30000000000000004`.
    This is because 0.1 cannot be stored exactly in binary, just like 1/3 cannot be written exactly in decimal (0.3333...).
    **Never store money as floats.** Store money as integers in the smallest unit (paise, cents): ₹10.50 → `1050`. Or use a decimal type in your database (`NUMERIC`/`DECIMAL`).

!!! warning "Integer overflow and IDs"
    In JavaScript, normal numbers are 64-bit floats, so integers are only exact up to 2⁵³ − 1 (9,007,199,254,740,991). Some systems (like Twitter/X) use 64-bit IDs larger than this. If you parse them as numbers in JS, they get rounded and break. That is why many APIs send big IDs as **strings**.

!!! challenge "Checkpoint: convert by hand"
    Without a calculator: convert decimal 200 to binary and to hexadecimal; convert hex `0x1F4` to decimal; and compute how many bytes are in 3 KB of data if 1 KB = 1,024 bytes. You are ready to continue if you can also explain in one sentence why `0.1 + 0.2` is not exactly `0.3` in JavaScript.

## Text: characters, Unicode and UTF-8

The computer stores text as numbers. A **character encoding** is the agreed mapping between numbers and characters.

### ASCII (1963)

ASCII maps 128 characters (English letters, digits, punctuation, control characters) to numbers 0–127. `A` = 65, `a` = 97, `0` = 48, space = 32, newline = 10. One byte per character. But it has no room for Hindi, Chinese, Arabic, emojis...

### Unicode

**Unicode** is one giant list giving every character in every writing system a unique number called a **code point**, written like `U+0041` (A), `U+0905` (अ), `U+1F44B` (👋). There are over 150,000 characters defined.

Unicode says *which number* each character is. It does not say *how to store* that number in bytes. That is the job of an encoding.

### UTF-8

**UTF-8** is the encoding the web uses (over 98% of websites). It stores each code point in 1 to 4 bytes:

| Code point range | Bytes | Examples |
|---|---|---|
| U+0000 – U+007F | 1 | English letters (same as ASCII!) |
| U+0080 – U+07FF | 2 | é, ñ, Greek, Arabic |
| U+0800 – U+FFFF | 3 | Hindi, Chinese, Japanese |
| U+10000 – U+10FFFF | 4 | emojis 👋, rare scripts |

UTF-8 is backward compatible with ASCII, which is a big reason it won.

!!! example "Why you see Ã© instead of é"
    `é` in UTF-8 is two bytes: `C3 A9`. If a program wrongly reads those bytes as Latin-1 (a one-byte encoding), it shows two characters: `Ã` (C3) and `©` (A9). This is called **mojibake**. The fix: make sure every layer (database, server, HTML `<meta charset="utf-8">`, HTTP `Content-Type: text/html; charset=utf-8`) agrees on UTF-8.

!!! warning "String length is tricky"
    In JavaScript, `"👋".length` is `2`, not 1, because JS strings use UTF-16 internally and this emoji needs two 16-bit units. Some emojis like 👨‍👩‍👧 are several code points joined together. If you limit usernames to "20 characters", be clear whether you mean bytes, code units, code points, or visible characters (called **grapheme clusters**).

## Common data formats

When programs exchange data, they need an agreed format. This is called **serialization** (turning data into bytes) and **deserialization** (turning bytes back into data).

### JSON (JavaScript Object Notation)

The most common format on the web for APIs.

```json
{
  "id": 42,
  "name": "Asha",
  "email": "asha@example.com",
  "tags": ["admin", "beta"],
  "active": true,
  "manager": null
}
```

- Types: string, number, boolean, null, array, object. **No dates** (send them as ISO 8601 strings: `"2026-11-28T10:15:00Z"`), **no comments**.
- Human readable, easy to debug. A bit large and slow compared to binary formats.

### Other formats you will meet

| Format | What it is | Where used |
|---|---|---|
| **YAML** | Indentation-based, human-friendly config | Kubernetes, GitHub Actions, Docker Compose |
| **TOML** | Simple config format | Rust (Cargo), Python (pyproject.toml) |
| **XML** | Tag-based, verbose | Older enterprise systems, SOAP, RSS, SVG |
| **CSV** | Comma-separated rows | Spreadsheets, data exports |
| **Protocol Buffers (protobuf)** | Compact binary with a schema | gRPC, Google, high-performance services |
| **MessagePack / Avro** | Compact binary | Caches, Kafka, data pipelines |
| **Parquet** | Columnar binary file | Analytics, data lakes |

!!! simple "In simple words"
    Text formats (JSON, YAML) are easy for humans. Binary formats (protobuf, Parquet) are smaller and faster for machines. Start with JSON; switch to binary only when you measure that size or speed is a real problem.

## Images, audio and video (briefly)

- An **image** is a grid of pixels; each pixel is a color, often 3 bytes (red, green, blue) or 4 (with alpha/transparency). A 1920×1080 image raw = 1920 × 1080 × 3 ≈ 6.2 MB. Formats like **JPEG**, **WebP** and **AVIF** compress this to maybe 100–400 KB. **PNG** compresses without losing quality (lossless). **SVG** is not pixels at all; it is a text description of shapes (vector), so it scales to any size.
- **Audio** is a list of samples (e.g., 44,100 per second). MP3, AAC and Opus compress it.
- **Video** is many images per second plus audio. Codecs like H.264, H.265, VP9 and AV1 compress it heavily by storing only *differences* between frames.

This matters a lot for frontend performance (Book 04): images are often the heaviest part of a web page.

## Compression

**Compression** makes data smaller by removing repetition.

- **Lossless** (gzip, Brotli, zstd, PNG): you get back exactly the original bytes. Used for text, code, JSON.
- **Lossy** (JPEG, MP3, AV1): throws away details humans barely notice. Much smaller.

Web servers compress text responses with **gzip** or **Brotli**, often making HTML/JS/CSS 70–90% smaller.

## Hashing (a preview)

A **hash function** turns any data into a fixed-size "fingerprint". Same input → same output, always. Tiny change in input → completely different output.

```text
SHA-256("hello") = 2cf24dba5fb0a30e26e83b2ac5b9e29e1b161e5c1fa7425e73043362938b9824
SHA-256("hellp") = 7c6a3a9... (completely different)
```

Hashes are used for: checking file integrity, caching keys, Git commit IDs, distributing data across servers (Book 06), and storing passwords (with special slow hashes like bcrypt or Argon2 — Book 09).

Hashing is **one-way**: you cannot turn the hash back into the input. That is different from **encryption**, which is two-way with a key.

## Summary

## What comes next

You now know how text, numbers and files become bytes. The next problem is moving those bytes from one computer to another across the world, reliably, even when parts of the network lose data. Chapter 4 explains packets, IP addresses, ports and TCP.

!!! summary "Chapter summary"
    - Bit = 0/1. Byte = 8 bits. Network speeds use bits; file sizes use bytes.
    - Hex is a short way to write bytes (2 hex digits = 1 byte).
    - Floats are not exact: never use them for money.
    - Unicode gives each character a number; UTF-8 stores those numbers in 1–4 bytes. Use UTF-8 everywhere.
    - JSON is the default API format; binary formats are for performance.
    - Images and video are big; compression is essential.
    - Hashes are fixed-size fingerprints; one-way.

!!! exercise "Exercises"
    1. Convert 200 to binary and hex by hand. Check with `printf '%x\n' 200` in a terminal.
    2. In a browser console, run `0.1 + 0.2`, `"👋".length`, and `[..."👋"].length`. Explain each result.
    3. A 4000×3000 photo with 3 bytes per pixel: how big is it uncompressed?
    4. Write a JSON object describing a book (title, authors list, year, price in paise, available).

!!! quiz "Quiz"
    1. How many bytes does the string `héllo` take in UTF-8? How many does `👋` take, and what does JavaScript's `"👋".length` return? Explain the difference.
    2. An app stores a price of ₹19.99 as a floating-point number and multiplies by 3. Why might the result display as 59.970000000000006, and how should prices be stored instead?
    3. The CSS colour `#2563EB` is three bytes: red, green, blue. What is the red value in decimal?
    4. Your internet plan is "100 Mbps". What is the minimum time to download a 50 MB file, ignoring overheads? Show the unit conversion.
    5. A database leak exposes SHA-256 hashes of user passwords. Can the attacker reverse the hashes? Explain why fast hashes are still dangerous for passwords.
