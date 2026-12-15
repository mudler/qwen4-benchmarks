# Replay the mixed-weight CUDA experiments

The [PRO 6000](../../reports/pro6000.md) and [Q5_K](../../reports/q5-down.md) reports measure the patched llama-server directly. They use the [WhiskyAKM mixed NVFP4 model](https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/tree/7bf7807b760670652d8f68e5255837e0e063e46a) with SHA-256 starting in `d909d490`. The LocalAI API release comparison uses different weights.

## Recalculate the tables

Run these commands from the repository root with Python 3.

```bash
for dir in data/pro6000 data/q5-down/pilot data/q5-down/down; do
    python3 harness/rtx5090-direct/summary.py "$dir"
done
```

See the [CSV definitions](../rtx5090-direct/README.md#check-the-data). For each burst we take the median across streams for server prompt tokens/s, client time to first text and client decode rate. Decode divides the output count minus one by the interval between first and last text. Overall output divides all output tokens by wall time from the first request start to the last response end. We match final bursts by launch pair and repetition, compute each percentage change, then take the median. We exclude warmups, profiles and pairs where either launch had another GPU process, at least one core of competing CPU use, sampled server swap or measured server disk reads. The summary also compares final attempts and matching attempt numbers without the last three filters.

Each single-stream server takes 4,096-token prompts followed by 16,384-token prompts. Each concurrent server takes 512 tokens per stream. We request 128 output tokens, except for the separate 512-output control. Each length has one standard warmup and three measured repetitions, or two in the longer output control. At eight streams the PRO 6000 adds three preliminary warmups and the Q5_K test adds six. Every request starts with zero cached prompt tokens. The native ordered checks in launches a and b run separately before independent streaming requests. They use prompt set 3 at temperature 0 and 0.65 with fixed seeds.

In the Q5_K profiles, `down` counts generic Q5_K launches and `fixed` counts specialized launches. Their duration columns give summed CUDA activity in milliseconds between request start and first text. Kernels may overlap. The pilot has separate profile and contention files with the prefix `pilot-`. Its modes 0 through 3 identify variants in the profile and operator tests. For timed pilot bursts, arm 0 means mode 0 and arm 1 means mode 3. In the two other studies, arm 0 runs the prior server and arm 1 runs the candidate. Their operator tests use the same candidate binary with `LLAMA_LOCALAI_DIRECT_PACK=0` and then unset.

## Build and run

Use one idle Linux GPU of the specified model and a clean environment. We used CUDA 13.2.86 with CUPTI and driver 595.112.07 on RTX PRO 6000 Blackwell Server Edition or 620.70.06 on GeForce RTX 5090. Install GCC, GNU patch, CMake, Ninja, Bash and Python 3. Set `CUPTI_DIR` if needed. Leave port 18221 free. Set `LLAMA` and `LOCALAI` to absolute paths of Git clones containing [467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb) and [eddf425e](https://github.com/mudler/LocalAI/commit/eddf425eef756691fc656e743d13876649e1b37f). [Generate the prompts](../extended/README.md#recreate-the-prompts).

Choose one suite in a new directory. Use `pro6000` for direct packing on 188 SMs, or `pilot` and `down` in separate directories for the RTX 5090 trials. The pilot is an experimental kernel selection test for this exact device and workload.

```bash
export LLAMA LOCALAI
suite=pro6000
H="$PWD/harness/experts-dec15"
P="$PWD/prompts"
mkdir "replay-$suite"
cd "replay-$suite"
cp "$P"/pp*.jsonl .
bash "$H/../extended/rtx5090/nvfp4/chunks/model.sh"
bash "$H/build.sh" "$suite"
bash "$H/run.sh"
```

To check source preparation without a GPU, run `bash "$H/build.sh" "$suite" --prepare-only` in an empty directory. The builder applies the backend patches and operator fixture, verifies file hashes, then applies only the changes under test. The pilot builds a single binary. The other suites keep the original libraries in a separate directory. The runner verifies the model and prompt hashes and the collector checks the actual CUDA library path and recorded settings for each server.

Use `bash "$H/run.sh" --pid1-guest` only on a PRO 6000 guest where one and two separate CUDA processes have been verified to produce one and two PID 1 rows respectively. The default monitor expects host PIDs. The [guest monitor change](pid1.diff) also requires an open GPU descriptor in the child process tree.

The [runner](run.sh) uses the [same client](../rtx5090-direct/client.diff) as the prior RTX 5090 study, with 32,768 context tokens, batch and microbatch sizes of 2,048, unified F16 KV, flash attention, no repacking, no automatic fit and CPU placement for the per-layer token embedding. Server logs, response text and raw traces stay in the replay directory. Only the CSV files in `measurements/` are needed for the summary.
