# Authentication and Authorization

## Where we are

Chapters 1–5 built APIs and stored data, but anyone could call any endpoint. This chapter adds identity and permissions: storing passwords safely (slow hashes, from Book 00, Chapter 3), keeping users logged in with sessions and cookies (Book 00, Chapter 6), signing in with Google through OAuth and OpenID Connect, passkeys, and authorization rules that are checked on every request.

Ideas this chapter uses:

- **Hash and salt**: a one-way fingerprint of the password, computed with a random per-user value (salt) so identical passwords produce different hashes (Book 00, Chapter 3).
- **Cookie attributes**: `HttpOnly`, `Secure` and `SameSite` control who can read a cookie and when it is sent (Book 00, Chapter 6).
- **Public-key signature**: data signed with a private key can be verified by anyone with the matching public key; passkeys and JWT verification use this.

## The problem

Two questions must be answered on almost every request:

1. **Authentication (authn)**: *Who are you?* Prove identity.
2. **Authorization (authz)**: *What are you allowed to do?* Check permissions.

Mistakes here lead directly to account takeovers and data leaks — the most damaging security incidents. Understand the first principles, then use well-tested libraries or providers rather than inventing your own crypto.

## Part 1: Passwords done right

Never store passwords. Store a **slow, salted hash**.

- **Hash**: a one-way function — you cannot get the password back.
- **Salt**: random data added per user, so identical passwords produce different hashes and precomputed tables are useless.
- **Slow**: deliberately expensive (memory-hard), so attackers who steal the database can only try a few guesses per second per CPU.

Use **Argon2id** (preferred) or **bcrypt** / **scrypt**. Never MD5, SHA-1 or plain SHA-256 for passwords.

```typescript
import { hash, verify } from "@node-rs/argon2";

const passwordHash = await hash(password);              // includes salt and parameters in the string
const ok = await verify(passwordHash, attemptedPassword);
```

Password policy (following current NIST guidance): minimum length 8 (better 12+), allow long passphrases, **no** forced composition rules or periodic resets, check against lists of breached passwords (e.g., Have I Been Pwned k-anonymity API), rate-limit login attempts.

Login endpoint essentials:

- Same error message for "no such user" and "wrong password" (do not reveal which emails exist).
- Rate limiting per IP and per account; progressive delays; alerting on credential stuffing patterns.
- Offer **MFA** (TOTP apps, WebAuthn/passkeys); require it for admins.

## Part 2: Sessions — keeping the user logged in

HTTP is stateless. After login, how does the server recognize the user on the next request?

### Option A: Server-side sessions with cookies (recommended default for web apps)

```text
1. POST /login (email, password) → verify
2. Server creates a session record: { id: random 256-bit, userId, expiresAt } in DB/Redis
3. Response: Set-Cookie: sid=<random id>; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=2592000
4. Browser sends the cookie automatically on each request
5. Server looks up the session → knows the user
6. Logout: delete the session record → immediately invalid everywhere
```

Cookie attributes:

| Attribute | Why |
|---|---|
| `HttpOnly` | JavaScript cannot read it → XSS cannot steal it |
| `Secure` | Only sent over HTTPS |
| `SameSite=Lax` (or `Strict`) | Not sent on most cross-site requests → CSRF protection |
| `Path=/`, appropriate `Domain` | Scope |
| `Max-Age` / `Expires` | Lifetime; combine with idle timeouts server-side |
| `__Host-` prefix | Forces Secure, Path=/ and no Domain → harder to override |

Advantages: instant revocation, small cookie, simple. Cost: a lookup per request (fast with Redis or an indexed table, and cacheable).

Rotate the session ID on login and privilege changes (prevents **session fixation**).

### Option B: Tokens (JWT)

A **JWT** (JSON Web Token) is a signed JSON object: `header.payload.signature`, base64url-encoded.

```json
{ "sub": "user_123", "role": "editor", "iat": 1764316800, "exp": 1764317700 }
```

The server verifies the signature and trusts the claims **without a database lookup**. Properties:

