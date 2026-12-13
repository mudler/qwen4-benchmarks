"""Check the slot mapping when native protocol events arrive out of order."""
import io
import unittest
from contextlib import redirect_stdout
import json
from types import SimpleNamespace
from unittest.mock import patch

import native
from check import anomaly


class NativeTest(unittest.TestCase):
    def execute(self, rows, events):
        output = io.StringIO()
        proc = SimpleNamespace(stdin=io.StringIO())
        with patch.object(native, "event", side_effect=events), patch.object(native, "clock", return_value=0):
            with redirect_stdout(output):
                native.run(proc, rows, 1, {})
        return list(map(json.loads, output.getvalue().splitlines()))

    def test_output_sanity(self):
        self.assertIn("115 consecutive", anomaly([5, 6] + [15] * 115, ""))
        self.assertIn("characters", anomaly(list(range(128)), "0" * 115))
        self.assertIn("pattern", anomaly([1, 2, 3] * 16, ""))
        self.assertIsNone(anomaly(list(range(128)), "normal response"))

    def test_interleaved_admissions(self):
        events = [
            (0.25, ["T", "10"]),
            (0.26, "DONE 1 4 200 0 length 0 0 0".split()),
            (0.27, ["BADM", "1", "1"]),
            (0.28, ["BT", "1", "11"]),
            (0.50, ["T", "20"]),
            (0.51, "DONE 1 4 100 0 length 0 0 0".split()),
            (0.52, ["BADM", "0", "1"]),
            (0.75, ["BT", "0", "21"]),
            (0.80, ["BDONE", "1", "2"]),
            (0.85, ["BDONE", "0", "2"]),
        ]
        rows = self.execute([[1] * 4, [2] * 4], events)
        self.assertEqual([r["ttft_ms"] for r in rows], [500, 250])
        self.assertEqual([r["prefill_tps"] for r in rows], [40, 20])
        self.assertAlmostEqual(rows[1]["tpot_ms"], 30)
        self.assertEqual(rows[0]["wall_s"], 0.85)
        self.assertTrue(all(r["status"] == "short" for r in rows))

    def test_cached_prompt(self):
        events = [(i / 100, ["T", "1"]) for i in range(1, 129)]
        events.append((1.3, "DONE 128 8 20 1000 length 0 0 4 0 0 0 0 0.0 4 0".split()))
        row, = self.execute([[1] * 8], events)
        self.assertEqual(row["status"], "mismatch")
        self.assertEqual(row["prefill_tps"], 200)
        self.assertEqual(row["output_tokens"], 128)


if __name__ == "__main__":
    unittest.main()
