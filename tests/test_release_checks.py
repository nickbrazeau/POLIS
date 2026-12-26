"""Offline checks for provenance, quoted text, fault isolation and API boundaries."""

from copy import deepcopy
from datetime import date
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import audit_citations
import audit_reports
import audit_resources
import audit_links
import audit_versions
import audit_updates
import availability_sources
import check_bibliography
import evidence
import verify_manifest
import fault_audit
from fault_cases import DEVELOPMENT_SEED, sampled_cases
import figure
import recheck_searches as replay
import render
import screening
from catalog import DATA, catalog, indexed, plain_cell, read_table, validate_edition
from integrity import reference_links

D = catalog()
SEARCH_HISTORY = DATA / 'review/history' / D['snapshot']['search_version']
SEARCH = dict(D, snapshot=json.loads((SEARCH_HISTORY / 'snapshot.json').read_text()))
EDITION = date.fromisoformat(D['snapshot']['reviewed_utc'])


class DatedEvidence(unittest.TestCase):
    def test_same_number_different_population_or_publication(self):
        audit_reports.validate_reports(D)
        for field, replacement in [
            ('locator_source', 'NCT03883113'),
            ('people', 146),
            ('population', 'Analyzed'),
        ]:
            changed = {**D, 'counts': deepcopy(D['counts'])}
            indexed(changed['counts'], 'claim_id')['C026'][field] = replacement
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'C026'):
                audit_reports.validate_reports(changed)

    def test_report_partition_is_separate_and_complete(self):
        abstracts = {
            '38729196': '12 volunteers were enrolled and randomly assigned. 10 volunteers entered the challenge period.',
            '36702771': 'Of 5 participants given influenza',
        }
        first = '7 participants (one per cohort) were challenged'
        second = (
            'In total, 7 participants were randomly assigned (Part 1, n = 2; Part 2, n = 5), '
            'inoculated, and completed the study.'
        )
        self.assertEqual(audit_reports.counts(abstracts, first, second)[1], [2, 5])
        for before, after in [('Part 2', 'Part 1'), ('n = 5', 'n = 6'), ('inoculated', 'observed')]:
            with self.subTest(text=before), self.assertRaises(ValueError):
                audit_reports.counts(abstracts, first, second.replace(before, after))

    def test_untraceable_scope_and_group_changes(self):
        for field in ('wording', 'liu_table_1', 'parts'):
            changed = {**D, 'report_checks': deepcopy(D['report_checks'])}
            data = changed['report_checks'][field]
            if field == 'parts':
                data[1] += 1
            elif field == 'wording':
                data['P0038']['locator'] = ''
            else:
                data['DEE2']['visits'] += 1
            with self.subTest(group=field), self.assertRaises(ValueError):
                audit_reports.validate_reports(changed)

    def test_external_counts_preserve_units_and_geo_properties(self):
        audit_resources.validate_totals(D)
        for field, value in [
            ('project', 'PRJNA123'),
            ('platform', ''),
            ('records', 1),
            ('unit', 'people'),
            ('source', 'https://example.org/'),
            ('checked_on', '2099-01-01'),
        ]:
            fresh = deepcopy(D['resource_totals'])
            indexed(fresh, 'accession')['GSE73072'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                audit_resources.validate_totals({**D, 'resource_totals': fresh})
        self.assertFalse(list(audit_resources.differences(fresh, D['resource_totals'])))
        fresh[0]['records'] += 1
        self.assertEqual(len(list(audit_resources.differences(fresh, D['resource_totals']))), 1)

    def test_different_accessions_multiple_counts_and_repeated_experiments(self):
        row = {'repository': 'ArrayExpress', 'accession': 'A1'}
        item = {'name': 'Sample count', 'value': '11'}

        def fetch(url, params):
            return {'accno': 'A1', 'section': attrs}

        attrs = [item]
        self.assertEqual(audit_resources.archive(row, fetch)['records'], 11)
        for attrs in [[], [item, item]]:
            with self.assertRaises(ValueError):
                audit_resources.archive(row, fetch)
        with self.assertRaises(ValueError):
            audit_resources.archive(row, lambda *_: {'accno': 'A2', 'section': [item]})
        exp = {'experiment_accession': 'ERX1'}
        row = {'repository': 'BioProject', 'accession': 'PRJ1'}
        self.assertEqual(audit_resources.archive(row, lambda *_: [exp])['records'], 1)
        with self.assertRaises(ValueError):
            audit_resources.archive(row, lambda *_: [exp, exp])

    def test_partial_identifier_conversion_and_missing_link(self):
        ref = {'source_id': 'A', 'url': 'https://pmc.ncbi.nlm.nih.gov/articles/PMC123/'}
        ids = audit_resources.article_aliases(
            [ref], lambda *_: {'records': [{'pmcid': 'PMC123', 'pmid': 12}]}
        )
        self.assertEqual(ids['A'], ('PMC123', '12', ''))
        with self.assertRaises(ValueError):
            audit_resources.article_aliases([ref], lambda *_: {'records': []})

        def check(d):
            reference_links(
                d,
                indexed(d['studies'], 'polis_id'),
                indexed(d['sources'], 'source_id'),
                indexed(d['bibliography'], 'pmid'),
                EDITION,
            )

        check(D)
        changed = {**D, 'report_aliases': deepcopy(D['report_aliases'])}
        changed['report_aliases'][0]['pmcid'] = 'PMC00001'
        with self.assertRaisesRegex(ValueError, 'unmatched full-text'):
            check(changed)
        changed = {**D, 'releases': deepcopy(D['releases'])}
        changed['releases'][0]['source_ids'] = []
        with self.assertRaisesRegex(ValueError, 'supporting evidence'):
            check(changed)

    def test_crossref_omissions_are_retried_and_not_treated_as_negative(self):
        missing_body = BytesIO(b'missing')
        def reply(url, params):
            if url == audit_updates.WORKS:
                item = {
                    'DOI': '10.1/A',
                    'updated-by': [{'type': 'erratum', 'DOI': '10.1/c', 'source': 'publisher'}],
                }
                return {'message': {'total-results': 1, 'items': [item]}}
            raise HTTPError(url, 404, 'No record', {}, missing_body)

        sample = {'10.1/a', '10.1/b'}
        result = audit_updates.retrieve(sample, reply)
        self.assertTrue(missing_body.closed)
        self.assertEqual(result['10.1/b']['route'], 'lookup returned 404')
        self.assertEqual(result['10.1/a']['links'][0]['direction'], 'updated-by')
        self.assertEqual(result['10.1/a']['links'][0]['doi'], '10.1/c')

        def alternative(url, params):
            if url == audit_updates.WORKS:
                return {'message': {'total-results': 0, 'items': []}}
            return {'message': {'DOI': '10.1/z', 'updated-by': [{'type': 'erratum', 'DOI': '10.1/y'}]}}

        unresolved = audit_updates.retrieve({'10.1/a'}, alternative)['10.1/a']
        self.assertEqual(
            unresolved, {'candidate': '10.1/z', 'route': 'lookup returned different DOI', 'links': []}
        )

        def wrong(url, params):
            return {'message': {'total-results': 1, 'items': [{'DOI': '10.1/other'}]}}

        with self.assertRaisesRegex(ValueError, 'Unrequested'):
            audit_updates.retrieve(sample, wrong)
        with self.assertRaisesRegex(ValueError, 'truncated'):
            audit_updates.retrieve(sample, lambda *_: {'message': {'total-results': 1, 'items': []}})
        with self.assertRaisesRegex(ValueError, 'Incomplete'):
            audit_updates.relations({'update-to': [{'DOI': '10.1/x'}]})
        saved = SEARCH_HISTORY / 'updates.json'
        if saved.is_file():
            frozen = json.loads(saved.read_text())
            audit_updates.validate_saved(SEARCH, frozen)
            incomplete = deepcopy(frozen)
            incomplete['records'].popitem()
            self.assertEqual(len(list(audit_updates.differences(frozen, incomplete))), 1)
            with self.assertRaisesRegex(ValueError, 'frame'):
                audit_updates.validate_saved(SEARCH, incomplete)

    def test_upstream_revision_drift_is_distinct_from_an_outage(self):
        pins = audit_versions.revisions(D)
        endpoint = {url: pin for pin, url in pins.values()}

        def check(url, _):
            if url == pins['HCT-DATA'][1]:
                raise OSError('unavailable')
            if url == pins['HROVER'][1]:
                return {'sha': '0' * 40}
            return {'sha': endpoint[url]}

        report = audit_versions.check(D, check)
        self.assertEqual(
            {k: v['status'] for k, v in report['sources'].items()},
            {'HR': 'unchanged', 'HCT-DATA': 'incomplete', 'HROVER': 'review revision'},
        )
        saved = SEARCH_HISTORY / 'versions.json'
        if saved.exists():
            frozen = json.loads(saved.read_text())
            audit_versions.check_saved(SEARCH, frozen)
            frozen['sources']['HR']['latest'] = '1' * 40
            with self.assertRaisesRegex(ValueError, 'revision status'):
                audit_versions.check_saved(SEARCH, frozen)
        changed = {**D, 'sources': deepcopy(D['sources'])}
        indexed(changed['sources'], 'source_id')['HRPUB']['url'] = 'https://example.org/citations'
        with self.assertRaisesRegex(ValueError, 'Inconsistent HR'):
            audit_versions.revisions(changed)

    def test_edition_and_exact_headers(self):
        schema = json.loads((DATA / 'schema.json').read_text(encoding='utf-8'))
        snap = D['snapshot']
        validate_edition(snap, schema)
        for field, replacement in [
            ('scope', 'different scope'),
            ('protocol_version', '4.0'),
            ('version', snap['reviewed_utc'] + '.0'),
            ('hr_vilage_revision', 'main'),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_edition({**snap, field: replacement}, schema)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'table.csv'
            path.write_text('id,unit\n1,samples\n', encoding='utf-8')
            self.assertEqual(read_table(path, columns=['id', 'unit'])[0]['id'], '1')
            for columns in (['unit', 'id'], ['id'], ['id', 'unit', 'value']):
                with self.assertRaisesRegex(ValueError, 'schema'):
                    read_table(path, columns=columns)


class TextAndIsolation(unittest.TestCase):
    def test_plain_labels_and_signed_time_grids(self):
        for field, value in [
            ('name', 'A & B'),
            ('observed_hours', '-24|0|24'),
            ('observed_days', '-1, 0, 1.5'),
        ]:
            plain_cell(value, field, 'fixture')
        for field, value in [
            ('name', '<i>formatted</i>'),
            ('note', '[link](https://example.org/)'),
            ('label', 'one\ttwo'),
            ('observed_hours', '-1+2'),
            ('summary', '=1+1'),
        ]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                plain_cell(value, field, 'fixture')
        sample = {**D, 'studies': deepcopy(D['studies'])}
        indexed(sample['studies'], 'polis_id')['P0001']['name'] = 'Lab A & B'
        self.assertIn('Lab A &amp; B', figure.render_figure(sample))
        self.assertIn('Lab A &amp; B', render.matrix_text(sample))

    def test_vote_locator_is_plain_text(self):
        key = ('PubMed', '123')
        row = dict.fromkeys(screening.FIELDS, '')
        row.update(
            database=key[0],
            identifier=key[1],
            stage='screen',
            role='reviewer',
            reviewer='XA',
            decision='advance',
            source_url='https://example.org/item',
            locator='Title',
            decided_on=EDITION.isoformat(),
        )
        screening.validate_vote(row, {key}, EDITION)
        for label in ('=1+1', '+2', '-1', '@label'):
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, 'locator'):
                screening.validate_vote({**row, 'locator': label}, {key}, EDITION)

    def test_offline_manifest_handles_duplicates_absent_and_changed_files(self):
        from hashlib import sha256

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest = root / verify_manifest.NAME
            manifest.parent.mkdir()
            item = root / 'item.txt'
            item.write_bytes(b'test')
            line = f'{sha256(b"test").hexdigest()}  item.txt\n'
            manifest.write_text(line)
            self.assertEqual(verify_manifest.verify(root), 1)
            for content in (
                '',
                line * 2,
                line.replace('item.txt', '../item.txt'),
                line.replace('item.txt', 'unknown'),
            ):
                manifest.write_text(content)
                with self.assertRaises(ValueError):
                    verify_manifest.verify(root)
            manifest.write_text(line)
            item.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'mismatch'):
                verify_manifest.verify(root)

    def test_fixture_guard_and_reproducible_seed(self):
        # A fault can remove a sampling unit. Test the sampler on an unchanged synthetic frame.
        frame = {
            'studies': [
                dict(polis_id=f'PX{i}', year=2000 + i, subtype=['H3N2'], modalities=['M', 'N'])
                for i in range(24)
            ],
            'counts': [dict(claim_id=f'CX{i}', people=i + 2) for i in range(24)],
            'sources': [dict(source_id=f'PMID{100 + i}') for i in range(24)],
            'overlaps': [dict(overlap_id=f'OX{i}') for i in range(24)],
            'releases': [dict(accession=f'RX{i}', access='Managed', records=i + 1) for i in range(24)],
        }
        first = fault_audit.cases(frame, 'local-fixture-a')
        self.assertEqual(first, fault_audit.cases(frame, 'local-fixture-a'))
        key = lambda case: (case.file, case.category, case.selector)
        previous = {key(c) for c in sampled_cases(frame, DEVELOPMENT_SEED)}
        fixed = {key(c) for c in first if c.group == 'fixed'}
        sampled = {key(c) for c in first if c.group == 'fresh'}
        self.assertEqual(len(sampled), 64)
        self.assertFalse(sampled & (previous | fixed))
        self.assertNotEqual(first, fault_audit.cases(frame, 'local-fixture-b'))
        with tempfile.TemporaryDirectory() as tmp:
            for root in (ROOT, Path(tmp)):
                with self.assertRaisesRegex(ValueError, 'disposable'):
                    fault_audit.inject(root, first[0])


