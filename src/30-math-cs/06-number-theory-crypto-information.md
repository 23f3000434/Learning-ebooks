# Number Theory, Cryptography, Information Theory and Floating Point

## The problem

TLS, SSH, JWT signatures, passkeys and blockchains all rest on a few results from number theory. Compression, error-correcting codes and the "entropy" of passwords come from information theory. And `0.1 + 0.2` printing `0.30000000000000004` comes from how computers represent real numbers. Engineers do not need to invent cryptography, and must not. They do need to understand what it guarantees, why keys have the sizes they have, why some constructions are broken, and why money must not be stored as floating point.

## First principle: modular arithmetic gives operations that are easy to compute but believed hard to reverse, which is the basis of public-key cryptography; entropy measures information and unpredictability; and floating point approximates real numbers with fixed precision, so equality and accumulation need care

## Modular arithmetic

**a mod n** is the remainder of a divided by n. Arithmetic modulo n "wraps around", like a clock with n hours.

```text
17 mod 5 = 2        (17 = 3·5 + 2)
(a + b) mod n = ((a mod n) + (b mod n)) mod n
(a · b) mod n = ((a mod n) · (b mod n)) mod n
```

Uses throughout computing:

- hash table bucket selection: `hash(key) mod buckets` (Book 20);
- ring buffers: `index = (start + i) % capacity`;
- sharding: `shard = hash(user_id) % 16`, and why changing 16 to 17 remaps almost every key, which consistent hashing fixes (Book 22);
- fixed-width integer overflow: 32-bit unsigned arithmetic is arithmetic mod 2³²;
- check digits (ISBN, IBAN mod 97, the Luhn algorithm for card numbers).

Watch out: in C, Java, JavaScript and Go, the `%` of a negative number is negative (`-7 % 3 == -1`). Python's `%` follows the divisor's sign (`-7 % 3 == 2`). Use `((a % n) + n) % n` when you need a non-negative result.

### GCD and modular inverses

The **greatest common divisor** comes from Euclid's algorithm, the oldest algorithm still in daily use:

```text
gcd(1071, 462): 1071 = 2·462 + 147;  462 = 3·147 + 21;  147 = 7·21 + 0  →  gcd = 21
```

The **extended Euclidean algorithm** also finds x and y with ax + ny = gcd(a, n). When gcd(a, n) = 1, x is the **modular inverse** of a: a·x ≡ 1 (mod n). Python 3.8+ computes it with `pow(a, -1, n)`.

### Primes and fast exponentiation

Primes are integers greater than 1 with no divisors other than 1 and themselves. Facts that matter:

- **Fermat's little theorem**: for a prime p and an a not divisible by p, a^(p−1) ≡ 1 (mod p). Probabilistic primality tests such as **Miller–Rabin** build on this. They test 2048-bit numbers in milliseconds.
- **Modular exponentiation** by repeated squaring computes a^e mod n in O(log e) multiplications, even for 2048-bit e. Python's three-argument `pow(a, e, n)` does this.
- Multiplying two large primes is easy. **Factoring** their product is believed to be infeasible for classical computers at sufficient size. The largest RSA challenge number factored publicly is RSA-250 (829 bits, in 2020), which took about 2,700 core-years.

## Public-key cryptography

### RSA, in numbers small enough to follow

1. Choose primes p = 61 and q = 53. Then n = p·q = **3233**.
2. φ(n) = (p − 1)(q − 1) = **3120**.
3. Choose a public exponent e = 17, with gcd(17, 3120) = 1.
4. The private exponent d = e⁻¹ mod φ(n) = **2753** (17 · 2753 = 46801 = 15 · 3120 + 1).
5. Encrypt the message m = 65: c = 65¹⁷ mod 3233 = **2790**.
6. Decrypt: 2790²⁷⁵³ mod 3233 = **65**.

The public key (n, e) can be shared. Recovering d requires φ(n), which requires factoring n. Real RSA uses moduli of 2048–4096 bits, and it uses **padding** schemes: OAEP for encryption, PSS for signatures. "Textbook RSA" as shown here is deterministic and malleable, and therefore insecure. **Signatures** reverse the roles: sign with the private key, verify with the public key.

### Diffie–Hellman key exchange

Two parties agree on a shared secret over a public channel. With public parameters g = 5 and p = 23:

```text
Alice picks a = 6, sends A = 5⁶ mod 23 = 8
Bob picks b = 15, sends B = 5¹⁵ mod 23 = 19
Alice computes B^a = 19⁶ mod 23 = 2;   Bob computes A^b = 8¹⁵ mod 23 = 2   → shared secret 2
```

An eavesdropper sees 5, 23, 8 and 19, but computing a from 8 = 5ᵃ mod 23 is the **discrete logarithm problem**, which is infeasible at real sizes. TLS 1.3 uses **ephemeral** Diffie–Hellman, with fresh secrets for each connection, so recorded traffic stays secret even if the server's long-term key is stolen later (**forward secrecy**, Book 19).

### Elliptic curves

