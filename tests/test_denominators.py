"""Numerical answers are distinct from study allocation, enrollment and technical sample counts."""

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog, indexed
import denominators as n
import confirmation as c
import screening as s
from review_results import read


class PopulationAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.audit = cls.d['denominators']
        cls.records = {s.record_key(r): r for r in cls.d['assessments']}
        cls.votes = read(n.BASE / 'readings.csv', n.HEADER)
        cls.files = {s.record_key(r): r for r in read(n.BASE / 'packets.csv', c.FILES)}
        cls.registry = indexed(read(c.trials.BASE / 'index.csv', c.trials.INDEX), 'identifier')

    def test_replay_in_both_orders_and_previous_source_versions(self):
        self.assertEqual(n.published(self.d), self.audit)
        self.assertEqual(n.reconcile(self.d, self.files, reversed(self.votes), self.registry), self.audit)
        self.assertEqual(
            Counter(r['selection'] for r in self.audit), {n.PRIMARY: 358, n.FURTHER: 54, n.DIAG: 6}
        )
        self.assertEqual(len(read(n.BASE / 'lines.csv', c.POINTERS)), 6148)
        q = {s.record_key(r): r for r in read(c.BASE / 'packets.csv', c.FILES)}
        for k, f in self.files.items():
            for field in (
                'raw_sha256',
                'retrieved_utc',
                'linked_pmid',
                'linked_sha256',
                'linked_utc',
                'raw_passages',
            ):
                self.assertEqual(q[k][field], f[field])
        self.assertEqual(len(self.votes), 836 + sum(bool(r['differences']) for r in self.audit))

    def test_no_creation_or_mixed_population_in_export(self):
        for r in self.audit:
            k = s.record_key(r)
            for field, name in n.COPIED.items():
                released = r['released_' + field]
                self.assertEqual(r[name + '_result'] == n.RETAINED, bool(released))
                if k in self.records:
                    self.assertEqual(self.records[k][field], released)
                if released:
                    self.assertEqual(r['selection'], n.PRIMARY)
                    self.assertEqual(r[name], released)
                    self.assertEqual(c.EXPOSURES[r['group']], r['pathway'])
        for r in self.records.values():
            if r['confirmed_fields'] != 'yes' or r['identifier'] in ('34174187', '231094'):
                self.assertFalse(r['exposed'] or r['measured'])
        row = next(r for r in self.audit if r['released_measured'])
        current = self.records[s.record_key(row)]
        for edit in [
            dict(confirmed_fields='no'),
            dict(measured=''),
            dict(active='no'),
            dict(pathway='other'),
        ]:
            with self.assertRaisesRegex(ValueError, 'cannot add'):
                n.annotate([{**current, **edit}], [row])

    def test_reopening_withdraws_counts_without_changing_selection(self):
        row = next(r for r in self.audit if r['released_measured'])
        key = s.record_key(row)
        records = [
            {
                **v,
                'active': 'no',
                'pathway': '',
                'confirmed_fields': 'no',
                'retained_fields': 'no',
                'exposed': '',
                'measured': '',
            }
            if s.record_key(v) == key
            else v
            for v in self.d['assessments']
        ]
        earlier = [
            {**v, 'archived_pathway': '', 'confirmation': 'set aside', 'reason': ['earlier fields withdrawn']}
            if s.record_key(v) == key
            else v
            for v in self.d['confirmation']
        ]
        change = {**self.d, 'assessments': records, 'confirmation': earlier}
        self.assertEqual(n.frame(change), n.frame(self.d))
        refreshed = next(x for x in n.published(change) if s.record_key(x) == key)
        self.assertEqual(refreshed['repeated_result'], 'earlier decision withdrawn')
        self.assertFalse(refreshed['released_exposed'] or refreshed['released_measured'])

    def test_group_disagreement_is_resolved_with_both_counts(self):
        for row in self.audit:
            expected = list(n.QUESTIONS) if 'group' in row['differences'] else row['differences']
            self.assertEqual(row['adjudicated'], expected)
        example = next(v for v in self.votes if v['reviewer'] == 'AI-N3' and not v['group'])
        for edit in [
            dict(group='I', group_lines='1'),
            dict(position='0'),
            dict(reviewer='AI-N1'),
            dict(submitted_utc='2026-12-26T01:01:01+00:00'),
        ]:
            with self.assertRaises(ValueError):
                n.reconcile(
                    self.d,
                    self.files,
                    [{**v, **edit} if v is example else v for v in self.votes],
                    self.registry,
                )
        for votes in [self.votes[:-1], self.votes[1:], self.votes + [self.votes[0]]]:
            with self.assertRaises(ValueError):
                n.reconcile(self.d, self.files, votes, self.registry)

    def test_numeric_claim_with_unclear_scope_or_wrong_units_is_blocked(self):
        v = self.votes[0]
        packet = self.files[s.record_key(v)]
        t = datetime(2026, 12, 26, tzinfo=timezone.utc)
        for changes in [
            dict(received='0'),
            dict(received='01'),
            dict(repeated='1.1'),
            dict(received_lines='99999'),
            dict(repeated_lines='1|1'),
            dict(group='M', received='95'),
            dict(group='V', received='5', repeated='6'),
            dict(sha256='0' * 64),
            dict(received='participants'),
        ]:
            with self.assertRaises(ValueError):
                n.validate({**v, **changes}, n.QUESTIONS, packet, t)
        n.validate({**v, 'group': 'I', 'received': 'U', 'repeated': '37'}, n.QUESTIONS, packet, t)
