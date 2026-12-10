# Method

> **SMOKE PHASE. One rep per cell (n=1). These are measurements, not conclusions: do not read any row or chart as a ranking of engines.**

## Scope of this phase

The smoke phase runs every cell once per engine and run (rep 0 of the plan). It checks the harness and the settings. It gives one value per cell, so it cannot show noise. The planned full phase repeats each cell three times, one rep per job, with the arm order rotated.

The plan has more arms than this phase ran (stock with matched drafting limits, LocalAI with paging off, and LocalAI batch and prefill-budget arms). They were not run. `data/plan.json` keeps only the rows of this phase.

## Machine and model

One NVIDIA GB10 (DGX Spark class) with 128 GB unified memory. Each job had the machine to itself. Host memory is shared by the CPU and the GPU. A guard in the job script kills the servers if available memory falls under 12 GiB.

The model is the Qwen4-35B-A3B APEX I-Balanced v2 GGUF. The drafter of the DFlash2 run is a BF16 GGUF. Strata uses a native pack of the Balanced weights, a separate Q8_0 GGUF with the per-layer embeddings, and its own MTP pack. Strata therefore does not load the same file as the other three engines. Hashes are in the [README](../README.md#engine-versions-and-file-hashes).

## Fairness rules

1. **Same input.** Every engine gets the same prompt text. Token counts are made with the model tokenizer (`tokenizer.json`), the same for all engines.
2. **Same sampling.** Temperature 0, seed 1, fixed output cap, `ignore_eos` on, prompt cache off (on only for prefix cells). Ollama has no `ignore_eos`, so its output can stop early.
3. **Same file, checked.** The job hashes the model, the drafter and the binaries before it starts and stops on a mismatch (exit code 3).
4. **Same KV layout.** Stock llama.cpp runs with `--kv-unified` so that its context pool is shared like the LocalAI pool. The harness reads the effective slot count and context per slot from the server log and warns if they differ from the request.
5. **Equal work is labelled, not assumed.** A cell is comparable only if all engines completed all requests, reached the output cap, and the server confirmed the input length. Otherwise it is labelled `unequal work`. Capacity-only cells and native-interface cells are never compared by speed.
6. **The first request is a warmup.** It is not scored. Only the trace phase counts.
7. **One server per run.** A fresh server starts for each run and context. If the planned slot count does not start, the harness tries a smaller count and records it. Cells that need more slots are then `n/s` (not supported).
8. **Failures are shown.** A server that does not start gives `failed` rows with the reason. Nothing is retried and nothing is replaced with a result from another context.
9. **Counts, not only percentiles.** The harness stores counts of chunk gaps over 100, 150, 200 and 400 ms.
10. **Text identity is checked.** The text of each drafting run is compared with the no-drafting run of the same engine, cell and context.

## Cells

| Family | Cells | What it asks |
|---|---|---|
| short | `short-P1`, `P4`, `P8`, `P16`, `P32` | P simultaneous requests, 128 tokens in, 128 out, into P slots |
| idle, busy | `idle-P16-N16` to `idle-P32-N128`, `busy-...` | N requests arrive at once on an idle server, or on a server where half the slots already decode |
| long | `long-4096` to `long-65536` | one request alone, 256 output tokens: prefill speed, TTFT, decode |
| longctx | `longctx-100k` and similar | one request with a prompt that fills about 76% of the context, 128 output tokens |
| 4k-fit | `4k-fit-P1`, `P16`, `P32` | 4K prompts, pool large enough |
| prefix | `prefix-{shared,unique}-{cold,warm}` | prefix cache |
| capacity-only | `4k-pressure`, `overload`, `recovery`, `mixed-*`, `osteady*` | pool smaller than the offered work, or mixed long and short traffic. Engines do unequal work: counts only |
| 1M block | `short-P1`, `longctx-900k`, `longctx-turn2` | one slot, a 900,000-token prompt, then a second turn on the same prompt |

The scaled pressure cells (`4k-pressure-P32`, `overload-100k`, `recovery-16k`) have one version per context (`-c128k` and so on). Their prompts and request counts are scaled to the pool of that context.

## Metric definitions

| Metric | Definition | Valid for |
|---|---|---|
| End-to-end tok/s | successful output tokens over the wall time from release of the burst to the last response; output tokens are counted by tokenizing the streamed text | cells where all requests completed; includes the prefill wait, so a slow first token lowers it |
| Decode tok/s per stream | 1000 / median interval time per output token (first to last chunk) | any cell with at least 2 chunks |
| TTFT | send time to first non-empty streamed text, client side | all HTTP cells |
| Prefill tok/s | prompt tokens over the server-reported prompt evaluation time | cells with one request alone (`long-*`, `longctx-*`, `short-P1`). For cells with several requests the harness takes one log line and the value is not meaningful. |
| Acceptance rate | accepted over drafted tokens. Stock llama.cpp and Ollama give counts per request. LocalAI is read from the server log. | MTP and DFlash2 runs; sources differ, so not comparable between engines |
| Peak host memory | highest `MemTotal - MemAvailable` sampled during a cell | whole machine, not one process |

## Engine settings

Placeholders: `POOL` is the total KV pool in tokens, `SLOTS` the parallel slots. They depend on the context.

| Context | stock and LocalAI pool | stock and LocalAI slots | Ollama slots | Strata slots |
|---|---|---|---|---|
| 128k | 262,144 | 32 (16 when the 32-slot server did not start) | 6 | 8 |
| 256k | 524,288 | 16 | 4 | 4 |
| 512k | 524,288 | 16 | 2 | 2 |
| 1M | 1,048,576 | 1 | 1 | 1 |

The values come from a stepped memory test of the stock server. The Ollama and Strata values were not measured and the harness tries smaller counts when a server does not start. The slots that did start are in [data/servers.csv](../data/servers.csv) and in each report.

**Stock llama.cpp** (`llama-server`, one process per run):

```
llama-server -m MODEL.gguf -ngl 99 -fa on --kv-unified -b 2048 -ub 2048 -c POOL -np SLOTS --jinja --no-webui -s 1
  no drafting: (nothing added)
  MTP:         --spec-type draft-mtp
  DFlash2:     -md DRAFTER.gguf --spec-type draft-dflash2 --spec-draft-n-max 7
```

**LocalAI** (the frontend with its llama.cpp backend; the model file is a YAML):

```
context_size: POOL          # the unified pool
parameters: {model: MODEL.gguf, batch: 2048, temperature: 0, top_k: 1}
options:
  - use_jinja:true
  - parallel:SLOTS
  - ubatch:2048
  - cache_ram:4096
  - spec_type:none | draft-mtp | draft-dflash2   # DFlash2 also: spec_n_max:7 and draft_model: DRAFTER.gguf
  - paged_preempt:true       # arm "localai-paged-on"
```

**Ollama**: `OLLAMA_NUM_PARALLEL=SLOTS`, `OLLAMA_CONTEXT_LENGTH=ctx`, f16 KV cache, flash attention on, keep-alive forever. A Modelfile sets `num_ctx`, `num_batch 2048`, temperature 0 and seed 1. Each request sets `num_predict`, `num_ctx`, `num_batch`, `raw: true`, `truncate: false`, `shift: false` and `draft_num_predict` (0 for no drafting, 4 for MTP). Ollama has no DFlash2 run. Ollama gives each slot its own context, so its pool is `SLOTS x ctx`.

**Strata** (`strata-q4-lite --serve`, token IDs over a line protocol, no HTTP):

```
strata-q4-lite --native BALANCED.strata --ple-gguf PLE.gguf --max-context CTX --batch SLOTS
  no drafting: --serve
  MTP:         --mtp MTP.strata --spec 4 --serve
```

Strata drafts only for a single stream. Its times are measured at the native line protocol, not over HTTP. Its speed is therefore not compared with the HTTP engines.

## What is not published here

The base trace files of the short, burst and mixed cells and the long-prompt workloads are not part of this repository yet. `harness/make_workload.py` builds the long prompts from the Python standard library text with the model tokenizer; the corpus hash is recorded with the workload.
