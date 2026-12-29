"""Adversarial checks for the targeted RNA review. No participant data or network required."""

from copy import deepcopy
from importlib.util import find_spec
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rna_adjudication as review  # noqa: E402
import rna_resolution as parent  # noqa: E402
import rna_review_evidence as evidence  # noqa: E402
import rna_review_start as reader  # noqa: E402
import rna_watch as watch  # noqa: E402


class SourceChecks(unittest.TestCase):
    def test_release_connected_to_both_ballots_and_every_disposition(self):
        lock = review.verify_review()
        self.assertEqual(lock['agreement']['screen_matched'], 91)
        self.assertEqual(lock['actions'], {'use': 23, 'restrict': 7, 'withhold': 9})
        self.assertEqual(len(watch.reviewed(legacy=True)), 42)
        self.assertEqual(len(watch.reviewed()), 68)

    def test_history_tamper(self):
        with TemporaryDirectory() as folder:
            target = Path(folder)
            for p in review.BASE.iterdir():
                (target / p.name).write_bytes(p.read_bytes())
            with patch.object(review, 'BASE', target):
                review.signatures()
                with (target / 'screen-a.csv').open('ab') as f:
                    f.write(b' ')
                with self.assertRaisesRegex(ValueError, 'screen-a'):
                    review.signatures()
            with patch.object(watch, 'ADJUDICATION', target):
                (target / 'watch.json').write_bytes(b'{}')
                with self.assertRaisesRegex(ValueError, 'Adjudicated baseline'):
                    watch.reviewed()

    def test_votes_cannot_lose_candidate_or_disagreement(self):
        original = [
            review.data('review.json')['agreement'],
            review.table('screen'),
            review.table('screen-a'),
            review.table('screen-b'),
            parent.read(parent.BASE / 'screen.csv'),
            review.table('screen-adjudicator'),
            watch.reviewed(),
        ]
        for variant in ('candidate', 'adjudicator', 'first_pass', 'version', 'index'):
            parts = deepcopy(original)
            row = next(r for r in parts[1] if r['record'] == 'MED:32601336')
            if variant == 'candidate':
                row['retained_for_review'] = 'no'
            if variant == 'adjudicator':
                parts[5] = [r for r in parts[5] if r['record'] != row['record']]
            if variant == 'first_pass':
                next(r for r in parts[2] if r['record'] == row['record'])['decision'] = 'retrieve'
            if variant == 'version':
                x = next(r for r in parts[1] if r['version_of'])
                x['version_of'] = x['record']
            if variant == 'index':
                row['index_digest'] = '0' * 64
            with self.subTest(variant=variant), self.assertRaises(ValueError):
                review.screen_check(*parts)

    def test_same_size_is_not_same_population(self):
        for label, new in [
            ('Serum pools', '16|13|15'),
            ('Registry full course', '17|13|2|15|9'),
            ('Registry study completion', '16|13|2|15|10'),
            ('Full course outside group 3', '17|13|0|15|9'),
            ('Selected day 21', '30|15'),
        ]:
            rows = review.table('denominators')
            next(x for x in rows if x['population'] == label)['counts'] = new
            with self.subTest(label=label), self.assertRaises(ValueError):
                review.check_denominators(rows, watch.reviewed(), review.data('methods-counts.json'))

    def test_legacy_cannot_refresh(self):
        with TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'replay only'):
            watch.capture(
                Path(tmp) / 'archive', watch.reviewed(legacy=True), downloader=lambda *a: self.fail()
            )

    def test_change_in_document_or_missing_source(self):
        source = watch.Source('study', 'document', 'https://example.org/study.pdf')
        a = watch.summarize(source, b'%PDF-1.5\none\n%%EOF')
        b = watch.summarize(source, b'%PDF-1.5\ntwo\n%%EOF')
        self.assertEqual(watch.delta({'study': a}, {'study': b}, {})[0]['change'], 'changed')
        with self.assertRaises(ValueError):
            watch.summarize(source, b'%PDF-1.5\none\n')
        self.assertEqual(watch.delta({'study': a}, {}, {'study': 'TimeoutError'})[0]['change'], 'unavailable')

    def test_versions_names_ids_availability_and_notice_edits(self):
        item = {
            'source': 'MED',
            'id': '1',
            'title': 'Example',
            'authorString': 'Smith J',
            'authorList': {'author': [{'firstName': 'Jane', 'initials': 'J'}]},
            'versionList': {'version': [{'id': 'first', 'versionNumber': 1}]},
            'commentCorrectionList': {
                'commentCorrection': [
                    {
                        'id': '2',
                        'source': 'MED',
                        'type': 'Erratum in',
                        'note': 'old',
                        'reference': 'reference',
                        'orderIn': 1,
                    }
                ]
            },
        }
        base = watch.paper_digest(item)
        for field, change in [
            ('authorString', 'Smith JK'),
            ('versionNumber', 3),
            ('dateOfRevision', '2099-01-01'),
            ('authorIdList', {'authorId': ['a']}),
            ('hasData', 'N'),
            ('hasPDF', 'N'),
            ('hasDbCrossReferences', 'Y'),
            ('inEPMC', 'N'),
            ('inPMC', 'N'),
            ('fullTextReceivedDate', '2026-01-01'),
        ]:
            with self.subTest(field=field):
                self.assertNotEqual(base, watch.paper_digest({**item, field: change}))
        for parent_key, key, field, value in [
            ('versionList', 'version', 'id', 'new'),
            ('authorList', 'author', 'firstName', 'Jean'),
            ('authorList', 'author', 'authorId', 'new'),
            ('commentCorrectionList', 'commentCorrection', 'note', 'new'),
            ('commentCorrectionList', 'commentCorrection', 'reference', 'new'),
        ]:
            changed = deepcopy(item)
            changed[parent_key][key][0][field] = value
            with self.subTest(field=field):
                self.assertNotEqual(base, watch.paper_digest(changed))
                self.assertEqual(
                    watch.paper_digest(item, legacy=True), watch.paper_digest(changed, legacy=True)
                )
        item['commentCorrectionList']['commentCorrection'][0]['orderIn'] = 9
        item['citedByCount'] = 300
        self.assertEqual(base, watch.paper_digest(item))

    def test_publication_api_uppercase_core(self):
        src = next(s for s in watch.sources() if s.key == 'papers-bridge')
        request = dict(queryString=watch.BRIDGE, cursorMark='*', resultType='CORE')
        page = dict(request=request, hitCount=1, resultList=dict(result=[dict(source='MED', id='36778336')]))
        self.assertIn('MED:36778336', watch.papers(src, watch.encode([page])))
        request['resultType'] = 'LITE'
        with self.assertRaises(ValueError):
            watch.papers(src, watch.encode([page]))

    def test_evidence_requires_exact_coverage_and_hashes(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            key = watch.fingerprint(b'abc')
            file = root / key
            file.write_bytes(b'abc')
            file.chmod(0o600)
            rows = [{'object_sha256': key}, {'object_sha256': key}]
            self.assertEqual(evidence.verify_objects(root, rows), 1)
            with self.assertRaisesRegex(ValueError, 'extra'):
                evidence.verify_objects(root, [])
            file.write_bytes(b'def')
            with self.assertRaisesRegex(ValueError, 'changed'):
                evidence.verify_objects(root, rows)


class FutureKeyBound(unittest.TestCase):
    def check_mapping(self, first, second):
        people = (['NCT02755948'] * first) + (['NCT04204993'] * second)
        keys = []
        links = []
        rows = []
        for idx, value in enumerate(people):
            for day in range(2):
                name = f'key_{idx}_{day}'
                keys.append(dict(source_key=name, assignment=value))
                links.append(dict(study='P0012', source_key=name, sample_key=name))
                rows.append(dict(study='P0012', sample_key=name, history=str(idx)))
        return parent.candidate_coverage('P0012', keys, links, rows)

    def test_extreme_assignments_blocked(self):
        for a, b in [(0, 18), (17, 1), (11, 7), (18, 0), (1, 21)]:
            result = self.check_mapping(a, b)
            self.assertTrue(result['full_profile_coverage'])
            self.assertFalse(result['consistent_with_aggregate'])
            self.assertFalse(result['ready_for_source_review'])

    def test_histories_not_profiles_and_no_assignment_promoted(self):
        for a, b in [(8, 10), (10, 8), (1, 17), (1, 20)]:
            result = self.check_mapping(a, b)
            self.assertTrue(result['consistent_with_aggregate'])
            self.assertTrue(result['ready_for_source_review'])
            self.assertFalse(result['decision_changed'])
            self.assertNotIn('assignment', result)


def sample(study, arm='combined release', **kwargs):
    record = dict(study=study, history='h', sample_key='s', selected='True', arm=arm)
    base = dict(
        record, review_open_assignment=str(study in review.SIGNALS), review_has_selected_after_day21=''
    )
    return {**record, **kwargs}, base


class Interpretations(unittest.TestCase):
    def test_nasal_baseline_has_no_calendar_interval(self):
        for day in [0, 1, 2, 3, 7, 10, 14]:
            inputs = sample(
                'P0012',
                visit=str(day),
                trial='',
                specimen='nasal scrape',
                reference_hour='0',
                nominal_hour=str(day * 24),
                analysis_role='Follow-up' if day else 'Reference',
            )
            r = review.annotate_one(*inputs, set(), set())
            self.assertEqual(r['review_imperial_visit_role'], 'follow-up' if day else 'baseline')
            self.assertEqual(r['review_imperial_followup_day'], day or '')
            self.assertEqual(r['review_imperial_gap_verified'], 'no' if day else '')
            self.assertFalse(any('gap_days' in k or 'reference_day' in k for k in r))
            self.assertNotIn('-14', str(r))
            self.assertNotIn('−14', str(r))
            inputs[0]['trial'] = 'NCT04204993'
            with self.assertRaises(ValueError):
                review.annotate_one(*inputs, set(), set())

    def test_published_number_checked_against_both_arm_and_local_group(self):
        for code, group in [('G01', 4), ('G02', 2), ('G03', 1)]:
            row, meta = sample('P0102', parent.CVIA_ORDER[group - 1], group_code=code)
            checked = review.annotate_one(row, meta, set(), set())
            self.assertEqual(checked['review_cvia_group_number'], group)
            self.assertEqual(
                checked['review_cvia_planned_baseline_visit'], 'Visit 03' if group == 4 else 'Visit 02'
            )
            row['group_code'] = 'G05'
            with self.assertRaises(ValueError):
                review.annotate_one(row, meta, set(), set())
            row['group_code'] = 'G02' if code != 'G02' else 'G01'
            with self.assertRaises(ValueError):
                review.annotate_one(row, meta, set(), set())

    def test_coverage_does_not_imply_a_retained_reference(self):
        row, meta = sample('P0101', 'H5N1', nominal_hour='528')
        meta['review_has_selected_after_day21'] = 'yes'
        for present, expected in [(set(), 'no'), ({'h'}, 'yes')]:
            x = review.annotate_one(row, meta, present, {'h'})
            self.assertEqual(x['review_day21_pair_available'], expected)
            self.assertEqual(x['review_has_selected_day21'], expected)
            self.assertEqual(x['review_has_selected_after_day21'], 'yes')
            self.assertEqual(
                review.annotate_one(dict(row, nominal_hour='504'), meta, present, {'h'})[
                    'review_day21_pair_available'
                ],
                '',
            )
        with self.assertRaises(ValueError):
            review.annotate_one(row, meta, set(), set())

    def test_nonboolean_filters_fail_before_scientific_dependencies(self):
        for bad in ('False', '0', 0, 1, [], None):
            with self.assertRaises(TypeError):
                reader.load(omit_open=bad)

    @unittest.skipUnless(os.name == 'posix', 'POSIX mode check')
    def test_modified_mode_invalidates_reader(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / 'x'
            out.write_bytes(b'test')
            out.chmod(0o600)
            sha = watch.fingerprint(b'test')
            reader.check_file(out, sha)
            out.chmod(0o644)
            with self.assertRaises(ValueError):
                reader.check_file(out, sha)
            out.chmod(0o600)
            out.parent.chmod(0o755)
            with self.assertRaises(ValueError):
                reader.check_file(out, sha)

    @unittest.skipUnless(find_spec('pandas') and find_spec('anndata'), 'optional host environment')
    def test_reader_nullable_flags_and_integers(self):
        import pandas as pd
        import anndata as ad
        import numpy as np

        obs = pd.DataFrame(
            dict(
                history=['a', 'b'], study=['P0012', 'P0102'], arm=['nasal', 'active'], selected=[True, True]
            ),
            index=['x', 'y'],
        )
        extra = obs.astype(str)
        extra['review_open_assignment'] = ['True', 'False']
        for field in ['has_selected_day21', 'has_selected_after_day21', 'day21_pair_available']:
            extra['review_' + field] = ''
        extra['review_imperial_gap_verified'] = ['no', '']
        extra['review_imperial_followup_day'] = ['3', '']
        extra['review_cvia_group_number'] = ['', '4']
        data = reader.attach(ad.AnnData(np.array([[1.0], [2.0]]), obs=obs), extra.iloc[::-1])
        self.assertFalse(data.obs.loc['x', 'review_imperial_gap_verified'])
        self.assertTrue(pd.isna(data.obs.loc['y', 'review_imperial_gap_verified']))
        self.assertEqual(data.obs.loc['y', 'review_cvia_group_number'], 4)
        self.assertTrue(pd.isna(data.obs.loc['x', 'review_cvia_group_number']))
        self.assertTrue(data.obs.review_has_selected_after_day21.isna().all())
