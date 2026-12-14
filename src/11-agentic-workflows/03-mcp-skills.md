# MCP Servers, Skills and Tool Design for Agents

## Where we are

Chapter 2 wrote tools directly into one agent. This chapter makes integrations reusable and agents more capable: the Model Context Protocol (introduced in Book 10, Chapter 4) packages tools and resources as standard servers, careful tool design makes agents choose and use tools correctly, and skills package procedural knowledge that loads only when needed.

Ideas this chapter uses:

- **Protocol**: an agreed message format between programs (Book 00, Chapter 4); MCP uses JSON-RPC messages.
- **Tool description**: the name, description and input schema the model reads to decide when and how to call a tool.
- **Progressive disclosure**: showing only a short summary first and loading details only when they are needed, to save context.

## The problem

Each agent needs tools for GitHub, databases, Slack, documents, browsers and internal APIs. If every application implements every integration itself, there are N apps × M services integrations to build and maintain. Agents also need **procedural knowledge** — how *your* team deploys, writes reports or reviews code — that does not fit in a short system prompt. **MCP** solves the integration problem; **skills** package procedural knowledge.

## First principle: write integrations once as standard servers; load knowledge only when needed

## The Model Context Protocol (MCP)

MCP is an open protocol (introduced by Anthropic in 2024 and now widely adopted across AI applications and IDEs) that standardizes how AI applications connect to external tools and data.

```text
┌──────────── host application (Claude apps, Claude Code, IDEs, your agent) ─────────────┐
│   MCP client ◄────────►  MCP server "github"     tools: search_issues, create_pr ...     │
│   MCP client ◄────────►  MCP server "postgres"   tools: query; resources: schema        │
│   MCP client ◄────────►  MCP server "bookly"     tools: get_order, search_books          │
└──────────────────────────────────────────────────────────────────────────────────────────┘
```

| Concept | Meaning |
|---|---|
| **Host** | The AI application the user interacts with |
| **Client** | The connection the host keeps to one server |
| **Server** | A program exposing capabilities over MCP |
| **Tools** | Functions the model can call (most used) |
| **Resources** | Data the application can read and put into context (files, records, schemas) |
| **Prompts** | Reusable prompt templates the user can invoke |
| **Transports** | **stdio** (server runs as a local subprocess) or **Streamable HTTP** (remote server over HTTPS) |
| **Authorization** | Remote servers use OAuth 2.1 so users grant scoped access without sharing passwords |

## Building an MCP server in TypeScript

```bash
npm install @modelcontextprotocol/sdk zod
```

```typescript
// bookly-mcp/src/server.ts
import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";
import { findOrder, searchCatalog } from "./data.js";

const server = new McpServer({ name: "bookly", version: "1.0.0" });

server.registerTool(
  "get_order",
  {
    title: "Get order",
    description: "Look up a Bookly order by ID (format B-1234). Returns status, items, carrier and ETA.",
    inputSchema: { orderId: z.string().regex(/^B-\d+$/).describe("Order ID, e.g. B-1043") },
  },
  async ({ orderId }) => {
    const order = await findOrder(orderId);
    if (!order) return { content: [{ type: "text", text: `No order ${orderId} found.` }], isError: true };
    return { content: [{ type: "text", text: JSON.stringify(order) }] };
  },
);

server.registerTool(
  "search_books",
  {
    title: "Search books",
    description: "Search the catalog by title, author or topic. Returns up to 10 books with price in INR.",
    inputSchema: { query: z.string(), maxPrice: z.number().optional() },
  },
  async ({ query, maxPrice }) => ({
    content: [{ type: "text", text: JSON.stringify(await searchCatalog(query, maxPrice)) }],
  }),
);

await server.connect(new StdioServerTransport());
```

Connect it to a host. For example, in Claude Code:

```bash
claude mcp add bookly -- node /path/to/bookly-mcp/dist/server.js
```

Test servers with the **MCP Inspector** (`npx @modelcontextprotocol/inspector node dist/server.js`), which lets you list and call tools by hand. The SDK evolves quickly; check its documentation for the current API when you build.

### Local vs remote servers

| | stdio (local) | Streamable HTTP (remote) |
|---|---|---|
| Runs | On the user's machine as a subprocess | On your servers |
| Good for | Developer tools, local files, CLIs | SaaS integrations, shared company tools, many users |
| Auth | Inherits local environment (be careful what it can access) | OAuth 2.1 per user; scoped tokens |
| Ops | Users install and update it | You deploy, monitor, rate-limit it like any API |

### MCP security

- An MCP server runs with the credentials you give it: apply **least privilege** (read-only database user, scoped API tokens).
- Install servers only from trusted sources; pin versions; review what tools they expose.
- Tool descriptions and tool outputs are **untrusted input** to the model: a malicious server or a malicious document returned by a legitimate server can contain prompt injection.
- Remote servers: validate OAuth tokens and audiences, enforce per-user authorization in every tool, rate-limit, log.
- Hosts should show users which tools are being called and ask for confirmation on sensitive ones.

