import unittest

from ingest import extract
from summary import summarize


class TestSummary(unittest.TestCase):
    def setUp(self):
        self.rows = [
            dict(device="device", engine="stock", mode="off", interface="completions",
                 weights="GGUF", prompt_tokens=512, concurrency=2, rep=r, request=i,
                 status="ok", input_tokens=512, output_tokens=128, ttft_ms=100,
                 tpot_ms=20, decode_tps=50, prefill_tps=5000, wall_s=r+2)
            for r in range(4) for i in range(2)
        ]

    def summary(self):
        return list(summarize(self.rows))[0]

    def test_burst_wall(self):
        result = self.summary()
        self.assertEqual(result["throughput_tps"], 64)
        self.assertEqual(result["throughput_tps_min"], 51.2)
        self.assertEqual(result["valid_reps"], 3)
        self.assertEqual(result["completed"], 6)

    def test_partial_or_missing_bursts(self):
        self.rows.pop()
        self.assertIsNone(self.summary()["throughput_tps"])
        self.rows.pop()
        self.assertIsNone(self.summary()["throughput_tps"])

    def test_unequal_work(self):
        for update in (dict(status="failed"), dict(output_tokens=127), dict(input_tokens=511),
                       dict(cached_tokens=1), dict(status="short")):
            with self.subTest(update):
                self.setUp()
                self.rows[-1].update(update)
                self.assertIsNone(self.summary()["decode_tps"])

    def test_degenerate_completion(self):
        from quality import anomaly
        self.assertIn("115", anomaly("result " + "0"*115, []))
        self.assertIn("fragment", anomaly("repeat this!"*9, []))
        self.assertIn("pieces", anomaly(None, [55]*17))
        self.assertIsNone(anomaly("heading\n" + "="*31, []))
        self.assertIsNone(anomaly("valid text", [1, 2, 1]))
        self.assertIsNone(anomaly("    "*14 + "indented", []))
        self.rows[-1]["status"] = "degenerate"
        self.assertEqual(self.summary()["completed"], 6)
        self.assertIsNone(self.summary()["decode_tps"])

    def test_exclusion_table(self):
        from findings import exclusions
        self.assertFalse(exclusions(self.rows, str))
        for row in (self.rows[0], self.rows[2], self.rows[-1]):
            row.update(status="degenerate", anomaly="loop in response")
        table = "\n".join(exclusions(self.rows, str))
        self.assertEqual(table.count("loop in response"), 2)

    def test_basalt_repeat_is_rtx_only(self):
        from findings import exclusions
        cases = [dict(self.rows[-1], engine="basalt", device=device,
                      status="degenerate", anomaly="115 consecutive occurrences of token 15")
                 for device in ("rtx5090", "gb10")]
        table = "\n".join(exclusions(cases, str))
        self.assertEqual(table.count("115 consecutive zero digits"), 2)
        self.assertEqual(table.count("rtx5090-basalt-repeat.jsonl"), 1)

    def test_output_hash_matching(self):
        from findings import parity
        rows = [dict(r, concurrency=1, output_sha256=str(r["rep"])) for r in self.rows if r["request"] == 0]
        self.assertFalse(parity(rows, str))
        rows += [dict(r, engine="localai") for r in rows]
        rows[-1]["output_sha256"] = "different"
        self.assertIn("2/3", "\n".join(parity(rows, str)))
        rows[-1]["mode"] = "stream"
        self.assertFalse(parity(rows, str))

    def test_duplicate(self):
        self.rows.append(self.rows[-1])
        with self.assertRaises(ValueError):
            self.summary()

    def test_missing_prefill(self):
        self.rows[-1]["prefill_tps"] = None
        self.assertIsNone(self.summary()["prefill_tps"])
        self.assertEqual(self.summary()["decode_tps"], 50)

    def test_engine_prefill(self):
        record = dict(done=True, outcome="ok", output_tokens=128, ttft_s=2,
                      deltas=[[2, "first"], [3, "last"]])
        data = extract(dict(engine="localai", server_prefill=[
            dict(tokens=1, ms=50), dict(tokens=512, ms=500)]), record, 512, 1)
        self.assertEqual(data["prefill_tps"], 1024)
        self.assertEqual(data["decode_tps"], 127)
        record["native"] = dict(prompt_eval_count=512, prompt_eval_duration=250000000,
                                prompt_eval_cached_count=3)
        data = extract(dict(engine="ollama"), record, 512, 1)
        self.assertIsNone(data["prefill_tps"])
        self.assertEqual(data["status"], "mismatch")


