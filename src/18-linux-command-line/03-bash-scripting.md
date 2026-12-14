# Writing Robust Bash Scripts

## Where we are

Chapter 2 built pipelines. This chapter turns them into scripts that are safe to run unattended: the safe header (`set -euo pipefail`), structure, variables and arrays, conditionals, loops over lines and files, functions, concurrency, cleanup with `trap`, testing and linting with ShellCheck, portability, and when to switch to Python.

Ideas this chapter uses:

- **Exit status**: 0 means success, anything else is failure (Chapter 1).
- **Quoting**: preventing word splitting and globbing (Chapter 1).
- **Signal and trap**: a script can run cleanup code on exit or on signals (Book 17, Chapter 7).

## The problem

Shell scripts run deployments, backups, CI steps, container entrypoints and cron jobs — and they fail silently. A backup script whose `pg_dump` failed keeps going and uploads an empty file every night for months. A deploy script with an empty variable runs `rm -rf "$DIR/"*` on `/`. Bash defaults favour interactive convenience over safety; scripts need explicit discipline.

## First principle: a script must fail loudly and early, quote everything, and clean up after itself

## The safe header

```bash
#!/usr/bin/env bash
set -Eeuo pipefail
IFS=$'\n\t'
```

| Setting | Effect | Caveat |
|---|---|---|
| `set -e` | Exit when a command fails | Not triggered inside `if`, `while`, `&&`/`\|\|` conditions, or in command substitutions assigned with `local`; understand it rather than trust it |
| `set -u` | Error on unset variables | Use `${VAR:-}` when a variable may legitimately be unset |
| `set -o pipefail` | A pipeline fails if any part fails | `grep` returning 1 on no match will now fail the pipeline — handle it (`grep ... \|\| true`) |
| `set -E` | ERR traps are inherited by functions | |
| `IFS=$'\n\t'` | Word splitting only on newlines and tabs | Reduces accidental splitting on spaces |

`set -e` pitfall in detail:

```bash
local out=$(failing_command)     # status of `local` (0) is checked, not the command's — no exit!
local out; out=$(failing_command)   # correct: separate declaration from assignment
```

## Structure of a good script

```bash
#!/usr/bin/env bash
# backup-db.sh — dump a PostgreSQL database, compress it, upload it, verify it.
# Usage: backup-db.sh -d DATABASE [-b BUCKET] [-n]
set -Eeuo pipefail

readonly SCRIPT_NAME="${0##*/}"
DB=""
BUCKET="${BACKUP_BUCKET:-s3://acme-backups}"
DRY_RUN=0

log()  { printf '%s [%s] %s\n' "$(date -u +%FT%TZ)" "$SCRIPT_NAME" "$*" >&2; }
die()  { log "ERROR: $*"; exit 1; }
usage() { sed -n '2,3p' "$0" | sed 's/^# //'; exit 2; }

while getopts ':d:b:nh' opt; do
  case "$opt" in
    d) DB="$OPTARG" ;;
    b) BUCKET="$OPTARG" ;;
    n) DRY_RUN=1 ;;
    h) usage ;;
    :) die "option -$OPTARG needs a value" ;;
    \?) die "unknown option -$OPTARG" ;;
  esac
done
[[ -n "$DB" ]] || usage

for cmd in pg_dump zstd aws; do
  command -v "$cmd" >/dev/null || die "required command not found: $cmd"
done

WORKDIR="$(mktemp -d)"
cleanup() { rm -rf -- "$WORKDIR"; }
trap cleanup EXIT
trap 'die "failed at line $LINENO: $BASH_COMMAND"' ERR

main() {
  local stamp file
  stamp="$(date -u +%Y%m%dT%H%M%SZ)"
  file="$WORKDIR/${DB}-${stamp}.sql.zst"

  log "dumping $DB"
  pg_dump --format=plain --no-owner "$DB" | zstd -q -T0 -o "$file"

  local size
  size=$(stat -c %s "$file" 2>/dev/null || stat -f %z "$file")
  (( size > 1024 )) || die "dump suspiciously small: $size bytes"

  if (( DRY_RUN )); then
    log "dry run: would upload $file ($size bytes)"
    return
  fi

  log "uploading to $BUCKET"
  aws s3 cp --only-show-errors "$file" "$BUCKET/$DB/"

  log "verifying"
  aws s3 ls "$BUCKET/$DB/${file##*/}" >/dev/null || die "upload not found"
  log "done: ${file##*/} ($size bytes)"
}

main "$@"
```

