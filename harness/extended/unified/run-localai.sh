#!/usr/bin/env bash
# Launch the LocalAI HTTP API with its patched backend for the unified-memory tests.
set -eu
: "${MODEL:?Set MODEL to the GGUF path, or to the first shard of a split model}"
: "${LOCALAI:?Set LOCALAI to the LocalAI executable}"
: "${GRPC_SERVER:?Set GRPC_SERVER to the patched grpc-server executable}"
app=${1:?Supply an unused application directory}
slots=${2:-1}
case "$slots" in 1|4|8) ;; *) echo "Use 1, 4 or 8 slots" >&2; exit 2;; esac
model=$(realpath -e "$MODEL")
localai=$(realpath -e "$LOCALAI")
grpc=$(realpath -e "$GRPC_SERVER")
mkdir "$app"
app=$(realpath "$app")
mkdir "$app"/{models,data,backends,gen,up,config,home}
ln -s "$model" "$app/models/"
if [[ $model == *-00001-of-00002.gguf ]]; then
    second=${model%-00001-of-00002.gguf}-00002-of-00002.gguf
    test -f "$second"
    ln -s "$second" "$app/models/"
fi
python3 - "$(dirname "$0")/model.yaml" "$model" "$slots" >"$app/models/m.yaml" <<'PY'
import json
from pathlib import Path
import sys
template, model, slots = sys.argv[1:]
print(Path(template).read_text().replace("parallel:1", "parallel:" + slots)
      .replace("model.gguf", json.dumps(Path(model).name)), end="")
PY
export HOME="$app/home"
exec "$localai" run --address "localhost:${PORT:-8080}" --models-path "$app/models" \
    --data-path "$app/data" --backends-path "$app/backends" \
    --generated-content-path "$app/gen" --upload-path "$app/up" \
    --localai-config-dir "$app/config" --external-grpc-backends "llama-cpp:$grpc" \
    --disable-web-ui --log-level debug
