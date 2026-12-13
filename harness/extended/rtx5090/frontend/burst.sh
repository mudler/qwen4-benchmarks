#!/usr/bin/env bash
# Run in the directory containing the build, model, tokenizer and prompts.
set -euo pipefail
here=$(dirname "$0")
slots=${1:?Use 4 or 8 slots}
[[ $slots = 4 || $slots = 8 ]]
port=${PORT:-18221}
dir=runs/frontend-p$slots
mkdir -p runs
mkdir "$dir"
sed "s/parallel:1$/parallel:$slots/" "$here/../qwen4.yaml" > qwen4.yaml
bash "$here/../frontend.sh" "$port" v2.gguf >"$dir/server.log" 2>&1 &
pid=$!
cleanup() {
  kill -TERM "$pid" 2>/dev/null || true
  wait "$pid" || true
}
trap cleanup EXIT
for i in {1..120}; do
  kill -0 "$pid"
  if curl -fs "http://localhost:$port/readyz" >/dev/null; then break; fi
  sleep 1
done
curl -fs "http://localhost:$port/readyz" >/dev/null
python3 "$here/../../replay.py" localai tokenizer.json . "$dir" \
  --slots "$slots" --model qwen4 --port "$port" --log "$dir/server.log"
