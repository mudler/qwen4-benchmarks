# Ollama on DGX Spark

Ollama v0.40.21 delivered 220.9 output tokens/s at 16 concurrent requests without drafting. At eight requests, generation itself was fast (26.65 tok/s per user), but the median wait for first text was 3.32 seconds.

## Short requests: fresh prompts

One Spark, the Qwen4 APEX-I-Balanced GGUF, and 128 output tokens per completed request. Rates include prompt processing. Each row is the median of three warm bursts.

| Active requests | Aggregate output (tok/s) | Time to first text (ms) |
|---:|---:|---:|
| 1 | 53.7 | 203 |
| 4 | 131.7 | 616 |
| 8 | 125.5 | 3,321 |
| 16 | 220.9 | 1,539 |
| 32 | Not timed | Not timed |

Every admitted slot had a 131,072-token context. Fixed KV allocation grew from 3.125 GiB at one slot to 50 GiB at sixteen. At 32 slots, KV alone would need 100 GiB; the capacity guard stopped before allocation. The earlier 32-stream run fit by reducing each slot to 4,096 tokens. It is not a substitute for the missing result here. This baseline did not test mixed load or overload. Its P16 result is not a draft-on/off pair.

![Ollama workload comparison](../charts/scaling-matched.svg)

[Scaling and cache controls](scaling.md) · [Per-burst CSV](../data/scaling-bursts.csv) · [Build and timing definitions](method.md)

## Native Qwen4 MTP: same token counts, different output text

Ollama v0.40.21 accepted draft tokens from the APEX GGUF’s embedded next-token head on raw `/api/generate`. Drafting **reduced** wall throughput at every measured concurrency and increased time to first text. The outputs were equal in length, not content: **none of the 39 paired responses had identical text** after concatenating the raw `response` chunks in order. These are timings for fixed token counts, not a speed comparison for producing the same answer or a quality evaluation.

| Streams | Wall tok/s, off → on | Change | Client TTFT ms, off → on | Client decode tok/s/request, off → on | Accepted / proposed | Identical text / pairs |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 54.99 → 50.32 | −8.5% | 193.93 → 212.57 | 59.55 → 54.27 | 195 / 730 | 0 / 3 |
| 4 | 133.69 → 63.97 | −52.2% | 445.79 → 508.87 | 37.64 → 17.61 | 777 / 2,929 | 0 / 12 |
| 8 | 184.54 → 128.17 | −30.5% | 773.93 → 906.66 | 26.71 → 18.74 | 1,565 / 5,824 | 0 / 24 |

![Ollama client time to first text with native MTP off and on](../charts/ollama-mtp-ttft.svg)

**What was verified.** Three rotated pairs per concurrency used identical fresh prompts within each pair, temperature 0, seed 1, and 131,072 tokens per fixed slot. Across 78 measured requests, every terminal response reported 128 prompt tokens, zero cached prompt tokens and 128 output tokens, ending at `length`; task-level server timings independently counted 128 evaluated input and 128 output tokens. Warmups are excluded. The same verified model blob (`sha256:2442fe554c3f0a09dcdb39c84f1d8013623206ed5cd9c617480706be59650792`) supplied both arms. With `options.draft_num_predict: 4`, the pinned runner launched `--spec-type draft-mtp --spec-draft-n-max 4 --spec-draft-backend-sampling`, without an external draft model. All 39 measured on-tasks had positive acceptance; off (`0`) logged no speculative implementation and no acceptance counters. Both arms logged 42/42 layers offloaded.

Wall rate is all output tokens divided by first send to last completion. TTFT is send to first nonempty text; client decode is 127 divided by seconds between first and last nonempty text. Latency and decode use the median request in each burst; the table gives medians across the three bursts. [Per-burst CSV](../data/ollama-mtp.csv) · [Chart data](../charts/ollama-mtp-ttft.json). Counts in the CSV are burst totals; the paired text-match count is repeated on both arm rows.

**Capacity and release.** The paired guard stopped before P16 allocation: 117.94 GiB required including reserve versus 114.5 GiB available. P32 was not attempted. Neither has a paired speed result. Run `ollama-native-mtp.D57wuX`, resource-controller job `9e848f6d-9521-456b-86b9-8da751a2b50a`, ended with the intended capacity exit 42 and released the lease; the post-run queue showed the next job running.

[Overload, mixed chat/document, and fit-boundary tests](ollama-workloads.md)

[Constrained KV budgets: full completions, rejections and probes](ollama-capacity.md)
