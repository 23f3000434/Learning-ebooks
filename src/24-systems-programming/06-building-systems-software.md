# Building Systems Software: A Key-Value Server from Syscalls to Production

## Where we are

Chapters 1–5 covered C and Rust. This final chapter applies them to a complete piece of systems software: a key-value server. It covers system calls and their failure modes, the server's design (protocol, event loop from Book 17, Chapter 6, storage with a write-ahead log from Book 21, Chapter 4), testing systems software, a performance engineering checklist and production readiness.

Ideas this chapter uses:

- **Partial reads and writes**: system calls may transfer fewer bytes than requested (Book 17, Chapter 6).
- **Write-ahead log**: append and fsync changes before applying them (Book 21, Chapter 4).
- **Bounded resources**: limits on connections, memory and queue sizes (Book 23, Chapter 5).

## The problem

Knowing language rules is not enough to build a database, a proxy, a CLI tool or an agent that runs on thousands of machines. Systems software must use system calls correctly, handle partial reads and writes, survive crashes without corrupting data, perform predictably, and be observable. This chapter builds a small persistent key-value server in Rust and walks through the decisions, connecting them to the preceding books.

## First principle: systems software is defined by its contracts with the OS and hardware — every system call can fail or do less than asked, every write is buffered until made durable, and every resource must be bounded

## Talking to the OS: system calls

Every I/O operation ends in a system call (Book 17, Chapter 1). Their contracts are stricter than most library APIs suggest:

| Call | Contract that causes bugs |
|---|---|
| `read(fd, buf, n)` | May return **fewer** than n bytes (sockets, pipes, signals); 0 means EOF |
| `write(fd, buf, n)` | May write fewer than n bytes; must loop |
| Any blocking call | May fail with `EINTR` when a signal arrives; retry |
| `close(fd)` | Can report a deferred write error (NFS); the fd is closed regardless — do not retry |
| `write` to a file | Data is in the page cache, **not on disk**, until `fsync`/`fdatasync` |
| `rename(tmp, final)` | Atomic replacement of a file on the same file system — the building block for safe updates |
| `fsync(file)` | Does not persist the **directory entry**; to make a new or renamed file durable, also `fsync` the directory |

Rust's standard library handles the partial cases (`write_all`, `read_exact`, retrying `EINTR`), but durability is your responsibility.

### Crash-safe file updates

```rust
use std::fs::{self, File};
use std::io::Write;
use std::path::Path;

fn write_atomically(path: &Path, data: &[u8]) -> std::io::Result<()> {
    let tmp = path.with_extension("tmp");
    let mut f = File::create(&tmp)?;
    f.write_all(data)?;
    f.sync_all()?;                                  // 1. file contents on disk
    fs::rename(&tmp, path)?;                        // 2. atomic replace
    File::open(path.parent().unwrap())?.sync_all()?; // 3. directory entry on disk (Unix)
    Ok(())
}
```

Skipping step 1 can leave a zero-length file after a crash (a famous ext4 delayed-allocation issue in 2009 hit many applications that did exactly that); skipping step 3 can lose the rename. SQLite's documentation on atomic commit and the paper "All File Systems Are Not Created Equal" (OSDI 2014) catalogue how real applications get this wrong.

## Design of the key-value server

Requirements: `GET key`, `SET key value`, `DEL key` over TCP with a simple line protocol; data survives crashes; many concurrent clients; bounded memory per connection.

Design choices (each from earlier books):

| Concern | Choice | Reason |
|---|---|---|
| Durability | Append-only log (WAL) + in-memory hash map index (Bitcask design) | Sequential writes, simple recovery (Book 21) |
| Recovery | Replay the log at startup; checksum each record; stop at the first corrupt/torn record | Crash leaves at most a partial last record |
| Compaction | Periodically write live keys to a new log, swap atomically | Bounds disk usage |
| Concurrency | Tokio async I/O; shared state behind a lock; one writer appends to the log | Many idle connections cheaply (Book 23) |
| Durability vs latency | Group commit: batch fsyncs every few ms | Thousands of writes/s with durable acknowledgements |
| Bounded resources | Max line length, max connections, timeouts | No client can exhaust memory |

### Log record format

```text
| crc32 (4) | key_len (4) | val_len (4, u32::MAX = tombstone) | key bytes | value bytes |
```

All integers little-endian, written explicitly (never as a raw struct — Chapter 1).

