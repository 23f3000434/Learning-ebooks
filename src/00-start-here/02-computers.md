# How a Computer Really Works

## Where we are

Chapter 1 explained how to use the library. Now we start at the bottom: the physical machine. Every later topic (web pages, databases, cloud servers) is a program running on a computer like this one, so the costs you learn here (how long memory, disk and network take) explain almost every performance problem you will meet.

Ideas this chapter uses:

- **Program**: a file of instructions. Running it means the computer carries out those instructions one after another.
- **Binary**: computers store everything as 0s and 1s. Chapter 3 explains this in detail; for now, accept that instructions and data are both just numbers.
- **Nanosecond (ns), microsecond (µs), millisecond (ms)**: 1 ns = one billionth of a second; 1 µs = 1,000 ns; 1 ms = 1,000 µs. A modern CPU does a simple operation in under 1 ns.

## The problem: code feels like magic

When you write `print("hello")` and press Enter, the word appears. Where did it go? What did the computer do? If you do not know, then later things like "this code is slow", "the server ran out of memory", or "this request is CPU-bound" will feel like magic too. Engineers who understand the machine make better decisions. So we start at the bottom.

## First principle: a computer only does three things

A computer, at the lowest level, does only three things:

1. **Stores numbers** (memory and storage).
2. **Does simple math and comparisons on numbers** (the CPU).
3. **Moves numbers from one place to another** (between CPU, memory, disk, network, screen).

Everything else — videos, games, websites, AI — is built by doing those three things billions of times per second. Text is numbers. Images are numbers. Sound is numbers. Your code is numbers.

## The main parts

```text
          +----------------------------------------------+
          |                    CPU                       |
          |  [Core 1] [Core 2] [Core 3] ... [Core N]     |
          |  registers + L1/L2/L3 cache (tiny, fastest)  |
          +----------------------+-----------------------+
                                 |
                          +------+------+
                          |  RAM (memory)|   fast, temporary, GBs
                          +------+------+
                                 |
          +-------------+--------+--------+---------------+
          |  SSD / Disk |   Network card  |  GPU, screen  |
          | slow, lasts |  talks to other |  keyboard ... |
          |  forever    |   computers     |               |
          +-------------+-----------------+---------------+
```

### The CPU (Central Processing Unit)

The CPU is the part that **executes instructions**. An instruction is a tiny command like "add these two numbers", "compare these two numbers", "copy this number from memory into a register", or "if the last comparison was equal, jump to instruction #500".

- A **core** is one independent worker inside the CPU. A CPU with 8 cores can run 8 streams of instructions at the same time.
- **Clock speed** (for example 3.5 GHz) means about 3.5 billion ticks per second. Roughly, a core can do a few simple instructions per tick.
- **Registers** are a handful of tiny storage slots inside the core. The CPU can only do math on values in registers.
- **Cache** (L1, L2, L3) is small, very fast memory on the CPU chip. It keeps copies of data recently used from RAM, because going to RAM is slow compared to the CPU.

### RAM (Random Access Memory)

RAM is the computer's **working memory**. Programs and the data they are using live here while they run.

- It is fast (around 100 nanoseconds to read).
- It is **volatile**: when power goes off, everything in RAM is lost.
- It is limited: a laptop might have 16 GB; a server might have 64 GB to several TB.

When people say "the server ran out of memory" they mean RAM was full.

### Storage (SSD / HDD)

Storage keeps data **permanently**, even without power. Your files, your database files, your installed programs.

- **SSD** (solid-state drive): no moving parts, fast (tens to hundreds of microseconds per read).
- **HDD** (hard disk drive): spinning disk, much slower (milliseconds per random read). Still used for cheap bulk storage.

### Network card

Lets the computer send and receive data to and from other computers. Network calls are **much** slower than memory: a request to a server in the same city might take 1–5 milliseconds; to another continent, 100–200 ms.

### GPU (Graphics Processing Unit)

A processor with thousands of small cores designed to do the *same* math on many numbers at once. Originally for graphics; now essential for AI, because neural networks are huge piles of the same multiply-and-add operations.

## Latency numbers every engineer should know

