# Qwen4 on one DGX Spark

At 16 simultaneous short requests, LocalAI, stock llama.cpp and Ollama delivered **215–221 output tokens/s** on one NVIDIA GB10. That near-tie disappeared when the KV cache filled: on the 32-arrival overload trace, only LocalAI with paging and preemption enabled delivered every requested output token. It took longer to drain the queue because it finished the work.

**[Browse every chart](reports/gallery.md)** · [Methods and builds](reports/method.md) · [Per-run data](data/)

**Engine reports:** [LocalAI](reports/localai.md) · [Stock llama.cpp](reports/llama-cpp.md) · [Ollama](reports/ollama.md) · [Strata native](reports/strata.md)

## About the quantization

The benchmarked model is the `Qwen4-35B-A3B` **APEX-I-Balanced** GGUF. Many people are now looking at NVFP4-quantized models. Our APEX model is not an NVFP4 or q4-style quant; it targets a different point on the quantization tradeoff. We trade some speed for quality, so these benchmarks measure a quality-oriented quant. Throughput numbers here are not directly comparable to NVFP4/q4 baselines you may have seen elsewhere. See the [method notes](reports/method.md) for the exact file and digest.

The first three engines used the same APEX-I-Balanced GGUF over HTTP. Strata used native Balanced weights, a separate lookup table and token IDs. Even with matched prompt lengths, its timing boundary differs from HTTP.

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

### What one user sees at 16 concurrent requests

**Drafting OFF · 131,072-token request limit · 128 fresh input → 128 output tokens.** Per-user speed below is 1,000 divided by median TPOT. Total throughput includes prefill and queueing; it is not the speed of one stream.

| Engine | Output observed at | TPOT (ms/output token) | Per-user decode (output tok/s) | Entire server (output tok/s) |
|---|---|---:|---:|---:|
| LocalAI | HTTP text | 60.73 | 16.5 | 220.7 |
| Stock llama.cpp | HTTP text | 64.46 | 15.5 | 214.9 |
| Ollama | HTTP text | 60.84 | 16.4 | 220.9 |
| Strata | Native token IDs | 127.12 | 7.9 | 117.1 |

[Per-request timing data](data/tpot-requests.csv) · [Scaling results](reports/scaling.md) · [Strata measurements](reports/strata.md)

## When the KV cache fills: speed and completion

Each number below is **aggregate output tokens per wall second**, including prompt processing. Drain time runs from burst release to the last response. Values are medians of three bursts. We report speed only when *every* request reached its requested length; **incomplete** means a timing exists, but it describes less work. These are deliberately constrained aggregate KV pools, not the 131K-per-request short sweep above.

| Workload | Stock llama.cpp | LocalAI paging off | LocalAI paging + preemption | Drain time, paging on |
|---|---:|---:|---:|---:|
| 4K prompts fit, 1 request | 37.7 | 38.2 | 38.6 | 6.63 s |
| 4K prompts fit, 16 requests | 82.7 | 81.9 | 79.6 | 51.49 s |
| 4K prompts fit, 32 requests | 88.3 | 87.3 | 85.8 | 95.52 s |
| Same 32 requests, constrained pool | Incomplete | Incomplete | **80.8** | 101.41 s |
| 32 arrivals, 16 slots, 1,024 output tokens each | Incomplete | Incomplete | **139.1** | 235.66 s |
| Recovery: 16 requests, 768 output tokens each | Incomplete | Incomplete | **166.6** | 73.78 s |

Across the three constrained 4K bursts, stock reached the cap on **0/96** requests, LocalAI paging-off on **6/96**, and paging plus preemption on **96/96**. In the 1,024-output overload case the counts were **0/96, 0/96, 96/96**; in recovery, **0/48, 12/48, 48/48**. All 18 post-drain probes succeeded. No preemptions occurred in the constrained 4K case, so preemption alone does not explain that result. [Capacity report](reports/paged-capacity.md) · [Completion counts](data/paged-counts.csv) · [Reference matrix coverage](data/paged-coverage.csv)

![Requests reaching their requested length under KV pressure](charts/paged-capacity.svg)

**Fixed-slot counterparts:** [Ollama](reports/ollama-capacity.md) delivered the full input and requested output on 0/96 pressure, 0/96 overload and 0/48 recovery requests. Pressure and recovery requests were rejected before evaluation; overload requests were admitted but stopped short. Actual rounded KV allocations differ from the shared pool above. [Native Strata](reports/strata-capacity.md) also completed none at the requested cap. Under overload it rejected 48 requests targeting occupied slots; the other 48 generated 250–251 IDs. All six post-drain probes succeeded on each engine.

| Full input and requested output, three repetitions | 4K pressure | Overload | Recovery |
|---|---:|---:|---:|
| LocalAI, paging + preemption enabled | 96/96 | 96/96 | 48/48 |
| Stock llama.cpp | 0/96 | 0/96 | 0/48 |
| Ollama, fixed slots | 0/96 | 0/96 | 0/48 |
| Strata, native explicit slots | 0/96 | 0/96 | 0/48 |

