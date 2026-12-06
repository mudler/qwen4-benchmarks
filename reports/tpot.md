# After the first token: how quickly does output arrive?

With 16 simultaneous fresh requests and drafting off, the typical HTTP request averaged **60.73 ms per output-token interval on LocalAI, 60.84 ms on Ollama and 64.46 ms on stock llama.cpp**. The distributions differed more than the medians: among 48 requests per server, the 95th percentiles of those request averages were 64.98, 64.39 and 85.74 ms/token, respectively. These are client streaming measurements on one DGX Spark, not GPU kernel timings.

## Matched 131,072-token sequence limit, drafting off

![HTTP time per output token by concurrent requests, measured after first text](../charts/tpot-scaling.svg)

| Active requests | LocalAI | Stock llama.cpp | Ollama |
|---:|---:|---:|---:|
| 1 | 16.11 | 17.22 | 16.97 |
| 4 | 28.27 | 27.70 | 26.16 |
| 8 | 39.01 | 40.63 | 37.53 |
| 16 | 60.73 | 64.46 | 60.84 |
| 32 | 107.15 | 104.36 | Not launched |

Units: **ms/token**, median of three burst medians; lower means faster delivery after first text. The 131,072-token limit is not the prompt length. LocalAI and stock share a context pool; Ollama reserves capacity per slot. Ollama’s P32 memory preflight stopped the run. The separate equal-total run with smaller Ollama slots is not a substitute.

## Paired HTTP drafting runs

![HTTP time per output token with MTP configured off or on, three validated pairs only](../charts/tpot-paired-mtp.svg)

| Active | LocalAI off → on | Stock off → on | Ollama off → on |
|---:|---:|---:|---:|
| 1 | 16.16 → 16.54 | 17.25 → 17.42 | 16.79 → 18.43 |
| 4 | 27.90 → 28.48 | 27.73 → 31.58 | 26.56 → 56.81 |
| 8 | 39.71 → 40.33 | 39.99 → 46.82 | 37.44 → 53.36 |
| 16 | 61.87 → 64.62 | 63.04 → 77.52 | Capacity guard |
| 32 | 104.63 → 108.46 (two pairs only) | 104.08 → 134.07 | Not attempted |

Use the **off arm in the same pair** to assess multi-token prediction (MTP), not the separate scaling baseline. LocalAI and stock configured eight slots for the single-active-request pair; Ollama configured one. Elsewhere slots equaled active requests. LocalAI paused automatic drafting under concurrent load, so “on” means configured, not necessarily proposing tokens. Stock continued drafting. The P32 LocalAI summary uses repetitions 0 and 2 only and is omitted from the chart: a 105-token off request invalidated its entire repetition, and its unpaired on burst was not used. Only the validated stock replacement was used for its retried P32 pair. Three repetitions are descriptive, not a significance test. [Drafting checks and output parity](results.md) · [Ollama capacity](ollama.md)

## Native Strata: token IDs, not HTTP text

Strata’s draft-off sweep measured **18.97, 37.65, 75.93 and 127.12 ms/ID** at 1, 4, 8 and 16 concurrent requests. P32 stopped at memory preflight. In the separate P1 pair, MTP shortened the median interval from **18.97 to 14.67 ms/ID**. There is no concurrent MTP result: the measured release drafts in single-request GEN, not batch BGEN. These client timestamps mark emitted token IDs, not detokenized text, and the model format differs. They do not appear on the HTTP charts. [Native protocol and model](strata.md)

## How to read or reproduce a number

For each accepted request, **mean TPOT = elapsed milliseconds from first to last output / (validated output tokens − 1)**. All included requests evaluated 128 fresh inputs and produced 128 outputs: 127 intervals. HTTP endpoints are arrival of first and last **nonempty text**, excluding initial wait, prefill and the final protocol terminator. Text chunks may contain several tokens, especially with drafting. This estimates mean delivery time per token over the span; it is **not** a measurement of each inter-token gap, TTFT, or the reciprocal of burst throughput. Native endpoints are first and last ID arrival for the same stream.

Take the median of request TPOTs within each burst, then the median of those burst medians. Separately, pool the request averages in each condition for the reported distribution. The p95 linearly interpolates between ordered observations at index `0.95 × (n−1)` starting at zero. It describes slower **requests**, not the longest pauses inside them.

- [Request spans](../data/tpot-requests.csv): 1,292 measured requests; divide `first_to_last_ms` by `output_tokens − 1`. Request indices are local to a burst.
- [Burst distributions](../data/tpot-bursts.csv): 136 measured bursts with request count, minimum, median, p95 and maximum.
- [Condition summaries](../data/tpot-summary.csv): 46 protocol/experiment/engine/load/mode combinations, with the number of bursts and pooled-request distribution.

HTTP bursts were selected from the validated [matched scaling](../data/scaling-bursts.csv), [paired stock/LocalAI](../data/drafting-fresh-bursts.csv) and [paired Ollama](../data/ollama-mtp.csv) records. Client status and first/last order were checked, as were unique backend task counts and matching 128-token prefill/output records for every task in each burst. Counts are uniform; the calculation does not assume client IDs equal backend task IDs. Native spans were reconstructed from per-stream events, checking output cardinality, prompt counts, length completion and zero reuse against the [scaling](../data/strata.csv) and [drafting](../data/strata-mtp.csv) workload definitions. Warmups, repeated-prompt runs, unequal-work or unpaired bursts, and unrelated workload tests are excluded. No new inference was run.
