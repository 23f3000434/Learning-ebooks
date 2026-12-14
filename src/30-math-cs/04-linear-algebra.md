# Linear Algebra for Graphics, Search and Machine Learning

## The problem

Embedding search returns "similar" documents, and an engineer needs to understand why two vectors count as close. A CSS transform matrix moves an element to an unexpected place. A recommendation system compresses a user–item matrix. A neural network is described as "matrix multiplications with non-linearities". Linear algebra is the language of graphics, machine learning, search and scientific computing. Engineers need a working, computational understanding of it, not abstract proofs. Every numerical example in this chapter was computed with NumPy.

## First principle: vectors represent points, directions or feature lists; matrices represent linear transformations and datasets; and most of graphics and machine learning is computing products, distances and decompositions of them efficiently

## Vectors

A vector is an ordered list of numbers. It can mean:

- a point or a direction in space: (x, y, z) in graphics and physics;
- a set of features describing an item: [price, weight, rating, days_since_launch];
- an **embedding**: a learned list of 384–3,072 numbers representing the meaning of a text, image or user (Book 10).

Operations:

| Operation | Definition | Meaning |
|---|---|---|
| Addition | (a₁+b₁, a₂+b₂, …) | Combine displacements; average embeddings |
| Scalar multiplication | (c·a₁, c·a₂, …) | Scale |
| **Dot product** | a·b = Σ aᵢbᵢ | Similarity / projection; the core operation of ML |
| **Norm (length)** | ‖a‖ = √(Σ aᵢ²) | Magnitude (L2 norm); L1 norm = Σ\|aᵢ\| |
| Distance | ‖a − b‖ | How far apart two points are |

### Similarity measures

**Cosine similarity** is the dot product of two vectors divided by the product of their lengths. It is the cosine of the angle between them, ranging from −1 (opposite) through 0 (unrelated) to 1 (same direction):

```text
cos(a, b) = a·b / (‖a‖ ‖b‖)

a = (1, 2, 3), b = (2, 4, 6.5):   cos = 0.9993   (almost the same direction)
a = (1, 2, 3), c = (−3, 0, 1):    cos = 0.0      (perpendicular: a·c = −3 + 0 + 3 = 0)
```

Cosine ignores magnitude, which suits text embeddings, where direction carries meaning. If vectors are **normalized** to length 1, cosine similarity equals the dot product, and Euclidean distance is a simple function of it (‖a − b‖² = 2 − 2·a·b). Vector databases therefore normalize embeddings and use dot products, which are fastest on SIMD and GPU hardware.

Exact nearest-neighbour search compares the query against every vector: O(n·d). For a million 1,536-dimensional vectors, that is about 1.5 billion multiply-adds per query. **Approximate nearest-neighbour** indexes reduce this to milliseconds, trading a small loss in recall:

- **HNSW**: navigable small-world graphs (pgvector, Qdrant, Weaviate, OpenSearch).
- **IVF**: clustering into cells and searching only the nearest cells.
- **Product quantization**: compressing vectors into short codes (FAISS).

Book 10 covers retrieval systems that use them.

## Matrices

A matrix is a rectangular array of numbers. It has two main roles:

1. **A dataset**: rows are samples (users, documents, pixels) and columns are features.
2. **A linear transformation**: multiplying a vector by a matrix rotates, scales, shears or projects it.

**Matrix multiplication**: (AB)ᵢⱼ = Σₖ AᵢₖBₖⱼ. An m×n matrix times an n×p matrix gives an m×p matrix, at a cost of m·n·p multiply-adds. Properties that matter:

- It is **not commutative**: AB ≠ BA in general. Order matters, which is why the order of CSS and graphics transforms changes the result.
- It is **associative**: (AB)C = A(BC). The order of evaluation still changes the cost. For matrices of size 1000×10, 10×1000 and 1000×10, computing (AB)C costs 1000·10·1000 + 1000·1000·10 = 20M operations, while A(BC) costs 10·1000·10 + 1000·10·10 = 0.2M. That is a 100× difference for the same result. Tensor libraries and query optimizers choose the order for this reason.

### Transformations in graphics

A 2×2 matrix transforms 2-D vectors. Rotating (1, 0) by 90° counter-clockwise:

