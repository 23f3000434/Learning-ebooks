# How to Use This Library

## Where we are

This is the first chapter of the whole library, so nothing is assumed. You do not need to know how to program yet. You need a computer, a few hours a week, and the willingness to type things out and break them.

How this book is built. Each chapter answers one question about the machine and the network that every later book relies on:

- Chapter 2: what a computer physically does when it runs code (CPU, memory, disk, operating system).
- Chapter 3: how everything (numbers, text, images) is stored as bits and bytes.
- Chapter 4: how two computers send those bytes to each other (packets, IP, TCP).
- Chapter 5: how a name like `example.com` becomes a machine's address (DNS).
- Chapter 6: the request/response language that browsers and servers speak (HTTP and HTTPS).
- Chapter 7: the full journey of one web page, combining Chapters 2–6.
- Chapter 8: how real systems are split into parts, and which engineers build each part.
- Chapters 9–11: the tools you use every day (terminal, Git, editor and debugger).
- Chapter 12: the data structures and algorithms that make programs fast.
- Chapter 13: the roadmap for the rest of the library.

Ideas this chapter uses:

- **Book**: one PDF in this library, focused on one area (for example, Book 05 is backend).
- **Checkpoint**: a hands-on task in the middle of a chapter. If you can complete it, you understood the first half.
- **Quiz**: five harder questions at the end of each chapter. Answers with reasoning are in the last chapter of each book.

## Who this library is for

This library is for someone who is starting from zero, or close to zero, and wants to become a strong software engineer. By the end you should be able to:

- Build frontends (what users see in the browser).
- Build backends (servers, APIs, databases).
- Design systems that serve millions of users.
- Make them fast (optimization).
- Deploy them on your own server and on the cloud (AWS and others).
- Keep them secure.
- Add AI features and AI agents to them.
- Work as a **Forward Deployed Engineer** (an engineer who works directly with customers to make software succeed in the real world).
- Pass interviews for all of these roles.

You do not need a computer science degree. You need patience, a computer, and the habit of building things.

## How the books are arranged

| Book | Topic | Read after |
|---|---|---|
| 00 | Foundations: computers, internet, web, terminal, Git | — |
| 01 | Frontend Foundations: HTML, CSS, JavaScript, TypeScript | 00 |
| 02 | Modern Frontend Engineering: React, Next.js, testing | 01 |
| 03 | Frontend System Design | 02 |
| 04 | Frontend Performance & Optimization | 02 |
| 05 | Backend Foundations: APIs, databases, auth | 00, 01 |
| 06 | Backend System Design | 05 |
| 07 | Backend Performance & Optimization | 05 |
| 08 | Deployment & DevOps: servers, Docker, AWS, Kubernetes | 05 |
| 09 | Security | 05, 08 |
| 10 | AI Engineering | 05 |
| 11 | Agentic Workflows | 10 |
| 12 | Best Practices for Building Projects | any time |
| 13 | Projects: Beginner to Production | alongside all books |
| 14 | Forward Deployed Engineering | 05, 08, 10 |
| 15A–C | Interview Question Banks | when preparing |

**Part II — the computer-science and engineering core.** Part I teaches you to build and ship products. Part II teaches what is underneath them, in depth, so you can reason about any system rather than only the ones you have seen:

| Book | Topic | Read after |
|---|---|---|
| 16 | Computer Architecture: CPUs, caches, memory, SIMD, GPUs | 00 |
| 17 | Operating Systems: processes, scheduling, virtual memory, file systems, I/O | 16 |
| 18 | Linux and the Command Line | 00, 17 |
| 19 | Computer Networks in Depth | 00, 17 |
| 20 | Data Structures and Algorithms in Depth | 00 |
| 21 | Database Internals | 05, 17, 20 |
| 22 | Distributed Systems in Depth | 06, 19, 21 |
| 23 | Concurrency and Parallel Programming | 16, 17 |
| 24 | Systems Programming with C and Rust | 16, 17 |
| 25 | Compilers and Language Implementation | 20, 24 |
| 26 | Java and the JVM in Depth | 23 |
| 27 | Software Design and Architecture | 05, 06 |
| 28 | Big Data and Data Engineering | 21, 22 |
| 29 | UI/UX Design for Engineers | 01, 02 |
| 30 | Mathematics for Computer Science | any time |
| 31 | Machine Learning and Deep Learning Foundations | 30 |
| 32 | Kubernetes, Cloud Architecture and SRE | 08, 19, 22 |

You can read them in order. If you are in a hurry for one topic, read Book 00 first, then jump.

## How each chapter is written

Every chapter follows the same pattern:

