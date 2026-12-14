# Mixed NVFP4 GGUF on the RTX 5090

We used [WhiskyAKM's GGUF](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a). The [tensor directory](../../../../data/extended/rtx5090/nvfp4/tensors.csv) shows 40 NVFP4 gate tensors, 40 NVFP4 up tensors and 40 Q5_K down tensors for the routed experts. The per-layer lookup table uses IQ4_NL. The attention and recurrent projections use Q8_0. Basalt's native NVFP4 pack contains different weights and has its own runtime.

Build both [servers and the gRPC frontend](../README.md) and obtain the [PolyStrata executable](../../native/README.md) with its expert profile. Use a separate working directory for this experiment. Put the directories build, native, deps, gen and poly here along with local-ai, tokenizer.json, ids.json and the verified prompt files. Install the Python package `tokenizers`. Set `R` to the absolute path of the [RTX 5090 scripts](../).

The launcher uses the filename v2.gguf to select the same placement and load options as the APEX runs. It verifies the file hash before starting the server. Keep this alias in the separate directory.

```sh
curl -fsSL --retry 4 https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/resolve/7bf7807b760670652d8f68e5255837e0e063e46a/qwen4-35b-a3b-iq4_nl-nvfp4.gguf -o nvfp4.gguf
ln -s nvfp4.gguf v2.gguf
python3 "$R/nvfp4/tensors.py" v2.gguf > tensors.csv
bash "$R/nvfp4/run.sh" stock patched localai polystrata
python3 "$R/export.py" runs/nv-*-p* | python3 "$R/nvfp4/label.py" > requests.jsonl
for n in 4 8; do
  python3 "$R/../ingest.py" "runs/frontend-p$n" --device rtx5090 --weights NVFP4-GGUF --mode ple-ram >> requests.jsonl
done
python3 "$R/../native/check.py" tokenizer.json nv-poly/p*.jsonl >> requests.jsonl
python3 "$R/../summary.py" requests.jsonl > summary.csv
python3 "$R/memory.py" runs/nv-*-p* > memory.csv
python3 "$R/steal.py" runs/nv-*-p* > steal.csv
python3 "$R/screen.py" runs/nv-*-p* > screen.jsonl
cat nv-*-guard.json > contention.jsonl
```

## Coverage and checks

The [240 requests](../../../../data/extended/rtx5090/nvfp4/requests.jsonl) cover stock llama.cpp, LocalAI's patched llama-server, the LocalAI API and PolyStrata. All reached 128 tokens. The [summaries](../../../../data/extended/rtx5090/nvfp4/summary.csv) exclude warmups. The [memory counters](../../../../data/extended/rtx5090/nvfp4/memory.csv) cover the standalone servers and single-slot API runs. The API counters cover the frontend process alone.

Both standalone servers reported 222 NVFP4 tensors, 20,829.69 MiB of GPU model buffers and 10,986.57 MiB of CPU model buffers. The LocalAI backend confirmed one, four and eight slots, each with a context limit of 32,768 and unified KV. The [concurrent frontend timing checks](../frontend/README.md) apply here too.

For all nine measured single-stream requests the LocalAI API and patched server returned the same output hashes as stock. At four slots the API and stock matched on 0 of 12 measured outputs. At eight they matched on 2 of 24. Across the same bursts the standalone patched server matched stock on 2 of 12 and 2 of 24. The timing tests cannot establish concurrent output equivalence.

PolyStrata used the same GGUF with its native token-ID interface. It kept all 10,240 routed experts resident at each slot count. All nine measured single-stream response hashes differed from stock. Its 512-token single-stream prefill rates varied from 2,144 to 7,805 tokens/s after one warmup. Treat this short-prompt result as unstable.

The [Strata q4-lite build](https://github.com/Niko1221/Strata/blob/3f72fa282604d2405e00a73c928c5076bc0c0df0/engine/src/q4lite/CMakeLists.txt#L58) disables the GGUF main model reader. A [separate Strata recipe](https://huggingface.co/kennuardo/Qwen4-35B-A3B-NVFP4-Strata-GGUF/tree/1ad0b155e3617f81d98324a2cc1bc5548b519d00) uses another artifact, a different engine target and a conversion step. We omitted it from the same-file comparison.

## Which kernels used FP4?

We traced stock and patched llama-server separately from the timing runs. Each server processed the same 512-token input and generated 128 tokens in one slot. The [launch counts](../../../../data/extended/rtx5090/nvfp4/dispatch.csv) split the server log at the start of the task and at the first generated token. Each arm showed the following launches for NVFP4 weights.

| Interval | Matrix-matrix with Q4 activations | Matrix-matrix with Q8 activations | Matrix-vector | Multi-token MoE matrix-vector |
| --- | ---: | ---: | ---: | ---: |
| Request through first token | 178 | 0 | 142 | 39 |
| After first token | 0 | 0 | 284 | 0 |

The matrix-matrix kernel symbols carried weight type 40 and activation precision 40. The pinned [dispatch code](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/mmq.cuh#L757-L764) selects the Blackwell [FP4 matrix multiply](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/mma.cuh#L1294-L1301) for that combination. The [matrix-vector path](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/mmvq.cu#L46) pairs the NVFP4 weights with [Q8_1 activations](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/vecdotq.cuh#L333-L350).

These traces show hardware FP4 dispatch during prompt processing. They provide no evidence for hardware FP4 matrix-matrix execution during single-stream decode. The counts cover direct launch calls and graph capture. They exclude CUDA graph replay and stream-K fixups. They do not measure instruction counts, time spent in a kernel, or behavior at other batch sizes.

Run from the same directory as the timing tests. The diagnostic client increases log verbosity to expose token boundaries. The trace library records kernel names without reading version-specific argument structures.

```sh
bash "$R/nvfp4/dispatch.sh"
python3 "$R/nvfp4/dispatch.py" runs/nv-dispatch-{stock,patched} > dispatch.csv
```

## Gate fusion and prompt chunks

Both traces show 39 launches with [gate fusion](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/mmq.cuh#L1702-L1711) among the 178 NVFP4 matrix-matrix launches through the first token. The other 139 have fusion disabled. The same interval contains 117 Q5_K matrix-matrix launches with Q8 activations and fusion disabled.

The [symbol counts](../../../../data/extended/rtx5090/nvfp4/mmq.csv) retain the template arguments. Read the [fifth argument](https://github.com/ggml-org/llama.cpp/blob/87fc32a540247fdf74e0f34ed534b6790ed2501b/ggml/src/ggml-cuda/mmq.cuh#L1048-L1054) after the precision. `Lb1E` means fusion enabled and `Lb0E` means disabled. Weight types 40 and 13 identify NVFP4 and Q5_K. The logs contain no tensor IDs, so the counts cannot identify individual experts or layers.

In the separate timing runs, both standalone servers logged `n_batch = 2048` and `n_ubatch = 2048`. The [prompt offsets](../../../../data/extended/rtx5090/nvfp4/chunks.csv) show where each step started. The last two steps processed 2,044 and 4 tokens. LocalAI reported `n_batch = 2048`. Its API log did not show the same step details.

After the two runs above, use Bash to extract the launch counts and offsets. Rep 0 is the warmup.

```bash
export LC_ALL=C
echo 'arm,launches,symbol_prefix' > mmq.csv
echo 'arm,rep,prompt_tokens,step_starts' > chunks.csv
for arm in stock patched; do
  awk '/processing task,/{active=1} /n_gen = [0-9]+, n_remaining =/{exit}
       active && /TRACE _Z9mul_mat_qIL9ggml_type(13|40)E/{print $2}' \
      "runs/nv-dispatch-$arm/server.log" | cut -dv -f1 | sort | uniq -c |
      awk -v arm="$arm" 'BEGIN{OFS=","} {print arm,$1,$2}' >> mmq.csv
  awk -v arm="$arm" '/task.n_tokens = 16384/{active=1; offsets=""}
       active && /cached n_tokens =/{sub(/,$/,"",$14); offsets=offsets " " $14}
       active && /prompt eval time/{print arm "," rep+0 ",16384," substr(offsets,2); rep++; active=0}' \
      "runs/nv-$arm-p1/server.log" >> chunks.csv
done
```
