"""Challenge prioritization and private review. All decisions and source text in these tests are synthetic."""

from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
from datetime import date
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from audit_search import compare_runs
import ai_focus as focus
import ai_screen
import build
import calibration
from catalog import DATA, ai_record, catalog, validate_edition
import materials
import reading_form
import sample_sheets as sheets
import screening as s
import shortlist as sl

D = catalog(unread=True)
DAY = D['snapshot']['reviewed_utc']
EDITION = D['snapshot']['version']
SOURCE = D['snapshot']['search_version']
RUN = ai_record(DATA, SOURCE)
QUEUE, _ = s.reconcile(D)
ACTIVE = sl.active_keys(D)
TO_READ = [r for r in catalog()['title_screen'] if r['result'] == 'advance']


def edited(table, index, **changes):
    new = [dict(row) for row in D[table]]
    new[index].update(changes)
    return dict(D, **{table: new})


def vote(key, code, decision='include', role='reviewer', stage='full'):
    row = dict.fromkeys(s.FIELDS, '')
    row.update(
        database=key[0],
        identifier=key[1],
        reviewer=code,
        stage=stage,
        decision=decision,
        role=role,
        source_url=s.LINKS['PubMed'].format(key[1]),
        locator='Synthetic table',
        decided_on=DAY,
    )
    if decision == 'exclude':
        row['reason'] = 'no_primary_evidence'
    return row


