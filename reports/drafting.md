# Native drafting on DGX Spark: one stream versus a full server

On the Qwen4-35B-A3B APEX-I-Balanced GGUF, native multi-token prediction (MTP) increased single-user decode from **58.78 to 64.53 tokens/s on stock llama.cpp** and **62.40 to 72.31 on LocalAI**. Both took longer to deliver the first token. With all eight slots busy, neither server gained aggregate throughput. They got there differently: stock kept drafting, while LocalAI paused it.

![Single-user decode rates with eight slots configured](../charts/drafting-solo.svg)

## What was measured

Both servers ran on NVIDIA GB10 with the same GGUF, short completion traces, 128-token cap, temperature 0, seed 1, prompt caching disabled in the request, and EOS ignored. Each server was compared with its own draft-off rerun, not a historical baseline. The first comparison held **eight slots fixed** and changed active streams from one to eight. Separate runs at 4, 16 and 32 used one slot per active stream. Context was configured at 131,072 with batch and microbatch 2,048. Arm order alternated over three repetitions, with a warm-up excluded before each measured burst.

Each performance cell reads **off → MTP**. TTFT is time to first nonempty text. Wall throughput divides the burst’s total output tokens by elapsed time from first request start to last completion; it includes prompt processing and waiting. Per-user decode measures the 127 remaining tokens between first and last text. TTFT and decode are medians across users, then across bursts; wall throughput is the median across bursts. Draft counters and exact text matches are totals, not medians.

## Stock llama.cpp

| Slots / active | TTFT (ms) | Wall (tok/s) | Decode per user (tok/s) | MTP proposed / accepted | Exact matches / pairs |
|---|---:|---:|---:|---:|---:|
| 8 / 1 | 167 → 184 | 54.92 → 59.40 | 58.78 → 64.53 | 519 / 207 | 0/3 |
| 8 / 8 | 769 → 826 | 168.15 → 150.11 | 23.89 → 22.32 | 4,160 / 1,640 | 0/24 |
| 4 / 4 | 439 → 483 | 125.19 → 116.52 | 34.79 → 36.46 | 2,019 / 842 | 0/12 |
| 16 / 16 | 1491 → 1515 | 207.66 → 182.42 | 15.18 → 13.84 | 8,061 / 3,370 | 0/48 |
| 32 / 32 | 2685 → 3271 | 248.15 → 189.22 | 9.21 → 7.37 | 16,322 / 6,662 | 2/96 |

Stock advertised `--spec-type draft-mtp` and created its draft context from the target model itself. The unmodified defaults were a maximum of 3 draft tokens and a minimum of 0; that is a bound, not an observed depth of 3 at every step. All 183 measured MTP requests had positive acceptance counters, even at 32 streams. No drafting pause, fallback or adaptive-depth switch was logged. At 32 streams stock accepted 40.8% of its proposals, yet wall throughput fell 23.7%. Acceptance alone did not predict a speedup.

## LocalAI

| Slots / active | TTFT (ms) | Wall (tok/s) | Decode per user (tok/s) | MTP proposed / accepted | Exact matches / pairs |
|---|---:|---:|---:|---:|---:|
| 8 / 1 | 110 → 128 | 59.58 → 67.77 | 62.40 → 72.31 | 147 / 135 | 3/3 |
| 8 / 8 | 772 → 888 | 166.61 → 155.70 | 23.84 → 22.70 | 0 / 0 | 0/24 |
| 4 / 4 | 490 → 550 | 118.68 → 116.41 | 33.44 → 33.14 | 0 / 0 | 1/12 |
| 16 / 16 | 1582 → 1715 | 202.38 → 196.20 | 14.90 → 14.64 | 0 / 0 | 1/48 |
| 32 / 32 | 2207 → 2573 | 236.81 → 226.79 | 8.46 → 8.53 | 0 / 0 | 1/96 |

LocalAI used `spec_type:draft-mtp` with automatic drafting, a one-decoding-stream limit, maximum depth 6 and probability threshold 0.75. The engine selected depths of 3 and 6 at one stream and accepted 135 of 147 measured proposals (91.8%). At concurrent loads it logged 12 pauses, one in each measured burst. None of those measured tasks emitted an acceptance record: **0 / 0 means no proposals or acceptances reported**, not a 0% acceptance rate. Neither server reported proposals in the off arm. This was not a fixed-depth versus adaptive experiment.

![Percent change in aggregate wall throughput with MTP at fully occupied loads](../charts/drafting-wall.svg)

## Do the greedy completions match?

All 732 measured requests across both servers finished with 128 backend-counted output tokens. For parity we joined streamed text chunks and compared the full completion for the same request and repetition, not the chunk boundaries. At one stream LocalAI returned identical text in all six runs. Stock was repeatable **within** each arm but produced different text **between** arms on all three repetitions. Stock’s solo gain is therefore not a parity-preserving speedup for this prompt.

At concurrent loads LocalAI matched draft-off on 3 of 180 pairs and stock on 2 of 180. LocalAI’s draft-off baseline also matched itself on only 3 of 180 within-arm comparisons (all three pairs of repetitions for each request); the MTP arm matched itself on 6 of 180. Cross-arm mismatches under concurrency therefore do not, on their own, establish an MTP correctness regression. Exact text comparison measures neither answer quality nor the size of a difference. These results describe three bursts on one short workload, not a general serving recommendation.

[Download the comparison data (CSV)](../data/drafting.csv)
