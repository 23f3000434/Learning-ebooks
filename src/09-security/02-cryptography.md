# Cryptography Every Engineer Must Understand

## Where we are

Chapter 1 named the assets and threats. Many defences rely on cryptography, which you have already used: password hashing (Book 05, Chapter 6), HTTPS (Book 00, Chapter 6) and webhook signatures (Book 05, Chapter 7). This chapter explains the primitives (hashes, MACs, symmetric and asymmetric encryption, signatures), how TLS combines them, how to manage keys, and the common mistakes. Book 30 explains the mathematics.

Ideas this chapter uses:

- **Hash function**: a one-way function producing a fixed-size fingerprint (Book 00, Chapter 3).
- **Public and private keys**: a key pair where data encrypted or signed with one can be decrypted or verified with the other (Book 00, Chapter 6).
- **Nonce**: a number used once; many encryption modes are broken if the same key and nonce are reused.

## The problem

Cryptography protects data in transit and at rest, proves identities, and detects tampering. You will almost never implement cryptographic algorithms yourself — and you should not — but you **will** choose and use them, and misuse is common: hashing passwords with SHA-256, reusing nonces, storing encryption keys next to the data, comparing signatures insecurely.

## First principle: use vetted primitives through high-level libraries, and protect the keys

Security of modern cryptography rests on **keys**, not on secret algorithms (Kerckhoffs's principle). Algorithms are public and heavily analyzed. Your job: pick the right primitive for the purpose, use a high-level library correctly, and manage keys carefully.

## The primitives

| Primitive | Purpose | Use | Avoid |
|---|---|---|---|
| **Cryptographic hash** | Fingerprint of data; one-way; collision-resistant | SHA-256, SHA-3, BLAKE3 — file integrity, content addressing, dedup | MD5, SHA-1 (broken for collisions) |
| **Password hashing / KDF** | Slow, salted, memory-hard hashing of low-entropy secrets | **Argon2id**, scrypt, bcrypt | Plain/fast hashes, unsalted hashes |
| **MAC** (message authentication code) | Prove data was created by someone with the shared key and not modified | **HMAC-SHA256** — webhooks, signed cookies, tokens | Plain hash of (secret + data) |
| **Symmetric encryption (AEAD)** | Confidentiality + integrity with one shared key | **AES-256-GCM**, **ChaCha20-Poly1305** | ECB mode, unauthenticated CBC, home-made schemes |
| **Asymmetric encryption / key exchange** | Establish shared secrets with public keys | X25519 (ECDH), RSA-OAEP (legacy) | RSA PKCS#1 v1.5 encryption |
| **Digital signatures** | Prove authorship with a private key; anyone verifies with the public key | **Ed25519**, ECDSA P-256, RSA-PSS | Unverified algorithms, `alg: none` |
| **Random numbers** | Keys, tokens, IDs, nonces | **CSPRNG**: `crypto.randomBytes`, `crypto.randomUUID`, `crypto.getRandomValues` | `Math.random()` for anything security-related |

## Hashing vs encryption vs encoding

| | Reversible? | Needs a key? | Purpose |
|---|---|---|---|
| **Encoding** (Base64, hex, URL encoding) | Yes, by anyone | No | Representation — **not security** |
| **Hashing** | No | No (HMAC uses a key) | Integrity, fingerprints, passwords (with KDFs) |
| **Encryption** | Yes, with the key | Yes | Confidentiality |

!!! danger "Base64 is not encryption"
    JWT payloads, Kubernetes Secrets and Basic Auth headers are Base64 — anyone can decode them. Treat them as plain text.

## Symmetric encryption in practice (Node.js)

```typescript
import { randomBytes, createCipheriv, createDecipheriv } from "node:crypto";

// key: 32 random bytes from a key management system — never hard-coded
export function encrypt(plaintext: string, key: Buffer) {
  const iv = randomBytes(12);                                  // unique nonce per encryption
  const cipher = createCipheriv("aes-256-gcm", key, iv);
  const ciphertext = Buffer.concat([cipher.update(plaintext, "utf8"), cipher.final()]);
  const tag = cipher.getAuthTag();                             // integrity tag
  return Buffer.concat([iv, tag, ciphertext]).toString("base64");
}

export function decrypt(payload: string, key: Buffer) {
  const buf = Buffer.from(payload, "base64");
  const iv = buf.subarray(0, 12), tag = buf.subarray(12, 28), data = buf.subarray(28);
  const decipher = createDecipheriv("aes-256-gcm", key, iv);
  decipher.setAuthTag(tag);                                    // throws if tampered
  return Buffer.concat([decipher.update(data), decipher.final()]).toString("utf8");
}
```

Critical rule: **never reuse a nonce (IV) with the same key in GCM** — it breaks both confidentiality and integrity. Random 96-bit nonces are fine for a moderate number of messages per key; rotate keys. Higher-level libraries (libsodium / `sodium-native`, Google Tink) remove these pitfalls — prefer them for application-level encryption.

## Signatures and MACs in practice

```typescript
import { createHmac, timingSafeEqual } from "node:crypto";

export function sign(data: string, secret: string) {
  return createHmac("sha256", secret).update(data).digest("base64url");
}
export function verify(data: string, signature: string, secret: string) {
  const expected = Buffer.from(sign(data, secret));
  const given = Buffer.from(signature);
  return given.length === expected.length && timingSafeEqual(given, expected);  // constant-time comparison
}
```

Use `timingSafeEqual` for comparing secrets, tokens and signatures — normal `===` returns early on the first mismatched character, leaking information through timing.

!!! challenge "Checkpoint: encrypt and verify"
    Using Node's `crypto` module, encrypt a string with AES-256-GCM using a random 12-byte IV, decrypt it, then modify one byte of the ciphertext and try again. Also compute an HMAC-SHA256 and verify it with `timingSafeEqual`. You are ready to continue if the tampered decryption throws an authentication error.

## TLS: how HTTPS protects traffic

TLS (Book 00) combines these primitives:

1. **Key exchange** (ECDHE) creates fresh session keys → **forward secrecy** (stealing the server's long-term key later does not decrypt past traffic).
2. **Certificates** (signed by certificate authorities) prove the server's identity; the browser verifies the chain and the hostname.
3. **AEAD encryption** (AES-GCM/ChaCha20) protects data in transit.

Engineering rules: HTTPS everywhere (including internal service traffic where feasible — mTLS in service meshes), TLS 1.2+ only, HSTS, automated certificate renewal, never disable certificate verification in clients (`rejectUnauthorized: false` is a common and dangerous "fix").

## Encryption at rest and key management

- **Disk/volume/database encryption** (cloud-managed, transparent): protects against stolen disks and backups. Easy — always enable.
- **Application-level (field-level) encryption**: encrypt specific sensitive fields (national ID numbers, bank details, health data, API tokens of integrations) in the application before storing. Protects against database dumps and over-privileged DB access. Costs: cannot query/search encrypted fields directly (use a separate HMAC "blind index" for equality lookups).
- **Envelope encryption**: data is encrypted with a **data key**; the data key is encrypted with a **master key** held in a **KMS** (AWS KMS, Google Cloud KMS, HashiCorp Vault). The master key never leaves the KMS; access is controlled and audited by IAM; rotation is easier.

```text
plaintext ──AES-GCM(data key)──► ciphertext  + encrypted data key (stored together)
data key  ──KMS encrypt(master key)──► encrypted data key
To decrypt: KMS decrypt(encrypted data key) → data key → decrypt ciphertext
```

Key rules: keys never in source code or images; separate keys per environment and purpose; rotate; restrict who/what can use them; log usage.

## Tokens and random identifiers

- Session IDs, password-reset tokens, API keys, invitation codes: at least **128 bits** of CSPRNG randomness (`randomBytes(32).toString("base64url")`).
- Store **hashes** of tokens (SHA-256 is fine for high-entropy random tokens), so a database leak does not reveal usable tokens.
- Expire them; make one-time tokens single-use.

## JWT pitfalls

- Always specify accepted algorithms when verifying (reject `none`, prevent RS256/HS256 confusion).
- Validate `exp`, `nbf`, `iss`, `aud`.
- Keep payloads non-sensitive (they are readable).
- Use asymmetric signatures (EdDSA/ES256/RS256) when many services verify but only one issues tokens; publish keys via JWKS with rotation.

## Post-quantum cryptography (awareness)

Large quantum computers would break today's public-key algorithms (RSA, elliptic curves). Standards for post-quantum algorithms (ML-KEM / Kyber for key exchange, ML-DSA / Dilithium for signatures) were finalized by NIST in 2024, and hybrid post-quantum key exchange is already enabled in major browsers and TLS libraries. As an application engineer: stay on current TLS libraries, prefer crypto-agile designs (algorithms configurable, not hard-coded), and inventory long-lived sensitive data.

## What comes next

With the principles and primitives in place, the next step is the concrete attacks that break real applications. Chapter 3 goes through the OWASP Top 10 (2025) with examples of each and the defences.

!!! summary "Chapter summary"
    - Use vetted primitives through high-level libraries; never invent crypto; protect keys.
    - Hash (SHA-256/BLAKE3) for integrity; Argon2id for passwords; HMAC for authenticity with shared keys; AES-GCM/ChaCha20-Poly1305 for encryption; Ed25519 for signatures; CSPRNG for randomness.
    - Encoding is not encryption. Compare secrets in constant time. Never reuse GCM nonces.
    - TLS everywhere with verification; encrypt at rest; field-level encryption for sensitive data; envelope encryption with KMS.
    - Random tokens ≥ 128 bits, stored hashed, expiring. Verify JWTs strictly.

!!! exercise "Exercises"
    1. Implement field-level encryption for a `bank_account_number` column with AES-256-GCM, plus an HMAC blind index for exact lookups.
    2. Write a signed, expiring download link (HMAC over path + expiry) and verify it on the server.
    3. Decode a JWT and explain why changing its payload invalidates the signature.

!!! quiz "Quiz"
    1. Is Base64 encryption? Is SHA-256 encryption? What is each for?
    2. Why must passwords use Argon2id or bcrypt instead of SHA-256, even with a salt?
    3. A developer encrypts with AES-GCM using a fixed IV for every message. What breaks?
    4. Why compare HMACs with a constant-time function instead of `===`?
    5. A JWT library accepts tokens with `"alg": "none"`. What can an attacker do, and how do you prevent it?
