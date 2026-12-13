"""Count diagnostic launches, including graph capture but excluding graph replay."""

import csv
import re
import sys
from pathlib import Path

w = csv.writer(sys.stdout, lineterminator="\n")
w.writerow(
    [
        "name",
        "iwzj",
        "jiwz",
        "gate_large_k",
        "gate_small_k",
        "gate_small_k_split",
        "li_vector",
        "li_tile4",
        "li_tile8",
        "hc_quantize",
        "hc_pre",
        "mmvq_stage",
        "mmvq_no_stage",
    ]
)
for name in sys.argv[1:]:
    path = Path(name)
    log = (path / "server.log").read_text()
    gate = r"mul_mat_vec_q<\(ggml_type\)\d+, 1, true, "
    w.writerow(
        [
            path.name,
            log.count("mmq_iter_order0"),
            log.count("mmq_iter_order1"),
            len(re.findall(gate + r"false, .*gate=1", log)),
            len(re.findall(gate + r"true, .*gate=1", log)),
            len(re.findall(gate + r"true, .*gate=1 .*split=1", log)),
            log.count("lightning_indexer_kernel_vec"),
            len(re.findall(r"lightning_indexer_kernel_tile.*ELi4EEv", log)),
            len(re.findall(r"lightning_indexer_kernel_tile.*ELi8EEv", log)),
            log.count("localai_hc_norm_quantize"),
            log.count("localai_hc_norm_pre"),
            len(re.findall(r"mul_mat_vec_q<.* stage=[1-9]", log)),
            len(re.findall(r"mul_mat_vec_q<.* stage=0", log)),
        ]
    )
