# Qwen4 native benchmarks

The client sends token IDs to a resident engine over standard input. Each response contains token IDs and server timings. HTTP timings include different work, such as tokenization and network transport. Compare like interfaces and identical weights.

## Reproduce the Linux x86-64 runs

Use Python 3.12.3 with the tokenizers package, Bash and CUDA 13. Run these commands from this directory. The scripts download all three engines. Each engine needs its own model files.

```sh
bash engines.sh
curl -fsSL https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/be0314cb8e869650794a139c336a62af475ec561/tokenizer/tokenizer.json -o tokenizer.json
python3 ../workload.py tokenizer.json traces
(cd traces && sha256sum -c ../../workload.sha256)
python3 encode.py tokenizer.json traces > ids.json
echo '6183f3b32eb56b3b2b0e946f277959ef0fd58e098aa4cda51ebf683c47040e4b  ids.json' | sha256sum -c -
```

| Engine | Model file | SHA-256 |
| --- | --- | --- |
| [PolyStrata v0.2.20-poly.14](https://github.com/simplexai-labs/PolyStrata/tree/88dcc0ab182b7d8c4f74eea74d8712d57bbb4d9d) | [Qwen4-35B-A3B-APEX-I-Balanced.gguf](https://huggingface.co/mudler/Qwen4-35B-A3B-APEX-GGUF/tree/17f573d037559d453433d03d220db4be3222565b) | `09e87cd53e9ea2416340bc17404f8b772cea8cc57706cb047ab9672cde30f0d0` |
| [Basalt v0.7.3](https://github.com/jesdga95/basalt/tree/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af) | [Qwen4-35B-A3B-NVFP4.basalt](https://huggingface.co/jesdga/Qwen4-35B-A3B-Basalt/tree/4fb875b2d5464e9e0db9071a43d78f9786720b03) | `09bc931b1a7b8e2544fcc2b9d8c567f72e778fd4b4cbad0d7c21f7a74e3d07c0` |
| [Strata v0.2.29](https://github.com/Niko1221/Strata/tree/3f72fa282604d2405e00a73c928c5076bc0c0df0) | [Qwen4-35B-A3B-Balanced.strata](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/be0314cb8e869650794a139c336a62af475ec561) | `8f2ee55fe78b42653909e2d21caa8a120e7e9cf055b4af30506b2beca1340be7` |
| Strata lookup table | [Qwen4-35B-A3B-PLE-Q8_0.gguf](https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/tree/be0314cb8e869650794a139c336a62af475ec561) | `d40e5a44c5859d1a9c215c219feb1108d212898f8f3b74565703e3147d7bbf56` |

Save the files in this directory. Verify their hashes against the table. Set DEVICE to your GPU model. Run each engine separately.

```sh
export DEVICE=rtx5090
GGUF=Qwen4-35B-A3B-APEX-I-Balanced.gguf bash launch.sh polystrata
bash launch.sh basalt
bash launch.sh strata
python3 check.py tokenizer.json *-"$DEVICE"-*/p*.jsonl > requests.jsonl
python3 ../summary.py requests.jsonl > summary.csv
```

## Read the results

The engine starts once per concurrency level. Each test has one warmup (rep 0) and three measured prompts or bursts. The request asks for up to 128 tokens at temperature 0 and seed 1. The context limit is 32,768 tokens. The engines use FP16 KV and run without drafting.

- Prefill speed divides the fresh prompt tokens by the prompt time from the engine's DONE line.
- TTFT starts just before the client writes a burst. It ends at each request's first token.
- Decode speed counts the tokens after the first and divides by the interval from first to last token.
- Wall time ends at the final DONE or BDONE. For BGEN, BADM assigns the first token and its prompt timing to a slot.
- The summary excludes short outputs, mismatched counts and incomplete bursts. A blank rate means the cell lacks three valid repetitions.

Keep per-request JSONL files for analysis. Engine logs can include local paths and generated token IDs.

## Run notes

PolyStrata enables prompt lookup independently of its draft model. We discarded a single-stream trial where `--no-draft` still produced draft tokens. The measured single-stream run added `--lookup 0 --window 1`. On the RTX 5090 the batch runs used `--no-draft` with `--batch 4` or `--batch 8`. They used the standard batch decoder without batch MTP. The reproduction script explicitly disables lookup at all concurrency levels.

The RTX 5090 loaded all 10,240 routed experts into VRAM with the APEX weights. At 512 tokens, single-stream prompt times fell from 779.3 to 206.4 to 74.2 ms across the three measured requests. Treat this result as unstable. The one excluded warmup took 1,821.4 ms.

The event checker matches each first token and DONE line to the slot in the following BADM event. It verifies the token count at BDONE. For each request, it records the SHA-256 of the UTF-8 output decoded with special tokens retained.
