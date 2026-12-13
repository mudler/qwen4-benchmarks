# Concurrent LocalAI requests on the RTX 5090

Use the [frontend build](../README.md#localai-frontend-and-expert-placement), APEX v2 model, tokenizer and [prompts](../../workload.sha256). Install the Python package `tokenizers`. Set `R` to the absolute path of the [RTX 5090 scripts](../). Run in the directory containing the build, model, tokenizer.json and prompts. The launcher writes qwen4.yaml into this directory.

```sh
for n in 4 8; do
  python3 "$R/mmvq/guard.py" "frontend-p$n" bash "$R/frontend/burst.sh" "$n"
done
python3 "$R/../ingest.py" runs/frontend-p4 --device rtx5090 --weights APEX-I-Balanced-v2 --mode ple-ram > requests.jsonl
python3 "$R/../ingest.py" runs/frontend-p8 --device rtx5090 --weights APEX-I-Balanced-v2 --mode ple-ram >> requests.jsonl
python3 "$R/../summary.py" requests.jsonl > summary.csv
cat frontend-p*-guard.json > contention.jsonl
```

The client sends one unmeasured burst followed by three measured bursts. Each request sends 512 tokens to the completions endpoint and asks for up to 128 tokens. The model configuration changes only the parallel slot count. The first burst includes model loading.

The server log lists prompt timings in completion order. We retain all prompt times for a burst together in `burst_prompt_ms` on request zero when the engine reports one full prompt per request. Each individual prefill field stays empty. The summary uses the median of the per-prompt rates in each burst.

The logs confirmed four and eight slots respectively, each with a context limit of 32,768 tokens. The model requested unified KV. The gRPC log contains a one-token health check before each burst. We excluded that entry from prefill. All 48 client requests, including warmups, read 512 tokens and generated 128 tokens. The reference tokenizer counted 128 output tokens for each completion. Both guard runs saw no other GPU client. The gRPC executable had SHA-256 `57e56c11f3c1a675fa8c7251aadee27956720e910d96bccc489d5e785bf3352f`.

The [summary](../../../../data/extended/rtx5090/frontend/summary.csv) reports median throughput of 463.22 tokens/s at four slots and 598.43 at eight.
