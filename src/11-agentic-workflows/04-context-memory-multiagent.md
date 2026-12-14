# Context, Memory, Long-Running Tasks and Multi-Agent Systems

## Where we are

Chapter 3 gave agents good tools and skills. As tasks grow longer, the context window fills with tool results and old turns, the model loses focus and costs rise. This chapter covers context management (compaction, clearing tool results, structured notes), memory across sessions, long-running and multi-session tasks, sub-agents for focused subtasks and multi-agent systems.

Ideas this chapter uses:

- **Context window**: the token limit of one request; everything the model considers must fit (Book 10, Chapter 1).
- **Compaction**: replacing older conversation content with a summary to free space.
- **Sub-agent**: a separate agent run with its own fresh context, given a narrow task and returning only a result.

## The problem

Simple agents finish in a few minutes. Real tasks — refactoring a codebase, researching a market, processing hundreds of documents — can take hours and millions of tokens. The conversation grows with every tool result until it fills the context window, costs climb, and quality drops as the window fills with stale details. Work may also need to continue across sessions or days. This chapter covers how to keep agents effective over long horizons.

## First principle: context is a scarce resource — keep the smallest set of high-signal tokens in the window

The model can only reason over what is in its context. Every token there competes for attention and costs money on every subsequent step (the whole history is resent). Good long-running agents **curate** their context continuously.

## Techniques for managing context

### 1. Keep tool outputs lean

The biggest source of bloat is tool results. Return summaries, paginate, truncate with notes, and let the agent ask for more detail when needed (Chapter 3).

### 2. Clear old tool results

Once the agent has read a file and made its edit, the full file content from step 5 is rarely needed at step 60. Replace old tool results with a placeholder ("[file content removed — re-read if needed]"). Some APIs provide **context editing** features that do this automatically.

### 3. Compaction (summarizing history)

When the context approaches a threshold, summarize the conversation so far — decisions made, files changed, open problems, next steps — and continue from the summary. Providers increasingly offer **server-side compaction** that does this automatically. A good summary preserves:

- the original goal and constraints
- what has been done and verified
- key facts discovered (file locations, root causes)
- unresolved issues and the plan

### 4. External memory (note-taking)

Let the agent write notes to files or a memory store and read them back later — like an engineer keeping a work log. This survives compaction and even new sessions.

```text
/memory/progress.md
- Goal: migrate all 37 API handlers from Express to Hono
- Done (22/37): users/*, orders/*, auth/login ... (tests pass)
- Known issue: multipart upload handler needs hono/body-limit — see notes/upload.md
- Next: payments/* (careful: webhook signature verification)
```

Provider memory tools and agent platforms offer persistent memory stores; the simplest version is a file the agent is instructed to maintain.

### 5. Just-in-time retrieval

Instead of loading everything up front, give the agent lightweight references (file paths, URLs, IDs) and tools to load details when needed — the way a person uses a file system and search rather than memorizing everything. Coding agents use `search` and `read_file` rather than having the whole repository pasted in.

## Long-running and multi-session tasks

For tasks that span many context windows or sessions:

1. **Make progress durable**: a progress file, a task list (with status), and Git commits after each verified unit of work.
2. **Start each session by orienting**: read the progress file, check `git log`, run the tests, then continue.
3. **Work in verifiable increments**: one feature or file at a time, tested before moving on.
4. **Keep a test suite or checklist as the definition of done**, so a fresh session can tell what remains.

```text
Session 1: write plan + task list (37 handlers) → migrate 8 → commit → update progress.md
Session 2: read progress.md + git log → run tests → migrate 10 more → commit → update
...
Session 5: all tasks done → full test suite → final report
```

### Durable execution for production agents

When agents run inside your backend (processing documents overnight, multi-hour research), treat them like long-running jobs (Book 06): run them in a queue or a **durable execution** engine (Temporal, Inngest, AWS Step Functions, or platform-provided sessions) so that a crash or deployment resumes the work instead of restarting it, with each step's result persisted.

