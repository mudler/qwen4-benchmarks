import unittest

from audit import ARMS, exact_output, gate, timing
from workload import CELLS


class TestAudit(unittest.TestCase):
    def test_exact(self):
        row = dict(outcome="ok", output_tokens=128, max_tokens=128)
        self.assertTrue(exact_output(row))
        self.assertFalse(exact_output(dict(row, output_tokens=127)))
        self.assertFalse(exact_output(dict(row, outcome="partial")))
        self.assertFalse(exact_output(dict(row, usage={"completion_tokens": 127})))

    def test_group(self):
        def record(arm, reason=""):
            return dict(arm=arm, draft="none", cell="short-P1", rep=0, reason=reason), {"tok_s": 1}

        self.assertEqual(len(CELLS), 35)
        self.assertTrue(all(r["label"] == "matched" for r in gate(map(record, ARMS))))
        incomplete = [record(arm) for arm in ARMS[:2]]
        self.assertTrue(all("tok_s" not in r for r in gate(incomplete)))
        incomplete.append(record(ARMS[2], "output cap"))
        self.assertTrue(all("tok_s" not in r for r in gate(incomplete)))

    def test_gaps(self):
        r = dict(ttft_s=.01, interval_tpot_s=.25, elapsed_s=.55, output_tokens=3,
                 deltas=[(0, "a"), (.125, "b"), (.5, "c")])
        stats = timing([r, r], 2)
        self.assertEqual(stats["tok_s"], 3)
        self.assertEqual(stats["gaps_over_100ms"], 4)
        self.assertEqual(stats["gaps_over_200ms"], 2)
        self.assertEqual(stats["gap_p99_ms"], 375)


class TestReplay(unittest.TestCase):
    def test_startup(self):
        from run import gate
        log = """offloaded 42/42 layers to GPU
n_batch = 2048
n_ubatch = 2048
paged serving: on, prefill budget=0 (-1 = adaptive, 0 = off)
initializing, n_slots = 16, n_ctx_slot = 100096, kv_unified = 'true'
"""
        spec = CELLS["short-P16"]
        self.assertEqual(gate(log, spec, "localai-on")["slots"], 16)
        with self.assertRaises(RuntimeError):
            gate(log, spec, "localai-off")
        for bad in ("n_batch", "n_ubatch", "offloaded", "kv_unified", "budget=0"):
            with self.assertRaises(RuntimeError):
                gate(log.replace(bad, ""), spec, "localai-on")

    def test_grouping(self):
        from run import groups
        batches = groups(CELLS)
        self.assertEqual(sorted(sum(batches, [])), sorted(CELLS))
        for batch in batches:
            self.assertEqual(len({(CELLS[k]["slots"], CELLS[k]["pool"]) for k in batch}), 1)
            if any(k.startswith("prefix") or "probe" in CELLS[k] for k in batch):
                self.assertEqual(len(batch), 1)