class SampleSheets(unittest.TestCase):
    rule = dict(
        person='field person',
        visit='field day',
        subset='field group = A; B',
        reference='entry|pre',
        follow_up='early|late',
        arm_field='field group',
    )

    @staticmethod
    def sample(person, visit, group='A'):
        return {'field person': person, 'field day': visit, 'field group': group}

    def test_replicates_and_two_reference_rows_never_add_a_later_visit(self):
        observations = [
            ('a', 'entry'),
            ('a', 'entry'),
            ('a', 'early'),
            ('a', 'early'),
            ('b', 'early'),
            ('b', 'late'),
            ('c', 'entry'),
            ('c', 'pre'),
            ('c', 'late'),
            ('d', 'pre'),
            ('d', 'early'),
            ('d', 'late', 'B'),
            ('', 'early'),
            ('e', ''),
            ('ignored', 'wrong', 'C'),
        ]
        counts = sheets.count([self.sample(*row) for row in observations], self.rule)
        self.assertEqual(
            counts,
            dict(
                source_rows=15,
                samples=14,
                unlabelled=2,
                person_labels=4,
                distinct_pairs=10,
                repeated_labels=4,
                reference_plus_two=1,
                missing_arm=0,
                changing_arm=1,
            ),
        )
        with self.assertRaisesRegex(ValueError, 'Unrecognized visit'):
            sheets.count([self.sample('a', 'unknown')], self.rule)
        with self.assertRaisesRegex(ValueError, 'disjoint'):
            sheets.count([], dict(self.rule, reference='early'))

    def test_geo_and_arrayexpress_count_source_samples_once(self):
        rows = list(
            sheets.geo_samples(
                [
                    '^SERIES = example',
                    '^SAMPLE = one',
                    '!Sample_title = PersonABC',
                    '!Sample_characteristics_ch1 = Day: entry',
                    '!Sample_source_name_ch1 = group 1',
                    '!Sample_description = KEY7_blood',
                    '!Sample_description = second line',
                    '^SAMPLE = two',
                    '!Sample_title = PersonABC',
                    '!Sample_characteristics_ch1 = Day: late',
                ]
            )
        )
        spec = dict(self.rule, subset='', person='title Person([A-Z]+)$')
        counts = sheets.count(rows, spec)
        self.assertEqual((counts['repeated_labels'], counts['missing_arm']), (1, 2))
        self.assertEqual(sheets.reader('source name group (.)')(rows[0]), '1')
        described = sheets.reader('description ^(KEY[0-9]+)_')
        self.assertEqual([described(row) for row in rows], ['KEY7', ''])
        self.assertEqual(rows[0]['description'], 'KEY7_blood second line')
        header = 'Source Name\tCharacteristics[person]\tFactor Value[day]\tData File\n'
        items = [header, 'one\tx\tpre\ta\n', 'one\tx\tpre\tb\n', 'two\tx\tlate\tc\n']
        unique = list(sheets.arrayexpress_samples(items))
        self.assertEqual(len(unique), 2)
        self.assertEqual(sheets.count(unique, dict(self.rule, subset=''))['distinct_pairs'], 2)
        with self.assertRaisesRegex(ValueError, 'Conflicting'):
            list(sheets.arrayexpress_samples(items + ['two\ty\tlate\td\n']))
        for rule in ('title .*', 'title (', 'title (x)(y)', 'missing person', 'field '):
            with self.subTest(rule=rule), self.assertRaises(ValueError):
                sheets.reader(rule)

    def test_saved_totals_are_bounded_and_dated(self):
        sheets.validate(D)
        for change in (
            dict(source_rows=88),
            dict(samples=106),
            dict(distinct_pairs=109),
            dict(checked_on='2100-01-01'),
            dict(repeated_labels=20),
            dict(missing_arm=1),
            dict(person_labels=20),
            dict(visit='title .*'),
            dict(follow_up='one'),
            dict(reference='entry|entry'),
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                sheets.validate(edited('sample_sheets', 1, **change))

    def test_preference_is_inclusive_and_does_not_turn_two_visits_into_three(self):
        self.assertTrue(sl.ready(dict(person_labels=20, reference_plus_two=16, unlabelled=0)))
        self.assertTrue(sl.ready(dict(person_labels=12, reference_plus_two=10, unlabelled=0)))
        for people, complete, missing in ((21, 16, 0), (10, 9, 0), (20, 20, 1), (21, 0, 0)):
            self.assertFalse(
                sl.ready(dict(person_labels=people, reference_plus_two=complete, unlabelled=missing))
            )
        self.assertFalse(sl.ready(None))

    def test_live_comparison_detects_drift_without_writing_source(self):
        accession = 'GSE90732'
        path = DATA / 'review/sample_sheets.csv'
        original = path.read_bytes()
        with patch.object(sheets, 'fetch', return_value=()), patch.object(sheets.time, 'sleep'):
            with patch.object(sys, 'argv', ['sample_sheets.py', accession]), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(SystemExit, '1 series differ'):
                    sheets.main()
        self.assertEqual(path.read_bytes(), original)


class ReportSelection(unittest.TestCase):
    def test_challenge_first_status_matches_reports_only(self):
        rows = D['reading_list']
        self.assertEqual(Counter(r['track'] for r in rows), dict(zip(sl.TRACKS, (3, 4, 2, 4, 1))))
        self.assertEqual([r['reading_order'] for r in rows], [*range(1, 14), None])
        self.assertEqual([r['exposure'] for r in rows], ['Challenge'] * 9 + ['Vaccine'] * 5)
        self.assertEqual(len(D['sample_sheets']), 14)
        self.assertEqual(len(D['challenge_leads']), 14)
        self.assertEqual(len(ACTIVE), 13)
        self.assertEqual(len(QUEUE), 3969)
        self.assertEqual(Counter(r['finding'] for r in D['challenge_leads'])['Reanalysis'], 10)
        self.assertTrue(all(set(r) == set(sl.FIELDS) for r in rows))
        reports = {s.record_key(r): r for r in QUEUE}
        for r in rows:
            report = reports['PubMed', r['pmid']]
            self.assertEqual((r['stage'], r['status']), (report['stage'], report['status']))
            self.assertEqual(r['stage'], 'full' if r['reading_order'] else 'screen')
        self.assertIn('Challenged 29 (C016)', rows[1]['population_context'])
        self.assertEqual(rows[10]['population_context'], 'Registry enrollment 50')
        self.assertFalse(rows[10]['study_ids'])
        self.assertEqual(
            [(r['reference_plus_two'], r['person_labels']) for r in rows],
            [(81, 81), (21, 21), (22, 22), (83, 83), (17, 18), (69, 74), (11, 12)]
            + [(None, None)] * 2
            + [(67, 82), (49, 50), (44, 44), (33, 37), (0, 39)],
        )
        self.assertEqual((rows[1]['samples'], rows[1]['distinct_pairs']), (108, 105))
        self.assertEqual(rows[4]['companion'], 'E-MTAB-13041')
        self.assertEqual(rows[5]['missing_arm'], 4)
        self.assertEqual((rows[6]['samples'], rows[6]['distinct_pairs']), (135, 35))
        self.assertEqual((rows[11]['source_rows'], rows[11]['samples']), (371, 308))
        self.assertEqual(rows[13]['repeated_labels'], 21)

    def test_bad_links_tracks_duplicates_and_stale_populations(self):
        unflagged = D['shortlist'][11]['question'].replace('does not cite', 'cites')
        for i, update, message in [
            (0, dict(pmid='28595644'), 'duplicate pmid'),
            (1, dict(study_ids=[]), 'unlinked series'),
            (2, dict(exposure='Vaccine'), 'assigned influenza vaccination'),
            (2, dict(label_basis='Field'), 'label derivation'),
            (0, dict(claim_ids=['C002']), 'incomplete study coverage'),
            (0, dict(track='Hold'), 'challenge-first'),
            (1, dict(claim_ids=['C014']), 'unrelated or unverified population'),
            (3, dict(track='Read first'), 'group linkage'),
            (4, dict(companion='GSE253686'), 'invalid companion'),
            (4, dict(companion='GSE61754'), 'repeated series'),
            (5, dict(track='Assigned vaccine'), 'challenge-first'),
            (6, dict(label_basis='Field'), 'label derivation'),
            (6, dict(track='Check labels'), 'no labels are counted'),
            (7, dict(track='Check linkage'), 'label derivation'),
            (7, dict(label_basis='Field'), 'no labels are counted'),
            (7, dict(accession='GSE61754'), 'repeated series'),
            (10, dict(trial=None), 'needs a vaccine report and trial'),
            (10, dict(trial='NCT03300050'), 'trial assignment'),
            (10, dict(pmid='31088926'), 'duplicate pmid'),
            (10, dict(exposure='Challenge'), 'controlled infection'),
            (11, dict(question=unflagged), 'missing registry citation'),
            (13, dict(track='Assigned vaccine'), 'serial coverage'),
        ]:
            with self.subTest(i=i, update=update), self.assertRaisesRegex(ValueError, message):
                sl.reading_list(edited('shortlist', i, **update), QUEUE)
        for update, message in (
            (dict(person_labels=102), 'serial coverage'),
            (dict(unlabelled=1), 'serial coverage'),
            (dict(missing_arm=2), 'group linkage'),
            (dict(changing_arm=1), 'changing group'),
        ):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, message):
                sl.reading_list(edited('sample_sheets', 0, **update), QUEUE)

    def test_a_study_with_open_primary_data_cannot_drop_off_the_list_unseen(self):
        assigned = {pid for r in D['reading_list'] if r['exposure'] == 'Challenge' for pid in r['study_ids']}
        self.assertEqual(
            sorted(assigned), [f'P{n:04}' for n in (1, 2, 3, 4, 5, 6, 11, 12, 13, 14, 15, 16, 18)]
        )
        rows = D['shortlist']
        for pmid, message in [
            ('34256007', 'Assign every challenge study'),
            ('33044226', 'Assign every challenge study'),
            ('38052824', 'Show every vaccine study'),
        ]:
            row = next(r for r in rows if r['pmid'] == pmid)
            rest = [r for r in rows if r is not row]
            counted = [r for r in D['sample_sheets'] if r['accession'] != row['accession']]
            with self.subTest(pmid=pmid, change='removed'), self.assertRaisesRegex(ValueError, message):
                sl.reading_list(dict(D, shortlist=rest, sample_sheets=counted), QUEUE)
        # Reserve is no place for a challenge study with open data either.
        moved = [r for r in rows if r['pmid'] != '34256007']
        moved.append(dict(next(r for r in rows if r['pmid'] == '34256007'), track='Reserve'))
        with self.assertRaisesRegex(ValueError, 'Assign every challenge study'):
            sl.reading_list(dict(D, shortlist=moved), QUEUE)

    def test_trial_evidence_and_report_support_are_required(self):
        trials = D['vaccine_links']
        idx = next(i for i, r in enumerate(trials) if r['identifier'] == 'NCT01910519')
        for update, message in [
            (dict(study_type='OBSERVATIONAL'), 'assignment'),
            (dict(allocation='NA'), 'assignment'),
            (dict(derived_pmids=[]), 'missing registry citation'),
        ]:
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, message):
                sl.reading_list(edited('vaccine_links', idx, **update), QUEUE)
        idx = next(i for i, r in enumerate(D['releases']) if r['accession'] == 'GSE61754')
        for update in (dict(role='Overlap'), dict(source_ids=[]), dict(access='Managed')):
            with self.subTest(update=update), self.assertRaisesRegex(ValueError, 'primary release'):
                sl.reading_list(edited('releases', idx, **update), QUEUE)

    def test_unlinked_set_cannot_add_known_duplicate_or_drop_a_lead(self):
        leads = D['challenge_leads']
        for updated in (
            leads[1:],
            [leads[1]] + leads[1:],
            [dict(leads[0], database=ACTIVE[0][0], identifier=ACTIVE[0][1])] + leads[1:],
        ):
            with self.assertRaises(ValueError):
                sl.reading_list(dict(D, challenge_leads=updated), QUEUE)


