# Data Parallelism: SIMD, GPUs and Accelerators

## Where we are

Chapter 5 covered parallelism across cores. This chapter covers data parallelism: SIMD instructions that process 4, 8 or 16 values in one instruction on each CPU core, GPUs that run thousands of simple threads in lockstep, and other accelerators such as TPUs. It explains why machine learning runs on GPUs (Book 30, Chapter 4 covers the matrix maths) and how to choose the right level of parallelism.

Ideas this chapter uses:

- **Vector register**: a wide register (128, 256 or 512 bits) holding several values at once.
- **Throughput-oriented design**: hardware that maximises total work per second rather than the speed of one task.
- **Arithmetic intensity**: operations performed per byte of data moved; it decides whether work is limited by compute or memory (Chapter 8).

## The problem

A modern laptop CPU core can perform 32 single-precision floating-point operations per cycle — if the code uses its vector units. Scalar code uses 1–2. A GPU can do tens of thousands per cycle. The same algorithm can therefore run 10× faster on one CPU core and 100–1,000× faster on a GPU, or it can run no faster at all, depending on how the data and code are structured.

Machine learning, video, image processing, databases, compression, JSON parsing, cryptography and search engines all depend on data parallelism. This chapter explains how it works so you can tell when it applies.

## First principle: apply the same operation to many values at once

Most work in data-heavy programs is "do this to every element". Instead of decoding and executing one instruction per element, hardware can execute **one instruction on a vector of elements** (SIMD), or run **thousands of lightweight threads that execute the same program in lockstep** (GPUs). Both save the cost of controlling each operation separately and spend it on arithmetic instead.

## SIMD on CPUs

**SIMD** (Single Instruction, Multiple Data) registers hold several values:

| Extension | Register width | float32 per register | Where |
|---|---|---|---|
| SSE2–SSE4.2 | 128-bit (`xmm`) | 4 | All x86-64 |
| AVX, AVX2 (+FMA) | 256-bit (`ymm`) | 8 | x86 since ~2013 (Haswell); x86-64-v3 baseline |
| AVX-512 | 512-bit (`zmm`), plus mask registers | 16 | Intel servers, AMD Zen 4/5 |
| NEON (ASIMD) | 128-bit (`v0`–`v31`) | 4 | All ARM64 |
| SVE / SVE2 | 128–2048-bit, length-agnostic | varies | AWS Graviton 3/4, newer ARM servers |

An AVX2 core with two FMA (fused multiply-add) units performs 2 units × 8 floats × 2 operations (multiply + add) = **32 float operations per cycle**. At 4 GHz that is 128 GFLOPS per core.

### Auto-vectorization

Compilers vectorize simple loops automatically at `-O2` (GCC 12+) or `-O3`:

```c
void saxpy(float *restrict y, const float *restrict x, float a, int n) {
    for (int i = 0; i < n; i++)
        y[i] = a * x[i] + y[i];
}
```

`gcc -O3 -march=x86-64-v3` produces a loop like:

```text
.L4:
        vmovups ymm0, YMMWORD PTR [rsi+rax]      ; load 8 floats of x
        vfmadd213ps ymm0, ymm1, YMMWORD PTR [rdi+rax]  ; ymm0 = a*x + y, 8 at once
        vmovups YMMWORD PTR [rdi+rax], ymm0      ; store 8 floats of y
        add     rax, 32
        cmp     rax, rdx
        jne     .L4
```

Ask the compiler what it did: `gcc -O3 -fopt-info-vec-missed` or `clang -Rpass=loop-vectorize -Rpass-missed=loop-vectorize`.

Things that **prevent** auto-vectorization:

