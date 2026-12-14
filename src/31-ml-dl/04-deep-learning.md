# Deep Learning: Neural Networks, Training and Architectures

## The problem

Images, audio, text and other unstructured data do not fit into tidy feature columns. Neural networks learn the features themselves from raw inputs, and they power vision, speech recognition, translation and large language models. Training them involves choices about architecture, loss, optimizer, initialization, normalization, regularization and hardware, and each choice affects whether training converges, how good the model gets, and what it costs. This chapter builds the working knowledge to train, debug and reason about neural networks.

## First principle: a neural network is a composition of differentiable layers whose parameters are adjusted by gradient descent on a loss; architecture encodes assumptions about the data (locality for images, order for sequences, relevance between tokens for transformers), and training succeeds when gradients flow well and the model generalizes

## Neurons, layers and activations

A layer computes y = f(Wx + b): a linear transformation followed by a non-linear **activation function** f. Without non-linearities, any stack of layers collapses into a single linear map. With them, networks can approximate very complex functions (the universal approximation theorem).

| Activation | Formula | Use |
|---|---|---|
| ReLU | max(0, x) | Default for hidden layers in CNNs and MLPs; cheap; can "die" at 0 |
| GELU / SiLU (Swish) | smooth ReLU variants | Transformers (GELU, SwiGLU in LLaMA-family models) |
| Sigmoid | 1/(1 + e⁻ˣ) | Binary output probabilities; gates in LSTMs |
| Tanh | (eˣ − e⁻ˣ)/(eˣ + e⁻ˣ) | Older RNNs |
| Softmax | e^(zᵢ)/Σe^(zⱼ) | Multi-class output distribution (Book 30, Chapter 4) |

Output layers and losses go together:

- regression: linear output with MSE loss;
- binary classification: one logit with binary cross-entropy (`BCEWithLogitsLoss`, which is numerically stable);
- multi-class classification: logits with cross-entropy (`CrossEntropyLoss`, which applies log-softmax internally).

## A complete training loop in PyTorch