This table is one of the most important things in this library. Nearly every performance and system design decision comes from it.

| Operation | Approximate time | Relative (if L1 = 1 second) |
|---|---|---|
| L1 cache read | 1 ns | 1 second |
| L2 cache read | 4 ns | 4 seconds |
| RAM read | 100 ns | ~1.5 minutes |
| Read 1 MB sequentially from RAM | ~10 µs | ~3 hours |
| SSD random read | 16–100 µs | ~4–28 hours |
| Read 1 MB sequentially from SSD | ~50–200 µs | ~1–2 days |
| Network round trip, same data center | ~0.5 ms | ~6 days |
| HDD random seek | ~2–10 ms | ~1–4 months |
| Network round trip, India → USA | ~200 ms | ~6 years |

(ns = nanosecond = one billionth of a second; µs = microsecond = one millionth; ms = millisecond = one thousandth.)

!!! simple "In simple words"
    Memory is fast. Disk is slower. Network is much slower. Network across the world is very, very slow. Almost all optimization is about **doing fewer slow things** — fewer network calls, fewer disk reads — or **moving data closer** to where it is needed (that is what caching is).

!!! example "Why this matters"
    Suppose a web page makes 20 database calls one after another, and each call takes 2 ms of network time. That is 40 ms just waiting. If you combine them into 1 call, it is 2 ms. You did not change any "algorithm"; you just respected the latency table.

!!! challenge "Checkpoint: read your own machine"
    Open your system's activity monitor (Task Manager on Windows, Activity Monitor on macOS, `top` on Linux). Write down: how many CPU cores you have, how much RAM is installed and how much is in use, and the name of the process using the most memory. You are ready to continue if you can explain, using the latency table, why opening a file from SSD the first time is slower than opening it the second time.

## The operating system (OS)

The **operating system** (Linux, macOS, Windows, Android, iOS) is the program that manages the hardware and lets other programs share it safely. It does four big jobs:

1. **Process management.** Decides which program runs on which CPU core and for how long.
2. **Memory management.** Gives each program its own memory space and stops programs from reading each other's memory.
3. **File system.** Organizes storage into files and folders.
4. **Device and network access.** Programs ask the OS to read the keyboard, write to the screen, or send network data. These requests are called **system calls** (syscalls).

The core of the OS is called the **kernel**. Your programs run in **user space**; the kernel runs in **kernel space** with full power over the hardware.

### Processes

A **process** is a running program. When you start a web server, the OS creates a process for it. Each process has:

