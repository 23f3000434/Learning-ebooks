# Calling LLM APIs

## Where we are

Chapter 1 explained how LLMs work. This chapter calls one from code. The most important fact is that the API is stateless: every request must contain the full conversation and instructions. It covers the request shape, multi-turn conversations, thinking and effort, streaming, structured outputs, images and documents, errors and retries, stop reasons and token-based cost, using the HTTP and async patterns from Books 01 and 05.

Ideas this chapter uses:

- **API key**: a secret credential identifying your account; it must live on the server, never in frontend code (Book 05, Chapter 6).
- **Streaming response**: the server sends the answer in pieces as it is generated, using Server-Sent Events (Book 05, Chapter 8).
- **Retry with backoff**: repeating a failed request after increasing delays, for transient errors such as rate limits (Book 01, Chapter 6).

## The problem

Your first AI feature usually starts as a single API call. Production features need much more: conversation history, streaming for responsiveness, structured outputs your code can trust, error handling and retries, token budgets, and secrets kept on the server. This chapter builds those foundations with the Anthropic TypeScript SDK; other providers' APIs have the same shape (messages in, content out).

## First principle: the API is stateless — every request carries the full context

Each request contains everything the model needs: system instructions, the conversation so far, and available tools. The API does not remember previous requests. Your application owns the conversation state.

## Setup

```bash
npm install @anthropic-ai/sdk zod
```

Credentials come from the environment, never from code. For local development, sign in once with Anthropic's CLI (`ant auth login`) or set `ANTHROPIC_API_KEY`; in deployed environments use a key stored in your secret manager (Book 09). The SDK's zero-argument constructor finds either.

```typescript
// src/llm.ts
import Anthropic from "@anthropic-ai/sdk";

export const client = new Anthropic();           // reads credentials from the environment
export const MODEL = process.env.LLM_MODEL ?? "claude-opus-5-5";   // keep model IDs in config
```

!!! danger "Never call model APIs from the browser with your key"
    A key in frontend code is public. Browsers and mobile apps call **your** backend; your backend calls the model provider, applying authentication, rate limits and cost caps per user.

## The basic request

```typescript
import { client, MODEL } from "./llm";

const response = await client.messages.create({
  model: MODEL,
  max_tokens: 16000,
  system: "You are a concise assistant for an online bookstore. Answer in at most 3 sentences.",
  messages: [{ role: "user", content: "What is the difference between paperback and hardcover?" }],
});

// content is an array of typed blocks; narrow by type before reading text
for (const block of response.content) {
  if (block.type === "text") console.log(block.text);
}

console.log(response.stop_reason);  // "end_turn", "max_tokens", "tool_use", "refusal", ...
console.log(response.usage);        // { input_tokens, output_tokens, cache_read_input_tokens, ... }
```

The parts:

| Field | Purpose |
|---|---|
| `model` | Which model and version to use |
| `max_tokens` | Upper limit on output tokens; hitting it cuts the answer off (`stop_reason: "max_tokens"`) |
| `system` | Instructions, persona, rules and stable context for the whole conversation |
| `messages` | Alternating `user` / `assistant` turns; the first must be `user` |
| `content` (response) | Blocks: `text`, `thinking`, `tool_use`, ... |
| `stop_reason` | Why generation stopped — always check it |
| `usage` | Token counts for cost tracking |

## Multi-turn conversations

```typescript
import Anthropic from "@anthropic-ai/sdk";

const history: Anthropic.MessageParam[] = [];

async function chat(userText: string): Promise<string> {
  history.push({ role: "user", content: userText });
  const response = await client.messages.create({
    model: MODEL, max_tokens: 16000, system: SYSTEM_PROMPT, messages: history,
  });
  // store the full content (not just the text) so thinking/tool blocks are preserved
  history.push({ role: "assistant", content: response.content });
  return response.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("");
}
```

In a real app, `history` lives in your database keyed by conversation ID and user ID. Long conversations grow expensive; strategies include summarizing older turns, trimming old tool results, or provider-side **compaction** features that summarize automatically.

