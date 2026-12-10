# Were the engines run with comparable settings? (audit of smoke phase 1)

> **SMOKE PHASE 1, UNMATCHED SETTINGS. One run per cell (n=1). This audit compares the settings that each engine actually ran with, read from its command line, its configuration and its server log.**

Verdicts: MATCHED, DIFFERENT (how), UNKNOWN (not in any log or command line). "log" means a line of the server log. "argv" means the command line of the server. The settings that were started are also in [data/servers.csv](../data/servers.csv).

Runs: off = no drafting, A = MTP drafting, B = DFlash2 drafting. Ollama and Strata have no B run. No Ollama or Strata job exists for 512k yet.

## Table 1: 128K 

Columns: S = stock llama-server, L = LocalAI (grpc-server through its YAML), O = Ollama, T = Strata.

| Setting | S off / A / B | L off / A / B | O off / A | T off / A | Verdict |
|---|---|---|---|---|---|
| Model file | the v2 GGUF, 38006269984 bytes, sha256 09e87cd5...30f0d0 (job config) | same sha256 (job config) | same sha256, imported with `ollama create` (blob name = sha256, `create` line in log) | NOT the GGUF: the Strata Balanced pack sha256 8f2ee55f...bcbe7 + the PLE GGUF sha256 d40e5a44... | S, L, O MATCHED. T DIFFERENT |
| Quant | GGUF file type 17 (Q5_K mix). Read from the GGUF header: experts Q5_K x31, Q6_K x9, Q8_0 x1; shared experts Q8_0; no IQ types | same file | log: `file type = Q5_K - Medium`, same file | Strata "balanced" tier, geometry q4_lite, 894 trunk tensors (log). 10240 experts in VRAM | T DIFFERENT (about 4-bit experts vs Q5_K/Q6_K) |
| Drafter file (B) | the BF16 drafter GGUF, sha256 33a8191b...614603 | same | none (not supported) | none; DFlash2 flag accepted but ignored (the run log) | S, L MATCHED; O, T no B |
| MTP source (A) | head embedded in the GGUF (log: "creating MTP draft context against the target model") | same GGUF (`[mtp]` line: embedded head detected) | same GGUF | separate file the Strata MTP pack sha256 a88c15d2... | T DIFFERENT |
| Context per request | n_ctx_slot = 262144 (log, unified pool). The "128K" label only scales the prompts | n_ctx_slot = 262144 (log) | 131072 per slot (`n_ctx_seq = 131072`, log) | `--max-context 131072` (argv) | DIFFERENT: S, L allow 2x of O, T |
| Pool tokens | `-c 262144` (argv) | `context_size` 262144 (log "effective runtime tuning") | `-c 786432` (6 x 131072, argv) | `data/servers.csv` says 1048576, engine takes no pool flag | DIFFERENT |
| Slots | off 32; A 16 (the 32-slot MTP server was killed by the memory guard); B 32 for 6 servers, 16 for 2 (`data/servers.csv`) | off 32; A 16 (7 servers); B 32 (6), 16 (2) | 6 (`-np 6`, argv) | 8 (`--batch 8`) | DIFFERENT between engines AND between off and A inside S and L |
| Batch / ubatch | `-b 2048 -ub 2048` (argv) | `batch: 2048`, `ubatch:2048` (YAML template; log n_batch=2048). Effective ubatch UNKNOWN (no `llama_context` line) | `-b 2048 -ub 2048` (argv) | prefill chunk 1024 (log) | S, O MATCHED; L matched by config only; T DIFFERENT |
| Flash attention | `-fa on` (argv) | log: `flash_attention="auto"`; resolved value UNKNOWN | `--flash-attn on` (argv); log `flash_attn = enabled` | n/a | L UNKNOWN |
| KV cache K / V | default f16 (no flag) | log `f16=false`; no cache-type option in YAML, so default f16, not shown in log | `--cache-type-k f16 --cache-type-v f16` (argv) | UNKNOWN | MATCHED by default (S, L, O) |
| Unified KV | `--kv-unified` (argv; log `kv_unified = 'true'`) | log `kv_unified = 'true'` | `kv_unified = false` (log) | n/a | O DIFFERENT |
| mmap / mlock / no-mmap | default (no flag) | default; log "localai_drop_page_cache: mmap not_used" | `--load-mode dio` (argv) | PLE table lock failed, "reading rows from the drive" (log) | O, T DIFFERENT. S vs L UNKNOWN |
| Offload layers | `-ngl 99` (argv) | log `n_gpu_layers=99999999`; fit says 41/41 layers on GPU | log `offloaded 42/42 layers to GPU` | experts 10240 in VRAM, 0 in host memory | MATCHED (S, L, O). Engram table 11.5 GB on host in S, L, O |
| Threads | 20 (log `n_threads = 20`) | 20 (log) | 20 (log system_info) | UNKNOWN | MATCHED |
| Prompt cache | llama.cpp default RAM cache, no `-cram` flag; request `cache_prompt` false except prefix cells (`harness/bench/adapters.py`) | `cache_ram:4096` in YAML; log shows eviction lines; PLUS a disk prompt cache, limit 20480 MiB, active (log "disk prompt cache", "saved prompt with 65791 tokens to disk") | built-in cache, 8192 MiB limit (log); the API request cannot turn it off. Reuse seen: `prompt_eval_cached_count` 124 (short-P4), 14336 (long-32768), 30720 (long-65536) | UNKNOWN | DIFFERENT: only L has a disk cache; O reuses prefixes in cells where S and L do not |
| Context shift | not enabled (default off) | UNKNOWN | `--context-shift --keep 4` (argv); request sends `shift:false` | n/a | O argv DIFFERENT; no shift seen (`truncated = 0` in all slot-release lines) |
| Paged KV and preemption | none (stock) | paged serving ON, prefill budget adaptive (log `params_parse: paged serving: on, prefill budget=-1`); `paged_preempt:true` set in the paged-on arm (and default true in source) | none | none | S/O/T no feature; L DIFFERENT by design |
| Lazy mode | n/a | not set in the harness YAML; log has no lazy line: UNKNOWN (gallery YAML sets `lazy_mode:on`) | n/a | n/a | UNKNOWN |
| Spec type | off: none. A: `--spec-type draft-mtp`. B: `-md drafter --spec-type draft-dflash2` (argv) | off: `spec_type:none`. A: `draft-mtp`. B: `draft-dflash2` + draft model (YAML; log "adding speculative implementation 'draft-dflash2'") | off: none. A: `--spec-type draft-mtp --spec-draft-backend-sampling` (argv) | A: `--mtp FILE --spec 4`; drafting only for a single stream (harness note) | MATCHED in type; O and T add own flags |
| Draft n_max / n_min / p_min | A: no flag, default UNKNOWN (log has no param line). B: `--spec-draft-n-max 7`, log `n_max=7, n_min=0, p_min=0.00` | A: log "up to 6 tokens" (spec_mode auto). B: `spec_n_max:7`, log `n_max=7, n_min=0, p_min=0.00` | A: `--spec-draft-n-max 4` (argv) | `--spec 4` | A DIFFERENT (stock unknown, LocalAI 6, Ollama 4, Strata 4). B MATCHED (7) |
| Spec auto mode, max streams | none: always drafts | `spec_mode: auto (default)`; log "speculative drafting paused at 4 decoding streams". `spec_vocab_trim: auto` on for MTP | none: always drafts | single stream only | DIFFERENT. Large effect, see ranking |
| Sampling | request: temperature 0, seed 1, no top_k/top_p/penalties (`harness/bench/adapters.py`); defaults apply, effectively greedy | YAML `temperature: 0`, `top_k: 1`; request temperature 0, seed 1. Penalty defaults UNKNOWN | Modelfile temperature 0, seed 1; log sampler: top_k 20, top_p 0.95, repeat_penalty 1.0, greedy chain | native `temperature=0 seed=1` | Effectively greedy everywhere: MATCHED in intent. Penalty and top_k values differ (no effect at temperature 0) |
| Repeat limit | none: runs to the cap (long-4096 output is a repeating word, 256 tokens produced) | none seen | `{"error":"prediction aborted, token repeat limit reached"}` in `long-4096` and `4k-fit-P1` at 128K and 256K, off and A | n/a | O DIFFERENT: stops early where S and L do not |
| Chat template / jinja | `--jinja`; requests use raw `/v1/completions`, so no template is applied | `use_jinja:true`, `use_tokenizer_template`; same raw completions | `raw:true` (no template) | token ids sent directly | MATCHED in effect (raw prompt) |
| max_tokens, ignore_eos | `max_tokens` per row, `ignore_eos:true` | same body; whether LocalAI honours `ignore_eos` UNKNOWN | `num_predict` per row; no ignore_eos in Ollama | cap per row | O DIFFERENT (can stop on EOS or repeat guard) |
| Warmup | harness warmup: 1 request, prompt "hello", 8 tokens (`harness/bench/client.py`) | same, plus patch 0085 (a 128-token decode at load, log not shown) | same 8-token warmup. Did NOT warm multi-token prefill | same | DIFFERENT effect, see Ollama section |
| Env variables | none set (harness env only) | `HOME` only; log mentions `LOCALAI_DISABLE_HARDWARE_DEFAULTS` as an option, not set. No `LLAMA_LOCALAI_*` set. Defaults on: `localai_mmq_stream_k_order`, `fa_ncols2`, `pdl_stage`, `mmq_few_start`, `moe_group_small`, `fast_sample`, `graph_arenas`, `moe_stream`, `moe_prefetch`, `moe_cache_preload`, `mmq_fused_iq`, `fa_q4_0_rows`; off: `split_gate`, `small_k_inclusive` (log "engine defaults") | `OLLAMA_NUM_PARALLEL 6`, `OLLAMA_CONTEXT_LENGTH 131072`, `OLLAMA_FLASH_ATTENTION true`, `OLLAMA_KV_CACHE_TYPE f16`, `OLLAMA_KEEP_ALIVE` infinite, `OLLAMA_MAX_LOADED_MODELS 1` (log "server config") | none | MATCHED where set |
| Build | llama.cpp 882eca0e0, unpatched, CUDA arch 121a (README versions table; log fingerprint `b1-882eca0`) | LocalAI master 2f622ad60 + 43 patches on llama.cpp 882eca0e0, arch 121a, go 1.26 (README versions table; log `ARCHS = 1210`) | Ollama 0.40.21, own llama-server build, CUDA archs list includes 1210; the v12 libs were skipped, cuda_v13 used (log) | strata-q4-lite 0.1.77 (`strata/SHA256SUMS.txt`); the pack README asks for 0.2.26 or newer | DIFFERENT builds; T engine older than its pack requires |
| Keep alive / resident | server per run | server per run, model loaded before warmup (harness change, see known issues) | `keep_alive -1`; model resident after the first request (`load_duration` 1-12 ms afterwards) | server per run | MATCHED |

