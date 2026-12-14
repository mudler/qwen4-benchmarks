set -eu
unset LLAMA_LOCALAI_FP4_ROUTES LLAMA_LOCALAI_FP4_ROUTES_TRACE LLAMA_LOCALAI_FP4_GATHER LLAMA_LOCALAI_FP4_DOWN_BF16
export EXE=build
MODEL=v2.gguf
case "$1" in down-*) MODEL=down.gguf;; esac
case "${1##*-}" in
  clean) export EXE=control ;;
  off) ;;
  routes) export LLAMA_LOCALAI_FP4_ROUTES=1 ;;
  gather) export LLAMA_LOCALAI_FP4_GATHER=1 ;;
  bf16) export LLAMA_LOCALAI_FP4_DOWN_BF16=1 ;;
  *) exit 2 ;;
esac
export LD_LIBRARY_PATH="$PWD/$EXE/bin:${LD_LIBRARY_PATH:-}"