```rust
use std::io::{self, Read, Write};

const TOMBSTONE: u32 = u32::MAX;

fn encode(key: &[u8], value: Option<&[u8]>) -> Vec<u8> {
    let val_len = value.map_or(TOMBSTONE, |v| v.len() as u32);
    let mut body = Vec::with_capacity(8 + key.len() + value.map_or(0, |v| v.len()));
    body.extend_from_slice(&(key.len() as u32).to_le_bytes());
    body.extend_from_slice(&val_len.to_le_bytes());
    body.extend_from_slice(key);
    if let Some(v) = value { body.extend_from_slice(v); }
    let mut rec = crc32fast::hash(&body).to_le_bytes().to_vec();
    rec.extend_from_slice(&body);
    rec
}

/// Reads one record; Ok(None) at clean EOF or at a torn/corrupt tail (crash during the last write).
fn decode(r: &mut impl Read) -> io::Result<Option<(Vec<u8>, Option<Vec<u8>>)>> {
    let mut hdr = [0u8; 12];
    match r.read_exact(&mut hdr) {
        Ok(()) => {}
        Err(e) if e.kind() == io::ErrorKind::UnexpectedEof => return Ok(None),
        Err(e) => return Err(e),
    }
    let crc = u32::from_le_bytes(hdr[0..4].try_into().unwrap());
    let klen = u32::from_le_bytes(hdr[4..8].try_into().unwrap()) as usize;
    let vlen_raw = u32::from_le_bytes(hdr[8..12].try_into().unwrap());
    let vlen = if vlen_raw == TOMBSTONE { 0 } else { vlen_raw as usize };
    if klen > 1 << 16 || vlen > 64 << 20 { return Ok(None); }       // implausible sizes: treat as torn
    let mut data = vec![0u8; klen + vlen];
    if r.read_exact(&mut data).is_err() { return Ok(None); }
    let mut body = hdr[4..12].to_vec();
    body.extend_from_slice(&data);
    if crc32fast::hash(&body) != crc { return Ok(None); }           // corrupt or torn record
    let value = (vlen_raw != TOMBSTONE).then(|| data[klen..].to_vec());
    data.truncate(klen);
    Ok(Some((data, value)))
}
```

On recovery, after the last valid record, **truncate** the file to that offset so new appends do not follow garbage.

### Group commit

One `fsync` per write limits throughput to the device's flush rate (~1,000–3,000/s on cloud SSD volumes — Book 21, Chapter 4). Group commit lets many writers share one flush:

```text
writer tasks → channel → single log-writer task:
    loop:
        take the first request (wait)
        drain all requests currently queued (up to N or a few ms)
        append all records, one write_all
        fdatasync once
        notify every waiting writer "durable"
```

With 100 concurrent clients, one fsync now acknowledges ~100 writes: throughput rises 10–100× while every acknowledged write remains durable. PostgreSQL, Kafka (when configured to flush), and most databases do the same.

### The network side

```rust
use tokio::io::{AsyncBufReadExt, AsyncWriteExt, BufReader};
use tokio::net::TcpListener;
use std::sync::Arc;
use tokio::sync::Semaphore;

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    let store = Arc::new(Store::open("data.log").await?);       // replays the log
    let listener = TcpListener::bind("127.0.0.1:7379").await?;
    let limit = Arc::new(Semaphore::new(10_000));               // max concurrent connections

    loop {
        let (sock, peer) = listener.accept().await?;
        let permit = limit.clone().acquire_owned().await?;
        let store = store.clone();
        tokio::spawn(async move {
            let _permit = permit;                                  // released when the task ends
            let (rd, mut wr) = sock.into_split();
            let mut lines = BufReader::new(rd).take(1 << 20).lines();   // cap bytes read per connection
            loop {
                let line = match tokio::time::timeout(std::time::Duration::from_secs(300), lines.next_line()).await {
                    Ok(Ok(Some(l))) => l,
                    _ => break,                                    // EOF, error, or idle timeout
                };
                let reply = match line.split_once(' ') {
                    Some(("GET", k)) => store.get(k).await.map_or("NIL\n".into(), |v| format!("VAL {v}\n")),
                    Some(("SET", rest)) => match rest.split_once(' ') {
                        Some((k, v)) => { store.set(k, v).await; "OK\n".into() }   // returns after group fsync
                        None => "ERR usage: SET key value\n".into(),
                    },
                    Some(("DEL", k)) => { store.del(k).await; "OK\n".into() }
                    _ => "ERR unknown command\n".into(),
                };
                if wr.write_all(reply.as_bytes()).await.is_err() { break; }
            }
            tracing::debug!(%peer, "connection closed");
        });
    }
}
```

(The `take(1 << 20)` cap is per connection lifetime in this simplified version; a production server limits each line and resets per request.)

!!! challenge "Checkpoint: crash-test your server"
    Build (or extend) the chapter's key-value server with a WAL, then run a client writing keys while you `kill -9` the server at random moments, restart it, and verify every acknowledged write is present. You are ready to continue if no acknowledged write is lost across 20 crashes, and you can explain where fsync happens relative to the acknowledgement.

## Testing systems software

