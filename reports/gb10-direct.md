# GB10 experiment with direct packing for Qwen4 experts

The prototype cut median paired time to first token by **2.35% at 4,096 tokens** and **2.05% at 16,384 tokens**. Prefill improved in all six paired requests at each length. Decode ran slightly slower in nine of the twelve pairs.

These are results for one experimental binary and one [mixed WhiskyAKM GGUF](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a). **Do not deploy the prototype.** It assumes all eight expert IDs are active. A masked ID (`-1`) can leave a row of the down projection unwritten. The single-GPU setup uses ordinary top-k routing with all experts on the GPU. The profiler did not record individual IDs.

## Single-stream performance

Mode 0 retains the existing operator path. Mode 1 enables direct packing for eligible shapes. Each cell gives the median for that mode. The last two columns summarize percentage changes within matching pairs. Negative time changes mean a shorter wait.

| Prompt tokens | Metric | Mode 0 | Mode 1 | Median paired change | Paired range |
|---:|---|---:|---:|---:|---:|
| 4,096 | Prefill, tokens/s | 2,731.07 | 2,787.14 | +2.23% | +1.63 to +3.11% |
| 4,096 | First token, ms | 1,570.73 | 1,532.99 | −2.35% | −3.36 to −1.81% |
| 4,096 | Decode, tokens/s | 58.39 | 58.35 | −0.66% | −1.28 to +0.42% |
| 4,096 | Total output, tokens/s | 34.20 | 34.50 | +0.61% | +0.21 to +1.48% |
| 16,384 | Prefill, tokens/s | 2,796.40 | 2,853.14 | +2.12% | +1.43 to +2.39% |
| 16,384 | First token, ms | 6,050.55 | 5,930.18 | −2.05% | −2.71 to −1.07% |
| 16,384 | Decode, tokens/s | 57.56 | 57.05 | −0.89% | −1.75 to +0.48% |
| 16,384 | Total output, tokens/s | 15.48 | 15.69 | +1.20% | +0.80 to +1.85% |

The server started fresh for each launch in order `0a 1a 1b 0b 0c 1c`. Each launch ran the 4,096-token prompts first, then the 16,384-token prompts. Each length had one warmup and two timed requests. Pairs use the same letter and prompt. The six pairs reuse two prompts across three launches. They give a range of observations on one GPU. They cannot establish a typical gain for other workloads.

Each request generated 128 tokens without drafting or prompt reuse. Total output rate includes prompt processing. Decode covers the interval after the first token. The timings exclude startup, warmups, profiling and buffer checks. The SHA-256 hashes of the streamed completion text matched for all 18 greedy request pairs including warmups. Text matches do not establish token ID or logit equality.

## What ran on the GPU

The existing gate and up projections use NVFP4 experts and apply SwiGLU. They write an intermediate result that a separate kernel packs into Q8_1 for the Q5_K down projection. The prototype writes the packed rows directly and reuses the expert routing map. It targets 2,044 or 2,048 tokens in one batch, with input width 2,048, hidden width 512 and eight of 256 experts per token.

Separate [CUPTI traces](../data/gb10-direct/profile.csv) counted kernel launches between request start and first text. The counts below are for one request per length and mode after warmup. The corresponding warmups had the same counts.

| Tokens | Mode | Gate and up | Separate packing | Routing | Direct packing | Down |
|---:|---:|---:|---:|---:|---:|---:|
| 4,096 | 0 | 78 | 78 | 156 | 0 | 78 |
| 4,096 | 1 | 0 | 0 | 78 | 78 | 78 |
| 16,384 | 0 | 312 | 312 | 624 | 0 | 312 |
| 16,384 | 1 | 0 | 0 | 312 | 312 | 312 |

The CSV also gives sums of kernel durations. They can overlap. Use the separate uninstrumented runs for latency. A [4,096-token buffer check](../data/gb10-direct/shadow.csv) disabled CUDA graphs and compared the packed bytes with the existing path. All 39 comparisons at each batch size matched. That check covers the packer only.

## Output and scheduling controls

A separate pass at temperature 0.65 and seed 1 used one warmup and one timed request per length and mode. All four paired text hashes matched. This small sample does not test model quality. All four profiled greedy pairs also matched.

For the concurrent controls, each stream received 512 prompt tokens. Each stream count ran in order `0a 1a 1b 0b`, with one warmup and three measured bursts per launch. The table gives median total output rates across six measured bursts per mode. Hash counts include warmups.

| Streams | Mode 0, tokens/s | Mode 1, tokens/s | Median paired change | Paired range | Equal text across modes |
|---:|---:|---:|---:|---:|---:|
| 4 | 118.00 | 116.38 | −1.28% | −4.74 to +2.92% | 10/32 |
| 8 | 150.39 | 154.48 | +0.77% | −2.50 to +6.52% | 5/64 |

Output also varied [between launches a and b of the same mode](../data/gb10-direct/repeats.csv). At four streams each mode repeated 5 of 16 completions exactly. At eight streams mode 0 repeated 2 of 32 and mode 1 repeated 6 of 32. The scheduler can combine several requests into one prompt batch. These controls have no kernel trace, so they cannot establish which batches used direct packing or attribute text changes to it. Neither stream count shows a consistent throughput gain.

## Reproduction

The [replay instructions](../harness/gb10-direct/README.md) pin the model, workload, compiler options and source hashes. The run used [LocalAI afefec7e](https://github.com/mudler/LocalAI/commit/afefec7eb9a389dea0f902e233c8cd8aa53c5e6c) patches over [llama.cpp d6affb53](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522), plus an experimental CUDA change. Both modes used the same standalone `llama-server` executable. `PROBE_PACK` selected the operator path.

The server used a shared 32,768-token context, FP16 key and value caches, Flash Attention, 2,048-token logical and physical batches, CPU per-layer token embeddings and no weight repacking. The [paired measurements](../data/gb10-direct/bursts.csv) include warmups and separate control runs. No burst registered server disk reads or sampled process swap.
