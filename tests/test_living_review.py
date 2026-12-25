"""Tests for independent decisions, metadata quality and non-destructive updates."""
from contextlib import redirect_stdout, redirect_stderr
from copy import deepcopy
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import audit_citations
import audit_pilot
import audit_trials
import recheck_searches
import refresh
import screening
from catalog import DATA, catalog, indexed, read_table, validate

BASELINE = catalog()
STAMP = '2026-12-22T12:00:00Z'


def quiet(fn, *args, **kwargs):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*args, **kwargs)


class SearchRun(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.addCleanup(self.scratch.cleanup)
        self.path = Path(self.scratch.name) / 'capture'
        self.queries = [
            dict(query_id='p1', query='test', database='PubMed', hits=2, purpose='discovery')
        ]
        self.hits = [dict(database='PubMed', identifier=x, query_ids=['p1']) for x in ('1', '2')]

    def run_capture(self, fetch, **kwargs):
        return quiet(
            refresh.capture,
            self.queries,
            self.hits,
            self.path,
            fetch=fetch,
            clock=lambda: STAMP,
            **kwargs,
        )

    def test_new_directory_only_and_no_baseline_mutation(self):
        before = deepcopy((self.queries, self.hits))
        self.assertEqual(self.run_capture(lambda q: {'2', '1'}), 0)
        self.assertEqual((self.queries, self.hits), before)
        self.assertEqual(read_table(self.path / 'hits.csv'), self.hits)
        self.assertTrue(json.loads((self.path / 'run.json').read_text())['complete'])
        with self.assertRaises(FileExistsError):
            self.run_capture(lambda q: {'3'})

    def test_partial_results_never_form_a_replacement(self):
        self.queries.append({**self.queries[0], 'query_id': 'p2'})

        def fetch(q):
            if q['query_id'] == 'p2':
                raise OSError('offline')
            return {'1'}

        self.assertEqual(self.run_capture(fetch), 2)
        self.assertEqual([p.name for p in self.path.iterdir()], ['run.json'])
        self.assertFalse(json.loads((self.path / 'run.json').read_text())['complete'])

    def test_changed_query_membership_addition_and_removal(self):
        self.queries.append({**self.queries[0], 'query_id': 'p2'})
        self.assertEqual(self.run_capture(lambda q: {'1'} if q['query_id'] == 'p1' else {'1', '3'}), 1)
        self.assertEqual(
            [r['change'] for r in read_table(self.path / 'changes.csv')],
            ['query membership changed', 'removed', 'added'],
        )

    def test_changed_strategy_without_hit_changes(self):
        previous = [{**self.queries[0], 'query': 'old text'}]
        self.assertEqual(self.run_capture(lambda q: {'1', '2'}, baseline=previous), 1)
        self.assertEqual(read_table(self.path / 'strategy_changes.csv')[0]['change'], 'edited')
        self.assertEqual(len((self.path / 'changes.csv').read_text().splitlines()), 1)

    def test_change_in_ncbi_translation_is_a_change(self):
        old = {'queries': {'p1': {'translation': 'one'}}}
        new = {'queries': {'p1': {'translation': 'two'}}}
        result = list(refresh.strategy_changes(self.queries, self.queries, old, new))
        self.assertEqual(result[0]['change'], 'translation changed')

    def test_invalid_identifiers_and_search_warnings(self):
        self.assertEqual(self.run_capture(lambda q: {'ok', ' '}), 2)
        self.assertFalse((self.path / 'hits.csv').exists())
        with patch.object(
            recheck_searches,
            'request',
            return_value={
                'esearchresult': {
                    'count': '1',
                    'idlist': ['1'],
                    'warninglist': {'quotedphrasesnotfound': ['test']},
                }
            },
        ):
            with self.assertRaisesRegex(ValueError, 'needs review'):
                recheck_searches.ncbi('pubmed', 'test')

    def test_manifest_tampering_is_caught(self):
        for key, value in [
            ('complete', False),
            ('query_sha256', '0' * 64),
            ('identifiers_sha256', '0' * 64),
            ('translation', ''),
            ('purpose', 'invalid'),
        ]:
            with self.subTest(key=key):
                d = deepcopy(BASELINE)
                target = d['search_run'] if key == 'complete' else d['search_run']['queries']['pm1']
                target[key] = value
                with self.assertRaises(ValueError):
                    validate(d)

    def test_pilot_to_first_edition_is_traceable(self):
        p = DATA / 'review/history/2026-12-22-pilot'
        old = refresh.flatten(read_table(p / 'hits.csv'))
        diff = read_table(p / 'to-baseline.csv')
        warnings = json.loads((p / 'phrase-warnings.json').read_text())
        self.assertEqual(sum(map(len, warnings.values())), 12)
        self.assertEqual(sum(r['change'] == 'added' for r in diff), 16)
        for r in diff:
            key = r['database'], r['identifier']
            self.assertEqual(old.get(key, set()), set((r['old_query_ids'] or '').split('|')) - {''})
            after = set(r['new_query_ids'].split('|'))
            self.assertTrue(old.get(key, set()) < after)
            old[key] = after
        initial = read_table(p.parent / '2026-12-22.1/hits.csv')
        self.assertEqual(old, refresh.flatten(initial))


class Review(unittest.TestCase):
    def setUp(self):
        self.d = {
            'snapshot': {'reviewed_utc': '2026-12-22'},
            'hits': [dict(database='PubMed', identifier=k, query_ids=['p1']) for k in ('1', '2')],
            'bibliography': [{'pmid': '1'}, {'pmid': '3'}],
            'releases': [],
            'sources': [],
            'additional': [],
            'decisions': [],
        }

    def vote(self, reviewer, decision='advance', stage='screen', key='1', **kwargs):
        r = dict(
            database='PubMed',
            identifier=key,
            reviewer=reviewer,
            decision=decision,
            stage=stage,
            role='reviewer',
            reason='',
            duplicate_database='',
            duplicate_identifier='',
            source_url='https://pubmed.ncbi.nlm.nih.gov/' + key + '/',
            locator='Eligibility table',
            decided_on='2026-12-21',
        )
        r.update(kwargs)
        return r

    def test_queue_reconciles_with_structured_and_supplemental_inputs(self):
        rows, flow = screening.reconcile(self.d)
        self.assertEqual(flow['supplemental'], 1)
        self.assertEqual(rows[0]['route'], ['Search', 'Cited literature'])
        self.assertEqual(flow['pending'], 3)
        rows, flow = screening.reconcile(BASELINE)
        self.assertEqual(len(rows), len({screening.record_key(r) for r in rows}))
        self.assertEqual(len(rows), len(BASELINE['hits']) + flow['supplemental'])
        self.assertEqual(len(rows), sum(flow[k] for k in ('pending', 'excluded', 'included')))
        expected = set(refresh.flatten(BASELINE['hits']))
        self.assertEqual(flow['supplemental'], sum(screening.record_key(r) not in expected for r in rows))
        self.assertEqual(flow['pending'], sum(r['status'] not in ('include', 'exclude') for r in rows))
        started = {screening.record_key(r) for r in BASELINE['decisions']} | screening.listed_reports(BASELINE)
        self.assertEqual(sum(r['stage'] == 'screen' and r['status'] == 'unreviewed' for r in rows),
                         len(rows) - len(started))
        self.assertEqual(flow, BASELINE['review_status'])

    def test_unchanged_batches_and_outstanding_work_by_stage(self):
        def work():
            return screening.reconcile(self.d)[1]['workload']

        def sheet(code, stage='screen', role='reviewer', batch='1/2'):
            return [r['identifier'] for r in screening.worksheet(self.d, code, stage, role, batch=batch)]

        self.assertEqual(sheet('AA'), ['1', '3'])
        self.assertEqual(sheet('BB', batch='2/2'), ['2'])
        self.assertEqual(work()['screen'], {'readings': 6, 'disagreements': 0})
        self.d['decisions'] = [self.vote('AA')]
        self.assertEqual(sheet('AA'), ['3'])
        self.assertEqual(sheet('BB'), ['1', '3'])
        self.assertEqual(work()['screen']['readings'], 5)
        self.d['decisions'].append(self.vote('BB', 'exclude', reason='nonhuman'))
        self.assertEqual(work()['screen'], {'readings': 4, 'disagreements': 1})
        self.assertEqual(sheet('CC', role='adjudicator'), ['1'])
        self.assertEqual(sheet('CC', role='adjudicator', batch='2/2'), [])
        self.d['decisions'].append(self.vote('CC', role='adjudicator'))
        self.assertEqual(sheet('BB'), ['3'])
        self.assertEqual(sheet('AA', 'full'), ['1'])
        self.assertEqual(sheet('BB', 'full', batch='2/2'), [])
        self.assertEqual(work()['screen'], {'readings': 4, 'disagreements': 0})
        self.assertEqual(work()['full'], {'readings': 2, 'disagreements': 0})
        self.d['decisions'].append(self.vote('AA', 'include', stage='full'))
        self.assertEqual(work()['full']['readings'], 1)
        self.d['decisions'].append(self.vote('BB', 'include', stage='full'))
        self.assertEqual(work()['full']['readings'], 0)

    def test_worksheet_does_not_leak_another_vote(self):
        self.d['decisions'] = [self.vote('AA', 'exclude', reason='nonhuman')]
        rows = list(screening.worksheet(self.d, 'BB'))
        self.assertEqual(len(rows), 3)
        self.assertNotIn('nonhuman', str(rows))
        self.assertNotIn('AA', str(rows))
        self.assertNotIn('decision', rows[0])
        self.assertEqual(len(list(screening.worksheet(self.d, 'AA'))), 2)
        self.assertFalse(list(screening.worksheet(self.d, 'AA', 'full')))
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'votes.csv'
            path.write_text(screening.as_csv(screening.FIELDS, rows), encoding='utf-8')
            self.assertEqual(screening.read_decisions(path, worksheet=True), [])
            rows[0]['locator'] = 'Incomplete'
            path.write_text(screening.as_csv(screening.FIELDS, rows), encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'decision'):
                screening.reconcile(self.d, screening.read_decisions(path, worksheet=True))

    def test_two_stages_are_required(self):
        votes = [self.vote('AA'), self.vote('BB')]
        self.assertEqual(screening.reconcile(self.d, votes)[0][0]['stage'], 'full')
        votes.append(self.vote('AA', 'include', 'full'))
        self.assertEqual(screening.reconcile(self.d, votes)[1]['included'], 0)
        votes.append(self.vote('BB', 'include', 'full'))
        self.assertEqual(screening.reconcile(self.d, votes)[1]['included'], 1)
        for result in ('unclear', 'unavailable'):
            unresolved = votes[:2] + [self.vote(k, result, 'full') for k in ('AA', 'BB')]
            self.assertEqual(screening.reconcile(self.d, unresolved)[1]['pending'], 3)
        with self.assertRaisesRegex(ValueError, 'advancement'):
            screening.reconcile(self.d, votes[2:])

    def test_reviewer_independence_conflict_and_chronology(self):
        votes = [self.vote('AA'), self.vote('BB', 'exclude', reason='wrong_exposure')]
        self.d['decisions'] = votes
        self.assertEqual(screening.reconcile(self.d)[0][0]['status'], 'conflict')
        self.assertEqual(len(list(screening.worksheet(self.d, 'CC', 'screen', 'adjudicator'))), 1)
        self.assertFalse(list(screening.worksheet(self.d, 'AA', 'screen', 'adjudicator')))
        judge = self.vote('CC', role='adjudicator')
        self.assertEqual(screening.reconcile(self.d, votes + [judge])[0][0]['stage'], 'full')
        for bad in [
            votes[:1] * 2,
            votes + [self.vote('CC')],
            votes + [dict(judge, reviewer='AA')],
            votes + [dict(judge, decided_on='2026-12-20')],
            [self.vote('AA'), self.vote('BB'), judge],
            [
                self.vote('AA'),
                self.vote('BB'),
                self.vote('CC', 'include', 'full', decided_on='2026-12-19'),
            ],
        ]:
            with self.assertRaises(ValueError):
                screening.reconcile(self.d, bad)

    def test_disagreement_on_reason_requires_adjudication(self):
        votes = [
            self.vote('AA', 'exclude', reason='wrong_exposure'),
            self.vote('BB', 'exclude', reason='nonhuman'),
        ]
        self.assertEqual(screening.reconcile(self.d, votes)[0][0]['status'], 'conflict')
        votes.append(self.vote('CC', 'exclude', role='adjudicator', reason='nonhuman'))
        self.assertEqual(
            screening.reconcile(self.d, votes)[1]['exclusion_reasons'], {'screen_nonhuman': 1}
        )

    def test_exclusion_requires_valid_reason_evidence_and_reviewer(self):
        row = self.vote('AA', 'exclude', reason='nonhuman')
        for fields in [
            dict(reason=''),
            dict(reason='inseparable_arm'),
            dict(reason='unknown'),
            dict(decided_on='2026-12-23'),
            dict(source_url='file:///example'),
            dict(reviewer='aa'),
            dict(locator=''),
            dict(identifier='missing'),
            dict(decision='include'),
            dict(reason='duplicate', duplicate_database='PubMed', duplicate_identifier='1'),
        ]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                screening.reconcile(self.d, [{**row, **fields}])

    def test_duplicates_are_anchored_to_a_retained_reference(self):
        def duplicate(source, target):
            return [
                self.vote(
                    k,
                    'exclude',
                    key=source,
                    reason='duplicate',
                    duplicate_database='PubMed',
                    duplicate_identifier=target,
                )
                for k in ('AA', 'BB')
            ]

        votes = duplicate('1', '2')
        self.assertEqual(screening.reconcile(self.d, votes)[1]['excluded'], 1)
        for target in ['1', '3']:
            with self.assertRaisesRegex(ValueError, 'chains or cycles'):
                screening.reconcile(self.d, votes + duplicate('2', target))


class Metadata(unittest.TestCase):
    def test_pilot_recognizes_group_spacing_and_rejects_ambiguity(self):
        records = [
            {'virus': 'H1N1', 'subject': 'DEE 4 example', 'time point': 'hour -21'},
            {'virus': 'H1N1', 'subject': 'DEE 4 example', 'time point': 'hour 5'},
            {'virus': 'RSV', 'subject': 'DEE1 other'},
        ]
        groups, other = audit_pilot.aggregate(records)
        self.assertEqual(other['RSV'], 1)
        self.assertEqual(groups[0]['group_label'], 'DEE4')
        self.assertEqual(groups[0]['observed_hours'], '-21|5')
        self.assertEqual(groups[0]['person_labels'], 1)
        self.assertNotIn('example', str(groups))
        for replacement in [
            dict(virus='Other'),
            dict(virus='RSV'),
            dict(subject='Missing'),
            dict(subject='DEE4 DEE3'),
            {'time point': 'missing'},
        ]:
            with self.assertRaises(ValueError):
                audit_pilot.aggregate([{**records[0], **replacement}])

    def test_pilot_fails_on_time_pair_or_denomination_drift(self):
        for field, value in [
            ('observed_hours', '0|2'),
            ('distinct_pairs', 1),
            ('person_labels', 1),
            ('group_label', 'DEE7'),
            ('virus_label', 'Other'),
        ]:
            groups = deepcopy(BASELINE['pilot'])
            groups[0][field] = value
            with self.assertRaises(ValueError):
                audit_pilot.verify(groups, BASELINE['hr_vilage'], BASELINE['dee_protocols'], 2886)

    def test_rights_are_not_implied_by_access(self):
        self.assertEqual(
            {r['accession'] for r in BASELINE['collation']}, set(BASELINE['metrics']['open_datasets'])
        )
        for key, value in [
            ('terms_url', 'data:text/none'),
            ('reuse_status', 'Verified'),
            ('terms_level', 'unknown'),
            ('terms_date', '9999-01-01'),
        ]:
            d = deepcopy(BASELINE)
            d['collation'][0][key] = value
            with self.assertRaises(ValueError):
                validate(d)
        d = deepcopy(BASELINE)
        d['collation'].pop()
        with self.assertRaisesRegex(ValueError, 'collation plan'):
            validate(d)

    def test_registry_and_citations_check_metadata_even_if_ids_are_unchanged(self):
        trial = BASELINE['trials'][0]
        changes = audit_trials.compare([trial], lambda ids: [dict(trial, enrollment=999)])
        self.assertEqual(changes, [(trial['trial_id'], 'enrollment', trial['enrollment'], 999)])
        ref = BASELINE['bibliography'][0]
        changes = audit_citations.differences([ref], lambda ids: [dict(ref, journal='Example')])
        self.assertEqual(changes, [(ref['pmid'], 'journal', ref['journal'], 'Example')])
        with self.assertRaises(ValueError):
            audit_trials.compare([trial], lambda ids: [])
        with self.assertRaises(ValueError):
            audit_citations.differences([ref], lambda ids: [])

    def test_manifest_and_distribution(self):
        manifest = (ROOT / 'catalog/SHA256SUMS').read_text().splitlines()
        for line in manifest:
            expected, name = line.split('  ', 1)
            self.assertEqual(sha256((ROOT / name).read_bytes()).hexdigest(), expected)
        self.assertIn((ROOT / 'LICENSES/MIT.txt').read_text(), (ROOT / 'catalog/index.html').read_text())
        citation = (ROOT / 'CITATION.cff').read_text()
        self.assertIn(f"version: \"{BASELINE['snapshot']['version']}\"", citation)
        self.assertIn(f"date-released: {BASELINE['snapshot']['reviewed_utc']}", citation)
        self.assertIn(BASELINE['snapshot']['version'], (ROOT / 'CHANGELOG.md').read_text())

    def test_local_release_links_match_public_worklist(self):
        work = list(csv.DictReader(io.StringIO((ROOT / 'catalog/collation.csv').read_text())))
        releases = indexed(BASELINE['releases'], 'accession')
        for r in work:
            self.assertEqual(releases[r['accession']]['url'], r['url'])
            self.assertEqual(releases[r['accession']]['study_ids'], r['study_ids'].split('|'))
            self.assertTrue(r['terms_note'] and r['terms_url'].startswith('https://'))


if __name__ == '__main__':
    unittest.main()
