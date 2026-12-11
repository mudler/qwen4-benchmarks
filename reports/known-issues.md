# Known issues and suspect cells

> **SMOKE PHASE 1, UNMATCHED SETTINGS. One run per cell (n=1). The engines ran with different server shapes (see the settings audit). These are measurements, not conclusions: do not read any row or chart as a ranking of engines.**

This page lists cells that failed a sanity check, metrics that are not valid for some cells, and harness limits found in the smoke phase. Suspect cells are shown in the report tables with a dagger and are not drawn in the charts. Nothing here is a finding about an engine: the cause of each item is not established unless it says so.

## Suspect cells (not charted)

Rules, applied to every cell by `harness/build_report.py`: a short cell whose median first token takes more than 5 s (the other short cells are under 3.3 s), or a speed cell where not every request completed.

| engine, run | context | cell | rule | detail |
|---|---|---|---|---|
| Ollama, no drafting | 128k | long-4096 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, no drafting | 128k | short-P1 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 96.4 s; end-to-end 1.30 tok/s; decode 56.4 tok/s per stream |
| Ollama, no drafting | 128k | short-P4 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 6.7 s; end-to-end 41.02 tok/s; decode 21.8 tok/s per stream |
| Ollama, MTP | 128k | 4k-fit-P1 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, MTP | 128k | long-4096 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, MTP | 128k | short-P1 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 68.5 s; end-to-end 1.82 tok/s; decode 67.1 tok/s per stream |
| Ollama, MTP | 128k | short-P4 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 6.8 s; end-to-end 27.11 tok/s; decode 11.1 tok/s per stream |
| Ollama, no drafting | 256k | long-4096 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, no drafting | 256k | short-P1 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 95.7 s; end-to-end 1.31 tok/s; decode 57.0 tok/s per stream |
| Ollama, no drafting | 256k | short-P4 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 6.7 s; end-to-end 40.45 tok/s; decode 21.4 tok/s per stream |
| Ollama, MTP | 256k | 4k-fit-P1 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, MTP | 256k | long-4096 | requests did not complete | 0 of 1 requests completed in a speed cell |
| Ollama, MTP | 256k | short-P1 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 68.6 s; end-to-end 1.81 tok/s; decode 64.4 tok/s per stream |
| Ollama, MTP | 256k | short-P4 | first token over 5 s for a 128-token prompt (the other cells of this family are under 3.3 s) | TTFT p50 9.5 s; end-to-end 27.60 tok/s; decode 17.5 tok/s per stream |

### Ollama short cells: slow first token (read-only analysis of the raw files)

What the raw files show (128k, no drafting; the MTP run looks the same). Times are from Ollama's own response fields and from its server log. The log and the response agree.

| Request (same server, in order) | load_duration | prompt_eval_duration | prompt tokens | prompt tokens from cache | eval_duration | output tokens |
|---|---:|---:|---:|---:|---:|---:|
| warmup before `short-P1` (1-token prompt) | 122.5 s | 13.5 s | 1 | 0 | 0.13 s | 8 |
| scored `short-P1` (1 request) | 0 | 96.4 s | 128 | 0 | 2.25 s | 128 |
| warmup before `short-P4` | 0 | 0.03 s | 1 | 0 | 0.14 s | 8 |
| scored `short-P4`, request 0 | 0 | 3.7 s | 128 | 124 | 6.5 s | 128 |
| scored `short-P4`, requests 1 to 3 (4 in parallel) | 0 | 6.6 s | 128 | 0 | 5.8 s | 128 |
| warmup before `long-65536` | 0 | 0.03 s | 1 | 0 | 0.15 s | 8 |
| scored `long-65536` (65,536 tokens) | 0 | 27.6 s | 65,536 | 2,048 | 5.4 s | 256 |

Parameters of these runs: `num_ctx` 131072 in every request and in the Modelfile; `OLLAMA_NUM_PARALLEL` 6, so the server held 6 slots of 131072 tokens (786,432 cells, f16 KV cache, 42 of 42 layers on the GPU); `keep_alive` -1; `num_batch` 2048; `raw` true; temperature 0, seed 1.

