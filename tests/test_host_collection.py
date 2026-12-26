"""Check exact conservation of source metadata, missingness and publication boundaries."""

from copy import deepcopy
import csv
import io
import os
from importlib.util import find_spec
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import host_collection as hc
from catalog import catalog
import phases
import supplementary_review as sr


class HostCollection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        state = sr.sources.verify(cls.d, sr.screening.reconcile(cls.d)[0])
        decisions, _ = sr.published(cls.d, state)
        cls.reviews, _ = phases.published(cls.d, state, decisions)
        cls.stats = hc.check_published(cls.d, cls.reviews)

    def test_counts_stay_separate(self):
        x = self.stats
        self.assertEqual(
            (x['series'], x['samples'], x['union_genes'], x['shared_genes']), (19, 5541, 38227, 6730)
        )
        self.assertEqual(x['cells'], 211815807)
        self.assertEqual(
            (x['recorded_cells'], x['missing_in_source'], x['structural_absences']),
            (94183635, 2892888, 114739284),
        )
        self.assertEqual(x['cells'], x['recorded_cells'] + x['missing_in_source'] + x['structural_absences'])
        self.assertEqual(x['rows_by_source_file'], {'First file': 4275, 'Vaccine supplement': 1266})
        self.assertEqual(x['rows_by_group'], {'controlled infection group': 3179, 'vaccination group': 2362})
        self.assertEqual((x['paired_support'], x['paired_not_assessed'], x['six_domains']), (417, 1266, 0))
        self.assertEqual(x['paired_and_both_infection_records'], 0)
        self.assertEqual(x['no_numeric_time'], 271)
        self.assertFalse(any(k.startswith('person') for k in x))

    def test_aggregate_mutations(self):
        for field in (
            'paired_support',
            'six_domains',
            'paired_not_assessed',
            'paired_and_both_infection_records',
            'shared_genes',
            'union_genes',
            'cells',
            'recorded_cells',
            'missing_in_source',
            'structural_absences',
            'series',
            'samples',
        ):
            corrupt = dict(self.stats)
            corrupt[field] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                hc.validate_coverage(corrupt, self.d, self.reviews)
        for field in (
            'rows_by_group',
            'rows_by_source_file',
            'genes_by_number_of_series',
            'genes_by_component_counts',
            'unaligned_by_series',
        ):
            corrupt = deepcopy(self.stats)
            corrupt[field][next(iter(corrupt[field]))] += 1
            with self.subTest(field=field), self.assertRaises(ValueError):
                hc.validate_coverage(corrupt, self.d, self.reviews)
        with self.assertRaises(ValueError):
            hc.validate_coverage(dict(self.stats, no_numeric_time=-1), self.d, self.reviews)

    def test_joint_distribution_requires_both_inputs(self):
        x = deepcopy(self.stats)
        bins = x['genes_by_component_counts']
        bins['12+6'] -= 1
        bins['13+5'] += 1
        with self.assertRaisesRegex(ValueError, 'joint histogram'):
            hc.validate_coverage(x, self.d, self.reviews)
        for change in (
            dict(unaudited_key='extra'),
            dict(series=True),
            dict(shared_genes=2.5),
            dict(unaligned_by_series={'unknown': 271}),
        ):
            with self.assertRaises(ValueError):
                hc.validate_coverage(dict(self.stats, **change), self.d, self.reviews)

    def test_private_crosswalk_scoped_to_study_within_series(self):
        s = dict(accession='T', sample_key='T:S00001', label_key='T:L0001', catalog_links='P0001')
        r = dict(sample_key=s['sample_key'], source_sample='a', value_column='c1', local_label='L')
        t = dict(s, sample_key='T:S00002')
        u = dict(r, sample_key=t['sample_key'], source_sample='b', value_column='c2')
        hc.verify_map([s, t], [r, u])
        hc.verify_map([s, dict(t, catalog_links='P0002', label_key='T:L0002')], [r, u])
        for left, right in [
            (dict(t, catalog_links='P0002'), u),
            (dict(t, label_key='T:L0002'), u),
            (t, dict(u, value_column='c1')),
            (t, dict(u, source_sample='a')),
            (t, dict(u, sample_key='third')),
            (t, dict(u, local_label='other')),
        ]:
            with self.assertRaises(ValueError):
                hc.verify_map([s, left], [r, right])
        with self.assertRaises(ValueError):
            hc.verify_map([s, t], [r])

    def test_invalid_label_flags_numeric_times(self):
        record = dict.fromkeys(hc.host.SAMPLES, 'test')
        record.update(
            sample_key='T:S00001',
            label_key='T:L0001',
            accession='T',
            group_code='G01',
            nominal_hours='0',
            reference_visit=True,
            replicate=False,
            strict=True,
        )
        with TemporaryDirectory() as folder:
            src = Path(folder) / 'samples.csv'

            def read(**kwargs):
                src.write_text(hc.as_csv(hc.host.SAMPLES, [dict(record, **kwargs)]), encoding='utf-8')
                return hc.typed_records(src)[0]

            self.assertEqual(read()['nominal_hours'], 0)
            self.assertIsNone(read(nominal_hours='')['nominal_hours'])
            for change in (
                dict(nominal_hours='inf'),
                dict(nominal_hours='nan'),
                dict(nominal_hours='bad'),
                dict(label_key='T:submitted'),
                dict(sample_key='T:S00002'),
                dict(label_key='T:L0000'),
                dict(group_code='original'),
                dict(strict='yes'),
                dict(visit=''),
            ):
                with self.assertRaises(ValueError):
                    read(**change)
        a = dict(
            accession='GSE107990',
            reference_event=hc.extra.SOURCES['GSE107990'][-1],
            visit='Day 0',
            reference_visit=True,
            nominal_hours=0,
        )
        hc.check_references([a], True)
        with self.assertRaises(ValueError):
            hc.check_references([dict(a, reference_visit=False)], True)

    def test_an_incomplete_or_unsafe_directory_fails(self):
        with TemporaryDirectory() as location:
            base = Path(location)
            data = base / 'matrix.txt'
            manifest = base / 'SHA256SUMS'
            data.write_bytes(b'example')
            line = hc.host.digest(data) + '  matrix.txt\n'
            manifest.write_text(line, encoding='utf-8')
            for f in (data, manifest):
                f.chmod(0o600)
            if os.name == 'posix':
                data.chmod(0o644)
                with self.assertRaisesRegex(ValueError, 'permissions'):
                    hc.verify_folder(base, ['matrix.txt'])
                data.chmod(0o600)
            self.assertEqual(hc.verify_folder(base, ['matrix.txt'])['matrix.txt'], hc.host.digest(data))
            for corrupt in (
                line * 2,
                line.replace('matrix.txt', '../matrix.txt'),
                line.replace('matrix.txt', '/matrix.txt'),
                line[:63] + '  matrix.txt\n',
            ):
                manifest.write_text(corrupt, encoding='utf-8')
                with self.assertRaises(ValueError):
                    hc.verify_folder(base, ['matrix.txt'])
            manifest.write_text(line, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'extra files'):
                hc.verify_folder(base, ['missing.csv'])
            data.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'Changed local'):
                hc.verify_folder(base, ['matrix.txt'])
            (base / 'alias').symlink_to(data)
            with self.assertRaisesRegex(ValueError, 'file link'):
                hc.verify_folder(base, ['matrix.txt'])

    def test_public_files_are_aggregate_only(self):
        self.assertEqual(
            sorted(x.name for x in hc.BASE.iterdir() if not x.name.startswith('.')), ['coverage.json']
        )
        archive = json.loads((hc.BASE / 'coverage.json').read_text(encoding='utf-8'))
        derived = hc.evidence_counts(self.d, self.reviews)
        self.assertFalse(set(archive) & set(derived))
        self.assertEqual(self.stats, {**archive, **derived})
        public = hc.products(self.d, self.reviews, self.stats)
        self.assertEqual(self.stats, json.loads(public['catalog/host-coverage.json']))
        rows = list(csv.DictReader(io.StringIO(public['catalog/host-collection.csv'])))
        self.assertEqual(len(rows), 19)
        self.assertEqual(sum(x['paired_support'] == '' and x['six_domains'] == '' for x in rows), 6)
        self.assertFalse(
            set(rows[0]).intersection({'local_label', 'sample_key', 'value_column', 'label_key'})
        )
        with self.assertRaisesRegex(ValueError, 'keep reviewer text'):
            hc.private(ROOT / 'catalog' / 'personal')