```text
R = [ 0  −1 ]       R · (1, 0) = (0, 1)
    [ 1   0 ]
general rotation by θ:  [ cos θ  −sin θ ]
                        [ sin θ   cos θ ]
```

**Homogeneous coordinates** add one dimension so that translation, which is not linear, also becomes a matrix multiplication. A 2-D point becomes (x, y, 1), and transformations become 3×3 matrices. 3-D graphics uses 4×4 matrices for points (x, y, z, 1). One combined matrix then applies scale, rotation, translation and perspective to millions of vertices on the GPU.

CSS exposes the same mathematics. `transform: matrix(a, b, c, d, e, f)` is the 3×3 homogeneous matrix [[a, c, e], [b, d, f], [0, 0, 1]]. `transform: translateX(100px) rotate(45deg)` applies the functions from right to left to the element's points: rotate first, then translate. `rotate(45deg) translateX(100px)` gives a different position. GPU compositing of transforms is why animating `transform` is cheap while animating layout properties is expensive (Book 04).

### Systems of linear equations and least squares

Ax = b represents many equations at once. With more equations than unknowns, which is the normal case with measured data, no exact solution exists. **Least squares** finds the x that minimizes ‖Ax − b‖², through the normal equations AᵀAx = Aᵀb. In practice, numerically stable QR or SVD methods are used (`numpy.linalg.lstsq`).

The latency regression in Chapter 3 is exactly this. A has rows [1, size], b holds the measured latencies, and the solution x = (8.09, 0.397) gives the intercept and slope.

## Eigenvalues, eigenvectors and PCA

An **eigenvector** v of a square matrix A is a direction that A only stretches: Av = λv, where the **eigenvalue** λ is the stretch factor. Applications:

- **PageRank** is the principal eigenvector of the web's link matrix. It is the stationary distribution of a random surfer, computed by repeatedly multiplying a vector by the matrix (power iteration).
- **Stability analysis**: the eigenvalues of a system's update matrix tell whether repeated application grows, shrinks or oscillates. In neural networks, products of weight matrices whose eigenvalues are above or below 1 cause exploding or vanishing gradients (Book 31).
- **Principal component analysis (PCA)**: the eigenvectors of a dataset's covariance matrix are the directions of greatest variance.

PCA on 1,000 generated points where the second feature ≈ 2 × the first feature plus noise:

```text
covariance matrix:  [[0.955  1.939]
                     [1.939  4.199]]
eigenvalues:        5.106 and 0.049
explained variance: 99.1% along the first principal component, 0.9% along the second
first component:    (0.423, 0.906) — the direction of the line y ≈ 2x (normalized)
```

One dimension captures 99% of the information in this data. PCA is used to reduce dimensionality before other algorithms, to visualize high-dimensional embeddings in 2-D (along with non-linear methods such as UMAP and t-SNE), to remove noise, and to compress embeddings.

## Singular value decomposition

Every m×n matrix can be factored as **A = U Σ Vᵀ**, where U and V have orthonormal columns and Σ is diagonal with non-negative **singular values** in decreasing order. Keeping only the k largest singular values gives the **best rank-k approximation** of A in the least-squares sense (the Eckart–Young theorem).

Example: a 4×4 rating matrix of 4 users × 4 movies, where users 1 and 2 like the first two movies and users 3 and 4 like the last two:

```text
R = [[5, 4, 0, 1],
     [4, 5, 1, 0],
     [1, 0, 5, 4],
     [0, 1, 4, 5]]

singular values: 10.0, 8.0, 1.414, 1.414

rank-2 approximation:
     [[4.5, 4.5, 0.5, 0.5],
      [4.5, 4.5, 0.5, 0.5],
      [0.5, 0.5, 4.5, 4.5],
      [0.5, 0.5, 4.5, 4.5]]
```

Two singular values (10 and 8) dominate. The rank-2 approximation keeps the structure, two groups of users with two genre preferences, and smooths away the individual noise.

This is the idea behind **matrix-factorization recommender systems**, made famous by the Netflix Prize (2006–2009). Users and items get low-dimensional latent vectors whose dot products predict ratings, and missing entries are filled in by the approximation. SVD-based ideas also appear in:

