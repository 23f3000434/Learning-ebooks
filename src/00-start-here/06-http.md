# HTTP and HTTPS: The Language of the Web

## Where we are

Chapters 4 and 5 got you a connection to the right server. This chapter explains what travels over that connection: HTTP requests and responses. Almost everything in Books 01–15 (frontend data fetching, backend APIs, caching, security) is built on the methods, status codes and headers explained here.

Ideas this chapter uses:

- **TCP connection**: a reliable, ordered byte stream between two programs, opened with a handshake (Chapter 4).
- **Text formats**: HTTP/1.1 messages are plain text lines; bodies are often JSON (Chapter 3).
- **Encryption**: turning data into unreadable bytes that only holders of the right key can turn back; HTTPS uses it so nobody between client and server can read or change traffic.

## The problem

Once two computers have a TCP connection, they can send bytes. But what bytes? How does a browser say "give me the home page" and how does a server say "here it is, it is HTML, cache it for 1 hour"? They need an agreed **application protocol**. For the web, that protocol is **HTTP** (HyperText Transfer Protocol).

## First principle: request and response

HTTP is a simple idea:

1. The **client** (browser, mobile app, another server, `curl`) sends a **request**.
2. The **server** sends back a **response**.
3. Each request is independent. The server does not automatically remember previous requests. This is called being **stateless**.

That is it. Everything else is detail on top of this.

## What a request looks like

HTTP/1.1 is plain text. You can read it:

```http
POST /api/orders HTTP/1.1
Host: shop.example.com
User-Agent: Mozilla/5.0 ...
Accept: application/json
Content-Type: application/json
Content-Length: 41
Authorization: Bearer eyJhbGciOi...
Cookie: session_id=abc123

{"productId": 17, "quantity": 2}
```

Parts:

1. **Request line**: method (`POST`), path (`/api/orders`), version (`HTTP/1.1`).
2. **Headers**: `Name: value` lines with extra information.
3. A blank line.
4. **Body** (optional): the data being sent.

## What a response looks like

```http
HTTP/1.1 201 Created
Content-Type: application/json
Content-Length: 58
Cache-Control: no-store
Set-Cookie: cart_count=3; Path=/; HttpOnly; Secure; SameSite=Lax

{"orderId": 9001, "status": "pending", "total": 49800}
```

Parts: **status line** (version, status code, reason), headers, blank line, body.

## HTTP methods

The **method** says what you want to do with the resource at that path.

| Method | Meaning | Has body? | Safe? | Idempotent? |
|---|---|---|---|---|
| **GET** | Read a resource | No | Yes | Yes |
| **POST** | Create something / perform an action | Yes | No | **No** |
| **PUT** | Replace a resource completely | Yes | No | Yes |
| **PATCH** | Partially update a resource | Yes | No | Not necessarily |
| **DELETE** | Delete a resource | Usually no | No | Yes |
| **HEAD** | Like GET but only headers | No | Yes | Yes |
| **OPTIONS** | Ask what is allowed (used by CORS) | No | Yes | Yes |

Two exact terms you must know:

- **Safe**: the request does not change anything on the server. GET should never delete or modify data.
- **Idempotent**: doing the request once or ten times leaves the server in the same state. `DELETE /orders/5` twice → order 5 is deleted (the second call might return 404, but the state is the same). `POST /orders` twice → **two** orders. That is why "Pay" buttons need protection against double-submits (idempotency keys, Book 06).

!!! warning "Common mistake"
    Using GET for actions like `GET /deleteUser?id=5`. Browsers, crawlers, and link previewers freely re-send GET requests and prefetch links. Someone pasting that link in a chat app could delete a user. Use the correct method.

## Status codes

The server tells you what happened with a 3-digit **status code**. The first digit is the category:

| Range | Category | Meaning |
|---|---|---|
| 1xx | Informational | Rare. `101 Switching Protocols` (used for WebSockets) |
| 2xx | Success | It worked |
| 3xx | Redirection | Look somewhere else |
| 4xx | Client error | You (the client) did something wrong |
| 5xx | Server error | The server failed |

The ones you will use daily:

| Code | Name | When to use |
|---|---|---|
| 200 | OK | Successful GET, PUT, PATCH |
| 201 | Created | Successful POST that created something |
| 204 | No Content | Success, nothing to return (often DELETE) |
| 301 | Moved Permanently | URL changed forever (SEO follows it) |
| 302 / 307 | Found / Temporary Redirect | Temporary redirect (307 keeps the method) |
| 304 | Not Modified | Your cached copy is still valid |
| 400 | Bad Request | Malformed input |
| 401 | Unauthorized | Not logged in / bad credentials (really means "unauthenticated") |
| 403 | Forbidden | Logged in, but not allowed |
| 404 | Not Found | Resource does not exist |
| 405 | Method Not Allowed | e.g., DELETE on a read-only endpoint |
| 409 | Conflict | e.g., username already taken, version conflict |
| 422 | Unprocessable Content | Valid JSON but failed validation |
| 429 | Too Many Requests | Rate limited |
| 500 | Internal Server Error | Bug or unhandled error on the server |
| 502 | Bad Gateway | A proxy got a bad response from the upstream server |
| 503 | Service Unavailable | Overloaded or under maintenance |
| 504 | Gateway Timeout | A proxy waited too long for the upstream server |

