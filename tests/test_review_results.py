"""Adversarial checks of replacement, public data minimization and extraction voting."""

from copy import deepcopy
from datetime import date
from hashlib import sha256
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import agent_review as agent
import collect_reviews as collect
import review_results as report
import screening as screen


DAY = '2026-12-26'
KEY = ('PubMed', '23')
URL = 'https://pubmed.ncbi.nlm.nih.gov/23/'
RECORD = {'database': 'PubMed', 'identifier': '23', 'group': 'infection_profile', 'url': URL, 'stage': 'full'}
REGISTRY = {
    c: {'first_used': DAY, 'role': 'reviewer' if c != agent.THIRD else 'adjudicator', 'stage': 'full'}
    for c in ('AI-E1', 'AI-E2', 'AI-R1', 'AI-R2', agent.THIRD)
}
FILE = dict(
    database='PubMed',
    identifier='23',
    round='1',
    level='abstract',
    article_id='',
    linked_material='no',
    passages='2',
    characters='125',
    sha256='a' * 64,
    retrieved_utc=DAY + 'T00:01:05+00:00',
    seat_1='retained',
    seat_2='safeguard',
    settle='',
    other_id_differences='',
    caution='no',
)


def reading(code, task='reading', **update):
    row = dict(
        database='PubMed',
        identifier='23',
        stage='full',
        role='reviewer' if task == 'reading' else 'adjudicator',
        reviewer=code,
        decision='include',
        reason='',
        duplicate_database='',
        duplicate_identifier='',
        source_url=URL,
        locator='Title; Abstract (P1)',
        decided_on=DAY,
        task=task,
        pathway='vaccine',
        virus='',
        vaccine='not_stated',
        assignment='randomized',
        exposed='50',
        measured='35',
        visits='2',
        profile_repeated='',
        data_access='not_stated',
        wild_type='',
        measures='clinical',
        specimens='blood',
        registrations='',
        accessions='',
    )
    if update.get('decision', 'include') != 'include':
        row.update(report.empty_facts())
    row.update(update)
    return row


def settle(forms, **changes):
    return report.reconcile_one({**FILE, **changes}, forms, RECORD, REGISTRY, date.fromisoformat(DAY))


