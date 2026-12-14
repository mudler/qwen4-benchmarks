# Routed expert precision in the Qwen4 benchmarks

The [APEX and native pack tables](../README.md#rtx-5090-apex-and-native-packs) compare three weight files. Bits per weight (BPW) below cover the routed experts' gate, up, and down projections in the 40 base layers. The per-layer embedding table (PLE) is separate.

| File | Routed expert storage | Mean routed BPW | PLE |
|---|---|---:|---|
| [APEX I-Balanced v2](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/blob/17f573d037559d453433d03d220db4be3222565b/Qwen4-35B-A3B-APEX-I-Balanced.gguf) | Q5_K and Q6_K | 5.74 | IQ4_NL |
| [Strata Balanced](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/blob/be0314cb8e869650794a139c336a62af475ec561/README.md) | Precision varies by layer and expert | 4.85 | Separate Q8_0 GGUF |
| [Basalt NVFP4](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/blob/4fb875b2d5464e9e0db9071a43d78f9786720b03/README.md) | NVFP4 | 4.50 | IQ4_NL |

Stock llama.cpp, LocalAI, Ollama, and PolyStrata use the same APEX file in those tables. See the [server settings](../data/extended/gb10/README.md) and [native file hashes](../harness/extended/native/README.md).

The APEX GGUF header lists 31 Q5_K and nine Q6_K tensors for **each** projection. Each tensor holds 256 experts with 2,048 × 512 weights each. The [block layouts](https://github.com/ggml-org/llama.cpp/blob/d6affb538d63b02a8d7166b8a0ff3a1add18d522/ggml/src/ggml-common.h#L345-L368) use 176 and 210 bytes per 256 weights, including metadata. The mean is `(31 × 5.5 + 9 × 6.5625) / 40 = 5.7390625` BPW. The [tensor listing script](../harness/extended/rtx5090/nvfp4/tensors.py) also counts one Q8_0 tensor per projection in block 40. The header marks one extra prediction layer. These runs disabled drafting, so the calculation excludes that layer.

Strata reports its own average in the linked model card. [Basalt](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/docs/precision/qwen4-35b-a3b.md) stores four bits per weight plus eight scale bits per 16 weights. Its additional FP32 scale per matrix leaves the rounded figure unchanged.

These figures exclude shared experts and other model weights. They cannot establish output quality or explain a speed difference across engines. The engines also differ in memory placement, kernels, and request handling.
