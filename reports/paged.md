# Qwen4 on the original 35 paged-serving cases

These runs use Qwen4-35B-A3B APEX I-Balanced v2 and the synthetic prompts from the Ornith serving benchmark.
Each case keeps its original slots, token pool, arrival times and output limits.
[Case definitions](../harness/config/base-cells.json) and [trace hashes](../harness/paged/traces.sha256) identify the workload.

Each table shows **one run per configuration (n=1)**. Use it to identify cases to repeat. A single run cannot establish a speed advantage.
Stock means unmodified llama.cpp. LocalAI on and off refer to paged serving.
All three use streamed HTTP completions, a unified KV cache and a requested batch and microbatch of 2,048.
The client sets seed 1, temperature 0 and `ignore_eos`. Only prefix cases request prompt caching.

## GB10

[238 cases and exclusion reasons](../data/paged/gb10.csv) · [6,854 request records](../data/paged/gb10-requests.csv) · [How to reproduce the traces](../harness/paged/README.md)

The most visible difference appeared under overload. With drafting disabled, LocalAI with paging on returned all 32 requests at 1,024 tokens each.
LocalAI with paging off ended all 32 streams normally but stopped short on every request.
Stock reported context exhaustion during generation.
All 32 full-length outputs triggered the repetition check. These counts describe the ability to keep generating under pressure.
They say nothing about answer quality.