!!! tip "401 vs 403"
    **401** = "Who are you?" (log in). **403** = "I know who you are, and you cannot do this."

!!! tip "502 vs 504"
    If you see these from Nginx or a load balancer: **502** usually means your app crashed or is not listening. **504** means your app is too slow to answer.

## Important headers

| Header | Direction | Purpose |
|---|---|---|
| `Host` | Request | Which website (one server can host many) |
| `Content-Type` | Both | Format of the body: `application/json`, `text/html; charset=utf-8`, `multipart/form-data` |
| `Accept` | Request | Formats the client wants |
| `Authorization` | Request | Credentials, e.g., `Bearer <token>` |
| `Cookie` / `Set-Cookie` | Req / Resp | Send / store cookies |
| `Cache-Control` | Response (and request) | Caching rules |
| `ETag` / `If-None-Match` | Resp / Req | Version tag for cache validation |
| `Location` | Response | Where to go (redirects, new resource URL) |
| `User-Agent` | Request | Which client is making the request |
| `Accept-Encoding` / `Content-Encoding` | Req / Resp | Compression (`gzip`, `br`, `zstd`) |
| `Origin` | Request | Which site started the request (used for CORS) |
| `Access-Control-Allow-Origin` | Response | Which origins may read this response (CORS) |
| `Retry-After` | Response | When to try again (with 429/503) |

!!! challenge "Checkpoint: speak HTTP by hand"
    Run `curl -v https://example.com -o /dev/null` and find in the output: the request line, the `Host` header, the response status line, and the `Content-Type` and `Cache-Control` headers (if present). Then run `curl -I https://github.com/this-page-does-not-exist`. You are ready to continue if you can explain each line you found and the status code of the second request.

## Cookies and state

HTTP is stateless. But websites need to remember you're logged in. Solution: **cookies**.

1. You log in. The server responds with `Set-Cookie: session_id=abc123; HttpOnly; Secure; SameSite=Lax`.
2. The browser stores it.
3. On every later request to that site, the browser automatically sends `Cookie: session_id=abc123`.
4. The server looks up `abc123` in its session store and knows who you are.

Cookie attributes (all important for security, Book 09):

- `HttpOnly` — JavaScript cannot read it (protects against XSS stealing it).
- `Secure` — only sent over HTTPS.
- `SameSite=Lax/Strict/None` — controls sending on cross-site requests (protects against CSRF).
- `Max-Age` / `Expires` — lifetime.
- `Domain` / `Path` — where it is sent.

## HTTP caching

Caching is the biggest free speed-up on the web. The server tells the client (and any proxies or CDNs in between) how long a response can be reused.

```http
Cache-Control: public, max-age=31536000, immutable
```
"Anyone may cache this for 1 year and it will never change." Used for files with a hash in their name like `app.3f9a2c.js`.

```http
Cache-Control: no-cache
ETag: "v42"
```
"You may store it, but you must check with me before using it." The browser then sends `If-None-Match: "v42"`; if nothing changed the server replies `304 Not Modified` with no body — saving bandwidth.

```http
Cache-Control: no-store
```
"Never store this." Used for sensitive data (bank pages, personal info).

```http
Cache-Control: private, max-age=60
```
"Only the user's browser may cache it (not shared CDNs), for 60 seconds."

We go much deeper in Books 04 and 07.

## The versions of HTTP

| Version | Year | Key idea | Problem it solved |
|---|---|---|---|
| HTTP/1.0 | 1996 | One request per TCP connection | — |
| HTTP/1.1 | 1997 | Keep-alive (reuse connections), `Host` header | New connection per request was slow |
| HTTP/2 | 2015 | Binary framing, **multiplexing** many requests on one connection, header compression | Browsers opened 6 connections per site and still queued |
| HTTP/3 | 2022 | Runs on **QUIC** (UDP), no TCP head-of-line blocking, faster setup | Lossy mobile networks stalled HTTP/2 |

The meaning (methods, headers, status codes) is the same in all versions. Only the way bytes are sent changed. Your application code usually does not care which version is used.

## HTTPS and TLS

Plain HTTP is **unencrypted**. Anyone on the path (public Wi-Fi owner, internet provider) can read and modify it. **HTTPS** = HTTP inside **TLS** (Transport Layer Security).

TLS gives three guarantees:

1. **Encryption** — nobody in between can read the data.
2. **Integrity** — nobody can change it without detection.
3. **Authentication** — you are really talking to `example.com`, not an impostor.

### How TLS works (simplified TLS 1.3)

