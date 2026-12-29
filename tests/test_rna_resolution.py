"""Aggregate and synthetic checks for additive RNA provenance metadata."""

from copy import deepcopy
from importlib.util import find_spec
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rna_resolution as review  # noqa: E402
import rna_review_start as start  # noqa: E402
import rna_watch as watch  # noqa: E402


class Register(unittest.TestCase):
    def test_review_coverage_and_decisions(self):
        current = review.verify_review()
        self.assertEqual(len(current), 42)
        self.assertEqual(len({v['url'] for v in current.values()}), 42)
        self.assertEqual(
            [len(current['papers-' + k]['facts']['items']) for k in ['duke', 'imp', 'vax', 'cvia', 'anchor']],
            [32, 7, 12, 44, 19],
        )
        all_claims = review.read(review.BASE / 'decisions.csv')
        self.assertEqual(
            {r['study'] for r in all_claims if r['status'] in ('conflict', 'unavailable')},
            {'P0003', 'P0004', 'P0012', 'P0101'},
        )
        self.assertEqual([r['claim'] for r in all_claims if r['status'] == 'resolved'], ['C-flow'])

    def test_watch_is_pinned_and_cannot_be_altered(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'watch.json').write_bytes((watch.BASE / 'watch.json').read_bytes() + b' ')
            with patch.object(watch, 'BASE', folder), self.assertRaises(ValueError):
                watch.reviewed()

    def test_distribution_checks_reject_same_total_but_different_groups(self):
        original = watch.reviewed()
        rows = review.read(review.BASE / 'denominators.csv')
        for code, key, value in [
            ('NCT01910519', 'STARTED', [34, 16]),
            ('NCT01910519', 'outcome_denominators', [[35, 15]] * 9),
            ('NCT03300050', 'STARTED', [20, 16, 5, 15, 10]),
            ('dream-access', 'canDownload', True),
            ('GSE73072', 'arm_fields', ['new field']),
            ('imperial-runs', 'samples', 118),
            ('vax-demographics', 'histories', {'ARM3709': 15, 'ARM3710': 35}),
        ]:
            tampered = deepcopy(original)
            tampered[code]['facts'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.confirm_counts(tampered, rows)
        record = next(x for x in rows if x['population'] == 'Reported enrollment')
        record['counts'] = '20|14|5|16|10'
        with self.assertRaises(ValueError):
            review.confirm_counts(original, rows)

    def test_vector_errors(self):
        for row in (
            dict(counts='3|4', ordering='a|a', total='7'),
            dict(counts='3|4', ordering='a|b', total='8'),
            dict(counts='3|-1', ordering='a|b', total='2'),
        ):
            with self.assertRaises(ValueError):
                review.vector(row)

    def test_no_private_package_on_source_change(self):
        for state in ('review required', 'unchanged'):
            fake = {'outcome': state, 'sources': {}, 'unavailable': {}}
            with (
                patch.object(watch, 'for_capture', return_value=watch.reviewed()),
                patch.object(watch, 'replay', return_value=fake),
                self.assertRaisesRegex(ValueError, 'Re-adjudicate'),
            ):
                review.products(Path('no-bundle'), Path('no-capture'))

    def test_cannot_overwrite_existing_directory(self):
        with TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            review.save(Path(tmp), {})


def imperial():
    row = dict(
        source_sample='col1', local_label='a', value_column='x', visit='0', arm='combined release', trial=''
    )
    fields = {
        'Source Name': 'col1',
        'Characteristics[individual]': 'a',
        'Factor Value[time]': '0',
        'Unit[time unit]': 'day',
        'Comment[ENA_SAMPLE]': 'SEC',
        'Comment[BioSD_SAMPLE]': 'PRIMARY',
        'Comment[ENA_EXPERIMENT]': 'EXP',
        'Comment[ENA_RUN]': 'RUN',
    }
    sheet = [{**fields, 'Comment[SUBMITTED_FILE_NAME]': f'x_R{i}_001.fastq.gz'} for i in ('1', '2')]
    run = dict(
        run_accession='RUN',
        study_accession='PRJEB62868',
        sample_accession='PRIMARY',
        secondary_sample_accession='SEC',
        experiment_accession='EXP',
        sample_alias='E-MTAB-13038:x',
    )
    return [row], sheet, [run]


class TechnicalJoins(unittest.TestCase):
    def test_nasal_pair_identity_and_prohibition_on_inferred_trial(self):
        review.validate_nasal(*imperial())
        for pos, key, new in [
            (0, 'trial', 'NCT02755948'),
            (0, 'arm', 'inferred'),
            (0, 'visit', '2'),
            (1, 'Comment[ENA_SAMPLE]', 'PRIMARY'),
            (1, 'Comment[ENA_RUN]', 'ELSE'),
            (1, 'Comment[SUBMITTED_FILE_NAME]', 'x_R2_001.fastq.gz'),
            (2, 'sample_alias', 'E-MTAB-13038:col1'),
            (2, 'study_accession', 'other'),
        ]:
            items = imperial()
            items[pos][0][key] = new
            with self.subTest(key=key), self.assertRaises(ValueError):
                review.validate_nasal(*items)

    def test_exact_cel_names_only(self):
        sample = 'GSM0000001'
        base = 'ftp://example.org/' + sample
        self.assertEqual(review.cel_name(sample, base + '_Example_A.CEL.gz'), 'Example_A.CEL')
        for link in (
            base + '0_bad.CEL.gz',
            base + '_name.CEL',
            base + '_x.cel.gz',
            base + '_bad?.CEL.gz',
            base + '_../x.CEL.gz',
        ):
            with self.assertRaises(ValueError):
                review.cel_name(sample, link)

    def test_cohort_fact_does_not_overwrite_early_treatment(self):
        row = dict(
            accession='GSE73072',
            study='P0003',
            unit='GSE73072 / DEE4',
            arm='intervention unknown',
            local_label='DEE 4 synthetic',
            visit='hour 0',
            trial='',
            source_sample='GSM41',
            value_column='GSM41',
        )
        labels = {
            'field subject': ['DEE 4 synthetic'],
            'field time point': ['hour 0'],
            '!Sample_supplementary_file': ['ftp://example.org/GSM41_array1.CEL.gz'],
        }
        self.assertEqual(review.geo_check(row, labels, 0), 'array1.CEL')
        with self.assertRaises(ValueError):
            review.geo_check(dict(row, arm='untreated'), labels, 0)
        with self.assertRaises(ValueError):
            review.geo_check(dict(row, visit='hour 1'), labels, 0)

    def test_recovered_visit_offsets_require_matching_file(self):
        arm = review.CVIA_ORDER[0]
        row = dict(
            accession='GSE217770',
            value_column='P02-2',
            local_label='P2',
            visit='Day 0',
            arm=arm,
            trial='NCT03300050',
            source_sample='GSM0000001',
            recovered='True',
            group_code='G03',
        )
        title = f'Group 1 {arm} Day 0 [P2-1]'
        url = 'ftp://ftp.ncbi.nlm.nih.gov/geo/samples/GSM0000nnn/GSM0000001/suppl/GSM0000001_P02-2_processed.txt.gz'
        fields = {
            '!Sample_title': [title],
            '!Sample_supplementary_file_1': [url],
            'field treatment': [arm],
            'field time': ['Day 0'],
        }
        review.geo_check(row, fields, 0)
        for update in (dict(value_column='P02-1'), dict(recovered='False'), dict(group_code='G02')):
            with self.assertRaises(ValueError):
                review.geo_check({**row, **update}, fields, 0)

    def test_duplicate_or_orphaned_samples_rejected(self):
        with self.assertRaises(ValueError):
            review.technical([{'sample_key': 'a'}], [], Path('.'), [])
        with self.assertRaises(ValueError):
            review.technical([{'sample_key': 'b'}, {'sample_key': 'b'}], [], Path('.'), [])


@unittest.skipUnless(find_spec('anndata') and find_spec('pandas'), 'optional host environment')
class Loader(unittest.TestCase):
    @staticmethod
    def sample():
        import anndata as ad
        import numpy as np
        import pandas as pd

        obs = pd.DataFrame(
            {
                'history': ['h1', 'h2'],
                'study': ['P0003', 'P0102'],
                'arm': ['unknown', 'active'],
                'selected': [True, True],
            },
            index=['r1', 'r2'],
        )
        original = ad.AnnData(np.array([[1.0], [2.0]]), obs=obs)
        extra = obs.astype(str)
        extra['review_status'] = ['cohort only', 'resolved']
        extra['review_open_assignment'] = ['True', 'False']
        return original, extra.iloc[::-1].copy()

    def test_joins_by_name_across_permutations_and_retains_source(self):
        data, rows = self.sample()
        output = start.attach(data, rows)
        self.assertEqual(list(output.obs.review_status), ['cohort only', 'resolved'])
        self.assertEqual(list(output.obs.review_open_assignment), [True, False])
        self.assertEqual(list(output.obs.arm), ['unknown', 'active'])
        self.assertEqual(output.X.tolist(), [[1.0], [2.0]])
        with self.assertRaises(ValueError):
            start.attach(data, rows)

    def test_mismatched_arms_and_missing_or_duplicate_keys_fail(self):
        data, rows = self.sample()
        with self.assertRaises(ValueError):
            start.attach(data, rows[:1])
        rows.loc['r1', 'arm'] = 'untreated'
        with self.assertRaises(ValueError):
            start.attach(data, rows)
        rows.index = ['r1', 'r1']
        with self.assertRaises(ValueError):
            start.attach(data, rows)


class FutureEvidence(unittest.TestCase):
    @staticmethod
    def records(code, n):
        links = []
        rows = []
        keys = []
        for i in range(n * 2):
            links.append(dict(study=code, source_key=f'file{i}', sample_key=f's{i}'))
            rows.append(dict(study=code, sample_key=f's{i}', history=f'h{i // 2}'))
            value = str(int(i < 28)) if code == 'P0004' else ('NCT02755948' if i < 4 else 'NCT04204993')
            keys.append(dict(source_key=f'file{i}', assignment=value))
        return keys, links, rows

    def test_duke_training_subset_cannot_resolve_the_study(self):
        keys, links, rows = self.records('P0004', 21)
        result = review.candidate_coverage('P0004', keys[:26], links, rows)
        self.assertEqual(result['histories_matched'], 13)
        self.assertFalse(result['ready_for_source_review'])
        self.assertIsNone(result['consistent_with_aggregate'])
        result = review.candidate_coverage('P0004', keys[::2], links, rows)
        self.assertTrue(result['ready_for_source_review'])
        self.assertFalse(result['full_profile_coverage'])
        self.assertFalse(result['decision_changed'])
        keys[0]['assignment'] = '0'
        with self.assertRaises(ValueError):
            review.candidate_coverage('P0004', keys, links, rows)
        keys[1]['assignment'] = '0'
        self.assertFalse(review.candidate_coverage('P0004', keys, links, rows)['ready_for_source_review'])

    def test_imperial_all_source_names_needed_and_no_inference(self):
        keys, links, rows = self.records('P0012', 5)
        result = review.candidate_coverage('P0012', keys[::2], links, rows)
        self.assertTrue(result['full_history_coverage'])
        self.assertFalse(result['ready_for_source_review'])
        result = review.candidate_coverage('P0012', keys, links, rows)
        self.assertTrue(result['ready_for_source_review'])
        self.assertFalse(result['decision_changed'])
        self.assertNotIn('source_key', result)
        for bad in [
            keys + keys[:1],
            [dict(keys[0], assignment='A')],
            [dict(keys[0], additional='unwanted')],
            [dict(keys[0], source_key='other')],
            [],
        ]:
            with self.assertRaises(ValueError):
                review.candidate_coverage('P0012', bad, links, rows)

    def test_future_file_is_owner_only_and_never_written(self):
        keys, links, rows = self.records('P0012', 5)
        raw = review.table(keys)
        data = {'technical-keys.csv': review.table(links), 'review.csv': review.table(rows)}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'candidate.csv'
            path.write_bytes(raw)
            path.chmod(0o600)
            self.assertTrue(review.assess(path, 'P0012', data)['ready_for_source_review'])
            self.assertEqual(path.read_bytes(), raw)
            path.write_bytes(b'source_key,assignment,assignment\nf,1,1\n')
            with self.assertRaises(ValueError):
                review.assess(path, 'P0012', data)
