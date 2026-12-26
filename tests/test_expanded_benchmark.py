"""Keep the frozen comparison distinct from retrieval diagnosis and downstream eligibility."""

from collections import Counter
from copy import deepcopy
import csv
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import active_search as active
import benchmark as b
import bibliographic_passages as passages
from catalog import catalog
import check_reference_material as material
import expanded_coverage as coverage
import expanded_report as report
import expanded_review as review
import publication_status
import recheck_searches
import reference_coverage as first
import reference_review as reading
import reference_sources as sources
import screening
import search_diagnostics as diagnosis
import supplementary_records
import supplementary_review


class ExternalReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = review.verify()

    def test_prior_exposure_precedes_draw_and_includes_never_sampled(self):
        data = self.data
        self.assertEqual(len(data['articles']), 938)
        self.assertEqual(len(data['occurrences']), 1204)
        self.assertEqual(sum(not r['report_id'] for r in data['occurrences']), 77)
        pool = [r for r in data['articles'].values() if r['selected'] == 'yes']
        self.assertEqual(len(pool), 699)
        self.assertEqual(len({r['family_id'] for r in pool}), 697)
        self.assertEqual(Counter(b.era(r['year']) for r in pool), dict(zip(b.ERAS, [237, 211, 251])))
        original = b.rows(reading.BASE / 'articles.csv', reading.ARTICLES)
        earlier = set().union(*(b.identifiers(r) for r in original))
        untouched = set().union(*(b.identifiers(r) for r in pool))
        self.assertFalse(earlier & untouched)
        unused = set().union(*(b.identifiers(r) for r in original if r['selected'] == 'no'))
        self.assertEqual(sum(bool(unused & b.identifiers(r)) for r in data['articles'].values()), 61)
        for r in data['articles'].values():
            if r['development'] == 'yes':
                self.assertEqual(r['selected'], 'no')
                self.assertFalse(any(r['rank_' + s] for s in 'ivb'))

    def test_explicit_study_blocks_bridge_sources_and_exclude_before_ranking(self):
        articles = {
            k: dict(pmid=str(i), doi='', registries='', year='2005') for i, k in enumerate('ABCDE', 1)
        }
        items = [
            dict(report_id=k, source_id=s, study_block=block)
            for k, s, block in [
                ('A', 'I01', 'trial 1'),
                ('B', 'I01', 'trial 1'),
                ('B', 'V01', 'NCT12345678'),
                ('C', 'B01', 'NCT12345678'),
                ('D', 'B01', 'trial 1'),
                ('E', 'B01', ''),
            ]
        ]
        with (
            patch.object(review, 'prior_records', return_value=[dict(articles['A'], exposure='prior')]),
            patch.object(review, 'LIMIT', 1),
        ):
            picked, _ = review.draw(articles, items)
        self.assertEqual({k for k, v in picked.items() if v['development'] == 'yes'}, set('ABC'))
        self.assertEqual(sorted(picked[k]['rank_b'] for k in 'DE'), ['1', '2'])
        self.assertEqual(sum(r['selected'] == 'yes' for r in picked.values()), 1)
        self.assertTrue(sources.REGISTRY.fullmatch('2018-123456-78'))
        self.assertEqual(sources.REGISTRY.findall('Trial 2025-100025-00-23'), ['2025-100025-00-23'])
        self.assertIsNone(sources.REGISTRY.fullmatch('2018-1234567-78'))

    def test_assignment_agreement_and_masked_reading_evidence(self):
        d = self.data
        self.assertEqual(
            Counter(v['reviewer'] for v in d['votes']), {'AI-Q1': 699, 'AI-Q2': 699, 'AI-Q3': 33}
        )
        self.assertEqual(sum(r['vote_a'] != r['vote_b'] for r in d['panel']), 21)
        self.assertEqual(Counter(d['excluded'].values()), {'exclude': 175, 'unclear': 412})
        self.assertEqual(len(d['eligible']), 112)
        self.assertEqual(Counter(r['reason'][0] for r in d['eligible']), {'I': 3, 'B': 1, 'V': 108})
        self.assertTrue(all(d['files'][r['report_id']]['material'] == 'abstract' for r in d['eligible']))
        self.assertEqual(d['lock']['reference_digest'], b.fingerprint(active.PANEL))
        for change in ('position', 'sha256', 'submitted_utc', 'repeat_lines', 'adjudicator'):
            votes = deepcopy(d['votes'])
            positive = next(r for r in votes if r['reviewer'] == 'AI-Q1' and r['repeat_lines'])
            if change == 'adjudicator':
                votes.remove(next(r for r in votes if r['reviewer'] == 'AI-Q3'))
            else:
                positive[change] = '2001-01-01T00:00:00Z' if change == 'submitted_utc' else ''
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.reconcile(d, votes)
        with self.assertRaisesRegex(ValueError, 'substantive'):
            reading.check_positive(
                dict(lines='1', repeat_lines='1|2'), {'1': 'Title', '2': 'Publication type'}
            )

    def test_locks_reject_edited_evidence_or_rewritten_decisions(self):
        for name in ['sources.csv', 'files.csv', 'registrations.csv', 'readings.csv', 'panel.csv']:
            with self.subTest(name=name), TemporaryDirectory() as temp:
                root = Path(temp) / 'edited'
                shutil.copytree(active.PANEL, root)
                with (root / name).open('a') as f:
                    f.write('\n')
                with self.assertRaises(ValueError):
                    review.verify(root)
        with TemporaryDirectory() as temp:
            root = Path(temp) / 'changed'
            shutil.copytree(active.PANEL, root)
            lock = deepcopy(self.data['lock'])
            lock['locked_utc'] = '2036-01-01T00:00:00Z'
            (root / 'freeze.json').write_text(json.dumps(lock))
            with self.assertRaisesRegex(ValueError, 'original freeze'):
                review.verify(root)

    def test_later_panel_reuse_blocked_even_with_new_report_ids(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp) / 'later'
            b.prepare(folder)
            prior = b.rows(folder / 'development.csv', b.DEVELOPMENT)
            tokens = set().union(*(b.identifiers(r) for r in prior))
            self.assertTrue(all(b.identifiers(r) <= tokens for r in self.data['articles'].values()))
            self.assertTrue(all(b.identifiers(r) <= tokens for r in review.prior_records()))
            plan = {**self.data['plan'], 'sampling_frame': 'Synthetic future exercise'}
            (folder / 'plan.json').write_text(json.dumps(plan))
            previous = dict(self.data['eligible'][0], report_id='new-name', family_id='local1')
            alias = dict(previous, pmid='', pubmed_indexed='unknown')
            clean = dict(previous, pmid='999999999', doi='', report_id='new', family_id='local2')
            self.assertTrue(alias['doi'])
            for row in [previous, alias, dict(alias, doi='10.1001/jama.210.8.1438')]:
                (folder / 'panel.csv').write_text(screening.as_csv(b.PANEL, [row, clean]))
                _, kept, out = b.check_plan(folder)
                self.assertEqual([r['report_id'] for r in kept], ['new'])
                self.assertEqual(out, {'new-name': 'development family'})
            (folder / 'development.csv').write_text(screening.as_csv(b.DEVELOPMENT, prior[:1]))
            with self.assertRaisesRegex(ValueError, 'omits previously'):
                b.check_plan(folder)

    def test_previous_blocks_aliases_and_trial_only_rows_stay_linked(self):
        prior = review.next_development()
        review.validate_development(prior)
        identifiers = {r['exposure']: r['family_id'] for r in prior}
        first = b.rows(reading.BASE / 'articles.csv', reading.ARTICLES)
        old = {}
        for row in first:
            family = identifiers['First external pool ' + row['report_id']]
            self.assertEqual(old.setdefault(row['family_id'], family), family)
        for row in b.rows(active.PANEL / 'registrations.csv', review.REGISTRATIONS):
            self.assertIn('Prior linked registration ' + row['registration'], identifiers)
        by_pmid = {row['pmid']: row['family_id'] for row in prior if row['pmid']}
        _, mentions = publication_status.expanded_records()
        for pmid in mentions.keys() & by_pmid.keys():
            for registration in mentions[pmid]:
                self.assertEqual(identifiers['Prior linked registration ' + registration], by_pmid[pmid])
        self.assertEqual(identifiers['DOI redirect for E0658'], identifiers['First external pool E0658'])
        without_trials = [r for r in prior if b.identifiers(r)]
        with self.assertRaisesRegex(ValueError, 'omits previously'):
            review.validate_development(without_trials)
        altered = [
            dict(r, family_id='split') if r['exposure'] == 'DOI redirect for E0658' else r for r in prior
        ]
        with self.assertRaisesRegex(ValueError, 'split a prior family'):
            review.validate_development(altered)
        review.validate_development([dict(r, family_id='merged') for r in prior])

    def test_rechecking_links_preserves_the_draw_and_both_family_counts(self):
        prior = review.next_development()
        # Exclude the first pool, earlier development items and previously linked registrations.
        # The 47 registrations found in the new bibliography enter the *next* test only.
        linked = {
            'Prior linked registration ' + r['identifier']
            for r in review.read_table(review.DATA / 'review/registrations.csv')
            if r['relationship'] == 'Linked'
        }
        old = {
            r['family_id']
            for r in prior
            if r['exposure'] in linked
            or not r['exposure'].startswith(('Second external pool ', 'Prior linked registration '))
        }
        groups = {
            r['exposure'].removeprefix('Second external pool '): r['family_id']
            for r in prior
            if r['exposure'].startswith('Second external pool ') and r['family_id'] not in old
        }
        self.assertEqual(groups.keys(), self.data['files'].keys())
        self.assertEqual(len(set(groups.values())), 697)
        self.assertEqual(len({groups[r['report_id']] for r in self.data['eligible']}), 111)
        evidence = review.identity_check(self.data['articles'])
        for r in evidence['additional_dois']:
            self.assertFalse(self.data['articles'][r['report_id']]['doi'])
            self.assertIn((r['doi'], groups[r['report_id']]), {(p['doi'], p['family_id']) for p in prior})
        for r in evidence['additional_registrations']:
            trial = 'Prior linked registration ' + r['registration']
            self.assertIn((trial, groups[r['report_id']]), {(p['exposure'], p['family_id']) for p in prior})
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'identity.json'
            path.write_text(json.dumps(dict(evidence, additional_dois=[])))
            with self.assertRaisesRegex(ValueError, 'identity check'):
                review.identity_check(self.data['articles'], path)


