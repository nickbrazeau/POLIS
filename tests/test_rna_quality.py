"""Boundary, reproducibility and leakage tests for the fixed RNA quality review."""

from collections import defaultdict
from copy import deepcopy
from importlib.util import find_spec
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rna_quality as rules  # noqa: E402
import rna_sources  # noqa: E402
import rna_profiles as profiles  # noqa: E402
from screening import as_csv  # noqa: E402


class RNAReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())
        cls.host = (ROOT / 'catalog/host-collection.csv').read_text()
        cls.outputs = rules.products(cls.snapshot, {'catalog/host-collection.csv': cls.host})
        cls.rows, cls.series, cls.q = rules.assess(cls.snapshot, cls.host)
        cls.by = {r['unit']: r for r in cls.rows}

    def test_priorities_and_totals(self):
        q = self.q
        self.assertEqual(
            (q['all']['series'], q['all']['units'], q['all']['samples'], q['all']['trajectories']),
            (19, 28, 5541, 1010),
        )
        self.assertEqual(
            (q['matrix_pass']['series'], q['matrix_pass']['units'], q['matrix_pass']['samples']),
            (16, 25, 4510),
        )
        self.assertEqual(
            q['decisions'],
            {'Priority': 11, 'Review': 10, 'Timing unclear': 1, 'Two visits': 4, 'Relative only': 2},
        )
        self.assertEqual(
            q['priority_accessions'],
            sorted(
                [
                    'GSE73072',
                    'GSE61754',
                    'E-MTAB-13038',
                    'GSE102012',
                    'GSE107990',
                    'GSE120717',
                    'GSE120718',
                    'GSE217770',
                ]
            ),
        )
        self.assertEqual(
            tuple(
                q['priority'][k]
                for k in (
                    'samples',
                    'trajectories',
                    'direct',
                    'screened',
                    'balanced',
                    'clean_histories',
                    'screened_rows',
                    'timed_screened',
                    'flagged',
                    'missing',
                )
            ),
            (3420, 418, 411, 406, 387, 335, 3168, 384, 127, 0),
        )
        self.assertEqual([r['shared'] for r in q['genes']], [6730, 7222, 9872, 10160])
        for stream, expected in zip(rules.COHORT, [(3, 120, 121, 1745), (5, 286, 297, 1423)], strict=True):
            self.assertEqual(
                tuple(
                    q['streams'][stream]['priority'][k]
                    for k in ('series', 'screened', 'trajectories', 'screened_rows')
                ),
                expected,
            )

    def test_threshold_relaxation_holds_other_criteria(self):
        rows = self.q['sensitivity']
        self.assertEqual(
            [(r['threshold'], r['series'], r['units']) for r in rows],
            [(80, 12, 16), (90, 8, 11), (95, 7, 10)],
        )
        self.assertEqual(rows[-1]['lost'], ['E-MTAB-13038 / nasal'])
        self.assertIn('GSE90732 / blood', rows[0]['added'])
        self.assertNotIn('GSE74975 / blood', rows[0]['added'])
        self.assertEqual(self.by['GSE52005 / blood']['screened'], 33)
        self.assertEqual(self.by['GSE52005 / blood']['tier'], 'Review')

    def test_distinct_matrices_and_schedules(self):
        acquired = [r for r in self.rows if r['accession'] == 'GSE175551']
        self.assertEqual(len(acquired), 4)
        self.assertEqual(sum(r['trajectories'] for r in acquired), 48)
        self.assertEqual(next(s['labels'] for s in self.series if s['accession'] == 'GSE175551'), 12)
        self.assertEqual(
            {r['tier'] for r in self.rows if r['accession'] == 'GSE223316'}, {'Two visits', 'Review'}
        )
        self.assertEqual(self.by['GSE211368 / PBMC']['matrix'], 'Pass')
        self.assertEqual(self.by['GSE211368 / PBMC']['tier'], 'Timing unclear')
        self.assertEqual(self.by['GSE61754 / blood']['timed_screened'], 0)
        self.assertEqual(self.by['GSE118223 / blood']['sparse'], 414)
        self.assertEqual(self.by['GSE73072 / DEE5']['peak_flags'], 7)
        self.assertEqual(self.by['GSE73072 / DEE5']['peak_hour'], 50)

    def test_processing_notes_do_not_change_membership(self):
        notes = rna_sources.validated()
        self.assertEqual(set(notes), {r['accession'] for r in self.series})
        review = self.by['GSE107990 / PBMC']
        self.assertEqual(review['screened'], 164)
        self.assertIn('158/172', review['reported_check'])
        self.assertIn('153/172', review['reported_check'])
        self.assertEqual(rules.decide(dict(review, reported_check='', preparation='')), review['tier'])
        self.assertTrue(all(s['reported_check'] and s['preparation'] for s in self.series))

    def test_anchor_exceptions(self):
        for r in self.rows:
            if r['accession'] in rules.RELATIVE:
                self.assertEqual(r['matrix'], r['tier'])
                self.assertEqual(r['screened'], 0)
                self.assertGreater(r['ratio_repeats'], 0)
                self.assertEqual(r['invalid'] + r['duplicate'], 0)
        self.assertEqual(self.q['all']['ratio_anchors'], 140)
        self.assertEqual(self.q['unity_signals'], 5153597)

    def test_limits_inclusive_one_outside_fails(self):
        ok = dict(
            self.rows[0],
            samples=100,
            trajectories=20,
            cells=10000,
            flagged=10,
            missing=500,
            screened=18,
            balanced=16,
        )
        self.assertEqual(rules.decide(ok), 'Priority')
        for k, v in dict(invalid=1, duplicate=1, missing=501, flagged=11, screened=17, balanced=15).items():
            with self.subTest(k=k):
                r = {**ok, k: v}
                self.assertEqual(rules.decide(r), 'Review')
                self.assertEqual(rules.matrix_status(r) == 'Pass', k in ('screened', 'balanced'))
        with self.assertRaises(ValueError):
            rules.decide(ok, 92)

    def test_outcome_and_appraisal_fields_cannot_select(self):
        altered = rules.csv_records(self.host)
        for r in altered:
            for k in ('paired_support', 'six_domains', 'deposit_phase_check', 'report_phase_check'):
                r[k] = 'changed'
        self.assertEqual(
            rules.assess(self.snapshot, as_csv(tuple(altered[0]), list(reversed(altered)))),
            (self.rows, self.series, self.q),
        )
        for r in self.rows:
            changed = dict(
                r,
                viral_load='unknown',
                clinical_outcomes='complete',
                support_rows=999,
                previous_strict=0,
                risk='High risk',
                grade='arb',
                peak_flags=999,
                clean_histories=0,
            )
            self.assertEqual(rules.decide(changed), r['tier'])
            self.assertEqual(rules.matrix_status(changed), r['matrix'])

    def test_denominator_and_snapshot_drift_rejected(self):
        with self.assertRaises(ValueError):
            rules.assess(dict(self.snapshot, rna_version='removed'), self.host)
        for k in (
            'samples',
            'genes',
            'recorded_cells',
            'no_numeric_time',
            'structural_absences',
            'missing_in_source',
        ):
            altered = rules.csv_records(self.host)
            altered[0][k] = str(int(altered[0][k]) + 1)
            with self.subTest(k=k), self.assertRaises(ValueError):
                rules.assess(self.snapshot, as_csv(tuple(altered[0]), altered))
        for k, v in [
            ('common_rows', 20),
            ('flagged', 0),
            ('balanced', 99),
            ('screened', 21),
            ('first_h', '99'),
            ('genes', 42),
        ]:
            with self.subTest(k=k), self.assertRaises(ValueError):
                rules.validate_unit({**self.rows[0], k: v})
        copy = deepcopy(self.rows)
        copy[0]['tier'] = 'Review'
        with self.assertRaises(ValueError):
            rules.check_archive_rows(copy, rules.check_archive())

    def test_frozen_evidence_tampering(self):
        with TemporaryDirectory() as scratch:
            f = Path(scratch) / 'archive'
            shutil.copytree(rules.BASE, f)
            with patch.object(rules, 'BASE', f):
                rules.check_archive()
                for name in ('measurements.csv', 'context.csv', 'overlap.csv', 'freeze.json'):
                    p = f / name
                    orig = p.read_bytes()
                    p.write_bytes(orig + b' ')
                    with self.assertRaises(ValueError):
                        rules.check_archive()
                    p.write_bytes(orig)
                (f / 'extra.json').write_text('{}')
                with self.assertRaises(ValueError):
                    rules.check_archive()

    def test_summary_is_offline_and_aggregate_only(self):
        for filename, contents in self.outputs.items():
            self.assertEqual((ROOT / filename).read_text(), contents)
            self.assertNotRegex(
                contents,
                r'(?i)(sample_key|label_key|/Users/|\.work/|GSM\d{6}|SRR\d{6}|group_code|subject_id)',
            )
        html = self.outputs['catalog/rna-quality.html']
        self.assertNotRegex(html, r'<(?:script|iframe|img|link)\b|\bsrc=|on(?:load|click)=')
        self.assertEqual(
            re.findall(r'<details class="series" id="([^"]+)">', html), [s['accession'] for s in self.series]
        )
        self.assertEqual(html.count('rel="noopener noreferrer"'), 19)
        self.assertIn('406 of 418', html)
        self.assertEqual(
            re.findall(r'style="width:([\d.]+)%"', html),
            [
                format(100 * r['screened'] / r['trajectories'], '.4f')
                for r in self.series
                if r['priority_units']
            ],
        )