What this demonstrates:

- **Usage documentation** at the top, printed by `-h`.
- **Argument parsing** with `getopts`, required arguments checked.
- **Dependency checks** with `command -v`.
- **Temporary directory** with `mktemp -d` and a **`trap ... EXIT`** that always cleans up — on success, failure or Ctrl+C.
- An **ERR trap** that reports the failing line and command.
- **Logging to stderr** with timestamps, leaving stdout for data.
- **Sanity checks** on results (a 0-byte dump is a failure even if `pg_dump` returned 0).
- **Dry-run mode** for anything destructive.
- **`main "$@"`** at the end, so the whole file is parsed before anything runs (protects against a partially downloaded script executing).

## Variables, arrays and arithmetic

```bash
name="world"                      # no spaces around =
readonly CONFIG=/etc/app.conf     # constant
declare -i count=0                # integer attribute
(( count++ ))                     # arithmetic context: no $ needed
(( count > 10 )) && echo "many"

# indexed arrays — the safe way to build command lines
args=(--verbose --output "my file.txt")
args+=(--retries 3)
mycmd "${args[@]}"                # each element stays one argument
echo "${#args[@]} args"

# associative arrays (Bash 4+; macOS ships Bash 3.2 — install a newer Bash or use zsh)
declare -A port=([web]=80 [api]=8080)
for svc in "${!port[@]}"; do echo "$svc -> ${port[$svc]}"; done

# read lines into an array safely
mapfile -t hosts < hosts.txt
```

Building commands as strings (`cmd="curl -H 'X: y' $url"; $cmd`) breaks on quoting; arrays solve it.

## Conditionals and tests

```bash
[[ -f "$file" ]]        # regular file exists
[[ -d "$dir" ]]         # directory exists
[[ -s "$file" ]]        # file exists and is non-empty
[[ -x "$bin" ]]         # executable
[[ -z "$var" ]]         # empty string
[[ "$a" == "$b" ]]      # string equality
[[ "$name" == prod-* ]] # glob pattern match
[[ "$v" =~ ^[0-9]+$ ]]  # regex match; groups in BASH_REMATCH
(( n >= 3 ))            # numeric comparison
```

```bash
case "$env" in
  prod|production) replicas=6 ;;
  staging)         replicas=2 ;;
  *)               die "unknown environment: $env" ;;
esac
```

## Loops over lines and files

```bash
# lines of a file (keeps leading spaces, backslashes; handles a missing final newline)
while IFS= read -r line || [[ -n "$line" ]]; do
  printf 'got: %s\n' "$line"
done < input.txt

# files, including names with spaces
for f in /var/log/app/*.log; do
  [[ -e "$f" ]] || continue       # pattern matched nothing (or use shopt -s nullglob)
  gzip -- "$f"
done

# NUL-separated output from find
while IFS= read -r -d '' f; do
  process "$f"
done < <(find . -name '*.csv' -print0)
```

## Functions

```bash
retry() {                               # retry <attempts> <command...>
  local attempts=$1; shift
  local n=1 delay=1
  until "$@"; do
    (( n >= attempts )) && { log "giving up after $n attempts: $*"; return 1; }
    log "attempt $n failed; retrying in ${delay}s"
    sleep "$delay"
    (( n++, delay *= 2 ))
  done
}

retry 5 curl -fsS https://api.example.com/health
```

- Use `local` for every function variable; Bash variables are global by default.
- Return status with `return N` (0–255); return data by printing to stdout and capturing with `$(...)`.
- `"$@"` passes all arguments preserving each one; `$*` joins them into one string.

## Concurrency in scripts