class HumanReview(unittest.TestCase):
    def test_entire_path_with_a_disagreement_on_every_report(self):
        d = dict(D, decisions=[])
        self.assertEqual(sl.check_budget(d, []), 50)
        for code, outcome, role in [
            ('AA', 'include', 'reviewer'),
            ('BB', 'exclude', 'reviewer'),
            ('CC', 'include', 'adjudicator'),
        ]:
            sheet = list(s.worksheet(d, code, role=role))
            self.assertEqual([s.record_key(row) for row in sheet], ACTIVE)
            self.assertTrue(
                all(
                    set(row) == {'database', 'identifier', 'stage', 'role', 'reviewer', 'source_url'}
                    and row['stage'] == 'full'
                    for row in sheet
                )
            )
            d['decisions'] += [vote(k, code, outcome, role) for k in ACTIVE]
            self.assertFalse(list(s.worksheet(d, code, role=role)))
            self.assertEqual(sl.check_budget(d, d['decisions']) + len(d['decisions']), 50)
            if role == 'reviewer':
                self.assertFalse(list(s.worksheet(d, code, role='adjudicator')))
        queue, status = s.reconcile(d)
        self.assertEqual((status['included'], status['pending'], len(d['decisions'])), (13, 3956, 39))
        rows = sl.reading_list(d, queue)
        self.assertEqual([r['status'] for r in rows], ['include'] * 13 + ['unreviewed'])
        self.assertTrue(all(r['status'] == 'unreviewed' for r in queue if s.record_key(r) not in ACTIVE))
        series = next(r for r in queue if r['identifier'] == 'GSE73072')
        self.assertEqual(series['status'], 'unreviewed')

    def test_public_pages_follow_real_votes_and_these_tests_do_not(self):
        one, split, agreed = ACTIVE[:3]
        votes = [vote(one, 'AA'), vote(split, 'AA'), vote(split, 'BB', 'exclude'), vote(agreed, 'AA'), vote(agreed, 'BB')]
        with patch('screening.read_decisions', return_value=votes):
            published, unread = catalog(), catalog(unread=True)
        self.assertEqual((unread['decisions'], unread['human_readings']), ([], 0))
        pages = build.products(published)
        # A change in live votes cannot alter the earlier starting set, score or follow-up ledger.
        for name in ('citation-results.csv','citation-queue.csv','citation-screening.csv'):
            self.assertEqual(pages['catalog/'+name], (ROOT/'catalog'/name).read_text(encoding='utf-8'))
        # Historical phase assignments survive, with withdrawn evidence removed from the live comparison.
        self.assertEqual(len(list(csv.DictReader(io.StringIO(pages['catalog/phase-review.csv'])))),178)
        self.assertFalse(list(csv.DictReader(io.StringIO(pages['catalog/controlled-records.csv']))))
        stats = json.loads(pages['catalog/host-coverage.json'])
        self.assertEqual((stats['samples'],stats['paired_support']),(5541,0))
        used = len(votes) + published['snapshot']['other_reads']
        self.assertIn(f'People have used {used} of the 50 readings', pages['catalog/review-progress.md'])
        self.assertIn(f'3 of {len(TO_READ):,} records read. 1 included', pages['README.md'])
        self.assertIn(f'People have contributed {used} readings', pages['README.md'])
        listed = list(csv.DictReader(io.StringIO(pages['catalog/shortlist.csv'])))
        self.assertEqual([r['status'] for r in listed[:4]], ['one_review', 'conflict', 'include', 'unreviewed'])

    def test_listed_reports_start_at_full_evidence_and_never_count_as_screened_by_people(self):
        d = dict(D, decisions=[])
        rows, flow = s.reconcile(d)
        stages = flow['stages']
        self.assertEqual(
            {k: stages[k] for k in ('listed', 'advanced', 'screening_resolved', 'screening_pending')},
            dict(listed=13, advanced=13, screening_resolved=0, screening_pending=3956),
        )
        self.assertEqual(flow['workload']['full'], dict(readings=26, disagreements=0))
        self.assertEqual({s.record_key(r) for r in rows if r['stage'] == 'full'}, set(ACTIVE))
        with self.assertRaisesRegex(ValueError, 'starts at full evidence'):
            s.reconcile(d, [vote(ACTIVE[0], 'AA', 'advance', stage='screen')])
        with self.assertRaisesRegex(ValueError, 'start at full evidence'):
            list(s.worksheet(d, 'AA', 'screen'))
        # Two exclusions at full evidence count there, not at a first screen that nobody carried out.
        stages = s.reconcile(d, [vote(ACTIVE[0], code, 'exclude') for code in ('AA', 'BB')])[1]['stages']
        self.assertEqual((stages['full_excluded'], stages['screening_excluded']), (1, 0))
        # An edition without a reading list keeps the human first screen for every record.
        earlier = dict(d, focus_reading=None)
        rows, flow = s.reconcile(earlier, [vote(ACTIVE[0], 'AA', 'advance', stage='screen')])
        self.assertEqual((flow['stages']['listed'], flow['stages']['advanced']), (0, 0))
        self.assertEqual({r['stage'] for r in rows}, {'screen'})
        self.assertEqual(len(list(s.worksheet(earlier, 'AA'))), len(QUEUE))

    def test_one_excluded_title_can_be_reassessed_without_showing_prior_answers(self):
        d = catalog()
        original = list(d['decisions'])
        key = next(
            s.record_key(r)
            for r in d['title_screen']
            if r['database'] == 'PubMed' and r['result'] == 'exclude'
        )
        advanced = next(s.record_key(r) for r in d['title_screen'] if r['result'] == 'advance')

        def assign(reader, role='reviewer', stage='screen'):
            return list(s.worksheet(d, reader, stage, role, record=key))

        with self.assertRaisesRegex(ValueError, 'excluded title'):
            list(s.worksheet(d, 'RR', 'screen', record=advanced))
        with self.assertRaisesRegex(ValueError, 'or a batch'):
            list(s.worksheet(d, 'RR', 'screen', batch='1/2', record=key))
        a, b = assign('RA'), assign('RB')
        self.assertEqual(a, [dict(b[0], reviewer='RA')])
        self.assertEqual(set(a[0]), {'database', 'identifier', 'stage', 'role', 'reviewer', 'source_url'})
        self.assertFalse(assign('RC', 'adjudicator'))
        self.assertFalse(assign('RA', stage='full'))
        self.assertEqual(original, d['decisions'])
        d['decisions'].append(vote(key, 'RA', 'advance', stage='screen'))
        self.assertFalse(assign('RA'))
        self.assertEqual(assign('RB'), b)
        d['decisions'].append(vote(key, 'RB', 'exclude', stage='screen'))
        self.assertFalse(assign('RC'))
        self.assertFalse(assign('RA', 'adjudicator'))
        self.assertEqual([s.record_key(r) for r in assign('RC', 'adjudicator')], [key])
        d['decisions'].append(vote(key, 'RC', 'advance', 'adjudicator', stage='screen'))
        self.assertFalse(assign('RD'))
        self.assertIn(key, s.open_records(d))
        self.assertEqual([s.record_key(r) for r in assign('RD', stage='full')], [key])
        d['decisions'].extend(vote(key, who) for who in ('RD', 'RE'))
        self.assertEqual(s.reconcile(d)[1]['included'], d['review_status']['included'] + 1)
        retained, retired, event = s.reopen(d, key, 'screen', 'RF', 'Recheck source', date.fromisoformat(DAY))
        self.assertEqual(retained, original)
        self.assertEqual(len(retired), 5)
        self.assertEqual(event['other_reads_after_reopening'], d['snapshot']['other_reads'] + 5)
        # Two exclusion votes resolve the exception and prevent extra readings.
        d['decisions'] = original + [vote(key, who, 'exclude', stage='screen') for who in ('RA', 'RB')]
        self.assertFalse(assign('RC'))
        self.assertNotIn(key, s.open_records(d))

    def test_title_exception_command_roundtrip(self):
        d = catalog()
        key = next(
            s.record_key(r)
            for r in d['title_screen']
            if r['database'] == 'PubMed' and r['result'] == 'exclude'
        )
        asked = []

        def source(ids):
            asked.extend(ids)
            return [(k, 'A synthetic title', 'Synthetic summary') for k in ids]

        def run(module, *argv):
            with (
                patch.object(sys, 'argv', ['tool', *map(str, argv)]),
                patch.object(module, 'catalog', return_value=d),
                patch.dict(materials.BATCH, {'PubMed': (60, source)}, clear=True),
                patch.object(materials, 'single', side_effect=AssertionError('Live lookup')),
                redirect_stdout(io.StringIO()),
            ):
                module.main()

        with TemporaryDirectory() as folder:
            cache = Path(folder) / 'single.csv'
            run(materials, cache, '--record', *key)
            self.assertEqual(asked, [key[1]])
            self.assertEqual(list(materials.read_cache(cache, d, complete=False)), [key])
            returned = []
            for reader in ('RR', 'RS'):
                sheet = Path(folder) / (reader + '.csv')
                form = sheet.with_suffix('.html')
                run(
                    s,
                    'export',
                    sheet,
                    '--reviewer',
                    reader,
                    '--stage',
                    'screen',
                    '--record',
                    *key,
                    '--material',
                    cache,
                )
                rows = reading_form.read_sheet(sheet, d)
                self.assertEqual(len(rows), 1)
                run(reading_form, sheet, form)
                self.assertIn('A synthetic title', form.read_text())
                sheet.write_text(
                    s.as_csv(
                        s.FIELDS + ('edition',),
                        [
                            dict(
                                vote(key, reader, 'advance', stage='screen'), edition=d['snapshot']['version']
                            )
                        ],
                    )
                )
                returned.append(sheet)
            merged = Path(folder) / 'merged.csv'
            run(s, 'merge', merged, *returned)
            votes = s.read_decisions(merged)
            self.assertEqual(len(votes), len(d['decisions']) + 2)
            self.assertIn(key, s.open_records(dict(d, decisions=votes)))
            with patch('screening.read_decisions', return_value=votes):
                updated = catalog()
            published = build.products(updated)
            rows = list(csv.DictReader(io.StringIO(published['catalog/screening.csv'])))
            self.assertEqual(next(r for r in rows if s.record_key(r) == key)['status'], 'unreviewed')
            self.assertEqual(updated['review_status']['stages']['advanced'], len(TO_READ) + 1)

    def test_limit_counts_every_human_reading_and_no_agent(self):
        d = dict(D, decisions=[], snapshot=dict(D['snapshot'], other_reads=11))
        self.assertEqual(sl.check_budget(d, []), 39)
        pair = [vote(ACTIVE[0], code) for code in ('AA', 'BB')]
        self.assertEqual(sl.check_budget(d, pair), 37)
        self.assertEqual(sl.check_budget(d, pair + [vote(ACTIVE[1], 'AI-E1')] * 60), 37)
        d['decisions'] = pair
        kept, retired, event = s.reopen(d, ACTIVE[0], 'full', 'CC', 'New evidence', date.fromisoformat(DAY))
        self.assertFalse(kept)
        self.assertEqual((len(retired), event['other_reads_after_reopening']), (2, 13))
        with self.assertRaisesRegex(ValueError, 'at most 50'):
            sl.check_budget(dict(d, snapshot=dict(d['snapshot'], other_reads=49)), pair)
        for code in ('AI', 'AI01', 'AI-A', 'wrong case'):
            with self.subTest(code=code), self.assertRaises(ValueError):
                list(s.worksheet(D, code))
            with self.assertRaisesRegex(ValueError, 'reviewer code'):
                s.reconcile(D, [vote(ACTIVE[0], code)])

    def test_partition_covers_only_outstanding_assignments(self):
        d = dict(D, decisions=[])
        parts = [[s.record_key(r) for r in s.worksheet(d, 'QA', batch=f'{n}/2')] for n in (1, 2)]
        self.assertEqual(sorted(sum(parts, [])), sorted(ACTIVE))
        d['decisions'] = [vote(parts[0][0], 'QA')]
        self.assertEqual([s.record_key(r) for r in s.worksheet(d, 'QA', batch='1/2')], parts[0][1:])
        self.assertEqual([s.record_key(r) for r in s.worksheet(d, 'QB', batch='1/2')], parts[0])
        self.assertFalse(list(s.worksheet(d, 'CC', role='adjudicator')))
        with self.assertRaises(ValueError):
            list(s.worksheet(d, 'QA', batch='1/40'))

    @patch.object(s, 'utc_day', return_value=date.fromisoformat(DAY))
    def test_cli_rejects_off_list_votes_and_retired_plans(self, clock):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            key = ('PubMed', D['shortlist'][-1]['pmid'])
            self.assertNotIn(key, ACTIVE)
            row = dict(vote(key, 'AA'), edition=EDITION)
            outside = root / 'reserve.csv'
            outside.write_text(s.as_csv(s.FIELDS + ('edition',), [row]))
            out = root / 'output.csv'
            for module, args, expected in [
                (s, ['merge', out, outside], 'without resolved advancement'),
                (calibration, ['prepare', outside, out], 'exceeds this round'),
                (ai_screen, ['worksheet', outside, root, out, '--reviewer', 'AA'], 'has been retired'),
            ]:
                with self.subTest(tool=module.__name__), patch.object(module, 'catalog', return_value=D):
                    with (
                        patch.object(sys, 'argv', ['tool', *map(str, args)]),
                        redirect_stderr(io.StringIO()) as err,
                    ):
                        with self.assertRaises(SystemExit):
                            module.main()
                        self.assertIn(expected, err.getvalue())
                        self.assertFalse(out.exists())

    def test_cli_returns_only_votes_and_does_not_overwrite_inputs(self):
        with TemporaryDirectory() as directory, patch.object(s, 'catalog', return_value=D):
            work = Path(directory)
            blank, returned, output = [work / name for name in ('initial.csv', 'signed.csv', 'staged.csv')]
            with (
                patch.object(sys, 'argv', ['tool', 'export', str(blank), '--reviewer', 'QA']),
                redirect_stdout(io.StringIO()),
            ):
                s.main()
            with blank.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([s.record_key(row) for row in rows], ACTIVE)
            self.assertFalse(any(r['decision'] for r in rows))
            self.assertEqual({r['stage'] for r in rows}, {'full'})
            rows[0].update(vote(ACTIVE[0], 'QA'))
            returned.write_text(s.as_csv(s.FIELDS + ('edition',), rows))
            with (
                patch.object(sys, 'argv', ['tool', 'merge', str(output), str(returned)]),
                patch.object(s, 'utc_day', return_value=date.fromisoformat(DAY)),
            ):
                with redirect_stdout(io.StringIO()) as shown:
                    s.main()
                self.assertIn('New decisions: 1. All reports after this merge: included 0, excluded 0', shown.getvalue())
                self.assertIn(f'readings {2 * len(ACTIVE) - 1}, third readings 0', shown.getvalue())
                self.assertEqual(s.read_decisions(output), [vote(ACTIVE[0], 'QA')])
                with (
                    redirect_stdout(io.StringIO()),
                    redirect_stderr(io.StringIO()) as err,
                    self.assertRaises(SystemExit),
                ):
                    s.main()
                self.assertIn('Choose a new output file', err.getvalue())

    def test_a_rejected_duplicate_names_the_record_that_is_missing(self):
        row = dict(vote(ACTIVE[0], 'QA', 'exclude'), reason='duplicate', duplicate_database='PubMed')
        s.reconcile(D, [dict(row, duplicate_identifier=ACTIVE[1][1])])
        for target in ('1', ACTIVE[0][1]):
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, f'PubMed {target} is not another'):
                s.reconcile(D, [dict(row, duplicate_identifier=target)])

    def test_every_entry_point_says_that_agents_decided(self):
        for name in ('README.md', 'catalog/README.md', 'catalog/review-progress.md', 'catalog/selection-flow.svg',
                     'catalog/shortlist.md', 'catalog/index.html'):
            with self.subTest(name=name):
                self.assertIn('AI agents made the decisions.', (ROOT / name).read_text(encoding='utf-8'))


