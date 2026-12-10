# Known issues and suspect cells

> **SMOKE PHASE. One rep per cell (n=1). These are measurements, not conclusions: do not read any row or chart as a ranking of engines.**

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

### Ollama short cells

Ollama's own timing for `short-P1`, no drafting, at 128k: prompt evaluation 96.4 s for a 128-token prompt, and decode 2.25 s for 128 tokens (56.8 tok/s). The client counted 128 output tokens, the same as Ollama's `eval_count`, so token counting is not the cause. The time goes into the wait before the first token. End-to-end tok/s includes that wait, so it is 1.3 tok/s. Decode speed per stream at P1 (56 to 67 tok/s) is in the range of the other engines, but the cell is suspect and is not charted. At P4 the first token takes 6.7 to 9.5 s. The cause of the long prompt evaluation is not established. Ollama's cells at P8 to P32 are `n/s` because Ollama started with 6 slots or fewer.

### Ollama requests that stopped early

`long-4096` and `4k-fit-P1` of Ollama: the server ended the stream with the error `prediction aborted, token repeat limit reached` after about 107 to 109 of the 256 output tokens. The harness counts the request as not completed (0 of 1). The cause is not established.

## Metrics that are not valid everywhere

- **Prefill tok/s** is the speed that the server reports for the largest prompt line in its log. It is valid for cells with one request alone. For cells with several simultaneous requests the harness picks one line, and values differ by a factor of ten between runs of the same cell. Only single-request cells are charted.
- **End-to-end tok/s** includes the prefill wait. For `long-65536` and the `longctx` cells almost all of the wall time is prefill, so it is not a decode speed. The reports show prefill, TTFT and decode speed as separate tables.
- **Equal-work label.** The harness checks the input length that the server reports. LocalAI returns zero for the prompt token count in its stream, so the check cannot confirm the input, and the label for LocalAI cells is `unequal work` in `summary_cells.csv`. The label is a limit of the check, not a measured difference. No equal-work claim is made for LocalAI cells in this phase.
- **Acceptance rate** has different sources. Stock llama.cpp and Ollama report drafted and accepted counts per request. LocalAI is read from one log line with a small denominator (for example 29 of 30 at `short-P1` MTP, against 73 of 176 for stock llama.cpp in the same cell). The rates are not comparable between engines.
- **Output below the cap.** In 76 cell rows, some requests ended with a few tokens fewer than the cap (for example 254 of 256). The harness counts output tokens by tokenizing the streamed text, so a count can differ from the server count by a token or two. These cells are marked with a double dagger and are not equal work. Most of them are drafting runs. The cause is not established.
- **Drafted text differs from the no-drafting text.** In most cells of the MTP and DFlash2 runs the text is not identical to the no-drafting run (see the last table of each report). The no-drafting run is not repeated in this phase, so its stability is not measured. The cause is not established.

## Stock llama.cpp DFlash2 run

Reported as measured. No explanation is given, and it may be a real property or a settings problem. In this phase the stock run with the DFlash2 drafter has lower end-to-end tok/s at P4 and P16 than the no-drafting run and the MTP run, and a low acceptance rate. LocalAI with DFlash2 shows lower values at P4 and P16 than its other runs too. The values (end-to-end tok/s, and acceptance rate in brackets):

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

## Limits of the smoke data

- One rep: no spread, no noise estimate. Any gap between two numbers may be noise.
- Slot counts differ between engines and runs, so the servers did not hold the same number of streams.
- Strata uses different weights and a native interface.
- Peak host memory is machine-wide: total memory minus available memory as the OS reports it.
