"""Independent sampling, source reconciliation and safeguards against inflated coverage."""

from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from audit_search import AMENDMENT
from audit_identifiers import articles, validate_aliases
import benchmark as b
from catalog import catalog
import supplement as sp

SAVED = AMENDMENT / 'supplement'
D = catalog()
DAY = date(2026, 12, 22)
TRAIN = [dict(family_id='training', pmid='456', doi='', exposure='known item')]


def record(n, **updates):
    report = dict(
        report_id=f'R{n}',
        family_id=f'F{n}',
        year='2001',
        pmid=str(n),
        doi='',
        pubmed_indexed='yes',
        indexing_evidence='Looked up in synthetic index',
        frame_source='Sample B',
        evidence_url='https://example.org/report',
        locator='Table 1',
        reviewer_a='AA',
        vote_a='eligible',
        reviewer_b='BB',
        vote_b='eligible',
        adjudicator='',
        resolution='',
        reason='',
        decided_on='2026-12-20',
    )
    return {**report, **updates}


def event(pmid='', doi='', status='record', method='forward'):
    return dict(
        pmid=pmid,
        doi=doi,
        status=status,
        method=method,
        evidence_url='https://example.org/trace',
        locator='Frozen reference list',
        captured_on='2026-12-22',
    )


class Benchmark(unittest.TestCase):
    def test_exact_intervals_include_small_sample_uncertainty(self):
        lo, hi = b.interval(95, 100)
        self.assertAlmostEqual(lo, 0.88716509)
        self.assertAlmostEqual(hi, 0.98356812)
        self.assertAlmostEqual(b.interval(25, 25)[0], 0.025 ** (1 / 25))
        self.assertEqual(b.interval(0, 25)[0], 0.0)
        self.assertIsNone(b.interval(0, 0))
        with self.assertRaises(ValueError):
            b.interval(5, 4)

    def test_lock_detects_any_edit_except_later_retrieval(self):
        with TemporaryDirectory() as root:
            p = Path(root) / 'test'
            b.prepare(p)
            with self.assertRaisesRegex(ValueError, 'scope'):
                b.check_plan(p)
            original = b.fingerprint(p)
            (p / 'events.csv').write_text('supplement')
            self.assertEqual(original, b.fingerprint(p))
            (p / 'development.csv').write_text('new training record')
            self.assertNotEqual(original, b.fingerprint(p))

    def test_hold_out_whole_families_and_alternate_identifiers(self):
        panel = [
            record(1),
            record(2, family_id='training'),
            record(3, family_id='F4'),
            record(4, pmid='16695243'),
            record(5, pmid='', doi='10.1172/jci101633', pubmed_indexed='unknown'),
            record(6, vote_a='exclude', vote_b='exclude', reason='wrong exposure'),
            record(7, vote_a='exclude', adjudicator='CC', resolution='eligible', reason='New evidence'),
        ]
        kept, reasons = b.confirmed(panel, TRAIN, DAY)
        self.assertEqual([r['report_id'] for r in kept], ['R1', 'R7'])
        for key in ('R2', 'R3', 'R4', 'R5'):
            self.assertEqual(reasons[key], 'development family')
        self.assertEqual(reasons['R6'], 'exclude')
        for invalid in (
            record(9, reviewer_a='BB'),
            record(9, pmid='1'),
            record(9, vote_b='exclude'),
            record(9, year='bad'),
            record(9, pmid=''),
            record(9, indexing_evidence=''),
        ):
            with self.assertRaises(ValueError):
                b.confirmed([record(1), invalid], TRAIN, DAY)

    def test_historical_and_vaccine_examples_and_alternate_identifiers_are_exposed(self):
        known = b.development_identifiers()
        historical = {r['source_id'][4:] for r in D['historical'] if
                      (r['carrat_reference'] or r['hct_rows']) and r['source_id'].startswith('PMID')}
        self.assertEqual(len(historical), 102)
        for pmid in historical | {'24495909', '26755593', '38052824', '36350017'}:
            self.assertIn(('pmid', pmid), known)
        self.assertIn(('doi', '10.1093/ofid/ofz360.2425'), known)
        panel = [record(1, pmid='24495909'), record(2, family_id='F1'), record(3)]
        kept, why = b.confirmed(panel, TRAIN, DAY)
        self.assertEqual([r['report_id'] for r in kept], ['R3'])
        self.assertEqual(set(why), {'R1', 'R2'})

    def test_bound_strategy_ignores_counts_but_rejects_design_changes(self):
        original = D['queries']
        plan = {'strategy_sha256': b.strategy_hash(original)}
        b.check_strategy(plan, [{**q, 'hits': 0} for q in reversed(original)])
        for name in ('purpose', 'query', 'query_id', 'database'):
            with self.subTest(field=name), self.assertRaisesRegex(ValueError, 'Strategy'):
                b.check_strategy(plan, [{**original[0], name: 'revised'}, *original[1:]])
        with self.assertRaisesRegex(ValueError, 'Repeated'):
            b.strategy_hash([*original, original[0]])

    def test_vaccine_search_hits_count_once_and_unknown_routes_fail(self):
        primary = [r for r in D['hits'] if r['database'] == 'PubMed']
        only = [r for r in primary if set(r['query_ids']) <= {'vp1', 'vp2'}]
        self.assertEqual(len(only), 314)
        self.assertEqual(sum(len(r['query_ids']) == 2 for r in only), 3)
        cases = [record(i, pmid=r['identifier']) for i, r in enumerate(only)]
        report = b.evaluate(D, cases, [], set(), DAY)
        stats = report['summary']['overall']
        for field in ('discovery', 'all_pubmed', 'combined'):
            self.assertEqual(stats[field]['found'], len(only))
        self.assertEqual(stats['unique_targeted'], 0)
        for actual, hit in zip(report['by_report'], only):
            self.assertEqual(actual['routes'], sorted(hit['query_ids']))
        mixed = {**only[0], 'query_ids': ['vp1', next(q['query_id'] for q in D['queries']
                 if q['database'] == 'PubMed' and q['purpose'] == 'targeted follow-up')]}
        check = b.evaluate({**D, 'hits': [mixed]}, cases[:1], [], set(), DAY)
        self.assertEqual(check['by_report'][0]['routes'], sorted(mixed['query_ids']))
        self.assertEqual(check['summary']['overall']['unique_targeted'], 0)
        with self.assertRaisesRegex(ValueError, 'indexability'):
            b.evaluate(D, [{**cases[0], 'pubmed_indexed': 'no'}], [], set(), DAY)
        for change in [dict(queries=[*D['queries'], dict(query_id='new', database='PubMed', purpose='unexpected')]),
                       dict(hits=[{**only[0], 'query_ids': ['wrong']}])]:
            with self.assertRaisesRegex(ValueError, 'Unrecognized PubMed'):
                b.evaluate({**D, **change}, cases, [], set(), DAY)

    def test_separate_denominators_and_alias_checks(self):
        d = dict(
            queries=[
                dict(database='PubMed', query_id=str(i), purpose=p)
                for i, p in enumerate(('discovery', 'targeted follow-up', 'reference check'))
            ],
            hits=[dict(database='PubMed', identifier=str(i + 1), query_ids=[str(i)]) for i in range(3)],
        )
        cases = [
            record(1, year='1989'),
            record(2, year='1990'),
            record(3, year='2010', family_id='F2'),
            record(4, pmid='', doi='10.1234/four', pubmed_indexed='no'),
            record(5, pmid='', doi='10.1234/five', pubmed_indexed='unknown'),
        ]
        hits = [event(doi='10.1234/four')]
        report = b.evaluate(d, cases, hits, {'forward'}, DAY)
        self.assertEqual(report['misses'], ['R3', 'R5'])
        stats = report['summary']['overall']
        self.assertEqual((stats['discovery']['denominator'], stats['discovery']['found']), (3, 1))
        self.assertEqual(
            (
                stats['all_pubmed']['found'],
                stats['combined']['denominator'],
                stats['combined']['found'],
            ),
            (2, 5, 3),
        )
        self.assertEqual((stats['families'], stats['families_any_report']), (4, 3))
        self.assertEqual(stats['unique_targeted'], 1)
        self.assertEqual(report['summary']['before 1990']['eligible'], 1)
        self.assertEqual(report['summary']['2010 onward']['discovery']['found'], 0)
        self.assertTrue(
            b.evaluate(d, cases, [event(status='zero')], {'forward'}, DAY)['routes_complete']
        )
        self.assertFalse(
            b.evaluate(d, cases, [event(status='unavailable')], {'forward'}, DAY)['routes_complete']
        )
        for invalid in (
            [],
            [event('1', method='known item')],
            [event('1', '10.1234/four')],
            [event('1'), event(status='zero')],
            [event()],
        ):
            with self.assertRaises(ValueError):
                b.evaluate(d, cases, invalid, {'forward'}, DAY)
        with self.assertRaisesRegex(ValueError, 'indexability'):
            b.evaluate(d, [record(1, pubmed_indexed='no')], [], set(), DAY)


