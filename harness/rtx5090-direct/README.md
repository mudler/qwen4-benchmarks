# Replay the RTX 5090 direct packing test

The [report](../../reports/rtx5090-direct.md) compares two CUDA builds using the same mixed Qwen4 weights. It uses the data format and trace reader from the [GB10 holdout](../gb10-holdout/README.md).

## Check the data

Run this command from the repository root with Python 3.

```sh
python3 harness/rtx5090-direct/summary.py data/rtx5090-direct/6b8409fc
python3 harness/rtx5090-direct/summary.py data/rtx5090-direct/37950c8d
python3 harness/rtx5090-direct/summary.py data/rtx5090-direct/isolate
```

The directories for [6b8409fc](../../data/rtx5090-direct/6b8409fc) and [37950c8d](../../data/rtx5090-direct/37950c8d) use the same schema. The suffix `_0` means the original build and `_1` means the candidate.

- `requests.csv` pairs the final attempts by launch letter, prompt length, repetition and input index. `prof` labels instrumented requests, `timed` labels the 128-token runs and `long` labels the 512-token runs. Text counts include the standard warmup at repetition zero. A burst's aggregate output rate and disk-read counter repeat on every request in that burst. `repeat_0` and `repeat_1` compare launches a and b of the same build.
- `attempts.csv` includes every burst, even when the runner retried a launch. Each row gives the median request rate and first-token time within the burst, the aggregate output rate and the server's disk-read counter change in bytes. The primary comparison includes only measured bursts from final launches that passed all checks on both sides. The sensitivity analysis pairs all final attempts and separately pairs matching attempt numbers. It also reports unpaired rates over all attempts and includes a separate eight-stream comparison with every warmup.
- `ordered.csv` compares generated tokens in separate native API checks from the final attempts. Here `kind` identifies the comparison and launch letter. `same_ids` counts equal token IDs at corresponding positions out of 128. `same_text` compares the hashes of UTF-8 completion text. `same_slot` records whether the same input index received the same slot number.
- `backend.csv` counts launches over eight test cases with direct packing disabled and at the default setting of the candidate. `profile.csv` gives counts and summed kernel durations in milliseconds between client request start and first text. The profiled server runs compare the two builds. Durations can overlap.
- `contention.csv` records the peak sampled CPU load outside the workload in units of one core, peak sampled swap for the server in KiB and disk reads in bytes during measured requests. A zero in `clean` marks a launch excluded from primary rates.

## Build and run

Use one idle NVIDIA GeForce RTX 5090 on Linux with CUDA 13.2.86, CUPTI, CMake, Ninja, GCC, GNU patch, Bash and Python 3. The measured driver was 620.70.06. Make CUDA libraries visible to the dynamic linker. Set `CUPTI_DIR` if CUPTI is outside the CUDA toolkit directory. Leave port 18221 free and use a clean environment without serving overrides.