## Thinking and effort

Reasoning models think before answering. On current Claude models thinking is adaptive (the model decides how much) and you control depth with **effort**:

```typescript
const response = await client.messages.create({
  model: MODEL,
  max_tokens: 16000,
  output_config: { effort: "high" },     // low | medium | high | xhigh | max
  messages: [{ role: "user", content: "Find the bug in this function and explain it: ..." }],
});
```

| Effort | Use for |
|---|---|
| `low` | Chat, classification, simple extraction, high-volume or latency-sensitive routes |
| `medium` | Everyday tasks; a cost-saving step down where quality holds |
| `high` | Coding, analysis, anything where quality matters most |
| `xhigh` / `max` | Hard reasoning and long agentic tasks where correctness beats cost |

Measure before raising effort: higher effort costs more tokens and time, and many tasks do not benefit.

## Streaming

Without streaming, users stare at a spinner until the full answer is ready. With streaming, text appears as it is generated, and long requests avoid HTTP timeouts.

```typescript
const stream = client.messages.stream({
  model: MODEL,
  max_tokens: 64000,
  messages: [{ role: "user", content: "Write a 1,000-word guide to caring for succulents." }],
});

stream.on("text", (delta) => process.stdout.write(delta));   // print as it arrives
const final = await stream.finalMessage();                     // full Message when done
console.log("\n", final.usage);
```

Streaming to a browser: your backend reads the provider stream and forwards chunks to the client using **Server-Sent Events** or a streamed HTTP response (Book 02 and 05 cover both).

```typescript
// Hono route: stream model text to the browser as SSE
import { Hono } from "hono";
import { streamSSE } from "hono/streaming";

const app = new Hono();
app.post("/api/chat", async (c) => {
  const { message } = await c.req.json<{ message: string }>();
  // (authenticate, rate-limit and load history here)
  return streamSSE(c, async (sse) => {
    const stream = client.messages.stream({
      model: MODEL, max_tokens: 16000, messages: [{ role: "user", content: message }],
    });
    stream.on("text", (delta) => { void sse.writeSSE({ event: "delta", data: delta }); });
    const final = await stream.finalMessage();
    await sse.writeSSE({ event: "done", data: JSON.stringify({ stop: final.stop_reason }) });
  });
});
```

!!! challenge "Checkpoint: a robust API call"
    Write a server-side function that sends a user question with a system prompt, streams the answer to the console, handles a rate-limit error with backoff, checks the stop reason, and logs input and output token counts. You are ready to continue if a deliberately tiny `max_tokens` produces a handled "max tokens" stop reason instead of silently truncated output.

## Structured outputs

When code consumes the result, you need guaranteed shape, not "JSON-ish text". Use the provider's structured output feature with a schema:

```typescript
import { z } from "zod";
import { zodOutputFormat } from "@anthropic-ai/sdk/helpers/zod";

const Ticket = z.object({
  category: z.enum(["billing", "shipping", "returns", "technical", "other"]),
  urgency: z.enum(["low", "medium", "high"]),
  summary: z.string(),
  orderId: z.string().nullable(),
});

const response = await client.messages.parse({
  model: MODEL,
  max_tokens: 4000,
  output_config: { format: zodOutputFormat(Ticket) },
  messages: [{ role: "user", content: `Classify this support email:\n\n${emailText}` }],
});

const ticket = response.parsed_output;    // typed as z.infer<typeof Ticket>, or null if parsing failed
if (!ticket) throw new Error("Model output did not match schema");
```

Structured outputs constrain the **format**; they do not guarantee the **content** is correct. Still validate business rules (does that order ID exist and belong to this customer?).

## Images and documents

Most frontier models accept images and PDFs alongside text:

```typescript
const response = await client.messages.create({
  model: MODEL,
  max_tokens: 4000,
  messages: [{
    role: "user",
    content: [
      { type: "image", source: { type: "url", url: "https://example.com/receipt.jpg" } },
      { type: "text", text: "Extract merchant, date, total and currency from this receipt." },
    ],
  }],
});
```

