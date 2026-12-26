"""Protect the phase-specific criteria and their separation from the earlier ledger."""

from collections import Counter
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from catalog import catalog
import phases as p
import supplementary_review as sr


def form(codes, reader, when='2026-12-26T09:00:00Z'):
    return dict(
        case_id='H0001',
        reviewer=reader,
        position='1',
        sha256='0' * 64,
        submitted_utc=when,
        **dict(zip(p.FIELDS, codes)),
        **dict(zip(p.LINES, ['' if x == 'X' else '1' for x in codes])),
    )


class Rules(unittest.TestCase):
    def setUp(self):
        self.sample = dict(case_id='H0001', lines='4', sha256='0' * 64)
        self.start = sr.ref.read_time('2026-12-26T07:00:00Z')
        self.end = sr.ref.read_time('2026-12-26T12:00:00Z')

    def test_applicable_codes_and_lines(self):
        for design in ('I', 'B', 'V', 'O', 'U'):
            for a in 'XYNU':
                for b in 'XYNU':
                    r = form(design + a + b + 'D', 'AI-H1')
                    if (a != 'X') == (design in 'BV') and (b != 'X') == (design in 'BI'):
                        p.validate(r, self.sample, self.start, self.end)
                    else:
                        with self.assertRaisesRegex(ValueError, 'Phase codes'):
                            p.validate(r, self.sample, self.start, self.end)
        vote = form('IXYD', 'AI-H1')
        for change in (
            {'design_lines': ''},
            {'vaccine_lines': '2'},
            {'infection_lines': '5'},
            {'contribution_lines': '2|2'},
            {'infection': 'YY'},
            {'reviewer': 'H1'},
            {'position': '1', 'submitted_utc': '2026-12-26T04:00:00Z'},
            {'sha256': '1' * 64},
        ):
            with self.subTest(change=change), self.assertRaises(ValueError):
                p.validate(dict(vote, **change), self.sample, self.start, self.end)

    def test_context_does_not_establish_a_deposit_observation(self):
        vote = form('BYYD', 'AI-H1')
        locators = {
            '1': ('item', 'Deposit'),
            '2': ('linked', 'Article'),
            '3': ('item', 'Title'),
            '4': ('item', 'Publication type'),
        }
        p.check_support(dict(vote, design_lines='3|2'), locators)
        for field in ('vaccine', 'infection', 'contribution'):
            for text in ('2', '3', '2|3', '4'):
                with self.subTest(field=field, text=text), self.assertRaisesRegex(ValueError, 'substantive'):
                    p.check_support(dict(vote, **{field + '_lines': text}), locators)
        with self.assertRaisesRegex(ValueError, 'substantive'):
            p.check_support(dict(vote, design_lines='3|4'), locators)

    def test_each_event_requires_observed_repeats_and_direct_contribution(self):
        for code, expected in (
            ('IXYD', ('no', 'yes')),
            ('VYXD', ('yes', 'no')),
            ('BYUD', ('yes', 'no')),
            ('BUYD', ('no', 'yes')),
            ('BYYD', ('yes', 'yes')),
            ('BYYP', ('no', 'no')),
            ('BYYU', ('no', 'no')),
            ('BUUD', ('no', 'no')),
        ):
            a = form(code, 'AI-H1')
            self.assertEqual((p.positive(a, 'vaccine'), p.positive(a, 'infection')), expected)

    def test_third_reader_must_wait_and_adjudicate_only_differences(self):
        def replay(votes):
            return p.reconcile({'H0001': self.sample}, votes, self.start, self.end)

        a, b, j = [
            form(code, reader) for code, reader in (('BYYD', 'AI-H1'), ('BYUD', 'AI-H2'), ('IXYD', 'AI-H3'))
        ]
        self.assertEqual(p.encode(replay([a, b, j])['H0001']), 'IXYD')
        self.assertEqual(replay([a, b, j])['H0001']['differences'], ['infection'])
        for submissions in (
            [a, b],
            [a, b, b],
            [a],
            [a, dict(a, reviewer='AI-H2'), j],
            [dict(a, position='2'), b, j],
            [a, b, dict(j, submitted_utc='2026-12-26T08:59:00Z')],
        ):
            with self.assertRaises(ValueError):
                replay(submissions)

    def test_all_independent_barriers_limit_display(self):
        ok = dict(
            evidence='main',
            publication_check='no listed flag',
            earlier_pathway='infection',
            linked_registrations=[],
            registration_ids=[],
            earlier_confirmation=p.MAIN_SET,
            population_check=p.denominators.SAME,
            design='I',
            infection='Y',
            contribution='D',
            study_ids=['P0001'],
            notice_effect='',
            registration_check='no registration',
            reported_separately=[],
        )
        whole = dict(locator='catalog link')
        self.assertFalse(p.restrict(ok, whole))
        for update in (
            {'earlier_confirmation': p.HELD},
            {'population_check': 'mixed population'},
            {'design': 'B'},
            {'infection': 'U'},
            {'contribution': 'P'},
            {'publication_check': 'suspended'},
            {'publication_check': 'notice'},
            {'publication_check': 'check correction'},
            {'notice_effect': 'unresolved'},
            {'study_ids': []},
            {'study_ids': ['P0001', 'P0002']},
            {'registration_check': 'registration conflict'},
            {'registration_check': 'partial match'},
            {'reported_separately': ['NCT10000001']},
            {'registration_ids': ['1', '2']},
            {'linked_registrations': ['1', '2']},
        ):
            with self.subTest(update=update):
                self.assertTrue(p.restrict(dict(ok, **update), whole))
        self.assertFalse(
            p.restrict(dict(ok, notice_effect='administrative', publication_check='check correction'), whole)
        )


