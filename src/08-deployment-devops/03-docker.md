# Docker and Containers

## Where we are

Chapters 1–2 set up one server by hand. The differences between machines (Node versions, system libraries, configuration) cause "works on my machine" bugs and slow, risky deploys. This chapter packages the app with its exact runtime into a container image that runs identically everywhere. Book 17, Chapter 8 explains the Linux features (namespaces and cgroups) that make containers work.

Ideas this chapter uses:

- **Process isolation**: running a program so it sees only its own files, processes and network, as if it had its own machine.
- **Image layer**: each Dockerfile instruction produces a cached filesystem layer; unchanged layers are reused in later builds.
- **Multi-stage build**: building in one image (with compilers and dev dependencies) and copying only the output into a small runtime image.

## The problem

"It works on my machine." Your laptop has Node 22.11, the server has Node 20; a native library compiles differently; an environment variable is missing; a teammate's setup takes a day. Every difference between environments is a chance for bugs. And installing many apps on one server leads to version conflicts.

## First principle: package the app with everything it needs, and isolate it

A **container** packages your application **with its runtime, libraries and configuration** into an **image**, and runs it **isolated** from other processes on the same machine — sharing the host's Linux kernel (unlike a virtual machine, which includes a whole OS).

```text
Virtual machines                         Containers
┌────────┐ ┌────────┐                    ┌──────┐ ┌──────┐ ┌──────┐
│ App A  │ │ App B  │                    │App A │ │App B │ │App C │
│ Libs   │ │ Libs   │                    │Libs  │ │Libs  │ │Libs  │
│ Guest  │ │ Guest  │                    └──────┘ └──────┘ └──────┘
│ OS     │ │ OS     │                    Container runtime (Docker/containerd)
└────────┘ └────────┘                    Host OS kernel (shared)
Hypervisor │ Host OS                      Hardware
Hardware
(heavier: GBs, minutes to boot)          (lighter: MBs, starts in ~1 second)
```

Under the hood, Linux **namespaces** isolate what a process can see (its own filesystem, process IDs, network), and **cgroups** limit what it can use (CPU, memory).

## Key concepts

| Term | Meaning |
|---|---|
| **Image** | A read-only template: filesystem layers + metadata (command to run, ports, env) |
| **Container** | A running (or stopped) instance of an image, with a thin writable layer |
| **Dockerfile** | Instructions to build an image |
| **Layer** | Each instruction creates a cached layer; unchanged layers are reused |
| **Registry** | Stores images: Docker Hub, GitHub Container Registry (ghcr.io), AWS ECR, Google Artifact Registry |
| **Tag** | A name for an image version: `shop-api:1.42.0`, `shop-api:sha-81f2c3a` |
| **Volume** | Persistent storage that outlives containers (databases) |

## Essential commands

```bash
docker run -d --name redis -p 6379:6379 redis:7        # run a container in background
docker ps                                               # running containers
docker logs -f redis                                    # follow logs
docker exec -it redis redis-cli                         # run a command inside
docker stop redis && docker rm redis
docker images
docker build -t shop-api:dev .
docker system df && docker system prune                 # disk usage and cleanup
```

## Writing a production Dockerfile for Node.js

```dockerfile
# syntax=docker/dockerfile:1

# ---------- 1. Dependencies (cached unless lockfile changes) ----------
FROM node:22-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

# ---------- 2. Build ----------
FROM deps AS build
COPY . .
RUN npm run build && npm prune --omit=dev

# ---------- 3. Runtime: small, no build tools, non-root ----------
FROM node:22-slim AS runtime
ENV NODE_ENV=production
WORKDIR /app
COPY --from=build --chown=node:node /app/node_modules ./node_modules
COPY --from=build --chown=node:node /app/dist ./dist
COPY --from=build --chown=node:node /app/package.json ./
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=3s CMD node -e "fetch('http://localhost:3000/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "dist/index.js"]
```

```text
# .dockerignore — keep the build context small and secrets out of images
node_modules
dist
.git
.env*
coverage
*.log
```

Best practices embodied here:

1. **Multi-stage builds**: build tools and dev dependencies stay out of the final image → smaller, fewer vulnerabilities.
2. **Layer caching order**: copy lockfiles and install dependencies **before** copying source code, so code changes do not reinstall dependencies.
3. **Small base images**: `node:22-slim` (Debian slim), Alpine (smaller, but musl libc can break native modules), or **distroless** images (no shell at all — most secure).
4. **Pin versions**: `node:22.11-slim` or even an image digest, for reproducible builds.
5. **Run as non-root** (`USER node`).
6. **`CMD ["node", ...]` in exec form** so the process receives SIGTERM directly (graceful shutdown). Avoid `npm start` as PID 1 (it may not forward signals).
7. **No secrets in images** — not in `ENV`, not in copied `.env` files. Secrets come at runtime from the environment or a secret store. Use BuildKit secret mounts if a build needs a private token.
8. **Scan images** for vulnerabilities (Trivy, Docker Scout, Grype) in CI.

