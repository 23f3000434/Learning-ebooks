# The OWASP Top 10: Attacks and Defenses

## Where we are

Chapters 1–2 built the mindset and the cryptographic tools. This chapter catalogues the most common and damaging web application vulnerabilities, using the OWASP Top 10 (2025 edition): broken access control, misconfiguration, supply chain failures, cryptographic failures, injection, insecure design, authentication failures, integrity failures, logging failures and mishandling of exceptional conditions. Many of the defences were introduced in Book 05; here each attack is shown concretely.

Ideas this chapter uses:

- **IDOR**: accessing another user's object by changing an ID in a request, because the server does not check ownership (Book 05, Chapter 6).
- **Injection**: untrusted input interpreted as code or commands, such as SQL injection (Book 05, Chapter 4).
- **SSRF**: making the server send requests to an address chosen by the attacker, such as internal services.

## The problem

Web vulnerabilities repeat across companies and decades. The **OWASP Top 10** (Open Worldwide Application Security Project) lists the most critical categories of web application security risks, based on real-world data. This chapter follows the **2025 edition**. Knowing each category with a concrete attack and its fix covers the majority of real-world breaches.

Many tools, audits and job interviews still use the 2021 names, so it helps to know how they map:

| 2025 | Change from 2021 |
|---|---|
| A01 Broken Access Control | Still #1; now also includes SSRF (2021's A10) |
| A02 Security Misconfiguration | Up from #5 |
| A03 Software Supply Chain Failures | New, broadens 2021's "Vulnerable and Outdated Components" |
| A04 Cryptographic Failures | Down from #2 |
| A05 Injection | Down from #3 (includes XSS) |
| A06 Insecure Design | Down from #4 |
| A07 Authentication Failures | Renamed from "Identification and Authentication Failures" |
| A08 Software or Data Integrity Failures | Same idea as 2021 |
| A09 Security Logging and Alerting Failures | Renamed to stress alerting, not just logging |
| A10 Mishandling of Exceptional Conditions | New: error handling, failing open, logic errors |

## A01: Broken Access Control

**The #1 risk.** Users act outside their intended permissions.

Attacks:

- **IDOR**: `GET /api/invoices/1043` → change to `1044` → another customer's invoice.
- Calling admin endpoints as a normal user because only the UI hides the button.
- **Mass assignment**: `PATCH /api/users/me { "name": "A", "role": "admin" }`.
- Modifying a JWT or cookie claim without signature checks.
- Path traversal: `GET /files?name=../../etc/passwd`.
- CORS misconfiguration allowing any origin with credentials.

Defenses: deny by default; check authorization **server-side on every request for every object**; scope queries by owner/tenant; allow-list writable fields with schemas; centralized policy functions; log and alert on access-control failures; tests for every role and object type (Book 05).

### Server-Side Request Forgery (SSRF), part of A01 since 2025

The server fetches a URL supplied by the user ("import image from URL", webhooks configuration, link previews, PDF generators). Attackers make it request **internal** addresses — the server's network access is used outside its intended permissions:

```text
POST /api/import  { "url": "http://169.254.169.254/latest/meta-data/iam/security-credentials/" }
→ the server fetches cloud instance metadata and returns temporary cloud credentials
```

Defenses: allow-list destination domains when possible; resolve DNS and block private, loopback, link-local and metadata IP ranges (re-check after redirects; beware DNS rebinding); disable unnecessary URL schemes (`file://`, `gopher://`); route outbound fetches through an egress proxy; require IMDSv2 on AWS (token-based metadata access); network policies preventing app servers from reaching internal admin services.

## A02: Security Misconfiguration

Default credentials, open admin consoles, verbose error pages with stack traces, directory listings, unnecessary features enabled, missing security headers, public cloud storage buckets, debug mode in production, permissive CORS.

Defenses: hardened, repeatable configuration via infrastructure as code; separate environments; minimal installs; automated configuration scanning (cloud security posture tools, `trivy config`, Checkov); security headers; generic error messages to users.

## A03: Software Supply Chain Failures (formerly "Vulnerable and Outdated Components")

Using libraries, base images and tools with known vulnerabilities, or compromised packages (malicious updates, typosquatting, hijacked maintainer accounts, compromised CI actions).

Defenses: inventory dependencies (SBOM — software bill of materials); automated updates (Renovate/Dependabot) and vulnerability scanning (`npm audit`, Snyk, OSV-Scanner, GitHub Dependabot alerts, Trivy for images); lock files and `npm ci`; minimize dependencies; pin CI actions to commit SHAs; verify provenance (npm provenance, Sigstore). Chapter 6 covers this in depth.

## A04: Cryptographic Failures

Sensitive data exposed due to missing or weak cryptography: HTTP instead of HTTPS, passwords stored with MD5/SHA-1 or unsalted, hard-coded keys, weak random tokens, disabled certificate validation, sensitive data in URLs (logged everywhere) or in local storage.

