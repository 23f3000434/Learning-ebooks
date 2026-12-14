# The Terminal and Linux

## Where we are

Chapter 8 showed that almost every backend runs on servers, and Chapter 2 showed that an operating system manages their programs and files. Most of those servers run Linux and have no graphical interface: you control them through a terminal. This chapter teaches the commands you will use daily, here and in Books 08 and 18.

Ideas this chapter uses:

- **Process**: a running program with its own ID (PID) (Chapter 2).
- **File system**: the tree of directories and files the operating system manages (Chapter 2).
- **SSH**: an encrypted protocol for running a terminal on a remote machine over TCP (port 22), built on the ideas in Chapters 4 and 6.

## The problem

Servers do not have screens and mice. Almost every server on the internet runs **Linux**, and you control it by typing commands. Even on your laptop, developer tools (Git, Node, Python, Docker, cloud CLIs) are used from the terminal. If the terminal scares you, deployment will scare you. Let's remove the fear.

## First principle: the shell is a program that runs programs

- The **terminal** is the window.
- The **shell** is the program inside it that reads your command, finds the program you named, runs it, and shows the output. Common shells: **bash**, **zsh** (default on macOS), **fish**. On Windows, use **WSL** (Windows Subsystem for Linux) to get a real Linux shell.

A command looks like:

```text
command  -options  arguments
ls       -la       /var/log
```

## The file system

Linux has one tree starting at `/` (called **root**).

```text
/
├── home/          users' home folders (/home/asha). On macOS: /Users/asha
├── etc/           system configuration files (nginx config, hosts, ...)
├── var/           variable data: logs (/var/log), web files (/var/www)
├── usr/           installed programs and libraries
├── bin/, sbin/    essential programs
├── tmp/           temporary files (cleared on reboot)
├── opt/           optional/third-party software
└── root/          home of the root (admin) user
```

- `~` means your home folder.
- `.` means the current folder; `..` means the parent folder.
- An **absolute path** starts from `/` (`/etc/nginx/nginx.conf`). A **relative path** starts from where you are (`./src/app.js`).
- Files starting with `.` are hidden (`.env`, `.gitignore`, `.bashrc`).

## Essential commands

### Moving around and looking

```bash
pwd                      # print working directory: where am I?
ls                       # list files
ls -la                   # list all (incl. hidden) with details
cd projects              # change directory
cd ..                    # go up one level
cd ~                     # go home
cd -                     # go back to previous directory
```

### Files and folders

```bash
mkdir my-app                 # make directory
mkdir -p a/b/c               # make nested directories
touch notes.txt              # create an empty file
cp a.txt b.txt               # copy
cp -r src/ backup/           # copy a folder recursively
mv old.txt new.txt           # move or rename
rm file.txt                  # delete a file (no recycle bin!)
rm -r folder/                # delete a folder and everything in it
```

!!! danger "rm is forever"
    There is no undo. Never run `rm -rf` with a path you have not double-checked, and never with `sudo` unless you are certain. Read the path twice.

### Reading files

```bash
cat file.txt                 # print whole file
less file.txt                # scroll through (q to quit, / to search)
head -n 20 file.txt          # first 20 lines
tail -n 50 app.log           # last 50 lines
tail -f app.log              # follow: show new lines live (great for logs)
wc -l file.txt               # count lines
```

### Searching

```bash
grep "error" app.log                 # lines containing "error"
grep -i "error" app.log              # case-insensitive
grep -rn "TODO" src/                 # search recursively with line numbers
find . -name "*.js"                  # find files by name
find . -size +100M                   # find big files
```

(Modern faster alternatives: `rg` (ripgrep) instead of grep, `fd` instead of find.)

### Pipes and redirection: the superpower

The output of one command can become the input of another using `|` (pipe). This lets you combine small tools into powerful ones.

```bash
cat access.log | grep " 500 " | wc -l          # how many 500 errors?
ps aux | grep node                             # find node processes
history | grep docker                          # which docker commands did I run?

echo "hello" > file.txt        # write output to a file (overwrite)
echo "again" >> file.txt       # append
command 2> errors.txt          # redirect errors (stderr) only
command > out.txt 2>&1         # both output and errors to a file
```

!!! example "A real log analysis"
    Find the 10 IP addresses that hit your server most:
    ```bash
    awk '{print $1}' /var/log/nginx/access.log | sort | uniq -c | sort -rn | head -10
    ```
    `awk` takes column 1 (the IP), `sort` groups them, `uniq -c` counts, `sort -rn` orders by count descending, `head` takes the top 10.

!!! challenge "Checkpoint: survive without a mouse"
    In a terminal, without a file manager: create `~/lab/logs`, write three lines into `~/lab/logs/app.log` with `echo` and `>>`, count the lines with `wc -l`, find the line containing a word with `grep`, and copy the file to `~/lab/backup/`. You are ready to continue if you did all of it from memory and can explain the difference between `>` and `>>`.

## Users, permissions and sudo

Every file has an **owner**, a **group**, and **permissions** for three classes: owner (u), group (g), others (o). Each class can have **r**ead, **w**rite, e**x**ecute.

```bash
$ ls -l deploy.sh
-rwxr-x---  1 asha  devs  512 Nov 28 10:00 deploy.sh
 \_/\_/\_/
  u  g  o
```

Here the owner can read/write/execute, the group can read/execute, others nothing.

Numbers: r=4, w=2, x=1. Add them per class:

```bash
chmod 755 script.sh     # rwx r-x r-x  (owner all; others read+execute)
chmod 644 notes.txt     # rw- r-- r--  (typical file)
chmod 600 ~/.ssh/id_ed25519   # rw- --- ---  (private keys MUST be this)
chmod +x script.sh      # add execute permission
chown asha:devs file    # change owner and group
```

