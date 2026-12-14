# File Systems, the Page Cache and Durable Writes

## Where we are

Chapter 4 covered memory. This chapter covers file systems: how names map to inodes and inodes to blocks, how journaling and copy-on-write keep the file system consistent after a crash, the page cache that keeps file data in memory, how to make writes durable correctly with `fsync`, permissions, the VFS layer and mounts. It builds on storage hardware (Book 16, Chapter 7) and is the foundation for database storage engines (Book 21).

Ideas this chapter uses:

- **Inode**: the structure holding a file's metadata and the locations of its data blocks.
- **Page cache**: file data cached in memory by the kernel (Chapter 4).
- **fsync**: the system call that forces a file's data to stable storage (Book 16, Chapter 7).

## The problem

"No space left on device" on a disk that `df` says is 40% full. A config file that is empty after a power cut. Deleting a 50 GB log file frees nothing. A build is ten times slower on a network file system. A rename that "should be atomic" corrupts data on one file system and not another. These follow from how file systems store data and metadata and how the kernel caches them.

## First principle: a file system maps names to inodes, and inodes to blocks — and the kernel caches all of it in memory

A disk is an array of blocks. A file system adds structure:

- **Inodes**: one per file or directory, holding metadata — type, permissions, owner, size, timestamps, link count, and pointers to the data blocks. An inode has **no name**.
- **Directories**: special files that map **names to inode numbers**.
- **Data blocks**: the file contents (usually 4 KB blocks).
- **Allocation structures**: bitmaps or trees tracking free blocks and inodes.
- **Superblock**: global information (size, block size, state).

```text
$ stat /etc/hostname
  File: /etc/hostname
  Size: 7          Blocks: 8          IO Block: 4096   regular file
Device: 259,2      Inode: 1310724     Links: 1
Access: (0644/-rw-r--r--)  Uid: (    0/    root)   Gid: (    0/    root)
Modify: 2026-11-02 09:14:07.123456789 +0000
Change: 2026-11-02 09:14:07.123456789 +0000
 Birth: 2026-11-02 09:14:07.123456789 +0000
```

### Consequences of the inode design

**Hard links** are additional directory entries pointing to the same inode (`ln a b`). The file is deleted only when the link count reaches 0 **and** no process has it open.

**Deleting an open file does not free space.** A process writing to `app.log` keeps the inode alive after `rm app.log`. The disk stays full; `ls` cannot see the file:

```text
$ sudo lsof +L1                         # open files with link count 0
COMMAND   PID USER   FD   TYPE DEVICE    SIZE/OFF NLINK    NODE NAME
java     4211  app   12w   REG  259,2 53687091200     0 1572901 /var/log/app/app.log (deleted)
```

Fix: restart or signal the process to reopen its log (log rotation uses `copytruncate` or a reopen signal for this reason), or truncate through `/proc/4211/fd/12` (`: > /proc/4211/fd/12`).

**Running out of inodes**: every file needs an inode; ext4 allocates a fixed number at format time. Millions of tiny files (cache directories, mail spools, `node_modules` everywhere) can exhaust inodes while blocks remain free:

```text
$ df -h /data         →  Use% 41%
$ df -i /data         →  IUse% 100%      ← "No space left on device"
```

**Rename is atomic** within one file system: `rename("config.tmp", "config")` replaces the directory entry in one step. This is the basis of safe file updates (below). Across file systems (`mv` between mounts) it becomes copy + delete and is not atomic.

## How file data is located

Older Unix file systems used direct and indirect block pointers. Modern ones use **extents** — (start block, length) ranges — so a contiguous 1 GB file needs a handful of entries instead of 262,144 pointers. `filefrag -v file` shows a file's extents; many extents means fragmentation.

Directories with millions of entries are indexed (ext4 HTree, XFS B+trees), so lookups stay fast, but listing them (`ls`) is still slow and some tools are not designed for it. Spread files across subdirectories (e.g., `ab/cd/abcd1234.jpg`) — the layout Git uses for objects.

## Crash consistency: journaling and copy-on-write

Creating a file updates several structures (inode bitmap, inode, directory, block bitmap, data). A crash between updates leaves the file system inconsistent. Two solutions dominate:

**Journaling** (ext4, XFS, NTFS): write the intended metadata changes to a **journal** (a log) first, then apply them. After a crash, replay complete journal transactions and discard incomplete ones — recovery takes seconds instead of a full `fsck` scan.

ext4 journaling modes:

| Mode | What is journaled | Guarantee |
|---|---|---|
| `data=ordered` (default) | Metadata only, but data blocks are written **before** the metadata that points to them commits | No garbage in files after a crash; recent data may be lost |
| `data=writeback` | Metadata only, no ordering | Files may contain stale/garbage blocks after a crash |
| `data=journal` | Data and metadata | Strongest, slowest (everything written twice) |

