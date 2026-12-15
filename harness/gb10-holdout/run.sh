#!/usr/bin/env bash
set -euo pipefail
here=$(dirname "$(realpath "$0")")
if env | grep -E '^(LLAMA_|GGML_|PROBE_|LD_PRELOAD=|TRACE_COST=|PROFILE_LIB=|ORDERED=)' >/dev/null; then
    echo "Use a clean environment with no overrides for this replay." >&2
    exit 1
fi
mkdir runs
sha256sum -c "$here/../extended/workload.sha256"
sha256sum v2.gguf >model.log
grep '^d909d4900f9a7e3539be6cd0ecf0de3d40dfd1c96373c15b0f5cdee43b74ae50 ' model.log
cp "$here/../extended/rtx5090/bench.py" release.py
patch --batch -F0 -p0 < "$here/client.diff"
sed 's/"max_tokens": 128,/"max_tokens": 512,/;s/"ignore_eos": False,/"ignore_eos": True,/' release.py >long.py
python3 - <<'PY'
from pathlib import Path
s = Path("release.py").read_text()
i = s.index("    with (\n", s.index("def run():"))
j = s.index('    if os.getenv("ORDERED"):', i)
k = s.index('with (out / "gpu.csv")', j)
Path("fresh.py").write_text(s[:i] + s[j:k] + s[i:j] + s[k:])
PY
cp "$here/../gb10-direct/cost.cpp" .
bash "$here/../gb10-direct/build-cost.sh"
select_arm() {
    unset LLAMA_LOCALAI_DIRECT_PACK
    if [[ $1 == 0* ]]; then export LLAMA_LOCALAI_DIRECT_PACK=0; fi
}
for mode in 0 1; do
    select_arm "$mode"
    LD_PRELOAD=./cost.so Q4_COST=runs/test$mode.trace \
        build/bin/test-backend-ops test -b CUDA0 -o LOCALAI_DIRECT_PACK 2>&1 | tee "test$mode.log"
    test "$(grep -c 'LOCALAI_DIRECT_PACK .* OK' "test$mode.log")" = 8
done
for mode in 0 1; do
    select_arm "$mode"
    name=$mode-prof-p1
    TRACE_COST=runs/$name/kernel.trace python3 release.py patched --name "$name" \
        --slots 1 --lengths 4096 16384 --rounds 1 --pilot auto
    gzip -1 "runs/$name/kernel.trace"
done
run() {
    local arm=$1 slots=$2
    shift 2
    select_arm "$arm"
    unset ORDERED
    if [[ $arm == *a ]]; then export ORDERED=1; fi
    python3 release.py patched --name "$arm-p$slots" --slots "$slots" \
        --lengths "$@" --rounds 3 --pilot auto
}
for arm in 1a 0a 0b 1b 1c 0c 0d 1d; do run "$arm" 1 4096 16384; done
for slots in 4 8; do
    for arm in 1a 0a 0b 1b; do run "$arm" "$slots" 512; done
done
unset ORDERED
for arm in 0a 1a 1b 0b; do
    select_arm "$arm"
    python3 long.py patched --name "$arm-long-p1" --lengths 4096 --rounds 2 --pilot auto
done
for slots in 4 8; do
    for arm in 1a 0a; do
        select_arm "$arm"
        name=$arm-fresh-p$slots
        ORDERED=1 TRACE_COST=runs/$name/kernel.trace python3 fresh.py patched \
            --name "$name" --slots "$slots" --lengths 512 --rounds 1 --pilot auto
        gzip -1 "runs/$name/kernel.trace"
    done
done
unset LLAMA_LOCALAI_DIRECT_PACK
mkdir enabled
cp -a build/bin enabled/
sed 's/"native" if args.arm in \["stock", "stockram"\] else "build"/os.getenv("BINARY_TREE", "build")/' release.py >anchor.py
sed -i '/print(name, "ready"/a\    libs = sorted({row.split()[-1] for row in Path(f"/proc/{server.pid}/maps").read_text().splitlines() if "/libggml-cuda.so" in row})\n    (out / "library.txt").write_text(str(libs))\n    print(name, "LIBRARIES", libs, flush=True)\n    assert len(libs) == 1 and Path(libs[0]).resolve() == Path(exe + "/bin/libggml-cuda.so").resolve()' anchor.py
tar xf original.tar -C src
rm src/ggml/src/ggml-cuda/localai-direct-pack.cuh
touch src/ggml/src/ggml-cuda/{mmq.cu,mmq.cuh,fusion.cu,localai-patch-report.cu}
cmake --build build --target llama-server -j"${JOBS:-16}"
sha256sum build/bin/libggml-cuda.so enabled/bin/libggml-cuda.so
for arm in 0a 1a 1b 0b; do
    tree=build
    if [[ $arm == 1* ]]; then tree=enabled; fi
    BINARY_TREE=$tree LD_LIBRARY_PATH="$PWD/$tree/bin:${LD_LIBRARY_PATH:-}" python3 anchor.py patched \
        --name "$arm-master-p1" --slots 1 --lengths 4096 16384 --rounds 2 --pilot auto
done
python3 "$here/collect.py" . measurements
python3 "$here/summary.py" measurements
