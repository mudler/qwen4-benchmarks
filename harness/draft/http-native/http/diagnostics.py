"""Count server events from failed or superseded HTTP start directories."""
import csv
import json
from pathlib import Path
import re
import sys


def events(folder):
    config = json.loads((folder / "config.json").read_text())
    guard = json.loads((folder.parents[1] / (folder.name + "-guard.json")).read_text())
    log = (folder / "server.log").read_text(errors="replace")
    if config["engine"] == "localai":
        yaml = (folder / "frontend/models/qwen4.yaml").read_text()
        layers, = re.findall(r"n_cpu_moe:(\d+)", yaml)
    else:
        cmd = config["command"]
        layers = cmd[cmd.index("-ncmoe") + 1]
    return dict(start=folder.name, device=config["device"], cpu_moe_requested=layers,
                exit_status=guard["exit_status"],
                prompt_records=log.count("prompt eval time ="),
                acceptance_records=log.count("draft acceptance ="),
                cuda_oom=log.count("CUDA error: out of memory"),
                cuda_malloc_oom=log.count("cudaMalloc failed: out of memory"),
                context_init_failure=log.count("failed to initialize the context:"),
                other_cpu_peak=guard["peak_other_cpu_cores"],
                other_gpu_processes=guard["peak_other_gpu_processes"])


if __name__ == "__main__":
    rows = [events(Path(arg)) for arg in sys.argv[1:]]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