!!! challenge "Checkpoint: an MCP server"
    Build an MCP server in TypeScript exposing two tools for a notes folder (`search_notes(query)` and `read_note(id)`), connect it to an MCP client, and ask questions that need both tools. You are ready to continue if the client discovers the tools without code changes on the client side and the model chooses the right tool for each question.

## Designing tools for agents (the agent–computer interface)

Tools are the user interface of your agent. Invest in them as much as you would in a UI for humans.

| Principle | Bad | Good |
|---|---|---|
| Match tasks, not API endpoints | `list_users`, `list_events`, `create_event` used together for every scheduling task | `schedule_meeting(attendees, duration, window)` that finds a slot and books it |
| Return meaningful fields | Internal UUIDs and 40 columns | Names, human-readable IDs, the 6 relevant fields |
| Control output size | Returns 5,000 log lines | Pagination, filters, `max_results`, truncation with a note ("showing 100 of 5,231; refine the query") |
| Helpful errors | `Error 400` | "date must be YYYY-MM-DD; you sent 11/12/2026" |
| Prevent mistakes by design | `path` accepted relative to an unknown working directory | Absolute paths required; or paths always relative to the repo root, stated in the description |
| Namespacing | `search` in five servers | `github_search_issues`, `docs_search` |
| Describe like onboarding a new colleague | "Gets data" | What it does, when to use it, input formats, what it returns, limits |

Test tools the way you test prompts: run the agent on realistic tasks, read the traces, and improve descriptions, names and outputs where the model struggles.

## Agent Skills: packaged procedural knowledge

A **skill** is a folder containing instructions (and optionally scripts and reference files) that teaches an agent how to do a particular kind of task. The key idea is **progressive disclosure**: the agent sees only each skill's short name and description up front; it loads the full instructions only when a task needs them, and reads extra files or runs scripts only when necessary. Hundreds of skills can be available without filling the context window.

```text
.claude/skills/release-notes/
├── SKILL.md              ← name + description (always visible) and instructions (loaded on demand)
├── template.md           ← loaded only if SKILL.md tells the agent to read it
└── scripts/
    └── collect_prs.sh    ← run by the agent, output used as input
```

```markdown
---
name: release-notes
description: Write release notes for a new version from merged pull requests. Use when asked to prepare release notes or a changelog entry.
---

# Writing release notes

1. Run `scripts/collect_prs.sh <previous-tag>` to list merged PRs since the last release.
2. Group changes into: New features, Improvements, Bug fixes, Breaking changes.
3. Write for customers, not developers: describe the benefit, not the implementation.
4. Breaking changes go first, each with a migration step.
5. Follow the structure in `template.md`.
```

Skills are supported by Claude apps, Claude Code, the Claude API and agent platforms, and the format is an open standard other tools have adopted. They are a good way to share team practices with both humans and agents.

| Mechanism | Best for |
|---|---|
| **System prompt** | Always-relevant identity, rules and context |
| **Tools / MCP** | Actions and live data |
| **Skills** | Procedures, templates and scripts needed for some tasks |
| **RAG / search** | Large knowledge bases |

## What comes next

With good tools and skills, agents can take on longer tasks. Long tasks run into the limit of the context window and lose track of earlier work. Chapter 4 covers context management, memory, long-running tasks and multi-agent systems.

!!! summary "Chapter summary"
    - MCP standardizes how AI applications connect to tools, resources and prompts via servers (stdio locally, Streamable HTTP with OAuth remotely).
    - Build servers with the MCP SDK; test with the Inspector; apply least privilege and treat tool output as untrusted.
    - Design agent tools around tasks, with meaningful, size-controlled outputs, helpful errors and clear descriptions.
    - Skills package procedures and scripts with progressive disclosure so agents load knowledge only when needed.

!!! exercise "Exercises"
    1. Build the Bookly MCP server, connect it to an MCP-capable host, and ask questions that require both tools.
    2. Turn a REST API you know into an MCP server with three task-oriented tools (not one tool per endpoint).
    3. Write a skill for a procedure you repeat (writing a weekly report, preparing a lab record, reviewing a pull request) and test it with an agent.

!!! quiz "Quiz"
    1. Two tools are named `get_data` and `fetch_info`. Why is this a problem, and how would you redesign them?
    2. A tool takes a `format` parameter that must be "json" or "csv" and fails silently on other values. Improve its schema and error behaviour.
    3. Why do skills load their full instructions only when relevant, rather than putting everything in the system prompt?
    4. An MCP server for a database exposes `run_sql(query)`. What risks does that create, and what would you expose instead?
    5. How do you test whether a tool description is good?