**Elliptic-curve cryptography** (ECC) replaces multiplication mod p with addition of points on an elliptic curve over a finite field. The equivalent "discrete log" problem is much harder per bit, so 256-bit ECC keys give security comparable to 3072-bit RSA, with faster operations and smaller signatures.

- **X25519** is used for key exchange in TLS, SSH, Signal and WireGuard.
- **Ed25519** and **ECDSA P-256** are used for signatures: SSH keys, JWTs with `EdDSA` or `ES256`, passkeys (WebAuthn), and code signing.

### Post-quantum cryptography

A large quantum computer running **Shor's algorithm** would break RSA and elliptic-curve cryptography by solving factoring and discrete logarithms efficiently. No such machine exists yet. The threat is "harvest now, decrypt later": recorded traffic could be decrypted years from now. NIST published the first post-quantum standards in August 2024:

- **ML-KEM** (from Kyber; FIPS 203) for key encapsulation;
- **ML-DSA** (from Dilithium; FIPS 204) and **SLH-DSA** (from SPHINCS+; FIPS 205) for signatures.

Chrome, Firefox, Cloudflare and OpenSSH have deployed **hybrid** key exchange, X25519 combined with ML-KEM-768, so connections stay safe if either scheme holds. Expect migrations of signatures and certificates over the coming years.

## Hash functions, MACs and their properties

A **cryptographic hash function** maps any input to a fixed-size digest (SHA-256: 256 bits). It must have:

- **preimage resistance**: given h, you cannot find m with H(m) = h;
- **second-preimage resistance**: given m, you cannot find another m′ with the same hash;
- **collision resistance**: you cannot find any two inputs with the same hash. Generic attacks need about 2^(n/2) work, which is the birthday bound (Chapter 2).

MD5 and SHA-1 are **broken** for collision resistance. A practical SHA-1 collision was demonstrated in 2017 (SHAttered). Use SHA-256, SHA-3 or BLAKE3.

- **HMAC** (hash-based message authentication code) proves that a message came from someone holding a shared key and was not modified. It is used in webhook signatures (Stripe, GitHub), JWTs with HS256, and API request signing (AWS SigV4). Compare MACs with **constant-time** comparison (`hmac.compare_digest`) to avoid timing attacks.
- **Password hashing** must be deliberately **slow and memory-hard**: Argon2id, scrypt or bcrypt with per-user salts (Book 09). A single GPU computes billions of SHA-256 hashes per second, so a fast hash makes stolen password databases easy to crack.

## Information theory

Claude Shannon (1948) defined the **entropy** of a random source as the average information per symbol, in bits:

```text
H = −Σ pᵢ log₂ pᵢ
fair coin:                 H = 1 bit
coin with 90% heads:       H = 0.469 bits    (predictable → less information)
8 equally likely values:   H = 3 bits
```

Consequences:

- **Compression limits**: no lossless compressor can, on average, encode a source in fewer bits than its entropy. Text compresses well because it is predictable. Encrypted or random data does not compress at all, so compress **before** encrypting. Compressing secrets together with attacker-controlled data leaks information through the compressed size, which is the basis of the CRIME and BREACH attacks.
- **Huffman coding** assigns shorter codes to more frequent symbols (Book 20, Chapter 7). Arithmetic coding and ANS (used in zstd) get even closer to the entropy limit.
- **Password and key strength** are measured in entropy bits, **if the choice is uniformly random**:
  - 8 random lowercase letters: 8 · log₂ 26 = **37.6 bits**, which is crackable offline;
  - 12 random alphanumeric characters: 12 · log₂ 62 = **71.5 bits**;
  - 4 random words from a 7,776-word Diceware list: 4 · log₂ 7776 = **51.7 bits**; 6 words give 77.5 bits.

  Human-chosen passwords have far less entropy than their length suggests, because people pick patterns. Hence password managers, passkeys and slow password hashing.
- **Randomness for security** must come from a cryptographically secure generator: `crypto.getRandomValues`, Python's `secrets`, Java's `SecureRandom`, `/dev/urandom` or `getrandom()`. Never use `Math.random()` or `random.random()` for tokens, session IDs or keys. Their outputs are predictable from previous outputs.
- **Channel capacity and error correction**: Shannon proved that reliable communication over a noisy channel is possible below its capacity. Error-correcting codes are what achieve it:
  - Reed–Solomon in QR codes, CDs and RAID 6;
  - LDPC codes in Wi-Fi, 5G and SSDs;
  - ECC memory, which corrects single-bit errors (Book 16);
  - **erasure coding** in storage systems. S3, HDFS and Ceph store data as, for example, 10 data + 4 parity fragments: any 10 of the 14 recover the data, at 1.4× storage instead of 3× for triple replication.
- **Cross-entropy and KL divergence** measure how one probability distribution differs from another. Cross-entropy is the standard loss for training classifiers and language models (Book 31). A language model's **perplexity** is 2 to the power of its cross-entropy in bits: the effective number of equally likely next tokens it is choosing between.

## Floating-point arithmetic

