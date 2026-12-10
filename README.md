# Qwen4-35B-A3B serving benchmark: smoke phase

> **SMOKE PHASE. One rep per cell (n=1). These are measurements, not conclusions: do not read any row or chart as a ranking of engines.**
>
> Status: in progress. 128k and 256k are complete for stock llama.cpp, LocalAI, Ollama and Strata. 512k has stock llama.cpp only so far; LocalAI, Ollama and Strata at 512k and the 1M block are pending.
>
> Last update: 2026-12-10 18:00Z. This repository replaces the results of the first campaign (6 and 7 December 2026). Nothing from that campaign is kept.

This repository holds the data, the harness and the reports of a serving benchmark of one model on one machine, run with four engines. The phase published now is a **smoke phase**: every cell ran once (1 rep, n=1). Its purpose is to check that the harness, the engines and the settings work. It is not yet a result. The full phase will run each cell three times.

Because each number is one measurement, this page does not say that one engine is faster than another. It lists what was measured. Cells that failed a sanity check are listed in [known issues](reports/known-issues.md) and are not charted.

## What was measured

- **Model:** Qwen4-35B-A3B, the APEX I-Balanced v2 quantization (GGUF, 38,006,269,984 bytes). Strata ran its own native pack of the same model (see below).
- **Machine:** one NVIDIA GB10 (DGX Spark class), 128 GB unified memory, Linux aarch64, CUDA 13.0. One job at a time owned the machine.
- **Engines:** stock llama.cpp, LocalAI, Ollama and Strata.
- **Runs:** `no drafting`; `MTP` (the multi-token-prediction head of the model); `DFlash2` (a separate drafter model). Strata has no DFlash2 pack, so that run is not supported.
- **Contexts:** the largest request the server accepts: 128k, 256k and 512k tokens, then a 1M block (one slot, one very long prompt).
- **Cells:** short requests at 1 to 32 simultaneous streams, bursts on an idle and a busy server, single long prompts, prefix-cache cells, and capacity-only cells where the engines do unequal work. The list and the rules are in [method](reports/method.md).

## How

One harness drives all four engines with the same prompts, temperature 0, seed 1 and a fixed output length. It starts a fresh server per run, checks file hashes before every job, and stops on a mismatch. Memory is sampled every 2 seconds. The [harness README](harness/README.md) has the details. The fairness rules and the engine settings of each run are in [method](reports/method.md).

Metrics are named for what they measure:

- **End-to-end tok/s**: output tokens divided by the wall time of the burst. The wall time includes waiting for the prefill.
- **Decode tok/s per stream**: 1000 divided by the median time per output token. It excludes the prefill wait.
- **TTFT**: time from sending a request to the first streamed text.
- **Prefill tok/s**: the prompt speed that the server reports. It is valid only when one request runs alone.
- **Capacity-only cells**: only completed over offered requests are shown.

## Engine versions and file hashes

| Item | Version | SHA-256 |
|---|---|---|
| Model GGUF (APEX I-Balanced v2, 38,006,269,984 bytes) | Qwen4-35B-A3B | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| DFlash2 drafter GGUF (BF16, 801,484,128 bytes) | | `33a8191b14f7c9160c94246b6c59203a2974bfc91dd64c3eb282af656e614603` |
| stock llama-server | llama.cpp commit 882eca0e008e73a3f475e86416c10d59c6c0ca90, unpatched; CUDA 13.0, arch 121a | `610740822c9aa10df9b3a8e1cab06d199217d82b3001de4f16ed65d8ba1a5e2d` |
| LocalAI frontend `local-ai` | master 2f622ad606f7e1ca49be02b6cd4d99d43051ea48, Go 1.26.0, tags `nosqlite,purego_utp` | `dc36e1359f434952781e1686c8a168eaa5be4b7f58d3e308e3f48330068bd902` |
| LocalAI llama.cpp backend `grpc-server` | same llama.cpp pin plus a 43-patch series, CUDA 13.0, arch 121a | `d9032e9a8662806cbe3ff55ccadd4d2002f92751e1641db2cb9d1c5e7efd44ae` |
| Ollama | 0.40.21 (release tarball sha256 `3c1ea88ea926ff2996ded5d2062a4fca3cccde198b2b3997603b10d121a8be67`) | `2d40f7c94b5c2ece516323d281e1e33374017306260a3610b9a735a927a8376a` |
| Strata `strata-q4-lite` | 0.1.77 | `1fda839f585030ef830d86724f16b7345aeb55144396feb1db9f827205be18f0` |
| Strata native pack (Balanced) (22,636,199,936 bytes) | | `8f2ee55fe78b42653909e2d21caa8a120e7e9cf055b4af30506b2beca1340be7` |
| Strata PLE GGUF (Q8_0) (21,760,423,792 bytes) | | `d40e5a44c5859d1a9c215c219feb1108d212898f8f3b74565703e3147d7bbf56` |
| Strata MTP pack (375,226,368 bytes) | | `a88c15d27b271bb379ff03755c49bea761d5c17ec55ddb0b3ef36e1a3eebcbc2` |

