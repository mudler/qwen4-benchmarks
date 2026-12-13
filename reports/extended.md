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

## Limits on comparisons

**Concurrent outputs differ.** On GB10 with APEX I-Balanced v2, LocalAI and stock llama.cpp returned identical text on all nine measured single-stream requests.
With four streams, none of 12 text hashes matched. With eight streams, three of 24 matched.
The tests hold token counts fixed. They do not measure answer quality.

**RTX 5090 timing overlap.** Package extraction ran during the third eight-stream burst of patched llama.cpp.
The table keeps the sample. Concurrent text hashes also differ between stock and patched runs.
See the [RTX 5090 run notes](../harness/extended/rtx5090/README.md#output-checks).

**PolyStrata warmup on RTX 5090.** The 512-token single-stream test showed substantial variation after one warmup.
Measured prompt times fell from 779.3 to 206.4 to 74.2 ms. Treat the median as unstable.
A [separate replay](../data/extended/native/rtx5090-polystrata-warmup.jsonl) still varied from 213.4 to 111.4 to 61.5 ms after 12 earlier requests.
The [native runs](../harness/extended/native/README.md) send token IDs directly.

**Ollama prompt reuse.** The first 16,384-token tests with APEX reused 2,048 prompt tokens.
The tables exclude those runs. [Ollama on RTX 5090](../data/extended/rtx5090/ollama/README.md) reads embeddings on demand.
Ollama allocates 32,768 tokens per stream. The llama.cpp servers share a 32,768-token pool.

## Coverage

LocalAI includes the HTTP frontend and gRPC backend. Patched llama.cpp runs the server directly with LocalAI patches.
The mode `off` disables drafting. The other modes describe memory placement or an engine setting.

| Device | Engine | Weights | Mode | Interface | Valid scenarios |
|---|---|---|---|---|---:|
| GB10 | LocalAI | APEX-I-Balanced-v2 | off | completions | 5/5 |
| GB10 | llama.cpp | APEX-I-Balanced-v2 | off | completions | 5/5 |
| GB10 | Ollama | APEX-I-Balanced-v2 | off | generate | 4/4 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | experts-ram | completions | 1/1 |
| RTX 5090 | llama.cpp | APEX-I-Balanced-v2 | experts-ram | completions | 1/1 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | hc | completions | 3/3 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | index | completions | 1/1 |
| RTX 5090 | Ollama | APEX-I-Balanced-v2 | off | generate | 4/4 |
| RTX 5090 | PolyStrata | APEX-I-Balanced-v2 | off | native | 5/5 |
| RTX 5090 | LocalAI | APEX-I-Balanced-v2 | ple-ram | completions | 3/3 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | ple-ram | completions | 5/5 |
| RTX 5090 | llama.cpp | APEX-I-Balanced-v2 | ple-ram | completions | 5/5 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | stream | completions | 1/1 |
| RTX 5090 | Patched llama.cpp | APEX-I-Balanced-v2 | stream20 | completions | 1/1 |

A scenario pairs one prompt length with one stream count. The denominator counts recorded scenarios.

[GB10 settings](../data/extended/gb10/README.md) cover unified memory and the LocalAI API.

The [RTX 5090 tests](../harness/extended/rtx5090/README.md) run on a 32 GiB GPU with 23 GiB of host RAM.
In `ple-ram`, the per-layer embedding table stays in host memory. The experts fit on the GPU.
The `stream` test limits the expert cache to 16 GiB on the GPU and 4 GiB in host memory.
During each measured burst, the process read 3,198 to 4,075 MiB from storage. Peak swap reached 1,015 MiB.
The `stream20` test uses 20 GiB on the GPU and 3 GiB in host memory. Storage reads ranged from 1,276 to 2,520 MiB per measured request.
Both pilots include disk access and cannot isolate the speed of streaming from RAM.
The `experts-ram` configuration places four expert layers on the CPU.
The `hc` test enables the fused normalization kernel in patch 0097.
The `index` test enables the lightning indexer in patch 0096.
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

## GB10 · APEX-I-Balanced-v2 · off · generate

![Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · generate](../charts/extended/group-02.svg)

![Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · generate](../charts/extended/group-02-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 1,610.34 | 324.91 | 20.71 | 48.29 | 43.15 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 2,236.24 | 1,847.31 | 20.97 | 47.70 | 28.24 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 531.62 | 977.39 | 28.57 | 35.00 | 111.35 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 264.80 | 2,051.16 | 42.75 | 23.39 | 136.49 |

## RTX 5090 · APEX-I-Balanced-v2 · experts-ram · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · experts-ram · completions](../charts/extended/group-03.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 3,588.98 | 162.86 | 7.80 | 128.23 | 110.98 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 3,517.33 | 165.89 | 7.72 | 129.53 | 111.64 |

## RTX 5090 · APEX-I-Balanced-v2 · hc · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · hc · completions](../charts/extended/group-04.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 7,069.28 | 90.48 | 4.10 | 243.92 | 209.48 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,563.99 | 363.20 | 4.22 | 237.17 | 142.42 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,130.79 | 1,371.78 | 4.35 | 230.12 | 66.70 |

## RTX 5090 · APEX-I-Balanced-v2 · index · completions

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,577.72 | 270.24 | 6.90 | 144.89 | 442.32 |

## RTX 5090 · APEX-I-Balanced-v2 · off · generate

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · generate](../charts/extended/group-06.svg)

![Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · generate](../charts/extended/group-06-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Ollama | 512 | 1 | 3/3 | 3/3 | 842.07 | 709.60 | 5.82 | 171.70 | 87.93 |
| Ollama | 4,096 | 1 | 3/3 | 3/3 | 1,148.43 | 3,849.70 | 6.23 | 160.47 | 27.33 |
| Ollama | 512 | 4 | 12/12 | 3/3 | 680.04 | 756.95 | 11.71 | 85.43 | 230.14 |
| Ollama | 512 | 8 | 24/24 | 3/3 | 425.41 | 1,301.23 | 31.14 | 32.13 | 194.30 |

## RTX 5090 · APEX-I-Balanced-v2 · off · native

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · native](../charts/extended/group-07.svg)

![Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · off · native](../charts/extended/group-07-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| PolyStrata | 512 | 1 | 3/3 | 3/3 | 2,480.62 | 214.28 | 4.79 | 208.69 | 155.56 |
| PolyStrata | 4,096 | 1 | 3/3 | 3/3 | 13,057.06 | 320.15 | 4.11 | 243.50 | 148.92 |
| PolyStrata | 16,384 | 1 | 3/3 | 3/3 | 12,390.53 | 1,328.33 | 4.27 | 234.17 | 68.43 |
| PolyStrata | 512 | 4 | 12/12 | 3/3 | 8,491.09 | 290.92 | 8.40 | 119.22 | 377.23 |
| PolyStrata | 512 | 8 | 24/24 | 3/3 | 8,842.86 | 302.04 | 11.05 | 90.55 | 607.16 |

## RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/group-08.svg)

![Throughput and per-stream decode rates for RTX 5090 · APEX-I-Balanced-v2 · ple-ram · completions](../charts/extended/group-08-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| LocalAI | 512 | 1 | 3/3 | 3/3 | 7,143.85 | 91.43 | 4.09 | 244.71 | 209.37 |
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 6,494.08 | 97.97 | 4.11 | 243.54 | 205.93 |
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 5,757.60 | 107.48 | 4.43 | 225.50 | 189.93 |
| LocalAI | 4,096 | 1 | 3/3 | 3/3 | 12,401.97 | 370.79 | 4.21 | 237.29 | 141.26 |
| Patched llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,699.24 | 361.21 | 4.22 | 237.04 | 142.62 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 12,236.66 | 376.34 | 4.59 | 217.69 | 133.36 |
| LocalAI | 16,384 | 1 | 3/3 | 3/3 | 13,690.87 | 1,326.78 | 4.33 | 231.12 | 68.12 |
| Patched llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,694.03 | 1,317.70 | 4.32 | 231.24 | 68.55 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 13,658.94 | 1,321.84 | 4.70 | 212.77 | 66.68 |
| Patched llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,543.87 | 272.15 | 6.91 | 144.70 | 445.23 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 2,536.30 | 270.79 | 7.83 | 127.68 | 405.03 |
| Patched llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,312.83 | 567.61 | 9.43 | 106.16 | 582.98 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 1,382.25 | 556.93 | 11.78 | 84.92 | 496.43 |

## RTX 5090 · APEX-I-Balanced-v2 · stream · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · stream · completions](../charts/extended/group-09.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 196.59 | 2,683.42 | 12.62 | 79.26 | 30.77 |

## RTX 5090 · APEX-I-Balanced-v2 · stream20 · completions

![Prefill and decode rates for RTX 5090 · APEX-I-Balanced-v2 · stream20 · completions](../charts/extended/group-10.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Patched llama.cpp | 512 | 1 | 3/3 | 3/3 | 444.37 | 1,172.43 | 7.16 | 139.70 | 61.49 |
