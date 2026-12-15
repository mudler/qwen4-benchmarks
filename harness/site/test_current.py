"""Ensure the current report cannot silently reuse the earlier API results."""
from copy import deepcopy
import json
import unittest

from build import ROOT, current, explorer, measurements, readme


class CurrentTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / 'data/release/summary.json').read_text())
        cls.launches = json.loads((ROOT / 'data/release/measurements.json').read_text())['launches']
        cls.history = measurements()

    def test_incomplete_pairs_never_fall_back(self):
        for status in ('partial', 'failed'):
            data = deepcopy(self.data)
            for row in data['rows']:
                row['status'] = status
            result = current.comparison_rows(data, self.history, self.launches)
            for key, row in result.items():
                if '/localai/' in key:
                    self.assertTrue(key.endswith('/auto'))
                    self.assertFalse(row['valid'])
                    self.assertNotIn('decode_tps', row)
            self.assertIn('Pending', current.headline(data, current.devices(result)))

    def test_reject_mixed_builds(self):
        for field in ('localai_sha', 'llama_cpp_pin', 'date', 'drafting', 'interface'):
            data = deepcopy(self.data)
            data['rows'][0][field] = 'unexpected'
            with self.assertRaises(ValueError):
                current.pairs(data)

    def test_current_readme_and_no_script_table(self):
        rows = current.comparison_rows(self.data, self.history, self.launches)
        order = current.devices(rows)
        lead = current.headline(self.data, order)
        takeaway = current.takeaway(self.data, order)
        for text in (readme(rows, lead, order, takeaway), explorer(rows, lead, order, takeaway)):
            self.assertIn(self.data['master_sha'], text)
            self.assertIn(self.data['master_pin'], text)
            self.assertNotIn('d946572e', text)
            self.assertNotIn('077f2948', text)
            self.assertNotIn('f68b93e7', text)
            self.assertIn('LocalAI', text)
        self.assertIn('current.js', explorer(rows, lead, order, takeaway))

    def test_controls_and_cached_prompts(self):
        rows = current.comparison_rows(self.data, self.history, self.launches)
        for key, item in rows.items():
            if '/localai/' not in key:
                self.assertEqual(item, self.history[key.replace('current/', 'paired/')])
            elif item.get('cached'):
                self.assertFalse(item['valid'])
                self.assertNotIn('prefill_tps', item)
            elif item['valid']:
                for metric in ('decode_tps', 'throughput_tps', 'prefill_tps', 'ttft_ms'):
                    if metric in item:
                        median, low, high = item[metric]
                        self.assertTrue(low <= median <= high)

    def test_long_prompt_controls_did_all_the_work(self):
        for path in (ROOT / 'data/draft/http-native').glob('*/*.jsonl'):
            for line in path.read_text().splitlines():
                row = json.loads(line)
                if row['engine'] == 'localai' or not row['rep'] or row['prompt_tokens'] < 4096:
                    continue
                self.assertEqual(row['cached_tokens'], 0, path)
                self.assertEqual(row['input_tokens'], row['prompt_tokens'], path)

    def test_release_baseline_is_never_an_engine_control(self):
        data = deepcopy(self.data)
        for row in data['rows']:
            if row['arm'] == 'release':
                row['decode_tps'] = 1e9
        actual = current.comparison_rows(data, self.history, self.launches)
        for key, row in actual.items():
            if '/localai/' in key and row['valid']:
                self.assertNotEqual(row['decode_tps'][0], 1e9)

    def test_checkpoint_bursts_never_enter_the_fresh_series(self):
        def launch(sequence, cached):
            return dict(arm='master', errors=[], device='Thor', model='apex', prompt=16384,
                        slots=1, sequence=sequence,
                        values=[dict(rep=1, cached_input_tokens=cached, source=sequence)])
        rows = [launch('after_4096', 2048), launch('after_4096', 0), launch('standalone', 0)]
        fresh = current.warm_bursts(rows)['Thor', 'apex', 16384, 1]
        self.assertEqual([v['source'] for v in fresh], ['standalone'])

    def test_dates_may_differ_at_the_same_revision(self):
        data = deepcopy(self.data)
        row = next(r for r in data['rows'] if r['arm'] == 'master')
        row['date'] = '2027-01-03'
        current.pairs(data)
        self.assertIn('03 January 2027', current.revision(data))

    def test_a_cached_baseline_suppresses_the_comparison(self):
        data = deepcopy(self.data)
        match = [r for r in data['rows'] if r['prompt'] == 512 and r['slots'] == 1 and r['model'] == 'apex']
        data['rows'] = match
        for row in match:
            cached = 64 if row['arm'] == 'release' else 0
            row.update(status='ok', launches=2, warm_n=6, verified_lengths=True,
                       cached_input_tokens=cached, evaluated_input_tokens=512 - cached)
        result = current.comparison_rows(data, {}, [])
        self.assertFalse(any(row['valid'] for row in result.values()))
        self.assertIn('Pending', current.headline(data, current.devices(result)))
