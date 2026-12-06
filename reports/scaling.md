# Short-request scaling on DGX Spark

At 16 simultaneous fresh requests with a **131,072-token context limit per sequence**, LocalAI delivered 220.70 output tokens/s and Ollama 220.86. At 32 requests LocalAI completed the burst; the memory guard skipped Ollama before launch. There is no matched P32 LocalAI/Ollama throughput ratio. Under a different condition—**131,072 total context tokens per server**—both completed P32, at 250.63 and 212.42 output tokens/s respectively.

These are short completions on one NVIDIA GB10 with the same Qwen4-35B-A3B-APEX GGUF, not tests of filling a 131k prompt. P is the number of simultaneous requests. Each measured request generated 128 output tokens. The tables show **median aggregate output tokens per wall-clock second over three measured bursts**, excluding warmup. Higher is better. They compare full serving stacks: LocalAI v4.5.5 with its tested gRPC backend, Ollama v0.40.21 and, where available, the standalone stock llama.cpp server.

## 1. Fresh prompts, matched single-sequence limit

Each backend evaluated 128 input tokens per request. LocalAI used one shared 131,072-token pool; the reported slot limit is not a reservation for every slot. Ollama reserved 131,072 tokens **for each** slot, so total capacity grew with P. At P32 that would be 4,194,304 cells; the guard estimated 158.54 GiB including reserve versus about 114 GiB available. This was a preflight decision, not an observed out-of-memory crash. Stock used a single unified 131,072-token context with the same reported per-slot limit at every P. Its P32 result was 258.37 output tok/s. This does not imply 32 independent 131,072-token reservations.

| P | LocalAI | Ollama | Stock llama.cpp |
|---:|---:|---:|---:|
| 1 | 55.92 | 53.74 | 54.09 |
| 4 | 124.22 | 131.65 | 129.96 |
| 8 | 176.80 | 125.48 | 174.19 |
| 16 | 220.70 | 220.86 | 214.86 |
| 32 | 250.63 | Capacity guard | 258.37 |

![Aggregate output tokens per second by simultaneous requests: Fresh prompts, matched single-sequence limit](../charts/scaling-matched.svg)

## 2. Fresh prompts, equal total context

Both engines had a 131,072-token total budget. Ollama split it into fixed slots of 131,072, 32,768, 16,384, 8,192 and 4,096 tokens as P rose. LocalAI shared the pool dynamically. These are the **same LocalAI bursts** as in the first table, not a second replication. Ollama was measured separately even at P1. The fresh comparisons used identical prompt lists and backend counts; no historical stock result substitutes for a missing fresh run.

| P | LocalAI | Ollama | Stock llama.cpp |
|---:|---:|---:|---:|
| 1 | 55.92 | 54.69 | Not measured |
| 4 | 124.22 | 130.81 | Not measured |
| 8 | 176.80 | 187.54 | Not measured |
| 16 | 220.70 | 217.81 | Not measured |
| 32 | 250.63 | 212.42 | Not measured |

![Aggregate output tokens per second by simultaneous requests: Fresh prompts, equal total context](../charts/scaling-equal-total.svg)

## 3. Historical replay: repeated prompts, unequal prefill work

The original client repeated short prompts across bursts. All three engines returned the same number of output tokens, but they did not necessarily evaluate the same number of input tokens. At P32, the three measured bursts totaled **4,476** prefill tokens for LocalAI, **4,228** for Ollama and **12,288** for stock. LocalAI and stock used shared KV; Ollama used fixed slots within the same total budget. Treat these rates as results for repeated traffic, not a fresh-prompt ranking.

| P | LocalAI | Ollama | Stock llama.cpp |
|---:|---:|---:|---:|
| 1 | 58.72 | 47.32 | 54.33 |
| 4 | 125.00 | 134.12 | 125.40 |
| 8 | 167.36 | 185.04 | 159.69 |
| 16 | 204.22 | 222.53 | 198.77 |
| 32 | 230.26 | 265.35 | 229.42 |

![Aggregate output tokens per second by simultaneous requests: Historical replay: repeated prompts, unequal prefill work](../charts/scaling-historical.svg)

## Reading the timers and CSVs

Wall throughput divides the burst’s output tokens by elapsed time from earliest client request start to latest completion. It includes waiting, prefill, streaming and frontend work. **TTFT** is milliseconds from client start to first nonempty text. **Client decode rate** divides 127 token intervals by the span between first and last nonempty text; it is not the engine’s internal decode timer. Fresh Ollama used streaming JSON and LocalAI used server-sent events. LocalAI’s fresh API usage counters returned zero; paired backend task timings, not those counters, establish the 128/128 token counts. Historical Ollama has no comparable last-text timestamp, so its client decode column is blank.

Small differences need context. At matched P8, Ollama’s three wall rates were 125.48, 186.06 and 125.15 tok/s; the median is not a stable peak. In the equal-total P32 test LocalAI’s higher wall rate coincided with lower median TTFT (2.64 vs 5.80 s), not faster median client decode (9.33 vs 9.42 tok/s). Neither comparison isolates the cause.

- [Medians and coverage](../data/scaling-medians.csv): one row per condition, engine and P. Rates and latency are medians of burst statistics; within each burst TTFT and client decode use request medians. `status` distinguishes missing measurements from the capacity guard. Blank is not zero.
- [Individual bursts](../data/scaling-bursts.csv): token counts and unrounded timers for each measured repetition. When combining series, count the shared LocalAI fresh measurements only once (`burst_source` in the medians file).
