"""Independent assertions on the frozen third panel, published data and future exposure guard."""

from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import benchmark as b
import citation_coverage as coverage
import citation_fetch as fetch
import citation_graph as graph
import citation_report as report
import citation_review as review
import expanded_review
import controlled_register
import screening


def records(name):
    with (ROOT / 'catalog' / ('citation-' + name + '.csv')).open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class FrozenSample(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = review.verify()
        cls.exposed = review.next_development()

    def test_precedes_ranking_and_every_reader_has_a_distinct_assignment(self):
        panel = self.data
        self.assertEqual(len(panel['sources']), 48)
        self.assertEqual(len(set(panel['source_groups'].values())), 40)
        self.assertEqual(panel['source_groups']['H12'], panel['source_groups']['V07'])
        self.assertEqual(len(panel['articles']), 1631)
        self.assertEqual(len(panel['occurrences']), 2563)
        self.assertEqual(sum(r['development'] == 'yes' for r in panel['articles'].values()), 410)
        self.assertTrue(
            all(r['development'] == 'no' for r in panel['articles'].values() if r['selected'] == 'yes')
        )
        self.assertEqual(len(panel['files']), 1015)
        self.assertEqual(len(panel['lines']), 5544)
        self.assertEqual(
            Counter(r['reviewer'] for r in panel['votes']), {'AI-T1': 1015, 'AI-T2': 1015, 'AI-T3': 53}
        )
        self.assertEqual(sum(bool(r['resolution']) for r in panel['panel']), 31)
        self.assertEqual(Counter(panel['excluded'].values()), {'unclear': 414, 'exclude': 536})
        self.assertEqual(Counter(r['reason'][0] for r in panel['eligible']), {'V': 63, 'B': 2})
        self.assertEqual(
            Counter(b.era(r['year']) for r in panel['eligible']), dict(zip(b.ERAS, [25, 13, 27]))
        )
        self.assertEqual(report.duplicate_check(panel), ('T0323', 'T1495', 1014))
        self.assertEqual(
            len({r['report_id'] for r in panel['files'].values() if r['additional_source']}), 55
        )
        late = {
            k for k, r in panel['files'].items() if r['additional_utc'][:10] > panel['plan']['index_cutoff']
        }
        self.assertEqual(len(late), 13)
        self.assertTrue(late.isdisjoint(r['report_id'] for r in panel['eligible']))

    def test_strategy_portable_inputs_and_separate_decision_freeze(self):
        plan = fetch.plan()
        self.assertTrue(all(not Path(k).is_absolute() for k in plan['inputs']))
        self.assertNotEqual(fetch.LOCK, fetch.PUBLIC_LOCK)
        self.assertEqual(fetch.digest(fetch.PANEL / 'strategy-lock.json'), fetch.PUBLIC_LOCK)
        self.assertEqual(
            fetch.document(fetch.PANEL / 'assignment.json')['inputs']['strategy-lock.json'], fetch.LOCK
        )
        with TemporaryDirectory() as temp:
            copy = Path(temp) / 'panel'
            shutil.copytree(fetch.PANEL, copy)
            for name in (
                'lines.csv',
                'assignment.json',
                'strategy-lock.json',
                'panel.csv',
                'freeze.json',
                'readings.csv',
            ):
                with self.subTest(name=name):
                    path = copy / name
                    raw = path.read_bytes()
                    path.write_bytes(raw + b'\n')
                    with self.assertRaises(ValueError):
                        review.verify(copy)
                    path.write_bytes(raw)

    def test_all_identifiers_are_protected_even_if_not_reviewed(self):
        keys = defaultdict(set)
        for r in self.exposed:
            for t in b.identifiers(r):
                keys[t].add(r['family_id'])
        self.assertEqual(len(keys), 5082)
        self.assertTrue(all(len(v) == 1 for v in keys.values()))
        self.assertEqual(len(self.exposed), 3916)
        self.assertEqual(sum(not b.identifiers(r) for r in self.exposed), 358)
        for path in (review.rr.BASE, expanded_review.PANEL, review.PANEL):
            for entry in b.rows(path / 'occurrences.csv', review.rr.OCCURRENCES):
                for kind in ('pmid', 'doi'):
                    value = entry['reported_' + kind]
                    if value:
                        self.assertIn((kind, value), keys)
        # A disputed DOI cannot retroactively merge publications.
        self.assertNotEqual(keys['pmid', '4607227'], keys['doi', '10.1136/pgmj.49.569.209'])
        self.assertNotEqual(keys['pmid', '1346441'], keys['pmid', '1346440'])
        self.assertNotEqual(keys['pmid', '1346441'], keys['doi', '10.1016/0140-6736(92)91687-4'])
        for field, value in [('pmid', '15754448'), ('doi', '10.1136/pgmj.49.569.209')]:
            filtered = [r for r in self.exposed if r[field] != value]
            with self.assertRaisesRegex(ValueError, 'omits previously'):
                expanded_review.validate_development(filtered, required=self.exposed)

    def test_guard_even_if_a_later_team_merges_or_renames_historical_groups(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'future'
            b.prepare(path)
            prior = b.rows(path / 'development.csv', b.DEVELOPMENT)
            self.assertEqual(prior, controlled_register.next_development())
            expanded_review.validate_development(prior, required=self.exposed)
            merged = [dict(r, family_id='renamed') for r in prior]
            (path / 'plan.json').write_text(
                json.dumps(dict(self.data['plan'], sampling_frame='Test future frame'))
            )
            (path / 'development.csv').write_text(screening.as_csv(b.DEVELOPMENT, merged))
            template = dict(
                self.data['eligible'][0], doi='', pmid='999999991', report_id='control', family_id='new'
            )
            trials = [
                template,
                dict(template, report_id='merge', pmid='999999992', family_id='renamed'),
                dict(template, report_id='stale', pmid='999999993', family_id='prior-F1621'),
            ]
            for i, (doi, _) in enumerate(review.DISPUTES):
                trials.append(
                    dict(
                        template,
                        report_id='disputed' + str(i),
                        pmid='',
                        doi=doi,
                        family_id='other' + str(i),
                        pubmed_indexed='unknown',
                    )
                )
            (path / 'panel.csv').write_text(screening.as_csv(b.PANEL, trials))
            _, eligible, dropped = b.check_plan(path)
            self.assertEqual(eligible, [template])
            self.assertEqual(dropped, {r['report_id']: 'development family' for r in trials[1:]})
            self.assertNotIn(b.fingerprint(path), b.ARCHIVED_PANELS)
            (path / 'development.csv').write_text(
                screening.as_csv(b.DEVELOPMENT, [
                    dict(r, family_id='renamed') for r in expanded_review.next_development()
                ])
            )
            with self.assertRaisesRegex(ValueError, 'omits previously'):
                b.check_plan(path)

    def test_metadata_contradicting_an_existing_alias_cannot_supply_credit(self):
        for uid, doi in [('23', '10.1000/other'), ('44', '10.1000/a')]:
            left, right = {doi: uid}, {uid: doi}
            conflicts = graph.compare_prior(left, right, [dict(pmid='23', doi='10.1000/a')])
            self.assertEqual(conflicts[0]['doi'], doi)
            self.assertFalse(left or right)
        self.assertEqual(
            graph.compare_prior(
                {'10.1000/a': '23'}, {'23': '10.1000/a'}, [dict(pmid='23', doi='10.1000/a')]
            ),
            [],
        )

    def test_prior_family_can_reach_a_seed_missing_from_the_new_pool(self):
        panel = dict(
            articles={'item': dict(pmid='1', doi='', registries='', family_id='same')},
            occurrences=[],
            development=[dict(pmid='2', doi='', family_id='same', exposure='Prior unsampled')],
        )
        row = coverage.family_support(panel, {('pmid', '2'): '2'}, {}, set())['item']
        self.assertEqual((row['seed'], row['seed_family'], row['support']), ('no', 'yes', ['seed PMID 2']))


class PublicResults(unittest.TestCase):
    def test_optional_refresh_cannot_score_or_change_the_original_snapshot(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'refresh'
            shutil.copytree(fetch.TRACE, path)
            _, meta, _, _, _, _ = graph.snapshot(path)
            self.assertEqual(meta['changes_since_publication'], [])
            self.assertEqual(meta['changes'], [])
            with self.assertRaisesRegex(ValueError, 'refresh cannot replace'):
                coverage.evaluate(None, None, None, dict(published=False))
            trial = json.loads((path / 'aliases.json').read_text())
            trial['requests'][0]['utc'] = '2000-01-01T00:00:00Z'
            (path / 'aliases.json').write_text(json.dumps(trial))
            with self.assertRaisesRegex(ValueError, 'undated'):
                graph.snapshot(path)
            (path / 'first.json').write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'Changed citation capture'):
                graph.snapshot(path)

    @classmethod
    def setUpClass(cls):
        cls.rows = records('results')
        cls.metrics = {(r['panel'], r['group'], r['measure']): r for r in records('strata')}

    def test_paired_work_and_intervals(self):
        self.assertEqual(Counter(r['change'] for r in self.rows), {'added': 3, 'retained': 62})
        self.assertEqual(
            Counter(r['screening_status'] for r in self.rows),
            {'positive': 38, 'unclear': 22, 'unavailable': 2, 'absent': 3},
        )
        self.assertEqual(records('added'), [r for r in self.rows if r['change'] == 'added'])
        self.assertEqual(records('follow-up'), [r for r in self.rows if r['follow_up']])
        self.assertEqual(records('misses'), [])
        self.assertEqual(sum(r['seed'] == 'yes' for r in self.rows), 38)
        self.assertEqual(sum(r['seed_family'] == 'yes' for r in self.rows), 39)
        for key, expected in [
            ('fresh', (62, 65, 65)),
            ('not screened', (0, 3, 3)),
            ('two seeds', (62, 65, 65)),
            ('outside seed families', (23, 26, 26)),
        ]:
            m = self.metrics[key, 'All', 'combined']
            self.assertEqual(tuple(int(m[k]) for k in ('original', 'expanded', 'denominator')), expected)
        self.assertEqual(self.metrics['fresh', 'All', 'families']['expanded'], '64')
        m = self.metrics['fresh', 'All', 'combined']
        self.assertEqual(m['lower_95_pct'], f'{100 * 0.025 ** (1 / 65):.4f}')
        self.assertEqual(self.metrics['fresh', 'Controlled infection', 'combined']['result'], 'Untested')
        self.assertEqual(self.metrics['fresh', b.ERAS[0], 'combined']['original'], '22')
        self.assertEqual(len(self.metrics), 112)
        saved = records('routes')[0]
        self.assertEqual(
            [
                int(saved[k])
                for k in ('general', 'vaccine', 'both_discovery', 'any_discovery', 'targeted', 'pubmed')
            ],
            [7, 60, 5, 62, 5, 62],
        )

    def test_queue_crosswalk_keeps_both_keys_and_both_disagreement_directions(self):
        checked = records('screening')
        self.assertEqual(len(checked), 1015)
        self.assertEqual(sum(r['screening_status'] != 'absent' for r in checked), 344)
        self.assertEqual(
            Counter(r['review_action'] for r in checked),
            {'Check previous positive': 22, 'Check benchmark eligible': 27, '': 966},
        )
        positives = [r for r in checked if r['review_action'] == 'Check previous positive']
        self.assertTrue(all(r['screening_status'] == 'positive' for r in positives))
        self.assertEqual(Counter(r['benchmark_decision'] for r in positives), {'unclear': 21, 'exclude': 1})
        self.assertEqual(
            {r['report_id'] for r in checked if r['review_action'] == 'Check benchmark eligible'},
            {r['report_id'] for r in records('follow-up')},
        )
        queue = {r['target']: r for r in records('queue')}
        linked = [r for r in checked if r['queue_targets']]
        self.assertEqual(len(linked), 332)
        self.assertEqual(
            Counter(r['benchmark_decision'] for r in linked),
            {'eligible': 3, 'unclear': 101, 'exclude': 228},
        )
        self.assertEqual({r['report_id'] for r in linked if '|' in r['queue_targets']}, {'T0003', 'T0086'})
        unique = set()
        for row in linked:
            self.assertEqual(row['screening_status'], 'absent')
            for key in row['queue_targets'].split('|'):
                self.assertTrue(b.identifiers(row) & b.identifiers(queue[key]))
                unique.add(key)
        self.assertEqual(len(unique), 334)

    def test_direction_and_unique_seed_counts_recover_each_paired_gain(self):
        added = {r['trace_id']: r for r in records('added')}
        self.assertEqual(
            {r['report_id']: (r['direction'], r['distinct_seeds']) for r in added.values()},
            {'T0557': ('backward', '5'), 'T0787': ('both', '4'), 'T1309': ('forward', '2')},
        )
        by_seed = defaultdict(set)
        for r in records('links'):
            if r['target'] in added:
                self.assertNotEqual('PMID:' + r['seed'], r['target'])
                for provider in ('icite', 'europe_pmc'):
                    if r[provider]:
                        by_seed[r['target'], provider].add(r['seed'])
        for k, r in added.items():
            self.assertEqual(r['era'], b.ERAS[0])
            self.assertEqual(r['in_frame'], 'no')
            for provider in ('icite', 'europe_pmc'):
                self.assertGreaterEqual(len(by_seed[k, provider]), 2)
            self.assertEqual(len(by_seed[k, 'icite'] | by_seed[k, 'europe_pmc']), int(r['distinct_seeds']))
        diagnostic = records('prior-misses')
        self.assertEqual(Counter(r['panel'] for r in diagnostic), {'first': 1, 'second': 12})
        self.assertEqual(sum(r['traced'] == 'yes' for r in diagnostic), 13)
        self.assertEqual(sum(int(r['distinct_seeds']) >= 2 for r in diagnostic), 7)

    def test_omissions_do_not_double_count_duplicate_source_addresses(self):
        listed = records('sources')
        self.assertEqual(len({r['seed'] for r in listed if r['seed']}), 7)
        leaves = records('source-effects')
        self.assertEqual(len(leaves), 40 * 4)
        self.assertEqual(
            [r['source_ids'] for r in leaves if 'H12' in r['source_ids'] and r['era'] == 'All'], ['H12|V07']
        )
        for r in leaves:
            self.assertEqual(r['remaining'], r['expanded_combined'])
        support = {r['report_id']: r for r in records('seed-families')}
        self.assertEqual(len(support), 1631)
        self.assertEqual(sum(r['seed_family'] == 'yes' for r in support.values()), 216)
        self.assertIn('seed PMID 15612969', support['T0030']['support'])

    def test_offline_queue_is_the_complete_unassessed_subset_in_order(self):
        html = (ROOT / 'catalog/citation-queue.html').read_text(encoding='utf-8')
        raw = re.search(r'<script type="application/json" id="queue-data">(.*?)</script>', html, re.S)[1]
        self.assertFalse(any(char in raw for char in '<>&'))
        payload = json.loads(raw)
        queue = records('queue')
        self.assertEqual(payload['fields'], list(graph.CANDIDATES))
        self.assertEqual(len(payload['records']), len(queue))
        self.assertEqual(queue, [r for r in records('candidates') if r['screening_status'] == 'absent'])
        self.assertEqual(len(queue), 33709)
        self.assertEqual(sum(int(r['seeds']) >= 2 for r in queue), 7814)
        self.assertEqual(sum(r['retrieval'] == 'citation only' for r in queue), 32931)
        for r, values in zip(queue, payload['records']):
            target, pmid, doi, url, seeds, back, forward, icite, europe, route = values
            self.assertEqual(seeds, len(set(back + forward)))
            self.assertEqual(
                list(r.values()),
                list(
                    map(
                        str,
                        [
                            target,
                            pmid,
                            doi,
                            url,
                            seeds,
                            len(back),
                            len(forward),
                            icite,
                            europe,
                            route,
                            'absent',
                            '',
                        ],
                    )
                ),
            )
        disputed = next(r for r in records('candidates') if r['pmid'] == '4607227')
        self.assertEqual(disputed['doi'], '')
        self.assertEqual(len(records('conflicts')), 32)
