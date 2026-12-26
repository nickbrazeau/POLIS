"""Known-item recovery and an independently dated repeat of the frozen search."""

import copy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_search import compare_runs
from catalog import catalog
import discovery
from screening import reconcile


class Discovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.queue = reconcile(cls.d)[0]

    def test_later_search_checks_memberships_and_translations(self):
        old = json.loads((ROOT / 'data/review/history/2026-12-23.1/replication.json').read_text())
        run = self.d['search_run']
        self.assertLess(old['finished_utc'][:10], run['started_utc'][:10])
        compare_runs(old, run)
        for field in ('translation', 'identifiers_sha256'):
            changed = copy.deepcopy(run)
            changed['queries']['pm1'][field] += 'x'
            with self.assertRaisesRegex(ValueError, 'replication differs'):
                compare_runs(old, changed)

    def test_sources_overlap_and_multiple_arms_do_not_inflate_recovery(self):
        rows = discovery.trace(self.d, self.queue)
        self.assertEqual(len(set(r['source_id'] for r in rows)), len(rows))
        counts = {r[0]: r[2:-1] for r in discovery.coverage_rows(rows) if r[1] == 'All years'}
        self.assertEqual(counts['Carrat'], [72, 52, 0, 7, 13, 0])
        self.assertEqual(counts['Adams-Phipps'], [56, 50, 0, 0, 6, 0])
        self.assertEqual(counts['Combined'], [103, 78, 0, 7, 18, 0])
        self.assertEqual(sum(bool(r['carrat_reference'] and r['hct_rows']) for r in rows), 25)
        self.assertEqual(sum(r['database'] == 'PubMed Central' for r in rows), 1)

    def test_missing_is_distinct_from_other_routes(self):
        rows = discovery.trace(self.d, [])
        self.assertTrue(rows)
        self.assertTrue(all(r['first_route'] == 'missing' and not r['decision'] for r in rows))