**Copy-on-write file systems** (ZFS, Btrfs, APFS): never overwrite data in place; write new blocks and atomically switch the root pointer. Benefits: cheap **snapshots** and clones, checksums on every block (detecting silent corruption — "bit rot"), built-in RAID and compression (ZFS). Costs: fragmentation for random-overwrite workloads (databases), more complex tuning.

| File system | Strengths | Typical use |
|---|---|---|
| ext4 | Mature, fast, predictable | Default on many Linux distributions |
| XFS | Scales to large files and parallel I/O | RHEL default, databases, big storage |
| Btrfs | Snapshots, checksums, subvolumes | Fedora/openSUSE defaults, container hosts |
| ZFS | Integrity, snapshots, compression, RAID-Z | Storage servers, NAS, backup targets |
| tmpfs | RAM-backed | `/tmp`, `/dev/shm`, `/run` |
| overlayfs | Union of layers | Container images (Chapter 8) |
| NFS, SMB, CephFS, Lustre, EFS | Network file systems | Shared storage — with weaker semantics |

## The page cache

All regular file I/O goes through the **page cache** — file pages kept in RAM:

- **Reads**: if the page is cached, `read()` copies from RAM (microseconds); otherwise the kernel reads it from disk (and usually **reads ahead** extra pages, detecting sequential access).
- **Writes**: `write()` copies data into the page cache, marks pages **dirty**, and returns. Background **writeback** threads flush dirty pages later — by default when they are older than 30 seconds (`vm.dirty_expire_centisecs = 3000`) or when dirty memory exceeds thresholds (`vm.dirty_background_ratio`, `vm.dirty_ratio`).

Consequences:

- The second run of anything is faster (`grep` across a repository, a database after warm-up).
- A burst of writes can fill dirty memory; when `dirty_ratio` is reached, **writing processes are throttled** — sudden write latency spikes. Servers with lots of RAM sometimes lower these thresholds (or use byte-based `vm.dirty_background_bytes`) so writeback starts earlier and smoother.
- `free`'s "buff/cache" is this cache. It is reclaimable.
- Tools: `vmtouch` (what part of a file is cached), `fincore` (util-linux), `cachestat` (BCC).

### Bypassing the cache: O_DIRECT

Databases with their own buffer pools (InnoDB with `innodb_flush_method=O_DIRECT`, Oracle, ScyllaDB) open files with **`O_DIRECT`** to avoid caching the same data twice. Requirements: aligned buffers and sizes (typically 512 B or 4 KB). PostgreSQL deliberately relies on the page cache (its `shared_buffers` is typically 25% of RAM, the rest serves as OS cache), with direct I/O support under development.

### Zero-copy

Sending a file over a socket normally copies disk → page cache → user buffer → socket buffer. **`sendfile()`** and **`splice()`** move data from the page cache to the socket without passing through user space. Nginx (`sendfile on`), Kafka (consumers reading log segments), and static file servers use it; with kTLS (kernel TLS) it works even for HTTPS.

## Durable writes, correctly

Chapter 7 of Book 16 covered `fsync` cost. Here is the correct pattern to update a file so that after a crash you have either the old or the new content, never a mix or an empty file:

```c
/* atomically replace "config.json" */
int fd = open("config.json.tmp", O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
write_all(fd, data, len);           /* loop until all bytes written; handle EINTR/short writes */
fsync(fd);                          /* 1. new data is on disk */
close(fd);
rename("config.json.tmp", "config.json");   /* 2. atomic switch of the name */
int dir = open(".", O_RDONLY | O_DIRECTORY);
fsync(dir);                         /* 3. the rename itself is on disk */
close(dir);
```

Skipping step 1 is the bug behind the famous 2009 "ext4 zero-length files" reports: applications wrote a new file and renamed it without `fsync`; with delayed allocation, after a crash the rename was persisted but the data was not, leaving empty files. (ext4 added a heuristic to flush data on rename-over-existing, but correct programs should not rely on it.)

Language equivalents: Python `os.fsync(f.fileno())` + `os.replace()`; Java `FileChannel.force(true)` + `Files.move(..., ATOMIC_MOVE)`; Go `f.Sync()` + `os.Rename()`. Libraries such as `atomicwrites` exist for this.

Other durability facts:

- **`write()` can write fewer bytes than requested** (especially on pipes and sockets, also on signals). Always loop.
- **`close()` does not imply `fsync`.**
- **Append-only logs** need `fsync` too (or `O_DSYNC`), and readers must handle a torn last record (length prefix + checksum per record) — exactly what database WALs do (Book 21).
- **Network file systems** may not honour these semantics fully; avoid running databases on NFS unless the database explicitly supports it.

!!! challenge "Checkpoint: atomic file replace"
    Write a function that safely replaces a configuration file: write to a temporary file in the same directory, `fsync` it, `rename` it over the original, then `fsync` the directory. You are ready to continue if you can explain what could go wrong if any step is skipped, especially the directory fsync.

## Permissions and ownership

