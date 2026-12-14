# Building an Agent from Scratch

## Where we are

Chapter 1 decided when to use an agent. This chapter builds one from scratch so that every part is visible: the tools and their safe implementations, the system prompt that defines the task, a loop with step, time and cost limits, sandboxing for code execution, human approval for risky actions, and logging to watch it work. It uses the tool loop from Book 10, Chapter 4 and the security principles of Book 09, Chapter 7.

Ideas this chapter uses:

- **Sandbox**: an isolated environment (container or VM with limited network and file access) where untrusted code can run without harming the host (Book 17, Chapter 8 explains the isolation).
- **Budget**: a hard limit on steps, tokens, time or money that stops a runaway loop.
- **Human-in-the-loop**: requiring a person to approve certain actions before they run.

## The problem

Frameworks and platforms hide the agent loop. To design, debug and secure agents, you should build one yourself at least once. In this chapter we build a small **repository assistant**: given a goal like "find why the `formatPrice` test fails and fix it", it explores files, reads code, runs tests in a sandbox, edits files and reports what it did.

## First principle: an agent = model + tools + loop + limits + a clear task

Everything else (memory, sub-agents, planning) is an extension of these five parts.

## Part 1: The tools

Small, well-described tools that the model can combine:

```typescript
// agent/tools.ts
import Anthropic from "@anthropic-ai/sdk";

export const tools: Anthropic.Tool[] = [
  {
    name: "list_files",
    description: "List files under a directory of the repository (relative path). Skips node_modules and .git. Use to explore the project structure.",
    input_schema: { type: "object", properties: { dir: { type: "string" } }, required: ["dir"], additionalProperties: false },
  },
  {
    name: "read_file",
    description: "Read a text file (relative path). Returns content with line numbers. Files over 2,000 lines are truncated; use start_line to read further.",
    input_schema: {
      type: "object",
      properties: { path: { type: "string" }, start_line: { type: "integer" } },
      required: ["path"], additionalProperties: false,
    },
  },
  {
    name: "search",
    description: "Search file contents with a regular expression (like grep). Returns matching lines as path:line: text, maximum 100 matches.",
    input_schema: { type: "object", properties: { pattern: { type: "string" } }, required: ["pattern"], additionalProperties: false },
  },
  {
    name: "edit_file",
    description: "Replace an exact, unique snippet of text in a file with new text. old_text must appear exactly once; include surrounding lines to make it unique. To create a file, use an empty old_text and a new path.",
    input_schema: {
      type: "object",
      properties: { path: { type: "string" }, old_text: { type: "string" }, new_text: { type: "string" } },
      required: ["path", "old_text", "new_text"], additionalProperties: false,
    },
  },
  {
    name: "run_tests",
    description: "Run the project's test suite (npm test) in a sandbox, optionally filtered by a test name pattern. Returns exit code and the last 200 lines of output.",
    input_schema: { type: "object", properties: { filter: { type: "string" } }, additionalProperties: false },
  },
];
```

Notice the design choices: an **exact-replacement** edit tool (more reliable than asking the model to rewrite whole files or produce line-number diffs), outputs bounded in size, and descriptions that say when and how to use each tool.

## Part 2: Implementing tools safely

