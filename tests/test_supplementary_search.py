"""Check completeness, provenance, and separation from the original comparison."""

from collections import Counter
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from shutil import copytree
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from reference_coverage import TABLE
from benchmark import rows
import supplementary_search as ss


class AddedSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.first, cls.repeat, cls.hits = ss.paired()

    def test_captured_counts(self):
        self.assertEqual(len(self.hits), 11122)
        self.assertEqual(
            Counter('|'.join(v) for v in self.hits.values()), {'vt1': 4562, 'vt2': 4136, 'vt1|vt2': 2424}
        )
        self.assertEqual([self.first['queries'][q]['reported'] for q in ss.TERMS], [6986, 6560])
        self.assertEqual(self.first['queries']['vt1']['sha256'], self.repeat['queries']['vt1']['sha256'])
        self.assertLessEqual(
            ss.timestamp(self.first['finished_utc']), ss.timestamp(self.repeat['started_utc'])
        )

    def test_diagnostic_is_limited_to_the_missed_set(self):
        result = ss.recovery(rows(ROOT / 'catalog/reference-misses.csv', TABLE), self.hits)
        self.assertEqual(len(result), 66)
        self.assertEqual(
            Counter((r['vt1'], r['vt2']) for r in result),
            {('yes', 'yes'): 49, ('yes', 'no'): 15, ('no', 'yes'): 1, ('no', 'no'): 1},
        )
        self.assertEqual([row['pmid'] for row in result if row['found_by_query'] == 'no'], [''])
        self.assertEqual(
            [row['pathway'] for row in result if row['found_by_query'] == 'no'], ['Controlled infection']
        )
        with self.assertRaisesRegex(ValueError, 'Only earlier misses'):
            ss.recovery([{'combined': 'yes'}], self.hits)

    @staticmethod
    def simulated(url, params):
        ids = ['5', '1'] if params['term'] == ss.TERMS['vt1'] else ['5', '10']
        return {'esearchresult': dict(count='2', retstart='0', querytranslation='simulated', idlist=ids)}

    def test_collection_must_create_a_fresh_directory(self):
        with TemporaryDirectory() as tmp, patch.object(ss, 'now', return_value='2026-12-26T10:00:00Z'):
            folder = Path(tmp) / 'capture'
            log, ids = ss.collect(folder, self.simulated)
            self.assertEqual(log['distinct'], 3)
            self.assertEqual(list(ids), ['1', '5', '10'])
            self.assertEqual(ids['5'], ['vt1', 'vt2'])
            with self.assertRaises(FileExistsError):
                ss.collect(folder, self.simulated)
            (folder / 'pmids.csv').write_text((folder / 'pmids.csv').read_text().replace('vt1|vt2', 'vt2'))
            with self.assertRaisesRegex(ValueError, 'truncated'):
                ss.verify(folder)

    def test_cli_flags_membership_or_translation_drift_at_constant_size(self):
        earlier = (self.first, self.hits)
        moved = dict(self.hits)
        a = next(k for k, v in moved.items() if v == ['vt1'])
        b = next(k for k, v in moved.items() if v == ['vt2'])
        moved[a], moved[b] = moved[b], moved[a]
        changes = ss.compare((self.repeat, moved), earlier)
        self.assertEqual(changes['vt1'], dict(added=[b], removed=[a], translation=False))
        self.assertEqual(changes['vt2'], dict(added=[a], removed=[b], translation=False))
        edited = json.loads(json.dumps(self.repeat))
        edited['queries']['vt1']['translation'] += ' changed'
        for current, expected in (
            ((self.repeat, self.hits), 0),
            ((self.repeat, moved), 1),
            ((edited, self.hits), 1),
        ):
            with (
                patch.object(ss, 'verify', side_effect=[current, earlier]),
                patch.object(sys, 'argv', ['tool', 'new', '--verify', '--compare', 'old']),
                redirect_stdout(io.StringIO()) as output,
            ):
                self.assertEqual(ss.main(), expected)
                self.assertEqual('Review the changed searches' in output.getvalue(), bool(expected))

    def test_no_partial_or_ambiguous_retrieval(self):
        valid = dict(count='2', retstart='0', querytranslation='example')
        for changes in [
            dict(count=0),
            dict(count=ss.LIMIT + 1),
            dict(retstart=1),
            dict(querytranslation=''),
            dict(ERROR='down'),
            dict(warninglist={'phrasesignored': ['term']}),
            dict(errorlist={'phrasesnotfound': ['word']}),
        ]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ss.validate_query({**valid, **changes}, ['1', '2'])
        for ids in [['2', '2'], ['1'], ['0', '2'], ['1', '02'], ['1', '+4']]:
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                ss.validate_query(valid, ids)

    def test_changes_are_not_silently_combined(self):
        for change, reason in [
            ('translation', 'translation'),
            ('term', 'membership'),
            ('chronology', 'dates'),
            ('digest', 'membership'),
        ]:
            with self.subTest(field=change), TemporaryDirectory() as tmp:
                root = Path(tmp) / 'both'
                copytree(ss.ARCHIVE, root)
                path = root / 'repeat/run.json'
                log = json.loads(path.read_text())
                item = log['queries']['vt1']
                if change == 'chronology':
                    item['finished_utc'] = '2024-10-01T00:00:00Z'
                else:
                    item['sha256' if change == 'digest' else change] = 'edited'
                path.write_text(json.dumps(log))
                with self.assertRaisesRegex(ValueError, reason):
                    ss.paired(root)

    def test_empty_or_duplicated_route_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'copy'
            copytree(ss.ARCHIVE / 'first', root)
            path = root / 'pmids.csv'
            original = path.read_text()
            for substitute in ['vt2|vt1', 'vt1|vt1', 'vt4', '']:
                path.write_text(original.replace('vt1|vt2', substitute, 1))
                with self.assertRaises(ValueError):
                    ss.verify(root)