**root** is the all-powerful admin user. `sudo` runs one command as root:

```bash
sudo apt update
```

!!! warning "Principle of least privilege"
    Do not run your apps as root. Create a normal user for each app. If the app is hacked, the attacker gets only that user's limited power. (Book 09.)

## Processes and services

```bash
ps aux                   # all processes
top   /  htop            # live CPU/memory view
kill 1234                # politely ask process 1234 to stop (SIGTERM)
kill -9 1234             # force kill (SIGKILL) — last resort
command &                # run in background
jobs, fg, bg             # manage background jobs
```

On most Linux servers, long-running programs are managed by **systemd**:

```bash
sudo systemctl status nginx      # is it running?
sudo systemctl start nginx
sudo systemctl stop nginx
sudo systemctl restart nginx
sudo systemctl enable nginx      # start automatically on boot
journalctl -u nginx -f           # follow nginx logs
```

## Environment variables

**Environment variables** are key–value settings passed to programs. They are the standard way to configure apps (database URLs, API keys, ports) without hard-coding them.

```bash
echo $HOME                     # print a variable
export PORT=3000               # set for this shell session
PORT=4000 node server.js       # set only for one command
env                            # list all
```

`PATH` is special: it is the list of folders where the shell looks for programs. "command not found" usually means the program is not installed or its folder is not in `PATH`.

Persistent settings go in `~/.zshrc` (macOS) or `~/.bashrc` (Linux).

## Package managers

Install software with a package manager instead of downloading random installers:

| System | Command |
|---|---|
| Ubuntu / Debian | `sudo apt update && sudo apt install nginx` |
| Fedora / RHEL / Amazon Linux | `sudo dnf install nginx` |
| macOS | `brew install node` (Homebrew) |
| Windows | `winget install ...` (or use WSL) |

Language-level package managers: `npm`/`pnpm`/`bun` (JavaScript), `pip`/`uv` (Python), `cargo` (Rust), `go get` (Go).

## SSH: logging into remote servers

**SSH** (Secure Shell) gives you an encrypted terminal on another machine.

```bash
ssh-keygen -t ed25519 -C "my laptop"      # create a key pair (once)
# creates ~/.ssh/id_ed25519 (PRIVATE, never share) and id_ed25519.pub (public)

ssh-copy-id user@203.0.113.10             # put your public key on the server
ssh user@203.0.113.10                     # log in
scp file.txt user@203.0.113.10:/tmp/      # copy a file to the server
```

The server keeps your public key in `~/.ssh/authorized_keys`. When you connect, it checks that you hold the matching private key, without the private key ever leaving your laptop.

!!! tip "SSH config file"
    Put this in `~/.ssh/config`:
    ```text
    Host myserver
        HostName 203.0.113.10
        User deploy
        IdentityFile ~/.ssh/id_ed25519
    ```
    Now just type `ssh myserver`.

## Editing files in the terminal

On servers you need a terminal editor. **nano** is easiest (`nano file.txt`, save with Ctrl+O, exit with Ctrl+X). **vim** is powerful but has a learning curve (press `i` to type, `Esc` then `:wq` to save and quit, `:q!` to quit without saving). Learn basic vim eventually; it is on every server.

## Shell scripts

A **shell script** is a file of commands that runs top to bottom. Useful for automation.

```bash
#!/usr/bin/env bash
set -euo pipefail          # stop on errors, unset variables, and pipe failures

APP_DIR="/home/deploy/app"
echo "Deploying to $APP_DIR..."
cd "$APP_DIR"
git pull
npm ci
npm run build
sudo systemctl restart myapp
echo "Done."
```

Run it with `chmod +x deploy.sh && ./deploy.sh`.

!!! tip "Always use set -euo pipefail"
    Without it, a script keeps running after a failed command, which can cause damage (e.g., `cd` fails, then `rm -rf *` runs in the wrong folder).

## What comes next

You can now move around a machine and run programs from the terminal. The next tool tracks every change you make to code, lets you undo mistakes and lets a team work on the same code: Git. Chapter 10 explains it from its data model upward.

!!! summary "Chapter summary"
    - The shell runs programs. Commands are `command -options arguments`.
    - Learn navigation, file operations, reading, searching, pipes and redirection.
    - Permissions: r/w/x for owner/group/others; private keys need `600`; do not run apps as root.
    - systemd manages services; journalctl shows their logs.
    - Configure apps with environment variables.
    - SSH with keys, not passwords. Use `~/.ssh/config`.
    - Scripts automate; start them with `set -euo pipefail`.

!!! exercise "Exercises"
    1. Create a folder structure `practice/src/utils`, add three files, list them with details, then delete the folder.
    2. Download a sample log (or create one) and use a pipe to count lines containing "ERROR".
    3. Generate an SSH key pair. Look at the public key with `cat`. Never `cat` the private key in a shared screen.
    4. Write a script that prints the current date, your username, and free disk space (`df -h`).

!!! quiz "Quiz"
    1. A file has permissions `-rw-r-----` and owner `app`, group `web`. Write the numeric mode, and say who can read, write and execute it.
    2. Write one pipeline that prints the 5 most frequent IP addresses in `access.log`, where the IP is the first space-separated field of each line.
    3. A script contains `cd /data/tmp` then `rm -rf *`. What happens if `/data/tmp` does not exist and the script does not use `set -e`? How does `set -euo pipefail` help?
    4. You run `export API_KEY=abc` in your terminal and then restart a service with `systemctl restart myapp`. Does the service see `API_KEY`? Why or why not?
    5. `ssh` refuses to use your key with "UNPROTECTED PRIVATE KEY FILE". What permissions does the key have, what should they be, and why does SSH care?