The GB10 runs use [LocalAI f68b93e](https://github.com/mudler/LocalAI/commit/f68b93e738562f4f1066dde478330786b71ad1fb) and [llama.cpp e571a69](https://github.com/ggml-org/llama.cpp/commit/e571a692a21a9588bbd591c1f730f77cb2d8e963).
Startup logs confirm unified KV and the requested slot count for all 90 server starts.
LocalAI on uses adaptive prefill and preemption. LocalAI off sets the prefill budget to zero.
The two settings change together, so the results cannot isolate the effect of paging.
The harness requested the same batch sizes, but the logs do not establish the effective microbatch in every run.
The runs took place in separate engine blocks and include selected reruns after a prompt-cache configuration fix.
Warmup and kernel initialization can affect the first measured burst.

### GB10 without drafting

<!-- gb10-none -->
8 of 35 cases passed all checks across the three configurations.

| Case | Engine | Prefill tok/s | Output tok/s | TTFT ms | TPOT ms | Latency ms | Gap p99 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| 4k-fit-P1 | Stock | 1,902.9 | 38.35 | 2,177.02 | 17.64 | 6,674.74 | — |
|  | LocalAI on | 2,517.9 | 43.94 | 1,655.29 | 16.36 | 5,826.49 | — |
|  | LocalAI off | 2,500.8 | 43.70 | 1,670.11 | 16.42 | 5,857.67 | — |
| busy-P16-N16 | Stock | — | 111.29 | 5,516.71 | 64.65 | 13,729.27 | 73.46 |
|  | LocalAI on | — | 111.15 | 5,591.69 | 64.76 | 13,817.02 | 78.60 |
|  | LocalAI off | — | 109.23 | 5,602.06 | 66.10 | 13,995.23 | 79.72 |
| long-4096 | Stock | 2,543.1 | 42.16 | 1,614.94 | 17.48 | 6,072.01 | — |
|  | LocalAI on | 2,526.1 | 43.91 | 1,629.99 | 16.47 | 5,829.69 | — |
|  | LocalAI off | 2,518.4 | 43.73 | 1,635.86 | 16.54 | 5,853.49 | — |
| prefix-shared-cold | Stock | 278.6 | 158.93 | 4,343.71 | 66.61 | 12,803.57 | 413.72 |
|  | LocalAI on | 281.3 | 158.29 | 3,467.71 | 73.34 | 12,783.16 | 294.28 |
|  | LocalAI off | 308.2 | 169.79 | 3,521.26 | 66.51 | 11,970.31 | 145.97 |
| prefix-unique-cold | Stock | 273.8 | 157.34 | 4,375.60 | 67.47 | 12,944.46 | 411.94 |
|  | LocalAI on | 216.5 | 155.49 | 4,164.24 | 70.23 | 13,083.98 | 237.37 |
|  | LocalAI off | 275.5 | 160.69 | 3,878.87 | 69.20 | 12,666.52 | 424.70 |
| short-P1 | Stock | 176.9 | 43.48 | 745.91 | 17.31 | 2,943.86 | — |
|  | LocalAI on | 738.9 | 56.61 | 202.34 | 16.21 | 2,261.02 | — |
|  | LocalAI off | 680.0 | 55.83 | 223.70 | 16.28 | 2,292.61 | — |
| short-P16 | Stock | 73.1 | 202.28 | 1,779.98 | 65.64 | 10,116.50 | 73.76 |
|  | LocalAI on | 110.4 | 216.82 | 1,387.86 | 63.37 | 9,438.11 | 87.46 |
|  | LocalAI off | 128.4 | 212.18 | 1,418.19 | 64.77 | 9,644.43 | 87.37 |
| short-P4 | Stock | 134.7 | 108.01 | 973.95 | 29.65 | 4,739.09 | — |
|  | LocalAI on | 331.2 | 125.43 | 422.58 | 28.79 | 4,079.90 | — |
|  | LocalAI off | 352.9 | 131.32 | 392.16 | 27.59 | 3,897.64 | — |

**Coverage** shows how many requests reached the exact cap in each case.

| Case | Stock | LocalAI on | LocalAI off | Checks across all three |
|---|---:|---:|---:|---|
| 4k-fit-P1 | 1/1 | 1/1 | 1/1 | matched |
| 4k-fit-P16 | 13/16 | 13/16 | 11/16 | output cap, repetition |
| 4k-fit-P32 | 25/32 | 23/32 | 25/32 | output cap, repetition |
| 4k-pressure-P32 | 0/32 | 24/32 | 1/32 | capacity only, repetition |
| busy-P16-N16 | 16/16 | 16/16 | 16/16 | matched |
| busy-P16-N32 | 32/32 | 32/32 | 31/32 | auxiliary output, output cap |
| busy-P16-N64 | 61/64 | 60/64 | 60/64 | auxiliary output, output cap, repetition |
| busy-P32-N128 | 121/128 | 124/128 | 122/128 | auxiliary output, output cap, repetition |
| busy-P32-N32 | 32/32 | 32/32 | 32/32 | auxiliary output |
| busy-P32-N64 | 60/64 | 59/64 | 60/64 | auxiliary output, output cap, repetition |
| idle-P16-N16 | 16/16 | 15/16 | 16/16 | output cap |
| idle-P16-N32 | 32/32 | 32/32 | 32/32 | repetition |
| idle-P16-N64 | 58/64 | 63/64 | 63/64 | output cap, repetition |
| idle-P32-N128 | 121/128 | 124/128 | 125/128 | output cap, repetition |
| idle-P32-N32 | 32/32 | 32/32 | 31/32 | output cap, repetition |
| idle-P32-N64 | 63/64 | 62/64 | 60/64 | output cap, repetition |
| long-16384 | 0/1 | 0/1 | 0/1 | output cap |
| long-32768 | 0/1 | 0/1 | 0/1 | output cap |
| long-4096 | 1/1 | 1/1 | 1/1 | matched |
| long-65536 | 0/1 | 0/1 | 0/1 | output cap |
| mixed-32k | 8/9 | 9/9 | 9/9 | capacity only, repetition |
| mixed-original | 9/9 | 9/9 | 9/9 | capacity only, repetition |
| osteady16 | 64/64 | 64/64 | 64/64 | capacity only, repetition |
| osteady8 | 32/32 | 32/32 | 32/32 | capacity only, repetition |
| overload-100k | 0/32 | 32/32 | 0/32 | capacity only, repetition |
| prefix-shared-cold | 16/16 | 16/16 | 16/16 | matched |
| prefix-shared-warm | 16/16 | 16/16 | 16/16 | cache reuse unverified, input unverified |
| prefix-unique-cold | 16/16 | 16/16 | 16/16 | matched |
| prefix-unique-warm | 16/16 | 16/16 | 16/16 | cache reuse unverified, input unverified |
| recovery-16k | 0/16 | 16/16 | 4/16 | capacity only, repetition |
| short-P1 | 1/1 | 1/1 | 1/1 | matched |
| short-P16 | 16/16 | 16/16 | 16/16 | matched |
| short-P32 | 32/32 | 32/32 | 29/32 | output cap |
| short-P4 | 4/4 | 4/4 | 4/4 | matched |
| short-P8 | 8/8 | 8/8 | 8/8 | repetition |
<!-- end -->

### GB10 with built-in multi-token prediction

The engines use their own MTP defaults. They can accept different numbers of draft tokens.

<!-- gb10-MTP -->
4 of 35 cases passed all checks across the three configurations.

| Case | Engine | Prefill tok/s | Output tok/s | TTFT ms | TPOT ms | Latency ms | Gap p99 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| long-4096 | Stock | 2,387.1 | 55.28 | 1,722.01 | 11.41 | 4,630.83 | — |
|  | LocalAI on | 2,401.7 | 62.55 | 1,712.63 | 9.33 | 4,092.71 | — |
|  | LocalAI off | 2,394.0 | 62.54 | 1,718.10 | 9.31 | 4,093.09 | — |
| prefix-shared-cold | Stock | 257.3 | 148.11 | 4,423.38 | 65.75 | 13,285.99 | 554.47 |
|  | LocalAI on | 226.3 | 158.54 | 4,287.82 | 67.02 | 12,801.36 | 185.48 |
|  | LocalAI off | 264.1 | 153.14 | 4,101.49 | 72.10 | 13,259.57 | 447.59 |
| short-P1 | Stock | 297.0 | 59.70 | 456.80 | 13.28 | 2,143.88 | — |
|  | LocalAI on | 705.9 | 69.67 | 212.15 | 12.79 | 1,837.08 | — |
|  | LocalAI off | 692.5 | 69.57 | 215.95 | 12.78 | 1,839.91 | — |
| short-P4 | Stock | 197.5 | 124.80 | 675.80 | 24.85 | 3,829.35 | — |
|  | LocalAI on | 311.5 | 125.20 | 443.44 | 28.68 | 4,087.79 | — |
|  | LocalAI off | 289.3 | 127.63 | 476.48 | 27.82 | 4,009.92 | — |

**Coverage** shows how many requests reached the exact cap in each case.

| Case | Stock | LocalAI on | LocalAI off | Checks across all three |
|---|---:|---:|---:|---|
| 4k-fit-P1 | 0/1 | 0/1 | 0/1 | invalid run, output cap |
| 4k-fit-P16 | 13/16 | 12/16 | 12/16 | output cap, repetition |
| 4k-fit-P32 | 20/32 | 23/32 | 24/32 | output cap, repetition |
| 4k-pressure-P32 | 0/32 | 26/32 | 2/32 | capacity only, repetition |
| busy-P16-N16 | 15/16 | 16/16 | 15/16 | auxiliary output, output cap |
| busy-P16-N32 | 32/32 | 31/32 | 32/32 | auxiliary output, output cap |
| busy-P16-N64 | 62/64 | 62/64 | 59/64 | auxiliary output, output cap, repetition |
| busy-P32-N128 | 121/128 | 123/128 | 122/128 | auxiliary output, output cap, repetition |
| busy-P32-N32 | 31/32 | 31/32 | 32/32 | auxiliary output, output cap, repetition |
| busy-P32-N64 | 62/64 | 59/64 | 63/64 | auxiliary output, output cap, repetition |
| idle-P16-N16 | 15/16 | 16/16 | 16/16 | output cap |
| idle-P16-N32 | 31/32 | 30/32 | 31/32 | output cap, repetition |
| idle-P16-N64 | 63/64 | 63/64 | 61/64 | output cap, repetition |
| idle-P32-N128 | 126/128 | 125/128 | 125/128 | input unverified, output cap, repetition |
| idle-P32-N32 | 32/32 | 32/32 | 31/32 | output cap |
| idle-P32-N64 | 59/64 | 63/64 | 61/64 | output cap, repetition |
| long-16384 | 0/1 | 0/1 | 0/1 | output cap |
| long-32768 | 1/1 | 0/1 | 0/1 | output cap, repetition |
| long-4096 | 1/1 | 1/1 | 1/1 | matched |
| long-65536 | 0/1 | 0/1 | 0/1 | output cap |
| mixed-32k | 8/9 | 8/9 | 8/9 | capacity only, repetition |
| mixed-original | 9/9 | 9/9 | 9/9 | capacity only, repetition |
| osteady16 | 64/64 | 64/64 | 64/64 | capacity only, repetition |
| osteady8 | 32/32 | 32/32 | 32/32 | capacity only, repetition |
| overload-100k | 0/32 | 32/32 | 0/32 | capacity only, repetition |
| prefix-shared-cold | 16/16 | 16/16 | 16/16 | matched |
| prefix-shared-warm | 16/16 | 16/16 | 16/16 | cache reuse unverified, input unverified, repetition |
| prefix-unique-cold | 16/16 | 16/16 | 16/16 | repetition |
| prefix-unique-warm | 16/16 | 16/16 | 16/16 | cache reuse unverified, input unverified |
| recovery-16k | 0/16 | 16/16 | 4/16 | capacity only, repetition |
| short-P1 | 1/1 | 1/1 | 1/1 | matched |
| short-P16 | 16/16 | 15/16 | 15/16 | output cap |
| short-P32 | 30/32 | 31/32 | 31/32 | output cap |
| short-P4 | 4/4 | 4/4 | 4/4 | matched |
| short-P8 | 8/8 | 7/8 | 8/8 | output cap |
<!-- end -->

## Reading the results

- Prefill is the median of the server's prompt evaluation rates. A dash means the prompt counts could not be separated or verified.
  Concurrent evaluations overlap, so the prefill column describes individual requests.
- Output tok/s divides successful output tokens by wall time from release to the final response. It includes prefill.
  A busy case starts half the slots decoding before the new burst. Its table covers the new burst only.
- TTFT is time from send to the first nonempty text. TPOT divides the interval from first to last text by the retokenized output length minus one.
  Latency is time from send to stream termination. The tables show request medians in milliseconds.
  The table shows p99 gaps for at least 1,000 intervals between stream chunks. A chunk can contain several tokens.
  The CSV includes the interval counts, thresholds and latency percentiles. Small samples cannot establish tail behavior.
- The client checks the input against the tokenizer before sending. Stock reports the prompt count.
  LocalAI often reports zero usage. In that case the audit requires the server's prompt evaluation counts to match the requested lengths as a multiset after warmup.
  This confirms the distribution of lengths, without pairing concurrent log lines to individual requests.
- Each compared request must finish at the exact cap after retokenization. Any positive completion count from the server must also agree.
  Token boundaries can change when decoding and re-encoding text. A mismatch alone does not establish early stopping.
  Incumbents and priming requests must also reach their caps. Warm prefix cases lack independent evidence of reuse.
- The [loop check](../harness/extended/quality.py) flags repeated characters, text fragments or stream pieces.
  It cannot establish correctness. The CSV separates completed responses, exact caps and loop flags.
  If one configuration fails a check, the whole case shows counts only.
- Seven cases always show counts only. Pressure and overload can truncate or reject work.
  Mixed prompts and staggered arrivals can produce different overlaps.
  The CSV records recovery probe time from the end of the burst when a probe succeeds.
  Ollama and Strata have different interfaces and only cover a subset of cases. Their rows show counts only.
