"""Offline tests for the link collector, retry behavior, identity and workload."""

from copy import deepcopy
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import citation_aliases as aliases
import citation_capture as check
import citation_fetch as fetch
import citation_graph as graph
from reference_review import read_time


TIME = '2026-12-26T20:00:00Z'


def record(route, ids, values, page=1):
    return dict(
        url=fetch.url_for(route, ids, page),
        sha256='c' * 64,
        selected_sha256=check.fingerprint(values),
        utc=TIME,
        failures=[],
        records=values,
    )


def receipt():
    return dict(
        plan=fetch.LOCK,
        started_utc=TIME,
        finished_utc=TIME,
        failed_runs=[],
        requests=[
            record('icite', ('1', '2'), [['1', [3], None]]),
            record('icite', ('2',), []),
            record('backward', ('1',), [1, [['MED', '3', '']]]),
            record('forward', ('1',), [0, []]),
            record('backward', ('2',), [0, []]),
            record('forward', ('2',), [0, []]),
        ],
    )


def european(d='backward', page=1, total=1, items=None):
    field = fetch.DIRECTIONS[d][:-1]
    return dict(
        hitCount=total,
        request=dict(
            source='MED', id='1', pageSize=fetch.PAGE, offSet=(page - 1) * fetch.PAGE + int(d == 'backward')
        ),
        **{
            field + 'List': {
                field: items
                if items is not None
                else [dict(source='MED', id='2', citedOrder=1, title='private field')]
            }
        },
    )


