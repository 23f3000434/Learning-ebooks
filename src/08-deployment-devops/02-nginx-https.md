# Reverse Proxies, Nginx and HTTPS

## Where we are

Chapter 1 ran your app on a hardened Linux server. This chapter puts a reverse proxy in front of it: nginx terminates HTTPS (TLS from Book 00, Chapter 6), serves static frontend files with correct caching headers (Book 04, Chapter 5), forwards API requests to the app, and adds protections such as rate limits. Load balancers in Book 06 and ingress controllers in Chapter 6 do the same job at larger scale.

Ideas this chapter uses:

- **Reverse proxy**: a server that receives client requests and forwards them to backend servers, returning their responses.
- **TLS certificate**: a signed document proving a server owns a domain, issued by a certificate authority such as Let's Encrypt (Book 00, Chapter 6).
- **SPA fallback**: serving `index.html` for unknown paths so client-side routing works on refresh.

## The problem

Your Node app listens on port 3000. Users expect `https://shop.example.com` on port 443, with valid certificates, compression, static files served fast, and protection from slow or malicious clients. You may also run several apps on one server. A **reverse proxy** handles all of this in front of your app.

## First principle: one front door that speaks HTTPS and forwards requests

```text
Internet ──HTTPS:443──► Nginx (reverse proxy)
                          ├─ TLS termination (certificates)
                          ├─ static files (/assets/*) from disk with caching headers
                          ├─ compression (gzip/Brotli)
                          ├─ request limits, timeouts, rate limiting
                          ├─ shop.example.com → 127.0.0.1:3000 (web app)
                          └─ api.example.com  → 127.0.0.1:4000 (API)
```

**Nginx** is the most widely used reverse proxy and web server. Alternatives: **Caddy** (automatic HTTPS, simple config), **Traefik** (container-aware), **HAProxy** (load balancing), **Envoy** (service meshes).

## Installing and configuring Nginx

```bash
sudo apt -y install nginx
```

```nginx
# /etc/nginx/sites-available/shop
upstream shop_api {
    server 127.0.0.1:3000;
    keepalive 32;                       # reuse connections to the app
}

server {
    listen 80;
    server_name api.example.com;
    return 301 https://$host$request_uri;       # redirect all HTTP to HTTPS
}

server {
    listen 443 ssl;
    http2 on;
    server_name api.example.com;

    ssl_certificate     /etc/letsencrypt/live/api.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/api.example.com/privkey.pem;

    # Security headers
    add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
    add_header X-Content-Type-Options "nosniff" always;

    client_max_body_size 10m;           # reject huge bodies early
    gzip on;
    gzip_types application/json text/css application/javascript image/svg+xml;

    location / {
        proxy_pass http://shop_api;
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 30s;
    }

    # WebSockets / SSE
    location /realtime/ {
        proxy_pass http://shop_api;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_read_timeout 1h;
        proxy_buffering off;             # important for SSE streaming
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/shop /etc/nginx/sites-enabled/
sudo nginx -t                  # always test config before reloading
sudo systemctl reload nginx    # reload without dropping connections
```

!!! warning "Trust proxy headers correctly"
    Behind a proxy, your app sees connections from `127.0.0.1`. The real client IP comes from `X-Forwarded-For` — but clients can forge that header. Configure your framework to trust it **only from your proxy** (e.g., Express `app.set("trust proxy", 1)`), or rate limiting and IP logging will be wrong or spoofable.

## Serving a frontend (static site or SPA)

```nginx
server {
    listen 443 ssl;
    http2 on;
    server_name shop.example.com;
    root /srv/shop-web/current/dist;

    # Hashed assets: cache forever
    location /assets/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
        try_files $uri =404;
    }

    # SPA fallback: unknown paths return index.html (client-side routing)
    location / {
        add_header Cache-Control "no-cache";
        try_files $uri $uri/ /index.html;
    }
}
```

For server-rendered frameworks (Next.js), proxy to the Node process like the API, and optionally let Nginx serve `/_next/static/` from disk.

