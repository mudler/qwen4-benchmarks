# DFlash2 drafting limits on GB10

> **A separate measurement, not part of smoke phase 1 and not comparable with its tables.** Different llama.cpp build (it has the DFlash2 tap fix), a plain `llama-server` binary, different prompts. 3 runs per row unless the `runs` column says 1. A row with 1 run is one measurement. No conclusion about an engine is drawn.

## What was measured

Drafting means that a small, cheap model (or a built-in head) guesses the next tokens and the main model checks them. The question here: how fast is decoding with the DFlash2 drafter at different draft limits?

- Device: one NVIDIA GB10 (DGX Spark class), 128 GB unified memory.
- Model: Qwen4-35B-A3B, APEX I-Balanced GGUF, with the DFlash2 drafter (BF16 GGUF).
- Build: llama.cpp `e571a692` with the patch series of LocalAI `c1be8a1b3a` (47 patches). The series includes patch `0095-dflash2-attn-mix-tap`, a fix for the DFlash2 drafter. **The DFlash2 columns of smoke phase 1 were measured without this fix.**
- Server: the plain `llama-server` binary. This is **not** the LocalAI gRPC backend. Paged serving was not enabled.
- Common flags: `-ngl 99 -fa on --kv-unified -b 2048 -ub 2048 -cms 256 --ctx-checkpoints 32 --jinja`; 1 stream: `-c 16384 -np 1`; 4 streams: `-c 40960 -np 4`.
- Sampling: greedy (temperature 0, top_k 1, seed 1), thinking off, prompt cache off. Each server got one warm-up pass of the three prompts first.
- Prompts, 256 output tokens at most: `prose` ("Write a 300-word essay on the history of the printing press."), `code` ("Write a Python module with an LRU cache class (get, put, eviction) and unittest tests. Output only code."), `edit` (a generated document of several thousand tokens; rewrite two of its sections with one word replaced). At 4 streams each request starts with its own short request id line.

## Arms

| Arm | Flags |
|---|---|
| plain | no drafter |
| DFlash2, Automatic | `--spec-type draft-dflash2 --spec-auto --spec-draft-n-max 16`: the server chooses plain decoding or a draft length while it runs |
| MTP | `--spec-type draft-mtp --spec-auto --spec-draft-n-max 6 --spec-draft-p-min 0.75 --spec-draft-vocab auto`: also with the automatic controller |
| DFlash2, fixed N | `--spec-type draft-dflash2 --spec-draft-n-max N --spec-draft-p-min P` |

The drafter has a block size of 8, so the server clamps every limit above 7 to 7. (a) This row was started with limit 15 and the server clamped it to 7.

The first round ran every combination of limit 2, 3, 5, 7, 11, 15 and p_min 0, 0.5, 0.75 once at 1 stream. Only some combinations were repeated, and the 4-stream arms were picked from that first round. All runs are in [data/dflash2-drafting/runs.csv](../data/dflash2-drafting/runs.csv).

## How to read the columns

- **tok/s at 1 stream**: decode speed as the server reports it. It does not include reading the prompt.
- **tok/s at 4 streams**: all 4 streams together, counted by the client as streamed chunks per second while all 4 are producing output. The two kinds of speed are not comparable with each other.
- **acceptance**: accepted draft tokens divided by drafted tokens, over all runs of the row.
- **mean accepted length**: 1 + accepted draft tokens divided by verification steps. 1.00 would mean no gain per step.

## 1 stream

### prose

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 62.1 (62.0 to 62.5) | - | - | - |
| DFlash2, Automatic | 3 | 70.1 (60.6 to 70.3) | 37% | 2.17 | 0/3 |
| MTP, automatic controller, limit 6, p_min 0.75 | 3 | 67.5 (66.7 to 68.2) | 56% | 2.31 | 0/3 |
| DFlash2, fixed 3, p_min 0 | 3 | 68.8 (68.4 to 70.6) | 35% | 2.06 | 0/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 76.4 (75.7 to 76.4) | 62% | 2.31 | 0/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 68.6 (68.6 to 69.4) | 82% | 2.40 | 0/3 |
| DFlash2, fixed 7, p_min 0 | 3 | 63.6 (63.5 to 65.4) | 19% | 2.30 | 0/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 66.0 (64.5 to 68.1) | 49% | 2.10 | 0/3 |
| DFlash2, fixed 7, p_min 0.75 | 1 | 63.3 | 80% | 2.38 | 0/1 |

