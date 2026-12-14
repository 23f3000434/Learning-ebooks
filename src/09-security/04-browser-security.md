# Browser Security: Same-Origin Policy, XSS, CSRF, CSP and CORS

## Where we are

Chapter 3 covered vulnerabilities across the whole application. This chapter focuses on the browser, where your code runs on the user's machine next to code from other sites. The origin (scheme + host + port) is the security boundary. The chapter explains the same-origin policy, XSS and how to prevent it, Content Security Policy, CSRF, CORS (introduced in Book 00, Chapter 6) and other browser protections.

Ideas this chapter uses:

- **Origin**: the combination of scheme, host and port, such as `https://app.example.com:443` (Book 00, Chapter 6).
- **Cookie `SameSite`**: controls whether cookies are sent on cross-site requests (Book 00, Chapter 6).
- **DOM sink**: a property or function that turns strings into executable content, such as `innerHTML` or `eval` (Book 01, Chapter 7).

## The problem

The browser runs code from many sources (your site, CDNs, ads, extensions) and holds valuable state (cookies, sessions, stored data). Its security model decides what code from one site may do with data from another. Most frontend vulnerabilities come from misunderstanding this model.

## First principle: the origin is the security boundary

An **origin** = scheme + host + port. `https://shop.example.com` and `https://api.example.com` are **different origins**; `http://` and `https://` versions are different origins too.

The **Same-Origin Policy (SOP)**: scripts from one origin can **send** many kinds of requests to another origin, but cannot **read** the responses (or access its DOM, storage) unless that origin allows it (CORS). Each origin has its own cookies (scoped by domain), localStorage, IndexedDB.

**Site** is a broader concept: the registrable domain (`example.com`) plus scheme. `shop.example.com` and `api.example.com` are **same-site** but cross-origin. SameSite cookies use "site".

## Cross-Site Scripting (XSS)

XSS happens when attacker-controlled content runs as script in **your** origin. Then it can do anything your page can: read the DOM, call your APIs with the user's cookies, steal tokens from localStorage, change what the user sees (fake login forms), log keystrokes.

| Type | How |
|---|---|
| **Stored XSS** | Malicious content saved in the database (comment, profile name) and rendered to other users |
| **Reflected XSS** | Malicious content in the URL reflected into the response (`/search?q=<script>...`) |
| **DOM-based XSS** | Client-side JS writes attacker-controlled data (URL hash, postMessage data) into dangerous sinks |

### Dangerous sinks

```javascript
element.innerHTML = userInput;                 // HTML parsing
element.outerHTML = userInput;
document.write(userInput);
element.insertAdjacentHTML("beforeend", userInput);
eval(userInput); new Function(userInput); setTimeout(userInput);   // strings as code
link.href = userInput;                         // "javascript:alert(1)" URLs
iframe.srcdoc = userInput;
```

React-specific: `dangerouslySetInnerHTML`, `href={userUrl}` with `javascript:` URLs (React 19 blocks `javascript:` URLs in many cases, but validate anyway), and server-rendered JSON embedded in `<script>` without escaping `</script>`.

### Defenses

1. **Output encoding by context** — frameworks (React, Vue, Angular, templating engines) escape text by default. Keep using `{text}` / `textContent`.
2. **Sanitize HTML** when you must render user-provided rich text: **DOMPurify** (client or server via jsdom), with a strict allow-list of tags/attributes. Prefer Markdown → sanitized HTML.
3. **Validate URLs**: allow only `http:`/`https:` (and maybe `mailto:`) schemes for user-provided links.
4. **Content Security Policy** as a second layer (below).
5. **Trusted Types** (Chromium): forces all dangerous sinks to accept only typed, sanitized values — eliminates DOM XSS classes by construction.
6. **HttpOnly cookies** so XSS cannot read session cookies (it can still make requests, so XSS remains serious).
7. Serve user uploads from a **separate origin/domain**; never serve user HTML/SVG from your main origin.

```typescript
import DOMPurify from "dompurify";
const clean = DOMPurify.sanitize(userHtml, { ALLOWED_TAGS: ["b", "i", "em", "strong", "a", "p", "ul", "ol", "li", "code", "pre"],
                                            ALLOWED_ATTR: ["href"] });
```

## Content Security Policy (CSP)

A CSP header tells the browser which sources of scripts, styles, images, frames and connections are allowed. Even if an attacker injects HTML, the browser refuses to run unapproved scripts.

A strong, modern policy uses **nonces** (random per response) and `strict-dynamic`:

```http
Content-Security-Policy:
  default-src 'self';
  script-src 'nonce-r4nd0mBase64' 'strict-dynamic';
  style-src 'self' 'nonce-r4nd0mBase64';
  img-src 'self' data: https://images.example-cdn.com;
  connect-src 'self' https://api.example.com;
  frame-ancestors 'none';
  base-uri 'none';
  object-src 'none';
  form-action 'self';
  upgrade-insecure-requests;
  report-to csp-endpoint
```

```html
<script nonce="r4nd0mBase64" src="/app.js"></script>
```

