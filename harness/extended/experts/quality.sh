set -eu
mkdir -p quality
python3 - <<'PY'
import json
from pathlib import Path
Path('quality/passage.txt').write_text(json.loads(Path('pp16384-p1-r0.jsonl').read_text())['prompt'])
PY
sha256sum quality/passage.txt
score(){
  local mode=$1 baseline=$2 kind=$3
  source arm.sh "$mode"
  local args=()
  if [[ $kind = compare ]];then args+=(--kl-divergence);fi
  local label=quality/$baseline-$mode-$kind
  echo "score $label $(date -u)"
  python3 guard.py "$label" "$EXE/bin/llama-perplexity" -m "$MODEL" -ngl 99 -b 2048 -ub 2048 -c 2048 \
    -fa on -ctk f16 -ctv f16 --fit off --no-repack -ot 'per_layer_token_embd.weight=CPU' -lm none -lzm off \
    -f quality/passage.txt --chunks 4 --kl-divergence-base "quality/$baseline.kld" "${args[@]}" >"$label.log" 2>&1 || { tail -14 "$label.log";return 1; }
  if [[ $kind = compare ]];then grep -E 'Mean.*KLD:|Mean PPL\(Q\) |Same top p:' "$label.log";else test -s quality/$baseline.kld;fi
}
if [[ $# -ne 0 ]];then score "$@";exit;fi
score mixed-off mixed save
score mixed-off mixed compare
score down-off mixed compare
score down-off down save
score down-off down compare
score down-bf16 down compare
