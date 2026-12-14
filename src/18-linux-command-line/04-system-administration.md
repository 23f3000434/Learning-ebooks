# System Administration: Users, Packages, systemd, Logs, Scheduling and SSH

## Where we are

Chapter 3 automated tasks. This chapter covers running a Linux machine: users, groups, `sudo` and file permissions; package management; `systemd` services, units and targets (which start the processes of Book 17); logs with `journald`; scheduling with cron and systemd timers; SSH in depth (keys, config, tunnels, hardening); terminal multiplexers; and time synchronisation.

Ideas this chapter uses:

- **UID and permissions**: user identity and read, write and execute bits (Book 17, Chapter 5).
- **Daemon**: a background process providing a service (Book 17, Chapter 2).
- **Public-key authentication**: proving identity with a private key matching a registered public key (Book 09, Chapter 2).

## The problem

A service runs fine when started by hand but crashes at boot. A disk fills up with logs. A cron job silently stopped running a month ago. A teammate's SSH key still works after they left. An emergency patch must be installed on 200 servers. These are everyday administration tasks; doing them correctly separates engineers who can own production from those who need help.

## Users, groups and privilege

```text
$ id deploy
uid=1001(deploy) gid=1001(deploy) groups=1001(deploy),27(sudo),999(docker)
```

| File | Contents |
|---|---|
| `/etc/passwd` | Users: name, UID, primary GID, home, shell (no passwords) |
| `/etc/shadow` | Password hashes (root-readable only) |
| `/etc/group` | Groups and members |
| `/etc/sudoers`, `/etc/sudoers.d/*` | Who may run what as whom (edit only with `visudo`) |

```bash
sudo useradd --system --no-create-home --shell /usr/sbin/nologin app   # service account
sudo useradd -m -s /bin/bash -G sudo asha                              # human user with sudo
sudo usermod -aG docker asha      # -a is essential: without it, -G REPLACES all groups
sudo passwd -l olduser            # lock password login
sudo userdel -r olduser           # remove user and home
```

Principles:

- Run every service as its own **unprivileged system user**.
- Grant `sudo` narrowly: `deploy ALL=(root) NOPASSWD: /usr/bin/systemctl restart app` instead of full root.
- Membership in the **`docker` group is equivalent to root** (anyone who can run containers can mount `/` into one).
- Group changes apply to new login sessions (`newgrp docker` or log out and in).

## Packages

| Family | Install | Search | Show files | Notes |
|---|---|---|---|---|
| Debian/Ubuntu | `apt install nginx` | `apt search` | `dpkg -L nginx` | `apt update` refreshes the index first; `apt list --upgradable` |
| RHEL/Fedora/Amazon Linux | `dnf install nginx` | `dnf search` | `rpm -ql nginx` | `dnf history` lets you undo transactions |
| Alpine | `apk add nginx` | `apk search` | `apk info -L nginx` | Used in small container images |
| macOS | `brew install` | `brew search` | `brew list nginx` | |

```bash
dpkg -S /usr/sbin/nginx           # which package owns this file?
apt-cache policy openssl          # installed vs candidate version, and which repository
sudo apt-mark hold postgresql-16  # prevent automatic upgrades of a critical package
unattended-upgrades               # automatic security updates (Debian/Ubuntu)
needrestart                       # which services still use old libraries after an upgrade
```

After upgrading a shared library like OpenSSL or glibc, running processes still use the **old** version in memory until restarted — `needrestart` or `lsof | grep DEL` find them. Kernel updates require a reboot (or live patching services).

In modern infrastructure, packages are mostly installed at **image build time** (Dockerfiles, Packer AMIs) rather than on running servers; servers are replaced, not patched in place (Book 08).

## systemd: services, units and targets

systemd (PID 1) manages **units**: services, sockets, timers, mounts, targets.

### A production-quality service unit

```ini
# /etc/systemd/system/orders.service
[Unit]
Description=Orders API
Documentation=https://wiki.example.com/orders
After=network-online.target postgresql.service
Wants=network-online.target

[Service]
Type=notify                         # app calls sd_notify(READY=1); use "simple" if it can't
User=orders
Group=orders
WorkingDirectory=/opt/orders
EnvironmentFile=/etc/orders/env     # KEY=value lines; keep secrets out of the unit file
ExecStart=/opt/orders/bin/orders --port 8080
ExecReload=/bin/kill -HUP $MAINPID
Restart=on-failure
RestartSec=2s
StartLimitIntervalSec=60
StartLimitBurst=5
TimeoutStopSec=30s                  # SIGTERM, then SIGKILL after 30 s
LimitNOFILE=1048576

# resource controls (cgroups)
MemoryMax=2G
CPUQuota=200%

# sandboxing
NoNewPrivileges=true
ProtectSystem=strict                # whole file system read-only except:
ReadWritePaths=/var/lib/orders /var/log/orders
ProtectHome=true
PrivateTmp=true
PrivateDevices=true
CapabilityBoundingSet=
RestrictAddressFamilies=AF_INET AF_INET6 AF_UNIX
SystemCallFilter=@system-service

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload            # after editing unit files
sudo systemctl enable --now orders      # start now and at boot
systemctl status orders                 # state, main PID, recent logs, cgroup tree
sudo systemctl restart orders
systemctl list-units --failed           # what is broken?
systemctl cat orders                    # effective unit including drop-ins
sudo systemctl edit orders              # create a drop-in override (/etc/systemd/system/orders.service.d/override.conf)
systemd-analyze security orders         # exposure score for the sandboxing settings
```

