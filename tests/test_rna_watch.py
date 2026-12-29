"""Offline tests for the targeted source refresh. Only synthetic inputs are captured."""

from copy import deepcopy
import gzip
import io
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import rna_watch as w  # noqa: E402


def page(ids, *, cursor='*', next_cursor='more', count=2):
    return {
        'request': {'queryString': w.QUERIES['imp'], 'cursorMark': cursor, 'resultType': 'core'},
        'hitCount': count,
        'nextCursorMark': next_cursor,
        'resultList': {'result': [{'id': str(i), 'source': 'MED', 'title': str(i)} for i in ids]},
    }


def by_id(key):
    return next(src for src in w.sources() if src.key == key)


def manifest():
    return (
        b'!Series_geo_accession\tGSE102012\n!Sample_geo_accession\tGSM1\tGSM2\tGSM3\n'
        b'!Sample_title\tSubject_HCAF1_Day0\tSubject_HCAF1_Day1\tSubject_HCAF02_Day1\n'
        b'!Sample_characteristics_ch1\tsubject: HCAF1\tsubject: HCAF1\tsubject: HCAF02\n'
        b'!Sample_characteristics_ch1\tvaccine: A\tvaccine: A\tvaccine: B\n'
        b'!Sample_characteristics_ch1\tday post vacciantion: Day0\tday post vacciantion: Day1\tday post vacciantion: Day1\n'
        + w.MARKER
        + b'\n'
    )


