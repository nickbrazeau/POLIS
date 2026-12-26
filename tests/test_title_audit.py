"""Checks of the separate diagnostic. It cannot write a selection vote."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import title_audit as audit
import screening as s


class Audit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog()
        cls.votes = audit.read(audit.BASE / 'readings.csv', audit.VOTES)
        cls.rows, cls.summary = audit.compare(cls.data, cls.votes)

    def test_original_decisions_are_distinct_from_the_diagnostic(self):
        self.assertEqual(len(self.rows), 3969)
        outcomes = Counter((r['original'], r['signal']) for r in self.rows)
        self.assertEqual(outcomes['exclude', 'possible'], 7)
        self.assertEqual(outcomes['exclude', 'uncertainty only'], 78)
        self.assertEqual(outcomes['exclude', 'both exclude'], 2396)
        self.assertEqual(sum(r['follow_up'] == 'yes' for r in self.rows), 85)
        self.assertEqual(
            sum(r['archived_outcome'] == 'include' and r['signal'] == 'both exclude' for r in self.rows), 9
        )
        self.assertTrue(all(bool(r['archived_outcome']) == (r['original'] == 'advance') for r in self.rows))
        self.assertEqual(len({s.record_key(r) for r in self.rows}), 3969)
        self.assertFalse(any(r['reviewer'] in ('AI-S1', 'AI-S2') for r in self.data['decisions']))

    def test_first_hundred_are_the_separate_frozen_practice_groups(self):
        practice = [r for r in self.rows if r['stratum']]
        self.assertEqual(Counter(r['stratum'] for r in practice), {'enriched': 50, 'random': 50})
        self.assertTrue(
            all((int(r['position_1']) <= 100) == (int(r['position_2']) <= 100) for r in self.votes)
        )
        self.assertEqual(self.summary['random']['n'], 50)
        self.assertEqual(self.summary['random']['metrics']['agreement']['estimate'], 0.98)
        self.assertAlmostEqual(
            self.summary['random']['metrics']['kappa']['estimate'], 0.95867768595, places=6
        )
        self.assertEqual(self.summary['enriched']['metrics']['kappa']['undefined_draws'], 89)
        self.assertEqual(self.summary['enriched']['metrics']['kappa']['bootstrap_95'], [1.0, 1.0])
        self.assertEqual(sum(r['answer_1'] != r['answer_2'] for r in practice), 2)

    def test_unobservable_evidence_and_changed_digest_do_not_pass(self):
        for invalid in [
            ('N', 'T', 'none'),
            ('U', 'T', 'none'),
            ('U', 'X', 'title'),
            ('P', 'S', 'title'),
            ('P', 'B', 'summary'),
            ('Z', 'B', 'both'),
        ]:
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                audit.check(*invalid)
        empty = [r for r in self.votes if r['text'] == 'none']
        self.assertEqual(len(empty), 5)
        self.assertTrue(
            all((r['answer_' + n], r['locator_' + n]) == ('U', 'X') for r in empty for n in ('1', '2'))
        )
        for change in (
            dict(digest='f' * 64),
            dict(position_2='1'),
            dict(identifier='NO-SUCH-ID'),
            dict(text='summary'),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                audit.compare(self.data, [dict(self.votes[0], **change), *self.votes[1:]])
        with self.assertRaisesRegex(ValueError, 'Incomplete or duplicate'):
            audit.compare(self.data, [*self.votes[:-1], self.votes[0]])


if __name__ == '__main__':
    unittest.main()
