# AMD Strix Halo (Radeon 8060S) run settings

One AMD Strix Halo APU (Radeon 8060S, gfx1151) with unified LPDDR5X memory. The firmware gives the GPU a 64 GB carve-out and about 32 GB of GTT, and the system sees about 62 GB. The model (APEX I-Balanced v2, 38,006,269,984 bytes) is fully offloaded and does not stream.
The runs use ROCm 7.2.4 (HIP, `ggml-hip` built for gfx1151 only) on Ubuntu 24.04 with a 6.17 kernel. Two servers ran in sequence, each launch fresh for each slot count.

## Files and builds

| Artifact | Revision | SHA-256 |
|---|---|---|
| APEX I-Balanced v2 | [Qwen4-35B-A3B-APEX-GGUF](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF) | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| llama-server (stock) | [llama.cpp 467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb), HIP | `548ecb006fe52e330696ff3c775287f370ca6cb652edae5cc7d130a80e219bf5` |
| llama-server (patched) | same revision with the 63 LocalAI patches of LocalAI master `b59da5c556`, HIP | `749dc4d41b2c7aba1490034d286b362f5622e4f7289f2ff7f88bdf642c245bd4` |

The patched engine is the LocalAI llama.cpp patch series run through `llama-server`, not through the LocalAI API (label `Patched llama.cpp`, as on RTX 5090). Both servers use the [replay commands](../../../harness/extended/README.md#replay-a-server): flash attention, a unified 32,768-token KV pool, batch and microbatch 2,048, no drafting, `-s 1`.
The CMake flags were `-DGGML_HIP=ON -DAMDGPU_TARGETS=gfx1151 -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=OFF`.
The model is loaded from a local copy, not from network storage.

## Files

- `requests.jsonl`: launch 0 of each engine. The tables read this file.
- `repeat-1.jsonl`, `repeat-2.jsonl`: two further launches per engine, alternated (stock first in launch 0 and 2, patched first in launch 1). The tables do not read them because the summary needs one set of three consecutive repetitions. In each launch the median of the three measured bursts is within 1% of the other launches for one stream; with eight streams the medians differ by up to 8%.

## Output checks

At one stream the stock and patched responses are identical for 4,096 and 16,384 tokens and differ for 512 tokens. The difference comes from patch 0040 (Q6_K matrix products with 512 columns use MMQ on this GPU); with the switch off the text matches stock.
With four and eight streams the response text differs between two launches of the same build, so there is no output parity at those stream counts.
The harness output screen flagged one request in the patched eight-stream launch 0 (a text fragment repeated at least eight times). The tables therefore show no rates for that scenario, and the two other launches are in `repeat-1.jsonl` and `repeat-2.jsonl`. In `repeat-2.jsonl`, one stock eight-stream request stopped at 118 tokens (status `short`).
The per-stream prefill rate for four and eight streams comes from the server log of each request and depends on how the server schedules the burst; use the total tokens per second to compare.

## Vulkan

`vulkan-1.jsonl` to `vulkan-3.jsonl` hold the same replay on the RADV Vulkan backend (mode `vulkan`), built from the same two source trees with `-DGGML_VULKAN=ON`. One launch of each engine per file. The tables do not read them. Single-stream decode is 7% to 12% faster than HIP, and eight streams are 6% slower in total throughput.
