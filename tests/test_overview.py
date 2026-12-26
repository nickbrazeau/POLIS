"""Exercise the executive summary and the dated comparison of availability requests."""

from pathlib import Path
import json
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import availability_sources as src
import availability_replay as repeat
import overview
from benchmark import rows


class Overview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / 'catalog/polis.json').read_bytes())
        cls.misses = (ROOT / 'catalog/reference-recovery.csv').read_text(encoding='utf-8')
        cls.text = (ROOT / 'catalog/overview.md').read_text(encoding='utf-8')

    def test_summary_reconciles_distinct_units_and_coverage(self):
        self.assertEqual(overview.report(self.d, self.misses), self.text)
        for fragment in (
            '24 records under 18 POLIS IDs',
            '| 55 | 40 |',
            '| 6 | 5 |',
            '7 of 73 external reports',
            '65 of the 66 known misses',
            '5,541 sample rows from 19 series',
            '417 have paired',
        ):
            self.assertIn(fragment, self.text)
        self.assertEqual(self.text.count('| P0004 |'), 2)
        self.assertIn('| yes | 65 | Receipt withheld.', self.text)
        self.assertIn('Provisional ID for this record only.', self.text)
        self.assertIn('0 human readings', self.text)

    def test_earlier_counts_cannot_survive_withdrawal(self):
        absent = {**self.d, 'repeat_review': [], 'phase_review': [], 'later_readings': []}
        updated = overview.report(absent, self.misses)
        self.assertIn('0 records under 0 POLIS IDs', updated)
        self.assertNotIn('| P0004 |', updated)
        self.assertIn('0 active leads', updated)
        with self.assertRaisesRegex(ValueError, 'repetition subset'):
            overview.report({**self.d, 'phase_review': []}, self.misses)

    def test_reject_unconfirmed_count_or_different_identity(self):
        for change in (
            {'released_measured': '1000'},
            {'repeated_result': 'unclear'},
            {'study_ids': ['P0001']},
            {'url': 'https://example.org/'},
            {'released_measured': ''},
        ):
            modified = [
                {**r, **change} if r['identifier'] == '26933666' else r for r in self.d['denominators']
            ]
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'denominator'):
                overview.report({**self.d, 'denominators': modified}, self.misses)

    def test_assessed_groups_and_suspended_evidence(self):
        self.assertIn('controlled group (116) and vaccination group (301)', self.text)
        self.assertIn('0 pass the conservative infection criteria for both sources', self.text)
        with self.assertRaisesRegex(ValueError, 'paired sample groups'):
            overview.report({**self.d, 'host_confirmation': []}, self.misses)
        suspended = {r['identifier'] for r in self.d['assessments'] if r['notice_effect'] == 'suspend'}
        self.assertIn('21151563', suspended)
        self.assertFalse(
            any(
                r['identifier'] in suspended and r['confirmed_fields'] == 'yes' for r in self.d['assessments']
            )
        )
        self.assertTrue(all(k not in self.text for k in suspended))

    def test_incomplete_or_duplicate_search_comparison(self):
        lines = self.misses.splitlines()
        for rows_ in (lines[:-1], lines[:-1] + lines[1:2]):
            with self.assertRaisesRegex(ValueError, 'searches'):
                overview.report(self.d, '\n'.join(rows_))


class AvailabilityRepeat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / 'catalog/polis.json').read_bytes())
        cls.first = src.requests()
        cls.second = src.requests(repeat.BASE)
        cls.before = rows(src.BASE / 'matches.csv', src.MATCH)
        cls.after = rows(repeat.BASE / 'matches.csv', src.MATCH)
        cls.discovery = rows(src.BASE / 'discovery.csv', src.DISCOVERY)

    def test_repeat_kept_its_own_rankings_and_identical_selection(self):
        actual = repeat.replay(self.d, self.discovery, self.before)
        self.assertEqual(actual['requests'], 197)
        self.assertEqual(len(actual['repeated_sha256']), 9)
        self.assertEqual(len(actual['changed_files']), 7)
        changes = actual['changes']
        self.assertEqual(sum(len(x['changed_positions']) for x in changes), 12)
        self.assertEqual(sum(x['substitutions'] for x in changes), 3)
        self.assertEqual(max(x['maximum_matches'] for x in changes), 1)
        self.assertEqual(len(changes), 7)
        text = (ROOT / 'catalog/availability.md').read_text(encoding='utf-8')
        self.assertIn(
            '\n\n## Did the same requests return the same evidence?\n\n' + repeat.findings(actual), text
        )

    def test_order_time_url_status_and_selected_source(self):
        name = 'rank-20272338.json'
        for fields, reason in [
            ({'started_utc': '2026-12-26T08:20:00+00:00'}, 'order'),
            ({'request_sha256': 'b' * 64}, 'request'),
            ({'code': '404'}, 'availability'),
            ({'bytes': '1'}, 'byte count'),
            ({'sha256': '0' * 64}, 'Selected source'),
        ]:
            other = {**self.second, name: {**self.second[name], **fields}}
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, reason):
                repeat.compare(self.first, other, self.before, self.after, self.discovery)
        missing = dict(self.second)
        del missing[name]
        with self.assertRaisesRegex(ValueError, 'request list'):
            repeat.compare(self.first, missing, self.before, self.after, self.discovery)

    def test_changed_input_or_unflagged_reranking(self):
        for name, new_hash, reason in [
            ('epmc.json', 'a' * 64, 'outside title search'),
            ('rank-13714760.json', self.first['rank-13714760.json']['sha256'], 'unchanged response'),
        ]:
            other = {**self.second, name: {**self.second[name], 'sha256': new_hash}}
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                repeat.compare(self.first, other, self.before, self.after, self.discovery)

    def test_metadata_change_and_duplicate_doi_cannot_be_called_a_reorder(self):
        group = [i for i, r in enumerate(self.after) if r['pmid'] == '13073616']
        i = group[0]
        for fields, reason in [
            ({'abstract': 'no' if self.after[i]['abstract'] == 'yes' else 'yes'}, 'metadata changed'),
            ({'doi': self.after[group[1]]['doi']}, 'Duplicate DOI'),
        ]:
            changed = [{**row, **fields} if j == i else row for j, row in enumerate(self.after)]
            with self.subTest(fields=fields), self.assertRaisesRegex(ValueError, reason):
                repeat.compare(self.first, self.second, self.before, changed, self.discovery)

    def test_offline_repeat_rejects_stale_results_and_wrong_local_files(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaisesRegex(ValueError, 'Local response'):
                repeat.replay(self.d, self.discovery, self.before, raw=folder)
            shutil.copytree(repeat.BASE, folder, dirs_exist_ok=True)
            (folder / 'comparison.json').write_text('{}', encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'repeat comparison'):
                repeat.replay(self.d, self.discovery, self.before, folder)
            shutil.copy(repeat.BASE / 'comparison.json', folder)
            shutil.copy(src.BASE / 'matches.csv', folder)
            with self.assertRaisesRegex(ValueError, 'repeat comparison'):
                repeat.replay(self.d, self.discovery, self.before, folder)


if __name__ == '__main__':
    unittest.main()
