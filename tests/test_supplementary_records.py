"""Regression tests for the full bibliography, including aliases, notices and mixed reading orders."""

from collections import Counter
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import bibliographic_passages as passages
from catalog import catalog, indexed
import check_bibliography as replay
import publication_status as status
import screening
import supplementary_records as s


class AdditionalBibliography(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.queue = screening.reconcile(cls.d)[0]
        cls.data = s.verify(cls.d, cls.queue)
        cls.rows = list(cls.data['items'].values())

    def test_reconcile_all_routes(self):
        self.assertEqual(len(self.rows), 11122 + 708 - 421)
        self.assertEqual(Counter(r['category'] for r in self.rows), dict(main=917, panel=343, pair=10149))
        self.assertEqual(sum(bool(r['queries']) and r['category'] == 'main' for r in self.rows), 818)
        self.assertEqual(sum(bool(r['reference']) and r['category'] == 'main' for r in self.rows), 162)
        self.assertEqual(
            sum(r['panel_selected'] == 'yes' and r['category'] == 'main' for r in self.rows), 149
        )
        self.assertEqual(sum(bool(r['reference']) and r['category'] == 'pair' for r in self.rows), 203)
        self.assertEqual(s.evidence_table(self.rows)[0], ['All', 11409, 344, 573, 8561, 1040, 889, 2])
        self.assertEqual(sum(1 for r in self.rows if r['stage'] == 'screen'), 344)
        self.assertEqual(sum(1 for r in self.rows if r['database'] == 'PubMed Central'), 1)
        self.assertEqual(self.data['items']['10.1093/ofid/ofz360.2425']['identifier'], 'PMC6810285')
        self.assertFalse(any(r['report_id'] for r in self.rows if r['category'] != 'pair'))
        self.assertFalse(any(r['panel_selected'] == 'yes' for r in self.rows if r['category'] == 'pair'))

    def test_no_duplicate_doi_without_reciprocal_updates(self):
        versions = self.data['versions']
        self.assertEqual(len(versions), 2)
        keys = next(iter(versions.values()))
        items = {k: self.data['items'][k] for k in keys}
        links = [x for x in self.data['integrity']['links'] if x['pmid'] == keys[0]]
        with self.assertRaisesRegex(ValueError, 'shared DOI'):
            s.versions(items, links)
        with self.assertRaisesRegex(ValueError, 'collision'):
            s.versions({**items, 'other': items[keys[0]]}, links)

    def test_version_labels_follow_corrected_links_not_numeric_order(self):
        items = {pmid: dict(pmid=pmid, doi='same') for pmid in ('2', '16')}
        links = [
            dict(pmid='16', relationship='UpdateIn', other_pmid='2'),
            dict(pmid='2', relationship='UpdateOf', other_pmid='16'),
        ]
        self.assertEqual(s.versions(items, links), {'same': ('16', '2')})
        both = links + [dict(x, pmid=x['other_pmid'], other_pmid=x['pmid']) for x in links]
        with self.assertRaisesRegex(ValueError, 'ambiguous version order'):
            s.versions(items, both)

    def test_identical_dates_not_required_for_coverage(self):
        future = [r for r in self.rows if int(r['year']) > 2026]
        self.assertEqual(len(future), 16)
        self.assertTrue(all(r['indexed_on'] <= '2026-12-26' for r in future))
        self.assertEqual(sum(r['year_basis'] == 'book year' for r in self.rows), 12)

    def test_assignment_digest_and_missing_material(self):
        files = self.data['files']
        self.assertEqual(
            Counter(x['material'] for x in files.values()), dict(abstract=8275, title=1005, type=867, none=2)
        )
        self.assertEqual(len(self.data['batches']), 23)
        self.assertEqual(len(self.data['batches']['V23']), 425)
        self.assertEqual(len(set(self.data['assignment']['orders'].values())), 46)
        keys = self.data['batches']['V01']
        self.assertNotEqual(s.order('V01A', keys), s.order('V01B', keys))
        self.assertEqual(len(self.data['lines']), 48690)
        wrong = {**files, 'U00001': {**files['U00001'], 'batch': 'V23'}}
        with self.assertRaisesRegex(ValueError, 'Incorrect assignment'):
            s.validate_files(self.data['items'], wrong, self.data['lines'], self.data['assignment'])

    def test_publication_alerts(self):
        info = self.data['integrity']
        self.assertEqual(len(info['receipts']), 13602)
        self.assertEqual(len({v['url'] for v in info['receipts'].values()}), 248)
        self.assertEqual(
            Counter(info['status'].values()),
            {'suspended': 14, 'notice': 33, 'check version': 224, 'check correction': 231},
        )
        self.assertEqual(sum('Retracted Publication' in tags for tags in info['labels'].values()), 13)
        self.assertTrue(
            all(info['status'].get(r['pmid']) is None for r in self.data['reference']['eligible'])
        )
        rows = status.flags(self.d, self.queue, info, self.data['reference'], self.data['hits'])
        self.assertEqual(
            [r['pmid'] for r in rows if r['status'] == 'suspended' and r['main_status'] == 'include'],
            ['21151563'],
        )
        self.assertEqual(sum(r['main_stage'] == 'screen' and r['status'] == 'suspended' for r in rows), 3)
        self.assertFalse(any(r['status'] == 'suspended' and r['confirmation'] == 'supported' for r in rows))

    def test_corrections_stay_visible(self):
        rows = indexed(self.d['population_checks'], 'claim_id')
        self.assertEqual([k for k, v in rows.items() if v['notice_effect'] == 'unresolved'], ['C026', 'C027'])
        self.assertEqual(rows['C045']['notice_pmid'], '41055343')
        self.assertEqual(rows['C045']['notice_effect'], 'administrative')
        self.assertEqual(rows['C014']['notice_effect'], 'analysis')
        self.assertFalse(rows['C028']['notice_action'])
        self.assertEqual(len(self.d['publication_effects']), 20)
        flags = status.strongest(self.d['publication_effects'])
        self.assertEqual(len(flags), 19)
        self.assertEqual(sum(x['effect'] == 'unresolved' for x in flags.values()), 6)
        self.assertEqual(flags['15149789']['effect'], 'unresolved')
        self.assertEqual(flags['23591775']['effect'], 'analysis')
        self.assertIn('replacement table', flags['23591775']['action'])
        self.assertIn('visit', flags['23591775']['action'])
        self.assertEqual(len(self.data['integrity']['unlinked']), 110)
        self.assertEqual(len({r['pmid'] for r in self.data['integrity']['unlinked']}), 100)
        self.assertEqual(len(self.data['integrity']['mentions']), 1229)
        self.assertEqual(len(self.data['integrity']['status']), 502)
        self.assertEqual(flags['21151563']['effect'], 'suspend')
        first = next(x for x in self.d['reading_list'] if x['pmid'] == '40966076')
        self.assertIn('provisional', first['population_context'])
        row = next(x for x in self.d['assessments'] if x['identifier'] == '21151563')
        self.assertNotEqual(row['confirmed_fields'], 'yes')
        self.assertIn('22685513', row['notice_pmids'])

    def test_does_not_equate_update_and_withdrawal(self):
        self.assertEqual(status.status({'UpdateIn', 'ErratumIn'}), 'check correction')
        self.assertEqual(status.status({'UpdateIn', 'ErratumFor'}), 'notice')
        self.assertEqual(status.status({'RetractionIn', 'ErratumIn'}), 'suspended')
        self.assertEqual(status.status({'ExpressionOfConcernIn', 'UpdateIn'}), 'suspended')
        self.assertEqual(status.status({'RetractionOf'}), 'notice')


class SourceEvidence(unittest.TestCase):
    raw = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>57</PMID><Article>
        <ArticleTitle>Study follow-up</ArticleTitle><PublicationTypeList><PublicationType>Published Erratum</PublicationType></PublicationTypeList></Article>
        <CommentsCorrectionsList><CommentsCorrections RefType="ErratumFor"><PMID>13</PMID></CommentsCorrections></CommentsCorrectionsList>
        </MedlineCitation><PubmedData><ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1234/other</ArticleId></ArticleIdList></Reference></ReferenceList></PubmedData>
        </PubmedArticle></PubmedArticleSet>"""

    def test_legacy_retraction_labels(self):
        for label, action in [
            ('Retraction of Publication', 'notice'),
            ('Retraction Notice', 'notice'),
            ('Retracted and Republished Article', 'suspended'),
        ]:
            raw = self.raw.replace(b'Published Erratum', label.encode())
            tags = status.parse(raw, status.request_url(['57']))['57'][3]
            self.assertEqual(status.status({v['classification'] for v in tags}), action)

    def test_replay_and_unchanged_requests(self):
        url = status.request_url(['57'])
        row = dict(url=url, response_sha256=sha256(self.raw).hexdigest(), items='1', captured_utc=s.ASSIGNED)
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            _, result = replay.obtain(dest, row, True, lambda x: self.raw)
            self.assertEqual(result, replay.obtain(dest, row)[1])
            paper, dates, links, classification = result['57']
            self.assertEqual(links[0]['other_pmid'], '13')
            self.assertEqual(classification[0]['classification'], 'Published Erratum')
            self.assertEqual(paper['doi'], [])
            self.assertEqual(dates['basis'], 'unreported')
            with self.assertRaises(FileExistsError):
                replay.obtain(dest, row, True, lambda x: self.raw)
            with self.assertRaisesRegex(ValueError, 'cached response'):
                replay.obtain(dest, {**row, 'response_sha256': 'f' * 64})

    def test_index_only_notices_are_preserved_by_position(self):
        url = status.request_url(['57'])
        for label in (
            'RetractionIn',
            'PartialRetractionIn',
            'ExpressionOfConcernIn',
            'ErratumIn',
            'UpdateOf',
        ):
            citations = ''.join(
                f'<CommentsCorrections RefType="{label}"><RefSource>Journal {n}</RefSource></CommentsCorrections>'
                for n in (1, 2)
            )
            body = self.raw.replace(
                b'<CommentsCorrectionsList>', b'<CommentsCorrectionsList>' + citations.encode()
            )
            _, _, related, _ = status.parse(body, url)['57']
            self.assertEqual(len(related), 3)
            self.assertEqual([r['position'] for r in related[:2]], ['1', '2'])
            self.assertEqual([r['relationship'] for r in related[:2]], [label, label])
            self.assertNotEqual(related[0]['source_sha256'], related[1]['source_sha256'])
            self.assertEqual(related[-1]['other_pmid'], '13')
            self.assertEqual(status.notice_pairs({'57'}, [], {'57': {label}}, related[:2]), {})
        for invalid in ('-1', 'a3', '0', '03', '57'):
            with self.assertRaisesRegex(ValueError, 'linked notice'):
                status.parse(self.raw.replace(b'13', invalid.encode()), url)

    def test_registry_mentions_include_european_identifiers(self):
        url = status.request_url(['57'])
        extra = self.raw.replace(b'Study follow-up', b'NCT12345678 2018-004015-49 2025-100025-00-23')
        paper = status.parse(extra, url)['57'][0]
        self.assertEqual(paper['registry'], ['NCT12345678'])
        self.assertEqual(
            paper['registration_mentions'], ['2018-004015-49', '2025-100025-00-23', 'NCT12345678']
        )

    def test_no_redirection_or_skipping(self):
        for numbers in [[], ['0'], ['7', '7'], ['-12'], ['7/8']]:
            with self.assertRaises(ValueError):
                status.identifiers(status.request_url(numbers))
        with self.assertRaises(ValueError):
            status.identifiers(status.request_url(['57']).replace('https://', 'http://'))
        with self.assertRaisesRegex(ValueError, 'Partial publication'):
            status.parse(self.raw, status.request_url(['57', '58']))
        with self.assertRaisesRegex(ValueError, 'Unrequested'):
            status.parse(self.raw, status.request_url(['59']))

    def test_numbered_passages_never_assign_outcomes(self):
        kind, txt, positions = passages.material(
            dict(
                title='Trial follow-up',
                types=['Clinical Trial'],
                abstract=' '.join(f'Participants returned for visit {n}.' for n in range(12)),
            )
        )
        self.assertEqual(kind, 'abstract')
        self.assertEqual(len(positions), 9)
        self.assertEqual(len(txt.splitlines()), 9)
        self.assertEqual(positions[:2], ['Title', 'Publication type'])
        self.assertEqual(passages.material(dict(title='', types=[], abstract=''))[0], 'none')
        self.assertEqual(passages.material(dict(title='', types=['Journal Article'], abstract=''))[0], 'type')
        self.assertEqual(passages.material(dict(title='Contact at me@example.org', abstract=''))[0], 'none')