- Avoid `'unsafe-inline'` and `'unsafe-eval'` for scripts.
- `frame-ancestors 'none'` prevents **clickjacking** (your site embedded invisibly in an attacker's page).
- Roll out with **`Content-Security-Policy-Report-Only`** first, collect violation reports, fix, then enforce.
- Frameworks (Next.js middleware, Helmet for Express) help generate nonces.

!!! challenge "Checkpoint: add a strict CSP"
    Add a Content Security Policy to an app in report-only mode (`Content-Security-Policy-Report-Only`) using nonces for scripts, collect violations, fix them, then enforce it. You are ready to continue if the enforced policy contains no `'unsafe-inline'` for scripts and an injected `<script>alert(1)</script>` does not run.

## Cross-Site Request Forgery (CSRF)

The browser attaches cookies to requests automatically. A malicious site can make the user's browser send a request to your site — with the user's session cookie:

```html
<!-- on evil.example -->
<form action="https://bank.example.com/transfer" method="POST">
  <input name="to" value="attacker"><input name="amount" value="50000">
</form>
<script>document.forms[0].submit()</script>
```

The attacker cannot read the response (SOP), but the **side effect** happens.

### Defenses

1. **SameSite cookies**: `SameSite=Lax` (default in modern browsers) stops cookies on cross-site POSTs, iframes and fetches; `Strict` also on top-level navigations. Primary defense today.
2. **Verify `Origin` (or `Sec-Fetch-Site`) header** on state-changing requests: reject if not your origin.
3. **CSRF tokens** (synchronizer token or double-submit cookie) for defense in depth, especially when you must support older clients or same-site but untrusted subdomains.
4. **Never change state on GET** requests.
5. Require **re-authentication** for very sensitive actions (change email, password, payout details).

APIs using `Authorization: Bearer` headers (not cookies) are not vulnerable to classic CSRF, because browsers do not attach those automatically.

## CORS (Cross-Origin Resource Sharing)

CORS is how a server **relaxes** the SOP to let other origins read its responses.

```http
# preflight request from the browser
OPTIONS /api/orders
Origin: https://shop.example.com
Access-Control-Request-Method: POST
Access-Control-Request-Headers: content-type

# response
Access-Control-Allow-Origin: https://shop.example.com
Access-Control-Allow-Methods: GET, POST
Access-Control-Allow-Headers: content-type
Access-Control-Allow-Credentials: true
Access-Control-Max-Age: 600
Vary: Origin
```

Common mistakes:

- **Reflecting any `Origin`** with `Allow-Credentials: true` — any website can read authenticated API responses. Use an exact allow-list.
- Allowing `null` origin (sandboxed iframes, file URLs can produce it).
- Regex mistakes: allowing `example.com.attacker.net` or `attacker-example.com`.
- Thinking CORS protects the API: it only controls **browser reads**. Non-browser clients ignore it; authentication and authorization still protect the API.

## Other important browser protections

| Header / feature | Purpose |
|---|---|
| `Strict-Transport-Security` | Force HTTPS; prevent SSL stripping |
| `X-Content-Type-Options: nosniff` | Stop browsers guessing content types (MIME sniffing → XSS) |
| `Referrer-Policy: strict-origin-when-cross-origin` | Do not leak full URLs (with tokens/IDs) to other sites |
| `Permissions-Policy` | Disable features you do not use (camera, geolocation, payment) |
| `Cross-Origin-Opener-Policy: same-origin` | Isolate your window from cross-origin popups (protects against XS-Leaks, needed for some powerful APIs) |
| `Cross-Origin-Resource-Policy` / `Cross-Origin-Embedder-Policy` | Control who can embed your resources; enable cross-origin isolation |
| **Subresource Integrity** (`integrity="sha384-..."`) | Ensure CDN-loaded scripts were not modified |
| `rel="noopener noreferrer"` on `target="_blank"` links | Prevent opened pages from controlling your window (modern browsers default to noopener) |
| `postMessage` origin checks | Always verify `event.origin` and validate `event.data` |
| Sandboxed iframes (`sandbox` attribute) | Run untrusted content (user HTML, emails, embeds) with restricted capabilities |

### Frontend secrets and storage

- Anything in frontend code or public env variables is **public** — never ship secret keys (Book 01/02).
- Do not store long-lived tokens in localStorage; prefer HttpOnly cookies or a BFF.
- Clear sensitive data from memory/storage on logout; avoid caching sensitive pages (`Cache-Control: no-store`).

## What comes next

Browsers enforce some protections for you. APIs have no such help: any program can call them with any input. Chapter 5 covers API and backend security: the OWASP API Top 10, response shaping, validation, limits, authentication for APIs and database-level defences.

!!! summary "Chapter summary"
    - Origins are the browser's security boundary; SOP blocks cross-origin reads unless CORS allows them.
    - XSS: avoid dangerous sinks, rely on framework escaping, sanitize rich text with DOMPurify, validate URLs, Trusted Types, HttpOnly cookies, separate origins for user content.
    - CSP with nonces and strict-dynamic as a second layer; frame-ancestors against clickjacking; report-only rollout.
    - CSRF: SameSite cookies, Origin checks, tokens, no state changes on GET.
    - CORS: exact origin allow-lists; it is not API protection.
    - Set security headers; SRI for third-party scripts; verify postMessage origins; sandbox untrusted content.

!!! exercise "Exercises"
    1. Build a comment feature vulnerable to stored XSS in a test app, exploit it, then fix it with escaping and DOMPurify for rich text.
    2. Deploy a strict nonce-based CSP in report-only mode on a project; fix violations; enforce it.
    3. Write a CSRF proof-of-concept page against a test endpoint with `SameSite=None` cookies, then fix with `SameSite=Lax` and Origin checking.
    4. Check a site you built with securityheaders.com and Mozilla Observatory; reach an A grade.

!!! quiz "Quiz"
    1. A React app renders a comment with `dangerouslySetInnerHTML`. What attack is possible and what are two safer options?
    2. Why does CORS not protect your API from attackers using `curl`? What does it actually protect?
    3. A bank form uses `POST /transfer` authenticated by a cookie with `SameSite=None`. Describe a CSRF attack and two defences.
    4. Why can a strict CSP stop an XSS bug from being exploitable even if the bug exists?
    5. What does the `X-Frame-Options: DENY` (or CSP `frame-ancestors 'none'`) header prevent?
