# Fresh requests: what native drafting changes on DGX Spark

## Where are the four engines?

The HTTP drafting charts below cover the paired LocalAI and stock experiment, not the entire suite. [All four draft-off throughput curves](../README.md#short-request-results-across-all-four-engines) use the 131,072-token request limit. The table here distinguishes **measured without drafting** from **measured with MTP configured**.

| Engine | Draft-off scaling: active requests | Full paired draft-off/on results | Why the series ends |
|---|---|---|---|
| LocalAI | 1, 4, 8, 16, 32 | 1, 4, 8, 16 | At 32 only two pairs passed equal-work checks. Under concurrency automatic drafting paused. |
| Stock llama.cpp | 1, 4, 8, 16, 32 | 1, 4, 8, 16, 32 | Stock continued to draft under concurrent load. |
| [Ollama](ollama.md) | 1, 4, 8, 16 | 1, 4, 8 | MTP preflight stopped at 16; 32 was not attempted. The separate draft-off run reached 16. |
| [Strata native](strata.md) | 1, 4, 8, 16 | 1 | This release drafts for single-request GEN, not concurrent BGEN. Draft-off P32 stopped at memory preflight. |

**At 16 active requests**, the four-engine draft-off scaling sweep measured **220.7 / 214.9 / 220.9 / 117.1** aggregate output tok/s for LocalAI / stock / Ollama / Strata. In the separate paired MTP experiment, LocalAI measured **217.75 off → 205.97 on** and stock **220.03 off → 173.06 on**. Use each experiment’s own baseline.

**Strata at one active request:** native MTP raised wall throughput from **50.4 to 64.5 tok/s**; time to first native token ID was **121.9 ms off and 121.2 ms on**. See the [native TTFT chart](../charts/strata-mtp-ttft.svg) and [per-run data](../data/strata-mtp.csv). This is not HTTP time to first text. [Ollama’s HTTP MTP chart](../charts/ollama-mtp-ttft.svg) and [per-run data](../data/ollama-mtp.csv) cover the other separately executed comparison.


With one fresh request and eight configured slots, native MTP did not improve median decode on either server. LocalAI went from 61.89 to 60.46 tokens/s; stock llama.cpp went from 57.97 to 57.41. Both took longer to deliver first text. This differs from the [earlier repeated-prompt drafting run](drafting.md); its latency numbers do not describe fresh prefill.

![HTTP TTFT (ms) by active streams, draft-off versus native MTP](../charts/drafting-fresh-ttft.svg)

## Comparable work, not just equal token caps

Both servers used the same pinned Qwen4-35B-A3B APEX-I-Balanced GGUF on GB10, with drafting disabled or native `draft-mtp`. Both reported unified KV and a 131,072-token limit in every slot, **not** a private reservation of that size per slot. The solo test had eight slots; all others had one slot per active request. Each of three rotated repetitions used a separate warm-up and new prompts, with identical inputs across arms, temperature zero, seed 1 and EOS respected.

Every included request completed over HTTP. Its backend task timings showed 128 prompt tokens actually evaluated and 128 output tokens; stock additionally reported zero cached tokens in its terminal response. We checked requests against the fresh prompt lists, not just their lengths. LocalAI’s HTTP usage counters were not used as evidence of token work. The original drafting workload reused prompt strings; one measured LocalAI solo request evaluated only four prompt tokens. No historical timing was reused here.

**Read each cell as off → MTP.** TTFT is client request start to first nonempty text. Per-user decode divides 127 token intervals by the time between first and last text. Wall throughput divides the burst’s output tokens by elapsed time from the first request start to the last completion. TTFT and decode are request medians within each burst, then medians across the paired bursts. Counts and text matches are sums. Charts require three valid paired repetitions; the table explicitly identifies the partial result.

## LocalAI

| Slots / active | Paired bursts | HTTP TTFT (ms) | Decode per user (tok/s) | Aggregate wall (tok/s) | Proposed / accepted | Exact text matches |
|---|---:|---:|---:|---:|---:|---:|
| 8 / 1 | 3 | 238.49 → 259.97 | 61.89 → 60.46 | 55.71 → 54.14 | 81 / 65 | 0/3 |
| 4 / 4 | 3 | 515.00 → 543.36 | 35.84 → 35.11 | 125.66 → 123.56 | 0 / 0 | 2/12 |
| 8 / 8 | 3 | 822.81 → 953.95 | 25.19 → 24.80 | 173.70 → 167.47 | 0 / 0 | 0/24 |
| 16 / 16 | 3 | 1539.08 → 1728.39 | 16.16 → 15.48 | 217.75 → 205.97 | 0 / 0 | 0/48 |
| 32 / 32 | 2 | 2873.89 → 2895.81 | 9.57 → 9.22 | 252.20 → 243.96 | 0 / 0 | 0/64 |

## Stock llama.cpp

| Slots / active | Paired bursts | HTTP TTFT (ms) | Decode per user (tok/s) | Aggregate wall (tok/s) | Proposed / accepted | Exact text matches |
|---|---:|---:|---:|---:|---:|---:|
| 8 / 1 | 3 | 176.60 → 195.37 | 57.97 → 57.41 | 53.99 → 53.10 | 545 / 196 | 0/3 |
| 4 / 4 | 3 | 400.58 → 443.29 | 36.07 → 31.67 | 130.27 → 114.83 | 2,258 / 761 | 0/12 |
| 8 / 8 | 3 | 699.29 → 807.65 | 25.00 → 21.36 | 176.83 → 140.34 | 4,375 / 1,567 | 0/24 |
| 16 / 16 | 3 | 1293.14 → 1465.38 | 15.86 → 12.90 | 220.03 → 173.06 | 8,881 / 3,082 | 1/48 |
| 32 / 32 | 3 | 2500.65 → 2866.92 | 9.61 → 7.46 | 259.49 → 193.09 | 17,622 / 6,225 | 0/96 |

LocalAI’s automatic policy limited drafting to one decoding stream, with maximum depth 6 and probability threshold 0.75. Its solo runs selected depths of 3 or 6. Every verified concurrent MTP burst logged a pause and no measured task emitted draft counters. Thus 0/0 means no proposals or acceptances reported, not a 0% acceptance rate. Stock used its default maximum depth of 3 (minimum 0), not necessarily three proposals at each step. Every included stock MTP request reported proposals and acceptances; no pause was logged. Neither engine reproduced draft-off text on any of its three fresh solo prompts. The comparison is exact concatenated response text, not semantic quality. Under concurrency, a mismatch alone does not establish a drafting bug.

![Per-user decode (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-decode.svg)

![Aggregate wall (tokens/s) by active streams, draft-off versus native MTP](../charts/drafting-fresh-wall.svg)

## Why the LocalAI line stops at 16

The first run produced 53 measured timing files, but only 52 bursts passed the work check. In stock MTP at 32 streams, repetition 1, one response stopped after 34 output tokens. The raw HTTP response and task timer agreed. The retry kept the same prompts and settings, ran only the eight missing or invalid arm/repetition combinations, and validated seven. Stock’s replacement burst passed. In LocalAI draft-off, repetition 1, one task produced 105 tokens rather than 128. We excluded that entire burst; no extrapolation or replacement with another workload. Both jobs returned a nonzero benchmark exit status.

That leaves 59 valid arm-bursts out of 60 required. For LocalAI at 32, the table uses **only paired repetitions 0 and 2**. The valid MTP-only repetition 1 stays in the burst CSV, flagged unpaired, with no parity denominator. It is not in the medians or plots. No three-repetition LocalAI P32 latency estimate is claimed.

[Verified bursts](../data/drafting-fresh-bursts.csv) · [Paired medians and chart coverage](../data/drafting-fresh-medians.csv) · [Chart gallery](gallery.md)