These counts measure completion, not speed. The engines allocate context differently; zero completions does not mean zero output.

## Drafting: faster answers or a longer wait?

One active user, fresh 128-token inputs, 128 generated tokens, 131K configured request limit. Compare **off → MTP on within each row**. Time to first output is HTTP first text except for Strata, where it is the first native token ID.

| Engine | End-to-end output tok/s | First output (ms) | Exact matches, on vs off |
|---|---:|---:|---:|
| LocalAI | 55.7 → 54.1 | 238 → 260 | 0/3 |
| Stock llama.cpp | 54.0 → 53.1 | 177 → 195 | 0/3 |
| Ollama | 55.0 → 50.3 | 194 → 213 | 0/3 |
| Strata native | 50.4 → 64.5 | 122 → 121 | 3/3 |

On an earlier repeated prompt, LocalAI improved solo **decode** from 62.4 to 72.3 tok/s with matching text. That gain did not repeat on these fresh prompts. LocalAI paused drafting under concurrent decode; stock kept drafting and lost aggregate throughput. An exact-text mismatch is a reproducibility observation, not a judgment of answer quality. [Fresh paired results and limits](reports/results.md) · [Earlier drafting trace](reports/drafting.md)

## What the individual caller sees

At 16 active users in the fresh draft-off HTTP sweep, median **time per output token** was 60.73 ms for LocalAI, 60.84 ms for Ollama and 64.46 ms for stock. TPOT starts after first text; it does not include queueing or tell you the longest pause. [TTFT chart](charts/ttft-matched-http.svg) · [TPOT report](reports/tpot.md)

| Scenario | Observed behavior |
|---|---|
| 64 arrivals, eight slots | LocalAI and stock served every request. Stock drained in **50.60 s** versus LocalAI’s **53.60 s**; p95 first text was **45.33 vs 48.00 s**. Ollama served all 192 requests across three bursts, but only 190 reached cap. Strata explicitly admitted eight and rejected 56 each time; it did not queue the excess. |
| Eight chats plus a 32K document | Changing only LocalAI’s prefill budget from Off to Auto cut the worst chat pause from **1,000 to 225 ms**; the document waited **8.59 s longer** for first text. On Strata, chat TPOT rose from **68.8 to 144.5 ms** versus chats alone. These are different metrics. Ollama’s mixed chats reached cap only **8/24** times; its timing is not an equal-output comparison. |
| Isolated 65,536-token prompt | LocalAI and stock processed **2,268 vs 2,280 input tok/s**; first text arrived after **29.03 vs 28.82 s**. This measures actual long inputs, not merely configured capacity. |

[LocalAI/stock workload report](reports/workloads.md) · [Ollama workload outcomes](reports/ollama-workloads.md) · [Strata admission and mixed loads](reports/strata-workloads.md)

## What changed when we checked the setup?

Our first short-request sweep reused prompts. A client flag suggested caching was off, but backend counters showed that **both** servers reused work. At 32 users, Ollama evaluated just four tokens of a 128-token prompt in 65 of 96 requests; LocalAI did so in 63. We repeated the tests with fresh prompts and checked actual input and output counts. We kept the original results as a separate workload, not as the headline ranking.

We also found two meanings of “131K context.” LocalAI let one request use up to 131,072 positions in a **shared** pool. On the tested Ollama endpoint, matching that single-request limit meant reserving 131,072 positions **for each slot**. Sixteen slots used 50 GiB of CUDA KV. At 32, the estimated 100 GiB for KV alone left too little room for the rest of the model and the safety reserve. We stopped before allocation. That's a capacity result, not a zero-throughput result. Nor did LocalAI demonstrate 32 simultaneous full-length 131K requests.

## How close is this to vLLM FP8?

The [published Spark vLLM recipe](https://github.com/sfxnz/Qwen4-35B-A3B-FP8-vLLM-DGX-Spark) reports **66.63 tok/s** for single-stream greedy prose with native MTP and **6,095 input tok/s** for cold 64K prefill without speculation. Our LocalAI measurements were **72.31** and **2,268**, respectively. The more promising place to investigate the difference is long-prompt processing. These are different weights, kernels, prompts and timing harnesses: the vLLM figures are the authors’ measurements, not another arm of our study.

## How to read the numbers

**Wall throughput** divides the total output tokens by elapsed burst time, including prompt processing and queueing. **Decode rate** describes a stream after it starts. **Time to first text** starts when the client sends the request. This is why the same LocalAI MTP run can yield **72.3 tok/s decode** and **67.8 tok/s end to end**. An interval between streamed text chunks is not an interval between individual tokens.

Unless noted, we report medians of three warm bursts, not estimates of a universal speed or confidence intervals. Some engines ran in separate jobs. See the [scenario data](data/), [charts](charts/) and [build and measurement notes](reports/method.md). No one engine ran every workload; blank results are not zeros.
