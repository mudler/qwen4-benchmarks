"""Generate the eight distinct prompt bodies for each 512-token set."""

import hashlib
import json
from pathlib import Path

from tokenizers import Tokenizer

suffix = "\nExplain the Python code and concepts in the passage in 500 words.\nAnswer:"
tokenizer = Tokenizer.from_file("tokenizer.json")


def encode(text):
    return tokenizer.encode(text, add_special_tokens=False).ids


def passage(corpus, index, label):
    for start in range(2000*index, 2000*index + 10):
        for size in range(485, 510):
            body = tokenizer.decode(corpus[start:start+size], skip_special_tokens=False)
            text = label + "\n" + body + suffix
            if len(encode(text)) == 511:
                text += " "
            if len(encode(text)) == 512:
                return text
    raise ValueError(f"cannot construct prompt {index}")


manifest = Path(__file__).with_name("varied.sha256")
dest = Path("varied")
dest.mkdir(exist_ok=True)
for rep, line in enumerate(manifest.read_text().splitlines()):
    expected, name = line.split()
    rows = list(map(json.loads, Path(name).read_text().splitlines()))
    source = json.loads(Path(f"pp16384-p1-r{rep}.jsonl").read_text())
    corpus = encode(source["prompt"].split("\n", 1)[1])
    for i, row in enumerate(rows[1:], 1):
        row["prompt"] = passage(corpus, i, row["prompt"].split("\n", 1)[0])
    data = "".join(json.dumps(row) + "\n" for row in rows).encode()
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"checksum differs for {name}")
    (dest / name).write_bytes(data)
