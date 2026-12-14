# AI in Production: Cost, Latency, Reliability, Safety and UX

## Where we are

Chapter 6 gave you a way to measure quality. This chapter covers everything else a production AI feature needs: an AI gateway layer you control, model selection and routing, latency and cost techniques (streaming, caching, batching), reliability with fallbacks, observability, safety and guardrails, UX patterns, the choice between prompting, RAG, tools and fine-tuning, and self-hosting. It applies the production practices of Books 07–09 to LLM calls.

Ideas this chapter uses:

- **Gateway**: a service through which all calls of one kind pass, adding logging, limits, routing and retries in one place (Book 06, Chapter 2).
- **Prompt caching**: reusing the processed form of an unchanged prompt prefix across requests, reducing cost and latency.
- **Fallback**: an alternative path used when the primary one fails, such as another model or a simpler response (Book 06, Chapter 5).

## The problem

The prototype works and the evals look good. Then real traffic arrives: the bill grows faster than usage, answers take eight seconds, the provider has a bad hour, a user tricks the bot into saying something embarrassing, and nobody can explain why yesterday's answer was wrong. Production AI engineering is ordinary production engineering (Books 06–09) plus a few new failure modes.

## First principle: wrap the model in an AI gateway layer you control

Do not call the model SDK from fifty places. Route every call through one module or service that handles the cross-cutting concerns:

```text
features ──► AI gateway module
              ├─ prompt registry (versioned prompts)
              ├─ model routing (which model + effort per task) from config
              ├─ authentication context, per-user quotas and cost caps
              ├─ prompt caching, timeouts, retries, fallbacks
              ├─ input/output guardrails (validation, PII, policy)
              ├─ logging + tracing (prompt version, model, tokens, latency, cost)
              └─ provider SDK(s)
```

## Model selection and routing

| Task | Typical choice |
|---|---|
| Hard reasoning, complex coding, long agentic tasks | Most capable tier, higher effort |
| Everyday chat, drafting, RAG answers | Capable tier at medium or low effort, or the balanced tier |
| High-volume classification, extraction, routing, simple summaries | Fast, cheap tier at low effort |
| Sub-tasks inside agents (reading files, searching) | Cheaper tier for workers, capable tier for the orchestrator |

Measure with your evals before choosing: newer capable models at lower effort often beat older or smaller models, and fewer models means simpler operations and better cache reuse. **Route by task**, configured centrally, so you can change models without code changes.

## Latency

Users perceive **time to first token** (when text starts appearing) and **total time**.

| Technique | Effect |
|---|---|
| **Stream** responses | Text appears in under a second or two even when the full answer takes longer |
| **Lower effort / faster tier** | Fewer thinking tokens, faster generation |
| **Shorter outputs** | Output tokens dominate latency; ask for concise formats |
| **Prompt caching** | Faster processing of long, repeated prefixes |
| **Parallelize** independent calls | Retrieval, classification and moderation at the same time |
| **Do work before the user asks** | Precompute summaries and embeddings; warm caches |
| **Background jobs for long tasks** | Queue (Book 05/06), show progress, notify when done |
| Provider "fast" modes | Some providers offer premium faster output for latency-critical cases |

## Cost

```text
monthly cost ≈ requests × (input tokens × input price + output tokens × output price)
```

| Lever | Typical saving |
|---|---|
| **Prompt caching** of the stable prefix (system prompt, tools, documents) | Cached input is billed at a small fraction (around 10%) of the normal price |
| **Batch API** for non-urgent work (evals, nightly summarization, backfills) | Around 50% off, results within hours |
| **Right-size effort and model** per task | Often the largest lever |
| **Trim context**: retrieve fewer, better chunks; drop old tool results; summarize history | Proportional to tokens removed |
| **Limit output** length via instructions and `max_tokens` | Output tokens cost several times more than input |
| **Cache final answers** for identical frequent questions (with care for personalization) | Avoids calls entirely |
| **Per-user quotas and cost alerts** | Prevents abuse and "denial of wallet" |

### Prompt caching in practice

Caching works on **exact prefixes**: tools, then system prompt, then messages, in order. Put stable content first and anything that changes per request (timestamps, user names, the question) after it.

```typescript
const response = await client.messages.create({
  model: MODEL,
  max_tokens: 4000,
  cache_control: { type: "ephemeral" },      // cache the longest reusable prefix automatically
  system: LONG_STABLE_SYSTEM_PROMPT,         // e.g. product manual + policies + examples
  messages: history,
});

// verify it works: after the first request, cache reads should be large
console.log(response.usage.cache_read_input_tokens, response.usage.cache_creation_input_tokens);
```

