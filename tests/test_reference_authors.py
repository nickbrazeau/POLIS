"""Publication identity and attribution must survive a complete offline rebuild."""

import csv
from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import load_data
import reference_authors as references


def read(name):
    with (ROOT / 'catalog' / (name + '.csv')).open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


class ReferenceAttribution(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data = load_data()
        cls.data = {key: data[key] for key in ('bibliography', 'other_references', 'sources')}
        cls.records, cls.lookup = references.directory(cls.data)
        cls.rows = {r['record']: r for r in read('study-references')}

    def test_every_reference_has_an_explained_credit_and_correct_identifier(self):
        self.assertEqual(set(self.records), set(self.rows))
        self.assertEqual(len(self.rows), len(read('study-references')))
        for key, r in self.rows.items():
            self.assertEqual(r['authors'], self.records[key]['authors'] or '')
            self.assertEqual(r['citation'], references.citation(self.records[key]))
            if not r['authors']:
                self.assertTrue(r['byline_note'])
        for r in read('all-records'):
            if r['url'].startswith('https://pubmed.ncbi.nlm.nih.gov/'):
                paper = self.rows['MED:' + r['url'].split('/')[-2]]
                self.assertIn(r['polis_id'], paper['polis_ids'].split('|'))
        self.assertEqual(self.lookup['LIU'], self.lookup['PMID26801061'])
        self.assertNotIn('BAR-ARCHIVE', self.lookup)
        self.assertNotIn('HCT-DATA', self.lookup)
        self.assertNotIn('GEO-D', self.lookup)

    def test_preserves_order_group_credits_and_version_specific_names(self):
        paper = self.rows['MED:26801061']
        self.assertEqual(paper['citation'], 'Liu et al. (2016)')
        self.assertEqual(paper['authors'].split('|'), [
            'Tzu-Yu Liu', 'Thomas Burke', 'Lawrence P Park', 'Christopher W Woods',
            'Aimee K Zaas', 'Geoffrey S Ginsburg', 'Alfred O Hero',
        ])
        self.assertIn('MRC Advisory Group', self.rows['MED:6378239']['authors'])
        self.assertIn('group', self.rows['MED:6378239']['byline_note'])
        self.assertEqual(self.rows['MED:31120522']['authors'], '')
        self.assertEqual(self.rows['PPR:PPR315355']['doi'], '10.21203/rs.3.rs-438662/v1')
        self.assertEqual(len(self.rows['PPR:PPR315355']['authors'].split('|')), 34)
        self.assertNotEqual(self.rows['PPR:PPR315355']['url'], self.rows['MED:34252919']['url'])
        self.assertEqual(self.rows['ETD:8623hz37b']['authors'], 'Sabrina Rachel Williams')

    def test_consistent_roles_and_positions(self):
        for r in read('study-index'):
            labels = r['source_citations'].split('|')
            keys = r['source_ids'].split('|')
            self.assertEqual(labels, [references.citation(self.lookup[k]) if k in self.lookup else ''
                                      for k in keys])
        links = references.series_links(read)
        self.assertEqual(set(links), {r['accession'] for r in read('rna-series')})
        self.assertIn(('34174187', 'Study report'), links['GSE102012'])
        self.assertIn(('34174187', 'Secondary analysis'), links['GSE120717'])
        self.assertEqual(links['GSE120717'][0], ('31491384', 'Study report'))
        self.assertTrue(all(role.endswith('set aside') for _, role in links['GSE211368']))
        self.assertTrue(links['GSE117580'][0][1].endswith('unresolved inclusion'))

    def test_withdrawn_decisions_preserve_citations_without_restoring_old_roles(self):
        def revised(name):
            rows = read(name)
            for row in rows:
                if name == 'host-sources' and row['accession'] == 'GSE73072':
                    row['report_decision'] = 'superseded'
                if name == 'host-extension-links' and row['target_id'] in ('30405641', '34471863'):
                    row['target_check'] = 'earlier decision withdrawn'
            return rows

        links = references.series_links(revised)
        self.assertEqual(dict(links['GSE73072'])['26801061'], 'Report link · earlier decision withdrawn')
        for pmid in ('30405641', '34471863'):
            self.assertEqual(dict(links['GSE107990'])[pmid], 'GEO citation · earlier decision withdrawn')
        self.assertEqual(dict(links['GSE107990'])['30726743'], 'GEO citation · outside full review')

    def test_wrong_pmid_and_missing_or_reordered_authors_fail_closed(self):
        for field, bad in [('source_keys', ['PMID123']), ('authors', ''), ('authors', 'Other|Tzu-Yu Liu')]:
            with self.subTest(field=field, bad=bad):
                data = deepcopy(self.data)
                row = next(r for r in data['bibliography'] if r['pmid'] == '26801061')
                row[field] = bad
                with self.assertRaises(ValueError):
                    references.directory(data)


if __name__ == '__main__':
    unittest.main()