## Differences at 256K  and 512K 

| Setting | 256K | 512K |
|---|---|---|
| Stock and LocalAI slots, pool | off 16; A 8 (5 servers); B 16. Pool 524288, n_ctx_slot 524288 (`data/servers.csv`) | same as 256K (pool 524288, off 16, A 8, B 16). 256K and 512K differ only in prompt sizes |
| Stock and LocalAI A at 256K and 512K | 2 servers "failed to start" (overload-100k, recovery-16k: killed with code -9 / connection closed) | same |
| Ollama | `-c 1048576 -np 4` (262144 per slot, argv in the job); same flags otherwise | NOT RUN |
| Strata | `--max-context 262144 --batch 4` | NOT RUN |
| Memory guard | `memguard.flag` present in stock and LocalAI A jobs of all contexts | same |

## Ollama: why 68 to 96 s to the first token in the short cells

Evidence is the server log (+ the raw response done records) of the 128k Ollama jobs (MTP and no-drafting runs). Same pattern at 256k.

- short-P1 done record (A): `load_duration` 1.6 ms, `prompt_eval_count` 128, `prompt_eval_cached_count` 0, `prompt_eval_duration` 68.5 s (off: 96.4 s), `eval_duration` 1.9 s for 128 tokens. So the model was resident (load took 124.6 s in the warmup request, "llama-server started in 122 seconds") and the time is in prompt processing: 128 tokens at 1.9 tokens per second (slot line `prompt eval time = 68504 ms / 128 tokens`). Decode afterwards ran at 67 tokens per second.
- Not truncation, not context shift: `n_ctx_slot = 131072`, `task.n_tokens = 128`, `truncated = 0`, no "truncating" line, no shift line. Not a prompt-cache replay: cached count is 0, and the log says "cached n_tokens = 0, memory_seq_rm [0, end)".
- The warmup request (1 prompt token, 8 output tokens) took 14.4 s prompt and 32 s decode in A (4.6 s per token; off: 13.5 s prompt, decode fast). The 128-token prompt then paid a second cold start, because the 8-token warmup did not touch the multi-token prefill path and most experts. Later requests of the same shape: short-P4 members 6.6 to 9.5 s for 128 tokens (about 51 ms per token, still 20 times slower than stock at about 0.4 ms per token), and 3.7 s for 4 new tokens.
- Settings seen: num_ctx 131072 (`OLLAMA_CONTEXT_LENGTH`), num_parallel 6, keep_alive -1, flash attention on, KV f16, `--load-mode dio` (direct IO load, 11 GB weight buffer on host), `-b 2048 -ub 2048`. The most probable cause is lazy first-touch of weights or kernels in the dio load mode. The logs show the symptom (slow prefill on first use of a shape), not the mechanism: UNKNOWN until a rerun with a longer warmup.
- Conclusion: the 68 to 96 s is a cold-start cost counted inside the cell, not the steady speed of Ollama. Treat short-P1 and the first requests of every new shape as invalid for Ollama.
- "token repeat limit reached": Ollama aborts the stream when one token repeats many times. In `long-4096` and `4k-fit-P1` the greedy output is the word "iron" repeated (stock produced the same word for all 256 tokens, finish_reason length). The cells end early with `partial` and 0 successful tokens (summary.json: outcomes partial, unfinished 107 to 109 tokens). Property of the Ollama server, not of the prompt length. Output length differs from S and L in these cells, so their throughput is not comparable.
- Other Ollama-only effects: prefix reuse in long cells (`prompt_eval_cached_count` 14336 of 32768, 30720 of 65536, while S sends `cache_prompt:false`); "forcing full prompt re-processing due to lack of cache data" lines on hybrid memory (checkpointing); MTP `n_max` 4 with `--spec-draft-backend-sampling`.

