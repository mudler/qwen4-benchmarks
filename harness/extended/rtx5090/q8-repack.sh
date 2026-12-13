#!/usr/bin/env bash
set -u
bench=${BENCH:-bench.py}
model=Q8_0/Qwen4-35B-A3B-Q8_0-00001-of-00002.gguf
python "$bench" ram --name q8-repack --model "$model" --cpu 9 --lengths 512 --repack
