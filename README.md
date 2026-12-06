# Qwen4 on one DGX Spark

A person reading a chat notices when the text stops. A person submitting a long document notices how long it takes to start. On the same NVIDIA GB10, with the same model, a serving setting that helped one made the other wait longer. That trade-off was clearer than any overall throughput ranking.

We tested Qwen4-35B-A3B with LocalAI, stock llama.cpp and Ollama. The three used the same 38 GB APEX-I-Balanced GGUF. Results below come from warm requests on an isolated Spark. We also measured [Strata’s native engine](reports/strata.md) separately: its Balanced weights, 2,048-token context and token-ID interface differ from the GGUF/HTTP runs. It reached 54.7 output tok/s with one request and 221.1 across 32 simultaneous requests.

## Reports by engine

[LocalAI](reports/localai.md) · [Stock llama.cpp](reports/llama-cpp.md) · [Ollama](reports/ollama.md) · [Strata native](reports/strata.md)

## Short-request results across all four engines

Aggregate output tokens per wall second, including prefill. The first three columns use the original repeated-prompt HTTP runs, **not** the fresh-prompt context comparison. Strata used native token IDs, different weights, a 2,048-token context and session reuse. Read its column as a separate experiment, not a fourth HTTP server.

| Active requests | LocalAI · HTTP | Stock llama.cpp · HTTP | Ollama · HTTP | Strata · native |
|---:|---:|---:|---:|---:|
| 1 | 58.7 | 54.3 | 47.3 | 54.7 |
| 4 | 125.0 | 125.4 | 134.1 | 108.1 |
| 8 | 167.4 | 159.7 | 185.0 | 100.6 |
| 16 | 204.2 | 198.8 | 222.5 | 120.9 |
| 32 | 230.3 | 229.4 | 265.3 | 221.1 |

![Repeated short prompts: three HTTP serving stacks and a separate native Strata run](charts/scaling-four-engines.svg)

For the fresh-prompt comparison, see [matched capacity and cache controls](reports/scaling.md). Stock and Strata did not run that protocol.

## Which result matters for my workload?

| If you are… | What we measured |
|---|---|
| Reading one streaming answer | LocalAI native MTP raised decode from **62.4 to 72.3 tok/s**, and its text matched draft-off on the tested prompt. Stock rose from **58.8 to 64.5**, but its text changed. [Drafting and output checks](reports/drafting.md) |
| Serving many short chats | With fresh prompts and a 131,072-token request limit, Ollama finished faster at four users, LocalAI at eight, and both reached **about 221 output tok/s at sixteen**. [Scaling and context capacity](reports/scaling.md) |
| Already in a chat when a long document arrives | On LocalAI, switching the prefill budget from Off to Auto cut the worst chat pause from **1,000 ms to 225 ms**. The document waited **8.59 seconds longer** for its first text. [Mixed workloads](reports/workloads.md) |
| Sending 64 requests to eight slots | Both engines served every request. Stock drained the queue in **50.60 s** versus **53.60 s** for LocalAI. Neither number is how long the typical caller waited. [Queueing and tail latency](reports/workloads.md) |
| Reading a 65,536-token document | Isolated prefill was nearly tied: **2,268 input tok/s** for LocalAI and **2,280** for stock. [Long-context results](reports/workloads.md) |

![Fresh short-request throughput at the same individual context limit](charts/scaling-matched.svg)

![Single-user decode with native drafting off and on](charts/drafting-solo.svg)

## What changed when we checked the setup?

Our first short-request sweep reused prompts. A client flag suggested caching was off, but backend counters showed that **both** servers reused work. At 32 users, Ollama evaluated just four tokens of a 128-token prompt in 65 of 96 requests; LocalAI did so in 63. We repeated the tests with fresh prompts and checked actual input and output counts. We kept the original results as a separate workload, not as the headline ranking.

We also found two meanings of “131K context.” LocalAI let one request use up to 131,072 positions in a **shared** pool. On the tested Ollama endpoint, matching that single-request limit meant reserving 131,072 positions **for each slot**. Sixteen slots used 50 GiB of CUDA KV. At 32, the estimated 100 GiB for KV alone left too little room for the rest of the model and the safety reserve. We stopped before allocation. That's a capacity result, not a zero-throughput result. Nor did LocalAI demonstrate 32 simultaneous full-length 131K requests.

## How close is this to vLLM FP8?

The [published Spark vLLM recipe](https://github.com/sfxnz/Qwen4-35B-A3B-FP8-vLLM-DGX-Spark) reports **66.63 tok/s** for single-stream greedy prose with native MTP and **6,095 input tok/s** for cold 64K prefill without speculation. Our LocalAI measurements were **72.31** and **2,268**, respectively. The more promising place to investigate the difference is long-prompt processing. These are different weights, kernels, prompts and timing harnesses: the vLLM figures are the authors’ measurements, not another arm of our study.

## How to read the numbers

**Wall throughput** divides the total output tokens by elapsed burst time, including prompt processing and queueing. **Decode rate** describes a stream after it starts. **Time to first text** starts when the client sends the request. This is why the same LocalAI MTP run can yield **72.3 tok/s decode** and **67.8 tok/s end to end**. An interval between streamed text chunks is not an interval between individual tokens.

Unless noted, we report medians of three warm bursts, not estimates of a universal speed or confidence intervals. Some engines ran in separate jobs. See the [scenario data](data/), [charts](charts/) and [build and measurement notes](reports/method.md). No one engine ran every workload; blank results are not zeros.
