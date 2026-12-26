"""Offline checks of sample linkage and aggregate host matrix accounting. Examples are synthetic."""

from copy import deepcopy
import gzip
from io import StringIO, BytesIO
from pathlib import Path
import sys
import tarfile
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import host_data as h

try:
    import pandas as pd
    import numpy as np
except ImportError:
    pd = np = None


def observations(values, excluded=()):
    rows = [
        {'accession': str(i), 'field label': who, 'field time': visit, 'field group': group}
        for i, (who, visit, group) in enumerate(values)
    ]
    rule = dict(
        person='field label',
        visit='field time',
        arm_field='field group',
        subset='',
        reference='Day 0',
        follow_up='Day 1|Day 2|Day 3',
    )
    rule.update(h.sheets.count(rows, rule))
    cols = {r['accession']: r['accession'] for r in rows}
    return h.select('GSE61754', rows, rule, cols, set(cols) - set(excluded), ['P0005'], '1', 'Challenge')


class HostMetadata(unittest.TestCase):
    def test_source_groups_include_later_assignments_and_preserve_multiple_parents(self):
        _, studies = h.selection_tables()
        self.assertEqual(studies['GSE102012']['study_ids'], ['P0101'])
        self.assertEqual(studies['GSE217770']['study_ids'], ['P0102'])
        self.assertEqual(studies['GSE118223']['study_ids'], ['P0014', 'P0015'])
        self.assertIs(studies['GSE253685'], studies['GSE253686'])
        self.assertIsNot(studies['E-MTAB-13038'], studies['E-MTAB-13041'])
        self.assertEqual(studies['E-MTAB-13038']['study_ids'], ['P0012'])
        self.assertEqual(studies['E-MTAB-13041']['study_ids'], ['P0008', 'P0012'])
        rows = list({r['pmid']: r for r in studies.values()}.values())
        for bad in [rows + [rows[0]], [{**r, 'study_ids': []} for r in rows]]:
            with self.assertRaises(ValueError):
                h.selection_tables({'reading_list': bad})

    def test_nominal_units(self):
        for label in ('Baseline', 'Pre-challenge'):
            self.assertIsNone(h.nominal_hours(label))
        for name, hrs in [
            ('hour -21', -21),
            ('SD -1', -24),
            ('Day0', 0),
            ('28', 672),
            ('24h', 24),
            ('D30', 720),
            ('3d_post_vaccine', 72),
            ('12 hours post-challenge', 12),
        ]:
            self.assertEqual(h.nominal_hours(name), hrs)
        with self.assertRaises(ValueError):
            h.nominal_hours('Visit 7')

    def test_annotation_length_and_omissions(self):
        header = '!Sample_geo_accession\tGSM1\tGSM2\n'
        end = '!series_matrix_table_begin\n'
        rows = h.geo_metadata(StringIO(header + '!Sample_characteristics_ch1\tage: 19\tage: 30\n' + end))
        self.assertEqual(rows, [{'accession': 'GSM1'}, {'accession': 'GSM2'}])
        for bad in (header + '!Sample_title\tone\n' + end, header.replace('GSM2', 'GSM1') + end, header):
            with self.assertRaises(ValueError):
                h.geo_metadata(StringIO(bad))

    def test_explicit_column_order_and_quarantine(self):
        samples = [
            {'accession': str(i), 'title': f'Example [P{code}]'}
            for i, code in enumerate(['1-1', '1-2', '2-1', '2-2'])
        ]
        cols = ['P02-1', 'P02-2', 'P01-1', 'P01-3']
        self.assertEqual(h.column_keys('GSE217770', samples, cols), {'2': 'P02-1', '3': 'P02-2'})
        for bad in (cols[:-1], cols[:3] + ['P1-1'], cols[:3] + ['P9-1']):
            with self.assertRaises(ValueError):
                h.column_keys('GSE217770', samples, bad)
        with self.assertRaises(ValueError):
            h.column_keys('GSE90732', samples, ['0', '1', '2', '4'])

    def test_qc_precedes_repeat_and_group_filter_is_per_label(self):
        items = [
            ('A', 'Day 0', 'a'),
            ('A', 'Day 1', 'a'),
            ('B', 'Day 0', 'a'),
            ('B', 'Day 2', 'b'),
            ('C', 'Day 0', 'c'),
            ('C', 'Day 1', 'c'),
            ('C', 'Day 2', 'c'),
            ('D', 'Day 1', 'a'),
            ('D', 'Day 1', 'a'),
        ]
        obs, links, order, totals = observations(items, ['1'])
        self.assertEqual(order, ['4', '5', '6'])
        self.assertEqual([x['value_column'] for x in links], order)
        self.assertTrue(all(o['strict'] for o in obs))
        self.assertEqual(
            [totals[k] for k in ('empty', 'no_repeat', 'unresolved_group', 'retained')], [1, 3, 2, 3]
        )
        self.assertEqual(len(set(o['label_key'] for o in obs)), 1)

    def test_replicates_preserved_without_creating_visits(self):
        obs, _, _, totals = observations(
            [('A', day, 'control') for day in ('Day 0', 'Day 1', 'Day 1', 'Day 2')]
        )
        self.assertEqual((totals['retained'], totals['replicate_excess'], totals['label_visits']), (4, 1, 3))
        self.assertEqual(sum(o['replicate'] for o in obs), 2)
        self.assertFalse(any(o['strict'] for o in obs))

    def test_gene_identifiers_only(self):
        matches = h.distinct_mapping([('ENSG4', '2'), ('ENSG4', '2'), ('ENSG5', '3'), ('ENSG5', '4')])
        self.assertEqual(matches, {'ENSG4': '2'})
        for feature, expected in [('ENSG4.5', '2'), ('ENSG4_PAR_Y', None), ('ENSG5', None), ('other', None)]:
            self.assertEqual(h.gene_for(feature, 'Ensembl', {'Ensembl': matches}), expected)

    def test_source_integrity(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'example'
            p.write_bytes(b'123')
            row = {'bytes': '3', 'sha256': h.digest(p)}
            h.check_source(p, row)
            p.write_bytes(b'124')
            with self.assertRaises(ValueError):
                h.check_source(p, row)
        with self.assertRaises(ValueError):
            h.private(ROOT / 'catalog' / 'measurements')

    def test_host_audit_and_mutations(self):
        qc, stats = h.check_published()
        rules, _ = h.selection_tables()
        self.assertEqual(stats['series'], 13)
        self.assertEqual(set(r['directory'] for r in h.manifest()), set(h.SPECS) | {'platforms'})
        for field in ('sheet_rows', 'retained', 'unlinked', 'genes', 'strict_labels', 'replicate_excess'):
            bad = deepcopy(qc)
            bad[0][field] = '123456'
            with self.assertRaises(ValueError):
                h.validate_audit(bad, stats, rules)
        for field in ('shared_genes', 'union_genes', 'series', 'samples'):
            with self.assertRaises(ValueError):
                h.validate_audit(qc, {**stats, field: 0}, rules)


@unittest.skipUnless(pd is not None, 'Optional host-data environment')
class HostMatrix(unittest.TestCase):
    def test_median_and_missingness(self):
        f = h.matrix(StringIO('probe\tx\ty\na\t2\tNULL\nb\t4\t0\nc\tNULL\t1\n'))
        result, n = h.by_gene(f, 'test', {'test': {'a': '1', 'b': '1', 'c': '2'}})
        self.assertEqual(n, 3)
        self.assertEqual(result.loc['1'].tolist(), [3, 0])
        self.assertTrue(np.isnan(result.loc['2', 'x']))
        with self.assertRaises(ValueError):
            h.matrix(StringIO('probe\tx\tx\na\t2\t4\n'))
        with self.assertRaises(ValueError):
            h.matrix(StringIO('probe\tx\ty\na\t2\t4\na\t3\t4\n'))

    def test_ambiguous_rna_mapping(self):
        f = h.matrix(StringIO('x\ty\nENSG1\t1\t2\nENSG2\t3\t4\nENSG3\t5\t6\n'), implicit_id=True)
        out, n = h.by_gene(f, 'Ensembl', {'Ensembl': {'ENSG1': '9', 'ENSG2': '9', 'ENSG3': '7'}})
        self.assertEqual((list(out.index), n), (['7'], 1))

    def test_no_archive_paths_or_symlinks(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp) / 'inputs.tar'
            raw = gzip.compress(b'col\nENSG1\t2\n')
            for name, kind in (('../GSM1_0.gz', tarfile.REGTYPE), ('GSM1_0.gz', tarfile.SYMTYPE)):
                with tarfile.open(p, 'w') as f:
                    x = tarfile.TarInfo(name)
                    x.type = kind
                    x.size = len(raw)
                    f.addfile(x, BytesIO(raw))
                with self.assertRaises(ValueError):
                    h.sample_archive(p)
