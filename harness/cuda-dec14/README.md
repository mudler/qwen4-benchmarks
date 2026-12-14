# Replay the December 14 CUDA tests

[Results](../../reports/cuda-dec14.md) · [Per-burst measurements](../../data/cuda-dec14/measurements.csv) · [GDN reference blocks](../../data/cuda-dec14/gdn-blocks.csv)

## Recompute the tables

Run these commands at the repository root with Python 3.11 or later. They require no GPU.

```sh
python3 harness/cuda-dec14/summarize.py
python3 harness/cuda-dec14/summarize.py --launches
python3 harness/cuda-dec14/summarize.py --paired
python3 harness/cuda-dec14/perplexity.py
```

The first command pools repetitions within an arm, GPU, workload and prompt length. Use it for RTX 5090 greedy selection. The second keeps launches separate for Q8_0 and short MTP bursts. The third pairs on launch and repetition and takes the median of 100 × (candidate / control − 1). Use those percentages for A100 and convolution results. The percentage change between two medians can differ. The script skips controls without a partner. Positive latency changes mean slower responses.

* Each measurement row describes one burst. `generated` is per stream. Rep 0 is warmup or the first load-inclusive API request. It stays out of summaries. Read rep 0 directly for cold latency. The 0109 RTX 5090 export and 0108 and A100 timing sets contain measured rows only. Blank fields mean unavailable.
* `burst_tok_s` counts all generated tokens from earliest request start to latest completion. `decode_window_tok_s` counts all post-first tokens from first to last text across the burst. `stream_tok_s` is the median rate per request after first text. A100 uses the server's predicted-token rate. Prefill uses server prompt evaluation time. TTFT is the median request-to-first-text time. Drain runs from first response completion to last.
* `equal_rows` counts A100 token arrays that matched the same request index in a paired burst. The ordered controls are separate. `accepted`, `proposed` and `pauses` count drafting events in the server logs. `min_free_mib` is sampled GPU memory. Sampling can miss peaks.
* GDN reference blocks contain the mean negative log likelihood over 128 consecutive positions, changed top choices and correct choices. The four 4,096-position sources were the pinned llama.cpp server README, ggml.c, generated Italian train schedules and generated JSON records. The interval resamples 128-token blocks with replacement 10,000 times. This estimates uncertainty on those texts.

## Build revisions

