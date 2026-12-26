"""Sensitivity counts use sample rows once and never imply permission or distinct people."""

from copy import deepcopy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import host_links as links
from field_audit import adjudicate


class HostEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.sources = cls.d['host_sources']
        cls.pairs = cls.d['host_appraisals']
        cls.qc = links.host.check_published(cls.d)[0]
        cls.by_id = {r['accession']: r for r in cls.sources}

    def test_all_planned_groups_and_both_new_appraisals(self):
        self.assertEqual(len(self.pairs), 21)
        self.assertEqual(len(self.sources), 16)
        self.assertEqual(len(self.d['host_fields']), 28)
        self.assertEqual(sum(bool(x['adjudicator']) for x in self.d['host_fields']), 1)
        self.assertEqual(
            {
                (r['polis_id'], r['reporting_consistency'])
                for r in self.pairs
                if r['polis_id'] in ('P0101', 'P0102')
            },
            {('P0101', 'conflicting'), ('P0102', 'supported')},
        )
        self.assertEqual(self.by_id['GSE102012']['consistent'], 0)
        self.assertEqual(self.by_id['GSE217770']['consistent'], 301)
        with self.assertRaises(ValueError):
            links.combine(self.d, self.pairs[:-1], self.qc)
        with self.assertRaises(ValueError):
            links.combine(self.d, self.pairs + self.pairs[:1], self.qc)

    def test_series_counts_are_cumulative_and_separate_from_eligibility(self):
        self.assertEqual(
            [sum(r[k] for r in self.sources) for k in links.STEPS], [4275, 4101, 3002, 2916, 1581, 0]
        )
        self.assertEqual([sum(r[k] > 0 for r in self.sources) for k in links.STEPS], [13, 12, 8, 7, 5, 0])
        self.assertEqual(self.by_id['E-MTAB-13041']['retained'], 0)
        self.assertEqual(self.by_id['E-MTAB-13041']['deposit_decision'], 'include')
        self.assertTrue(
            all(
                self.by_id[acc]['retained'] and not self.by_id[acc]['eligible']
                for acc in ('GSE118223', 'GSE253685', 'GSE253686', 'GSE175551')
            )
        )
        self.assertEqual(self.by_id['GSE230494']['strict_samples'], 0)
        self.assertEqual(self.by_id['GSE73072']['consistent_groups'], ['P0001', 'P0002'])
        self.assertEqual(self.by_id['GSE73072']['consistent'], 832)
        self.assertEqual(self.by_id['GSE118223']['attributed_groups'], [])
        self.assertFalse(links.label_counts('GSE118223', ['P0014', 'P0015'], {'strict_samples': 50}, []))
        with self.assertRaises(ValueError):
            links.label_counts('GSE73072', ['P0001'], {'strict_samples': 1, 'retained': 1}, self.d['pilot'])

    def test_appraisal_names_exact_sources_and_keeps_both_companion_candidates(self):
        companion = self.by_id['E-MTAB-13041']
        self.assertEqual(companion['study_ids'], ['P0008', 'P0012'])
        self.assertEqual({p['polis_id'] for p in self.pairs if p['accession'] == 'E-MTAB-13041'},
                         set(companion['study_ids']))
        self.assertEqual(self.by_id['E-MTAB-13038']['study_ids'], ['P0012'])
        other = next(p for p in self.pairs if p['accession'] == 'GSE90732')
        self.assertEqual(other['reporting_consistency'], 'supported')
        self.assertEqual(other['named_pair'], 'no')
        self.assertFalse(links.allowed(other, 'consistent'))
        self.assertEqual(self.by_id['GSE90732']['attributed'], 90)
        self.assertEqual(self.by_id['GSE90732']['consistent'], 0)
        with self.assertRaisesRegex(ValueError, 'comparison sources'):
            links.allowed({**other, 'named_pair': 'yes'}, 'consistent')
        for r in self.pairs:
            if links.allowed(r, 'consistent'):
                self.assertTrue({r['accession'], 'PMID' + r['report_pmid']} <= set(r['consistency_sources']))

    def test_active_record_and_deposit_are_both_necessary(self):
        for key in ('GSE217770', '36496417'):
            rows = [
                {**r, 'active': 'no', 'retained_fields': 'no'} if r['identifier'] == key else r
                for r in self.d['assessments']
            ]
            src = links.combine({**self.d, 'assessments': rows}, self.pairs, self.qc)
            x = next(q for q in src if q['accession'] == 'GSE217770')
            self.assertEqual(x['retained'], 301)
            self.assertEqual((x['eligible'], x['attributed'], x['consistent']), (0, 0, 0))
        bad = deepcopy(self.pairs)
        bad[0]['report_pmid'] = '0'
        with self.assertRaises(ValueError):
            links.combine(self.d, bad, self.qc)

    def test_private_indicators_aggregate_exactly_once(self):
        source = {
            **self.by_id['GSE73072'],
            'strict_samples': 2,
            'retained': 2,
            'eligible': 2,
            'attributed': 2,
            'consistent': 1,
        }
        rows = [
            dict(
                sample_key='GSE73072:S' + str(i),
                accession='GSE73072',
                catalog_links=pid,
                strict=True,
                report_pmid='26801061',
                pathway='Challenge',
            )
            for i, pid in enumerate(('P0001', 'P0004'))
        ]
        flags = links.sample_flags(rows, [source])
        self.assertEqual([f['consistent'] for f in flags], [True, False])
        for bad in [
            rows[:1],
            rows + rows[:1],
            [{**rows[0], 'catalog_links': 'P0014'}, rows[1]],
            [{**rows[0], 'strict': 'False'}, rows[1]],
            [rows[0], {**rows[1], 'catalog_links': 'P0002'}],
        ]:
            with self.assertRaises(ValueError):
                links.sample_flags(bad, [source])

    def test_adjudication_cannot_invent_an_extra_reviewer(self):
        with self.assertRaises(ValueError):
            adjudicate(
                ('P0101', 'link', 'GSE102012', 'identity'),
                {'AI-B1': {}, 'AI-B2': {}, 'AI-C1': {}},
                {},
                links.READERS,
            )