!!! challenge "Checkpoint: survive a long task"
    Give an agent a task that needs more context than fits in one window (for example, review 40 files and produce a report). Add a notes file the agent writes progress to, and clear old tool results. You are ready to continue if the agent completes the task, and restarting it mid-way lets it continue from the notes without redoing work.

## Sub-agents

A **sub-agent** is a separate model conversation started by the main agent for a focused subtask. It has its own fresh context, does the work (possibly reading dozens of files), and returns only a short result.

```text
main agent (context stays clean)
  ├─► sub-agent: "Find every place we parse dates; return file:line list"     → 14 locations
  ├─► sub-agent: "Read the payments module; summarize how refunds work"        → 1-page summary
  └─► uses both short results to plan the change
```

Benefits: the main agent's context does not fill with search noise; subtasks can run in parallel; sub-agents can use a cheaper model or lower effort. Costs: more total tokens, and information lost in the summary handoff.

## Multi-agent systems

Multi-agent systems split work among several agents with different roles, tools or contexts.

| Architecture | Description | Use when |
|---|---|---|
| **Orchestrator–workers** | A lead agent plans and delegates to workers, then synthesizes | Broad research; many independent items |
| **Pipeline** | Agents in sequence (researcher → writer → reviewer) | Clear stages with handoffs |
| **Peer review / debate** | Independent agents critique each other | High-stakes analysis where errors are costly |

A well-known example is multi-agent research: a lead agent decomposes the question, spawns several researcher agents that search in parallel, each returns condensed findings, and the lead writes the report with citations. Such systems can outperform a single agent on broad research — at several times the token cost.

### When multi-agent systems are worth it

- The work is **parallelizable** (many independent sources, files or records).
- Subtasks need **more context than one window** can hold.
- Subtasks benefit from **different tools or instructions**.

Avoid them when tasks are tightly coupled (most coding changes, where every part depends on the others), when one agent fits the task comfortably, or when the extra cost is not justified.

### Making multi-agent systems work

- Give each sub-agent a **complete brief**: objective, output format, tools to use, boundaries, and what *not* to do (to avoid duplicated work).
- Scale effort to the task: simple fact-finding needs one agent and a few tool calls; broad research may need many.
- Have workers write large outputs to files or storage and return references, not huge texts.
- Trace everything: debugging requires seeing every agent's steps.
- Set budgets per agent and for the whole run.

## What comes next

Context management makes long tasks possible. The most common long-running agents today are coding agents. Chapter 5 covers how they work and how to work with them effectively and safely.

!!! summary "Chapter summary"
    - Context is scarce: keep tool outputs lean, clear stale results, compact history, take notes, retrieve just in time.
    - Long tasks need durable progress: progress files, task lists, commits, tests as definition of done; durable execution in production.
    - Sub-agents keep the main context clean and run in parallel, at extra token cost.
    - Multi-agent systems help for parallel, broad, context-heavy work; avoid them for tightly coupled tasks. Brief workers completely and budget everything.

!!! exercise "Exercises"
    1. Add a `write_notes` / `read_notes` tool to your repository agent and give it a task requiring more than 50 steps. Compare runs with and without notes.
    2. Implement automatic clearing of tool results older than 20 steps and measure token usage on the same task.
    3. Build a two-level research system: a lead agent that spawns three parallel researcher calls with web search and combines their findings with citations. Compare quality and cost with a single agent.

!!! quiz "Quiz"
    1. An agent's context is 70% old tool outputs. What should be removed or summarised, and what must be kept?
    2. Why can a sub-agent improve both quality and cost for searching a large codebase?
    3. What should be stored in long-term memory for a personal assistant agent, and what should not?
    4. A multi-agent research system produces duplicate work and contradictory findings. Name two design fixes.
    5. Why is a plain progress file (for example `progress.md`) often more reliable than relying on the model's memory of earlier turns?