- latent semantic analysis of text, a precursor of embeddings;
- image compression;
- pseudo-inverses for least squares;
- **LoRA** fine-tuning of large language models, which learns low-rank updates ΔW = BA (with B of size d×r and A of size r×d, r ≪ d) instead of full weight matrices. It cuts trainable parameters by orders of magnitude (Books 10 and 31).

## Linear algebra inside neural networks

A fully connected neural network layer computes **y = activation(Wx + b)**: a matrix–vector product, a bias, and a non-linear function. A batch of inputs turns this into a matrix–matrix product. Transformers (Book 31) are mostly large matrix multiplications:

- the query, key and value projections;
- the attention scores QKᵀ;
- the attention-weighted sum of values;
- the feed-forward layers.

Each attention score is a dot product measuring how relevant one token is to another, scaled by √d and normalized with **softmax**:

```text
softmax(z)ᵢ = e^(zᵢ) / Σⱼ e^(zⱼ)
softmax([2.0, 1.0, 0.1]) = [0.659, 0.242, 0.099]
```

Softmax converts arbitrary scores into probabilities that sum to 1 and emphasize the largest score. Implementations subtract the maximum before exponentiating, to avoid overflow (Chapter 6, floating point).

That is why AI hardware is designed around matrix multiplication: GPU tensor cores, Google's TPUs and Apple's neural engines. It is also why performance engineering for ML is about memory bandwidth and data movement between memory levels (FlashAttention's tiling, Book 16, Chapter 6) as much as about arithmetic.

## Computing it efficiently

- **Never write your own matrix multiplication for real work.** Optimized BLAS libraries (OpenBLAS, Intel MKL, Apple Accelerate) and GPU libraries (cuBLAS) use blocking for caches, SIMD and multithreading, and run 10–100× faster than naive triple loops. NumPy, PyTorch, Eigen and ND4J all call them.
- **Vectorize**: express computations as whole-array operations (`X @ W + b`), not Python loops over elements.
- **Memory layout matters**: row-major (C, NumPy default) versus column-major (Fortran, MATLAB) layouts change which traversal order is cache-friendly (Book 16, Chapter 4).
- **Sparse matrices** store only non-zero entries (CSR and CSC formats). Graphs, user–item interactions and bag-of-words features are mostly zeros, and dense storage of a 10⁶ × 10⁶ matrix of 8-byte doubles would need 8 TB.
- **Numerical stability**: solve systems with factorizations (`solve`, `lstsq`) rather than explicit inverses, which are slower and amplify rounding errors. Watch the **condition number**, which measures how much a matrix amplifies input errors.

!!! summary "Chapter summary"
    - Vectors represent points, features and embeddings; dot products, norms and distances measure similarity; cosine similarity compares directions (0.9993 vs 0.0 in the worked examples), equal to the dot product for normalized vectors.
    - Exact nearest-neighbour search is O(n·d); HNSW, IVF and product quantization make it approximate and fast.
    - Matrices are datasets and transformations; multiplication is not commutative but is associative, and evaluation order can change cost 100×; homogeneous coordinates make translation a matrix product (CSS and GPU transforms).
    - Least squares fits models to over-determined data; eigenvectors explain PageRank, stability and PCA (99.1% of variance in one component in the example).
    - SVD gives optimal low-rank approximations: recommender systems, LSA, compression, LoRA.
    - Neural networks are matrix products plus non-linearities and softmax; use BLAS/GPU libraries, vectorization, sparse formats and stable factorizations.

!!! exercise "Exercises"
    1. Embed 1,000 short texts with an embedding model, normalize them, and implement exact top-5 search with a matrix product; compare with an HNSW index on recall and speed.
    2. Compose CSS transforms in two orders, compute the resulting matrices by hand, and verify with `getComputedStyle` in a browser.
    3. Fit a latency model with `numpy.linalg.lstsq` from your own measurements of an endpoint at several payload sizes.
    4. Run PCA on a dataset with 20 features and plot explained variance; decide how many components keep 95% of the variance.
    5. Build a small matrix-factorization recommender using truncated SVD on the MovieLens 100k dataset and evaluate RMSE on held-out ratings.
