# Containers and Virtual Machines from the Kernel Up, and How Linux Boots

## Where we are

Chapters 1–7 covered the kernel's mechanisms. This chapter shows how containers are built from them (namespaces, cgroups, capabilities, seccomp, overlayfs), how virtual machines differ (hardware virtualisation, hypervisors, microVMs such as Firecracker), and how Linux boots from firmware to `systemd`. It explains what Docker (Book 08, Chapter 3) and Kubernetes (Book 32) actually do on a node.

Ideas this chapter uses:

- **Namespace**: a kernel feature limiting what a process can see (PIDs, mounts, network).
- **cgroup**: a kernel feature limiting and accounting what a process can use (CPU, memory, I/O).
- **Hypervisor**: software that runs virtual machines, each with its own kernel.

## The problem

"A container is a lightweight VM" is the most common explanation — and it is wrong in ways that matter. A container shares the host kernel; a kernel exploit escapes it. Container memory limits do not limit page cache the way you expect. Two containers can see each other's processes if configured carelessly. Firecracker microVMs, gVisor and Kata Containers exist precisely because containers are not VMs. This chapter builds a container from kernel features so you know exactly what it is.

## First principle: a container is an ordinary process with restricted views (namespaces), restricted resources (cgroups), restricted privileges (capabilities, seccomp, LSMs), and its own root file system

There is no "container" object in the Linux kernel. There are processes, and features that change what a process can see and do.

## Namespaces: what a process can see

| Namespace | Isolates | Example effect |
|---|---|---|
| **PID** | Process IDs | The container's first process is PID 1; it cannot see host processes |
| **Mount** (mnt) | Mount points | Its own root file system and mounts |
| **Network** (net) | Interfaces, IPs, routes, firewall rules, ports | Its own `eth0`, its own port 80 |
| **UTS** | Hostname and domain name | `hostname` inside differs from the host |
| **IPC** | System V IPC, POSIX message queues | Separate shared memory segments |
| **User** | UID/GID mappings | Root (UID 0) inside maps to an unprivileged UID outside |
| **Cgroup** | View of the cgroup hierarchy | Sees its own cgroup as the root |
| **Time** | Boot/monotonic clock offsets | Rarely used (checkpoint/restore) |

You can create namespaces from the shell:

```text
$ sudo unshare --pid --fork --mount-proc --uts --net bash
# hostname sandbox && hostname
sandbox
# ps aux
USER  PID %CPU %MEM    VSZ   RSS TTY  STAT START   TIME COMMAND
root    1  0.0  0.0  10172  4300 pts/3 S   10:12   0:00 bash
root    8  0.0  0.0  11500  3200 pts/3 R+  10:12   0:00 ps aux
# ip link
1: lo: <LOOPBACK> mtu 65536 qdisc noop state DOWN mode DEFAULT group default qlen 1000
```

In three flags: a process that thinks it is PID 1, has its own hostname, and has no network except a down loopback interface. `lsns` lists namespaces on a host; `nsenter -t PID -n` enters a container's network namespace to debug it with host tools (`ss`, `tcpdump`) — very useful when the image has no tools.

### Container networking

