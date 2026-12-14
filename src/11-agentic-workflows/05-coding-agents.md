# Working with AI Coding Agents

## Where we are

Chapter 4 covered long-running agents in general. Coding agents are the most widely used kind: they read a repository, run commands, edit files and iterate on tests. This chapter explains how they work, how to give them context with project memory files, an effective workflow (plan, implement, verify, review), permissions and safety, and the rule that you remain responsible for every line that ships.

Ideas this chapter uses:

- **Repository conventions**: the commands, architecture and style rules of a codebase, usually in a README or a memory file such as `CLAUDE.md`.
- **Tests as verification**: automated tests that tell the agent (and you) whether a change works (Book 02, Chapter 9; Book 05, Chapter 9).
- **Code review**: a second person reading a change before it merges (Book 00, Chapter 10).

## The problem

AI coding agents — Claude Code, Cursor, GitHub Copilot's agent mode, OpenAI Codex, Gemini CLI, Windsurf and others — can read a repository, plan changes, edit many files, run tests and open pull requests. Used well, they multiply what one engineer can do. Used carelessly, they produce large diffs nobody understands, subtle bugs, security holes and code that "works" only for the demo. Your value as an engineer shifts toward **specifying, directing, verifying and owning** the work.

## First principle: you are responsible for every line that ships, regardless of who typed it

The agent is a fast, capable collaborator with no stake in the outcome and limited knowledge of your context. Give it context, constrain it, verify its output, and understand what you merge.

## How coding agents work

Under the hood they are the agent from Chapter 2, with many refinements: tools for search, reading, editing, running commands and the web; permission systems; context management; sub-agents; project memory files; hooks; and integrations (IDE, terminal, GitHub, MCP).

```text
you: goal + context ──► agent: explore → plan → edit → run tests/linters → iterate → summarize
                         ▲                                                 │
                         └──────── your review, feedback, approvals ◄──────┘
```

## Give the agent context: project memory files

Most coding agents read a project instructions file at the start of every session (`CLAUDE.md` for Claude Code, `AGENTS.md` for several other tools; some read both). Put there what a new teammate would need:

```markdown
# Bookly API

## Commands
- Install: `pnpm install`  · Dev: `pnpm dev`  · Test: `pnpm test` (Vitest)  · Lint: `pnpm lint`
- Run one test file: `pnpm test src/orders/orders.test.ts`
- Database: `docker compose up -d db` then `pnpm db:migrate`

## Architecture
- Hono API in src/routes, business logic in src/services, Drizzle schema in src/db/schema.ts
- All money is integer paise; never use floating point for amounts.

## Conventions
- Validate all request bodies with Zod schemas in src/schemas.
- Every route needs an authorization check via `requireUser()` and ownership checks for resources.
- New endpoints need tests for: success, validation error, unauthorized, other user's resource.

## Don't
- Don't edit generated files in src/db/migrations by hand; run `pnpm db:generate`.
- Don't add dependencies without asking.
```

Keep it short, specific and current. Update it whenever you find yourself correcting the agent for the same thing twice.

!!! challenge "Checkpoint: a memory file and a reviewed change"
    Write a project memory file for one of your repositories (commands, architecture, conventions, things not to do), then ask a coding agent to implement a small feature with tests. You are ready to continue if the agent ran the tests itself, and you reviewed the diff line by line and can explain every line before merging.

## An effective workflow

### 1. Explore and plan before coding

For anything non-trivial, ask the agent to read the relevant code and propose a plan **without editing**. Review the plan; correct misunderstandings early, when they are cheap.

```text
Read src/routes/orders.ts, src/services/orders.ts and the order tests. I want to add
partial cancellation (cancel some items in an order). Propose a plan: files to change,
API shape, database changes, edge cases, and tests. Don't write code yet.
```

### 2. Specify clearly

Good task descriptions include the goal, constraints, relevant files, acceptance criteria and how to verify. "Add pagination" is vague; "Add cursor-based pagination to GET /api/orders using created_at + id as the cursor, default limit 20, max 100, matching the pattern in GET /api/books; add tests for first page, next page, last page and invalid cursor" is a spec.

### 3. Give it a way to verify its work

Agents improve dramatically when they can check results: tests, type checking, linters, a running dev server, screenshots of UI. **Test-driven** work suits agents well: write (or have it write) failing tests that capture the requirement, review the tests, then let it implement until they pass.