class Supplementary(unittest.TestCase):
    def test_frozen_runs_reconcile_and_keep_failures(self):
        after = sp.verify(SAVED, D)
        first = sp.verify(SAVED, D, initial=True)
        self.assertEqual(set(after) - set(first), {'oa-text'})
        self.assertEqual(set(sp.differences(first, after)), {'cr-resource', 'cr-collection'})
        self.assertEqual(len(after), 13)
        self.assertIn(('Reference position', '18230677#11'), after['ep-references-18230677'])
        ranked = set().union(*(after[k] for k in ('cr-recent', 'cr-resource', 'cr-collection')))
        self.assertTrue({('DOI', d) for d in sp.REFERENCES} <= ranked)

    def test_pmid_aliases_are_not_inferred(self):
        def response(base, params):
            return {
                'result': {
                    'uids': ['1'],
                    '1': {'uid': '1', 'articleids': [{'idtype': 'doi', 'value': '10.1234/ABC'}]},
                }
            }

        self.assertEqual(list(articles(['1'], response)), [dict(pmid='1', doi='10.1234/abc', pmcid='')])
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            list(articles(['1', '2'], response))
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            validate_aliases(D, [])
        frame = {('PubMed', '1')}
        keys = sp.queue_keys(frame, [dict(pmid='1', doi='10.1234/abc', pmcid='PMC234')])
        self.assertEqual(sp.overlap(sp.item('PPR', 'example', doi='10.1234/abc'), keys), 'yes')
        self.assertEqual(sp.overlap(sp.item('OpenAlex', 'W1', pmcid='PMC234'), keys), 'yes')
        self.assertEqual(sp.overlap(sp.item('OpenAlex', 'W2'), keys), 'no')

    def test_registry_pages_and_limits(self):
        markup = '23 result(s) found. Displaying page 2 of 2. EudraCT Number:</span> 2021-111111-11'
        self.assertEqual(sp.parse_euctr(markup, 2)[0], 23)
        with self.assertRaisesRegex(ValueError, 'Unexpected'):
            sp.parse_euctr(markup, 1)
        with patch(
            'supplement.request',
            return_value={
                'message': {'total-results': 100, 'items': [{'DOI': '10.1186/ISRCTN12345678'}]}
            },
        ):
            result = sp.fetch_route('small', sp.CROSSREF, {'rows': 1}, 'ranked')
            self.assertEqual((result[0], len(result[2])), (100, 1))
            with self.assertRaisesRegex(ValueError, 'Split'):
                sp.fetch_route('small', sp.CROSSREF, {'rows': 1}, 'registry')

    def test_cursor_drift_and_duplicate_prevention(self):
        def response(token, total, identifier):
            return dict(
                hitCount=total,
                nextCursorMark=token,
                resultList={'result': [dict(source='MED', id=identifier)]},
            )

        for second, error in (
            (response('z', 3, '2'), 'total changed'),
            (response('z', 2, '1'), 'duplicate'),
        ):
            with patch('supplement.request', side_effect=[response('a', 2, '1'), second]):
                with self.assertRaisesRegex(ValueError, error):
                    sp.fetch_route('title', 'test', {}, 'cursor')
        with patch('supplement.request', return_value=response('*', 2, '1')):
            with self.assertRaisesRegex(ValueError, 'cursor'):
                sp.fetch_route('title', 'test', {}, 'cursor')


if __name__ == '__main__':
    unittest.main()
