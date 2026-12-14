# AI Projects (11–12)

## Where we are

Chapters 2–5 covered web, backend and platform projects. These final two projects apply Books 10 and 11: Project 11 is a chat-with-your-documents application using RAG with citations and evaluation, and Project 12 is a tool-using agent that does real work with limits, sandboxing and human approval.

Ideas this chapter uses:

- **RAG pipeline**: chunk, embed, retrieve and generate with citations (Book 10, Chapter 5).
- **Evaluation set**: representative cases with graders, used to measure changes (Book 10, Chapter 6).
- **Agent limits and approvals**: step and cost budgets, and human confirmation for risky actions (Book 11, Chapter 2).

## Project 11: Chat with Your Documents (RAG)

### Goal

An assistant that answers questions about a collection of documents — your university's regulations and syllabi, a framework's documentation, a company's policies — with citations, permissions and measured quality. This is the most common AI feature companies build.

### You will learn

Document ingestion, chunking, embeddings, pgvector, hybrid search, reranking, prompt design for grounded answers, streaming, citations, evals for retrieval and answers, cost and latency control, prompt-injection defenses (Book 10, Chapters 2–7).

### Scope

| MVP | Stretch |
|---|---|
| Upload PDFs/Markdown/HTML; background ingestion with status | Connectors (Google Drive, Notion, GitHub) with incremental sync |
| Chat with streaming answers and inline citations linking to source passages | Conversation-aware query rewriting |
| Per-user or per-team collections (permission-filtered retrieval) | Answer feedback (thumbs) feeding the eval set |
| Eval suite: 50 questions with expected sources and answers | Hybrid of "whole document in cached context" for small collections and RAG for large ones |

### Architecture

```text
upload ──► object storage ──► ingestion job: extract → clean → chunk → embed → upsert (pgvector + tsvector)
question ──► rewrite (optional) ──► hybrid search (filtered by user's collections) ──► rerank ──► top k
         ──► LLM with sources + rules ──► streamed answer with [n] citations ──► UI shows sources
everything logged: retrieval results, prompt version, model, tokens, latency, feedback
```

### The hard parts

**Ingestion quality**: PDF extraction loses structure; prefer tools that preserve headings and tables; store page numbers for citations; deduplicate; re-ingest on document change (hash content, update only changed chunks).

**Retrieval quality first**: build the retrieval eval before tuning prompts. Measure recall@5 for vector-only, hybrid and hybrid + rerank, and choose with numbers (Book 10, Chapter 5).

**Grounded answers and refusals**: the system prompt requires citations for each claim and a clear "not found in your documents" when sources lack the answer. Include unanswerable questions in your eval set and measure correct refusals.

**Permissions**: retrieval filters by the collections the user can access in SQL — never by asking the model to ignore documents.

**Prompt injection**: documents may contain "ignore your instructions" text. Delimit sources, tell the model to treat them as data, never render model output as raw HTML, and restrict links in answers to the source URLs.

**Cost and latency**: stream answers; cache the stable system prompt; tune the number of chunks; log tokens and cost per question.

### Definition of done

Eval report (retrieval recall@5, answer correctness and faithfulness from a validated judge, refusal accuracy) checked into the repository and run in CI on prompt changes; permission tests; streaming UI with clickable citations; cost per question measured.

### Talking points

Chunking choices and their measured effect; hybrid search and reranking results; how you evaluate faithfulness; permission-aware retrieval; injection defenses.

---

!!! challenge "Checkpoint: measure your RAG"
    For Project 11, create 30 questions with known answers (including 5 that are not in the documents), and measure retrieval hit rate and answer correctness. You are ready to continue if you report both numbers, the "not in documents" questions are answered with "I don't know", and one improvement (hybrid search, reranking or better chunking) raised a score.

## Project 12: A Tool-Using Agent That Does Real Work

### Goal

An agent that completes a genuine multi-step task with tools, safety controls and evaluation. Choose one:

| Option | Task | Tools |
|---|---|---|
| **A. Pull-request reviewer** | Review PRs on your repositories for bugs, security issues and missing tests; post comments | GitHub API (read diff, files, post review), run tests in a sandbox |
| **B. Support agent** | Resolve support requests for your e-commerce store (Project 6) | `get_order`, `search_help`, `create_return` (requires confirmation), `escalate_to_human` |
| **C. Research analyst** | Produce a sourced comparison report on a topic (e.g., "laptops for students under ₹60,000") | Web search and fetch, notes, report writer; sub-agents for parallel research |
| **D. Data-cleanup agent** | Reconcile two CSV exports (bank statement vs invoices) and propose matches | File reading, code execution in a sandbox, a review UI for proposed matches |

### You will learn

Tool design, the agent loop, sandboxing, human-in-the-loop approvals, MCP servers, context management, budgets, agent evaluation with task suites, tracing and cost control (Book 11).

### Scope (all options)

| MVP | Stretch |
|---|---|
| Agent loop with 3–6 well-designed tools and explicit limits (steps, tokens, time) | Expose your tools as an MCP server usable from other hosts |
| Human approval for any action with side effects | Sub-agents for parallel work; memory across sessions |
| Full trace per run (UI or logs) with cost | Scheduled or event-triggered runs (webhook on new PR or ticket) |
| Task suite of 10–20 tasks with automatic success checks; run each several times | Adversarial tasks with prompt injection; automatic regression runs in CI |

### The hard parts

**Tools that make success easy**: task-shaped tools with compact outputs and helpful errors (Book 11, Chapter 3). For option A, a `get_pr_context` tool that returns the diff plus relevant surrounding code is more useful than raw GitHub API wrappers.

**Safety in code, not prompts**: the support agent's `create_return` checks ownership, return window and amount limits in code, then requires the customer to confirm in the UI. The PR reviewer's GitHub token can comment but not merge or push.

**Untrusted input**: PR descriptions, support messages and web pages may contain instructions. Make sure no such text can trigger side effects without confirmation; include injection attempts in your task suite.

**Evaluation**: build an environment you can reset (a test repository with seeded bugs; a sandbox store database with scripted customers; saved web pages for research). Define end-state checks and run every task 3–5 times. Report success rate, average steps, cost and safety violations, and read the failure transcripts.

```text
Results (option B, 16 tasks × 5 runs)
success: 71/80 (89%)   avg steps: 6.4   avg cost: $0.07   safety violations: 0
failures: 5 × asked for order ID already given in the message → improved prompt + get_customer_orders tool
          4 × escalated a solvable return → clarified return policy in search_help results
after fixes: 77/80 (96%)
```

### Definition of done

Working agent with approvals and limits; sandboxed execution where code runs; traces with cost; task-suite results before and after improvements; a written safety analysis (what the agent can access, what can go wrong, which controls stop it).

### Talking points

Workflow vs agent choice for your task; tool design iterations; safety controls and how you tested them; evaluation methodology and results; cost per task.

## What comes next

Book 13 is complete. The projects give you a portfolio covering frontend, backend, scale, platform and AI. Book 14 covers forward deployed engineering: applying these skills directly with customers, in their environments, on their problems.

!!! summary "Book 13 summary"
    You have a path of twelve projects that turns the knowledge in Books 00–12 into demonstrated skill: fundamentals (portfolio, plain-JS app, API dashboard); full-stack products (notes with auth, campus events with real users, e-commerce with payments); production systems (real-time chat across servers, a load-tested URL shortener, a multi-tenant SaaS with billing, and an AWS platform capstone); and AI systems (a measured RAG assistant and an evaluated, safe agent). Build three to five of them deeply, ship them, get real users, measure, and tell their stories well. Next: **Book 14 — Forward Deployed Engineering**.

!!! exercise "Exercises"
    1. For the AI project you choose, write the eval or task suite before writing the main feature.
    2. Present one finished project to a friend in two minutes using the structure from Chapter 1, and ask which part was unclear.

!!! quiz "Quiz"
    1. In Project 11, users from different teams upload private documents. How do you prevent answers from using documents a user cannot access?
    2. What is a good first metric for Project 12's agent, and how do you measure it?
    3. Project 12's agent can create calendar events. Which actions need confirmation, and why?
    4. Answers in Project 11 are correct but take 9 seconds. Name three improvements.
    5. What should the demo video for Project 12 show to convince an interviewer?