class Literature(unittest.TestCase):
    def test_unique_paged_results_and_expected_query(self):
        src = by_id('papers-imp')
        pages = [page([1]), page([2], cursor='more')]
        self.assertEqual(list(w.papers(src, w.encode(pages))), ['MED:1', 'MED:2'])
        wrong = deepcopy(pages)
        wrong[0]['request']['queryString'] = 'other'
        for bad in (
            wrong,
            [],
            pages[:1],
            pages + [page([3])],
            [page([1]), page([1], cursor='more')],
            [page([1]), page([2], cursor='more', count=3)],
            [page([1], next_cursor='*')],
            [page([], count=1)],
            [page([1], count=False)],
            [page(['+formula'], count=1)],
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                w.papers(src, w.encode(bad))
        self.assertEqual(w.papers(src, w.encode([page([], count=0)])), {})

    def test_updated_notice_and_added_and_missing_papers(self):
        src = by_id('papers-imp')

        def wrap(data):
            return {src.key: w.summarize(src, w.encode([data]))}

        first = page([11, 12])
        old = wrap(first)
        later = page([11, 13])
        later['resultList']['result'][0]['commentCorrectionList'] = {
            'commentCorrection': [{'type': 'Erratum in', 'id': '4', 'source': 'MED'}]
        }
        changes = w.delta(old, wrap(later), {})
        self.assertEqual(
            [(r['record'], r['change']) for r in changes],
            [('MED:11', 'updated'), ('MED:12', 'no longer returned'), ('MED:13', 'added')],
        )
        self.assertEqual(
            w.delta(old, {}, {src.key: 'TimeoutError'}), [w.accession(src.key, 'unavailable', 'TimeoutError')]
        )
        later = page([12, 11])
        later['resultList']['result'][0]['citedByCount'] = 20
        self.assertEqual(w.delta(old, wrap(later), {}), [])
        with self.assertRaises(ValueError):
            w.delta(old, {}, {})

    def test_a_changed_source_is_not_a_new_search(self):
        item = by_id('GSE102012')
        a = w.summarize(item, manifest())
        b = w.summarize(item, manifest().replace(b'vaccine: B', b'vaccine: C'))
        changes = w.delta({item.key: a}, {item.key: b}, {})
        self.assertEqual(changes, [w.accession(item.key, 'changed', 'histories|visits')])
        b['url'] = 'https://different.invalid/'
        with self.assertRaises(ValueError):
            w.delta({item.key: a}, {item.key: b}, {})


class Metadata(unittest.TestCase):
    def test_read_header_only(self):
        reply = io.BytesIO(gzip.compress(manifest() + b'GENE\t123\n'))
        reply.geturl = lambda: 'https://example.org/'
        with patch.object(w.urllib.request, 'urlopen', return_value=reply):
            header = w.get('https://example.org/', geo=True)
        self.assertEqual(manifest(), header)
        with self.assertRaises(ValueError):
            w.get('http://example.org/')

    def test_vaccine_denominators_and_bad_inputs(self):
        b = manifest()
        result = w.geo_facts('GSE102012', b)
        self.assertEqual(result['histories'], {'A': 1, 'B': 1})
        self.assertEqual(result['reference'], {'A': 1})
        self.assertEqual(result['visits']['Day1'], {'A': 1, 'B': 1})
        for bad in (
            b[:-1],
            b.replace(b'GSM2', b'GSM1'),
            b.replace(b'HCAF02', b'HCAF01'),
            b.replace(b'vaccine: A', b'vaccine: B', 1),
            b.replace(b'HCAF1_Day1', b'HCAF1_Day0'),
            b.replace(b'\tvaccine: B', b''),
            b.replace(b'vaccine: B', b'field: B'),
            b'!Sample_geo_accession\tGSM0\n' + b,
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                w.geo_facts('GSE102012', bad)

    def test_invalid_project_and_inventory(self):
        source = by_id('imperial-project')
        xml = b'<ROOT><IDENTIFIERS><PRIMARY_ID>PRJEB62868</PRIMARY_ID><SECONDARY_ID>ERP148001</SECONDARY_ID><SUBMITTER_ID>E-MTAB-13038</SUBMITTER_ID></IDENTIFIERS></ROOT>'
        self.assertEqual(w.summarize(source, xml)['facts']['SECONDARY_ID'], 'ERP148001')
        for change in (xml.replace(b'ERP148001', b'ERP148002'), b'<!DOCTYPE ROOT>' + xml):
            with self.assertRaises(ValueError):
                w.summarize(source, change)
        with self.assertRaises(ValueError):
            w.summarize(by_id('PMC6200745'), b'<List><IsTruncated>true</IsTruncated></List>')

    def test_public_access_change_is_reviewable(self):
        item = by_id('dream-access')
        fields = {'canView': False, 'canDownload': False, 'canPublicRead': False, 'isEntityOpenData': False}
        before = w.summarize(item, w.encode(fields))
        after = w.summarize(item, w.encode(dict(fields, canPublicRead=True)))
        self.assertEqual(w.delta({item.key: before}, {item.key: after}, {})[0]['record'], 'canPublicRead')


class Receipts(unittest.TestCase):
    def test_capture_against_review_and_offline_replay(self):
        src = by_id('GSE102012')
        before = {src.key: w.summarize(src, manifest())}
        with TemporaryDirectory() as raw, patch.object(w, 'sources', return_value=[src]):
            out = Path(raw) / 'capture'
            r = w.capture(out, before, downloader=lambda *_: manifest())
            self.assertEqual(r['outcome'], 'unchanged')
            with patch.object(w, 'get', side_effect=AssertionError):
                self.assertEqual(w.replay(out, before), r)
            with self.assertRaises(ValueError):
                w.capture(out, before, downloader=lambda *_: manifest())
            for name in (src.key, 'summary.json', 'changes.csv'):
                path = out / name
                old = path.read_bytes()
                path.write_bytes(old + b' ')
                with self.assertRaises(ValueError):
                    w.replay(out, before)
                path.write_bytes(old)
            (out / 'extra').write_text('unlisted')
            with self.assertRaises(ValueError):
                w.replay(out, before)
            (out / 'extra').unlink()
            if os.name == 'posix':
                (out / src.key).chmod(0o644)
                with self.assertRaises(ValueError):
                    w.replay(out, before)
                (out / src.key).chmod(0o600)
            meta = json.loads((out / 'manifest.json').read_bytes())
            meta['as_of'] = 'invalid'
            (out / 'manifest.json').write_bytes(w.human(meta))
            with self.assertRaises(ValueError):
                w.replay(out, before)

    def test_no_raw_error_messages_or_stale_cache_on_failure(self):
        def fail(*args):
            raise TimeoutError('private example')

        src = by_id('papers-imp')
        previous = {src.key: w.summarize(src, w.encode([page([1, 2])]))}
        with (
            TemporaryDirectory() as raw,
            patch.object(w, 'sources', return_value=[src]),
            patch.object(w.time, 'sleep'),
        ):
            root = Path(raw) / 'run'
            result = w.capture(root, previous, downloader=fail)
            self.assertEqual((result['outcome'], result['changes']), ('review required', 1))
            self.assertFalse((root / src.key).exists())
            self.assertTrue(all(b'private example' not in p.read_bytes() for p in root.iterdir()))
            self.assertIn('unavailable,TimeoutError', (root / 'changes.csv').read_text())
            self.assertEqual(w.replay(root, previous), result)
