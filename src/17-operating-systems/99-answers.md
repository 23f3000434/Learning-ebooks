# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## The Kernel, System Calls and How a Program Starts

**Checkpoint.** The loader opens and maps shared libraries (`libc.so`) before the program's own code starts.

1. It switches privilege level, saves and restores state, and may flush or protect CPU structures (security mitigations); about 100 ns to a few µs versus about 1 ns for a function call.
2. It replaces the process's program (code, data, stack, heap) with a new one, keeping the PID, open file descriptors (unless close-on-exec), and the current directory.
3. 137 = 128 + 9: the process was killed by signal 9 (SIGKILL), often by the OOM killer or a container runtime.
4. `/proc/1234/fd` and `/proc/1234/maps` (also `status`, `limits`, `cmdline`).
5. One uniform interface (`read`, `write`, `close`, `poll`) works for all I/O, so tools such as shell redirection, pipes and event loops work with any kind of resource.

## Processes and Threads

**Checkpoint.** A zombie keeps its exit status until the parent calls `wait`; if the parent exits, `init` adopts and reaps it.

1. Copy-on-write: both share the physical pages read-only, and a page is copied only when one of them writes to it.
2. A zombie has exited but its parent has not collected its status; an orphan is still running but its parent has exited (it is adopted by init or a subreaper).
3. Threads share the address space, so the page tables (and TLB contents) need not change.
4. A stack per thread (reserved virtual memory, often 8 MB, with committed pages for what is used), kernel task structures, and scheduler overhead when many wake at once.
5. PID 1 must reap orphaned zombies and forward signals; many applications do neither, so zombies accumulate and SIGTERM is ignored without a proper init.

## CPU Scheduling, Synchronization and Deadlock

**Checkpoint.** A consistent global lock order breaks the circular wait.

1. CFS bandwidth control allows 50 ms of CPU per 100 ms period; once the quota is used, the process is throttled until the next period, so a request can be paused repeatedly, especially with multiple threads using the quota in parallel.
2. Spurious wake-ups can occur, and another thread may change the condition between the signal and the wake-up; the condition must be rechecked.
3. Mutual exclusion, hold and wait, no preemption, circular wait. Lock ordering breaks circular wait.
4. A high-priority thread waits for a lock held by a low-priority thread, which is preempted by medium-priority threads. Priority inheritance temporarily raises the lock holder's priority.
5. When critical sections are very short and threads run on different cores, so spinning briefly costs less than sleeping and waking.

## Virtual Memory, Paging and Memory Allocation

**Checkpoint.** `malloc` reserves virtual address space; physical pages are assigned on the first write, through page faults.

1. No: VSZ counts all reserved virtual address space; RSS (400 MB) is what is resident in physical memory (including shared pages).
2. The library's code pages are mapped from the same file into each process and shared in physical memory; PSS divides shared pages among the processes using them.
3. Minor: the page is in memory (page cache or zero page) and only needs mapping. Major: the data must be read from disk, which is far slower.
4. The JVM uses memory beyond the heap: metaspace, thread stacks, code cache, direct buffers and GC structures. Set the heap below the limit (for example `-XX:MaxRAMPercentage=75`).
5. Allocators keep freed memory for reuse and may not return it to the OS, especially if fragmented; only whole free pages or large regions can be returned.

## File Systems, the Page Cache and Durable Writes

**Checkpoint.** Without the directory fsync, the rename itself may be lost after a crash, leaving the old file or no file.

1. Deleting removes the name; the inode and its blocks are freed only when the last open file descriptor closes. Restart or signal the process to reopen its log.
2. A hard link is another name for the same inode (same file); a symlink is a separate file containing a path, which can point across file systems or to nothing.
3. Space is used by deleted files still open by processes (not visible to `du`), or by files hidden under a mount point.
4. The read came from the page cache; the data had not been written to disk (no fsync), and the file's metadata may have been committed by the journal before the data.
5. They manage their own buffer pool with knowledge of access patterns and avoid caching data twice (in their pool and in the page cache).

## I/O Models: Blocking, Non-Blocking, epoll, io_uring and the Event Loop

**Checkpoint.** epoll returns only the ready file descriptors, so each wake-up handles just the clients with data.

1. `select` passes and scans the whole set of descriptors on every call (O(n)) and has a size limit; `epoll` registers interest once and returns only ready descriptors.
2. Regular files are always "ready" to epoll (disk reads block anyway), so asynchronous file I/O traditionally needs threads (or io_uring); sockets support readiness notification.
3. Copying file data from the kernel to user space and back to the socket; the kernel sends page-cache data directly.
4. Go uses goroutines (cheap user-space threads) with blocking-style code, multiplexed by its runtime on epoll across all cores; Node uses one event-loop thread with callbacks and promises.
5. Look at thread states and off-CPU time (off-CPU flame graphs, `iowait`, slow syscalls with `strace -T`), connection pool waits, and dependency latency in traces.

## Signals, Inter-Process Communication and Graceful Shutdown

**Checkpoint.** In Kubernetes, also fail readiness on SIGTERM so the load balancer stops sending new traffic.

1. SIGKILL must always be able to stop a process, so the kernel handles it directly. Kubernetes sends SIGTERM, waits the grace period (30 s by default), then SIGKILL.
2. The shell is PID 1 and does not forward signals to its child. Use `exec` to replace the shell with the app, or use an init such as `tini`.
3. Handlers can interrupt code holding internal locks (such as malloc's), causing deadlocks or corruption; only async-signal-safe functions may be called. Set a flag or write to a pipe instead.
4. For large volumes of data with low latency, since no copying through the kernel is needed; it requires your own synchronisation (locks, atomics, ring buffers).
5. The pipe has a fixed buffer (64 KB by default on Linux); when it is full, the producer's `write` blocks (backpressure).

## Containers and Virtual Machines from the Kernel Up, and How Linux Boots

**Checkpoint.** Each namespace gives a separate view while the process still runs on the host kernel.

1. Containers share the host kernel, so one kernel bug can expose all containers on the host; VMs each run their own kernel behind a smaller hypervisor interface. (Escaping either is serious; containers have a larger attack surface.)
2. `free` reads `/proc/meminfo`, which is not namespaced; the limit is in the cgroup (`/sys/fs/cgroup/memory.max`, and usage in `memory.current`).
3. Copy-up: the file is copied from the read-only lower layer to the container's writable upper layer, then modified there.
4. They need strong isolation between untrusted customers with fast start times; microVMs give a separate kernel per workload while starting in about 125 ms.
5. Firmware (UEFI) → bootloader (GRUB or systemd-boot) → kernel with initramfs → mount the real root file system → init (`systemd`, PID 1) → services and targets.
