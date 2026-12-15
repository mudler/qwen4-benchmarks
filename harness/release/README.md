# Replay the LocalAI release comparison

The [results](../../reports/release.md) compare complete LocalAI API stacks. Each arm uses its own frontend, gRPC server, llama.cpp revision and patch series. The same [model settings](qwen4.yaml) apply to both. Automatic decisions such as draft length and layer placement can differ by revision. This test cannot isolate an individual patch.

## Recalculate the summary

From the repository root, use Python 3 to run the parser tests and reproduce the public table.

```bash
python3 -B -m unittest discover -s harness/release
python3 harness/release/summary.py data/release --check
```

The [measurements file](../../data/release/measurements.json) groups bursts by device, model, number of streams, input length, arm, launch pair and attempt. Each burst records its repetition number, rates, latency, output hashes by input index, streamed chunk counts, backend draft counters and disk-read change when available. Request text and process logs stay local. The [summary](../../data/release/summary.json) includes the revisions, weight hashes and number of successful matched launches. A missing counter is null. A failed trial produces no speed measurement in the summary.

## Run on a GPU

Use a fresh directory on Linux with one idle GPU of the target type. The runner checks for an NVIDIA GeForce RTX 5090 on x86-64 or an NVIDIA Thor or GB10 on Arm64. It downloads the APEX weights for all devices and the Q8_0 shards on the RTX 5090. Reserve space for the models, two builds and logs. Leave TCP port 19398 free. Clear any LocalAI or llama.cpp environment overrides.

Install Git, curl, jq, GCC, GNU patch, pkg-config, CMake, Ninja, CUDA with nvcc, Python 3 and Go with toolchain 1.26.12. Install the system development packages for gRPC++, protobuf, Abseil, JPEG, zlib and OpenSSL, including `grpc_cpp_plugin`. The builds used protoc 31.1 for Go generation with protoc-gen-go 1.34.2 and protoc-gen-go-grpc 1.4.0. Set `PROTOC_FOR_GO` to the Go build’s protoc executable if needed. Use the system protobuf compiler for the matching C++ development libraries. Put the Go generators on PATH. Set `LOCALAI` to an absolute path to a Git clone containing both [v5.2.0](https://github.com/mudler/LocalAI/commit/238b1cbdb5d3c60cb33e62f3afef347c520a6921) and [16714e5e](https://github.com/mudler/LocalAI/commit/16714e5e468e4a9b4dcd6c42c61d0067e1afc57b).

[Recreate the prompts](../extended/README.md#recreate-the-prompts). Start in the benchmark repository root.

```bash
export LOCALAI
H="$PWD/harness/release"
P="$PWD/prompts"
mkdir replay-release
cd replay-release
cp "$P"/pp*.jsonl .
bash "$H/build.sh"
bash "$H/run.sh"
```

The [builder](build.sh) downloads and verifies the published v5.2.0 frontend binary. It compiles the master frontend with an empty embedded UI entry point because the test disables the web UI. For each backend it checks the pin, applies that revision's patches, builds the shared libraries and [links the gRPC service](link.sh). To check revision selection and patch application without compiling, use `bash "$H/build.sh" --prepare-only` in an empty directory.

## Workload and timing

The [launcher](launch.py) creates fresh model, data and backend directories for each process. The [client](trial.py) waits for the ready endpoint, then sends raw prompts to `/v1/completions` with streaming enabled. Requests in a burst start at a barrier. Each asks for 128 tokens with temperature zero, seed 1 and prompt caching disabled. The model can stop early.

The test runs release then master in pair a and reverses the order in pair b. The first burst at 512 input tokens includes model loading after API readiness. It excludes process startup and can benefit from the operating system file cache. The first burst at each new length is a warmup. On Arm64 we sent 4,096 and 16,384 tokens in the same single-stream APEX process after the 512-token bursts. The 16,384-token requests in this sequence share prefixes with the 4,096-token set. We repeat the 16,384-token workload in fresh processes after the Arm64 matrix. The RTX 5090 replay runs 16,384 tokens only in fresh processes, before the four-stream launches. Each of its four prompts starts with a different word. Only those separate processes contribute to the main 16,384-token row. Each input length then has three timed bursts. Long prompts and Q8_0 use separate cases. Q8_0 uses only 512-token inputs.

- Overall output rate divides the total completion tokens by the interval from first request start to last response end.
- Decode rate divides 127 by the seconds from first to last nonempty streamed text per request. A chunk can contain several tokens.
- Time to first text starts at request dispatch and includes model loading on the initial burst.
- Prefill uses the server prompt evaluation count and duration. It excludes client transport and model loading.

The [collector](collect.py) checks the selected configuration and one complete set of backend counters per request. It matches counters to the log interval of a burst. It checks that evaluated and cached tokens add up to the requested input length and that each stream generated 128 tokens. For 16,384-token requests with 14,336 evaluated tokens, it requires both the checkpoint log and the API's usage details to confirm 2,048 cached tokens. Matched launches must agree on cache state. The summary stores the original sequence under `checkpoint_rows` and computes prefill using only new tokens. It rejects any cached tokens during the separate 16,384-token run. Failed launches, competing GPU work and measured competing CPU use of at least one core invalidate the launch. The runner retries CPU interference once. Disk reads and swap remain visible because memory pressure can differ between revisions.

For each burst the summary uses the median across requests for decode, first text and prefill. It then takes the median across all warm bursts in matched launch pairs. A complete row has two launch pairs and six warm bursts per arm. A partial row uses one matched pair. An unpaired result has no reported speed. To repeat the export from three local replay directories, use `python3 "$H/collect.py" measurements --date "$(date -u +%F)" --rtx5090 "$RTX" --thor "$THOR" --gb10 "$GB10"`, then `python3 "$H/summary.py" measurements`. If devices ran on different days, pass the corresponding UTC dates with `--thor-date`, `--gb10-date` or `--rtx5090-date`.