class CaptureAudit(unittest.TestCase):
    def test_frozen_seeds_and_both_directions(self):
        keys = fetch.seed_ids()
        self.assertEqual(len(keys), 1009)
        jobs = list(fetch.requests_for(keys))
        self.assertEqual(sum(len(ids) for route, ids in jobs if route == 'icite'), len(keys))
        self.assertEqual(sum(route != 'icite' for route, _ in jobs), 2 * len(keys))
        for route, ids, page in [
            ('icite', ('1', '1'), 1),
            ('icite', ('1',), 2),
            ('forward', ('1', '2'), 1),
            ('backward', ('0',), 1),
            ('other', ('1',), 1),
        ]:
            with self.assertRaises(ValueError):
                fetch.url_for(route, ids, page)

    def test_null_absent_and_empty_are_different(self):
        data = receipt()
        lists = check.unpack(data, ['1', '2'])
        self.assertEqual(lists['iCite', '2', 'backward'], ('absent', []))
        self.assertEqual(lists['iCite', '1', 'forward'], ('null', []))
        self.assertEqual(lists['Europe PMC', '1', 'forward'], ('returned', []))
        self.assertEqual(json.loads(check.encoded(data)), data)
        clone = deepcopy(data)
        for row in clone['requests']:
            del row['records']
        one, two, stats = check.paired(data, clone, ['1', '2'])
        self.assertEqual(one, two)
        self.assertFalse(stats['changes'])
        self.assertEqual(stats['first_occurrences'], 2)
        clone['started_utc'] = '2026-12-26T19:59:00Z'
        with self.assertRaises(ValueError):
            check.paired(data, clone, ['1', '2'])

    def test_receipt_order_missing_retry_wrong_projection_or_time(self):
        for action in ('retry', 'extra', 'reordered', 'hash', 'stamp', 'orphan', 'direction'):
            data = receipt()
            rows = data['requests']
            if action == 'retry':
                rows.pop(1)
            if action == 'direction':
                rows.pop(5)
            if action == 'extra':
                rows.append(deepcopy(rows[1]))
            if action == 'reordered':
                rows[4], rows[5] = rows[5], rows[4]
            if action == 'hash':
                rows[0]['records'][0][1].append(8)
            if action == 'stamp':
                rows[1]['utc'] = '2026-12-26T20:00:01Z'
            if action == 'orphan':
                del rows[2]['records']
            with self.subTest(action=action), self.assertRaises(ValueError):
                check.unpack(data, ['1', '2'])

    def test_no_text_and_invalid_seed_identity(self):
        self.assertEqual(check.project('backward', ['1'], 1, european()), [1, [['MED', '2', '']]])
        for change in [{'id': '9'}, {'source': 'PMC'}, {'offSet': 0}, {'pageSize': 0}]:
            doc = european()
            doc['request'].update(change)
            with self.assertRaises(ValueError):
                check.project('backward', ['1'], 1, doc)
        for item in [dict(source='MED', id='3', pmid='4'), dict(source='PMC', id='PMC3', pmid='3')]:
            with self.assertRaises(ValueError):
                check.project('forward', ['1'], 1, european('forward', items=[item]))
        for invalid in [[['1', [False], []]], [['3', [], []]], [['1', [], []], ['1', [], []]]]:
            with self.assertRaises(ValueError):
                check.validate('icite', ['1'], 1, invalid)
        for invalid in [
            [2, [['MED', '1', '']]],
            [0, [['MED', '1', '']]],
            [1, [['MED', '', '']]],
            [1, [['MED', '01', '']]],
            [1, [['MED', '3', '\t']]],
        ]:
            with self.assertRaises(ValueError):
                check.validate('forward', ['1'], 1, invalid)

    @patch.object(fetch, 'PAGE', 2)
    def test_page_total_repeat_and_cited_order(self):
        second = [['MED', '4', ''], ['MED', '5', '']]

        def page(route, ids, n):
            if route == 'icite':
                return [['1', [], []]]
            if route == 'forward':
                return [0, []]
            return [4, [['MED', '2', ''], ['MED', '3', '']] if n == 1 else second]

        outcomes = list(check.walk(['1'], page))
        self.assertEqual(len(outcomes[2][-1]), 4)
        second = [['MED', '2', '', 1], ['MED', '3', '', 2]]
        with self.assertRaisesRegex(ValueError, 'Repeated page'):
            list(check.walk(['1'], page))
        with self.assertRaises(ValueError):
            list(check.walk(['1'], lambda r, k, n: [5, second] if n == 2 else page(r, k, n)))
        doc = european(
            page=2,
            total=4,
            items=[dict(source='MED', id='2', citedOrder=1), dict(source='MED', id='3', citedOrder=2)],
        )
        self.assertEqual(check.project('backward', ['1'], 2, doc), [4, second])

    def test_repeat_ignores_order_but_preserves_multiplicity(self):
        key = ('Europe PMC', '1', 'backward')
        a = {key: ('returned', [['MED', '2', ''], ['MED', '3', '']])}
        b = {key: ('returned', [['MED', '3', '', 2], ['MED', '2', '', 1]])}
        delta = check.compare(a, b)[0]
        self.assertTrue(delta['order_only'])
        self.assertEqual((delta['added'], delta['removed']), (0, 0))
        b[key][1].append(['MED', '2', ''])
        self.assertEqual(check.compare(a, b)[0]['added'], 1)
        b[key] = ('null', [])
        self.assertEqual(check.compare(a, b)[0]['removed'], 2)

    @patch('citation_fetch.time.sleep')
    @patch('citation_fetch.urlopen')
    def test_validation_before_caching_and_resume(self, opening, sleep):
        url = fetch.url_for('backward', ('1',))

        def body(obj):
            return BytesIO(json.dumps(obj).encode())

        opening.side_effect = [body(european(total=2)), body(european())]
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            collector = fetch.Fetcher(folder)
            fetch.crawl(('backward', ('1',)), collector)
            info, result = fetch.archived(folder, url)
            self.assertEqual(len(info['failures']), 1)
            self.assertEqual(info['failures'][0]['status'], 200)
            self.assertEqual(len(info['failures'][0]['sha256']), 64)
            self.assertEqual(result, european())
            fetch.crawl(('backward', ('1',)), collector)
            self.assertEqual(opening.call_count, 2)
            _, path = fetch.paths(folder, url)
            path.write_bytes(b'{}')
            with self.assertRaisesRegex(ValueError, 'response changed'):
                fetch.crawl(('backward', ('1',)), collector)

    def test_metadata_link_must_match_requested_record(self):
        def doc(item):
            return dict(hitCount=1, resultList=dict(result=[item]))

        with self.assertRaises(ValueError):
            aliases.project('MED', ['1'], doc(dict(source='MED', id='1', pmid='2')))
        with self.assertRaises(ValueError):
            aliases.project('PMC', ['PMC1'], doc(dict(source='PMC', id='PMC1', pmid='2')))
        item = doc(dict(source='MED', id='1', pmid='1', doi='10.1111/x'))
        self.assertEqual(aliases.project('DOI', ['10.1111/xx'], item), [1, []])
        item['hitCount'] = 2
        with self.assertRaises(ValueError):
            aliases.project('MED', ['1'], item)
        key = '10.1234/(sici)10<sample>2.0;2-c'
        self.assertEqual(aliases.doi('https://doi.org/' + key.upper()), key)
        self.assertNotIn('<', graph.paper_url('', '', key))

    def test_lookup_cannot_add_unrequested_identifier(self):
        lists = {('iCite', '1', 'forward'): ('returned', [2])}
        src, batch = next(aliases.batches(lists))
        r = dict(
            url=aliases.address(src, batch), sha256='1' * 64, utc=TIME, records=[1, [['3', '10.5555/w']]]
        )
        data = dict(plan=fetch.LOCK, requests=[r])

        def read():
            r['selected_sha256'] = check.fingerprint(r['records'])
            return aliases.unpack(lists, data, read_time(TIME), date(2026, 12, 26))

        with self.assertRaises(ValueError):
            read()
        r['records'] = [1, [['2', '10.5555/w']]]
        self.assertEqual(read(), {('MED', '2'): '10.5555/w'})
        r['utc'] = '2026-12-27T00:00:00Z'
        with self.assertRaises(ValueError):
            read()


