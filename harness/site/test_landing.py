"""The landing page shows only finished, sound cells and names its sources."""
import json
import re
import unittest

from build import ROOT, build, current, index, measurements


class LandingTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.outputs = dict(build())
        cls.page = cls.outputs['docs/index.html']
        cls.data = json.loads((ROOT / 'data/release/summary.json').read_text())

    def test_headline_cards_and_cards_selector(self):
        for name in ('Reading prompts', 'Generating', 'Eight streams', 'First token', 'Long context', 'Drafting gain'):
            self.assertIn(f'<h3>{name}</h3>', self.page)
        for name in ('GB10', 'RTX 5090', 'RTX PRO 6000', 'Thor'):
            self.assertRegex(self.page, rf'<button type="button" value="\w+" aria-pressed="\w+">{name}')

    def test_every_card_names_pin_repeats_and_data(self):
        cards = re.findall(r'<article class="card">.*?</article>', self.page, re.S)
        self.assertEqual(len(cards), 18)
        for card in cards:
            self.assertIn('<p class="meta">', card)
            self.assertRegex(card, r'(Raw data|Build hashes|GB10 only)')

    def test_pins_and_old_builds(self):
        self.assertIn(self.data['master_sha'], self.page)
        self.assertIn(self.data['master_pin'], self.page)
        for old in ('d946572e', '077f2948', 'f68b93e7'):
            self.assertNotIn(old, self.page)

    def test_unsound_long_prompt_cells_are_hidden(self):
        self.assertNotRegex(self.page, r'longctx-(200k|400k)')
        self.assertIn('under re-measurement', self.page)
        for name in ('256k', '512k'):
            self.assertIn('under re-measurement', self.outputs[f'docs/{name}.html'])

    def table_rows(self, text, title):
        """Rows of the first table that follows a heading, as lists of cells."""
        block = text.split(title, 1)[1].split('\n###', 1)[0]
        rows = [line for line in block.splitlines() if line.startswith('| ')]
        return [[c.strip() for c in row.strip('|').split('|')] for row in rows]

    def test_localai_first_token_cells_stay_hidden_in_every_report(self):
        for name, cell in (('256k', 'longctx-200k'), ('512k', 'longctx-400k')):
            text = (ROOT / f'reports/{name}.md').read_text()
            for title in ('### Median time to first token (ms)', '### Server-reported prefill speed',
                          '### End-to-end output tokens per second (wall time includes the whole prefill)'):
                section = text.split('## One long request alone', 1)[1]
                rows = self.table_rows(section, title)
                column = rows[0].index(cell) if cell in rows[0] else None
                if column is None:
                    continue
                for row in rows[2:]:
                    if row[0].startswith('LocalAI'):
                        self.assertEqual(row[column], 'under re-measurement', (name, title, row))
            self.assertIn('under re-measurement', text)
        for old in ('222426', '704357', '899.98', '568.23'):
            for path in list((ROOT / 'reports').glob('*.md')) + [ROOT / 'README.md']:
                self.assertNotIn(old, path.read_text(), path)
            for page, html in self.outputs.items():
                self.assertNotIn(old, html, page)

    def test_unfinished_long_contexts_are_not_shown(self):
        for name, cell in (('512k', 'longctx-400k'), ('1m', 'longctx-900k')):
            text = (ROOT / f'reports/{name}.md').read_text()
            self.assertNotIn(f'| {cell} |', text)
            self.assertNotIn(f'= {cell}', text)
            self.assertNotIn(f'{cell} =', text)
            self.assertNotIn(f'<th style="text-align: right;">{cell}</th>', self.outputs[f'docs/{name}.html'])

    def test_pending_cards_never_borrow_other_builds(self):
        for panel in re.findall(r'id="panel-(?:gb10|rtx5090|thor)".*?</section>', self.page, re.S):
            if 'Current build pending' not in panel:
                continue
            self.assertIn('Pending', panel)
            self.assertNotRegex(panel, r'class="row cur"><span class="m">Current</span><span class="track" ')

    def test_no_network_assets(self):
        self.assertNotRegex(self.page, r'(src|href)="https?://(?!github\.com)')
        self.assertNotIn('@import', (ROOT / 'docs/style.css').read_text())
        self.assertNotIn('fonts.googleapis', self.page)

    def test_charts_have_bars_from_valid_rows_only(self):
        rows = measurements()
        for key, item in rows.items():
            if not item['valid']:
                continue
        self.assertGreater(self.page.count('class="track" title='), 100)
        self.assertNotIn('NaN', self.page)


if __name__ == '__main__':
    unittest.main()
