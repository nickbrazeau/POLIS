"""AI reviewers: answer checks, the title rule and how votes count. All evidence text here is synthetic."""

from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import agent_review as review
from catalog import catalog
import evidence
import screening as s
import title_screen as titles

D = catalog()
QUEUE = {s.record_key(r): r for r in s.reconcile(D, [])[0]}
TODAY = D['snapshot']['reviewed_utc']
FILE = '''RECORD PubMed 1
Source: https://pubmed.ncbi.nlm.nih.gov/1/
Title: Invented trial of a challenge virus
Evidence level: full text

[P1] Abstract: Twelve invented adults were inoculated with an H3N2 virus.

[P2] Methods › Blood: Samples were drawn on day −1, day 2 and day 28 from every volunteer.

They were frozen.

[P3] Results: Expression rose in all twelve.
'''


def answer(**changes):
    row = dict(
        key='pubmed-1',
        decision='include',
        reason='',
        duplicate_of='',
        pathway='infection',
        virus='H3N2',
        strain='Invented H3N2',
        wild_type='not_stated',
        vaccine='',
        assignment='single_group',
        exposed=12,
        measured=12,
        repeated='yes',
        visits=3,
        times='day -1 to day 28',
        measures=['transcriptome'],
        profile_repeated='yes',
        specimens=['blood'],
        registrations=[],
        accessions=[],
        data_access='not_stated',
        parent='',
        evidence=[
            dict(passage='P1', quote='adults were inoculated with an H3N2 virus'),
            dict(passage='P2', quote='drawn on day -1, day 2 and day 28'),
        ],
        why='Volunteers received the virus and gave blood three times.',
    )
    return {**row, **changes}


def vote(key, code, decision='include', stage='full', role='reviewer', **more):
    row = dict.fromkeys(s.FIELDS, '')
    row.update(database=key[0], identifier=key[1], reviewer=code, stage=stage, role=role, decision=decision)
    row.update(source_url=QUEUE[key]['url'], locator='Synthetic', decided_on=TODAY, **more)
    if decision == 'exclude' and not row['reason']:
        row['reason'] = 'nonhuman'
    return row


def pick(group):
    return next(s.record_key(r) for r in D['title_screen'] if r['group'] == group)


