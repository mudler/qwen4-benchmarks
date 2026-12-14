set -eu
source arm.sh "$1"
extra=()
if [[ $2 = trace-* ]];then
  export LLAMA_LOCALAI_FP4_ROUTES_TRACE=1 SAMPLE=1
  extra=(--trace --lengths 4096 --rounds 0)
else
  export SAMPLE=0
fi
exec python3 runner.py patched --model "$MODEL" --name "$2" --port 19397 "${extra[@]}"