## Strata

`--native Balanced.strata --ple-gguf PLE-Q8_0.gguf --max-context N --batch S [--mtp MTP.strata --spec 4] --serve` (argv).
Max-context 131072 (128K) and 262144 (256K), batch 8 and 4. Binary strata-q4-lite 0.1.77; its pack README requires 0.2.26 or newer.
Weights: Balanced pack sha256 8f2ee55f... (matches the Strata checksum file), 22.64 GB, 4-bit class geometry `q4_lite`, "96.8% same next word as the original" per its README. MTP file sha256 a88c15d2.... PLE table Q8_0 (21.76 GB), not locked in RAM. Drafting only on a single stream, run B not supported.
Not comparable: different weights (not the GGUF), different quantisation, older engine, native line protocol with token ids (no HTTP, no tokenizer on the server side), slots 8/4, max-context instead of pool, and no setting of KV type, flash attention or ubatch. Use it only for rough single-stream orientation.

## LocalAI: are our options active?

Build: staged `local-ai` and `lai-grpc-server` come from LocalAI master 2f622ad606 with 43 patches on llama.cpp 882eca0e0 (README versions table). The newer LocalAI master at the time of the audit has 43 commits since, 44 patches, pin e571a692a21a.
Commits since 2f622ad606 that touch the backend, `pkg` or `core` and could change speed:
- 43bfba93d6 patch 0093 (n-gram drafting by default with a self-off rule). Not applicable here: a MoE model with a draft model or MTP gets no n-gram drafter, and the commit says MoE models get the default off. No effect on off, A or B runs.
- a184da5348 llama.cpp bump 882eca0e0 to e571a692a21a, with rebased patches 0010 (MMQ stream-k order, large rewrite), 0022, 0080, 0091. Upstream kernels and the first of these touch the MMQ path used by Q5_K/Q6_K experts: could change speed in either direction. Not measured.
- 07dac8d9ce gallery recommends Qwen4 I-Balanced (a recommendation only, no default change). No serving-policy file (serving and draft policy sources) differs.
A rebuild on the latest master is planned as a separate arm. The old build and its results stay in the repository. If LocalAI is rebuilt, stock llama.cpp must be rebuilt at the same llama.cpp pin, or the two cannot be compared.

