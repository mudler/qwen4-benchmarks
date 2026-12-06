# LocalAI on DGX Spark

LocalAI protected ongoing chats when a long document arrived. With eight chats streaming, adaptive prefill cut the worst pause from 1,000 ms to 225 ms. The trade-off was an extra 8.59 seconds before the document produced its first text.

## Short requests: fresh prompts

One Spark, the Qwen4 APEX-I-Balanced GGUF, and 128 output tokens per completed request. Rates include prompt processing. Each row is the median of three warm bursts.

| Active requests | Aggregate output (tok/s) | Time to first text (ms) |
|---:|---:|---:|
| 1 | 55.9 | 240 |
| 4 | 124.2 | 538 |
| 8 | 176.8 | 893 |
| 16 | 220.7 | 1,551 |
| 32 | 250.6 | 2,644 |

LocalAI shared a 131,072-token pool across callers. The table uses fresh prompts and drafting off. In a separate solo test with eight configured slots, native MTP raised per-user decode from 62.4 to 72.3 tok/s. All three greedy outputs matched draft-off; the adaptive policy paused under concurrency.

For a single 65,536-token prompt, first text took 29.03 seconds. When 64 short requests competed for eight slots, all finished in 53.60 seconds.

![LocalAI workload comparison](../charts/workloads-budget-gap.svg)

[Scaling and cache controls](scaling.md) · [Per-burst CSV](../data/scaling-bursts.csv) · [Build and timing definitions](method.md)

[Drafting and output checks](drafting.md) · [Queue, long-prompt, and mixed-load measurements](workloads.md)