A typical bridge setup (Docker's default, similar for many Kubernetes CNI plugins):

```text
container netns                      host
  eth0 (172.17.0.2) ◄─── veth pair ───► vethXXXX ──► bridge docker0 (172.17.0.1) ──► host eth0
                                                        NAT (iptables/nftables MASQUERADE) for outbound
                                                        DNAT for published ports (-p 8080:80)
```

A **veth pair** is a virtual cable with one end in each namespace. Kubernetes CNI plugins (Calico, Cilium, AWS VPC CNI) give each pod a routable IP and implement Services with iptables, IPVS or eBPF (Book 19 and Book 32).

## cgroups: what a process can use

**Control groups** (cgroup v2, the unified hierarchy at `/sys/fs/cgroup`) account and limit resources for a group of processes:

| Controller | Key files | Effect |
|---|---|---|
| cpu | `cpu.max` ("quota period", e.g., `200000 100000` = 2 CPUs), `cpu.weight` | Bandwidth limits (throttling, Chapter 3) and proportional shares |
| cpuset | `cpuset.cpus`, `cpuset.mems` | Pin to CPUs and NUMA nodes |
| memory | `memory.max` (hard limit → OOM kill), `memory.high` (throttle/reclaim), `memory.min/low` (protection), `memory.current`, `memory.stat`, `memory.events` | Memory limits and accounting, including page cache |
| io | `io.max` (per-device bytes/IOPS), `io.weight` | Disk bandwidth limits |
| pids | `pids.max` | Limit number of tasks (prevents fork bombs) |

```text
$ cat /sys/fs/cgroup/kubepods.slice/.../memory.max
1073741824
$ cat /sys/fs/cgroup/kubepods.slice/.../memory.events
low 0
high 0
max 18
oom 2
oom_kill 2
```

`oom_kill 2` — two processes in this container were OOM-killed. Kubernetes resource **requests** become `cpu.weight` (and scheduling decisions); **limits** become `cpu.max` and `memory.max`. systemd also places every service in its own cgroup (`systemd-cgls`, `systemd-cgtop`), so you can apply limits to ordinary services with `MemoryMax=`, `CPUQuota=` in unit files.

## Privileges: capabilities, seccomp and LSMs

**Capabilities** split root's power into ~40 pieces: `CAP_NET_BIND_SERVICE` (bind ports < 1024), `CAP_NET_ADMIN` (configure networking), `CAP_SYS_ADMIN` (a huge catch-all — mounting, many admin operations), `CAP_SYS_PTRACE`, `CAP_CHOWN`, and others. Docker drops most by default; Kubernetes `securityContext.capabilities.drop: ["ALL"]` is the hardened setting.

**seccomp** filters which system calls a process may make (a BPF program evaluates each syscall). Docker's default profile blocks around 40–50 rarely needed, dangerous syscalls (e.g., `kexec_load`, `mount` without privileges, `keyctl`). Kubernetes uses `seccompProfile: RuntimeDefault`.

**Linux Security Modules** (SELinux, AppArmor) apply mandatory access control rules: even root inside a container cannot read host files outside its label/profile.

**User namespaces** map container root to an unprivileged host UID, so a container breakout lands as a nobody user. Rootless Docker and Podman use them; Kubernetes supports user namespaces for pods (`hostUsers: false`).

`--privileged` disables almost all of the above — a privileged container is effectively root on the host.

!!! challenge "Checkpoint: build a container by hand"
    On Linux, run `sudo unshare --pid --fork --mount-proc --net --uts bash`, then run `ps aux`, `hostname x` and `ip link`. You are ready to continue if you see only your own processes, the hostname change does not affect the host, and only a loopback interface exists.

## The root file system: images and overlayfs

A container image is a stack of **read-only layers** (tar archives) plus metadata (entrypoint, env, user). At run time, **overlayfs** combines them:

```text
upperdir  (container's writable layer)      ← writes go here (copy-up of modified files)
lowerdir  layer 3: COPY app/ /app            ┐
          layer 2: RUN npm ci                ├ read-only, shared by all containers using the image
          layer 1: debian:bookworm-slim      ┘
merged    the view the container sees as /
```

Consequences:

- Containers from the same image share lower layers on disk and in the page cache.
- Modifying a large file from a lower layer copies the whole file up first.
- Writes to the container layer are lost when the container is removed; use **volumes** (bind mounts) for data.
- Writing heavily to the overlay layer is slower than to a volume; databases always use volumes.
- Image layer order matters for build caching (Book 08, Chapter 3).

Finally the runtime calls `pivot_root` to make the merged directory the process's `/`.

## Putting it together: what `docker run` does

```text
docker CLI → dockerd → containerd → runc (OCI runtime)
runc:
  1. clone() with new PID, mount, UTS, IPC, net (and maybe user/cgroup) namespaces
  2. create a cgroup, write limits, move the process into it
  3. set up mounts: overlayfs root, /proc, /sys, /dev, volumes; pivot_root
  4. configure network (veth into the netns, IP, routes) — done by the runtime/CNI
  5. drop capabilities, apply seccomp and AppArmor/SELinux, set no_new_privs
  6. set user, environment, working directory
  7. execve(entrypoint)
```

The result is **one ordinary host process** (`ps aux` on the host shows it) with a restricted view. Kubernetes does the same through the CRI (containerd or CRI-O) and runc or crun.

## Virtual machines

A **virtual machine** runs a complete guest kernel on virtual hardware provided by a **hypervisor**.

| Type | Example |
|---|---|
| Type 1 (bare metal) | KVM (Linux kernel module), Xen, VMware ESXi, Hyper-V |
| Type 2 (hosted) | VirtualBox, VMware Workstation, Parallels |

Modern virtualization relies on hardware support:

- **CPU virtualization** (Intel VT-x, AMD-V, ARM EL2): guest kernel code runs directly on the CPU in a special mode; sensitive operations trap to the hypervisor.
- **Memory virtualization** (EPT/NPT): a second level of page tables maps guest-physical to host-physical addresses. TLB misses cost more (two-dimensional page walks), which is why huge pages help VMs.
- **I/O virtualization**: emulated devices (slow), **paravirtualized** devices (virtio — guest drivers cooperate with the host), or **SR-IOV/passthrough** (the guest drives a slice of real hardware directly).

AWS's **Nitro** system moves networking, storage and management onto dedicated cards, so nearly all host CPU goes to guests; EC2 instances run on a minimal KVM-based hypervisor.

### Containers versus VMs versus the middle ground

| | Containers | Sandboxed containers | MicroVMs | Full VMs |
|---|---|---|---|---|
| Kernel | Shared host kernel | User-space kernel intercepts syscalls (gVisor) | Own minimal kernel | Own full kernel |
| Isolation | Namespaces/cgroups/seccomp | Stronger | Hardware virtualization | Hardware virtualization |
| Startup | ~100 ms | ~100s of ms | ~125 ms (Firecracker) | Seconds to minutes |
| Overhead | Very low | Syscall-heavy workloads slower | Low | Higher |
| Examples | Docker, Kubernetes pods | gVisor (Cloud Run gen1, GKE Sandbox) | Firecracker (AWS Lambda, Fargate), Kata Containers, Cloud Hypervisor | EC2, Compute Engine |

Multi-tenant platforms running untrusted code (serverless functions, CI runners, code-execution sandboxes for AI agents — Book 11) use microVMs or gVisor because a shared kernel is too large an attack surface.

## eBPF: programmable kernel

**eBPF** lets you load small programs into the kernel that run on events (system calls, function entry/exit, network packets, tracepoints, scheduler events). A **verifier** checks each program is safe (bounded loops, valid memory access) before it runs; a JIT compiles it to native code.

Uses you will meet:

| Area | Tools |
|---|---|
| Observability and tracing | `bpftrace`, BCC tools (`execsnoop`, `opensnoop`, `biolatency`, `tcpretrans`), Pixie, Parca, continuous profilers |
| Networking | Cilium (Kubernetes networking and load balancing), XDP for DDoS filtering (Cloudflare), Katran (Meta's L4 load balancer) |
| Security | Falco, Tetragon (runtime detection and enforcement), seccomp itself |
| Scheduling | `sched_ext` schedulers (Chapter 3) |

```text
$ sudo bpftrace -e 'tracepoint:syscalls:sys_enter_openat { printf("%s %s\n", comm, str(args->filename)); }'
Attaching 1 probe...
node /app/config/default.json
node /etc/ssl/certs/ca-certificates.crt
postgres pg_stat_tmp/global.tmp
```

One line shows every file opened on the machine, by process, with negligible overhead. Book 18 has a full section on these tools.

## How Linux boots

Knowing the boot sequence helps when a server or VM does not come back after a reboot:

1. **Firmware** (UEFI, or legacy BIOS) initializes hardware and finds a boot loader on the EFI system partition.
2. **Boot loader** (GRUB, systemd-boot) loads the **kernel image** (`vmlinuz`) and an **initramfs** (a small temporary root file system with drivers), passing the kernel command line (`root=UUID=... ro quiet`).
3. **Kernel** initializes CPUs, memory, and built-in drivers, unpacks the initramfs and runs its `/init`.
4. **initramfs** loads drivers needed to reach the real root (storage, RAID, LVM, encryption — this is where a disk encryption password is asked), mounts it, and switches root.
5. **systemd** (PID 1) reads unit files and starts services in dependency order, in parallel, reaching a **target** (`multi-user.target`, `graphical.target`).

Inspect it: `systemd-analyze` (total boot time), `systemd-analyze blame` (slowest units), `systemd-analyze critical-chain`, `journalctl -b` (logs of this boot), `journalctl -b -1` (previous boot), `dmesg` (kernel messages). Cloud VMs add **cloud-init**, which configures users, SSH keys and networking from instance metadata on first boot; its logs are in `/var/log/cloud-init.log`.

Common boot failures: a wrong `/etc/fstab` entry (add `nofail` for non-critical disks), a full root file system, a kernel without drivers for new virtual hardware after an instance-type change, or SELinux relabeling. Cloud consoles provide a serial console for exactly these cases.

## What comes next

Book 17 is complete: you know how the kernel shares CPUs, memory, storage and I/O among programs, and how containers are built. Book 18 puts it into daily practice: the Linux command line, shell scripting and the tools for inspecting and administering systems.

!!! summary "Chapter summary"
    - A container is a normal process with namespaces (view), cgroups (resources), capabilities/seccomp/LSMs (privileges) and an overlayfs root; runc assembles these from an OCI image.
    - Namespaces isolate PIDs, mounts, network, hostname, IPC, users, cgroups; `nsenter` lets you debug inside them.
    - cgroup v2 controllers enforce CPU, memory, I/O and PID limits; Kubernetes requests/limits map onto them.
    - Drop capabilities, keep seccomp and LSM profiles, and use user namespaces; `--privileged` removes isolation.
    - VMs run their own kernels using hardware virtualization (VT-x/AMD-V, EPT/NPT, virtio, SR-IOV); microVMs and gVisor sit between containers and VMs for untrusted code.
    - eBPF safely runs verified programs in the kernel for tracing, networking, security and scheduling.
    - Boot: firmware → boot loader → kernel → initramfs → systemd → targets; `systemd-analyze` and `journalctl -b` diagnose it.

!!! summary "Book 17 summary"
    You can now explain the kernel's role and system calls, processes and threads and their states, CPU scheduling and container throttling, synchronization primitives and deadlock, virtual memory, page faults, allocators and the OOM killer, file systems, the page cache and durable writes, I/O models from blocking to epoll and io_uring, signals, graceful shutdown and IPC, and how containers, VMs and eBPF are built from kernel features. Next: **Book 18 — Linux and the Command Line**, the practical toolkit for operating everything in this book.

!!! exercise "Exercises"
    1. Build a minimal "container" by hand: download an Alpine root file system, then use `unshare` (PID, mount, UTS, net), `chroot` or `pivot_root`, mount `/proc`, and run a shell. List what is still shared with the host.
    2. Create a cgroup manually under `/sys/fs/cgroup`, set `memory.max` to 100 MB, move a shell into it, and run a memory hog. Read `memory.events`.
    3. Run a container with `--cap-drop=ALL` and try to bind port 80 as root inside it; then add only `NET_BIND_SERVICE`.
    4. Use `nsenter` to run `ss -tanp` and `tcpdump` inside a running container's network namespace from the host.
    5. Run `systemd-analyze blame` and `critical-chain` on a Linux machine and identify what delays boot.

!!! quiz "Quiz"
    1. Why is a container escape more serious than a VM escape in the same multi-tenant setting, typically?
    2. A container's memory limit is 512 MB but `free` inside it shows the host's 64 GB. Why, and where is the correct number?
    3. What does overlayfs do when a container modifies a file from the image?
    4. Why do serverless platforms often use microVMs (such as Firecracker) rather than plain containers?
    5. List the main stages of a Linux boot.
