# Reproduce the Qwen4 measurements

Choose the harness that matches the report. Each test uses its own prompt set, settings, and timing boundaries.

| Question | Report | Harness |
|---|---|---|
| How does the latest measured LocalAI build compare with stable? | [Release results](../reports/release.md) | [LocalAI API](release/) |
| How does drafting affect throughput? | [Paired replay](../reports/drafting.md) | [HTTP](draft/http-native/http/) and [native](draft/http-native/native/) |
| What changes with prompt length and placement? | [Serving measurements](../reports/extended.md) | [Extended replay](extended/) |
| How does the server handle bursts and overload? | [35 workloads](../reports/paged.md) | [Paged serving](paged/) |
| What happens at 128K through 1M? | [Historical smoke tests](../reports/history.md) | [Smoke test harness](#smoke-test-harness) |

[Rebuild the README and website](site/) from the published summaries. For individual experiments, follow the reproduction links in the [report guide](../README.md#reference).

## Smoke test harness

This harness measures LLM serving speed and capacity for four engines: stock llama.cpp, LocalAI, Ollama and Strata.
It uses Python 3 (standard library only, plus the `tokenizers` package when a `tokenizer.json` file is the tokenizer).
It starts no GPU job by itself: you give it the paths of the binaries and files. Every path, URL and device comes from an argument or a config file.

## What it does

1. `make_plan.py` writes `plan.json`: the matrix of cell x engine x arm x run x context x rep. Each row has a status (`planned`, `not supported`, `invalid`), the reasons, flags and its subsets (`smoke`, `reduced`, `full`, `c1024k`).
2. `make_workload.py` adds the long-prompt cells and the scaled pressure cells to a base trace bundle. It writes natural-text prompts of exact token length.
3. `run_job.sh` runs one rep of one engine, one run and one context in one job. It calls `orchestrate.py`.
4. `aggregate.py` writes the summary CSV files and the exactness gate.
5. `charts.py` writes SVG charts. `build_report.py` writes the suspect list and the per-context reports from the CSV files.

## Terms

- Run `off`: no drafting. Run `A`: built-in MTP. Run `B`: DFlash2 drafter.
- Arm: one configuration of an engine (for example `stock`, `localai-paged-on`).
- Context: the maximum tokens of one request. The server has as many slots as fit (see `config/slots.json`).
- Cell: one workload. The base cells are in `config/base-cells.json`. Each context adds long-prompt cells (`longctx-*`) and scaled pressure cells named `<cell>-c<ctx>k`.
- Capacity-only cell: the engines do unequal work. Only completed counts are valid. Never compare speed.

## Rules built in

- Temperature 0, seed 1, `ignore_eos` on, `cache_prompt` off (on only for prefix cells).
- The same file by SHA-256 for every engine. The job stops with exit code 3 on a mismatch.
- A cell is `comparable` only if all compared engines completed all requests, reached the output cap and the server confirmed the input token count. Otherwise the label is `unequal work`.
- Native interfaces (Strata) and capacity-only cells are never compared by speed.
- The aggregate reports gap counts (over 100, 150, 200, 400 ms), not only p99.
- The first request (warmup) is never scored.
- One rep per job. Arms are rotated by rep number.

## Quick start

```
python3 make_plan.py --out plan.json --contexts 131072,262144,524288
python3 make_workload.py --base BUNDLE --out WORKLOAD --tokenizer SPEC --plan plan.json     # once
bash run_job.sh --engine stock --run A --ctx 131072 --rep 0 \
    --config engines.json --plan plan.json --workload WORKLOAD \
    --out results/stock-A-128k-r0 --work SCRATCH --subset smoke
python3 aggregate.py --plan plan.json --results results --out agg
python3 charts.py --data agg --out charts
```

`BUNDLE` holds `cells.json`, `counts.json` and the trace files of the base cells.
Long prompts are natural text: by default the docstrings and comments of the Python standard library (`--corpus stdlib`). The text depends on the Python version. Give `--corpus FILE_OR_DIR` to pin it. The sha256 of the corpus is written to `WORKLOAD/generated/corpus.sha256`.
`SPEC` is a tokenizer: `hf:FILE` (a `tokenizer.json`), `pack:DIR` (a module with `load_tokenizer()`), `server:URL` (a server with `/tokenize`) or `words` (tests only).

## Config file (`engines.json`)

```
{ "model":   {"path": "...gguf", "sha256": "...", "size": 0},
  "drafter": {"path": "...gguf", "sha256": "..."},
  "tokenizer": "hf:FILE",
  "engines": {
    "stock":   {"bin": "...", "sha256": "...", "version_cmd": ["..", "--version"], "help_cmd": [".."], "extra_args": []},
    "localai": {"bin": "...", "grpc_server": "...", "grpc_server_sha256": "..."},
    "ollama":  {"bin": "...", "version_label": "..."},
    "strata":  {"bin": "...", "model": "...", "ple_gguf": "...", "mtp": "..."} } }
```

Command templates are in `config/commands.json`. Model YAML templates for LocalAI are in `templates/localai-{off,A,B}.yaml.in`. The Ollama Modelfile is `templates/Modelfile.in`. Edit the templates, not the code.

## Engines

| Engine | Interface | Start | Health |
|---|---|---|---|
| stock | `/v1/completions` | `llama-server ... --kv-unified -fa on -b 2048 -ub 2048 -c POOL -np SLOTS` | `/health` |
| localai | `/v1/completions` | `local-ai run` with a model YAML | `/readyz` |
| ollama | `/api/generate` | `ollama serve`, then `ollama create` | `/api/version` |
| strata | stdin and stdout, token ids | `strata-q4-lite --native PACK --serve --max-context CTX --batch SLOTS` | `READY` line |

## Job script

`run_job.sh` takes every path as an argument. It copies the binaries to a scratch folder, optionally sources a library fix file, checks `ldd`, logs hashes, sizes and versions in `OUT/preflight.json`, starts a fresh server per server group (trying the slot candidates in order), and writes `OUT/<arm>/<cell>/result.json` for every planned row. It stops every server on a normal end and on a signal. It kills only the process IDs it recorded and deletes only the scratch folder that it created. Memory is sampled every 2 s.

## Output

`aggregate.py` writes `summary_reps.csv`, `summary_cells.csv` (median, min and max over reps, and the `compare_label`) and `exactness.csv` (text of a drafting run against the no-drafting run, request by request). `charts.py` and `build_report.py` read these files.

## Tests

```
python3 -m unittest discover -s tests -v
```

The tests use fake engines (`tests/mock_engines.py`) and run the whole path without a GPU or a network.
