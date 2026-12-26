"""The search used for future refreshes must retain the complete expanded strategy."""

from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import active_search as active
import benchmark
from catalog import catalog
import recheck_searches as replay
import refresh
import supplementary_search


class ActiveSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reviewed = catalog()
        cls.saved = active.load()

    def test_complete_transition(self):
        active.verify_transition(self.reviewed, self.saved)
        self.assertEqual(len(self.reviewed['queries']), 46)
        self.assertEqual(len(self.saved['queries']), 48)
        self.assertEqual(len(self.saved['hits']), 14114)
        queries = {q['query_id']: q for q in self.saved['queries']}
        for name, term in supplementary_search.TERMS.items():
            self.assertEqual(queries[name]['query'], term)
            self.assertEqual(queries[name]['purpose'], 'vaccine discovery')
        pubmed = [r['identifier'] for r in self.saved['hits'] if r['database'] == 'PubMed']
        self.assertEqual(len(set(pubmed)), 13323)
        self.assertEqual(len(pubmed), len(set(pubmed)))
        bad = deepcopy(self.saved)
        bad['hits'].pop()
        with self.assertRaisesRegex(ValueError, 'memberships'):
            active.verify_transition(self.reviewed, bad)

    def test_cli_defaults_and_explicit_legacy_baseline(self):
        for args, n in [([], 48), (['--original'], 46)]:
            with self.subTest(args=args):
                with (
                    patch.object(sys, 'argv', ['refresh', 'unused', *args]),
                    patch.object(refresh, 'capture', return_value=0) as capture,
                ):
                    self.assertEqual(refresh.main(), 0)
                    self.assertEqual(len(capture.call_args.args[0]), n)
                    self.assertEqual(capture.call_args.kwargs['baseline'], capture.call_args.args[0])
                with (
                    patch.object(sys, 'argv', ['recheck', *args]),
                    patch.object(replay, 'compare', return_value=0) as compare,
                ):
                    self.assertEqual(replay.main(), 0)
                    self.assertEqual(len(compare.call_args.args[0]['queries']), n)

    def test_prepare_binds_new_terms_and_old_freeze_stays_verifiable(self):
        with TemporaryDirectory() as td:
            folder = Path(td) / 'plan'
            benchmark.prepare(folder)
            plan = json.loads((folder / 'plan.json').read_text())
            benchmark.check_strategy(plan, self.saved['queries'])
            self.assertFalse(benchmark.original_strategy(plan))
            with self.assertRaisesRegex(ValueError, 'Strategy'):
                benchmark.check_strategy(plan, self.reviewed['queries'])
        with patch.dict(supplementary_search.TERMS, vt2='changed'):
            with self.assertRaisesRegex(ValueError, 'Strategy'):
                active.definitions()

    def test_large_pubmed_results_must_be_complete(self):
        identifiers = [str(i) for i in range(1, 6987)]
        result = dict(count='6986', idlist=identifiers, retstart='0', querytranslation='translated')
        with patch.object(replay, 'request', return_value={'esearchresult': result}) as send:
            self.assertEqual(replay.ncbi('pubmed', 'trial'), set(identifiers))
            self.assertEqual(send.call_args.args[1]['retmax'], 9999)
        for invalid in [
            {'retstart': '1'},
            {'retstart': 0.5},
            {'count': 6986.5},
            {'count': '3', 'idlist': '123'},
            {'count': '3', 'idlist': {'1': 0, '2': 0, '3': 0}},
            {'count': '3', 'idlist': [1, 2, 3]},
            {'count': '1', 'idlist': [None]},
            {'count': '10000'},
            {'idlist': identifiers[:-1]},
            {'idlist': identifiers[:-1] + ['1']},
            {'idlist': identifiers[:-1] + ['abc']},
            {'warninglist': {'phrasesignored': ['word']}},
        ]:
            with patch.object(replay, 'request', return_value={'esearchresult': {**result, **invalid}}):
                with self.assertRaises(ValueError):
                    replay.ncbi('pubmed', 'trial')

    def test_translation_drift_with_identical_identifiers(self):
        def changed(q, details):
            details['translation'] = 'new translation'
            return {r['identifier'] for r in self.saved['hits'] if q['query_id'] in r['query_ids']}

        output = io.StringIO()
        with patch.object(replay, 'search', side_effect=changed), redirect_stdout(output):
            self.assertEqual(replay.compare(self.saved, ['vt2']), 1)
        self.assertIn('"translation_changed": true', output.getvalue())

    def test_invalid_route_membership_is_rejected(self):
        queries = [dict(query_id='vt1', database='PubMed', hits=1)]
        row = dict(database='PubMed', identifier='10', query_ids=['vt1'])
        for rows in [
            [],
            [row, row],
            [{**row, 'query_ids': []}],
            [{**row, 'query_ids': ['vt1', 'vt1']}],
            [{**row, 'query_ids': ['unknown']}],
            [{**row, 'identifier': 'not a PMID'}],
            [{**row, 'database': 'DataCite'}],
        ]:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                active.validate_membership(queries, rows)
