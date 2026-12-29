"""Check the portable aggregate dashboards against their reviewed sources offline."""

import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import dashboard_references

CATALOG = ROOT / 'catalog'
REVIEW = ROOT / 'data/review/history/2026-12-28.4/rna-adjudication'


def table(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


class PublicDashboards(unittest.TestCase):
    def snapshot(self, name):
        html = (CATALOG / 'dashboards' / (name + '.html')).read_bytes()
        self.assertNotIn(b'<meta name="data-app-local-thread"', html)
        self.assertNotRegex(html, rb'<(?:script|img|link)\b[^>]*\s(?:src|href)="https?://')
        parts = re.findall(
            rb'<script type="application/json" (?:id="data-app-reviewed-snapshot"|'
            rb'data-app-snapshot-chunk)>(.*?)</script>', html, re.S,
        )
        self.assertTrue(parts)
        payload = b''.join(parts)
        digest = sha256(payload).hexdigest().encode()
        self.assertIn(b'<meta name="data-app-snapshot-sha256" content="' + digest + b'">', html)
        # Guard against carrying local paths or row-level keys into a replacement export.
        self.assertNotRegex(
            payload, rb'(?i)(/Users/|file://|\.work/|\b(?:GSM|SRR|SAMN|SRS)\d{5,}\b|'
            rb'"(?:sample_key|source_key|source_sample|subject_id|participant_id)"\s*:)',
        )
        data = json.loads(payload)
        self.assertEqual((data['status'], data['buildStatus']), ('reviewed', 'complete'))
        self.assertTrue(data == dashboard_references.enrich(data, name),
                        f'Refresh the publication credits in {name}')
        return {key: q['rows'] for key, q in data['queries'].items()}

    def test_reference_tab_and_author_search_inputs(self):
        summary = self.snapshot('summary')
        directory = {r['paperId']: r for r in summary['references']}
        self.assertEqual(len(directory), len(table(CATALOG / 'study-references.csv')))
        for r in table(CATALOG / 'study-references.csv'):
            entry = directory[r['record']]
            self.assertEqual(entry['authors'], r['authors'].replace('|', ', '))
            self.assertEqual(entry['paperUrl'], r['url'])
        for row in summary['cohorts']:
            self.assertEqual(row['role'], 'Study report')
            self.assertEqual(directory[row['paperId']]['authors'], row['authors'])
        for row in self.snapshot('study-quality')['reviews']:
            self.assertEqual(row['paperId'], 'MED:' + row['pmid'])
            self.assertTrue(row['authors'])
        for row in self.snapshot('rna-decisions')['screen']:
            self.assertEqual(row['record'], row['paperId'])
            self.assertEqual(row['authors'], directory[row['record']]['authors'])
            self.assertTrue(row['authors'])

    def test_author_credits_distinguish_articles_from_registrations(self):
        rows = self.snapshot('rna-decisions')['rules']
        evidence = {s['id']: s for r in rows for s in json.loads(r['sources'])}
        self.assertEqual(evidence['V-THESIS']['authors'], 'Sabrina Rachel Williams')
        self.assertIn('Florian Wimmers', evidence['V-WIM']['authors'])
        for key in ('V-CT', 'D-GEO', 'C-CT'):
            self.assertNotIn('authors', evidence[key])

    def test_study_decisions(self):
        outcomes = self.snapshot('study-quality')['reviews']
        expected = table(CATALOG / 'quality-lock.csv')
        self.assertCountEqual([(r['item'], r['decision']) for r in outcomes],
                              [(r['item'], r['decision']) for r in expected])

    def test_rna_series(self):
        rna = self.snapshot('rna-quality')
        expected = table(CATALOG / 'rna-series.csv')
        self.assertCountEqual([(r['accession'], r['samples']) for r in rna['series']],
                              [(r['accession'], int(r['samples'])) for r in expected])
        priority = json.loads((CATALOG / 'rna-summary.json').read_bytes())['priority']
        self.assertEqual(rna['totals'][0]['selected'], priority['screened_rows'])
        self.assertEqual(rna['totals'][0]['eligible'], priority['screened'])

    def test_independent_decisions(self):
        review = self.snapshot('rna-decisions')
        self.assertCountEqual(
            [(r['record'], r['action'], r['decision'], r['reopen']) for r in review['rules']],
            [(r['issue'], r['action'], r['analysis_decision'], r['reopen_on'])
             for r in table(REVIEW / 'actions.csv')],
        )
        self.assertCountEqual(
            [(r['record'], r['judgment']) for r in review['claims']],
            [(r['claim'], r['determination']) for r in table(REVIEW / 'adjudication.csv')],
        )

    def test_summary_reconciles_both_populations(self):
        summary = self.snapshot('summary')
        selection = summary['selection'][0]
        self.assertEqual(selection['frozen'], self.snapshot('rna-quality')['totals'][0]['selected'])
        self.assertEqual(selection['selected'], selection['frozen'] + selection['recovered'])
        self.assertCountEqual(
            [(r['record'], r['status'].lower()) for r in summary['decisions']],
            [(r['claim'], r['status']) for r in table(REVIEW / 'adjudication.csv')],
        )
        cohorts = summary['cohorts']
        self.assertEqual(sum(r['recovered'] for r in cohorts), selection['recovered'])
        self.assertEqual(sum(r['profiles'] for r in cohorts), selection['selected'])
        for mode in ('Full set', 'Sensitivity'):
            group = [r for r in cohorts if mode == 'Full set' or r['review'] != 'Open assignment']
            files = {r['file']: r for r in summary['files'] if r['view'] == mode}
            profiles = sum(r['profiles'] for r in group)
            histories = sum(r['histories'] for r in group)
            self.assertEqual(files['profiles.h5ad']['observations'], profiles)
            self.assertEqual(files['paired.h5ad']['observations'], profiles - histories)
            self.assertEqual(files['paired.h5ad']['histories'], histories)
            self.assertEqual({r['sharedGenes'] for r in group}, {files['paired.h5ad']['genes']})
