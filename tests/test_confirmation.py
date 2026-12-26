"""Check replay, exclusions, source requirements and disclosure for the additional quality comparison."""

from collections import Counter
import csv
from io import StringIO
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog, indexed
import confirmation as c
import collect_confirmation as private
import screening as s


class IndependentConfirmation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.votes = c.read(c.BASE / 'readings.csv', c.HEADER)
        cls.inputs = c.read(c.BASE / 'packets.csv', c.FILES)
        cls.files = {s.record_key(r): r for r in cls.inputs}
        cls.prior = c.read(c.prior.BASE / 'files.csv', c.prior.FILES)
        cls.pointers = c.read(c.BASE / 'lines.csv', c.POINTERS)
        cls.registry = indexed(c.read(c.trials.BASE / 'index.csv', c.trials.INDEX), 'identifier')

    def replay(self, votes):
        return c.reconcile(self.d, self.files, votes, self.registry)

    def test_complete_assignments(self):
        rows = self.replay(reversed(self.votes))
        self.assertEqual(rows, self.d['confirmation'])
        self.assertEqual(Counter(r['selection'] for r in rows), {c.PRIMARY: 754, c.FURTHER: 2, c.DEPOSIT: 4})
        self.assertEqual(
            Counter(r['reviewer'] for r in self.votes),
            {**{f'AI-Q{i}': 190 for i in range(1, 9)}, 'AI-Q9': 80},
        )
        self.assertEqual(
            Counter(k for r in rows for k in r['settled']), {'exposure': 48, 'repeat': 31, 'contribution': 4}
        )
        self.assertEqual(len(self.pointers), 8426)
        self.assertFalse({r['reviewer'] for r in self.votes} & {r['reviewer'] for r in self.d['decisions']})
        self.assertEqual(len([f for f in self.inputs if f['linked_pmid']]), 14)

    def test_every_record_has_two_valid_readers_before_adjudication(self):
        original = self.votes[0]
        for edit in [
            {'position': '191'},
            {'reviewer': 'AI-Q9'},
            {'sha256': 'a' * 64},
            {'exposure': 'A'},
            {'repeat_lines': ''},
            {'contribution_lines': '0'},
            {'exposure_lines': '1|1'},
            {'exposure_lines': '99999'},
            {'submitted_utc': '2026-12-25T20:16:00+00:00'},
        ]:
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.replay([{**original, **edit}, *self.votes[1:]])
        for rows in [self.votes[1:], self.votes[:-1], self.votes + [original], self.votes + [self.votes[-1]]]:
            with self.assertRaises(ValueError):
                self.replay(rows)

    def test_third_reader_cannot_change_agreed_fields(self):
        i = next(i for i, r in enumerate(self.votes) if r['reviewer'] == 'AI-Q9' and not r['exposure'])
        judge = self.votes[i]
        pair = [v for v in self.votes[:i] if s.record_key(v) == s.record_key(judge)]
        result = private.comparison(pair)
        self.assertNotIn('exposure', result['fields'])
        self.assertEqual(result, private.comparison(pair[::-1]))
        self.assertFalse(any('AI-' in o for o in result['opinions']))
        for changes in [
            dict(exposure='V', exposure_lines='1'),
            dict(position='0'),
            dict(submitted_utc='2026-12-26T03:41:00+00:00'),
        ]:
            with self.assertRaises(ValueError):
                self.replay([*self.votes[:i], {**judge, **changes}, *self.votes[i + 1 :]])

    def test_inputs_bound_to_original_source_and_linked_paper(self):
        def validate(inputs, pointers):
            return c.evidence(self.d, inputs, pointers, self.prior, self.registry)

        self.assertEqual(validate(self.inputs, self.pointers), self.files)
        for changes in [
            dict(raw_sha256='7' * 64),
            dict(linked_pmid='1234'),
            dict(raw_passages='100000'),
            dict(lines='0'),
        ]:
            with self.assertRaises(ValueError):
                validate([{**self.inputs[0], **changes}, *self.inputs[1:]], self.pointers)
        for changes in [dict(pointer='P999999'), dict(origin='other'), dict(line='0'), dict(pointer='sheet')]:
            with self.assertRaises(ValueError):
                validate(self.inputs, [{**self.pointers[0], **changes}, *self.pointers[1:]])

    def test_diagnostics_stay_separate_and_support_is_conjunctive(self):
        outputs = c.products(self.d)
        kept = list(csv.DictReader(StringIO(outputs['catalog/confirmed-records.csv'])))
        keys = {s.record_key(r) for r in kept}
        self.assertEqual(len(keys), len(kept))
        self.assertTrue(
            all(
                r['confirmed_fields'] == r['retained_fields'] == r['active'] == 'yes'
                and r['outcome'] == 'include'
                for r in kept
            )
        )
        for r in self.d['confirmation']:
            selected = (
                r['selection'] == c.PRIMARY
                and r['repeat'] == 'Y'
                and r['contribution'] == 'D'
                and c.EXPOSURES[r['exposure']] == r['archived_pathway']
                and r['numeric_outcomes'] != '0'
            )
            self.assertEqual(s.record_key(r) in keys, selected)
            self.assertEqual(r['confirmation'] == 'supported', not r['reason'])
        self.assertFalse(
            {'28325769', '37871218', '27707932', '34938285', 'NCT02653495'} & {r['identifier'] for r in kept}
        )
        row = next(r for r in self.d['assessments'] if r['confirmed_fields'] == 'yes')
        withdrawn = c.annotate([{**row, 'retained_fields': 'no'}], self.d['confirmation'])[0]
        self.assertEqual(withdrawn['confirmed_fields'], 'no')

    def test_only_consistent_samples_on_two_confirmed_sources(self):
        sources = self.d['host_confirmation']
        for r in sources:
            self.assertEqual(r['confirmed'], r['consistent'] if r['both'] == 'yes' else 0)
            if r['confirmed']:
                self.assertTrue(r['groups'])
                self.assertEqual((r['report_primary'], r['deposit_primary']), ('yes', 'yes'))
        test = dict(accession='GSE1', both='yes', consistent=1, confirmed=1, complete=0)
        row = dict(sample_key='GSE1:S', accession='GSE1', consistent=True, complete=False)
        self.assertTrue(c.sample_flags([row], [test])[0]['confirmed'])
        self.assertFalse(c.sample_flags([row], [{**test, 'both': 'no', 'confirmed': 0}])[0]['confirmed'])
        for rows in [[], [row, row], [{**row, 'consistent': 'False'}], [{**row, 'complete': True}]]:
            with self.assertRaises(ValueError):
                c.sample_flags(rows, [test])
