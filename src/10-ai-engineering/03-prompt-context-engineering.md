# Prompt and Context Engineering

## Where we are

Chapter 2 made API calls work. This chapter makes them produce good results. A model knows nothing about your product, users or data beyond what the request contains, so the job is to state everything the task depends on, clearly and in a good order. It covers prompt structure, core techniques (examples, structure, reasoning, output format), product system prompts, managing context in long interactions and treating prompts as code.

Ideas this chapter uses:

- **Stateless API**: every request carries the full context (Chapter 2).
- **Context window**: the maximum number of tokens the model can consider in one request (Chapter 1).
- **Regression**: a change that makes something that worked before stop working; prompts can regress like code.

## The problem

The same model can give an excellent answer or a useless one depending on what you send it. Vague instructions give vague results; missing context gives invented details; conflicting rules give inconsistent behavior. Prompting is not magic phrasing. It is **clear technical writing for a very capable reader who knows nothing about your situation**.

## First principle: the model only knows what is in the context — state everything the task depends on

The model has broad general knowledge but no knowledge of your company, users, data or standards beyond what the request contains. A complete prompt therefore states the goal, the audience, the constraints, the relevant documents or data, examples of good output, the output format, and how to handle edge cases and missing information. Anything left out is either guessed or ignored.

**Context engineering** is the broader discipline: deciding *everything* that goes into the context window for each request — system instructions, retrieved documents, conversation history, tool definitions, tool results, memory — and keeping it relevant, well-organized and within budget.

## The anatomy of a good prompt

```text
SYSTEM PROMPT (stable across requests)
  1. Role and goal          — who the model is acting as, what success means
  2. Audience and tone      — who reads the output
  3. Context about the app  — product, domain facts, policies
  4. Rules and constraints  — what to do, what never to do, and WHY
  5. Output format          — structure, length, language
  6. Examples               — a few high-quality input→output pairs
  7. Edge cases             — missing data, off-topic requests, uncertainty

USER MESSAGE (changes per request)
  8. Documents / data       — clearly delimited
  9. The actual question or task
```

### A worked example

Weak:

```text
Summarize this review.
```

Strong:

```text
You write summaries of customer product reviews for an internal dashboard used by the
product team of an e-commerce store selling kitchen appliances.

Goal: help product managers quickly spot recurring problems and praised features.

For each review, write:
- sentiment: positive, mixed or negative
- 1–3 bullet points of concrete issues or praise, each under 15 words
- "product defect: yes/no" — yes only if the review describes the product malfunctioning,
  not delivery or packaging problems (those are handled by a different team)

If the review is not about the product (e.g., only about delivery), say so in one bullet.
Do not invent details that are not in the review. Quote exact phrases when useful.

<review>
{{review_text}}
</review>
```

What changed: audience, goal, explicit format, definitions for ambiguous terms ("defect"), the **reason** behind a rule (another team handles delivery), handling for an edge case, and a guard against invention.

## Core techniques

### 1. Be explicit and specific

Modern models follow instructions precisely. If you want a comprehensive answer, ask for it; if you want brevity, set a length. "Write a function" gets a function; "write a production-ready function with input validation, error handling and tests" gets that.

### 2. Explain why

Rules with reasons generalize better. "Never use ellipses" is brittle; "Your response will be read aloud by a text-to-speech engine, so avoid ellipses and symbols it cannot pronounce" lets the model handle cases you did not list.

### 3. Delimit inputs clearly

Use XML-style tags (or clear headings) to separate instructions from data:

```text
<instructions>...</instructions>
<contract>
...long document...
</contract>
<question>Which clauses allow early termination?</question>
```

Benefits: the model knows where documents start and end, you can refer to them by name ("using only the <contract>"), and it reduces confusion when documents contain instruction-like text (though it does **not** make prompt injection impossible — Book 09, Chapter 7).

### 4. Put long documents first, the question last

For long inputs (tens of thousands of tokens), place documents at the top and the specific question and instructions at the end. Ask the model to first quote the relevant passages, then answer — this grounds the answer in the text.

### 5. Show examples (few-shot)

Two to five well-chosen examples communicate format and judgment better than paragraphs of rules. Make them **diverse** (cover different cases, including edge cases) so the model does not copy surface features of a single example.

```text
<examples>
<example>
<input>The blender broke after two uses, motor smells burnt.</input>
<output>sentiment: negative | product defect: yes | - motor failed after two uses; burning smell</output>
</example>
<example>
<input>Arrived late and the box was crushed, but the kettle works great.</input>
<output>sentiment: mixed | product defect: no | - kettle works well | - delivery late, box damaged (not product)</output>
</example>
</examples>
```

### 6. Let the model think — or break the task into steps

For complex tasks, reasoning before answering improves quality. Reasoning models do this internally (raise **effort** for harder tasks). You can also structure the work: "First list the requirements, then check each against the code, then give your verdict." For very complex pipelines, split into multiple calls (**prompt chaining**): extract → analyze → write, each with its own focused prompt and validation in between.

### 7. Specify the output format positively

Say what to do, not only what to avoid: "Write in flowing paragraphs" works better than "don't use bullet points". For machine-readable output, use structured outputs (Chapter 2) rather than asking nicely for JSON.

