"""Generate standard prompts and four independent 4096-token controls."""
import subprocess
import sys
from pathlib import Path
from tokenizers import Tokenizer
import json
import workload

tokenizer = Tokenizer.from_file(sys.argv[1])
directory = Path("prompts")
workload.generate(tokenizer, directory)
for r, label in enumerate(["Ochre", "Lilac", "Teal", "Violet"], start=4):
    start = 16000 + 58000 * r - 119
    tokens = tokenizer.encode(label + "\n" + workload.CORPUS[start:start+28672]).ids
    for size in range(4074, 4096):
        prompt = tokenizer.decode(tokens[:size]) + workload.SUFFIX
        if len(tokenizer.encode(prompt).ids) == 4095:
            prompt += " "
        if len(tokenizer.encode(prompt).ids) == 4096:
            break
    else:
        raise ValueError(f"Bad prompt {r}")
    (directory / f"pp4096-p1-r{r}.jsonl").write_text(json.dumps({"prompt": prompt}) + "\n")
with open("ids.json","wb") as target:
    subprocess.run([sys.executable, "encode.py", sys.argv[1], directory], stdout=target,check=True)
original = Path("native.py").read_text()
assert original.count("for rep in range(4):") == 1
Path("extended.py").write_text(original.replace("for rep in range(4):","for rep in range(8 if n == 4096 else 4):"))
