# Qwen4 drafting by GPU

Each pair compares the same engine, weights and interface with multi-token prediction (MTP) off and on. **The original Basalt results used no drafting.** The [launch script](../harness/extended/native/launch.sh) sets `--spec 0 --suffix-draft 0`. The original RTX 5090 and GB10 logs each recorded zero proposals and zero acceptances in 60 DONE and 48 BDONE events, including warmups.

These are separate runs from the [single-stream RTX 5090 trial](../harness/draft/README.md) and the [GB10 prompt tests](dflash2-drafting.md). The earlier patched llama.cpp trial ran the standalone server. The LocalAI replay uses the API and gRPC backend.

[Request records](../data/draft/http-native/) · [All medians and ranges](../data/draft/http-native/summary.csv) · [HTTP replay](../harness/draft/http-native/http/README.md) · [Native replay](../harness/draft/http-native/native/README.md)

## Coverage and exclusions

A row marked **no verified run** means that the replay has no verified measurement for that configuration. The earlier baseline tables remain separate.

### RTX 5090 observations

The RTX 5090 used driver 620.70.06 and a 575 W power limit. The card reported 32,607 MiB of memory. The [native executable hashes](../data/draft/http-native/rtx5090/native.sha256) and [HTTP server hashes](../data/draft/http-native/rtx5090/http.sha256) identify the builds. Stock llama.cpp and LocalAI keep the APEX per-layer embedding tensor in host memory.

At 512 input tokens, Basalt decode rose from 333.33 to 517.95 tokens/s with MTP. With four streams total throughput rose from 606.09 to 669.55. With eight it stayed near 816. All 45 measured outputs matched across modes. In both runs the second measured 4,096-token response repeated token 15 for 115 consecutive positions. The tables exclude both rows from rate comparisons.

Basalt can return several tokens in one batch event. The checker counts each token, verifies the total against BDONE and uses the first and last event timestamps. This corrects the initial client counts, which recorded events instead of tokens during batch MTP.

The RTX 5090 stock rows use trial 2. A background download overlapped part of the first trial. The replacement ran without transfers and uses the same prompts. The tables include one trial per pair.

On the LocalAI API, MTP raised single-stream decode at 512 tokens from 240.33 to 369.72 tokens/s. At eight streams total throughput fell from 575.84 to 495.55 despite 2,016 accepted proposals. Only two of 24 responses matched at eight streams.

Ollama changed [memory placement](../data/draft/http-native/rtx5090/placement.csv) at eight streams. It reported 42 of 42 layers on the GPU in both modes. The CUDA model buffer fell from 22,571.29 MiB to 20,874.06 MiB and the number of CPU-mapped model buffers rose from 9 to 21. Guest CPU steal time covered 1.36% of sampled CPU time without MTP and 0.60% with it. These runs include loading and warmup. The drop from 172.39 to 85.59 tokens/s cannot be attributed to drafting alone.

PolyStrata reported all routed experts resident at startup. Its three measured 512-token prompt times fell from 501 to 316 to 171 ms without drafting and from 615 to 439 to 323 ms with MTP. The warmup did not stabilize that measurement. The off control decoded 143.28 tokens/s here versus 208.69 in the [earlier run](../data/extended/summary.csv). Three measured prompts from one process cannot establish a stable ranking.

### GB10 observations

GB10 used driver 580.173.02. The [PolyStrata executable](../data/draft/http-native/gb10/native.sha256) started the single-stream control with 9,083 of 10,240 routed experts resident. The MTP process loaded all 10,496. This difference in cache state limits the comparison at 512 tokens. Both concurrent controls started with all experts resident. At four streams all 12 measured outputs matched, and total throughput rose from 104.92 to 124.70 tokens/s.

Basalt matched all 45 outputs across modes. It repeated the same token on the second 4,096-token prompt in both modes, so the table excludes both rates for that length. At 512 tokens, MTP raised single-stream decode from 58.73 to 102.61 tokens/s and eight-stream throughput from 153.10 to 169.44 tokens/s.