!!! note "Techniques that changed"
    Older guides recommend **prefilling** the start of the assistant's reply (for example starting it with `{`) to force JSON. The newest models do not support prefill; use structured outputs or format instructions instead. Likewise, ALL-CAPS warnings ("YOU MUST ALWAYS...") were common for older, less attentive models. Current models follow normal instructions well and over-apply shouted rules, so state rules calmly and explain them.

### 8. Give the model a way out

Tell it what to do when it cannot complete the task: "If the answer is not in the documents, say 'I could not find this in the provided documents' and suggest who to contact." Without an exit, models tend to guess.

### 9. Separate stable from variable content

Keep the system prompt stable (role, rules, examples) and put per-request data in the user message. This makes prompts easier to version and test, and enables **prompt caching**: providers can reuse the processing of an identical prefix at a fraction of the cost (Chapter 7).

!!! challenge "Checkpoint: rewrite a vague prompt"
    Take the prompt "Summarise this support ticket" and rewrite it with: the goal and audience, what to include and exclude, the output format, two examples, and what to do when information is missing. Run both prompts on five real or realistic tickets. You are ready to continue if the rewritten prompt produces consistent formatting on all five and handles a ticket with missing details correctly.

## System prompts for products: a template

```text
You are "Ava", the support assistant for Bookly, an online bookstore in India.

## Your job
Help customers with orders, shipping, returns and book recommendations.
Success = the customer's issue is resolved or correctly handed to a human.

## Tone
Friendly, concise, plain English. Use the customer's language if they write in Hindi.

## What you know
- Shipping: 3–5 business days in metros, 5–8 elsewhere. Free above ₹499.
- Returns: within 7 days of delivery for damaged or wrong items. Refunds in 5–7 days.
(Policies change; if a tool returns newer policy text, the tool result wins.)

## Tools
Use get_order to look up orders. Never guess an order status.

## Rules
- Only discuss Bookly topics. For unrelated requests, politely decline.
- Never promise refunds or exceptions; offer to connect a human agent instead.
  (Only human agents can approve exceptions.)
- Never ask for card numbers or passwords.

## When unsure
Say what you are unsure about and offer to connect a human agent.
```

## Managing context over long interactions

Context windows are large (hundreds of thousands to a million tokens), but more context is not always better: it costs more, increases latency, and irrelevant material can distract.

| Technique | How |
|---|---|
| **Retrieve, don't dump** | Fetch only relevant documents per question (Chapter 5) |
| **Summarize old turns** | Replace early conversation with a summary |
| **Trim tool results** | Keep only fields the model needs; drop old tool outputs once used |
| **Structured memory** | Store durable facts (user preferences, decisions) and inject them when relevant |
| **Provider features** | Compaction and context editing features clear or summarize old context automatically |

## Prompts are code: version, review and test them

- Store prompts in files in the repository (or a prompt registry), not inline strings scattered through code.
- Use templates with named variables; escape or delimit user-provided content.
- Review prompt changes like code changes.
- **Never change a production prompt without running your evaluation set** (Chapter 6): small wording changes can fix one case and break five others.
- Record which prompt version and model produced each output (for debugging and audits).

```typescript
// prompts/review-summary.ts
export const REVIEW_SUMMARY_V3 = {
  id: "review-summary@3",
  system: `You write summaries of customer product reviews ...`,
  user: (review: string) => `<review>\n${review}\n</review>`,
};
```

## Common mistakes

| Mistake | Fix |
|---|---|
| Vague task ("make it better") | State goal, audience, criteria for "better" |
| Missing context the model cannot know | Add product facts, definitions, policies, data |
| Contradictory rules accumulated over months | Periodically rewrite the prompt from scratch; test |
| One giant prompt doing five jobs | Split into a chain or route to specialized prompts |
| Examples that are all the same shape | Use diverse examples, including edge cases |
| Asking for JSON in prose and parsing with regex | Use structured outputs |
| Secrets or private data of other users in prompts | Never; assume prompts can leak |
| Judging a prompt by one good output | Evaluate on a dataset (Chapter 6) |

## What comes next

Prompts control what the model says. To act on real systems (look up an order, search documents, create a ticket), the model needs tools. Chapter 4 covers tool use: defining tools, the tool loop, designing good tools and handling side effects safely.

!!! summary "Chapter summary"
    - Write prompts as briefings: goal, audience, context, rules with reasons, format, examples, edge cases.
    - Delimit data with tags; long documents first, question last; ask for quotes before answers.
    - Use diverse few-shot examples; let the model reason or chain steps for complex work.
    - Give the model an exit when it cannot answer.
    - Context engineering: retrieve, summarize and trim to keep the window relevant.
    - Treat prompts as versioned, reviewed and tested code.

!!! exercise "Exercises"
    1. Take a one-line prompt you use and rewrite it with the anatomy above. Compare outputs on ten inputs.
    2. Write a system prompt for a support assistant for a business you know. Include at least two rules with reasons and one edge case.
    3. Build a three-step prompt chain (extract facts → identify risks → write an executive summary) for a contract or policy document, validating each step's output.

!!! quiz "Quiz"
    1. A system prompt says "Never mention competitors" but the model still does when users ask directly. Give two improvements to the prompt and one non-prompt safeguard.
    2. Why do examples ("few-shot") often work better than long descriptions, and what is the risk of using only one example?
    3. A conversation reaches 150,000 tokens and answers get worse. Name two context-management techniques.
    4. Why should long reference documents usually go before the question in the prompt?
    5. How would you test that a prompt change did not make other cases worse?
