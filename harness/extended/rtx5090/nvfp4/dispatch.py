"""Count direct and graph capture launches by phase, excluding MMQ fixups."""

import csv
import json
import re
import sys
from pathlib import Path


def phases(path):
    lines = (path / "server.log").read_text(errors="replace").splitlines()
    start = next(i for i, line in enumerate(lines) if "processing task," in line)
    generated = [
        i for i, line in enumerate(lines) if re.search(r"n_gen = \d+, n_remaining =", line)
    ]
    values = json.loads((path / "results.jsonl").read_text())["values"]
    if len(values) != 1 or len(generated) != values[0]["n"] or values[0]["n"] != 128:
        raise ValueError(f"Unverified first token boundary in {path}")
    if values[0]["timings"]["prompt_n"] != 512 or values[0]["timings"]["cache_n"]:
        raise ValueError(f"Unexpected prompt in {path}")
    yield "startup", lines[:start]
    yield "through_first_token", lines[start:generated[0]]
    yield "after_first_token", lines[generated[0]:generated[-1] + 1]


def counts(lines):
    launches = [line for line in lines if "TRACE " in line]
    # GGML_TYPE_NVFP4 = 40, GGML_PREC_Q4 = 40, GGML_PREC_Q8 = 30.
    mmq = [
        line for line in launches
        if "_Z9mul_mat_qIL9ggml_type40E" in line or "mul_mat_q<(ggml_type)40," in line
    ]
    vec = [
        line for line in launches
        if "mul_mat_vec_q<(ggml_type)40," in line or "mul_mat_vec_qIL9ggml_type40E" in line
    ]
    moe = [
        line for line in launches
        if "mul_mat_vec_q_moe<(ggml_type)40," in line or "mul_mat_vec_q_moeIL9ggml_type40E" in line
    ]
    q4, q8 = [
        sum(bool(re.search(rf"L9ggml_prec{p}E|\(ggml_prec\){p},", line)) for line in mmq)
        for p in (40, 30)
    ]
    if q4 + q8 != len(mmq):
        raise ValueError("Unexpected MMQ precision")
    return [q4, q8, len(vec), len(moe)]


writer = csv.writer(sys.stdout, lineterminator="\n")
writer.writerow(["arm", "phase", "nvfp4_mmq_q4", "nvfp4_mmq_q8", "nvfp4_mmvq", "nvfp4_mmvq_moe"])
for path in map(Path, sys.argv[1:]):
    for phase, lines in phases(path):
        writer.writerow([path.name.removeprefix("nv-dispatch-"), phase, *counts(lines)])