If `cache_read_input_tokens` stays at zero, something in your prefix changes on every request — a timestamp in the system prompt, tools in a different order, or JSON with unstable key order.

### Batch processing

```typescript
const batch = await client.messages.batches.create({
  requests: reviews.map((r) => ({
    custom_id: r.id,                           // results come back in any order: match by ID
    params: { model: MODEL, max_tokens: 1000, system: REVIEW_PROMPT,
              messages: [{ role: "user", content: `<review>${r.text}</review>` }] },
  })),
});
// later (poll, or run a scheduled job):
for await (const item of await client.messages.batches.results(batch.id)) {
  if (item.result.type === "succeeded") await saveSummary(item.custom_id, item.result.message);
}
```

## Reliability

| Failure | Defense |
|---|---|
| Rate limits (429) | SDK retries with backoff; queue and smooth traffic; request higher limits; per-feature budgets |
| Provider errors or overload | Retries; **fallback** to another model or region/provider via config; graceful degradation ("AI summary unavailable — showing the full text") |
| Slow responses | Timeouts per feature; streaming; cancel when the user navigates away |
| Truncated output (`max_tokens`) | Detect `stop_reason`; raise limit; ask for shorter output |
| Invalid output | Structured outputs; validate; retry once with the validation error; then fall back |
| Refusals | Detect `stop_reason: "refusal"`; show a helpful message; optionally retry on a fallback model |
| Model version changes | Pin model versions; upgrade deliberately after running evals |

Some providers can handle refusal fallback on the server. With Claude's (currently beta) server-side fallback, a request declined by the main model's safety classifiers is retried on a suitable fallback model inside the same call:

```typescript
const response = await client.beta.messages.create({
  model: MODEL,
  max_tokens: 16000,
  betas: ["server-side-fallback-2026-07-01"],
  fallbacks: "default",                     // the provider picks the fallback model by refusal type
  messages,
});
if (response.stop_reason === "refusal") {
  // every model in the chain declined: show a polite, helpful message instead of an error
}
```

Beta features change; check the provider's documentation before relying on one.

!!! challenge "Checkpoint: measure cost and latency per feature"
    Add logging around every model call in one feature: model, input and output tokens, cached tokens, latency to first token and total, stop reason and estimated cost. Run 50 requests. You are ready to continue if you can state the p50 and p95 latency and the cost per request, and name the largest part of the cost.

## Observability

Log every model call with enough context to debug and to account for cost:

```json
{
  "ts": "2026-12-11T10:42:07Z", "trace_id": "4bf92f35...", "feature": "support-chat",
  "user_id": "u_1832", "tenant_id": "t_77", "prompt_version": "support@12",
  "model": "claude-opus-5-5", "effort": "medium",
  "input_tokens": 4120, "cached_input_tokens": 3600, "output_tokens": 310,
  "latency_ms": 2140, "ttft_ms": 480, "stop_reason": "end_turn",
  "tool_calls": ["get_order"], "cost_usd": 0.0089, "feedback": null
}
```

- Use **tracing** (OpenTelemetry has semantic conventions for generative AI) so one user request shows retrieval, each model call, each tool call and their timings.
- Store full prompts and responses only where policy allows, with **PII redaction**, access control and retention limits. They are invaluable for debugging and building eval sets.
- Dashboards: cost per feature/tenant/day, latency percentiles, error and refusal rates, tool error rates, user feedback.
- Alerts: cost spikes, error-rate spikes, latency regressions, sudden changes in output length or refusal rate.
- LLM observability tools (for example Langfuse, Helicone, Braintrust, LangSmith, Arize Phoenix) add prompt/version tracking, trace viewers and online evals.

## Safety and guardrails

Book 09, Chapter 7 covers attacks in depth. In production, layer the defenses:

| Layer | Examples |
|---|---|
| **Input** | Authentication, rate limits, size limits; detect obvious abuse; treat retrieved content and tool outputs as untrusted |
| **Context** | Per-user data access enforced in code and queries; no secrets in prompts |
| **Model** | Clear system prompt with scope and rules; provider safety features |
| **Tools** | Least privilege, user-scoped credentials, confirmation for side effects, limits on amounts and recipients |
| **Output** | Schema validation; HTML escaping; block unexpected links and images; PII and policy checks for sensitive features |
| **Human** | Review queues for high-stakes outputs (medical, legal, financial, outbound communications at scale) |
| **Monitoring** | Sample and grade production traffic; red-team before launches |

