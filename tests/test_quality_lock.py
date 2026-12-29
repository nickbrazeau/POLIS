"""Check the dated verification roster and the boundary between reports and local observations."""

from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import quality_lock as lock  # noqa: E402
import quality_replay as replay  # noqa: E402


class FrozenQuality(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.plan = json.loads((lock.BASE / 'freeze.json').read_text())
        cls.source = {'catalog/' + name: (ROOT / 'catalog' / name).read_text() for name in cls.plan['tables']}
        cls.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())
        cls.decisions = lock.csv_rows(lock.BASE / 'decisions.csv')
        cls.audit = json.loads((lock.BASE / 'audit.json').read_text())
        cls.output = lock.products(cls.snapshot, cls.source)
        cls.summary = json.loads(cls.output['catalog/quality-summary.json'])
        cls.rows = {r['item']: r for r in csv.DictReader(io.StringIO(cls.output['catalog/quality-lock.csv']))}

    def test_shortlist_and_historical_risk(self):
        self.assertEqual(self.summary['members'], ['J047', 'J039', 'J032'])
        self.assertEqual(self.summary['local_rna'], ['J047'])
        self.assertEqual(self.summary['reopened_missing_data'], ['J047'])
        self.assertEqual(self.summary['risk']['Low risk'], 0)
        self.assertEqual(self.summary['low_risk_items'], [])
        self.assertEqual(
            (self.summary['outcomes'], self.summary['domains'], self.summary['answers']), (31, 186, 330)
        )
        self.assertEqual(
            self.summary['decisions'], {'Shortlist': 3, 'Hold': 26, 'Set aside': 1, 'Outside scope': 1}
        )
        self.assertEqual(
            [r['repeat_people'] for r in self.rows.values() if r['decision'] == 'Shortlist'],
            ['17', '25', '11'],
        )
        self.assertEqual(len(set(r['pmid'] for r in self.rows.values())), 31)
        self.assertEqual(self.rows['J047']['study_ids'], self.rows['J069']['study_ids'])
        self.assertEqual(self.rows['J069']['decision'], 'Hold')
        self.assertEqual(self.rows['J058']['decision'], 'Set aside')
        self.assertEqual(self.rows['J032']['decision'], 'Shortlist')
        self.assertEqual(self.rows['J032']['study_ids'], self.rows['J058']['study_ids'])
        self.assertEqual(self.rows['C174']['exposure'], 'Infection only')
        self.assertEqual(self.rows['C174']['target'], 'Placebo only')
        self.assertEqual(self.rows['J013']['exposure'], 'Mixed or pooled arms')
        self.assertNotEqual(self.rows['J013']['availability'], 'Matched RNA')
        self.assertEqual(
            {k for k, r in self.rows.items() if r['earlier_shortlist'] == 'Yes'}, {'J036', 'C071', 'C094'}
        )
        self.assertTrue(
            all(r['decision'] == 'Hold' for r in self.rows.values() if r['earlier_shortlist'] == 'Yes')
        )

    def test_offline_summary_matches_review_rows_and_chart(self):
        page = self.output['catalog/quality-lock.html']
        self.assertEqual(page, (ROOT / 'catalog/quality-lock.html').read_text())
        self.assertNotRegex(page.lower(), r'<(?:script|iframe|img|link)\b|\bsrc=|\bon(?:click|load)=')
        ids = re.findall(r'<details class="study" id="([^"]+)">', page)
        self.assertEqual(ids, list(self.rows))
        self.assertEqual(ids[:3], self.summary['members'])
        self.assertEqual(page.count('class="tag matched"'), 1)
        self.assertEqual(page.count('rel="noopener noreferrer"'), len(ids))
        self.assertEqual(page.count('class="count"'), 3)
        self.assertEqual(self.rows['J047']['missing_review'], 'Reopened')
        self.assertEqual(self.rows['J047']['missing'], 'Low risk')
        self.assertEqual(self.rows['J039']['source_level'], 'Archived article notes and abstract')
        self.assertIn('planned', self.rows['J047']['window'])
        for row in self.rows.values():
            self.assertIn('href="' + row['source'] + '"', page)
        for metric in ('pairs', 'people', 'repeated'):
            actual = re.findall(f'class="mark {metric}"[^>]*>.*?<span>([0-9]+)</span>', page)
            expected = [
                self.audit['duke'][view][measure][metric]
                for measure in ('numeric', 'explicit', 'hour')
                for view in ('full', 'window')
            ]
            self.assertEqual([int(n) for n in actual], expected)

    def test_no_private_records_or_raw_measurements(self):
        for name, text in self.output.items():
            self.assertEqual(text, (ROOT / name).read_text())
            self.assertNotRegex(
                text,
                r'(?i)/users/|\.work/|(?<!\w)(?!(?-i:FLU010)\b)(?:GSM|SRR|SAMN|SRS|Flu)\d{3,}|(?:sample|episode|clinical)_key|host_subject_id',
            )
        j047 = next(r for r in lock.read(self.source, 'risk-of-bias') if r['item'] == 'J047')
        self.assertIn('101 of 102', j047['repeat_reason'])
        self.assertIn('28 December', j047['repeat_reason'])

    def test_source_change_or_removed_decision_fails_closed(self):
        for name in self.plan['tables']:
            values = self.source.copy()
            values['catalog/' + name] += '\n'
            with self.subTest(source=name), self.assertRaises(ValueError):
                lock.products(self.snapshot, values)
        for key in ('quality_version', 'bias_version', 'duke_version'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                lock.products(dict(self.snapshot, **{key: 'different'}), self.source)
        for action in ['omit', 'duplicate', 'substitute', 'promote', 'transfer', 'change_study']:
            d = deepcopy(self.decisions)
            if action == 'omit':
                d.pop()
            if action == 'duplicate':
                d.append(d[0])
            if action == 'substitute':
                d[2]['pmid'] = d[3]['pmid']
            if action == 'promote':
                d[3]['decision'] = 'Shortlist'
            if action == 'transfer':
                d[2]['availability'] = 'Matched RNA'
            if action == 'change_study':
                d[0]['study_ids'] = 'P0005'
            with self.subTest(action=action), self.assertRaises(ValueError):
                lock.assess(self.source, d, self.plan)

    def test_live_screening_does_not_change_the_lock(self):
        values = self.source.copy()
        rows = list(reversed(lock.read(values, 'host-collection')))
        rows[0].update(paired_support='0', six_domains='0', report_phase_check='not assessed')
        key = 'catalog/host-collection.csv'
        values[key] = lock.as_csv(tuple(rows[0]), rows)
        self.assertEqual(self.output, lock.products(self.snapshot, values))
        for field in ['accession', 'named_report', 'study_ids', 'samples', 'terms_url']:
            changed = deepcopy(rows)
            changed[0][field] += '1'
            values[key] = lock.as_csv(tuple(rows[0]), changed)
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'host-collection.csv'):
                lock.products(self.snapshot, values)

    def test_containment_and_denominators(self):
        v = self.audit['validation']
        self.assertEqual(
            (v['people'], v['complete'], v['observed_slots'], v['planned_slots']), (17, 16, 101, 102)
        )
        full, window = (self.audit['duke'][s] for s in ['full', 'window'])
        self.assertEqual(window['hour'], {'pairs': 6, 'people': 5, 'repeated': 1})
        self.assertEqual(full['hour'], {'pairs': 9, 'people': 6, 'repeated': 3})
        self.assertEqual(window['numeric']['pairs'], 14)
        self.assertEqual(full['numeric']['pairs'], 33)
        self.assertEqual(self.audit['collection']['distinct_visits'], 448)
        for keys in [
            ('duke', 'window', 'scheduled', 'pairs'),
            ('duke', 'full', 'hour', 'people'),
            ('collection', 'matched_rows'),
            ('validation', 'complete'),
            ('walters', 'zero'),
        ]:
            a = deepcopy(self.audit)
            val = a
            for field in keys[:-1]:
                val = val[field]
            val[keys[-1]] += 1
            with self.subTest(keys=keys), self.assertRaises(ValueError):
                lock.verify_counts(a, self.source)

    def test_locked_files_have_no_extra_public_data(self):
        self.assertEqual(set(self.plan['files']), {'audit.json', 'receipts.json', 'decisions.csv'})
        self.assertTrue(re.fullmatch('[a-f0-9]{64}', self.summary['lock_sha256']))
        self.assertEqual(self.summary['lock_sha256'], lock.digest(lock.BASE / 'freeze.json'))


