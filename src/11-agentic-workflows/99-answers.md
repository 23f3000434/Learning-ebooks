# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## Agents and Workflows: Fundamentals and Patterns

**Checkpoint.** Code-orchestrated workflows fit fixed, well-understood steps; agents fit open-ended tasks where the steps cannot be known in advance.

1. A workflow is cheaper, faster, easier to test and debug, and deterministic in its steps; the flexibility of an agent adds cost and failure modes with no benefit.
2. One call generates output, another evaluates it against criteria and gives feedback, and the loop repeats until it passes. It suits translation or writing where quality can be judged and improved iteratively.
3. Value: whether the outcome justifies higher cost and latency.
4. An LLM enhanced with retrieval, tools and memory; workflows and agents are arrangements of such calls.
5. Multi-agent systems multiply cost, add coordination errors and lose context between agents; they help mainly with parallel, independent subtasks (such as broad research), not by default.

## Building an Agent from Scratch

**Checkpoint.** Limits are enforced by code outside the model, so they hold even when the model does not stop.

1. Deleting files, leaking secrets (reading `~/.ssh`, environment variables) and installing malware or making network calls. Run commands in a sandbox container with no secrets, limited network and an allow-list of commands.
2. Otherwise the model (or injected content) can request `../../etc/passwd` or secret files outside the project (path traversal).
3. A maximum step count and detection of repeated identical calls (stop or change strategy after N repeats); also a time and cost budget.
4. Anything destructive or costly or affecting security: deleting resources, changing IAM permissions, opening network access, scaling up expensive resources, or anything irreversible.
5. The full sequence: prompts, each model response, each tool call with arguments and results, timings, token usage, errors and the final outcome, linked by a run ID.

## MCP Servers, Skills and Tool Design for Agents

**Checkpoint.** Discovery is MCP's main benefit: the client learns tools from the server at runtime.

1. The names do not say what they do or how they differ, so the model guesses. Use specific names and descriptions, for example `search_customers_by_email` and `get_invoice_by_id`, each stating when to use it.
2. Use an enum in the schema (`"enum": ["json", "csv"]`) and return a clear error message naming the allowed values when given something else.
3. To keep the context small: many skills can be available while only short descriptions occupy the context until one is needed.
4. Arbitrary SQL can read or modify any data (or be steered by prompt injection). Expose specific, read-only, parameterised operations with permission checks, or a read-only role with row limits.
5. Run evaluation tasks that require the tool and check whether the model chooses it correctly and passes valid arguments; review transcripts for misuse and refine descriptions.

## Context, Memory, Long-Running Tasks and Multi-Agent Systems

**Checkpoint.** Notes on disk survive context resets; the model's working memory does not.

1. Remove old raw tool results that have already been used; keep the task, decisions made, current state, unresolved issues and the latest relevant results.
2. The sub-agent explores with its own context (reading many files) and returns only a short answer, so the main agent's context stays small and focused.
3. Store stable preferences and facts the user wants remembered (time zone, writing style, recurring contacts). Do not store secrets, sensitive data without consent, or transient details; let users view and delete memory.
4. Have an orchestrator assign clearly separated subtasks with explicit boundaries, and a final synthesis step that reconciles conflicts with sources.
5. It is explicit, inspectable, survives compaction or restarts, and does not depend on the model recalling details from a summarised history.

## Working with AI Coding Agents

**Checkpoint.** Your name is on the merge: understanding the diff is not optional.

1. Code review of the diff (and CI rules that flag deleted or skipped tests). State in the memory file that tests must not be removed or weakened to make them pass.
2. Agents can run destructive commands, read secrets or be manipulated by content in the repository (prompt injection); permissions and sandboxes limit the damage.
3. Build, test and lint commands, architecture overview, conventions and pitfalls. Not secrets, not long documentation that can be linked, and not information that changes daily.
4. Give a specific, measurable goal with context: which endpoint or page, the current measurement and target, and how to verify (benchmark or profiler). Vague goals produce vague, risky changes.
5. Ask for it to be split into smaller, focused changes (or a plan and a series of commits) that can be reviewed properly.

## Agent Platforms, Safety and Evaluation

**Checkpoint.** Three runs per task reveal variance; one run per task hides it.

1. Managed: no infrastructure to host (loop, sandbox, state) and faster delivery. Own the loop: full control over data handling and custom orchestration, or requirements a platform cannot meet (compliance, on-premises).
2. Many different paths can reach a correct result; grading exact steps penalises valid solutions and rewards copying, while outcomes measure what users care about.
3. 1 − 0.3³ = 0.973 (97.3%), if attempts are independent. Retries cost 3× in the worst case, failures may be correlated, and failed attempts may have side effects; you need a reliable check of success before trusting retries.
4. Confirmation before sending, recipient allow-lists or limits, rate limits, logs of every sent email, and the ability to revoke the agent's access quickly; also separating untrusted content from instructions.
5. Runs over time with success rate, cost and latency per run, step counts, tool error rates, the most frequent failures, and links to full trajectories for inspection.
