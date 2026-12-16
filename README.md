# How fast do inference engines serve Qwen4?

Serving speed and capacity of Qwen4-35B-A3B on several inference engines, LocalAI among them, measured on NVIDIA GB10, Thor and RTX 5090. The full report is [reports/release.md](reports/release.md). The website is in [docs/](docs/).

**Contents:** every folder and file, with its status, is listed in [docs/CONTENTS.md](docs/CONTENTS.md).

On RTX 5090, LocalAI decoded **225.68 tokens/s** on one APEX stream, compared with **184.43** on v5.2.0.

Including model load, the first text arrived after **27.04 s**, compared with **24.63 s** on the release.

The two builds returned identical text for **0 of 6** warm requests.

## LocalAI since v5.2.0

Measured 15 December 2026, 16 December 2026 · LocalAI API and backend [16714e5e](https://github.com/mudler/LocalAI/commit/16714e5e468e4a9b4dcd6c42c61d0067e1afc57b) · llama.cpp [467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb)

| GPU | Streams | v5.2.0 | 16714e5e | Change |
|---|---:|---:|---:|---:|
| RTX 5090 | 1 | 184.43 | 225.68 | **+22.4%** |
| RTX 5090 | 4 | 218.84 | 260.12 | **+18.9%** |
| RTX 5090 | 8 | 326.66 | 291.42 | **-10.8%** |
| GB10 | 1 | 81.73 | 88.36 | **+8.1%** |
| GB10 | 4 | 103.36 | 122.90 | **+18.9%** |
| GB10 | 8 | 129.26 | 147.63 | **+14.2%** |
| Thor | 1 | 60.32 | 74.46 | **+23.4%** |
| Thor | 4 | 77.36 | 103.00 | **+33.1%** |
| Thor | 8 | 92.29 | 106.41 | **+15.3%** |

RTX 5090 2026-12-16 · GB10 2026-12-15 · Thor 2026-12-15

APEX · 512 input and 128 output tokens per stream. One stream shows warm decode in tokens/s. Four and eight show total tokens/s including prefill.

Both builds choose drafting and placement automatically. [Cold starts, latency, and settings](reports/release.md)

## Engine comparison

LocalAI chooses drafting automatically. The other engines ran separately with drafting off or multi-token prediction (MTP) explicitly enabled. Their results were reported on 14 December 2026. Compare matching weights, interfaces, and memory placement. Native engines receive token IDs. HTTP servers process text.

Other builds · llama.cpp d6affb53, Ollama v0.40.21, PolyStrata v0.2.20-poly.14, Strata v0.2.29, and Basalt v0.7.3. Basalt does not support Thor.

The stream columns use 512 input and 128 output tokens per request. All rates show warm medians in tokens/s.
Prefill divides 4,096 or 16,384 input tokens by the engine’s reported prompt time for one stream.
Engine timers can cover different work. Time to first text uses the client clock.
One stream measures decode after the first token. Four and eight streams measure total output including prefill.
The other engines reported no cached tokens in their long-prompt runs.
A dash means no verified measurement. Pending means the current LocalAI comparison lacks two complete launch pairs.
Cached prompts reuse earlier work. See the [release measurements](reports/release.md) for evaluated token counts.

### RTX 5090

| Engine | Interface | Weights | Drafting | One stream | Four streams | Eight streams | 4K prefill | 16K prefill |
|---|---|---|---|---:|---:|---:|---:|---:|
| LocalAI | Completions | APEX | Auto | 225.68 | 260.12 | 291.42 | 949.53 | 1,696.82 |
| llama.cpp | Completions | APEX | Off | 225.05 | 404.83 | 501.69 | 11,862.94 | 13,643.31 |
| llama.cpp | Completions | APEX | MTP | 341.93 | 433.13 | 470.08 | 11,730.37 | 12,234.53 |
| Ollama | Generate | APEX | Off | 171.06 | 201.60 | 172.39 | 957.32 | 1,547.66 |
| Ollama | Generate | APEX | MTP | 177.52 | 236.17 | 85.59 | 890.35 | 1,458.82 |
| PolyStrata | Native | APEX | Off | 143.28 | 348.87 | 553.57 | 6,732.41 | 8,817.61 |
| PolyStrata | Native | APEX | MTP | 169.10 | 303.90 | 518.66 | 11,696.17 | 12,484.00 |
| Strata | Native | Balanced | Off | 165.93 | 236.22 | 253.47 | 929.96 | 2,161.85 |
| Strata | Native | Balanced | MTP | 196.98 | — | — | 913.29 | 2,036.87 |
| Basalt | Native | NVFP4 | Off | 333.33 | 606.09 | 815.97 | Excluded | 41,083.25 |
| Basalt | Native | NVFP4 | MTP | 517.95 | 669.55 | 816.33 | Excluded | 40,305.04 |

<details><summary>GB10</summary>

| Engine | Interface | Weights | Drafting | One stream | Four streams | Eight streams | 4K prefill | 16K prefill |
|---|---|---|---|---:|---:|---:|---:|---:|
| LocalAI | Completions | APEX | Auto | 88.36 | 122.90 | 147.63 | 2,266.33 | 2,264.57 |
| llama.cpp | Completions | APEX | Off | 58.19 | 110.63 | 138.49 | 2,285.88 | 2,336.44 |
| llama.cpp | Completions | APEX | MTP | 83.86 | 124.53 | 142.53 | 2,127.39 | 2,124.27 |
| Ollama | Generate | APEX | Off | 57.18 | 111.16 | 135.82 | Excluded | 2,287.69 |
| Ollama | Generate | APEX | MTP | 84.15 | 77.75 | 133.36 | Excluded | 2,100.84 |
| PolyStrata | Native | APEX | Off | 56.12 | 104.92 | 140.02 | 2,526.99 | 2,575.45 |
| PolyStrata | Native | APEX | MTP | 90.26 | 124.70 | 154.09 | 2,552.34 | 2,553.50 |
| Strata | Native | Balanced | Off | 53.77 | 87.20 | 86.24 | 1,627.08 | 1,580.84 |
| Strata | Native | Balanced | MTP | 76.32 | — | — | 1,389.23 | 1,307.51 |
| Basalt | Native | NVFP4 | Off | 58.73 | 110.96 | 153.10 | Excluded | 7,208.41 |
| Basalt | Native | NVFP4 | MTP | 102.61 | 135.56 | 169.44 | Excluded | 7,063.90 |

</details>

<details><summary>Thor</summary>

| Engine | Interface | Weights | Drafting | One stream | Four streams | Eight streams | 4K prefill | 16K prefill |
|---|---|---|---|---:|---:|---:|---:|---:|
| LocalAI | Completions | APEX | Auto | 74.46 | 103.00 | 106.41 | 1,370.61 | 1,354.67 |
| llama.cpp | Completions | APEX | Off | 49.39 | 80.60 | 94.20 | 1,150.27 | 1,164.30 |
| llama.cpp | Completions | APEX | MTP | 70.92 | 96.52 | 96.16 | 1,216.27 | 1,204.01 |
| Ollama | Generate | APEX | Off | 48.79 | 82.71 | 97.97 | Excluded | 1,204.33 |
| Ollama | Generate | APEX | MTP | 76.74 | 94.83 | 91.83 | Excluded | 1,082.23 |
| PolyStrata | Native | APEX | Off | 53.03 | 84.36 | 104.39 | 1,233.85 | 1,210.39 |
| PolyStrata | Native | APEX | MTP | 74.60 | 95.46 | 102.04 | 1,229.44 | 1,200.86 |
| Strata | Native | Balanced | Off | 41.56 | 54.95 | 57.35 | 901.83 | 894.00 |
| Strata | Native | Balanced | MTP | 41.93 | — | — | 774.04 | 735.56 |
| Basalt | Native | — | Off | — | — | — | — | — |
| Basalt | Native | — | MTP | — | — | — | — | — |

</details>

[Release measurements](data/release/) · [Reproduce the comparison](harness/release/) · [Build the interactive report](harness/site/)

<a name="report-guide"></a>

## Reference

Earlier LocalAI builds, engine controls, and individual experiments use separate settings.

### Serving and drafting

The drafting replay and the earlier serving tests use separate runs. Each requests 128 output tokens per stream.

[Drafting by GPU and engine](reports/drafting.md) · [Prompt lengths and concurrent requests](reports/extended.md) · [Paged serving under 35 workloads](reports/paged.md) · [Weights and embedding formats](reports/quantization.md) · [Basalt and LocalAI on long prompts](reports/basalt.md) · [DFlash2 on GB10](reports/dflash2-drafting.md)

### Long context on GB10

These historical tests ran once per setting. The engines used different context limits and slot counts. Use completed request counts when engines did unequal work.

[128K workload](reports/128k.md) · [256K workload](reports/256k.md) · [512K workload](reports/512k.md) · [1M workload](reports/1m.md) · [Smoke tests and build hashes](reports/history.md) · [Server settings](reports/settings.md) · [Test method](reports/method.md) · [Known issues](reports/known-issues.md)

### Advanced experiments

These tests examine changes to specific backend operations. The results apply to the listed builds and hardware.

[Direct packing on RTX PRO 6000](reports/pro6000.md) · [Q5_K down projection on RTX 5090](reports/q5-down.md) · [CUDA kernels and launch counts](reports/cuda-dec14.md) · [Routed experts](reports/experts.md) · [Direct packing on GB10](reports/gb10-direct.md) · [GB10 routing checks](reports/gb10-holdout.md) · [Direct packing on RTX 5090](reports/rtx5090-direct.md)

[Request records](data/) · [Charts](charts/) · [Reproduce a run](harness/)

<details>
<summary>Previous README sections</summary>

<a name="rtx-5090"></a>[RTX 5090](reports/extended.md#rtx-5090)

<a name="rtx-5090-drafting-at-one-four-and-eight-streams"></a>[RTX 5090 drafting at one, four and eight streams](reports/extended.md#rtx-5090-drafting-at-one-four-and-eight-streams)

<a name="rtx-5090-single-stream-decode-with-and-without-drafting"></a>[RTX 5090 single-stream decode with and without drafting](reports/extended.md#rtx-5090-single-stream-decode-with-and-without-drafting)

<a name="rtx-5090-apex-and-native-packs"></a>[RTX 5090 APEX and native packs](reports/extended.md#rtx-5090-apex-and-native-packs)

<a name="rtx-5090-q8_0"></a>[RTX 5090 Q8_0](reports/extended.md#rtx-5090-q8_0)

<a name="rtx-5090-nvfp4-gguf"></a>[RTX 5090 NVFP4-GGUF](reports/extended.md#rtx-5090-nvfp4-gguf)

<a name="gb10"></a>[GB10](reports/extended.md#gb10)

<a name="gb10-drafting-at-one-four-and-eight-streams"></a>[GB10 drafting at one, four and eight streams](reports/extended.md#gb10-drafting-at-one-four-and-eight-streams)

<a name="gb10-single-stream-decode-with-and-without-drafting"></a>[GB10 single-stream decode with and without drafting](reports/extended.md#gb10-single-stream-decode-with-and-without-drafting)

<a name="gb10-apex-and-native-packs"></a>[GB10 APEX and native packs](reports/extended.md#gb10-apex-and-native-packs)

<a name="gb10-q8_0"></a>[GB10 Q8_0](reports/extended.md#gb10-q8_0)

<a name="gb10-nvfp4-gguf"></a>[GB10 NVFP4-GGUF](reports/extended.md#gb10-nvfp4-gguf)

<a name="thor"></a>[Thor](reports/extended.md#thor)

<a name="thor-drafting-at-one-four-and-eight-streams"></a>[Thor drafting at one, four and eight streams](reports/extended.md#thor-drafting-at-one-four-and-eight-streams)

<a name="thor-apex-and-native-packs"></a>[Thor APEX and native packs](reports/extended.md#thor-apex-and-native-packs)

<a name="thor-q8_0"></a>[Thor Q8_0](reports/extended.md#thor-q8_0)

<a name="thor-nvfp4-gguf"></a>[Thor NVFP4-GGUF](reports/extended.md#thor-nvfp4-gguf)

<a name="historical-gb10-smoke-tests"></a>[Historical GB10 smoke tests](reports/history.md#historical-gb10-smoke-tests)

<a name="in-plain-words"></a>[In plain words](reports/history.md#in-plain-words)

<a name="separate-measurement-dflash2-drafting-limits"></a>[Separate measurement: DFlash2 drafting limits](reports/history.md#separate-measurement-dflash2-drafting-limits)

<a name="glossary"></a>[Glossary](reports/history.md#glossary)

<a name="headline-charts-128k-context-n1"></a>[Headline charts (128k context, n=1)](reports/history.md#headline-charts-128k-context-n1)

<a name="headline-speed-decode-only-next-to-end-to-end"></a>[Headline speed: decode-only next to end-to-end](reports/history.md#headline-speed-decode-only-next-to-end-to-end)

<a name="context-128k"></a>[Context 128k](reports/history.md#context-128k)

<a name="context-256k"></a>[Context 256k](reports/history.md#context-256k)

<a name="context-512k"></a>[Context 512k](reports/history.md#context-512k)

<a name="high-load-and-paged-serving"></a>[High load and paged serving](reports/history.md#high-load-and-paged-serving)

<a name="context-128k-1"></a>[Context 128k](reports/history.md#context-128k-1)

<a name="capacity-only-cells-counts-and-latency-only-no-toks"></a>[Capacity-only cells (counts and latency only, no tok/s)](reports/history.md#capacity-only-cells-counts-and-latency-only-no-toks)

<a name="bursts-on-a-busy-server-half-the-slots-already-decoding"></a>[Bursts on a busy server (half the slots already decoding)](reports/history.md#bursts-on-a-busy-server-half-the-slots-already-decoding)

<a name="context-256k-1"></a>[Context 256k](reports/history.md#context-256k-1)

<a name="capacity-only-cells-counts-and-latency-only-no-toks-1"></a>[Capacity-only cells (counts and latency only, no tok/s)](reports/history.md#capacity-only-cells-counts-and-latency-only-no-toks-1)

<a name="bursts-on-a-busy-server-half-the-slots-already-decoding-1"></a>[Bursts on a busy server (half the slots already decoding)](reports/history.md#bursts-on-a-busy-server-half-the-slots-already-decoding-1)

<a name="context-512k-1"></a>[Context 512k](reports/history.md#context-512k-1)

<a name="capacity-only-cells-counts-and-latency-only-no-toks-2"></a>[Capacity-only cells (counts and latency only, no tok/s)](reports/history.md#capacity-only-cells-counts-and-latency-only-no-toks-2)

<a name="bursts-on-a-busy-server-half-the-slots-already-decoding-2"></a>[Bursts on a busy server (half the slots already decoding)](reports/history.md#bursts-on-a-busy-server-half-the-slots-already-decoding-2)

<a name="for-experts"></a>[For experts](reports/history.md#for-experts)

<a name="what-was-measured"></a>[What was measured](reports/history.md#what-was-measured)

<a name="engine-versions-and-file-hashes"></a>[Engine versions and file hashes](reports/history.md#engine-versions-and-file-hashes)

<a name="historical-coverage"></a>[Historical coverage](reports/history.md#historical-coverage)

<a name="reports-and-data"></a>[Reports and data](reports/history.md#reports-and-data)

<a name="how-to-re-run"></a>[How to re-run](reports/history.md#how-to-re-run)

<a name="rtx5090-q8-0-experts-ram-completions"></a>[RTX 5090 placement](reports/extended.md#rtx5090-q8-0-experts-ram-completions)

</details>
