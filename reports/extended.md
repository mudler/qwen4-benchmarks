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
| GB10 | llama.cpp | APEX-I-Balanced-v2 | off | completions | 5/5 |

A scenario pairs one prompt length with one stream count. The denominator counts recorded scenarios.

## GB10 · APEX-I-Balanced-v2 · off · completions

![Prefill and decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/group-01.svg)

![Throughput and per-stream decode rates for GB10 · APEX-I-Balanced-v2 · off · completions](../charts/extended/group-01-streams.svg)

| Engine | Prompt | P | Completed | Valid bursts | Prefill tok/s | TTFT ms | TPOT ms | Decode tok/s | Total tok/s |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| llama.cpp | 512 | 1 | 3/3 | 3/3 | 1,643.55 | 314.19 | 17.29 | 57.85 | 51.11 |
| llama.cpp | 4,096 | 1 | 3/3 | 3/3 | 2,303.66 | 1,785.05 | 17.66 | 56.62 | 31.84 |
| llama.cpp | 16,384 | 1 | 3/3 | 3/3 | 2,307.92 | 7,162.06 | 17.90 | 55.86 | 13.55 |
| llama.cpp | 512 | 4 | 12/12 | 3/3 | 583.16 | 1,055.66 | 27.67 | 36.14 | 111.99 |
| llama.cpp | 512 | 8 | 24/24 | 3/3 | 296.62 | 2,013.41 | 39.68 | 25.20 | 143.46 |
