"""Regression tests for the per-device tables and bookmarked report sections."""
import unittest
from pathlib import Path

from findings import APEX, PATCHED
from overview import LEGACY, Q8, NV, baseline, detail_anchor, overview, rtx_drafting, table
from report import fmt, name


class OverviewTest(unittest.TestCase):
    def setUp(self):
        self.key = ("rtx5090", Q8, "experts-ram", "completions")
        self.row = dict(engine="stock", prompt_tokens=512, concurrency=1,
                        valid_reps=3, reps=3, prefill_tps=100, decode_tps=30, ttft_ms=99)
        self.groups = {self.key: [self.row, dict(self.row, engine=PATCHED, decode_tps=999)]}

    def test_device_and_placement(self):
        for other in [("thor", Q8, "off", "completions"),
                      ("rtx5090", APEX, "experts-ram", "completions"),
                      ("rtx5090", Q8, "experts-ram7", "completions")]:
            self.groups[other] = [dict(self.row, decode_tps=777)]
        lines = table(baseline(self.groups, "rtx5090", Q8), name, fmt, "", set())
        self.assertIn("<b>30.00</b><br>100.00<br>99.00", lines[2])
        self.assertNotIn("777", "".join(lines))
        self.assertNotIn("999", "".join(lines))
        for index, engine in enumerate(("Stock llama.cpp", "LocalAI", "Ollama", "Strata", "PolyStrata", "Basalt")):
            self.assertIn(engine, lines[index + 2])

    def test_missing_excluded_and_repeated(self):
        self.groups[self.key].append(dict(self.row, concurrency=8, valid_reps=2, throughput_tps=None))
        rejected = {(*self.key, "stock", n, 1) for n in (512, 16384)}
        lines = table(baseline(self.groups, "rtx5090", Q8), name, fmt, "", rejected)
        self.assertTrue(lines[2].endswith("99.00 | — | excluded | — | excluded |"))

    def test_native_packs_only_in_first_table(self):
        self.groups["rtx5090", "NVFP4", "off", "native"] = [dict(self.row, engine="basalt")]
        first = list(baseline(self.groups, "rtx5090", APEX))
        second = list(baseline(self.groups, "rtx5090", Q8))
        self.assertTrue(first[-1][2])
        self.assertFalse(second[-1][2])

    def test_mixed_gguf_and_native_pack(self):
        self.groups["rtx5090", NV, "ple-ram", "completions"] = [dict(self.row, decode_tps=70)]
        self.groups["rtx5090", "NVFP4", "off", "native"] = [dict(self.row, engine="basalt", decode_tps=125)]
        self.groups["thor", NV, "off", "completions"] = [dict(self.row, decode_tps=40)]
        lines = table(baseline(self.groups, "rtx5090", NV), name, fmt, "", set())
        self.assertIn("NVFP4-GGUF", lines[2])
        self.assertIn("70.00", lines[2])
        self.assertIn("NVFP4 pack", lines[7])
        self.assertNotIn("40.00", "".join(lines))
        rendered = "\n".join(overview(self.groups, name, fmt, "reports/extended.md", paged=True))
        self.assertIn("(reports/paged.md)", rendered)
        self.assertIn("(reports/basalt.md)", rendered)
        detailed = "\n".join(overview(self.groups, name, fmt))
        self.assertIn("(basalt.md)", detailed)
        self.assertIn("### Thor NVFP4-GGUF", rendered)
        self.assertNotIn("memory-placement-with-nvfp4", rendered)

    def test_context_and_drafting(self):
        path = Path(__file__).resolve().parents[2] / "data/dflash2-drafting/runs.csv"
        rendered = "\n".join(overview(self.groups, name, fmt, draft_path=path))
        self.assertIn("Off | 32,768<br>shared", rendered)
        self.assertIn("16,384-token context", rendered)
        self.assertIn("| Code | 256 | 62.0 | 107.5 | 115.1 |", rendered)
        self.assertIn("(../data/dflash2-drafting/runs.csv)", rendered)

    def test_rtx_draft_pairs(self):
        off = dict(engine="stock", mode="off", prompt_tokens="512", context_tokens="32768",
                   decode_tps="200", valid_reps="9", reps="9", drafted="", accepted="")
        mtp = dict(off, mode="mtp", decode_tps="300", drafted="200", accepted="100", matches_off="6")
        self.assertIn("| Stock llama.cpp | 512 | 200.000 | 300.000 | 100 / 200 | 6 / 9 |", rtx_drafting([mtp, off], ""))
        self.assertIn("| Stock llama.cpp | 512 | — | excluded | — | — |",
                      rtx_drafting([dict(mtp, valid_reps="2")], ""))
        for bad in [off, dict(mtp, context_tokens="16384")]:
            with self.assertRaises(ValueError):
                rtx_drafting([off, bad], "")

    def test_legacy_link(self):
        rendered = "\n".join(overview(self.groups, name, fmt))
        self.assertIn(f'<a name="{LEGACY}"></a>\n\n### RTX 5090 Q8_0', rendered)
        self.assertNotEqual(detail_anchor(*self.key), LEGACY)
        self.assertIn(f"(#{detail_anchor(*self.key)})", rendered)
        self.assertNotIn("![", rendered)