What can be established:
- The model was not loaded before the first request. `ollama create` only registers it. The load (122.5 s) happened inside the warmup request, so the model was warm for the scored request (`load_duration` is 0 there).
- The slowness is in the prompt evaluation, not in decode. Decode of the same request ran at 56.8 tok/s, in the range of the other engines. Token counting is not involved.
- The server log shows the first 124 prompt tokens of `short-P1` taking 83.6 s (1.48 tok/s), then 4 more tokens. The same server evaluated 65,536 tokens at about 2,370 tok/s a few cells later. The very first request (1 token) also took 13.5 s.
- The slow evaluation shrinks with use: 96.4 s for the first 128-token prompt, 3.7 to 6.6 s per 128-token prompt in the next cell, then normal speed. Per prompt token this is about 750 ms, then about 50 ms, then under 0.5 ms. This looks like a first-use cost of the server, but the log does not say what it is.
- Prompt caching was not bypassed. The harness has no way to turn it off through the Ollama API. The prompts share the prefix `Record 0:` and the server reused 124 of 128 tokens for `short-P4` request 0 (from the `short-P1` slot). That explains the two different `prompt_eval_duration` values inside the P4 burst. It does not explain the 96 s, because that request had no cache hit.
- The 4 parallel prompts of `short-P4` ran at 19.4 tok/s each, which is also slow against the long-prompt rate.
- In the log, the Ollama CUDA library list reports `skipping CUDA device - compute capability not in compiled architectures` for this GPU (compute capability 12.1) in one library directory, and then a second library is used (`cuda_v13`) with 42 of 42 layers offloaded. Whether a missing kernel build (just-in-time compilation on first use) explains the slow first requests is a hypothesis. The files cannot confirm it.

What needs a new run: whether the cost is a one-time warm-up and what causes it. The smoke job had one rep and ran `short-P1` right after the load, so the cell order and the cause are mixed.

Minimum rerun (Ollama only, no drafting, 128k, about 10 minutes of GPU time after the 2 minute load): start the server as in the smoke job, then send, in this order and on the same server, `short-P1` prompts of 128 tokens (distinct prefixes) five times in a row, then `short-P4` twice, then `long-4096` twice. Keep the server log. If `prompt_eval_duration` of the 128-token prompts falls from tens of seconds to well under 1 s by the second or third request, the first-token times in this phase are a warm-up effect, and the harness needs 128-token warm-up requests before scoring Ollama. If it stays slow, the cause is in the settings or the build and needs a second run with the CUDA kernel cache enabled and kept between runs. The `long-4096` runs also show whether the `token repeat limit reached` abort repeats.

Until then, Ollama's short-request cells stay suspect: they are listed in the table, not charted.

### Ollama requests that stopped early

`long-4096` and `4k-fit-P1` of Ollama: the server ended the stream with the error `prediction aborted, token repeat limit reached` after about 107 to 109 of the 256 output tokens. The harness counts the request as not completed (0 of 1). The cause is not established.

## Metrics that are not valid everywhere

- **Prefill tok/s** is the speed that the server reports for the largest prompt line in its log. It is valid for cells with one request alone. For cells with several simultaneous requests the harness picks one line, and values differ by a factor of ten between runs of the same cell. Only single-request cells are charted.
- **End-to-end tok/s** includes the prefill wait. For `long-65536` and the `longctx` cells almost all of the wall time is prefill, so it is not a decode speed. The reports show prefill, TTFT and decode speed as separate tables.
- **Equal-work label.** The harness checks the input length that the server reports. LocalAI returns zero for the prompt token count in its stream, so the check cannot confirm the input, and the label for LocalAI cells is `unequal work` in `summary_cells.csv`. The label is a limit of the check, not a measured difference. No equal-work claim is made for LocalAI cells in this phase.
- **Acceptance rate** has different sources. Stock llama.cpp and Ollama report drafted and accepted counts per request. LocalAI is read from one log line with a small denominator (for example 29 of 30 at `short-P1` MTP, against 73 of 176 for stock llama.cpp in the same cell). The rates are not comparable between engines.
- **Output below the cap.** In 84 cell rows, some requests ended with a few tokens fewer than the cap (for example 254 of 256). The harness counts output tokens by tokenizing the streamed text, so a count can differ from the server count by a token or two. These cells are marked with a double dagger and are not equal work. Most of them are drafting runs. The cause is not established.
- **Drafted text differs from the no-drafting text.** In most cells of the MTP and DFlash2 runs the text is not identical to the no-drafting run (see the last table of each report). The no-drafting run is not repeated in this phase, so its stability is not measured. The cause is not established.

