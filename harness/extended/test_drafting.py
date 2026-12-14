"""Regression tests for the hardware tables and burst-level counters."""
import unittest
from drafting import cells, compact, details


def sample(mode="mtp", p=4):
    base = dict(device="gb10", engine="localai", weights="APEX-I-Balanced-v2", mode=mode,
                interface="completions", prompt_tokens=512, concurrency=p, trial=1,
                context_tokens=32768, output_sha256="a"*64, status="ok", input_tokens=512,
                output_tokens=128, cached_tokens=0, decode_tps=100, prefill_tps=5000,
                ttft_ms=80, tpot_ms=10, accepted=None, drafted=None)
    rows = []
    for rep in range(4):
        for index in range(p):
            row = dict(base, rep=rep, request=index, wall_s=1 if rep else 10)
            if index == 0:
                row.update(burst_accepted=p if mode == "mtp" else 0,
                           burst_drafted=2*p if mode == "mtp" else 0, burst_counters=p if mode == "mtp" else 0)
            rows.append(row)
    return rows


class DraftTest(unittest.TestCase):
    def test_paired(self):
        observations = sample() + sample("off")
        observations[7]["output_sha256"] = "b" * 64
        rows = list(cells(observations))
        self.assertIn("512.00 | 512.00", "\n".join(compact(rows, "gb10", "drafting.md")))
        self.assertIn("12 / 24 | 11/12", "\n".join(details(rows, "gb10")))
        self.assertFalse(compact(rows, "rtx5090", ""))
        thor = "\n".join(compact([dict(row, device="thor") for row in rows], "thor", ""))
        self.assertIn("Basalt · NVFP4<br>unsupported on Thor", thor)
        self.assertIn("Ollama · APEX<br>no verified run", thor)
        self.assertIn("Strata · Balanced", thor)

    def test_reject(self):
        for patch in (dict(trial=2), dict(context_tokens=8192), dict(burst_counters=1),
                      dict(burst_accepted=30), dict(burst_drafted=0)):
            observations = sample()
            observations[4].update(patch)
            with self.assertRaises(ValueError):
                list(cells(observations))
        with self.assertRaises(ValueError):
            list(cells(sample() + sample()))

    def test_single_trial_id(self):
        rows = [dict(r, trial=2) for r in sample()]
        self.assertEqual(len(list(cells(rows))), 1)
        with self.assertRaises(ValueError):
            list(cells(rows + sample("off")))

    def test_cpu_placement(self):
        rows = [dict(r, device="rtx5090", weights="Q8_0", cpu_moe_requested=11)
                for r in sample() + sample("off")]
        self.assertIn("11 at 4 streams", "\n".join(compact(list(cells(rows)), "rtx5090", "")))
        rows[-1]["cpu_moe_requested"] = 9
        with self.assertRaises(ValueError):
            list(cells(rows))

    def test_draft_limit(self):
        rows = sample()
        rows[0].update(burst_drafted=1024, burst_accepted=512)
        list(cells(rows))
        rows[0].update(burst_accepted=513)
        with self.assertRaises(ValueError):
            list(cells(rows))

    def test_failed_burst(self):
        rows = sample()
        rows[7]["status"] = "degenerate"
        result, = cells(rows)
        self.assertIsNone(result["throughput_tps"])
        self.assertIn("excluded", "\n".join(compact([result], "gb10", "")))
        self.assertIn("1 degenerate", "\n".join(details([result], "gb10")))
