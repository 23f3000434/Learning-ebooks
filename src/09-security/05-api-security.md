# API and Backend Security

## Where we are

Chapter 4 covered attacks through the browser. APIs are attacked directly: any parameter can be changed, any endpoint can be called millions of times, and responses can leak more than the UI shows. This chapter covers the OWASP API Security Top 10, response shaping, validation, resource limits, API authentication, secrets in backends and database-level defences, building on the APIs from Book 05, Chapters 2–3.

Ideas this chapter uses:

- **BOLA**: broken object-level authorization, the API name for IDOR (Chapter 3).
- **Mass assignment**: copying request fields directly into database objects, letting clients set fields they should not (Book 05, Chapter 6).
- **Row-level security**: database rules that restrict which rows a user or tenant can see, enforced by the database itself.

## The problem

APIs are the front door to your data. Mobile apps, SPAs, partners and attackers all call the same endpoints — and attackers read your frontend code and network traffic to discover every endpoint and parameter. The **OWASP API Security Top 10** shows that most API breaches come from authorization failures, excessive data exposure and missing resource limits.

## First principle: every endpoint is public and every parameter is hostile

Assume attackers know your full API (they do — from your app's network traffic), will call endpoints directly with any values, in any order, as fast as they can.

## The OWASP API Security Top 10 (2023) in brief

| Risk | What it looks like | Defense |
|---|---|---|
| **API1 Broken Object Level Authorization** | Change an ID in the URL to access others' objects | Per-object authorization; scoped queries; unguessable IDs help but are not authorization |
| **API2 Broken Authentication** | Weak login, token handling, missing rate limits | Proven auth libraries, MFA, rate limits, short-lived tokens |
| **API3 Broken Object Property Level Authorization** | Returning sensitive fields (`passwordHash`, `isAdmin`) or accepting writes to them | Response DTOs/serializers with allow-listed fields; input schemas |
| **API4 Unrestricted Resource Consumption** | Huge page sizes, giant uploads, expensive queries, unlimited SMS/emails/AI calls | Limits on size, rate, pagination, timeouts, quotas, cost caps |
| **API5 Broken Function Level Authorization** | Normal user calls `/admin/*` or `DELETE` methods | Role checks per route; deny by default; separate admin APIs |
| **API6 Unrestricted Access to Sensitive Business Flows** | Bots buying all stock, mass account creation, referral abuse | Business-level rate limits, bot detection, CAPTCHAs, device fingerprinting |
| **API7 Server-Side Request Forgery** | User-supplied URLs fetched by the server | Allow-lists, IP range blocking, egress proxies |
| **API8 Security Misconfiguration** | Permissive CORS, verbose errors, missing TLS, default credentials | Hardened config, headers, scanning |
| **API9 Improper Inventory Management** | Forgotten old API versions, debug endpoints, unprotected staging APIs | API inventory, retire old versions, protect non-prod environments |
| **API10 Unsafe Consumption of APIs** | Trusting third-party API responses blindly | Validate and sanitize data from integrations; timeouts; TLS verification |

## Response shaping: never return your database rows directly

```typescript
// BAD: returns every column, including password_hash, internal flags, other users' emails in relations
return c.json(await db.user.findUnique({ where: { id }, include: { orders: true } }));

// GOOD: explicit response schema
const PublicUser = z.object({ id: z.string(), name: z.string(), avatarUrl: z.string().nullable() });
const user = await db.user.findUnique({ where: { id }, select: { id: true, name: true, avatarUrl: true } });
return c.json(PublicUser.parse(user));
```

Use separate types for: database models, internal domain objects, and API responses. Generate API docs from response schemas so you see exactly what is exposed.

## Input validation done right

- Validate **type, format, length, range** for every field (Zod/Valibot/JSON Schema).
- Reject unknown fields (`.strict()`) for write endpoints — prevents mass assignment.
- Normalize before validating (trim, Unicode normalization for usernames to prevent look-alike impersonation).
- Validate **business rules** on the server (quantities > 0, dates in the future, amounts within limits).
- Limit request body size, array lengths, nesting depth, string lengths, and file sizes.
- For GraphQL: query depth/complexity limits, disable introspection in production if the API is not public, persisted queries.

!!! challenge "Checkpoint: shape every response"
    Pick three endpoints that return database records and change them to return explicit response DTOs (allow-listed fields). You are ready to continue if no response contains password hashes, internal flags, other users' data or fields the UI does not need, and a test asserts the exact set of fields.

## Resource limits and abuse prevention

```text
Per IP:        100 req/min general; 5 login attempts/min
Per account:   10 password resets/hour; 3 OTP sends/10 min
Per API key:   quota per plan; burst limits
Global:        max page size 100; max upload 10 MB; request timeout 30 s; query timeout 5 s
Costly ops:    AI calls, SMS, emails, exports → per-user daily caps and cost alerts
```

Return `429` with `Retry-After`. Log limit hits; alert on spikes.

## Authentication for APIs

| Client | Recommended |
|---|---|
| Your own web app | Session cookie (HttpOnly, Secure, SameSite) via same-site API or BFF |
| Your mobile app | OAuth 2.0 / OIDC with PKCE; short-lived access tokens + rotating refresh tokens in secure device storage (Keychain/Keystore) |
| Third-party developers | API keys (hashed at rest, scoped, revocable, prefixed) or OAuth client credentials / user-delegated OAuth |
| Service to service | mTLS (service mesh) or short-lived signed tokens (JWT from an internal issuer, cloud workload identity) |
| Webhooks you send | HMAC signatures with timestamps; let customers rotate secrets |

## Secrets in backends

- Load from environment or a secret manager at runtime; validate presence at startup.
- Never log them; redact automatically.
- Rotate regularly and immediately on suspicion; support two active keys during rotation (old + new).
- Scope: separate credentials per service and environment; database users with minimal privileges (the app's DB user should not be a superuser or able to drop tables; read-only replicas get read-only users).

## Database-level defenses

- Least-privilege DB roles; separate migration role from runtime role.
- **Row-Level Security** (PostgreSQL RLS) for multi-tenant isolation as defense in depth:

```sql
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoices
  USING (tenant_id = current_setting('app.tenant_id')::uuid);
-- the app sets: SET LOCAL app.tenant_id = '...' at the start of each transaction
```

- Encrypt sensitive columns at the application level (Chapter 2).
- No direct database access from the internet; access via bastion/SSM with audit logs.

## File upload security

Validate type by content, limit size, rename files (never use the user's filename as a path), store outside the web root in object storage, scan for malware, strip metadata, serve from a separate domain with correct `Content-Type` and `Content-Disposition`, and process images in isolated workers (image libraries have had memory-safety vulnerabilities).

## Logging, monitoring and audit trails

Record security-relevant events with who/what/when/where: logins (success/failure), MFA changes, password changes, permission changes, API key creation, data exports, admin actions. Make audit logs append-only and retained per policy. Alert on: brute-force patterns, impossible travel logins, spikes in 403/404 (enumeration), unusual data volume per user.

## Security testing for APIs

- **Automated tests** for authorization (every role × every endpoint × own/other's object).
- **SAST** (static analysis: Semgrep, CodeQL) in CI.
- **DAST** (dynamic scanning: OWASP ZAP, Burp Suite) against staging.
- **Fuzzing** of inputs (Schemathesis generates tests from OpenAPI specs).
- **Penetration tests** by specialists before major launches and periodically; **bug bounty** programs for mature products.

## What comes next

Your own code is now defended. Modern applications also depend on hundreds of packages, container images and cloud services, each a possible way in. Chapter 6 covers secrets management, supply chain, container, Kubernetes and cloud security, and zero trust.

!!! summary "Chapter summary"
    - Treat every endpoint as public and every parameter as hostile.
    - OWASP API Top 10: object, property and function level authorization; resource limits; business-flow abuse; SSRF; inventory; unsafe consumption of third-party APIs.
    - Shape responses with explicit schemas; validate strictly and reject unknown fields.
    - Limits and quotas everywhere, especially on costly operations.
    - Right authentication per client type; secrets from managers; least-privilege DB roles; RLS for tenant isolation.
    - Audit logs, alerts, and layered security testing (unit authz tests, SAST, DAST, fuzzing, pentests).

!!! exercise "Exercises"
    1. Write an authorization test matrix for your API: roles × endpoints × ownership, and implement it as automated tests.
    2. Enable PostgreSQL RLS on a multi-tenant table and prove a missing `WHERE tenant_id` in code still cannot leak data.
    3. Run OWASP ZAP baseline scan against your staging API and triage the findings.

!!! quiz "Quiz"
    1. A `GET /users/me` endpoint returns the full user row, including `password_hash` and `is_admin`. The UI only shows the name. List two risks and the fix.
    2. A GraphQL API lets clients nest `friends { friends { friends ... } }` 10 levels deep. What attack is this, and what limits prevent it?
    3. A multi-tenant SaaS filters by `tenant_id` in application code. How does PostgreSQL row-level security add defence in depth?
    4. An API accepts file uploads and stores them under the user-provided file name. Give two attacks and the fixes.
    5. Why should API keys be stored hashed in the database, and shown to the user only once?
