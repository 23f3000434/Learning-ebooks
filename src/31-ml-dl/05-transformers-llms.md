# Transformers and Large Language Models: Architecture, Training and Inference

## The problem

Large language models are now a standard component of software (Books 10 and 11), and engineers make daily decisions about them. Which model? How long a context? Fine-tune or prompt? How much GPU memory for self-hosting? Why does latency grow with prompt length? Why do models hallucinate? Answering these well requires understanding what happens inside: tokenization, attention, pre-training, alignment, and the mechanics of inference.

## First principle: a language model is a transformer trained to predict the next token from all previous tokens; attention lets each position gather information from every earlier position, scale makes the predictions remarkably capable, and inference cost is governed by memory — weights plus the key–value cache — more than by arithmetic

## Tokenization

Models operate on **tokens**: sub-word units from a fixed vocabulary of typically 32,000 to 260,000 entries, learned with byte-pair encoding (BPE) or similar algorithms. Common words are single tokens, and rare words split into pieces.

```text
"Unbelievably fast checkout"   → ["Un", "bel", "iev", "ably", " fast", " checkout"]   (illustrative split)
```

Consequences:

- **Costs and limits are in tokens.** English averages roughly 0.75 words per token. Many other languages, including Hindi and other Indic scripts, have historically needed **several times more tokens** for the same text with English-centric tokenizers. Newer tokenizers with larger multilingual vocabularies have reduced the gap. Check by counting tokens with the provider's tokenizer or token-counting API.
- **Character-level tasks are hard**, such as counting letters or reversing strings, because the model never sees individual characters.
- Numbers tokenize inconsistently, which contributes to arithmetic errors. Tools such as a code interpreter or calculator fix this in applications (Book 11).

## The transformer

The transformer ("Attention Is All You Need", Vaswani et al., 2017) processes all positions in parallel. A decoder-only language model, the GPT-style architecture used by most LLMs today, stacks N identical blocks:

```text
tokens → embedding (+ position information) →
  [ block × N:
      x = x + Attention(Norm(x))        ← mixes information across positions
      x = x + MLP(Norm(x))              ← transforms each position independently
  ] → final Norm → linear projection to vocabulary → softmax → next-token probabilities
```

### Self-attention

For each position, the model computes three vectors from its representation: a **query** (what this position is looking for), a **key** (what it contains) and a **value** (what it passes on):

```text
Attention(Q, K, V) = softmax(Q Kᵀ / √d + mask) V
```

- Q Kᵀ gives a score for every pair of positions. Each score is a dot product measuring relevance (Book 30, Chapter 4).
- Dividing by √d keeps the scores in a range where softmax gradients are healthy.
- The **causal mask** sets scores for future positions to −∞, so each token attends only to itself and earlier tokens. That is what makes next-token prediction training valid.
- Softmax turns the scores into weights, and the output is the weighted sum of the value vectors.

**Multi-head attention** runs several attention operations in parallel, with different learned projections, so different heads can track different relationships (syntax, coreference, position). **Grouped-query attention** (GQA), used in LLaMA 2/3 and Mistral, shares key/value heads across several query heads to shrink the KV cache.

Attention cost grows with the **square of the sequence length** (n² scores per head per layer). Long-context models depend on memory-efficient kernels (**FlashAttention** computes attention in tiles inside fast on-chip memory, without materializing the n×n matrix), sparse or sliding-window attention, and position encodings that extrapolate, such as **RoPE**, rotary position embeddings, with scaling.

### Parameters

GPT-2 small has a 768-dimensional model, 12 layers, a 50,257-token vocabulary and a 1,024-token context. Counting the embeddings plus about 12·d² parameters per block gives **≈ 124 million parameters**, matching its published size. Most parameters in large models sit in the MLP and attention projection matrices. Modern LLMs range from about 1 billion to several hundred billion parameters. **Mixture-of-experts** (MoE) models route each token through a few of many expert MLPs, so a model can have, for example, 400B total parameters while using about 17B per token. That gives large capacity at lower compute per token, with high memory requirements.

## Pre-training

Pre-training minimizes **cross-entropy on next-token prediction** (Book 30, Chapter 6) over trillions of tokens of web text, books, code, scientific papers and curated or synthetic data. The training compute is approximately:

```text
C ≈ 6 · N · D       N = parameters, D = training tokens
8B parameters × 15T tokens:  6 × 8×10⁹ × 15×10¹² = 7.2 × 10²³ FLOPs
≈ 20,800 GPU-days at an effective 400 TFLOP/s per GPU  (e.g. ~1,000 GPUs for ~3 weeks)
```