```bash
pids=()
for host in "${hosts[@]}"; do
  ssh -o BatchMode=yes "$host" 'sudo systemctl restart app' &
  pids+=($!)
done
fail=0
for pid in "${pids[@]}"; do wait "$pid" || fail=1; done
(( fail == 0 )) || die "some restarts failed"
```

Limit parallelism with `xargs -P` or `parallel` rather than starting hundreds of background jobs. Prevent two copies of a script running at once with `flock` (Book 17, Chapter 7):

```bash
exec 9>/var/lock/backup-db.lock
flock -n 9 || die "another backup is running"
```

!!! challenge "Checkpoint: fix a bad script"
    Write a 20-line backup script with deliberate problems (unquoted variables, no error handling, a temporary file never deleted), run ShellCheck on it, and fix every warning. Add `set -euo pipefail` and a `trap` that removes the temporary directory. You are ready to continue if ShellCheck reports nothing and the temporary directory is removed even when you press Ctrl-C mid-run.

## Testing and linting

- **ShellCheck** (`shellcheck script.sh`) catches quoting errors, unused variables, `set -e` traps, portability problems — run it in CI and in your editor. It is the single most effective improvement for shell code.
- **shfmt** formats scripts consistently.
- **bats-core** runs unit tests for shell functions.
- `bash -n script.sh` checks syntax without running; `bash -x script.sh` traces execution.

## Portability

| Target | Notes |
|---|---|
| `#!/bin/sh` | POSIX shell (dash on Debian/Ubuntu, BusyBox ash on Alpine): no arrays, no `[[`, no `local` in strict POSIX (though dash supports it), no `pipefail` in older dash |
| `#!/usr/bin/env bash` | Bash features; finds Bash on PATH (macOS has 3.2 at `/bin/bash`) |
| GNU vs BSD tools | `sed -i`, `date -d` vs `date -v`, `stat -c` vs `stat -f`, `readlink -f`, `grep -P` (missing on BSD) |
| Containers | Alpine images have BusyBox versions of most tools with fewer options |

## When not to use Bash

Switch to Python, Go or your team's language when the script:

- Exceeds ~100–200 lines or has complex logic.
- Parses structured data beyond what `jq` handles.
- Needs real error handling, retries with state, or concurrency control.
- Needs to run on Windows.
- Is business-critical and needs tests and code review like any other code.

Bash is excellent glue for running programs; it is a poor general-purpose language.

## What comes next

Scripts automate work on a machine. Chapter 4 covers administering the machine itself: users and privilege, packages, systemd services, logs, scheduled jobs and SSH.

!!! summary "Chapter summary"
    - Start scripts with `set -Eeuo pipefail` and understand where `set -e` does not apply.
    - Structure: usage, `getopts`, dependency checks, `mktemp` + `trap EXIT` cleanup, ERR trap, stderr logging, sanity checks, dry-run, `main "$@"`.
    - Use arrays for argument lists, `[[ ]]` and `(( ))` for tests, `while IFS= read -r` for lines, NUL separators for file names, `local` in functions.
    - Lint with ShellCheck, format with shfmt, test with bats; know POSIX sh, GNU and BSD differences.
    - Move to a real language when scripts grow complex.

!!! exercise "Exercises"
    1. Take any shell script you use at work or in a project and run ShellCheck on it. Fix every warning.
    2. Write `deploy.sh` that takes `-e env -v version`, checks prerequisites, uses a lock file, retries a health check with backoff, and rolls back on failure.
    3. Demonstrate the `local out=$(false)` pitfall under `set -e`, then fix it.
    4. Write a script that processes every file in a directory tree whose names contain spaces and newlines, and prove it works with test files.
    5. Write bats tests for the `retry` function.

!!! quiz "Quiz"
    1. What does each part of `set -euo pipefail` do, and name one case where `-e` does not stop the script?
    2. Why is `for f in $(ls *.txt)` wrong, and what is the right loop?
    3. How do you read a file line by line without stripping leading spaces or interpreting backslashes?
    4. Write a `trap` that deletes a temporary directory on exit.
    5. When should a Bash script be rewritten in Python?