## Drafting and speed

- **Smoke phase 1 DFlash2 numbers predate a drafter fix.** All DFlash2 rows of phase 1 were measured without the DFlash2 tap fix (patch `0095-dflash2-attn-mix-tap` of the LocalAI series). See the separate [DFlash2 drafting measurement](dflash2-drafting.md).

Question: why does drafting (MTP and DFlash2) give little or no speedup in these tables? These are findings from the raw files of the smoke phase. They draw no conclusion about an engine. More probe runs are planned, and the results will be added here.

1. **MTP gain is consistent with the measured acceptance.** For stock llama.cpp at 128k, `short-P1`: decode takes 17.0 ms per token without drafting and 15.1 ms with MTP (+13 percent decode speed). The acceptance rate is 0.42, which is 2.23 tokens per step. The MTP step takes 33.7 ms, which is 1.98 times a plain step. Rows: `data/summary_cells.csv` (engine `stock`, runs `off` and `A`, cell `short-P1`, ctx 131072). From P4 up, the gain is gone in these tables. A verify step costs about twice a plain step on this mixture-of-experts model, so the break-even acceptance is high. On the 4K-prompt cell `long-4096` the acceptance is 0.91 and decode is 87 percent faster (same file, cell `long-4096`).
2. **The short-cell prompt is hard to draft.** It is a list of about 50 words (random nouns and colours): no code and no long repeats. Sampling is greedy (temperature 0, seed 1), `ignore_eos` is on and the prompt cache is off. The cells with a 4K prompt and with a 100K prompt accept more (0.91 and 0.97 for stock MTP).
3. **Confounds in the smoke phase.**
   - The stock MTP run used 16 slots (`-np 16`) because its 32-slot server was killed by the memory guard. The no-drafting and DFlash2 runs used 32 slots. See `data/servers.csv` (stock, run `A`, 128k).
   - Stock MTP used the default maximum draft length of the server (about 3 tokens). LocalAI uses an automatic maximum of 6, a minimum probability of 0.75 and one drafting stream. The stock arm with matched limits (`stock-matched`) was not run.
   - One rep per cell, so no noise estimate.
4. **Stock DFlash2 acceptance is suspect (under investigation).** At `short-P1` the acceptance is 0.147 (63 of 428 drafted tokens). On `long-4096` it is 2 of 1,743 drafted tokens (0.1 percent), and the text of that cell collapsed into repeated words. LocalAI, built with the same drafter file, accepts 0.53 on `long-4096` and decodes at 49 tok/s against 42 tok/s without drafting. The stock DFlash2 rows are therefore marked as under investigation. They stay in the tables and CSV files; nothing is removed. The LocalAI DFlash2 rows are the more plausible DFlash2 numbers so far, but the two builds differ in more than one setting. A probe run with code, prose, copy-paste and long-copy prompts is in progress.

### Follow-up probe (different machine)

A separate probe ran on a different machine, an NVIDIA Thor-class device, with unpatched llama.cpp at commit e571a692, the same GGUF file (same hash), greedy decoding, 3 reps and thinking off. It compares speed with drafting off. Values are acceptance rate and speed relative to no drafting (for example 1.37x). MTP uses the draft length shown (n1, n2, n3). DFlash2 uses n3 or n7. This probe is a different machine, so its absolute speeds are not comparable with the tables above. It is not part of the smoke phase data.