class PublicReview(unittest.TestCase):
    def test_separate_seats_and_gap_reason(self):
        votes, decision = settle([reading('AI-E1'), reading('AI-R2')])
        self.assertEqual(len(votes), 2)
        self.assertEqual(set(votes[0]), set(screen.FIELDS))
        self.assertEqual(set(decision), set(report.RESULT))
        self.assertEqual(decision['extraction'], 'agreed')
        with self.assertRaises(ValueError):
            settle([reading('AI-E1'), reading('AI-E2')])
        with self.assertRaises(ValueError):
            settle([reading('AI-R2'), reading('AI-R2')])
        with self.assertRaises(ValueError):
            settle([reading('AI-E1')])
        with self.assertRaises(ValueError):
            settle([reading('AI-E1'), reading('AI-R2')], seat_2='second round')

    def test_extraction_can_never_reverse_an_eligibility_vote(self):
        first, second = reading('AI-E1'), reading('AI-R2', measured='23')
        judge = reading(agent.THIRD, 'extraction', measured='24', visits='8')
        votes, result = settle([first, second, judge], settle='measured')
        self.assertEqual((result['measured'], result['visits']), ('24', '2'))
        self.assertEqual(len(votes), 2)
        judge = reading(agent.THIRD, 'extraction', decision='unclear')
        _, result = settle([first, second, judge], settle='measured')
        self.assertEqual(
            (result['outcome'], result['extraction'], result['visits']), ('include', 'withheld', '')
        )
        with self.assertRaises(ValueError):
            settle([first, second], settle='measured')
        with self.assertRaises(ValueError):
            settle([first, second, judge], settle='decision')

    def test_mixed_facts_must_be_internally_consistent(self):
        forms = [
            reading('AI-E1'),
            reading('AI-R2', measured='23'),
            reading(agent.THIRD, 'extraction', exposed='80', measured='70'),
        ]
        _, row = settle(forms, settle='measured')
        self.assertEqual(row['extraction'], 'inconsistent')
        self.assertFalse(row['measured'])

    def test_difference_in_reasons_requires_an_eligibility_adjudicator(self):
        left = reading('AI-E1', decision='exclude', reason='wrong_exposure')
        right = reading('AI-R2', decision='exclude', reason='no_primary_evidence')
        judge = reading(agent.THIRD, 'eligibility', decision='unclear')
        votes, result = settle([left, right, judge], settle='decision')
        self.assertEqual(len(votes), 3)
        self.assertEqual(result['outcome'], 'unclear')
        self.assertEqual(result['agreement'], 'different reason or copy')
        self.assertFalse(any(result[k] for k in report.FACTS))
        with self.assertRaises(ValueError):
            settle([left, right, judge], settle='')

    def test_reopen_invalidates_current_facts_without_destroying_the_history(self):
        votes, result = settle([reading('AI-E1'), reading('AI-R2')])
        self.assertEqual(report.current_rows([result], votes, list(reversed(votes))), [result])
        item = report.current_rows([result], votes, votes[:1])[0]
        self.assertEqual((item['active'], item['extraction']), ('no', 'superseded'))
        self.assertFalse(any(item[k] for k in report.FACTS))
        self.assertEqual(result['measured'], '35')

    def test_limits_on_public_values(self):
        for key, bad in [
            ('accessions', 'GSM12345'),
            ('registrations', 'private name'),
            ('measures', 'text'),
            ('measured', '70'),
            ('visits', '1'),
            ('exposed', '0'),
            ('specimens', 'full name'),
            ('profile_repeated', 'yes'),
            ('pathway', 'unclear'),
            ('assignment', 'guess'),
        ]:
            with self.subTest(field=key), self.assertRaises(ValueError):
                report.check_facts(reading('AI-E1', **{key: bad}))
        with self.assertRaises(ValueError):
            report.check_facts(reading('AI-E1', decision='unavailable', measured='3'))
        original = reading('AI-R2')
        for k in agent.NAMED:
            original[k] = report.split(original[k])
        original['accessions'] = ['GSE17', 'GSM8', 'GSE18', 'GSE19', 'XX999999', 'unstructured text']
        original['registrations'] = ['NCT00123456', 'unconfirmed study']
        original['why'] = 'Do not publish'
        data = collect.public_facts(original, {'P1': ('GSE17 deposit', 'GSM8 GSE180 XX999999 NCT00123456')})
        self.assertEqual((data['accessions'], data['registrations']), ('GSE17', 'NCT00123456'))
        self.assertEqual(set(data), set(report.FACTS))

    def test_external_labels_do_not_enter_locators(self):
        rec = {'evidence': [{'passage': 'P1'}, {'passage': 'P1'}, {'passage': 'title'}]}
        self.assertEqual(
            collect.pointer(rec, {'P1': ('Methods › private name', 'text')}, 'abstract'),
            'Methods (P1); Title',
        )
        for change in [
            dict(locator='unreleased text'),
            dict(locator='Text (P5)'),
            dict(decided_on='2026-12-25'),
            dict(source_url='https://example.org/'),
            dict(role='adjudicator'),
        ]:
            with self.assertRaises(ValueError):
                settle([reading('AI-E1'), reading('AI-R2', **change)])

    def test_evidence_must_match_its_record_and_hash(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            p = folder / 'pubmed-23.txt'
            contents = 'RECORD PubMed 23\nTitle: A title\nEvidence level: abstract\n\n[P1] Text: A paper.\n'
            p.write_text(contents)
            (folder / 'index.csv').write_text(
                'database,identifier,file,basis,passages,shown,characters,sha256\n'
                f'PubMed,23,{p.name},abstract,1,1,{len(contents)},{sha256(p.read_bytes()).hexdigest()}\n'
            )
            self.assertEqual(len(list(collect.checked_evidence(folder))), 1)
            p.write_text(contents.replace('paper', 'study'))
            with self.assertRaises(ValueError):
                list(collect.checked_evidence(folder))

    def test_redacted_identifier_difference_is_explicit(self):
        forms = [reading('AI-E1'), reading('AI-R2'), reading(agent.THIRD, 'extraction')]
        _, result = settle(forms, settle='accessions', other_id_differences='accessions')
        self.assertEqual(result['extraction'], 'adjudicated')
        for value in ('', 'visits', 'accessions|accessions'):
            with self.assertRaises(ValueError):
                settle(forms, settle='accessions', other_id_differences=value)
        changed = deepcopy(forms)
        changed[0]['accessions'] = 'GSE23'
        with self.assertRaises(ValueError):
            settle(changed, settle='accessions', other_id_differences='accessions')