```text
-rwxr-x---  1 app  deploy  18432 Dec 11 10:00 run.sh
 │└┬┘└┬┘└┬┘
 │ │  │  └── others: no access
 │ │  └───── group (deploy): read, execute
 │ └──────── owner (app): read, write, execute
 └────────── type: - file, d directory, l symlink, c/b device, s socket, p pipe
```

| Bit | On files | On directories |
|---|---|---|
| r (4) | Read contents | List names |
| w (2) | Modify contents | Create, delete, rename entries (regardless of file permissions!) |
| x (1) | Execute | Enter/traverse (`cd`, access files inside by name) |
| setuid (4000) | Run as the file's owner (`passwd`) | — |
| setgid (2000) | Run as the file's group | New files inherit the directory's group |
| sticky (1000) | — | Only owners can delete their files (`/tmp`) |

The **umask** removes permissions from newly created files (`umask 022` → files 644, directories 755). Beyond basic bits: POSIX **ACLs** (`getfacl`/`setfacl`), **capabilities** on files (`setcap cap_net_bind_service=+ep ./server` lets a non-root binary bind port 80), and mandatory access control (SELinux, AppArmor) — covered further in Book 18.

## The virtual file system (VFS)

Linux supports dozens of file systems behind one interface. The **VFS** layer defines common objects (superblock, inode, dentry, file) and operations; each file system implements them. The **dentry cache** caches path lookups, which is why repeated `stat` calls on the same paths are fast, and why tools that walk millions of paths (backup agents, `find`, language servers) can consume large amounts of kernel memory (visible as `SReclaimable` in `/proc/meminfo`).

Special file systems use the VFS interface to expose kernel data: `/proc`, `/sys`, `cgroup2`, `debugfs`, `tracefs`, `bpf`, and **FUSE** (file systems implemented in user space: `sshfs`, `s3fs`, `rclone mount`, many cloud storage drivers).

## Mounts

```text
$ findmnt -D
SOURCE         FSTYPE    SIZE   USED  AVAIL USE% TARGET
/dev/nvme0n1p2 ext4      468G 188.2G 256.0G  40% /
tmpfs          tmpfs      16G   4.1M    16G   0% /dev/shm
/dev/nvme1n1   xfs       3.5T   1.2T   2.3T  34% /data
overlay        overlay   468G 188.2G 256.0G  40% /var/lib/docker/overlay2/.../merged
```

Useful mount options: `noatime` (do not update access times on every read — reduces writes; `relatime` is the default compromise), `nodev,nosuid,noexec` for untrusted mounts, `ro` for read-only. **Bind mounts** (`mount --bind /src /dst`) make a directory visible at another path — the mechanism behind Docker volumes and Kubernetes `hostPath`/`emptyDir` mounts. **Mount namespaces** give containers their own mount trees (Chapter 8).

## What comes next

Files and sockets are read and written through I/O system calls, and how a program waits for I/O decides how many connections one server can handle. Chapter 6 covers I/O models from blocking to epoll and io_uring.

!!! summary "Chapter summary"
    - Directories map names to inodes; inodes hold metadata and point to data (extents). Hard links share inodes; deleted-but-open files keep space (`lsof +L1`); inode exhaustion causes ENOSPC with free blocks (`df -i`).
    - Journaling (ext4, XFS) and copy-on-write (ZFS, Btrfs) keep file systems consistent after crashes; CoW adds snapshots and checksums.
    - The page cache serves reads from RAM and buffers writes; dirty thresholds can throttle writers; `O_DIRECT` bypasses it; `sendfile` avoids copies.
    - Durable atomic replacement = write temp, `fsync` file, `rename`, `fsync` directory. Always loop on short writes; `close` is not `fsync`.
    - Permissions: rwx semantics differ for directories; umask, setuid/setgid/sticky, ACLs, file capabilities.
    - The VFS unifies real, virtual and FUSE file systems; mounts and bind mounts compose them.

!!! exercise "Exercises"
    1. Open a file in one terminal (`tail -f big.log`), delete it in another, and show with `df` and `lsof +L1` that space is not freed. Free it without killing `tail`.
    2. Create a small ext4 image (`mkfs.ext4 -N 1000 img`), mount it with a loop device, and exhaust its inodes with tiny files.
    3. Write a program that updates a file with and without the correct `fsync`/`rename` sequence; simulate crashes with `kill -9` at random points (or a VM reset) and check the file afterwards.
    4. Measure `cat bigfile > /dev/null` cold and warm; use `vmtouch` or `fincore` to show the cache state.
    5. Use `strace` on `nginx` serving a large static file with `sendfile on` and `off`; compare the system calls.

!!! quiz "Quiz"
    1. Why does deleting a 10 GB log file not free space when a process still has it open?
    2. What is the difference between a hard link and a symbolic link?
    3. Why does `df` show a full disk while `du` shows plenty of space?
    4. A program writes a file, reads it back immediately and gets the new data, but after a power loss the file is empty. Explain.
    5. Why do databases often use `O_DIRECT` or their own caching rather than the page cache?
