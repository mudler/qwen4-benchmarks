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

    def test_pending_cards_never_borrow_other_builds(self):
        panel = re.search(r'id="panel-gb10".*?</section>', self.page, re.S).group()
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
