"""The eligibility diagnostic has its own assignments, evidence constraints and replay."""

from collections import Counter
import csv
from datetime import date
from io import StringIO
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import collect_rechecks as private
import recheck_report as check
import screening as s
import title_audit as title


class EligibilityChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.files = check.read(check.BASE / 'files.csv', check.FILES)
        cls.votes = check.read(check.BASE / 'readings.csv', check.READINGS)
        cls.frame = check.selected(cls.d, check.read(title.BASE / 'readings.csv', title.VOTES))
        cls.records = s.candidates(cls.d)
        cls.day = date.fromisoformat(cls.d['snapshot']['reviewed_utc'])

    def replay(self, votes=None, files=None):
        return check.reconcile(
            self.frame,
            self.records,
            self.files if files is None else files,
            self.votes if votes is None else votes,
            self.day,
        )

    def test_complete_and_distinct(self):
        self.assertEqual(self.replay(list(reversed(self.votes))), self.d['rechecks'])
        self.assertEqual(len(self.frame), 109)
        self.assertEqual(Counter(x['reviewer'] for x in self.votes), {'AI-F1': 109, 'AI-F2': 109, 'AI-F3': 7})
        self.assertFalse(set(check.CODES) & {r['reviewer'] for r in self.d['decisions']})
        self.assertEqual(len({s.record_key(r) for r in self.files}), 109)
        outcomes = Counter((r['selection'], r['result']) for r in self.d['rechecks'])
        self.assertEqual(
            [
                [outcomes[g, x] for x in ('include', 'exclude', 'unclear', 'unavailable')]
                for g in check.GROUPS
            ],
            [[1, 48, 14, 22], [8, 2, 12, 2]],
        )
        self.assertEqual(
            {r['identifier'] for r in self.d['rechecks'] if r['action'] == 'possible miss'}, {'28325769'}
        )
        self.assertEqual(
            {r['identifier'] for r in self.d['rechecks'] if r['action'] == 'disputed inclusion'},
            {'34938285', '27707932'},
        )

    def test_keeps_primary_decisions_and_never_restores_withheld_fields(self):
        outputs = check.products(self.d)
        live = list(csv.DictReader(StringIO(outputs['catalog/retained-records.csv'])))
        self.assertEqual(
            Counter(x['pathway'] for x in live),
            {'infection': 129, 'vaccine_then_infection': 35, 'vaccine': 590},
        )
        self.assertFalse({'34938285', '27707932', '28325769'} & {r['identifier'] for r in live})
        self.assertEqual(sum(r['outcome'] == 'include' for r in self.d['assessments']), 771)
        self.assertTrue(
            all(
                x['active'] == 'yes'
                and x['extraction'] in ('agreed', 'adjudicated')
                and x['eligibility_check'] in ('supported', '')
                for x in live
            )
        )
        withheld = next(
            r
            for r in self.d['assessments']
            if r['eligibility_check'] == 'supported' and r['extraction'] == 'withheld'
        )
        self.assertEqual(withheld['retained_fields'], 'no')
        first = next(r for r in self.d['assessments'] if r['retained_fields'] == 'yes')
        self.assertEqual(
            check.annotate([{**first, 'active': 'no'}], self.d['rechecks'])[0]['retained_fields'], 'no'
        )
        stale = {**self.d, 'assessments': [{**first, 'retained_fields': 'no'}]}
        with self.assertRaises(ValueError):
            check.products(stale)

    def test_missing_and_added_seats_and_adjudications_fail(self):
        for role in check.CODES:
            i = next(i for i, r in enumerate(self.votes) if r['reviewer'] == role)
            with self.assertRaises(ValueError):
                self.replay(self.votes[:i] + self.votes[i + 1 :])
            with self.assertRaises(ValueError):
                self.replay([*self.votes, self.votes[i]])
        adjacent = next(r for r in self.d['rechecks'] if r['adjudicated'] == 'no')
        third = next(x for x in self.votes if s.record_key(x) == s.record_key(adjacent))
        with self.assertRaises(ValueError):
            self.replay(
                [
                    *self.votes,
                    {
                        **third,
                        'reviewer': 'AI-F3',
                        'role': 'adjudicator',
                        'position': '8',
                        'submitted_utc': '2026-12-26T23:59:59+00:00',
                    },
                ]
            )

    def test_unrelated_file_dates_locators_or_duplicate_targets(self):
        for k, value in [
            ('position', '0'),
            ('source_url', 'https://example.org/'),
            ('sha256', 'f' * 64),
            ('submitted_utc', '2026-12-26T00:00:00+00:00'),
            ('stage', 'screen'),
            ('locator', 'P99999'),
            ('locator', 'P1|P1'),
            ('locator', 'header'),
            ('locator', 'P0'),
            ('duplicate_database', 'PubMed'),
            ('decided_on', '2026-12-25'),
        ]:
            with self.subTest(k=k, v=value), self.assertRaises(ValueError):
                self.replay([{**self.votes[0], k: value}, *self.votes[1:]])
        for k, value in [
            ('passages', '0'),
            ('characters', '-23'),
            ('basis', 'complete article'),
            ('original_utc', '2026-12-27T00:00:00+00:00'),
            ('raw_sha256', 'none'),
        ]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                self.replay(files=[{**self.files[0], k: value}, *self.files[1:]])
        for files in (self.files[1:], [*self.files, self.files[0]]):
            with self.assertRaises(ValueError):
                self.replay(files=files)

    def test_private_evidence_checks_exact_text_without_export(self):
        meta = {'sha256': 'a' * 64, 'file': 'sample.txt'}
        source = {'P1': ('Abstract', 'One Two Three Four five')}
        v = {
            **meta,
            'stamp': 'today',
            'decision': 'unclear',
            'reason': '',
            'duplicate_of': '',
            'why': 'Missing label',
            'evidence': [{'passage': 'P1', 'quote': 'one TWO THREE four'}],
        }
        self.assertEqual(private.check_answer(v, meta, source), 'P1')
        for bad in [
            {**v, 'file': 'other.txt'},
            {**v, 'evidence': []},
            {**v, 'evidence': [{'passage': 'P1', 'quote': 'one two three six'}]},
            {**v, 'evidence': [{'passage': 'P1', 'quote': 'one two three'}]},
        ]:
            with self.assertRaises(ValueError):
                private.check_answer(bad, meta, source)
        self.assertFalse(
            {'why', 'evidence', 'file', 'quote'}
            & (set(check.READINGS) | set(check.FILES) | set(check.RESULT))
        )
