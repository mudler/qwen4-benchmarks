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

## ARM builds and Q8 weights

For Basalt on GB10, extract the Arm64 release and use the same NVFP4 pack as on the RTX 5090. The [supported architectures](https://github.com/jesdga95/basalt/blob/fc721dec25adfb0ea7fb1dcbc2bd05c6508599af/CONTRIBUTING.md) are SM 120 and SM 121. Thor uses SM 110, so we skipped Basalt there.

```sh
curl -fsSL https://github.com/jesdga95/basalt/releases/download/v0.7.3/basalt-v0.7.3-linux-arm64.tar.gz -o basalt.tar.gz
echo '1a325d51989301e7b1d88ceb0cd96084d939b0511259c461e49722657210b20a  basalt.tar.gz' | sha256sum -c -
mkdir -p basalt
tar -C basalt -xzf basalt.tar.gz
DEVICE=gb10 bash launch.sh basalt
```

PolyStrata builds directly from its release source. In a checkout of commit `88dcc0ab182b7d8c4f74eea74d8712d57bbb4d9d`, use CUDA 13.0 and set ARCH to 110 for Thor or 121 for GB10.

```sh
cmake -G Ninja -S engine -B build -DCMAKE_CUDA_ARCHITECTURES="$ARCH-real" \
  -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON -DSTRATA_NATIVE_EXPERTS=ON \
  -DSTRATA_BUILD_TESTS=OFF -DSTRATA_BUILD_POLY=ON
cmake --build build --target strata-poly -j 10
```

Copy the executable into `poly/`. Use the same command as for x86-64, with DEVICE set to the GPU model. The x86-64 release ships an expert profile. The source builds use the executable alone.

The Strata ARM release returned `no kernel image is available` on Thor during the first forward pass. To target Thor, build from Strata commit `3f72fa282604d2405e00a73c928c5076bc0c0df0`.

```sh
cmake -G Ninja -S engine/src/q4lite -B build -DCMAKE_BUILD_TYPE=Release \
  -DQ4LITE_CUDA_ARCH=110 -DQ4LITE_VENDORED_ZSTD=ON \
  -DCMAKE_CXX_FLAGS=-DSTRATA_GGUF_MAIN_DISABLED=1
cmake --build build --target strata-q4-lite -j 10
```

Copy the executable into `strata/`. Run `DEVICE=thor bash launch.sh strata`.

For the PolyStrata Q8_0 pass, keep both [GGUF shards](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/3260a77d6f04ad2a5b227b1915b6a1d148140fad/Q8_0) together. Verify the SHA-256 of each file.

```sh
echo '6c05843b3969dfe5cddd363859390cbd3c945442feee71928c03a15ac539ba04  Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf' | sha256sum -c -
echo '537fac733dd303202d4d13e517fd27eb0726b4e6452a45ae6540fa5db067ba0e  Qwen4-35B-A3B-Q8_0-00002-of-00002.gguf' | sha256sum -c -
WEIGHTS=Q8_0 GGUF=Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf bash launch.sh polystrata
```

## Short-prompt diagnostic on the RTX 5090

A second run repeated the 512-token scenario after all three single-stream lengths. The primary table keeps the first run with the same warmup as other engines. The [diagnostic](../../../data/extended/native/rtx5090-polystrata-warmup.jsonl) contains 16 sequential requests. Rows 1–12 cover the three lengths. Rows 13–16 repeat the 512-token scenario, including its own warmup.

The final three prompt times were 213.4, 111.4 and 61.5 ms. Median prefill was 4,596 tokens/s, with a range of 2,399–8,325. The longer warmup did not stabilize this measurement. The engine read all 86,016 input tokens in full and reported zero draft tokens. The final four output hashes match the first run's 512-token hashes.

To repeat this diagnostic, run the following command after the standard run. Keep these records separate from the primary summary.

```sh
DEVICE=rtx5090 ENGINE=polystrata WEIGHTS=APEX-I-Balanced-v2 REPEAT_512=1 \
  python3 native.py poly/strata-poly --model Qwen4-35B-A3B-APEX-I-Balanced.gguf \
  --no-draft --lookup 0 --window 1 --max-context 32768 --kv fp16 --serve \
  > diagnostic.jsonl 2> diagnostic.log
python3 check.py tokenizer.json diagnostic.jsonl > warmup.jsonl
tail -4 warmup.jsonl | python3 ../summary.py -
```

## Output checks

For Basalt, BADM flag 2 means the engine admitted the request without a token. The first BT event for that slot determines TTFT. The checker verifies the draft counts in both DONE and BDONE when present.

The checker flags 32 consecutive identical tokens or characters. It also checks for a pattern of two to 16 tokens that repeats across at least 48 tokens. These checks detect simple loops. They cannot establish answer quality.

For Basalt on the RTX 5090, the second measured 4,096-token prompt produced a run of 115 zeros. The request completed with 128 output tokens. The data retains the measured times and marks the response as degenerate. The summary omits rates for this scenario.

## Timing and build checks

The prefill column reports tokens per second for one request. Engines can overlap several prompt reads or admit requests one at a time. Strata's batch timer measures elapsed time for each prompt while other prompts can run. Basalt can read a prompt during admission before it emits a token for that slot. Per-request prefill rates cannot establish aggregate prompt throughput across these schedules.

Use a local filesystem for timing logs. We excluded the first Thor PolyStrata run because the client's stream intervals exceeded the engine's decode time while it logged to network storage. The repeat used local logs. Its single-stream first-to-last intervals and server decode times differed by less than 0.74 ms. The Thor Strata run used local logs. Its single-stream first-to-last intervals and server decode times differed by less than 0.44 ms.

These hashes identify the executable files. Source builds can produce different binaries with different toolchains or build paths.

| GPU | Engine | SHA-256 |
| --- | --- | --- |
| RTX 5090 | PolyStrata | `3bc25b6d7da2d36bbbdc94a8c2c0d00a1ec402be7bffe8c105469f236fce67e6` |
| RTX 5090 | Basalt | `f68650d11dade472a1214d088317205b3f1526a61160388fab43bdf06055e5ce` |
| RTX 5090 | Strata | `f775db46daf5587df75670b70dc6c0cf528092e7de33c7f2ff3f36bef647659f` |
| Thor | PolyStrata | `64f96e3a999951ef40c30b52572767b5e959fe7878b56dd8582aee1e13c06b8d` |
| Thor | Strata | `4ad5dfd62b7878e8bb33c1d4eb082413238dc8b0b823389ed15b7f9098cc12bb` |
| GB10 | PolyStrata | `859ea29abc5d193a4d9b400698bc93c595ffb7b86f611de16d21579ea19af182` |

## Placement and response checks on the RTX 5090

The graphics card reported 32,607 MiB, driver 620.70.06 and a 575 W limit. The machine had 23 GiB of host RAM. The engine logs showed the following placements.

| Engine and weights | Routed experts in VRAM at 1 / 4 / 8 streams | Lookup table |
| --- | --- | --- |
| PolyStrata APEX | 10,240 / 10,240 / 10,240 | Memory-mapped |
| PolyStrata Q8_0 | 8,759 / 8,594 / 8,436 | Memory-mapped |
| Strata Balanced | 10,240 / 10,240 / 10,240 | From disk, selected automatically |
| Basalt NVFP4 | 10,240 / 10,240 / 10,240 | RAM requested with `--ple-io ram` |

For Strata, the 20.3 GiB lookup table also used drive reads on Thor after the engine could not lock the table in RAM. The timings include these reads. File cache state can affect the measurements.

A [fresh Basalt process](../../../data/extended/native/rtx5090-basalt-repeat.jsonl) reproduced the output hashes of all 12 single-stream requests, including the response with 115 zeros. The repeat uses the same arguments and stays outside the primary summary.

The PolyStrata Q8_0 run also had a degenerate response. At eight streams, request 5 (zero-based) of measured burst 3 repeated a 16-token phrase. The summary omits rates for this scenario.

## Thor Q8_0 startup

PolyStrata started the single-stream Q8_0 process with 6,393 of 10,240 routed experts in VRAM. It reported cache sizes of 6,723, 7,715, 9,062 and 10,240 after the first four requests. The three measured 512-token requests had TTFTs between 6.85 and 33.31 seconds. The client timer includes the wait for the engine between requests. The server's prefill timer covers only the prompt read. These short-prompt results describe an unstable startup period.

The 4,096-token warmup followed the last large cache resize. The measured 4,096- and 16,384-token requests reported all expert lookups as hits. The four-stream and eight-stream processes started with all 10,240 experts resident.

## GB10 placement and outputs

Basalt v0.7.3 used its Linux Arm64 executable with SHA-256 `7ca6de8ec07e56d043a2d5e2aaf00fc4add6be4b487806440c87ebe76982e904`. It placed all 10,240 routed experts in the device cache for each slot count. The 10.73 GiB lookup table used system RAM. The server reported a one-token window, zero MTP draft capacity and lookup disabled. No request offered a draft.

The second measured 4,096-token prompt produced the same output hash as the RTX 5090 run, including 115 zeros. The summary omits rates at that length on both devices. Basalt's generation timer covers 128 tokens. Our decode interval starts when the first token arrives and covers 127 more tokens.

PolyStrata's GB10 Q8_0 runs used different expert cache sizes. The one-slot process started with 3,143 slots for 10,240 experts. The engine kept resizing that cache and reported 5,765 slots before the last 16,384-token request. The measured 16,384-token prefill rates ranged from 1,367 to 2,022 tokens/s. Treat the single-stream numbers as changing cache conditions. Both the four-slot and eight-slot processes started with all 10,240 experts resident.

The GB10 APEX single-stream run started with just 75 expert slots and reached 5,497 before the last 16,384-token request. Across the measured requests, decode rose from 32.82 tokens/s at the first 512-token input to 49.70 at the last 16,384-token input. The changing cache makes these numbers unsuitable for isolating the effect of prompt length. The four-slot and eight-slot APEX processes each started with all 10,240 experts resident. On Thor, all three APEX processes started with all 10,240 experts resident.

For [NVFP4-GGUF](../rtx5090/nvfp4/README.md), use the same verified file as on the RTX 5090. Set DEVICE to the GPU model and use the PolyStrata binary from the ARM build instructions.

```sh
WEIGHTS=NVFP4-GGUF GGUF=qwen4-35b-a3b-iq4_nl-nvfp4.gguf bash launch.sh polystrata
```

All three GB10 processes with this mixed GGUF started with all 10,240 routed experts resident. The P1 decode medians of 66.41, 65.18 and 64.74 tokens/s correspond to 512, 4,096 and 16,384 input tokens. The different expert residency prevents attributing the gap from APEX and Q8_0 to quantization alone.

Thor also kept all 10,240 routed experts resident for the mixed NVFP4 GGUF at each slot count. All 60 requests reached 128 tokens. Single-stream prefill medians were 707, 1,008 and 982 tokens/s at 512, 4,096 and 16,384 tokens respectively. Decode medians were 57.75, 56.40 and 56.09 tokens/s.