All builds use [llama.cpp d6affb53](https://github.com/ggml-org/llama.cpp/tree/d6affb538d63b02a8d7166b8a0ff3a1add18d522). Patch numbers refer to the [LocalAI series](https://github.com/mudler/LocalAI/blob/5b3eb00ae891cd79e9630771a38e6082f72c3d1b/backend/cpp/llama-cpp/PATCHES.md).

| Data | Control | Candidate and reproduction scope |
|---|---|---|
| 0108, RTX 5090 | [703fc814](https://github.com/mudler/LocalAI/tree/703fc814037ec232d4afa76ead4acedc613a6305) | [658335ca](https://github.com/mudler/LocalAI/tree/658335cabaf91fd1a1c35914002804a9bb27df26), uninstrumented. The stock rows use the upstream pin. |
| 0109, GB10, Thor and RTX 5090 | Same stack with the switch at 0 | [658335ca](https://github.com/mudler/LocalAI/tree/658335cabaf91fd1a1c35914002804a9bb27df26) plus the [0109 patch](https://github.com/mudler/LocalAI/commit/3a506a6a62c9dc17d417eef2c1b5669764f6b075). Thor timing used a pilot with dispatch logging. The public patch replays its behavior without that logging. |
| 0108 and 0109, A100 | [7daaf67e](https://github.com/mudler/LocalAI/tree/7daaf67ecc11bfd6c9747ecb409abafb5fd2cfaa) with trial selectors inactive | The two SM80 selectors landed as [98c3ed06](https://github.com/mudler/LocalAI/commit/98c3ed06ce2649d4587d1ceb45a39d237529459d) and [6eef7dac](https://github.com/mudler/LocalAI/commit/6eef7dacbd4359f33330296e11873a4b6623fd3a). Use the latter to exercise both. |
| 0107 and 0109 pilots, A100 | Earlier stack with trial path off | Each trial enabled one path. For a functional replay use [a26c7c28](https://github.com/mudler/LocalAI/commit/a26c7c28ef3b083dc06600b472968ecb8eba1201) and disable the other path. The pilots recorded dispatch. |
| 0110, Q8_0 | [a57f8728](https://github.com/mudler/LocalAI/tree/a57f872835650f51565e6cf22d3d77d4e51b8b74) | [0c8e41d8](https://github.com/mudler/LocalAI/commit/0c8e41d8a5ff300321239848347237b19705011b), drafting off. |
| 0111, Q8_0 | Same a57f8728 backend | [afefec7e](https://github.com/mudler/LocalAI/commit/afefec7eb9a389dea0f902e233c8cd8aa53c5e6c) includes **both** 0110 and 0111. Keep the updated API frontend for both backends. |
| 0112, APEX | afefec7e | afefec7e with [0112](https://github.com/mudler/LocalAI/commit/fce09a98a6ae31789afa7b6510af5d3540b3f232). Use the same afefec7e API binary on both. |

Set `H` to this repository's absolute harness directory, `P` to the [generated prompts](../extended/README.md#recreate-the-prompts), and `LOCALAI` and `LLAMA` to source clones containing the commits above. Use one fresh build directory per revision. The Linux build needs CUDA 13, GCC, GNU patch, CMake, Ninja, Bash and Python. The [API build](../draft/http-native/http/README.md) also uses Debian packages, curl and zstd. Run only on an idle GPU. Check available host and GPU memory before loading the model.

```sh
export H P LOCALAI LLAMA
export D="$H/cuda-dec14"
export ARCH=120a-real  # RTX 5090. Use 80 on A100, 121 on GB10 or 110 on Thor.
export API=1          # set to 0 for standalone llama-server
cp "$P"/pp*.jsonl .
sha256sum -c "$H/extended/workload.sha256"
bash "$D/build.sh" afefec7eb9a389dea0f902e233c8cd8aa53c5e6c
```

Use the revision in the table for each arm. The [build script](build.sh) compiles a release build. To apply a single patch to an earlier revision, set `EXTRA` to the absolute path of the patch before running it. For example, for the 0109 candidate run the following in a fresh directory with `API` set for your server.

```sh
git -C "$LOCALAI" show 3a506a6a62c9dc17d417eef2c1b5669764f6b075:backend/cpp/llama-cpp/patches/0109-cuda-ssm-conv-prefill.patch >0109.patch
EXTRA="$PWD/0109.patch" bash "$D/build.sh" 658335cabaf91fd1a1c35914002804a9bb27df26
```

Use the same procedure with `0112-short-mtp.patch` from fce09a98 and the afefec7e baseline for 0112. Candidate binaries were measured before landing. These instructions use public sources and do not reproduce the diagnostic instrumentation.

### Weights

Run one of the following blocks in each working directory. APEX and mixed NVFP4 use the same local filename in different experiments.

```sh
# APEX I-Balanced v2, including every A100 test
bash "$H/draft/model.sh"
```

```sh
# Q8_0 for 0110 and 0111
cp "$H/draft/http-native/http/q8.sha" .
bash "$H/draft/http-native/http/q8.sh"
```

```sh
# Mixed NVFP4 for RTX 5090 greedy selection only
curl -fLS -o v2.gguf https://huggingface.co/WhiskyAKM/Qwen4-35B-A3B-NVFP4-GGUF/resolve/7bf7807b760670652d8f68e5255837e0e063e46a/qwen4-35b-a3b-iq4_nl-nvfp4.gguf
echo 'd909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50  v2.gguf' | sha256sum -c
```

## Standalone server

Run one server per launch. In a second terminal in the same directory, run the matching client. Stop the server after each launch. This example uses four streams for RTX 5090 greedy selection.

```sh
build/bin/llama-server -m v2.gguf -ngl 99 -np 4 -c 32768 -fa on -b 2048 -ub 2048 \
  -kvu -ctk f16 -ctv f16 --fit off --no-repack -ot per_layer_token_embd.weight=CPU \
  --no-ui --port 18221 -lm none -lzm off -lv 4 >server.log 2>&1
```

```sh
python3 "$D/replay.py" rows --streams 4 >rows.jsonl
```

* **RTX 5090, 0108.** Run four and eight slots, matching `--streams` to `-np`. Append `--spec-auto` for the automatic arm. Run stock, prior, candidate, prior auto and candidate auto. Reverse order on the second pass. Ordered greedy and seeded controls precede the concurrent warmup and three measured bursts.
* **GB10 and Thor, 0109.** Set `-np 1` and omit `-lm none -lzm off -lv 4`. Run `python3 "$D/replay.py" ssm`. Compare `LLAMA_LOCALAI_SSM_CONV_PREFILL=0` with the variable unset. Use six launch pairs with two timed prompts per length. Thor's pilot used 1 for on. GB10 stock supplied three launches for the separate whole-stack comparison.
* **A100, 0108 and 0109.** Set `-np 8 -c 8192`, omit `-lv 4` and export `LLAMA_LOCALAI_NGRAM_AUTO=0 LLAMA_LOCALAI_FAST_SAMPLE=1`. Run `python3 "$D/replay.py" a100 --ordered`. Repeat in reverse order without `--ordered`. Compare the ordered IDs only after the same preceding requests. A negative index marks a warmup.
* **A100 pilots.** Set `-np 1 -c 17408` and keep the A100 environment above. Run `python3 "$D/replay.py" a100-long` once per arm. Set both `LLAMA_LOCALAI_GDN_MMA` and `LLAMA_LOCALAI_SSM_CONV_PREFILL` to 0 for the control. Set only the tested switch to 1 in the paired arm.

## LocalAI API

Use the v5.2.0 API binary from the build script for 0109 and 0110. The later tests used the API with automatic MTP origin tracking, built without the UI. To rebuild that frontend for 0111 and 0112, use Go 1.26.11. Point both arms at the same executable.

```sh
mkdir api-src
git -C "$LOCALAI" archive afefec7eb9a389dea0f902e233c8cd8aa53c5e6c | tar xf - -C api-src
(cd api-src && make protogen-go generate)
mkdir -p api-src/core/http/react-ui/dist
: >api-src/core/http/react-ui/dist/index.html
(cd api-src && CGO_ENABLED=0 go build -tags nosqlite,purego_utp -ldflags '-s -w' -o ../api ./cmd/local-ai)
export LOCALAI_BIN="$PWD/api"
```

Use a new run directory name for each server start. Wait for the API readiness endpoint before sending requests. The example uses automatic Q8_0 placement at eight streams. Start the server in one terminal and the client in another.

```sh
bash "$D/serve-api.sh" q8-auto 8 run1
```

```sh
python3 "$D/replay.py" api --streams 8 --log run1/server.log >responses.jsonl
```

* **0109** uses `apex-off`, one slot and client `api-ssm`. Alternate three launches per arm, switch unset versus 0. Use the same server variable as GB10.
* **0110** uses `q8-off`. **0111** uses `q8-auto`. Test one and eight slots twice per backend and four once on the updated backend. For explicit and minimal controls run `q8-explicit` and `bare` with one request and client `cold`. For the two 16K requests use `q8-auto` and client `long`.
* **0112** uses `apex-auto` at one, four and eight slots. Repeat twice per backend. Run `apex-off` once on the earlier backend. For the explicit control use `apex-explicit`. For the fast sampling control set `LLAMA_LOCALAI_FAST_SAMPLE=0` when starting `apex-auto`.
* **Different bodies.** Copy the verified tokenizer.json from prompt generation to the working directory. Run `python3 "$D/varied.py"`. Start the server as above. Run `(cd varied && python3 "$D/replay.py" api --streams 8 --manifest "$D/varied.sha256" --log ../run1/server.log)`.

Check the server counts for every burst. The API can report zero usage despite returning all tokens. The client reads log offsets and checks 128 generated tokens for each request. Preserve cold observations, exclude incomplete bursts and keep repeated launches separate. The original tests monitored other GPU processes and competing CPU use. For the RTX 5090 greedy comparison they also excluded swap and measured guest reads. Recheck these conditions on your hardware before comparing rates.
