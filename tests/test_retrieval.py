"""Completeness, strategy and drift regressions. All service responses are synthetic."""

from io import BytesIO
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import recheck_searches as replay
import audit_search
from copy import deepcopy
from catalog import DATA, read_table


def response(payload, total=None):
    stream = BytesIO(json.dumps(payload).encode())
    stream.headers = {} if total is None else {'total_records': str(total)}
    return stream


def clinical(*ids, total=None, token=None):
    page = {'studies': [{'protocolSection': {'identificationModule': {'nctId': i}}} for i in ids]}
    if total is not None:
        page['totalCount'] = total
    if token:
        page['nextPageToken'] = token
    return page


def datacite(ids, total, token=None):
    links = {}
    if token:
        links['next'] = replay.DATACITE + '?page%5Bcursor%5D=' + token
    return {'data': [{'id': i} for i in ids], 'meta': {'total': total}, 'links': links}


class Pages(unittest.TestCase):
    def test_registry_total_can_be_first_page_only(self):
        with patch.object(
            replay, 'request', side_effect=[clinical('A', total=2, token='next'), clinical('B')]
        ) as send:
            self.assertEqual(replay.clinic('{}'), {'A', 'B'})
            self.assertEqual(send.call_args.args[1].get('pageToken'), 'next')

    def test_inconsistent_registry_page_is_never_complete(self):
        for pages in [
            [clinical('A')],
            [clinical('A', total=2)],
            [clinical('A', total=4, token='x'), clinical('B', total=2)],
            [clinical('A', total=2, token='x'), clinical('A')],
            [clinical('A', total=1, token='x')],
            [clinical(total=1, token='x')],
        ]:
            with self.subTest(pages=pages), patch.object(replay, 'request', side_effect=pages):
                with self.assertRaises(ValueError):
                    replay.clinic('{}')

    @patch.object(replay.time, 'sleep')
    def test_pride_short_first_page_does_not_truncate_capture(self, _):
        with patch.object(
            replay,
            'urlopen',
            side_effect=[response([{'accession': 'P1'}], 2), response([{'accession': 'P2'}], 2)],
        ) as send:
            self.assertEqual(replay.archive('PRIDE', 'q'), {'P1', 'P2'})
            pages = [
                parse_qs(urlsplit(c.args[0].full_url).query)['page'][0] for c in send.call_args_list
            ]
            self.assertEqual(pages, ['0', '1'])

    @patch.object(replay.time, 'sleep')
    def test_pride_guardrails_and_reported_zero(self, _):
        seq = [{'accession': 'P1'}]
        for replies in [
            [response([])],
            [response(seq)],
            [response(seq, 'bogus')],
            [response(seq, 2), response([], 2)],
            [response(seq, 2), response(seq, 2)],
            [response(seq, 3), response([{'accession': 'P2'}], 2)],
            [response(seq, 0)],
        ]:
            with self.subTest(pages=len(replies)), patch.object(replay, 'urlopen', side_effect=replies):
                with self.assertRaises(ValueError):
                    replay.archive('PRIDE', 'q')
        with patch.object(replay, 'urlopen', return_value=response([], 0)):
            self.assertEqual(replay.archive('PRIDE', 'q'), set())
        payload = {'page': {'totalElements': 1}, '_embedded': {'projects': seq}}
        with patch.object(replay, 'urlopen', return_value=response(payload, 2)):
            with self.assertRaises(ValueError):
                replay.archive('PRIDE', 'q')
        with patch.object(replay, 'urlopen', return_value=response(payload)):
            self.assertEqual(replay.archive('PRIDE', 'q'), {'P1'})

    def test_arrayexpress_stable_total_and_last_short_page(self):
        page = lambda k, n: {'hits': [{'accession': k}], 'totalHits': n}
        with patch.object(replay, 'request', side_effect=[page('a', 2), page('b', 2)]) as send:
            self.assertEqual(replay.archive('ArrayExpress', 'q'), {'a', 'b'})
            self.assertEqual(send.call_args.args[1]['page'], 2)
        with patch.object(replay, 'request', side_effect=[page('a', 4), page('b', 2)]):
            with self.assertRaisesRegex(ValueError, 'total'):
                replay.archive('ArrayExpress', 'q')

    def test_datacite_cursor_is_scoped_and_cannot_repeat_or_disappear(self):
        first = datacite(['a'], 3, 'second')
        outside = datacite(['b'], 3, 'next')
        outside['links']['next'] = 'https://example.org/dois?page%5Bcursor%5D=x'
        for bad in [
            outside,
            datacite(['b'], 3, 'second'),
            datacite(['b'], 3),
            datacite(['b'], 2),
            datacite(['a'], 3, 'third'),
            datacite([], 3),
        ]:
            with self.subTest(page=bad), patch.object(replay, 'request', side_effect=[first, bad]):
                with self.assertRaises(ValueError):
                    replay.archive('DataCite', 'q')

    def test_ncbi_counts_and_accession_mapping(self):
        for db, field in [('gds', 'accession'), ('bioproject', 'project_acc')]:
            ids = [str(i) for i in range(66)]
            pages = [{'esearchresult': {'count': str(len(ids)), 'idlist': ids}}]
            pages += [
                {'result': {key: {field: 'x' + key} for key in part}} for part in [ids[:65], ids[65:]]
            ]
            expected = iter([None, ids[:65], ids[65:]])
            replies = iter(pages)

            def reply(endpoint, params):
                batch = next(expected)
                if batch is None:
                    self.assertTrue(endpoint.endswith('esearch.fcgi'))
                    self.assertEqual(params.get('retmax'), 5000)
                else:
                    self.assertTrue(endpoint.endswith('esummary.fcgi'))
                    self.assertEqual(params.get('id'), ','.join(batch))
                return next(replies)

            with patch.object(replay, 'request', side_effect=reply) as send:
                self.assertEqual(replay.ncbi(db, 'q'), {'x' + key for key in ids})
                self.assertEqual(send.call_count, 3)
        with patch.object(
            replay, 'request', return_value={'esearchresult': {'count': '2', 'idlist': ['1']}}
        ):
            with self.assertRaises(ValueError):
                replay.ncbi('pubmed', 'q')


