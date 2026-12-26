"""Tests of alternate citation matching, later evidence and historical membership."""

import csv
import json
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from collections import Counter, defaultdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import availability as a
import availability_sources as s


class Lookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = json.loads((ROOT / 'catalog/polis.json').read_bytes())
        with (ROOT / 'catalog/screening.csv').open(encoding='utf-8', newline='') as f:
            cls.queue = list(csv.DictReader(f))
        cls.discovery, cls.matches, cls.cases, cls.trials = a.load_review(cls.d)
        cls.work = a.worklist(cls.d, cls.queue, cls.discovery, cls.matches, cls.cases, cls.trials)
        cls.calls = s.requests()

    def test_reproduce_every_lookup_and_its_effect(self):
        self.assertEqual(Counter(x['code'] for x in self.calls.values()), {'200': 193, '404': 4})
        self.assertEqual(
            Counter(x['index_source'] for x in self.discovery),
            {'MED': 248, 'PPR': 3, 'DataCite': 1, 'Crossref': 3},
        )
        self.assertEqual(
            Counter(x['source'] for x in self.matches), {'Title search': 240, 'Europe PMC DOI': 7}
        )
        self.assertEqual(sum(s.scores(x) == 6 for x in self.matches), 7)
        self.assertEqual(sum(s.scores(x) == 5 for x in self.matches), 3)
        self.assertEqual(sum(bool(x['public_version']) for x in self.discovery), 3)
        self.assertEqual(
            Counter(x['batch'] for x in self.discovery), {'initial': 5, 'additional': 4, '': 246}
        )
        self.assertEqual(len(self.cases), 18)
        self.assertEqual(Counter(x['batch'] for x in self.cases), {'initial': 14, 'additional': 4})
        self.assertEqual(sum(2 + bool(x['differences']) for x in self.cases), 39)
        self.assertEqual(
            [x['identifier'] for x in self.cases if x['current_lead'] == 'yes'], ['NCT05523089', '19870491']
        )
        self.assertEqual(
            Counter(x['original_status'] for x in self.work), {'unclear': 223, 'unavailable': 238}
        )
        self.assertEqual(len({a.record_key(x) for x in self.work}), 461)
        self.assertEqual(sum(bool(x['matched_doi']) for x in self.work), 7)
        self.assertEqual(
            Counter(x['trial_results'] for x in self.work if x['trial_results']),
            {'no results posted': 95, 'numeric result': 9, 'no measurement values': 1},
        )
        cases, pages = a.products(self.d, self.queue)
        self.assertEqual(self.d['later_readings'], cases)
        for path, text in pages.items():
            self.assertEqual((ROOT / path).read_text(encoding='utf-8'), text)

    def test_alias_component_and_unresolved_title(self):
        by_id = {r['identifier']: r for r in self.work}
        self.assertEqual(by_id['10.1371/journal.pone.0342676.s011']['parent_pmids'], ['41666202'])
        self.assertEqual(by_id['4870515']['alias'], '10.1001/jama.1968.03140130007002')
        self.assertEqual(by_id['5818213']['alias'], '10.1001/jama.1969.03150160032007')
        self.assertTrue(by_id['5921312']['other_candidate_dois'])
        self.assertEqual(by_id['5921312']['case_id'], '')
        self.assertEqual(by_id['13449324']['result'], 'UUU')
        self.assertEqual(by_id['40654992']['notices'], ['41998201'])
        self.assertEqual(by_id['NCT05523089']['study_ids'], ['P0041'])
        self.assertEqual(by_id['19870491']['study_ids'], [])

    def test_each_identity_field_and_conflicting_doi(self):
        x = {
            'title': 'Follow–up, study',
            'journalInfo': {'volume': '7', 'journal': {'issn': '1234-5555'}},
            'authorList': {'author': [{'lastName': 'Smith'}]},
            'pageInfo': '93-96',
            'pubYear': '1971',
        }
        y = {
            'DOI': '10.1000/EXAMPLE',
            'title': ['Follow up study.'],
            'ISSN': ['1234-5555'],
            'volume': 7,
            'page': '93',
            'author': [{'family': 'SMITH'}],
            'published': {'date-parts': [[1971, 3, 4]]},
            'abstract': 'yes',
        }
        hit = s.candidates('3000', 'Title search', x, [y])[0]
        self.assertEqual(s.scores(hit), 6)
        self.assertTrue(
            all(s.matching_fields(dict(x, pageInfo='93–96'), dict(y, ISSN=['12345555'])).values())
        )
        for key in ('title', 'ISSN', 'volume', 'page', 'author', 'published'):
            candidate = s.candidates('3000', 'Title search', x, [{k: v for k, v in y.items() if k != key}])[0]
            self.assertEqual(s.scores(candidate), 5)
            self.assertIsNone(s.unique_match([candidate], {}))
        self.assertEqual(s.scores(s.candidates('3000', 'Title search', {}, [{'DOI': '10.1000/empty'}])[0]), 0)
        self.assertEqual(s.unique_match([hit], {}), hit)
        self.assertIsNone(s.unique_match([hit, hit], {}))
        self.assertIn('36219704', s.known_dois()['10.1093/cid/ciac820'])
        for field in ('index_doi', 'previous_doi', 'doi_alias'):
            known = defaultdict(set)
            s.extend_dois(known, [{'database': 'PubMed', 'identifier': '3001', field: hit['doi']}], [hit])
            self.assertIsNone(s.unique_match([hit], known))
        known = defaultdict(set)
        s.extend_dois(known, [], [hit, dict(hit, pmid='4000')])
        self.assertIsNone(s.unique_match([hit], known))

    def test_rank_and_direct_lookup_tampering(self):
        for change in (
            dict(title='no'),
            dict(doi='10.bad'),
            dict(doi='10.1093/cid/ciac820'),
            dict(doi='10.1001/jama.1968.03140130007002'),
            dict(doi='10.4049/jimmunol.80.2.114'),
            dict(rank='2'),
            dict(abstract='no'),
        ):

            def altered(x):
                return dict(x, **change) if x['pmid'] == '20272338' and x['rank'] == '1' else x

            with self.subTest(fields=change), self.assertRaises(ValueError):
                s.lookup(self.d, self.calls, published=(self.discovery, list(map(altered, self.matches))))
        for hits in (self.matches[:-1], [m for m in self.matches if m['pmid'] != '20272338']):
            with self.assertRaises(ValueError):
                s.lookup(self.d, self.calls, published=(self.discovery, hits))
        with self.assertRaisesRegex(ValueError, 'query'):
            revised = dict(
                self.calls, **{'epmc.json': dict(self.calls['epmc.json'], request_sha256='0' * 64)}
            )
            s.lookup(self.d, revised, published=(self.discovery, self.matches))

    def test_storage_and_repeat_probes(self):
        url = s.CLOUD + 'synthetic.pdf'
        data = b'example'
        expected = {'code': '200', 'sha256': s.sha256(data).hexdigest()}
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            r = s.recapture(folder, 'synthetic.pdf', url, expected, lambda u: (200, data))
            self.assertEqual(r['sha256'], expected['sha256'])
            with self.assertRaises(FileExistsError):
                s.recapture(folder, 'synthetic.pdf', url, expected, lambda u: (200, b'changed'))
            self.assertEqual((folder / 'synthetic.pdf').read_bytes(), data)
            with self.assertRaisesRegex(ValueError, 'changed public PDF'):
                s.recapture(folder, 'other.pdf', url, expected, lambda u: (200, b'changed'))
            with self.assertRaisesRegex(ValueError, 'changed access'):
                s.recapture(folder, 'gone.pdf', url, expected, lambda u: (404, b''))
            changed = s.Captures({'synthetic.pdf': dict(r, bytes='100')}, folder)
            with self.assertRaisesRegex(ValueError, 'does not match'):
                changed.check('synthetic.pdf', url)
            self.assertEqual(len((folder / 'retrievals.jsonl').read_text().splitlines()), 4)

    def test_suspension_and_withdrawal(self):
        for change in (dict(active='no'), dict(publication_check='suspended', notice_pmids=[])):
            altered = [
                dict(r, **change) if r['identifier'] == '19870491' else r for r in self.d['assessments']
            ]
            d = dict(self.d, assessments=altered)
            records, trials = a.all_batches(d, self.discovery, self.calls)
            work = a.worklist(d, self.queue, self.discovery, self.matches, records, trials)
            lead = next(r for r in work if r['identifier'] == '19870491')
            self.assertEqual((lead['later_support'], lead['current_lead']), ('yes', 'no'))
            self.assertTrue(lead['next_check'].startswith('Check '))
            self.assertEqual(sum(r['current_lead'] == 'yes' for r in records), 1)
            self.assertEqual([r['result'] for r in records], [r['result'] for r in self.cases])


class ReadingChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = a.BASE / a.PRIMARY
        cls.d = json.loads((ROOT / 'catalog/polis.json').read_bytes())
        cls.files = a.indexed(a.rows(cls.base / 'files.csv', a.FILES), 'case_id')
        cls.lock = json.loads((cls.base / 'freeze.json').read_bytes())
        cls.times = a.verify_plan(a.PRIMARY, cls.lock, cls.base)
        cls.votes = a.rows(cls.base / 'readings.csv', a.VOTES)
        cls.lines = a.rows(cls.base / 'lines.csv', a.LOCATIONS)
        cls.earlier = {
            a.record_key(r): r for r in a.rows(a.review_results.FOLDER / 'files.csv', a.review_results.FILE)
        }
        cls.trials = a.indexed(
            a.registry.reconcile(cls.d, a.rows(a.registry.BASE / 'index.csv', a.registry.INDEX)), 'identifier'
        )
        cls.locations = a.verify_locations(cls.lines, cls.files, cls.trials, cls.earlier)

    def test_require_actual_passage_and_prohibit_overrides(self):
        vote = next(r for r in self.votes if r['case_id'] == 'Y0009')
        any_header = next(k for k, r in self.locations['Y0009'].items() if r['section'] == 'Registration')
        judged = next(r for r in self.votes if r['reviewer'] == 'AI-Y3')
        field = next(q for q in a.QUESTIONS if not judged[q])
        for target, change in [
            (vote, dict(repeat_lines=any_header)),
            (vote, dict(exposure_lines='0')),
            (vote, dict(reviewer='AI-Y6')),
            (vote, dict(position='0')),
            (vote, dict(submitted_utc=self.times[2].isoformat())),
            (vote, dict(sha256='0' * 64)),
            (judged, {field: 'U', field + '_lines': '1'}),
        ]:
            altered = [dict(r, **change) if r is target else r for r in self.votes]
            with self.subTest(change=change), self.assertRaises(ValueError):
                a.reconcile(a.PRIMARY, self.files, self.locations, altered, self.lock, self.times)
        for votes in (self.votes[:-1], self.votes + [self.votes[0]], self.votes[1:]):
            with self.assertRaises(ValueError):
                a.reconcile(a.PRIMARY, self.files, self.locations, votes, self.lock, self.times)

    def test_no_material_is_an_unknown(self):
        path = a.BASE / a.SECOND
        files = a.indexed(a.rows(path / 'files.csv', a.FILES), 'case_id')
        locations = a.verify_locations(
            a.rows(path / 'lines.csv', a.LOCATIONS), files, self.trials, self.earlier
        )
        lock = json.loads((path / 'freeze.json').read_bytes())
        votes = a.rows(path / 'readings.csv', a.VOTES)
        invalid = [dict(r, contribution='D') if r['case_id'] == 'Y0015' else r for r in votes]
        with self.assertRaisesRegex(ValueError, 'missing passage'):
            a.reconcile(a.SECOND, files, locations, invalid, lock, a.verify_plan(a.SECOND, lock, path))

    def test_unmeasured_outcomes_and_fake_pages(self):
        for section in ('Outcome definition', 'Page', 'Abstract', 'Title'):
            target = next(r for r in self.lines if r['section'] == section)
            changed = [dict(r, pointer='9999') if r is target else r for r in self.lines]
            with self.subTest(section=section), self.assertRaisesRegex(ValueError, 'origin'):
                a.verify_locations(changed, self.files, self.trials, self.earlier)
        with self.assertRaisesRegex(ValueError, 'line'):
            a.verify_locations(self.lines + [self.lines[0]], self.files, self.trials, self.earlier)

    def test_published_file_and_manifest_modifications(self):
        for fn in (
            'discovery.csv',
            'matches.csv',
            'responses.csv',
            'additional/lines.csv',
            'initial/freeze.json',
        ):
            with self.subTest(file=fn), TemporaryDirectory() as temp:
                sub = Path(temp) / 'test'
                shutil.copytree(a.BASE, sub)
                with (sub / fn).open('a', encoding='utf-8') as f:
                    f.write(' ')
                with self.assertRaises(ValueError):
                    a.load_review(self.d, sub)
        discovery = a.rows(a.BASE / 'discovery.csv', s.DISCOVERY)
        for change in [
            dict(prior_sha256=''),
            dict(source_url='https://example.com'),
            dict(new_sha256='0' * 64),
        ]:
            changed = {k: dict(v, **change) if k == 'Y0011' else v for k, v in self.files.items()}
            with self.assertRaises(ValueError):
                a.verify_files(changed, a.PRIMARY, self.earlier, discovery, s.requests(), self.trials)

    def test_cli_checks_archive_without_network(self):
        with (
            patch.object(sys, 'argv', ['availability.py', '--check']),
            patch('availability_sources.urlopen', side_effect=AssertionError),
            patch('builtins.print') as out,
        ):
            a.main()
            self.assertIn('39 readings', out.call_args.args[0])


if __name__ == '__main__':
    unittest.main()