```text
Client                                            Server
  | -- ClientHello: TLS versions, ciphers,  ---->   |
  |    random number, key share                     |
  | <-- ServerHello: chosen cipher, key share,  --  |
  |     CERTIFICATE (signed by a trusted CA),       |
  |     proof it owns the certificate's key         |
  |  Both sides now compute the same secret key     |
  |  from the key shares (Diffie-Hellman).          |
  | ======== encrypted HTTP from now on ==========  |
```

TLS 1.3 needs **one round trip**. With TCP's handshake before it, a new HTTPS connection costs about 2 round trips before the first byte of the response. HTTP/3 with QUIC combines them into 1 (or 0 on reconnect).

### Two kinds of encryption

- **Symmetric encryption** (e.g., AES): one shared key encrypts and decrypts. Very fast. Used for the actual data.
- **Asymmetric encryption** (e.g., RSA, elliptic curves): a **public key** (anyone can have) and a **private key** (kept secret). Used to agree on the symmetric key safely and to prove identity.

### Certificates and Certificate Authorities

How does your browser know the server is really `example.com`? The server sends a **certificate**: a document saying "this public key belongs to example.com", digitally **signed** by a **Certificate Authority (CA)** like Let's Encrypt or DigiCert. Your OS and browser come with a built-in list of trusted CAs. The browser checks the signature chain up to a trusted root. If anything does not match, you see a big red warning.

**Let's Encrypt** gives free certificates, renewed automatically every few months with tools like Certbot or Caddy (Book 08). In 2026, there is no excuse for a site without HTTPS.

## CORS (Cross-Origin Resource Sharing)

An **origin** = scheme + host + port. `https://app.example.com` and `https://api.example.com` are **different** origins.

Browsers enforce the **Same-Origin Policy**: JavaScript on one origin cannot read responses from another origin — unless that other server allows it with CORS headers.

```http
Access-Control-Allow-Origin: https://app.example.com
Access-Control-Allow-Methods: GET, POST, PATCH
Access-Control-Allow-Headers: Content-Type, Authorization
Access-Control-Allow-Credentials: true
```

For "non-simple" requests (e.g., with JSON body or Authorization header), the browser first sends a **preflight** `OPTIONS` request to ask permission.

!!! warning "CORS is enforced by the browser only"
    CORS protects users' browsers. It does **not** protect your API from `curl`, scripts or other servers. Never treat CORS as authentication.

## Talking HTTP by hand

```bash
curl https://api.github.com/users/octocat            # GET JSON
curl -i https://example.com                           # show response headers
curl -v https://example.com                           # show everything incl. TLS
curl -X POST https://httpbin.org/post \
     -H "Content-Type: application/json" \
     -d '{"hello":"world"}'                           # POST JSON
curl -I https://example.com                           # HEAD request
```

Also open your browser's **DevTools → Network tab** on any site, click a request, and look at Headers, Response, and Timing. This is the single most useful debugging tool in web development.

## Summary

## What comes next

You now know the building blocks: bytes, packets, DNS and HTTP. Chapter 7 puts them together in order, following one URL from the moment you press Enter until the page is drawn, with the time each step costs.

!!! summary "Chapter summary"
    - HTTP is stateless request/response: method + path + headers + body → status + headers + body.
    - Methods have meanings. Know safe vs idempotent. Never change data with GET.
    - Status codes: 2xx success, 3xx redirect, 4xx client error, 5xx server error. Know 401 vs 403 and 502 vs 504.
    - Cookies add state; use HttpOnly, Secure, SameSite.
    - Cache-Control is the most powerful performance header.
    - HTTP/2 multiplexes; HTTP/3 runs on QUIC.
    - HTTPS = HTTP over TLS: encryption, integrity, authentication via certificates.
    - CORS is a browser rule, not security for your API.

!!! exercise "Exercises"
    1. Use `curl -v https://example.com` and find: the TLS version, the status code, and the `Content-Type`.
    2. In DevTools, find a request that returned `304`. Why did it?
    3. Which status code would you return for: wrong password; valid user trying to delete someone else's post; email already registered; missing required field; database down?
    4. Explain idempotency using a "Pay ₹500" button.

!!! quiz "Quiz"
    1. Which of these methods are idempotent: GET, POST, PUT, PATCH, DELETE? Why does it matter when a client retries after a timeout?
    2. A logged-in user requests another user's private invoice. Should the server answer 401 or 403? A load balancer cannot reach the app server at all; is that 502 or 504? Explain both.
    3. A build tool outputs `app.3f9a1c.js`. Why is `Cache-Control: max-age=31536000, immutable` safe for it, but dangerous for `index.html`?
    4. A page on `https://app.example.com` sends `fetch("https://api.example.com/orders", {method: "POST", headers: {"Content-Type": "application/json"}, body})`. Will the browser send a preflight request? Explain why.
    5. A session cookie is set as `Set-Cookie: sid=abc; HttpOnly; Secure; SameSite=Lax`. For each attribute, name the attack or leak it prevents.
