"""Regression tests for the bibliographic assessment and protection of earlier evidence."""

from collections import Counter
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import supplementary_review as sr
from reference_review import read_time


class Supplement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        cls.state = sr.sources.verify(cls.d, sr.screening.reconcile(cls.d)[0])
        cls.rows, cls.batches = sr.published(cls.d, cls.state)
        cls.lookup = {r['pmid'] or r['doi']: r for r in cls.rows}
        cls.eligible = [r for r in cls.rows if r['polis_id']]
        cls.votes = sr.b.rows(sr.BASE / 'readings.csv', sr.ref.READINGS)
        cls.lock = json.loads((sr.BASE / 'freeze.json').read_text(encoding='utf-8'))
        cls.start = read_time(cls.state['assignment']['assigned_utc'])
        cls.end = read_time(cls.lock['frozen_utc'])

    def test_membership_and_totals(self):
        self.assertEqual(len(self.lookup), 11409)
        self.assertEqual(len(self.rows), len(self.lookup))
        self.assertEqual(len(self.batches), 23)
        self.assertEqual([r['files'] for r in self.batches], [442] * 22 + [425])
        self.assertEqual(sum(x['readings'] for x in self.batches), len(self.votes))
        self.assertEqual(
            len(self.votes),
            2 * 10149 + sum(r['difference'] != 'none' for r in self.rows if r['category'] == 'pair'),
        )
        self.assertEqual(
            sum(x['eligibility_differences'] for x in self.batches),
            sum(r['difference'] == 'eligibility' for r in self.rows if r['category'] == 'pair'),
        )
        self.assertEqual(
            sum(x['reason_differences'] for x in self.batches),
            sum(r['difference'] == 'reason or pathway' for r in self.rows if r['category'] == 'pair'),
        )
        self.assertEqual(
            set(r['file_id'] for r in self.rows if r['file_id']),
            set(self.state['files']) | set(self.state['reference']['files']),
        )
        self.assertTrue(all(r['queries'] or r['sources'] for r in self.rows))

    def test_no_rescreening_or_changes_to_main(self):
        prior = [r for r in self.rows if r['category'] == 'main']
        self.assertFalse(any(r['polis_id'] or r['report_id'] for r in prior))
        self.assertEqual(
            Counter(r['comparison'] for r in prior),
            {'': 768, 'agreement': 43, 'different decisions': 76, 'not comparable': 30},
        )
        findings = [r for r in prior if r['decision'] == 'eligible' and r['main_status'] != 'include']
        self.assertEqual(
            {r['identifier'] for r in findings}, {'2353803', '19368793', '30055573', 'PMC6810285'}
        )
        self.assertEqual({r['file_id'] for r in findings}, {'E0417', 'E0019', 'E0009', 'E0526'})
        self.assertEqual(self.lookup['30055573']['prior_decision'], 'exclude')
        self.assertEqual(self.lookup['10.1093/ofid/ofz360.2425']['main_status'], 'unavailable')
        self.assertTrue(all(r['material'] and r['use'] == 'earlier review' for r in findings))
        self.assertFalse(any(r['file_id'] and not r['first_lines'] for r in self.rows))
        self.assertEqual(len([v for v in prior if v['stage'] == 'screen']), 344)

    def test_frozen_panel_preserved(self):
        earlier = sr.original(self.state['reference'])
        self.assertEqual(len(earlier), 492)
        for r in self.rows:
            if r['reference'] in earlier:
                self.assertEqual(earlier[r['reference']], {k: r[k] for k in sr.OPINIONS})
        self.assertEqual(
            Counter(r['decision'] for r in self.rows if r['category'] == 'panel'),
            {'eligible': 66, 'exclude': 108, 'unclear': 169},
        )
        self.assertEqual(len([r for r in self.eligible if not r['pmid']]), 1)

    def test_eligibility_does_not_remove_publication_holds(self):
        held = self.lookup['38823176']
        self.assertEqual(
            (held['decision'], held['publication_status'], held['use'], held['polis_id']),
            ('eligible', 'suspended', 'suspend reuse', ''),
        )
        self.assertIn('RetractionIn 42896313', held['related_notices'])
        self.assertTrue(all(r['publication_status'] not in sr.INVALID for r in self.eligible))
        self.assertTrue(all(r['decision'] == 'eligible' and r['category'] != 'main' for r in self.eligible))
        self.assertTrue(
            all(r['first_lines'] and r['second_lines'] and r['material'] == 'abstract' for r in self.eligible)
        )
        self.assertIn('ErratumIn 26107633', self.lookup['26053679']['related_notices'])
        for pmid in ('38798684', '39041887'):
            self.assertEqual(self.lookup[pmid]['publication_status'], 'check version')
        self.assertNotEqual(self.lookup['38798684']['polis_id'], self.lookup['39041887']['polis_id'])

    def test_all_main_effects_and_individual_suspensions_survive(self):
        prior = sr.sources.status.strongest(self.d['publication_effects'])
        overlapping = set(prior) & set(self.lookup)
        self.assertEqual(len(overlapping), 15)
        for k in overlapping:
            row = self.lookup[k]
            self.assertEqual(
                (row['notice_pmid'], row['notice_url'], row['notice_effect'], row['notice_action']),
                tuple(prior[k][f] for f in ('notice_pmid', 'url', 'effect', 'action')),
            )
        addresses = {r['polis_id']: r for r in sr.address_book(self.d, self.rows)}
        self.assertEqual(addresses['P0348']['suspended_pmids'], ['21151563'])
        self.assertEqual(addresses['P0348']['publication_status'], ['suspended'])
        self.assertEqual(addresses['P0348']['address_status'], 'current')

    def test_two_notices_on_one_paper_including_unilateral_notice(self):
        item = sr.sources.status

        def link(a, field, b):
            return dict(pmid=a, relationship=field, other_pmid=b)

        links = [
            link('11', 'ErratumIn', '12'),
            link('12', 'ErratumFor', '11'),
            link('13', 'ErratumFor', '11'),
            link('15', 'ExpressionOfConcernFor', '11'),
            link('21', 'UpdateOf', '11'),
            link('24', 'CorrectedandRepublishedFrom', '25'),
        ]
        labels = {
            '11': {'ErratumIn', 'ExpressionOfConcernIn'},
            '16': {'Retracted Publication'},
            '24': {'CorrectedandRepublishedFrom'},
        }
        self.assertEqual(
            item.notice_pairs({'11', '16', '24'}, links, labels),
            {
                ('11', '12'): False,
                ('11', '13'): False,
                ('11', '15'): True,
                ('16', ''): True,
                ('24', '25'): False,
            },
        )
        rows = [
            dict(pmid='11', notice_pmid='12', effect='unresolved', action='Editorial.'),
            dict(pmid='11', notice_pmid='15', effect='suspend', action='Hold.'),
        ]
        record = item.strongest(rows)['11']
        self.assertEqual(record['effect'], 'suspend')
        self.assertIn('Editorial.', record['action'])
        self.assertIn('Hold.', record['action'])

    def test_notice_assessments_and_versions(self):
        self.assertEqual(self.lookup['26053679']['notice_effect'], 'administrative')
        self.assertEqual(self.lookup['27129425']['notice_effect'], 'analysis')
        self.assertEqual(self.lookup['35342923']['notice_effect'], 'editorial')
        self.assertEqual(self.lookup['38823176']['notice_effect'], 'suspend')
        self.assertEqual(self.lookup['15534165']['notice_effect'], 'administrative')
        self.assertEqual(self.lookup['21672004']['notice_effect'], 'unresolved')
        self.assertEqual(self.lookup['23591775']['notice_effect'], 'analysis')
        self.assertEqual(self.lookup['23591775']['notice_position'], '2')
        self.assertIn('visit', self.lookup['23591775']['notice_action'])
        self.assertIn('replacement table', self.lookup['23591775']['notice_action'])
        self.assertIn(
            'ErratumIn at position 2 without a linked PMID', self.lookup['23591775']['related_notices']
        )
        self.assertEqual(sum(r['notice_effect'] == 'unresolved' for r in self.eligible), 4)
        self.assertEqual(
            sum(
                bool(r['publication_registries'])
                for r in self.rows
                if r['category'] == 'main' and not r['reference']
            ),
            131,
        )
        self.assertEqual(self.lookup['38798684']['other_versions'], ['39041887'])
        self.assertEqual(self.lookup['39041887']['other_versions'], ['38798684'])
        rows = [dict(r) for r in self.rows]
        article = next(r for r in rows if r['pmid'] == '26053679')
        article['publication_status'] = 'no listed flag'
        with self.assertRaisesRegex(ValueError, 'alert'):
            sr.annotate_notices(rows, self.state, sr.BASE)

    def test_reopened_record_keeps_its_earlier_reference_without_a_new_id(self):
        key = '30055573'
        items = dict(self.state['items'])
        items[key] = dict(items[key], main_status='unreviewed')
        answers = {r['file_id']: {k: r[k] for k in sr.OPINIONS} for r in self.rows if r['category'] == 'pair'}
        found = next(
            r for r in sr.combine(self.d, dict(self.state, items=items), answers) if r['pmid'] == key
        )
        self.assertEqual(
            (found['prior_decision'], found['comparison'], found['polis_id']),
            ('pending', 'not comparable', ''),
        )

    def test_strictly_supplementary_addresses(self):
        book = sr.address_book(self.d, self.rows)
        main = {r['polis_id'] for r in self.d['record_index']}
        self.assertEqual(len(main), 742)
        self.assertEqual(len(book), len(main) + len(self.eligible))
        self.assertEqual(len(book), len(set(r['polis_id'] for r in book)))
        self.assertEqual(
            [r['polis_id'] for r in book if r['review'] == 'supplementary'],
            [f'P{i:04d}' for i in range(744, 744 + len(self.eligible))],
        )
        self.assertFalse(
            any(
                r['included'] or r['address_status'] != 'provisional'
                for r in book
                if r['review'] == 'supplementary'
            )
        )
        self.assertFalse(any(r['main_ids'] or r['polis_id'] in r['possible_links'] for r in self.eligible))
        self.assertTrue(any(r['possible_links'] for r in self.eligible))
        self.assertTrue(all(r['registries'] for r in self.eligible if r['possible_links']))
        self.assertEqual(len(sr.display(self.rows)['additional_comparison']), 149)
        self.assertEqual(len(sr.display(self.rows)['additional_publications']), len(self.eligible))

    def test_directory_must_preserve_intermediate_edition_too(self):
        base = sr.register()
        one = dict(polis_id='P1217', pmid='91', doi='', file_id='V1')
        two = dict(polis_id='P1218', pmid='92', doi='', file_id='V2')
        with TemporaryDirectory() as temp:
            prior = Path(temp) / '2027-01-01.9/supplementary'
            latest = Path(temp) / '2027-01-01.10/supplementary'

            def write(dest, tail):
                dest.mkdir(parents=True, exist_ok=True)
                (dest / 'addresses.csv').write_text(
                    sr.screening.as_csv(sr.ADDRESSES, base + tail), encoding='utf8'
                )

            write(prior, [one])
            write(latest, [one, two])
            self.assertEqual(sr.register(latest), base + [one, two])
            write(latest, [dict(two, polis_id='P1217')])
            with self.assertRaisesRegex(ValueError, 'previous supplementary'):
                sr.register(latest)

    def test_retired_addresses_stay_reserved_and_new_addresses_append(self):
        earlier = sorted(self.eligible, key=lambda r: r['polis_id'])[:2]
        reserved = [{k: r[k] for k in sr.ADDRESSES} for r in earlier]
        changed = [
            dict(earlier[0], use='suspend reuse', publication_status='suspended', possible_links=[]),
            dict(earlier[1], possible_links=[]),
            dict(earlier[1], pmid='999991', doi='', file_id='A0001', possible_links=[]),
        ]
        result = sr.allocate(self.d, changed, reserved)
        self.assertEqual(result[:2], reserved)
        self.assertEqual([r['polis_id'] for r in changed], ['', 'P0745', 'P0746'])
        self.assertEqual(changed[0]['reserved_id'], 'P0744')
        self.assertEqual(result[2]['pmid'], '999991')
        page = {r['polis_id']: r for r in sr.address_book(self.d, changed)}
        self.assertEqual(page['P0744']['address_status'], 'reserved')
        self.assertEqual(page['P0744']['suspended_pmids'], [changed[0]['pmid']])
        with self.assertRaisesRegex(ValueError, 'changed publication keys'):
            sr.allocate(self.d, [dict(earlier[1], file_id='new')], reserved)
        with self.assertRaisesRegex(ValueError, 'reused supplementary'):
            sr.allocate(self.d, changed, reserved + reserved)

    def test_trial_link_uses_an_index_mention_in_either_direction(self):
        d = dict(registrations=[], assessments=[])
        base = dict(publication_status='no listed flag', registries=['NCT12345678'])
        rows = [
            dict(base, main_ids=['P0002'], polis_id='', main_status='include'),
            dict(base, main_ids=[], polis_id='P0744', main_status=''),
        ]
        sr.trial_links(d, rows)
        self.assertEqual(rows[0]['possible_links'], ['P0744'])
        self.assertEqual(rows[1]['possible_links'], ['P0002'])
        for edits in [dict(main_status='exclude'), dict(publication_status='suspended')]:
            with self.subTest(edits=edits):
                trial = [dict(rows[0], **edits), rows[1]]
                sr.trial_links(d, trial)
                self.assertEqual(trial[1]['possible_links'], [])
        for row in self.rows:
            self.assertEqual(
                set(row['registries']),
                set(row['publication_registries']) | set(row['assessment_registrations']),
            )

    def test_repeat_and_line_boundaries(self):
        item = next(r for r in self.votes if r['code'] == 'V')
        f = self.state['files'][item['report_id']]
        locations = sr.ref.evidence_locations(self.state['lines'])[item['report_id']]
        for edit in (
            {'lines': '1|1'},
            {'repeat_lines': ''},
            {'repeat_lines': str(int(f['line_count']) + 1)},
            {'reviewer': 'AI-V00A'},
            {'sha256': 'f' * 64},
            {'code': 'A'},
            {'submitted_utc': '2020-12-25T00:00:00Z'},
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                sr.validate_vote(dict(item, **edit), f, self.start, self.end, locations)
        with self.assertRaisesRegex(ValueError, 'without an abstract'):
            sr.validate_vote(item, dict(f, material='title'), self.start, self.end, locations)
        with self.assertRaisesRegex(ValueError, 'Empty file'):
            sr.validate_vote(
                dict(item, code='P', repeat_lines=''),
                dict(f, material='none'),
                self.start,
                self.end,
                locations,
            )

    def test_eligible_needs_each_substantive_citation_set(self):
        item = next(r for r in self.votes if r['code'] == 'V')
        f = dict(self.state['files'][item['report_id']], line_count='4')
        locations = {'1': 'Title', '2': 'Publication type', '3': 'Abstract sentence 1', '4': 'Availability'}
        for a, b in [('2', '2'), ('2', '3'), ('3', '2'), ('3', '1'), ('4', '3'), ('3', '4')]:
            with self.subTest(a=a, b=b), self.assertRaisesRegex(ValueError, 'substantive'):
                sr.validate_vote(dict(item, lines=a, repeat_lines=b), f, self.start, self.end, locations)
        for a, b in [('3', '3'), ('1', '3'), ('2|3', '3')]:
            sr.validate_vote(dict(item, lines=a, repeat_lines=b), f, self.start, self.end, locations)

    def test_missing_source_abstract_is_separate_from_selection(self):
        subset = [r for r in self.rows if r['abstract_evidence']]
        self.assertEqual(
            Counter(r['abstract_evidence'] for r in subset),
            {
                'excerpt selected': 8093,
                'no source abstract': 338,
                'no sentence selected': 1515,
            },
        )
        self.assertTrue(all(r['category'] == 'pair' and not r['reference'] for r in subset))
        self.assertTrue(all(r['material'] == 'abstract' for r in subset if r['decision'] == 'eligible'))
        self.assertEqual(
            Counter(r['material'] for r in subset), {'abstract': 8093, 'type': 854, 'title': 997, 'none': 2}
        )

    def test_missing_or_premature_judgment(self):
        batch = 'V01'
        ks = self.state['batches'][batch]
        state = dict(self.state, batches={batch: ks}, files={k: self.state['files'][k] for k in ks})
        votes = [r for r in self.votes if r['reviewer'].startswith('AI-V01')]
        judge = next(x for x in votes if x['reviewer'] == 'AI-V01J')

        def run(sub):
            sr.reconcile(state, sub, self.end)

        run(votes)
        for sub, reason in [
            (votes + [votes[0]], 'repeated reading'),
            ([x for x in votes if x is not judge], 'adjudication coverage'),
            (
                [dict(x, submitted_utc=self.start.isoformat()) if x is judge else x for x in votes],
                'Premature',
            ),
            ([dict(votes[0], position='0')] + votes[1:], 'reading order'),
            (votes[1:], 'paired reading'),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                run(sub)

    def test_agreed_class_and_no_consensus_overwrite(self):
        base = dict(
            report_id='U00001', code='A', lines='1', repeat_lines='', submitted_utc=self.end.isoformat()
        )
        second = dict(base, code='R')
        with self.assertRaisesRegex(ValueError, 'agreed'):
            sr.resolve('U00001', base, second, dict(base, code='P'))
        with self.assertRaisesRegex(ValueError, 'coverage'):
            sr.resolve('U00001', base, base, base)
        with self.assertRaisesRegex(ValueError, 'prior agreement'):
            sr.resolve('U00001', base, dict(base, code='V'), dict(base, code='Y'))
        self.assertEqual(
            sr.resolve('U00001', dict(base, code='B'), dict(base, code='V'), dict(base, code='Y'))[
                'decision'
            ],
            'eligible',
        )

    def test_replay_rejects_altered_assignment_or_guidance(self):
        with TemporaryDirectory() as path:
            folder = Path(path)
            (folder / 'readings.csv').write_bytes((sr.BASE / 'readings.csv').read_bytes())
            for field in ('assignment_sha256', 'guidance_sha256', 'readings_sha256', 'readings', 'pairs'):
                lock = deepcopy(self.lock)
                lock[field] = None
                (folder / 'freeze.json').write_text(json.dumps(lock), encoding='utf-8')
                with self.subTest(field=field), self.assertRaises(ValueError):
                    sr.frozen(self.state, folder)


if __name__ == '__main__':
    unittest.main()
