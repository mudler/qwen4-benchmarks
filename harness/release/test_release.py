"""Small synthetic cases for the API timing parser and pair selection."""

import hashlib
import unittest

from collect import measure
from summary import summarize


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.log = (
            b"slot print_timing: id 0 | task 9 | prompt eval time = 20.00 ms / 512 tokens\n"
            b"slot print_timing: id 0 | task 9 | eval time = 500.00 ms / 128 tokens\n"
        )
        self.request = {
            "rep": 1,
            "start": 0,
            "stop": len(self.log),
            "pp": 512,
            "before": {"read_bytes": 2048},
            "after": {"read_bytes": 4096},
            "values": [
                {
                    "pieces": ["a", "b"],
                    "sha": hashlib.sha256(b"ab").hexdigest(),
                    "start": 1.0,
                    "first": 1.25,
                    "last": 1.75,
                    "end": 2.0,
                }
            ],
        }

    def test_metrics_and_missing_draft_counters(self):
        v = measure(self.request, self.log, 1)
        self.assertEqual(v["ttft_ms"], 250)
        self.assertEqual(v["decode_tps"], 254)
        self.assertEqual(v["aggregate_tps"], 128)
        self.assertEqual(v["prefill_tps"], 25600)
        self.assertIsNone(v["accepted"])
        self.assertEqual(v["read_bytes"], 2048)

    def test_missing_and_short_results(self):
        for log in (b"", self.log.replace(b"128", b"127"), self.log.replace(b"512", b"511")):
            with self.assertRaises(ValueError):
                measure(self.request, log, 1)
        with self.assertRaises(ValueError):
            measure(self.request, self.log, 4)

    def test_checkpoint_counts_must_agree(self):
        log = (
            b"task.n_tokens = 16384 restored context checkpoint cached n_tokens = 2048\n"
            + self.log.replace(b"512", b"14336")
        )
        r = dict(self.request, pp=16384, stop=len(log))
        with self.assertRaises(ValueError):
            measure(r, log, 1)
        r["values"][0]["usage"] = {"prompt_tokens_details": {"cached_tokens": 2048}}
        values = measure(r, log, 1)
        self.assertEqual(values["evaluated_input_tokens"], 14336)
        self.assertEqual(values["cached_input_tokens"], 2048)

    def test_pairs_and_retries(self):
        v = measure(self.request, self.log, 1)
        bursts = [dict(v, rep=i, ttft_ms=1000 if i == 0 else 250) for i in range(4)]
        launches = [
            {
                "device": "test",
                "model": "apex",
                "slots": 1,
                "prompt": 512,
                "pair": pair,
                "arm": arm,
                "attempt": 1,
                "errors": [],
                "values": bursts,
            }
            for pair in ("a", "b")
            for arm in ("release", "master")
        ]
        launches[-1]["errors"] = ["interference"]
        for row in summarize({"launches": launches})["rows"]:
            self.assertEqual((row["status"], row["warm_n"]), ("partial", 3))
        launches.append(dict(launches[-1], errors=[], attempt=2))
        for row in summarize({"launches": launches})["rows"]:
            self.assertEqual((row["status"], row["warm_n"]), ("ok", 6))
            self.assertEqual((row["ttft_ms"], row["cold_ttft_ms"]), (250, 1000))
        bursts[1]["output_tokens"] = 127
        with self.assertRaises(ValueError):
            summarize({"launches": launches})
        bursts[1]["output_tokens"] = 128
        launches.append(launches[-1])
        with self.assertRaises(ValueError):
            summarize({"launches": launches})
