# The Kernel, System Calls and How a Program Starts

## Where we are

Book 16 showed the hardware: cores, caches, memory and devices. Many programs share that hardware at once, and none of them may damage the others. The operating system kernel makes that possible. Book 00, Chapter 3 introduced processes and the OS in outline, and Books 05 and 08 used them (Node's event loop, Docker, Linux servers). This book explains how the kernel works, starting with its boundary: system calls.

How this book is built:

- Chapter 1: the kernel, system calls and how a program starts.
- Chapter 2: processes and threads.
- Chapter 3: CPU scheduling, synchronisation and deadlock.
- Chapter 4: virtual memory and memory allocation.
- Chapter 5: file systems, the page cache and durable writes.
- Chapter 6: I/O models (blocking, epoll, io_uring, event loops).
- Chapter 7: signals, IPC and graceful shutdown.
- Chapter 8: containers and VMs from the kernel up, and how Linux boots.

Ideas this chapter uses:

- **User mode and kernel mode**: CPU privilege levels; only kernel mode can access hardware directly (Book 16, Chapter 2).
- **The `syscall` instruction**: the instruction that switches from user to kernel mode (Book 16, Chapter 2).
- **File descriptor**: a small integer naming an open file, socket or pipe in a process.

## The problem

When you run `node server.js`, many things happen before your first line executes: a process is created, an executable is mapped into memory, shared libraries are loaded, a stack is built with your arguments and environment, and file descriptors 0, 1 and 2 are already open. When your server calls `listen(3000)`, it is the kernel that owns the port, the network card and the memory. When a container "has only 2 CPUs", the kernel enforces it.

Engineers who understand the operating system can debug problems that look like magic: "Too many open files", a process stuck in state `D`, a server that is slow only under memory pressure, a container killed with exit code 137, a CPU limit that makes latency spike every 100 ms.

## First principle: the kernel is the only program with full control of the hardware; everything else asks it through system calls

The CPU has at least two privilege levels (Book 16, Chapter 2):

- **Kernel mode** (ring 0 on x86, EL1 on ARM): can execute any instruction, access any memory, program devices, change page tables.
- **User mode** (ring 3, EL0): cannot touch devices or other processes' memory; privileged instructions fault.

The **kernel** runs in kernel mode and provides four things:

1. **Abstraction**: files instead of disk blocks, sockets instead of network card registers, processes instead of a raw CPU.
2. **Isolation**: each process gets its own address space; one crash does not take down others.
3. **Resource management**: CPU time, memory, I/O bandwidth are shared and limited.
4. **Security**: users, permissions, capabilities decide who may do what.

User programs request services through **system calls**. Everything else — your language runtime, libc, the shell — is ordinary user-mode code.

## Kernel architectures

| Design | Idea | Examples |
|---|---|---|
| **Monolithic** | File systems, drivers, network stack all in kernel space; fast calls between them | Linux, traditional BSD |
| **Microkernel** | Minimal kernel (scheduling, IPC, memory); drivers and file systems as user-space servers | seL4, QNX, MINIX 3 |
| **Hybrid** | Monolithic in practice with some microkernel structure | Windows NT, macOS XNU (Mach + BSD) |

Linux is monolithic but modular: **loadable kernel modules** (`lsmod`, `modprobe`) add drivers at run time, and **eBPF** lets verified programs run safely inside the kernel for tracing, networking and security (Chapter 8 and Book 18).

## System calls in detail

A system call is a controlled entry into the kernel:

```text
user code:  read(fd, buf, 4096)
   │  libc wrapper puts syscall number (0 for read on x86-64) in rax, args in rdi, rsi, rdx
   ▼
syscall instruction → CPU switches to kernel mode, jumps to the kernel's entry point
   │  kernel saves user registers, looks up sys_read in the syscall table
   ▼
sys_read: validates fd and buffer address, finds the file, copies data to user memory
   │
   ▼
sysret → back to user mode; return value in rax (bytes read, or -errno on failure)
   │  libc sets errno = EBADF etc. and returns -1 on failure
```

Linux x86-64 has about 360 system calls. The most important families:

| Area | System calls |
|---|---|
| Processes | `fork`/`clone`, `execve`, `exit_group`, `wait4`, `getpid`, `kill` |
| Files | `openat`, `read`, `write`, `pread64`, `close`, `lseek`, `fstat`, `fsync`, `rename`, `unlink`, `mmap` |
| Directories | `getdents64`, `mkdirat`, `chdir` |
| Memory | `mmap`, `munmap`, `brk`, `mprotect`, `madvise` |
| Networking | `socket`, `bind`, `listen`, `accept4`, `connect`, `sendto`, `recvfrom`, `setsockopt` |
| Waiting for I/O | `poll`, `epoll_create1`, `epoll_ctl`, `epoll_wait`, `io_uring_setup`, `io_uring_enter` |
| Synchronization | `futex` |
| Time | `clock_gettime`, `nanosleep` |
| Security/isolation | `setuid`, `capset`, `prctl`, `seccomp`, `unshare`, `setns`, `pivot_root` |

### Errors

System calls report failure through `errno` codes. Learning the common ones turns cryptic logs into diagnoses:

| errno | Meaning | Typical cause |
|---|---|---|
| `ENOENT` | No such file or directory | Wrong path, missing config, binary not in container |
| `EACCES` / `EPERM` | Permission denied / operation not permitted | File permissions; missing capability; seccomp/AppArmor |
| `EMFILE` | Too many open files (per process) | File descriptor leak, or `ulimit -n` too low |
| `ENFILE` | Too many open files (system-wide) | `fs.file-max` reached |
| `EAGAIN` / `EWOULDBLOCK` | Try again | Non-blocking I/O has no data; resource temporarily unavailable |
| `EINTR` | Interrupted by a signal | Must retry the call |
| `ENOSPC` | No space left on device | Disk full — or out of inodes (`df -i`) |
| `ENOMEM` | Cannot allocate memory | Address space or memory limit |
| `ECONNREFUSED` | Nothing listening on that port | Service down, wrong port/host |
| `ECONNRESET` | Peer reset the connection | Peer crashed, load balancer timeout, protocol error |
| `ETIMEDOUT` | Operation timed out | Network path problem, firewall dropping packets |
| `EADDRINUSE` | Address already in use | Another process on the port; `TIME_WAIT` without `SO_REUSEADDR` |
| `EPIPE` | Broken pipe | Writing to a closed pipe/socket |

`errno -l` (from `moreutils`) or `man 3 errno` lists them all.

### Watching system calls

`strace` shows every system call a process makes — the single most useful OS debugging tool:

```text
$ strace -f -e trace=openat,read,connect -s 80 curl -s https://example.com -o /dev/null
openat(AT_FDCWD, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3
openat(AT_FDCWD, "/lib/x86_64-linux-gnu/libcurl.so.4", O_RDONLY|O_CLOEXEC) = 3
...
openat(AT_FDCWD, "/etc/resolv.conf", O_RDONLY|O_CLOEXEC) = 6
connect(6, {sa_family=AF_INET, sin_port=htons(53), sin_addr=inet_addr("127.0.0.53")}, 16) = 0
connect(5, {sa_family=AF_INET, sin_port=htons(443), sin_addr=inet_addr("93.184.215.14")}, 16) = -1 EINPROGRESS
openat(AT_FDCWD, "/etc/ssl/certs/ca-certificates.crt", O_RDONLY) = 7
```

From this one trace you learn which libraries load, where DNS goes, which IP is used, and which CA bundle is read. Useful flags: `-f` (follow children/threads), `-p PID` (attach to a running process), `-T` (time spent in each call), `-c` (summary counts), `-e trace=network` / `file` / `process`.

`strace` slows the traced process considerably (it stops on every syscall). For production, use eBPF tools with low overhead: `perf trace`, `bpftrace`, and the BCC tools (`opensnoop`, `execsnoop`, `tcpconnect`) — Book 18.

### vDSO: system calls that are not

Some frequent calls (`clock_gettime`, `gettimeofday`, `getcpu`) are served by the **vDSO** — a small library the kernel maps into every process — without entering the kernel at all. Reading the time costs ~20 ns instead of ~100+ ns. (In some virtualized environments, when the clock source is not usable from user space, they fall back to real system calls and become much slower — a real cause of mysterious slowdowns in time-heavy code on certain VMs.)

## Interrupts and exceptions

The CPU also enters the kernel without a system call:

| Event | Example | Kernel response |
|---|---|---|
| **Hardware interrupt** | NIC received packets, disk finished I/O, timer tick | Run the device's interrupt handler; defer heavy work to softirqs/threads |
| **Exception / fault** | Page fault, divide by zero, invalid instruction | Handle (load the page) or send a signal (`SIGSEGV`, `SIGFPE`, `SIGILL`) |
| **Timer interrupt** | Every ~1–4 ms (or on demand with tickless kernels) | Let the scheduler preempt the current task |

You can see interrupt counts per CPU in `/proc/interrupts` and softirq work in `/proc/softirqs`; a single CPU handling all network interrupts at 100% is a classic bottleneck fixed by spreading queues (RSS, Book 16 Chapter 7) or tuning IRQ affinity.

!!! challenge "Checkpoint: trace a program"
    Run `strace -c ls` and `strace -f -e trace=openat,read,write,execve python3 -c "print(1)"` on Linux (or `dtruss` on macOS). You are ready to continue if you can name the system calls used to start the program, open files and write output, and explain which ones are made by the dynamic loader before `main` runs.

## Everything is a file (descriptor)

Unix represents most resources as **file descriptors** (FDs): small integers that index a per-process table of open "files". An FD can refer to a regular file, a directory, a pipe, a socket, a terminal, an `epoll` instance, an `eventfd`, a timer (`timerfd`), a signal stream (`signalfd`), or a process handle (`pidfd`).

```text
$ ls -l /proc/$(pgrep -f "node server.js")/fd
lrwx------ 1 app app 64 Dec 11 10:02 0 -> /dev/null
l-wx------ 1 app app 64 Dec 11 10:02 1 -> pipe:[812345]
l-wx------ 1 app app 64 Dec 11 10:02 2 -> pipe:[812345]
lrwx------ 1 app app 64 Dec 11 10:02 18 -> socket:[812400]
lrwx------ 1 app app 64 Dec 11 10:02 19 -> anon_inode:[eventpoll]
lr-x------ 1 app app 64 Dec 11 10:02 22 -> /var/app/data/catalog.json
```

The same `read`, `write`, `close` and `poll` work across all of them. This uniformity is why shell pipelines, redirection and tools like `socat` work.

**Three layers** are involved, and confusing them causes bugs:

```text
process A FD table          system-wide open file table          inode (the file itself)
  3 ──────────────────────► { offset: 1024, flags: O_RDONLY } ───► size, permissions, blocks
  4 ──────────┐
process B     └───────────► { offset: 0, flags: O_WRONLY|O_APPEND } ┘
  3 ───────────────────────┘   (shared after fork or dup)
```

- `dup2(fd, 1)` makes FD 1 point to the same open file — this is how a shell implements `> out.txt`.
- After `fork`, parent and child **share** open file entries, including the offset — two processes writing to the same inherited FD append in turn.
- Files opened without `O_CLOEXEC` leak into programs started with `exec` — a classic security and resource bug. Modern APIs and runtimes set close-on-exec by default.

### File descriptor limits

```text
$ ulimit -n              # soft limit for this shell
1024
$ cat /proc/sys/fs/file-max
9223372036854775807
$ cat /proc/$(pgrep nginx | head -1)/limits | grep 'open files'
Max open files            1024                 524288               files
```

A server with 10,000 concurrent connections needs at least 10,000 FDs. The default soft limit of 1,024 produces `EMFILE: too many open files` under load. Raise it in the systemd unit (`LimitNOFILE=1048576`), in Docker (`--ulimit nofile=...`) or Kubernetes (container runtime defaults), and also find leaks (`ls /proc/PID/fd | wc -l` growing over time).

## How a program starts

`./app arg1` in a shell:

1. The shell calls **`fork()`** (in practice `clone` or `vfork`/`posix_spawn`) to create a child process — a copy of itself (Chapter 2).
2. The child calls **`execve("./app", ["./app", "arg1"], envp)`**. The kernel:
   - Opens the file and reads its header. If it starts with `#!`, it runs the named interpreter instead (`#!/usr/bin/env python3`).
   - For an **ELF** binary, discards the old address space and maps the program's **segments**: code (read + execute), read-only data, data and BSS (read + write).
   - If the program is dynamically linked, maps the **dynamic loader** named in its `PT_INTERP` header (`/lib64/ld-linux-x86-64.so.2`) and starts there.
   - Builds the initial **stack**: `argc`, `argv` pointers, `envp` pointers, and the **auxiliary vector** (page size, entry point, random bytes for stack protector, vDSO address).
3. The **dynamic loader** finds shared libraries (`DT_NEEDED` entries) using `RPATH`/`RUNPATH`, `LD_LIBRARY_PATH`, `/etc/ld.so.cache`, maps them, performs relocations, and runs their initializers.
4. libc's startup code (`_start` → `__libc_start_main`) initializes the runtime and calls **`main(argc, argv, envp)`**.
5. When `main` returns, libc calls `exit` → flushes stdio buffers → **`exit_group`** system call. The kernel frees the address space and closes FDs, and the process becomes a **zombie** until the parent collects its exit status with `wait` (Chapter 2).

You can watch the whole sequence:

```text
$ strace -f ./hello 2>&1 | head
execve("./hello", ["./hello"], 0x7ffd... /* 23 vars */) = 0
brk(NULL)                               = 0x55d1c2a3c000
mmap(NULL, 8192, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0) = 0x7f2b...
openat(AT_FDCWD, "/etc/ld.so.cache", O_RDONLY|O_CLOEXEC) = 3
openat(AT_FDCWD, "/lib/x86_64-linux-gnu/libc.so.6", O_RDONLY|O_CLOEXEC) = 3
mmap(NULL, 2170256, PROT_READ, MAP_PRIVATE|MAP_DENYWRITE, 3, 0) = 0x7f2b...
...
write(1, "hello\n", 6)                  = 6
exit_group(0)                           = ?
```

Practical consequences:

- "`exec format error`" in a container: the binary was built for another architecture (arm64 image on amd64 host) or the shebang line has Windows line endings (`#!/bin/sh\r`).
- "`No such file or directory`" for a file that exists: often the **interpreter or dynamic loader** is missing — e.g., a glibc-linked binary copied into an Alpine (musl) image. Check with `ldd` and `file`.
- Static binaries (Go by default with `CGO_ENABLED=0`, Rust with musl) need no loader or libraries, which is why they run in `scratch`/distroless images.
- `LD_PRELOAD` can inject a library into any dynamically linked program — used by memory profilers (`jemalloc`, `heaptrack`) and also by malware.

## Exit codes

A process returns an 8-bit status (0–255) to its parent. Conventions you see in production:

| Exit code | Meaning |
|---|---|
| 0 | Success |
| 1 | General error |
| 2 | Misuse of shell builtins / bad arguments (many CLIs) |
| 126 | Command found but not executable (permissions) |
| 127 | Command not found |
| 128 + N | Killed by signal N |
| 130 | 128 + 2 = `SIGINT` (Ctrl+C) |
| 137 | 128 + 9 = `SIGKILL` — **often the OOM killer** or a forced container stop |
| 139 | 128 + 11 = `SIGSEGV` — segmentation fault |
| 143 | 128 + 15 = `SIGTERM` — normal termination request (e.g., Kubernetes stopping a pod) |

Kubernetes shows `OOMKilled` with exit code 137 when a container exceeds its memory limit (Chapter 4, Chapter 8).

## The `/proc` and `/sys` file systems

Linux exposes kernel state as files:

| Path | Contents |
|---|---|
| `/proc/PID/status` | State, memory (VmRSS), threads, capabilities, signal masks |
| `/proc/PID/maps`, `/proc/PID/smaps` | Memory mappings and per-mapping memory use |
| `/proc/PID/fd/`, `/proc/PID/fdinfo/` | Open file descriptors |
| `/proc/PID/cmdline`, `/proc/PID/environ` | Arguments and environment |
| `/proc/PID/stack`, `/proc/PID/wchan` | Kernel stack / what a blocked task waits on (root) |
| `/proc/PID/cgroup` | Which cgroups the process belongs to |
| `/proc/meminfo`, `/proc/stat`, `/proc/loadavg` | System memory, CPU counters, load average |
| `/proc/sys/...` | Tunable kernel parameters (`sysctl`) |
| `/sys/fs/cgroup/...` | cgroup limits and usage (Chapter 8) |
| `/sys/block/nvme0n1/queue/...` | Block device settings |

Every monitoring agent (node_exporter, Datadog, `top`, `ps`) reads these files. Knowing them lets you inspect a machine with nothing but `cat`.

## What comes next

The kernel runs many programs at once. Chapter 2 covers the units it manages: processes (an address space plus resources) and threads (streams of execution), their lifecycle and the cost of switching between them.

!!! summary "Chapter summary"
    - The kernel runs in privileged mode and provides abstraction, isolation, resource management and security; programs request services via system calls.
    - A system call switches to kernel mode, executes, and returns a value or an errno; knowing common errno values speeds up debugging.
    - `strace` (development) and eBPF tools (production) show what programs ask the kernel to do.
    - Interrupts and faults also enter the kernel; `/proc/interrupts` shows where interrupt load lands.
    - File descriptors unify files, sockets, pipes and more; FD tables, open-file entries and inodes are three layers. Raise `nofile` limits for servers and watch for leaks.
    - `execve` maps ELF segments, the dynamic loader resolves shared libraries, libc calls `main`, and `exit_group` ends the process; exit codes 137/139/143 mean SIGKILL/SIGSEGV/SIGTERM.
    - `/proc` and `/sys` expose kernel state as files.

!!! exercise "Exercises"
    1. Run `strace -c` on `ls`, `python3 -c "pass"` and `node -e ""`. Compare the number of system calls and explain the largest categories.
    2. Write a program that opens files in a loop without closing them. Observe the failure, the errno, and `/proc/PID/fd`. Then raise the limit with `ulimit -n` and repeat.
    3. Build a small C program dynamically and statically; compare `file`, `ldd` and `strace` output at startup.
    4. Copy a glibc-linked binary into an `alpine` container and run it. Explain the error and two ways to fix it.
    5. In a container, trigger an out-of-memory kill and confirm exit code 137 and the kernel log message in `dmesg` or `journalctl -k`.

!!! quiz "Quiz"
    1. Why is a system call much more expensive than a normal function call? Give a rough cost.
    2. What does `execve` replace, and what does it keep?
    3. A process exits with code 137. What happened?
    4. Where would you look to find the open files and memory maps of process 1234 on Linux?
    5. Why is everything (files, sockets, pipes) a file descriptor, and what does that enable?