Computers represent real numbers with **IEEE 754** floating point: a sign, an exponent and a fraction (mantissa). A 64-bit double has 53 bits of precision, about 15–17 significant decimal digits, and covers a range of roughly 10⁻³⁰⁸ to 10³⁰⁸.

```python
>>> 0.1 + 0.2
0.30000000000000004
>>> 0.1 + 0.2 == 0.3
False
>>> float(2**53 + 1)
9007199254740992.0          # 2^53 + 1 is not representable; integers above 2^53 lose precision
```

0.1 has no exact binary representation, just as 1/3 has no exact decimal one, so it is stored as the nearest double. Rules that follow:

- **Never compare floats with `==`** after arithmetic. Compare with a tolerance suited to the magnitudes: `math.isclose(a, b, rel_tol=1e-9)`.
- **Never use floating point for money.** Use integer minor units (paise, cents) or decimal types (`BigDecimal`, Python `Decimal`, PostgreSQL `NUMERIC`), as in Book 26, Chapter 1 and Book 27, Chapter 3. Rounding errors accumulate across millions of transactions and create discrepancies in reconciliation.
- **JavaScript numbers are doubles.** Integer IDs above 2⁵³ − 1 (9,007,199,254,740,991), such as 64-bit snowflake IDs, are silently corrupted by `JSON.parse`. Send them as strings, or use `BigInt`. Twitter's API added `id_str` fields for this reason.
- **Summation order matters.** Adding many small numbers to a large one loses them, because floating-point addition is not associative. Kahan summation, or summing in sorted order, improves accuracy. Parallel reductions can produce slightly different results from run to run, which matters for reproducible ML training and for financial reports.
- **Special values**: `+Infinity`, `−Infinity` and `NaN` (not a number). `NaN != NaN` is true, and NaN propagates silently through computations. Check for it explicitly in pipelines and ML training (Chapter 5).
- **Catastrophic cancellation**: subtracting nearly equal numbers loses significant digits. Numerical algorithms are rearranged to avoid it, for example the stable variance formula (Welford's algorithm) instead of E[X²] − E[X]².
- **Lower-precision formats** trade accuracy for speed and memory, especially in ML:
  - float32 (24-bit precision);
  - float16 and bfloat16. bfloat16 keeps float32's exponent range with only 8 bits of precision, and is the standard format for training large models.
  - FP8 and 4-bit formats for inference **quantization**, which shrinks models 2–4× with small accuracy loss (Books 10 and 31).

!!! summary "Chapter summary"
    - Modular arithmetic underlies hashing, sharding, ring buffers, overflow and check digits; mind negative remainders; Euclid's algorithm gives GCDs and modular inverses; primality tests and fast exponentiation make big-number crypto practical.
    - RSA (worked: n = 3233, e = 17, d = 2753, 65 → 2790 → 65) relies on factoring; Diffie–Hellman (shared secret 2 in the example) relies on discrete logs and gives forward secrecy; elliptic curves (X25519, Ed25519, P-256) give equal security with small keys; post-quantum ML-KEM and ML-DSA are being deployed in hybrid form.
    - Cryptographic hashes need preimage, second-preimage and collision resistance (MD5 and SHA-1 broken); HMAC authenticates messages with constant-time comparison; passwords need slow, memory-hard hashes.
    - Entropy (1 bit fair coin, 0.469 bits at 90/10) bounds compression, measures password strength (Diceware 4 words = 51.7 bits), demands CSPRNGs for secrets, and leads to error correction and erasure coding; cross-entropy trains models.
    - IEEE 754 doubles have 53-bit precision: compare with tolerances, never store money in floats, send 64-bit IDs as strings to JavaScript, mind summation order, NaN and cancellation, and use low-precision formats deliberately.

!!! summary "Book 30 summary"
    You can now reason precisely with logic, quantifiers, sets, relations, induction and loop invariants; compute counts and probabilities for collisions, availability, retries, expected costs and Bayesian alert precision; describe latency with percentiles, quantify uncertainty, apply Little's law and queueing behaviour, and plan capacity; use vectors, matrices, eigenvectors and SVD for graphics, search, recommendations and neural networks; apply exponentials, logarithms, derivatives, gradient descent and backpropagation; and understand the number theory behind RSA, Diffie–Hellman and elliptic curves, the information theory behind compression and passwords, and the pitfalls of floating point. Next: **Book 31 — Machine Learning and Deep Learning Foundations**.

!!! exercise "Exercises"
    1. Implement the extended Euclidean algorithm and textbook RSA with small primes; then explain three reasons textbook RSA must not be used in practice.
    2. Verify a GitHub or Stripe webhook signature with HMAC-SHA256 and constant-time comparison in your language of choice.
    3. Compute the Shannon entropy of characters in a large text file and compare it with the compression ratio achieved by gzip and zstd.
    4. Demonstrate the loss of a 64-bit snowflake ID in JavaScript's `JSON.parse` and fix the API to send IDs as strings.
    5. Sum one million random floats in three orders (as generated, sorted ascending, with Kahan summation) and compare the results with an exact `Decimal` sum.