!!! challenge "Checkpoint: a small, safe image"
    Write a multi-stage Dockerfile for a Node API that runs as a non-root user, then run it with Compose alongside PostgreSQL. You are ready to continue if the final image is under about 200 MB, `docker run --rm image id` shows a non-root UID, and changing one source file rebuilds in seconds because dependency layers are cached.

## Docker Compose: multi-container apps

Compose describes several containers that work together — perfect for local development and small single-server deployments.

```yaml
# compose.yaml
services:
  api:
    build: .
    image: ghcr.io/acme/shop-api:${TAG:-dev}
    env_file: .env
    environment:
      DATABASE_URL: postgres://shop:${DB_PASSWORD}@db:5432/shop
      REDIS_URL: redis://redis:6379
    depends_on:
      db: { condition: service_healthy }
      redis: { condition: service_started }
    ports: ["127.0.0.1:3000:3000"]          # only reachable from the host (Nginx in front)
    restart: unless-stopped
    deploy:
      resources:
        limits: { cpus: "1.0", memory: 512M }

  worker:
    image: ghcr.io/acme/shop-api:${TAG:-dev}
    command: ["node", "dist/worker.js"]
    env_file: .env
    depends_on: [db, redis]
    restart: unless-stopped

  db:
    image: postgres:17
    environment:
      POSTGRES_USER: shop
      POSTGRES_PASSWORD: ${DB_PASSWORD}
      POSTGRES_DB: shop
    volumes: ["pgdata:/var/lib/postgresql/data"]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U shop"]
      interval: 5s
      retries: 10
    restart: unless-stopped

  redis:
    image: redis:7
    command: ["redis-server", "--appendonly", "yes"]
    volumes: ["redisdata:/data"]
    restart: unless-stopped

volumes:
  pgdata:
  redisdata:
```

```bash
docker compose up -d --build
docker compose ps
docker compose logs -f api
docker compose exec db psql -U shop
docker compose pull && docker compose up -d      # deploy new images
docker compose down                               # stop (volumes kept)
```

Containers on the same Compose network reach each other by **service name** (`db`, `redis`) via built-in DNS.

## Container networking and storage

- **Port publishing** `-p 127.0.0.1:3000:3000` maps host ports to container ports. Publishing to `0.0.0.0` (the default!) exposes the port publicly and **Docker bypasses UFW rules** on Linux — bind to 127.0.0.1 for anything behind a proxy.
- **Volumes** for persistent data; containers themselves are disposable. Back up volumes (database dumps are better than raw volume copies).
- **Bind mounts** (`./src:/app/src`) for live code reload in development.

## Containers in production: what changes

A single server with Compose is fine for small products. As you grow you need: scheduling across many machines, rolling updates, self-healing, autoscaling, service discovery, secret management. That is what **orchestrators** provide: **Kubernetes** (Chapter 6), **AWS ECS/Fargate**, **Google Cloud Run**, **Azure Container Apps**, **Fly.io**, **Railway**, **Render** — all run the same container images.

## What comes next

Containers make builds reproducible, but someone still has to build, test and deploy them on every change. Chapter 4 automates that path with CI/CD pipelines and safe deployment strategies.

!!! summary "Chapter summary"
    - Containers package an app with its dependencies and isolate it using namespaces and cgroups; they share the host kernel.
    - Images are built from Dockerfiles in cached layers and stored in registries.
    - Production Dockerfiles: multi-stage, dependency layers first, slim/distroless base, pinned versions, non-root, exec-form CMD, no secrets, scanned.
    - Compose runs multi-container apps locally and on single servers; bind published ports to 127.0.0.1 behind a proxy.
    - Orchestrators run containers at scale.

!!! exercise "Exercises"
    1. Write a multi-stage Dockerfile for your API; compare the image size with a naive single-stage version.
    2. Run API + worker + Postgres + Redis with Compose; kill the API container and confirm it restarts.
    3. Scan your image with Trivy and fix the highest-severity findings (usually by updating the base image).

!!! quiz "Quiz"
    1. A Dockerfile has `COPY . .` before `RUN npm ci`. Why does every code change reinstall all dependencies, and how do you reorder it?
    2. Why should production images not use the `latest` tag in deployments?
    3. Two Compose services, `api` and `db`. What hostname does the API use to reach PostgreSQL, and why not `localhost`?
    4. Data in a PostgreSQL container disappears when the container is recreated. What was missing?
    5. Name three things that make a container image more secure.