- **Cannot be revoked easily** before expiry (the server does not track them) → keep access tokens **short-lived** (5–15 minutes) and use **refresh tokens** (long-lived, stored server-side, rotated on use, revocable).
- Payload is **readable by anyone** (only signed, not encrypted) — never put secrets in it.
- Verify algorithm explicitly (reject `alg: none`), check `exp`, `iss`, `aud`.

Where JWTs fit: **service-to-service** authentication, **mobile apps and third-party API clients**, and as ID tokens from identity providers (OIDC). For a browser web app talking to its own backend, **cookie sessions are simpler and safer**.

!!! danger "Don't put tokens in localStorage"
    Any XSS bug lets attackers read localStorage and steal tokens to use from anywhere. If a browser must hold a token, prefer an HttpOnly cookie, or a BFF that keeps tokens server-side and gives the browser a session cookie.

## Part 3: OAuth 2.0 and OpenID Connect ("Sign in with Google")

- **OAuth 2.0** is a protocol for **delegated authorization**: an app gets an **access token** to call an API on a user's behalf without the user's password ("Allow this app to read your Google Calendar").
- **OpenID Connect (OIDC)** is a layer on OAuth 2.0 for **authentication**: it adds an **ID token** (a JWT about the user) → "Sign in with Google/Apple/Microsoft/GitHub".

The **Authorization Code flow with PKCE** (used for web, mobile, SPAs):

```text
1. App redirects user to provider: /authorize?client_id&redirect_uri&scope=openid email
                                    &state=<random>&code_challenge=<hash of verifier>
2. User logs in at the provider and consents
3. Provider redirects back: /callback?code=XYZ&state=<same random>
4. App's backend checks state (CSRF protection), then exchanges code + code_verifier
   for tokens at the provider's /token endpoint (server-to-server)
5. Backend validates the ID token (signature, iss, aud, exp, nonce), finds or creates the user,
   and creates its own session cookie
```

Use a proven library or service: **Auth.js**, **Better Auth**, **Lucia-style** patterns, **Passport**, or managed identity providers (**Auth0/Okta, Clerk, Supabase Auth, Firebase Auth, AWS Cognito, Keycloak** self-hosted). For B2B products, enterprise customers will ask for **SAML/OIDC single sign-on (SSO)** and **SCIM** user provisioning.

!!! challenge "Checkpoint: sessions done right"
    Implement sign-up and login with Argon2id or bcrypt password hashing and a server-side session stored in a database or Redis, sent as an `HttpOnly; Secure; SameSite=Lax` cookie. Add logout that deletes the session. You are ready to continue if a stolen copy of the session cookie stops working immediately after logout.

## Part 4: Passkeys (WebAuthn)

**Passkeys** replace passwords with public-key cryptography: the device creates a key pair per site; the private key never leaves the device (secured by fingerprint/face/PIN); the server stores only the public key. They are **phishing-resistant** (bound to the domain) and nothing useful leaks if the server database is stolen. Supported by all major platforms and syncing via Apple/Google/password managers. Offer passkeys as a first-class login option in new products (libraries: SimpleWebAuthn).

## Part 5: Other flows

- **Email verification**: send a link with a random, single-use, expiring token (store its **hash**).
- **Password reset**: same pattern; short expiry (≤ 1 hour); invalidate all sessions after reset; do not reveal whether the email exists.
- **Magic links / OTP codes**: passwordless login via email/SMS; rate-limit and expire quickly; SMS OTP is weaker (SIM swap).
- **API keys** for developer/integration access: random, shown once, stored hashed, scoped, revocable, with prefixes for identification (`sk_live_...`).

## Part 6: Authorization

Authentication tells you **who**; authorization decides **what**. Checks must happen **on the server, on every request, for every resource**.

### Models

