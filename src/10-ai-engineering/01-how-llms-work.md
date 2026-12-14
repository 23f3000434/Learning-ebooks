# How Large Language Models Work (for Engineers)

## Where we are

Books 01–09 built, scaled, deployed and secured conventional software, where the same input always produces the same output. Large language models are different: they generate text by probability, they can follow instructions written in plain English, and they can be wrong in fluent ways. This book teaches you to build reliable products on top of them. It starts with how they work, because every engineering decision later (context, cost, evaluation) follows from it.

How this book is built:

- Chapter 1: how LLMs work (tokens, transformers, training, sampling).
- Chapter 2: calling LLM APIs correctly.
- Chapter 3: prompt and context engineering.
- Chapter 4: tool use, connecting models to your systems.
- Chapter 5: embeddings and retrieval-augmented generation (RAG).
- Chapter 6: evaluation.
- Chapter 7: running AI features in production.

Ideas this chapter uses:

- **Probability distribution**: a list of possible outcomes with a probability for each, summing to 1 (Book 30 covers this formally).
- **Vector**: a list of numbers; similar meanings can be represented by vectors pointing in similar directions (Book 30, Chapter 4).
- **Training data**: the text a model learned from; the model's knowledge stops at its training cutoff date.

## The problem

Large language models (LLMs) can write, summarize, translate, reason about code, extract data from messy documents and operate tools. They also make things up, behave differently on slightly different inputs, cost money per word, and can be manipulated. To build products on them you do not need to train models, but you do need an accurate mental model of what they are, so you can predict where they will work and where they will fail.

**AI engineering** is the discipline of building reliable software on top of foundation models: choosing models, designing prompts and context, connecting models to data and tools, measuring quality, and running all of it in production with control over cost, latency and safety.

## First principle: an LLM predicts the next token, given everything before it

An LLM is a function:

```text
f(sequence of tokens so far) → probability distribution over the next token
```

Generation is a loop: pick a token from the distribution, append it, repeat until a stop condition. Everything the model "knows" about your task must be either:

1. **in its weights** (learned during training from huge amounts of text and code), or
2. **in its context** (the text you send in this request: instructions, documents, conversation, tool results).

There is no hidden memory between requests. If information is not in the weights and not in the context, the model cannot use it — but it may still produce a fluent, confident guess. That is the root of **hallucination**.

## Tokens

Models do not read characters or words; they read **tokens** — chunks of text from a fixed vocabulary (typically 100k–200k entries). Common words are one token; rare words, code identifiers and non-English text split into several.

```text
"Hello world"                 → ["Hello", " world"]                      2 tokens
"unbelievableness"            → ["un", "believ", "able", "ness"]          ~4 tokens
"नमस्ते"                       → several tokens (non-Latin scripts cost more)
```

Rules of thumb for English: **1 token ≈ 4 characters ≈ 0.75 words**. 1,000 tokens ≈ 750 words ≈ 1.5 pages.

Why tokens matter to engineers:

- **Pricing** is per token (input and output priced separately; output usually costs 4–5× more).
- **Limits**: the **context window** (max input + output tokens per request) and `max_tokens` (max output tokens) are measured in tokens.
- **Latency** grows with output tokens (generated one at a time) and, less, with input tokens.
- Tokenization explains odd weaknesses: counting letters in a word, exact character manipulation, and arithmetic on long numbers are harder than they look because the model sees chunks, not characters.

Use the provider's token-counting endpoint for exact counts; tokenizers differ between models and even between versions of the same model family.

## From tokens to meaning: embeddings and the transformer

Each token is mapped to a vector (a list of thousands of numbers) called an **embedding**. Similar meanings end up close together in this vector space. The **transformer** architecture then processes all tokens through many layers. Its key mechanism, **attention**, lets every token look at every earlier token and decide which ones are relevant ("it" → which noun? which function does this variable belong to?).

```text
tokens → embeddings → [ attention + feed-forward ] × N layers → next-token probabilities
```

Three consequences you will feel in practice:

1. **Context is the model's working memory.** Everything relevant must be in the window, and well organized.
2. **Cost of long context.** Processing more tokens costs more money and time; providers offer **prompt caching** to reuse work for repeated prefixes (Chapter 7).
3. **Position and clarity matter.** Models handle long contexts well today, but clearly structured input (headings, tags, documents first and the question last) still improves results.

## How models are trained (briefly)

| Stage | What happens | Effect |
|---|---|---|
| **Pre-training** | Predict the next token on trillions of tokens of web text, books, code | Broad knowledge, language and coding ability; no notion of "assistant" |
| **Instruction tuning** | Train on examples of instructions and good responses | Follows instructions, answers questions |
| **Preference training / RL** | Reinforcement learning from human feedback, AI feedback and verifiable rewards (tests pass, math is correct) | Helpful, honest, harmless behavior; better reasoning; tool use |
| **Reasoning training** | Reward correct final answers after the model "thinks" step by step | **Reasoning models** that spend extra tokens thinking before answering |

The **knowledge cutoff** is the date the training data ends. The model knows nothing after it unless you provide it in context (search results, documents, tool calls).

