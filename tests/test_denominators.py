"""Numerical answers are distinct from study allocation, enrollment and technical sample counts."""

from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog, indexed
import catalog as source
import render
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
            dict(study_ids=['P0001', 'P0002']),
            dict(registrations='NCT12345678|NCT87654321'),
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
        self.assertEqual(row['pathway'], refreshed['pathway'])
        self.assertFalse(refreshed['released_exposed'] or refreshed['released_measured'])

    def test_version_required_and_readme_counts_follow_active_values(self):
        load = source.load_data

        def no_version(folder):
            data = load(folder)
            data['snapshot'].pop('denominator_version')
            return data

        with (
            patch.object(source, 'load_data', no_version),
            self.assertRaisesRegex(ValueError, 'population audit'),
        ):
            catalog()
        previous = render.evidence_summary(self.d)
        changed = {
            **self.d,
            'assessments': [{**r, 'exposed': '', 'measured': ''} for r in self.records.values()],
        }
        self.assertNotEqual(previous, render.evidence_summary(changed))
        self.assertIn('0 have both', render.evidence_summary(changed))

    def test_publication_requires_unambiguous_scope(self):
        seen = Counter()
        for r in self.audit:
            if r['selection'] != n.PRIMARY:
                continue
            seen[r['group_check']] += 1
            row = self.records[s.record_key(r)]
            for field in ('number_scope', 'group_check'):
                self.assertEqual(r[field], row[field])
            if row['measured'] or row['exposed']:
                self.assertEqual(r['group_check'], n.SAME)
                self.assertEqual(r['number_scope'], n.REPORT)
                self.assertEqual(len(row['study_ids']), 1)
                self.assertNotIn('|', row['registrations'])
                self.assertIn(row['database'], ('PubMed', 'ClinicalTrials.gov'))
        self.assertEqual(
            seen, {n.SAME: 302, 'mixed population': 35, 'unclear population': 17, n.DIFFERENT: 4}
        )
        for db, identifier, reason in [
            ('GEO DataSets', 'GSE74975', n.DEPOSIT),
            ('GEO DataSets', 'GSE230494', n.DEPOSIT),
            ('PubMed', '28595644', n.MULTIPLE),
            ('PubMed', '31088926', n.MULTIPLE),
            ('PubMed', '42387215', n.MULTIPLE),
            ('PubMed', '30325891', n.REGISTRATIONS),
            ('GEO DataSets', 'GSE61754', n.DIFFERENT),
            ('PubMed', '270523', n.DIFFERENT),
        ]:
            r = self.records[db, identifier]
            self.assertEqual(r['number_scope'], reason)
            self.assertFalse(r['exposed'] or r['measured'])

    def test_hold_receipt_when_only_a_subset_matches(self):
        import record_index as ri

        for pmid, claim, repeated in [('10204970', 'C069', ''), ('29362240', 'C033', '65')]:
            record = self.records['PubMed', pmid]
            self.assertEqual(record['analysis_claims'], [claim])
            self.assertEqual((record['received_check'], record['exposed']), ('analysis subset', ''))
            self.assertEqual(record['measured'], repeated)
            self.assertIn(claim, record['count_warning'])
            audit = next(r for r in self.audit if r['identifier'] == pmid)
            self.assertEqual(audit['analysis_claims'], [claim])
            self.assertEqual(audit['received'], '65' if repeated else '55')
            with self.assertRaisesRegex(ValueError, 'cannot add'):
                bad = dict(audit, received_result=n.RETAINED, released_exposed=audit['received'])
                n.annotate([dict(record, exposed=audit['received'])], [bad])
        # A separate explicit report of receipt can have the same count as the analysis.
        positive = dict(self.records['PubMed', '29362240'], exposed='65')
        trial = dict(
            self.d['counts'][0],
            claim_id='example',
            study_ids=['P0015'],
            population='Challenged',
            people=65,
            basis='Observed',
        )
        ri.count_context(dict(self.d, counts=[*self.d['counts'], trial]), [positive])
        self.assertEqual(positive['analysis_claims'], [])

    def test_conflicting_registrations_and_shared_report_warnings(self):
        import record_index as ri

        disputed = self.records['PubMed', '35759279']
        self.assertEqual(
            (disputed['registrations'], disputed['linked_registrations']), ('NCT04204493', ['NCT04204993'])
        )
        self.assertEqual(disputed['registration_check'], ri.CONFLICT)
        self.assertEqual(disputed['number_scope'], ri.CONFLICT)
        self.assertFalse(disputed['exposed'] or disputed['measured'])
        self.assertEqual(ri.link_status({'A'}, {'B', 'C'}), ri.CONFLICT)
        self.assertEqual(ri.link_status({'A'}, {'A', 'B'}), 'listed')
        self.assertEqual(ri.link_status({'A', 'C'}, {'A', 'B'}), 'partial match')
        self.assertEqual(ri.link_status(set(), {'A'}), 'catalog only')
        shared = [r for r in self.records.values() if r['exposed'] or r['measured']]
        self.assertEqual(len(shared), 59)
        self.assertEqual(sum(r['id_scope'] == 'provisional record' for r in shared), 45)
        self.assertEqual(sum(bool(r['shared_registrations']) for r in shared), 16)
        for r in shared:
            if r['shared_registrations']:
                self.assertIn('overlap', r['count_warning'])
            if r['id_scope'] == 'provisional record':
                self.assertIn('Provisional ID', r['count_warning'])

    def test_cited_total_requires_item_evidence(self):
        citations = read(n.BASE / 'lines.csv', c.POINTERS)
        n.verify_numeric_anchors(self.votes, citations)
        for database, identifier in (('GEO DataSets', 'GSE74975'), ('PubMed', '28595644')):
            v = next(
                r for r in self.votes if r['identifier'] == identifier and r['received'] not in ('U', '')
            )
            bad = [
                p
                for p in citations
                if p['identifier'] == identifier
                and (
                    p['origin'] == 'linked'
                    or p['pointer'] == 'sheet'
                    or (database == 'PubMed' and p['section'] == 'Title')
                )
            ]
            self.assertTrue(bad)
            for p in bad:
                with self.assertRaisesRegex(ValueError, 'item-level citation'):
                    n.verify_numeric_anchors([{**v, 'received_lines': p['line']}], citations)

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