class LinkAggregation(unittest.TestCase):
    def setUp(self):
        self.screen = ({}, {}, {})
        self.rows = {
            ('iCite', '1', 'backward'): ('returned', [1, 3, 3]),
            ('Europe PMC', '1', 'backward'): (
                'returned',
                [['MED', '3', ''], ['', '', '10.1234/TEST'], ['', '', '']],
            ),
            ('Europe PMC', '1', 'forward'): ('returned', [['PPR', 'PPR1', '10.5555/p']]),
            ('iCite', '2', 'forward'): ('returned', [3]),
            ('Europe PMC', '2', 'backward'): ('returned', [['PPR', 'PPR1', ''], ['PMC', 'PMC7', '']]),
        }
        self.lookups = {('MED', '1'): '', ('MED', '2'): '', ('MED', '3'): '10.1234/test'}
        self.initial = {
            k: dict(ledger='main', screening_key=k, publication_status='clear') for k in ('1', '2')
        }

    def assemble(self):
        receipts = {(*key, 1): dict(url='https://example.org/', utc=TIME) for key in self.rows}
        g = graph.normalize(self.rows, self.lookups, self.screen, [], self.initial, receipts)
        g['receipts'] = receipts
        g['candidates'] = graph.candidates(g, [], [], self.screen)
        return g

    def test_no_credit_for_seed_or_lookup_and_no_duplicate_votes(self):
        self.lookups['MED', '9'] = '10.1111/extra'
        g = self.assemble()
        self.assertEqual(set(g['targets']), {'PMID:3', 'PMC:PMC7', 'DOI:10.5555/p'})
        top = next(r for r in g['candidates'] if r['pmid'] == '3')
        self.assertEqual((top['seeds'], top['backward'], top['forward']), (2, 1, 1))
        edge = g['links'][0]
        self.assertEqual((edge['icite'], edge['europe_pmc']), (['2', '3'], ['1', '2']))
        self.assertEqual(len(g['gaps']), 3)
        self.assertEqual(len(list(graph.link_events(g))), 4)
        self.assertEqual(graph.workload(g)['all']['external_only'], 1)
        self.assertEqual(graph.workload(g)['two_seeds']['queue'], 2)
        self.rows['iCite', '2', 'forward'] = ('returned', [])
        lone = self.assemble()
        self.assertEqual(len(list(graph.link_events(lone, 2))), 2)
        self.assertEqual(graph.workload(lone)['two_seeds']['targets'], 1)

    def test_discard_ambiguous_doi_but_keep_med(self):
        self.lookups['MED', '4'] = '10.1234/test'
        g = self.assemble()
        self.assertEqual(g['targets']['PMID:3'], ('3', ''))
        self.assertNotIn('DOI:10.1234/test', g['targets'])
        self.assertEqual(g['conflicts'][0]['pmids'], ['3', '4'])
        self.assertIn('ambiguous DOI', {r['reason'] for r in g['gaps']})
        self.rows['Europe PMC', '2', 'backward'][1][0][2] = '10.5555/other'
        g = self.assemble()
        self.assertIn('PPR:PPR1', g['targets'])
        self.assertFalse(any(r['doi'].startswith('10.5555/') for r in graph.link_events(g)))

    def test_unconfirmed_seed_is_not_a_valid_zero(self):
        del self.lookups['MED', '2']
        with self.assertRaises(ValueError):
            self.assemble()
        self.rows['Europe PMC', '2', 'backward'] = ('returned', [])
        self.assertEqual(self.assemble()['coverage'][-1]['status'], 'unconfirmed seed')

    def test_previous_screen_is_distinct_from_retrieval(self):
        uid = ('PubMed', '3')
        self.screen = ({('pmid', '3'): {uid}}, {uid: ('full', 'exclude', 'scope')}, {uid: {'3'}})
        g = self.assemble()
        self.assertEqual(graph.workload(g)['all']['assessed'], 1)
        self.assertEqual(graph.workload(g)['all']['queue'], 2)
        csv = graph.products(g)
        self.assertNotIn('PMID:3', csv['catalog/citation-queue.csv'])
        self.assertIn('PMID:3', csv['catalog/citation-candidates.csv'])
        earlier = dict(pmid='', doi='10.5555/p')
        rows = graph.candidates(g, [dict(database='PubMed', identifier='3')], [earlier], self.screen)
        self.assertEqual(graph.totals(rows)['auxiliary_only'], 1)
        self.assertEqual(graph.totals(rows)['prior_pubmed'], 1)

    def test_seed_rule_includes_flagged_but_never_suspended(self):
        ledger = [
            dict(
                database='PubMed',
                identifier=str(k),
                ledger='main',
                decision='include',
                screening_key=str(k),
            )
            for k in (3, 2, 1)
        ]
        ledger[0]['decision'] = 'exclude'
        rows = graph.seeds(ledger, {'1': 'suspended', '2': 'check version'})
        self.assertEqual([(r['pmid'], r['trace']) for r in rows], [('1', 'no'), ('2', 'yes')])
