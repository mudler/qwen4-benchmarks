"""Generate the tables in the paged-serving report from audited CSVs."""
import csv
from pathlib import Path
import re
from statistics import median

from audit import ARMS, CAPACITY

ROOT = Path(__file__).resolve().parents[2]


def tables(path, draft):
    with path.open() as f:
        rows = [r for r in csv.DictReader(f) if r["draft"] == draft]
    by_cell = {}
    for r in rows:
        if r["arm"] in ARMS:
            by_cell.setdefault(r["cell"], {})[r["arm"]] = r
    def display(name):
        if path.stem == "rtx5090" and name == "4k-fit-P32":
            return name + " †‡"
        return name + " †" if path.stem == "rtx5090" and int(by_cell[name]["stock"]["slots"]) >= 16 else name

    matched = [name for name, arms in by_cell.items()
               if all(arms[a]["label"] == "matched" for a in ARMS)]
    yield f'{len(matched)} of {len(by_cell)} cases passed all checks across the three configurations.\n'
    yield '| Case | Engine | Prefill tok/s | Output tok/s | TTFT ms | TPOT ms | Latency ms | Gap p99 ms |'
    yield '|---|---|---:|---:|---:|---:|---:|---:|'
    labels = ["Stock", "LocalAI on", "LocalAI off"]
    for name in sorted(matched):
        for i, arm in enumerate(ARMS):
            r = by_cell[name][arm]
            values = [f'{float(r[k]):,.2f}' for k in ("tok_s", "ttft_ms", "tpot_ms", "latency_ms")]
            values.insert(0, f'{float(r["prefill_tok_s"]):,.1f}' if r["prefill_tok_s"] else "—")
            values.append(f'{float(r["gap_p99_ms"]):,.2f}' if int(r["gaps"]) >= 1000 else "—")
            yield f'| {display(name) if not i else ""} | {labels[i]} | ' + " | ".join(values) + " |"
    yield '\n**Coverage** shows how many requests reached the exact cap in each case.\n'
    yield '| Case | Stock | LocalAI on | LocalAI off | Checks across all three |'
    yield '|---|---:|---:|---:|---|'
    for name in sorted(by_cell):
        values = [by_cell[name][a] for a in ARMS]
        reasons = {s for r in values for s in r["reason"].split(" / ")}
        reasons.discard("other arm excluded")
        reasons.discard("")
        reason = ", ".join(sorted(reasons)) or "matched"
        if name in CAPACITY:
            reason = "capacity only" + (", repetition" if "repetition" in reasons else "")
        yield f'| {display(name)} | ' + " | ".join(f'{r["at_cap"]}/{r["expected"]}' for r in values) + f" | {reason} |"


def repeat_table(directory):
    def load(stem):
        with (directory / (stem + ".csv")).open() as f:
            return list(csv.DictReader(f))

    extra = load("rtx5090-repeats")
    rows = load("rtx5090") + extra
    cells = sorted({r["cell"] for r in extra})
    accepted, rejected = [], []
    for cell in cells:
        group = [r for r in rows if r["cell"] == cell]
        if len(group) != 9 or {(r["arm"], r["rep"]) for r in group} != {
                (a, str(i)) for a in ARMS for i in range(3)}:
            raise ValueError(f"Incomplete series in {cell}")
        if all(r["label"] == "matched" for r in group):
            accepted.append(cell)
        else:
            rejected.append(cell)
    yield f'{len(accepted)} of {len(cells)} repeated cases passed all checks on every run.'
    if rejected:
        yield 'The following cases failed at least one check and have no three-run speed estimate.'
        yield ', '.join(f"`{name}`" for name in rejected) + '.'
    yield ''
    yield '| Case | Engine | Prefill tok/s | Output tok/s | Output range | TTFT ms | TPOT ms | Latency ms |'
    yield '|---|---|---:|---:|---:|---:|---:|---:|'
    for name in accepted:
        for i, arm in enumerate(ARMS):
            trio = [r for r in rows if r["arm"] == arm and r["cell"] == name]
            values = []
            for key in ("prefill_tok_s", "tok_s", "ttft_ms", "tpot_ms", "latency_ms"):
                data = [float(r[key]) for r in trio if r[key]]
                values.append(f"{median(data):,.2f}" if len(data) == 3 else "—")
                if key == "tok_s":
                    values.append(f"{min(data):,.2f}–{max(data):,.2f}")
            label = ("Stock", "LocalAI on", "LocalAI off")[i]
            yield f'| {name if not i else ""} | {label} | ' + " | ".join(values) + " |"


def main():
    report = ROOT / "reports/paged.md"
    content = report.read_text()
    for path in (ROOT / "data/paged").glob("*.csv"):
        for draft in ["none", "MTP"]:
            marker = f"<!-- {path.stem}-{draft} -->"
            if marker in content:
                block = "\n".join(tables(path, draft))
                content = re.sub(f"{marker}.*?<!-- end -->", f"{marker}\n{block}\n<!-- end -->",
                                 content, flags=re.DOTALL)
    if "<!-- repeats -->" in content:
        block = "\n".join(repeat_table(ROOT / "data/paged"))
        content = re.sub("<!-- repeats -->.*?<!-- end -->", f"<!-- repeats -->\n{block}\n<!-- end -->",
                         content, flags=re.DOTALL)
    report.write_text(content)


if __name__ == "__main__":
    main()
