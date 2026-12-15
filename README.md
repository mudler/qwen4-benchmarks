# Qwen4-35B-A3B serving benchmarks

## LocalAI with multi-token prediction

APEX · 512 input and 128 output tokens per stream.

| Device | One stream | Four streams | Eight streams |
|---|---:|---:|---:|
| RTX 5090 | 369.72 | 470.20 | 495.55 |
| GB10 | 91.11 | 124.85 | 145.21 |
| Thor | 70.68 | 98.20 | 108.89 |

Warm tokens/s. One stream shows decode after the first token. Four and eight streams show total throughput including prefill.

Reported 14 December 2026 · LocalAI v5.2.0 frontend with backend d946572e.

## Engine comparison on RTX 5090

On RTX 5090 with APEX and 512 input tokens, LocalAI decoded **369.72 tokens/s** with multi-token prediction (MTP) and **240.33** with drafting off. At eight streams, total throughput was **495.55 tokens/s** with MTP and **575.84** with drafting off.

The [14 December replay](reports/drafting.md) combines the LocalAI v5.2.0 frontend with [backend sources at d946572e](harness/draft/http-native/http/).
Each stream requests 128 output tokens. The context setting is 32,768 tokens.
One stream shows decode in tokens/s after the first token. Eight streams show total output tokens/s including prefill.
The table shows medians across three bursts after warmup. A dash means no measurement.

| Engine | Interface | Weights | One, off | One, MTP | Eight, off | Eight, MTP |
|---|---|---|---:|---:|---:|---:|
| LocalAI | Completions | APEX | 240.33 | 369.72 | 575.84 | 495.55 |
| llama.cpp | Completions | APEX | 225.05 | 341.93 | 501.69 | 470.08 |
| Ollama | Generate | APEX | 171.06 | 177.52 | 172.39 | 85.59 |
| PolyStrata | Native | APEX | 143.28 | 169.10 | 553.57 | 518.66 |
| Strata | Native | Balanced | 165.93 | 196.98 | 253.47 | — |
| Basalt | Native | NVFP4 | 333.33 | 517.95 | 815.97 | 816.33 |

Compare the same weights, interface, and placement. Native engines receive token IDs. HTTP servers process text.
MTP can change the output. [Text matches and exclusions](reports/drafting.md#coverage-and-exclusions)

**All GPUs** · [RTX 5090](reports/extended.md#rtx-5090) · [GB10](reports/extended.md#gb10) · [Thor](reports/extended.md#thor)

## Report guide

### Serving and drafting

The drafting replay and the earlier serving tests use separate runs. Each requests 128 output tokens per stream.

[Drafting by GPU and engine](reports/drafting.md) · [Prompt lengths and concurrent requests](reports/extended.md) · [Paged serving under 35 workloads](reports/paged.md) · [Weights and embedding formats](reports/quantization.md) · [Basalt and LocalAI on long prompts](reports/basalt.md) · [DFlash2 on GB10](reports/dflash2-drafting.md)

### Long context on GB10

These historical tests ran once per setting. The engines used different context limits and slot counts. Use completed request counts when engines did unequal work.

[128K workload](reports/128k.md) · [256K workload](reports/256k.md) · [512K workload](reports/512k.md) · [1M workload](reports/1m.md) · [Smoke tests and build hashes](reports/history.md) · [Server settings](reports/settings.md) · [Test method](reports/method.md) · [Known issues](reports/known-issues.md)

### Advanced experiments

These tests examine changes to specific backend operations. The results apply to the listed builds and hardware.

[Direct packing on RTX PRO 6000](reports/pro6000.md) · [Q5_K down projection on RTX 5090](reports/q5-down.md) · [CUDA kernels and launch counts](reports/cuda-dec14.md) · [Routed experts](reports/experts.md) · [Direct packing on GB10](reports/gb10-direct.md) · [GB10 routing checks](reports/gb10-holdout.md) · [Direct packing on RTX 5090](reports/rtx5090-direct.md)

[Request records](data/) · [Charts](charts/) · [Reproduce a run](harness/) · [Build the interactive report](harness/site/)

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
