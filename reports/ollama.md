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

Every admitted slot had a 131,072-token context. Fixed KV allocation grew from 3.125 GiB at one slot to 50 GiB at sixteen. At 32 slots, KV alone would need 100 GiB; the capacity guard stopped before allocation. The earlier 32-stream run fit by reducing each slot to 4,096 tokens. It is not a substitute for the missing result here. No Ollama MTP, mixed-load, or overload result was measured.

![Ollama workload comparison](../charts/scaling-matched.svg)

[Scaling and cache controls](scaling.md) · [Per-burst CSV](../data/scaling-bursts.csv) · [Build and timing definitions](method.md)