| Obstacle | Why | Fix |
|---|---|---|
| Possible pointer aliasing (`x` and `y` might overlap) | Vector loads could read values that a previous iteration should have written | `restrict` in C; separate arrays; compilers may add runtime overlap checks |
| Loop-carried dependencies (`a[i] = a[i-1] + b[i]`) | Each iteration needs the previous result | Different algorithm (parallel prefix sum) |
| Floating-point reductions (`sum += x[i]`) | Reordering changes rounding | `-ffast-math`/`-fassociative-math`, or explicit multiple accumulators |
| Function calls in the loop | Unknown side effects | Inline, or use vectorized math libraries |
| Complex control flow | Branches per element | Masks/blends, branch-free code |
| Array of structs with strided access | Non-contiguous loads | Structure of arrays (Chapter 4) |
| Build target too old | Default `-march=x86-64` only allows SSE2 | Compile for your fleet: `-march=x86-64-v3`, or dispatch at runtime |

### Explicit SIMD

When the compiler cannot, libraries and intrinsics do it by hand:

```c
#include <immintrin.h>
/* count bytes equal to c in buf, 32 at a time (AVX2) */
size_t count_byte(const unsigned char *buf, size_t n, unsigned char c) {
    __m256i needle = _mm256_set1_epi8(c);
    size_t count = 0, i = 0;
    for (; i + 32 <= n; i += 32) {
        __m256i chunk = _mm256_loadu_si256((const __m256i *)(buf + i));
        __m256i eq = _mm256_cmpeq_epi8(chunk, needle);          /* 0xFF where equal */
        count += __builtin_popcount(_mm256_movemask_epi8(eq));  /* 1 bit per byte */
    }
    for (; i < n; i++) count += (buf[i] == c);                  /* tail */
    return count;
}
```

Portable explicit SIMD exists in many languages: C++ `std::experimental::simd` (standardized as `std::simd` in C++26), Rust `std::simd` (nightly) and crates like `wide`, Java's **Vector API** (`jdk.incubator.vector`), .NET `System.Numerics.Vector<T>`, Go assembly or `simd` proposals, and WebAssembly SIMD (128-bit) in browsers.

### Where SIMD shows up in real systems

- **simdjson** parses JSON at gigabytes per second per core using SIMD to find structural characters; similar techniques are in `orjson`, `sonic` (Go) and JVM parsers.
- **Hyperscan**/Vectorscan regex engines, `ripgrep`, and `memchr` implementations scan text 16–64 bytes at a time.
- **Databases**: ClickHouse, DuckDB, Velox and Snowflake use vectorized execution — operators process batches of 1,000–10,000 values in columnar arrays with SIMD-friendly loops (Book 21).
- **Compression** (zstd, LZ4), **hashing** (xxHash, CRC32 with dedicated instructions), **cryptography** (AES-NI and ARM crypto extensions make AES-GCM run at several GB/s per core), base64, UTF-8 validation.
- **Video and image codecs** (libavcodec, libvips), and ML inference on CPUs (oneDNN, llama.cpp quantized kernels).

!!! challenge "Checkpoint: see vectorisation"
    Compile a loop adding two float arrays with `-O3 -march=native` and inspect the assembly for vector instructions (`vaddps` with `ymm` or `zmm` registers on x86, or `fadd` with `v` registers on ARM). You are ready to continue if you can find them and explain how many floats each instruction processes.

## GPUs

### The design idea

A CPU core spends most of its silicon on making **one** thread fast: big caches, branch prediction, out-of-order execution. A GPU spends it on **many arithmetic units**, and hides memory latency by switching between thousands of threads instead of by caching and speculating.

| | High-end CPU (2025) | Data-center GPU (NVIDIA H100/B200 class) |
|---|---|---|
| Cores / SMs | 64–192 cores | ~130–150 streaming multiprocessors (SMs) |
| Threads in flight | 128–384 | 200,000+ |
| FP32 throughput | ~5–10 TFLOPS | 60–80+ TFLOPS (vector units) |
| Low-precision matrix throughput | ~tens of TFLOPS (AMX/AVX-512) | ~1,000–4,500 TFLOPS (BF16/FP8 tensor cores; higher with sparsity/FP4) |
| Memory bandwidth | 300–600 GB/s (DDR5) | 3–8 TB/s (HBM3/HBM3e) |
| Memory capacity | Up to TBs | 80–192 GB per GPU |

