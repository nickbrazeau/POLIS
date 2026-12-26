"""Adversarial checks of the independent catalog, group and resource appraisals."""

from collections import Counter
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from catalog import catalog
import field_audit as audit
from screening import as_csv


class FieldAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog()
        cls.fields = cls.data['field_checks']
        cls.pairs = cls.data['appraisals']

    def test_fixed_inventory_and_assignment_boundaries(self):
        self.assertEqual(len(self.fields), 1281)
        self.assertEqual(len({tuple(r[k] for k in audit.KEY) for r in self.fields}), 1281)
        self.assertEqual(Counter(r['kind'] for r in self.fields), {'record': 792, 'group': 63, 'link': 426})
        split = Counter(r['kind'] for r in self.fields if r['first'] != r['second'])
        self.assertEqual(split, {'record': 60, 'group': 4, 'link': 40})
        votes = audit.read(audit.BASE / 'votes.csv', audit.VOTES)
        self.assertEqual(Counter(r['reviewer'] for r in votes), {'AI-A1': 1281, 'AI-A2': 1281, 'AI-A3': 104})
        self.assertEqual(len(self.pairs), 71)
        for row in self.fields:
            self.assertEqual(row['first'] != row['second'], bool(row['adjudicator']))
            self.assertEqual(row['conclusion'], row['adjudicator'] or row['first'])
            self.assertTrue(row['lines'] and row['sources'] and row['source_urls'])

    def test_distinct_domains_and_conflicts(self):
        self.assertEqual(sum(r['identity'] == 'supported' for r in self.pairs), 29)
        self.assertEqual(sum(r['longitudinal_coverage'] == 'supported' for r in self.pairs), 26)
        self.assertEqual(
            Counter(r['selection_missingness'] for r in self.pairs), {'uncertain': 63, 'unavailable': 8}
        )
        self.assertEqual(sum(r['disagreements'] for r in self.pairs), 40)
        conflicts = {
            (r['polis_id'], r['accession']) for r in self.pairs if r['reporting_consistency'] == 'conflicting'
        }
        self.assertEqual(
            conflicts,
            {
                ('P0016', 'GSE253685'),
                ('P0016', 'GSE253686'),
                ('P0083', '10.5061/dryad.77471'),
                ('P0084', '10.5061/dryad.77471'),
            },
        )
        self.assertEqual(
            {r['polis_id'] for r in self.fields if r['conclusion'] == 'conflicting identity'},
            {'P0015', 'P0016'},
        )
        self.assertTrue(all('score' not in r for r in self.pairs))

    def test_two_locators_retained_on_agreement(self):
        votes = {'AI-A1': {'code': 'S', 'lines': 'L2|L11'}, 'AI-A2': {'code': 'S', 'lines': 'L1|L11'}}
        points = {f'L{i}': {'source_key': str(i), 'url': 'https://example.org/' + str(i)} for i in (1, 2, 11)}
        row = audit.adjudicate(('P0001', 'link', 'GSE123', 'identity'), votes, points)
        self.assertEqual(row['lines'], 'L1|L2|L11')
        self.assertEqual(row['sources'], '1|2|11')

    def reject(self, name, fields, mutate):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'appraisals'
            shutil.copytree(audit.BASE, path)
            rows = audit.read(path / name, fields)
            mutate(rows)
            (path / name).write_text(as_csv(fields, rows), encoding='utf-8')
            with self.assertRaises(ValueError):
                audit.reconcile(self.data, path)

    def test_provenance_and_citation_rejections(self):
        for update in [
            dict(lines='L99999'),
            dict(lines='L1'),
            dict(lines='L76|L76'),
            dict(code='P'),
            dict(entity='P0002'),
            dict(reviewer='AI-C1'),
            dict(code='C', lines='L76'),
            dict(assessed_on='2026-12-27'),
        ]:
            with self.subTest(update=update):
                self.reject('votes.csv', audit.VOTES, lambda rows: rows[0].update(update))
        self.reject('pointers.csv', audit.POINTERS, lambda r: r.pop(0))
        self.reject('pointers.csv', audit.POINTERS, lambda r: r[0].update(url='file:///private'))
        self.reject('packets.csv', audit.PACKETS, lambda r: r[0].update(lines='3'))
        self.reject('packets.csv', audit.PACKETS, lambda r: r[0].update(sha256='invalid'))
        self.reject('reviewers.csv', audit.REVIEWERS, lambda r: r[-1].update(role='reader'))

    def test_unrequested_missing_or_repeated_reading(self):
        def remove_adjudication(rows):
            rows.remove(next(r for r in rows if r['reviewer'] == 'AI-A3'))

        def unnecessary_adjudication(rows):
            rows.append(dict(rows[0], reviewer='AI-A3'))

        for edit in [
            lambda r: r.pop(),
            lambda r: r.append(r[0]),
            remove_adjudication,
            unnecessary_adjudication,
        ]:
            with self.subTest(edit=edit):
                self.reject('votes.csv', audit.VOTES, edit)
