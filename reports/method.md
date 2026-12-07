# What we ran

## Model quantization

All engines ran the `Qwen4-35B-A3B` **APEX-I-Balanced** GGUF. That is not an NVFP4 or q4-style quant: it is a different quantization target, and we chose it by trading some speed for quality. Every result in this repository therefore describes a quality-oriented quant, and throughput figures are not directly comparable to NVFP4/q4 baselines reported elsewhere. The [README](../README.md) carries the same note up front.

One NVIDIA DGX Spark (GB10, Linux ARM64, 128 GB unified system memory) served one engine at a time. We used local loopback clients, not a production load balancer. All three GGUF engines loaded the text model `Qwen4-35B-A3B-APEX-I-Balanced`. We verified its 38,006,270,240 bytes against SHA-256 `2442fe554c3f0a09dcdb39c84f1d8013623206ed5cd9c617480706be59650792`. This is not the reference vLLM FP8 checkpoint.

| Component | Build identification |
|---|---|
| LocalAI | Frontend v4.5.5, commit `d11b202dd2c7e26fc850aa13388bd58862d021d3`; backend executable SHA-256 `c0efdf51550337d2c8bedea1ee59f41bc31b6b4a148faece957014ee32868394`. Isolated build, not a measurement of a live service. |
| Stock llama.cpp | Linux ARM64 `llama-server` reporting `1.1.1-dev`, executable SHA-256 `30496b7f282f592e5a903f7c79a789f02bb329c63513f1c12eaf11461668af68`. Its source commit is unknown. The comparison cannot isolate a particular patch series. |
| Ollama | v0.40.21 Linux ARM64; archive SHA-256 `3c1ea88ea926ff2996ded5d2062a4fca3cccde198b2b3997603b10d121a8be67`. The selected model manifest referenced the same GGUF digest; the stored model blob passed an independent hash check. |

## Replay recipe

1. Load a single engine and keep the model resident. Use the raw completion interface, not a chat template: streaming `/v1/completions` for LocalAI and stock, raw streaming `/api/generate` for Ollama. Use greedy sampling and the same prompts across each pair of engines. Exclude cold readiness checks and warm-up requests.
2. For the fresh short sweep, dispatch 1, 4, 8, 16 or 32 concurrent requests. Each request must evaluate 128 input tokens and generate 128 output tokens. Use distinct prefixes across requests, warm-ups and repetitions. Check actual evaluated token counts: a cache-disable flag is not evidence that a prefill ran. Repeat each burst three times.
3. Record when each request starts, first emits nonempty text, last emits text and terminates. For fresh-prompt client decode, use 127 intervals divided by first-to-last text time. Use actual burst wall time for aggregate output tok/s. Do not mix backend evaluation timers with client decode. For LocalAI the frontend sometimes returned zero usage; backend timing records supplied validated counts. Do not count streaming chunks as tokens.
4. Check startup logs for effective slots and context. Matching total context is a different experiment from matching the request limit. For the latter, Ollama used f16 K/V, batch/ubatch 2048/2048 and offloaded all 42 layers. Its fixed slots still differ from LocalAI's unified pool. Different frontend transports, kernel choices and scheduling defaults remain possible confounders. Under-load clocks were not available for every historical run.
5. For overload, issue 64 requests together without a client semaphore or retries; check the last response and send a separate recovery request. For mixed load, confirm the eight chats actually emit text before and during document prefill. Measure the longest inter-chunk gap within a chat, then take the worst across chats. Don't substitute a mean token rate for this tail measurement.

The linked scenario tables are descriptive measurements on one machine with three repetitions per condition. A missing or capacity-limited row is not a measured zero. We did not evaluate response quality, test 32 fully occupied 131K contexts, or measure DFlash2. The single-stream text comparisons in the drafting report test reproducibility on the supplied prompt, not general model accuracy.