### The execution model (CUDA terms)

- You write a **kernel**: a function executed by many threads, each with an index.
- Threads are grouped into **blocks** (up to 1,024 threads), which run on one SM and can share fast on-chip **shared memory** and synchronize.
- The hardware schedules threads in **warps of 32** (AMD: wavefronts of 32 or 64). All threads in a warp execute the same instruction at the same time — **SIMT** (single instruction, multiple threads).

```cuda
__global__ void saxpy(int n, float a, const float *x, float *y) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;   // global thread index
    if (i < n) y[i] = a * x[i] + y[i];
}

// launch enough 256-thread blocks to cover n elements
saxpy<<<(n + 255) / 256, 256>>>(n, 2.0f, d_x, d_y);
```

Rules that decide GPU performance:

| Rule | Reason |
|---|---|
| **Have enough parallelism** — at least tens of thousands of threads | Latency hiding needs many warps ready to run while others wait for memory |
| **Coalesce memory access** — neighbouring threads read neighbouring addresses | The memory system serves a warp's 32 loads as a few wide transactions; scattered access multiplies traffic |
| **Avoid warp divergence** | If threads in a warp take different branches, the warp runs both paths with some threads masked off |
| **Reuse data in shared memory and registers** | HBM is fast but still the bottleneck for low-intensity kernels |
| **Minimize host ↔ device transfers** | PCIe 5.0 x16 gives ~64 GB/s each way, far below on-GPU bandwidth; keep data on the GPU |
| **Use tensor cores for matrix math** | Dedicated units multiply small matrix tiles (e.g., 16×16) in low precision, an order of magnitude faster than general FP32 units |

### Why machine learning runs on GPUs

Training and running neural networks is dominated by **matrix multiplications** (and attention, which is also matrix multiplication — Book 31). Matrix multiply has high arithmetic intensity (O(n³) operations on O(n²) data), so it can use the enormous compute of tensor cores instead of being limited by memory.

But not everything is compute-bound. **LLM inference token generation** reads every model weight once per generated token for small batches: a 70-billion-parameter model in 16-bit weights is 140 GB per token step. That is **memory-bandwidth-bound**, which is why:

- Generating tokens is roughly *bandwidth ÷ model size* fast for one request (3.35 TB/s ÷ 140 GB ≈ 24 steps per second on an H100 if the model fit on one GPU).
- **Batching** many users' requests together amortizes each weight read across many tokens.
- **Quantization** (8-bit, 4-bit weights) speeds up inference roughly in proportion to the bytes saved.
- KV caches, speculative decoding and FlashAttention (which avoids writing the large attention matrix to HBM) are all memory-traffic optimizations.

These are the same roofline ideas as in Chapter 4 and Chapter 8, applied to a different chip.

### The GPU software stack

| Layer | Examples |
|---|---|
| Frameworks | PyTorch, JAX, TensorFlow |
| Compilers / kernel languages | Triton, XLA, TorchInductor, Mojo |
| Libraries | cuBLAS, cuDNN, NCCL (multi-GPU communication), CUTLASS, FlashAttention |
| Platforms | CUDA (NVIDIA), ROCm/HIP (AMD), Metal (Apple), oneAPI/SYCL (Intel), Vulkan compute, WebGPU (browsers) |

Most engineers never write CUDA. You will, however, choose instance types, batch sizes, precision, and decide whether a workload belongs on a GPU at all. A useful first check: is the work data-parallel, large enough (millions of elements), and does it stay on the GPU long enough to amortize transfers?

## Other accelerators

