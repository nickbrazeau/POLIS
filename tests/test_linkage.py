"""Offline coverage, false-join and privacy checks. Person-level fixtures are synthetic."""

from collections import Counter
from copy import deepcopy
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import linkage_data as local
import linkage_sources as src
import linkage_screen as screen
import linkage_report as report
from materials import private


def csv_file(name):
    return src.csv_rows(ROOT / 'catalog' / (name + '.csv'))


class PublicLinkage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())
        cls.inp = {
            f'catalog/{k}.csv': (ROOT / 'catalog' / (k + '.csv')).read_text()
            for k in (*report.INDEXES, 'assessments')
        }
        cls.tables = report.inputs(cls.inp)
        cls.rows = src.csv_rows(src.BASE / 'screen.csv')
        cls.results = report.read_json('results.json')
        cls.records = report.index(csv_file('linkage-records'), 'polis_id')
        cls.resources = report.index(csv_file('linkage-series'), 'accession')

    def test_offline_release_and_html_match_the_public_ledger(self):
        with patch.object(src, 'request', side_effect=AssertionError('offline build')):
            files = report.products(self.snapshot, self.inp)
        for name, body in files.items():
            self.assertEqual((ROOT / name).read_text(), body)
            self.assertNotRegex(body, r'\bGSM\d{4,}\b|\bflu(?!010)\d{3}\b|/Users/|\bSAM[NED]A?\d{6,}')
        page = files['catalog/linkage.html']
        payload = json.loads(
            re.search(r'<script type="application/json" id="evidence">(.*?)</script>', page, re.S)[1]
        )
        for field, name in [('series', 'linkage-series'), ('studies', 'linkage-records')]:
            items = payload[field]
            self.assertEqual(report.csv_text(items), files[f'catalog/{name}.csv'])
            self.assertFalse(
                set(items[0])
                & {
                    'sample_key',
                    'clinical_key',
                    'episode_key',
                    'label_key',
                    'reported_value',
                    'as_released',
                    'source_sample',
                }
            )
        self.assertNotRegex(page, r'@@[A-Z]+@@|<(?:script|link|img)\b[^>]*(?:href|src)="https?://')
        self.assertNotIn('file://', page)

    def test_archive_versions_are_checked_separately(self):
        lock = report.frozen(self.snapshot)
        self.assertEqual(len(lock['files']), 8)
        for k in ('controlled_version', 'collection_version', 'bias_version', 'linkage_version'):
            with self.subTest(k=k), self.assertRaises(ValueError):
                report.frozen(dict(self.snapshot, **{k: 'different'}))
        self.assertEqual(len(src.manifest()), 12)
        with patch.object(
            report, 'read_json', return_value={**lock, 'files': {**lock['files'], 'results.json': '0' * 64}}
        ):
            with self.assertRaises(ValueError):
                report.frozen(self.snapshot)

    def test_all_ids_and_release_counts(self):
        by, r = report.coverage(self.tables, self.rows)
        self.assertEqual(r['total'], 2699)
        self.assertEqual(
            r['counts'],
            {
                'catalog': 99,
                'main': 771,
                'supplement': 473,
                'controlled': 1029,
                'registry': 158,
                'GEO': 129,
                'GEO extension': 40,
            },
        )
        self.assertEqual(sum(r['sample_rows'].values()), 41732)
        self.assertEqual(r['geo_signal'], ['GSE61754'])
        self.assertEqual(self.records.keys(), self.tables['all-records'].keys())
        self.assertEqual(len(self.records), 1215)
        self.assertEqual(
            Counter(q['evidence'] for q in self.records.values()),
            {'Study check': 46, 'Resource check': 25, 'Record screen': 1144},
        )
        self.assertEqual(len(self.resources), 215)
        self.assertEqual(
            self.resources.keys(),
            self.tables['releases'].keys()
            | self.tables['host-inventory'].keys()
            | by['GEO'].keys()
            | by['GEO extension'].keys()
            | report.ANCILLARY.keys(),
        )
        self.assertEqual(sum(int(v['collection_rows']) for v in self.resources.values()), 5541)
        self.assertEqual(sum(int(v['linked_rows']) for v in self.resources.values()), 972)
        self.assertEqual(sum(int(v['ancillary_baselines']) for v in self.resources.values()), 82)
        self.assertEqual(sum(int(v['exact_pairs']) for v in self.resources.values()), 0)
        self.assertEqual(
            {k for k, r in self.resources.items() if int(r['collection_rows'])},
            self.tables['host-collection'].keys(),
        )
        self.assertTrue(
            all(self.resources[k]['evidence'] == 'Targeted check' for k in self.tables['host-inventory'])
        )

    def test_no_study_or_publication_inherits_another_cohorts_result(self):
        self.assertEqual(
            {k: r['linked_accession'] for k, r in self.records.items() if r['linked_accession']},
            {'P0001': 'GSE73072', 'P0016': 'GSE253685|GSE253686', 'P0552': 'GSE159884'},
        )
        self.assertEqual(
            {k: r['linked_study'] for k, r in self.resources.items() if r['linked_study']},
            report.CLINICAL,
        )
        self.assertEqual(self.resources['GSE73072']['collection_rows'], '1700')
        self.assertEqual(self.resources['GSE159884']['collection_rows'], '0')
        for k in ('P0002', 'P0003', 'P0004'):
            self.assertIn('GSE73072', self.records[k]['resource_ids'])
            self.assertFalse(self.records[k]['linked_accession'])
        self.assertIn('40966076', self.records['P0013']['pmids'])
        self.assertIn('placebo only', self.records['P0013']['finding'])
        self.assertEqual(self.records['P0013']['disposition'], 'Key missing')
        self.assertEqual(self.records['P0552']['publication_status'], 'check correction')
        self.assertEqual(self.records['P0632']['disposition'], 'Status or duration')
        self.assertEqual(self.resources['GSE61754']['annotation_signal'], 'yes')
        self.assertEqual(self.resources['GSE61754']['linked_rows'], '0')
        self.assertEqual(
            {
                k
                for k, r in self.tables['viral-load'].items()
                if r['verified_numeric_visit_link'] == 'yes'
            },
            {'GSE253685', 'GSE253686', 'GSE73072'},
        )

    def test_reassigned_missing_and_stale_sources_fail(self):
        for kind in screen.KINDS:
            i = next(i for i, r in enumerate(self.rows) if r['kind'] == kind)
            if kind == 'GEO extension':
                altered = self.rows + [dict(self.rows[i])]
            else:
                altered = self.rows[:i] + self.rows[i + 1 :]
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                report.coverage(self.tables, altered)
        rows = [dict(r, study_ids='P0002') if r['record'] == 'PubMed 35028607' else r for r in self.rows]
        with self.assertRaises(ValueError):
            report.coverage(self.tables, rows)
        tables = deepcopy(self.tables['study-index'])
        tables['P0001']['name'] = 'another cohort'
        with self.assertRaises(ValueError):
            report.coverage({**self.tables, 'study-index': tables}, self.rows)

    def test_changing_units_of_observation_or_censoring_fails(self):
        report.reconcile(self.tables, self.results)
        for path, value in [
            (('vaccine', 'rna_samples'), 83),
            (('vaccine', 'status', 'below_floor_review'), 0),
            (('duke', 'followup', 'reported'), 34),
            (('duke', 'aliases', 'GSE30550', 'identical_array'), 268),
            (('duke', 'offsets'), {'0': 118}),
            (('duke', 'reference', 'not_detected'), 0),
            (('collection', 'series', 'GSE73072', 'followup_schedule'), 119),
            (('collection', 'series', 'GSE61754'), {'rows': 86, 'episode_only': 86}),
        ]:
            r = deepcopy(self.results)
            row = r
            for name in path[:-1]:
                row = row[name]
            row[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                report.reconcile(self.tables, r)

    def test_screen_is_a_cue_and_never_an_assignment(self):
        hit = screen.screen(
            'main', 'Example', 'P9999', 'excerpt', b'RNA-seq qPCR assay for a human transcript'
        )
        self.assertEqual((hit['rna_term'], hit['virology_term']), ('yes', 'yes'))
        self.assertNotIn('linked_study', hit)
        self.assertEqual(
            screen.screen('main', 'x', '', 'article', b'A clinical encounter')['rna_term'], 'no'
        )
        raw = b'^SAMPLE = GSM99999991\n!Sample_title = A\n!Sample_characteristics_ch1 = viral shedding: status\n'
        geo = screen.screen('GEO', 'GSE999999', '', 'example', raw)
        self.assertEqual((geo['virology_term'], geo['sample_rows']), ('yes', '1'))
        with self.assertRaises(ValueError):
            screen.geo_text((raw + raw).decode())
        with self.assertRaises(ValueError):
            screen.geo_text('!Sample_title = unmatched')

    def test_private_evidence_is_rehashed_and_cannot_add_an_item(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            raw = b'^SERIES = GSE999999\n!Series_title = synthetic'
            key = sha256(raw).hexdigest()
            (p / key).write_bytes(raw)
            row = dict(sha256=key, reference='GSE999999', material='GEO series description', items='X')
            screen.check_mentions(p, [row], {'GSE999999': {'X'}})
            with self.assertRaises(ValueError):
                screen.check_mentions(p, [row], {'GSE999999': {'X', 'Y'}})
            (p / key).write_bytes(raw + b'edit')
            with self.assertRaises(ValueError):
                screen.evidence(p, row)
            with self.assertRaises(ValueError):
                screen.evidence(p, dict(row, sha256='../file'))

    def test_safe_script_encoding(self):
        row = {'name': 'A </script><script>changed()</script>'}
        page = report.html([row], [row], {'edition': 'offline', 'walters': {'days': []}})
        self.assertNotIn(row['name'], page)
        self.assertIn(r'\u003c/script\u003e', page)


class PrivateLinkage(unittest.TestCase):
    def setUp(self):
        self.people = {501, 502}
        self.rows = []
        self.proof = []
        for a in src.ARRAYS:
            for n in self.people:
                sample = a + '-test-' + str(n)
                self.rows.append(dict(accession=a, sample=sample, person=n, visit='hour 22'))
                self.proof.append(
                    dict(
                        accession=a,
                        sample=sample,
                        raw_bytes='5',
                        sha256=sha256(str(n).encode()).hexdigest(),
                    )
                )

    def test_file_identity_and_code_agreement_are_both_required(self):
        canonical, links = local.verify_bridge(self.rows, self.proof, self.people)
        self.assertEqual((len(canonical), len(links)), (2, 8))
        for label in ('missing', 'duplicate', 'switch', 'one_off', 'empty', 'extra'):
            rows = deepcopy(self.rows)
            checks = deepcopy(self.proof)
            if label == 'missing':
                checks.pop()
            elif label == 'duplicate':
                checks[-2]['sha256'] = checks[-1]['sha256']
            elif label == 'switch':
                checks[-2]['sha256'], checks[-1]['sha256'] = checks[-1]['sha256'], checks[-2]['sha256']
            elif label == 'one_off':
                checks[-1]['sha256'] = '1' * 64
            elif label == 'empty':
                checks[-1]['raw_bytes'] = '0'
            elif label == 'extra':
                checks.append(dict(checks[-1], sample='extra'))
            with self.subTest(label=label), self.assertRaises(ValueError):
                local.verify_bridge(rows, checks, self.people)

    def test_earlier_array_may_have_an_episode_without_a_verified_sample(self):
        row = dict(self.rows[-1], sample='separate', visit='different')
        proof = dict(self.proof[-1], sample='separate', sha256='f' * 64)
        _, links = local.verify_bridge([*self.rows, row], [*self.proof, proof], self.people)
        self.assertNotIn('separate', links)
        self.assertEqual(len(links), 8)

    def test_source_field_normalization_is_scoped(self):
        self.assertEqual(
            src.parse_id('GSE17156', {'subject id': 'Flu501', 'timepoint': 'baseline'}), (501, 'baseline')
        )
        self.assertIsNone(src.parse_id('GSE17156', {'subject id': 'other501'}))
        self.assertIsNone(src.parse_id('GSE73072', {'subject': 'H3N2 DEE4 subject 501'}))
        self.assertIsNone(src.parse_id('GSE52428', {'subject id': 'H1N1_501', 'challenge virus': 'H1N1'}))
        with self.assertRaises(ValueError):
            src.parse_id(
                'GSE73072', {'subject': 'H3N2 DEE2 subject 501', 'virus': 'other', 'time point': 'hour 22'}
            )
        with self.assertRaises(ValueError):
            src.parse_id('GSE30550', {'title': 'Subject 501, Hour 4', 'time_hpi': 'Hour 5'})

    def test_worksheet_key_beats_order_and_cohort_collision(self):
        canonical, _ = local.verify_bridge(self.rows, self.proof, self.people)
        smap = {}
        rows = []
        for code, g in canonical.items():
            label = 'private-' + str(g['person'])
            row = dict(
                accession='GSE73072',
                sample_key='test-' + code,
                label_key=label,
                catalog_links='P0001',
                visit='hour 22',
                nominal_hours='22.0',
            )
            rows.append(row)
            smap[row['sample_key']] = dict(
                source_sample=code, value_column=code, local_label='H3N2 DEE2 subject ' + str(g['person'])
            )
        extra = dict(rows[0], catalog_links='P0004', sample_key='other')
        direct, labels = local.host_bridge([extra, *rows[::-1]], smap, canonical)
        self.assertEqual(len(labels), 2)
        self.assertEqual(direct.keys(), canonical.keys())
        for changes in [
            dict(visit='hour 21'),
            dict(nominal_hours='23'),
            dict(label_key=rows[1]['label_key']),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                local.host_bridge([dict(rows[0], **changes), rows[1]], smap, canonical)
        smap[rows[0]['sample_key']]['value_column'] = 'elsewhere'
        with self.assertRaises(ValueError):
            local.host_bridge(rows, smap, canonical)

    @staticmethod
    def host(hour, group='P0001', key='test'):
        return dict(
            sample_key=key + str(hour),
            label_key='A',
            catalog_links=group,
            accession='GSE73072',
            nominal_hours=str(hour),
            exposure_group='controlled infection group',
        )

    @staticmethod
    def clinical():
        cells = {d: ('none detected' if d < 1 else '<0.7' if d == 1 else '0') for d in src.DAYS}
        return local.clinical_rows({501: cells}, {501: 'A'})

    def test_one_to_one_schedule_excludes_nearby_hours_and_other_cohorts(self):
        visits = [self.host(x) for x in (-23, 0, 21, 22, 24, 46, 70, 94, 118, 142, 166)] + [
            self.host(22, 'P0003', 'other')
        ]
        clinical = self.clinical()
        rows, pairs = local.link_collection(visits, clinical, {'GSE73072': 'no match'})
        self.assertEqual([r['sample_key'] for r in rows], [v['sample_key'] for v in visits])
        self.assertEqual(len(pairs), 9)
        self.assertEqual(
            Counter(r['relation'] for r in rows),
            dict(reference_day=2, followup_schedule=7, episode_only=2, no_verified_series=1),
        )
        self.assertFalse(rows[-1]['episode_key'])
        self.assertEqual({r['rna_minus_load_hours'] for r in pairs if r['clinical_day'] > 0}, {-2})
        self.assertEqual({r['rna_minus_load_hours'] for r in pairs if r['clinical_day'] <= 0}, {''})
        self.assertFalse(clinical[0]['paired_sample_key'])
        self.assertEqual(pairs[2]['upper_bound_exclusive'], '0.7')
        self.assertEqual(pairs[2]['reported_value'], '')
        self.assertEqual(pairs[3]['reported_value'], '0')
        self.assertEqual(len(set(x['clinical_key'] for x in pairs)), 9)

    def test_missing_and_duplicate_days_or_ambiguous_draws_stop(self):
        with self.assertRaises(ValueError):
            local.clinical_rows({501: {1: '1'}}, {501: 'A'})
        with self.assertRaises(ValueError):
            local.clinical_rows({501: {}}, {502: 'B'})
        for visits in ([self.host(22), self.host(22, key='second')], [self.host(21.5)], [self.host('NaN')]):
            with self.subTest(n=len(visits)), self.assertRaises(ValueError):
                local.link_collection(visits, self.clinical(), {'GSE73072': 'test'})
        cells = self.clinical()
        with self.assertRaises(ValueError):
            local.link_collection([self.host(22)], cells + [cells[-1]], {'GSE73072': 'test'})

    def test_titer_bounds_and_non_detections_never_become_point_values(self):
        self.assertEqual(src.quantify_titer('<2.70'), ('below_limit', '', '2.70'))
        self.assertEqual(src.quantify_titer('none detected'), ('not_detected', '', ''))
        self.assertEqual(src.quantify_titer('0'), ('reported', '0', ''))
        for bad in ('', '-', 'NA', '<=2.7', '>5', '-1', '1,2', '0.7 mg', 'NaN'):
            with self.subTest(value=bad), self.assertRaises(ValueError):
                src.quantify_titer(bad)

    def test_vaccine_codes_never_create_pseudo_quantities(self):
        meta = {'subid1': 'synthetic'}
        for k, f in src.FLOORS.items():
            self.assertEqual(src.vaccine_result(f, k), ('floor_code', ''))
            self.assertEqual(src.vaccine_result('-1.3', k), ('below_floor_review', ''))
            self.assertEqual(src.vaccine_result('NA', k), ('missing', ''))
            self.assertEqual(src.vaccine_result('0', k), ('above_floor', '0'))
            with self.assertRaises(ValueError):
                src.vaccine_result('nan', k)
            meta[k + '_v2_logeidml'] = f
            meta[k + '_v7_logeidml'] = '1.0'
        row = ('synthetic-sample', 'synthetic', meta)
        out = local.vaccine_rows([row])
        self.assertEqual(len(out), 6)
        self.assertEqual(set(v['rna_day'] for v in out), {0})
        self.assertEqual({v['clinical_day'] for v in out}, {2, 7})
        self.assertTrue(all(not r['above_floor_value'] for r in out if r['status'] == 'floor_code'))
        with self.assertRaises(ValueError):
            local.vaccine_rows([row, ('other', 'synthetic', meta)])
        with self.assertRaises(ValueError):
            local.vaccine_rows([('x', 'wrong-column', meta)])

    def test_geo_column_and_title_consistency(self):
        header = '!Sample_title\ta\tb\n!Sample_geo_accession\tGSM99999991\tGSM99999992\n!series_matrix_table_begin\n'
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'example.gz'
            for values, ok in [
                ('GSM99999992\tGSM99999991', True),
                ('GSM99999991\tGSM99999991', False),
                ('GSM99999991\tGSM99999993', False),
            ]:
                p.write_bytes(gzip.compress((header + 'ID\t' + values + '\n').encode()))
                if ok:
                    self.assertEqual(len(src.matrix_header(p, 2)), 2)
                else:
                    with self.assertRaises(ValueError):
                        src.matrix_header(p, 2)

    def test_array_reader_uses_decompressed_payload(self):
        row = {'sample': 'GSM99999991', 'file': 'example.CEL.gz', 'accession': 'test'}
        raw = b'example array bytes'
        with patch.object(src, 'request', return_value=gzip.compress(raw)), patch.object(src.time, 'sleep'):
            r = src.receipt_row(row)
        self.assertEqual(r['sha256'], sha256(raw).hexdigest())
        self.assertEqual(r['raw_bytes'], len(raw))

    def test_resume_hash_checks_after_interruption_and_require_a_complete_receipt(self):
        rows = self.proof[:4]
        data = report.csv_text(rows).encode()
        expected = dict(bytes=len(data), sha256=sha256(data).hexdigest())
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / src.RECEIPT
            partial = root / (src.RECEIPT + '.partial')

            def read(r):
                if r == rows[2]:
                    raise TimeoutError
                return r

            with patch.object(src, 'receipt_row', side_effect=read):
                with self.assertRaises(TimeoutError):
                    src.collect_receipt(root, rows, expected, batch_size=2)
            self.assertFalse(dest.exists())
            self.assertEqual(len(src.csv_rows(partial)), 2)
            with patch.object(src, 'receipt_row', side_effect=lambda r: r) as fetch:
                with self.assertRaises(ValueError):
                    src.collect_receipt(root, list(reversed(rows)), expected, batch_size=2)
                fetch.assert_not_called()
                src.collect_receipt(root, rows, expected, batch_size=2)
                self.assertEqual(fetch.call_count, 2)
            self.assertFalse(partial.exists())
            self.assertEqual(dest.read_bytes(), data)
            dest.rename(partial)
            with self.assertRaises(ValueError):
                src.collect_receipt(root, rows, dict(expected, sha256='f' * 64))
            self.assertFalse(dest.exists())

    def test_private_results_are_atomic_and_cannot_overwrite_an_existing_folder(self):
        with self.assertRaises(ValueError):
            private(ROOT / 'catalog' / 'clinical.csv')
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'out'
            value = b'test\n'
            obj = {'test.csv': value, 'SHA256SUMS': (sha256(value).hexdigest() + '  test.csv\n').encode()}
            local.save_private(p, obj)
            local.verify_private(p, obj)
            with self.assertRaises(ValueError):
                local.save_private(p, obj)
            (p / 'test.csv').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                local.verify_private(p, obj)
            (p / 'test.csv').unlink()
            (p / 'test.csv').symlink_to(p / 'SHA256SUMS')
            with self.assertRaises(ValueError):
                local.verify_private(p, obj)
            failed = Path(d) / 'unpublished'
            with self.assertRaises(ValueError):
                local.save_private(failed, {**obj, 'test.csv': b'other'})
            self.assertFalse(failed.exists())


if __name__ == '__main__':
    unittest.main()
