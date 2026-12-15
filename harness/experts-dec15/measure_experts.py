"""Validate the December 15 direct-pack and Q5_K trials."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rtx5090-direct"))
from summary import summary
from measure import check, collect_pairs, concurrent_profile, load, test_backend, write
from collect import kernel, profile, trace


def down_kernel(name, grid):
    if "fixed_down<" in name or "localai_q5_down" in name:
        return "fixed"
    return kernel(name, grid)


def check_backend(root, mode, pilot):
    log = (root / f"test{mode}.log").read_text()
    for n in (2044, 2048):
        for case in ("active", "mixed", "masked", "zeros"):
            check(log.count(f"T={n} {case} rows={n * 8} OK") == 1, mode)
    counts, _ = trace(root / "runs" / f"test{mode}.trace", [], classify=down_kernel)[0]
    check(counts["direct"] == counts["zero"] == 8 * bool(mode or pilot), counts)
    check(counts["fixed"] == 8 * bool(mode), counts)
    check(counts["fixed"] + counts["down"] == counts["gate"] + counts["direct"] == 16, counts)
    return dict(mode=mode, passed=8, **{k: counts[k] for k in ("gate", "direct", "zero", "down", "fixed")})


def down_profile(path, rows, mode):
    events = trace(path / "kernel.trace.gz", [r["values"][0] for r in rows], classify=down_kernel)
    for r, (counts, durations) in zip(rows, events):
        n = r["pp"] // 2048 * 39
        check(counts["direct"] == counts["zero"] == counts["route"] == n, path)
        check(counts["fixed"] + counts["down"] == n and counts["fixed"] == n * bool(mode), path)
        keys = ("direct", "zero", "route", "down", "fixed")
        yield dict(mode=mode, prompt=r["pp"], rep=r["rep"],
                   **{k: counts[k] for k in keys},
                   **{k + "_ms": durations[k] / 1e6 for k in keys})


def export(root, out, suite):
    pro = suite == "pro6000"
    pilot = suite == "pilot"
    download = root / "download.log"
    if suite == "down" and not download.exists():
        # The second study reused the first model through a symlink.
        download = root.parent / "download.log"
    check("v2.gguf: OK" in download.read_text(), download)

    def validate(folder, path, mode, kind, slots, lengths, rounds, isolate):
        return load(folder, path, mode, kind, slots, lengths, rounds, isolate,
                    probe=3*mode if pilot else None, extra_sets=1 if pro else 2)

    letters = "abcde" if (root / "runs" / "1e-p1").exists() else "abcd"
    cases = [("timed", 1, letters, [4096, 16384], 3), ("timed", 4, "ab", [512], 3)]
    if not pilot:
        cases.insert(0, ("prof", 1, [""], [4096, 16384], 1))
        cases.append(("timed", 8, "ab", [512], 3))
    if pro:
        cases.append(("long", 1, "cd", [4096], 2))
    modes = range(4 if pilot else 2)
    tests = [test_backend(root, m) if pro else check_backend(root, m, pilot) for m in modes]
    collect_pairs(root, out, cases, tests, loader=validate, profiler=profile if pro else down_profile)
    if pro or pilot:
        grids, profiles, guards = [], [], []
        for mode in modes:
            for slots in ((4, 8) if pro else (1,)):
                path = root / "runs" / f"{mode}-prof-p{slots}"
                rows, guard, warm = load(root, path, mode, "prof", slots,
                                         [512] if pro else [4096, 16384], 3 if pro else 2,
                                         False, probe=mode if pilot else None, extra_sets=1)
                guards.append(guard)
                if pro:
                    profiles.extend(concurrent_profile(path, mode, slots, warm+rows, grids))
                else:
                    profiles.extend(down_profile(path, rows, mode))
        if pro:
            write(out / "concurrent-grids.csv", grids)
        prefix = "concurrent" if pro else "pilot"
        write(out / f"{prefix}-profile.csv", profiles)
        write(out / f"{prefix}-contention.csv", guards)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=["pro6000", "pilot", "down"])
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    export(args.source, args.out, args.suite)
    summary(args.out)
