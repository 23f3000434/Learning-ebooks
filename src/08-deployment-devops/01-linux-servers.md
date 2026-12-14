# Linux Servers: Your First Production Machine

## Where we are

Books 05–07 built, designed and tuned backends, but always on your own machine. This book puts them in front of real users: on Linux servers, behind HTTPS, in containers, through automated pipelines, on a cloud provider and on Kubernetes, and then keeps them running. It starts with a single Linux server, because every platform later in the book is built from such machines.

How this book is built:

- Chapters 1–2: one server done properly (Linux, SSH, hardening, nginx and HTTPS).
- Chapter 3: containers with Docker.
- Chapter 4: CI/CD pipelines and deployment strategies.
- Chapters 5–6: cloud infrastructure as code, and Kubernetes.
- Chapters 7–8: operating production (backups, incidents) and troubleshooting.

Ideas this chapter uses:

- **Terminal, users and permissions, systemd**: the commands and service manager from Book 00, Chapter 9.
- **SSH keys**: a key pair where the private key stays on your machine and the public key is placed on the server (Book 00, Chapter 9).
- **DNS A record**: maps your domain name to the server's IP address (Book 00, Chapter 5).

## The problem

Your app runs on `localhost`. To be reachable by the world, it must run on a computer that is always on, connected to the internet, secured against attackers, and restarted automatically if it crashes. Understanding how to do this on one plain Linux server teaches you what every cloud platform automates.

## First principle: a server is just a computer you manage remotely

A **VPS** (Virtual Private Server) is a virtual machine rented from a provider (DigitalOcean, Hetzner, Linode/Akamai, Vultr, AWS Lightsail, AWS EC2, Google Compute Engine). You get: a public IP address, a Linux operating system (usually **Ubuntu LTS** or Debian), CPU, RAM, disk — and full responsibility for everything on it.

A small VPS (2 vCPU, 4 GB RAM) costs about $5–25/month and can comfortably run a Node API, PostgreSQL and Redis for a small product.

## Connecting with SSH

**SSH** (Secure Shell) gives you an encrypted terminal on the remote machine. Use **key-based authentication**, never passwords.

```bash
# on your laptop: create a key pair (once)
ssh-keygen -t ed25519 -C "laptop"
# public key: ~/.ssh/id_ed25519.pub (safe to share) — private key: ~/.ssh/id_ed25519 (NEVER share)

# add the public key when creating the VPS in the provider's dashboard, then:
ssh root@203.0.113.10
```

Convenient config:

```text
# ~/.ssh/config
Host shop
  HostName 203.0.113.10
  User deploy
  IdentityFile ~/.ssh/id_ed25519
```

Now `ssh shop` connects.

## First-hour server hardening

```bash
# 1. Update everything
apt update && apt -y upgrade

# 2. Create a normal user with sudo; copy your SSH key
adduser deploy
usermod -aG sudo deploy
rsync --archive --chown=deploy:deploy ~/.ssh /home/deploy

# 3. Disable root login and password authentication
#    edit /etc/ssh/sshd_config (or a file in /etc/ssh/sshd_config.d/):
#      PermitRootLogin no
#      PasswordAuthentication no
systemctl restart ssh        # test login as deploy in a NEW terminal before closing the old one!

# 4. Firewall: allow only SSH, HTTP, HTTPS
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw enable

# 5. Automatic security updates
apt -y install unattended-upgrades
dpkg-reconfigure -plow unattended-upgrades

# 6. Ban repeated failed logins
apt -y install fail2ban
```

!!! danger "Never expose databases to the internet"
    PostgreSQL (5432), Redis (6379) and admin panels must **not** be reachable from the internet. Bind them to `127.0.0.1` or a private network, and keep the firewall closed for those ports. Exposed Redis and databases are scanned and compromised within hours.

## Linux essentials for operators

### Processes and services with systemd

**systemd** starts services at boot, restarts them on crash, and collects their logs.

```ini
# /etc/systemd/system/shop-api.service
[Unit]
Description=Shop API
After=network.target postgresql.service

[Service]
User=deploy
WorkingDirectory=/srv/shop-api/current
EnvironmentFile=/etc/shop-api.env
ExecStart=/usr/bin/node dist/index.js
Restart=always
RestartSec=3
# Hardening
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/srv/shop-api/shared
PrivateTmp=true

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now shop-api      # start now and at boot
sudo systemctl status shop-api
sudo journalctl -u shop-api -f            # follow logs
sudo systemctl restart shop-api
```

Secrets go in `/etc/shop-api.env` with permissions `600` owned by root (systemd reads it), not in the code directory.

(PM2 is a popular Node-specific alternative process manager; systemd or containers are more standard.)

### Commands you will use constantly