Use cases: receipts and invoices, screenshots for support, charts, scanned forms, UI review.

## Errors, retries and timeouts

| Error | Meaning | Action |
|---|---|---|
| 400 Bad request | Invalid parameters, context too long | Fix the request; do not retry |
| 401 / 403 | Bad credentials or permissions | Alert; do not retry |
| 429 Rate limited | Too many requests or tokens per minute | Retry with backoff; respect `retry-after`; queue work |
| 500 / 529 Overloaded | Provider-side problems | Retry with backoff; consider a fallback model |
| Timeout / connection | Network issues, long generation | Retry; stream long requests |

The official SDKs already retry connection errors, 429s and 5xx responses with exponential backoff (2 retries by default) — configure rather than re-implement:

```typescript
// timeout is in milliseconds
const client = new Anthropic({ maxRetries: 4, timeout: 60_000 });

try {
  const res = await client.messages.create({ /* ... */ });
} catch (err) {
  if (err instanceof Anthropic.RateLimitError) {
    // queue for later; tell the user to wait
  } else if (err instanceof Anthropic.BadRequestError) {
    // log it: a bug in our request
  } else if (err instanceof Anthropic.APIError) {
    // log err.status; show a friendly message
  } else {
    throw err;
  }
}
```

## Stop reasons you must handle

```typescript
switch (response.stop_reason) {
  case "end_turn":    // normal finish
    break;
  case "max_tokens":  // output cut off: raise max_tokens or ask for shorter output
    break;
  case "tool_use":    // the model wants to call a tool (Chapter 4)
    break;
  case "refusal":     // declined for safety reasons: show a fallback message
    break;
}
```

## Counting tokens and estimating cost

```typescript
const count = await client.messages.countTokens({
  model: MODEL, system: SYSTEM_PROMPT, messages: history,
});
console.log(count.input_tokens);
```

A simple cost model (prices per million tokens, from the provider's pricing page — they change, so keep them in config):

```text
cost = input_tokens  × input_price  / 1,000,000
     + output_tokens × output_price / 1,000,000
     (cached input tokens are billed at a large discount)

Example: 3,000 input + 500 output tokens at $4 / $20 per million
       = 0.012 + 0.010 = $0.022 per request
       × 100,000 requests/day = $2,200/day   ← why caching, model choice and effort matter
```

Log `usage` for every request with feature name and user ID, so you can see cost per feature and per customer.

## What comes next

Calling the API is the easy part. The quality of the answer depends almost entirely on what you put in the context: instructions, examples, data and structure. Chapter 3 covers prompt and context engineering.

!!! summary "Chapter summary"
    - APIs are stateless; your app stores and resends conversation history.
    - Keys stay on the server; model IDs live in config.
    - Check `stop_reason` and log `usage` on every call.
    - Use effort to trade quality against cost and latency.
    - Stream long outputs to users; forward with SSE.
    - Use structured outputs with schemas for machine-readable results, and still validate the content.
    - Rely on SDK retries for transient errors; handle rate limits and refusals gracefully.

!!! exercise "Exercises"
    1. Build a CLI chat program that keeps history, streams responses, and prints token usage and estimated cost after each turn.
    2. Build an endpoint that classifies support emails into the `Ticket` schema; test it with 20 varied emails, including spam and non-English text.
    3. Add a Hono SSE endpoint and a small HTML page that renders the streamed answer as it arrives.

!!! quiz "Quiz"
    1. A chat feature sends only the user's latest message to the API. What does the user experience, and why?
    2. A feature makes 1 million requests a month, each with 2,000 input tokens and 500 output tokens, on a model priced at $4 per million input and $20 per million output tokens. What is the monthly cost?
    3. Why must code check the stop reason before using the response content? Name two stop reasons other than a normal end.
    4. When should you stream responses, and when is streaming unnecessary?
    5. Why is structured output (a JSON schema) better than asking "reply in JSON" and parsing the text?
