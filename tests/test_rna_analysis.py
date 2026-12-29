"""Synthetic guards for the optional private RNA derivative. No participant records in these tests."""

from importlib.util import find_spec
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rna_analysis as analysis  # noqa: E402
import rna_recovery as recovery  # noqa: E402
import rna_start as start  # noqa: E402
import rna_study as study  # noqa: E402


def series():
    return [
        dict(
            sample_key=f'key{i}',
            history='h',
            study='P0001',
            label_key='l',
            specimen='whole blood',
            accession=study.DUKE,
            unit='u',
            subtype='H3N2',
            arm='cohort only',
            source_block='',
            event='challenge',
            group_code='g',
            analysis_role='Follow-up' if i else 'Reference',
            nominal_hour=t,
            source_hour=t,
            replicate='False',
            flagged='False',
            priority_row='True',
            array_batch='',
            assay_units='array',
            recovered=False,
        )
        for i, t in enumerate((0.0, 12.0, 24.0))
    ]


class StudyDecisions(unittest.TestCase):
    def test_study_coverage_is_distinct_from_trial_count(self):
        table = study.study_table()
        self.assertEqual(len(table), 11)
        self.assertEqual(len({r['family'] for r in table.values()}), 7)
        self.assertEqual(len({r['protocol'] for r in table.values() if r['protocol']}), 4)
        for a in study.SEASONS:
            self.assertEqual(table[a + ' / PBMC']['trial'], 'NCT02154061')
            self.assertEqual(table[a + ' / PBMC']['family'], 'GSE120719')
        self.assertEqual(table['E-MTAB-13038 / nasal']['trial'], '')
        self.assertEqual(table['GSE102012 / blood']['platform'], 'GPL13158')

    def test_report_and_registration_coverage(self):
        cohorts = study.study_table()
        papers, trials = study.evidence_tables(cohorts)
        self.assertEqual(len(papers), 11)
        self.assertEqual(len(trials), 7)
        self.assertEqual(len([r for r in trials.values() if r['accessions'] == study.NASAL]), 2)
        self.assertEqual(set(trials['NCT02154061']['accessions'].split('|')), set(study.SEASONS))
        self.assertIn('GSE120717', papers['34174187']['accessions'])
        cohorts['E-MTAB-13038 / nasal']['trial'] = 'NCT04204993'
        with self.assertRaisesRegex(ValueError, 'trial link'):
            study.evidence_tables(cohorts)
        cohorts = study.study_table()
        cohorts['GSE61754 / blood']['report_pmids'] = '26801061'
        with self.assertRaisesRegex(ValueError, 'study report'):
            study.evidence_tables(cohorts)

    def test_trial_starts_keep_their_group_keys_and_do_not_replace_enrollment(self):
        sample = {
            'resultsSection': {
                'participantFlowModule': {
                    'groups': [{'id': 'A'}, {'id': 'B'}],
                    'periods': [
                        {
                            'milestones': [
                                {
                                    'type': 'STARTED',
                                    'achievements': [
                                        {'groupId': 'B', 'numSubjects': '3'},
                                        {'groupId': 'A', 'numSubjects': '5'},
                                    ],
                                }
                            ]
                        }
                    ],
                }
            }
        }
        self.assertEqual(study.start_totals(sample), [5, 3])
        self.assertEqual(study.start_totals({}), [])
        sample['resultsSection']['participantFlowModule']['groups'].append({'id': 'C'})
        with self.assertRaisesRegex(ValueError, 'flow groups'):
            study.start_totals(sample)
        _, trials = study.evidence_tables(study.study_table())
        record = trials['NCT03300050']
        self.assertEqual((record['registered_enrollment'], record['total_starts']), ('65', '66'))
        self.assertEqual(trials['NCT01910519']['started_by_group'], '35|15')
        self.assertEqual(trials['NCT00993083']['total_starts'], '')

    def test_repository_aggregate_counts_human_arms_once(self):
        entries = [
            dict(
                id={'category': 'Count', 'pivotTable': f'table {i}'},
                armAccessions='A; B; control',
                armCounts='3; 7; 1',
            )
            for i in range(3)
        ]
        self.assertEqual(study.arm_counts(entries, {'A', 'B'}), {'A': 3, 'B': 7})
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            study.arm_counts(entries[:2], {'A', 'B'})
        entries[-1]['armCounts'] = '4; 6; 1'
        with self.assertRaisesRegex(ValueError, 'disagree'):
            study.arm_counts(entries, {'A', 'B'})

    def test_scoped_rights(self):
        with TemporaryDirectory() as d:
            p = Path(d) / 'rights.json'
            r = dict(
                scope='local group analysis of public POLIS host data',
                date='2026-12-28',
                basis='user confirmation',
                redistribution='not attested',
            )
            p.write_text(json.dumps(r))
            self.assertEqual(analysis.attestation(p), r)
            for change in ({'redistribution': 'yes'}, {'scope': 'unrestricted'}, {'basis': 'open listing'}):
                p.write_text(json.dumps(r | change))
                with self.assertRaises(ValueError):
                    analysis.attestation(p)

    def test_mapping_uses_local_codes(self):
        self.assertEqual(study.SOURCE_GROUP[study.OXFORD]['G01'], 'Control')
        self.assertEqual(study.TRIAL_GROUP['G01'], '4')
        self.assertNotIn(study.SINGAPORE, study.SOURCE_GROUP)
        self.assertEqual(study.SOURCE_GROUP[study.SEASONS[1]]['G02'], 'Yes')

    def test_oxford_nominal_and_actual_time_are_distinct(self):
        source = {
            'accession': 'a',
            'platform': 'GPL10558',
            'title': 'RNA_0hours_subjectQ',
            'description': 'Q_t0',
            'field vaccination status': 'Control',
            'field timepoint': 'Pre-challenge',
        }
        cross = dict(local_label='Q', source_sample='a', value_column='a', sample_key='s')
        info = study.study_table()['GSE61754 / blood']
        record = dict(
            accession=study.OXFORD,
            group_code='G01',
            visit='Pre-challenge',
            nominal_hours='',
            catalog_links='P0005',
            report_pmid='25345603',
            unit=info['unit'],
            sample_key='s',
            analysis_role='Reference',
            reference_visit='True',
        )
        checked = study.annotation(record, cross, source, info)
        self.assertEqual(checked['nominal_hour'], 0)
        self.assertIsNone(checked['source_hour'])
        for bad in (
            {'description': 'Q_t24'},
            {'title': 'RNA_12hours_subjectQ'},
            {'field vaccination status': 'Vaccinee'},
            {'platform': 'GPL13158'},
        ):
            with self.assertRaises(ValueError):
                study.annotation(record, cross, source | bad, info)

    def test_treatment_at_baseline_does_not_define_an_arm(self):
        info = study.study_table()['GSE107990 / PBMC']
        cross = dict(local_label='X', source_sample='a', value_column='a', sample_key='s')
        for day, treatment in ((0, 'None'), (7, 'Vaxigrip influenza vaccine')):
            r = dict(
                accession=study.SINGAPORE,
                group_code='',
                visit=f'Day {day}',
                nominal_hours=str(day * 24),
                catalog_links='P0198',
                report_pmid='',
                unit=info['unit'],
                sample_key='s',
                analysis_role='Follow-up' if day else 'Reference',
                reference_visit=str(not day),
            )
            s = {
                'accession': 'a',
                'platform': 'GPL10558',
                'title': f'X_D{day}_batch6R',
                'field microarray batch': '6R',
                'field subject id': 'X',
                'field time point': r['visit'],
                'field treatment': treatment,
                'field cell type': 'PBMC',
            }
            self.assertEqual(study.annotation(r, cross, s, info)['arm'], 'seasonal vaccine')
            with self.assertRaises(ValueError):
                study.annotation(r, cross, s | {'field microarray batch': '6F'}, info)
            with self.assertRaises(ValueError):
                study.annotation(r, cross, s | {'field treatment': 'placebo'}, info)

    def test_technical_views_exclude_incompatible_strata(self):
        base = series()[1] | dict(reference_hour=0, batch_status='unreported')
        self.assertEqual(analysis.panel_for(base), 'blood_12h')
        for change in (
            dict(arm='prior vaccine'),
            dict(subtype='H1N1'),
            dict(study='P0004'),
            dict(nominal_hour=11.99),
            dict(specimen='nasal scrape'),
            dict(reference_hour=-30),
            dict(event='vaccination'),
            dict(analysis_role='Other reference'),
        ):
            self.assertEqual(analysis.panel_for(base | change), '')
        seasonal = base | dict(
            study='P0198',
            specimen='PBMC',
            event='vaccination',
            nominal_hour=168,
            arm='seasonal vaccine',
            batch_status='single',
        )
        self.assertEqual(analysis.panel_for(seasonal), 'pbmc_day7')
        for change in (
            dict(batch_status='multiple'),
            dict(batch_status='unreported'),
            dict(study='P0203', arm='antibiotic'),
            dict(nominal_hour=167.99),
        ):
            self.assertEqual(analysis.panel_for(seasonal | change), '')

    def test_reference_is_scoped_not_positional(self):
        one = series()
        two = [
            dict(r, history='other', sample_key='other' + r['sample_key'], study='P0002') for r in series()
        ]
        rows = [*one[1:], *two, one[0]]
        analysis.annotate_visits(rows)
        self.assertEqual([r['reference_key'] for r in rows], ['key0'] * 2 + ['otherkey0'] * 3 + ['key0'])
        self.assertEqual([r['panel'] for r in rows].count('blood_12h'), 1)

    def test_references_and_visits_cannot_be_duplicated(self):
        for change in (
            dict(analysis_role='Reference'),
            dict(nominal_hour=0),
            dict(arm='wrong'),
            dict(replicate='True'),
            dict(sample_key='key0'),
            dict(array_batch='5'),
        ):
            rows = series()
            rows[1].update(change)
            with self.assertRaises(ValueError):
                analysis.annotate_visits(rows)

    def test_reference_flag_does_not_move_baseline(self):
        rows = series()
        rows[0]['flagged'] = 'True'
        rows.append(
            rows[0]
            | dict(
                analysis_role='Other reference',
                sample_key='previous',
                nominal_hour=-30,
                source_hour=-30,
                flagged='False',
            )
        )
        for r in rows:
            r['priority_row'] = 'False'
        analysis.annotate_visits(rows)
        self.assertFalse(any(r['selected'] for r in rows))
        self.assertEqual({r['reference_key'] for r in rows}, {'key0'})
        self.assertEqual(sum(r['schedule_ok'] for r in rows), 3)

    def test_extra_reference_not_used_and_calendar_gap_preserved(self):
        rows = series()
        rows[0].update(nominal_hour=-30, source_hour=-30)
        analysis.annotate_visits(rows)
        self.assertEqual(rows[1]['nominal_gap_h'], 42)
        self.assertFalse(rows[1]['panel'])
        ox = series()
        ox[0]['source_hour'] = None
        analysis.annotate_visits(ox)
        self.assertTrue(all(r['nominal_gap_h'] is None for r in ox))

    def test_frozen_exclusions_and_recovery_differ(self):
        rows = series()
        rows[1]['flagged'] = 'True'
        with self.assertRaisesRegex(ValueError, 'selection'):
            analysis.annotate_visits(rows)
        rows = [r | {'recovered': True} for r in series()]
        analysis.annotate_visits(rows)
        self.assertTrue(all(r['selected'] and not r['frozen_selection'] for r in rows))

    def test_no_clinical_columns_in_derivative(self):
        self.assertFalse(
            {
                'outcome',
                'shedding',
                'titer',
                'sex',
                'age',
                'severity',
                'symptom',
                'local_label',
                'source_sample',
                'value_column',
            }
            & set(analysis.META)
        )
        self.assertTrue(
            {'unit', 'study', 'family', 'history', 'reference_key', 'arm', 'segment'} <= set(analysis.META)
        )

    def test_refuse_existing_output_and_unverified_files(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            with self.assertRaises(ValueError):
                analysis.save(path, [], {})
            file = path / 'paired.h5ad'
            file.write_bytes(b'example')
            (path / 'SHA256SUMS').write_text('0' * 64 + '  paired.h5ad\n')
            with self.assertRaises(ValueError):
                start._verify(file)


@unittest.skipUnless(find_spec('numpy') and find_spec('scipy'), 'Optional host environment')
class Transformations(unittest.TestCase):
    def test_midpoint_ranks_ties_and_monotone_invariance(self):
        import numpy as np

        v = np.array([[1.0, 2.0, 2.0, 9.0]])
        ranks = analysis.percentiles(v)
        np.testing.assert_allclose(ranks, [[12.5, 50, 50, 87.5]])
        np.testing.assert_array_equal(analysis.percentiles(np.log2(v)), ranks)
        for bad in ([[1, 2, np.nan]], [[0, 0, 0]], [[0, np.inf, 1]]):
            with self.assertRaises(ValueError):
                analysis.percentiles(np.array(bad))

    def test_structure_uses_total_gene_variation(self):
        import numpy as np

        x = [[0, 0], [2, 0], [4, 0], [6, 0]]
        self.assertEqual(analysis.stratification_share(x, ['a', 'a', 'b', 'b']), 0.8)
        self.assertEqual(analysis.stratification_share(x, ['a', 'b', 'b', 'a']), 0)
        for labels in (['a', 'b'], ['a'] * 4, ['a', 'b', 'b', None], ['a', 'b', 'b', '']):
            with self.assertRaises(ValueError):
                analysis.stratification_share(x, labels)
        for bad in (np.ones((4, 2)), np.full((4, 2), np.nan), np.ones(4)):
            with self.assertRaises(ValueError):
                analysis.stratification_share(bad, ['a', 'b', 'b', 'b'])

    def test_only_normalized_counts_get_log1p(self):
        import numpy as np

        v = np.array([[0.0, 3.0], [-3.0, 4.0]])
        x = np.array([[1.0, 1.0], [-4.0, 1.0]])
        np.testing.assert_allclose(analysis.paired_change(v, x, [True, False]), [[-1, 1], [1, 3]])
        with self.assertRaises(ValueError):
            analysis.paired_change(v, x, [True, True])

    def test_cross_accession_vector_reuse(self):
        import numpy as np

        with self.assertRaisesRegex(ValueError, 'Identical'):
            analysis.audit_shared([{}, {}], np.array([[1.0, 0.0], [1.0, -0.0]]))

    def test_shift_identity_rejects_swaps_duplicates_and_held_out_error(self):
        import numpy as np

        rng = np.random.default_rng(106)
        x, y = rng.integers(0, 300, size=(2, 1000))
        scale = rng.random(1000) * 2
        m = np.column_stack([np.log2(x + 0.4) + scale, np.log2(0.8 * y + 0.4) + scale, rng.random(1000)])
        self.assertLess(recovery.check_shift(x, y, m, 0, 1), 1e-7)
        damaged = m.copy()
        damaged[91, 1] += 0.01
        for bad in (damaged, m[:, [0, 2, 1]], m[:, [0, 1, 1]]):
            with self.assertRaises(ValueError):
                recovery.check_shift(x, y, bad, 0, 1)
        with self.assertRaises(ValueError):
            recovery.check_shift(x, y[::-1], m, 0, 1)


@unittest.skipUnless(find_spec('anndata'), 'Optional host environment')
class FocusedPanels(unittest.TestCase):
    def setUp(self):
        import anndata as ad
        import numpy as np
        import pandas as pd

        self.name = 'blood_12h'
        rows = []
        for key, cohort, arm, bad in [
            ('a', 'P0001', 'cohort only', False),
            ('b', 'P0005', 'comparison', True),
        ]:
            for i in (0, 1):
                rows.append(
                    dict(
                        sample=key + str(i),
                        history=key,
                        study=cohort,
                        accession=cohort,
                        unit=cohort,
                        arm=arm,
                        event='challenge',
                        specimen='whole blood',
                        panel=self.name if i else '',
                        nominal_hour=12 * i,
                        reference_hour=0,
                        reference_key=key + '0',
                        array_batch='',
                        analysis_role='Follow-up' if i else 'Reference',
                        flagged=bad and not i,
                        batch_status='unreported',
                        selected=not bad,
                        schedule_ok=True,
                        history_clean=not bad,
                    )
                )
        obs = pd.DataFrame(rows).set_index('sample')
        x = np.array([[1, 2, 3, 20], [3, 2, 2, 1], [2, 2, 5, np.nan], [2, 8, 5, np.nan]], dtype=float)
        genes = pd.Index(['g1', 'g2', 'g3', 'g4'])
        mask = pd.DataFrame({'P0001': [True] * 4, 'P0005': [True, True, True, False]}, index=genes)
        self.data = ad.AnnData(
            x, obs=obs, var=pd.DataFrame(index=genes), varm={'measured': mask}, uns={'version': 'test'}
        )
        ctx = patch.dict(start.GENES, {self.name: 3})
        ctx.start()
        self.addCleanup(ctx.stop)

    def test_panel_intersects_first_and_links_by_key(self):
        import numpy as np

        # Follow-ups first and references in the opposite order.
        out = start.panel_data(self.data[[1, 3, 2, 0]].copy(), self.name)
        self.assertEqual(out.obs_names.tolist(), ['a1', 'b1'])
        self.assertEqual(out.var_names.tolist(), ['g1', 'g2', 'g3'])
        self.assertEqual(out.obs.reference_flagged.tolist(), [False, True])
        self.assertEqual(out.obs.selected.tolist(), [True, False])
        np.testing.assert_array_equal(out.layers['reference'], [[1, 2, 3], [2, 2, 5]])
        np.testing.assert_array_equal(out.layers['assay_change'], [[2, 0, -1], [0, 6, 0]])
        np.testing.assert_allclose(out.X, np.array([[2, -0.5, -1.5], [-0.5, 1.5, -1]]) * 100 / 3, rtol=1e-6)

    def test_panel_refuses_wrong_baseline_arm_or_batch(self):
        for sample, field, value in [
            ('a1', 'reference_key', 'b0'),
            ('a1', 'reference_key', 'absent'),
            ('a1', 'reference_key', 'a1'),
            ('a0', 'nominal_hour', -1),
            ('a1', 'array_batch', 'other'),
            ('b1', 'arm', 'prior vaccine'),
            ('a0', 'selected', False),
            ('a0', 'schedule_ok', False),
            ('a1', 'history', 'b'),
        ]:
            with self.subTest(field=field, value=value):
                data = self.data.copy()
                data.obs.loc[sample, field] = value
                with self.assertRaises(ValueError):
                    start.panel_data(data, self.name)

    def test_panel_refuses_new_gap_or_constant(self):
        import numpy as np

        for levels in ([1, np.nan, 3], [1, 1, 1]):
            data = self.data.copy()
            data.X[0, :3] = levels
            with self.assertRaises(ValueError):
                start.panel_data(data, self.name)
        self.data.varm['measured'].loc['g4', 'P0005'] = True
        with self.assertRaisesRegex(ValueError, 'gene axis'):
            start.panel_data(self.data, self.name)
