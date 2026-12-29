"""Reporting safeguards. Use only aggregate receipts and synthetic examples."""

import json
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import visit_data
import visit_sources as sources
import walters_measurement as review


class MeasurementReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())
        cls.visits = json.loads((sources.BASE / 'results.json').read_text())['walters']
        cls.audit = json.loads((review.BASE / 'audit.json').read_text())

    def test_public_check_requires_no_private_workbook(self):
        with patch.object(review, 'worksheet', side_effect=AssertionError('read private data')):
            self.assertEqual(review.evidence(self.snapshot, self.visits), self.audit)
            for key in ('measurement_version', 'visit_version'):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    review.evidence({**self.snapshot, key: 'changed'}, self.visits)
        current = json.loads((ROOT / 'catalog/linkage-summary.json').read_text())
        self.assertEqual(current['measurement_version'], review.EDITION)
        self.assertEqual(current['edition'], self.snapshot['duke_version'])
        self.assertEqual(current['walters'], {**self.visits, 'measurement': self.audit})
        for p in review.BASE.iterdir():
            self.assertNotRegex(
                p.read_text(), r'\b(?:NOVA|GSM|SAMN)\d+\b|as_reported|clinical_key|sample_key'
            )

    def test_current_reading_is_consistent_across_public_exports(self):
        for path in (
            'README.md',
            'catalog/overview.md',
            'catalog/linkage.html',
            'catalog/linkage-records.csv',
            'catalog/risk-of-bias.html',
            'catalog/viral-load.md',
            'docs/linkage.md',
        ):
            with self.subTest(path=path):
                text = (ROOT / path).read_text()
                self.assertIn('GAPDH-normalized 40 − ΔCt', text)
                self.assertIn('168', text)
                self.assertNotIn('measurement scale need clarification', text)
        rows = review.csv_rows(ROOT / 'catalog/viral-load.csv')
        walters = [r for r in rows if r['accession'] in (sources.PBMC, sources.NASAL)]
        self.assertEqual(len(walters), 2)
        for row in walters:
            self.assertIn('Figure S6', row['locator'])
            self.assertIn('GAPDH-normalized 40 − ΔCt', row['caution'])

    def test_measurement_is_not_a_test_or_detection_status(self):
        for field, value in (
            ('zero_reason', 'undetected'),
            ('zero_reason', 'missing'),
            ('zero_reason', 'measured'),
            ('published_scale', '40-Ct'),
            ('published_scale', 'copies/mL'),
            ('raw_ct_recomputed', True),
            ('tested_visit_count_verified', True),
            ('design_qrt_pcr_n', self.visits['clinical_visits']),
        ):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                review.validate({**self.audit, field: value}, self.visits)

    def test_figure_and_workbook_checks_are_separate(self):
        for path, value in [
            (('figures', 'membership_verified'), True),
            (('figures', 'S6', 'participants'), 74),
            (('figures', 'S6', 'zero_plotted_in_both_panels'), False),
            (('figures', '3A', 'day_3_one_day_group_median_above_zero'), False),
            (('worksheet', 'positive_at_most_20'), 1),
            (('worksheet', 'above_40'), 0),
            (('worksheet', 'zero'), 0),
            (('worksheet', 'zero_with_positive_rpp'), 0),
            (('worksheet', 's16', 'zero'), 0),
            (('worksheet', 's16', 'above_40'), 1),
            (('worksheet', 'day_3_one_day_group', 'zero'), 9),
            (('worksheet', 's6_label_checks', 'all', 'panel_a_matches'), True),
            (('worksheet', 's6_label_checks', 'omit_zero', 'panel_b_matches'), True),
        ]:
            bad = deepcopy(self.audit)
            item = bad
            for k in path[:-1]:
                item = item[k]
            item[path[-1]] = value
            with self.subTest(field=path), self.assertRaises(ValueError):
                review.validate(bad, self.visits)

    def test_both_figure_constraints(self):
        q, fig = self.audit['worksheet'], self.audit['figures']
        self.assertEqual(fig['S6']['participants'] - q['day_1_nonzero'], 9)
        group = q['day_3_one_day_group']
        excluded = self.visits['people'] - fig['3A']['participants']
        # Even removing five zeros leaves a strict majority in this group.
        self.assertGreater(group['zero'] - excluded, group['total'] - group['zero'])
        self.assertEqual(self.visits['clinical_visits'] - q['zero'], 128)

    def test_no_implicit_subgroup_search(self):
        self.assertEqual(review.ranks([4, 0, 4, 0, 2]), [4.5, 1.5, 4.5, 1.5, 3])
        data = [(0, 1, 2), (0, 2, 3), (2, 3, 3), (3, 4, 1), (1, 5, 2)]
        checks = review.figure_s6(data)
        self.assertEqual({k: r['participants'] for k, r in checks.items()}, {'all': 5, 'omit_zero': 3})
        with patch.object(review, 'correlation', side_effect=[(2e-7) ** 0.5, 0.016**0.5, 0.01, 0.1]):
            bits = review.figure_s6(data)
        for k in ('panel_a_matches', 'panel_b_matches'):
            self.assertTrue(bits['all'][k])
            self.assertFalse(bits['omit_zero'][k])

    def test_annotated_tables_preserve_literal_values(self):
        raw = [
            {'as_reported': '0.00', 'status': 'zero_unresolved', 'nonzero_value': ''},
            {'as_reported': '41.500', 'status': 'reported_nonzero', 'nonzero_value': '41.500'},
        ]
        original = {'walters_series.csv': raw, 'walters_strict_pairs.csv': raw * 2}
        payload = deepcopy(original)
        visit_data.annotate_measurement(payload, self.audit)
        for name in payload:
            self.assertEqual(payload[name], [{**r, 'scale': review.SCALE} for r in original[name]])
            for key, value in [('nonzero_value', '0'), ('status', 'negative'), ('as_reported', '')]:
                bad = deepcopy(payload)
                bad[name][0] = {**bad[name][0], key: value}
                with self.subTest(name=name, key=key), self.assertRaises(ValueError):
                    visit_data.annotate_measurement(bad, self.audit)

    def test_reject_unverified_inputs_before_reading(self):
        with tempfile.TemporaryDirectory() as t, patch.object(review.w, 'read_s1') as read:
            folder = Path(t)
            (folder / 'w-S1.xlsx').write_bytes(b'altered')
            with self.assertRaises(ValueError):
                review.verify(folder)
            read.assert_not_called()

    def test_reject_edited_evidence_and_unlisted_files(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            for p in review.BASE.iterdir():
                (folder / p.name).write_bytes(p.read_bytes())
            with patch.object(review, 'BASE', folder):
                extra = folder / 'extra.csv'
                extra.write_text('unexpected')
                with self.assertRaises(ValueError):
                    review.evidence(self.snapshot, self.visits)
                extra.unlink()
                (folder / 'audit.json').write_text('{}')
                with self.assertRaises(ValueError):
                    review.evidence(self.snapshot, self.visits)


if __name__ == '__main__':
    unittest.main()
