"""Synthetic record tests and offline consistency checks for the two follow-up reviews."""

from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import flu010_keys as flu
import linkage_sources as prior
import visit_data as private_build
import visit_report as report
import visit_sources as src
import walters_visits as w


class VisitReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old = json.loads((prior.BASE / 'results.json').read_text())
        cls.new = json.loads((src.BASE / 'results.json').read_text())
        cls.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())

    def test_archive_is_independent_and_offline(self):
        with patch.object(src, 'request', side_effect=AssertionError('public build must stay offline')):
            self.assertEqual(report.evidence(self.snapshot), 14)
            self.assertEqual(len(src.manifest()), 16)
            self.assertEqual(report.updated(self.old, self.new), self.new)
        for k in ('visit_version', 'linkage_version'):
            with self.assertRaises(ValueError):
                report.evidence(dict(self.snapshot, **{k: 'changed'}))
        self.assertEqual(self.new['duke'], self.old['duke'])
        self.assertEqual(self.new['vaccine'], self.old['vaccine'])

    def test_no_unrelated_coverage_or_assay_promotion(self):
        for path, value in [
            (('walters', 'clinical_visits'), 541),
            (('walters', 'observed', 'zero_unresolved'), 0),
            (('walters', 'series', src.PBMC, 'replicate_rows'), 2),
            (('walters', 'days', 3, 'study_day_matches'), 67),
            (('walters', 'days', 0, 'both_strict'), 63),
            (('walters', 's16_checks'), 296),
            (('collection', 'series', 'GSE73072', 'study_day'), 118),
            (('collection', 'relation', 'episode_only'), 203),
            (('vaccine', 'visits'), 82),
            (('flu010', 'confirmed_clinical_links'), 6),
            (('flu010', 'single_labels', 'one_each_placebo'), 12),
            (('flu010', 'library_as_alias', 'different_day'), 0),
        ]:
            bad = deepcopy(self.new)
            node = bad
            for k in path[:-1]:
                node = node[k]
            node[path[-1]] = value
            with self.subTest(path=path), self.assertRaises(ValueError):
                report.updated(self.old, bad)

    def test_only_the_followup_targets_may_change(self):
        old = prior.unique(prior.csv_rows(prior.BASE / 'studies.csv'), lambda r: r['polis_id'])
        updates = prior.csv_rows(src.BASE / 'studies.csv')
        current = report.overlay('studies', 'polis_id', old, updates)
        self.assertEqual({k for k in old if old[k] != current[k]}, {'P0013', 'P0016'})
        for bad in [
            updates[:1],
            updates + [updates[1]],
            [dict(x, disposition='Linked by study day') for x in updates],
        ]:
            with self.assertRaises(ValueError):
                report.overlay('studies', 'polis_id', old, bad)

    def test_public_denominators_and_private_columns(self):
        summary = json.loads((ROOT / 'catalog/linkage-summary.json').read_text())
        self.assertEqual(summary['linked_collection_rows'], 972)
        self.assertEqual(summary['exact_same_time_pairs'], 0)
        self.assertEqual(summary['visit_version'], report.EDITION)
        self.assertEqual(summary['measurement_version'], self.snapshot['measurement_version'])
        self.assertEqual(summary['edition'], self.snapshot['duke_version'])
        self.assertEqual(
            summary['collection']['relation'],
            {
                'no_verified_series': 4569,
                'reference_day': 34,
                'followup_schedule': 118,
                'episode_only': 270,
                'study_day': 550,
            },
        )
        day_rows = prior.csv_rows(ROOT / 'catalog/walters-days.csv')
        self.assertEqual(
            [{k: int(v) for k, v in row.items()} for row in day_rows], self.new['walters']['days']
        )
        self.assertEqual(sum(int(r['both_strict']) for r in day_rows), 245)
        self.assertEqual(sum(int(r['strict_pairs']) for r in day_rows), 541)
        for f in [
            *src.BASE.iterdir(),
            ROOT / 'catalog/linkage-summary.json',
            ROOT / 'catalog/walters-days.csv',
        ]:
            if f.name.startswith('.'):
                continue
            self.assertNotRegex(f.read_text(), r'\b(?:NOVA|SAMN|GSM|SRX|SRR)\d+\b|\b[0-9a-f]{16}\b')
            self.assertNotRegex(
                f.read_text(),
                r'\b(?:sample_key|episode_key|clinical_key|as_reported|isolate_label|comment_token)\b',
            )

    def test_wrong_inputs_or_overlapping_paths_fail(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t)
            with self.assertRaises(ValueError):
                private_build.folders([d / 'out', d / 'out' / 'sub'])
            with self.assertRaises(ValueError):
                private_build.folders([d, d])
            with self.assertRaises(ValueError):
                src.verify_inputs(d, False)
            with patch.object(src, 'request', return_value=b'error'):
                with self.assertRaises(ValueError):
                    src.verify_inputs(d, True)
            self.assertEqual(list(d.iterdir()), [])