class History(unittest.TestCase):
    def test_amendment_is_reconstructible_and_improves_development_coverage(self):
        parent, child = audit_search.verify_history()
        items = read_table(audit_search.AMENDMENT / 'development-items.csv')
        self.assertEqual(audit_search.coverage(*parent, items)[-1], ('overall', 103, 68, 76))
        self.assertEqual(audit_search.coverage(*child, items)[-1], ('overall', 103, 71, 79))
        self.assertEqual(set(parent[1]) - set(child[1]), {('PubMed', '43130251')})
        self.assertEqual(len(set(child[1]) - set(parent[1])), 307)
        self.assertEqual(len(child[1]), 3208)

    def test_replay_detects_moved_identifiers_and_cannot_hide_a_changed_translation(self):
        before = {('a', '1'): {'q1'}}
        change = dict(
            database='a',
            identifier='1',
            old_query_ids='q2',
            new_query_ids='q3',
            change='query membership changed',
        )
        with self.assertRaises(ValueError):
            audit_search.apply_changes(before, [change])
        run = json.loads((audit_search.AMENDMENT / 'replication.json').read_text())
        original = deepcopy(run)
        original['finished_utc'] = run['started_utc']
        run['queries']['pm1']['translation'] += ' drift'
        with self.assertRaisesRegex(ValueError, 'replication differs'):
            audit_search.compare_runs(original, run)


class Strategy(unittest.TestCase):
    def test_grouping_checks_the_current_group_and_ignores_phrases(self):
        for q in [
            '(A AND B) OR (C AND D)',
            '"A AND B" OR C[tiab]',
            '("A OR (B)" AND C) OR D',
            'A OR ("OR" AND B)',
            json.dumps({'query.term': 'A OR B', 'query.titles': 'C AND D'}),
        ]:
            replay.check_grouping(q)
        for q in [
            'A OR B AND C',
            'X AND (A OR B AND C)',
            '(A OR B',
            'C)',
            '"oops',
            json.dumps({'query.term': 'A OR B AND C'}),
        ]:
            with self.subTest(q=q), self.assertRaises(ValueError):
                replay.check_grouping(q)

    def test_active_query_ledger_is_unambiguous(self):
        for row in read_table(DATA / 'review/queries.csv'):
            with self.subTest(query=row['query_id']):
                replay.check_grouping(row['query'])
