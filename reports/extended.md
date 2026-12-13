# Qwen4-35B-A3B serving measurements

Each request asks for 128 output tokens. P is the number of simultaneous requests.
The tables separate devices, weights, modes, and interfaces. Compare rows only within a group at the same prompt length and P.
Engine settings and memory placement can still differ within a group.

Each cell shows the median across at least three measured bursts. The charts show the full range.
For P above one, the client first takes the median across requests in each burst.
Total throughput divides all output tokens by burst time, including prefill.
The engine reports prefill time. TTFT measures the wait for the first output. TPOT measures the interval between subsequent tokens.
Lower TTFT and TPOT are better. Higher token rates are better.

A dash marks an unavailable metric or a cell with incomplete or unequal work.
The completed count includes short responses. The valid count requires every request in a burst to pass the work checks.

[Method and replay instructions](../harness/extended/README.md) · [Medians and ranges](../data/extended/summary.csv) · [Request records](../data/extended/)

## Coverage

LocalAI includes the HTTP frontend and gRPC backend. Patched llama.cpp runs the server directly with LocalAI patches.
The mode `off` disables drafting. The other modes describe memory placement or an engine setting.

| Device | Engine | Weights | Mode | Interface | Valid scenarios |
|---|---|---|---|---|---:|
| GB10 | LocalAI | APEX-I-Balanced-v2 | off | completions | 5/5 |
| GB10 | llama.cpp | APEX-I-Balanced-v2 | off | completions | 5/5 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | hc | completions | 3/3 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | ple-ram | completions | 4/4 |
| RTX 5090 | llama.cpp | APEX-I-Balanced-v2 | ple-ram | completions | 4/4 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | stream | completions | 1/1 |

A scenario pairs one prompt length with one stream count. The denominator counts recorded scenarios.

[GB10 settings](../data/extended/gb10/README.md) cover unified memory and the LocalAI API.

The [RTX 5090 tests](../harness/extended/rtx5090/README.md) run on a 32 GiB GPU with 23 GiB of host RAM.
In `ple-ram`, the per-layer embedding table stays in host memory. The experts fit on the GPU.
The `stream` test limits the expert cache to 16 GiB on the GPU and 4 GiB in host memory.
During each measured burst, the process read 3,198 to 4,075 MiB from storage. Peak swap reached 1,015 MiB.
These pilot results include disk access and cannot isolate the speed of streaming from RAM.
The `hc` test enables the fused normalization kernel in patch 0097.
See the [memory samples](../data/extended/rtx5090/memory.csv) and [kernel checks](../data/extended/rtx5090/checks.jsonl).

## GB10 · APEX-I-Balanced-v2 · off · completions

![Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/group-01.svg)

![Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/group-01-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 1,653.69 | 315.51 | 16.07 | 62.22 | 54.29 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,643.55 | 314.19 | 17.29 | 57.85 | 51.11 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 2,311.83 | 1,781.18 | 16.35 | 61.17 | 33.22 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 2,303.66 | 1,785.05 | 17.66 | 56.62 | 31.84 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 2,304.31 | 7,169.76 | 16.73 | 59.76 | 13.76 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,307.92 | 7,162.06 | 17.90 | 55.86 | 13.55 |
| LocalAI | 512 | 4 | 12/12 | 3/3 | 640.93 | 1,071.17 | 28.90 | 34.60 | 108.87 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 583.16 | 1,055.66 | 27.67 | 36.14 | 111.99 |
| LocalAI | 512 | 8 | 24/24 | 3/3 | 294.79 | 2,028.12 | 41.67 | 24.00 | 139.27 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 296.62 | 2,013.41 | 39.68 | 25.20 | 143.46 |

## RTX 5090 · APEX-I-Balanced-v2 · hc · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · hc · completions](../charts/extended/group-02.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 7,069.28 | 90.48 | 4.10 | 243.92 | 209.48 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,563.99 | 363.20 | 4.22 | 237.17 | 142.42 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,130.79 | 1,371.78 | 4.35 | 230.12 | 66.70 |

## RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/group-03.svg)

![Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/group-03-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 6,494.08 | 97.97 | 4.11 | 243.54 | 205.93 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 5,757.60 | 107.48 | 4.43 | 225.50 | 189.93 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,699.24 | 361.21 | 4.22 | 237.04 | 142.62 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,236.66 | 376.34 | 4.59 | 217.69 | 133.36 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,694.03 | 1,317.70 | 4.32 | 231.24 | 68.55 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,658.94 | 1,321.84 | 4.70 | 212.77 | 66.68 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,543.87 | 272.15 | 6.91 | 144.70 | 445.23 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,536.30 | 270.79 | 7.83 | 127.68 | 405.03 |

## RTX 5090 · APEX-I-Balanced-v2 · stream · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · stream · completions](../charts/extended/group-04.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 196.59 | 2,683.42 | 12.62 | 79.26 | 30.77 |
