"""Count direct CUDA launches and graph captures for each trace process."""

import csv
import re
import sys
from pathlib import Path

w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(["name", "phase", "mmvq", "geometry", "moe_standard", "moe_grouped", "mmq"])
for path in sorted(map(Path, sys.argv[1:])):
    lines = (path / "server.log").read_text(errors="replace").splitlines()
    start = next(i for i, line in enumerate(lines) if "processing task," in line)
    for phase, part in (("startup", lines[:start]), ("burst", lines[start:])):
        launches = [line for line in part if "TRACE " in line]
        vec = [line for line in launches if "mul_mat_vec_q<" in line]
        geom = sum(bool(re.search(r", [12], 4> K=", line)) for line in vec)
        group = sum("localai_mul_mat_vec_q_moe_group" in line for line in launches)
        standard = sum("mul_mat_vec_q_moe" in line for line in launches) - group
        mmq = sum("mul_mat_q" in line for line in launches)
        if not vec:
            raise ValueError(f"No MMVQ launch visible in {path}")
        w.writerow([path.name, phase, len(vec), geom, standard, group, mmq])