| Test | How |
|---|---|
| Crash consistency | Kill the process (`SIGKILL`) at random points during writes in a loop; restart; verify every acknowledged write is present and the store opens cleanly. Tools like `dm-flakey`, `LazyFS` or CrashMonkey simulate power loss below the page cache |
| Corruption | Flip random bytes in the log; recovery must detect via checksums and not crash |
| Protocol fuzzing | `cargo fuzz` on the command parser and `decode` |
| Concurrency | Many clients doing random operations, compared with a model (Book 22, Chapter 8); Loom/Shuttle for the group-commit logic |
| Performance | Load generators (`redis-benchmark`-style, `memtier_benchmark`), latency percentiles, flame graphs |

## Performance engineering checklist

- **Measure first**: throughput, p50/p99/p999 latency, CPU per operation, syscalls per operation (`strace -c`, `perf trace -s`), allocations per operation.
- **Batch syscalls**: buffered I/O, `writev`, group commit, `recvmmsg`/`sendmmsg`, io_uring for high-IOPS storage (Book 17).
- **Avoid allocation in hot paths**: reuse buffers, arenas, `bytes::Bytes` for zero-copy slicing.
- **Mind data layout**: contiguous structures, fewer pointers, compact keys (Book 16, Book 20).
- **Bound everything**: connections, request sizes, queue lengths, memory per tenant; apply backpressure and timeouts.
- **Profile in production-like conditions**: `perf` + flame graphs, off-CPU profiles, eBPF tools (Book 18).

## Production readiness for a systems service

| Area | Requirement |
|---|---|
| Observability | Structured logs (`tracing`), metrics (ops/s, latency histograms, fsync time, log size, recovery time), health endpoints |
| Configuration | Validated at startup; safe defaults; documented limits |
| Signals and shutdown | On SIGTERM: stop accepting, drain in-flight requests, flush, fsync, exit within the deadline (Kubernetes sends SIGKILL after 30 s by default) |
| Resource limits | Respect cgroup memory/CPU limits; set `nofile`; avoid unbounded caches |
| Security | Bind to private interfaces, authenticate clients, limit input sizes, fuzz parsers, run as non-root with minimal capabilities and seccomp (Book 17, Chapter 8) |
| Packaging | Static binary (musl) or minimal container (distroless/scratch); reproducible builds; SBOM; signed artifacts |
| Upgrades | On-disk format versioning; forward-compatible readers; migration tooling |

This small server already uses the core ideas of Redis persistence (AOF), Bitcask (Riak's storage engine), and database WALs. Extending it — SSTables and compaction (LSM, Book 21), replication with Raft (Book 22), sharding by consistent hashing (Book 20) — follows the designs covered in earlier books.

## What comes next

Book 24 is complete: you can write low-level software that is correct, safe and fast. Book 25 explains how the languages themselves work: lexing, parsing, type checking, interpreters and virtual machines, optimisation, code generation, JIT compilation and garbage collection.

!!! summary "Chapter summary"
    - System calls do partial work, fail with EINTR, and buffer writes in the page cache; durability needs fsync of files and directories; atomic updates use write-temp, fsync, rename, fsync-dir.
    - A crash-safe key-value store: append-only log with explicit little-endian, checksummed records; replay and truncate torn tails on recovery; compaction bounds disk.
    - Group commit shares one fsync among many writers, raising durable write throughput by orders of magnitude.
    - Async networking with bounded connections, input sizes and idle timeouts protects the server.
    - Test crash consistency with kills and fault-injecting block devices, fuzz parsers, check concurrency against a model, and benchmark latency percentiles.
    - Production readiness covers observability, graceful shutdown, resource limits, security hardening, minimal packaging and on-disk format versioning.

!!! summary "Book 24 summary"
    You can now read and write C with an accurate model of memory, pointers, structs and undefined behaviour; manage memory manually, understand allocators and find memory bugs with sanitizers, Valgrind and fuzzing; explain compilation, linking, ELF, shared libraries, glibc versioning and ABIs; write Rust with ownership, borrowing, lifetimes, traits, generics, Result-based errors, encapsulated unsafe code and FFI to C, Python and Node.js; and build crash-safe, bounded, observable systems software. Next: **Book 25 — Compilers and Language Implementation**.

!!! exercise "Exercises"
    1. Implement the key-value server with the log format above, including recovery with truncation of torn tails.
    2. Write a crash test that repeatedly SIGKILLs the server during random writes and verifies that every acknowledged SET survives.
    3. Add group commit and measure durable SET throughput with 1, 10 and 100 concurrent clients, with and without batching.
    4. Implement compaction that rewrites live keys to a new log and swaps it in atomically while the server keeps accepting writes.
    5. Package the server as a static musl binary in a `scratch` container running as non-root, and implement graceful shutdown on SIGTERM.

!!! quiz "Quiz"
    1. Why must every `write()` to a socket be in a loop?
    2. A client sends a 10 GB value to your server. What protections should exist?
    3. Why acknowledge a write only after fsync, and how do you keep throughput high?
    4. How would you test the server's protocol parser for robustness?
    5. List four things a systems service needs before production.
