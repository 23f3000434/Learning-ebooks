# Your Developer Setup and the Debugging Mindset

## Where we are

Chapters 9 and 10 gave you the terminal and Git. This chapter completes your toolkit (editor, runtimes, Docker, browser tools) and, more importantly, gives you a repeatable method for debugging. Every later book assumes you can reproduce a problem, form a hypothesis and test it, rather than changing code at random.

Ideas this chapter uses:

- **Runtime**: the program that runs your code, such as Node.js for JavaScript or the Python interpreter (Chapter 2).
- **Container**: a packaged, isolated environment for running a program with its dependencies; Docker is the common tool (Book 08 explains how it works).
- **Stack trace**: the list of function calls that were active when an error happened, printed with the error.

## Setting up your machine (2026)

You need surprisingly little. Install:

| Tool | Why | How |
|---|---|---|
| **A code editor** | Write code | VS Code (free), Cursor/Windsurf/Zed (AI-native editors), or JetBrains IDEs |
| **Git** | Version control | macOS: `xcode-select --install` or `brew install git`; Ubuntu: `apt install git` |
| **Node.js (LTS)** | Run JavaScript/TypeScript outside the browser | Use a version manager: `fnm`, `nvm`, or `mise` |
| **A JS package manager** | Install libraries | `npm` comes with Node; `pnpm` is faster and stricter; `bun` is an all-in-one alternative runtime |
| **Python 3.12+** | AI work, scripts | Use `uv` (fast Python package and project manager) |
| **Docker** | Run databases and services in containers | Docker Desktop, OrbStack (macOS), or Docker Engine (Linux) |
| **A modern browser** | Develop and debug frontend | Chrome or Firefox with DevTools |
| **An API client** | Test APIs | `curl`, Bruno, Postman, or the VS Code REST Client |
| **A terminal** | Everything | macOS: iTerm2/Ghostty/Warp or built-in; Windows: WSL + Windows Terminal |

!!! tip "Use version managers"
    Different projects need different Node or Python versions. Version managers (`fnm`, `mise`, `uv`) let you switch per project, usually via a file like `.nvmrc`, `.node-version`, `.python-version` or `mise.toml`.

### Your first check

```bash
git --version
node --version
npm --version
python3 --version
docker --version
```

### Running a database without installing it

```bash
docker run --name pg -e POSTGRES_PASSWORD=dev -p 5432:5432 -d postgres:17
docker run --name redis -p 6379:6379 -d redis:7
```

Now PostgreSQL is on `localhost:5432` and Redis on `localhost:6379`. Delete them anytime with `docker rm -f pg redis`. (Docker is explained fully in Book 08.)

## Editor essentials

Learn these early; they multiply your speed:

- **Go to definition** (F12 / Cmd+Click) and **find all references**.
- **Rename symbol** (F2) — renames safely everywhere.
- **Multi-cursor** editing.
- **Command palette** (Cmd/Ctrl+Shift+P).
- **Integrated terminal** and **debugger**.
- Extensions: ESLint, Prettier, GitLens, Docker, your language's official extension, an AI assistant.
- **Format on save** with Prettier (JS/TS) or Ruff (Python). Never argue about formatting again.

## How to read documentation

Beginners search for tutorials. Professionals read **official documentation**. Order of trust:

1. Official docs (MDN for web, nodejs.org, react.dev, postgresql.org, docs.aws.amazon.com).
2. The library's source code and its tests.
3. GitHub issues of the library (someone had your bug).
4. Reputable blogs and talks.
5. Random answers (check the date! a 2017 answer may be wrong in 2026).

When reading docs: read the **"Getting Started"** fully, skim the **API reference** to know what exists, and read **"Concepts"/"Guides"** pages when you need depth.

!!! challenge "Checkpoint: install and verify"
    Install your editor, Git, Node.js (via a version manager) and Python, then verify each with `--version`. Run `docker run --rm hello-world` if you installed Docker. In your editor, set a breakpoint in a small script and step through it. You are ready to continue if you can show a variable's value at the breakpoint without adding a print statement.

## The debugging mindset

Bugs are not bad luck. Every bug has a cause, and the cause can be found by a method. **Debugging is the scientific method applied to code.**

### The debugging method

