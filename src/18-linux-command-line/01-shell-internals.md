# How the Shell Really Works

## Where we are

Book 17 explained the kernel: processes, file descriptors, signals and pipes. The shell is the program you use to drive all of them: it starts processes, connects their file descriptors with pipes and redirections, and passes them arguments and environment variables. Book 00, Chapter 9 taught the basic commands. This book makes you fluent and precise, starting with exactly how the shell turns a line of text into a running program.

How this book is built:

- Chapter 1: how the shell really works (expansions, quoting, redirection).
- Chapter 2: text processing (find, grep, sed, awk, sort, xargs, jq).
- Chapter 3: robust Bash scripts.
- Chapter 4: system administration (users, packages, systemd, logs, SSH).
- Chapter 5: networking from the command line.
- Chapter 6: disks, LVM, RAID and backups.
- Chapter 7: performance analysis and troubleshooting.

Ideas this chapter uses:

- **Process, fork and exec**: how the shell starts each command (Book 17, Chapter 2).
- **File descriptors 0, 1, 2**: standard input, output and error (Book 17, Chapter 1).
- **Environment variable**: a name=value pair inherited by child processes (Book 05, Chapter 1).

## The problem

Shell commands fail in confusing ways: `rm $FILE` deletes the wrong files when the name has a space; `ssh host "echo $HOME"` prints your local home directory; `cmd > out.log 2>&1` and `cmd 2>&1 > out.log` behave differently; `sudo echo x > /etc/file` says "Permission denied"; a variable set in a `while read` loop is empty afterwards. These are not quirks to memorize. They follow from the order in which the shell processes a command line.

Book 00, Chapter 9 introduced the terminal. This chapter explains the shell precisely, using Bash (the most common server shell; zsh on macOS behaves mostly the same with differences noted).

## First principle: the shell transforms your text into a list of words through a fixed sequence of expansions, then runs a program with those words as its arguments

A program never sees your quotes, wildcards or variables. It receives an **argument vector** (`argv`) — an array of strings — produced by the shell. Everything about quoting is about controlling how your text becomes that array.

## The order of processing

For each command line, Bash performs these steps in order:

1. **Tokenizing**: split into words and operators (`|`, `>`, `&&`, `;`) respecting quotes.
2. **Brace expansion**: `file{1,2}.txt` → `file1.txt file2.txt`; `{01..03}` → `01 02 03`.
3. **Tilde expansion**: `~` → `/home/asha`.
4. **Parameter and variable expansion**: `$VAR`, `${VAR:-default}`.
5. **Command substitution**: `$(date +%F)`.
6. **Arithmetic expansion**: `$((2 + 3))`.
7. **Word splitting**: results of **unquoted** expansions from steps 4–6 are split on characters in `IFS` (space, tab, newline by default).
8. **Pathname expansion (globbing)**: unquoted words containing `*`, `?`, `[...]` are replaced by matching file names.
9. **Quote removal**.
10. **Redirections** are set up, then the command runs.

You can watch the result with `set -x` (prints each command after expansion) or by passing words to `printf '[%s]\n'`:

```text
$ FILE="my report.pdf"
$ printf '[%s]\n' $FILE
[my]
[report.pdf]
$ printf '[%s]\n' "$FILE"
[my report.pdf]
```

The unquoted `$FILE` underwent **word splitting** (step 7) and became two arguments. `rm $FILE` would try to delete `my` and `report.pdf`.

### The most important rule

**Always double-quote variable and command substitutions: `"$var"`, `"$(cmd)"`, `"$@"`** — unless you deliberately want splitting and globbing. ShellCheck (Chapter 3) flags every violation.

Globbing on unquoted expansions is just as dangerous:

```text
$ PATTERN="*.log"
$ echo $PATTERN          # expanded by globbing to matching files
app.log error.log
$ echo "$PATTERN"
*.log
```

## Quoting