class MaterialReplay(unittest.TestCase):
    def test_historical_masking_and_extra_exclusions_are_separate(self):
        title = 'Follow-up in 2001-123456-78'
        source = dict(title=title, abstract='Participants discussed production.')
        self.assertTrue(sources.REGISTRY.search(title))
        self.assertEqual(passages.excerpt(source)[0], ('Title', title))
        self.assertEqual(len(passages.excerpt(source)), 2)
        self.assertEqual(passages.excerpt(source, expanded=True), [('Title', title)])

    def test_alternate_abstract_needs_a_unique_identity_and_complete_text(self):
        source = dict(pmid='42', doi=['10.1234/source'], title='Follow-up', year='2010', abstract='')
        identifier = 'https://openalex.org/W42'
        report = dict(
            id=identifier,
            ids={'pmid': 'https://pubmed.ncbi.nlm.nih.gov/42'},
            doi='https://doi.org/10.1234/source',
            title='Follow up',
            publication_year=2010,
            abstract_inverted_index={'Participants': [0], 'returned.': [1]},
        )

        def replay(*items):
            return material.openalex_abstract(source, identifier, json.dumps(dict(results=items)).encode())

        self.assertEqual(replay(report)['abstract'], 'Participants returned.')
        for bad in [
            [report, report],
            [dict(report, id='other')],
            [dict(report, ids={'pmid': '43'})],
            [dict(report, doi='10.1234/different')],
            [dict(report, publication_year=2011)],
            [dict(report, title='Different study')],
            [dict(report, abstract_inverted_index={'Participants': [0, 2]})],
            [dict(report, abstract_inverted_index={'Participants': [0, 0]})],
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                replay(*bad)


class PairedCoverage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = catalog()
        cls.queue = screening.reconcile(cls.original)[0]
        state = supplementary_records.verify(cls.original, cls.queue)
        cls.additional = supplementary_review.published(cls.original, state)[0]
        cls.checked = coverage.replay(cls.original, cls.queue, cls.additional)

    def test_archived_replay_and_by_pathway_results(self):
        x = self.checked
        self.assertEqual(
            report.summary(x), json.loads((ROOT / 'catalog/polis.json').read_bytes())['expanded_search']
        )
        self.assertEqual(
            Counter(r['change'] for r in x['known_rows']), {'added': 65, 'missed': 1, 'retained': 7}
        )
        self.assertEqual(
            Counter(r['change'] for r in x['rows']), {'added': 82, 'missed': 12, 'retained': 18}
        )
        self.assertEqual(report.route_counts(x['rows']), [14, 18, 50, 82])
        self.assertEqual(report.route_counts(x['known_rows']), [15, 1, 49, 65])
        groups = {(r['group'], r['measure']): r for r in x['metrics'] if r['panel'] == 'fresh'}
        for label, metric, a, z, n in [
            ('All', 'combined', 18, 100, 112),
            ('All', 'discovery', 14, 100, 112),
            ('All', 'all_pubmed', 17, 100, 112),
            ('All', 'families', 18, 99, 111),
            (first.PATHS['V'], 'combined', 14, 96, 108),
            (first.PATHS['I'], 'combined', 3, 3, 3),
            (first.PATHS['B'], 'combined', 1, 1, 1),
            (b.ERAS[0], 'combined', 7, 25, 27),
            (b.ERAS[1], 'combined', 4, 33, 40),
            (b.ERAS[2], 'combined', 7, 42, 45),
        ]:
            m = groups[label, metric]
            self.assertEqual((m['original'], m['expanded'], m['denominator']), (a, z, n))
            self.assertEqual(m['original_lower_95_pct'], f'{100 * b.interval(a, n)[0]:.4f}')
            self.assertEqual(m['upper_95_pct'], f'{100 * b.interval(z, n)[1]:.4f}')
        self.assertEqual(groups['All', 'combined']['result'], 'Below target')
        self.assertEqual(groups[b.ERAS[1], 'combined']['result'], 'Below target')
        self.assertEqual(groups[first.PATHS['B'], 'combined']['lower_95_pct'], '2.5000')
        self.assertTrue(
            all(
                r['result'] == 'Untested' and r['expanded_pct'] == '' for r in coverage.metrics('fresh', [])
            )
        )

    def test_all_current_hits_have_distinct_routes_and_no_prior_vote_credit(self):
        x = self.checked
        self.assertEqual(len(x['ledger']), 14114)
        self.assertEqual(len({screening.record_key(r) for r in x['ledger']}), 14114)
        self.assertEqual(
            Counter(r['ledger'] for r in x['ledger'] if r['database'] == 'PubMed'),
            {'main': 3019, 'additional': 10304},
        )
        self.assertEqual(
            Counter(r['screening_status'] for r in x['known_rows']), {'positive': 7, 'reused': 66}
        )
        sole = next(r for r in x['known_rows'] if r['combined'] == 'no')
        self.assertEqual(
            (sole['report_id'], sole['indexed'], sole['positive_screen']), ('E0367', 'unknown', '')
        )
        self.assertIn('bibliography only', sole['screening_stage'][0])
        self.assertEqual(
            Counter(r['screening_status'] for r in x['rows']),
            {
                'positive': 66,
                'negative': 1,
                'unclear': 31,
                'unavailable': 2,
                'absent': 12,
            },
        )
        self.assertEqual(len(x['overlap']), 699)
        self.assertEqual(sum(r['in_frame'] == 'yes' for r in x['overlap']), 430)
        self.assertTrue(
            all(r['positive_screen'] == '' for r in x['rows'] if r['screening_status'] == 'unavailable')
        )
        self.assertFalse(any(r['screening_status'] == 'reused' for r in x['overlap']))
        self.assertTrue(
            all(r['query_ids'] or r['supplementary'] for r in x['rows'] if r['combined'] == 'yes')
        )

    def test_missing_screening_votes_and_conflicting_aliases_fail_closed(self):
        new = next(r for r in self.additional if r['category'] == 'pair' and r['queries'])
        with self.assertRaisesRegex(ValueError, 'additional screen'):
            list(
                coverage.routing(
                    self.checked['current'], self.queue, [r for r in self.additional if r is not new]
                )
            )
        with self.assertRaisesRegex(ValueError, 'screening decision'):
            coverage.screen_index(self.original, self.queue, [dict(new, decision='')])
        who = ('Additional', 'q')
        screens = (
            {('doi', '10.1234/xyz'): {who}},
            {who: ('additional pair', 'eligible', 'V')},
            {who: {'123'}},
        )
        with self.assertRaisesRegex(ValueError, 'Conflicting PMIDs'):
            coverage.match_screen({('doi', '10.1234/xyz'), ('pmid', '456')}, screens)

    def test_source_omission_combines_two_labels_for_one_bibliography(self):
        x = self.checked
        self.assertIn(
            '| Either infection list | 344 | 138 | 206 | 92 | 103 | 3 | 1 | 7 | 0 |',
            report.selection_by_frame(x['fresh']),
        )
        effects = list(report.source_effects(x['fresh']['sources'], x['rows']))
        self.assertEqual(len(effects), 29 * 4)
        shared = next(r for r in effects if r['era'] == 'All' and 'I01' in r['source_ids'])
        self.assertEqual(shared['source_ids'], ['B05', 'I01'])
        self.assertEqual(shared['unique'], 0)
        v = next(r for r in effects if r['era'] == 'All' and r['source_ids'] == ['V04'])
        self.assertEqual(
            (v['listed'], v['unique'], v['expanded_combined'], v['remaining']), (41, 39, 68, 73)
        )
        synthetic = dict(x['rows'][0], sources='I01|B05')
        effect = next(
            r for r in report.source_effects(x['fresh']['sources'], [synthetic]) if 'I01' in r['source_ids']
        )
        self.assertEqual(effect['remaining'], 0)

    def test_score_mismatch_detected_independently_of_aggregate_totals(self):
        with TemporaryDirectory() as td:
            folder = Path(td) / 'tampered'
            shutil.copytree(coverage.PUBLISHED, folder)
            src = folder / 'fresh-expanded.json'
            raw = json.loads(src.read_text())
            raw['by_report'][0]['routes'] = ['invented']
            src.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, 'archived comparison'):
                coverage.replay(self.original, self.queue, self.additional, folder)

    def test_clauses_and_follow_up_are_separate_from_retrieval_credit(self):
        checks = list(report.diagnostics(self.checked))
        self.assertEqual(Counter(r['panel'] for r in checks), {'known': 72, 'fresh': 108})
        missed = [r for r in checks if r['combined'] == 'no']
        self.assertEqual(len(missed), 12)
        self.assertTrue(
            all(
                r['topic'] == 'yes' and r['trial'] == r['response'] == r['animal_only'] == 'no'
                for r in missed
            )
        )
        with (ROOT / 'catalog/benchmark-follow-up.csv').open() as f:
            actual = list(csv.DictReader(f))
        self.assertEqual(len(actual), 46)
        self.assertEqual(
            {r['report_id'] for r in missed}, {r['report_id'] for r in actual if r['combined'] == 'no'}
        )
        self.assertEqual({r['report_id'] for r in actual if r['screening_status'] == 'negative'}, {'M0503'})
        with TemporaryDirectory() as td:
            f = Path(td) / 'clauses.json'
            log = active.document(diagnosis.BASE / f.name)
            log['results']['trial'][0]['pmids'].append('999999999')
            f.write_text(json.dumps(log))
            with self.assertRaisesRegex(ValueError, 'diagnostic query'):
                diagnosis.verify(Path(td))

    def test_count_only_workload_and_search_warnings(self):
        counts = diagnosis.workload(self.checked['current'])
        self.assertEqual(counts, {'topic': 48056, 'shared': 11902, 'current': 13323, 'additional': 36154})
        with TemporaryDirectory() as td:
            f = Path(td) / 'workload.json'
            record = active.document(diagnosis.BASE / f.name)
            record['checks'][1]['shared']['count'] -= 1
            f.write_text(json.dumps(record))
            with self.assertRaisesRegex(ValueError, 'workload check'):
                diagnosis.workload(self.checked['current'], Path(td))
        empty = dict(
            count='0',
            idlist=[],
            retstart='0',
            querytranslation='query',
            warninglist={'outputmessages': ['No items found.']},
        )
        with patch.object(recheck_searches, 'request', return_value={'esearchresult': empty}):
            with self.assertRaisesRegex(ValueError, 'needs review'):
                recheck_searches.ncbi('pubmed', 'query')
            self.assertEqual(recheck_searches.ncbi('pubmed', 'query', allow_empty_diagnostic=True), set())
            empty['warninglist']['phrasesignored'] = ['unrecognized']
            with self.assertRaisesRegex(ValueError, 'needs review'):
                recheck_searches.ncbi('pubmed', 'query', allow_empty_diagnostic=True)
