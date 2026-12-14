# Agents and Workflows: Fundamentals and Patterns

## Where we are

Book 10 built AI features where your code controls the flow: one call, or a fixed sequence of calls with tools and retrieval. An agent gives the model control of the loop: it decides which tool to call next, reads the result, and continues until the task is done. That flexibility costs predictability, money and safety. This book covers when that trade is worth it and how to build agents that are reliable.

How this book is built:

- Chapter 1: workflows versus agents, and the main patterns.
- Chapter 2: building an agent from scratch, with limits, sandboxing and human approval.
- Chapter 3: MCP servers, skills and tool design for agents.
- Chapter 4: context, memory, long-running tasks and multi-agent systems.
- Chapter 5: working with AI coding agents.
- Chapter 6: platforms, safety and evaluation of agents.

Ideas this chapter uses:

- **Tool loop**: send a request, run the tools the model asks for, return results, repeat (Book 10, Chapter 4).
- **Evaluation**: measuring quality on representative cases (Book 10, Chapter 6).
- **Determinism**: the same input always producing the same steps; workflows keep it, agents give it up.

## The problem

Book 10 used models for single tasks: answer a question, classify an email, call a tool or two. Many valuable tasks are bigger: "fix this failing test", "research these five competitors and write a comparison", "reconcile these invoices against the bank statement", "migrate this module to the new API". They need many steps, and the right next step depends on what earlier steps found. Hard-coding every step is impossible; handing everything to a model without structure is unreliable and expensive. **Agentic systems** sit between these extremes.

## First principle: give control to the model only where flexibility is worth its cost

There is a spectrum of how much control the model has:

```text
single call ──► workflow (code decides the steps) ──► agent (model decides the steps)
   cheapest, most predictable                       most flexible, most expensive, least predictable
```

- A **workflow** is a system where LLM calls and tools are orchestrated through **predefined code paths**. You decide the steps; the model does the language and judgment within each step.
- An **agent** is a system where the model **dynamically directs its own process and tool use**, deciding what to do next until the task is done.

Start with the simplest option that works. Many successful "AI agents" in production are mostly workflows with a small agentic step.

## Should this be an agent? Four questions

| Question | If "no" → |
|---|---|
| **Complexity**: is the task multi-step and hard to specify in advance? | A single call or fixed workflow is enough |
| **Value**: does the outcome justify higher cost and latency (agents may use 10–100× the tokens of a single call)? | Use a cheaper approach |
| **Viability**: can current models actually do this task well (try it manually first)? | Narrow the task or add human steps |
| **Cost of error**: can mistakes be detected and recovered (tests, review, rollback, sandbox)? | Keep a human in the loop, or do not automate |

Good fits: coding (tests verify results), research (sources can be checked), data cleanup with validation, support with escalation paths, operations runbooks with approvals. Poor fits: irreversible high-stakes actions without review, tasks with no way to verify success.

## The building block: the augmented LLM

Every pattern below is built from a model augmented with:

- **Tools** — functions it can call (Book 10, Chapter 4)
- **Retrieval** — search over knowledge (Book 10, Chapter 5)
- **Memory** — information persisted across steps or sessions

## Workflow patterns

### 1. Prompt chaining

Break a task into fixed sequential steps; each call processes the previous output. Add **gates** (code checks) between steps.

```text
input ──► [outline] ──gate: has 5 sections?──► [draft each section] ──► [edit for tone] ──► output
```

Use when the task decomposes cleanly into steps; trades latency for accuracy, since each call has an easier job.

### 2. Routing

Classify the input, then send it to a specialized prompt, model or pipeline.

```text
            ┌─► refund handler (tools: get_order, create_refund_request)
input ──► [classify] ─► technical support (RAG over docs)
            └─► general questions (cheap model, low effort)
```

Use when categories are distinct and are better handled separately. Lets you use cheaper models for easy cases.

### 3. Parallelization

Run multiple calls at the same time and combine results.

