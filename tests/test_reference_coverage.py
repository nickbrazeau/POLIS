"""Ensure that retrospective fixes cannot change the external comparison."""

from collections import Counter
from pathlib import Path
import json
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reference_coverage as rc
import benchmark as b
import screening as s
from catalog import catalog


class FrozenComparison(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.queue = s.reconcile(cls.d)[0]
        cls.data, cls.result, cls.events, cls.rows = rc.replay(cls.d, cls.queue)
        cls.found = [r for r in cls.rows if r['combined'] == 'yes']

    def test_outcome_and_flow(self):
        self.assertEqual(len(self.events), 3925)
        self.assertEqual(len(self.rows), 73)
        self.assertEqual(len(self.found), 7)
        self.assertEqual(sum(r['indexed'] == 'yes' for r in self.rows), 72)
        self.assertEqual(
            sum(r['indexed'] == 'yes' and r['pathway'] != 'Assigned vaccination' for r in self.rows), 0
        )
        self.assertEqual(
            {x['report_id'] for x in self.rows if x['combined'] == 'no'}, set(self.result['misses'])
        )
        self.assertEqual({r['in_frame'] for r in self.found}, {'yes'})
        self.assertTrue(all(r['screening_decisions'] == ['include'] for r in self.found))
        self.assertEqual(sum(r['confirmation'] == ['supported'] for r in self.found), 5)
        self.assertEqual(Counter(r['era'] for r in self.found), {b.ERAS[1]: 2, b.ERAS[2]: 5})
        self.assertEqual(len({r['family'] for r in self.rows}), 73)
        self.assertEqual(len(self.result['misses']), 66)
        self.assertTrue(all(r[-1] == 'Below target' for r in rc.targets(self.rows)))

    def test_routes_and_duplicate_occurrences(self):
        self.assertEqual(sum(r['general'] == 'yes' for r in self.found), 2)
        self.assertEqual(sum(r['vaccine'] == 'yes' for r in self.found), 5)
        self.assertEqual(sum(r['targeted'] == 'yes' for r in self.found), 1)
        self.assertEqual(sum(r['supplementary'] == ['data_link'] for r in self.rows), 1)
        self.assertEqual(sum(len(r['occurrences']) for r in self.rows), 3)
        self.assertEqual(sum(r[3] for r in rc.method_yield(self.rows, self.events)), 0)
        self.assertEqual(len({x['method'] for x in self.events}), 7)
        self.assertEqual(sum(r['method'] in ('data_link', 'registry_link') for r in self.events), 306)
        self.assertEqual({q for r in self.rows for q in r['query_ids']}, {'pm3', 'pm8', 'vp1', 'vp2'})

    def test_source_omission_keeps_shared_reports(self):
        rows = rc.source_effects(self.data, self.rows)
        self.assertIn(['B05', 57, 47, '2/25 (8.0%)', '2/26 (7.7%)', '2/26 (7.7%)'], rows)
        self.assertEqual(rc.eligibility_table(self.data)[-1], ['Overall', 492, 126, 109, 184, 73])
        self.assertEqual(rc.estimate([], 'combined'), '—')

    def test_event_export_does_not_overwrite(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'new'
            self.assertEqual(rc.export_events(self.d, path), len(self.events))
            self.assertEqual(b.rows(path / 'events.csv', b.EVENTS), self.events)
            self.assertEqual(b.fingerprint(path), self.result['reference_digest'])
            self.assertFalse((path / 'comparison.json').exists())
            with self.assertRaises(FileExistsError):
                rc.export_events(self.d, path)
        with self.assertRaises(ValueError):
            rc.export_events(self.d, ROOT / 'catalog')

    def test_comparison_detects_edits(self):
        with TemporaryDirectory() as tmp:
            changed = {**self.result, 'misses': self.result['misses'][:-1]}
            (Path(tmp) / 'comparison.json').write_text(json.dumps(changed))
            with self.assertRaisesRegex(ValueError, 'Comparison differs'):
                rc.replay(self.d, self.queue, Path(tmp))
        self.assertTrue(rc.matches([0.2], [0.20000000000000004]))
        self.assertFalse(rc.matches([0.2], [0.20001]))
        self.assertFalse(rc.matches(1, True))
        self.assertFalse(rc.matches(float('nan'), float('nan')))
        self.assertFalse(rc.matches(1.0000001, 1.0000001))

    def test_mismatched_screening_identity(self):
        key = self.found[0]['pmid']
        other = [row for row in self.queue if s.record_key(row) != ('PubMed', key)]
        with self.assertRaisesRegex(ValueError, 'PubMed hit missing from screening'):
            rc.identification(self.d, other, self.data['eligible'], self.result, self.events)
