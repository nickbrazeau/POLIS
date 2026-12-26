"""The independent bibliography must not acquire aliases from a cited reference."""

from pathlib import Path
import sys
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import reference_sources as rs


def report(n, year='1995', registries=''):
    return dict(pmid=str(n), doi='', year=year, registries=registries)


def occurrence(n, source='A01', block=''):
    return dict(report_id=str(n), source_id=source, study_block=block)


class ReferenceIdentity(unittest.TestCase):
    def test_nested_citations_do_not_supply_article_identifiers(self):
        entry = ET.fromstring("""<PubmedArticle>
        <MedlineCitation><PMID>123</PMID>
          <Article><ArticleTitle>Example</ArticleTitle>
            <Journal><JournalIssue><PubDate><MedlineDate>1994 Sep-Oct</MedlineDate></PubDate></JournalIssue></Journal>
            <DataBankList><DataBank><AccessionNumberList><AccessionNumber>NCT00000001</AccessionNumber></AccessionNumberList></DataBank></DataBankList>
          </Article>
        </MedlineCitation>
        <PubmedData>
          <History><PubMedPubDate PubStatus="pubmed"><Year>1995</Year><Month>3</Month><Day>1</Day></PubMedPubDate></History>
          <ArticleIdList><ArticleId IdType="doi">10.1234/PARENT</ArticleId></ArticleIdList>
          <ReferenceList><Reference><ArticleIdList><ArticleId IdType="doi">10.1234/cited</ArticleId>
          <ArticleId IdType="pmc">PMC123</ArticleId></ArticleIdList></Reference></ReferenceList>
        </PubmedData></PubmedArticle>""")
        data = rs.pubmed_record(entry)
        self.assertEqual(data['pmid'], '123')
        self.assertEqual(data['doi'], ['10.1234/parent'])
        self.assertEqual(data['pmc'], [])
        self.assertEqual(data['year'], '1994')
        self.assertEqual(data['indexed'], '1995-03-01')
        self.assertEqual(data['registry'], ['NCT00000001'])

    def test_sampling_applies_separate_caps_and_never_refills(self):
        reports = {str(n): report(n) for n in range(1, 106)}
        records = [occurrence(n) for n in range(1, 106)]
        ranks, draw = rs.sampling_keys(reports, records)
        self.assertEqual(len(draw), 100)
        self.assertEqual(rs.sampling_keys(reports, records + records[::-1]), (ranks, draw))
        missing = sorted(set(reports) - draw)[0]
        ranks2, draw2 = rs.sampling_keys(reports, [*records, occurrence(missing, 'B01')])
        self.assertEqual(draw2, draw | {missing})
        self.assertEqual(ranks2[missing], dict(ranks[missing], B=1))
        reports[missing]['year'] = '1989'
        _, draw3 = rs.sampling_keys(reports, records)
        self.assertEqual(len(draw3), 101)
        self.assertIn(missing, draw3)

    def test_transitive_exposure_and_source_local_blocks(self):
        reports = {'1': report(1, registries='NCT00000001'), '2': report(2), '3': report(3)}
        occurrences = [occurrence(1, block='H01'), occurrence(2, block='H01'), occurrence(3, 'B01', 'H01')]
        groups, development = rs.families(reports, occurrences, [], ['NCT00000001'])
        self.assertEqual(groups['1'], groups['2'])
        self.assertNotEqual(groups['2'], groups['3'])
        self.assertEqual([r['family_id'] for r in development], [groups['1']])
        prior = dict(report(8, registries='NCT00000001'), exposure='Known reference')
        groups, development = rs.families(reports, occurrences, [prior], [])
        self.assertEqual([r['family_id'] for r in development], [groups['2']])

    def test_alias_collision_prevents_sampling(self):
        reports = {'1': dict(report(1), doi='10.1234/cited'), '2': dict(report(2), doi='10.1234/cited')}
        with self.assertRaisesRegex(ValueError, 'Repeated'):
            rs.sampling_keys(reports, [occurrence(1), occurrence(2)])

    def test_correct_hash_and_identifier_preference(self):
        from hashlib import sha256

        self.assertEqual(
            rs.digest(['POLIS-reference-1', 'A', '101']),
            sha256(b'["POLIS-reference-1","A","101"]').hexdigest(),
        )
        reports = {'1': dict(report(101), doi='10.1234/x'), '2': report(102)}
        occurrences = [occurrence(1), occurrence(2)]
        ranks, _ = rs.sampling_keys(reports, occurrences)
        reports['1']['doi'] = ''
        self.assertEqual(ranks, rs.sampling_keys(reports, occurrences)[0])
