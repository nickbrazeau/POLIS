"""Synthetic tests of migration and metadata prompts. They supply no screening judgments."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import audit_migration as migration
import audit_terms as terms


class Migration(unittest.TestCase):
    def test_ordinal_mapping_only_for_legacy_tables(self):
        old = 'study_ids,people\nA,2\nB,3\n'
        new = (
            'claim_id,study_ids,people,basis\nC002,B,4,Observed\nC001,A,2,Observed\nC003,A,5,Observed\n'
        )
        result = list(migration.compare('counts', old, new, legacy=True))
        self.assertEqual([r['status'] for r in result], ['unchanged', 'changed', 'added'])
        self.assertEqual(result[0]['amended_row'], 3)
        self.assertEqual(result[0]['added_fields'], 'basis|claim_id')
        self.assertEqual(result[1]['changed_fields'], 'people')
        with self.assertRaisesRegex(ValueError, 'assignment'):
            list(migration.compare('counts', old, new.replace('C001,A', 'C001,C'), legacy=True))
        with self.assertRaisesRegex(ValueError, 'primary key'):
            list(migration.compare('counts', old, new, legacy=False))

    def test_removal_and_duplicate_keys(self):
        old = 'polis_id,field\nA,x\nB,y\n'
        result = list(migration.compare('studies', old, 'polis_id\nB\n', legacy=False))
        self.assertEqual([r['status'] for r in result], ['removed', 'unchanged'])
        self.assertEqual(result[1]['removed_fields'], 'field')
        with self.assertRaisesRegex(ValueError, 'repeated key'):
            migration.table(old + 'B,z\n', 'studies')
        with self.assertRaisesRegex(ValueError, 'commit ID'):
            migration.original('main', 'counts')


class MetadataPrompts(unittest.TestCase):
    def setUp(self):
        self.d = {
            'snapshot': {'reviewed_utc': '2026-12-22'},
            'bibliography': [{'pmid': '12'}],
            'trials': [{'trial_id': 'NCT001', 'study_ids': ['A']}],
            'releases': [{'repository': 'GEO', 'accession': 'GSE1', 'study_ids': ['A']}],
            'geo': [{'accession': 'GSE1'}],
            'studies': [
                dict(
                    polis_id='A',
                    subtype=['H1N1'],
                    modalities=['Clinical', 'Cytokines'],
                    source_ids=['PMID12'],
                )
            ],
        }
        template = dict(title='', summary='', retrieved_utc='2026-12-21T12:00:00Z')
        cache = {
            ('PubMed', '12'): dict(template, summary='Background mentions cytokines.'),
            ('ClinicalTrials.gov', 'NCT001'): dict(template, title='H1N1'),
            ('GEO DataSets', 'GSE1'): dict(template, title='Microarray'),
        }
        self.rows = list(terms.collect(self.d, cache))

    def test_preserve_disagreements_and_separate_locations(self):
        before = deepcopy(self.d)
        work = {r['label']: r for r in terms.worklist(self.d, self.rows)}
        self.assertEqual(self.d, before)
        self.assertEqual(work['H1N1']['title_locations'], 'NCT001')
        self.assertEqual(work['Cytokines']['summary_locations'], 'PMID12')
        self.assertEqual(work['Clinical']['status'], 'check tag in full source')
        self.assertEqual(work['Microarray']['status'], 'check unlisted term')
        self.assertNotIn('Background', str(work))
        self.assertEqual(terms.terms('microarrayed'), '')
        self.assertIn('Single-cell RNA', terms.terms('single–cell RNA'))

    def test_reject_incomplete_duplicated_and_impossible_observations(self):
        changes = [self.rows[1:], self.rows + self.rows[:1]]
        for field, value in [
            ('summary_available', '0'),
            ('checked_on', '2027-01-01'),
            ('title_terms', 'unknown'),
        ]:
            changes.append([{**self.rows[0], field: value}, *self.rows[1:]])
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ValueError):
                terms.validated(change, self.d)


if __name__ == '__main__':
    unittest.main()