A two-layer network classifying 8×8 handwritten digits (scikit-learn's digits dataset: 1,797 images, 10 classes, 75/25 split), run for this book with PyTorch 2.13 on a laptop CPU:

```python
import torch, torch.nn as nn
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split

torch.manual_seed(0)
X, y = load_digits(return_X_y=True); X = X / 16.0                       # scale pixels to [0, 1]
Xtr, Xte, ytr, yte = train_test_split(X, y, test_size=0.25, random_state=0, stratify=y)
Xtr, Xte = torch.tensor(Xtr, dtype=torch.float32), torch.tensor(Xte, dtype=torch.float32)
ytr, yte = torch.tensor(ytr), torch.tensor(yte)

model = nn.Sequential(nn.Linear(64, 128), nn.ReLU(), nn.Dropout(0.2), nn.Linear(128, 10))
opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
loss_fn = nn.CrossEntropyLoss()

for epoch in range(1, 31):
    model.train()
    perm = torch.randperm(len(Xtr))
    for i in range(0, len(Xtr), 64):                                     # mini-batches of 64
        idx = perm[i:i + 64]
        opt.zero_grad()                                                  # clear old gradients
        loss = loss_fn(model(Xtr[idx]), ytr[idx])                         # forward pass
        loss.backward()                                                  # backpropagation
        opt.step()                                                       # parameter update
    model.eval()                                                         # disables dropout
    with torch.no_grad():
        acc = (model(Xte).argmax(1) == yte).float().mean().item()
```

Results (9,610 parameters):

| Epoch | Training loss | Test accuracy |
|---|---|---|
| 1 | 2.040 | 0.664 |
| 5 | 0.764 | 0.884 |
| 10 | 0.329 | 0.918 |
| 30 | 0.106 | 0.962 |

Every deep-learning training loop has this shape. The loop runs forward, computes the loss, calls `backward()` and steps the optimizer, with `train()` and `eval()` modes and `no_grad()` for evaluation. The real systems differ only in scale and in the data pipeline.

## Making training work

### Initialization and normalization

- **Initialization** scaled to layer width (Xavier/Glorot for tanh, He/Kaiming for ReLU) keeps activations and gradients at stable magnitudes through deep stacks. PyTorch's defaults are reasonable.
- **Batch normalization** normalizes activations across the batch. It is standard in CNNs and speeds up training.
- **Layer normalization**, and its cheaper variant RMSNorm, normalizes across features for each example. It is standard in transformers.
- **Residual connections** (y = x + F(x), from ResNet, 2015) give gradients a direct path through many layers. They made networks with 100+ layers trainable, and every transformer block uses them.

### Optimizers and learning rates

AdamW with a **warm-up** followed by cosine decay is the common default. The learning rate is the most important hyperparameter. A **learning-rate range test** increases the rate exponentially during a short run and picks a value below where the loss starts to rise. **Gradient clipping** (for example, clipping the global norm to 1.0) prevents occasional huge updates.

### Regularization

The main regularizers for neural networks:

- weight decay;
- **dropout**, which randomly zeros activations during training;
- **data augmentation**: crops, flips and colour jitter for images, noise for audio;
- **early stopping**, at the epoch with the best validation loss;
- **label smoothing**;
- more data.

### Debugging training

| Symptom | Likely causes |
|---|---|
| Loss does not decrease at all | Learning rate far too low or high; bug in labels/data pipeline; forgot `zero_grad`; wrong loss for the output |
| Loss becomes NaN | Learning rate too high; log of zero; division by zero; fp16 overflow (use bf16 or loss scaling) |
| Training loss falls, validation loss rises | Overfitting: regularize, augment, get more data, stop early |
| Both losses plateau high | Underfitting: bigger model, better features/architecture, train longer |
| Great validation, bad production | Leakage, preprocessing mismatch between training and serving, distribution shift |

A powerful sanity check is to **overfit a tiny batch** first. A correct model and pipeline should drive training loss near zero on 10 examples. If they cannot, there is a bug.

## Architectures

### Convolutional neural networks (CNNs)

Convolutions slide small learned filters, such as 3×3, over an image. The same weights are applied at every position (**weight sharing**), and the filters detect local patterns: edges in early layers, textures and parts in middle layers, objects in deep layers. Pooling or strides reduce spatial size. Weight sharing and locality are the **inductive biases** that made CNNs data-efficient for images. Milestones:

- LeNet (1998);
- AlexNet (2012), whose GPU-trained win on ImageNet started the deep-learning era;
- VGG and ResNet (2015).

CNNs remain efficient for edge and mobile vision (MobileNet, EfficientNet). **Vision transformers** now dominate when data and compute are large.

**Transfer learning** is the practical default for vision and many other tasks. Start from a model pre-trained on a large dataset, replace the output layer, and fine-tune on your data. A few hundred labelled images per class can then give strong results.

### Recurrent networks

RNNs process sequences one step at a time, carrying a hidden state forward. **LSTMs** and **GRUs** add gates that control what is remembered, which mitigates vanishing gradients. They powered translation and speech recognition in the 2010s. Their sequential nature prevents parallelism across time steps during training, and long-range dependencies remain hard. Transformers replaced them for most tasks. **State-space models** (Mamba and related designs) revive recurrence with parallelizable training for very long sequences.

### Embeddings

An **embedding layer** maps discrete IDs (words, tokens, products, users) to learned dense vectors. Similar items end up close together (Book 30, Chapter 4). Embeddings are the bridge between symbolic data and neural networks, and they are the representations used in semantic search and RAG (Book 10).

### Autoencoders and generative models

- **Autoencoders** compress inputs to a small latent vector and reconstruct them. Uses include denoising, anomaly detection and representation learning.
- **Variational autoencoders**, **GANs** and especially **diffusion models** generate new data. Diffusion models learn to reverse a gradual noising process, and power image and video generation (Stable Diffusion, DALL·E, Imagen, Sora-class video models).

## Hardware and scale

Neural network training is dominated by matrix multiplications (Book 30, Chapter 4), so it runs on accelerators:

- **GPUs** (NVIDIA with CUDA and Tensor Cores; AMD with ROCm), **TPUs** (Google), and custom chips such as AWS Trainium and Inferentia.
- **Mixed precision**: compute in bf16 or fp16 with fp32 master weights. This is about 2× faster and halves activation memory (Book 30, Chapter 6).
- **Memory** is usually the binding constraint. Training with Adam in mixed precision needs about 16 bytes per parameter for weights, gradients and optimizer states, before counting activations. An 8-billion-parameter model therefore needs about **128 GB** just for those, more than one 80 GB GPU.
- **Distributed training** splits the work:
  - **data parallelism** (DDP): replicate the model and split batches;
  - **sharded data parallelism** (FSDP, ZeRO): shard parameters, gradients and optimizer states across GPUs;
  - **tensor and pipeline parallelism**: split layers or matrices across GPUs, needed for the largest models.

  Interconnect bandwidth (NVLink, InfiniBand) determines how efficient these are.
- **Input pipelines**: GPUs often wait for data. Use `DataLoader` with multiple workers, pinned memory, pre-processed and sharded datasets in fast formats (WebDataset, Parquet, Mosaic Streaming), and profile GPU utilization with `nvidia-smi` or the PyTorch profiler.
- `torch.compile` fuses operations into optimized kernels (Book 25's compiler ideas applied to ML), often giving 1.3–2× speed-ups.

!!! summary "Chapter summary"
    - Networks compose linear layers and non-linear activations (ReLU, GELU/SwiGLU, sigmoid, softmax), paired with matching losses (MSE, BCE-with-logits, cross-entropy).
    - The PyTorch loop — forward, loss, `backward()`, optimizer step, train/eval modes, `no_grad` — took a 9,610-parameter MLP to 96.2% test accuracy on digits in 30 epochs.
    - Training stability comes from good initialization, batch/layer/RMS normalization, residual connections, AdamW with warm-up and decay, and gradient clipping; regularize with weight decay, dropout, augmentation and early stopping; debug by overfitting a tiny batch.
    - CNNs exploit locality and weight sharing; transfer learning is the default; RNNs/LSTMs gave way to transformers, with state-space models for long sequences; embeddings map IDs to vectors; diffusion models generate images and video.
    - Accelerators, mixed precision, memory budgets (~16 bytes/parameter with Adam), data/sharded/tensor/pipeline parallelism, fast input pipelines and `torch.compile` determine training cost and speed.

!!! exercise "Exercises"
    1. Reproduce the digits MLP, then add a second hidden layer and batch normalization; compare test accuracy and training curves.
    2. Deliberately break training three ways (no `zero_grad`, learning rate 10, labels shuffled) and record the symptoms.
    3. Fine-tune a pre-trained ResNet or ViT from torchvision on a small image dataset of your choice using transfer learning.
    4. Run a learning-rate range test and train with a warm-up plus cosine schedule; compare with a constant learning rate.
    5. Profile a training loop with the PyTorch profiler, find whether it is data-loading or compute bound, and fix the bottleneck.