!!! challenge "Checkpoint: see tokens"
    Use a tokenizer tool (or an API's token-counting endpoint) to count tokens for: an English paragraph, the same paragraph in Hindi, 20 lines of JSON and 20 lines of code. You are ready to continue if you can explain why the token counts differ so much for similar amounts of meaning, and what that means for cost.

## Sampling, thinking and effort

The model outputs probabilities; a **sampling** strategy picks the token. Classic controls were `temperature` (0 = most likely token, higher = more random) and `top_p`. Modern reasoning models increasingly hide these knobs: the newest Claude models, for example, do not accept `temperature` at all, and instead expose:

- **Thinking**: the model reasons internally before answering. On recent models this is **adaptive** — the model decides how much to think based on the difficulty of the task.
- **Effort**: a dial (`low` → `max`) that trades thoroughness and token spend against speed and cost.

Either way, outputs are **non-deterministic**: the same prompt can produce different answers. Design for it: validate outputs, use structured formats, and evaluate over many runs rather than one.

## What LLMs are good and bad at

| Strong | Weak or risky |
|---|---|
| Understanding and generating natural language in many languages | Facts after the knowledge cutoff; niche facts rarely seen in training |
| Writing, editing, summarizing, translating, changing tone | Exact recall of long documents not in context (they paraphrase) |
| Reading and writing code; explaining errors | Precise arithmetic on large numbers without a tool |
| Extracting structured data from unstructured text | Guaranteeing an output format without structured-output features |
| Classification, routing, tagging with nuanced criteria | Consistency across runs without careful design |
| Reasoning through multi-step problems, planning, using tools | Knowing when they do not know (calibration is improving but imperfect) |
| Reading images, charts, PDFs, screenshots | Resisting manipulation from text they read (prompt injection) |

The practical rule: **give the model the facts (context) and the tools (calculators, search, databases, code execution), and use it for judgment, language and orchestration.**

## The model landscape

| Category | Examples | When to use |
|---|---|---|
| **Frontier proprietary models via API** | Anthropic Claude (Opus, Sonnet, Haiku tiers), OpenAI GPT, Google Gemini | Best quality, no infrastructure; pay per token |
| **Open-weight models** | Llama, Mistral, Qwen, DeepSeek, Gemma | Self-hosting for data control, customization, or high-volume cost; you run GPUs or use a hosting provider |
| **Small / on-device models** | Small open models, browser and phone models | Offline, privacy, very low latency, simple tasks |
| **Specialized models** | Embedding models, rerankers, speech-to-text, text-to-speech, image generation | Building blocks for search, voice and media features |

Most providers offer **tiers**: a most-capable model, a balanced model, and a fast, cheap model. Choosing the tier per task is a key engineering decision (Chapter 7). Model names and versions change several times a year — keep model IDs in configuration, never scattered through code.

!!! tip "Cloud access"
    Frontier models are also available through cloud platforms (for example Claude through Amazon Bedrock, Google Cloud Vertex AI and Microsoft Foundry). Companies often choose these for billing, data-residency and compliance reasons. The concepts in this book are the same everywhere; only the client setup differs.

## A mental model for building with LLMs

```text
              ┌────────────────────── your application ──────────────────────┐
user input ──►│ build context:  instructions + relevant data + history + tools │
              │        │                                                       │
              │        ▼                                                       │
              │      LLM  ──► text / structured output / tool calls            │
              │        │                                                       │
              │ validate, execute tools, loop, post-process, log, evaluate     │
              └────────────────────────────────────────────────────────────────┘
```

The model is one component. Most of the engineering work — and most of the quality — comes from **context engineering** (what you put in the window), **tool design**, **validation**, and **evaluation**.

## What comes next

You now know what an LLM does internally. Chapter 2 shows how to use one from code: the request and response shape, multi-turn conversations, streaming, structured outputs, errors, stop reasons and cost.

!!! summary "Chapter summary"
    - An LLM predicts the next token from the context; it only knows what is in its weights or its context window.
    - Tokens drive cost, limits and latency; roughly 4 characters per token in English.
    - Transformers use attention across the whole context; organize context clearly.
    - Training stages produce knowledge, instruction-following, helpfulness and reasoning; knowledge stops at the cutoff.
    - Outputs are non-deterministic; modern models expose thinking and effort instead of temperature.
    - Use models for language, judgment and orchestration; give them facts and tools for precision.
    - Choose model tiers per task and keep model IDs in configuration.

!!! exercise "Exercises"
    1. Paste a paragraph of English, a code snippet and a paragraph in Hindi (or another non-Latin language) into a tokenizer tool and compare tokens per character.
    2. Ask a model about an event after its knowledge cutoff. Then paste a news article into the context and ask again. Note the difference.
    3. Run the same open-ended prompt five times and list how the answers differ. What would you need to make the output reliable enough for a product?

!!! quiz "Quiz"
    1. Why can an LLM produce a confident, well-written answer that is false? Explain using next-token prediction.
    2. A model has a 200,000-token context window. Roughly how many English words is that, and does a long input cost more?
    3. Why does asking a model to count the letters in "strawberry" sometimes fail, in terms of tokens?
    4. What changes when you increase reasoning effort (thinking), and what does it cost?
    5. Name two tasks LLMs are strong at and two where you should not rely on the model alone.