**Scaling laws** (Kaplan et al., 2020; Hoffmann et al., 2022 — "Chinchilla") show that loss falls predictably as a power law in parameters, data and compute. Chinchilla found that compute-optimal training uses about **20 tokens per parameter**, which is 160B tokens for an 8B model. Modern small models are trained far beyond that (15T tokens for 8B, about 1,900 per parameter), because a smaller model that is cheaper to **serve** is worth extra training compute.

Data quality matters as much as quantity. Pre-training pipelines deduplicate, filter by quality classifiers, remove personal data and toxic content, balance domains, and increasingly add synthetic data generated by stronger models. Capabilities such as following few-shot examples, multi-step reasoning and coding improve smoothly with scale and data, sometimes appearing abruptly on specific benchmarks.

## Post-training: from predictor to assistant

A pre-trained model continues text. It does not follow instructions or behave safely. Post-training changes that:

1. **Supervised fine-tuning (SFT)** on curated examples of instructions and good responses, including multi-turn conversations and tool use.
2. **Preference optimization**:
   - **RLHF** trains a reward model on human comparisons between responses and then optimizes the policy against it with reinforcement learning (PPO).
   - **DPO** (direct preference optimization) optimizes directly on preference pairs without a separate reward model.
   - **Constitutional AI / RLAIF** (Anthropic) uses AI feedback guided by written principles to scale preference data.
3. **Reinforcement learning on verifiable tasks**: rewarding correct answers to math problems, passing unit tests or successful tool use. This trains extended **reasoning** (models that think step by step before answering, using more compute at inference time) and agentic behaviour.
4. **Safety training and evaluation**: refusing harmful requests, resisting prompt injection (Book 09), being honest about uncertainty.

### Why models hallucinate

The training objective rewards **plausible continuations**, not verified truth. When the model lacks knowledge, a fluent guess often scores better during training than abstaining, unless post-training explicitly rewards calibrated uncertainty. Knowledge is also frozen at the training cutoff. Engineering mitigations (Book 10):

- grounding answers in retrieved documents with citations (RAG);
- tools for facts and computation;
- structured outputs validated against schemas;
- evaluation on your own tasks;
- designing user experiences that make verification easy.

## Adapting models: prompt, retrieve or fine-tune

| Approach | When | Cost |
|---|---|---|
| **Prompting** (instructions, examples, structured output) | First choice; most tasks | Lowest; iterate in minutes |
| **RAG** | Model needs your private or current knowledge | Retrieval infrastructure (Book 10) |
| **Fine-tuning** (full or parameter-efficient) | Consistent format/style/behaviour at scale; narrow tasks where a smaller fine-tuned model can replace a large one; domain language | Training data (hundreds to thousands of quality examples), training and evaluation pipeline |
| **Distillation** | Use a large model's outputs to train a smaller, cheaper one for a specific task | Data generation + training |

Fine-tuning teaches **behaviour and format** much better than it teaches **facts**. Use retrieval for knowledge.

**Parameter-efficient fine-tuning**: **LoRA** freezes the base weights and learns low-rank updates ΔW = BA for selected matrices (Book 30, Chapter 4). The trainable parameters fall to well under 1% of the model, so adapters are megabytes in size, and many adapters can be served on one base model. **QLoRA** quantizes the frozen base model to 4 bits, which allows fine-tuning a 70B model on a single 80 GB GPU. Hugging Face PEFT, Unsloth and Axolotl are common tools, and hosted APIs offer managed fine-tuning for some models.

## Inference

Generation has two phases:

1. **Prefill** processes the whole prompt in parallel. It is compute-bound, and it determines **time to first token** (TTFT).
2. **Decode** generates one token at a time. Each new token attends to all previous ones. Decode is **memory-bandwidth-bound**, because every step reads all the weights and the cache to produce a single token. It determines the **time per output token** and the throughput.

### The KV cache

To avoid recomputing attention keys and values for earlier tokens at every step, the model caches them. Size per token:

```text
KV bytes per token = 2 (K and V) × layers × KV heads × head dimension × bytes per value

Llama-3-8B (32 layers, 8 KV heads via GQA, head dim 128, 16-bit):
  2 × 32 × 8 × 128 × 2 bytes = 131,072 bytes = 128 KB per token
  8,192-token context:   1.0 GB per sequence
  131,072-token context: 16 GB per sequence
```