1. **Reproduce it.** Find exact steps that make the bug happen every time. If you cannot reproduce it, you cannot know you fixed it.
2. **Read the error message. Fully.** Including the stack trace. Most beginners skip this. The error usually tells you the file, line number and what went wrong.
3. **Form a hypothesis.** "I think `user` is undefined because the API returns `data.user`, not `user`."
4. **Test the hypothesis** with the smallest experiment: a `console.log`, a breakpoint, a test.
5. **Narrow down.** If unsure where, use **binary search**: check the middle of the code path. Is the data correct there? Then the bug is later; if not, earlier. Repeat.
6. **Fix the cause, not the symptom.** Adding `if (x) ...` to hide an error is not a fix if `x` should never be missing.
7. **Add a test** so the bug never returns (a "regression test").
8. **Ask: where else might this bug exist?**

### Reading a stack trace

```text
TypeError: Cannot read properties of undefined (reading 'name')
    at formatUser (/app/src/utils/format.js:12:23)
    at getProfile (/app/src/routes/profile.js:30:10)
    at Layer.handle (/app/node_modules/express/lib/router/layer.js:95:5)
```

Read from the top: the error type and message, then the **first line that is your code** (`format.js` line 12, column 23). Lines from `node_modules` are usually not where the bug is. Something passed `undefined` into `formatUser` — look at `profile.js` line 30.

### Tools

- **console.log / print** — fine, but remove them after.
- **Debugger with breakpoints** — pause the program, inspect every variable, step line by line. In browsers: DevTools → Sources. In VS Code: the Run & Debug panel. In Node: `node --inspect`.
- **Network tab** — is the request what you think? Is the response what you think?
- **Logs** — on servers, logs are your eyes (Book 08).
- **git bisect** — when "it worked last week", Git can binary-search through commits to find the one that broke it:

```bash
git bisect start
git bisect bad              # current commit is broken
git bisect good v1.4.0      # this old version worked
# git checks out a middle commit; you test and say:
git bisect good   # or   git bisect bad
# ...repeat until Git names the guilty commit
git bisect reset
```

### Rubber duck debugging

Explain the problem out loud, line by line, to someone — or to a rubber duck. Very often you find the bug halfway through explaining. It works because explaining forces you to check assumptions you were skipping.

### How to ask for help well

A good question gets a fast answer. Include:

1. What you are trying to do (the goal).
2. What you expected to happen.
3. What actually happened (exact error, copy-pasted, not a screenshot of text).
4. The smallest code that reproduces it (a **minimal reproducible example**).
5. What you already tried.
6. Versions (OS, Node, library versions).

## What comes next

You now have tools and a debugging method. The last technical foundation is about making programs fast at the level of the code itself: choosing data structures and algorithms whose cost grows slowly as data grows. Chapter 12 covers the practical core of that.

!!! summary "Chapter summary"
    - Install: editor, Git, Node (via version manager), Python (via uv), Docker, browser, API client.
    - Use Docker to run databases locally.
    - Trust official docs first; check dates on answers.
    - Debug with a method: reproduce → read error → hypothesize → test → narrow down → fix cause → add test.
    - Learn breakpoints, the Network tab, and git bisect.
    - Ask for help with goal, expected, actual, minimal example, and what you tried.

!!! exercise "Exercises"
    1. Install everything in the table and run the version checks.
    2. Start PostgreSQL in Docker and connect to it using `docker exec -it pg psql -U postgres`. Run `SELECT version();`.
    3. Write a small JS function with a bug, set a breakpoint in VS Code, and step through it.
    4. Take a bug you had recently and write a "good question" about it using the 6-point template.

!!! quiz "Quiz"
    1. Put these debugging steps in the right order: form a hypothesis, read the error message fully, add a regression test, reproduce the bug, fix the cause, narrow down the location.
    2. A stack trace has 25 lines; the top 18 are inside libraries in `node_modules`. Which line should you read first, and why?
    3. A test fails in about 1 of 20 runs. After your fix it passes 20 times in a row. How confident should you be? How many consecutive passes would give about 95% confidence that the failure rate is now below 5%?
    4. A bug happens only with one customer's large data file. Describe how you would build a minimal reproducible example.
    5. Why should a bug fix usually include a new test, even when the fix is one line?