All other hashes, sizes and the version output of each job are in [data/preflight.json](data/preflight.json). Every job checked them before it started.

## Progress

Cell rows per context, engine and run. `pending` means the job has not run yet.

| context | engine, run | ok | not supported | failed to start | pending |
|---|---|---:|---:|---:|---:|
| 128k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 128k | stock llama.cpp, MTP | 27 | 8 | 1 | 0 |
| 128k | stock llama.cpp, DFlash2 | 36 | 0 | 0 | 0 |
| 128k | LocalAI, no drafting | 6 | 0 | 0 | 0 |
| 128k | LocalAI, MTP | 27 | 8 | 1 | 0 |
| 128k | LocalAI, DFlash2 | 36 | 0 | 0 | 0 |
| 128k | Ollama, no drafting | 5 | 1 | 0 | 0 |
| 128k | Ollama, MTP | 8 | 28 | 0 | 0 |
| 128k | Strata (native), no drafting | 5 | 1 | 0 | 0 |
| 128k | Strata (native), MTP | 7 | 27 | 0 | 0 |
| 128k | Strata (native), DFlash2 | 0 | 36 | 0 | 0 |
| 256k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 256k | stock llama.cpp, MTP | 10 | 23 | 2 | 0 |
| 256k | stock llama.cpp, DFlash2 | 27 | 8 | 0 | 0 |
| 256k | LocalAI, no drafting | 6 | 0 | 0 | 0 |
| 256k | LocalAI, MTP | 10 | 23 | 2 | 0 |
| 256k | LocalAI, DFlash2 | 27 | 8 | 0 | 0 |
| 256k | Ollama, no drafting | 5 | 1 | 0 | 0 |
| 256k | Ollama, MTP | 8 | 27 | 0 | 0 |
| 256k | Strata (native), no drafting | 5 | 1 | 0 | 0 |
| 256k | Strata (native), MTP | 7 | 27 | 0 | 0 |
| 256k | Strata (native), DFlash2 | 0 | 35 | 0 | 0 |
| 512k | stock llama.cpp, no drafting | 6 | 0 | 0 | 0 |
| 512k | stock llama.cpp, MTP | 10 | 23 | 2 | 0 |
| 512k | stock llama.cpp, DFlash2 | 27 | 8 | 0 | 0 |
| 512k | LocalAI, no drafting | 0 | 0 | 0 | 6 |
| 512k | LocalAI, MTP | 0 | 8 | 0 | 27 |
| 512k | LocalAI, DFlash2 | 0 | 8 | 0 | 27 |
| 512k | Ollama, no drafting | 0 | 2 | 0 | 4 |
| 512k | Ollama, MTP | 0 | 28 | 0 | 7 |
| 512k | Strata (native), no drafting | 0 | 2 | 0 | 4 |
| 512k | Strata (native), MTP | 0 | 28 | 0 | 7 |
| 512k | Strata (native), DFlash2 | 0 | 35 | 0 | 0 |
| 1m | stock llama.cpp, MTP | 0 | 0 | 0 | 3 |
| 1m | stock llama.cpp, DFlash2 | 0 | 0 | 0 | 3 |
| 1m | LocalAI, MTP | 0 | 0 | 0 | 3 |
| 1m | LocalAI, DFlash2 | 0 | 0 | 0 | 3 |
| 1m | Ollama, MTP | 0 | 0 | 0 | 3 |
| 1m | Strata (native), MTP | 0 | 0 | 0 | 3 |


Job list with exit codes and peak memory: [data/jobs.csv](data/jobs.csv). Server settings that were started: [data/servers.csv](data/servers.csv).

## Numbers so far (n=1)

Short requests, 128 tokens in and 128 out. The values are single measurements. A dagger marks a suspect cell (see [known issues](reports/known-issues.md)). Do not read rows of different engines as a result: the cells differ in interface, output length and slot count.

#### Context 128k

| engine, run | P1 end-to-end tok/s | P1 decode tok/s | P1 TTFT ms | P16 end-to-end tok/s | P16 decode tok/s per stream | P16 TTFT ms |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 42.7 | 58.7 | 838 | 219.4 | 15.9 | 1351 |
| stock llama.cpp, MTP | 49.8 | 66.2 | 650 | 194.1‡ | 16.3‡ | 1314‡ |
| stock llama.cpp, DFlash2 | 44.6 | 54.8 | 552 | 101.8 | 8.4 | 1554 |
| LocalAI, no drafting | 56.2 | 61.5 | 214 | 211.8 | 15.2 | 1235 |
| LocalAI, MTP | 57.0 | 62.9 | 227 | 205.6 | 14.9 | 1351 |
| LocalAI, DFlash2 | 53.5 | 58.4 | 216 | 130.6 | 9.9 | 1414 |
| Ollama, no drafting | 1.3† | 56.4† | 96440† | n/s | n/s | n/s |
| Ollama, MTP | 1.8† | 67.1† | 68543† | n/s | n/s | n/s |
| Strata (native), no drafting | 48.6 | 51.0 | 146 | n/s | n/s | n/s |
| Strata (native), MTP | 54.4 | 57.8 | 154 | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