| Syntax | Effect |
|---|---|
| `'single quotes'` | Everything literal; no expansion at all. Cannot contain a single quote. |
| `"double quotes"` | `$var`, `$(cmd)`, `$((...))`, `` ` `` and `\` still work; no word splitting or globbing |
| `\x` | Escape one character |
| `$'...'` | ANSI-C quoting: `$'line1\nline2'`, `$'tab\there'` |

Quoting across SSH is a two-level problem: your local shell expands first, then the remote shell expands what remains.

```text
$ ssh server "echo $HOME"        # $HOME expanded LOCALLY → /Users/asha
$ ssh server 'echo $HOME'        # sent literally, expanded remotely → /home/deploy
```

The same applies to `docker exec`, `kubectl exec ... -- sh -c '...'`, `bash -c`, and commands inside `watch`.

## Parameter expansion

Bash can manipulate strings without external tools:

| Expression | Result for `f=/var/log/app/server.log.gz` |
|---|---|
| `${f##*/}` | `server.log.gz` (remove longest prefix matching `*/` — basename) |
| `${f%/*}` | `/var/log/app` (remove shortest suffix `/*` — dirname) |
| `${f%%.*}` | `/var/log/app/server` (remove longest suffix `.*`) |
| `${f%.gz}` | `/var/log/app/server.log` |
| `${f/log/LOG}` | `/var/LOG/app/server.log.gz` (first match) |
| `${f//log/LOG}` | `/var/LOG/app/server.LOG.gz` (all matches) |
| `${#f}` | `26` (length) |
| `${f:0:4}` | `/var` (substring) |

Defaults and required values:

| Expression | Meaning |
|---|---|
| `${PORT:-8080}` | Use 8080 if `PORT` is unset or empty |
| `${PORT:=8080}` | Same, and assign it |
| `${API_KEY:?API_KEY must be set}` | Exit with that error if unset or empty |
| `${DEBUG:+--verbose}` | `--verbose` if `DEBUG` is set and non-empty, else nothing |

## Redirection

Each process starts with three file descriptors: 0 (stdin), 1 (stdout), 2 (stderr). Redirections rewire them **before** the program starts, processed **left to right**:

| Syntax | Meaning |
|---|---|
| `> file` | stdout to file (truncate) |
| `>> file` | stdout to file (append) |
| `2> file` | stderr to file |
| `2>&1` | make FD 2 point to **wherever FD 1 points now** |
| `&> file` | stdout and stderr to file (Bash) |
| `< file` | stdin from file |
| `<<EOF ... EOF` | here-document (stdin from inline text; `<<'EOF'` disables expansion) |
| `<<< "text"` | here-string |
| `<(cmd)` | process substitution: a path (`/dev/fd/63`) that reads `cmd`'s output |

Left-to-right processing explains the classic difference:

```text
cmd > out.log 2>&1     # FD1 → out.log; then FD2 → (where FD1 points) out.log    ✓ both in file
cmd 2>&1 > out.log     # FD2 → (where FD1 points now) the terminal; then FD1 → out.log   ✗ errors on screen
```

`sudo echo x > /etc/file` fails because the **redirection is performed by your unprivileged shell**, not by `sudo`. Use `echo x | sudo tee /etc/file > /dev/null` (or `sudo sh -c 'echo x > /etc/file'`).

Process substitution compares outputs without temporary files:

```bash
diff <(sort users_a.txt) <(sort users_b.txt)
comm -13 <(sort old.txt) <(sort new.txt)      # lines only in new.txt
```

!!! challenge "Checkpoint: predict the expansion"
    Predict, then check, the output of: `f="a b"; printf '[%s]\n' $f "$f"`, `echo ~/{x,y}.txt`, `echo "${f/b/c}"` and `ls nomatch*` in a directory with no matching files. You are ready to continue if all four predictions are correct and you can name the expansion responsible for each result.

## Pipes and subshells

`a | b | c` starts all three processes **concurrently**, connected by pipes (Book 17, Chapter 7). The exit status of a pipeline is the status of the **last** command — so `curl ... | jq .` "succeeds" even if `curl` fails. `set -o pipefail` makes the pipeline fail if any command fails.

Each part of a pipeline runs in a **subshell** (a forked copy of the shell). Variable changes in a subshell are lost:

```bash
count=0
cat ids.txt | while read -r id; do count=$((count + 1)); done
echo "$count"        # 0 — the loop ran in a subshell

count=0
while read -r id; do count=$((count + 1)); done < ids.txt
echo "$count"        # correct — no pipe, loop runs in the current shell
```

`( ... )` explicitly runs commands in a subshell (useful to `cd` temporarily); `{ ...; }` groups commands in the current shell.

## Exit status and control operators

Every command returns an exit status: 0 means success, anything else failure (Book 17, Chapter 1 listed conventions). `$?` holds the last status.

| Operator | Meaning |
|---|---|
| `a ; b` | Run a, then b |
| `a && b` | Run b only if a succeeded |
| `a \|\| b` | Run b only if a failed |
| `! a` | Invert status |
| `a &` | Run a in the background |

```bash
mkdir -p build && cd build && cmake .. || { echo "configure failed" >&2; exit 1; }
```

`if` tests a command's exit status, not a boolean: `if grep -q ERROR app.log; then ...`. `[ ... ]` and `[[ ... ]]` are commands too (`[[` is a Bash keyword with safer parsing — no word splitting inside, supports `&&`, `||`, `=~` regex, and pattern matching).

## Environment and variables

- A **shell variable** exists only in the shell. An **environment variable** (`export VAR=x`) is copied into the environment of every child process.
- `VAR=value command` sets it only for that command.
- Children cannot change the parent's environment — which is why `cd` and `export` must be shell built-ins, and why `source script.sh` (run in the current shell) differs from `./script.sh` (child process).
- `env` lists the environment; `env -i cmd` runs with an empty one; `/proc/PID/environ` shows another process's environment (NUL-separated: `tr '\0' '\n' < /proc/PID/environ`).

### PATH and command lookup

When you type `python`, Bash looks for, in order: an **alias**, a **function**, a **built-in**, then an executable in each directory of `$PATH`, left to right. Bash caches found paths (`hash -r` resets the cache). `type -a python` shows every candidate:

```text
$ type -a python3
python3 is /home/asha/.pyenv/shims/python3
python3 is /usr/bin/python3
```

"It works in my terminal but not in cron/systemd/CI" is almost always a different `PATH` or missing environment variables — those contexts start with a minimal environment and do not read your `~/.bashrc`.

### Startup files

| Shell type | Reads |
|---|---|
| Login shell (SSH login, `bash -l`) | `/etc/profile`, then the first of `~/.bash_profile`, `~/.bash_login`, `~/.profile` |
| Interactive non-login (new terminal tab on Linux) | `~/.bashrc` |
| Non-interactive (scripts, `ssh host cmd`, cron) | Neither (only `$BASH_ENV` if set) |

The usual convention: put environment setup in `~/.profile`/`~/.bash_profile` and have it source `~/.bashrc`; zsh uses `~/.zprofile` and `~/.zshrc`.

## Job control

| Action | Command |
|---|---|
| Suspend the foreground job | Ctrl+Z (sends SIGTSTP) |
| List jobs | `jobs -l` |
| Resume in background / foreground | `bg %1` / `fg %1` |
| Keep running after logout | `nohup cmd > out.log 2>&1 &`, or `disown`, or better: run it in `tmux`/`screen`, or as a systemd unit |
| Wait for background jobs | `wait` (or `wait $pid`) |

## Productivity at the prompt

| Feature | Use |
|---|---|
| Ctrl+R | Reverse history search (install `fzf` for a fuzzy version) |
| `!!`, `!$`, `!*` | Previous command, its last argument, all its arguments (`sudo !!`) |
| Alt+. | Insert last argument of previous command |
| Ctrl+A / Ctrl+E / Ctrl+W / Ctrl+U | Start / end of line, delete word, delete to start |
| `cd -` | Previous directory |
| `pushd`/`popd` | Directory stack |
| `set -o vi` | Vi editing mode |
| `HISTTIMEFORMAT='%F %T '`, `HISTSIZE=100000` | Timestamps and longer history |
| `fc` | Edit the previous command in `$EDITOR` |

## Common mistakes

| Mistake | Better |
|---|---|
| Unquoted `$var` and `$(cmd)` | Double-quote them |
| `for f in $(ls *.txt)` | `for f in *.txt` (globs handle spaces) |
| `cat file \| grep x` everywhere | `grep x file` (fine for readability, but know it adds a process) |
| `cmd 2>&1 > file` | `cmd > file 2>&1` |
| `sudo cmd > /root/file` | `cmd \| sudo tee /root/file` |
| Pipeline without `pipefail` in scripts | `set -o pipefail` |
| Assuming cron has your PATH | Absolute paths or set `PATH` in the crontab |
| Variables set inside `\| while read` | Redirect into the loop instead |

## What comes next

The shell connects small programs with pipes. Chapter 2 covers the programs themselves: the text-processing tools used to search, filter, transform and summarise files, logs and JSON.

!!! summary "Chapter summary"
    - The shell turns text into an argv through brace, tilde, parameter, command and arithmetic expansion, then word splitting and globbing on unquoted results, then quote removal.
    - Double-quote expansions; single quotes are fully literal; remote commands are expanded twice.
    - Parameter expansion handles basenames, suffixes, replacements, defaults and required values without external tools.
    - Redirections are processed left to right and by the calling shell; `2>&1` copies the current target of FD 1.
    - Pipeline parts run concurrently in subshells; a pipeline's status is the last command's unless `pipefail` is set.
    - Environment variables flow only to children; PATH order and missing startup files explain "works in my terminal" bugs.

!!! exercise "Exercises"
    1. Create files named `a b.txt`, `*.txt` and `-rf`. Write commands that list, copy and delete each one safely.
    2. Predict, then verify, the output of `printf '[%s]\n' $(echo "a  b" "c*")` in a directory containing `c1` and `c2`.
    3. Write a one-liner that prints each file's basename without extension from `/var/log/*.log` using only parameter expansion.
    4. Show the difference between `cmd > f 2>&1` and `cmd 2>&1 > f` with a command that writes to both streams.
    5. Write a cron job that fails because of PATH, read the cron mail or log, and fix it.

!!! quiz "Quiz"
    1. Why does `rm $file` break for a file named `my report.txt`, and what is the fix?
    2. What is the difference between `cmd > out 2>&1` and `cmd 2>&1 > out`?
    3. Why does `cat file | while read line; do count=$((count+1)); done; echo $count` print an empty value or 0 in Bash?
    4. What does `set -o pipefail` change about `false | true`?
    5. Why does `sudo echo x > /etc/file` fail with "permission denied", and how do you fix it?
