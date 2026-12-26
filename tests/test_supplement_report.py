"""Second search triage preserves both votes and does not change the formal denominator."""

from collections import Counter
from datetime import date
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from catalog import catalog
import screening as s
import supplement_report as triage


class OutsideFrame(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog()
        cls.source = triage.read_rows(triage.SOURCE, triage.COLUMNS)
        cls.rows = triage.read(triage.BASE / 'readings.csv', triage.TRIAGE)
        cls.checks = triage.read(triage.BASE / 'checks.csv', triage.CHECKS)
        cls.stamp = date.fromisoformat(cls.data['snapshot']['reviewed_utc'])
        cls.matches = triage.check_triage(cls.source, cls.rows, cls.stamp)
        cls.frame = s.reconcile(cls.data)[0]

    def test_flag_union_keeps_a_single_uncertain_vote(self):
        result = list(triage.results(self.rows, self.checks, self.matches, self.frame))
        self.assertEqual(len(result), 138)
        self.assertEqual(sum(triage.keep(r) for r in result), 15)
        self.assertEqual(len(self.frame), 3969)
        single = next(r for r in result if r['identifier'] == '19933854')
        self.assertEqual({single['screen_1'], single['screen_2']}, {'uncertain', 'unlikely'})
        self.assertEqual(single['next_step'], 'check population')
        self.assertEqual(
            Counter(r['link_basis'] for r in self.checks), {'': 12, 'title match': 2, 'trial in abstract': 1}
        )
        self.assertEqual(sum(r['next_step'] == 'check population' for r in result), 5)
        self.assertFalse(
            any(k in row for k in ('title', 'decision', 'summary', 'study_ids') for row in result)
        )

    def test_changed_sources_or_conflicting_codes_fail(self):
        for bad in (
            self.rows[:-1],
            self.rows + [self.rows[0]],
            [dict(self.rows[0], sha256='x')] + self.rows[1:],
            [dict(self.rows[0], screen_1='possible', reason_1='non_human')] + self.rows[1:],
        ):
            with self.assertRaises(ValueError):
                triage.check_triage(self.source, bad, self.stamp)
        with self.assertRaisesRegex(ValueError, 'Check every'):
            list(triage.results(self.rows, self.checks[:-1], self.matches, self.frame))
        lost = [dict(x, comparison_id='99999999') if x['link_basis'] else x for x in self.checks]
        with self.assertRaisesRegex(ValueError, 'Unknown comparison'):
            list(triage.results(self.rows, lost, self.matches, self.frame))

    def test_title_and_registry_comparisons_require_unambiguous_metadata(self):
        item = {'namespace': 'PMC', 'identifier': 'PMC1'}

        def evidence(title='101. Paper title', content='unknown'):
            return f'Source: Europe PMC PMC PMC1\nTitle: {title}\nYear: 2000\nType: Abstract\nAbstract: {content}\n'

        matched = triage.extra(item, evidence(), {'paper title': ['101']})
        self.assertEqual((matched['link_basis'], matched['comparison_id']), ('title match', '101'))
        self.assertEqual(triage.extra(item, evidence(), {'paper title': ['101', '102']})['comparison_id'], '')
        self.assertFalse(triage.extra(item, evidence(content='NCT12345678 NCT87654321'), {})['comparison_id'])
        self.assertEqual(
            triage.extra(item, evidence(content='NCT12345678'), {})['comparison_id'], 'NCT12345678'
        )

    def test_live_check_never_accepts_a_broken_cursor_or_duplicate(self):
        def reply(ids, cursor):
            return dict(
                hitCount=2,
                resultList={'result': [{'source': 'PMC', 'id': x} for x in ids]},
                nextCursorMark=cursor,
            )

        for pages in ([reply(['1'], '')], [reply(['1'], 'abc'), reply(['1'], '')], [reply(['1', '3'], '')]):
            with self.assertRaises(ValueError), patch.object(triage, 'request', side_effect=pages):
                triage.retrieve({('PMC', '1'), ('PMC', '2')})


if __name__ == '__main__':
    unittest.main()