#### Context 256k

| engine, run | P1 end-to-end tok/s | P1 decode tok/s | P1 TTFT ms | P16 end-to-end tok/s | P16 decode tok/s per stream | P16 TTFT ms |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 39.5 | 57.1 | 1017 | 215.7 | 15.5 | 1279 |
| stock llama.cpp, MTP | 49.0 | 65.1 | 663 | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 40.6 | 53.0 | 758 | 97.7 | 7.9 | 1395 |
| LocalAI, no drafting | 55.7 | 60.6 | 199 | 216.9 | 15.7 | 1345 |
| LocalAI, MTP | 54.9 | 60.2 | 223 | n/s | n/s | n/s |
| LocalAI, DFlash2 | 52.7 | 57.5 | 221 | 126.9 | 9.8 | 1511 |
| Ollama, no drafting | 1.3† | 57.0† | 95663† | n/s | n/s | n/s |
| Ollama, MTP | 1.8† | 64.4† | 68635† | n/s | n/s | n/s |
| Strata (native), no drafting | 48.1 | 50.6 | 151 | n/s | n/s | n/s |
| Strata (native), MTP | 54.3 | 57.6 | 152 | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |

#### Context 512k

| engine, run | P1 end-to-end tok/s | P1 decode tok/s | P1 TTFT ms | P16 end-to-end tok/s | P16 decode tok/s per stream | P16 TTFT ms |
|---|---:|---:|---:|---:|---:|---:|
| stock llama.cpp, no drafting | 39.8 | 57.3 | 1003 | 218.6 | 15.6 | 1235 |
| stock llama.cpp, MTP | 50.1 | 66.1 | 632 | n/s | n/s | n/s |
| stock llama.cpp, DFlash2 | 42.3 | 53.8 | 665 | 108.9 | 8.9 | 1756 |
| LocalAI, no drafting | pending | pending | pending | pending | pending | pending |
| LocalAI, MTP | pending | pending | pending | pending | pending | pending |
| LocalAI, DFlash2 | pending | pending | pending | pending | pending | pending |
| Ollama, no drafting | pending | pending | pending | n/s | n/s | n/s |
| Ollama, MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), no drafting | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), MTP | pending | pending | pending | n/s | n/s | n/s |
| Strata (native), DFlash2 | n/s | n/s | n/s | n/s | n/s | n/s |



### Charts

Charts exclude suspect cells and the native-interface engine. Every chart carries the smoke banner.

![End-to-end throughput, 128k](charts/throughput-128k.svg)
![Decode speed per stream, 128k](charts/decode-128k.svg)
![Time to first token, 128k](charts/ttft-128k.svg)
![Prefill speed, 128k](charts/prefill-128k.svg)
![Capacity-only cells, 128k](charts/capacity-128k.svg)

![End-to-end throughput, 256k](charts/throughput-256k.svg)
![Decode speed per stream, 256k](charts/decode-256k.svg)
![Time to first token, 256k](charts/ttft-256k.svg)
![Prefill speed, 256k](charts/prefill-256k.svg)
![Capacity-only cells, 256k](charts/capacity-256k.svg)

More charts for larger contexts: [capacity-512k.svg](charts/capacity-512k.svg), [decode-512k.svg](charts/decode-512k.svg), [prefill-512k.svg](charts/prefill-512k.svg), [throughput-512k.svg](charts/throughput-512k.svg), [ttft-512k.svg](charts/ttft-512k.svg)


Peak host memory against context (unified memory):

![memory against context](charts/memory-vs-context.svg)

## Reports and data

- [128k](reports/128k.md) | [256k](reports/256k.md) | [512k](reports/512k.md) | [1M](reports/1m.md)
- [Method and fairness rules](reports/method.md)
- [Known issues and suspect cells](reports/known-issues.md)
- [data/](data/): `summary_cells.csv` (one row per cell, engine and run), `summary_reps.csv` (one row per planned row), `exactness.csv`, `suspects.csv`, `plan.json`, `jobs.csv`, `servers.csv`, `preflight.json`.
- [charts/](charts/): SVG charts, one per family and context.
- [harness/](harness/): the code that produced the data. `python3 harness/aggregate.py` builds the CSV files and `python3 harness/charts.py` the charts.