class Answers(unittest.TestCase):
    def setUp(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'pubmed-1.txt'
            path.write_text(FILE, encoding='utf-8')
            self.passages = review.read_file(path)

    def test_passages_keep_their_section_and_following_paragraphs(self):
        self.assertEqual(self.passages['title'][1], 'Invented trial of a challenge virus')
        self.assertEqual(self.passages['P2'][0], 'Methods › Blood')
        self.assertIn('They were frozen.', self.passages['P2'][1])
        self.assertEqual(set(self.passages), {'title', 'header', 'P1', 'P2', 'P3'})

    def test_a_complete_answer_passes_and_each_slip_is_named(self):
        self.assertEqual(review.problems(answer(), self.passages), [])
        quote = lambda passage, text: [dict(passage=passage, quote=text), answer()['evidence'][1]]
        for changes, expected in [
            (dict(decision='maybe'), 'decision cannot be'),
            (dict(reason='nonhuman'), 'none for any other decision'),
            (dict(decision='exclude'), 'Give a reason'),
            (dict(decision='exclude', reason='duplicate'), 'duplicate_of'),
            (dict(virus=''), 'virus and wild_type'),
            (dict(vaccine='several'), 'has no vaccine'),
            (dict(pathway='vaccine', virus='', wild_type=''), 'Name the type of vaccine'),
            (dict(profile_repeated=''), 'first eight measures'),
            (dict(measures=['genes'], profile_repeated=''), 'Unknown measures'),
            (dict(repeated='no'), 'An inclusion needs'),
            (dict(virus='B'), 'does not qualify'),
            (dict(wild_type='weakened'), 'is a vaccine'),
            (dict(measured=13), 'larger than exposed'),
            (dict(visits=1), 'at least two visits'),
            (dict(exposed='12'), 'whole number'),
            (dict(evidence=[]), 'quotations'),
            (dict(evidence=quote('P9', 'adults were inoculated with an')), 'No passage P9'),
            (dict(evidence=quote('P1', 'adults were given')), '4 to 25 words'),
            (dict(evidence=quote('P1', 'adults were infected with an H3N2')), 'Not found in P1'),
            (dict(evidence=quote('P3', 'adults were inoculated with an H3N2')), 'It stands in P1'),
            (dict(why='Samples were drawn on day −1, day 2 and day 28 from every one.'), 'your own words'),
            (dict(why='word ' * 41), 'longer than 40 words'),
        ]:
            with self.subTest(changes=changes):
                self.assertIn(expected, ' '.join(review.problems(answer(**changes), self.passages)))
        self.assertIn('Unknown', review.problems({**answer(), 'score': 5}, self.passages)[0])

    def test_unknown_vaccine_type_is_explicit(self):
        item = answer(pathway='vaccine', vaccine='not_stated', virus='', wild_type='')
        self.assertEqual(review.problems(item, self.passages), [])
        self.assertTrue(review.problems(dict(item, vaccine=''), self.passages))

    def test_ballot_exposes_section_names_only(self):
        key = next(k for k in QUEUE if k[0] == 'PubMed')
        row = dict(QUEUE[key], basis='full text')
        ballot = review.ballot(answer(), 'AI-R1', 'reviewer', row, self.passages,
                               datetime(2026, 12, 26, tzinfo=timezone.utc), QUEUE)
        self.assertEqual(ballot['locator'], 'Abstract (P1); Methods › Blood (P2)')
        self.assertEqual(ballot['source_url'], row['url'])
        self.assertEqual(ballot['decided_on'], '2026-12-26')
        self.assertNotIn('adults', str(ballot))

    def test_quotes_are_local_and_match_whole_words_in_the_body(self):
        for name, phrase in [('web', 'A quote from some page'), ('P1', 'Abstract Twelve invented adults'),
                             ('P1', 'welve invented adults were'), ('P1', 'a ' * 26), ('P1', '! . , ?')]:
            row = answer()
            row['evidence'][0] = dict(passage=name, quote=phrase)
            with self.subTest(phrase=phrase):
                self.assertTrue(review.problems(row, self.passages))

    def test_no_text_cannot_be_promoted_to_an_inclusion(self):
        evidence = {'title': ('Title', 'Unavailable'), 'header': ('Header', 'No source text available')}
        self.assertFalse(review.problems(answer(evidence=[], decision='unavailable'), evidence))
        self.assertTrue(review.problems(answer(evidence=[]), evidence))
        self.assertTrue(review.problems(answer(evidence=[], decision='unclear'), self.passages))

    def test_fact_disagreements_and_anonymous_cases(self):
        a, b = answer(), answer(measures=['cytometry'], accessions=['ABC'])
        self.assertEqual(review.open_points(a, b), ['measures', 'accessions'])
        self.assertEqual(review.case(a['key'], a, b), review.case(a['key'], b, a))
        self.assertEqual(review.open_points(a, answer(decision='unclear')), ['decision'])
        self.assertEqual(review.open_points(a, a), [])

    def test_two_readers_get_the_same_records_in_different_batches(self):
        keys = {f'k{i}': 10 for i in range(20)}
        one, two = (review.assign(keys, code, 8) for code in ('AI-E1', 'AI-E2'))
        self.assertEqual([len(b) for b in one], [8, 8, 4])
        self.assertEqual([len(b) for b in review.assign(keys, 'AI-E1', 8, 45)], [4] * 5)
        self.assertEqual([len(b) for b in review.assign(keys, 'AI-E1', 8, 5)], [1] * 20)
        self.assertEqual(sorted(sum(one, [])), sorted(sum(two, [])))
        self.assertNotEqual([set(b) for b in one], [set(b) for b in two])
        self.assertEqual(one, review.assign(dict(reversed(keys.items())), 'AI-E1', 8))

    def test_a_batch_needs_every_key_once(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'pubmed-1.txt').write_text(FILE, encoding='utf-8')
            out = folder / 'answer.json'
            out.write_text(json.dumps(dict(records=[answer()])))
            self.assertEqual(review.check(out, folder, ['pubmed-1']), {})
            self.assertIn('batch', review.check(out, folder, ['pubmed-1', 'pubmed-2']))
            out.write_text(json.dumps([answer(), answer()]))
            self.assertIn('batch', review.check(out, folder, ['pubmed-1']))


class TitleRule(unittest.TestCase):
    def test_only_an_agreed_exclusion_removes_a_record(self):
        row = dict.fromkeys(titles.FIELDS, '')
        row.update(text='title only', decision_1='exclude', reason_1='wrong_exposure', decision_2='exclude',
                   reason_2='nonhuman')
        self.assertEqual(titles.rule(row), ('exclude', 'nonhuman'))
        again = dict(row, exposure_3='none', record_3='report', exposure_4='none', record_4='review')
        self.assertEqual(titles.rule(again), ('exclude', 'wrong_exposure'))
        self.assertEqual(titles.rule(dict(again, exposure_4='vaccine')), ('advance', ''))
        both = dict(again, exposure_3='vaccine', record_3='review')
        self.assertEqual(titles.rule(both), ('exclude', 'no_primary_evidence'))
        self.assertEqual(titles.rule(dict(row, text='none', decision_1='', decision_2='')), ('advance', ''))
        with self.assertRaisesRegex(ValueError, 'without a second reading'):
            titles.rule(dict(row, decision_2='advance'))

    def test_the_public_table_covers_the_queue_and_follows_the_rule(self):
        titles.validate(D, QUEUE)
        for change in (dict(result='advance'), dict(reason='nonhuman'), dict(group='unclear')):
            rows = deepcopy(D['title_screen'])
            index = next(i for i, r in enumerate(rows) if r['reason'] == 'wrong_exposure')
            rows[index].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                titles.validate(dict(D, title_screen=rows), QUEUE)
        with self.assertRaisesRegex(ValueError, 'differs from the queue'):
            titles.validate(dict(D, title_screen=D['title_screen'][1:]), QUEUE)


class Votes(unittest.TestCase):
    def test_agents_vote_only_in_their_own_role(self):
        key = pick('infection_profile')
        rows, flow = s.reconcile(D, [vote(key, 'AI-E1'), vote(key, 'AI-E2')])
        self.assertEqual(flow['included'], 1)
        split = [vote(key, 'AI-E1'), vote(key, 'AI-E2', 'exclude')]
        self.assertEqual(s.reconcile(D, split)[1]['by_status']['full_conflict'], 1)
        settled = s.reconcile(D, split + [vote(key, 'AI-E3', 'unclear', role='adjudicator')])[1]
        self.assertEqual(settled['stages']['unclear'], 1)
        for wrong in (vote(key, 'AI-E3'), vote(key, 'AI-T1'), vote(key, 'AI-E1', role='adjudicator')):
            with self.subTest(wrong=wrong['reviewer']), self.assertRaisesRegex(ValueError, 'outside its role'):
                s.reconcile(D, [wrong])
        with self.assertRaisesRegex(ValueError, 'reviewer code'):
            s.reconcile(D, [vote(key, 'AI-E9')])

    def test_an_excluded_title_needs_two_people_to_come_back(self):
        key = next(s.record_key(r) for r in D['title_screen'] if r['result'] == 'exclude')
        with self.assertRaisesRegex(ValueError, 'without resolved advancement'):
            s.reconcile(D, [vote(key, 'AI-E1')])
        people = [vote(key, code, 'advance', 'screen') for code in ('AA', 'BB')]
        rows, flow = s.reconcile(D, people + [vote(key, 'AI-E1'), vote(key, 'AI-E2')])
        self.assertEqual(flow['included'], 1)

    def test_records_left_for_later_are_neither_read_nor_waiting(self):
        key = pick('vaccine_other')
        first_round = {**D, 'snapshot': {k:v for k,v in D['snapshot'].items() if k!='assessment_version'}}
        _, before = s.reconcile(first_round, [])
        self.assertEqual(before['by_status']['full_later'], before['stages']['later'])
        _, after = s.reconcile(first_round, [vote(key, 'AI-E1'), vote(key, 'AI-E2')])
        self.assertEqual(after['stages']['later'], before['stages']['later'] - 1)
        self.assertEqual(after['workload']['full']['readings'], before['workload']['full']['readings'])

    def test_reviewer_list_names_provider_model_and_instructions(self):
        s.validate_reviewers(D)
        for change in (dict(model=None), dict(instructions='docs/missing.md'), dict(code='R01'), dict(role='judge')):
            rows = deepcopy(D['reviewers'])
            rows[-1].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                s.validate_reviewers(dict(D, reviewers=rows))


class Evidence(unittest.TestCase):
    ARTICLE = ET.fromstring(
        '<article><body><sec><title>Methods</title><sec><title>Design</title><p>Text <italic>one</italic>.</p>'
        '<table-wrap><label>Table 1</label><table><tr><th>Day</th><td>0</td></tr></table></table-wrap></sec></sec>'
        '</body><back><ack><p>Thanks.</p></ack><ref-list><ref>Not evidence</ref></ref-list></back></article>'
    )

    def test_article_passages_keep_headings_and_tables_without_references(self):
        found = [(' › '.join(path), text) for path, text in evidence.passages(self.ARTICLE)]
        self.assertEqual(found[0], ('Methods › Design', 'Text one.'))
        self.assertEqual(found[1], ('Methods › Design › table', 'Table 1 Day | 0'))
        self.assertFalse(any('Not evidence' in text for _, text in found))

    def test_a_long_article_keeps_whole_relevant_passages_in_order(self):
        found = [
            ('Introduction', 'filler ' * 40),
            ('Methods › Participants', 'Healthy adults were inoculated on day 0 and sampled on day 7.'),
            ('Methods › Virus', 'The virus stock was propagated in eggs.'),
            ('Results', 'Antibody titres rose by day 28.'),
        ]
        self.assertEqual(evidence.choose(found, limit=120), [1, 3])


if __name__ == '__main__':
    unittest.main()
