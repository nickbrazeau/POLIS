"""The public evidence index can be recomputed without private files or live services."""

from collections import Counter, defaultdict
from datetime import date
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from catalog import catalog
import record_index as ri
import review_report as report
import review_results as review
import screening as s


class PublicRecordReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = catalog()
        cls.rows = cls.data['assessments']
        cls.all_keys = {s.record_key(r) for r in cls.rows}
        cls.files = cls.data['assessment_files']
        cls.forms = review.read(review.FOLDER / 'readings.csv', review.ENTRY)
        cls.when = date.fromisoformat(cls.data['snapshot']['reviewed_utc'])

    def test_exact_complete_two_round_archive(self):
        queued = {s.record_key(r) for r in self.data['title_screen'] if r['result'] == 'advance'}
        self.assertEqual(queued, self.all_keys)
        self.assertEqual(Counter(r['round'] for r in self.rows), {'1': 897, '2': 591})
        self.assertEqual(len(self.files), len(queued))
        self.assertEqual(len(self.forms), 2 * len(queued) + sum(bool(r['settle']) for r in self.rows))
        self.assertEqual(
            Counter(r['task'] for r in self.forms)['eligibility'],
            sum(r['adjudication'] == 'eligibility' for r in self.rows),
        )
        self.assertFalse(any('quote' in r or 'why' in r or 'parent' in r or 'times' in r for r in self.forms))
        gaps = Counter(r[field] for r in self.files for field in ('seat_1', 'seat_2'))
        self.assertEqual(
            gaps,
            {
                'retained': 1091,
                'recheck': 25,
                'safeguard': 82,
                'no answer': 12,
                'interrupted': 584,
                'second round': 1182,
            },
        )
        roles = Counter(r['reviewer'] for r in self.forms)
        self.assertEqual((roles['AI-R1'], roles['AI-R2']), (825, 1060))
        for k in ('safeguard', 'no answer', 'recheck', 'interrupted'):
            affected = [r for r in self.files if k in (r['seat_1'], r['seat_2'])]
            self.assertTrue(affected)
            self.assertTrue(all(r['round'] == '1' for r in affected))

    def test_every_eligible_source_has_an_address_and_units_stay_distinct(self):
        entries = self.data['record_index']
        index = {r['polis_id']: r for r in entries}
        self.assertEqual(len(index), len(entries))
        counts = Counter()
        for r in self.rows:
            self.assertTrue(set(r['study_ids'] + r['related_ids']) <= index.keys())
            self.assertFalse(set(r['study_ids']) & set(r['related_ids']))
            if r['outcome'] == 'include':
                self.assertTrue(r['study_ids'])
            if r['relationship'] == ri.ADDED:
                self.assertEqual(len(r['study_ids']), 1)
                self.assertEqual(r['outcome'], 'include')
            counts.update(r['study_ids'])
        self.assertEqual(
            {pid: counts[pid] for pid in index}, {pid: r['source_records'] for pid, r in index.items()}
        )
        self.assertTrue(all(r['source_records'] == 1 for r in entries if r['type'] == ri.ADDED))
        self.assertTrue(any(len(r['study_ids']) > 1 for r in self.rows))
        self.assertEqual(
            {r['polis_id'] for r in self.data['studies']},
            {k for k, r in index.items() if r['type'] == 'catalog entry'},
        )

    def test_provisional_and_conflicting_links_cannot_be_treated_as_confirmed(self):
        links = {s.record_key(r): r for r in self.rows}
        abstract = links['PubMed Central', 'PMC6810285']
        self.assertEqual(abstract['study_ids'], ['P0043'])
        self.assertIn('Provisional report link', abstract['locator'])
        registration = links['ClinicalTrials.gov', 'NCT01971255']
        self.assertIn('P0015 catalog citation, registration linked', registration['locator'])
        self.assertIn('registration conflict', registration['locator'])
        self.assertIn('P0016', registration['locator'])

    def test_citations_do_not_propagate_conflicts_or_report_level_totals(self):
        reviewed = {s.record_key(r): r for r in self.rows}
        for r in self.data['registrations']:
            k = s.record_key(r)
            if r['relationship'] == 'Linked' or k not in reviewed:
                continue
            row = reviewed[k]
            self.assertIn(r['polis_id'], row['citation_only_ids'])
            self.assertNotIn(r['polis_id'], row['study_ids'] + row['related_ids'])
        self.assertEqual(reviewed['ClinicalTrials.gov','NCT03999554']['study_ids'], ['P0100'])
        self.assertEqual(reviewed['ClinicalTrials.gov','NCT01971255']['study_ids'], ['P0015'])
        self.assertNotIn('P0043', reviewed['PubMed','36350017']['related_ids'])
        for pmid in ('231094', '34174187'):
            paper = reviewed['PubMed', pmid]
            self.assertTrue(paper['count_note'])
            self.assertFalse(paper['exposed'] or paper['measured'])
            self.assertEqual(paper['outcome'], 'include')
        multi = reviewed['PubMed','34174187']
        self.assertEqual(multi['registrations'], 'NCT01910519')
        self.assertEqual(multi['accessions'], 'GSE102012')
        self.assertIn('NCT02154061', multi['report_only_refs'])
        self.assertNotIn('P0101', reviewed['ClinicalTrials.gov','NCT02154061']['related_ids'])

    def test_directional_publication_links_do_not_imply_shared_participants(self):
        edges = ri.publication_links(self.data, self.rows)
        self.assertEqual(len(edges), 306)
        keys = {(r['database'], r['identifier'], r['relation'], r['pmid']) for r in edges}
        self.assertEqual(len(keys), len(edges))
        reviewed = {s.record_key(r):r for r in self.rows}
        report = reviewed['PubMed','31491384']
        for accession in ('GSE120717', 'GSE120718'):
            self.assertIn(('GEO DataSets', accession, 'GEO citation', '31491384'), keys)
            deposit = reviewed['GEO DataSets', accession]
            self.assertIn('31491384', deposit['cites_publications'])
            self.assertIn(accession, report['cited_by_sources'])
            self.assertFalse(set(report['study_ids']) & set(deposit['related_ids']+deposit['study_ids']))

    def test_shortlist_references_are_explicit_and_not_transitive(self):
        original = {r['pmid']: r for r in self.data['shortlist']}
        linked = {r['pmid']: r for r in self.data['reading_list']}
        for pmid, pid in ri.FOCUS.items():
            r = original[pmid]
            self.assertEqual(r['study_ids'], [])
            self.assertEqual(linked[pmid]['study_ids'], [pid])
            keys = {s.record_key(r) for r in self.rows if pid in r['study_ids']}
            self.assertEqual(
                keys, {('PubMed', pmid), ('GEO DataSets', r['accession']), ('ClinicalTrials.gov', r['trial'])}
            )
        bad = dict(self.data, shortlist=[r for r in original.values() if r['pmid'] not in ri.FOCUS])
        with self.assertRaisesRegex(ValueError, 'Incomplete focused'):
            list(ri.assignments(bad, self.rows))

    def test_citations_reject_redirects_wrong_dates_and_long_titles(self):
        rows = review.read(review.FOLDER / 'citations.csv', ri.CITATION)
        record = next(r for r in rows if r['database'] == 'PubMed' and r['doi'])
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for patch in (
                {'doi': '10.0000/other'},
                {'captured_utc': '2099-01-01T01:01:01Z'},
                {'short_title': 'word ' * 21 + 'word'},
                {'captured_utc': '2026-12-26'},
            ):
                with self.subTest(patch=patch), self.assertRaises(ValueError):
                    (folder / 'citations.csv').write_text(s.as_csv(ri.CITATION, [dict(record, **patch)]))
                    ri.read_citations(folder, {s.record_key(record)}, self.when)
        self.assertTrue(all(len(r['short_title'].split()) <= 21 for r in rows))

    def test_follow_up_is_exhaustive_and_facts_stay_withdrawn(self):
        open_keys = set()
        for r in self.rows:
            if (
                r['active'] != 'yes'
                or r['outcome'] in ('unclear', 'unavailable')
                or r['extraction'] in ('withheld', 'inconsistent')
            ):
                open_keys.add(s.record_key(r))
                self.assertFalse(any(r[k] for k in review.FACTS))
        questions = list(report.follow_up(self.rows))
        self.assertEqual(open_keys, {s.record_key(r) for r in questions})
        self.assertEqual(len(questions), len(open_keys))
        self.assertTrue(all(r['next_check'] for r in questions))

    def test_shared_identifiers_are_direct_and_withdrawn_evidence_does_not_spread(self):
        links = defaultdict(set)
        for r in report.connected(self.rows):
            links[s.record_key(r)].update(r['other_ids'])
        for r in self.rows:
            self.assertEqual(set(r['related_ids']), links[s.record_key(r)])

        def source(identifier, terms, active='yes'):
            return dict(
                database='PubMed',
                identifier=identifier,
                url='https://example.org',
                study_ids=['P' + identifier],
                active=active,
                outcome='include',
                registrations=terms,
                accessions='',
            )

        rows = [
            source('1', 'NCT00000001'),
            source('2', 'NCT00000001|NCT00000002'),
            source('3', 'NCT00000002'),
            source('4', 'NCT00000001', 'no'),
        ]
        self.assertEqual([r['other_ids'] for r in report.connected(rows) if r['identifier'] == '1'], [['P2']])

    def test_changed_historical_mapping_is_rejected(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'citations.csv').write_bytes((review.FOLDER / 'citations.csv').read_bytes())
            mappings = review.read(review.FOLDER / 'records.csv', ri.MAPPING)
            mappings[0]['study_ids'] = 'P9999'
            (folder / 'records.csv').write_text(s.as_csv(ri.MAPPING, mappings))
            with self.assertRaisesRegex(ValueError, 'frozen assignments'):
                ri.released(self.data, self.rows, folder)

    def test_reopened_second_round_goes_back_to_the_active_worksheet(self):
        key = ('ClinicalTrials.gov', 'NCT00306995')
        retained, _, event = s.reopen(self.data, key, 'full', 'QA', 'Verify the evidence', self.when)
        pending = {**self.data, 'decisions': retained}
        self.assertEqual(event['review_status']['stages']['later'], 0)
        self.assertGreaterEqual(event['review_status']['workload']['full']['readings'], 2)
        self.assertIn(key, s.open_records(pending))
        self.assertIn(key, {s.record_key(r) for r in s.worksheet(pending, 'QA')})
        rows, _ = review.published(pending)
        old = next(r for r in rows if s.record_key(r) == key)
        self.assertEqual((old['active'], old['extraction']), ('no', 'superseded'))
        self.assertFalse(any(old[k] for k in review.FACTS))

    def test_unused_agent_cannot_supply_a_replacement_vote(self):
        votes = list(self.data['decisions'])
        slot = next(i for i, v in enumerate(votes) if v['reviewer'] == 'AI-J1')
        votes[slot] = dict(votes[slot], reviewer='AI-E3')
        altered = {**self.data, 'decisions': votes}
        with self.assertRaisesRegex(ValueError, 'altered agent vote'):
            review.published(altered)

    def test_missing_or_repeated_archive_key_is_rejected(self):
        for missing in [self.files[1:], self.files + [self.files[0]]]:
            with self.assertRaisesRegex(ValueError, 'per advanced title'):
                review.reconcile(self.data, missing, self.forms)


if __name__ == '__main__':
    unittest.main()
