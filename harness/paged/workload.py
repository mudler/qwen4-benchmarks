"""Rebuild the original synthetic requests and check the sealed trace hashes."""
import argparse
import hashlib
import json
from pathlib import Path
import random

HERE = Path(__file__).resolve().parent
CELLS = json.loads((HERE.parent / "config/base-cells.json").read_text())
WORDS = "river cloud field lamp snow bright iron plant apple star hill stone bridge clock rain silver red amber winter garden market".split()
TOKENIZER = "acfb8b5f1aefe5b6705cb33f4bd82e0525efcd6c26658f26a15397696983262e"


def read_rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def generate(tokenizer, out):
    if hashlib.sha256(tokenizer.read_bytes()).hexdigest() != TOKENIZER:
        raise ValueError("Unexpected tokenizer")
    from tokenizers import Tokenizer
    tk = Tokenizer.from_file(str(tokenizer))

    def length(text):
        return len(tk.encode(text, add_special_tokens=False).ids)

    def exact(n, seed, head, tail):
        rng = random.Random(seed)
        size = n - length(head) - length(tail)
        prompt = head + "".join(" " + rng.choice(WORDS) for _ in range(size)) + tail
        if length(prompt) != n:
            raise ValueError(seed)
        return prompt

    def row(i, text, cap, kind):
        return dict(id=i, t=0.0, kind=kind, prompt=text, max_tokens=cap)

    def prompt(n, i, group, cap):
        tail = "\nDescribe a journey that connects the objects above in chronological order."
        if group == "incumbent":
            tail = "\nWrite a detailed numbered story of one hundred steps using these objects. Start at step one."
        return row(i, exact(n, f"{group}:{i}", f"Record {i}:", tail), cap, group)

    def serialize(rows):
        return "".join(json.dumps(r, sort_keys=True, separators=(",", ":")) + "\n" for r in rows).encode()

    def trace(name):
        kind, _, size = name.partition("-")
        if kind in ("short", "incumbents", "4k"):
            params = {"short": (128, "short", 128), "incumbents": (128, "incumbent", 1024),
                      "4k": (4096, "document", 256)}
            n, group, cap = params[kind]
            return [prompt(n, i, group, cap) for i in range(int(size))]
        if kind == "long":
            return [prompt(int(size), 0, "document", 256)]
        if kind == "probe":
            return [row(0, "Count to three.", 8, "probe")]
        if kind == "mixed":
            rows = read_rows(HERE / CELLS["mixed-original"]["trace"])
            rows[8]["prompt"] = trace("long-32768")[0]["prompt"]
            return rows
        prefixes = [exact(512, f"prefix:{i}", WORDS[i].title() + ":", "")
                    for i in range(1 if size == "shared" else 16)]
        if kind == "prime":
            return [row(i, text, 1, kind) for i, text in enumerate(prefixes)]
        return [row(i, exact(544, f"suffix:{i}", prefixes[i % len(prefixes)],
                             f"\nTask {i}: Write a paragraph about these objects."), 128, kind)
                for i in range(16)]

    counts = {}
    for entry in (HERE / "traces.sha256").read_text().splitlines():
        sha, filename = entry.split()
        path = out / filename
        path.parent.mkdir(exist_ok=True, parents=True)
        data = (HERE / filename).read_bytes() if filename.startswith("historical/") else serialize(trace(path.stem))
        if hashlib.sha256(data).hexdigest() != sha:
            raise ValueError(f"Trace mismatch in {filename}")
        path.write_bytes(data)
        counts[filename] = [length(r["prompt"]) for r in read_rows(path)]
    (out / "counts.json").write_text(json.dumps(counts, sort_keys=True) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tokenizer", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    generate(args.tokenizer, args.out)
