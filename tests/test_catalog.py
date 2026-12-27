"""Offline regression tests for the discovery snapshot, interpretation and outputs."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
import io
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import audit_hr_vilage
import audit_geo
import build
import recheck_searches as replay
from catalog import catalog, indexed, read_table, validate
from figure import matrix
from render import compact, render_html

DATA = catalog()
STUDIES = indexed(DATA['studies'], 'polis_id')
RESOURCES = indexed(DATA['releases'], 'accession')
METRICS = DATA['metrics']


class Evidence(unittest.TestCase):
    def test_documented_views_reconcile(self):
        self.assertEqual(
            METRICS['dispositions'],
            {
                'Documented': 50,
                'Candidate': 21,
                'Combined': 5,
                'Watch': 7,
                'Pipeline': 9,
                'Excluded': 3,
                'Anchor': 4,
            },
        )
        self.assertEqual(sum(METRICS['dispositions'].values()), len(STUDIES))
        self.assertTrue(all('pathway' in r and 'layer' not in r for r in DATA['studies']))
        self.assertEqual(METRICS['documented_by_subtype'], {'H1N1': 24, 'H3N2': 22, 'Influenza A': 1, 'Seasonal vaccine': 2, 'LAIV': 1})
        for key in ('pathway', 'programme', 'subtype', 'scope'):
            self.assertEqual(sum(METRICS[f'documented_by_{key}'].values()), 50)
        self.assertIsNone(METRICS['unique_people'])
        self.assertEqual(STUDIES['P0073']['scope_check'], 'Await results')
        self.assertEqual(STUDIES['P0010']['disposition'], 'Excluded')

    def test_release_roles(self):
        self.assertEqual(len(RESOURCES), 56)
        self.assertEqual(
            METRICS['dataset_access'], {'Open': 18, 'Managed': 2, 'Check terms': 1, 'Registration': 1}
        )
        self.assertEqual(len(set(METRICS['open_datasets'])), 18)
        self.assertEqual(RESOURCES['EGAD50000000956']['access'], 'Managed')
        self.assertEqual(RESOURCES['E-MTAB-13038']['study_ids'], ['P0012'])
        self.assertEqual(RESOURCES['10.21417/KAW2025STM']['access'], 'Check terms')
        self.assertEqual(RESOURCES['10.5061/dryad.rr4xgxdgt']['unit'], 'workbooks')
        self.assertEqual(
            RESOURCES['PRJNA1281646']['records'],
            sum(RESOURCES[k]['records'] for k in ('PRJNA1273890', 'PRJNA1276501', 'PRJNA1276569')),
        )
        for excluded in (
            'GSE17156',
            'GSE52428',
            'GSE30550',
            'PRJNA1276569',
            'E-MTAB-13041',
            'HR-VILAGE-3K3M',
        ):
            self.assertNotIn(excluded, METRICS['open_datasets'])

    def test_overlapping_denominators(self):
        self.assertEqual(
            {r['population']: r['people'] for r in DATA['counts'] if r['study_ids'] == ['P0013']},
            {
                'Randomized': 145,
                'Entered challenge': 118,
                'Profiled': 114,
                'Matched multi-omics': 13,
                'Methylation analysis': 18,
                'Chromatin subset': 5,
            },
        )
        self.assertEqual(RESOURCES['GSE299820']['records'], 755)
        self.assertEqual(RESOURCES['GSE306525']['records'], 92)
        self.assertEqual(RESOURCES['phs003204.v1.p1']['access'], 'Managed')
        self.assertEqual(RESOURCES['PRJNA934666']['role'], 'Index')
        self.assertEqual([x['people'] for x in DATA['counts'] if x['population'] == 'Repeated'], [7])
        self.assertEqual(
            set(
                x['people']
                for x in DATA['counts']
                if x['population'] == 'Challenged' and x['study_ids'] == ['P0012']
            ),
            {27, 30},
        )
        self.assertEqual(len(DATA['overlaps']), 19)

    def test_mixed_populations_and_secondary_reports(self):
        counts = lambda code: {
            r['population']: r['people'] for r in DATA['counts'] if code in r['study_ids']
        }
        self.assertEqual(counts('P0088'), {'Enrolled': 193, 'Challenged': 38, 'Analyzed': 189})
        self.assertEqual(counts('P0096'), {'Analyzed': 164})
        self.assertEqual(counts('P0007'), {'Recruited': 39, 'Analyzed': 31, 'Genetic analysis': 38})
        self.assertNotIn('GSE205796', RESOURCES)
        self.assertEqual(len(DATA['related_reports']), 18)
        self.assertEqual(METRICS['population_claims'], 107)
        self.assertEqual(RESOURCES['10.3886/ICPSR36365.v1']['study_ids'], ['P0088'])

    def test_hr_vilage(self):
        self.assertEqual(
            [METRICS[k] for k in ('hr_rows', 'hr_series', 'hr_subject_entries', 'hr_observations')],
            [6, 3, 124, 1896],
        )
        self.assertEqual(
            sum(x['observations'] for x in DATA['hr_vilage'] if x['accession'] == 'GSE73072'), 1700
        )
        self.assertTrue(
            all(
                x['platform'] == 'microarray' and x['specimen'] == 'whole blood'
                for x in DATA['hr_vilage']
            )
        )
        self.assertEqual(
            {x['accession'] for x in DATA['hr_mixed']}, {'GSE68310', 'GSE117580', 'GSE194378'}
        )
        self.assertTrue(any(t % 1 for x in DATA['hr_vilage'] for t in x['observed_days']))

    def test_hr_vilage_filter_handles_other_pathogens(self):
        rows = [
            dict(
                study_ID=x['hr_id'],
                study_type='inoculation',
                pathogen=STUDIES[x['polis_id']]['subtype'][0],
                platform=x['platform'],
                tissue=x['specimen'],
                num_subjects=x['subjects'],
                num_observations=x['observations'],
                observed_timepoints=', '.join(map(str, x['observed_days'])),
            )
            for x in DATA['hr_vilage']
        ]
        rows.extend(
            dict(study_ID=r['accession'], study_type='mixed exposure', pathogen='influenza')
            for r in DATA['hr_mixed']
        )
        rows.append(dict(study_ID='other', study_type='inoculation', pathogen='HRV'))
        rows.append(dict(study_ID='vaccine', study_type='vaccine', pathogen='H3N2'))
        self.assertEqual(audit_hr_vilage.check(DATA, rows), {'H1N1': 3, 'H3N2': 3, 'HRV': 1})
        rows[0]['num_observations'] += 1
        with self.assertRaisesRegex(ValueError, 'count mismatch'):
            audit_hr_vilage.check(DATA, rows)

    def test_public_study_links(self):
        protocols = indexed(DATA['dee_protocols'], 'polis_id')
        self.assertEqual(protocols['P0001']['duke_irb'], 'Pro00006750')
        self.assertEqual([x['report_people'] for x in protocols.values()], [17, 24, 19, 21])
        self.assertIsNone(STUDIES['P0010']['year'])
        self.assertIn('DUKE', STUDIES['P0007']['source_ids'])
        self.assertIn('NCT04204993', STUDIES['P0008']['source_ids'])

    def test_literature_and_registry_screen(self):
        self.assertEqual(METRICS['queries'], 46)
        self.assertEqual(
            METRICS['database_hits'],
            {
                'PubMed': 2918,
                'GEO DataSets': 346,
                'ClinicalTrials.gov': 250,
                'DataCite': 155,
                'BioProject': 19,
                'ArrayExpress': 19,
                'PRIDE': 2,
            },
        )
        self.assertEqual(len(DATA['hits']), 3709)
        self.assertEqual(METRICS['trial_decisions'], {'Catalogued': 61, 'Screened out': 29, 'Unresolved': 160})
        self.assertEqual(len(DATA['bibliography']), 234)
        self.assertTrue(all(len(k['short_title'].split()) <= 21 for k in DATA['bibliography']))
        refs = DATA['historical']
        self.assertEqual(len(refs), 140)
        self.assertEqual(sum(bool(r['study_ids']) for r in refs), 31)
        self.assertEqual(
            {r['carrat_reference'] for r in refs if r['carrat_reference']},
            set(range(15, 49)) | set(range(74, 112)),
        )
        self.assertEqual(len({x for r in refs for x in r['hct_rows']}), 114)
        self.assertEqual(sum(bool(r['hct_rows']) for r in refs), 56)
        self.assertEqual(sum(bool(r['carrat_reference'] and r['hct_rows']) for r in refs), 25)

    def test_every_repository_hit_has_one_decision(self):
        self.assertEqual(
            METRICS['repository_decisions'],
            {'Alias': 46, 'Catalogued': 39, 'Screened out': 245, 'Unresolved': 211},
        )
        self.assertEqual(len(DATA['repository_screen']), 541)
        self.assertEqual(indexed(DATA['queries'], 'query_id')['dc1']['hits'], 68)
        for r in DATA['repository_screen']:
            if r['decision'] in ('Alias', 'Catalogued'):
                self.assertIn(r['accession'], RESOURCES)
            else:
                self.assertIsNone(r['accession'])
        d = deepcopy(DATA)
        popped = d['repository_screen'].pop()
        with self.assertRaisesRegex(ValueError, 'Every repository hit'):
            validate(d)
        d['repository_screen'] += [popped, popped]
        with self.assertRaisesRegex(ValueError, 'Duplicate or untraceable'):
            validate(d)

    def test_geo_coverage(self):
        fields = indexed(DATA['geo_fields'], 'accession')
        self.assertEqual(len(fields), 15)
        self.assertEqual(fields['GSE306525']['characteristic_names'], ['batch', 'tissue', 'treatment'])
        self.assertEqual(fields['GSE90732']['distinct_pairs'], 105)
        self.assertEqual(fields['GSE90732']['extra_pair_rows'], 3)
        self.assertIsNone(fields['GSE299820']['person_field'])
        self.assertIsNone(fields['GSE299820']['time_field'])
        self.assertEqual(fields['GSE253685']['missing_study_group'], 4)
        self.assertEqual(fields['GSE175551']['person_labels'], 7)

    def test_geo_audit_does_not_export_individual_labels(self):
        fake = b"""^SAMPLE = synth1
