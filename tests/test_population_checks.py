"""Checks of independent source readings, study denominators and follow-up boundaries."""

from collections import Counter
from copy import deepcopy
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import population_checks as audit
from catalog import catalog, indexed
from screening import as_csv


class PopulationChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog()
        cls.rows = indexed(cls.data['population_checks'], 'claim_id')

    def test_all_original_answers_and_rechecks_are_separate(self):
        rows = self.rows.values()
        self.assertEqual(len(rows), 107)
        self.assertEqual(
            Counter(r['first_result'] for r in rows), {'matched': 94, 'different': 1, 'unresolved': 12}
        )
        self.assertEqual(
            Counter(r['finding'] for r in rows),
            {'supported initially': 94, 'supported on follow-up': 9, 'reclassified': 3, 'unresolved': 1},
        )
        self.assertEqual({r['claim_id'] for r in rows if r['initial_judge']}, {'C041', 'C080'})
        self.assertEqual(
            {r['claim_id'] for r in rows if r['finding'] == 'reclassified'}, {'C019', 'C032', 'C053'}
        )
        for r in rows:
            self.assertEqual(bool(r['follow_up_1']), r['first_result'] != 'matched')
            self.assertEqual(bool(r['follow_up_2']), bool(r['follow_up_1']))
        self.assertEqual(self.rows['C032']['initial_1'], '61')
        self.assertEqual(self.rows['C032']['follow_up_2'], '65')
        self.assertEqual(self.rows['C083']['people'], '61')
        self.assertEqual(self.rows['C041']['finding'], 'unresolved')
        self.assertIn('33', self.rows['C041']['interpretation'])
        self.assertIn('30', self.rows['C041']['interpretation'])

    def bad(self, name, fields, mutate):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'history'
            shutil.copytree(audit.BASE, path)
            rows = audit.read(path / name, fields)
            mutate(rows)
            (path / name).write_text(as_csv(fields, rows), encoding='utf-8')
            with self.assertRaises(ValueError):
                audit.reconcile(self.data, path)

    def test_no_unreviewed_claim_silent_tie_or_false_adjudication(self):
        def remove_judge(rows):
            rows[:] = [r for r in rows if r['reviewer'] != 'AI-C3']

        def add_judge(rows):
            rows.append(dict(rows[0], reviewer='AI-C3', role='adjudicator'))

        for change in (
            remove_judge,
            add_judge,
            lambda r: r.pop(0),
            lambda r: r.append(r[0]),
            lambda r: r.pop(),
        ):
            with self.subTest(change=change):
                self.bad('votes.csv', audit.VOTES, change)

    def test_invalid_citation_date_unsupported_counts_and_roles(self):
        for update in (
            dict(lines='L10000'),
            dict(lines='L1|L1'),
            dict(lines=''),
            dict(assessed_on='2025-12-25'),
            dict(assessed_on='2026-12-27'),
            dict(role='adjudicator'),
            dict(reviewer='AI-A1'),
            dict(basis='Estimated'),
            dict(value='0'),
            dict(value='18'),
            dict(finding='unclear'),
            dict(method='sum'),
        ):
            with self.subTest(update=update):
                self.bad('votes.csv', audit.VOTES, lambda r: r[0].update(update))

    def test_identity_migration_accepts_only_documented_changes(self):
        from audit_frame import original_labels, frozen

        # The standalone snapshot has count identifiers and amounts but no group labels.
        previous = {r['claim_id']: r['people'] for r in frozen()['counts']}
        self.assertEqual(
            previous, {r['claim_id']: r['people'] for r in self.data['counts'] if r['claim_id'] in previous}
        )
        restored = indexed(original_labels(self.data)['counts'], 'claim_id')
        self.assertEqual(restored['C019']['population'], 'Analyzed')
        self.assertEqual(restored['C053']['population'], 'Challenged')
        edited = {**self.data, 'counts': deepcopy(self.data['counts'])}
        indexed(edited['counts'], 'claim_id')['C053']['population'] = 'Enrolled'
        with self.assertRaisesRegex(ValueError, 'changed population'):
            original_labels(edited)

    def test_packet_integrity(self):
        for update in (
            dict(sha256='short'),
            dict(passages='0'),
            dict(source_url='file:///local'),
            dict(question=''),
            dict(claim_id='C000'),
            dict(round='third'),
        ):
            with self.subTest(update=update):
                self.bad('evidence.csv', audit.EVIDENCE, lambda r: r[0].update(update))
        self.bad('checked.csv', audit.CHECKED, lambda r: r.pop())

    def test_modified_source_definition_or_count_cannot_inherit_check(self):
        for update in (
            dict(definition='Different analysis'),
            dict(locator='Unrelated group'),
            dict(study_ids=['P0099']),
            dict(people=45),
            dict(population='Enrolled'),
        ):
            with self.subTest(update=update):
                edited = {'counts': deepcopy(self.data['counts']), 'snapshot': self.data['snapshot']}
                edited['counts'][0].update(update)
                with self.assertRaises(ValueError):
                    audit.reconcile(edited)
