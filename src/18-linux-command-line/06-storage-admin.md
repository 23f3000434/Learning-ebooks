# Disks, Partitions, LVM, RAID and Backups on Linux

## Where we are

Chapter 5 covered the network. This chapter covers storage administration, layer by layer: device, partition, volume manager, file system and mount. It covers seeing what is there (`lsblk`, `df`), preparing a new disk, growing a disk online (a common cloud task), LVM, RAID, disk health, encryption at rest and finding what fills a disk. It uses the hardware of Book 16, Chapter 7 and the file systems of Book 17, Chapter 5.

Ideas this chapter uses:

- **Block device**: a disk or partition the kernel reads in blocks, such as `/dev/nvme0n1`.
- **Mount**: attaching a file system to a directory (Book 17, Chapter 5).
- **RPO and RTO**: acceptable data loss and recovery time (Book 08, Chapter 7).

## The problem

A cloud volume was enlarged from 100 GB to 500 GB, but the server still shows 100 GB. A new data disk is attached but nothing can write to it. A server rebooted and hangs because a network disk was missing. A disk is failing slowly and nobody noticed. These are routine storage tasks that every engineer who operates servers eventually faces.

## First principle: storage is layered — device, partition, (volume manager), file system, mount — and each layer must be told about changes

```text
physical/virtual disk  (/dev/nvme1n1)
  └─ partition          (/dev/nvme1n1p1)          optional
      └─ LVM PV → VG → LV (/dev/data/pg)          optional
          └─ file system (xfs, ext4)
              └─ mount point (/var/lib/postgresql)
```

## Seeing what is there

```text
$ lsblk -f
NAME        FSTYPE FSVER LABEL UUID                                 FSAVAIL FSUSE% MOUNTPOINTS
nvme0n1
├─nvme0n1p1 vfat   FAT32       5A1C-22B1                             504.9M     1% /boot/efi
└─nvme0n1p2 ext4   1.0         0d3f9c1e-77c2-4b55-9e1a-8c4a6c1d2f10   61.2G    35% /
nvme1n1                                                                              ← new, empty disk
```

```bash
lsblk -o NAME,SIZE,TYPE,MOUNTPOINTS,MODEL     # sizes and models
blkid                                         # UUIDs and file system types
df -hT                                        # usage per mounted file system, with types
df -i                                         # inode usage
findmnt                                       # mount tree
sudo fdisk -l /dev/nvme1n1                    # partition table
```

On AWS Nitro instances, EBS volumes appear as NVMe devices whose names (`nvme1n1`) do not necessarily match the console's `/dev/sdf`; `sudo nvme list` or `/dev/disk/by-id/` links show the volume IDs.

## Preparing a new disk

```bash
sudo mkfs.xfs -L pgdata /dev/nvme1n1          # whole-disk file system (no partition needed for data disks)
sudo mkdir -p /var/lib/postgresql
sudo mount /dev/nvme1n1 /var/lib/postgresql
```

Make it permanent in `/etc/fstab` using the **UUID** (device names can change between boots):

```text
UUID=4b8e2f0a-...  /var/lib/postgresql  xfs  defaults,noatime,nofail  0  2
```

- `nofail`: boot continues if the disk is missing (otherwise a missing data disk drops the server into emergency mode — the "server won't come back after reboot" incident).
- `noatime`: no access-time writes on reads.
- Always test with `sudo mount -a` (and `findmnt --verify`) before rebooting.

## Growing a disk online

After enlarging a cloud volume:

```bash
lsblk                                         # 1. kernel sees the new size? (rescan if not)
sudo growpart /dev/nvme0n1 2                  # 2. grow partition 2 to fill the disk (cloud-guest-utils)
sudo resize2fs /dev/nvme0n1p2                 # 3a. grow ext4 (online)
sudo xfs_growfs /                             # 3b. or grow XFS (takes the mount point, online)
df -h /                                       # 4. confirm
```

Each layer must be grown in order: device → partition → (LVM PV and LV) → file system. Shrinking is harder: XFS cannot shrink at all; ext4 shrinks only offline.

## LVM: flexible volumes

**Logical Volume Manager** pools disks into volume groups and carves logical volumes that can be resized, spanned across disks and snapshotted.

```bash
sudo pvcreate /dev/nvme1n1 /dev/nvme2n1                  # physical volumes
sudo vgcreate data /dev/nvme1n1 /dev/nvme2n1             # volume group "data"
sudo lvcreate -n pg -L 800G data                         # logical volume /dev/data/pg
sudo mkfs.xfs /dev/data/pg
sudo lvextend -r -L +200G /dev/data/pg                   # grow LV and file system (-r) in one step
sudo pvs; sudo vgs; sudo lvs                             # status
sudo lvcreate -s -n pg_snap -L 50G /dev/data/pg          # copy-on-write snapshot
```

LVM snapshots are useful for consistent backups (snapshot, mount read-only, copy, remove) but slow down writes while they exist; cloud volume snapshots are usually simpler.

!!! challenge "Checkpoint: grow a disk"
    On a cloud VM (or a loop device locally), enlarge the volume, then grow the partition (`growpart`) and the file system (`resize2fs` or `xfs_growfs`) without unmounting. You are ready to continue if `df -h` shows the new size and you can name each layer you had to tell about the change.

## RAID

RAID combines disks for redundancy and/or performance:

| Level | Layout | Usable capacity (n disks) | Survives | Use |
|---|---|---|---|---|
| RAID 0 | Striping | n | No failures | Scratch space, local NVMe for speed |
| RAID 1 | Mirroring | 1 disk | n − 1 failures | Boot disks, small critical data |
| RAID 5 | Striping + 1 parity | n − 1 | 1 failure | Read-heavy bulk storage (long rebuilds on large disks are risky) |
| RAID 6 | Striping + 2 parity | n − 2 | 2 failures | Large HDD arrays |
| RAID 10 | Mirrored stripes | n / 2 | 1 per mirror pair | Databases on local disks |

