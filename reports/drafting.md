# Qwen4 drafting by GPU

Each pair compares the same engine, weights and interface with multi-token prediction (MTP) off and on. **The original Basalt results used no drafting.** The [launch script](../harness/extended/native/launch.sh) sets `--spec 0 --suffix-draft 0`. The original RTX 5090 and GB10 logs each recorded zero proposals and zero acceptances in 60 DONE and 48 BDONE events, including warmups.

These are separate runs from the [single-stream RTX 5090 trial](../harness/draft/README.md) and the [GB10 prompt tests](dflash2-drafting.md). The earlier patched llama.cpp trial ran the standalone server. The LocalAI replay uses the API and gRPC backend.

[Request records](../data/draft/http-native/) · [All medians and ranges](../data/draft/http-native/summary.csv) · [HTTP replay](../harness/draft/http-native/http/README.md) · [Native replay](../harness/draft/http-native/native/README.md)

## Coverage and exclusions

The first Thor runs cover stock llama.cpp and LocalAI over HTTP and native PolyStrata on APEX I-Balanced v2. All three used CUDA 13.0.88, driver 595.78 and SM 110 builds. A row marked **no verified run** means that the replay has no verified measurement for that configuration. The earlier baseline tables remain separate.

On Thor, stock llama.cpp reported 42 of 42 layers on the GPU with both settings. With one stream and 512 input tokens, MTP raised decode from 49.39 to 70.92 tokens/s. At eight streams total throughput changed from 94.20 to 96.16 tokens/s. Only four of 24 responses matched at eight streams. [Binary hashes](../data/draft/http-native/thor/http.sha256) identify the HTTP servers and libraries.

LocalAI reported a fixed limit of three draft tokens even with eight streams. Single-stream decode at 16,384 tokens rose from 53.21 to 66.42 tokens/s, but TTFT increased by 623 ms. Total output for that prompt length stayed close to 9 tokens/s. At eight streams and 512 input tokens, MTP changed 22 of 24 responses. The comparison uses the [LocalAI gRPC backend](https://github.com/mudler/LocalAI/tree/d946572e06c800d37da341cef4dd672adf343543/backend/cpp/llama-cpp) and v5.2.0 frontend.

The [Thor PolyStrata build](../data/draft/http-native/thor/native.sha256) in the control loaded all 10,240 routed experts. MTP loaded 10,496, including the prediction layer. With 512-token inputs, MTP raised single-stream decode from 53.03 to 74.60 tokens/s. At four streams total throughput rose from 84.36 to 95.46. At eight it fell from 104.39 to 102.04. Only one of the three single-stream responses and six of 24 eight-stream responses matched the control. This trial cannot establish a general advantage at higher concurrency.

## Reading the tables

Each stream receives one prompt and can generate up to 128 tokens. Context is set to 32,768 tokens. Stock llama.cpp and LocalAI share that capacity across streams. Ollama and Basalt set it per slot. The Strata and PolyStrata options specify a maximum. Their allocation across streams can differ.

The tables show medians over three measured bursts after one warmup. Timing starts at the client. HTTP includes text processing. The native engines receive token IDs. Prefill comes from the engine. Time to first token (TTFT) uses milliseconds. Decode divides the 127 remaining tokens by elapsed time from first to last token or nonempty text fragment. Total divides all output tokens by wall time from the first request to the last completion, including prefill. Rates use tokens/s.

All streams must read the full prompt, generate 128 tokens and pass the repetition and drafting checks. A failed burst excludes rates for that setting. **n/a** marks a missing metric. Proposal counts and text matches cover measured requests, including excluded ones. The engine can offer more tokens than it generates. Accepted proposals cannot exceed either count. Matches compare SHA-256 digests of the same request with MTP on and off. Different text can change both acceptance and speed. Exact matches cannot establish model quality.

<!-- draft tables -->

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
| Ollama · APEX | — | — | — | — | — | — | — | — | — | — | no verified run |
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
| Strata · Balanced | — | — | — | — | — | — | — | — | — | — | no verified run |
| Basalt · NVFP4 | — | — | — | — | — | — | — | — | — | — | unsupported on Thor |

<!-- end draft tables -->

## Model support and draft settings

The [APEX and Q8_0 files](../harness/draft/http-native/http/README.md) have 41 blocks and one NextN prediction layer. The [mixed NVFP4 GGUF](../data/extended/rtx5090/nvfp4/tensors.csv) has 40 blocks, no NextN metadata and no tensors for block 40. It lacks an embedded MTP head. Basalt uses a different NVFP4 file. Its release supports SM 120 and SM 121. Thor uses SM 110.

The HTTP tests request a maximum of three proposals per step. The LocalAI fixed policy removes the stream-count pause. Ollama enables backend draft sampling. PolyStrata and Basalt use four-token verification windows that include the current token. The PolyStrata batch scheduler can offer one draft per active slot per step. Strata uses a separate MTP file. Its batch path does not support drafting on this revision.

The [HTTP instructions](../harness/draft/http-native/http/README.md) and [native instructions](../harness/draft/http-native/native/README.md) list the exact settings. To rebuild both the detailed tables and the per-device summaries from the checked-in records, run `python3 harness/extended/report.py` from the repository root.