class ServiceBoundaries(unittest.TestCase):
    def test_link_checks_stop_at_redirects_skip_batch_services_and_keep_failures(self):
        cases = [
            {'source_id': 'A', 'url': 'https://www.ebi.ac.uk/study/example#one'},
            {'source_id': 'B', 'url': 'https://www.ebi.ac.uk/study/example#two'},
            {'source_id': 'C', 'url': 'https://pubmed.ncbi.nlm.nih.gov/123/'},
            {'source_id': 'D', 'url': 'https://doi.org/10.1/example'},
        ]
        calls = []

        def respond(request, timeout):
            self.assertEqual(request.get_method(), 'HEAD')
            self.assertNotIn('#', request.full_url)
            calls.append(request.full_url)
            if len(calls) == 1:
                raise HTTPError(request.full_url, 302, 'Redirect', {}, None)
            raise TimeoutError('No response')

        checks = list(audit_links.audit(cases, respond, delay=lambda _: None))
        self.assertEqual(len(calls), 2)
        self.assertEqual([item[-1] for item in checks], ['redirect', 'redirect', 'TimeoutError'])
        self.assertIsNone(audit_links.StopAtRedirect().redirect_request())
        with self.assertRaisesRegex(ValueError, 'destination'):
            list(audit_links.targets([{'source_id': 'A', 'url': 'https://example.org/unknown'}]))

    def test_all_bibliography_batches_are_requested_in_order(self):
        ids = [str(i) for i in range(76)]
        expected = iter([ids[:75], ids[75:]])

        def reply(url, params):
            batch = next(expected)
            self.assertEqual(params.get('id'), ','.join(batch))
            result = {
                key: dict(uid=key, articleids=[], source='Example', pubdate='2001', title='Title')
                for key in batch
            }
            return {'result': {**result, 'uids': batch}}

        with patch.object(audit_citations, 'request', side_effect=reply):
            self.assertEqual([r['pmid'] for r in audit_citations.live(ids)], ids)

    def test_http_errors_release_responses_before_retry_or_return(self):
        base = 'https://example.org/'
        pmids = check_bibliography.status.request_url(['1'])
        readers = [
            (replay, lambda: replay.request(base, {})),
            (check_bibliography, lambda: check_bibliography.request(pmids)),
            (availability_sources, lambda: availability_sources.fetch(base)),
            (evidence, lambda: evidence.fetch(base)),
        ]
        for module, read in readers:
            for code, expected in [(404, 1), (503, 3)]:
                bodies = []

                def respond(*args, **kwargs):
                    self.assertTrue(all(b.closed for b in bodies))
                    body = BytesIO(b'error response')
                    bodies.append(body)
                    raise HTTPError(base, code, 'Unavailable', {}, body)

                with (
                    self.subTest(module=module.__name__, code=code),
                    patch.object(module, 'urlopen', side_effect=respond),
                    patch.object(module.time, 'sleep'),
                ):
                    if module is availability_sources and code == 404:
                        self.assertEqual(read(), (404, b''))
                    else:
                        with self.assertRaises(HTTPError) as err:
                            read()
                        self.assertEqual(err.exception.code, code)
                    self.assertEqual(len(bodies), expected)
                    self.assertTrue(all(b.closed for b in bodies))

    @patch.object(replay.time, 'sleep')
    def test_failed_requests_cannot_be_an_empty_capture(self, _):
        def status(code):
            return HTTPError('https://example.org/', code, 'Unavailable', {}, None)

        with patch.object(replay, 'urlopen', side_effect=status(404)) as send:
            with self.assertRaises(HTTPError):
                replay.request('https://example.org/', {})
            self.assertEqual(send.call_count, 1)
        with patch.object(replay, 'urlopen', side_effect=status(503)) as send:
            with self.assertRaises(HTTPError):
                replay.request('https://example.org/', {})
            self.assertEqual(send.call_count, 3)
        with patch.object(replay, 'urlopen', side_effect=[status(429), BytesIO(b'{"count":0}')]):
            self.assertEqual(replay.request('https://example.org/', {}), {'count': 0})


if __name__ == '__main__':
    unittest.main()
