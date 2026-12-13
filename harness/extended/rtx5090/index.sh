set -eu
export PATH=$PWD/tools/bin:$PATH PYTHONPATH=$PWD/tools
python - <<'PY'
from pathlib import Path
p=Path('src/tests/test-backend-ops.cpp')
s=p.read_text()
needle='    // lightning_indexer\n'
assert s.count(needle)==2
p.write_text(s.replace(needle,needle+'''    for (int kv : { 8192, 32768, 65536 }) {
        for (int bs : { 1, 2, 3, 4, 6, 8 }) {
            test_cases.emplace_back(new test_lightning_indexer(128, 4, kv, bs, 1, 1, GGML_TYPE_F32));
        }
    }
'''))
PY
ninja -C build -j1 test-backend-ops
for value in 0 1;do
 LLAMA_LOCALAI_LI_SMALL_TILE=$value build/bin/test-backend-ops test -b CUDA0 -o LIGHTNING_INDEXER -j 4 >index-$value.log 2>&1
done
bash micro.sh