def visit(t, ref=False, key='a', flag=False, ratio=False, rep=False):
    return dict(
        label_key=key,
        group_code='g',
        specimen='tissue',
        unit='scope',
        nominal_hours=str(t),
        visit='base' if t == '' else str(t),
        reference_visit=str(ref),
        replicate=str(rep),
        normalized_anchor=ratio,
        flagged=flag,
    )


class RNATrajectories(unittest.TestCase):
    def test_no_screening_no_earlier_reference_substitution(self):
        rows = [visit(-192), visit(-24, True), visit(0, True, flag=True), visit(24), visit(48)]
        a = profiles.longitudinal(rows)
        self.assertEqual((a['scheduled'], a['direct'], a['screened']), (1, 1, 0))
        self.assertEqual(rows[1]['analysis_role'], 'Other reference')
        self.assertEqual(rows[0]['analysis_role'], 'Outside window')
        self.assertFalse(any(x['screened_row'] for x in rows))
        rows[2]['flagged'] = False
        b = profiles.longitudinal(rows)
        self.assertEqual(b['screened_rows'], 3)
        self.assertEqual(b['common_rows'], 3)

    def test_duplicate_time_or_replicate_excludes_whole_record(self):
        for extra in (visit('5.0'), visit(7, rep=True)):
            rows = [visit(0, True), visit(5), visit(6), extra]
            a = profiles.longitudinal(rows)
            self.assertEqual((a['ambiguous'], a['anchors'], a['scheduled'], a['screened']), (1, 1, 0, 0))
            self.assertFalse(any(x['screened_row'] for x in rows))

    def test_no_hour_imputation_or_group_mixing(self):
        p = [visit('', True), visit(-12), visit(2), visit(5)]
        a = profiles.longitudinal(p)
        self.assertEqual((a['screened'], a['untimed'], a['timed_screened']), (1, 1, 0))
        self.assertEqual(p[0]['nominal_hours'], '')
        self.assertFalse(p[1]['screened_row'])
        for k in ('group_code', 'specimen', 'unit', 'label_key'):
            with self.assertRaises(ValueError):
                profiles.visits([p[0], dict(p[2], **{k: 'other'})])
        with self.assertRaises(ValueError):
            profiles.visits([visit(0, True), visit('nan')])
        with self.assertRaises(ValueError):
            profiles.visits([visit('', True), visit(0, True)])

    def test_pair_locked_before_flags_with_earliest_tie(self):
        v = [visit(0, True), visit(1, flag=True), visit(2), visit(3)]
        a = profiles.longitudinal(v)
        self.assertEqual((a['first_h'], a['second_h']), ('1', '2'))
        self.assertEqual((a['common_before'], a['balanced'], a['screened'], a['screened_rows']), (1, 0, 1, 3))
        self.assertTrue(v[0]['screened_row'])
        self.assertFalse(any(x['common_row'] for x in v))

    def test_no_conflation_of_ratio_or_single_pairs(self):
        v = [visit(-24, True, ratio=True), visit(24), visit(72)]
        a = profiles.longitudinal(v)
        self.assertEqual(
            (a['scheduled'], a['ratio_repeats'], a['direct'], a['screened'], a['paired']), (1, 1, 0, 0, 0)
        )
        b = profiles.longitudinal([visit(0, True), visit(24)])
        self.assertEqual((b['paired'], b['screened']), (1, 0))
        c = profiles.longitudinal([visit(12), visit(24), visit(36)])
        self.assertEqual((c['anchors'], c['screened']), (0, 0))

    def test_private_export_and_replay_are_exact(self):
        data = {k: 'unlinked test data\n' for k in profiles.PRIVATE_OUTPUTS}
        with TemporaryDirectory() as root:
            target = Path(root) / 'local'
            profiles.save_new(target, data)
            profiles.verify_private(target, data)
            with self.assertRaises(ValueError):
                profiles.save_new(target, data)
            different = {**data, 'sample_qc.csv': 'some other data'}
            with self.assertRaises(ValueError):
                profiles.verify_private(target, different)
            (target / 'extra.txt').write_text('test')
            with self.assertRaises(ValueError):
                profiles.verify_private(target, data)
        with self.assertRaises(ValueError):
            profiles.save_new(ROOT / 'catalog/rna-private-test', data)


