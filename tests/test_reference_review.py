"""Exercise the dated bibliography test without making a network request or revealing scores."""

from collections import Counter
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from shutil import copytree

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reference_review as rr
import benchmark as b


class MaskedPanel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checked = rr.verify()
        cls.assigned = rr.read_time(cls.checked['lock']['assigned_utc'])

    def replay(self, votes):
        d = self.checked
        return rr.reconcile(d['articles'], d['occurrences'], d['files'], votes, self.assigned)

    def test_masked_orders_and_evidence(self):
        d = self.checked
        self.assertEqual(self.replay(reversed(d['votes'])), d['panel'])
        self.assertEqual(len(d['articles']), 708)
        self.assertEqual(len(d['occurrences']), 889)
        self.assertEqual(len(d['votes']), 1036)
        self.assertEqual(len(d['panel']), 492)
        self.assertEqual(
            Counter(r['material'] for r in d['files'].values()), dict(abstract=404, title=50, type=38)
        )
        self.assertEqual(
            Counter(r['resolution'] or r['vote_a'] for r in d['panel']),
            dict(eligible=103, exclude=117, unclear=272),
        )
        self.assertEqual(sum(bool(r['resolution']) for r in d['panel']), 25)
        self.assertEqual(len(d['eligible']), 73)
        self.assertEqual(Counter(r['reason'][0] for r in d['eligible']), {'I': 1, 'V': 72})
        self.assertEqual(sum(v == 'development family' for v in d['excluded'].values()), 126)
        self.assertEqual(sum(r['frame_source'] == 'B05' for r in d['eligible']), 47)
        self.assertEqual(len(set(r['family_id'] for r in d['eligible'])), 73)
        self.assertEqual(
            b.fingerprint(rr.BASE), 'bee93e22133d4237abb507022a93e60f8fef3d337b27cd9f85c45a4360d9f8a1'
        )

    def test_missing_late_and_untraceable_votes(self):
        votes = self.checked['votes']
        pos = next(i for i, r in enumerate(votes) if r['reviewer'] == 'AI-L3')
        for changed in (votes[:pos] + votes[pos + 1 :], votes + [votes[0]]):
            with self.assertRaises(ValueError):
                self.replay(changed)
        for change in (
            dict(position='0'),
            dict(sha256='0' * 64),
            dict(code='?'),
            dict(submitted_utc='2026-12-26T00:00:00Z'),
            dict(lines='9999'),
        ):
            trial = votes.copy()
            trial[pos] = dict(trial[pos], **change)
            with self.assertRaises(ValueError):
                self.replay(trial)
        eligible = next(i for i, r in enumerate(votes) if r['code'] in ('I', 'B', 'V'))
        amended = votes.copy()
        amended[eligible] = dict(votes[eligible], repeat_lines='')
        with self.assertRaises(ValueError):
            self.replay(amended)

    def test_wrong_identity_resolved_or_unresolved(self):
        reviews = b.rows(rr.BASE / 'sources.csv', rr.SOURCES)
        entries = self.checked['occurrences']
        reports = self.checked['articles']
        for name, value in [
            ('reported_pmid', '99999999'),
            ('reported_doi', '10.1234/other'),
            ('report_id', ''),
        ]:
            bad = [dict(entries[0], **{name: value}), *entries[1:]]
            with self.assertRaises(ValueError):
                rr.validate_occurrences(reviews, bad, reports)
        changed = [dict(reviews[0], total='1'), *reviews[1:]]
        with self.assertRaises(ValueError):
            rr.validate_occurrences(changed, entries, reports)

    def test_freeze_blocks_sampling_or_reason_edits(self):
        with TemporaryDirectory() as tmp:
            demo = Path(tmp) / 'reference'
            copytree(rr.BASE, demo)
            for name in (
                'articles.csv',
                'panel.csv',
                'readings.csv',
                'lines.csv',
                'development.csv',
                'earlier.csv',
            ):
                path = demo / name
                old = path.read_bytes()
                path.write_bytes(old + b'\n')
                with self.assertRaisesRegex(ValueError, 'Locked inputs'):
                    rr.verify(demo)
                path.write_bytes(old)
            self.assertEqual(rr.verify(demo)['panel'], self.checked['panel'])
