"""The draw, external eligibility, prior exposure and paired estimates must be reproducible."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import benchmark as b
import citation_coverage as coverage
import citation_review as review
import expanded_review
import reference_review as rr
import reference_sources as rs


def article(uid, year='1980', registry='', doi='', family=''):
    return dict(pmid=uid, doi=doi, year=year, registries=registry, family_id=family)


def origin(key, source, block=''):
    return dict(source_id=source, report_id=key, study_block=block)


class IndependentDraw(unittest.TestCase):
    budget = dict.fromkeys(review.FRAMES, 1)

    def test_historical_frame_alone_does_not_select_later_reports(self):
        reports = {
            k: article(k, year) for k, year in [('1', '1989'), ('2', '1990'), ('3', '1990'), ('4', '2010')]
        }
        entries = [origin(k, 'H01') for k in reports] + [origin('2', 'I01'), origin('4', 'I01')]
        attrs, _ = review.draw(reports, entries, [], self.budget)
        self.assertEqual([r['selected'] for r in attrs.values()], ['yes', 'yes', 'no', 'yes'])
        self.assertEqual([r['rank_h'] for r in attrs.values()], ['1', '', '', ''])
        self.assertEqual(attrs['4']['rank_i'], '1')

    def test_prior_groups_and_trial_only_records_block_before_ranking(self):
        trial = '2012-000000-33'
        reports = {
            'a': article('2'),
            'b': article('3', registry=trial),
            'c': article('4'),
            'd': article('5'),
        }
        entries = [
            origin('a', 'I01', 'G001'),
            origin('b', 'H01'),
            origin('c', 'I01', 'G001'),
            origin('d', 'I02', 'G001'),
        ]
        prior = [dict(pmid=k, doi='', family_id='same', exposure='previous') for k in ('1', '2')]
        prior.append(
            dict(pmid='', doi='', family_id='trial', exposure='Prior linked registration ' + trial)
        )
        attrs, families = review.draw(reports, entries, prior, self.budget)
        self.assertEqual(families[0]['family_id'], families[1]['family_id'])
        self.assertEqual(attrs['a']['family_id'], attrs['c']['family_id'])
        self.assertEqual(attrs['b']['family_id'], families[2]['family_id'])
        self.assertTrue(all(attrs[k]['development'] == 'yes' and not attrs[k]['rank_i'] for k in 'abc'))
        self.assertEqual(attrs['d']['rank_i'], '1')
        self.assertEqual(attrs['d']['selected'], 'yes')
        with self.assertRaises(ValueError):
            review.draw(reports, entries, [dict(prior[-1], exposure='undocumented')], self.budget)

    def test_ranks_depend_on_identifiers_not_input_order_or_duplicates(self):
        reports = {k: article(k) for k in ['9', '2', '7']}
        entries = [origin(k, 'B02') for k in reports]
        result, _ = review.draw(reports, entries, [], self.budget)
        again, _ = review.draw(
            dict(reversed(list(reports.items()))), entries[::-1] + entries, [], self.budget
        )
        self.assertEqual(result, again)
        best = min(reports, key=lambda k: rs.digest(['POLIS-reference-3', 'B', k]))
        self.assertEqual([k for k, r in result.items() if r['selected'] == 'yes'], [best])

    def test_previous_source_under_a_new_address_is_still_exposed(self):
        previous_urls = {
            r['url']
            for folder in [rr.BASE, expanded_review.PANEL]
            for r in b.rows(folder / 'sources.csv', rr.SOURCES)
        }
        previous = [
            dict(
                dict(url=url, pmid='', doi='', pmcid='', response_sha256=''), **dict(review.url_tokens(url))
            )
            for url in previous_urls
        ]
        urls = [dict(source_id=k, url='https://example.org/' + k) for k in ('I01', 'V01')]
        identifiers = {
            k: dict(
                source_id=k,
                pmid='2',
                doi='10.5555/example',
                pmcid='PMC7',
                source_key='2',
                response_sha256='a' * 64,
            )
            for k in ('I01', 'V01')
        }
        groups = review.source_groups(urls, identifiers, previous)
        self.assertEqual(len(set(groups.values())), 1)
        previous[0].update(pmcid='PMC7', response_sha256='8' * 64)
        with self.assertRaises(ValueError):
            review.source_groups(urls, identifiers, previous)

    def test_source_parent_identifiers_in_receipts_and_methods(self):
        blank = dict(pmid='', doi='')
        prefix = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?'
        evidence = dict(url=prefix + 'db=pubmed&id=12')
        self.assertEqual(review.recorded_source(evidence, blank)['pmid'], '12')
        for query in ('db=pmc&id=12', 'db=pubmed&id=12,31', 'db=pubmed&id=12&id=31'):
            self.assertEqual(review.recorded_source(dict(url=prefix + query), blank), blank)
        with self.assertRaises(ValueError):
            review.recorded_source(evidence, article('21'))
        pdf = dict(
            url='https://example.org/p.pdf',
            method='Europe PMC citedOrder for PMID 12 and reference positions.',
        )
        self.assertEqual(review.recorded_source(pdf, blank)['pmid'], '12')
        pdf['method'] = 'Table mapped to Europe PMC 12 and Crossref DOI 10.4444/A(1)-1 reference positions.'
        self.assertEqual(review.recorded_source(pdf, blank), dict(pmid='12', doi='10.4444/a(1)-1'))
        with self.assertRaises(ValueError):
            review.recorded_source(pdf, article('12', doi='10.4444/wrong'))

    def test_explicit_source_id_and_overlapping_issues(self):
        with self.assertRaises(ValueError):
            review.source_tokens(
                dict(pmid='', doi='', pmcid='', response_sha256=''),
                'https://pubmed.ncbi.nlm.nih.gov/12/?x=1',
            )
        urls = [
            'https://pubmed.ncbi.nlm.nih.gov/?term=%22Example%22%5Bjournal%5D+AND+12%5Bvolume%5D',
            'https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=JOURNAL:%22Example%22+AND+VOLUME:12',
        ]
        self.assertEqual([review.periodicals(url) for url in urls], [{('example', '12')}] * 2)

    def test_transitive_study_link_preserves_full_seed_family(self):
        reports = {
            'a': article('8', registry='NCT00000002', family='same'),
            'b': article('7', registry='NCT00000003', family='same'),
            'c': article('9', family='external'),
            'd': article('10', family='separate'),
        }
        panel = dict(articles=reports, occurrences=[])
        notes = {
            'study P0001': {'P0001', 'NCT00000001'},
            '2': {'P0001', 'NCT00000002'},
            '9': {'NCT00000003'},
        }
        groups = coverage.family_support(panel, {}, notes, {'NCT00000001'})
        self.assertEqual([r['seed_family'] for r in groups.values()], ['yes', 'yes', 'yes', 'no'])

    def test_seed_overlap_uses_unselected_rows_and_registration_only_blocks(self):
        reports = {
            'a': article('1', family='same'),
            'b': article('2', family='same'),
            'c': article('3', family='other'),
            'd': article('4', family='unrelated'),
        }
        panel = dict(articles=reports, occurrences=[origin('c', 'V01', 'NCT12345678')])
        result = coverage.family_support(panel, {('pmid', '1'): '1'}, {}, {'NCT12345678'})
        self.assertEqual(result['a']['seed'], 'yes')
        self.assertEqual(result['b']['seed'], 'no')
        self.assertEqual(result['b']['seed_family'], 'yes')
        self.assertEqual(result['c']['support'], ['NCT12345678'])
        self.assertEqual(result['d']['seed_family'], 'no')

    def test_conflicting_aliases_cannot_claim_two_links(self):
        lookup = {('pmid', '12'): 'PMID:12', ('doi', '10.1234/x'): 'PMID:13'}
        with self.assertRaises(ValueError):
            coverage.match(article('12', doi='10.1234/x'), lookup)
        with self.assertRaises(ValueError):
            coverage.match(article('45', doi='10.1234/x'), lookup)

    def test_source_omission_preserves_records_identified_elsewhere(self):
        sources = [dict(source_id=n, url='https://example.org/' + n) for n in ('H01', 'V01', 'B01')]
        panel = dict(
            sources=sources,
            identities={s['source_id']: article('1') for s in sources},
            source_groups={'H01': 'a', 'V01': 'a', 'B01': 'b'},
        )
        rows = [
            dict(
                sources=names,
                era=b.ERAS[0],
                indexed='yes',
                original_discovery='no',
                discovery='no',
                original_combined='no',
                combined='yes',
            )
            for names in ('H01|V01', 'H01|B01')
        ]
        items, effects = coverage.source_results(panel, rows, {('pmid', '1'): '1'})
        self.assertEqual(len(effects), 8)
        self.assertEqual(items[0]['exclusive'], 1)
        self.assertEqual(items[0]['omitted_with'], ['H01', 'V01'])
        result = next(r for r in effects if 'H01' in r['source_ids'] and r['era'] == 'All')
        self.assertEqual(result['expanded_combined'], 1)
        self.assertEqual(items[0]['seed'], '1')
        rows[1]['era'] = b.ERAS[1]
        items, effects = coverage.source_results(panel, rows, {})
        self.assertEqual(items[0]['eligible'], 1)
        self.assertEqual(items[2]['exclusive'], 1)

    def test_only_assigned_groups_enter_the_paired_denominators(self):
        base = dict(
            era=b.ERAS[0],
            pathway='Assigned vaccination',
            family='a',
            indexed='yes',
            original_discovery='no',
            original_all_pubmed='no',
            discovery='no',
            all_pubmed='no',
            original_combined='no',
            combined='yes',
            two_seed_combined='no',
            seed_family='no',
            in_frame='no',
        )
        added = dict(
            deepcopy(base), indexed='unknown', two_seed_combined='yes', seed_family='yes', in_frame='yes'
        )
        totals = {(r['panel'], r['group'], r['measure']): r for r in coverage.paired_metrics([base, added])}
        self.assertEqual(totals['fresh', 'All', 'combined']['denominator'], 2)
        self.assertEqual(totals['fresh', 'All', 'families']['denominator'], 1)
        self.assertEqual(totals['fresh', 'All', 'discovery']['denominator'], 1)
        self.assertEqual(totals['two seeds', 'All', 'combined']['expanded'], 1)
        self.assertEqual(totals['outside seed families', 'All', 'combined']['denominator'], 1)
        self.assertEqual(totals['not screened', 'All', 'combined']['denominator'], 1)
        self.assertEqual(totals['fresh', b.ERAS[1], 'combined']['result'], 'Untested')