@unittest.skipUnless(find_spec('numpy') and find_spec('scipy'), 'Optional pinned scientific environment')
class RNAProfiles(unittest.TestCase):
    def test_scale_and_invalid_statistics(self):
        import numpy as np

        self.assertTrue(np.all(profiles.robust_scores([1] * 8) == 0))
        z = profiles.robust_scores([-2, -1, 0, 0, 0, 1, 2, 300])
        self.assertGreater(z[-1], 4)
        for v in ([1, 2, 3, 4], [1, 2, np.inf, 4, 5], [1, 2, np.nan, 4, 5]):
            with self.assertRaises(ValueError):
                profiles.robust_scores(v)

    def test_constant_duplicates_and_mask_identity(self):
        import numpy as np

        rng = np.random.default_rng(6)
        d = rng.normal(size=(9, 200))
        d[1] = d[0]
        d[4] = 0
        d[5, :10] = np.nan
        d[6, :11] = np.nan
        rows = [dict(accession='array', reference_visit='False') for _ in d]
        m = defaultdict(list)
        mask = np.ones(200, dtype=bool)
        profiles.diagnostics(d, rows, mask, m)
        profiles.mark_flags(m)
        self.assertEqual([i for i, x in enumerate(rows) if x['duplicate']], [0, 1])
        self.assertTrue(rows[4]['invalid'])
        self.assertFalse(rows[5]['sparse'])
        self.assertTrue(rows[6]['sparse'])
        mask[0] = False
        self.assertNotEqual(profiles.fingerprint(mask, d[0]), profiles.fingerprint(~mask, d[0]))

    def test_baseline_ratio_requires_unity_and_positive_values(self):
        import numpy as np

        d = np.random.default_rng(7).uniform(0.1, 2, (9, 200))
        d[0:2] = 1
        rows = [dict(accession='GSE253685', reference_visit=str(i < 2)) for i in range(len(d))]
        mask = np.ones(200, dtype=bool)
        matches = defaultdict(list)
        profiles.diagnostics(d, rows, mask, matches)
        self.assertTrue(rows[0]['normalized_anchor'])
        self.assertFalse(rows[1]['invalid'])
        self.assertEqual(len(matches), 7)
        for i, v in [(0, 1.001), (4, -1)]:
            wrong = d.copy()
            wrong[i, 0] = v
            with self.assertRaises(ValueError):
                profiles.diagnostics(wrong, rows, mask, defaultdict(list))

    def test_count_like_tables_reject_bad_cells(self):
        import numpy as np

        d = np.random.default_rng(8).integers(1, 100, (9, 200)).astype(float)
        rows = [dict(accession='GSE117580', reference_visit='False') for _ in d]
        for value in (-1, 1.5, np.nan, np.inf):
            d[0, 0] = value
            with self.assertRaises(ValueError):
                profiles.diagnostics(d, rows, np.ones(200, dtype=bool), defaultdict(list))