Set `LLAMA` and `LOCALAI` to absolute paths of local Git clones containing both revision pairs. [Generate the prompts](../extended/README.md#recreate-the-prompts), then start at the benchmark repository root.

| LocalAI | llama.cpp | Eight-stream warmups per launch |
|---|---|---:|
| [6b8409fc](https://github.com/mudler/LocalAI/commit/6b8409fcc6aa1d01b2f21239bc9d9302c25f9e6a) | [d6affb53](https://github.com/ggml-org/llama.cpp/commit/d6affb538d63b02a8d7166b8a0ff3a1add18d522) | 1 |
| [37950c8d](https://github.com/mudler/LocalAI/commit/37950c8df08eb96e793f46e8f2a094daf1319dae) | [467be7e2](https://github.com/ggml-org/llama.cpp/commit/467be7e230bcba3ba9464fd6b3e594b3c6ed1beb) | 4 |

```bash
export LLAMA LOCALAI
H="$PWD/harness/rtx5090-direct"
P="$PWD/prompts"
mkdir replay-5090
cd replay-5090
bash "$H/../extended/rtx5090/nvfp4/chunks/model.sh"
for ref in 6b8409fc 37950c8d; do
    mkdir "$ref"
    (
        cd "$ref"
        cp "$P"/pp*.jsonl .
        ln -s ../v2.gguf v2.gguf
        bash "$H/build.sh" "$ref"
        bash "$H/run.sh"
    )
done
```

The [build script](build.sh) applies the LocalAI patch series and its standalone test diff. It checks the six hashes for the [first](../gb10-holdout/modified.sha256) or [second](37950c8d.sha256) revision, builds the standalone server and backend tests for `120a-real` and saves the binaries in `prior/bin`. It applies the [experimental device check](selector.diff), verifies the new header hash and rebuilds the two targets in `build/bin`. In an empty directory, `bash "$H/build.sh" 37950c8d --prepare-only` checks both sets of sources without compiling.

The [runner](run.sh) verifies the model and prompt hashes and applies [the client changes](client.diff) to the [shared client](../extended/rtx5090/bench.py). It selects the library path for each build and checks the CUDA library mapped into the server process. The measured second revision reused the verified model file from the first revision. The replay verifies it again before each run. Both builds run with the direct packing switch unset in the original comparison between builds. The backend tests set `LLAMA_LOCALAI_DIRECT_PACK=0` for one arm of the candidate binary.

The [extra warmup](extra-warmup.diff) on 37950c8d replays prompt sets 1, 2 and 3 before set 0 at eight streams. The `extra1` rows in `attempts.csv` keep these three bursts separate from the timed repetitions.

The [process monitor](../extended/rtx5090/mmvq/guard.py) samples GPU processes and CPU use during each launch. The [collector](measure.py) checks for zero competing GPU jobs, less than one core of sampled competing CPU load, zero sampled server swap and zero server disk-read bytes during measured bursts. It checks the server command, request and token counts, prompt reuse, output hashes, backend cases and traced launches. The runner retries a launch once after high CPU load, disk reads or swap use and stores the first attempt under `excluded/`. If a second attempt also reads from disk or swaps, its results stay in the data for sensitivity checks. Other failed checks stop the replay. Run in a new directory after resolving the cause.

## Separate eight-stream check

For the [isolation run](../../data/rtx5090-direct/isolate) we built only the candidate at 37950c8d. Mode 0 sets `LLAMA_LOCALAI_DIRECT_PACK=0` and mode 1 leaves it unset in the same binary. From the `replay-5090` directory above, use a fresh directory for this comparison.

```bash
mkdir isolate
cd isolate
cp "$P"/pp*.jsonl .
ln -s ../v2.gguf v2.gguf
bash "$H/build.sh" 37950c8d --isolate
bash "$H/run.sh" --isolate
```

At eight streams the client repeats sets 1, 2 and 3 twice before set 0. The `extra1` and `extra2` rows identify these first six bursts. The client then runs six timed bursts using sets 1, 2 and 3 twice. The launch order was fixed before measurement. To generate it, shuffle the list `[0]*3 + [1]*3` with Python's `random.Random(12150114)`. Each item gives the first mode for a pair of launches a through f.

In this dataset `requests.csv` and `attempts.csv` exclude profiled requests. The runner profiles separate four-stream and eight-stream launches once per mode before timing. Each profile includes all warmups and one pass over the three prompt sets. In `profile.csv`, bursts start at zero and cover the first request start through the last response end. The `whole` row counts selected kernels across the entire process. The file `grids.csv` counts all Q8_1 packing launches by grid size across the whole process. The trace reader counts `pack` in `profile.csv` only for Q8_1 packing grids of 16,352 or 16,384 blocks on the x axis. It checks clock alignment records and rejects traces with dropped events.

## Recalculate measurements

To reprocess the raw logs from the replay directory, run the following commands.

```sh
python3 "$H/measure.py" . measurements
python3 "$H/summary.py" measurements
```

The first revision produced these SHA-256 hashes. Build locations and tools can affect binary hashes.

```text
2e910bf685fb7a322a4eebe83ccec17b805a5e840ac5c131bd3081957cbdfa24  prior/bin/libggml-cuda.so
d0933684f4e60f7458f08b3c989ad570fc06bac9f3f1e7a87ad82a1a719bdca5  build/bin/libggml-cuda.so
072289f104c173231a455e6ccc8c400b6e1829c075fa08c2ca86c1726932b408  both builds of libllama.so
87878951e648babc96f04ae0d6de2b03be636faed6968d52ebab261c27f7d228  both builds of llama-server
```

For the second revision the measured hashes were as follows.

```text
b650ed855f09f84bbbecc25f85fd448b80d515f75267c3cc988c5049567f1b29  prior/bin/libggml-cuda.so
2ee80e659faca0d9728e71481a9902afd0cb5c867ceaf7d1e7ca51dfe639080b  build/bin/libggml-cuda.so
200483592f664a32b204ce6284c116c8f5576bb364b19c868399425e98abb9ba  both builds of libllama.so
53839bac0fe8ce467d2deef4acf7195170dd94dfc7a28053d1ca2d2f3e4e9d97  both builds of llama-server
```

The separate run rebuilt the candidate once at 37950c8d and used these binaries in both modes.

```text
937ac7b27b1e66df3b4c51461d1c19efd15cf4c09ed04ec3c91301c1578dee5a  build/bin/libggml-cuda.so
2ccf0e809011583f917c0a86874f7dd5ea0d15222ee1cd5c81281811dc9eb706  build/bin/libllama.so
87878951e648babc96f04ae0d6de2b03be636faed6968d52ebab261c27f7d228  build/bin/llama-server
```