1. **The problem.** Why does this thing exist? What goes wrong without it?
2. **The first principle.** The smallest true idea everything else is built on.
3. **How it works.** Step by step, with exact terms.
4. **Example.** Real code or real commands you can run.
5. **Common mistakes.** What beginners (and seniors) get wrong.
6. **Summary and exercises.**

You will see boxes like these:

!!! simple "In simple words"
    A short, plain explanation of a hard idea.

!!! tip "Tip"
    A practical trick that saves time.

!!! warning "Common mistake"
    Something people often get wrong.

!!! example "Example"
    A worked example.

!!! exercise "Exercise"
    Something you should do yourself. Do not skip these. Reading is not learning; doing is learning.

## What "first principles" means

A **first principle** is a basic fact that you cannot break down further. Thinking from first principles means: instead of memorizing "use Redis for caching", you ask *why* caching helps (reading from memory is ~100,000 times faster than reading from a far-away disk over a network), and then the decision to use Redis becomes obvious — and you also know when *not* to use it.

In this library, we always try to go down to the base fact, then build up. When you understand the base fact, you can solve problems you have never seen before. That is what separates a strong engineer from someone who copies tutorials.

!!! challenge "Checkpoint: set up your learning system"
    Before reading further, create a folder called `learning` on your computer with one file per book (`book-00.md`, ...). In `book-00.md`, write three sentences: what you want to be able to build in 12 months, how many hours per week you will study, and which days. You are ready to continue if you can name, without looking, the order of the first five books and what each one is about.

## How to actually learn (the method)

Most people fail at learning programming because they only read and watch. Use this loop:

1. **Read** a section once, quickly.
2. **Type** the example yourself. Do not copy-paste. Typing forces your brain to notice details.
3. **Break** it on purpose. Change a value, delete a line. See what error you get. Errors teach you how the system works.
4. **Explain** it out loud, or write three sentences about it, as if teaching a friend. If you cannot explain it simply, you do not understand it yet.
5. **Build** something small that uses it, without looking at the example.
6. **Review** after 1 day, 1 week, 1 month (spaced repetition).

!!! tip "The 20-minute rule"
    When stuck, try for 20 minutes on your own (read the error, search, experiment). After 20 minutes, ask for help (a friend, a forum, an AI assistant). Before 20 minutes you learn by struggling; after 20 minutes you are mostly wasting time.

## Using AI assistants while learning

In 2026, AI coding assistants are everywhere. Use them well:

- **Good use:** "Explain this error message." "Explain this code line by line." "Give me 5 practice problems on closures." "Review my code and tell me what is wrong, but do not fix it."
- **Bad use:** Asking the AI to write a whole project you do not understand. You will not learn, and in interviews and real jobs you will be stuck.

A good rule: **you must be able to explain every line of code you commit.** If the AI wrote a line and you cannot explain it, stop and learn it.

## Setting expectations

Becoming job-ready takes most people **9–18 months** of steady work (2–4 hours a day). Becoming senior takes years of real projects. That is normal. Every expert was once confused by the same things you will be confused by.

## What comes next

You now know how the library is arranged and how to study it. The next question is the most basic one in computing: what does a computer actually do when it "runs" your code? Chapter 2 answers that by looking at the CPU, memory, storage and the operating system, and at the latency numbers that explain why some programs are fast and others slow.

!!! summary "Chapter summary"
    - The library goes from foundations → frontend → backend → system design → performance → deployment → security → AI → agents → best practices → projects → FDE → interviews.
    - Part II (Books 16–32) goes deep into the computer-science core: architecture, operating systems, Linux, networks, algorithms, databases, distributed systems, concurrency, systems programming, compilers, the JVM, software design, big data, UI/UX, mathematics, machine learning, and Kubernetes/SRE.
    - Every chapter starts with *why*, then *how*, then *examples*.
    - Learn by typing, breaking, explaining, building and reviewing.
    - Use AI as a teacher, not as a replacement for your brain.

!!! quiz "Quiz"
    1. You want to learn backend development as fast as possible. Using the "Read after" column, list the books you must read before Book 06 (Backend System Design), in order.
    2. A friend says: "I read the whole chapter, so I understand it." Using the learning method in this chapter, describe two things they should do before they can claim that.
    3. You used an AI assistant to write a 40-line function that works. According to this chapter's rule, what must be true before you commit it?
    4. Which book would you read to understand why a database query becomes slow as a table grows, and which earlier books does it depend on?
    5. Studying 2 hours a day, 5 days a week, how many weeks does the "9–18 months" estimate correspond to at the lower bound, and roughly how many study hours is that?
