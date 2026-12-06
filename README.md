# Qwen4 on one DGX Spark

[KV-pressure results: which requests finished when the cache filled?](reports/paged-capacity.md)

[Time per output token (TPOT): scaling and drafting comparisons](reports/tpot.md)

**[Browse every benchmark chart](reports/gallery.md)** — start with the matched-context tests, then explore drafting, queueing, long documents, and the original repeated-prompt runs.

A person reading a chat notices when the text stops. A person submitting a long document notices how long it takes to start. On the same NVIDIA GB10, with the same model, a serving setting that helped one made the other wait longer. That trade-off was clearer than any overall throughput ranking.

We tested Qwen4-35B-A3B with LocalAI, stock llama.cpp and Ollama. The three used the same 38 GB APEX-I-Balanced GGUF. Results below come from warm requests on an isolated Spark. We also measured [Strata’s native engine](reports/strata.md) separately: its Balanced weights and token-ID interface differ from the GGUF/HTTP runs. In the earlier 2,048-context repeated-prompt run it reached 54.7 output tok/s with one request and 221.1 across 32 simultaneous requests.

[Fresh HTTP drafting results: LocalAI and stock llama.cpp](reports/results.md) · [Time to first text, drafting off versus on](charts/drafting-fresh-ttft.svg)

## Reports by engine

[LocalAI](reports/localai.md) · [Stock llama.cpp](reports/llama-cpp.md) · [Ollama](reports/ollama.md) · [Strata native](reports/strata.md)

## Short-request results across all four engines

**One admission rule: a configured limit of 131,072 tokens per individual request.** These are short requests, not full-context prompts. Each measured request evaluates 128 fresh input tokens and generates 128 output tokens, with drafting off. Values are median aggregate output tokens per wall second over three warm bursts. A missing measurement is never replaced with a result from a smaller context.

| Active requests | LocalAI | Ollama | Stock llama.cpp | Strata native |
|---:|---:|---:|---|---|
| 1 | 55.9 | 53.7 | 54.1 | 50.6 |
| 4 | 124.2 | 131.7 | 130.0 | 100.5 |
| 8 | 176.8 | 125.5 | 174.2 | 100.1 |
| 16 | 220.7 | 220.9 | 214.9 | 117.1 |
| 32 | 250.6 | Capacity guard | 258.4 | Capacity guard |

![Fresh short-request throughput at the same individual context limit](charts/scaling-matched.svg)

LocalAI shares a 131,072-token pool; Ollama reserves that capacity per slot. The request limit matches, not the memory reservation. Ollama’s 32-slot allocation failed preflight and was not timed. These runs took place in separate jobs.

The [scaling report](reports/scaling.md) keeps the historical repeated-prompt runs separate. The [Strata report](reports/strata.md) verifies the native per-sequence admission limit and zero prompt reuse for P1–P16. P32 was not launched after memory preflight. The Strata column uses different weights and native token IDs; its earlier 2,048-context results are not used here.

## Which result matters for my workload?

| If you are… | What we measured |
|---|---|
| Reading one streaming answer | LocalAI native MTP raised decode from **62.4 to 72.3 tok/s**, and its text matched draft-off on the tested prompt. Stock rose from **58.8 to 64.5**, but its text changed. [Drafting and output checks](reports/drafting.md) |
| Serving many short chats | With fresh prompts and a 131,072-token request limit, Ollama finished faster at four users, LocalAI at eight, and both reached **about 221 output tok/s at sixteen**. [Scaling and context capacity](reports/scaling.md) |
| Already in a chat when a long document arrives | On LocalAI, switching the prefill budget from Off to Auto cut the worst chat pause from **1,000 ms to 225 ms**. The document waited **8.59 seconds longer** for its first text. [Mixed workloads](reports/workloads.md) |
| Sending 64 requests to eight slots | Both engines served every request. Stock drained the queue in **50.60 s** versus **53.60 s** for LocalAI. Neither number is how long the typical caller waited. [Queueing and tail latency](reports/workloads.md) |
| Reading a 65,536-token document | Isolated prefill was nearly tied: **2,268 input tok/s** for LocalAI and **2,280** for stock. [Long-context results](reports/workloads.md) |

![Single-user decode with native drafting off and on](charts/drafting-solo.svg)

## What changed when we checked the setup?

Our first short-request sweep reused prompts. A client flag suggested caching was off, but backend counters showed that **both** servers reused work. At 32 users, Ollama evaluated just four tokens of a 128-token prompt in 65 of 96 requests; LocalAI did so in 63. We repeated the tests with fresh prompts and checked actual input and output counts. We kept the original results as a separate workload, not as the headline ranking.

We also found two meanings of “131K context.” LocalAI let one request use up to 131,072 positions in a **shared** pool. On the tested Ollama endpoint, matching that single-request limit meant reserving 131,072 positions **for each slot**. Sixteen slots used 50 GiB of CUDA KV. At 32, the estimated 100 GiB for KV alone left too little room for the rest of the model and the safety reserve. We stopped before allocation. That's a capacity result, not a zero-throughput result. Nor did LocalAI demonstrate 32 simultaneous full-length 131K requests.

## How close is this to vLLM FP8?

The [published Spark vLLM recipe](https://github.com/sfxnz/Qwen4-35B-A3B-FP8-vLLM-DGX-Spark) reports **66.63 tok/s** for single-stream greedy prose with native MTP and **6,095 input tok/s** for cold 64K prefill without speculation. Our LocalAI measurements were **72.31** and **2,268**, respectively. The more promising place to investigate the difference is long-prompt processing. These are different weights, kernels, prompts and timing harnesses: the vLLM figures are the authors’ measurements, not another arm of our study.

## How to read the numbers

**Wall throughput** divides the total output tokens by elapsed burst time, including prompt processing and queueing. **Decode rate** describes a stream after it starts. **Time to first text** starts when the client sends the request. This is why the same LocalAI MTP run can yield **72.3 tok/s decode** and **67.8 tok/s end to end**. An interval between streamed text chunks is not an interval between individual tokens.

Unless noted, we report medians of three warm bursts, not estimates of a universal speed or confidence intervals. Some engines ran in separate jobs. See the [scenario data](data/), [charts](charts/) and [build and measurement notes](reports/method.md). No one engine ran every workload; blank results are not zeros.