### Thor observations

The Thor tests use CUDA 13.0.88 and driver 595.78. Stock llama.cpp, LocalAI and PolyStrata use SM 110 builds.

On Thor, stock llama.cpp reported 42 of 42 layers on the GPU with both settings. With one stream and 512 input tokens, MTP raised decode from 49.39 to 70.92 tokens/s. At eight streams total throughput changed from 94.20 to 96.16 tokens/s. Only four of 24 responses matched at eight streams. [Binary hashes](../data/draft/http-native/thor/http.sha256) identify the HTTP servers and libraries.

LocalAI reported a fixed limit of three draft tokens even with eight streams. Single-stream decode at 16,384 tokens rose from 53.21 to 66.42 tokens/s, but TTFT increased by 623 ms. Total output for that prompt length stayed close to 9 tokens/s. At eight streams and 512 input tokens, MTP changed 22 of 24 responses. The comparison uses the [LocalAI gRPC backend](https://github.com/mudler/LocalAI/tree/d946572e06c800d37da341cef4dd672adf343543/backend/cpp/llama-cpp) and v5.2.0 frontend.

Ollama v0.40.21 returned a three-token loop across at least 48 tokens on the second measured 4,096-token prompt with and without MTP. Both rows exclude rates for that length. At eight streams the server accepted 2,038 of 2,992 proposals, but throughput fell from 97.97 to 91.83 tokens/s.

Strata returned identical text with and without MTP for all nine measured prompts. MTP changed 512-token decode from 41.56 to 41.93 tokens/s. At 16,384 tokens, it reduced decode from 41.78 to 35.04.

The [Thor PolyStrata build](../data/draft/http-native/thor/native.sha256) in the control loaded all 10,240 routed experts. MTP loaded 10,496, including the prediction layer. With 512-token inputs, MTP raised single-stream decode from 53.03 to 74.60 tokens/s. At four streams total throughput rose from 84.36 to 95.46. At eight it fell from 104.39 to 102.04. Only one of the three single-stream responses and six of 24 eight-stream responses matched the control. This trial cannot establish a general advantage at higher concurrency.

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

## GB10

| Engine · weights | Prompt | Streams | Mode | Valid bursts | Prefill | TTFT | Decode | Total | Accepted / offered | Text matches | Issues |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---|
| llama.cpp · APEX | — | — | — | — | — | — | — | — | — | — | no verified run |
| LocalAI · APEX | — | — | — | — | — | — | — | — | — | — | no verified run |
| Ollama · APEX | — | — | — | — | — | — | — | — | — | — | no verified run |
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
| Strata · Balanced | — | — | — | — | — | — | — | — | — | — | no verified run |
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

<!-- end draft tables -->

## Model support and draft settings

The [APEX and Q8_0 files](../harness/draft/http-native/http/README.md) have 41 blocks and one NextN prediction layer. The [mixed NVFP4 GGUF](../data/extended/rtx5090/nvfp4/tensors.csv) has 40 blocks, no NextN metadata and no tensors for block 40. It lacks an embedded MTP head. Basalt uses a different NVFP4 file. Its release supports SM 120 and SM 121. Thor uses SM 110.

The HTTP tests request a maximum of three proposals per step. The LocalAI fixed policy removes the stream-count pause. Ollama enables backend draft sampling. PolyStrata and Basalt use four-token verification windows that include the current token. The PolyStrata batch scheduler can offer one draft per active slot per step. Strata uses a separate MTP file. Its batch path does not support drafting on this revision.

The [HTTP instructions](../harness/draft/http-native/http/README.md) and [native instructions](../harness/draft/http-native/native/README.md) list the exact settings. To rebuild both the detailed tables and the per-device summaries from the checked-in records, run `python3 harness/extended/report.py` from the repository root.
