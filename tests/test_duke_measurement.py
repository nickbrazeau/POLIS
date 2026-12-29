"""Synthetic tests for reported hours, units, cohort isolation and an offline public replay."""

from collections import Counter
from copy import deepcopy
from decimal import Decimal
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import duke_measurement as review  # noqa: E402
import duke_sources as src  # noqa: E402
import linkage_sources as ls  # noqa: E402


class Reports(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads((ROOT / 'data/review/snapshot.json').read_text())
        self.out = json.loads((ROOT / 'catalog/linkage-summary.json').read_text())

    def test_nested_results_and_offline_replay(self):
        duke = self.out['duke']
        with patch.object(src, 'request', side_effect=AssertionError('Must be offline')):
            audit = review.evidence(self.snapshot, duke)
        self.assertEqual(audit, duke['measurement'])
        self.assertEqual(audit['same_reported_hour'], dict(pairs=9, people=6, people_with_repeats=3))
        self.assertEqual(self.out['exact_same_time_pairs'], 0)
        self.assertEqual(self.out['linked_collection_rows'], 972)
        rows = ls.csv_rows(ROOT / 'catalog/linkage-series.csv')
        self.assertEqual(
            [
                (v['linked_study'], v['accession'], v['reported_hour_pairs'])
                for v in rows
                if int(v['reported_hour_pairs'])
            ],
            [('P0001', 'GSE73072', '9')],
        )
        ids = {x['polis_id']: x for x in ls.csv_rows(ROOT / 'catalog/linkage-records.csv')}
        self.assertFalse(ids['P0453']['linked_accession'])
        self.assertIn('P0001', ids['P0453']['finding'])
        for p in review.BASE.iterdir():
            self.assertNotRegex(
                p.read_text(),
                r'\b(?:Flu\d{3,4}|SAMN\d+|SRS\d+|SRR\d+|GSM\d+|sample_key|clinical_key|episode_key|host_subject_id)\b',
            )

    def test_evidence_cannot_be_promoted_or_rebased(self):
        duke = self.out['duke']
        for name, value in [
            ('confirmed_timestamps', 9),
            ('long_code_unresolved', 0),
            ('scale', 'copies/mL'),
            ('inferred_numeric_pairs', 0),
            ('conflicting_days', 0),
        ]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                review.validate({**duke['measurement'], name: value}, duke)
        for k in ('linkage_version', 'duke_version', 'measurement_version'):
            with self.subTest(name=k), self.assertRaises(ValueError):
                review.frozen({**self.snapshot, k: 'new edition'})


class ClinicalSource(unittest.TestCase):
    def table(self):
        cols = ''.join(f'<th>{k}</th>' for k in src.HEADINGS)
        rows = ''.join(
            f'<tr><td rowspan="2">S{j}</td><td rowspan="2">unused</td><td>2</td><td>8.3</td></tr>'
            '<tr><td>4</td><td>9.0</td></tr>'
            for j in range(31, 37)
        )
        return ET.fromstring(
            f'<article><table-wrap id="T1"><table><thead><tr>{cols}</tr></thead>'
            f'<tbody>{rows}</tbody></table></table-wrap></article>'
        )

    def test_sample_column_and_continuations(self):
        values = src.clinical_table(self.table())
        self.assertEqual(values[31, 4], Decimal('9.0'))
        self.assertEqual(len(values), 12)
        for change in ('heading', 'span', 'duplicate', 'missing'):
            table = self.table()
            if change == 'heading':
                table.findall('.//th')[-1].text = 'Quantity in copies'
            elif change == 'span':
                table.find('.//tbody/tr/td').set('rowspan', '1')
            elif change == 'duplicate':
                table.findall('.//tbody/tr')[1][0].text = '2'
            else:
                table.find('.//tbody').remove(table.findall('.//tbody/tr')[-1])
            with self.subTest(change=change), self.assertRaises(ValueError):
                src.clinical_table(table)

    def test_table_match_uses_only_printed_keys(self):
        ref = {(31, 4): Decimal('8.50')}
        review.compare_points({(31, 4): '8.5'}, ref)
        for key, val in [
            ((30, 4), '8.5'),
            ((31, 3), '8.5'),
            ((31, 4), '<8.50'),
            ((31, 4), 'none detected'),
            ((31, 4), '8.501'),
        ]:
            with self.subTest(key=key, val=val), self.assertRaises(ValueError):
                review.compare_points({key: val}, ref)

    def test_time_fields_must_agree_across_both_portals(self):
        row = dict(
            sample_accession='SAMN1234',
            secondary_sample_accession='SRS4321',
            sample_alias='CW_5_1042_3_Illumina',
            sample_title='CW_5_1042_3_Illumina',
            collection_date='2008',
        )
        attrs = dict(
            host_subject_id='Flu042',
            host_tissue_sampled='Nasal wash',
            isolation_source='Nasal wash',
            collection_date='2008',
            isolate='1042_Day_3',
        )
        desc = '12.5 hours (Day 3)'
        labels = ''.join(
            f'<SAMPLE_ATTRIBUTE><TAG>{k}</TAG><VALUE>{v}</VALUE></SAMPLE_ATTRIBUTE>' for k, v in attrs.items()
        )
        ena = (
            '<SAMPLE_SET><SAMPLE accession="SAMN1234"><IDENTIFIERS><PRIMARY_ID>SAMN1234</PRIMARY_ID>'
            '<SECONDARY_ID>SRS4321</SECONDARY_ID></IDENTIFIERS>'
            f'<TITLE>{row["sample_alias"]}</TITLE><DESCRIPTION>{desc}</DESCRIPTION>'
            f'<SAMPLE_ATTRIBUTES>{labels}</SAMPLE_ATTRIBUTES></SAMPLE></SAMPLE_SET>'
        )
        ncbi = f'SAMN1234 {row["sample_alias"]}\nDescription: {desc}\n' + ''.join(
            f'/{k.replace("_", " ")}="{v}"\n' for k, v in attrs.items()
        )

        def read(ncbi_text, ena_text=ena):
            def get(url, _limit):
                return (ena_text if url.startswith(src.ENA) else ncbi_text).encode()

            return src.read_time(row, get)

        self.assertEqual(read(ncbi), dict(host_subject_id='Flu042', isolate='1042_Day_3', description=desc))
        for token in ['SAMN1234', 'Flu042', '12.5 hours', 'Day 3', '2008', 'Nasal wash', '1042_Day_3']:
            with self.subTest(token=token), self.assertRaises(ValueError):
                read(ncbi.replace(token, 'changed'))
        with self.assertRaises(ValueError):
            read(ncbi, ena.replace('SRS4321', 'SRS1234'))
        with self.assertRaises(ValueError):
            read(ncbi + '/host subject id="Flu042"\n')
        with self.assertRaises(ValueError):
            read(ncbi.replace('Nasal wash', 'Blood'), ena.replace('Nasal wash', 'Blood'))

    def test_only_the_article_interval_is_considered(self):
        article = ET.fromstring(
            '<article><sec id="sec2-8">Accession numbers. SRP99 SRR601 to SRR613.</sec></article>'
        )
        rows = [
            dict(
                run_accession='SRR' + str(i),
                sample_accession='test-' + str(i),
                secondary_sample_accession=str(i),
                sample_alias=str(i),
            )
            for i in range(590, 621)
        ]

        def load(_url, _size):
            return json.dumps(rows).encode()

        self.assertEqual(src.study_records(article, load), rows[11:24])
        rows.reverse()
        self.assertEqual(len(src.study_records(article, load)), 13)
        rows[10]['sample_alias'] = rows[11]['sample_alias']
        with self.assertRaises(ValueError):
            src.study_records(article, load)
        del rows[11]
        with self.assertRaises(ValueError):
            src.study_records(article, load)


class ClinicalJoin(unittest.TestCase):
    def setUp(self):
        self.h = {
            (31, 2): '8.5',
            (31, 3): '7.0',
            (32, 2): '6.0',
            (33, 3): '9.0',
            (32, 1): '<8.5',
            (31, 0): 'none detected',
            (33, 1): '10.0',
        }
        self.c = {k: Decimal(v) for k, v in list(self.h.items())[:4]}
        self.a = [
            dict(
                host_subject_id='Flu' + ('1032' if n == 32 else str(n).zfill(3)),
                isolate=f'1{n:03}_Day_{day}',
                description='5.5 hours (Day 2)' if day == 2 or n == 33 else '12.5 hours (Day 3)',
            )
            for n, day in self.c
        ]
        self.codes = {str(n): n for n, _ in self.h}
        self.times = {
            'a': (31, Decimal('5.5')),
            'b': (31, Decimal('12.5')),
            'c': (32, Decimal('5.5')),
            'd': (33, Decimal('12.5')),
        }
        self.rows = []
        for (person, day), sample in zip(self.h, ['a', 'b', 'c', 'd', 'e', 'f', 'g'], strict=True):
            val = self.h[person, day]
            status, point, upper = ls.quantify_titer(val)
            self.rows.append(
                dict(
                    clinical_key='key-' + sample,
                    paired_sample_key=sample,
                    clinical_day=str(day),
                    episode_key=str(person),
                    specimen='nasal wash',
                    as_reported=val,
                    status=status,
                    reported_value=point,
                    upper_bound_exclusive=upper,
                )
            )

    def classify(self):
        return review.classify(self.h, self.c, self.a, self.rows, self.codes, self.times)

    def test_only_direct_hours_and_no_imputed_values(self):
        raw = deepcopy(self.rows)
        rows, audit = self.classify()
        self.assertEqual(raw, self.rows)
        self.assertEqual(audit['same_reported_hour'], dict(pairs=2, people=1, people_with_repeats=1))
        self.assertEqual(audit['conflicting_days'], 1)
        self.assertEqual(audit['long_code_unresolved'], 1)
        self.assertFalse(rows[2]['nasal_reported_hours'])
        self.assertFalse(rows[3]['nasal_reported_hours'])
        self.assertEqual(rows[3]['timing_evidence'], 'day_conflict')
        self.assertEqual(rows[4]['scale_evidence'], 'table_inference')
        self.assertEqual(rows[5]['supported_scale'], '')
        self.assertEqual(rows[6]['scale_evidence'], 'table_inference')
        self.assertEqual(Counter(x['simultaneous_collection_verified'] for x in rows), {'no': 7})
        self.a.reverse()
        self.assertEqual(self.classify(), (rows, audit))

    def test_wrong_episode_wrong_time_and_duplicate_sample_fail(self):
        for invalid in [(31, Decimal('6.5')), (32, Decimal('5.5'))]:
            self.times['a'] = invalid
            with self.assertRaises(ValueError):
                self.classify()
        self.times['a'] = (31, Decimal('5.5'))
        self.rows[5]['paired_sample_key'] = 'a'
        with self.assertRaises(ValueError):
            self.classify()

    def test_never_choose_the_closest_code_or_hour(self):
        for field, value in [
            ('host_subject_id', 'Flu032'),
            ('isolate', '1031_Day_3'),
            ('description', 'day 2'),
        ]:
            changed = deepcopy(self.a)
            changed[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                review.archive_hours(changed, self.c)
        with self.assertRaises(ValueError):
            review.archive_hours(self.a[1:], self.c)


if __name__ == '__main__':
    unittest.main()
