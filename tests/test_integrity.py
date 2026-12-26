"""Semantic checks must reject the problem explicitly, without relying on file hashes."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog, indexed, validate

BASE = catalog()


class Integrity(unittest.TestCase):
    def reject(self, table, key, value, message, **changes):
        d = deepcopy(BASE)
        indexed(d[table], key)[value].update(changes)
        with self.assertRaisesRegex(ValueError, message):
            validate(d)

    def test_clean_rejections_for_missing_resources(self):
        for accession in ('HR-VILAGE-3K3M', 'EGAD50000000956', 'GSE61754'):
            with self.subTest(accession=accession):
                d = deepcopy(BASE)
                d['releases'] = [r for r in d['releases'] if r['accession'] != accession]
                with self.assertRaisesRegex(ValueError, 'release|resource|accession|HR'):
                    validate(d)

    def test_typed_vocabularies(self):
        for field, value in [
            ('modalities', ['Mircroarray']),
            ('specimens', ['Nasalz']),
            ('scope_check', 'Verified'),
            ('programme', None),
            ('subtype', ['H1N1', 'Unresolved']),
            ('year_basis', 'Year'),
        ]:
            with self.subTest(field=field):
                self.reject('studies', 'polis_id', 'P0053', field, **{field: value})
        self.reject('releases', 'accession', 'GSE61754', 'modalities', modalities=['Unknown'])
        self.reject('requests', 'request_id', 'Q006', 'modalities', modalities=['Unknown'])

    def test_dates_are_typed(self):
        self.reject('studies', 'polis_id', 'P0015', 'start year', year=2019)
        self.reject('studies', 'polis_id', 'P0045', 'publication year', year=2011)
        self.reject('studies', 'polis_id', 'P0015', 'year', year=2400)
        self.reject('trials', 'trial_id', 'NCT01971255', 'start_date', start_date='2013-44-67')

    def test_registry_flow_and_shared_links(self):
        self.reject('trials', 'trial_id', 'NCT01971255', 'enrollment', enrollment=82)
        self.reject('trials', 'trial_id', 'NCT02950688', 'withdrawn', enrollment=1)
        d = deepcopy(BASE)
        d['overlaps'] = [r for r in d['overlaps'] if r['relationship'] != 'Shared registration']
        with self.assertRaisesRegex(ValueError, 'shared registration'):
            validate(d)

    def test_counts_and_limits(self):
        d = deepcopy(BASE)
        row = next(
            r for r in d['counts'] if r['study_ids'] == ['P0015'] and r['population'] == 'Challenged'
        )
        row['people'] = 999
        with self.assertRaisesRegex(ValueError, 'subset|parent|denominator'):
            validate(d)
        d = deepcopy(BASE)
        d['counts'][0]['population'] = 'Recruted'
        with self.assertRaisesRegex(ValueError, 'population|denominator'):
            validate(d)
        # A subgroup cannot constrain a broader analysis covering two populations.
        counts = {r['population']: r['people'] for r in BASE['counts'] if r['study_ids'] == ['P0088']}
        self.assertGreater(counts['Analyzed'], counts['Challenged'])
        validate(deepcopy(BASE))

    def test_access_and_evidence(self):
        self.reject('releases', 'accession', 'EGAD50000000956', 'access', access='Open')
        self.reject('releases', 'accession', 'phs003204.v1.p1', 'access', access='Open')
        self.reject('releases', 'accession', 'GSE52428', 'access', access='Managed')
        self.reject('releases', 'accession', 'E-MTAB-13038', 'count|assay', records=120)

    def test_identifier_and_public_url(self):
        self.reject('sources', 'source_id', 'NCT03207152', 'registry', url='https://example.org/')
        self.reject('sources', 'source_id', 'HR', 'Snapshot|URL', url='https://example.org/')
        self.reject('sources', 'source_id', 'M2SR', 'registration|registry', url='https://example.org/')
        self.reject('sources', 'source_id', 'PMID10517426', 'PubMed', url='https://example.org/')


if __name__ == '__main__':
    unittest.main()