| Optimisation (patch list) | Verdict | Evidence |
|---|---|---|
| Paged KV, paged serving | ACTIVE | log `paged serving: on, prefill budget=-1` in every LocalAI server, also in off |
| Preemption (`paged_preempt`) | ACTIVE (set in the paged-on arm, default true in source) | YAML arm option; no log line |
| Prefill budget, admission groups | ACTIVE as adaptive | log `prefill budget=-1 (-1 = adaptive)`, `engine defaults: prefill_budget on, auto`. Admission groups: no log line, UNKNOWN |
| `cache_ram` 4096 | UNKNOWN | in YAML, no log line with the limit. Disk prompt cache (20 GiB limit) is active |
| Lazy mode | UNKNOWN | not in the harness YAML, no log line |
| MTP auto policy (`spec_mode: auto`) | ACTIVE, and it changes the result | log `spec_mode: auto ... up to 6 tokens`; log `speculative drafting paused at 4 decoding streams`. the run log: LocalAI A generated 897 draft tokens against 92375 for stock in the same cell set |
| `spec_vocab_trim` | ACTIVE (auto) for MTP | log `spec_vocab_trim: auto` in A, absent in B (no MTP head) |
| Engram placement (0086) | ACTIVE | log `qwen4exp engram bytes=11520258048 policy=loader-default` (off, A); `policy=existing-fit: failed to create llama_context` in B, i.e. fell back to the plain fit |
| Warmup prompt batch (0085), MoE cache preload (0091) | `localai_moe_cache_preload` listed "on" but the MoE cache is off ("moe_cache_mib" 0, status unchanged, no streaming): INACTIVE (not applicable). 0085: UNKNOWN |
| Fused gate/up MMQ for IQ experts (0092) | INACTIVE, not applicable | GGUF header: experts are Q5_K, Q6_K, Q8_0; no IQ2/IQ3. Switch shows "on" but no tensor matches |
| MoE small-group MMVQ (0016) | INACTIVE, not applicable | switch detail `q5_0,mxfp4`; the model has neither |
| Sparse FA for q4_0 (0094) | INACTIVE, not applicable | KV cache is f16 |
| MMQ stream-k order, FA ncols2, PDL stage, few-start, fast sample, graph arenas | ACTIVE (switch "on", set_by default) | log "engine defaults". Whether each kernel is hit by Q5_K on sm_121 UNKNOWN |
| `split_gate`, `small_k_inclusive` | INACTIVE, switched off by default | log |
| Qwen4-specific defaults | ACTIVE: engram policy; `[mtp] embedded MTP head detected but spec_type already configured; leaving user choice intact` (our explicit `spec_type` wins) | log |

