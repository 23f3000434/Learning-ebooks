# Probabilistic and Systems Data Structures

## Where we are

Chapter 7 covered exact optimisation. This final chapter covers structures that trade exactness for huge memory savings with known error bounds (Bloom filters, HyperLogLog, Count-Min Sketch), and structures used inside real systems: skip lists, consistent hashing, timing wheels, ropes, and others used in databases (Book 21), distributed systems (Book 22) and big data (Book 28).

Ideas this chapter uses:

- **Hash function independence**: using several hash functions whose outputs behave as unrelated random values.
- **False positive**: reporting "yes" when the true answer is "no".
- **Error bound**: a guaranteed limit on how wrong an approximate answer can be, with a given probability.

## The problem

Count unique visitors across 2 billion events per day without storing 2 billion IDs. Avoid a disk read for keys that do not exist. Find the heavy-hitter IPs in a DDoS in real time. Spread keys across cache servers so adding a server moves only a few keys. Find the 10 most similar documents among 100 million embeddings in milliseconds. These are the data structures inside Redis, Cassandra, Kafka, Elasticsearch, CDNs and vector databases. They trade exactness for huge savings in memory and time — with error bounds you can calculate.

## First principle: when an approximate answer with a known error bound is acceptable, hashing and randomness can reduce memory from O(n) to O(1) or O(log n)

## Bloom filters: "definitely not" or "probably yes"

A **Bloom filter** is a bit array of m bits and k hash functions. To add an item, set the k bits at its hash positions. To check an item, test those k bits: if any is 0, the item was **definitely never added**; if all are 1, it was **probably** added (false positives possible, false negatives impossible).

```python
import hashlib, math

class BloomFilter:
    def __init__(self, n_items, fp_rate):
        self.m = math.ceil(-n_items * math.log(fp_rate) / (math.log(2) ** 2))   # bits
        self.k = max(1, round(self.m / n_items * math.log(2)))                  # hash functions
        self.bits = bytearray((self.m + 7) // 8)
    def _positions(self, item):
        h = hashlib.blake2b(item.encode(), digest_size=16).digest()
        h1, h2 = int.from_bytes(h[:8], "little"), int.from_bytes(h[8:], "little")
        return [(h1 + i * h2) % self.m for i in range(self.k)]                  # double hashing
    def add(self, item):
        for p in self._positions(item):
            self.bits[p // 8] |= 1 << (p % 8)
    def __contains__(self, item):
        return all(self.bits[p // 8] & (1 << (p % 8)) for p in self._positions(item))

bf = BloomFilter(n_items=1_000_000, fp_rate=0.01)
print(bf.m / 8 / 1024 / 1024, bf.k)      # ≈ 1.14 MB, 7 hash functions
```

Sizing: about **9.6 bits per item for 1% false positives** and ~14.4 bits for 0.1%, regardless of item size. A million URLs (~100 bytes each, 100 MB raw) fit in 1.2 MB at 1%.

Where they are used:

| System | Purpose |
|---|---|
| RocksDB, LevelDB, Cassandra, HBase, ScyllaDB | One filter per SSTable: skip files that cannot contain the key, avoiding disk reads for missing keys |
| PostgreSQL `bloom` index, Parquet/ORC files | Skip data blocks during scans |
| CDNs (Akamai) | Cache an object only on its second request ("one-hit wonders" are ~75% of objects) |
| Chrome (historically) | Local pre-check of malicious URLs before asking the server |
| Bitcoin SPV clients (BIP 37) | Request relevant transactions without revealing addresses exactly |
| Spell checkers, username availability | Fast negative checks |

Limitations: cannot delete (use a **counting Bloom filter** or a **cuckoo filter**, which supports deletion and is often smaller at low error rates), cannot list members, and the false-positive rate rises as you add more items than planned — size for growth or use scalable Bloom filters. Redis Stack/RedisBloom provides `BF.ADD`, `BF.EXISTS`, `CF.*` commands.

!!! challenge "Checkpoint: size a Bloom filter"
    Calculate the size and number of hash functions for a Bloom filter holding 100 million keys at a 1% false-positive rate, then build one for 1 million keys and measure the false-positive rate on 1 million absent keys. You are ready to continue if your calculation gives about 120 MB and 7 hash functions, and the measured rate is close to 1%.

## HyperLogLog: counting distinct items

