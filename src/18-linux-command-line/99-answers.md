# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How the Shell Really Works

**Checkpoint.** Unquoted variables undergo word splitting and globbing; quoted ones do not.

1. Word splitting turns the unquoted value into two arguments, `my` and `report.txt`. Quote it: `rm -- "$file"`.
2. The first sends both stdout and stderr to `out`. The second points stderr to the terminal (where stdout pointed at that moment), then stdout to `out`, because redirections apply left to right.
3. The `while` loop runs in a subshell as part of the pipeline, so its variable changes are lost. Use `while read ...; done < file` or `shopt -s lastpipe`.
4. Without it the pipeline's status is that of the last command (0); with it the status is that of the last command that failed (1).
5. The redirection is done by your unprivileged shell, not by `sudo`. Use `echo x | sudo tee /etc/file`.

## Text Processing: find, grep, sed, awk, sort, xargs and jq

**Checkpoint.** `sort | uniq -c | sort -rn | head` is the core counting pattern.

1. File names with spaces or newlines are split into wrong arguments. Use `find . -name "*.log" -print0 | xargs -0 rm` or `find . -name "*.log" -delete`.
2. `uniq` only collapses adjacent duplicate lines.
3. `awk '{ s += $10 } END { print s }' file`.
4. `jq -r '.items[] | select(.status == "failed") | .name' file.json`.
5. GNU accepts `sed -i 's/a/b/' file`; BSD requires a suffix argument, so use `sed -i '' 's/a/b/' file` (or `-i.bak` for both).

## Writing Robust Bash Scripts

**Checkpoint.** `trap ... EXIT` runs on normal exit, on errors with `-e`, and on most signals.

1. `-e` exits on a failing command, `-u` errors on unset variables, `-o pipefail` makes a pipeline fail if any part fails. `-e` does not apply inside conditions (`if cmd`, `cmd || x`) or in functions called from them.
2. It splits names containing spaces and breaks on special characters. Use `for f in *.txt; do ...; done` (with `nullglob` if no matches should mean no iterations).
3. `while IFS= read -r line; do ...; done < file`.
4. `tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT`.
5. When it needs data structures, JSON handling, error handling beyond exit codes, more than about 100 lines, or tests; or when it must run on Windows.

## System Administration: Users, Packages, systemd, Logs, Scheduling and SSH

**Checkpoint.** systemd provides restarts, logging and dependency ordering that hand-written daemons get wrong.

1. A different environment (minimal `PATH`, no shell profile), a different working directory, and `%` characters in the crontab needing escaping; also permissions of the cron user.
2. Passwords can be brute-forced; keys cannot practically be guessed. Also disable root login, use fail2ban or rate limits, restrict by firewall or VPN, and keep the system patched.
3. `ssh -J user@bastion -L 5432:db.internal:5432 user@app-server` (or simply `-L` through the bastion); then connect to `localhost:5432`.
4. `systemctl status` and `journalctl -u name -b` for errors; check ordering dependencies (`After=network-online.target`, `Wants=`) and whether required mounts or the network were ready.
5. TLS certificate validity checks, token expiry (JWT `exp`), log ordering and distributed systems using timestamps fail. Run NTP or chrony and monitor offset.

## Networking from the Command Line

**Checkpoint.** `time_starttransfer` minus `time_appconnect` approximates the server's processing time.

1. Resolve the name (`dig`), check the route and reachability (`ping`, `mtr`, though ICMP may be blocked), test the port (`nc -vz host 443`), check TLS (`openssl s_client`), then make the HTTP request verbosely (`curl -v`) and check firewalls and proxies.
2. Listening TCP sockets, numeric addresses, with the owning process. `ss -tlnp | grep :8080` (or `lsof -i :8080`).
3. Caching: the application or its runtime (for example the JVM's DNS cache), a local resolver cache, or `/etc/hosts`; also a different resolver used by the application.
4. `openssl s_client -connect host:443 -servername host -showcerts </dev/null | openssl x509 -noout -dates -subject -issuer`.
5. `sudo tcpdump -i any -w capture.pcap host 10.0.0.5 and tcp port 443`.

## Disks, Partitions, LVM, RAID and Backups on Linux

**Checkpoint.** Device, partition, (LVM), file system: each layer must be grown separately.

1. Device names can change between boots (order of detection); UUIDs identify the file system itself.
2. `du -xh --max-depth=1 / | sort -h`, `ncdu -x /`, and `find / -xdev -type f -size +1G`; also check deleted-but-open files with `lsof +L1`.
3. RAID copies every change immediately, including deletions, corruption and ransomware encryption; it protects only against disk failure.
4. Three copies, on two different media, one off-site (with one offline or immutable today). Untested backups often fail to restore (missing files, wrong permissions, unknown time).
5. Very many small files (cache or session files) have used up all inodes; delete them or recreate the file system with more inodes.

## Performance Analysis and Troubleshooting on Linux

**Checkpoint.** Saturation (queues, waits) points to the bottleneck more reliably than utilisation alone.

1. Many tasks are waiting in uninterruptible sleep, usually on disk or network file system I/O, not on CPU; check `iostat` and processes in state `D`.
2. The system is swapping pages in and out; memory is exhausted and performance will degrade badly (major page faults). Find the memory consumer and reduce usage or add memory.
3. `%util` measures the time with at least one request in progress; devices that handle many requests in parallel can be 100% "busy" with capacity left. Look at latency (`await`) and queue size.
4. `iotop`, `pidstat -d 1`, or eBPF tools such as `biotop` and `biosnoop`.
5. `strace` stops the process on every system call (ptrace), which can slow it by orders of magnitude; eBPF programs run in the kernel with low overhead and safety checks.
