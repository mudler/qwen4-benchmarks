import unittest

from build import measurements, value


class SiteTest(unittest.TestCase):
    def test_bad_rows_do_not_reach_the_chart(self):
        for key, row in measurements().items():
            if not row['valid']:
                for metric in ('ttft_ms', 'decode_tps', 'throughput_tps', 'prefill_tps'):
                    self.assertNotIn(metric, row, key)
                    self.assertEqual(value(row, metric), 'excluded', key)

    def test_ranges_contain_median(self):
        for key, row in measurements().items():
            for field, values in row.items():
                if field.endswith(('_tps', '_ms')):
                    median, low, high = values
                    self.assertTrue(0 < low <= median <= high, (key, field))


if __name__ == '__main__':
    unittest.main()
