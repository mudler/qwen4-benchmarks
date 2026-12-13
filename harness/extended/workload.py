"""Regenerate the raw prompts from CPython 3.12.3 help topics and a Qwen4 tokenizer."""
import argparse
import hashlib
import json
from pathlib import Path
from pydoc_data import topics

SUFFIX = "\nExplain the Python code and concepts in the passage in 500 words.\nAnswer:"
CORPUS = "\n\n".join(topics.topics[k] for k in sorted(topics.topics))
CELLS = [(512, 1), (4096, 1), (16384, 1), (512, 4), (512, 8)]


def prompt(tokenizer, length, rep):
    # The source document had 119 characters before the first help topic.
    start = (150 + 4000 * rep if length == 512 else 16000 + 58000 * rep) - 119
    label = ("Amber", "Blue", "Green", "Red")[rep]
    text = label + "\n" + CORPUS[start:start + length * 7]
    tokens = tokenizer.encode(text).ids
    for size in range(length - 22, length):
        q = tokenizer.decode(tokens[:size]) + SUFFIX
        count = len(tokenizer.encode(q).ids)
        if count == length - 1:
            q += " "
        if len(tokenizer.encode(q).ids) == length:
            return q
    raise ValueError("Check tokenizer and help topics")


def generate(tokenizer, out):
    out.mkdir(exist_ok=True, parents=True)
    for length, slots in CELLS:
        for rep in range(4):
            q = prompt(tokenizer, length, rep)
            name = f"pp{length}-p{slots}-r{rep}.jsonl"
            lines = []
            for index in range(slots):
                text = q
                if slots > 1:
                    label, body = q.split("\n", 1)
                    text = str(index) * len(tokenizer.encode(label).ids) + "\n" + body
                if len(tokenizer.encode(text).ids) != length:
                    raise ValueError(f"Length mismatch in {name}")
                row = dict(prompt=text, id=index, t=0, max_tokens=128, kind="compact")
                lines.append(json.dumps(row) + "\n")
            data = "".join(lines).encode()
            (out / name).write_bytes(data)
            print(hashlib.sha256(data).hexdigest(), name, sep="  ")


if __name__ == "__main__":
    from tokenizers import Tokenizer
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(Tokenizer.from_file(args.tokenizer), args.out)