class TestReplay(unittest.TestCase):
    def test_storage_counter(self):
        from counters import delta
        before = {1: (1, 0), 2: (2, 15)}
        self.assertEqual(delta(before, {1: (1, 3)}), {})
        self.assertEqual(delta(before, {1: (9, 3), 2: (14, 8)}),
                         dict(processes=2, read_bytes=20, swap_end_kib=11))

    def test_request_modes(self):
        import json
        from replay import body
        for engine in ("localai", "stock", "ollama"):
            params = json.loads(body(engine, "test", {"prompt": "hello"}))
            warm = json.loads(body(engine, "test", {"prompt": "hello", "max_tokens": 8}))
            self.assertEqual((warm["options"]["num_predict"] if engine == "ollama"
                              else warm["max_tokens"]), 8)
            self.assertTrue(params["stream"])
            self.assertEqual(params["prompt"], "hello")
            if engine == "ollama":
                self.assertTrue(params["raw"])
                self.assertFalse(params["truncate"])
                self.assertEqual(params["options"]["num_predict"], 128)
            else:
                self.assertFalse(params["cache_prompt"])
                self.assertFalse(params["ignore_eos"])
                self.assertEqual(params["max_tokens"], 128)

    def test_merged_token_boundaries(self):
        record = dict(done=True, outcome="ok", finish="length", output_tokens=127,
                      native=dict(eval_count=128, prompt_eval_count=512),
                      deltas=[[i, str(i)] for i in range(128)])
        result = extract(dict(engine="ollama"), record, 512, 1)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["retokenized_tokens"], 127)
        self.assertEqual(result["output_tokens"], 128)
        record["deltas"].pop()
        self.assertEqual(extract(dict(engine="ollama"), record, 512, 1)["status"], "short")

    def test_native_batch(self):
        data = extract(dict(engine="strata"),
                       dict(outcome="ok", done=True, expected_input_tokens=512,
                            output_tokens=128, deltas=[[0, "a"], [2, "b"]]), 512, 8)
        self.assertEqual(data["input_source"], "sent-ids")
        self.assertEqual(data["status"], "ok")
        self.assertIsNone(data["prefill_tps"])

    def test_admission_timing(self):
        from ingest import admission_times
        from pathlib import Path
        from unittest.mock import patch
        records = [dict(sent=3, terminal=6), dict(sent=3, terminal=7)]
        events = """1 DONE 128 512 900 621.6 0 0 0 0
2 BADM 1 1
4 DONE 128 512 81 672.4 0 0 0 0
4.1 BADM 1 1
5 DONE 128 512 92 642.3 0 0 0 5
5.1 BADM 0 1
5.5 BDONE 0 127
5.6 BDONE 1 128
"""
        with patch.object(Path, 'is_file', return_value=True), patch.object(
            Path, 'read_text', return_value=events
        ):
            admissions = admission_times(Path("synthetic/cell"), records)
        self.assertEqual(admissions[1]["prefill_ms"], 81)
        self.assertEqual(admissions[1]["n_out"], 128)
        self.assertEqual(admissions[0]["n_out"], 127)
        self.assertEqual(admissions[0]["prompt_eval_cached_count"], 5)

    def test_native_token_hash(self):
        import hashlib
        from unittest.mock import Mock
        tokenizer = Mock()
        tokenizer.decode.return_value = "hello"
        record = dict(done=True, outcome="ok", output_tokens=128, deltas=[[0,"<17>"], [1,"<34>"]],
                      native=dict(n_prompt=512, n_out=128, prefill_ms=100, offered=1))
        data = extract(dict(engine="strata"), record, 512, 1, tokenizer)
        tokenizer.decode.assert_called_once_with([17, 34], skip_special_tokens=False)
        self.assertEqual(data["output_sha256"], hashlib.sha256(b"hello").hexdigest())
        self.assertEqual(data["status"], "mismatch")

    def test_memory_placement_groups(self):
        from findings import highlights, slug
        from report import fmt, name
        row = dict(engine="stock", mode="experts-ram", interface="completions", device="rtx5090",
                   prompt_tokens=512, concurrency=1, prefill_tps=100, decode_tps=10, ttft_ms=500)
        rows = [dict(row, weights=w) for w in ("APEX-I-Balanced-v2", "Q8_0")]
        rows.append(dict(row, weights="other", interface="native"))
        sections = [v for v in highlights(rows, name, fmt) if v.startswith("##")]
        self.assertIn("Nine expert layers", " ".join(highlights(rows, name, fmt)))
        self.assertEqual(len(sections), 2)
        self.assertTrue(sections[-1].endswith("Q8_0"))
        self.assertEqual(slug("rtx5090", "Q8_0", "ple-ram", "completions"),
                         "rtx5090-q8-0-ple-ram-completions")

    def test_plot(self):
        from xml.etree import ElementTree
        from report import chart
        data = dict(engine="stock", prompt_tokens=512)
        for key in ("prefill_tps", "decode_tps"):
            for suffix in ("", "_min", "_max"):
                data[key + suffix] = None
        image = ElementTree.fromstring(chart("a & b", [data]))
        self.assertTrue(image.tag.endswith("svg"))

    def test_prefill_completion_order(self):
        rows = [dict(device="device", engine="localai", weights="test", mode="off",
                     interface="completions", prompt_tokens=512, concurrency=2, rep=r,
                     request=i, status="ok", input_tokens=512, output_tokens=128)
                for r in (1, 2, 3) for i in (0, 1)]
        for row in rows:
            if row["request"] == 0:
                row["burst_prompt_ms"] = [512, 1024]
        self.assertEqual(list(summarize(rows))[0]["prefill_tps"], 750)
