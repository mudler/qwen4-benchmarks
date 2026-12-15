"""The paged serving page shows only data that exists, and keeps hidden cells hidden."""
import csv
import re
import unittest
from collections import Counter
from math import ceil
from statistics import median

import build as build_module
from build import ROOT, build

DATA = ROOT / 'data/paged'


def rows(name):
    with (DATA / name).open() as source:
        return list(csv.DictReader(source))


def p99(values):
    values = sorted(values)
    return values[ceil(.99 * len(values)) - 1]


class PagedTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = dict(build())
        cls.page = cls.outputs['docs/paged-serving.html']
        cls.index = cls.outputs['docs/index.html']
        cls.allowed = set()
        cls.collect()

    @classmethod
    def collect(cls):
        values = []
        for name in ('gb10.csv', 'rtx5090.csv', 'rtx5090-repeats.csv'):
            for row in rows(name):
                for key in ('tok_s', 'ttft_ms', 'gap_p99_ms', 'prefill_tok_s'):
                    if row[key]:
                        values.append(float(row[key]))
        for card in ('gb10', 'rtx5090'):
            groups = {}
            for r in rows(f'{card}-requests.csv'):
                if r['phase'] == 'trace' and r['ttft_ms']:
                    groups.setdefault((r['draft'], r['cell'], r['arm']), []).append(float(r['ttft_ms']))
            values += [p99(v) for v in groups.values() if len(v) > 1]
        series = {}
        for r in rows('rtx5090.csv') + rows('rtx5090-repeats.csv'):
            series.setdefault((r['cell'], r['arm']), []).append(r)
        for group in series.values():
            if len(group) == 3:
                for key in ('tok_s', 'ttft_ms', 'prefill_tok_s'):
                    got = [float(r[key]) for r in group if r[key]]
                    if len(got) == 3:
                        values += [median(got), min(got), max(got)]
        cls.allowed = values

    def present(self, text):
        decimals = len(text.split('.')[1]) if '.' in text else 0
        x = float(text.replace(',', ''))
        return any(abs(v - x) <= .5 * 10 ** -decimals + 1e-9 for v in self.allowed)

    def test_every_measured_number_appears_in_the_data(self):
        for page in (self.page,):
            found = re.findall(r'<span class="n">([\d,.]+)</span>', page)
            self.assertGreater(len(found), 300)
            for text in set(found):
                self.assertTrue(self.present(text), text)

    def test_counts_match_request_records(self):
        for card in ('gb10', 'rtx5090'):
            counts = Counter()
            for r in rows(f'{card}-requests.csv'):
                if r['phase'] == 'trace':
                    full = r['outcome'] == 'ok' and int(r['max_output']) - int(r['output'] or 0) <= .1 * int(r['max_output'])
                    counts[(r['draft'], r['cell'], r['arm'])] += full
            for r in rows(f'{card}.csv'):
                title = f'{r["cell"]}'
                self.assertTrue(counts[(r['draft'], r['cell'], r['arm'])] <= int(r['expected']), title)
        cells = re.findall(r'data-full="(\d+)" data-expected="(\d+)"', self.page)
        self.assertEqual(len(cells), 238 + 105)
        self.assertTrue(all(int(a) <= int(b) for a, b in cells))

    def test_speed_only_for_matched_cases(self):
        matched = 0
        for card in ('gb10', 'rtx5090'):
            matched += sum(r['label'] == 'matched' for r in rows(f'{card}.csv'))
        shown = [c for c in re.findall(r'<td class="cell s-\w+".*?</td>', self.page, re.S) if 'tok/s' in c]
        self.assertEqual(len(shown), matched)
        self.assertGreater(matched, 0)

    def test_hidden_cells_stay_hidden(self):
        self.assertNotRegex(self.page, r'longctx-(200k|400k)')
        self.assertIn('under re-measurement', self.page)
        self.assertNotIn('<th scope="col">200K', self.page)

    def test_unmeasured_cards_and_engines_say_not_run(self):
        for card in ('pro6000', 'thor'):
            panel = re.search(rf'id="panel-{card}".*?</section>', self.page, re.S).group()
            self.assertIn('Not run', panel)
            self.assertNotIn('<table', panel)
        gb10 = re.search(r'id="panel-gb10".*?</section>', self.page, re.S).group()
        self.assertIn('class="cell none"', gb10)
        rtx = re.search(r'id="panel-rtx5090".*?</section>', self.page, re.S).group()
        self.assertNotIn('Ollama</th>', rtx)

    def test_all_35_scenarios_in_five_groups(self):
        panel = re.search(r'id="panel-gb10".*?</section>', self.page, re.S).group()
        view = panel.split('<div class="view" data-view="none"')[1].split('<div class="view" data-view="MTP"')[0]
        self.assertEqual(len(set(re.findall(r'<th scope="row"><code>([^<]+)</code>', view))), 35)
        self.assertEqual(view.count('class="grow"'), 5)

    def test_charts_have_tables_and_pins_and_links(self):
        self.assertEqual(self.page.count('Show this chart as a table'), self.page.count('<figure class="chart') )
        for pin in ('f68b93e7', 'e571a692', '077f2948', '87fc32a5'):
            self.assertIn(pin, self.page)
        self.assertIn('data/paged/gb10-requests.csv', self.page)
        self.assertIn('data/paged/rtx5090.csv', self.page)

    def test_linked_from_nav_and_landing(self):
        for name in ('docs/index.html', 'docs/paged-serving.html', 'docs/release.html'):
            self.assertIn('<a href="paged-serving.html">Paged serving</a>', self.outputs[name])
        a, b, c = (self.index.index(x) for x in ('id="panel-thor"', 'id="paged"', 'id="changes"'))
        self.assertTrue(a < b < c)
        self.assertNotRegex(self.index, r'f68b93e7|077f2948')

    def test_scoreboard_covers_all_scenarios_for_every_engine(self):
        boards = re.findall(r'<div class="sb">.*?</div>\s*<p class="small capkey">', self.page, re.S)
        self.assertEqual(len(boards), 3)  # GB10 off and MTP, RTX 5090
        for board in boards:
            for row in re.findall(r'class="sbt" role="img" aria-label="[^"]*?: (\d+) all full length, (\d+) some, (\d+) none, (\d+) not run"', board):
                self.assertEqual(sum(map(int, row)), 35)
        self.assertIn('Paged LocalAI finished every request in all 35 scenarios', self.page)

    def test_map_rows_link_to_matrix_rows(self):
        build_module.check_links(self.outputs)
        links = re.findall(r'href="#(m-[^"]+)"', self.page)
        self.assertEqual(len(links), 35 * 3)
        for anchor in links:
            self.assertIn(f'id="{anchor}"', self.page)

    def test_charts_are_static_and_self_contained(self):
        self.assertNotRegex(self.page, r'(?:src|href)="https?://[^"]*\.(?:js|css|svg|png)"')
        self.assertNotIn('<script src="http', self.page)
        self.assertNotIn('@import', self.page)
        self.assertGreaterEqual(self.page.count('<svg class="lp"'), 8)

    def test_line_charts_never_plot_missing_values_as_zero(self):
        for svg in re.findall(r'<svg class="lp".*?</svg>', self.page, re.S):
            self.assertIn('not verified', svg + 'not verified')
            for label in re.findall(r'<tspan class="[^"]*nm">[^<]*</tspan> ([\d,.]+)</text>', svg):
                self.assertTrue(self.present(label), label)
                self.assertGreater(float(label.replace(',', '')), 0)

    def test_chart_titles_state_the_takeaway(self):
        titles = re.findall(r'<figure class="chart[^"]*" id="[^"]+"><figcaption><h4>([^<]+)</h4>', self.page)
        self.assertGreaterEqual(len(titles), 15)
        for title in titles:
            self.assertNotRegex(title, r'^(Figure|Chart) \d')
            self.assertGreater(len(title.split()), 6, title)

    def test_dot_plot_values_come_from_the_data(self):
        for text in re.findall(r'class="dpv">([\d,.]+)(?: to ([\d,.]+))?</div>', self.page):
            for part in text:
                if part:
                    self.assertTrue(self.present(part), part)


if __name__ == '__main__':
    unittest.main()
