"""Synthetic linkage examples and public-only audit checks for the second host file."""

from copy import deepcopy
from importlib.util import find_spec
from io import StringIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import host_extension as x


def phase_sample(number, day, idx, screening=False):
    visit = f'day {day}' + (' (screening)' if screening else '')
    return {
        'accession': f'GSM{idx}',
        'title': f'Subject # {number}, {visit}',
        'description': f'ABX{number}_D{day}',
        'field days after vaccination': visit,
        'field antibiotic treatment': 'No',
    }


class ExtensionMetadata(unittest.TestCase):
    def test_annotation_whitelist_and_integrity(self):
        contents = """!Sample_geo_accession\tGSM1\tGSM2
!Sample_title\tA\tB
!Sample_platform_id\tGPL10558\tGPL10558
!Sample_organism_ch1\tHomo sapiens\tHomo sapiens
!Sample_characteristics_ch1\tsubject id: 12\tsubject id: 13
!Sample_characteristics_ch1\tunwanted: value\tunwanted: value
!series_matrix_table_begin
"""
        samples = x.metadata(StringIO(contents), 'GSE107990')
        self.assertEqual(
            samples[0], dict(accession='GSM1', title='A', platform='GPL10558', **{'field subject id': '12'})
        )
        for a, b in [
            ('GSM1', 'GSM2'),
            ('Homo sapiens', 'unknown'),
            ('GPL10558', 'GPL1'),
            ('A\tB', 'A'),
            ('!series_matrix_table_begin', ''),
        ]:
            with self.subTest(change=a), self.assertRaises(ValueError):
                x.metadata(StringIO(contents.replace(a, b)), 'GSE107990')

    def test_join_uses_complete_unique_keys(self):
        samples = [
            dict(accession='GSM1', title='X_nasal cells_S1', **{'field vaccine': 'arm X'}),
            dict(accession='GSM2', title='Y_nasal cells_S2', **{'field vaccine': 'arm Y'}),
        ]
        self.assertEqual(x.link_columns('GSE117580', samples, ['S2', 'S1']), {'GSM1': 'S1', 'GSM2': 'S2'})
        for names in (['S1', 'S1'], ['S2'], ['S1', 'S2', 'S3'], ['S1', 'S3']):
            with self.assertRaises(ValueError):
                x.link_columns('GSE117580', samples, names)
        for new in ('X_nasal cells_S2', 'Y_nasal cells_S1', 'X_nasal cells_S1_duplicate'):
            with self.assertRaises(ValueError):
                x.link_columns('GSE117580', [{**samples[0], 'title': new}, samples[1]], ['S1', 'S2'])
        with self.assertRaises(ValueError):
            x.link_columns('GSE211368', [dict(accession='GSM1', title='A', description='B')], ['A'])

    def test_screening_is_not_a_second_later_visit(self):
        ss = [phase_sample(1, d, i, d < 0) for i, d in enumerate((-21, 0, 1), 1)]
        ss.append(phase_sample(2, 0, 4))

        def select(rows):
            keys = x.link_columns('GSE120717', rows, [s['accession'] for s in reversed(rows)])
            return x.select('GSE120717', rows, keys)

        obs, lookup = select(ss)
        self.assertEqual(len(obs), 3)
        self.assertFalse(any(r['strict'] for r in obs))
        self.assertEqual([r['nominal_hours'] for r in obs], [-504, 0, 24])
        self.assertEqual([r['value_column'] for r in lookup], ['GSM1', 'GSM2', 'GSM3'])
        obs, _ = select(ss + [phase_sample(1, 3, 5)])
        self.assertTrue(all(r['strict'] for r in obs))
        self.assertTrue(all(r['catalog_links'] == 'P0202' and not r['report_pmid'] for r in obs))
        for item in [
            phase_sample(1, 1, 5),
            phase_sample(1, '01', 5),
            phase_sample(1, 1, 5, True),
            {**phase_sample(1, 3, 5), 'description': 'ABX4_D3'},
            {**phase_sample(1, 3, 5), 'field antibiotic treatment': 'Yes'},
        ]:
            with self.assertRaises(ValueError):
                select(ss + [item])

    def test_ordered_visit_does_not_imply_hours(self):
        ss = [{'accession': f'GSM{i}', 'field time': f'V{i}', 'field donor': 'label'} for i in range(1, 6)]
        obs, _ = x.select('GSE211368', ss, {r['accession']: r['accession'] for r in ss})
        self.assertEqual(len(obs), 5)
        self.assertTrue(
            all(r['nominal_hours'] is None and not (r['strict'] or r['reference_visit']) for r in obs)
        )
        cohort = {
            'field subject': '2',
            'field cohort': 'D',
            'field visit': '0',
            'field time point': 'Baseline',
            'title': 'Subject 2, Cohort D, visit 0',
        }
        self.assertEqual(x.visit_info('GSE223316', cohort)[3:], (None, True, False))
        with self.assertRaises(ValueError):
            x.visit_info('GSE223316', {**cohort, 'field time point': 'D1'})
        with self.assertRaises(ValueError):
            x.visit_info('GSE274606', {})

    def test_public_accounting_and_failure_modes(self):
        rows, stats = x.check_published()
        self.assertEqual(len(x.manifest()), 14)
        self.assertEqual(
            [
                sum(r[q] for r in rows)
                for q in ('sheet_rows', 'held', 'no_repeat', 'retained', 'strict_samples')
            ],
            [1839, 560, 13, 1266, 981],
        )
        cases = [
            ('GSE120717', dict(strict_samples=104)),
            ('GSE211368', dict(labels=19)),
            ('GSE107990', dict(missing_cells=671 * 20674)),
            ('GSE117580', dict(mapped_features=35166)),
            ('GSE117580', dict(strict_labels=25, strict_samples=75)),
            ('GSE223316', dict(strict_labels=27, strict_samples=81)),
            ('GSE211368', dict(missing_cells=1)),
            ('GSE211368', dict(unsupported_ids=17803)),
            ('GSE165904', dict(held=95, no_repeat=1)),
            ('GSE274606', dict(note='')),
            ('GSE107990', dict(polis_id='P9999')),
            ('GSE117580', dict(distinct_visits=0)),
        ]
        for acc, edit in cases:
            with self.subTest(acc=acc, edit=edit), self.assertRaises(ValueError):
                x.validate_audit([{**r, **edit} if r['accession'] == acc else r for r in rows], stats)
        for field in ('shared_genes', 'union_genes', 'samples', 'series'):
            with self.assertRaises(ValueError):
                x.validate_audit(rows, {**stats, field: 0})
        with self.assertRaises(ValueError):
            x.validate_audit(rows[:-1], stats)

    def test_references_do_not_grant_study_membership(self):
        d = x.catalog()
        public = d['host_extension']
        edges = {(r['accession'], r['target_id']): r for r in d['extension_links']}
        self.assertEqual(len(public), 9)
        self.assertEqual(len(edges), len(d['extension_links']))
        self.assertEqual(sum(r['citation'] == 'yes' for r in edges.values()), 11)
        self.assertTrue(all(r['reuse'] == 'Undetermined' for r in public))
        self.assertEqual(edges['GSE274606', '37665976']['title_match'], 'matching title')
        self.assertEqual(edges['GSE274606', '37665976']['citation'], 'no')
        self.assertEqual(edges['GSE211368', 'GSE211560']['accession_in_report'], '')
        self.assertEqual(edges['GSE107990', '30726743']['accession_in_report'], 'not assessed')
        self.assertEqual(edges['GSE117580', '30374129']['accession_in_report'], 'not assessed')
        self.assertEqual(edges['GSE107990', '30405641']['shared_registrations'], ['NCT03266237'])
        self.assertEqual(edges['GSE120717', 'GSE120718']['shared_accessions'], ['GSE120719'])
        self.assertNotIn('received', x.EDGES)
        with self.assertRaisesRegex(ValueError, 'original comparison'):
            x.links({**d, 'denominators': []}, x.check_published()[0])
        source = deepcopy(next(r for r in d['assessments'] if r['identifier'] == 'GSE107990'))
        source.update(active='no', confirmed_fields='no', retained_fields='no')
        changed = {
            **d,
            'assessments': [source if r['identifier'] == 'GSE107990' else r for r in d['assessments']],
        }
        revised, _ = x.links(changed, x.check_published()[0])
        self.assertEqual(revised[0]['record_check'], 'earlier decision withdrawn')

    @unittest.skipUnless(find_spec('openpyxl') and find_spec('pandas'), 'Optional host-data environment')
    def test_excel_rows_beyond_declared_cell_and_gene_agreement(self):
        def cell(v, kind='s'):
            return SimpleNamespace(value=v, data_type=kind)

        head = [cell(v) for v in (*x.HEADER, 'A', 'B')]

        def record(feature, gene):
            return [cell(v) for v in [feature, feature, 'X', gene, *([''] * 6)]] + [
                cell(1, 'n'),
                cell(2, 'n'),
            ]

        good = record('ENSG1', '5')

        def read(rows):
            book = MagicMock()
            sheet = MagicMock()
            sheet.iter_rows.return_value = iter(rows)
            book.worksheets = [sheet]
            with patch('openpyxl.load_workbook', return_value=book):
                try:
                    return x.excel_frame(Path('dummy.xlsx'), {'Ensembl': {'ENSG1': '5', 'ENSG2': '6'}})
                finally:
                    sheet.reset_dimensions.assert_called_once()
                    book.close.assert_called_once()

        frame, excluded = read([head, good, record('ENSG2', '5'), record('ENSG3', '7')])
        self.assertEqual((frame.index.tolist(), frame.columns.tolist(), excluded), (['ENSG1'], ['A', 'B'], 2))
        for bad in [
            [head, good, good],
            [head, good[:-1]],
            [head, good[:-1] + [cell('X', 'e')]],
            [head, good[:-1] + [cell(3, 'f')]],
            [head[:-1] + [cell('B', 'f')], good],
            [head, good[:-1] + [cell(float('inf'), 'n')]],
        ]:
            with self.assertRaises(ValueError):
                read(bad)
