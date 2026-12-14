# Storage and I/O Hardware: DRAM, SSDs, Disks, PCIe and Network Cards

## Where we are

Chapters 1–6 covered computation inside the CPU and memory. This chapter covers the devices data comes from and goes to: DRAM in detail, SSDs (NAND flash), NVMe and PCIe, hard disks, network cards, and when data is actually durable. Each device has a latency, a throughput and a preferred access pattern; databases (Book 21), file systems (Book 17, Chapter 5) and the network stack (Book 19) are designed around these numbers.

Ideas this chapter uses:

- **IOPS**: input/output operations per second, the measure of small random-access performance.
- **Durability**: data surviving a power loss or crash (Book 05, Chapter 4).
- **Write amplification**: the device writing more data internally than the application asked to write.

## The problem

A database that commits 50,000 transactions per second on one server manages 300 on another with "faster" disks. A log-heavy service wears out its SSDs in a year. A backup restore estimated at one hour takes eleven. A cloud volume advertised at 16,000 IOPS gives 3,000 for your workload. All of these are explained by how storage and I/O devices actually work.

## First principle: every device has a latency, a throughput and a preferred access pattern — and the software must match them

Storage devices differ by orders of magnitude, and each prefers a certain size and pattern of access. Durable writes are especially expensive because "written" and "safely stored" are different events.

## The numbers

| Device | Random 4 KB read latency | Sequential throughput | Random IOPS (4 KB) |
|---|---|---|---|
| DRAM | ~0.1 µs | 20–50 GB/s per channel group | — |
| Persistent memory / CXL memory | 0.2–0.5 µs | ~5–20 GB/s | — |
| NVMe SSD (PCIe 4/5, data center) | 50–100 µs | 3–14 GB/s | 500,000 – 2,500,000 |
| SATA SSD | ~100 µs | ~550 MB/s (interface limit) | ~100,000 |
| Cloud block storage (e.g., AWS EBS gp3) | 0.5–2 ms (network) | 125 MB/s default, up to 1 GB/s provisioned | 3,000 default, up to 16,000 provisioned |
| Hard disk (7,200 rpm) | 5–10 ms (seek + rotation) | 150–280 MB/s | 100–200 |
| Object storage (S3) | 10–100 ms first byte | High in aggregate, ~100 MB/s per stream | per-prefix request limits |

The jump from DRAM (100 ns) to NVMe (80 µs) is ~800×; from NVMe to a hard disk is another ~100×. Network block storage adds a network round trip to every I/O.

## DRAM in more detail

DRAM stores each bit as charge in a tiny capacitor that leaks, so every row must be **refreshed** every 64 ms. Memory is organized into **channels → DIMMs → ranks → banks → rows**. Reading a byte means opening (activating) a **row** of ~8 KB into a row buffer, then reading columns from it. Accesses to an already open row are faster than ones that need a new row, which is another reason sequential access is fast.

Practical facts:

- **Bandwidth scales with channels.** A server CPU with 12 DDR5 channels has ~4–6× the bandwidth of a desktop with 2. Populating only some channels (one DIMM in a two-channel board) halves bandwidth.
- **ECC memory** detects and corrects single-bit errors. Large studies (Google, 2009) found DRAM errors far more common than expected — on the order of thousands of errors per DIMM-year on affected DIMMs. Servers always use ECC; corrupted data from non-ECC machines is a real source of "impossible" bugs.
- **Rowhammer**: repeatedly activating one DRAM row can flip bits in neighbouring rows — exploited to escalate privileges. Mitigated with refresh changes and target row refresh, not fully eliminated.
- **CXL** (Compute Express Link) lets servers attach extra memory over PCIe-like links at higher latency than local DRAM — a new tier between DRAM and SSD.

## SSDs (NAND flash)

### How flash behaves

- Data is stored in **pages** (4–16 KB) grouped into **erase blocks** (several MB).
- A page can be **written only once** after its block is erased; **erasing works only on whole blocks**.
- Cells wear out: each block survives a limited number of program/erase cycles — roughly 3,000 for TLC and 1,000 or fewer for QLC consumer flash, more for enterprise parts.
- Storing more bits per cell (SLC 1, MLC 2, TLC 3, QLC 4) increases capacity and lowers cost but reduces speed and endurance.

### The flash translation layer (FTL)

Because pages cannot be overwritten in place, the SSD controller runs a **flash translation layer**:

1. A write to logical block X goes to a fresh, already-erased page; the old page is marked invalid.
2. A mapping table (stored in the SSD's DRAM) tracks where each logical block lives.
3. **Garbage collection** copies the still-valid pages out of mostly-invalid blocks, then erases those blocks.
4. **Wear leveling** spreads writes across all blocks.

Consequences for software:

| Effect | What you observe | What to do |
|---|---|---|
| **Write amplification** — the SSD writes more internally than you asked (garbage collection copies) | Wear and lower sustained write speed, especially when the drive is nearly full and writes are random | Keep 10–30% free space (over-provisioning); prefer sequential/append writes; issue TRIM/discard (`fstrim`) |
| **Performance cliff** after the SLC/DRAM cache fills | Fast for the first tens of GB of a large write, then much slower | Benchmark sustained writes, not bursts |
| **Endurance limits** | Drive rated e.g. 1 DWPD (drive writes per day) for 5 years | Estimate daily write volume (including WAL, compaction, logs) |
| **Power-loss behaviour** | Consumer SSDs may lose recently acknowledged writes on power loss | Enterprise drives with power-loss protection for databases |

These properties are exactly why **log-structured** storage designs (LSM trees in RocksDB, Cassandra, Kafka's append-only logs — Book 21) work well on SSDs: they turn random writes into sequential ones.

### Parallelism inside the SSD

An NVMe SSD contains many flash dies that work in parallel. A single thread issuing one 4 KB read at a time gets ~10,000–15,000 IOPS (one per ~80 µs). The same drive delivers 1,000,000+ IOPS only with **many requests in flight** (queue depth 32–256 across several queues). This is why:

- Benchmarks must state the **queue depth** (`fio --iodepth=`).
- Asynchronous I/O interfaces (`io_uring`, Book 17) matter for storage-heavy software.
- Databases issue reads concurrently (parallel query, prefetching).

## NVMe and PCIe

**NVMe** is a protocol designed for flash over **PCIe**: up to 65,535 queues each with up to 65,536 commands, so each CPU core can have its own submission/completion queue pair without locks. (SATA/AHCI had one queue of 32 commands.)

**PCIe** is the high-speed bus for SSDs, GPUs and network cards:

| Generation | Per lane, each direction | x4 (typical SSD) | x16 (typical GPU) |
|---|---|---|---|
| PCIe 3.0 | ~1 GB/s | ~4 GB/s | ~16 GB/s |
| PCIe 4.0 | ~2 GB/s | ~8 GB/s | ~32 GB/s |
| PCIe 5.0 | ~4 GB/s | ~16 GB/s | ~64 GB/s |
| PCIe 6.0 | ~8 GB/s | ~32 GB/s | ~128 GB/s |

Devices move data into memory using **DMA** (direct memory access) — the CPU tells the device where the buffer is, and the device copies data without the CPU touching each byte. Completion is signalled by an **interrupt** or detected by **polling**. At very high I/O rates, interrupt overhead becomes significant, so high-performance systems poll (SPDK for storage, DPDK for networking, `io_uring` with polling, NAPI in Linux networking which switches from interrupts to polling under load).

## Hard disk drives

Spinning disks still store most of the world's bulk data (object storage, backups, archives) because they cost far less per terabyte.

- A random read needs a **seek** (moving the head, ~4–8 ms) plus **rotational latency** (half a rotation: 4.2 ms at 7,200 rpm). Hence ~100–200 random IOPS.
- Sequential reads stream at 150–280 MB/s.
- Therefore random I/O on a disk is roughly **1,000×** slower than sequential I/O for the same bytes. Every classic storage design (B-tree node sizes, log-structured file systems, Hadoop's large blocks, Kafka's sequential logs) was shaped by this.

## Durability: when is data actually safe?

A `write()` call returns when data is in the operating system's **page cache** in RAM — not on the device. A crash or power loss loses it. To make data durable:

1. Call **`fsync(fd)`** (or `fdatasync`), which flushes the file's dirty pages and asks the device to flush its **volatile write cache**.
2. For a new file, also `fsync` the **directory** so the file's directory entry is durable.
3. Rely on the device honouring the flush — enterprise SSDs with power-loss protection can acknowledge quickly because their capacitors guarantee the cache reaches flash.

Costs:

| Device | Typical `fsync` latency |
|---|---|
| Enterprise NVMe with power-loss protection | 20–100 µs |
| Consumer NVMe without PLP | 0.5–5 ms (must really flush) |
| Cloud network block storage | 0.5–2 ms |
| Hard disk | 5–15 ms |

This is the reason for the 50,000 vs 300 transactions-per-second puzzle at the start: a database that `fsync`s each commit is limited to 1/(fsync latency) commits per second per stream. Databases improve this with **group commit** (flush many transactions' WAL records with one `fsync`), and give you knobs to trade durability for speed (`synchronous_commit = off` in PostgreSQL, `innodb_flush_log_at_trx_commit = 2` in MySQL, Redis `appendfsync everysec`).

Real failure history: in 2018 PostgreSQL developers discovered that on Linux, if `fsync` fails once, the kernel may drop the dirty pages and a later `fsync` returns success — so data could be silently lost. PostgreSQL now treats `fsync` failure as fatal and crashes to recover from its WAL ("fsyncgate"). Robust storage software must assume I/O errors happen.

## Network interface cards

A modern server NIC (25–400 Gbit/s) has multiple **receive and transmit queues**. **Receive-side scaling (RSS)** hashes each connection's addresses and ports to pick a queue, and each queue's interrupts go to a different core, so packet processing spreads across cores. Offloads move work from CPU to NIC:

| Offload | What the NIC does |
|---|---|
| Checksum offload | Computes TCP/UDP checksums |
| TSO/GSO (segmentation) | Splits a large buffer into MTU-sized packets |
| GRO/LRO | Merges received packets into larger buffers |
| TLS offload (kTLS + NIC) | Encrypts TLS records |
| RDMA (InfiniBand, RoCE) | Reads/writes remote memory directly, bypassing the remote CPU — used in ML training clusters and some databases |

At 100 Gbit/s, a minimum-size packet arrives every ~7 ns — too fast for per-packet kernel processing, which is why kernel-bypass (DPDK), XDP/eBPF (Book 17, 19) and hardware offloads exist. Book 19 covers the network stack itself.

!!! challenge "Checkpoint: measure your disk"
    Use `fio` to measure 4 KB random reads at queue depth 1 and 32, sequential 1 MB reads, and 4 KB random writes with `fsync` after each write (`--fsync=1`). You are ready to continue if you can explain why random reads at queue depth 32 have much higher IOPS than at depth 1, and why fsync'd writes are so much slower.

## Measuring storage correctly

`fio` is the standard tool:

```text
# random 4 KB reads, 32 requests in flight, direct I/O (bypass page cache), 60 s
$ fio --name=randread --filename=/data/testfile --size=10G --rw=randread --bs=4k \
      --iodepth=32 --ioengine=io_uring --direct=1 --runtime=60 --time_based --group_reporting
  read: IOPS=612k, BW=2391MiB/s (2507MB/s)(140GiB/60001msec)
    clat (usec): min=12, max=3120, avg=52.11, stdev=18.3
     clat percentiles (usec):
     |  50.00th=[   48], 99.00th=[  110], 99.99th=[  396]

# durable write latency like a database WAL: 8 KB writes, fsync after each
$ fio --name=wal --filename=/data/wal --size=1G --rw=write --bs=8k --fsync=1 --iodepth=1
```

Rules for honest storage benchmarks:

- Use **`--direct=1`** or a file larger than RAM; otherwise you benchmark the page cache.
- State **block size, queue depth, read/write mix and pattern**.
- Precondition SSDs (fill them) before measuring sustained writes.
- Look at **latency percentiles**, not only averages.
- Check cloud volume limits (IOPS, throughput, burst credits) — the volume, the instance type, or both can be the limit.

`iostat -x 1` shows live device utilization, queue size (`aqu-sz`), and per-request latency (`r_await`, `w_await`) — Book 18 covers reading it.

## Design consequences

| Principle | Example |
|---|---|
| Turn random writes into sequential writes | WAL, LSM trees, Kafka logs, log-structured file systems |
| Read and write in large, aligned blocks | Database pages of 8–16 KB, Parquet row groups of 128 MB+ |
| Keep many I/Os in flight on SSDs | Async I/O, parallel readers |
| Batch durable writes | Group commit, batched producer acks |
| Keep hot data in RAM | Buffer pools, page cache, Redis |
| Match the medium to access frequency | Hot: NVMe; warm: network SSD; cold: HDD/object storage; archive: tape/Glacier |

## What comes next

You now know how each piece of hardware behaves. The last chapter shows how to measure it in real programs: hardware counters, profilers, the roofline model, and benchmarks you can trust.

!!! summary "Chapter summary"
    - Latency spans DRAM ~100 ns, NVMe ~80 µs, network block storage ~1 ms, HDD ~10 ms, object storage tens of ms.
    - DRAM performance depends on channels and open rows; servers use ECC because bit errors are common.
    - Flash cannot overwrite in place; the FTL causes write amplification and garbage collection. Keep free space, write sequentially, and respect endurance.
    - NVMe over PCIe offers deep parallel queues; high IOPS need many requests in flight.
    - HDD random access is ~1,000× slower than sequential, which shaped classic storage designs.
    - `write()` is not durable; `fsync` is, and its latency caps commit rates unless you group commits.
    - NICs spread load with RSS and offload work; very high packet rates need polling and kernel bypass.
    - Benchmark storage with `fio`, direct I/O, stated queue depths and latency percentiles.

!!! exercise "Exercises"
    1. Run `fio` on your machine for random 4 KB reads at queue depths 1, 4, 32 and 128. Plot IOPS and p99 latency.
    2. Measure `fsync` latency with the WAL-style `fio` job. Compute the maximum commits per second for a database without group commit.
    3. Write a program that writes 1 GB with `write()` only, then with `fsync` every 4 KB, then with one `fsync` at the end. Compare times.
    4. Look up the endurance rating (TBW or DWPD) of your SSD. Estimate how long it would last under a workload writing 500 GB per day with a write amplification of 3.
    5. On a cloud VM, compare `fio` results on the root network volume and on a local NVMe instance store.

!!! quiz "Quiz"
    1. Why do SSDs perform poorly on sustained random writes when nearly full?
    2. An application writes data and calls `write()` but not `fsync()`. When is the data durable?
    3. Why do some consumer SSDs give fast `fsync` results that are unsafe?
    4. Why is a single HDD capable of only about 100–200 random IOPS?
    5. Why does a database use a write-ahead log with sequential writes even on SSDs?