class ValidationWindow(unittest.TestCase):
    def setUp(self):
        self.table = [[str(p), 'Asx', *(['n'] * 6), 'YES'] for p in range(1, 18)]
        self.table[4][2] = '–'
        self.cells = replay.class_cells(self.table)
        self.labels = {}
        self.arrays = []
        for (p, v), mark in self.cells.items():
            if mark == '–':
                continue
            self.labels[p, v] = p
            for name in ('GSE30550', 'GSE52428'):
                self.arrays.append(
                    dict(
                        accession=name,
                        source_sample=(p, v),
                        submitted_visit=v,
                        relation='identical_array',
                        sample_key=f'{p}-{v}',
                    )
                )

    def test_missing_is_not_an_observation(self):
        summary, keys = replay.membership(self.cells, self.arrays, self.labels)
        self.assertEqual((len(keys), summary['complete'], summary['missing_baselines']), (101, 16, 1))
        for token in ['', '0', 'unknown']:
            changed = deepcopy(self.table)
            changed[4][2] = token
            with self.subTest(token=token), self.assertRaises(ValueError):
                replay.class_cells(changed)

    def test_matching_counts_are_insufficient(self):
        different = deepcopy(self.table)
        different[4][2], different[3][2] = 'n', '–'
        with self.assertRaises(ValueError):
            replay.membership(replay.class_cells(different), self.arrays, self.labels)
        with self.assertRaises(ValueError):
            replay.membership(self.cells, self.arrays[:-1], self.labels)
        with self.assertRaises(ValueError):
            replay.membership(self.cells, self.arrays + [self.arrays[0]], self.labels)

    def test_repeat_requires_distinct_days_even_with_different_keys(self):
        row = dict(episode_key='p', clinical_day='1', clinical_key='A')
        other = dict(row, clinical_day='01', clinical_key='B')
        with self.assertRaisesRegex(ValueError, 'participant-day'):
            replay.counts([row, other])
        self.assertEqual(replay.counts([row, dict(other, clinical_day='2')])['repeated'], 1)
        self.assertEqual(replay.counts([row, dict(other, episode_key='q')])['repeated'], 0)

    def test_reference_limits_and_duplicates_do_not_become_points(self):
        r = dict(
            clinical_key='a',
            paired_sample_key='one',
            episode_key='e',
            clinical_day='1',
            status='below_limit',
            reported_value='',
            upper_bound_exclusive='bound',
        )
        a = dict(clinical_key='a', sample_key='one', simultaneous_collection_verified='no')
        ix = {
            'one': dict(
                episode_key='e',
                clinical_key='a',
                catalog_links='P0001',
                accession='GSE73072',
                relation='followup_schedule',
            )
        }
        t = replay.paired_counts([r], [a], ix, {'one'})
        self.assertEqual((t['bound']['pairs'], t['numeric']['pairs'], t['hour']['pairs']), (1, 0, 0))
        for broken in [dict(r, reported_value='0'), dict(r, clinical_day='0'), dict(r, episode_key='other')]:
            with self.assertRaises(ValueError):
                replay.paired_counts([broken], [a], ix, {'one'})
        with self.assertRaises(ValueError):
            replay.paired_counts([r, r], [a], ix, {'one'})
        with self.assertRaises(ValueError):
            replay.paired_counts([r], [dict(a, simultaneous_collection_verified='yes')], ix, {'one'})


if __name__ == '__main__':
    unittest.main()