### 4. Work in small, reviewable increments

Prefer several focused changes over one giant diff. Commit after each verified step so you can roll back easily.

### 5. Review like a senior engineer

| Check | Why |
|---|---|
| Does it solve the actual problem, including edge cases? | Agents optimize for the visible test or example |
| Were tests weakened, skipped or rewritten to pass? | A known failure mode |
| Security: auth checks, input validation, injection, secrets | Agents often miss authorization on new endpoints |
| Unnecessary complexity or new dependencies | Agents may over-engineer or reinvent utilities |
| Consistency with existing patterns | Divergent styles make the codebase harder to maintain |
| Do you understand every change? | You will debug it at 2 a.m. |

### 6. Course-correct early

Interrupt when it heads the wrong way. Point out the mistake and the reason. If a session has gone off track with lots of failed attempts in context, start a fresh session with a better prompt instead of piling on corrections.

## Permissions and safety for coding agents

- Run agents with the **least permissions** needed: allow reading and editing in the project, require approval for commands that touch the network, delete files, push, or deploy.
- Never give agents production credentials. Use development databases and sandboxed environments; run fully autonomous modes only inside containers or VMs without secrets.
- Be careful with content the agent reads from outside (issues, web pages, dependencies' READMEs): it can contain prompt injection. Review what an agent did after it processed untrusted content.
- Use **hooks** (commands that run automatically at certain points, like after each edit or before a tool runs) to enforce formatting, run linters, or block dangerous commands deterministically rather than relying on instructions.

## Agents in CI and team workflows

Coding agents also run without a human at the keyboard:

- **Issue to pull request**: assign an issue to an agent; it opens a PR for human review.
- **Automated code review** comments on pull requests.
- **Maintenance**: dependency upgrades, flaky-test investigation, lint migrations, documentation updates.
- **Headless/SDK mode**: scripts that run an agent with a fixed prompt and restricted tools in CI.

The same rules apply: least-privilege tokens, sandboxed runners, required human review before merge, and budgets.

## Making your repository agent-friendly

Everything that helps a new human engineer helps agents:

- Fast, reliable tests and one-command setup.
- Type checking and linting with clear error messages.
- Consistent structure and naming; small modules.
- Up-to-date README and project instructions file.
- Examples of each pattern (a reference endpoint, a reference component).
- Clear error messages and logs in your own code.

## Learning while using agents

For students and early-career engineers there is a real risk: the agent does the work, and you do not build the skills. Use agents to **learn faster**, not to skip learning:

- Write important pieces yourself first, then compare with the agent's version.
- Ask the agent to explain unfamiliar code and concepts, then verify with documentation.
- Debug without AI first for a fixed time, then use it.
- Always be able to explain every line you submit — interviews and production incidents will test this.

## What comes next

You now know how to build and work with agents. The last chapter covers how to ship them responsibly: choosing platforms, safety controls, evaluating agents (which is harder than evaluating single calls) and observability.

!!! summary "Chapter summary"
    - You own all code you ship; the agent is a fast collaborator that needs context and verification.
    - Maintain a concise project instructions file (CLAUDE.md / AGENTS.md) with commands, architecture, conventions and don'ts.
    - Workflow: explore and plan → clear spec → verifiable checks (tests) → small increments → careful review → early course correction.
    - Least privilege, sandboxes, no production credentials; hooks for deterministic enforcement; beware injected instructions.
    - Agents in CI need the same guardrails and human review.
    - Use agents to accelerate learning, not to replace it.

!!! exercise "Exercises"
    1. Write a CLAUDE.md or AGENTS.md for one of your projects. Ask an agent to add a feature with and without it; compare the results.
    2. Practice test-first with an agent: write failing tests for a small feature, review them, then let the agent implement.
    3. Review a 300-line agent-generated diff using the review table above and list every issue you find.

!!! quiz "Quiz"
    1. A coding agent's change passes all tests but deletes a test to do so. What process step catches this, and how do you prevent it?
    2. Why should a coding agent run with permission prompts or a sandbox rather than unrestricted access to your machine?
    3. What belongs in a project memory file, and what does not?
    4. You ask an agent to "improve performance". What should you do instead, and why?
    5. An agent-written pull request is 2,500 lines. What should you do before reviewing it?