| Accelerator | What it does | Examples |
|---|---|---|
| **TPU** | Google's matrix-multiply ASIC with systolic arrays, designed for neural networks | Google Cloud TPU v5e/v5p/Trillium |
| **Other AI chips** | Training/inference ASICs | AWS Trainium/Inferentia, Cerebras, Groq LPUs |
| **NPUs** | Low-power inference in phones and laptops | Apple Neural Engine, Qualcomm Hexagon, Intel/AMD NPUs |
| **SmartNICs / DPUs** | Offload networking, storage and security from host CPUs | AWS Nitro cards, NVIDIA BlueField |
| **FPGAs** | Reconfigurable hardware for specific pipelines | Low-latency trading, network functions, some video encoding |
| **Fixed-function units** | Video encode/decode, crypto, compression | NVENC/NVDEC, Intel QuickAssist, AES instructions |

The trend is **specialization**: general-purpose CPU single-thread performance improves only ~5–15% per year, so large gains come from hardware specialized for a workload. As an engineer, the question becomes "which hardware should this workload run on?" — a cost and architecture decision as much as a performance one.

## Choosing the right level of parallelism

| Workload | Best fit |
|---|---|
| Branchy logic, pointer-heavy data structures, request handling | Many CPU cores (threads/processes) |
| Simple loops over arrays (filters, sums, transforms) | SIMD on CPU (often automatic) |
| Analytical queries over columns | Vectorized CPU engines; GPUs for very large scans in specialized databases |
| Large dense linear algebra, neural networks, image/video at scale | GPUs / TPUs |
| Small, latency-critical operations | CPU — GPU launch and transfer overhead (microseconds to milliseconds) dominates |

## What comes next

Computation is only half of a system; data must also come from and go to storage and the network. Chapter 7 covers DRAM, SSDs, disks, PCIe and network cards, and the numbers that should shape your designs.

!!! summary "Chapter summary"
    - SIMD applies one instruction to 4–16 values (SSE, AVX2, AVX-512, NEON, SVE). Compilers auto-vectorize simple loops when aliasing, dependencies and control flow allow; libraries use intrinsics for the rest.
    - SIMD powers fast JSON parsing, regex, hashing, compression, crypto and vectorized databases.
    - GPUs run hundreds of thousands of threads in 32-wide warps, hide latency by switching warps, and offer TB/s memory bandwidth and huge tensor-core throughput.
    - GPU performance depends on parallelism, coalesced memory access, avoiding divergence, data reuse and minimal host transfers.
    - Neural network training is compute-bound matrix math; LLM token generation is often memory-bandwidth-bound — hence batching and quantization.
    - Specialized accelerators (TPUs, NPUs, DPUs, codecs) are where large performance gains now come from.

!!! exercise "Exercises"
    1. Compile the `saxpy` loop with `-O2`, `-O3 -march=x86-64-v2` and `-O3 -march=x86-64-v3` in Compiler Explorer. Identify the vector width each time.
    2. Write a loop that the compiler refuses to vectorize; use `-fopt-info-vec-missed` to read why, then fix it.
    3. Benchmark the `count_byte` AVX2 function against a simple loop and against `memchr`-based counting on a 1 GB buffer.
    4. Using PyTorch on a GPU (Colab is fine), time a 8192 × 8192 matrix multiplication in float32 and bfloat16, and time copying the matrices to the GPU. Compute achieved TFLOPS.
    5. Estimate tokens per second for a 8B-parameter model in 4-bit weights on a GPU with 1 TB/s memory bandwidth at batch size 1. Explain your assumptions.

!!! quiz "Quiz"
    1. Why can a compiler not automatically vectorise `for (i...) a[i] = a[i-1] + b[i];`?
    2. What is warp divergence on a GPU, and why does it hurt performance?
    3. Why is a GPU often slower than a CPU for a small task such as sorting 1,000 numbers?
    4. Why do large language models need GPUs with high memory bandwidth, not only high compute?
    5. When should you use multiple threads, SIMD or a GPU for a data-processing task?
