set -eu
unset Q4_TEST_GROUPED Q4_TEST_MMQ
label=$1
shift
case "${label##*-}" in
  flat) ;;
  grouped) export Q4_TEST_GROUPED=1 ;;
  mmq) export Q4_TEST_MMQ=1 ;;
  chunks) set -- --prefill 2048 ;;
  *) exit 2 ;;
esac
export P=1 DEVICE=rtx5090 ENGINE=basalt WEIGHTS=NVFP4
exec python3 extended.py src/bin/basalt --model Qwen4-35B-A3B-NVFP4.basalt \
  --spec 0 --suffix-draft 0 --prompt-cache 0 --ple-io ram --max-context 32768 --kv fp16 "$@" --serve \
  > "runs/$label.jsonl" 2>"runs/$label.log"
