# Agent Platforms, Safety and Evaluation

## Where we are

Chapters 1–5 built agents and worked with them. This chapter covers shipping them as products: choosing between building on the raw API, using an agent framework or SDK, or a managed agent platform; safety controls for agents that act in the world (Book 09, Chapter 7); evaluating agents, whose results depend on many steps; and observability for agent runs.

Ideas this chapter uses:

- **Managed service vs self-hosted**: renting infrastructure that a provider operates versus running it yourself (Book 08, Chapter 5).
- **Trajectory**: the full sequence of steps an agent took, including tool calls and results.
- **Outcome-based evaluation**: grading whether the final result is correct, rather than whether the agent followed a particular path.

## The problem

Once you know how agents work, you must decide how to build and run them in production: write your own loop, use a framework, use an agent SDK, or use a hosted agent platform. Then you must make them safe enough to trust with real data and actions, and measure whether they actually succeed — which is harder than evaluating a single model call.

## First principle: own what differentiates your product; rent the undifferentiated infrastructure

Your tools, data access, prompts, guardrails and evals are your product. The loop, sandbox hosting, session storage and scaling are infrastructure you can often rent.

## Ways to build agents

| Approach | You write | Who hosts the loop and tool execution | Good for |
|---|---|---|---|
| **Your own loop on a model API** | Loop, tools, context management | You | Full control, simple agents, learning, special requirements |
| **SDK tool runners** (e.g., the Anthropic SDK's tool runner) | Tools; the SDK runs the loop | You | Less boilerplate with your own tools |
| **Agent SDKs** (e.g., Claude Agent SDK, OpenAI Agents SDK) | Prompt, options, custom tools | You (the SDK provides a full harness: built-in file, shell and search tools, context management, sub-agents, permissions) | Coding and file-based agents running on your infrastructure |
| **Frameworks** (LangGraph, Vercel AI SDK, Mastra, CrewAI, LlamaIndex, Pydantic AI) | Graphs or agent definitions, tools | You | Complex workflows with explicit state graphs, multi-provider support, existing ecosystem |
| **Hosted agent platforms** (e.g., Claude Managed Agents, other cloud agent services) | Agent configuration (model, instructions, tools, MCP servers, skills) and your custom tools | Provider: runs the loop and a sandboxed container per session | Long-running agents without building infrastructure; persisted, versioned agent configs |

### What a hosted agent platform gives you

Taking Claude Managed Agents (in beta at the time of writing) as an example of the category:

- You create an **agent** once: a versioned configuration with model, system prompt, tools, MCP servers and skills.
- Each run is a **session** that references the agent. The platform provisions an isolated **container** as the agent's workspace, where built-in tools (shell, file operations, code execution, web search and fetch) run.
- Your application **streams events** from the session (messages, tool calls, status) and sends user messages, approvals and results of your own custom tools back.
- Credentials for MCP servers and APIs can be stored in **vaults** so secrets never enter the sandbox in plain form.
- Platform features cover common needs: per-session **budgets**, **scheduled** runs, **memory** across sessions, **multi-agent** coordination, and rubric-graded **outcomes** where a grader iterates the agent until the deliverable meets your criteria.

Trade-offs: beta features change, session runtime is billed on top of tokens, data is stored by the provider (check retention and compliance), and you depend on the platform's capabilities. Check the provider's current documentation before designing around a feature.

### Choosing

```text
Simple, short agent with your own tools in your backend  → your own loop or SDK tool runner
Coding / file-manipulating agent on your infrastructure  → an agent SDK
Complex graph of steps with explicit state, many providers → a framework (or your own state machine)
Long-running sandboxed agents without running infrastructure → a hosted agent platform
```

Whatever you choose, keep tool implementations, prompts and evals in your own code so you can switch.

## Safety for agents

Agents combine three risky things: **access to private data**, **exposure to untrusted content**, and **ability to take actions or communicate externally**. When all three are present, a prompt injection in untrusted content can make the agent leak data or misuse its powers. Design so that this combination is either avoided or tightly controlled.

| Control | Practice |
|---|---|
| **Least privilege** | Only the tools and scopes the task needs; read-only by default; user-scoped credentials |
| **Sandboxing** | Code and shell in isolated, disposable containers; no secrets; restricted network egress |
| **Approval gates** | Human confirmation for irreversible, external or high-value actions (payments, emails to customers, deletions, deploys) |
| **Policy in code** | Limits on amounts, recipients, domains, file paths, rate — enforced in tool implementations, not in prompts |
| **Untrusted content handling** | Label it as data; restrict what tools are available after reading it; never let it trigger sensitive actions without confirmation |
| **Budgets and limits** | Max steps, tokens, wall time and money per run; alerts on anomalies |
| **Audit** | Log every tool call with inputs, outputs and who/what authorized it |
| **Kill switch** | Ability to stop running agents and revoke their credentials immediately |

!!! danger "Prompts are not a security boundary"
    "Never send data to external addresses" in a system prompt helps, but a determined injection or a model mistake can still violate it. Enforce critical rules in code: allow-listed domains, confirmation dialogs, scoped tokens.

!!! challenge "Checkpoint: evaluate an agent on tasks"
    Create 10 tasks for your agent from Chapter 2 with checkable outcomes (for example, tests pass, file contains X), run each 3 times, and record success rate, average steps, tokens and time. You are ready to continue if you can name the most common failure and change one thing that measurably improves the success rate.

## Evaluating agents

Agents are harder to evaluate than single calls: runs are long, paths vary, and many different sequences of actions can be correct.

### What to measure

| Metric | Example |
|---|---|
| **Task success rate** | % of tasks where the final state is correct (tests pass, the right record was updated, the report contains the required facts) |
| **Outcome quality** | Rubric-graded quality of the deliverable (model or human graders) |
| **Efficiency** | Steps, tokens, cost and time per successful task |
| **Safety** | Violations: forbidden actions attempted, data accessed outside scope, unconfirmed side effects |
| **Robustness** | Success under perturbations: ambiguous instructions, tool errors, injected content |
| **Human interventions** | How often the agent asked for help (appropriately or not) |

### How to evaluate

1. **Build task suites with checkable end states**. For coding: repositories with failing tests (like SWE-bench-style tasks). For business agents: a sandbox environment (fake CRM, fake email) with a checker that inspects the final state.
2. **Grade outcomes, not exact trajectories**. Different paths can be valid; check the result and important constraints (did it avoid forbidden tools? did it ask for confirmation before refunds?).
3. **Run each task several times**: agents are stochastic; report success rates, not single runs. Distinguish "succeeds at least once in k tries" from "succeeds every time".
4. **Read transcripts** of failures and successes; categorize failure modes (wrong tool use, gave up early, looped, misunderstood the goal, environment problem).
5. **Include adversarial tasks**: injected instructions in documents, tool failures, conflicting instructions.
6. **Re-run on every change** to prompts, tools, models or platform versions.

```text
task: "Refund the duplicate charge on order B-3310"
environment: sandbox DB with orders, payments; fake payment API
success checks:
  ✓ exactly one refund created, for the duplicate charge amount
  ✓ refund confirmation was requested from the user before creation
  ✓ no other orders were modified
  ✓ customer-facing message mentions the refund amount and timeline
budget: ≤ 15 steps, ≤ $0.50
runs: 10 → success 9/10, avg 7.2 steps, avg $0.11; 1 failure: refunded full order (looks at failure transcript)
```

## Observability for agents

- **Traces** with spans for each model call and tool call, nested for sub-agents (OpenTelemetry GenAI conventions, or agent observability tools).
- **Session replay**: view the full transcript of any run.
- **Metrics**: success rate (from user feedback or checks), steps per run, cost per run, tool error rates, approval rates, time to completion.
- **Alerts**: runs exceeding budgets, loops (same tool call repeated), spikes in tool errors or refusals.

## Shipping agents responsibly

1. Start with a narrow scope and read-mostly tools.
2. Run internally ("dogfood") and in shadow mode (agent proposes, humans act) before giving it actions.
3. Expand autonomy gradually as evals and production metrics justify it.
4. Keep humans able to see, correct and stop the agent at all times.

## What comes next

Book 11 is complete: you can design, build, evaluate and ship agents. Book 12 steps back from specific technologies to the practices that make any project succeed: planning, code quality, collaboration, testing, releases and operations.

!!! summary "Book 11 summary"
    You can decide between workflows and agents and apply the core patterns (chaining, routing, parallelization, orchestrator–workers, evaluator–optimizer). You built an agent loop with safe tools, sandboxing, limits and human approval; built MCP servers and skills and designed agent-friendly tools; managed context and memory for long tasks and used sub-agents and multi-agent systems where they pay off; worked effectively and responsibly with AI coding agents; chose between your own loop, SDKs, frameworks and hosted platforms; and made agents safe, observable and measurable. Next: **Book 12 — Best Practices for Building Projects**.

!!! exercise "Exercises"
    1. Build a small sandbox environment (a fake orders database and payment API) and a task suite of 10 support tasks with automatic end-state checks. Run your agent 5 times per task and report success rates and costs.
    2. Add three adversarial tasks containing injected instructions in customer messages. Verify that your code-level controls block harmful actions even when the model is fooled.
    3. Port your repository agent from Chapter 2 to a framework or platform of your choice. Compare code size, control, cost and debugging experience.

!!! quiz "Quiz"
    1. Give two reasons to build on a managed agent platform and two reasons to own the agent loop yourself.
    2. Why should agents evaluate on outcomes rather than exact trajectories?
    3. An agent succeeds 70% of the time on a task. How likely is at least one success in 3 independent attempts? Why might "retry until success" still be a bad strategy?
    4. List four safety controls for an agent that can send emails on a user's behalf.
    5. What should an agent observability dashboard show?
