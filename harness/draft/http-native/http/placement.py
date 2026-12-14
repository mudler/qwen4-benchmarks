"""Export model buffers and guest CPU steal during guarded HTTP starts."""
import csv
import json
from pathlib import Path
import re
import sys


def placement(folder):
    config = json.loads((folder / "config.json").read_text())
    path = folder.parents[1] / (folder.name + "-cpu.log")
    samples = [list(map(int, line.split()[1:9])) for line in path.read_text().splitlines()
               if line.startswith("cpu ")]
    assert len(samples) >= 2
    delta = [b - a for a, b in zip(samples[0], samples[-1])]
    assert len(delta) == 8 and sum(delta) > 0 and delta[-1] >= 0
    log = (folder / "server.log").read_text(errors="replace")
    matches = re.findall(r"CUDA0 model buffer size =\s*([0-9.]+) MiB", log)
    offload = re.findall(r"offloaded (\d+/\d+) layers to GPU", log)
    if config["engine"] != "localai":
        assert len(matches) == len(offload) == 1, (folder, matches, offload)
    assert len(matches) <= 1 and len(offload) <= 1
    buffers = re.findall(r"CPU_Mapped model buffer size =\s*([0-9.]+) MiB", log)
    assert f'n_slots = {config["slots"]}, n_ctx_slot = 32768' in log
    cpu_moe = ""
    if config["device"] == "rtx5090" and config["weights"] == "q8":
        if config["engine"] == "stock":
            cmd = config["command"]
            cpu_moe = int(cmd[cmd.index("-ncmoe") + 1])
        elif config["engine"] == "localai":
            yaml = (folder / "frontend/models/qwen4.yaml").read_text()
            layers, = re.findall(r"n_cpu_moe:(\d+)", yaml)
            cpu_moe = int(layers)
    return dict(start=folder.name, device=config["device"], cpu_moe_requested=cpu_moe,
                layers_gpu=offload[0] if offload else "",
                cuda_model_mib=matches[0] if matches else "",
                cpu_mapped_buffers=len(buffers) if matches else "",
                cpu_mapped_mib=round(sum(map(float, buffers)), 2) if matches else "",
                cpu_steal_ticks=delta[-1], cpu_ticks=sum(delta),
                cpu_steal_percent=round(100 * delta[-1] / sum(delta), 4))


if __name__ == "__main__":
    rows = [placement(Path(arg)) for arg in sys.argv[1:]]
    writer = csv.DictWriter(sys.stdout, fieldnames=rows[0], lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