| Task | Commands |
|---|---|
| Resource usage | `htop`, `free -h`, `df -h`, `du -sh *`, `iostat`, `vmstat 1` |
| Processes | `ps aux \| grep node`, `kill <pid>`, `pgrep`, `lsof -i :3000` |
| Network | `ss -tulpn` (listening ports), `curl -v`, `dig`, `ping`, `traceroute`, `mtr` |
| Logs | `journalctl -u <svc> --since "10 min ago"`, `tail -f /var/log/nginx/error.log` |
| Files and permissions | `ls -la`, `chmod`, `chown`, `find`, `grep -r` |
| Disk full? | `du -xh / \| sort -h \| tail`, `journalctl --vacuum-size=500M` |

### Permissions in one minute

Every file has an owner, a group, and permission bits for owner/group/others: read (4), write (2), execute (1). `chmod 640 file` = owner read+write, group read, others nothing. Run services as **unprivileged users**, never as root.

!!! challenge "Checkpoint: harden a server"
    On a cheap VPS (or a local VM), create a non-root user with sudo, allow SSH key login only, disable root and password login, enable a firewall allowing only ports 22, 80 and 443, and enable automatic security updates. You are ready to continue if `ssh root@server` and password logins are refused and `sudo ufw status` (or equivalent) shows only those three ports.

## Installing the stack on the server

```bash
# Node.js LTS (via NodeSource or a version manager like fnm/mise)
curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
sudo apt -y install nodejs

# PostgreSQL and Redis from distribution packages (or official repos for newer versions)
sudo apt -y install postgresql redis-server

# Create database and user
sudo -u postgres psql -c "CREATE USER shop WITH PASSWORD 'use-a-long-random-password';"
sudo -u postgres psql -c "CREATE DATABASE shop OWNER shop;"
```

Many teams instead run everything in **Docker** on the server (Chapter 3), or use **managed databases** (Chapter 5) so backups and upgrades are handled for them.

## DNS: pointing your domain to the server

Buy a domain from a registrar; in its DNS settings (or a DNS provider like Cloudflare, Route 53) create:

```text
A     shop.example.com      → 203.0.113.10      (IPv4)
AAAA  shop.example.com      → 2001:db8::10      (IPv6, if available)
A     api.example.com       → 203.0.113.10
```

Check with `dig shop.example.com +short`. DNS changes propagate according to TTL (Book 00).

## Simple deployment by hand (to understand it)

```bash
# On the server: a releases layout enables instant rollback
/srv/shop-api/
├── releases/2026-12-11T1010/   # each deploy in its own folder
├── releases/2026-12-10T1745/
├── shared/                     # uploads, persistent files (if any)
└── current -> releases/2026-12-11T1010   # symlink to the live release
```

```bash
# Deploy script (run from CI or your laptop)
REL=/srv/shop-api/releases/$(date +%Y-%m-%dT%H%M)
ssh shop "mkdir -p $REL"
rsync -az --delete dist package.json package-lock.json shop:$REL/
ssh shop "cd $REL && npm ci --omit=dev && npm run migrate && \
          ln -sfn $REL /srv/shop-api/current && sudo systemctl restart shop-api"
# rollback: point current to the previous release and restart
```

This works — but has downtime during restart, depends on the server's Node version, and is manual. The following chapters fix each issue: a reverse proxy, containers, CI/CD, and orchestrators.

## What comes next

Your app now runs on a server, but it listens on a plain HTTP port and is restarted by hand. Chapter 2 adds a reverse proxy (nginx) in front of it, with HTTPS certificates, static file serving and basic protection.

!!! summary "Chapter summary"
    - A VPS is a remote Linux computer you fully manage.
    - Use SSH keys; disable root and password login; firewall only 22/80/443; automatic updates; fail2ban.
    - Never expose databases or Redis publicly.
    - systemd runs and restarts services; secrets in protected env files; logs via journalctl.
    - Point DNS A/AAAA records to the server.
    - Release folders + symlink enable simple deploys and instant rollbacks.

!!! exercise "Exercises"
    1. Create a cheap VPS, harden it with the checklist, and verify password login is refused.
    2. Run your Book 05 API as a systemd service with an env file; kill the process and watch systemd restart it.
    3. Point a subdomain at the server and confirm with `dig`.

!!! quiz "Quiz"
    1. Why disable password authentication for SSH even if your password is strong?
    2. Your Node app runs as `root` on port 3000. Give two risks and the safer setup.
    3. `systemctl status myapp` shows "active (running)", but the site is unreachable from outside. List three things to check, in order.
    4. After changing the A record of your domain, some users still reach the old server for hours. Why?
    5. Why is "deploy by copying files and restarting by hand" a useful exercise, and why should production not work that way?
