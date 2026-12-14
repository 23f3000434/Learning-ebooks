# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How to Use This Library

**Checkpoint.** There is no single answer. The test is recall: Book 00 Foundations, Book 01 Frontend Foundations, Book 02 Modern Frontend, Book 03 Frontend System Design, Book 04 Frontend Performance.

1. Book 00 → Book 01 → Book 05 → Book 06. Book 05 needs 00 and 01; Book 06 needs 05.
2. They should (a) type and run the examples themselves and break them on purpose, and (b) explain the idea in their own words or build something small with it. Reading alone produces recognition, not the ability to use the idea.
3. You must be able to explain every line of it. If any line is unclear, stop and learn what it does before committing.
4. Book 07 (Backend Performance) for practical query tuning, and Book 21 (Database Internals) for why. Book 21 depends on Books 05, 17 and 20 (backend basics, operating systems, data structures).
5. 9 months ≈ 39 weeks. At 10 hours a week that is about 390 hours; at the 2–4 hours/day rate in the chapter it is 390–1,100+ hours. The point: job-readiness takes hundreds of hours of practice, not a few weekends.

## How a Computer Really Works

**Checkpoint.** The first read must come from SSD (about 16–100 µs or more); the operating system then keeps the file's data in RAM (the page cache), so the second read is served from memory, which is roughly 1,000 times faster.

1. About 20 × 2 + 1 = 41 ms. It is I/O-bound: 40 of the 41 ms are spent waiting. Combining the 20 queries into one (or running independent ones in parallel) would help most; making the CPU code faster could save at most 1 ms.
2. "Add 1" is three steps: read the value, add 1, write it back. If both threads read 500 at the same time, both write 501, and one increment is lost. This is a race condition; a lock (or an atomic instruction) makes the three steps happen as one.
3. Concurrency only. One core runs one thing at a time; the server makes progress on many connections by switching between them while each one waits for the network. Parallelism needs several cores running at the same instant.
4. Each function call puts a stack frame on the stack, and the stack has a small fixed size (often 1–8 MB). 100,000 frames exceed it. The array lives on the heap, which can grow to gigabytes.
5. The JIT compiler. The JVM first interprets the code, then compiles frequently used methods to optimised machine code. Until that happens ("warm-up"), requests run slower.

## Data: Bits, Bytes, Text and Formats

**Checkpoint.** 200 = `11001000` in binary = `0xC8`. `0x1F4` = 1×256 + 15×16 + 4 = 500. 3 KB = 3,072 bytes. `0.1` and `0.2` have no exact binary floating-point representation, so their stored values are a tiny bit off and the sum is `0.30000000000000004`.

1. `héllo` is 6 bytes: `h`, `l`, `l`, `o` take 1 byte each and `é` (U+00E9) takes 2. `👋` (U+1F44B) takes 4 bytes in UTF-8. JavaScript strings count UTF-16 code units, and characters above U+FFFF need two of them, so `.length` is 2.
2. 19.99 cannot be stored exactly in binary floating point; the stored value is slightly different, and multiplication exposes the error. Store money as integers in the smallest unit (1999 paise) or use a decimal type (`NUMERIC` in SQL).
3. `0x25` = 2×16 + 5 = 37.
4. 50 MB = 50 × 8 = 400 megabits. 400 Mb ÷ 100 Mb/s = 4 seconds at minimum.
5. A hash is one-way, so it cannot be reversed directly. But SHA-256 is fast: an attacker can hash billions of guesses per second on GPUs and compare. Passwords need slow, salted hashes (bcrypt, scrypt, Argon2), covered in Book 05 and Book 09.

## Networks: How Computers Talk

**Checkpoint.** The private address (for example `192.168.1.x`) identifies your machine inside your home network; your router uses NAT to share one public address among all devices. Ping measures the round-trip time to the server and back.

