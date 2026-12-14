# Text Processing: find, grep, sed, awk, sort, xargs and jq

## Where we are

Chapter 1 explained how the shell runs commands and connects them with pipes. This chapter covers the tools that make pipes useful: `find` and `fd` for files, `grep` and `ripgrep` for searching, `cut`, `sort`, `uniq` and `wc` for counting, `sed` for editing, `awk` for columns, `xargs` for turning lines into arguments, and `jq` for JSON. These answer most "what is in these logs?" questions in seconds.

Ideas this chapter uses:

- **Pipe**: connecting one program's stdout to the next one's stdin (Chapter 1).
- **Regular expression**: a pattern language for matching text (Book 25, Chapter 1 explains how matching works).
- **Field**: a column in a line, separated by spaces, tabs or a chosen delimiter.

## The problem

During an incident you have 40 GB of logs, no dashboard for the question you need answered, and minutes to find out which customers saw errors since 14:05. Or you need to rename 3,000 files, extract fields from CSVs, or reshape JSON from an API. Engineers who can compose Unix text tools answer these questions in one line instead of writing a script — or waiting for someone else.

## First principle: small programs that read lines on stdin and write lines on stdout, composed with pipes

Each tool does one transformation on a stream of lines. Composition gives you a query language over any text: logs, CSVs, command output, configuration files.

```text
source of lines → filter (grep) → transform (sed/awk/cut) → aggregate (sort | uniq -c) → limit (head)
```

## Finding files: find and fd

```bash
find /var/log -name '*.log' -mtime -1 -size +100M          # modified in the last day, over 100 MB
find . -type f -name '*.tmp' -delete                       # delete matching files (put -delete last!)
find . -type d -name node_modules -prune -o -name '*.ts' -print   # skip node_modules
find /data -type f -newer /tmp/marker                      # newer than a reference file
find . -type f -perm -o+w                                  # world-writable files (security check)
find . -user deploy -not -group deploy                     # ownership problems
```

Executing commands on results:

```bash
find . -name '*.log' -exec gzip {} +                       # {} + batches many files per gzip call
find . -name '*.log' -exec gzip {} \;                      # one gzip process per file (slower)
find . -name '*.json' -print0 | xargs -0 -n 50 -P 8 ./validate   # NUL-separated, 50 per call, 8 parallel
```

`-print0` with `xargs -0` (or `find -exec ... {} +`) is the only safe way when names may contain spaces or newlines. `fd` is a faster, friendlier alternative that respects `.gitignore` (`fd -e ts -x prettier --write`).

## Searching text: grep and ripgrep

```bash
grep -n 'ERROR' app.log                     # with line numbers
grep -i 'timeout' app.log                   # case-insensitive
grep -v 'healthcheck' access.log            # invert: lines NOT matching
grep -c 'status=500' access.log             # count matching lines
grep -E 'status=(500|502|503)' access.log   # extended regex
grep -F 'user[id]=42' app.log               # fixed string, no regex (faster, no escaping)
grep -o 'request_id=[a-f0-9-]*' app.log     # print only the matching part
grep -rn --include='*.py' 'import requests' .   # recursive, only .py files
grep -B 3 -A 10 'Traceback' app.log         # context: 3 lines before, 10 after
grep -l 'TODO' -r src/                      # list files containing a match
zgrep 'ERROR' app.log.3.gz                  # search compressed files
```

**ripgrep (`rg`)** is the modern default for code and large directories: recursive by default, respects `.gitignore`, multithreaded, uses SIMD (Book 16) and is often 5–10× faster than `grep -r`:

```bash
rg -n 'fetchUser\(' --type ts
rg -l 'password' -g '!*.test.*'
rg --json 'ERROR' | jq ...                  # structured output for further processing
```

### Regular expressions you will use

| Pattern | Matches |
|---|---|
| `^` / `$` | Start / end of line |
| `.` | Any character |
| `*`, `+`, `?` | 0 or more, 1 or more (ERE), 0 or 1 (ERE) |
| `{3}`, `{2,5}` | Exact / range counts (ERE) |
| `[0-9]`, `[^,]` | Character class, negated class |
| `(a\|b)` | Alternation (ERE) |
| `\b` | Word boundary (GNU, PCRE) |
| `\d`, `\w`, `\s` | Digit, word char, space — **PCRE only** (`grep -P`, `rg`), not POSIX `grep -E` |

`grep` uses POSIX basic regex by default (`+`, `?`, `|`, `()` need backslashes); `grep -E` uses extended regex; `grep -P` and `rg` use Perl-compatible syntax. Mixing these up is the most common reason a pattern "does not work".

## Cutting, sorting, counting