class Walters(unittest.TestCase):
    def setUp(self):
        self.who = 'NOVA' + str(999999)
        self.people = {self.who: ('Vaccinated', {-1: '0', 1: '1.2300', 3: '4', 7: '0.0'})}
        self.table = w.visits(self.people)
        self.row = dict(
            accession=src.PBMC,
            specimen='PBMC',
            catalog_links='P0016',
            group_code='G03',
            visit='SD1',
            nominal_hours='24',
            reference_event='study day',
            sample_key='a',
        )
        self.source = dict(
            sample_key='a', source_sample='test', value_column='test', local_label=self.who
        )
        self.geo = {
            'key': 'test',
            'title': self.who + '_Blood_Phase_2_SD1_a',
            'study group': 'Vaccinated',
            'study date': 'SD1',
        }

    def test_zero_and_unpaired_day_are_different(self):
        v = self.table[self.who, -1]
        self.assertEqual(
            (v['as_reported'], v['status'], v['nonzero_value']), ('0', 'zero_unresolved', '')
        )
        self.assertEqual(self.table[self.who, 1]['nonzero_value'], '1.2300')
        self.assertNotIn((self.who, 5), self.table)
        self.assertEqual(w.result('0.000000001'), 'reported_nonzero')
        for raw in ('', 'NaN', 'N/A', '<1', '-1', ' 12 ', '=1+1'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                w.result(raw)

    def test_source_tissue_arm_title_and_day_must_agree(self):
        def join(row=None, src=None, g=None):
            return w.match_host(
                {**self.row, **(row or {})},
                {**self.source, **(src or {})},
                {**self.geo, **(g or {})},
                self.table,
            )

        self.assertEqual(join(), (self.who, 1))
        for kw in [
            dict(g={'study date': 'SD7'}),
            dict(g={'study group': 'Unvaccinated'}),
            dict(g={'title': self.geo['title'].replace('Blood', 'N-Brush')}),
            dict(src={'value_column': 'other'}),
            dict(src={'local_label': 'unknown'}),
            dict(row={'visit': 'SD7'}),
            dict(row={'nominal_hours': '22'}),
            dict(row={'specimen': 'nasal epithelium'}),
            dict(row={'group_code': 'G02'}),
        ]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                join(**kw)
        self.assertEqual(
            join(
                row={'visit': 'SD5', 'nominal_hours': '120'},
                g={'study date': 'SD5', 'title': self.who + '_Blood_Phase_2_SD5'},
            ),
            (self.who, 5),
        )

    def test_s16_is_keyed_and_cannot_recode_zero(self):
        names = {str(d): (self.who, d) for d in w.DAYS}
        check = [(str(d), 'Vaccinated', self.people[self.who][1][d]) for d in reversed(w.DAYS)]
        check[2] = ('1', 'Vaccinated', '1.230000001')
        w.crosscheck(check, names, self.table)
        self.assertTrue(all(r['s16_checked'] for r in self.table.values()))
        self.assertEqual(self.table[self.who, 1]['as_reported'], '1.2300')
        for wrong in [
            check[:-1],
            check + [check[0]],
            [('missing', 'Vaccinated', '0')] + check[1:],
            [('7', 'Vaccinated', '1e-10')] + check[1:],
            [('7', 'Unvaccinated', '0')] + check[1:],
            check[:2] + [('1', 'Vaccinated', '1.231')] + check[3:],
        ]:
            with self.assertRaises(ValueError):
                w.crosscheck(wrong, names, w.visits(self.people))

    def test_complete_flag_requires_both_tissues_and_never_selects_on_result(self):
        clinical = list(self.table.values())
        for r in clinical:
            r.update(nasal_strict_sample_key='n', pbmc_strict_sample_key='b')
        w.mark_complete(clinical)
        self.assertTrue(all(r['complete_both_strict'] for r in clinical))
        self.assertIn('zero_unresolved', {r['status'] for r in clinical})
        clinical[-1]['pbmc_strict_sample_key'] = ''
        w.mark_complete(clinical)
        self.assertFalse(any(r['complete_both_strict'] for r in clinical))
        with self.assertRaises(ValueError):
            w.mark_complete(clinical + [clinical[0]])

    def test_all_replicates_prevent_strict_eligibility_within_tissue(self):
        def make(a, d):
            repeated = a == src.PBMC and d == 3
            return dict(
                episode_key='case',
                accession=a,
                study_day=d,
                replicate=str(repeated),
                strict=str(a == src.NASAL),
            )

        rows = [make(a, d) for a in (src.PBMC, src.NASAL) for d in w.DAYS] + [make(src.PBMC, 3)]
        w.validate_flags(rows)
        for bad in [rows[:-1], [dict(rows[0], strict='True')] + rows[1:]]:
            with self.assertRaises(ValueError):
                w.validate_flags(bad)


class Flu010(unittest.TestCase):
    def setUp(self):
        self.rows = {}
        self.history = [''] * 461
        self.active = [''] * 115
        for i in range(6):
            label = f'{i + 500:016x}'
            self.history.append(f'# Sample {i + 1} - {label} - HVL')
            for j, day in enumerate(('D-1', 'D28')):
                name = f'{i * 2 + j + 100:016x}'
                self.rows[name] = dict(
                    sample_alias=name,
                    arm='PLACEBO',
                    visit_label=day,
                    isolate_label=label,
                    biosample=f'test-{i}-{j}',
                )
        self.active.append(
            'relevant_aliquots <- c(' + ','.join('"' + x + '"' for x in reversed(self.rows)) + ')'
        )

    def test_historical_codes_stay_excluded_and_do_not_confirm_classes(self):
        records = flu.check_comments(self.history, self.active, self.rows)
        self.assertEqual(len(records), 6)
        for row in records:
            self.assertEqual(row['analysis_use'], 'exclude')
            self.assertEqual(row['status'], 'historical_comment_only')
            self.assertFalse({'clinical_key', 'reported_value', 'clinical_day'} & row.keys())
        extra = dict(next(iter(self.rows.values())), sample_alias='extra')
        with self.assertRaises(ValueError):
            flu.check_comments(self.history, self.active, {**self.rows, 'extra': extra})
        for changes in [dict(arm='MVA-NP+M1'), dict(visit_label='D28'), dict(isolate_label='unrelated')]:
            data = deepcopy(self.rows)
            next(iter(data.values())).update(changes)
            with self.assertRaises(ValueError):
                flu.check_comments(self.history, self.active, data)
        with self.assertRaises(ValueError):
            flu.check_comments(self.history, self.active[:-1] + ['relevant_aliquots <- c()'], self.rows)

    def test_archive_labels_are_not_a_final_pair_list(self):
        rows = list(self.rows.values())
        self.assertEqual(flu.label_patterns(rows), {'total': 6, 'one_each_placebo': 6})
        self.assertEqual(
            flu.label_patterns(rows[1:] + [rows[2]]),
            {'total': 6, 'one_each_placebo': 4, 'one_visit': 1, 'with_repeated_day': 1},
        )
        self.assertEqual(flu.compare_fields(rows[0], rows[2]), 'same_arm_day')
        self.assertEqual(flu.compare_fields(rows[0], rows[1]), 'different_day')
        vaccine = dict(rows[0], arm='MVA-NP+M1')
        self.assertEqual(flu.compare_fields(rows[0], vaccine), 'different_arm')
        self.assertEqual(flu.compare_fields(rows[1], vaccine), 'different_both')

    def test_ncbi_projection_rejects_additional_or_ambiguous_visit_fields(self):
        def records(attrs, project):
            root = ET.fromstring(
                '<BioSampleSet><BioSample accession="test"><Attributes>'
                + ''.join(f'<Attribute attribute_name="{k}">{v}</Attribute>' for k, v in attrs)
                + '</Attributes></BioSample></BioSampleSet>'
            )
            return list(src.bio_rows(root, project))

        bulk = [('treatment', 'PLACEBO'), ('age', 'omit')]
        self.assertEqual(
            records(bulk, src.BULK)[0],
            dict(sample='test', arm='PLACEBO', day='', isolate='', title_codes=''),
        )
        enriched = bulk + [
            ('title', 'first'),
            ('title', 'second'),
            ('Time_Point', 'D28'),
            ('isolate', 'case'),
        ]
        self.assertEqual(records(enriched, src.ATAC)[0]['title_codes'], 'first|second')
        for att, project in [
            (enriched, src.BULK),
            (bulk, src.SINGLE),
            (enriched + [('Time_Point', 'D-1')], src.SINGLE),
        ]:
            with self.assertRaises(ValueError):
                records(att, project)

    def test_ena_hash_does_not_depend_on_run_order(self):
        first = b'run_accession\tstudy_accession\na\tp\nb\tp\n'
        flipped = b'run_accession\tstudy_accession\nb\tp\na\tp\n'
        self.assertEqual(src.normalize_ena(flipped), first)
        with self.assertRaises(ValueError):
            src.normalize_ena(b'run_accession\tstudy_accession\nb\tp\na\n')

    def test_bulk_titles_and_treatment_remain_separate(self):
        code = next(iter(self.rows))
        lines = [
            '^SAMPLE = test',
            '!Sample_title = ' + code + ';PLACEBO',
            '!Sample_description = Library name: ' + code,
            '!Sample_characteristics_ch1 = treatment: PLACEBO',
        ]
        self.assertEqual(list(flu.bulk_geo(lines))[0]['column'], code)
        with self.assertRaises(ValueError):
            list(flu.bulk_geo(lines + [lines[-1]]))


if __name__ == '__main__':
    unittest.main()