```typescript
// agent/execute.ts
import fs from "node:fs/promises";
import path from "node:path";
import { execFile } from "node:child_process";
import { promisify } from "node:util";
const run = promisify(execFile);

const ROOT = path.resolve(process.env.REPO_DIR!);

function safePath(rel: string): string {
  const full = path.resolve(ROOT, rel);
  if (full !== ROOT && !full.startsWith(ROOT + path.sep)) throw new Error("Path outside repository");  // block ../ escapes
  return full;
}

export async function execute(name: string, input: any): Promise<string> {
  switch (name) {
    case "read_file": {
      const lines = (await fs.readFile(safePath(input.path), "utf8")).split("\n");
      const start = Math.max(1, input.start_line ?? 1);
      return lines.slice(start - 1, start - 1 + 2000).map((l, i) => `${start + i}\t${l}`).join("\n");
    }
    case "edit_file": {
      const file = safePath(input.path);
      if (input.old_text === "") { await fs.writeFile(file, input.new_text, { flag: "wx" }); return "Created."; }
      const text = await fs.readFile(file, "utf8");
      const count = text.split(input.old_text).length - 1;
      if (count !== 1) return `Error: old_text found ${count} times; it must match exactly once.`;
      await fs.writeFile(file, text.replace(input.old_text, () => input.new_text));
      return "Edited.";
    }
    case "run_tests": {
      // runs inside a container with no network and no secrets (see Part 5)
      const args = ["exec", "agent-sandbox", "npm", "test", "--", ...(input.filter ? ["-t", input.filter] : [])];
      try {
        const { stdout, stderr } = await run("docker", args, { timeout: 120_000, maxBuffer: 10_000_000 });
        return `exit 0\n${tail(stdout + stderr, 200)}`;
      } catch (e: any) {
        return `exit ${e.code ?? "?"}\n${tail((e.stdout ?? "") + (e.stderr ?? ""), 200)}`;
      }
    }
    // list_files and search: similar, with limits on output size
    default:
      return `Error: unknown tool ${name}`;
  }
}
```

Tool errors are returned as text, not thrown, so the model can read them and adapt ("found 2 times — include more context").

## Part 3: The system prompt

```text
You are a careful software engineer working in a TypeScript repository.

Goal: complete the user's task with the smallest correct change.

How to work:
1. Explore before editing: find the relevant files and read them.
2. Reproduce the problem (for bugs, run the relevant test first).
3. Make focused edits. Do not change unrelated code or formatting.
4. Run the tests again to verify. If they fail, read the output and fix.
5. Stop when the task is done and tests pass, or when you are blocked.

Rules:
- Never modify test expectations to make a test pass unless the task says the test is wrong.
  (Tests describe intended behavior; changing them hides bugs.)
- If the task is ambiguous or needs a decision from the user, stop and ask.

When you finish, reply with: what was wrong, what you changed (files), and test results.
```

## Part 4: The loop with limits

```typescript
// agent/run.ts
import Anthropic from "@anthropic-ai/sdk";
import { client, MODEL } from "../llm";
import { tools } from "./tools";
import { execute } from "./execute";

type Limits = { maxSteps: number; maxTokens: number };

export async function runAgent(task: string, limits: Limits = { maxSteps: 40, maxTokens: 2_000_000 }) {
  const messages: Anthropic.MessageParam[] = [{ role: "user", content: task }];
  let tokensUsed = 0;

  for (let step = 1; step <= limits.maxSteps; step++) {
    const response = await client.messages.create({
      model: MODEL, max_tokens: 16000, system: SYSTEM_PROMPT, tools, messages,
      output_config: { effort: "high" },
    });
    tokensUsed += response.usage.input_tokens + response.usage.output_tokens;
    messages.push({ role: "assistant", content: response.content });
    log(step, response);                                         // trace every step

    if (response.stop_reason !== "tool_use") {
      return { status: "finished", stop: response.stop_reason, messages, tokensUsed };
    }
    if (tokensUsed > limits.maxTokens) {
      return { status: "budget_exceeded", messages, tokensUsed };
    }

    const calls = response.content.filter((b): b is Anthropic.ToolUseBlock => b.type === "tool_use");
    const results = await Promise.all(calls.map(async (call) => ({
      type: "tool_result" as const,
      tool_use_id: call.id,
      content: await execute(call.name, call.input),
    })));
    messages.push({ role: "user", content: results });
  }
  return { status: "step_limit", messages, tokensUsed };
}
```

Every exit is explicit: finished, budget exceeded, or step limit. The caller decides what to show the user in each case.

!!! challenge "Checkpoint: limits that hold"
    Build a small agent with `read_file`, `list_files` and `run_tests` tools on a toy repository, with a maximum of 15 steps and a token budget. Give it an impossible task. You are ready to continue if it stops at the limit with a clear message, and every tool call and result is in your log.

