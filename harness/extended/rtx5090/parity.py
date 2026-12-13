"""Compare UTF-8 output hashes within each burst series and across paired runs."""

import argparse
import csv
import json
import sys
from pathlib import Path


def hashes(path):
    result = {}
    for line in (path / "results.jsonl").read_text().splitlines():
        burst = json.loads(line)
        repeat = burst["rep"]
        if repeat == 0:
            continue
        for request, v in enumerate(burst["values"]):
            key = (burst["pp"], burst["slots"], repeat, request)
            if key in result:
                raise ValueError(f"duplicate {key}")
            result[key] = v["sha"]
    return result


def compare(first, second, output):
    a, b = hashes(first), hashes(second)
    if a.keys() != b.keys():
        raise ValueError("unmatched bursts")
    for (pp, p, rep, i), x in sorted(a.items()):
        y = b[pp, p, rep, i]
        prior = (pp, p, rep - 3, i)
        output.writerow(
            [
                first.name,
                second.name,
                pp,
                p,
                rep,
                i,
                x,
                y,
                int(x == y),
                int(x == a[prior]) if prior in a else "",
                int(y == b[prior]) if prior in b else "",
            ]
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pairs", type=Path, nargs="+")
    args = parser.parse_args()
    if len(args.pairs) % 2:
        parser.error("pass one or more pairs of result directories")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(
        [
            "first",
            "second",
            "prompt_tokens",
            "concurrency",
            "rep",
            "request",
            "first_sha256",
            "second_sha256",
            "paired_equal",
            "first_repeated_equal",
            "second_repeated_equal",
        ]
    )
    for before, after in zip(args.pairs[::2], args.pairs[1::2]):
        compare(before, after, writer)