Defenses: Chapter 2 — TLS everywhere, Argon2id, AEAD, KMS, CSPRNG, data classification and minimization.

!!! challenge "Checkpoint: find access-control bugs"
    Take an API you wrote and, for every endpoint that takes an ID, log in as user A and request user B's object. Also try changing fields such as `role` or `price` in request bodies. You are ready to continue if every such attempt returns 403 or 404 and no field outside an allow-list can be changed.

## A05: Injection

Untrusted data is interpreted as code or commands.

| Type | Attack example | Defense |
|---|---|---|
| **SQL injection** | `email = "' OR 1=1 --"` concatenated into SQL | Parameterized queries; ORMs; allow-lists for identifiers |
| **NoSQL injection** | `{"email": {"$ne": null}}` in a MongoDB query | Validate types with schemas (email must be a string) |
| **OS command injection** | `exec("convert " + filename)` with `filename = "a.png; rm -rf /"` | Avoid shells; `execFile`/`spawn` with argument arrays; validate input |
| **XSS** (HTML/JS injection) | `<script>` in a comment rendered as HTML | Context-aware output encoding; frameworks' escaping; sanitization; CSP (Chapter 4) |
| **LDAP / XPath / template injection (SSTI)** | User input inside server templates | Never build templates from user input; sandboxed templating |
| **Header / log injection** | Newlines in values to forge headers or log lines | Validate, encode, structured logging |
| **Prompt injection** (AI apps) | Instructions hidden in user content or documents | Chapter 8 |

```typescript
// Command injection — dangerous vs safe
import { exec, execFile } from "node:child_process";
exec(`ffmpeg -i ${userFile} out.mp4`);                         // DANGEROUS: shell interprets input
execFile("ffmpeg", ["-i", userFile, "out.mp4"]);               // safer: no shell; arguments passed separately
```

## A06: Insecure Design

Flaws in the design itself, which no amount of perfect code fixes: no rate limit on OTP verification (6-digit OTPs brute-forced in minutes), password reset via guessable security questions, business logic abuse (applying a coupon multiple times, negative quantities giving refunds, race conditions in balance transfers), trusting client-side calculations.

Defenses: threat modeling (Chapter 1), secure design patterns, abuse-case testing ("what if a user does this 10,000 times / in parallel / out of order?"), limits on everything (attempts, amounts, rates).

## A07: Authentication Failures

Credential stuffing (reusing leaked passwords), brute force, weak password rules, session fixation, sessions not invalidated on logout or password change, missing MFA, predictable reset tokens, user enumeration via different error messages.

Defenses: Book 05 Chapter 6 — rate limiting and bot defenses on login, MFA/passkeys, breached-password checks, secure session cookies, session rotation, generic error messages, short-lived single-use reset tokens.

## A08: Software or Data Integrity Failures

Trusting code or data without verifying integrity: auto-updates without signatures, insecure deserialization (deserializing attacker-controlled objects that execute code), CI/CD pipelines that run untrusted code with secrets, unsigned webhooks.

Defenses: signature verification (updates, artifacts, webhooks); avoid native object deserialization of untrusted input (use JSON + schema validation); protect CI (no secrets for PRs from forks, least-privilege tokens, reviewed workflow changes); Subresource Integrity for CDN scripts.

## A09: Security Logging and Alerting Failures

Breaches often go unnoticed for months. Missing logs of logins, failures and high-value actions; logs not monitored; no alerts; logs stored where attackers can delete them.

Defenses: log authentication events, access-control failures, input validation failures at scale, admin actions, and data exports — with user/request context but **without secrets or sensitive data**; centralize logs in append-only storage; alert on anomalies (many failed logins, unusual data exports); have an incident response plan.

## A10: Mishandling of Exceptional Conditions

Programs spend most of their testing on the happy path. Attackers deliberately trigger the unhappy ones: timeouts, malformed input, missing fields, a dependency that is down, a disk that is full, a payment provider that returns an unexpected status. Weaknesses in this category:

- **Failing open**: an error in a security check results in access being granted.
- **Leaking details**: stack traces, SQL errors, file paths or internal hostnames in responses.
- **Inconsistent state after partial failure**: money debited but order not created; a half-applied permission change.
- **Unchecked return values and swallowed exceptions**: `catch {}` that hides a failure and continues.
- **Resource exhaustion from errors**: retries without limits, unreleased locks or connections.

```typescript
// ❌ Fails OPEN: if the policy service times out, everyone gets in
async function canViewInvoice(user: User, invoiceId: string) {
  try {
    return await policy.check(user, "invoice:view", invoiceId);
  } catch {
    return true;            // "don't block users when the policy service is down"
  }
}

// ✅ Fails CLOSED, logs, and lets the central error handler return a generic 503
async function canViewInvoice(user: User, invoiceId: string) {
  try {
    return await policy.check(user, "invoice:view", invoiceId);
  } catch (err) {
    logger.error({ err, userId: user.id, invoiceId }, "policy check failed");
    return false;
  }
}
```