| Model | Idea | Example |
|---|---|---|
| **RBAC** (role-based) | Users have roles; roles have permissions | admin, editor, viewer |
| **ABAC** (attribute-based) | Rules over attributes of user, resource, action, context | "Managers can approve expenses under ₹50,000 in their own department during business hours" |
| **ReBAC** (relationship-based) | Permissions follow relationships | "Can edit a document if member of a team that owns its folder" (Google Zanzibar model; OpenFGA, SpiceDB) |
| **Ownership** | Users can act on resources they own | "Edit your own comment" |

### The #1 API vulnerability: broken object-level authorization (IDOR)

```typescript
// VULNERABLE: any logged-in user can read any order by guessing/changing the ID
app.get("/api/orders/:id", requireUser, async (c) => {
  const order = await db.order.findUnique({ where: { id: c.req.param("id") } });
  return c.json(order);
});

// CORRECT: scope the query to the current user (or check permission explicitly)
app.get("/api/orders/:id", requireUser, async (c) => {
  const user = c.get("user");
  const order = await db.order.findFirst({ where: { id: c.req.param("id"), userId: user.id } });
  if (!order) throw new NotFoundError("Order");        // 404, do not reveal existence
  return c.json(order);
});
```

### Implementation guidelines

- **Deny by default**: every route requires authentication unless explicitly public.
- **Centralize policy**: a `can(user, action, resource)` function or policy library (CASL, Cerbos, OPA, Oso) instead of scattered `if` statements.
- **Scope queries by tenant/owner** in the repository layer so it is hard to forget.
- **Check field-level permissions**: prevent **mass assignment** — never pass the request body directly to an update (`{ ...body }` could include `role: "admin"`). Validate with a schema that only allows editable fields.
- **Test authorization**: for each endpoint, tests that other users and lower roles get 403/404.
- **Log** sensitive actions (role changes, exports, deletions) to an audit log.

```typescript
// middleware: require a logged-in user
export const requireUser: MiddlewareHandler = async (c, next) => {
  const sid = getCookie(c, "__Host-sid");
  const session = sid ? await sessions.findValid(sid) : null;
  if (!session) throw new AppError(401, "unauthenticated", "Please sign in");
  c.set("user", session.user);
  await next();
};

// policy
export function canEditProduct(user: User, product: Product) {
  return user.role === "admin" || (user.role === "seller" && product.sellerId === user.id);
}
```

## What comes next

Authentication and authorization protect the core API. Real backends also need caching for speed, background jobs for slow work, file uploads, email and incoming webhooks. Chapter 7 covers these supporting systems.

!!! summary "Chapter summary"
    - Authentication = who; authorization = what. Both on the server, every request.
    - Hash passwords with Argon2id/bcrypt; rate-limit logins; offer MFA and passkeys.
    - Web apps: server-side sessions in HttpOnly, Secure, SameSite cookies. JWTs: short-lived, for service-to-service and API clients.
    - OAuth 2.0 delegates access; OIDC adds login; use Authorization Code + PKCE with a proven library.
    - Authorization models: RBAC, ABAC, ReBAC, ownership. Prevent IDOR by scoping queries; prevent mass assignment with schemas; deny by default; centralize policies.

!!! exercise "Exercises"
    1. Implement email/password signup and login with Argon2id and Redis-backed sessions in HttpOnly cookies; add logout and "log out all devices".
    2. Add "Sign in with GitHub" via OIDC using a library; link it to existing accounts by verified email.
    3. Write tests proving user A cannot read, update or delete user B's orders.
    4. Decode a JWT at jwt.io (with a test token) and explain each claim.

!!! quiz "Quiz"
    1. `GET /invoices/8812` returns any invoice to any logged-in user. Name the vulnerability and the fix in the query.
    2. Why is a JWT with a 30-day expiry stored in `localStorage` a poor choice for a web app's login, compared with a session cookie?
    3. In OAuth's Authorization Code flow with PKCE, what does PKCE protect against?
    4. Login has no rate limiting. Estimate how many password guesses an attacker can try in a day at 50 requests per second, and list two defences.
    5. Explain RBAC versus ownership checks with an example where RBAC alone is not enough.
