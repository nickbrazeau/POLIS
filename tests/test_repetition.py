"""Reconstruct the extra documentation check without access to any private text."""

from collections import Counter
import csv
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import repetition as z


class ExplicitEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / 'catalog/polis.json').read_text(encoding='utf-8'))
        cls.original = cls.d['phase_review']
        cls.files, cls.answers = z.frozen()
        cls.results = z.link(cls.original, cls.files, cls.answers)
        cls.by_key = z.indexed(cls.results, 'case_id')
        cls.votes = z.rows(z.BASE / 'readings.csv', z.VOTES)
        cls.lock = json.loads((z.BASE / 'freeze.json').read_text(encoding='utf-8'))
        cls.locations = z.phases.supporting_locations(cls.files)

    def test_reproduces_the_released_readings_and_every_subset(self):
        self.assertEqual(self.results, self.d['repeat_review'])
        self.assertEqual(
            Counter(r['reviewer'] for r in self.votes), {'AI-Z1': 178, 'AI-Z2': 178, 'AI-Z3': 16}
        )
        self.assertEqual(
            Counter(r['result'] for r in self.results), dict(D=41, P=17, G=66, M=21, T=2, U=28, X=3)
        )
        chosen = z.selected(self.results)
        self.assertEqual(Counter(r['result'] for r in chosen), dict(D=14, P=10))
        self.assertEqual(len({r['study_ids'][0] for r in chosen}), 18)
        self.assertEqual(sum(r['repeat_count_available'] == 'yes' for r in chosen), 6)
        self.assertEqual(sum(r['exclude_multi_registration'] == 'yes' for r in chosen), 23)
        self.assertEqual(
            sum(r['repeat_count_available'] == r['exclude_multi_registration'] == 'yes' for r in chosen), 6
        )
        self.assertEqual(
            Counter(r['result'] for r in z.phases.supported(self.results)), dict(D=14, P=10, G=27, M=4)
        )
        self.assertEqual(
            len([r for r in self.results if r['result'] in z.CLEAR and r['infection_support'] != 'yes']), 1
        )
        for r in self.results:
            self.assertEqual(r['result'], r['adjudication'] or r['first'])
            self.assertEqual(r['explicit_repeat'] == 'yes', r['result'] in z.CLEAR)
            self.assertEqual(
                r['conservative_and_explicit'] == 'yes', r['conservative'] == r['explicit_repeat'] == 'yes'
            )
        for name, body in z.products(self.d, self.results, self.original).items():
            self.assertEqual((ROOT / name).read_text(encoding='utf-8'), body)

    def test_grouping_does_not_turn_records_into_studies(self):
        entries = z.address_index(self.d, self.results, self.original)
        self.assertEqual(Counter(x['type'] for x in entries), {'catalog entry': 25, 'individual record': 15})
        self.assertEqual(sum(r['records'] > 1 for r in entries), 8)
        self.assertEqual(sum(r['records'] for r in entries), 55)
        self.assertEqual(sum(len(r['explicit_cases']) for r in entries), 24)
        self.assertEqual(sum(len(r['after_registration_check']) for r in entries), 51)
        self.assertEqual(sum(len(r['explicit_after_registration_check']) for r in entries), 23)
        self.assertEqual(len(set(key for r in entries for key in r['cases'])), 55)
        pair = z.indexed(entries, 'polis_id')['P0024']
        self.assertEqual(pair['identical_text_cases'], ['H0072', 'H0124'])
        self.assertEqual(len(pair['directly_reviewed_deposits']), 2)
        for r in entries:
            for k, identifier, source in zip(r['cases'], r['identifiers'], r['databases'], strict=True):
                self.assertEqual((source, identifier), z.record_key(self.by_key[k]))
        with self.assertRaisesRegex(ValueError, 'Ambiguous'):
            z.address_index(
                self.d, [dict(z.selected(self.results)[0], study_ids=['P0001', 'P0002'])], self.original
            )

    def test_withdrawal_preserves_the_frozen_assignment(self):
        after = [
            dict(r, conservative='no', exclude_multi_registration='no') if r['conservative'] == 'yes' else r
            for r in self.original
        ]
        current = z.link(after, self.files, self.answers)
        self.assertEqual([r['result'] for r in current], [r['result'] for r in self.results])
        self.assertEqual(z.selected(current), [])
        files = z.products(self.d, current, after)
        for name in ('explicit-repeats', 'controlled-index'):
            self.assertFalse(list(csv.DictReader(io.StringIO(files['catalog/' + name + '.csv']))))
        with self.assertRaisesRegex(ValueError, 'source'):
            z.link([dict(self.original[0], identifier='new')] + self.original[1:], self.files, self.answers)

    def test_initial_support_is_independent_of_the_adjudication(self):
        kept = z.phases.supported(self.results)
        single = [r for r in kept if r['exclude_multi_registration'] == 'yes']
        counted = [r for r in kept if r['repeat_count_available'] == 'yes']
        self.assertEqual(z.sensitivity('keep', kept), ['keep', '55', '19', '25', '24'])
        self.assertEqual(z.sensitivity('single', single), ['single', '51', '18', '23', '23'])
        self.assertEqual(z.sensitivity('counts', counted)[2], '4')
        self.assertEqual(z.sensitivity('empty', []), ['empty', '0', '0', '0', '0'])
        self.assertEqual(
            Counter(
                (r['first'], r['second'])
                for r in self.results
                if (r['first'] in z.CLEAR) != (r['second'] in z.CLEAR)
            ),
            {('D', 'G'): 12},
        )

    def test_selection_requires_documented_support(self):
        chosen = z.phases.supported(self.original)[0]
        for field in (
            'level',
            'url',
            'main_status',
            'design',
            'infection_support',
            'repeat_count_available',
            'exclude_multi_registration',
        ):
            revised = [dict(r, **{field: ''}) if r == chosen else r for r in self.original]
            with self.subTest(field=field), self.assertRaises(ValueError):
                z.link(revised, self.files, self.answers)

    def test_cannot_exchange_or_override_ballots(self):
        first = self.votes[0]
        for edit in [
            dict(code='PP'),
            dict(position='0'),
            dict(lines='0'),
            dict(lines='1|1'),
            dict(reviewer='AI-R1'),
            dict(sha256='0' * 64),
            dict(submitted_utc='2026-12-25T00:00:00Z'),
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                z.reconcile(self.files, [dict(first, **edit), *self.votes[1:]], self.locations, self.lock)
        settled = next(r for r in self.votes if not self.by_key[r['case_id']]['adjudication'])
        extra = dict(settled, reviewer='AI-Z3', submitted_utc=self.lock['frozen_utc'])
        for votes in (
            self.votes[:-1],
            self.votes + [first],
            self.votes + [extra],
            self.votes[:-1] + [dict(self.votes[-1], submitted_utc=self.lock['assigned_utc'])],
        ):
            with self.assertRaises(ValueError):
                z.reconcile(self.files, votes, self.locations, self.lock)
        with self.assertRaisesRegex(ValueError, 'order'):
            z.reconcile(
                self.files,
                self.votes,
                self.locations,
                dict(self.lock, orders={**self.lock['orders'], 'Z2': 'edited'}),
            )

    def test_a_title_or_linked_record_cannot_prove_repetition(self):
        first = dict(self.votes[0], code='P', lines='1|2')
        t = z.read_time(first['submitted_utc'])
        for section in ('Title', 'Publication type', 'Availability', '', ' ', None):
            locations = {'1': ('item', section), '2': ('linked', 'Abstract')}
            with self.assertRaisesRegex(ValueError, 'item-level'):
                z.validate(first, self.files[first['case_id']], locations, t, t)
        z.validate(
            first, self.files[first['case_id']], {'1': ('item', 'Title'), '2': ('item', 'Abstract')}, t, t
        )

    def test_public_manifest_pins_guide_and_inputs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / 'readings.csv').write_bytes((z.BASE / 'readings.csv').read_bytes())
            for field in (
                'plan_commit',
                'instructions_sha256',
                'plan_sha256',
                'phase_sha256',
                'readings_sha256',
            ):
                (path / 'freeze.json').write_text(json.dumps({**self.lock, field: 'new'}))
                with self.assertRaisesRegex(ValueError, 'guide'):
                    z.frozen(path)


if __name__ == '__main__':
    unittest.main()
