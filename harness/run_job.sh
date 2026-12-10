#!/bin/bash
# Run one rep of one engine, one run (off|A|B) and one context in a single job.
# Every path is an argument. Nothing runs outside the given --out and --work directories.
#
#   run_job.sh --engine stock|localai|ollama|strata --run off|A|B --ctx TOKENS --rep N
#              --config CONFIG.json --plan plan.json --workload DIR --out OUT --work SCRATCH
#              [--subset smoke|reduced|full] [--cells a,b] [--arms x,y] [--slots 24,16]
#              [--slots-config FILE] [--commands FILE] [--libfix FILE] [--no-stage] [--python PYTHON]
#
# Exit codes: 0 done (cells may still have failed: read the result rows), 2 bad arguments,
# 3 file hash or size mismatch, 5 shared libraries missing for the engine.
# The script logs engine version and file hashes (OUT/preflight.json), the effective server settings of each
# server group (OUT/<arm>/_server-*/startup.json) and records a server that does not start as result rows
# with status 'failed to start' and the log tail. It stops every server it started, also on a signal.
set -uo pipefail
HERE=$(dirname "$(readlink -f "$0")")
PY=python3; STAGE=1
engine=''; run=''; ctx=''; rep=''; config=''; plan=''; workload=''; out=''; work=''
subset=''; cells=''; arms=''; slots=''; libfix=''; slots_config=''; commands=''
while [[ $# -gt 0 ]]; do
  case $1 in
    --engine) engine=$2; shift 2 ;; --run) run=$2; shift 2 ;; --ctx) ctx=$2; shift 2 ;; --rep) rep=$2; shift 2 ;;
    --config) config=$2; shift 2 ;; --plan) plan=$2; shift 2 ;; --workload) workload=$2; shift 2 ;;
    --out) out=$2; shift 2 ;; --work) work=$2; shift 2 ;; --subset) subset=$2; shift 2 ;;
    --cells) cells=$2; shift 2 ;; --arms) arms=$2; shift 2 ;; --slots) slots=$2; shift 2 ;;
    --libfix) libfix=$2; shift 2 ;; --slots-config) slots_config=$2; shift 2 ;; --commands) commands=$2; shift 2 ;; --no-stage) STAGE=0; shift ;; --python) PY=$2; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
for v in engine run ctx rep config plan workload out work; do
  [[ -n ${!v} ]] || { echo "missing --${v}" >&2; exit 2; }
done
mkdir -p "$out" "$work" || exit 2
out=$(readlink -f "$out"); work=$(readlink -f "$work")
exec > >(tee -a "$out/job.log") 2>&1
export PYTHONDONTWRITEBYTECODE=1
T=$(mktemp -d "$work/job.XXXXXX") || exit 2        # the only directory this script deletes
PYPID=''

kill_leftovers() {
  # Kill by recorded PID only (never by name pattern). Servers run in their own process groups.
  local f pid
  for f in "$T"/app-*/server.pid; do
    [[ -f $f ]] || continue
    pid=$(cat "$f"); [[ $pid =~ ^[0-9]+$ ]] || continue
    if kill -0 "$pid" 2>/dev/null; then echo "leftover server $pid: stopping"; kill -INT -- -"$pid" 2>/dev/null || true; sleep 3
      kill -KILL -- -"$pid" 2>/dev/null || true; fi
  done
}
cleanup() {
  if [[ -n $PYPID ]] && kill -0 "$PYPID" 2>/dev/null; then kill -TERM "$PYPID" 2>/dev/null; for _ in $(seq 1 60); do kill -0 "$PYPID" 2>/dev/null || break; sleep 1; done
    kill -KILL "$PYPID" 2>/dev/null || true; fi
  kill_leftovers
  rm -rf "$T"
}
trap cleanup EXIT
trap 'exit 143' TERM HUP INT

echo "job start $(date -u +%FT%TZ) engine=$engine run=$run ctx=$ctx rep=$rep"
cfg=$config
if [[ $STAGE -eq 1 ]]; then
  "$PY" "$HERE/orchestrate.py" stage --config "$config" --engine "$engine" --dest "$T/bin" --out-config "$T/config.json" || { echo "staging failed"; exit 3; }
  cfg=$T/config.json
fi
[[ -n $libfix ]] && . "$libfix"
fail_rows() {   # reason exit-code
  "$PY" "$HERE/orchestrate.py" run --config "$cfg" --engine "$engine" --run "$run" --ctx "$ctx" --rep "$rep" --plan "$plan" \
    --workload "$workload" --out "$out" --work "$T" --subset "$subset" --fail-all "$1"
  echo "$2" >"$out/job.exit"; exit "$2"
}
# shared libraries: engines that start a helper binary need it too
for exe in $("$PY" -c 'import json,sys;e=json.load(open(sys.argv[1]))["engines"][sys.argv[2]];print(" ".join(x for x in (e.get("bin"),e.get("grpc_server")) if x))' "$cfg" "$engine"); do
  if ldd "$exe" 2>/dev/null | grep -q 'not found'; then ldd "$exe" | grep 'not found'; fail_rows "shared library missing for $(basename "$exe")" 5; fi
done
"$PY" "$HERE/orchestrate.py" preflight --config "$cfg" --engine "$engine" --run "$run" --out "$out" || fail_rows "file hash, size or presence check failed (see preflight.json)" 3
echo "preflight ok: $(grep -c '"sha256"' "$out/preflight.json") hashes logged"

args=(run --config "$cfg" --engine "$engine" --run "$run" --ctx "$ctx" --rep "$rep" --plan "$plan" --workload "$workload" --out "$out" --work "$T")
[[ -n $subset ]] && args+=(--subset "$subset"); [[ -n $cells ]] && args+=(--cells "$cells")
[[ -n $arms ]] && args+=(--arms "$arms"); [[ -n $slots ]] && args+=(--slots "$slots")
[[ -n $slots_config ]] && args+=(--slots-config "$slots_config"); [[ -n $commands ]] && args+=(--commands "$commands")
"$PY" "$HERE/orchestrate.py" "${args[@]}" &
PYPID=$!
wait "$PYPID"; rc=$?
PYPID=''
echo "$rc" >"$out/job.exit"
echo "job end $(date -u +%FT%TZ) rc=$rc"
exit "$rc"