How many **unique** users visited today? An exact answer needs a set of all IDs (hundreds of MB to GB). **HyperLogLog** estimates cardinality in **12 KB** with about **0.81% standard error** (Redis's implementation, 2¹⁴ registers), for counts into the billions.

Idea: hash each item to uniform random bits. In a random bit string, a run of r leading zeros occurs with probability 2⁻ʳ, so seeing a maximum of r leading zeros suggests about 2ʳ distinct items. One estimate is noisy, so HLL splits items into m buckets by their first bits, records the maximum leading-zero count per bucket, and combines buckets with a harmonic mean plus bias corrections. Standard error ≈ 1.04 / √m.

```text
redis> PFADD visitors:2026-12-11 user:17 user:42 user:17 user:99
(integer) 1
redis> PFCOUNT visitors:2026-12-11
(integer) 3
redis> PFMERGE visitors:week visitors:2026-12-05 ... visitors:2026-12-11   # union = max of registers
redis> PFCOUNT visitors:week
```

HLL sketches **merge** losslessly (register-wise maximum), so you can count distinct users per hour and combine them into days, weeks, regions or arbitrary segments — but you cannot subtract or intersect exactly (intersections via inclusion–exclusion are noisy). Used in Redis, BigQuery (`APPROX_COUNT_DISTINCT`, `HLL_COUNT.*`), Presto/Trino (`approx_distinct`), Druid, ClickHouse (`uniq`, `uniqHLL12`), Elasticsearch (`cardinality` aggregation, HyperLogLog++), and PostgreSQL extensions.

## Count-Min Sketch: frequencies and heavy hitters

A **Count-Min Sketch** is a d × w table of counters with d hash functions. To add an item, increment one counter per row; to estimate its count, take the **minimum** of its d counters. Estimates never underestimate, and overestimate by at most ε·N with probability 1 − δ, where w = ⌈e/ε⌉ and d = ⌈ln(1/δ)⌉. With ε = 0.001 and δ = 0.01: w = 2,719 and d = 5 → 13,595 counters (~54 KB with 32-bit counters) for any number of distinct items.

Combine with a heap to track **heavy hitters / top-k**: the IPs sending the most requests (DDoS detection, rate limiting), trending hashtags, most-requested cache keys (hot-key detection), and frequency estimation in cache admission (**W-TinyLFU** in Caffeine uses a compact Count-Min Sketch with periodic halving — Chapter 3).

Related: **Space-Saving** and **Misra–Gries** find the top-k with deterministic guarantees in O(k) memory.

## Quantile sketches: percentiles from streams

Exact p99 latency requires keeping every sample. Sketches give accurate percentiles in small, mergeable memory:

| Sketch | Guarantee | Used by |
|---|---|---|
| **t-digest** | Very accurate at the tails (p99, p99.9) | Elasticsearch percentiles, many monitoring tools |
| **DDSketch** | Relative-error guarantee (e.g., ±1% of the value) | Datadog |
| HDR Histogram | Fixed relative precision with log-linear buckets | Load generators (wrk2), Java/Go services |
| KLL | Rank-error guarantee, theoretically optimal | Apache DataSketches, Druid |
| Prometheus native histograms | Exponential buckets with configurable resolution | Prometheus |

**You cannot average percentiles**: the mean of per-server p99s is not the fleet p99. Merge histograms or sketches, then compute the percentile (Book 07).

## Reservoir sampling: a uniform sample from a stream

Keep a uniform random sample of k items from a stream of unknown length in O(k) memory:

```python
import random

def reservoir_sample(stream, k):
    sample = []
    for i, item in enumerate(stream):
        if i < k:
            sample.append(item)
        else:
            j = random.randint(0, i)          # inclusive; item survives with probability k/(i+1)
            if j < k:
                sample[j] = item
    return sample
```

Uses: sampling log lines for debugging, trace sampling, estimating statistics over unbounded streams, and selecting rows for data-quality checks. Weighted variants (A-Res, A-ExpJ) sample proportionally to weights.

## MinHash and locality-sensitive hashing: similarity at scale

Comparing every pair among 100 million documents is 5 × 10¹⁵ comparisons. **MinHash** estimates the **Jaccard similarity** of two sets (|A ∩ B| / |A ∪ B|, e.g., sets of word shingles) from short signatures: the probability that two sets have the same minimum hash value equals their Jaccard similarity, so 128 hash functions give a 128-number signature whose matching fraction estimates similarity.

**LSH banding** groups signature rows into bands and hashes each band to buckets; only documents sharing a bucket are compared. This finds near-duplicates in roughly linear time. Uses: near-duplicate web pages (search engines), plagiarism detection, deduplicating LLM training data (MinHash-LSH is a standard step in large text-corpus pipelines), record linkage. **SimHash** (Charikar) produces 64-bit fingerprints where similar documents differ in few bits — used by Google for near-duplicate crawling.

## Approximate nearest neighbour (vector) search

Embeddings (Book 10) represent text, images or users as vectors of 384–3,072 dimensions. Exact nearest neighbour search is O(n × d) per query: 100 million vectors × 768 dimensions ≈ 77 billion multiply-adds — too slow for interactive use. **Approximate nearest neighbour (ANN)** indexes trade a little recall for orders-of-magnitude speed:

| Index | Idea | Trade-offs |
|---|---|---|
| **HNSW** (hierarchical navigable small world graphs) | Multi-layer proximity graph; greedy search from coarse to fine layers | Excellent recall/latency; high memory (vectors + graph links); slower builds. Default in pgvector, Qdrant, Weaviate, Elasticsearch/OpenSearch, Lucene |
| **IVF** (inverted file) | Cluster vectors with k-means; search only the nearest `nprobe` clusters | Lower memory; recall depends on `nprobe` |
| **PQ** (product quantization) | Compress vectors into short codes (e.g., 768 floats = 3 KB → 64 bytes) | Huge memory savings with some accuracy loss; IVF-PQ in FAISS |
| DiskANN / Vamana | Graph index designed for SSDs | Billion-scale on one machine |
| ScaNN | Anisotropic quantization | Google's high-performance library |

Tuning knobs (HNSW: `M`, `ef_construction`, `ef_search`; IVF: `nlist`, `nprobe`) trade recall against latency; measure **recall@k** against exact search on a sample before choosing. Filters (tenant, date, permissions) combined with ANN are a real engineering challenge: post-filtering can return too few results, so engines implement filtered graph traversal or partitioning.

## Consistent hashing: distributing keys across changing nodes

With `server = hash(key) % N`, changing N from 10 to 11 remaps about 91% of keys — a cache cluster that adds one node loses nearly all its cache and overloads the database.

**Consistent hashing** places nodes and keys on a ring (hash space 0 … 2⁶⁴); each key belongs to the next node clockwise. Adding or removing one node moves only about 1/N of the keys. **Virtual nodes** (each server appears at 100–200 points on the ring) smooth the distribution and let bigger servers take more points.

```python
import bisect, hashlib

class HashRing:
    def __init__(self, nodes, vnodes=150):
        self.ring = []                                       # sorted (hash, node)
        for n in nodes:
            for v in range(vnodes):
                self.ring.append((self._h(f"{n}#{v}"), n))
        self.ring.sort()
        self.keys = [h for h, _ in self.ring]
    @staticmethod
    def _h(s):
        return int.from_bytes(hashlib.md5(s.encode()).digest()[:8], "big")
    def node_for(self, key):
        i = bisect.bisect(self.keys, self._h(key)) % len(self.ring)
        return self.ring[i][1]
```

Used by Amazon Dynamo and Cassandra/ScyllaDB (token rings), Riak, memcached client libraries (ketama), Envoy's ring-hash load balancer, Discord's and many others' sharding layers. Alternatives:

| Scheme | Property |
|---|---|
| **Rendezvous (highest random weight) hashing** | For each key, pick the node with the highest `hash(key, node)`; minimal movement, no ring, O(N) per lookup |
| **Jump consistent hash** (Google) | O(log N) time, no memory, perfectly balanced; nodes must be numbered 0..N−1 (only add/remove at the end) |
| **Maglev hashing** | Lookup table with near-perfect balance and minimal disruption; used in L4 load balancers (Book 19, Chapter 6) |
| Fixed slots | Redis Cluster's 16,384 hash slots (CRC16 mod 16384) assigned to nodes; moving slots rebalances explicitly |

## Other structures worth knowing

| Structure | What it gives | Where |
|---|---|---|
| **Skip list** | Ordered map with simple, lock-friendly randomized levels | Redis sorted sets (`ZADD`, `ZRANGE`), RocksDB memtable |
| **Merkle tree** | Hash tree: compare large datasets by exchanging hashes top-down | Git objects, Cassandra/Dynamo anti-entropy repair, certificate transparency logs, blockchains, ZFS/Btrfs checksums |
| **Inverted index** | Term → sorted list of documents (posting lists), compressed | Lucene/Elasticsearch, PostgreSQL GIN indexes |
| **Rope** / piece table | Efficient edits in very large texts | Text editors (VS Code uses a piece tree) |
| **Persistent data structures** | Immutable versions sharing structure (O(log n) updates) | Clojure, Scala, Immutable.js, React state patterns, Datomic |
| **CRDTs** | Data types that merge concurrent edits without coordination | Collaborative editing (Yjs, Automerge), Riak, Redis Enterprise active-active (Book 22) |
| **Token bucket / sliding window counters** | Rate limiting with O(1) state per key | API gateways, Redis-based limiters (Book 06) |
| **Hierarchical timing wheels** | O(1) timer insertion and expiry | Linux kernel timers, Kafka, Netty (Chapter 3) |
| **Succinct structures** (rank/select bitvectors, wavelet trees, FM-index) | Near-information-theoretic space with fast queries | Genome search (BWA, Bowtie), compressed full-text indexes |

## Choosing approximate structures responsibly

- State the error bound and confirm the product requirement tolerates it (billing and quotas usually need exact counts; dashboards usually do not).
- Use **mergeable** sketches so you can compute per shard/time window and combine.
- Fix and version hash seeds and parameters: sketches built with different parameters cannot be merged.
- Measure accuracy against exact computation on samples.
- Remember adversaries: attacker-controlled inputs can target unkeyed hash functions (flooding a Bloom filter or a sketch); use keyed hashes where inputs are hostile.

## What comes next

Book 20 is complete: you know the main data structures and algorithms and where real systems use them. Book 21 shows a whole system built from them: the internals of a relational database (pages, B+ trees, query planning, the write-ahead log, MVCC and replication).

!!! summary "Chapter summary"
    - Bloom filters answer "definitely not / probably yes" in ~10 bits per item at 1% false positives; LSM databases and CDNs depend on them; cuckoo filters support deletion.
    - HyperLogLog counts distinct items in 12 KB at ~0.8% error and merges across shards and time.
    - Count-Min Sketch (+ heap) finds frequencies and heavy hitters; t-digest, DDSketch, HDR and KLL give mergeable percentiles — never average percentiles.
    - Reservoir sampling keeps uniform samples of streams; MinHash/LSH and SimHash find near-duplicates; HNSW, IVF and PQ power vector search with tunable recall.
    - Consistent hashing (ring with virtual nodes, rendezvous, jump, Maglev, fixed slots) limits key movement when clusters change.
    - Skip lists, Merkle trees, inverted indexes, ropes, persistent structures, CRDTs, timing wheels and succinct structures appear throughout production systems.

!!! summary "Book 20 summary"
    You can now analyse algorithms with Big-O, recurrences and amortization while accounting for caches and memory overhead; use arrays, strings and hash tables with their real costs; build stacks, queues, ring buffers, LRU caches and heaps; choose among BSTs, balanced trees, B+ trees, tries and segment trees; solve graph problems with BFS, DFS, topological sort, Dijkstra, union-find, MST and flows; understand production sorting, external sorting, searching, recursion and backtracking; apply dynamic programming and provably correct greedy algorithms; and use Bloom filters, HyperLogLog, sketches, vector indexes and consistent hashing at scale. Next: **Book 21 — Database Internals**.

!!! exercise "Exercises"
    1. Use the Bloom filter above with 1 million inserted items and measure the false-positive rate on 1 million different items; compare with the 1% target.
    2. Count unique IPs in a large access log exactly (a set) and with Redis `PFADD`/`PFCOUNT`; compare memory and error.
    3. Implement a Count-Min Sketch with a top-10 heap and find the heaviest client IPs in a simulated DDoS stream.
    4. Using the `HashRing` above with 10 nodes, measure the fraction of 1 million keys that move when an 11th node is added; compare with `hash % N`.
    5. Build an HNSW index with FAISS or hnswlib on 1 million random 128-dimensional vectors, and plot recall@10 against query latency for several `ef_search` values.

!!! quiz "Quiz"
    1. Why can a Bloom filter say "definitely not present" but only "probably present"?
    2. How does a database or LSM tree use Bloom filters to avoid disk reads?
    3. HyperLogLog counts 1 billion distinct users with about 12 KB at about 0.8% error. What idea makes this possible?
    4. Why is a skip list sometimes chosen over a balanced tree (for example in Redis sorted sets)?
    5. Why can you not delete from a standard Bloom filter, and what variant allows it?