```bash
cut -d',' -f2,5 users.csv                   # fields 2 and 5 of a simple CSV (no quoted commas)
cut -c1-19 app.log                          # first 19 characters (timestamps)
tr '[:upper:]' '[:lower:]' < words.txt      # character translation
tr -d '\r' < windows.txt > unix.txt         # strip carriage returns
sort -t',' -k3,3n data.csv                  # sort by 3rd field numerically
sort -k5,5hr du_output.txt                  # human sizes (2K, 1G), reverse
sort -u ids.txt                             # sorted unique
uniq -c                                     # count adjacent duplicates (input must be sorted)
paste -sd+ numbers.txt | bc                 # sum a column of numbers
column -t -s',' data.csv                    # pretty table
wc -l                                       # count lines
head -n 20 / tail -n 20 / tail -F app.log   # first/last lines; follow (survives rotation with -F)
comm -12 <(sort a) <(sort b)                # lines common to both files
join -t',' <(sort a.csv) <(sort b.csv)      # relational join on first field
```

The most useful idiom in operations — **"top N by count"**:

```bash
# top 10 client IPs in an Nginx access log
awk '{print $1}' access.log | sort | uniq -c | sort -rn | head -10
  48211 203.0.113.42
   9120 198.51.100.7
   ...
```

For large files, `sort` options matter: `LC_ALL=C sort` (byte comparison, several times faster than locale-aware sorting), `-S 2G` (memory buffer), `--parallel=8`.

## sed: stream editing

`sed` applies editing commands to each line:

```bash
sed 's/foo/bar/' file                # replace first "foo" on each line
sed 's/foo/bar/g' file               # all occurrences
sed -E 's/user=([0-9]+)/user=<\1>/g' # capture groups with extended regex
sed -n '100,200p' big.log            # print only lines 100–200
sed -n '/BEGIN/,/END/p' file         # print ranges between patterns
sed '/^#/d; /^$/d' config            # delete comments and blank lines
sed -i.bak 's/listen 80/listen 8080/' nginx.conf   # edit in place, keep a backup
```

Portability trap: GNU sed (Linux) accepts `sed -i 's/a/b/' f`; BSD sed (macOS) requires `sed -i '' 's/a/b/' f`. Scripts meant for both should write to a temp file and move it, or use `perl -pi -e`.

Choosing a different delimiter avoids escaping slashes: `sed 's|/usr/local|/opt|g'`.

## awk: a small language for columns

`awk` splits each line into fields (`$1`, `$2`, ..., `$NF` is the last; `NF` the count; `NR` the line number) and runs `pattern { action }` rules.

```bash
awk '{print $1, $9}' access.log                       # IP and status code
awk '$9 >= 500' access.log                            # lines where status >= 500
awk -F',' '$3 > 1000 {print $1}' orders.csv           # custom separator
awk '{sum += $10} END {print sum/1024/1024 " MB"}' access.log   # total bytes
awk '{n[$9]++} END {for (s in n) print s, n[s]}' access.log      # count by status
awk 'NR % 1000 == 0' big.txt                          # every 1000th line (sampling)
awk -F'\t' -v OFS=',' '{$1=$1; print}' data.tsv       # TSV → CSV
```

A real incident query: average and p95-ish response time per endpoint from a log with `path=` and `duration_ms=` fields:

```bash
grep -o 'path=[^ ]* .*duration_ms=[0-9]*' app.log \
| awk '{
    split($1, p, "="); split($NF, d, "=");
    sum[p[2]] += d[2]; cnt[p[2]]++
  }
  END { for (k in sum) printf "%-30s %6d req  %8.1f ms avg\n", k, cnt[k], sum[k]/cnt[k] }' \
| sort -k4 -rn | head
```

`awk` handles most column work up to tens of GB. Beyond simple aggregation, switch to a real tool: **DuckDB** can query CSV, JSON and Parquet files with SQL directly (`duckdb -c "select status, count(*) from read_csv_auto('access.csv') group by 1"`), and `miller` (`mlr`) handles CSV/TSV/JSON with named fields correctly (including quoted commas, which `cut` and `awk -F,` do not).

!!! challenge "Checkpoint: answer questions from a log"
    Using an nginx or Apache access log (or a generated one), find with one pipeline each: the top 10 IP addresses by request count, the number of 5xx responses per hour, and the 5 slowest URLs if response time is logged. You are ready to continue if each answer is a single pipeline you can explain stage by stage.

## xargs: turning lines into arguments

```bash
cat urls.txt | xargs -n 1 -P 16 curl -s -o /dev/null -w '%{http_code} %{url}\n'   # 16 parallel requests
git ls-files '*.png' | xargs -d '\n' optipng            # GNU: split on newlines only
docker ps -q --filter status=exited | xargs -r docker rm # -r: do nothing if input is empty
```

Options: `-n N` (arguments per command), `-P N` (parallelism), `-I {}` (placeholder, one command per line), `-0` (NUL-separated input), `-r` (skip if empty, GNU). GNU `parallel` adds progress bars, retries and remote execution.

## jq: JSON on the command line