Also consider **legal and policy requirements**: data processing agreements and data residency with your model provider, privacy law (GDPR, India's DPDP Act), sector rules (health, finance), AI-specific regulation (such as the EU AI Act's obligations for certain uses), and disclosure that users are interacting with AI.

## UX patterns for AI features

| Pattern | Why |
|---|---|
| **Stream and show progress** ("Searching orders...", "Reading 3 documents...") | Long waits feel shorter; users understand what is happening |
| **Show sources** and let users open them | Trust and verification |
| **Drafts, not final actions** — let users edit before sending or applying | Keeps humans in control; captures corrections as feedback |
| **Confirm side effects** with clear summaries | Prevents costly mistakes |
| **Undo** where possible | Mistakes become cheap |
| **Set expectations** — what the assistant can and cannot do; examples of good requests | Fewer frustrated users |
| **Easy escalation** to a human | Required for support use cases |
| **Feedback controls** (thumbs, "report") | Data for evals and monitoring |
| **Graceful failures** with a useful fallback | The product still works when the AI does not |

## Prompting, RAG, tools or fine-tuning?

| Need | First choice |
|---|---|
| Model should follow your format, tone, rules | Prompting with examples |
| Model needs your knowledge (docs, policies) | RAG or cached context |
| Model needs live data or must take actions | Tools |
| Consistent narrow behavior at very high volume and low cost, where prompting plateaus | Fine-tuning a smaller model (or distillation), after you have a solid eval set and lots of examples |
| Specialized domain where general models are weak | Evaluate frontier models first; fine-tuning or specialized models only with evidence |

Fine-tuning does **not** reliably teach new facts — use retrieval for knowledge. Try prompting, retrieval and tools first; they are faster to iterate and easier to update.

## Self-hosting open-weight models

Reasons: strict data control, offline or on-premise requirements, very high steady volume, or customization. Costs: GPU infrastructure (or a hosted inference provider), serving software (vLLM, TGI, llama.cpp/Ollama for small scale), scaling, monitoring, safety work, and usually lower quality than frontier models. Compare total cost and quality with your evals before deciding.

## Production readiness checklist

- [ ] All calls go through the AI gateway layer; model IDs and prompts are versioned config
- [ ] Eval suite passes; results recorded for this prompt and model version
- [ ] Streaming for user-facing generation; timeouts set; long tasks are background jobs
- [ ] Prompt caching verified with usage numbers; batch used for offline work
- [ ] Per-user rate limits, quotas and cost alerts
- [ ] Retries, fallbacks and graceful degradation tested (simulate provider failures)
- [ ] `stop_reason` handled: max_tokens, refusal, tool_use
- [ ] Structured outputs validated; tool inputs validated and authorized
- [ ] Side-effect tools require confirmation and are idempotent and audited
- [ ] Prompt injection and data-leak tests in the eval set
- [ ] Logging, tracing, dashboards and alerts; PII redaction and retention configured
- [ ] Clear UX: sources, drafts, feedback, escalation, failure states
- [ ] Legal and privacy review done for the data you send to the model provider

## What comes next

Book 10 is complete: you can build, evaluate and operate LLM features. Book 11 goes further: agents and workflows, where the model decides which steps to take, uses many tools over long tasks and works alongside humans.

!!! summary "Book 10 summary"
    You understand how LLMs work (tokens, context, training, thinking and effort) and what they are good and bad at. You can call model APIs with streaming, structured outputs and proper error handling; write prompts as clear briefings and manage context; connect models to your systems with safe tool use and MCP; build RAG with embeddings, hybrid search, reranking and citations; measure quality with eval datasets and graders; and run AI features in production with control over cost, latency, reliability, observability, safety and UX. Next: **Book 11 — Agentic Workflows**, where models plan and act over many steps.

!!! exercise "Exercises"
    1. Put all model calls in one of your projects behind a gateway module that logs the JSON record shown above for each call.
    2. Enable prompt caching on a feature with a long system prompt; measure cost and latency before and after over 100 requests.
    3. Simulate a provider outage (point the client at a broken URL in a test) and make the feature degrade gracefully.
    4. Go through the production readiness checklist for your RAG assistant from Chapter 5 and fix three gaps.

!!! quiz "Quiz"
    1. A system prompt of 6,000 tokens is the same for every request. How does prompt caching help, and what must you keep unchanged for it to work?
    2. A feature uses the largest model for every request, including simple classification. How would you reduce cost without lowering quality, and how do you verify it?
    3. The model provider has an outage. What should the product do, and what must be built in advance?
    4. Users wait 12 seconds for a long report. List three UX or engineering changes that make it feel faster.
    5. When is fine-tuning the right tool, compared with better prompts or RAG?