!!! challenge "Checkpoint: HTTPS with an A grade"
    Configure nginx for your domain to redirect HTTP to HTTPS, serve your frontend build with long caching for hashed assets, proxy `/api/` to your app, and obtain a Let's Encrypt certificate with automatic renewal. You are ready to continue if SSL Labs gives an A grade, `curl -I` shows correct `Cache-Control` headers, and `certbot renew --dry-run` succeeds.

## HTTPS with Let's Encrypt

**Let's Encrypt** issues free, trusted TLS certificates valid for 90 days. **Certbot** obtains and renews them automatically:

```bash
sudo apt -y install certbot python3-certbot-nginx
sudo certbot --nginx -d api.example.com -d shop.example.com
sudo certbot renew --dry-run        # renewal is scheduled automatically; test it
```

Certbot proves you control the domain (HTTP-01 challenge on port 80, or DNS-01 for wildcards), installs certificates, and configures Nginx. **Caddy** does all of this with zero configuration — a great choice for small deployments:

```text
# Caddyfile
api.example.com {
    reverse_proxy 127.0.0.1:3000
}
shop.example.com {
    root * /srv/shop-web/current/dist
    try_files {path} /index.html
    file_server
}
```

### TLS basics worth knowing

- Use TLS 1.2 and 1.3 only; modern defaults from Mozilla's SSL Configuration Generator.
- **HSTS** tells browsers to always use HTTPS for your domain (start with a short max-age, then increase; "preload" only when sure).
- Check your setup at SSL Labs (`ssllabs.com/ssltest`).
- Certificates expire — monitor expiry dates even with automatic renewal.

## Zero-downtime restarts

Restarting a single Node process drops in-flight requests. Options on a single server:

1. **Two instances behind Nginx** (`server 127.0.0.1:3000; server 127.0.0.1:3001;`): restart one at a time; Nginx retries failed upstreams (`proxy_next_upstream`).
2. **Graceful shutdown** in the app: on SIGTERM, stop accepting new connections, finish in-flight requests, close DB pools, then exit (Book 05).
3. **Socket activation / PM2 reload** to hand over connections.
4. **Blue-green on one host**: start the new version on a new port, health-check it, switch Nginx upstream, reload Nginx, stop the old one.

Containers and orchestrators (next chapters) automate this with rolling updates.

## Rate limiting and protection at the proxy

```nginx
limit_req_zone $binary_remote_addr zone=login:10m rate=5r/m;
server {
    location /api/auth/login {
        limit_req zone=login burst=5 nodelay;
        proxy_pass http://shop_api;
    }
}
```

For serious DDoS protection, put a CDN/WAF (Cloudflare, AWS CloudFront + WAF) in front; a single server cannot absorb large attacks.

## What comes next

Your server now serves HTTPS correctly, but installing Node, dependencies and configuration by hand differs between your laptop and the server. Chapter 3 packages the application and everything it needs into containers with Docker.

!!! summary "Chapter summary"
    - A reverse proxy terminates TLS, routes by host/path, serves static files, compresses, limits and protects.
    - Configure Nginx upstreams with keep-alive, forwarded headers, timeouts, WebSocket/SSE support; always `nginx -t` before reload.
    - Trust X-Forwarded-For only from your proxy.
    - Let's Encrypt + Certbot (or Caddy) for free automatic HTTPS; HSTS; test with SSL Labs.
    - Zero downtime: multiple instances, graceful shutdown, blue-green switching.

!!! exercise "Exercises"
    1. Put Nginx in front of your API with HTTPS from Let's Encrypt; get an A rating on SSL Labs.
    2. Serve a Vite SPA with correct caching headers and SPA fallback.
    3. Run two instances of the API and perform a restart of each while `autocannon` runs; confirm zero failed requests.

!!! quiz "Quiz"
    1. Behind nginx, your app logs every client IP as `127.0.0.1`. Why, and what must both nginx and the app do?
    2. A React SPA returns 404 when a user refreshes `/orders/42`. What nginx directive fixes it?
    3. Why does nginx need `proxy_set_header Upgrade` and `Connection` settings for WebSockets?
    4. Rate limiting at nginx uses `limit_req zone=api burst=20 nodelay` with `rate=10r/s`. What happens to a client that sends 40 requests at once?
    5. Why should the app server listen only on `127.0.0.1` when nginx runs on the same machine?