Key ideas:

- `After=` orders startup; `Wants=`/`Requires=` declare dependencies. They are independent: you usually need both.
- `Restart=on-failure` plus start limits gives supervised, rate-limited restarts.
- The sandboxing directives apply the namespaces, capabilities and seccomp from Book 17 Chapter 8 to an ordinary service, with no container needed.
- **Socket activation** (`.socket` units) lets systemd hold the listening socket, so services can restart without refusing connections.

## Logs: journald and files

systemd captures each service's stdout/stderr in the **journal**:

```bash
journalctl -u orders                      # all logs for a unit
journalctl -u orders -f                   # follow
journalctl -u orders --since "14:05" --until "14:20"
journalctl -u orders -p err               # priority err and worse
journalctl -b -1 -p warning               # previous boot, warnings and worse
journalctl -k                             # kernel messages (OOM kills, disk errors)
journalctl -u orders -o json | jq ...     # structured output
journalctl --disk-usage
sudo journalctl --vacuum-size=2G          # shrink
```

Persistent journal storage needs `/var/log/journal` to exist (or `Storage=persistent` in `/etc/systemd/journald.conf`); otherwise logs are lost at reboot.

Traditional log files under `/var/log` (`syslog`/`messages`, `auth.log`/`secure`, `nginx/`) are rotated by **logrotate**:

```text
# /etc/logrotate.d/orders
/var/log/orders/*.log {
    daily
    rotate 14
    compress
    delaycompress
    missingok
    notifempty
    copytruncate          # or: postrotate systemctl kill -s HUP orders endscript
}
```

`copytruncate` copies then truncates in place, so the app keeps writing to the same inode (avoiding the deleted-but-open file problem from Book 17 Chapter 5) at the cost of possibly losing a few lines during the copy. In production fleets, logs are shipped to a central system (Book 07, Chapter 5); local logs are for the last resort.

!!! challenge "Checkpoint: a service and a timer"
    Write a systemd service for a small script that runs as a non-root user with `Restart=on-failure`, plus a timer that runs it every 15 minutes. You are ready to continue if `systemctl status` shows it, `journalctl -u` shows its output, and killing the process makes systemd restart it.

## Scheduling: cron and systemd timers

```text
# crontab -e        (min hour day-of-month month day-of-week)
SHELL=/bin/bash
PATH=/usr/local/bin:/usr/bin:/bin
MAILTO=ops@example.com
# every day at 02:30, with a lock and logged output
30 2 * * *  flock -n /tmp/backup.lock /opt/scripts/backup-db.sh -d shop >> /var/log/backup.log 2>&1
# every 5 minutes
*/5 * * * * /opt/scripts/check-queue.sh
```

Cron gotchas: minimal environment (set `PATH`), `%` must be escaped as `\%`, times are in the server's time zone, missed runs while the machine is off are not caught up, and failures are invisible unless you capture output and alert.

**systemd timers** fix most of these:

```ini
# /etc/systemd/system/backup.timer
[Timer]
OnCalendar=*-*-* 02:30:00
Persistent=true                 # run missed jobs after downtime
RandomizedDelaySec=10m          # spread load across a fleet
[Install]
WantedBy=timers.target
```

paired with a `backup.service` (`Type=oneshot`). Benefits: logs in the journal, resource limits, dependency handling, `systemctl list-timers` shows last and next runs. Whatever the scheduler, **monitor that jobs succeed** — a "dead man's switch" (the job pings a monitoring URL on success; the monitor alerts if pings stop) catches silent failures.

## SSH in depth

### Keys

```bash
ssh-keygen -t ed25519 -C "asha@laptop-2026"          # modern default key type
ssh-copy-id -i ~/.ssh/id_ed25519.pub deploy@server
```

Server hardening in `/etc/ssh/sshd_config` (Book 08, Chapter 1): `PasswordAuthentication no`, `PermitRootLogin no`, `AllowGroups ssh-users`. Store keys with a passphrase and use `ssh-agent` (or a hardware key: `ssh-keygen -t ed25519-sk` with a FIDO2 token). For teams, **SSH certificates** (signed by a CA, short-lived) or cloud session managers (AWS SSM Session Manager, GCP IAP) replace distributing public keys to every server — and make offboarding instant.