class Forms(unittest.TestCase):
    def test_unmarked_form_escapes_markup_and_separates_reviewers(self):
        rows = [
            dict(
                row,
                title='x </script><script>bad()</script>',
                summary='LOCAL TEXT',
                edition=EDITION,
                retrieved_utc='2026-12-23T00:01:00Z',
                text_status='Available',
            )
            for row in s.worksheet(D, 'AA')
        ]
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'sheet.csv'
            path.write_text(s.as_csv(s.FIELDS + s.CONTEXT, rows))
            read = reading_form.read_sheet(path, D)
            linked = reading_form.public_records(D)
            html = reading_form.page(read, linked)
            self.assertIn('LOCAL TEXT', html)
            self.assertNotIn('<script>bad()', html)
            self.assertNotIn('challenge_profile', html)
            self.assertIn("default-src 'none'", html)
            # The form links the public series and trial. It gives no order, coverage or curator note.
            for row in D['reading_list']:
                for private in (row['track'], row['question'], row['locator'], row['population_context']):
                    self.assertNotIn(json.dumps(private, ensure_ascii=False)[1:-1], html)

            def payload(content):
                return json.loads(content.split('id="sheet">')[1].split('</script>')[0])

            data = payload(html)
            self.assertEqual(data['fields'], list(s.FIELDS) + ['edition'])
            self.assertEqual(data['options'], list(s.OPTIONS['full']))
            self.assertIn('inseparable_arm', data['reasons'])
            series = 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072'
            self.assertEqual(data['linked'][0], [['GSE73072', series]])
            self.assertEqual([name for name, _ in data['linked'][4]], ['E-MTAB-13038', 'E-MTAB-13041'])
            self.assertEqual([name for name, _ in data['linked'][10]], ['GSE102012', 'NCT01910519'])
            self.assertFalse(any(payload(reading_form.page(read))['linked']))
            first = payload(reading_form.page([dict(row, stage='screen') for row in read], linked))
            self.assertEqual(first['options'], list(s.OPTIONS['screen']))
            self.assertNotIn('inseparable_arm', first['reasons'])
            self.assertFalse(any(first['linked']))
            other = reading_form.page([dict(row, reviewer='BB') for row in read], linked)
            self.assertNotEqual(data['digest'], payload(other)['digest'])
            for update in (
                dict(reviewer='BB'),
                dict(edition=SOURCE),
                dict(decision='include'),
                dict(source_url='https://unrelated.invalid/'),
                dict(identifier=rows[1]['identifier']),
                dict(identifier=D['shortlist'][-1]['pmid']),
                dict(stage='screen'),
            ):
                changed = [dict(rows[0], **update)] + rows[1:]
                path.write_text(s.as_csv(s.FIELDS + s.CONTEXT, changed))
                with self.subTest(update=update), self.assertRaises(ValueError):
                    reading_form.read_sheet(path, D)

    def test_a_reader_needs_text_for_the_listed_reports_only(self):
        asked, missing = [], set()

        def source(ids):
            asked.extend(ids)
            return [(key, 'Title ' + key, 'Summary') for key in ids if key not in missing]

        def run(module, *args):
            with (
                patch.object(sys, 'argv', ['tool', *map(str, args)]),
                patch.object(module, 'catalog', return_value=D),
                # No other source may be asked, and nothing here can reach a live service.
                patch.dict(materials.BATCH, {'PubMed': (60, source)}, clear=True),
                patch.object(materials, 'single', side_effect=AssertionError('Live lookup')),
                redirect_stdout(io.StringIO()),
                redirect_stderr(io.StringIO()) as err,
            ):
                try:
                    module.main()
                except SystemExit:
                    return err.getvalue()
            return ''

        pmids = [key[1] for key in ACTIVE]
        with TemporaryDirectory() as directory:
            first, cache, sheet, form, short = (
                Path(directory) / n for n in ('1.csv', '2.csv', 'sheet.csv', 'form.html', 'short.csv')
            )
            missing.add(pmids[0])
            self.assertEqual(run(materials, '--open', first), '')
            self.assertEqual(sorted(asked), sorted(pmids))
            # A retry asks for the missing text alone.
            asked.clear(), missing.clear()
            self.assertEqual(run(materials, '--open', cache, '--retry', first), '')
            self.assertEqual(asked, pmids[:1])
            with self.assertRaisesRegex(ValueError, 'incomplete'):
                materials.read_cache(cache, D)
            export = 'export', sheet, '--reviewer', 'QA', '--material', cache
            self.assertEqual(run(s, *export), '')
            self.assertEqual(run(reading_form, sheet, form), '')
            self.assertTrue(all('Title ' + key in form.read_text() for key in pmids))
            for again in ((s, *export), (reading_form, sheet, form)):
                self.assertIn('Choose a new output file', run(*again))
            # Text for a listed report cannot go missing without notice.
            rows = list(materials.read_cache(cache, D, complete=False).values())
            short.write_text(s.as_csv(materials.HEADER, [r for r in rows if r['identifier'] != pmids[2]]))
            sheet.unlink()
            self.assertIn(f'no text for PubMed {pmids[2]}', run(s, *export[:-1], short))
            self.assertFalse(sheet.exists())

    def test_offline_copy_requires_all_search_keys_and_original_urls(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'cache.csv'
            previous = [
                dict(
                    database=r['database'],
                    identifier=r['identifier'],
                    source_url=r['url'],
                    title='Synthetic title',
                    summary='Synthetic summary',
                    text_status='Available',
                    edition=SOURCE,
                    retrieved_utc='2026-12-23T01:23:45Z',
                )
                for r in QUEUE
            ]
            path.write_text(s.as_csv(materials.HEADER, previous))
            current = materials.carry_forward(path, D)
            self.assertEqual(current, [dict(r, edition=EDITION) for r in previous])
            for rows in (
                previous[:-1],
                current,
                [dict(previous[0], source_url='https://changed.invalid/')] + previous[1:],
            ):
                path.write_text(s.as_csv(materials.HEADER, rows))
                with self.assertRaises(ValueError):
                    materials.carry_forward(path, D)


class ReadingAudit(unittest.TestCase):
    def test_search_date_and_protocol_are_independent_of_publication(self):
        public = DATA / 'review'
        archived = public / 'history' / SOURCE
        prior = json.loads((archived / 'snapshot.json').read_text())
        self.assertEqual(prior['version'], SOURCE)
        self.assertEqual(prior['protocol_version'], D['snapshot']['scope_version'])
        self.assertEqual(prior['scope'], D['snapshot']['scope'])
        original = json.loads((archived / 'run.json').read_text())
        repeat = json.loads((public / 'run.json').read_text())
        self.assertEqual(original['finished_utc'][:10], prior['reviewed_utc'])
        compare_runs(original, repeat)
        schema = json.loads((DATA / 'schema.json').read_text())
        for update in [
            dict(search_version='../../bad'),
            dict(search_version='2027-01-01.1'),
            dict(focus_version='2026-02-31.1'),
            dict(scope_version='2.0'),
        ]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate_edition(dict(D['snapshot'], **update), schema)

    def test_published_aggregates_match_private_input_digests_and_queue(self):
        focus.validate(D, RUN)
        counts = D['focus_reading']['counts']
        self.assertEqual(sum(counts['groups'].values()), 1999)
        self.assertEqual(sum(counts['batches'].values()), 160)
        self.assertEqual(counts['first_ledger_sha256'], RUN['ledger_sha256'])
        self.assertEqual(
            counts['groups']['challenge_profile'] - counts['catalog_links']['challenge_profile'], 14
        )
        self.assertEqual(counts['groups']['vaccine_profile'], 277)
        for path, replacement in [
            (('search_version',), EDITION),
            (('started_utc',), '2026-12-23T00:00:00Z'),
            (('stances', 'c'), 'Changed'),
            (('answers',), []),
            (('counts', 'batches', 'd'), 79),
            (('counts', 'groups', 'later'), 0),
            (('counts', 'catalog_links', 'challenge_profile'), 110),
            (('counts', 'agreements', 'pathway'), 2000),
            (('counts', 'empty_fields', 'virus'), -1),
            (('counts', 'first_ledger_sha256'), '0' * 64),
            (('counts', 'answers_sha256'), 'not a digest'),
            (('counts', 'private_text'), 'DO NOT RELEASE'),
        ]:
            copy = deepcopy(D['focus_reading'])
            field = copy
            for k in path[:-1]:
                field = field[k]
            field[path[-1]] = replacement
            with self.subTest(path=path), self.assertRaises(ValueError):
                focus.validate(dict(D, focus_reading=copy), RUN)

    def test_second_model_disagreement_cannot_create_a_human_decision(self):
        row = dict(
            key='c001-01',
            pathway='infection',
            record='report',
            measures=['cytometry'],
            repeated='yes',
            profile_repeated='',
            participants=0,
            visits=0,
            randomized=False,
            virus='',
            note='Synthetic answer',
        )
        answer = focus.answer(row)
        self.assertEqual(answer['profile_repeated'], 'not_stated')
        for update in (
            dict(visits=-1),
            dict(participants=True),
            dict(measures=['unknown']),
            dict(repeated=''),
            dict(virus='unexpected'),
            dict(pathway='other'),
        ):
            with self.subTest(update=update), self.assertRaises(ValueError):
                focus.answer(dict(row, **update))
        vaccine = dict(answer, pathway='vaccine')
        other = dict(answer, measures=['clinical'])
        for a, b, expected in [
            (answer, dict(answer, pathway='vaccine_then_infection'), 'challenge_profile'),
            (answer, vaccine, 'unsettled'),
            (other, other, 'challenge_other'),
            (vaccine, vaccine, 'vaccine_profile'),
            (vaccine, dict(vaccine, profile_repeated='single'), 'later'),
        ]:
            self.assertEqual(focus.group('PubMed', [a, b]), expected)
            self.assertEqual(focus.group('PubMed', [b, a]), expected)
        self.assertTrue(all(r['status'] == 'unreviewed' for r in QUEUE if s.record_key(r) not in ACTIVE))


if __name__ == '__main__':
    unittest.main()
