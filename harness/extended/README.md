# Replay the extended Qwen4 measurements

The client sends raw prompts. It requests 128 output tokens with greedy sampling, seed 1, and no drafting.
It lets the model stop at an end token. Short responses stay in the data.

## Rebuild the tables

Run these commands from the repository root with Python 3.12.

```sh
python3 -B -m unittest discover -s harness/extended
python3 -B harness/extended/report.py
```

To update the README and website, run the [site build](../site/) next.

The report reads each `requests.jsonl` under `data/extended/`.
It writes [the tables](../../reports/extended.md), [the charts](../../charts/extended/), and [the summary](../../data/extended/summary.csv).
Prompt generation, replay, and decoding native IDs for output hashes require the `tokenizers` package.

## Recreate the prompts

Use CPython 3.12.3. Other versions can include different help text.
The generator takes passages from Python's built-in help topics and asks for a 500-word explanation.
It truncates the passages at token boundaries. The manifest checks each input file, including the rounding of the last token.

```sh
python3 -m pip install tokenizers==0.23.3
curl -fL -o tokenizer.json https://huggingface.co/strata-engine/Qwen4-35B-A3B-Strata/resolve/be0314cb8e869650794a139c336a62af475ec561/tokenizer/tokenizer.json
echo 'acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e  tokenizer.json' | sha256sum -c
python3 harness/extended/workload.py tokenizer.json prompts
(cd prompts && sha256sum -c ../harness/extended/workload.sha256)
```

Each scenario has one warmup burst and three measured bursts. They use different passages.
At four and eight streams, each request in a burst starts with a different numeric label.
The 4,096-token and 16,384-token prompts start with the same passage for a given repetition.
Disable prompt reuse where possible. Check the engine's prompt counts after each replay.

## Replay a server

Start the server with the slot count that matches the test. Use one slot for all three prompt lengths.
Use four or eight slots for the additional 512-token bursts.
The baseline uses 32,768 context tokens, FP16 KV for the GGUF engines, and a batch size of 2,048.
The llama.cpp servers share one KV pool. Ollama allocates context per stream.

For stock llama.cpp, start the server in a separate terminal.
Set `MODEL` to the GGUF path.

```sh
llama-server -m "$MODEL" --alias m --port 8080 -ngl 99 -fa on --kv-unified \
  -b 2048 -ub 2048 -c 32768 -np 1 --jinja --no-webui -s 1
```

Run the client on the same machine. Use a new output directory for each server and slot count.

```sh
python3 harness/extended/replay.py stock tokenizer.json prompts raw/stock-p1 --slots 1 --port 8080
python3 harness/extended/ingest.py raw --device gb10 --weights APEX-I-Balanced-v2 > requests.jsonl
python3 harness/extended/summary.py requests.jsonl > summary.csv
```

For LocalAI on GB10 or Thor, set `LOCALAI` and `GRPC_SERVER` to the frontend and backend executables.
Use `MODEL` for the GGUF path. For a split model, select the first shard and keep both shards in the same directory.
The [launcher](unified/run-localai.sh) creates an isolated application directory.
The [model settings](unified/model.yaml) disable prompt reuse and drafting.
Start a new process with a new directory for each slot count. Save its debug log for the backend prompt timings.

```sh
export MODEL LOCALAI GRPC_SERVER
bash harness/extended/unified/run-localai.sh app-p1 1 > server-p1.log 2>&1
```

After the API starts, load the model with a short request from another terminal.
Use the same tokenizer and prompt files as for stock llama.cpp.

```sh
curl -fsS http://localhost:8080/v1/completions -H 'Content-Type: application/json' \
  -d '{"model":"m","prompt":"Hello","max_tokens":2,"temperature":0}'
python3 harness/extended/replay.py localai tokenizer.json prompts raw/localai-p1 \
  --slots 1 --port 8080 --log server-p1.log
```

For Ollama, use `ollama`, `--port 11434`, and `--model NAME` with an imported GGUF.
Set `OLLAMA_NUM_PARALLEL` to the slot count. Enable flash attention and set `OLLAMA_KV_CACHE_TYPE=f16`.
The original runs preload the model. Ollama also receives two discarded 128-token warmups after startup.
At one slot, use `--length 512 --length 4096` for the first process.
Restart the server before running `--length 16384`. Otherwise Ollama can reuse 2,048 prompt tokens.
The report excludes cached runs. The corresponding records have a null prefill rate.

For Strata, pass the full command after `--native`.
Pass `--tokenizer tokenizer.json` to `ingest.py` to hash the decoded output. Add `--batch 4` or `--batch 8` before `--serve` for concurrent streams.

```sh
python3 harness/extended/replay.py strata tokenizer.json prompts raw/strata-p1 --slots 1 \
  --native strata-q4-lite --native "$PACK" --ple-gguf "$PLE" --max-context 32768 --serve
```

## Read the records

- The client excludes repetition zero and the short health checks. The measured repetitions share a server process for each slot count.
- TTFT runs from request dispatch to the first nonempty text or native token. TPOT divides the time from first to last output by the number of token intervals.
- The client counts output tokens with the reference tokenizer or native token IDs. It checks engine counts when available.
  Adjacent generated tokens can merge when the client retokenizes the complete text.
  In that case, the client accepts Ollama's `eval_count` of 128 only when the stream has 128 nonempty deltas and stops at the length limit.
  Both counts remain in the request record.
- Prefill uses llama.cpp prompt timings, LocalAI log entries, Ollama prompt evaluation duration, or Strata's native prefill time.
  With several slots, the LocalAI log gives the prompt times in completion order.
  Request zero stores the complete list in `burst_prompt_ms`. The table uses the median of those rates.
  For Strata batches the client joins each admission to its preceding native prompt timing.
  If that event is missing, the client retains only the number of input IDs it sent.
- The summary excludes a configuration from speed tables if any measured burst fails the work checks.
  Each burst must finish every request at the cap with the expected prompt length and no reported cache hits.
  The summary requires at least three consecutive measured repetitions starting at one.
- The client takes medians across streams and then across bursts. The CSV includes minimum and maximum burst values.
  These ranges describe prompt variation and timing variation together. They are not confidence intervals.
- Compare native and HTTP results separately. The native client sends token IDs and bypasses HTTP processing and server tokenization.

## Output screening

A request can reach its token limit and still repeat the same text.
The tables omit speed metrics for the whole scenario when an output has status `degenerate`.
The original timing, count, reason and digest stay in the data.

For GB10 and the RTX 5090 Ollama runs, the ingestion script checks the full output.
It flags a non-space character repeated at least 32 times, 16 identical consecutive stream pieces,
or a fragment of two to 64 characters repeated eight or more times over at least 48 characters.
A short heading underline can be valid formatting.
The [native checks](native/README.md#output-checks) use decoded text and token IDs.
The first RTX 5090 llama.cpp and LocalAI runs retained output hashes and the first 100 characters.
A prefix alone cannot rule out a loop later in the response.

## Linux storage counters

To include disk reads and swap for an HTTP server, pass its process ID to `replay.py` with `--pid`.
The client samples the server and its current children before and after each burst, including the short health check.
It reports the change in Linux `read_bytes` and the sum of `VmSwap` at the end of the burst.
Swap at the end can be smaller than peak swap. Reads served by the file cache do not add to `read_bytes`.
If the process set changes between samples, the client leaves the counters blank.
Export one server and weight combination at a time.

```sh
python3 harness/extended/counters.py raw/ollama-q8 > counters.csv
```
