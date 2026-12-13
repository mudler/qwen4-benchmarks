"""Flag text loops in each retained response or matching full-text digest."""

import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from quality import anomaly


def samples(paths):
    for path in paths:
        for record in map(
            json.loads, (path / "results.jsonl").read_text().splitlines()
        ):
            for i, v in enumerate(record["values"]):
                yield path.name, record["pp"], record["rep"], i, v["sha"], v["sample"]


if __name__ == "__main__":
    rows = list(samples([Path(s) for s in sys.argv[1:]]))
    full = {
        sha: text
        for *_, sha, text in rows
        if hashlib.sha256(text.encode()).hexdigest() == sha
    }
    for run, n, rep, i, sha, text in rows:
        check = full.get(sha, text)
        print(
            json.dumps(
                {
                    "run": run,
                    "prompt_tokens": n,
                    "rep": rep,
                    "request": i,
                    "output_sha256": sha,
                    "coverage": "full" if sha in full else "prefix",
                    "characters_checked": len(check),
                    "anomaly": anomaly(check, []),
                }
            )
        )