Comparison with the LocalAI gallery YAML (the Qwen4 I-Balanced entry and its DFlash2 entry):

| Option | Gallery YAML | Our harness template | Verdict |
|---|---|---|---|
| spec_type | draft-mtp (DFlash2: draft-dflash2, `draft_max:7`) | off none, A draft-mtp, B draft-dflash2 with `spec_n_max:7` | MATCHED (A, B); off is ours |
| paged_kv, paged_preempt | true, true | paged_kv default true; `paged_preempt:true` in the paged-on arm | MATCHED |
| parallel | 8 | 32 / 16 / 8 by context and run | DIFFERENT |
| cache_ram, ubatch, batch | 4096, 2048, 2048 | 4096, 2048, 2048 | MATCHED |
| lazy_mode | on | absent | DIFFERENT |
| context_size | 131072 | 262144 or 524288 (pool) | DIFFERENT |
| sampling | temperature 1, top_k 20, top_p 0.95, min_p 0, repeat_penalty 1 | temperature 0, top_k 1; no penalty set | DIFFERENT by design (greedy) |
| model file | the v1 file of the same quantization, 38006270240 bytes | the v2 GGUF, 38006269984 bytes (v2) | DIFFERENT file |
| mmproj, function grammar | set | absent | not relevant to speed |

Options that could make LocalAI faster on this model and were not enabled: `spec_mode:fixed` or `adaptive` for MTP (auto pauses drafting at 4 streams); `lazy_mode:on` as in the gallery; `parallel` matched to real use (8) instead of 16 to 32; `draft_max` for MTP beyond the 6 chosen by auto; `prefill_budget` values 256 or 0 (arms exist in `harness/config/commands.json`, not run: the run log 18:05); `spec_mode` tuning for DFlash2 (auto up to 7). Not run yet: the paged-off arm.