Defenses: fail closed in security decisions; one central error handler that logs details and returns generic messages with a request ID (Book 05 Chapter 2); transactions or the outbox pattern so multi-step operations are all-or-nothing; timeouts, bounded retries and circuit breakers (Book 06); validate every external response, not only user input; and tests for error paths (fault injection: make the database, cache and third-party APIs fail in tests and check the system stays safe).

## Beyond the Top 10: business logic and abuse

Automated abuse often costs more than classic vulnerabilities: account takeover via credential stuffing, fake account creation, scraping, card testing (fraudsters testing stolen cards with small payments), coupon/referral abuse, inventory hoarding by bots, SMS pumping fraud (attackers triggering OTP SMS to premium numbers, costing you money). Defenses: rate limits by multiple keys (IP, account, device, phone prefix), bot detection and CAPTCHAs on risky actions, velocity checks, anomaly monitoring, and business limits.

## OWASP principles and resources beyond the Top 10

The Top 10 is an **awareness** document — a list of what goes wrong most often. OWASP also publishes positive guidance on what to build, which is more useful day to day.

**OWASP Top 10 Proactive Controls (2024)** — the practices every developer should apply, and where this library covers them:

| Control | Where covered |
|---|---|
| C1 Implement access control | Book 05 Chapter 6; A01 above |
| C2 Use cryptography to protect data | Chapter 2 |
| C3 Validate all input and handle exceptions | Book 05 Chapter 2; A05 and A10 above |
| C4 Address security from the start | Chapter 1 (threat modeling); Chapter 7 (secure SDLC) |
| C5 Secure-by-default configurations | A02 above; Book 08 |
| C6 Keep your components secure | Chapter 6 |
| C7 Secure digital identities | Book 05 Chapter 6 (passwords, sessions, MFA, passkeys) |
| C8 Leverage browser security features | Chapter 4 (CSP, cookies, CORS, security headers) |
| C9 Implement security logging and monitoring | A09 above; Book 07 |
| C10 Stop server-side request forgery | SSRF under A01 above |

Other OWASP resources worth knowing:

| Resource | What it is | Use it to |
|---|---|---|
| **ASVS** (Application Security Verification Standard, v5.0 in 2025) | Detailed, testable security requirements in three levels: L1 baseline for all apps, L2 for apps handling sensitive data (most business apps), L3 for critical systems | Turn "be secure" into concrete requirements and review checklists |
| **Cheat Sheet Series** | Short, practical guides on almost every topic (authentication, sessions, XSS, SSRF, file upload, password storage...) | Look up the correct way to implement something |
| **API Security Top 10** | API-specific risks (Chapter 5) | Review APIs |
| **Top 10 for LLM Applications** | AI-specific risks such as prompt injection (Chapter 7) | Review AI features |
| **SAMM** (Software Assurance Maturity Model) | A model for improving a whole organization's security practices | Plan security work at team or company level |
| **Juice Shop** | A deliberately vulnerable web app for practice | Learn attacks safely |

## What comes next

Several Top 10 risks are specific to browsers: script injection, forged cross-site requests and cross-origin access. Chapter 4 explains the same-origin policy and the browser defences: XSS prevention, CSP, CSRF protection and CORS.

!!! summary "Chapter summary"
    - Broken access control is the top risk: authorize every object server-side; allow-list fields.
    - Misconfiguration, supply chain and cryptographic failures are prevented by hardened IaC, scanning and correct crypto.
    - Injection: parameterize, avoid shells, encode output, validate types.
    - Insecure design and auth failures: threat model, limit everything, MFA, rate limits.
    - Integrity: verify signatures, avoid unsafe deserialization, secure CI.
    - Broken access control includes SSRF: allow-list destinations and block internal ranges.
    - Log and alert on security events; handle exceptional conditions by failing closed with generic errors.
    - Use OWASP's positive guidance: Proactive Controls, ASVS and the Cheat Sheet Series.
    - Defend against automated business-logic abuse.

!!! exercise "Exercises"
    1. Use OWASP Juice Shop (a deliberately vulnerable app, run locally in Docker) and exploit at least one vulnerability from five different Top 10 categories. Then explain the fix for each.
    2. Add SSRF protection to a "fetch link preview" endpoint: block private IP ranges after DNS resolution and redirects.
    3. Review your Book 05 API against OWASP ASVS Level 1 authentication and access control requirements.

!!! quiz "Quiz"
    1. An image-preview feature fetches any URL the user provides. Show an SSRF attack on a cloud server, and three defences.
    2. A login error says "No account with that email". Which category is this, and what should the message be?
    3. An app catches an exception during a payment check and continues as if the check passed. Which 2025 category is this, and what is the safe behaviour?
    4. A dependency used in production has a critical CVE. Which category, and what process prevents it from staying unpatched for months?
    5. Logs record failed logins but nobody reviews them, and an attacker tries 2 million passwords over a week. Which category, and what would detect it?