!Sample_title = ignore-me
!Sample_characteristics_ch1 = Subject ID: dummy-a
!Sample_characteristics_ch1 = Time Point: beta
!Sample_characteristics_ch1 = Tissue: test
^SAMPLE = synth2
!Sample_characteristics_ch1 = subject id: dummy-a
!Sample_characteristics_ch1 = time point: beta
^SAMPLE = synth3
!Sample_characteristics_ch1 = subject id: dummy-b
"""
        result = audit_geo.summarize('synthetic', audit_geo.series_rows(fake.splitlines()))
        self.assertEqual(result['samples'], 3)
        self.assertEqual(result['missing_time'], 1)
        self.assertEqual(result['person_labels'], 2)
        self.assertEqual(result['distinct_pairs'], 1)
        self.assertEqual(result['extra_pair_rows'], 1)
        self.assertNotIn('dummy', str(result))
        self.assertNotIn('ignore-me', str(result))
        with self.assertRaisesRegex(ValueError, 'no sample metadata'):
            audit_geo.summarize('synthetic', [])


class Replay(unittest.TestCase):
    def test_incomplete_duplicate_and_empty_returns(self):
        self.assertEqual(replay.complete([], 0, 'test'), set())
        for ids, n in [(['a', 'a'], 2), (['a'], 2), (['a', None], 2), (['a', 'a'], 1)]:
            with self.assertRaisesRegex(ValueError, 'unique identifiers'):
                replay.complete(ids, n, 'test')

    def test_paging_and_accession_conversion(self):
        with patch.object(
            replay,
            'request',
            side_effect=[
                {'meta': {'total': 2}, 'data': [{'id': 'a'}],
                 'links': {'next': replay.DATACITE + '?page%5Bcursor%5D=two'}},
                {'meta': {'total': 2}, 'data': [{'id': 'b'}]},
            ],
        ) as mock:
            self.assertEqual(replay.archive('DataCite', 'query'), {'a', 'b'})
            self.assertEqual(mock.call_args_list[0].args[1]['page[cursor]'], '1')
            self.assertEqual(mock.call_args.args[1]['page[cursor]'], 'two')
        with patch.object(
            replay,
            'request',
            side_effect=[
                {'esearchresult': {'count': '1', 'idlist': ['42']}},
                {'result': {'42': {'accession': 'GSE42'}}},
            ],
        ):
            self.assertEqual(replay.ncbi('gds', 'query'), {'GSE42'})
        def registry_page(identifier):
            return {'studies': [{'protocolSection': {'identificationModule': {'nctId': identifier}}}],
                    'nextPageToken': 'repeat', 'totalCount': 3}

        with patch.object(replay, 'request', side_effect=[registry_page('A'), registry_page('B')]):
            with self.assertRaisesRegex(ValueError, 'Repeated page token'):
                replay.clinic('{}')

    def test_read_only_comparison_distinguishes_change_from_failure(self):
        fixture = {
            'queries': [{'query_id': 'q1'}],
            'hits': [{'query_ids': ['q1'], 'identifier': 'saved'}],
        }
        original = deepcopy(fixture)
        for live, code in [({'saved'}, 0), ({'replacement'}, 1), (OSError('offline'), 2)]:
            out = io.StringIO()
            with patch.object(replay, 'search', side_effect=[live]), redirect_stdout(
                out
            ), redirect_stderr(out):
                self.assertEqual(replay.compare(fixture), code)
            self.assertEqual(fixture, original)
            self.assertIn('No files written', out.getvalue())
            if code == 1:
                self.assertIn('"removed": ["saved"]', out.getvalue())
            if code == 2:
                self.assertIn('offline', out.getvalue())


class Output(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = build.products(DATA)

    def test_checked_in_products_are_current(self):
        # Require every catalog product to be generated and keep the expected core explicit.
        public = {f.relative_to(ROOT).as_posix() for f in (ROOT / 'catalog').iterdir()
                  if f.is_file() and not f.name.startswith('.')}
        self.assertEqual(public | {'README.md'}, self.files.keys())
        self.assertTrue({'catalog/shortlist.md', 'catalog/shortlist.csv', 'catalog/historical-coverage.csv',
                         'catalog/historical-coverage.md', 'catalog/index.html', 'catalog/polis.json',
                         'catalog/selection-flow.svg', 'catalog/screening.csv'} <= self.files.keys())
        self.assertFalse(build.write(self.files, check=True))
        self.assertEqual(build.products(catalog()), self.files)

    def test_status_follows_actual_search_and_decisions(self):
        modified = deepcopy(DATA)
        modified['search_run']['finished_utc'] = '2026-11-05T04:00:00Z'
        modified['review_status'].update(included=3, pending=21)
        from render import review_steps

        headline, steps = review_steps(modified)
        self.assertIn('2026-11-05 UTC', headline)
        self.assertIn('3 included', headline)
        self.assertIn('21 unresolved', headline)
        self.assertEqual(len(steps), 7)
        readme = build.front_page(modified, self.files['README.md'])
        page = render_html(modified, self.files['catalog/figure-1.svg'])
        for value in (readme, page):
            self.assertIn(headline, value)
            for label, status in steps:
                self.assertIn(label, value)
                self.assertIn(status, value)
        for invalid in ('missing', '<!-- end review status --><!-- review status -->', readme * 2):
            with self.assertRaises(ValueError):
                build.front_page(modified, invalid)

    def test_review_progress_matches_source_units(self):
        overview = self.files['catalog/README.md']
        progress = self.files['catalog/review-progress.md']
        self.assertIn(f"{METRICS['catalog_records']} records", overview)
        self.assertIn(f"{METRICS['release_records']} public resource records", overview)
        self.assertIn(f"{len(METRICS['open_datasets'])} have public files or listings", overview)
        self.assertIn(f"{DATA['review_status']['records']:,}", progress)
        for name, n in METRICS['database_hits'].items():
            queries = [r for r in DATA['queries'] if r['database'] == name]
            self.assertIn(
                f"| {name} | {len(queries)} | {sum(q['hits'] for q in queries):,} | {n:,} |", progress
            )

    def test_identical_metadata_in_browser_and_json(self):
        page = self.files['catalog/index.html']
        literal = re.search(
            r'<script type="application/json" id="catalog-data">(.*?)</script>', page, re.S
        )[1]
        self.assertEqual(json.loads(literal), json.loads(self.files['catalog/polis.json']))
        embedded = json.loads(literal)
        exports = {
            'additional_publications': 'additional-inclusions',
            'additional_comparison': 'additional-comparison',
            'phase_review': 'phase-review',
            'repeat_review': 'repeat-evidence',
            'later_readings': 'later-readings',
        }
        for prop, name in exports.items():
            rows = embedded.pop(prop)
            self.assertTrue(rows)
            self.assertEqual(build.as_csv(tuple(rows[0]), rows), self.files[f'catalog/{name}.csv'])
        self.assertEqual(embedded.pop('host_collection'),json.loads(self.files['catalog/host-coverage.json']))
        bias = embedded.pop('bias_review')
        self.assertEqual(bias['edition'], DATA['snapshot']['bias_version'])
        for field, name in [('reports', 'risk-of-bias'), ('viral_load', 'viral-load'),
                            ('flu010_annotations', 'flu010-annotations')]:
            rows = bias[field]
            self.assertEqual(build.as_csv(list(rows[0]), rows), self.files['catalog/' + name + '.csv'])
        clinical = embedded.pop('controlled_review')
        self.assertEqual(clinical['edition'], DATA['snapshot']['controlled_version'])
        for field, table in [('queue','screening'),('higher_confidence','shortlist'),('conflicts','conflicts')]:
            public = self.files['catalog/controlled-' + table + '.csv']
            self.assertEqual(clinical[field], len(list(csv.DictReader(io.StringIO(public)))))
        self.assertEqual(clinical['independent'], 0)
        traced = embedded.pop('citation_search')
        self.assertEqual(traced['archive'], DATA['snapshot']['citation_search_version'])
        self.assertEqual(build.as_csv(tuple(traced['rows'][0]), traced['rows']),
                         self.files['catalog/citation-results.csv'])
        search = embedded.pop('expanded_search')
        self.assertEqual(search['edition'], DATA['snapshot']['expanded_search_version'])
        self.assertEqual(
            build.as_csv(tuple(search['follow_up'][0]), search['follow_up']),
            self.files['catalog/benchmark-follow-up.csv'],
        )
        self.assertEqual(
            build.as_csv(tuple(search['queries'][0]), search['queries']),
            (ROOT / 'data/review/history' / search['edition'] / 'search/queries.csv').read_text(encoding='utf-8'),
        )
        self.assertEqual(embedded, compact(DATA))
        self.assertNotRegex(page, r'<(?:link|script|img)\s+[^>]*(?:src|href)="https?://')
        self.assertNotRegex(page, r'@@[A-Z]+@@')

    def test_safe_script_embedding(self):
        modified = deepcopy(DATA)
        modified['studies'][0]['evidence_note'] = '</script><script>invalid()</script>'
        page = render_html(modified, self.files['catalog/figure-1.svg'])
        self.assertNotIn('<script>invalid()', page)
        self.assertIn(r'\u003c/script\u003e', page)

    def test_markdown_record_links_and_anchors(self):
        docs = [*ROOT.glob('*.md'), *ROOT.glob('docs/*.md'), *ROOT.glob('catalog/*.md'), *ROOT.glob('data/**/*.md')]
        for path in docs:
            body = path.read_text(encoding='utf-8')
            for target in re.findall(r'\]\(([^)]+)\)', body):
                u = urlsplit(target)
                if u.scheme:
                    self.assertEqual(u.scheme, 'https', target)
                    continue
                dest = (path.parent / u.path).resolve() if u.path else path
                self.assertTrue(dest.is_file(), (path, target))
                self.assertIn(ROOT, dest.parents)
                if u.fragment:
                    text = dest.read_text(encoding='utf-8')
                    anchors = set(re.findall('<a id="([^"]+)"', text))
                    if dest == ROOT / 'catalog/index.html':
                        # The offline catalog also routes fragment links to registered views.
                        views = text.split('const views = {', 1)[1].split('\n};', 1)[0]
                        self.assertIn('Object.hasOwn(views,fragment)?fragment:', text)
                        anchors.update(re.findall(r'^  ([a-zA-Z]+): \{$', views, re.M))
                    anchors.update(
                        re.sub(r'[^\w -]', '', s.lower()).replace(' ', '-')
                        for s in re.findall(r'^#+ (.+)$', text, re.M)
                    )
                    self.assertIn(u.fragment, anchors, (path, target))
        appendix = self.files['catalog/evidence.md']
        for key in STUDIES:
            self.assertEqual(appendix.count(f'<a id="{key}"></a>'), 1)

    def test_figure_marks(self):
        figure = self.files['catalog/figure-1.svg']
        ET.fromstring(figure)
        self.assertIn(figure, self.files['catalog/index.html'])
        grid = {row['polis_id']: cells for row, cells in matrix(DATA)}
        self.assertEqual(grid['P0012'][1], ['open', 'managed'])
        self.assertEqual(grid['P0013'][6], ['managed'])
        self.assertEqual(grid['P0088'][7], ['registration'])
        self.assertNotIn('P0010', grid)
        self.assertEqual(grid['P0007'][11], ['reported'])
        self.assertFalse(
            any(STUDIES[k]['disposition'] in ('Watch', 'Excluded', 'Pipeline', 'Anchor') for k in grid)
        )

    def test_csv_contains_all_rows_and_preserves_trial_decisions(self):
        records = indexed(
            list(csv.DictReader(io.StringIO(self.files['catalog/study-index.csv']))), 'polis_id'
        )
        self.assertEqual(set(records), set(STUDIES))
        self.assertEqual(records['P0043']['trial_ids'], '2017-004971-30')
        self.assertEqual(records['P0016']['trial_ids'], 'NCT03845231')
        self.assertEqual(records['P0022']['trial_ids'], '')
        self.assertEqual(records['P0012']['open_dataset_ids'], 'E-MTAB-13038')
        self.assertEqual(records['P0001']['duke_irb'], 'Pro00006750')
        self.assertNotIn('PRJNA1276569', records['P0013']['open_dataset_ids'])

    def test_detects_stale_or_missing_without_writing(self):
        with TemporaryDirectory() as directory:
            p = Path(directory)
            files = {'catalog/sample.txt': 'source\n'}
            self.assertEqual(build.write(files, True, p), list(files))
            self.assertFalse((p / 'catalog').exists())
            build.write(files, False, p)
            self.assertEqual(build.write(files, True, p), [])
            dest = p / 'catalog/sample.txt'
            dest.write_text('changed', encoding='utf-8')
            self.assertEqual(build.write(files, True, p), list(files))
            self.assertEqual(dest.read_text(), 'changed')


class BadInputs(unittest.TestCase):
    def test_broken_crosswalks_are_rejected(self):
        cases = [
            ('studies', 0, 'polis_id', 'P0002', 'duplicate polis_id'),
            ('releases', 0, 'study_ids', ['P0999'], 'unknown study'),
            ('counts', 0, 'source_ids', ['BAD'], 'unknown source'),
            ('counts', 0, 'people', 0, 'positive value'),
            ('hr_vilage', 0, 'observations', 99, 'HR-VILAGE total mismatch'),
            ('geo_fields', 0, 'samples', 100, 'sample counts differ'),
            ('queries', 0, 'hits', 0, 'search count mismatch'),
            ('sources', 0, 'url', 'javascript:void(0)', 'invalid source URL'),
            ('studies', 0, 'disposition', 'Anchor', 'comparator leak'),
            ('trials', 0, 'decision', 'Catalogued', 'screening decision'),
        ]
        for name, i, key, val, pattern in cases:
            with self.subTest(table=name, field=key):
                d = deepcopy(DATA)
                d[name][i][key] = val
                with self.assertRaisesRegex(ValueError, pattern):
                    validate(d)

    def test_csv_parser_rejects_malformed_rows(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'input.csv'
            for sample in (
                'a,a\n1,2\n',
                'a,b\n1,2,3\n',
                'a,b\n1\n',
                'a,b\n test,b\n',
                'year,name\nbad,text\n',
            ):
                path.write_text(sample)
                with self.assertRaises(ValueError):
                    read_table(path)


if __name__ == '__main__':
    unittest.main()