Linux software RAID uses `mdadm`:

```bash
sudo mdadm --create /dev/md0 --level=10 --raid-devices=4 /dev/nvme{1..4}n1
cat /proc/mdstat                                   # status and rebuild progress
sudo mdadm --detail /dev/md0
```

**RAID is not a backup.** It protects against a disk failure, not against deletion, corruption, ransomware, or a bad migration — all of which are faithfully replicated to every disk. Cloud block volumes are already replicated within an availability zone; RAID on them is mainly for combining throughput (RAID 0 across several volumes).

## Disk health and errors

```bash
sudo smartctl -a /dev/sda                 # SMART data: reallocated sectors, pending sectors, power-on hours
sudo nvme smart-log /dev/nvme0n1          # NVMe: percentage used (wear), media errors, temperature
sudo dmesg -T | grep -iE 'error|fail|i/o' # kernel-reported I/O errors
iostat -x 1                               # per-device utilization and latency (next chapter)
```

Warning signs: growing reallocated/pending sector counts, NVMe `percentage_used` approaching 100, `media_errors` > 0, and kernel messages like `blk_update_request: I/O error`. Replace before failure; in the cloud, replace the volume or instance.

## Encryption at rest

```bash
sudo cryptsetup luksFormat /dev/nvme1n1                # create an encrypted container
sudo cryptsetup open /dev/nvme1n1 secure_data          # unlock → /dev/mapper/secure_data
sudo mkfs.ext4 /dev/mapper/secure_data
```

Cloud providers encrypt volumes transparently with keys in KMS (EBS encryption, Persistent Disk default encryption); enable it by default through account settings or IaC. LUKS is for bare metal, laptops and extra layers.

## Finding what fills a disk

```bash
df -h                                             # which file system is full?
sudo du -xh --max-depth=1 /var | sort -rh | head  # biggest directories (-x: stay on one file system)
sudo ncdu -x /                                    # interactive explorer
sudo lsof +L1                                     # deleted files still held open (Book 17)
sudo journalctl --disk-usage                      # journal size
docker system df                                  # images, containers, volumes, build cache
sudo find / -xdev -type f -size +1G -exec ls -lh {} + 2>/dev/null   # files over 1 GB
```

Common culprits: logs without rotation, Docker images and build cache, core dumps (`/var/lib/systemd/coredump`), database WAL growth from an inactive replication slot (PostgreSQL), package caches, and temporary files from crashed jobs. ext4 reserves 5% of blocks for root by default (`tune2fs -m 1` reduces it on large data disks).

## Backups

The rules (Book 08, Chapter 7 covered strategy):

- **3-2-1**: three copies, on two different media/services, one off-site (another region/account).
- **Immutable/versioned** copies (S3 Object Lock, versioning) so ransomware or a compromised account cannot delete them.
- **Application-consistent** backups for databases: use the database's tools (`pg_dump`, `pg_basebackup` + WAL archiving with pgBackRest/WAL-G, `mysqldump`/XtraBackup), not a raw copy of a live data directory.
- **Test restores regularly** — a backup you have never restored is a hope, not a backup.

File-level backup tools: `rsync` (mirroring), **restic** and **borg** (deduplicated, encrypted, versioned backups to local disks, S3 and others):

```bash
restic -r s3:s3.amazonaws.com/acme-backups/web init
restic -r s3:... backup /etc /var/www --exclude-caches
restic -r s3:... snapshots
restic -r s3:... restore latest --target /tmp/restore --include /etc/nginx
restic -r s3:... forget --keep-daily 7 --keep-weekly 4 --keep-monthly 12 --prune
```

## What comes next

The final chapter brings all the tools of this book together for the hardest task: finding out why a Linux system is slow or failing, using a systematic method.

!!! summary "Chapter summary"
    - Storage layers: device → partition → LVM → file system → mount; changes must be applied to every layer in order.
    - Use `lsblk -f`, `blkid`, `df -hT`, `df -i`, `findmnt` to see the state; mount by UUID with `nofail` and test with `mount -a`.
    - Grow online with `growpart` then `resize2fs`/`xfs_growfs`; LVM adds resizing, spanning and snapshots.
    - RAID levels trade capacity for redundancy; RAID is not a backup.
    - Monitor health with `smartctl`, `nvme smart-log` and kernel logs; encrypt at rest (LUKS or cloud KMS).
    - Find space hogs with `du -x`, `ncdu`, `lsof +L1`, `docker system df`; back up with 3-2-1, immutability, database-native tools and tested restores.

!!! exercise "Exercises"
    1. On a cloud VM, attach a new volume, format it with XFS, mount it by UUID with `nofail`, reboot, and verify.
    2. Enlarge the root volume in the cloud console and grow the partition and file system online.
    3. Create an LVM volume group from two loop devices (`losetup`), create a logical volume, fill it, then extend it with `lvextend -r`.
    4. Use `restic` to back up a directory to a local repository, delete a file, and restore it from a snapshot.
    5. Fill a test file system to 100% with a log file held open by `tail -f`, then recover the space without a reboot.

!!! quiz "Quiz"
    1. Why should `/etc/fstab` entries use UUIDs instead of device names like `/dev/sdb1`?
    2. A disk is full. What commands find the biggest directories and files quickly?
    3. Why is RAID not a backup?
    4. What does the 3-2-1 backup rule say, and why must restores be tested?
    5. `df` shows 100% inode usage but plenty of free space. What causes this?