## Part 5: Sandboxing

An agent that runs code can do anything that code can do. Assume it will eventually run something harmful — because of a model mistake or because a file it read contained malicious instructions.

| Control | How |
|---|---|
| **Isolation** | Run commands in a container or microVM, not on your machine or server |
| **No secrets** | No cloud credentials, SSH keys or production `.env` inside the sandbox |
| **Network** | Disabled, or an egress allow-list (package registry only) |
| **Filesystem** | Only the working copy of the repository; path checks in file tools |
| **Resources** | CPU, memory and time limits; kill runaway processes |
| **Disposable** | Fresh sandbox per task; changes leave only as a reviewed diff or pull request |

```bash
# a minimal sandbox: repository mounted, no network, limited resources, non-root
docker run -d --name agent-sandbox --network none --memory 2g --cpus 2 \
  --user 1000:1000 -v "$REPO_DIR":/work -w /work node:22-slim sleep infinity
```

## Part 6: Human-in-the-loop

Decide which actions need approval:

```typescript
const NEEDS_APPROVAL = new Set(["edit_file"]);       // or: run_command, send_email, deploy...

for (const call of calls) {
  if (NEEDS_APPROVAL.has(call.name) && !(await askUser(describe(call)))) {
    results.push({ type: "tool_result", tool_use_id: call.id, content: "The user declined this action.", is_error: true });
    continue;
  }
  // ...execute
}
```

Common designs: approve the **plan** before execution; approve each **risky** action; or let the agent work freely in a sandbox and approve the **final diff** (pull request review). The last option gives the best balance for coding agents.

## Part 7: Watching it work

Print or store a trace for every step: the model's text, each tool call with inputs, a summary of each result, tokens and time. Reading traces is how you improve agents: you will see it searching for the wrong thing, misreading a tool's output, or looping. Most fixes are better tool descriptions, better error messages and clearer instructions.

```text
step 1  search("formatPrice")                → 4 matches (src/money.ts, test/money.test.ts ...)
step 2  read_file("src/money.ts")            → 58 lines
step 3  run_tests(filter="formatPrice")      → exit 1: expected "₹1,299.00" got "₹1299.00"
step 4  edit_file("src/money.ts", ...)       → Edited.
step 5  run_tests(filter="formatPrice")      → exit 0
step 6  final answer (412 tokens)            total: 6 steps, 48k tokens, 41 s
```

## What comes next

Your agent's tools were written for it directly. Real agents need many integrations (issue trackers, databases, file stores) and specialised knowledge. Chapter 3 covers MCP servers, skills, and how to design tools that agents use well.

!!! summary "Chapter summary"
    - An agent is model + tools + loop + limits + a clear task.
    - Design small, well-described tools with bounded outputs; return errors as text the model can act on.
    - Validate and confine every tool input (paths, commands); run code in disposable sandboxes without secrets or network.
    - Write the system prompt as a working method with rules and reasons and a clear definition of done.
    - Make every exit explicit: finished, budget exceeded, step limit, blocked.
    - Add human approval for risky actions or review the final diff; read traces to improve.

!!! exercise "Exercises"
    1. Build this repository agent and give it three real bugs (seed them in a small project). Record steps and tokens for each.
    2. Remove the "never modify tests" rule and see whether the agent ever "fixes" a test by changing the expectation. What does that teach you about rules with reasons?
    3. Add a `plan` phase: the agent first writes a plan that you approve before any edits.

!!! quiz "Quiz"
    1. An agent's `run_command` tool executes any shell command on the developer's laptop. List three things that could go wrong and the safer design.
    2. Why must path arguments to a `read_file` tool be checked against an allowed root directory?
    3. The agent loops forever, calling the same failing tool with the same arguments. Give two loop-level protections.
    4. Which actions should require human approval in an agent that manages a customer's cloud account?
    5. What should the agent's log contain so that a failed run can be debugged later?
