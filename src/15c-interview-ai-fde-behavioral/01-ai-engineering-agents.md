# AI Engineering and Agents

## Where we are

Books 15A and 15B covered frontend and backend interviews. Book 15C covers the remaining rounds: AI engineering and agents (Books 10–11), forward deployed engineering scenarios (Book 14), coding interviews (Book 00, Chapter 12 and Book 20) and behavioural interviews. It closes Part I of the library.

How this book is built:

- Chapter 1: AI engineering and agents.
- Chapter 2: forward deployed engineering scenarios.
- Chapter 3: coding interviews, patterns and worked problems.
- Chapter 4: behavioural interviews, questions to ask and offers.

Ideas this chapter uses:

- **Context engineering**: deciding what goes in the model's context (Book 10, Chapter 3).
- **Evaluation**: measuring an AI feature on a representative dataset (Book 10, Chapter 6).

Tags: **[J]** junior, **[M]** mid-level, **[S]** senior. Details are in Books 10 and 11.

## LLM fundamentals

### Q1. Explain how a large language model generates text. [J]

It is a neural network (a transformer) trained to predict the next token given the previous tokens. Text is split into tokens, mapped to embeddings, processed through attention layers that let each token use relevant earlier context, and turned into a probability distribution over the next token. Generation repeats: pick a token, append it, predict again until a stop condition. After pre-training on large text and code corpora, models are tuned with instruction data and reinforcement learning to be helpful assistants and to reason.

### Q2. What is a context window, and why does it matter? [J]

The maximum number of tokens (input plus output) the model can process in one request. It bounds how much instruction, history, documents and tool results you can include. Larger contexts cost more and add latency; irrelevant context can distract the model. Context engineering — choosing what goes in — is a core skill.

### Q3. What are hallucinations and how do you reduce them? [J/M]

Fluent but false outputs, produced when the model lacks the facts in its weights or context and still predicts a plausible answer. Reduce them by grounding answers in provided sources (RAG) with citations, instructing the model to say when information is missing, using tools for facts and calculations, structured outputs with validation, verification steps (a second check or judge), and measuring faithfulness with evals.

### Q4. Temperature, thinking and effort — what do they control? [M]

Temperature controls sampling randomness (lower = more deterministic). Newer reasoning models often fix sampling internally and instead let the model **think** before answering, with an **effort** setting that trades thoroughness and tokens for speed and cost. Either way outputs are non-deterministic, so design with validation and evaluate over many runs.

### Q5. When would you use prompting, RAG, tools or fine-tuning? [M]

Prompting (with examples) for behavior, format and tone. RAG or cached context for knowledge the model lacks, especially private or changing documents. Tools for live data and actions. Fine-tuning for consistent narrow behavior at high volume when prompting plateaus and you have good data and evals — it is poor at adding new facts. Start with prompting and retrieval; they are faster to iterate.

## Building LLM applications

### Q6. How do you get reliable structured output from a model? [M]

Use the provider's structured-output feature with a JSON schema (or strict tool schemas), which constrains generation to valid output; validate with a schema library anyway; then validate business rules (does the order ID exist?). Keep schemas simple, use enums for categories, and include an explicit "unknown/other" option so the model is not forced to guess.

### Q7. What makes a good prompt? [J/M]

Clear role, goal and audience; relevant context and definitions; rules with the reasons behind them; explicit output format; a few diverse examples; instructions for edge cases and an exit when the task cannot be done; data clearly delimited (for example with XML-style tags), long documents before the question. Version prompts, and change them only with evals.

### Q8. Explain RAG end to end. [M]

Indexing: extract text from documents, chunk it (structure-aware, with context such as titles), embed chunks with an embedding model, store vectors plus text and metadata (pgvector or a vector database). Querying: optionally rewrite the question, embed it, run vector search plus keyword search (hybrid), filter by permissions, rerank candidates, put the top chunks in the prompt, and generate an answer with citations. Evaluate retrieval (recall@k) and generation (faithfulness, correctness) separately.

### Q9. How do you choose chunk size and improve retrieval quality? [M/S]

Chunk by document structure (sections, paragraphs) at a size that holds a complete idea (often a few hundred tokens), with small overlap and prepended context. Improve with hybrid search (exact terms plus meaning), reranking with a cross-encoder, query rewriting, metadata filters, and parent-document retrieval. Choose by measuring recall@k on a labeled question set — not by intuition.

### Q10. How do you evaluate an LLM feature? [M/S]

Define success criteria; build a dataset from real inputs, failure cases and edge cases (including adversarial ones); grade with code checks where possible, rubric-based LLM judges validated against human labels for open-ended outputs, and human review for calibration; run evals on every prompt, model or pipeline change; read and categorize failures; in production, track feedback, implicit signals, sampled automated grading, cost and latency.

### Q11. What is LLM-as-a-judge, and what are its pitfalls? [M]

Using a model to grade outputs against a rubric. Pitfalls: bias toward longer or more confident answers, toward its own style, and toward the first option in comparisons; inconsistency on vague rubrics. Mitigate with specific binary or small-scale criteria, reasoning before the verdict, randomized order in pairwise comparisons, and measuring agreement with human labels before trusting it.

### Q12. How do you reduce LLM cost and latency? [M]

