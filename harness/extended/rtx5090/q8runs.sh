#!/usr/bin/env bash
set -u
bench=${BENCH:-bench.py}
model=Q8_0/Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf
runq8() {
    python "$bench" "$@" --model "$model" --cpu 9 --device 24576 --host 8192
}
runq8 ram --name q8-patched
runq8 stockram --name q8-stock
runq8 localai --name q8-api
runq8 stream --name q8-stream --lengths 512
runq8 ram --name q8-trace --trace --rounds 0 --lengths 512 --switch HC_NORM --switch SMALL_K_INCLUSIVE --switch SPLIT_GATE --switch MMQ_STREAM_K_ORDER
python "$bench" pdl-off --switch HC_NORM --name trace-hc-pdl --trace --rounds 0 --lengths 512 4096
