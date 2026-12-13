"""Generate the tables in the paged-serving report from audited CSVs."""
import csv
from pathlib import Path
import re

from audit import ARMS, CAPACITY

ROOT = Path(__file__).resolve().parents[2]


def tables(path, draft):
    with path.open() as f:
        rows = [r for r in csv.DictReader(f) if r["draft"] == draft]
    by_cell = {}
    for r in rows:
        if r["arm"] in ARMS:
            by_cell.setdefault(r["cell"], {})[r["arm"]] = r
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
            yield f'| {name if not i else ""} | {labels[i]} | ' + " | ".join(values) + " |"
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
        yield f'| {name} | ' + " | ".join(f'{r["at_cap"]}/{r["expected"]}' for r in values) + f" | {reason} |"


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
    report.write_text(content)


if __name__ == "__main__":
    main()