| Prompt | MTP | DFlash2 |
|---|---|---|
| Code (48-token prompt) | n1 93% / 1.37x; n2 84% / 1.44x; n3 83% / 1.65x | n3 62% / 1.51x; n7 31% / 1.21x |
| Prose (39-token prompt) | n1 65% / 1.20x; n3 38% / 1.06x | n3 25% / 0.95x; n7 11% / 0.71x |
| Copy of a 1.5K-token paragraph | n3 98% / 1.88x | n3 58% / 1.44x; n7 32% / 1.26x |
| 4K context, copy | n3 99% / 1.85x | n3 47% / 1.27x; n7 24% / 1.03x |
| 4K context, prose | n3 34% / 1.00x | n3 22% / 0.90x |

What the probe shows:
- DFlash2 acceptance on stock llama.cpp does not fall as the prompt gets longer: 25, 27 and 22 percent at draft length 3 on prose with 39, 1.5K and 4K tokens.
- In this probe MTP is faster than DFlash2 on every prompt.
- A longer draft (n7) lowers speed on prose.
- The server logs show DFlash2 set up as documented.
- The 0.1 percent acceptance seen in one smoke cell on the GB10 (`long-4096`, whose output collapsed into one repeated word) is not reproduced here. That cell had a degenerate output. The matched rerun will recheck it. No cause is claimed.

## Stock llama.cpp DFlash2 run

Under investigation (see the Drafting section above). Reported as measured. No explanation is given, and it may be a real property or a settings problem. In this phase the stock run with the DFlash2 drafter has lower end-to-end tok/s at P4 and P16 than the no-drafting run and the MTP run, and a low acceptance rate. LocalAI with DFlash2 shows lower values at P4 and P16 than its other runs too. The values (end-to-end tok/s, and acceptance rate in brackets):

| engine | context | cell | no drafting | MTP | DFlash2 |
|---|---|---|---:|---:|---:|
| stock llama.cpp | 128k | short-P1 | 42.7 | 49.8 (0.417) | 44.6 (0.147) |
| stock llama.cpp | 128k | short-P4 | 128.4 | 137.0 (0.556) | 75.9 (0.115) |
| stock llama.cpp | 128k | short-P16 | 219.4 | 194.1 (0.536) | 101.8 (0.076) |
| stock llama.cpp | 256k | short-P1 | 39.5 | 49.0 (0.417) | 40.6 (0.147) |
| stock llama.cpp | 256k | short-P4 | 123.5 | 135.9 (0.573) | 89.8 (0.148) |
| stock llama.cpp | 256k | short-P16 | 215.7 | - | 97.7 (0.076) |
| LocalAI | 128k | short-P1 | 56.2 | 57.0 (0.967) | 53.5 (0.200) |
| LocalAI | 128k | short-P4 | 128.5 | 125.2 | 90.4 (0.093) |
| LocalAI | 128k | short-P16 | 211.8 | 205.6 | 130.6 (0.119) |
| LocalAI | 256k | short-P1 | 55.7 | 54.9 (0.967) | 52.7 (0.200) |
| LocalAI | 256k | short-P4 | 124.6 | 121.9 | 88.8 (0.080) |
| LocalAI | 256k | short-P16 | 216.9 | - | 126.9 (0.083) |

The DFlash2 arm uses `--spec-draft-n-max 7` and no probability floor. The planned arm with matched limits (`stock-matched`) was not run. It needs reps and a settings check before any reading.

## Servers that did not start

- **Stock llama.cpp and LocalAI, MTP runs at 128k: 32 slots.** The 32-slot server was killed before it was ready (exit code -9, or a closed connection during the model load in LocalAI) when MTP was on. The job guard kills servers when available memory is under 12 GiB. The flag file of the guard has entries in these jobs. The harness then started 16 slots. Cells that need 32 slots (`short-P32`, `4k-fit-P32`, `busy-P32-*`, `idle-P32-*`) are `n/s` in these runs.
- **Scaled capacity cells.** `4k-pressure-P32-c128k`, `overload-100k-c256k`, `recovery-16k-c256k`, `overload-100k-c512k` and `recovery-16k-c512k` did not start for stock llama.cpp, LocalAI or both (see the `failed` rows in each report). The pool of these cells is large. The jobs that hold them have guard entries too.
- **256k and 512k.** Stock and LocalAI start with 16 slots. Cells that need 32 slots are `n/s`.
- **Strata.** The DFlash2 run is `n/s`: the engine accepts the drafter flags but ignores them, and a Strata DFlash2 pack was not available. Strata MTP cells with several streams are `invalid`: drafting runs only for a single stream, not under the batch command.
- **Ollama.** Started with 6, 4 and 2 slots at 128k, 256k and 512k, so cells with more streams are `n/s`.

