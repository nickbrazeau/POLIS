"""The unified listing export must preserve exposure, source and count units."""

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog, indexed
import host_inventory as files


class HostInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.rows = cls.d['host_inventory']
        cls.sources = indexed(cls.rows, 'accession')

    def test_complete_union_with_no_duplicate_resources(self):
        self.assertEqual(len(self.sources), 38)
        old = {r['accession'] for r in self.d['host_sources']}
        extension = {r['accession'] for r in self.d['host_extension']}
        public = {r['accession'] for r in self.d['collation']}
        confirmed = {
            r['identifier']
            for r in self.d['assessments']
            if r['confirmed_fields'] == 'yes' and r['database'] not in ('PubMed', 'ClinicalTrials.gov')
        }
        self.assertEqual(self.sources.keys(), old | extension | public | confirmed)
        self.assertEqual(self.rows, files.build(self.d))
        self.assertTrue(all(tuple(r) == files.COLUMNS for r in self.rows))
        self.assertNotIn('sample_key', files.COLUMNS)
        self.assertNotIn('source_sample', files.COLUMNS)
        self.assertNotIn('exposed', files.COLUMNS)

    def test_counts_and_unassessed_values_are_distinct(self):
        groups = {
            name: [r for r in self.rows if r['local_file'] == name]
            for name in (files.FIRST, files.EXTRA, files.HELD)
        }
        self.assertEqual([len(v) for v in groups.values()], [13, 6, 19])
        for name, kept, strict in ((files.FIRST, 4275, 4101), (files.EXTRA, 1266, 981)):
            self.assertEqual(sum(r['retained'] for r in groups[name]), kept)
            self.assertEqual(sum(r['strict_samples'] for r in groups[name]), strict)
        self.assertEqual(sum(r['confirmed'] for r in groups[files.FIRST]), 417)
        self.assertEqual(sum(r['consistent'] for r in groups[files.FIRST]), 1581)
        self.assertEqual(sum(r['complete'] for r in groups[files.FIRST]), 0)
        for r in groups[files.EXTRA] + groups[files.HELD]:
            self.assertIsNone(r['confirmed'])
            self.assertIsNone(r['complete'])
            self.assertEqual(r['comparison'], files.NOT_CHECKED)
        for r in groups[files.HELD]:
            self.assertEqual(r['retained'], 0)
            self.assertTrue(r['note'])
            self.assertIsNone(r['labels'])
        self.assertEqual(self.sources['GSE230494']['strict_labels'], 0)
        self.assertIsNone(self.sources['GSE299820']['sheet_rows'])
        self.assertEqual(self.sources['GSE195793']['sheet_rows'], 361)
        self.assertEqual(self.sources['GSE73072']['confirmed'], 0)
        self.assertEqual(
            {r['accession'] for r in self.rows if r['comparison'] == files.MATCHED},
            {'E-MTAB-13038', 'GSE217770'},
        )

    def test_deposit_and_report_have_separate_evidence(self):
        self.assertEqual(self.sources['GSE118223']['record_check'], 'diagnostic only')
        self.assertEqual(self.sources['GSE118223']['record_pathway'], '')
        self.assertEqual(self.sources['GSE118223']['report_pathway'], 'infection')
        self.assertEqual(self.sources['GSE118223']['confirmed_groups'], [])
        self.assertEqual(self.sources['GSE61754']['group_check'], 'different pathway')
        self.assertEqual(self.sources['E-MTAB-13041']['study_ids'], ['P0008', 'P0012'])
        self.assertFalse(self.sources['GSE107990']['named_report'])
        self.assertEqual(len(self.sources['GSE107990']['cited_pmids']), 3)
        self.assertEqual(self.sources['FR-FCM-Z2NZ']['access_evidence'], 'Metadata unconfirmed')
        self.assertEqual(self.sources['EGAD50000000956']['listed_access'], 'Managed')
        self.assertNotIn('Yes', {r['analysis'] for r in self.rows})
        self.assertNotIn('Yes', {r['redistribution'] for r in self.rows})

    def test_reject_false_matches_and_inverted_nested_counts(self):
        for key, change in [
            ('host_sources', dict(retained=3)),
            ('host_sources', dict(study_ids=['P0100'])),
            ('host_confirmation', dict(report_pmid='99999999')),
            ('host_confirmation', dict(confirmed=25000)),
            ('host_confirmation', dict(groups=['P0100'])),
            ('host_extension', dict(polis_id='P0003')),
        ]:
            rows = list(self.d[key])
            rows[0] = {**rows[0], **change}
            with self.subTest(key=key, change=change), self.assertRaises(ValueError):
                files.build({**self.d, key: rows})