### code

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 62.0 (61.7 to 62.2) | - | - | - |
| DFlash2, Automatic | 3 | 115.1 (105.4 to 129.6) | 63% | 4.90 | 0/3 |
| MTP, automatic controller, limit 6, p_min 0.75 | 3 | 107.5 (107.2 to 113.3) | 88% | 4.72 | 0/3 |
| DFlash2, fixed 3, p_min 0 | 3 | 107.5 (106.8 to 110.6) | 79% | 3.36 | 0/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 110.2 (109.7 to 110.5) | 88% | 3.51 | 0/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 103.5 (102.5 to 104.2) | 91% | 3.33 | 0/3 |
| DFlash2, fixed 7, p_min 0 | 3 | 135.8 (133.3 to 137.7) | 61% | 5.20 | 0/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 137.5 (127.3 to 139.5) | 74% | 5.51 | 0/3 |
| DFlash2, fixed 7, p_min 0.75 | 1 | 123.2 | 92% | 5.22 | 0/1 |

### edit

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 60.8 (60.6 to 61.5) | - | - | - |
| DFlash2, Automatic | 3 | 92.3 (91.5 to 92.7) | 48% | 3.23 | 3/3 |
| MTP, automatic controller, limit 6, p_min 0.75 | 3 | 130.9 (130.4 to 132.2) | 91% | 6.34 | 3/3 |
| DFlash2, fixed 3, p_min 0 | 3 | 98.1 (97.0 to 98.5) | 71% | 3.13 | 3/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 93.7 (92.4 to 95.0) | 76% | 2.99 | 3/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 97.2 (97.1 to 99.6) | 94% | 2.99 | 3/3 |
| DFlash2, fixed 7, p_min 0 | 3 | 86.2 (82.6 to 86.4) | 34% | 3.35 | 3/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 92.5 (91.4 to 92.5) | 64% | 3.19 | 3/3 |
| DFlash2, fixed 7, p_min 0.75 | 1 | 96.5 | 88% | 3.09 | 1/1 |

## 4 streams

### prose

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 147.9 (146.2 to 148.8) | - | - | - |
| DFlash2, Automatic | 3 | 148.9 (135.6 to 162.2) | 39% | 2.20 | 0/3 |
| MTP, automatic controller (b) | 3 | 145.5 (142.7 to 145.7) | - (b) | - (b) | 0/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 95.4 (95.1 to 101.5) | 61% | 2.35 | 0/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 89.9 (88.5 to 92.0) | 79% | 2.36 | 0/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 87.6 (86.9 to 90.4) | 52% | 2.53 | 0/3 |

### code

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 162.1 (155.0 to 163.0) | - | - | - |
| DFlash2, Automatic | 3 | 154.6 (150.7 to 221.6) | 59% | 4.64 | 0/3 |
| MTP, automatic controller (b) | 3 | 150.6 (149.3 to 181.8) | - (b) | - (b) | 0/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 196.0 (191.9 to 209.0) | 87% | 3.44 | 0/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 160.6 (150.7 to 172.2) | 93% | 3.41 | 0/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 170.4 (163.8 to 170.7) | 74% | 5.25 | 0/3 |

### edit

| Arm | runs | tok/s, median (min to max), higher is better | acceptance | mean accepted length | runs with the same text as plain |
|---|---:|---:|---:|---:|---:|
| No drafting (plain) | 3 | 142.0 (142.0 to 142.5) | - | - | - |
| DFlash2, Automatic | 3 | 150.6 (146.1 to 195.9) | 72% | 3.25 | 1/3 |
| MTP, automatic controller (b) | 3 | 137.0 (134.5 to 137.5) | - (b) | - (b) | 2/3 |
| DFlash2, fixed 3, p_min 0.5 | 3 | 126.0 (122.3 to 126.1) | 84% | 3.10 | 2/3 |
| DFlash2, fixed 3, p_min 0.75 | 3 | 118.5 (118.3 to 119.1) | 94% | 2.91 | 2/3 |
| DFlash2, fixed 7, p_min 0.5 (a) | 3 | 107.5 (107.5 to 109.8) | 71% | 3.27 | 1/3 |

## Notes

(b) **MTP hardly drafted at 4 streams.** The automatic controller chose plain decoding at 4 streams (it says so in the server log). Each 4-stream MTP cell drafted only 0 to 8 tokens in total, so these rows show plain decoding, not MTP, and no acceptance figure is given.

**The Automatic arm has a wide spread at 4 streams.** The controller switches between plain decoding and draft lengths 3 and 7 while it runs, and the runs did not take the same path. On `code`, two runs drafted only 4 and 4 tokens in total (almost no drafting) and the third drafted 1180; their speeds were 154.6, 150.7 and 221.6 tok/s. Read its median with the range.

**Output equality.** The text of a drafting run is compared with the text of the plain run of the same round.

- 1 stream, `edit`: every drafting arm gave the same text as plain.
- 1 stream, `prose`: no drafting arm gave the same text as plain.
- 1 stream, `code`: only fixed 2 with p_min 0 gave the same text as plain (see the CSV file). The other arms did not.
- 4 streams: equality varies by run; see the tables.

Where the texts part depends on the arm and the draft length. The cause is not verified. Speed rows with different text are not an exact like-for-like comparison.