Stream responses; choose the right model tier and effort per task; prompt caching for stable prefixes (system prompts, tools, documents); batch APIs for offline work; trim context (fewer, better chunks, summarized history); limit output length; cache final answers for identical requests where safe; run independent calls in parallel; set per-user quotas. Measure cost per successful task, not just per request.

### Q13. How do you handle prompt injection? [M/S]

Assume any text the model reads (user input, documents, web pages, tool results) may contain instructions. Defenses in layers: separate and label untrusted content; never put secrets in prompts; enforce permissions in code before retrieval; give tools least privilege with user-scoped credentials; require human confirmation for sensitive or external actions; validate and encode outputs (no raw HTML, restricted links to prevent data exfiltration); monitor and red-team. The model itself is not a security boundary.

### Q14. How do you deploy LLM features in production safely? [S]

An AI gateway layer with versioned prompts and model routing in config; timeouts, retries and fallbacks; structured output validation; guardrails on inputs and outputs; per-user rate limits and cost caps; logging of prompt version, model, tokens, latency and cost with PII redaction; tracing; evals in CI; gradual rollout with feature flags; clear UX (sources, drafts, feedback, escalation); and legal/privacy review of data sent to providers.

!!! challenge "Checkpoint: defend a design"
    Answer aloud: "Design a customer-support assistant that answers from 10,000 help articles and can issue refunds up to $50." Cover retrieval, tools, refund safety, evaluation and cost. You are ready to continue if you mentioned human approval or limits on refunds, permission checks in tool code, an evaluation set and a fallback to human agents.

## Agents

### Q15. What is the difference between a workflow and an agent? [J/M]

A workflow orchestrates model calls and tools along predefined code paths — predictable and cheaper. An agent lets the model decide its next steps and tool calls in a loop until the goal is reached — flexible for open-ended tasks, but costlier and less predictable. Use the least autonomy that achieves the goal.

### Q16. Describe the agent loop and how tool calling works. [M]

The application sends the goal, context and tool definitions (name, description, input schema). The model replies either with a final answer or with tool-use requests. The application validates and authorizes each call, executes it, and returns results (including errors) to the model, which continues. The loop ends on completion, a budget or step limit, or when the agent needs a human. The model never executes anything itself.

### Q17. What makes a good tool for an agent? [M/S]

Task-shaped (matches what the agent needs to accomplish, not every API endpoint), clearly named and described (what, when, input formats, outputs, limits), returning compact, meaningful data with pagination or truncation notes, giving actionable error messages, hard to misuse (strict schemas, safe defaults), scoped to the user's permissions, and idempotent for writes.

### Q18. What is MCP? [M]

The Model Context Protocol: an open standard for connecting AI applications (hosts/clients) to external capabilities exposed by servers — tools, resources and prompts — over stdio locally or Streamable HTTP remotely with OAuth. Write an integration once as an MCP server and use it from many AI applications. Security: least-privilege credentials, trusted servers only, treat tool descriptions and outputs as untrusted input.

### Q19. How do agents handle long tasks that exceed the context window? [S]

Keep tool outputs lean; clear old tool results; compact (summarize) history near the limit; maintain external memory (progress notes, task lists) that survives compaction and sessions; retrieve details just in time with search tools; delegate focused subtasks to sub-agents with fresh contexts that return short summaries; and persist progress (commits, checkpoints) so work can resume.

### Q20. When are multi-agent systems worth it? [S]

When work is parallelizable (many independent sources or items), needs more context than one window holds, or benefits from separate tools and instructions — for example broad research with an orchestrator and parallel workers. They multiply token cost and coordination problems, and work poorly for tightly coupled tasks like most code changes. Give each sub-agent a complete brief and budget, and trace everything.

### Q21. How do you make agents safe? [S]

Least privilege tools and scopes; sandboxed, disposable execution without secrets and with restricted network; human approval for irreversible or external actions; policies enforced in code (amounts, recipients, domains, paths); handling of untrusted content so it cannot trigger sensitive actions; budgets on steps, tokens, time and money; audit logs; a kill switch. Watch for the dangerous combination of private data access, untrusted input and external communication.

### Q22. How do you evaluate an agent? [S]

Build task suites in resettable environments with automatic checks of the final state (tests pass, correct record updated) and of constraints (no forbidden actions, confirmation requested). Run each task several times and report success rates, cost, steps and safety violations; read failure transcripts and categorize them; include adversarial tasks; re-run on every change to prompts, tools or models.

### Q23. How do you use AI coding agents effectively and responsibly? [M]

Give context through project instruction files (CLAUDE.md/AGENTS.md); explore and plan before editing; specify tasks with acceptance criteria; give the agent ways to verify (tests, type checks); work in small increments with commits; review every change for correctness, weakened tests, security and unnecessary complexity; run with least privilege and in sandboxes; and stay able to explain every line you merge.


## What comes next

Chapter 2 moves from technical AI questions to forward deployed engineering scenarios, where the interviewer plays a customer and judges discovery, scoping and communication.

!!! quiz "Quiz"
    1. A RAG answer is wrong. How do you determine whether retrieval or generation failed?
    2. Why do agent tools need authorization checks in code even if the system prompt forbids misuse?
    3. How would you reduce an LLM feature's cost by 60% without measurable quality loss?
    4. Explain prompt injection through retrieved documents and two mitigations.
    5. When would you choose a workflow over an agent, and how would you justify it to an interviewer?