## Harness changes during the phase

Some jobs were stopped and run again after a harness change. The published data is from the final run of each job.

- LocalAI answers `/readyz` before the model is loaded, so a memory kill happened inside the warmup request and the slot fallback never ran. The harness now forces the load before it reports the server as started.
- After a kill, the LocalAI backend process stayed alive in another process group and kept the memory. The harness now kills the whole process tree and waits for available memory before the next slot candidate.
- The Strata flags were checked on the GPU against engine 0.1.77, and the parser reads the offered-draft count from the SPEC line (the DONE line has none).
- The tokenizer can be given as a `tokenizer.json` file. Long prompts are fitted to the exact length.
- A check compares the context per slot in the server log with the requested context and warns when they differ.
- The 1M block was added after the first three contexts, as its own subset.


## Settings that differed between engines (audit of smoke phase 1)

All results in this repository so far are **smoke phase 1, unmatched settings**. The settings audit ([reports/settings.md](settings.md)) found that the engines ran with different server shapes. The old results stay in the repository and in `data/`, labelled this way. Facts from the audit:

- **Request limit and pool.** Stock llama.cpp and LocalAI allowed 262,144 tokens per request in one shared pool, with 16 to 32 slots. Ollama allowed 131,072 tokens per slot with 6 slots (not a shared pool). Strata allowed 131,072 tokens with 8 slots. The "128k" label scales the prompts. It is not the same limit for every engine.
- **Slots differ between runs.** In smoke phase 1 stock llama.cpp and LocalAI ran with 32 slots without drafting, 16 slots with MTP, and 32 or 16 slots with DFlash2. Comparing no drafting, MTP and DFlash2 at one stream is fair. Comparing them at several streams is not.
- **LocalAI MTP pauses drafting by design.** In its default `auto` mode LocalAI pauses MTP drafting when 4 or more streams are decoding. In the same cells LocalAI drafted 897 tokens against 92,375 for stock llama.cpp. Multi-stream MTP numbers therefore compare two different drafting policies. They do not measure drafting speed.
- **Ollama first request.** The first measured request of Ollama paid a cold prefill of 68 to 96 s although the model was already loaded. The cause is not proven. Ollama's first-request cells (`short-P1`, and the first requests of each new shape) are invalid. They stay in the tables with a dagger.
- **Ollama reuses prefixes and stops on repeats.** Ollama reused cached prefixes in cells where stock llama.cpp and LocalAI did not, and the API cannot switch this off. It stopped with a "token repeat limit" error in `long-4096` and `4k-fit-P1`. Those two cells are invalid for Ollama.
- **LocalAI disk prompt cache.** LocalAI also had a disk prompt cache on (limit 20 GiB), which stock llama.cpp did not have.
- **Strata.** Strata ran different weights (a native 4-bit-class pack, not the GGUF), an older engine than its pack asks for, and a native token-ID interface. Use it for orientation only.

What a rerun with matched shapes will fix: it adds the arms `stock-matched`, LocalAI with a fixed draft length of 6, and LocalAI with its product defaults, in new job folders, so that slots, request limit and drafting policy can be matched. These results will be added here and the old ones are kept. Not fixed by that rerun as planned: the Strata weights, the Ollama prefix reuse and repeat limit, and the LocalAI disk prompt cache (open). The cause of the Ollama cold prefill needs the longer warm-up rerun described in this page.

## Limits of the smoke data

- One rep: no spread, no noise estimate. Any gap between two numbers may be noise.
- Slot counts differ between engines and runs, so the servers did not hold the same number of streams.
- Strata uses different weights and a native interface.
- Peak host memory is machine-wide: total memory minus available memory as the OS reports it.