```bash
curl -s https://api.github.com/repos/nodejs/node | jq '.stargazers_count'
jq '.items[] | {id, name: .full_name}' search.json            # reshape objects
jq -r '.[] | select(.status == "failed") | .id' jobs.json     # filter; -r for raw strings
jq -r '.[] | [.id, .email, .created_at] | @csv' users.json    # JSON → CSV
jq 'map(.amount) | add' payments.json                        # sum
jq 'group_by(.country) | map({country: .[0].country, n: length})' users.json
jq -s 'add' part1.json part2.json                            # slurp several files into one array
jq --arg id "$ID" '.[] | select(.id == $id)' data.json       # pass shell variables safely
```

Structured (JSON) logs make jq the main incident tool:

```bash
# errors per service in the last log file, from JSON lines
jq -r 'select(.level == "error") | .service' app.jsonl | sort | uniq -c | sort -rn
```

Related tools: `yq` (YAML, same syntax — essential for Kubernetes manifests), `gron` (flattens JSON so you can grep paths), `jless`/`fx` (interactive viewers).

## Putting it together: real one-liners

```bash
# 1. Which endpoints returned 5xx between 14:05 and 14:20?
awk '$4 >= "[11/Dec/2026:14:05" && $4 < "[11/Dec/2026:14:20" && $9 >= 500 {print $7}' access.log \
  | sort | uniq -c | sort -rn | head

# 2. Requests per minute (time series) from an access log
awk '{print substr($4, 2, 17)}' access.log | uniq -c

# 3. Largest directories under /var, human-readable
du -xh --max-depth=2 /var 2>/dev/null | sort -rh | head -15

# 4. Which processes have the most open files?
for p in /proc/[0-9]*; do echo "$(ls "$p/fd" 2>/dev/null | wc -l) $(cat "$p/comm" 2>/dev/null)"; done | sort -rn | head

# 5. Find duplicate files by content
find . -type f -print0 | xargs -0 sha256sum | sort | awk 'seen[$1]++ {print $2}'

# 6. Rename *.jpeg to *.jpg safely
for f in *.jpeg; do mv -n -- "$f" "${f%.jpeg}.jpg"; done

# 7. Count unique users who hit /checkout today (JSON logs)
jq -r 'select(.path == "/checkout") | .user_id' app-2026-12-11.jsonl | sort -u | wc -l

# 8. Watch a value change every 2 seconds
watch -n 2 'ss -s | head -3'
```

The `--` in `mv -n -- "$f"` ends option parsing, so a file named `-rf` is treated as a file, not an option.

## Performance on large inputs

| Tip | Why |
|---|---|
| Filter early (`grep`/`rg` first, then `awk`) | Later stages process fewer lines |
| `LC_ALL=C` for `sort`, `grep` on ASCII data | Avoids slow locale handling |
| `rg` over `grep -r` | Parallel, SIMD, skips ignored files |
| `zstdcat`/`pigz -dc` instead of `zcat` | Faster decompression |
| `split` + `xargs -P` or `parallel` | Use all cores for independent chunks |
| DuckDB for repeated, complex queries | Columnar engine, SQL, multithreaded |

## What comes next

One-line pipelines become scripts when they need logic, error handling and reuse. Chapter 3 covers writing Bash scripts that fail loudly, quote correctly and clean up after themselves.

!!! summary "Chapter summary"
    - Unix text tools are composable stream transformations: find/fd → grep/rg → cut/sed/awk → sort/uniq → head.
    - Use `-print0 | xargs -0` or `-exec {} +` for safe file handling; `-P` for parallelism.
    - Know which regex dialect you are using: BRE (grep), ERE (grep -E, sed -E), PCRE (grep -P, rg).
    - `sed` edits streams (beware GNU vs BSD `-i`); `awk` handles columns, filters and aggregation.
    - `sort | uniq -c | sort -rn | head` answers "top N" questions; `jq`/`yq` handle JSON/YAML.
    - For heavy or repeated analysis, use DuckDB or miller rather than stretching awk.

!!! exercise "Exercises"
    1. Download a public Nginx/Apache access log sample. Find the top 10 IPs, the top 10 404 paths, and requests per minute.
    2. Write a one-liner that finds all files over 100 MB modified in the last 7 days and prints them sorted by size.
    3. Using `jq`, convert the GitHub API's list of a repository's issues into a CSV of number, title, author and label names.
    4. Replace a deprecated config key across 200 YAML files with `sed`, keeping backups; then verify with `rg`.
    5. Load a 1 GB CSV in DuckDB and in awk; compare the time to compute a grouped average.

!!! quiz "Quiz"
    1. Why is `find . -name "*.log" | xargs rm` dangerous, and what is the safe form?
    2. Why must input be sorted before `uniq -c`?
    3. Write an `awk` command that sums the 10th column of a file.
    4. Using `jq`, print the `name` of every item in `.items` whose `status` is `"failed"`.
    5. How does `sed -i` behave differently on GNU (Linux) and BSD (macOS)?