1. One way: 12,000 ÷ 200,000 = 0.06 s = 60 ms, so the round trip is at least 120 ms. Four round trips take at least 480 ms before the first byte, before any server processing. This is why CDNs place servers near users.
2. No. `192.168.x.x` is a private range that is not routed on the public internet. NAT on your router rewrites outgoing packets to use the router's public IP and remembers the mapping so replies come back; unsolicited incoming connections have no mapping and are dropped (unless you configure port forwarding).
3. The second fails with "address already in use" (`EADDRINUSE`). A port on an address can be bound by only one listening socket, so the OS knows which program receives incoming connections.
4. UDP (or a protocol built on it, such as WebRTC's). TCP would retransmit the lost packet and hold back all later data until it arrives; by then the audio is too old to be useful and the call stutters. It is better to skip the lost packet.
5. TCP delivers bytes in order, so all three files stall until the lost packet is retransmitted: head-of-line blocking. QUIC (used by HTTP/3) runs streams independently over UDP, so only the stream that lost the packet waits.

## DNS: Turning Names into IP Addresses

**Checkpoint.** Your resolver cached the answer during the first run; the second run shows the remaining lifetime of that cached copy, which counts down until it expires and is fetched again.

1. Lower the TTL to about 300 seconds at least 24 hours before the move (the old 86,400-second TTL must expire from caches first). At 10:00 change the A record; caches refresh within about 5 minutes. Keep the old server running for a while for clients that ignore TTLs, then raise the TTL again.
2. No. The DNS standard forbids a CNAME alongside other records at the same name, and the apex must have SOA and NS records. Providers offer ALIAS/ANAME (or "CNAME flattening"), which resolve the target and return A/AAAA records.
3. Browser cache → operating system cache (stub resolver) → recursive resolver (ISP, 1.1.1.1 or 8.8.8.8) → root name server (refers to `.in`) → `.in` TLD server (refers to `example.in`'s name servers) → authoritative server (returns the record). The recursive resolver caches each answer.
4. SPF (which servers may send mail for the domain), DKIM (a signature proving the message was not altered and came from the domain), and DMARC (the policy for receivers when SPF/DKIM fail, plus reporting).
5. `www.example.com` is an alias. The resolver followed the CNAME to `example.netlify.app`, looked that name up, and returned its A record. The final IP comes from the target name.

## HTTP and HTTPS: The Language of the Web

**Checkpoint.** The request line is like `GET / HTTP/2`; `Host: example.com` names the site; the status line shows `200`. The second request returns `404 Not Found` because the path does not exist.

1. GET, PUT and DELETE are idempotent (also HEAD and OPTIONS); POST is not, and PATCH is not guaranteed to be. After a timeout the client does not know whether the server acted; retrying an idempotent request is safe, but retrying a POST may create a duplicate order unless you use an idempotency key (Book 05).
2. 403: the user is authenticated but not allowed. 401 means "not authenticated". If the load balancer cannot connect or gets an invalid response, it is 502 Bad Gateway; 504 Gateway Timeout means it connected but the upstream did not answer in time.
3. The hash in the file name changes whenever the content changes, so a cached copy can never be stale; caching it for a year is safe. `index.html` keeps the same URL across deploys; caching it for a year would keep users on old HTML pointing to old scripts. HTML should use `no-cache` (revalidate) or a short max-age.
4. Yes. The origins differ (different host), and `Content-Type: application/json` is not one of the "simple" content types, so the browser first sends an `OPTIONS` preflight and only sends the POST if the server's CORS headers allow it.
5. `HttpOnly`: JavaScript cannot read the cookie, so an XSS bug cannot steal it. `Secure`: sent only over HTTPS, so it cannot be read on an unencrypted connection. `SameSite=Lax`: not sent on cross-site sub-requests such as a form POST from another site, which blocks most CSRF attacks.

## What Happens When You Type a URL and Press Enter

**Checkpoint.** On a distant server, connection and SSL phases are often each about one RTT; on a slow backend, "waiting (TTFB)" dominates. The phases map to the DNS, TCP, TLS and request/response steps in the chapter.

1. Scheme `https`, host `shop.com`, port `8443`, path `/cart`, query `id=7`, fragment `reviews`. The fragment stays in the browser.
2. TCP handshake 200 ms + TLS 1.3 handshake 200 ms + HTTP request and response 200 ms + 50 ms server time ≈ 650 ms. QUIC combines the transport and TLS handshakes into one round trip, so about 200 + 200 + 50 = 450 ms (less again on a repeat visit with 0-RTT).
3. The parser stops at the script tag, downloads the script (at least one round trip) and runs it before continuing, because the script might change the document. Nothing below it is rendered until then. `defer` downloads in parallel and runs after parsing.
4. Hydration: the HTML arrived and was painted, but the JavaScript that attaches event handlers had not finished downloading and running.
5. The back/forward cache (bfcache) kept the whole page in memory, including JavaScript state. The HTTP cache stores only responses (files), so a page restored from it must be parsed and run again.

## The Big Picture: How Software Systems Are Built, and Who Builds Them

**Checkpoint.** A good drawing marks the trust boundary: the server never trusts data from client apps, and secrets live only on the server side.

1. Ignore it as a source of truth: recompute the total on the server from product IDs, quantities and current prices. Anything from the client can be modified by the user.
2. A monolith (ideally modular). Microservices would cost (a) network calls, partial failures and distributed debugging between services, and (b) separate deployments, monitoring and data consistency work, all of which slow a tiny team that still needs to change the product quickly.
3. Examples: production data volume and shapes (real users, larger tables); different configuration, secrets or feature flags; real traffic levels and concurrency; different network rules or third-party accounts.
4. The backend only. Frontend code is downloaded by every user's browser, so the key becomes public, and anyone can make charges or read data with it.
5. (a) SRE / DevOps, (b) forward deployed engineer, (c) frontend engineer (often a design-systems team).

## The Terminal and Linux

**Checkpoint.** `>` replaces the file's contents; `>>` appends to the end.

1. `640`. The owner `app` can read and write; members of group `web` can read; everyone else has no access; nobody can execute.
2. `awk '{print $1}' access.log | sort | uniq -c | sort -rn | head -5`. `uniq -c` counts adjacent duplicates, which is why the first `sort` is needed.
3. `cd` fails, the script continues in its current directory, and `rm -rf *` deletes everything there. `-e` stops the script at the first failing command; `-u` makes unset variables errors; `-o pipefail` makes a pipeline fail if any part fails.
4. No. Environment variables are inherited only by child processes of your shell. The service is started by systemd, not by your shell; set it in the unit file (`Environment=` or `EnvironmentFile=`).
5. It is readable by others (for example `644`). It must be `600` (owner read/write only). A private key that other users can read could be copied, so SSH refuses to use it.

## Git and GitHub: Version Control

**Checkpoint.** The split is the last commit on `main` before you created the branch. After the merge, a new merge commit appears with two parents: the tip of `main` and the tip of `feature`.

1. `git revert HEAD`. It creates a new commit that undoes the change, without rewriting shared history. Reset plus force push removes a commit that others may already have, breaking their clones and possibly losing their work.
2. No. The key is still in the repository's history (and may have been copied or scanned already). Rotate (revoke and replace) the key immediately; cleaning history is optional and secondary.
3. Their push is rejected, because rebasing replaced your commits with new ones (new hashes). Their branch is based on the old commits, so histories have diverged. Never rebase a branch others use.
4. (a) 2.4.2, (b) 2.5.0, (c) 3.0.0.
5. About 10. Each test halves the range: 1,000 → 500 → 250 → ... → 1, and 2¹⁰ = 1,024 ≥ 1,000.

## Your Developer Setup and the Debugging Mindset

**Checkpoint.** Your editor's debugger shows variable values in a side panel or on hover while paused.

1. Reproduce → read the error fully → form a hypothesis → narrow down the location (testing the hypothesis) → fix the cause → add a regression test.
2. The first line that belongs to your own code. Library frames are usually correct; the bug is most likely in how your code called them.
3. Not very confident. If the bug still happened 5% of the time, 20 passes in a row would still occur with probability 0.95²⁰ ≈ 0.36. For 0.95ⁿ ≤ 0.05 you need n ≥ 59 consecutive passes.
4. Shrink the input step by step (halve the file, remove columns, remove rows) while checking the bug still happens, until removing anything more makes it disappear. Then remove unrelated code paths. The smallest input plus a few lines of code is the reproduction.
5. The test proves the fix works, documents the case, and prevents the same bug from returning when someone changes the code later.

## Data Structures and Algorithms: The Practical Core

**Checkpoint.** Nested loops are O(n²): 10× more data means 100× more work. The set is O(n): each item is checked in constant time on average.

1. About n²/2 = 5 × 10⁹ comparisons, about 50 seconds at 10⁸/s. A hash set does about 100,000 insert/lookups: a few milliseconds.
2. About 30, because 2³⁰ ≈ 1.07 billion and each comparison halves the range.
3. Stack; queue; trie (prefix tree); min-heap of size 10 (the smallest of the top 10 is at the root and is replaced when a bigger score arrives); breadth-first search (BFS).
4. 41 distinct values (`fib(0)` to `fib(40)`). Without memoization the same subproblems are recomputed exponentially many times (`fib(38)` is computed twice, `fib(37)` three times, and so on).
5. A database index lives on disk in pages. A B-tree stores hundreds of keys per node, so the tree is only 3–4 levels deep for millions of rows, and each lookup reads only 3–4 pages. A binary tree would be about 20+ levels deep for a million keys, meaning 20+ slow page reads.

## Your Roadmap: Beginner to Advanced (2026)

**Checkpoint.** A realistic plan always includes a buffer week; plans without slack slip quickly.

1. Shortest: 2 + 6 + 6 = 14 weeks; longest: 4 + 8 + 8 = 20 weeks. At 15 hours a week, 14 weeks is about 210 hours.
2. Building a full-stack project early shows how data actually reaches the page. Frameworks like React and Next.js make more sense once you know HTTP APIs and databases from Book 05.
3. The machine track (Books 16, 17, 18, 23, 24). Book 23 depends on Books 16 and 17.
4. Deployed and live; a clear README with architecture and trade-offs; real users or real data; depth such as tests, CI/CD, monitoring and performance numbers. Writing about it and open-source contributions also help.
5. One reasonable answer: skip most of Book 01 (review only TypeScript), do Stages 2–4 (Books 05, 02, 08, 09) with one full-stack project, then Stage 5 system design (Books 03 or 06 depending on role) and Stage 9 interviews (Books 15A–C). Part II is postponed except Book 20 for DSA practice.
