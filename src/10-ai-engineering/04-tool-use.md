# Tool Use: Connecting Models to Your Systems

## Where we are

Chapter 3 improved what the model writes. This chapter lets it act: the model proposes a tool call with arguments, your code validates and executes it, and the result goes back into the context. This is how LLM features read live data and change things. It covers defining tools, the manual tool loop and SDK runner, designing good tools, confirming side effects, server-side tools and the Model Context Protocol.

Ideas this chapter uses:

- **JSON Schema**: a standard for describing the shape of JSON data; tool inputs are described with it (like Zod schemas in Book 01, Chapter 9).
- **Side effect**: an action that changes something outside the program, such as sending an email or charging a card.
- **Authorization**: checking what the current user may do (Book 05, Chapter 6); it applies to tools called on the user's behalf.

## The problem

A model alone cannot check an order status, query your database, call a payment API, read today's exchange rate or run a calculation exactly. **Tool use** (also called function calling) lets the model ask your code to perform actions and return results, so it can answer with real data and take real steps. Tool use is the foundation of agents (Book 11).

## First principle: the model proposes, your code executes

The model never executes anything itself. It outputs a structured request — "call `get_order` with `{ orderId: "B-1043" }`" — and stops. Your code decides whether to run it, runs it with proper permissions, and sends the result back. **Your code is the security boundary.**

```text
1. You send: messages + tool definitions (name, description, JSON schema)
2. Model replies: stop_reason = "tool_use", content includes tool_use blocks {id, name, input}
3. Your code: validates input, checks permissions, executes the tool
4. You send: the assistant message + a user message with tool_result blocks
5. Model replies: either more tool calls (go to 3) or a final answer
```

## Defining tools

A tool definition is a name, a description and a JSON Schema for its input. The **description is a prompt**: it tells the model when and how to use the tool.

```typescript
import Anthropic from "@anthropic-ai/sdk";

const tools: Anthropic.Tool[] = [
  {
    name: "get_order",
    description:
      "Look up a customer's order by order ID. Returns status, items, shipping carrier, " +
      "tracking number and estimated delivery date. Use this whenever the customer asks " +
      "about an order; never guess order details. Order IDs look like 'B-1043'.",
    input_schema: {
      type: "object",
      properties: {
        orderId: { type: "string", description: "Order ID, e.g. B-1043" },
      },
      required: ["orderId"],
      additionalProperties: false,
    },
    strict: true,     // guarantees the input matches the schema exactly
  },
  {
    name: "search_books",
    description:
      "Search the Bookly catalog by title, author or topic. Returns up to 10 books with " +
      "id, title, author, price in INR and stock status.",
    input_schema: {
      type: "object",
      properties: {
        query: { type: "string" },
        maxPrice: { type: "number", description: "Optional maximum price in INR" },
      },
      required: ["query"],
      additionalProperties: false,
    },
  },
];
```

## The tool loop (manual version)

Writing the loop yourself once is the best way to understand it, and it gives you full control for approvals and logging.

```typescript
import { client, MODEL } from "./llm";

async function runTool(name: string, input: unknown, userId: string): Promise<string> {
  switch (name) {
    case "get_order": {
      const { orderId } = input as { orderId: string };
      const order = await db.order.findFirst({ where: { id: orderId, userId } });  // scoped to THIS user
      return order ? JSON.stringify(toPublicOrder(order)) : "No order with that ID for this customer.";
    }
    case "search_books": {
      const { query, maxPrice } = input as { query: string; maxPrice?: number };
      return JSON.stringify(await searchCatalog(query, maxPrice));
    }
    default:
      throw new Error(`Unknown tool ${name}`);
  }
}

export async function answer(userId: string, messages: Anthropic.MessageParam[]) {
  for (let step = 0; step < 10; step++) {                   // hard cap on loop iterations
    const response = await client.messages.create({
      model: MODEL, max_tokens: 16000, system: SUPPORT_PROMPT, tools, messages,
    });
    messages.push({ role: "assistant", content: response.content });

    if (response.stop_reason !== "tool_use") return response;   // final answer (or refusal / max_tokens)

    const results: Anthropic.ToolResultBlockParam[] = [];
    for (const block of response.content) {
      if (block.type !== "tool_use") continue;
      try {
        const output = await runTool(block.name, block.input, userId);
        results.push({ type: "tool_result", tool_use_id: block.id, content: output });
      } catch (err) {
        results.push({ type: "tool_result", tool_use_id: block.id,
                       content: `Error: ${(err as Error).message}`, is_error: true });
      }
    }
    messages.push({ role: "user", content: results });          // ALL results in ONE user message
  }
  throw new Error("Tool loop exceeded 10 steps");
}
```

Details that matter:

- The model may request **several tools in parallel** in one response. Execute them (concurrently if safe) and return **all** results in a single user message.
- Return errors as `tool_result` with `is_error: true` and a helpful message; the model can often recover (fix the ID, try another tool, or tell the user).
- Cap iterations and total tokens per request so a confused loop cannot run up cost.
- Parse tool inputs as objects; never do string matching on the serialized JSON.

## The tool runner (SDK helper)

Once you understand the loop, the SDK's tool runner can drive it for you, with Zod schemas validating inputs:

```typescript
import { betaZodTool } from "@anthropic-ai/sdk/helpers/beta/zod";
import { z } from "zod";

const searchBooks = betaZodTool({
  name: "search_books",
  description: "Search the Bookly catalog by title, author or topic.",
  inputSchema: z.object({ query: z.string(), maxPrice: z.number().optional() }),
  run: async ({ query, maxPrice }) => JSON.stringify(await searchCatalog(query, maxPrice)),
});

const final = await client.beta.messages.toolRunner({
  model: MODEL,
  max_tokens: 16000,
  max_iterations: 10,
  tools: [searchBooks],
  messages: [{ role: "user", content: "Suggest three beginner books on investing under ₹500." }],
});
```

Use the manual loop when you need human approval before certain tools, custom logging per step, or conditional execution.

!!! challenge "Checkpoint: a tool loop"
    Implement two tools, `get_order_status(order_id)` and `cancel_order(order_id)`, with a manual loop: send the request, execute tool calls, return results, repeat until the model stops. Require user confirmation before `cancel_order` runs. You are ready to continue if asking "cancel my last order" shows a confirmation step and an invalid order ID returns a clear tool error that the model explains to the user.

## Designing good tools

| Principle | Example |
|---|---|
| **Clear, specific names and descriptions** | `get_order` with what it returns and when to use it, not `query` |
| **Few, well-designed tools beat many overlapping ones** | One `search_books` with filters, not `search_by_title`, `search_by_author`, `search_by_topic` |
| **Inputs the model can produce reliably** | Natural identifiers and enums; validate formats |
| **Return what the model needs, compactly** | Selected fields, not entire DB rows; paginate long lists |
| **Helpful errors** | "No order B-1043 for this customer. Order IDs start with B-." |
| **Idempotent and safe by default** | Read tools freely; write tools require confirmation and idempotency keys |
| **Scoped to the user** | Tools act with the end user's permissions, never admin credentials |

## Tools with side effects: confirmation and safety

Reading data is low-risk. **Writing** (refunds, emails, cancellations, payments) needs extra care:

```text
Model proposes: cancel_order({ orderId: "B-1043" })
      │
      ▼
Your code: is this user allowed? is the order cancellable? amount under limit?
      │
      ▼
UI: "Cancel order B-1043 (₹1,240)? [Confirm] [Keep order]"   ← human approves
      │
      ▼
Execute with idempotency key, log to audit trail, return result to the model
```

Never let text the model *read* (emails, web pages, documents) trigger sensitive tools without the user's explicit confirmation — that is how prompt injection becomes real damage (Book 09, Chapter 7).

## Server-side tools

Some providers run tools on their own infrastructure: **web search**, **web fetch**, **code execution** in a sandbox. You enable them in the `tools` list and the provider executes them inside the same request — no loop code on your side. Useful for research assistants, data analysis and up-to-date answers, with controls such as allowed domains and maximum uses.

## Tool use for structured extraction

Tools are also a way to get structured data: define a tool whose input schema is the shape you want. Today, dedicated **structured outputs** (Chapter 2) are usually simpler for pure extraction; use tools when the model should *choose* whether and which action to take.

## The Model Context Protocol (MCP)

Every app defining its own tools for every service does not scale. **MCP** is an open protocol for packaging tools (and data resources and prompts) as **servers** that any compatible AI application (**client**) can connect to: there are MCP servers for GitHub, databases, Slack, Google Drive, browsers, internal APIs and thousands more.

```text
AI application (MCP client)  ◄── MCP ──►  MCP server: GitHub   (tools: list_issues, create_pr ...)
                             ◄── MCP ──►  MCP server: Postgres (tools: query, list_tables ...)
                             ◄── MCP ──►  MCP server: your internal API
```

Write an MCP server once and it works with Claude apps, IDEs and other agent frameworks. Book 11 builds one. Security still applies: an MCP server's tools run with whatever credentials you give them, and their descriptions and outputs are untrusted input to the model.

## What comes next

Tools give the model live data one call at a time. Many products need the model to answer from large collections of documents. Chapter 5 covers embeddings and retrieval-augmented generation (RAG).

!!! summary "Chapter summary"
    - The model proposes tool calls; your code validates, authorizes and executes them.
    - Tool definitions are prompts: precise names, descriptions and schemas; use strict schemas.
    - The loop: call → tool_use → execute → tool_result → repeat; cap iterations; return all parallel results together; report errors with is_error.
    - Design few, clear, user-scoped tools that return compact results and helpful errors.
    - Require human confirmation for side effects; never let read content trigger sensitive actions.
    - Server-side tools handle search, fetch and code execution; MCP standardizes tool servers.

!!! exercise "Exercises"
    1. Build the Bookly support assistant with `get_order` and `search_books` against a small SQLite or Postgres database. Log every tool call.
    2. Add a `cancel_order` tool that requires confirmation in a web UI before executing.
    3. Try to break your assistant: ask about another customer's order, give malformed IDs, ask it to do something no tool supports. Fix what fails.

!!! quiz "Quiz"
    1. The model calls `get_order(order_id="A123")` for a user who does not own order A123. Whose job is it to prevent the data leak, and how?
    2. A tool returns 50,000 tokens of raw JSON. What problems does this cause, and how should the tool be designed?
    3. Why should tool errors be returned to the model as results rather than thrown as exceptions that end the loop?
    4. Give two signs that a set of tools is badly designed for a model.
    5. What does MCP standardise, and what problem does it solve for teams with many AI clients?
