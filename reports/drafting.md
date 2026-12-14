# Qwen4 drafting by GPU

Each pair compares the same engine, weights and interface with multi-token prediction (MTP) off and on. **The original Basalt results used no drafting.** The [launch script](../harness/extended/native/launch.sh) sets `--spec 0 --suffix-draft 0`. The original RTX 5090 and GB10 logs each recorded zero proposals and zero acceptances in 60 DONE and 48 BDONE events, including warmups.

These are separate runs from the [single-stream RTX 5090 trial](../harness/draft/README.md) and the [GB10 prompt tests](dflash2-drafting.md). The earlier patched llama.cpp trial ran the standalone server. The LocalAI replay uses the API and gRPC backend.

[Request records](../data/draft/http-native/) · [All medians and ranges](../data/draft/http-native/summary.csv) · [HTTP replay](../harness/draft/http-native/http/README.md) · [Native replay](../harness/draft/http-native/native/README.md)

## Coverage and exclusions

The replay covers [RTX 5090](#rtx-5090), [GB10](#gb10) and [Thor](#thor). It includes 834 warmups and 2,502 measured requests, plus [56 earlier RTX 5090 requests](../data/draft/http-native/rtx5090/supplemental/) outside these tables. Of 284 settings, 276 passed all three measured bursts. Eight settings had one response each that failed the repetition check. The earlier baseline tables remain separate.

APEX means I-Balanced v2. The Q8_0 tests use both [pinned GGUF shards](../harness/draft/http-native/http/q8.sha) from [Unsloth](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/Q8_0). All three GPUs ran Q8_0 with stock llama.cpp, LocalAI, Ollama and PolyStrata. Strata uses Q8_0 for its per-layer embeddings and Balanced for the main model. Basalt uses its own NVFP4 pack. The Strata and Basalt serving commands used here require native model packs and cannot load the full Q8_0 GGUF. See [the weight formats](quantization.md).

### RTX 5090 observations

The RTX 5090 used driver 620.70.06 and a 575 W power limit. The card reported 32,607 MiB of memory. The [native executable hashes](../data/draft/http-native/rtx5090/native.sha256) and [HTTP server hashes](../data/draft/http-native/rtx5090/http.sha256) identify the builds. Stock llama.cpp and LocalAI keep the APEX per-layer embedding tensor in host memory.

At 512 input tokens, Basalt decode rose from 333.33 to 517.95 tokens/s with MTP. With four streams total throughput rose from 606.09 to 669.55. With eight it stayed near 816. All 45 measured outputs matched across modes. In both runs the second measured 4,096-token response repeated token 15 for 115 consecutive positions. The tables exclude both rows from rate comparisons.

Basalt can return several tokens in one batch event. The checker counts each token, verifies the total against BDONE and uses the first and last event timestamps. This corrects the initial client counts, which recorded events instead of tokens during batch MTP.

The RTX 5090 stock APEX rows use trial 2. A background download overlapped part of the first trial. The replacement ran without transfers and uses the same prompts. The tables include one trial per pair.

On the LocalAI API, MTP raised single-stream decode at 512 tokens from 240.33 to 369.72 tokens/s. At eight streams total throughput fell from 575.84 to 495.55 despite 2,016 accepted proposals. Only two of 24 responses matched at eight streams.

With APEX, Ollama changed [memory placement](../data/draft/http-native/rtx5090/placement.csv) at eight streams. It reported 42 of 42 layers on the GPU in both modes. The CUDA model buffer fell from 22,571.29 MiB to 20,874.06 MiB and the number of CPU-mapped model buffers rose from 9 to 21. Guest CPU steal time covered 1.36% of sampled CPU time without MTP and 0.60% with it. These runs include loading and warmup. The drop from 172.39 to 85.59 tokens/s cannot be attributed to drafting alone.

PolyStrata reported [all APEX routed experts resident at startup](../data/draft/http-native/rtx5090/residency.csv). Its three measured 512-token prompt times fell from 501 to 316 to 171 ms without drafting and from 615 to 439 to 323 ms with MTP. The warmup did not stabilize that measurement. The off control decoded 143.28 tokens/s here versus 208.69 in the [earlier run](../data/extended/summary.csv). Three measured prompts from one process cannot establish a stable ranking.

#### RTX 5090 Q8_0 placement

LocalAI initially requested CPU expert placement in the first nine layers for Q8_0. At one stream, MTP raised 512-token decode from 74.96 to 100.50 tokens/s. At four streams, [the first MTP run](../data/draft/http-native/rtx5090/diagnostics.csv) reported a CUDA out-of-memory error and logged only 14 of 16 prompt timings. At eight streams, context initialization failed and the log showed 24 failed GPU allocations. Both controls completed. These attempts contribute no paired speed measurements.

Stock llama.cpp also failed to allocate the context at eight streams with nine CPU expert layers and MTP. The [diagnostics](../data/draft/http-native/rtx5090/diagnostics.csv) count failed allocation attempts, which can occur more than once for the same request.

The stock single-stream tests used nine CPU expert layers in both trials. After seeing CPU steal in trial 1, we chose to report the second pair before measuring it. At 512 tokens, [trial 1](../data/draft/http-native/rtx5090/supplemental/stock9.jsonl) decoded 29.94 tokens/s without MTP and 32.28 with it. Trial 2 decoded 33.41 and 41.01 tokens/s. CPU steal persisted at 2.32% and 1.11% in trial 2. The rates varied by prompt length and trial, so this single retry cannot establish a stable speedup.

At eight streams the stock server ran both modes again with 11 CPU expert layers. Total throughput rose from 77.17 to 132.64 tokens/s. [Guest CPU steal](../data/draft/http-native/rtx5090/placement.csv) fell from 2.81% to 0.21% of CPU time. The four-stream comparison also uses 11 layers for both stock and LocalAI. Stock throughput fell from 45.69 to 39.33 tokens/s as guest CPU steal fell from 2.43% to 0.81%. The [first stock four-stream trial](../data/draft/http-native/rtx5090/supplemental/summary.csv) with nine CPU expert layers remains separate. It measured 44.44 and 82.89 tokens/s, with [guest CPU steal](../data/draft/http-native/rtx5090/supplemental/placement.csv) of 2.71% and 0.98%.

For LocalAI, both modes ran again with CPU expert placement in the first 11 layers at four and eight streams. The four-stream totals were 71.33 tokens/s without MTP and 97.19 with it. At eight streams the rates were 69.11 and 125.13. Guest CPU steal over the full server lifetime fell from 1.08% to 0.35% at four streams and from 1.88% to 0.21% at eight. These changes limit what the comparison can tell us about MTP alone.

Ollama reported 42 of 42 layers on the GPU with Q8_0 in both modes. Its CUDA model buffer at eight streams changed from 22,549.97 to 20,699.67 MiB. Throughput fell from 63.61 to 39.08 tokens/s. At one stream and 512 input tokens, decode stayed close to 26 tokens/s.

At eight streams with Q8_0, PolyStrata loaded 8,436 of 10,240 routed experts without drafting and 8,120 of 10,496 with MTP. Throughput fell from 312.82 to 291.35 tokens/s. Only two of 24 measured outputs matched. The [earlier eight-stream run](extended.md#rtx5090-q8-0-off-native) remains excluded because one response repeated a 16-token pattern. Neither mode triggered the same check in this replay.

### GB10 observations

GB10 used driver 580.173.02. With APEX at 16,384 input tokens, [stock llama.cpp](../data/draft/http-native/gb10/http.sha256) decoded 53.64 tokens/s without MTP and 72.84 with it. Time to first token rose from 7.25 to 8.03 seconds. Total output throughput stayed close to 13 tokens/s in both modes.

At the same prompt length, LocalAI decoded 61.49 tokens/s without MTP and 78.41 with it. The first token took another half second, so throughput changed little (14.24 to 14.18 tokens/s). At 512 tokens, MTP raised single-stream decode from 63.57 to 91.11 tokens/s. At eight streams total throughput went from 148.62 to 145.21 tokens/s.

With APEX, Ollama decoded 57.18 tokens/s without MTP and 84.15 with it at 512 tokens. Four-stream throughput varied across bursts. Without MTP it measured 120.59, 111.16 and 106.05 tokens/s. With MTP it measured 52.37, 77.75 and 109.49. One process per mode cannot establish a stable difference. Both modes repeated a three-token pattern over 48 tokens on the second 4,096-token request. The table excludes rates at that length.

The [PolyStrata executable](../data/draft/http-native/gb10/native.sha256) started the APEX single-stream control with [9,083 of 10,240 routed experts resident](../data/draft/http-native/gb10/residency.csv). The MTP process loaded all 10,496. This difference in cache state limits the comparison at 512 tokens. Both concurrent controls started with all experts resident. At four streams all 12 measured outputs matched, and total throughput rose from 104.92 to 124.70 tokens/s.

Basalt matched all 45 outputs across modes. It repeated the same token on the second 4,096-token prompt in both modes, so the table excludes both rates for that length. At 512 tokens, MTP raised single-stream decode from 58.73 to 102.61 tokens/s and eight-stream throughput from 153.10 to 169.44 tokens/s.

Strata produced identical text across both modes on all nine measured single-stream prompts. At 512 tokens, MTP raised decode from 53.77 to 76.32 tokens/s. At 16,384 tokens, the extra 2.17 seconds to first token outweighed faster decode, reducing total throughput from 9.99 to 8.82 tokens/s.

#### GB10 Q8_0 observations

With 512-token inputs, MTP raised single-stream decode from 51.74 to 71.78 tokens/s on stock llama.cpp and from 54.76 to 74.80 on LocalAI. Eight-stream throughput rose from 119.86 to 131.23 on stock and from 131.21 to 135.86 on LocalAI. Only three of the 24 eight-stream responses matched across modes on each server.

At 16,384 tokens, time to first token increased by 696 ms on stock and 448 ms on LocalAI. Both servers decoded faster with MTP, but total throughput fell slightly, from 12.90 to 12.66 tokens/s on stock and from 13.45 to 13.25 on LocalAI.

Ollama decoded 50.51 tokens/s without MTP and 75.97 with it at 512 tokens. Throughput rose from 98.35 to 112.29 tokens/s at four streams and from 119.24 to 132.58 at eight. At 16,384 tokens, time to first token rose from 7.63 to 8.33 seconds.

PolyStrata started the single-stream control with [3,606 of 10,240 routed experts resident](../data/draft/http-native/gb10/residency.csv). MTP started with all 10,496. At 512 tokens, decode rose from 42.53 to 75.48 tokens/s. The different starting conditions and three different responses limit the comparison. All 36 concurrent outputs matched. With MTP, four-stream throughput fell from 90.92 to 86.62 tokens/s and eight-stream throughput fell from 113.35 to 99.98.

### Thor observations

The Thor tests use CUDA 13.0.88 and driver 595.78. Stock llama.cpp, LocalAI and PolyStrata use SM 110 builds.

On Thor, stock llama.cpp reported 42 of 42 layers on the GPU for both APEX and Q8_0. With APEX and one stream at 512 input tokens, MTP raised decode from 49.39 to 70.92 tokens/s. At eight streams total throughput changed from 94.20 to 96.16 tokens/s. Only four of 24 responses matched at eight streams. With Q8_0, single-stream decode rose from 41.48 to 59.78 tokens/s and eight-stream throughput rose from 92.01 to 97.72. [Binary hashes](../data/draft/http-native/thor/http.sha256) identify the HTTP servers and libraries.

LocalAI reported a fixed limit of three draft tokens even with eight streams. With APEX, single-stream decode at 16,384 tokens rose from 53.21 to 66.42 tokens/s, but TTFT increased by 623 ms. Total output for that prompt length stayed close to 9 tokens/s. At eight streams and 512 input tokens, MTP changed 22 of 24 responses. The comparison uses the [LocalAI gRPC backend](https://github.com/mudler/LocalAI/tree/d946572e06c800d37da341cef4dd672adf343543/backend/cpp/llama-cpp) and v5.2.0 frontend.

With Q8_0 and 512 input tokens, LocalAI single-stream decode rose from 48.88 to 68.98 tokens/s. Total throughput rose from 81.95 to 101.71 tokens/s at four streams and from 105.63 to 109.33 at eight. Only four of 24 measured responses matched at eight streams.

With APEX, Ollama v0.40.21 returned a three-token loop across at least 48 tokens on the second measured 4,096-token prompt with and without MTP. Both rows exclude rates for that length. At eight streams the server accepted 2,038 of 2,992 proposals, but throughput fell from 97.97 to 91.83 tokens/s.

With Q8_0, Ollama decoded 39.66 tokens/s without MTP and 68.03 with it at 512 tokens. Eight-stream throughput rose from 89.06 to 102.65 tokens/s. The first eight-stream MTP process failed to finish loading within 900 seconds. A [fresh process with a longer startup timeout](../harness/draft/http-native/http/README.md#replay) completed the same workload. The timing starts after preload.

Strata returned identical text with and without MTP for all nine measured prompts. MTP changed 512-token decode from 41.56 to 41.93 tokens/s. At 16,384 tokens, it reduced decode from 41.78 to 35.04.

The [Thor PolyStrata build](../data/draft/http-native/thor/native.sha256) in the APEX control loaded all 10,240 routed experts. MTP loaded 10,496, including the prediction layer. With 512-token inputs, MTP raised single-stream decode from 53.03 to 74.60 tokens/s. At four streams total throughput rose from 84.36 to 95.46. At eight it fell from 104.39 to 102.04. Only one of the three single-stream responses and six of 24 eight-stream responses matched the control. This trial cannot establish a general advantage at higher concurrency.

With Q8_0, the PolyStrata single-stream control started with [5,676 of 10,240 routed experts in GPU memory](../data/draft/http-native/thor/residency.csv). MTP started with all 10,496. This difference makes the 512-token prefill comparison inconclusive. Both modes loaded all experts at four and eight streams. Throughput rose from 86.90 to 101.95 tokens/s at four streams and from 108.74 to 122.74 at eight. All 36 concurrent outputs matched.

## Reading the tables

Each stream receives one prompt and can generate up to 128 tokens. Context is set to 32,768 tokens. Stock llama.cpp and LocalAI share that capacity across streams. Ollama and Basalt set it per slot. The Strata and PolyStrata options specify a maximum. Their allocation across streams can differ.

The tables show medians over three measured bursts after one warmup. Timing starts at the client. HTTP includes text processing. The native engines receive token IDs. Prefill comes from the engine. Time to first token (TTFT) uses milliseconds. Decode divides the 127 remaining tokens by elapsed time from first to last token or nonempty text fragment. Total divides all output tokens by wall time from the first request to the last completion, including prefill. Rates use tokens/s.

All streams must read the full prompt, generate 128 tokens and pass the repetition and drafting checks. A failed burst excludes rates for that setting. **n/a** marks a missing metric. Proposal counts and text matches cover measured requests, including excluded ones. The engine can offer more tokens than it generates. Accepted proposals cannot exceed either count. Matches compare SHA-256 digests of the same request with MTP on and off. Different text can change both acceptance and speed. Exact matches cannot establish model quality.

<!-- draft tables -->

## RTX 5090

| Engine · weights | Prompt | Streams | Mode | Valid bursts | Prefill | TTFT | Decode | Total | Accepted / offered | Text matches | Issues |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| llama.cpp · APEX | 512 | 1 | Off | 3/3 | 5,834.89 | 109.52 | 225.05 | 189.92 | — | — | — |
| llama.cpp · APEX | 512 | 1 | MTP | 3/3 | 6,142.62 | 106.77 | 341.93 | 268.74 | 252 / 379 | 1/3 | — |
| llama.cpp · APEX | 512 | 4 | Off | 3/3 | 2,491.04 | 286.33 | 129.06 | 404.83 | — | — | — |
| llama.cpp · APEX | 512 | 4 | MTP | 3/3 | 2,354.47 | 300.42 | 154.97 | 433.13 | 1,017 / 1,504 | 1/12 | — |
| llama.cpp · APEX | 512 | 8 | Off | 3/3 | 1,381.71 | 553.64 | 85.70 | 501.69 | — | — | — |
| llama.cpp · APEX | 512 | 8 | MTP | 3/3 | 1,248.23 | 622.43 | 90.06 | 470.08 | 2,034 / 3,005 | 7/24 | — |
| llama.cpp · APEX | 4,096 | 1 | Off | 3/3 | 11,862.94 | 396.19 | 215.82 | 129.83 | — | — | — |
| llama.cpp · APEX | 4,096 | 1 | MTP | 3/3 | 11,730.37 | 393.22 | 253.58 | 143.11 | 222 / 471 | 0/3 | — |
| llama.cpp · APEX | 16,384 | 1 | Off | 3/3 | 13,643.31 | 1,325.69 | 213.04 | 66.69 | — | — | — |
| llama.cpp · APEX | 16,384 | 1 | MTP | 3/3 | 12,234.53 | 1,473.01 | 300.45 | 67.51 | 245 / 404 | 0/3 | — |
| LocalAI · APEX | 512 | 1 | Off | 3/3 | 6,889.13 | 98.09 | 240.33 | 203.35 | — | — | — |
| LocalAI · APEX | 512 | 1 | MTP | 3/3 | 6,602.19 | 105.77 | 369.72 | 265.92 | 252 / 379 | 1/3 | — |
| LocalAI · APEX | 512 | 4 | Off | 3/3 | 2,531.02 | 284.10 | 150.02 | 455.15 | — | — | — |
| LocalAI · APEX | 512 | 4 | MTP | 3/3 | 2,331.94 | 316.92 | 179.16 | 470.20 | 1,022 / 1,483 | 2/12 | — |
| LocalAI · APEX | 512 | 8 | Off | 3/3 | 1,369.53 | 562.02 | 105.04 | 575.84 | — | — | — |
| LocalAI · APEX | 512 | 8 | MTP | 3/3 | 1,174.95 | 653.82 | 102.76 | 495.55 | 2,016 / 3,053 | 2/24 | — |
| LocalAI · APEX | 4,096 | 1 | Off | 3/3 | 12,607.34 | 371.02 | 235.62 | 139.39 | — | — | — |
| LocalAI · APEX | 4,096 | 1 | MTP | 3/3 | 11,924.66 | 392.98 | 280.97 | 151.68 | 222 / 471 | 0/3 | — |
| LocalAI · APEX | 16,384 | 1 | Off | 3/3 | 13,713.56 | 1,328.68 | 227.22 | 68.03 | — | — | — |
| LocalAI · APEX | 16,384 | 1 | MTP | 3/3 | 12,536.34 | 1,444.65 | 336.91 | 70.24 | 245 / 404 | 0/3 | — |
| Ollama · APEX | 512 | 1 | Off | 3/3 | 687.88 | 771.89 | 171.06 | 84.52 | — | — | — |
| Ollama · APEX | 512 | 1 | MTP | 3/3 | 764.95 | 701.07 | 177.52 | 91.15 | 249 / 389 | 1/3 | — |
| Ollama · APEX | 512 | 4 | Off | 3/3 | 611.35 | 918.60 | 78.45 | 201.60 | — | — | — |
| Ollama · APEX | 512 | 4 | MTP | 3/3 | 613.23 | 922.03 | 106.74 | 236.17 | 1,049 / 1,409 | 2/12 | — |
| Ollama · APEX | 512 | 8 | Off | 3/3 | 427.73 | 1,414.25 | 28.13 | 172.39 | — | — | — |
| Ollama · APEX | 512 | 8 | MTP | 3/3 | 334.67 | 1,879.91 | 13.41 | 85.59 | 2,049 / 2,961 | 2/24 | — |
| Ollama · APEX | 4,096 | 1 | Off | 3/3 | 957.32 | 4,328.54 | 159.30 | 25.25 | — | — | — |
| Ollama · APEX | 4,096 | 1 | MTP | 3/3 | 890.35 | 4,663.13 | 158.60 | 23.80 | 232 / 443 | 0/3 | — |
| Ollama · APEX | 16,384 | 1 | Off | 3/3 | 1,547.66 | 10,721.78 | 168.45 | 11.15 | — | — | — |
| Ollama · APEX | 16,384 | 1 | MTP | 3/3 | 1,458.82 | 11,365.59 | 187.60 | 10.50 | 241 / 418 | 0/3 | — |
| PolyStrata · APEX | 512 | 1 | Off | 3/3 | 1,621.28 | 320.52 | 143.28 | 106.05 | — | — | — |
| PolyStrata · APEX | 512 | 1 | MTP | 3/3 | 1,167.62 | 446.48 | 169.10 | 106.89 | 220 / 289 | 0/3 | — |
| PolyStrata · APEX | 512 | 4 | Off | 3/3 | 8,436.39 | 317.09 | 110.47 | 348.87 | — | — | — |
| PolyStrata · APEX | 512 | 4 | MTP | 3/3 | 7,975.56 | 476.73 | 108.82 | 303.90 | 710 / 809 | 12/12 | — |
| PolyStrata · APEX | 512 | 8 | Off | 3/3 | 8,540.74 | 387.40 | 86.89 | 553.57 | — | — | — |
| PolyStrata · APEX | 512 | 8 | MTP | 3/3 | 8,231.60 | 491.93 | 86.59 | 518.66 | 1,411 / 1,627 | 3/24 | — |
| PolyStrata · APEX | 4,096 | 1 | Off | 3/3 | 6,732.41 | 612.34 | 207.56 | 107.25 | — | — | — |
| PolyStrata · APEX | 4,096 | 1 | MTP | 3/3 | 11,696.17 | 355.42 | 350.11 | 179.03 | 242 / 383 | 0/3 | — |
| PolyStrata · APEX | 16,384 | 1 | Off | 3/3 | 8,817.61 | 1,859.54 | 199.26 | 51.26 | — | — | — |
| PolyStrata · APEX | 16,384 | 1 | MTP | 3/3 | 12,484.00 | 1,319.72 | 351.36 | 76.18 | 238 / 334 | 0/3 | — |
| Strata · Balanced | 512 | 1 | Off | 3/3 | 765.21 | 669.74 | 165.93 | 90.12 | — | — | — |
| Strata · Balanced | 512 | 1 | MTP | 3/3 | 803.39 | 637.90 | 196.98 | 98.42 | 237 / 335 | 3/3 | — |
| Strata · Balanced | 512 | 4 | Off | 3/3 | 644.84 | 795.16 | 92.54 | 236.22 | — | — | — |
| Strata · Balanced | 512 | 8 | Off | 3/3 | 493.59 | 1,039.72 | 42.33 | 253.47 | — | — | — |
| Strata · Balanced | 4,096 | 1 | Off | 3/3 | 929.96 | 4,405.99 | 168.25 | 24.81 | — | — | — |
| Strata · Balanced | 4,096 | 1 | MTP | 3/3 | 913.29 | 4,486.21 | 167.45 | 24.73 | 221 / 348 | 3/3 | — |
| Strata · Balanced | 16,384 | 1 | Off | 3/3 | 2,161.85 | 7,584.17 | 160.27 | 15.27 | — | — | — |
| Strata · Balanced | 16,384 | 1 | MTP | 3/3 | 2,036.87 | 8,049.99 | 170.68 | 14.56 | 226 / 345 | 3/3 | — |
| Basalt · NVFP4 | 512 | 1 | Off | 3/3 | 8,178.91 | 66.94 | 333.33 | 285.92 | — | — | — |
| Basalt · NVFP4 | 512 | 1 | MTP | 3/3 | 8,114.10 | 67.55 | 517.95 | 409.65 | 224 / 350 | 3/3 | — |
| Basalt · NVFP4 | 512 | 4 | Off | 3/3 | 8,264.74 | 259.31 | 215.94 | 606.09 | — | — | — |
| Basalt · NVFP4 | 512 | 4 | MTP | 3/3 | 8,251.42 | 259.88 | 263.96 | 669.55 | 851 / 1,231 | 12/12 | — |
| Basalt · NVFP4 | 512 | 8 | Off | 3/3 | 8,271.41 | 511.21 | 170.50 | 815.97 | — | — | — |
| Basalt · NVFP4 | 512 | 8 | MTP | 3/3 | 8,244.77 | 511.75 | 177.15 | 816.33 | 1,691 / 2,439 | 24/24 | — |
| Basalt · NVFP4 | 4,096 | 1 | Off | 2/3 | excluded | excluded | excluded | excluded | — | — | 1 degenerate |
| Basalt · NVFP4 | 4,096 | 1 | MTP | 2/3 | excluded | excluded | excluded | excluded | 232 / 357 | 3/3 | 1 degenerate |
| Basalt · NVFP4 | 16,384 | 1 | Off | 3/3 | 41,083.25 | 405.30 | 321.84 | 160.02 | — | — | — |
| Basalt · NVFP4 | 16,384 | 1 | MTP | 3/3 | 40,305.04 | 413.17 | 475.73 | 188.68 | 216 / 359 | 3/3 | — |
| llama.cpp · Q8_0 | 512 | 1 | Off | 3/3 | 591.76 | 886.54 | 33.41 | 27.23 | — | — | — |
| llama.cpp · Q8_0 | 512 | 1 | MTP | 3/3 | 560.62 | 942.26 | 41.01 | 31.69 | 259 / 359 | 1/3 | — |
| llama.cpp · Q8_0 | 512 | 4 | Off | 3/3 | 444.26 | 1,239.15 | 12.79 | 45.69 | — | — | — |
| llama.cpp · Q8_0 | 512 | 4 | MTP | 3/3 | 447.49 | 1,255.27 | 10.97 | 39.33 | 1,009 / 1,523 | 2/12 | — |
| llama.cpp · Q8_0 | 512 | 8 | Off | 3/3 | 348.91 | 1,735.61 | 10.81 | 77.17 | — | — | — |
| llama.cpp · Q8_0 | 512 | 8 | MTP | 3/3 | 341.32 | 1,797.19 | 21.97 | 132.64 | 2,042 / 2,980 | 5/24 | — |
| llama.cpp · Q8_0 | 4,096 | 1 | Off | 3/3 | 868.98 | 4,759.13 | 25.78 | 13.21 | — | — | — |
| llama.cpp · Q8_0 | 4,096 | 1 | MTP | 3/3 | 874.44 | 4,744.17 | 34.37 | 17.56 | 231 / 447 | 0/3 | — |
| llama.cpp · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,940.62 | 8,583.12 | 29.40 | 9.99 | — | — | — |
| llama.cpp · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,843.89 | 9,042.34 | 50.53 | 10.72 | 234 / 434 | 0/3 | — |
| LocalAI · Q8_0 | 512 | 1 | Off | 3/3 | 641.63 | 821.43 | 74.96 | 49.34 | — | — | — |
| LocalAI · Q8_0 | 512 | 1 | MTP | 3/3 | 754.45 | 705.92 | 100.50 | 65.13 | 259 / 359 | 1/3 | — |
| LocalAI · Q8_0 | 512 | 4 | Off | 3/3 | 631.18 | 913.54 | 20.37 | 71.33 | — | — | — |
| LocalAI · Q8_0 | 512 | 4 | MTP | 3/3 | 523.04 | 1,101.57 | 30.49 | 97.19 | 1,013 / 1,519 | 2/12 | — |
| LocalAI · Q8_0 | 512 | 8 | Off | 3/3 | 357.12 | 1,695.53 | 9.80 | 69.11 | — | — | — |
| LocalAI · Q8_0 | 512 | 8 | MTP | 3/3 | 341.52 | 1,803.30 | 20.96 | 125.13 | 2,026 / 3,016 | 4/24 | — |
| LocalAI · Q8_0 | 4,096 | 1 | Off | 3/3 | 935.76 | 4,425.43 | 71.17 | 20.61 | — | — | — |
| LocalAI · Q8_0 | 4,096 | 1 | MTP | 3/3 | 968.63 | 4,285.58 | 76.62 | 21.54 | 231 / 447 | 0/3 | — |
| LocalAI · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,883.68 | 8,858.66 | 73.73 | 12.11 | — | — | — |
| LocalAI · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,877.41 | 8,877.70 | 86.82 | 11.89 | 234 / 434 | 0/3 | — |
| Ollama · Q8_0 | 512 | 1 | Off | 3/3 | 622.12 | 887.20 | 25.60 | 21.21 | — | — | — |
| Ollama · Q8_0 | 512 | 1 | MTP | 3/3 | 492.96 | 1,107.51 | 25.75 | 21.18 | 257 / 367 | 0/3 | — |
| Ollama · Q8_0 | 512 | 4 | Off | 3/3 | 351.36 | 1,636.78 | 14.84 | 50.15 | — | — | — |
| Ollama · Q8_0 | 512 | 4 | MTP | 3/3 | 306.35 | 1,818.12 | 17.78 | 54.27 | 1,031 / 1,461 | 1/12 | — |
| Ollama · Q8_0 | 512 | 8 | Off | 3/3 | 146.74 | 3,833.54 | 10.38 | 63.61 | — | — | — |
| Ollama · Q8_0 | 512 | 8 | MTP | 3/3 | 117.16 | 4,961.81 | 6.29 | 39.08 | 2,048 / 2,952 | 2/24 | — |
| Ollama · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,144.34 | 3,712.06 | 21.29 | 13.24 | — | — | — |
| Ollama · Q8_0 | 4,096 | 1 | MTP | 3/3 | 928.47 | 4,580.49 | 21.60 | 12.23 | 230 / 448 | 0/3 | — |
| Ollama · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,524.08 | 10,992.73 | 22.32 | 7.67 | — | — | — |
| Ollama · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,195.67 | 13,940.89 | 22.60 | 6.73 | 244 / 405 | 1/3 | — |
| PolyStrata · Q8_0 | 512 | 1 | Off | 3/3 | 807.95 | 637.77 | 115.19 | 73.55 | — | — | — |
| PolyStrata · Q8_0 | 512 | 1 | MTP | 3/3 | 647.77 | 798.69 | 192.35 | 87.73 | 238 / 325 | 1/3 | — |
| PolyStrata · Q8_0 | 512 | 4 | Off | 3/3 | 5,020.09 | 822.60 | 75.77 | 206.96 | — | — | — |
| PolyStrata · Q8_0 | 512 | 4 | MTP | 3/3 | 4,406.84 | 870.76 | 85.36 | 212.78 | 705 / 817 | 2/12 | — |
| PolyStrata · Q8_0 | 512 | 8 | Off | 3/3 | 4,814.30 | 1,038.17 | 56.85 | 312.82 | — | — | — |
| PolyStrata · Q8_0 | 512 | 8 | MTP | 3/3 | 3,716.89 | 1,230.10 | 56.46 | 291.35 | 1,403 / 1,630 | 2/24 | — |
| PolyStrata · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,046.55 | 3,923.60 | 147.78 | 26.76 | — | — | — |
| PolyStrata · Q8_0 | 4,096 | 1 | MTP | 3/3 | 956.50 | 4,294.27 | 242.19 | 26.63 | 248 / 378 | 3/3 | — |
| PolyStrata · Q8_0 | 16,384 | 1 | Off | 3/3 | 2,346.14 | 7,045.03 | 121.39 | 15.79 | — | — | — |
| PolyStrata · Q8_0 | 16,384 | 1 | MTP | 3/3 | 2,144.33 | 7,753.16 | 165.83 | 14.99 | 214 / 317 | 3/3 | — |

## GB10

| Engine · weights | Prompt | Streams | Mode | Valid bursts | Prefill | TTFT | Decode | Total | Accepted / offered | Text matches | Issues |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| llama.cpp · APEX | 512 | 1 | Off | 3/3 | 1,663.41 | 336.15 | 58.19 | 50.78 | — | — | — |
| llama.cpp · APEX | 512 | 1 | MTP | 3/3 | 1,548.47 | 363.37 | 83.86 | 68.16 | 257 / 366 | 0/3 | — |
| llama.cpp · APEX | 512 | 4 | Off | 3/3 | 540.84 | 1,067.05 | 35.66 | 110.63 | — | — | — |
| llama.cpp · APEX | 512 | 4 | MTP | 3/3 | 503.04 | 1,153.87 | 45.66 | 124.53 | 1,022 / 1,487 | 1/12 | — |
| llama.cpp · APEX | 512 | 8 | Off | 3/3 | 272.53 | 2,217.46 | 24.68 | 138.49 | — | — | — |
| llama.cpp · APEX | 512 | 8 | MTP | 3/3 | 251.87 | 2,422.44 | 28.72 | 142.53 | 2,027 / 3,028 | 2/24 | — |
| llama.cpp · APEX | 4,096 | 1 | Off | 3/3 | 2,285.88 | 1,861.36 | 56.32 | 31.08 | — | — | — |
| llama.cpp · APEX | 4,096 | 1 | MTP | 3/3 | 2,127.39 | 2,016.94 | 71.50 | 33.85 | 235 / 427 | 0/3 | — |
| llama.cpp · APEX | 16,384 | 1 | Off | 3/3 | 2,336.44 | 7,251.34 | 53.64 | 13.30 | — | — | — |
| llama.cpp · APEX | 16,384 | 1 | MTP | 3/3 | 2,124.27 | 8,034.53 | 72.84 | 13.09 | 233 / 439 | 0/3 | — |
| LocalAI · APEX | 512 | 1 | Off | 3/3 | 1,686.65 | 338.62 | 63.57 | 54.77 | — | — | — |
| LocalAI · APEX | 512 | 1 | MTP | 3/3 | 1,576.45 | 362.90 | 91.11 | 72.93 | 257 / 366 | 0/3 | — |
| LocalAI · APEX | 512 | 4 | Off | 3/3 | 562.35 | 1,053.08 | 37.25 | 114.95 | — | — | — |
| LocalAI · APEX | 512 | 4 | MTP | 3/3 | 523.25 | 1,124.23 | 46.64 | 124.85 | 996 / 1,566 | 1/12 | — |
| LocalAI · APEX | 512 | 8 | Off | 3/3 | 285.79 | 2,160.55 | 26.96 | 148.62 | — | — | — |
| LocalAI · APEX | 512 | 8 | MTP | 3/3 | 266.73 | 2,271.70 | 29.34 | 145.21 | 2,029 / 3,019 | 5/24 | — |
| LocalAI · APEX | 4,096 | 1 | Off | 3/3 | 2,405.89 | 1,777.74 | 62.63 | 33.70 | — | — | — |
| LocalAI · APEX | 4,096 | 1 | MTP | 3/3 | 2,266.63 | 1,876.92 | 84.18 | 37.81 | 236 / 424 | 0/3 | — |
| LocalAI · APEX | 16,384 | 1 | Off | 3/3 | 2,451.67 | 6,911.28 | 61.49 | 14.24 | — | — | — |
| LocalAI · APEX | 16,384 | 1 | MTP | 3/3 | 2,281.26 | 7,411.37 | 78.41 | 14.18 | 232 / 442 | 0/3 | — |
| Ollama · APEX | 512 | 1 | Off | 3/3 | 1,597.99 | 357.72 | 57.18 | 49.73 | — | — | — |
| Ollama · APEX | 512 | 1 | MTP | 3/3 | 1,523.64 | 378.24 | 84.15 | 67.50 | 258 / 365 | 1/3 | — |
| Ollama · APEX | 512 | 4 | Off | 3/3 | 529.00 | 1,130.40 | 36.16 | 111.16 | — | — | — |
| Ollama · APEX | 512 | 4 | MTP | 3/3 | 377.24 | 1,491.00 | 24.16 | 77.75 | 1,013 / 1,522 | 2/12 | — |
| Ollama · APEX | 512 | 8 | Off | 3/3 | 252.53 | 2,348.86 | 24.57 | 135.82 | — | — | — |
| Ollama · APEX | 512 | 8 | MTP | 3/3 | 246.38 | 2,498.16 | 27.04 | 133.36 | 2,028 / 3,026 | 2/24 | — |
| Ollama · APEX | 4,096 | 1 | Off | 2/3 | excluded | excluded | excluded | excluded | — | — | 1 degenerate |
| Ollama · APEX | 4,096 | 1 | MTP | 2/3 | excluded | excluded | excluded | excluded | 247 / 397 | 0/3 | 1 degenerate |
| Ollama · APEX | 16,384 | 1 | Off | 3/3 | 2,287.69 | 7,411.59 | 55.52 | 13.19 | — | — | — |
| Ollama · APEX | 16,384 | 1 | MTP | 3/3 | 2,100.84 | 8,033.22 | 76.10 | 13.03 | 235 / 431 | 0/3 | — |
| PolyStrata · APEX | 512 | 1 | Off | 3/3 | 1,608.55 | 367.03 | 56.12 | 48.72 | — | — | — |
| PolyStrata · APEX | 512 | 1 | MTP | 3/3 | 1,939.39 | 289.57 | 90.26 | 75.44 | 247 / 342 | 0/3 | — |
| PolyStrata · APEX | 512 | 4 | Off | 3/3 | 1,969.61 | 687.17 | 30.33 | 104.92 | — | — | — |
| PolyStrata · APEX | 512 | 4 | MTP | 3/3 | 1,962.44 | 694.20 | 38.24 | 124.70 | 707 / 812 | 12/12 | — |
| PolyStrata · APEX | 512 | 8 | Off | 3/3 | 1,968.47 | 1,252.51 | 20.97 | 140.02 | — | — | — |
| PolyStrata · APEX | 512 | 8 | MTP | 3/3 | 1,954.57 | 1,271.34 | 24.02 | 154.09 | 1,410 / 1,628 | 5/24 | — |
| PolyStrata · APEX | 4,096 | 1 | Off | 3/3 | 2,526.99 | 1,699.52 | 60.80 | 33.79 | — | — | — |
| PolyStrata · APEX | 4,096 | 1 | MTP | 3/3 | 2,552.34 | 1,631.03 | 85.12 | 40.98 | 239 / 334 | 0/3 | — |
| PolyStrata · APEX | 16,384 | 1 | Off | 3/3 | 2,575.45 | 6,380.80 | 60.41 | 15.09 | — | — | — |
| PolyStrata · APEX | 16,384 | 1 | MTP | 3/3 | 2,553.50 | 6,451.23 | 85.69 | 16.13 | 232 / 343 | 0/3 | — |
| Strata · Balanced | 512 | 1 | Off | 3/3 | 1,569.59 | 327.87 | 53.77 | 47.59 | — | — | — |
| Strata · Balanced | 512 | 1 | MTP | 3/3 | 1,586.61 | 324.29 | 76.32 | 64.06 | 237 / 335 | 3/3 | — |
| Strata · Balanced | 512 | 4 | Off | 3/3 | 478.12 | 1,073.62 | 26.47 | 87.20 | — | — | — |
| Strata · Balanced | 512 | 8 | Off | 3/3 | 243.91 | 2,104.36 | 13.00 | 86.24 | — | — | — |
| Strata · Balanced | 4,096 | 1 | Off | 3/3 | 1,627.08 | 2,521.48 | 52.82 | 25.95 | — | — | — |
| Strata · Balanced | 4,096 | 1 | MTP | 3/3 | 1,389.23 | 2,952.47 | 64.44 | 26.05 | 221 / 348 | 3/3 | — |
| Strata · Balanced | 16,384 | 1 | Off | 3/3 | 1,580.84 | 10,375.13 | 52.17 | 9.99 | — | — | — |
| Strata · Balanced | 16,384 | 1 | MTP | 3/3 | 1,307.51 | 12,541.43 | 63.80 | 8.82 | 226 / 345 | 3/3 | — |
| Basalt · NVFP4 | 512 | 1 | Off | 3/3 | 2,310.47 | 243.44 | 58.73 | 53.17 | — | — | — |
| Basalt · NVFP4 | 512 | 1 | MTP | 3/3 | 2,269.50 | 249.49 | 102.61 | 85.90 | 240 / 349 | 3/3 | — |
| Basalt · NVFP4 | 512 | 4 | Off | 3/3 | 2,290.86 | 969.08 | 34.86 | 110.96 | — | — | — |
| Basalt · NVFP4 | 512 | 4 | MTP | 3/3 | 2,279.64 | 969.03 | 48.66 | 135.56 | 838 / 1,202 | 12/12 | — |
| Basalt · NVFP4 | 512 | 8 | Off | 3/3 | 2,286.75 | 1,904.08 | 26.57 | 153.10 | — | — | — |
| Basalt · NVFP4 | 512 | 8 | MTP | 3/3 | 2,272.53 | 1,907.30 | 32.44 | 169.44 | 1,701 / 2,412 | 24/24 | — |
| Basalt · NVFP4 | 4,096 | 1 | Off | 2/3 | excluded | excluded | excluded | excluded | — | — | 1 degenerate |
| Basalt · NVFP4 | 4,096 | 1 | MTP | 2/3 | excluded | excluded | excluded | excluded | 231 / 350 | 3/3 | 1 degenerate |
| Basalt · NVFP4 | 16,384 | 1 | Off | 3/3 | 7,208.41 | 2,322.04 | 57.41 | 28.23 | — | — | — |
| Basalt · NVFP4 | 16,384 | 1 | MTP | 3/3 | 7,063.90 | 2,376.91 | 94.04 | 34.38 | 216 / 366 | 3/3 | — |
| llama.cpp · Q8_0 | 512 | 1 | Off | 3/3 | 1,458.37 | 384.11 | 51.74 | 45.15 | — | — | — |
| llama.cpp · Q8_0 | 512 | 1 | MTP | 3/3 | 1,348.65 | 410.39 | 71.78 | 58.81 | 253 / 378 | 1/3 | — |
| llama.cpp · Q8_0 | 512 | 4 | Off | 3/3 | 527.80 | 1,085.39 | 29.01 | 93.67 | — | — | — |
| llama.cpp · Q8_0 | 512 | 4 | MTP | 3/3 | 490.05 | 1,183.43 | 37.81 | 109.76 | 1,018 / 1,502 | 2/12 | — |
| llama.cpp · Q8_0 | 512 | 8 | Off | 3/3 | 262.84 | 2,283.87 | 20.40 | 119.86 | — | — | — |
| llama.cpp · Q8_0 | 512 | 8 | MTP | 3/3 | 246.16 | 2,466.29 | 26.24 | 131.23 | 2,029 / 3,008 | 3/24 | — |
| llama.cpp · Q8_0 | 4,096 | 1 | Off | 3/3 | 2,233.34 | 1,900.57 | 50.90 | 29.13 | — | — | — |
| llama.cpp · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,978.96 | 2,138.37 | 63.67 | 31.26 | 255 / 378 | 0/3 | — |
| llama.cpp · Q8_0 | 16,384 | 1 | Off | 3/3 | 2,293.04 | 7,377.53 | 49.85 | 12.90 | — | — | — |
| llama.cpp · Q8_0 | 16,384 | 1 | MTP | 3/3 | 2,097.72 | 8,073.94 | 59.93 | 12.66 | 234 / 432 | 0/3 | — |
| LocalAI · Q8_0 | 512 | 1 | Off | 3/3 | 1,484.45 | 383.87 | 54.76 | 47.36 | — | — | — |
| LocalAI · Q8_0 | 512 | 1 | MTP | 3/3 | 1,363.55 | 421.52 | 74.80 | 60.38 | 251 / 384 | 1/3 | — |
| LocalAI · Q8_0 | 512 | 4 | Off | 3/3 | 552.88 | 1,068.55 | 30.48 | 98.14 | — | — | — |
| LocalAI · Q8_0 | 512 | 4 | MTP | 3/3 | 517.39 | 1,160.40 | 39.47 | 111.45 | 1,017 / 1,498 | 1/12 | — |
| LocalAI · Q8_0 | 512 | 8 | Off | 3/3 | 277.61 | 2,187.65 | 22.69 | 131.21 | — | — | — |
| LocalAI · Q8_0 | 512 | 8 | MTP | 3/3 | 260.06 | 2,335.82 | 26.02 | 135.86 | 2,016 / 3,049 | 3/24 | — |
| LocalAI · Q8_0 | 4,096 | 1 | Off | 3/3 | 2,334.26 | 1,829.35 | 53.84 | 30.55 | — | — | — |
| LocalAI · Q8_0 | 4,096 | 1 | MTP | 3/3 | 2,214.45 | 1,925.22 | 72.26 | 34.66 | 256 / 375 | 0/3 | — |
| LocalAI · Q8_0 | 16,384 | 1 | Off | 3/3 | 2,377.57 | 7,105.37 | 52.66 | 13.45 | — | — | — |
| LocalAI · Q8_0 | 16,384 | 1 | MTP | 3/3 | 2,242.29 | 7,553.18 | 60.78 | 13.25 | 234 / 432 | 0/3 | — |
| Ollama · Q8_0 | 512 | 1 | Off | 3/3 | 1,450.60 | 395.08 | 50.51 | 43.98 | — | — | — |
| Ollama · Q8_0 | 512 | 1 | MTP | 3/3 | 1,345.69 | 417.99 | 75.97 | 61.43 | 259 / 360 | 1/3 | — |
| Ollama · Q8_0 | 512 | 4 | Off | 3/3 | 518.81 | 1,108.42 | 31.01 | 98.35 | — | — | — |
| Ollama · Q8_0 | 512 | 4 | MTP | 3/3 | 483.34 | 1,208.72 | 40.84 | 112.29 | 1,031 / 1,460 | 2/12 | — |
| Ollama · Q8_0 | 512 | 8 | Off | 3/3 | 261.80 | 2,321.35 | 20.26 | 119.24 | — | — | — |
| Ollama · Q8_0 | 512 | 8 | MTP | 3/3 | 239.54 | 2,577.61 | 25.60 | 132.58 | 2,041 / 2,976 | 2/24 | — |
| Ollama · Q8_0 | 4,096 | 1 | Off | 3/3 | 2,173.74 | 2,007.47 | 50.44 | 28.26 | — | — | — |
| Ollama · Q8_0 | 4,096 | 1 | MTP | 3/3 | 2,056.08 | 2,085.91 | 64.95 | 31.67 | 242 / 408 | 0/3 | — |
| Ollama · Q8_0 | 16,384 | 1 | Off | 3/3 | 2,216.96 | 7,626.50 | 49.57 | 12.53 | — | — | — |
| Ollama · Q8_0 | 16,384 | 1 | MTP | 3/3 | 2,028.23 | 8,328.85 | 63.97 | 12.14 | 238 / 423 | 0/3 | — |
| PolyStrata · Q8_0 | 512 | 1 | Off | 3/3 | 1,149.27 | 479.76 | 42.53 | 36.93 | — | — | — |
| PolyStrata · Q8_0 | 512 | 1 | MTP | 3/3 | 1,623.34 | 343.76 | 75.48 | 63.35 | 260 / 408 | 0/3 | — |
| PolyStrata · Q8_0 | 512 | 4 | Off | 3/3 | 1,720.83 | 787.82 | 26.18 | 90.92 | — | — | — |
| PolyStrata · Q8_0 | 512 | 4 | MTP | 3/3 | 1,282.22 | 1,291.04 | 27.98 | 86.62 | 700 / 819 | 12/12 | — |
| PolyStrata · Q8_0 | 512 | 8 | Off | 3/3 | 1,745.95 | 1,446.83 | 16.75 | 113.35 | — | — | — |
| PolyStrata · Q8_0 | 512 | 8 | MTP | 3/3 | 1,301.15 | 2,453.21 | 17.04 | 99.98 | 1,397 / 1,639 | 24/24 | — |
| PolyStrata · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,776.62 | 2,565.29 | 43.64 | 23.60 | — | — | — |
| PolyStrata · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,892.53 | 2,193.57 | 63.71 | 30.57 | 235 / 367 | 0/3 | — |
| PolyStrata · Q8_0 | 16,384 | 1 | Off | 3/3 | 2,194.04 | 7,794.95 | 47.29 | 12.21 | — | — | — |
| PolyStrata · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,814.36 | 9,212.50 | 61.24 | 11.41 | 237 / 328 | 0/3 | — |

## Thor

| Engine · weights | Prompt | Streams | Mode | Valid bursts | Prefill | TTFT | Decode | Total | Accepted / offered | Text matches | Issues |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| llama.cpp · APEX | 512 | 1 | Off | 3/3 | 897.83 | 583.41 | 49.39 | 40.59 | — | — | — |
| llama.cpp · APEX | 512 | 1 | MTP | 3/3 | 912.87 | 576.74 | 70.92 | 54.06 | 255 / 372 | 2/3 | — |
| llama.cpp · APEX | 512 | 4 | Off | 3/3 | 288.16 | 1,926.54 | 28.70 | 80.60 | — | — | — |
| llama.cpp · APEX | 512 | 4 | MTP | 3/3 | 304.04 | 1,856.29 | 37.28 | 96.52 | 1,014 / 1,516 | 1/12 | — |
| llama.cpp · APEX | 512 | 8 | Off | 3/3 | 142.97 | 3,935.46 | 18.37 | 94.20 | — | — | — |
| llama.cpp · APEX | 512 | 8 | MTP | 3/3 | 146.48 | 3,884.72 | 20.12 | 96.16 | 2,026 / 3,024 | 4/24 | — |
| llama.cpp · APEX | 4,096 | 1 | Off | 3/3 | 1,150.27 | 3,640.17 | 48.17 | 20.39 | — | — | — |
| llama.cpp · APEX | 4,096 | 1 | MTP | 3/3 | 1,216.27 | 3,459.68 | 64.33 | 23.54 | 247 / 397 | 0/3 | — |
| llama.cpp · APEX | 16,384 | 1 | Off | 3/3 | 1,164.30 | 14,284.69 | 47.17 | 7.54 | — | — | — |
| llama.cpp · APEX | 16,384 | 1 | MTP | 3/3 | 1,204.01 | 13,841.32 | 60.37 | 8.02 | 231 / 442 | 0/3 | — |
| LocalAI · APEX | 512 | 1 | Off | 3/3 | 988.76 | 535.22 | 56.95 | 46.26 | — | — | — |
| LocalAI · APEX | 512 | 1 | MTP | 3/3 | 959.14 | 553.30 | 70.68 | 54.48 | 249 / 391 | 1/3 | — |
| LocalAI · APEX | 512 | 4 | Off | 3/3 | 356.29 | 1,503.20 | 29.42 | 88.01 | — | — | — |
| LocalAI · APEX | 512 | 4 | MTP | 3/3 | 343.98 | 1,588.12 | 37.16 | 98.20 | 1,007 / 1,529 | 2/12 | — |
| LocalAI · APEX | 512 | 8 | Off | 3/3 | 171.77 | 3,172.53 | 19.58 | 106.16 | — | — | — |
| LocalAI · APEX | 512 | 8 | MTP | 3/3 | 164.59 | 3,334.57 | 22.16 | 108.89 | 2,034 / 3,012 | 2/24 | — |
| LocalAI · APEX | 4,096 | 1 | Off | 3/3 | 1,428.23 | 2,900.57 | 56.12 | 24.74 | — | — | — |
| LocalAI · APEX | 4,096 | 1 | MTP | 3/3 | 1,362.06 | 3,052.46 | 67.70 | 26.00 | 246 / 398 | 0/3 | — |
| LocalAI · APEX | 16,384 | 1 | Off | 3/3 | 1,421.87 | 11,634.36 | 53.21 | 9.12 | — | — | — |
| LocalAI · APEX | 16,384 | 1 | MTP | 3/3 | 1,352.04 | 12,257.28 | 66.42 | 9.03 | 243 / 408 | 0/3 | — |
| Ollama · APEX | 512 | 1 | Off | 3/3 | 894.20 | 596.60 | 48.79 | 39.90 | — | — | — |
| Ollama · APEX | 512 | 1 | MTP | 3/3 | 829.05 | 664.36 | 76.74 | 55.58 | 261 / 355 | 0/3 | — |
| Ollama · APEX | 512 | 4 | Off | 3/3 | 303.27 | 1,839.83 | 29.20 | 82.71 | — | — | — |
| Ollama · APEX | 512 | 4 | MTP | 3/3 | 280.38 | 1,927.56 | 39.24 | 94.83 | 1,045 / 1,419 | 1/12 | — |
| Ollama · APEX | 512 | 8 | Off | 3/3 | 150.97 | 3,766.64 | 19.07 | 97.97 | — | — | — |
| Ollama · APEX | 512 | 8 | MTP | 3/3 | 137.27 | 4,148.54 | 19.25 | 91.83 | 2,038 / 2,992 | 5/24 | — |
| Ollama · APEX | 4,096 | 1 | Off | 2/3 | excluded | excluded | excluded | excluded | — | — | 1 degenerate |
| Ollama · APEX | 4,096 | 1 | MTP | 2/3 | excluded | excluded | excluded | excluded | 253 / 375 | 1/3 | 1 degenerate |
| Ollama · APEX | 16,384 | 1 | Off | 3/3 | 1,204.33 | 13,797.53 | 46.64 | 7.74 | — | — | — |
| Ollama · APEX | 16,384 | 1 | MTP | 3/3 | 1,082.23 | 15,350.81 | 62.95 | 7.39 | 234 / 436 | 0/3 | — |
| PolyStrata · APEX | 512 | 1 | Off | 3/3 | 1,004.12 | 535.05 | 53.03 | 43.69 | — | — | — |
| PolyStrata · APEX | 512 | 1 | MTP | 3/3 | 1,022.16 | 529.33 | 74.60 | 57.35 | 246 / 340 | 1/3 | — |
| PolyStrata · APEX | 512 | 4 | Off | 3/3 | 1,024.41 | 1,278.55 | 26.50 | 84.36 | — | — | — |
| PolyStrata · APEX | 512 | 4 | MTP | 3/3 | 1,022.88 | 1,281.14 | 31.87 | 95.46 | 714 / 804 | 12/12 | — |
| PolyStrata · APEX | 512 | 8 | Off | 3/3 | 1,021.34 | 2,314.86 | 16.97 | 104.39 | — | — | — |
| PolyStrata · APEX | 512 | 8 | MTP | 3/3 | 1,030.08 | 2,289.24 | 16.82 | 102.04 | 1,418 / 1,615 | 6/24 | — |
| PolyStrata · APEX | 4,096 | 1 | Off | 3/3 | 1,233.85 | 3,345.03 | 52.21 | 22.16 | — | — | — |
| PolyStrata · APEX | 4,096 | 1 | MTP | 3/3 | 1,229.44 | 3,358.62 | 73.15 | 25.12 | 231 / 338 | 0/3 | — |
| PolyStrata · APEX | 16,384 | 1 | Off | 3/3 | 1,210.39 | 13,559.02 | 52.29 | 8.01 | — | — | — |
| PolyStrata · APEX | 16,384 | 1 | MTP | 3/3 | 1,200.86 | 13,674.66 | 73.78 | 8.32 | 234 / 353 | 0/3 | — |
| Strata · Balanced | 512 | 1 | Off | 3/3 | 821.17 | 624.93 | 41.56 | 34.73 | — | — | — |
| Strata · Balanced | 512 | 1 | MTP | 3/3 | 816.07 | 628.81 | 41.93 | 34.99 | 237 / 335 | 3/3 | — |
| Strata · Balanced | 512 | 4 | Off | 3/3 | 246.37 | 2,080.34 | 17.53 | 54.95 | — | — | — |
| Strata · Balanced | 512 | 8 | Off | 3/3 | 125.48 | 4,084.49 | 9.21 | 57.35 | — | — | — |
| Strata · Balanced | 4,096 | 1 | Off | 3/3 | 901.83 | 4,545.93 | 41.83 | 16.85 | — | — | — |
| Strata · Balanced | 4,096 | 1 | MTP | 3/3 | 774.04 | 5,295.90 | 35.16 | 14.38 | 221 / 348 | 3/3 | — |
| Strata · Balanced | 16,384 | 1 | Off | 3/3 | 894.00 | 18,340.29 | 41.78 | 5.99 | — | — | — |
| Strata · Balanced | 16,384 | 1 | MTP | 3/3 | 735.56 | 22,287.81 | 35.04 | 4.94 | 226 / 345 | 3/3 | — |
| Basalt · NVFP4 | — | — | — | — | — | — | — | — | — | — | unsupported on Thor |
| llama.cpp · Q8_0 | 512 | 1 | Off | 3/3 | 886.57 | 621.13 | 41.48 | 34.70 | — | — | — |
| llama.cpp · Q8_0 | 512 | 1 | MTP | 3/3 | 935.61 | 594.39 | 59.78 | 47.12 | 255 / 377 | 0/3 | — |
| llama.cpp · Q8_0 | 512 | 4 | Off | 3/3 | 309.53 | 1,814.60 | 24.88 | 73.98 | — | — | — |
| llama.cpp · Q8_0 | 512 | 4 | MTP | 3/3 | 327.75 | 1,739.20 | 33.95 | 90.24 | 1,021 / 1,492 | 4/12 | — |
| llama.cpp · Q8_0 | 512 | 8 | Off | 3/3 | 156.86 | 3,586.21 | 16.82 | 92.01 | — | — | — |
| llama.cpp · Q8_0 | 512 | 8 | MTP | 3/3 | 155.83 | 3,648.11 | 19.52 | 97.72 | 2,039 / 2,983 | 2/24 | — |
| llama.cpp · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,233.58 | 3,408.02 | 40.55 | 19.57 | — | — | — |
| llama.cpp · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,315.64 | 3,206.49 | 49.66 | 22.24 | 231 / 445 | 0/3 | — |
| llama.cpp · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,256.25 | 13,272.18 | 39.61 | 7.77 | — | — | — |
| llama.cpp · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,297.34 | 12,869.47 | 50.52 | 8.32 | 234 / 433 | 0/3 | — |
| LocalAI · Q8_0 | 512 | 1 | Off | 3/3 | 1,008.61 | 524.25 | 48.88 | 41.09 | — | — | — |
| LocalAI · Q8_0 | 512 | 1 | MTP | 3/3 | 989.98 | 543.05 | 68.98 | 53.33 | 251 / 387 | 0/3 | — |
| LocalAI · Q8_0 | 512 | 4 | Off | 3/3 | 390.15 | 1,382.38 | 26.11 | 81.95 | — | — | — |
| LocalAI · Q8_0 | 512 | 4 | MTP | 3/3 | 374.52 | 1,455.45 | 35.92 | 101.71 | 1,017 / 1,497 | 1/12 | — |
| LocalAI · Q8_0 | 512 | 8 | Off | 3/3 | 188.21 | 2,909.24 | 18.78 | 105.63 | — | — | — |
| LocalAI · Q8_0 | 512 | 8 | MTP | 3/3 | 177.84 | 3,126.09 | 21.27 | 109.33 | 2,033 / 3,007 | 4/24 | — |
| LocalAI · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,563.97 | 2,643.45 | 48.08 | 24.20 | — | — | — |
| LocalAI · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,498.52 | 2,775.23 | 51.60 | 24.44 | 228 / 454 | 0/3 | — |
| LocalAI · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,565.92 | 10,575.40 | 46.40 | 9.60 | — | — | — |
| LocalAI · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,484.46 | 11,179.85 | 54.74 | 9.47 | 233 / 437 | 0/3 | — |
| Ollama · Q8_0 | 512 | 1 | Off | 3/3 | 846.58 | 652.17 | 39.66 | 33.18 | — | — | — |
| Ollama · Q8_0 | 512 | 1 | MTP | 3/3 | 866.42 | 629.57 | 68.03 | 51.29 | 261 / 350 | 2/3 | — |
| Ollama · Q8_0 | 512 | 4 | Off | 3/3 | 342.94 | 1,558.65 | 25.49 | 78.35 | — | — | — |
| Ollama · Q8_0 | 512 | 4 | MTP | 3/3 | 295.11 | 1,860.71 | 36.68 | 91.25 | 1,042 / 1,423 | 1/12 | — |
| Ollama · Q8_0 | 512 | 8 | Off | 3/3 | 163.53 | 3,430.93 | 17.14 | 89.06 | — | — | — |
| Ollama · Q8_0 | 512 | 8 | MTP | 3/3 | 148.67 | 3,725.43 | 20.92 | 102.65 | 2,044 / 2,964 | 5/24 | — |
| Ollama · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,355.08 | 3,060.98 | 42.44 | 21.13 | — | — | — |
| Ollama · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,212.78 | 3,459.73 | 53.97 | 22.01 | 238 / 419 | 0/3 | — |
| Ollama · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,306.43 | 12,636.26 | 40.97 | 8.14 | — | — | — |
| Ollama · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,167.06 | 14,156.03 | 54.23 | 7.76 | 243 / 409 | 0/3 | — |
| PolyStrata · Q8_0 | 512 | 1 | Off | 3/3 | 790.37 | 1,599.44 | 46.33 | 29.32 | — | — | — |
| PolyStrata · Q8_0 | 512 | 1 | MTP | 3/3 | 1,275.85 | 432.91 | 71.31 | 57.95 | 247 / 315 | 0/3 | — |
| PolyStrata · Q8_0 | 512 | 4 | Off | 3/3 | 1,322.48 | 993.34 | 25.97 | 86.90 | — | — | — |
| PolyStrata · Q8_0 | 512 | 4 | MTP | 3/3 | 1,266.12 | 1,097.68 | 32.66 | 101.95 | 713 / 808 | 12/12 | — |
| PolyStrata · Q8_0 | 512 | 8 | Off | 3/3 | 1,287.08 | 1,852.16 | 16.79 | 108.74 | — | — | — |
| PolyStrata · Q8_0 | 512 | 8 | MTP | 3/3 | 1,311.64 | 1,817.09 | 19.59 | 122.74 | 1,422 / 1,618 | 24/24 | — |
| PolyStrata · Q8_0 | 4,096 | 1 | Off | 3/3 | 1,382.29 | 2,987.71 | 45.54 | 22.16 | — | — | — |
| PolyStrata · Q8_0 | 4,096 | 1 | MTP | 3/3 | 1,595.14 | 2,593.88 | 70.07 | 29.05 | 234 / 342 | 3/3 | — |
| PolyStrata · Q8_0 | 16,384 | 1 | Off | 3/3 | 1,409.87 | 11,642.74 | 47.54 | 8.94 | — | — | — |
| PolyStrata · Q8_0 | 16,384 | 1 | MTP | 3/3 | 1,548.00 | 10,618.08 | 72.26 | 10.34 | 240 / 326 | 3/3 | — |

<!-- end draft tables -->

## Model support and draft settings

The [APEX and Q8_0 files](../harness/draft/http-native/http/README.md) have 41 blocks and one NextN prediction layer. The [mixed NVFP4 GGUF](../data/extended/rtx5090/nvfp4/tensors.csv) has 40 blocks, no NextN metadata and no tensors for block 40. It lacks an embedded MTP head. Basalt uses a different NVFP4 file. Its release supports SM 120 and SM 121. Thor uses SM 110.

The HTTP tests request a maximum of three proposals per step. The LocalAI fixed policy removes the stream-count pause. Ollama enables backend draft sampling. PolyStrata and Basalt use four-token verification windows that include the current token. The PolyStrata batch scheduler can offer one draft per active slot per step. Strata uses a separate MTP file. Its batch path does not support drafting on this revision.

The [HTTP instructions](../harness/draft/http-native/http/README.md) and [native instructions](../harness/draft/http-native/native/README.md) list the exact settings. To rebuild both the detailed tables and the per-device summaries from the checked-in records, run `python3 harness/extended/report.py` from the repository root.
