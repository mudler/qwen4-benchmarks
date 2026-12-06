# Qwen4 on one DGX Spark: queueing, prefill and chat pauses

A 32,768-token document changed what the other users saw. With LocalAI’s adaptive prefill budget, the longest pause across eight ongoing chats was 225 ms; with the budget off it was 1,000 ms. The trade was an extra 8.59 seconds before the document request returned its first text. The same hardware and model produced both results.

## What the clocks measure

**Time to first text (TTFT)** starts when the client sends the request and ends at the first nonempty text delta. It includes queueing and prompt processing. **Worst chat gap** measures something different: for each chat already streaming, take the time between consecutive nonempty text deltas, then take the largest gap across all eight chats. A streamed chunk need not be one token. Neither metric is server decode throughput.

All tables show the median of three fresh repetitions per condition, excluding warm-up. The isolated endpoints ran on one NVIDIA GB10 with the same Qwen4-35B-A3B APEX-I-Balanced GGUF (SHA-256 `2442fe554c3f0a09dcdb39c84f1d8013623206ed5cd9c617480706be59650792`). Both arms used raw streaming completions, temperature 0, seed 1, no speculative decoding, a 131,072-token context, unified KV and batch/microbatch settings of 2,048. Generated-token counts come from backend task timings, not stream-event counts. Three reps describe these runs, not a population-wide latency guarantee.

## Overload: 64 requests into eight slots

All 64 requests were offered together, not throttled to eight by the client. Actual dispatch spanned 19–29 ms. Each request had 128 prompt tokens and generated 128 tokens. Across three reps, each engine completed 192/192 requests without a rejection, timeout, partial completion or retry.

| Engine | TTFT p50 | TTFT p95 | Last TTFT | Burst drain | Wall output tok/s | Recovery probe |
|---|---:|---:|---:|---:|---:|---:|
| LocalAI | 24.71 s | 48.00 s | 48.13 s | 53.60 s | 152.8 | 0.61 s |
| Stock llama.cpp | 23.41 s | 45.33 s | 45.34 s | 50.60 s | 161.9 | 0.53 s |

Backend admissions came in roughly eight groups. In the first rep, request 57 in admission order started 47.1 s after the first on LocalAI and 44.6 s after the first on stock. This shows a slot backlog, not KV exhaustion. Per-request queue time was not independently measured. Drain runs from burst release to the last terminal response; wall throughput divides 8,192 output tokens by that interval. The short recovery probe began after drain and is excluded from throughput.

![Median time to drain the 64-request burst, in seconds](../charts/workloads-overload.svg) · [Per-rep source data](../data/workloads-overload.csv)

## Long prefill: one document, one slot

The server was warm, but the measured document had not been sent to it. Each prompt was evaluated at the input length shown, and every request generated 256 tokens. Prefill rate divides evaluated prompt tokens by backend prompt-evaluation time; it does not include generation.

| Evaluated input tokens | LocalAI TTFT | Stock TTFT | LocalAI prefill tok/s | Stock prefill tok/s |
|---:|---:|---:|---:|---:|
| 4,096 | 2.44 s | 2.33 s | 1,723 | 1,783 |
| 16,384 | 7.29 s | 7.18 s | 2,272 | 2,293 |
| 65,536 | 29.03 s | 28.82 s | 2,268 | 2,280 |

![Median first-text latency by evaluated input length and engine](../charts/workloads-long.svg) · [Per-rep source data](../data/workloads-long.csv)

## Mixed load: what happened to the eight chats?

Eight 64-token chat prompts arrived 200 ms apart on a 16-slot server. Each chat generated 256 tokens. At three seconds the client sent a 32,768-token document requesting 32 output tokens. In every mixed rep all eight chats emitted text before the document arrived and again before its first text. The chats-only control kept the same prompts, caps and schedule and omitted only the document. All 54 mixed requests and all 48 control requests completed across both engines. The table compares chat latency, not throughput across unequal workloads.

| Engine | Worst gap, chats only | Worst gap, with document | Document TTFT |
|---|---:|---:|---:|
| LocalAI (adaptive) | 258.8 ms | 261.2 ms | 23.74 s |
| Stock llama.cpp | 215.5 ms | 989.2 ms | 14.87 s |

Stock returned the document’s first text sooner, but its worst chat pause grew to 4.59× its chats-only value. LocalAI’s mixed and chats-only gap ranges overlapped.

![Worst chat gap with and without the document, in milliseconds](../charts/workloads-mixed.svg) · [Per-rep source data](../data/workloads-mixed.csv)

## Isolating the LocalAI prefill budget

A separate six-run A/B changed only the prefill budget on LocalAI; paging stayed on. The backend confirmed adaptive (`-1`) or off (`0`) at startup. Arm order alternated across the three pairs. Every rep completed all nine requests, generated 2,080 output tokens and confirmed eight-chat overlap. These are fresh measurements, not reused rows from the engine comparison.

| Budget | Worst chat gap, median [min–max] | Document TTFT, median [min–max] |
|---|---:|---:|
| Adaptive | 224.6 ms [222.7–253.5] | 23.70 s [23.64–23.74] |
| Off | 999.7 ms [999.6–1,004.6] | 15.11 s [15.03–15.15] |

![Worst streaming gap by prefill budget](../charts/workloads-budget-gap.svg) ![Document time to first text by prefill budget](../charts/workloads-budget-ttft.svg)

[Per-rep source data](../data/workloads-budget.csv). CSV rows are individual repetitions; blank document fields denote chats-only runs, not zero latency.
