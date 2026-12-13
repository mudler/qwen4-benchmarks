"""Encode fleet pp*.jsonl prompts with the Qwen4 tokenizer before timing."""
import json
import sys
from pathlib import Path
from tokenizers import Tokenizer

t = Tokenizer.from_file(sys.argv[1])
traces = {}
for path in sorted(Path(sys.argv[2]).glob("pp*-p*-r*.jsonl")):
    n = int(path.name.split("-")[0][2:])
    rows = [t.encode(json.loads(line)["prompt"]).ids for line in path.read_text().splitlines()]
    assert all(len(ids) == n for ids in rows)
    traces[path.stem] = rows
print(json.dumps(traces, separators=(",", ":")))