- Its own memory space (it cannot see other processes' memory).
- A **PID** (process ID), a number that identifies it.
- One or more threads.
- Open files and network connections (each is identified by a number called a **file descriptor**).

On Linux or macOS you can see processes with:

```bash
ps aux | head        # list processes
top                  # live view of CPU and memory use (press q to quit)
```

### Threads

A **thread** is a single sequence of instructions running inside a process. A process can have many threads, and they **share** the same memory.

- **Advantage:** threads can work in parallel on different CPU cores and share data easily.
- **Danger:** if two threads change the same data at the same time, you get bugs called **race conditions**.

!!! example "A race condition"
    Two threads both run `count = count + 1` where `count` starts at 5.
    Thread A reads 5. Thread B reads 5. Thread A writes 6. Thread B writes 6.
    The answer should be 7, but it is 6. One update was lost.
    The fix is a **lock** (also called a mutex): only one thread can enter that piece of code at a time.

### Concurrency vs parallelism

These two words are often confused. They are different:

- **Concurrency** = dealing with many things at once (switching between them). One cook making three dishes, stirring one, then chopping for another.
- **Parallelism** = doing many things at the exact same moment. Three cooks, each making one dish.

You can have concurrency on a single core (the OS switches between tasks very fast). Parallelism needs multiple cores.

### I/O-bound vs CPU-bound

- A task is **CPU-bound** if it spends most of its time computing (resizing images, encrypting, training models). More CPU = faster.
- A task is **I/O-bound** if it spends most of its time *waiting* for input/output (database, network, disk). Most web servers are I/O-bound: they wait on the database much more than they compute.

This distinction decides how you scale. For I/O-bound work, one thread can handle thousands of requests if it does not sit idle while waiting (this is what **async** programming and Node.js's event loop do). For CPU-bound work, you need more cores or more machines.

## How code becomes something the CPU can run

The CPU only understands **machine code**: binary instructions specific to its type (x86-64 for most Intel/AMD, ARM64 for Apple M-series chips, phones, and AWS Graviton servers).

There are three main ways your code gets turned into machine code:

1. **Compiled ahead of time** (C, C++, Rust, Go). A **compiler** turns source code into a machine-code file *before* running. Fast at runtime.
2. **Interpreted** (classic Python, Ruby). An **interpreter** program reads your code and performs it step by step. Easier and flexible, but slower.
3. **Just-In-Time (JIT) compiled** (JavaScript in V8, Java, C#). Code starts interpreted, and the engine compiles the "hot" parts (code that runs a lot) into machine code while running. Gets close to compiled speed.

JavaScript in your browser runs in an engine (V8 in Chrome, SpiderMonkey in Firefox, JavaScriptCore in Safari). Node.js is V8 taken out of the browser so it can run on servers.

## Memory inside a program: stack and heap

When your program runs, its memory is split into regions. The two you will hear about most:

- **Stack.** Stores function calls and their local variables. Very fast. Each function call adds a "frame"; returning removes it. Limited size. Infinite recursion fills it and causes a **stack overflow**.
- **Heap.** Stores data whose size or lifetime is not known in advance (objects, arrays, strings). Bigger, a bit slower to manage.

In languages like JavaScript, Python, Java and Go, a **garbage collector (GC)** automatically frees heap memory that is no longer reachable. In C and C++ you free it yourself. Rust uses ownership rules checked at compile time.

!!! warning "Memory leak"
    A **memory leak** is when your program keeps references to data it no longer needs, so the garbage collector cannot free it. Memory grows until the program crashes. Common cause in web apps: adding items to a global array or map on every request and never removing them.

## Summary

## What comes next

You now know that a computer stores, computes and moves numbers, and that the operating system manages programs, memory and files. But what do those numbers actually look like, and how does a sequence of bits become text, an image or a price? Chapter 3 answers that.

!!! summary "Chapter summary"
    - A computer stores numbers, computes on numbers, and moves numbers.
    - CPU executes instructions; RAM is fast temporary memory; SSD is slow permanent storage; network is slowest.
    - Know the latency table. Optimization is mostly avoiding slow operations.
    - The OS manages processes (running programs), threads (paths of execution inside a process), memory, files and devices.
    - Concurrency = juggling many tasks; parallelism = doing many at the same instant.
    - Web servers are usually I/O-bound; that is why async programming matters.
    - Code is compiled, interpreted, or JIT-compiled into machine code.
    - Stack = function calls; heap = objects; garbage collectors clean the heap.

!!! exercise "Exercises"
    1. Open `top` (macOS/Linux) or Task Manager (Windows). Find the process using the most memory. What is its PID?
    2. In your own words, explain why a network call is slower than a memory read.
    3. A server handles requests that each wait 50 ms for a database and compute for 1 ms. Is it CPU-bound or I/O-bound? What would help it handle more requests?
    4. Write down the race condition example with three threads instead of two. What wrong answers are possible?

!!! quiz "Quiz"
    1. An API endpoint makes 20 database queries one after another. Each query takes 2 ms (mostly network round trip), and the endpoint uses 1 ms of CPU in total. Estimate its latency. Is it CPU-bound or I/O-bound, and what single change would help most?
    2. Two threads each add 1 to a shared counter 1,000,000 times, with no lock. The final value is 1,374,522 instead of 2,000,000. Explain exactly how increments get lost.
    3. A Node.js server running on one CPU core keeps 1,000 client connections open and answers them all. Is that concurrency, parallelism, or both? Justify.
    4. A recursive function that calls itself 100,000 levels deep crashes with "stack overflow", but creating an array of 100,000 numbers is fine. Why?
    5. A Java service is slower on its first 1,000 requests after a deploy than afterwards, with no change in traffic. Give the most likely reason, using this chapter's terms.