@unittest.skipUnless(find_spec('anndata'), 'use the pinned environment in requirements-host.txt')
class MatrixChecks(unittest.TestCase):
    def setUp(self):
        import anndata as ad
        import numpy as np
        import pandas as pd

        self.records = [
            dict(sample_key='T1:S1', accession='T1', time=0.25),
            dict(sample_key='T1:S2', accession='T1', time=0.5),
            dict(sample_key='T2:S1', accession='T2', time=None),
        ]
        self.details = {'edition': 'synthetic'}
        self.expected = {'T1': dict(genes=2), 'T2': dict(genes=2)}

        def make(rows, acc, genes, symbols, values):
            data = ad.AnnData(
                np.array(values, dtype=np.float64),
                obs=pd.DataFrame(rows).set_index('sample_key'),
                var=pd.DataFrame({'symbol': symbols}, index=pd.Index(genes, name='GeneID')),
            )
            data.varm['measured'] = pd.DataFrame({acc: [True] * len(genes)}, index=data.var_names)
            return data

        self.a = make(self.records[:2], 'T1', ['20', '5'], ['B', 'A'], [[np.nan, 0.0], [2.5, 3.0]])
        self.b = make(self.records[2:], 'T2', ['5', '8'], ['A', 'C'], [[125.0, 75.0]])

    def test_reordered_overlap_unique_genes_and_zero(self):
        import anndata as ad
        import numpy as np

        data = (self.a, self.b)
        var, flags = hc.source_axis(data, self.expected)
        self.assertEqual(list(var.index), ['5', '8', '20'])
        self.assertEqual(list(var.symbol), ['A', 'C', 'B'])
        self.assertEqual(flags.sum(axis=1).tolist(), [2, 1, 1])
        with TemporaryDirectory() as folder:
            file = Path(folder) / 'test.h5ad'
            args = (file, data, self.records, var, flags, self.details)
            hc.write(*args)
            hc.check(*args)
            actual = ad.read_h5ad(file)
            np.testing.assert_equal(
                actual.X, [[0.0, np.nan, np.nan], [3.0, np.nan, 2.5], [125.0, 75.0, np.nan]]
            )
            self.assertTrue(np.isnan(actual.obs.time.iloc[2]))
            self.a.X[0, 0] = 0.0
            with self.assertRaisesRegex(ValueError, 'missingness'):
                hc.check(*args)

    def test_structure_mask_and_private_index_errors(self):
        import numpy as np

        inputs = [self.a, self.b]
        var, flags = hc.source_axis(inputs, self.expected)
        with self.assertRaisesRegex(ValueError, 'metadata mismatch') as ctx:
            hc.same_index(self.a, [dict(self.records[0], time=10), self.records[1]])
        self.assertNotIn('T1:S1', str(ctx.exception))
        with TemporaryDirectory() as folder:
            args = (Path(folder) / 'data.h5ad', inputs, self.records, var, flags, self.details)
            self.a.X[1, 0] = np.nan
            hc.write(*args)
            with self.assertRaisesRegex(ValueError, 'without an observed'):
                hc.check(*args)
        self.b.layers['hidden'] = self.b.X.copy()
        with self.assertRaisesRegex(ValueError, 'structure'):
            hc.source_axis(inputs, self.expected)
        del self.b.layers['hidden']
        self.b.raw = self.b.copy()
        with self.assertRaisesRegex(ValueError, 'structure'):
            hc.source_axis(inputs, self.expected)

    def test_ambiguous_gene_and_shared_source(self):
        with self.assertRaisesRegex(ValueError, 'repeated series'):
            hc.source_axis([self.a, self.a], self.expected)
        self.b.var.loc['5', 'symbol'] = 'Different'
        with self.assertRaisesRegex(ValueError, 'symbol'):
            hc.source_axis([self.a, self.b], self.expected)

    def test_missing_mask_or_order(self):
        with self.assertRaisesRegex(ValueError, 'order'):
            hc.same_index(self.a, list(reversed(self.records[:2])))
        self.a.varm['measured'].iloc[0, 0] = False
        with self.assertRaisesRegex(ValueError, 'no source'):
            hc.source_axis([self.a, self.b], self.expected)


if __name__ == '__main__':
    unittest.main()