Model weights also need memory: 8B parameters in bf16 take 16 GB, and 70B parameters take 140 GB in bf16 or 35 GB at 4-bit. The KV cache and the weights together decide:

- how many concurrent requests fit on a GPU;
- why long contexts cost more;
- why **prompt caching** helps. Providers reuse the KV cache of a repeated prompt prefix, such as a long system prompt or a document, so repeated prefixes are cheaper and faster (Book 10).

### Serving optimizations

| Technique | Effect |
|---|---|
| **Continuous batching** | Add and remove sequences from the running batch every step, keeping GPUs busy (vLLM, TGI, TensorRT-LLM, SGLang) |
| **PagedAttention** | Store KV cache in fixed-size blocks like virtual memory pages, eliminating fragmentation (vLLM) |
| **Quantization** | 8-bit or 4-bit weights (GPTQ, AWQ, FP8, GGUF for llama.cpp) cut memory and bandwidth 2–4× with small quality loss |
| **Speculative decoding** | A small draft model proposes several tokens; the large model verifies them in one pass; output is identical, 2–3× faster |
| **Prefix caching** | Reuse KV for shared prefixes across requests |
| **Tensor parallelism** | Split large models across GPUs within a node |

Practical latency rules:

- Output tokens are far more expensive in time than input tokens, so ask for concise outputs where possible.
- **Stream** tokens to users (Book 10).
- Smaller models are dramatically faster.
- Long prompts raise TTFT and cost unless their prefixes are cached.

### Sampling

Next-token probabilities are turned into text by a **decoding** method:

- **greedy** decoding always takes the most likely token;
- **temperature** scaling controls randomness: lower values are more deterministic, higher values more varied;
- **top-p** (nucleus) and **top-k** sampling restrict choices to the likely candidates;
- **constrained decoding** forces outputs to match a grammar or JSON schema, which is how providers implement structured outputs.

Some current models and APIs fix or remove sampling parameters and control behaviour through other settings, such as reasoning effort. Check the provider's documentation (Book 10).

## Multimodal and beyond

Modern foundation models process images, audio and video along with text. Images are split into patches and encoded by a vision transformer into tokens in the same sequence as the text. They can read documents and screenshots, describe images, operate computer interfaces, and generate speech. Embedding models (Book 10) are transformers trained with contrastive objectives so that similar meanings land close together.

!!! summary "Chapter summary"
    - Models operate on BPE tokens: costs, limits and some failure modes (characters, numbers, multilingual inflation) follow from tokenization.
    - Decoder-only transformers stack attention + MLP blocks with residuals and normalization; causal self-attention softmax(QKᵀ/√d)V costs O(n²), mitigated by FlashAttention, GQA and RoPE scaling; MoE decouples total and active parameters.
    - Pre-training minimizes next-token cross-entropy with C ≈ 6ND compute (8B × 15T tokens ≈ 7.2 × 10²³ FLOPs); scaling laws and data quality drive capability; Chinchilla's ~20 tokens/parameter is now exceeded to make cheaper-to-serve models.
    - Post-training (SFT, RLHF/DPO/RLAIF, RL on verifiable tasks, safety training) produces assistants and reasoning models; hallucination follows from the objective and is mitigated by grounding, tools and evaluation.
    - Prompt first, retrieve for knowledge, fine-tune (LoRA/QLoRA) for behaviour, distil for cost.
    - Inference: compute-bound prefill (TTFT) and bandwidth-bound decode; the KV cache (128 KB/token for Llama-3-8B; 16 GB at 128k tokens) plus weights (16 GB for 8B bf16) set capacity; continuous batching, PagedAttention, quantization, speculative decoding and prefix caching make serving efficient; decoding strategies and constraints shape outputs.

!!! exercise "Exercises"
    1. Count tokens for the same paragraph in English, Hindi and another language with two different tokenizers and compare costs.
    2. Implement single-head causal self-attention in NumPy for a 6-token input and verify it against `torch.nn.functional.scaled_dot_product_attention`.
    3. Compute weights and KV-cache memory for serving a model of your choice at 32 concurrent requests with 16k-token contexts, and choose a GPU configuration.
    4. Serve a small open model with vLLM; measure TTFT and tokens per second at concurrency 1, 8 and 32.
    5. Fine-tune a small model with LoRA on a few hundred examples of a structured-extraction task and compare it with prompting a larger model on the same test set.
