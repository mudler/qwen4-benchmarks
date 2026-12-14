"""Recompute the paired 128-token block bootstrap for the A100 GDN trial."""

import csv
import math
from pathlib import Path
import random
from statistics import mean

path = Path(__file__).resolve().parents[2] / "data/cuda-dec14/gdn-blocks.csv"
with path.open(newline="") as src:
    blocks = list(csv.DictReader(src))

rng = random.Random(920)
for name in sorted({b["source"] for b in blocks}) + ["all"]:
    subset = [b for b in blocks if name == "all" or b["source"] == name]
    before = [float(b["off_mean_nll"]) for b in subset]
    after = [float(b["on_mean_nll"]) for b in subset]
    delta = [y - x for x, y in zip(before, after)]
    changes = sorted(100 * math.expm1(sum(rng.choices(delta, k=len(delta))) / len(delta))
                     for _ in range(10000))
    print(name, "positions", 128*len(delta), "PPL", math.exp(mean(before)),
          math.exp(mean(after)), "95% interval (%)", changes[250], changes[9749],
          "changed", sum(int(b["changed"]) for b in subset))