### ~/.ssh/config

```text
Host bastion
    HostName bastion.example.com
    User asha
    IdentityFile ~/.ssh/id_ed25519

Host db-* app-*
    User deploy
    ProxyJump bastion                 # connect through the bastion transparently
    StrictHostKeyChecking yes

Host *
    ServerAliveInterval 30
    ControlMaster auto                # reuse one connection for many sessions
    ControlPath ~/.ssh/cm-%r@%h:%p
    ControlPersist 10m
```

Now `ssh app-3` goes through the bastion automatically, and repeated connections are instant thanks to connection multiplexing.

### Tunnels

```bash
ssh -L 5433:db-internal:5432 bastion     # local port 5433 → db-internal:5432 via bastion
psql -h localhost -p 5433 -U app shop    # now reach the private database

ssh -R 8080:localhost:3000 server        # expose your local port 3000 as server:8080
ssh -D 1080 bastion                      # SOCKS proxy through the bastion
ssh -N -f -L ...                         # no remote command, go to background
```

### Copying and syncing

```bash
scp file.tar.gz app-3:/tmp/
rsync -avz --progress --delete ./dist/ app-3:/var/www/site/     # mirror; trailing slashes matter
rsync -av --dry-run ...                                         # see what would change
```

`rsync` transfers only differences and can resume; the trailing slash on the source means "contents of", without it "the directory itself".

### Host keys

The first connection asks you to trust the server's host key; later changes trigger `WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED`. That warning means either the server was rebuilt (update `known_hosts` with `ssh-keygen -R host`) or someone is intercepting the connection — verify before accepting.

## Terminal multiplexers

`tmux` keeps sessions alive on the server when your connection drops, and splits the terminal:

| Action | Keys (default prefix Ctrl+B) |
|---|---|
| New session / attach | `tmux new -s deploy` / `tmux attach -t deploy` |
| Detach | prefix `d` |
| Split horizontally / vertically | prefix `"` / prefix `%` |
| Move between panes | prefix arrow keys |
| New window / next window | prefix `c` / prefix `n` |
| Scroll mode | prefix `[` |

Always run long operations (migrations, large copies) inside tmux so a disconnect does not kill them.

## Time

Distributed systems depend on correct clocks (TLS certificate validity, log correlation, token expiry, database replication — Book 22). Servers synchronize with **NTP** via `chrony` or `systemd-timesyncd`:

```bash
timedatectl                    # time zone, NTP sync status
chronyc tracking               # offset from reference, stratum
```

Run servers in **UTC** and convert for display; daylight-saving changes in local time zones have caused many scheduling bugs.

## What comes next

A server is useful only when it is reachable over the network. Chapter 5 covers diagnosing networking from the command line, layer by layer: interfaces, routes, DNS, ports, HTTP and TLS, and packet capture.

!!! summary "Chapter summary"
    - Run services as dedicated unprivileged users; grant narrow sudo; docker group = root; `usermod -aG` not `-G`.
    - Know your package manager's install, query and ownership commands; restart services after library upgrades; prefer baking images.
    - systemd units define dependencies, restarts, resource limits and strong sandboxing; `systemctl`, `systemd-analyze security` and drop-ins manage them.
    - journald (`journalctl -u`, `-k`, `-b`) and logrotate handle logs; ship logs centrally.
    - Prefer systemd timers to cron; always monitor job success.
    - SSH: ed25519 keys, agents or hardware keys, certificates or session managers for teams, `~/.ssh/config` with ProxyJump and multiplexing, tunnels with `-L`/`-R`/`-D`, rsync for transfers.
    - Use tmux for long operations; keep clocks synchronized and servers in UTC.

!!! exercise "Exercises"
    1. Write a systemd unit for a small web app with the sandboxing settings above; check its score with `systemd-analyze security` and make it work with `ProtectSystem=strict`.
    2. Convert a cron job to a systemd timer with `Persistent=true`; verify with `systemctl list-timers` and `journalctl -u`.
    3. Configure `~/.ssh/config` to reach a private VM through a bastion with `ProxyJump`, then forward its PostgreSQL port locally.
    4. Upgrade OpenSSL on a test VM and use `needrestart` or `lsof` to find processes still using the old library.
    5. Set up logrotate for an app log and test it with `logrotate -f -v`.

!!! quiz "Quiz"
    1. A cron job works when run manually but fails under cron. Name three likely causes.
    2. Why should SSH password login be disabled on internet-facing servers, and what else should be hardened?
    3. How do you reach a database on a private server through a bastion host with one SSH command?
    4. A service fails to start at boot but starts manually. How do you investigate with systemd?
    5. Why does clock skew between servers break things, and what prevents it?
