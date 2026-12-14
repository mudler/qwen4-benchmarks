#!/usr/bin/env bash
# One fresh model directory per launch. Use replay.py in a second terminal.
set -euo pipefail
profile=${1:?model profile required}
slots=${2:?slot count required}
here=$(cd "$(dirname "$0")" && pwd)
root="$PWD/${3:?new run directory name required}"
mkdir "$root"
mkdir "$root"/{home,models,data,backends,gen,up,config}
case "$profile" in
    q8-*|bare) ln -s "$PWD"/Q8_0/*.gguf "$root/models/" ;;
    apex-*) ln -s "$PWD/v2.gguf" "$root/models/" ;;
    *) exit 2 ;;
esac
python3 "$here/api_config.py" "$profile" "$slots" >"$root/models/qwen4.yaml"
if [[ $profile == *-off ]]; then
    export LLAMA_LOCALAI_NGRAM_AUTO=0 LLAMA_LOCALAI_MTP_LOOKUP=0
else
    unset LLAMA_LOCALAI_NGRAM_AUTO LLAMA_LOCALAI_MTP_LOOKUP
fi
export HOME="$root/home" TMPDIR="$root"
export LD_LIBRARY_PATH="$PWD/deps/root/usr/lib/$(gcc -dumpmachine):$PWD/build/bin:${LD_LIBRARY_PATH:-}"
exec "${LOCALAI_BIN:-./local-ai}" run --address 127.0.0.1:18221 \
    --models-path "$root/models" --backends-path "$root/backends" \
    --data-path "$root/data" --generated-content-path "$root/gen" \
    --upload-path "$root/up" --localai-config-dir "$root/config" \
    --external-grpc-backends "llama-cpp:$PWD/gen/grpc-server" \
    --disable-web-ui --log-level debug >"$root/server.log" 2>&1