- **Sectioning**: split independent subtasks (check a contract's payment terms, liability and termination clauses in parallel).
- **Voting**: run the same task several times or with different prompts and aggregate (e.g., three independent reviews for security issues; flag if any finds one).

### 4. Orchestrator–workers

A central model breaks the task into subtasks **dynamically**, delegates them to worker calls, and synthesizes the results. Unlike parallelization, the subtasks are not known in advance.

```text
"Update all API docs for the v2 changes"
   orchestrator: reads changelog → decides 7 files need updates → spawns 7 workers → reviews and merges
```

### 5. Evaluator–optimizer

One call generates, another evaluates against criteria and gives feedback; loop until the evaluator passes it or a limit is reached.

```text
[generate translation] ──► [evaluate: accuracy, tone, terminology] ──fail + feedback──► [revise] ...
                                          └──pass──► output
```

Use when you have clear evaluation criteria and iteration measurably improves results.

!!! challenge "Checkpoint: classify tasks"
    For five tasks (classify support emails, write a weekly sales summary from a database, fix a failing test in a repository, translate product descriptions, research competitors' pricing online), decide: single call, workflow pattern (which one), or agent. You are ready to continue if each choice is justified by the four questions in this chapter.

## Agents: the loop

An agent is a model using tools in a loop, guided by feedback from the environment:

```text
          ┌──────────────────────────────────────────────┐
goal ───► │ model: think → choose action (tool call)      │
          │        ▲                       │              │
          │        │ observation           ▼              │
          │   tool results ◄──── environment (files,      │
          │                       APIs, tests, browser)   │
          └───────────── until: done / budget / blocked ──┘
```

What makes agents work:

1. **Ground truth from the environment at each step**: test results, compiler errors, search results, API responses. The model corrects itself based on real feedback rather than its own assumptions.
2. **Clear goal and stopping conditions**: what "done" means, maximum steps, token or money budget, when to stop and ask a human.
3. **Good tools**: well-documented, hard to misuse, returning useful information and errors.
4. **Checkpoints for humans**: approve plans, confirm risky actions, review results.

## Choosing a pattern: an example

Task: "Respond to inbound sales leads."

| Option | Design | Trade-off |
|---|---|---|
| Single call | Generate a reply from the lead's message | Cheap, generic replies |
| Workflow | Classify lead → enrich from CRM (code) → retrieve relevant case studies → draft reply → human approves | Predictable, good quality, easy to evaluate |
| Agent | Model researches the company on the web, checks CRM history, decides what to include, drafts, schedules follow-ups | Most flexible, costlier, needs strong guardrails for anything sent externally |

The workflow is probably the right first version. Add agentic research later if evals show it improves replies enough to justify the cost.

## Common misconceptions

| Misconception | Reality |
|---|---|
| "We need a framework to build agents" | A loop around an API call with a few tools is often enough; frameworks help with some concerns but add abstraction (Chapter 6) |
| "More agents = better" | Multi-agent systems multiply cost and coordination problems; use them when work is truly parallel or needs separate contexts (Chapter 4) |
| "Agents should be fully autonomous" | The best products keep humans in control at the right points |
| "If the demo works, the agent works" | Agents fail in long-tail ways; you need evals over many tasks (Chapter 6) |

## What comes next

You now know when an agent is the right tool and which patterns exist. Chapter 2 builds one from scratch: tools, safe implementations, the system prompt, a loop with limits, sandboxing and human approval.

!!! summary "Chapter summary"
    - Workflows: code decides the steps. Agents: the model decides the steps. Use the least autonomy that works.
    - Ask four questions: complexity, value, viability, cost of error.
    - Workflow patterns: prompt chaining, routing, parallelization (sectioning, voting), orchestrator–workers, evaluator–optimizer.
    - Agents are tool-use loops grounded in environment feedback, with clear goals, stopping conditions, good tools and human checkpoints.

!!! exercise "Exercises"
    1. For three tasks at a company or college you know, decide single call, workflow or agent using the four questions. Justify each.
    2. Implement a routing workflow for customer messages with three routes and a different prompt per route.
    3. Implement an evaluator–optimizer loop that improves a product description until a judge says it meets five criteria (maximum 3 iterations).

!!! quiz "Quiz"
    1. A task always follows the same five steps. Why is a workflow better than an agent here?
    2. Explain the "evaluator–optimizer" pattern and give a task it suits.
    3. An agent costs 40× more than the workflow it replaced but is only 5% more accurate. Which of the four questions should have caught this?
    4. What is the "augmented LLM", and why is it the building block of every pattern?
    5. Correct this misconception: "More agents working together always produce better results."