class RealReadings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = catalog()
        state = sr.sources.verify(cls.d, sr.screening.reconcile(cls.d)[0])
        cls.extra, _ = sr.published(cls.d, state)
        cls.cases = p.files(cls.d, state, cls.extra)
        cls.answers, cls.votes = p.frozen(cls.cases)
        cls.mentions = state['integrity']['mentions']
        cls.rows = p.link_rows(cls.d, cls.cases, cls.answers, cls.extra, cls.mentions)
        cls.primary = [r for r in cls.rows if r['evidence'] == 'main']
        cls.held = [r for r in cls.primary if r['conservative'] == 'no']
        cls.keep = p.supported(cls.rows)

    def test_main_and_external_coverage(self):
        self.assertEqual(len(self.primary), 171)
        self.assertEqual(len(self.rows), len({p.key(r) for r in self.cases.values()}))
        self.assertTrue(all(r['triggers'] for r in self.rows))
        self.assertEqual(len(self.votes), 2 * len(self.rows) + sum(bool(r['differences']) for r in self.rows))
        self.assertEqual(
            set(r['file_id'] for r in self.rows if r['file_id']),
            {r['file_id'] for r in self.extra if sr.signed_codes(r) & set('IBY')},
        )
        self.assertEqual(sum(r['evidence'] == 'main' and bool(r['file_id']) for r in self.rows), 26)
        self.assertEqual(sum(r['evidence'] == 'external' for r in self.rows), 6)
        self.assertNotEqual(p.sequence('H1', self.cases), p.sequence('H2', self.cases))
        self.assertEqual(
            Counter(r['earlier_pathway'] for r in self.primary if r['earlier_confirmation'] == p.MAIN_SET),
            {'infection': 90, 'vaccine_then_infection': 20},
        )

    def test_filters_reconcile_to_prior_comparison(self):
        flow = p.flow(self.primary)
        self.assertEqual([r[1] for r in flow[:2]], [110, 78])
        self.assertEqual(flow[-1][1], len(self.keep))
        self.assertGreater(len(self.keep), 0)
        self.assertEqual(len(self.held) + len(self.keep), len(self.primary))
        self.assertTrue(all(r['first_barrier'] == r['all_barriers'][0] for r in self.held))
        self.assertTrue(
            all(
                r['study_link'] in (p.LINKED, p.PROVISIONAL)
                and len(r['study_ids']) == 1
                and not r['all_barriers']
                and r['infection_support'] == 'yes'
                and r['population_check'] == p.denominators.SAME
                and r['earlier_pathway'] == p.MAIN[r['design']]
                for r in self.keep
            )
        )
        key = {r['identifier']: r for r in self.primary}
        self.assertIn('registration conflict', key['35759279']['all_barriers'])
        self.assertIn('registration conflict', key['NCT01971255']['all_barriers'])
        self.assertEqual(key['NCT01971255']['conflicting_ids'], ['P0016'])
        self.assertEqual(key['NCT01971255']['study_ids'], ['P0015'])
        self.assertTrue(p.registration('2018-004015-49'))
        self.assertTrue(p.registration('2024-100025-12-00'))
        self.assertFalse(p.registration('GSE73072'))
        self.assertIn('separate registration', key['38193710']['all_barriers'])
        self.assertIn('multiple or missing POLIS IDs', key['42387215']['all_barriers'])
        self.assertIn('ambiguous registration', key['E-MTAB-13038']['all_barriers'])

    def test_additional_sensitivity_is_a_strict_subset(self):
        self.assertEqual(len(self.keep), 55)
        matched = [r for r in self.rows if r['exclude_multi_registration'] == 'yes']
        self.assertEqual(matched, [r for r in self.keep if len(r['linked_registrations']) <= 1])
        linked = [r for r in matched if r['study_link'] == p.LINKED]
        self.assertEqual((len(matched), len(linked), len({r['study_ids'][0] for r in linked})), (51, 36, 22))
        for r in self.keep:
            if r['exclude_multi_registration'] == 'no':
                self.assertEqual(len(r['registration_ids']), 1)
                self.assertIn(r['registration_ids'][0], r['linked_registrations'])
        self.assertTrue(
            all(not r['exclude_multi_registration'] for r in self.rows if r['evidence'] != 'main')
        )

    def test_new_bibliographic_support_cannot_rescue_a_main_decision(self):
        by_key = {r['file_id']: r for r in self.rows if r['file_id']}
        for key in ('E0009', 'E0417', 'E0019', 'E0526'):
            row = by_key[key]
            self.assertIn(row['main_status'], ('exclude', 'unavailable'))
            self.assertNotEqual(row['conservative'], 'yes')
            self.assertFalse(row['additional_support'])
        for item in self.rows:
            if item['additional_support']:
                self.assertFalse(item['main_status'] or item['conservative'])
        self.assertTrue(all(r['evidence'] == 'main' for r in self.keep))

    def test_shared_evidence_and_comparison_mentions_stay_separate(self):
        lookup = {r['case_id']: r for r in self.rows}
        self.assertEqual(lookup['H0072']['same_text_as'], ['H0124'])
        self.assertEqual(lookup['H0124']['same_text_as'], ['H0072'])
        self.assertEqual(lookup['H0055']['publication_registries'], ['NCT01971255'])
        for r in self.rows:
            if r['database'] == 'PubMed':
                self.assertEqual(r['publication_registries'], self.mentions.get(r['identifier'], []))
        self.assertEqual(lookup['H0002']['publication_registries'], ['NCT05523089'])
        for name in ('H0046', 'H0117'):
            self.assertIn('P0096', lookup[name]['possible_links'])
            self.assertEqual(lookup[name]['conservative'], 'yes')
        self.assertTrue({'P0014', 'P0096'}.issubset(lookup['H0055']['possible_links']))
        self.assertEqual(len({self.cases[r['case_id']]['sha256'] for r in self.keep}), 54)
        self.assertEqual(sum(r['repeat_count_available'] == 'yes' for r in self.keep), 11)
        self.assertFalse(any(r['repeat_count_available'] == 'yes' for r in self.keep if r['design'] == 'B'))

    def test_agreement_and_published_location(self):
        self.assertEqual(len(p.compare(self.rows)), 6)
        for label, count, match, mismatch, k in p.compare(self.rows):
            self.assertEqual(match + mismatch, count)
            self.assertLessEqual(count, len(self.rows))
        for file, value in p.products(self.rows, self.votes).items():
            self.assertEqual((ROOT / file).read_text(encoding='utf-8'), value)


if __name__ == '__main__':
    unittest.main()
