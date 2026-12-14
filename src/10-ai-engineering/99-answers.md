# Answers to Checkpoints and Quizzes

Try every checkpoint and quiz before reading these. Each answer explains the reasoning, because the reasoning is what the quiz tests.

## How Large Language Models Work (for Engineers)

**Checkpoint.** Tokenizers are optimised for common text (often English and code patterns); other scripts and unusual strings need more tokens per word, which costs more and uses more context.

1. The model generates the most likely continuation given its context; plausibility is not truth. Without the facts in context or a way to check, it can produce fluent text that matches patterns but is wrong (hallucination).
2. About 150,000 words (roughly 0.75 words per token in English). Yes: input tokens are billed and also increase latency.
3. The model sees tokens (for example "str", "aw", "berry"), not individual letters, so character-level questions require reasoning it does not see directly.
4. The model spends more tokens reasoning before answering, which usually improves accuracy on hard problems, at the cost of latency and output-token charges.
5. Strong: summarising and transforming text, drafting and coding with review. Not alone: exact arithmetic over large data, facts that must be current or verified (legal, medical, financial), and decisions requiring accountability.

## Calling LLM APIs

**Checkpoint.** A truncated answer that looks complete is a silent bug; handling the stop reason makes it explicit.

1. The model forgets everything said before, because the API keeps no state; each request must include the prior messages.
2. Input: 2 × 10⁹ tokens × $4/10⁶ = $8,000. Output: 0.5 × 10⁹ × $20/10⁶ = $10,000. Total $18,000 per month (before caching or batching discounts).
3. The output may be incomplete or not an answer at all: `max_tokens` (truncated), `refusal` (declined), `tool_use` (the model wants you to run a tool), or a stop sequence.
4. Stream when a person is waiting for a long answer (time to first token matters). It is unnecessary for background jobs and short structured outputs that are only used when complete.
5. The API constrains generation to valid JSON matching the schema, so parsing does not fail on extra text, missing fields or wrong types.

## Prompt and Context Engineering

**Checkpoint.** Explicit handling of missing information is what prevents invented details.

1. Explain why (for example legal or brand reasons) and what to do instead (acknowledge and redirect to your product's strengths); add examples of such questions. Add an output check or classifier that flags competitor names.
2. Examples show the exact format, tone and level of detail, which are hard to describe. With one example, the model copies its specifics (length, topic) too closely; use several varied examples.
3. Summarise or compact older turns, remove stale tool results, and retrieve only relevant information instead of keeping everything; start a new context with a summary when appropriate.
4. Models tend to perform better when long documents come first and the instructions and question come last, close to where generation starts.
5. Run an evaluation set of representative cases before and after the change and compare scores (Chapter 6).

## Tool Use: Connecting Models to Your Systems

**Checkpoint.** Confirmation is enforced by your code, not by asking the model nicely.

1. Your code's. The tool implementation must check the current user's permission (scope queries to the user) regardless of what the model requests.
2. It wastes context and money, slows responses and buries the useful information. Return only the needed fields, paginate, and summarise or filter results.
3. The model can read the error and recover (retry with corrected arguments, ask the user, or explain), and the conversation continues.
4. Overlapping tools with unclear differences (the model picks the wrong one), vague names and descriptions, too many parameters, or tools that return raw internal data.
5. A standard protocol for exposing tools, resources and prompts from servers to AI clients. An integration is written once as an MCP server and works with any MCP-compatible client.

## Embeddings and Retrieval-Augmented Generation (RAG)

**Checkpoint.** "I don't know" is a feature: grounding means answering only from retrieved text.

1. Embeddings capture meaning, not exact identifiers; rare codes are poorly represented. Add keyword (BM25) search and combine results (hybrid search).
2. Test sizes on your questions (often a few hundred tokens with some overlap). Add context to each chunk (document title, section headings, or a short generated summary) before embedding.
3. Add a reranker that reorders the top results by relevance, and reduce noise (fewer but better chunks); improve chunking or query rewriting.
4. Probably not: put the whole corpus in the context (with prompt caching to reduce cost), which avoids retrieval errors entirely.
5. Retrieval quality (did the right chunks come back?) and answer quality (faithful to the chunks and correct). A failure in either looks the same to users but has different fixes.

## Evaluation: Knowing Whether Your AI Feature Works

**Checkpoint.** Run-to-run variation tells you how big a change must be before you can believe it.

1. Not necessarily: 3% of 40 is about 1 case, within normal variance. Use more cases, run several times and compare per-case results (which cases flipped).
2. The judge can be biased (preferring longer answers, its own style) or misread the rubric; agreement with human labels on a sample shows whether its grades are meaningful.
3. Edge cases (empty, long, ambiguous inputs), adversarial cases (prompt injection, requests to refuse), and real failures collected from production; also cases in other languages if relevant.
4. Changes are judged on a few memorable examples; regressions on other cases go unnoticed, and quality drifts with model and prompt changes.
5. User feedback (thumbs up/down, edits to generated text, regenerate rate) and task outcomes (resolution rate, escalation to humans), plus sampled LLM-judged quality.

## AI in Production: Cost, Latency, Reliability, Safety and UX

**Checkpoint.** In most features, input tokens from long context dominate cost; caching and trimming context are the first levers.

1. The processed prefix is reused across requests, so those tokens are billed at a much lower cached rate and processed faster. The prefix (system prompt, tools, documents) must be identical and placed before the changing parts.
2. Route simple tasks to a smaller, cheaper model (or lower effort) and keep the large model for hard ones; verify with the eval set that quality on each route holds.
3. Fall back to another model or provider through the gateway, degrade gracefully (cached answers, non-AI path) and show a clear message; the fallback and its eval must exist before the outage.
4. Stream the output, show progress or partial results, generate the outline first, use a faster model for drafts, run independent parts in parallel, or make it an async job with a notification.
5. When you need consistent style or format at scale, or a narrow task where examples in the prompt are not enough, and you have plenty of good training examples; not for adding changing knowledge (use RAG) or for tasks a better prompt solves.
