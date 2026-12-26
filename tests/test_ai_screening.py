"""Exercise the AI first-reading tools with synthetic answers only. No model call and no saved ballot."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import csv
from datetime import date
from fractions import Fraction
from hashlib import sha256
import io
from itertools import product
import json
from math import comb
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import ai_screen as ai
from catalog import ai_record, catalog, indexed, read_table, validate
import materials
import render
import screening as s

D = catalog(unread=True)
# Keep the synthetic timeline fixed, including when a later edition is released.
D['snapshot'] = dict(D['snapshot'], version='2026-12-25.1', reviewed_utc='2026-12-25')
D['search_run'] = json.loads((ROOT / 'data/review/history/2026-12-23.1/run.json').read_text())
# Restore the five group definitions amended on the 26th. Validate the synthetic day with its own locators.
prior = indexed(read_table(ROOT / 'data/review/history/2026-12-26.4/populations/before.csv'), 'claim_id')
D['counts'] = [prior.get(r['claim_id'], r) for r in D['counts']]
D['populations'] = [r for r in D['populations'] if r['population'] != 'Study cohort']
D['corrections'] = [r for r in D['corrections'] if r['checked_on'] <= D['snapshot']['reviewed_utc']]
D.pop('population_checks', None)
EDITION = D['snapshot']['version']
FRAME = s.candidates(D)
KEYS = sorted(FRAME)
ORDER = {k: i for i, k in enumerate(KEYS)}
DAY = date(2026, 12, 25)
TIME = '2026-12-20T12:30:00+00:00'
FORTIETH = Fraction(1, 40)
LONG = ' '.join(['Synthetic summary text'] * 12)
DETAILS = dict(run_date_utc='2026-12-25', tool='Synthetic', models={'a': 'x', 'b': 'y'})


def cache(keys=KEYS, edit=None):
    rows = {
        k: dict(
            database=k[0],
            identifier=k[1],
            source_url=FRAME[k]['url'],
            edition=EDITION,
            retrieved_utc=TIME,
            title='Local title',
            summary=LONG,
            text_status='Available',
        )
        for k in keys
    }
    for key, fields in (edit or {}).items():
        rows[key].update(fields)
    return rows


MATERIAL = cache()


def answer(label, decision='exclude', reason='nonhuman', **extra):
    return dict(dict(key=label, decision=decision, reason=reason, lead=False, note='Synthetic note'), **extra)


def ledger(routes, linked=()):
    """A synthetic ledger. `routes` maps a record key to advance, exclude or human."""
    pair = {'advance': ('advance', 'advance'), 'exclude': ('exclude', 'exclude'), 'human': ('advance', 'unsure')}
    rows = []
    for key in sorted(routes):
        row = dict(
            database=key[0],
            identifier=key[1],
            text=ai.COMPLETE,
            short='',
            exposure='',
            linked='yes' if key in linked else '',
        )
        for reader, decision in zip(ai.READERS, pair[routes[key]]):
            row.update(
                {
                    f'{reader}_decision': decision,
                    f'{reader}_reason': 'nonhuman' if decision == 'exclude' else '',
                    f'{reader}_lead': '',
                    f'{reader}_note': 'Synthetic note',
                }
            )
        rows.append(dict(row, route=routes[key]))
    return rows


def vote(key, code, decision, day='2026-12-25'):
    return dict(
        database=key[0],
        identifier=key[1],
        stage='screen',
        role='reviewer',
        reviewer=code,
        decision=decision,
        reason='' if decision == 'advance' else 'wrong_exposure',
        duplicate_database='',
        duplicate_identifier='',
        source_url=FRAME[key]['url'],
        locator='Synthetic summary',
        decided_on=day,
        edition=EDITION,
    )


def change(record, path, value):
    """A copy of a nested record with one value replaced."""
    result = deepcopy(record)
    target = result
    for name in path[:-1]:
        target = target[name]
    target[path[-1]] = value
    return result


class Local(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        # No test reads or writes the public record of the real reading.
        patcher = patch.object(ai, 'PUBLIC', self.root / 'public')
        patcher.start()
        self.addCleanup(patcher.stop)

    def sheet(self, name, votes):
        path = self.root / name
        path.write_text(s.as_csv(s.FIELDS + ('edition',), votes), encoding='utf-8')
        return path


class Batches(Local):
    def test_every_readable_record_once_per_reader_with_new_neighbours(self):
        blank = KEYS[5]
        material = cache(edit={blank: dict(title='', summary='', text_status='Manual')})
        plan = ai.prepare(D, material, self.root)
        labels = json.loads((self.root / 'keys.json').read_text())
        batch = {reader: {} for reader in ai.READERS}
        for label, key in labels.items():
            batch[label[0]].setdefault(label[:4], []).append(tuple(key))
        for reader in ai.READERS:
            sent = [k for members in batch[reader].values() for k in members]
            self.assertEqual(sorted(sent), [k for k in KEYS if k != blank])
            self.assertEqual(sum(plan['batches'][reader]), len(KEYS) - 1)
            self.assertLessEqual(max(plan['batches'][reader]), ai.SIZE)
        self.assertEqual(plan['not_sent'], [list(blank)])
        # No batch of one reader keeps more than a few of its records together for the other reader.
        other = {k: name for name, members in batch['b'].items() for k in members}
        together = max(
            max(sum(other[k] == name for k in members) for name in {other[k] for k in members})
            for members in batch['a'].values()
        )
        self.assertLessEqual(together, 5)
        self.assertEqual(ai.batches(material, 'a'), ai.batches(material, 'a'))
        self.assertEqual(plan['text_sha256'], ai.text_digest(material, KEYS))

    def test_a_reader_sees_text_only(self):
        keys = KEYS[:30]
        ai.prepare(D, cache(keys), self.root, subset=set(keys))
        batch = json.loads((self.root / 'reader-a/batch-001.json').read_text())
        self.assertEqual(set(batch), {'records'})
        for record in batch['records']:
            self.assertEqual(set(record), {'key', 'database', 'text', 'title', 'summary'})
        text = (self.root / 'reader-a/batch-001.json').read_text()
        self.assertFalse(any(k[1] in text for k in keys if len(k[1]) > 6))
        self.assertNotIn('route', text)

    def test_partial_text_is_named_and_never_complete(self):
        self.assertEqual(ai.text_basis(dict(title='T', summary='S')), ai.COMPLETE)
        self.assertEqual(ai.text_basis(dict(title='T', summary='')), 'title only')
        self.assertEqual(ai.text_basis(dict(title='', summary='S')), 'summary only')
        self.assertEqual(ai.text_basis(dict(title='', summary='')), 'none')

    def test_short_summaries_and_named_exposures_are_flagged(self):
        flags = lambda title, summary: ai.text_flags(dict(title=title, summary=summary))
        plain = 'x' * ai.SHORT
        self.assertEqual(flags('T', 'x' * (ai.SHORT - 1)), dict(short='yes', exposure=''))
        self.assertEqual(flags('T', plain), dict(short='', exposure=''))
        # A record without a summary is already kept from being set aside as incomplete text.
        self.assertEqual(flags('T', ''), dict(short='', exposure=''))
        for title in (
            'Antibody response to influenza vaccination in transplant patients',
            'HAI titres after immunisation',
            'Vaccine uptake among nurses',
            'Three different influenza vaccines with blood drawn at sixteen visits',
            'Influenza immunity in children after a flu shot',
            'LAIV and IgA in children',
            'Plasmablasts after TIV',
            'Response to IIV4 in older adults',
            'aTIV in residents of care homes',
            'LAIV4 and nasal antibody',
            'QIV-HD against QIVc',
            'HD-IIV3 in dialysis patients',
            'Recipients of ccIIV4 and RIV4',
            'Fluzone recipients: gene expression at day 7',
            'Fluenz Tetra in schoolchildren',
            'A human challenge study with H3N2',
            'Experimental infection of volunteers',
            'Experimentally infected adults and their symptoms',
            'Controlled human infection with influenza A',
            'Intranasal inoculation of healthy adults',
            'A human infection model of influenza B',
            # Ordinary names for a controlled infection that say neither challenge nor inoculation.
            'Biomarkers Predicting Infectivity in an Experimental Human Influenza Model',
            'Donor volunteers infected with influenza via intranasal drops',
            'Cytokine responses during experimental human influenza A virus infection',
            'Experimentally-infected volunteers and nasal cytokines',
            'Experimentally induced influenza in healthy adults',
            'Healthy volunteers infected intranasally with influenza A/Wisconsin/67/2005',
            'Human volunteers exposed to wild-type influenza A/H3N2 under quarantine',
            'Controlled influenza infection in seronegative adults',
            'Induced influenza infection in a quarantine unit',
            'Nasal instillation of influenza virus in adult volunteers',
            'A human volunteer infection study of influenza B',
            'Human viral exposure study, H3N2, blood transcriptome time course',
            'CHIM study of influenza H3N2',
            'Deliberately exposed adults',
            # Vaccination named by product, valency, platform or common word.
            'Immunogenicity of MF59-adjuvanted trivalent inactivated influenza antigen in adults',
            'Antibody kinetics after a booster dose of H5N1 antigen',
            'Annual flu jab and antibody responses in healthcare workers',
            'Seasonal influenza shot in pregnancy',
            'Seroconversion after Pandemrix in children',
            'Response to Agrippal in older adults',
            'B cell responses to mRNA-1010 in healthy adults',
            'Live attenuated influenza virus given intranasally',
            'Quadrivalent antigen in older adults',
            'MIV recipients',
            'adjTIV in infants',
        ):
            self.assertEqual(flags(title, plain)['exposure'], 'yes', title)
        self.assertEqual(flags('A cohort study', 'Serology before and after routine vaccination. ' + plain)['exposure'], 'yes')
        for title in (
            'Antibody titres after natural infection',
            'Influenza in hospital patients',
            'Household transmission of H1N1 influenza',
            'Laiv tiv qiv written without capitals',
            'The CONTIVE and ARRIVE cohorts',
            'Oseltamivir treatment of naturally infected adults',
            'Surveillance of influenza-like illness in primary care',
            'A snapshot of circulating strains',
            'Influenza A virus replication in MDCK cells',
        ):
            self.assertEqual(flags(title, plain)['exposure'], '', title)


class Answers(Local):
    def test_incomplete_repeated_or_invented_answers_are_rejected(self):
        expected = ['a001-01', 'a001-02']
        good = dict(decisions=[answer('a001-01'), answer('a001-02', 'advance', '')])
        self.assertEqual(ai.read_answer(good, expected)['a001-02']['decision'], 'advance')
        for broken, message in [
            (dict(decisions=good['decisions'][:1]), 'incomplete'),
            (dict(decisions=[answer('a001-01'), answer('a001-01')]), 'repeated'),
            (dict(decisions=[answer('a001-01'), answer('a002-02')]), 'Unknown'),
            (dict(decisions=[answer('a001-01'), answer('a001-02', 'include', '')]), 'Invalid decision'),
            (dict(decisions=[answer('a001-01'), answer('a001-02', 'exclude', '')]), 'allowed reason'),
            (dict(decisions=[answer('a001-01'), answer('a001-02', note='  ')]), 'Missing note'),
            ({}, 'No decisions'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                ai.read_answer(broken, expected)

    def test_an_ai_reader_cannot_use_reasons_reserved_for_people(self):
        for reason in ('duplicate', 'inseparable_arm'):
            self.assertIn(reason, s.REASONS)
            with self.assertRaisesRegex(ValueError, 'allowed reason'):
                ai.read_answer(dict(decisions=[answer('a001-01', 'exclude', reason)]), ['a001-01'])
        self.assertLess(set(ai.AI_REASONS), set(s.REASONS))

    def test_notes_are_plain_single_line_text(self):
        rows = [
            answer('a001-01', note='=SUM(A1)\nsecond line'),
            answer('a001-02', 'unsure', 'wrong_exposure', note='<b>bold</b> see [x](y) ' + 'word ' * 90),
            dict(answer('a001-03', 'exclude', 'no_primary_evidence'), lead=True),
            dict(answer('a001-04', 'advance', ''), lead=True),
        ]
        result = ai.read_answer(dict(decisions=rows), [r['key'] for r in rows])
        self.assertEqual(result['a001-01']['note'], "'=SUM(A1) second line")
        note = result['a001-02']['note']
        self.assertTrue(len(note) <= 300 and '<' not in note and '](' not in note)
        self.assertEqual(result['a001-02']['reason'], '')
        self.assertEqual((result['a001-03']['lead'], result['a001-04']['lead']), ('yes', ''))


class Routes(Local):
    def test_a_person_is_skipped_only_when_both_agree_and_no_safeguard_applies(self):
        reasons = ('nonhuman', 'wrong_exposure')
        texts = (ai.COMPLETE, 'title only', 'summary only')
        seen = set()
        for a, b, text, short, exposure, linked, ra, rb in product(
            ai.DECISIONS, ai.DECISIONS, texts, ('', 'yes'), ('', 'yes'), ('', 'yes'), reasons, reasons
        ):
            row = dict(
                text=text,
                short=short,
                exposure=exposure,
                linked=linked,
                a_decision=a,
                b_decision=b,
                a_reason=ra if a == 'exclude' else '',
                b_reason=rb if b == 'exclude' else '',
            )
            expected = 'human'
            if a == b == 'advance':
                expected = 'advance'
            elif (
                a == b == 'exclude'
                and text == ai.COMPLETE
                and not short
                and not linked
                and not (exposure and 'wrong_exposure' in (ra, rb))
            ):
                expected = 'exclude'
            self.assertEqual(ai.route(row), expected, row)
            seen.add(expected)
        self.assertEqual(seen, set(ai.ROUTES))

    def test_each_safeguard_is_named(self):
        row = dict(
            text=ai.COMPLETE,
            short='',
            exposure='',
            linked='',
            a_decision='exclude',
            b_decision='exclude',
            a_reason='nonhuman',
            b_reason='nonhuman',
        )
        self.assertEqual((ai.safeguard(row), ai.route(row)), ('', 'exclude'))
        for fields, name in [
            (dict(text='title only'), 'incomplete text'),
            (dict(short='yes'), 'short summary'),
            (dict(linked='yes'), 'catalog link'),
            (dict(exposure='yes', b_reason='wrong_exposure'), 'exposure named in the text'),
        ]:
            changed = dict(row, **fields)
            self.assertEqual((ai.safeguard(changed), ai.route(changed)), (name, 'human'))
            self.assertEqual(ai.cause(changed), 'both exclude, ' + name)
        # This safeguard answers a doubt about the exposure. An exclusion for another reason is left alone.
        self.assertEqual(ai.route(dict(row, exposure='yes')), 'exclude')
        blank = dict(row, text='none', a_decision='', b_decision='', a_reason='', b_reason='')
        self.assertEqual((ai.route(blank), ai.cause(blank)), ('human', 'no text'))
        split = dict(row, b_decision='advance', b_reason='')
        self.assertEqual((ai.route(split), ai.cause(split)), ('human', 'advance and exclude'))

    def answers(self, special=None):
        plan = json.loads((self.root / 'plan.json').read_text())
        labels = json.loads((self.root / 'keys.json').read_text())
        for reader, sizes in plan['batches'].items():
            for number in range(1, len(sizes) + 1):
                name = f'{reader}{number:03d}'
                rows = [
                    answer(k, *(special or {}).get((reader, tuple(labels[k])), ()))
                    for k in labels
                    if k.startswith(name + '-')
                ]
                ai.save(self.root / f'reader-{reader}/answer-{number:03d}.json', dict(decisions=rows))

    def test_combined_ledger_covers_the_frame_and_follows_the_rule(self):
        keys = KEYS[:60]
        blank, bare, known, brief, vaccine, mouse = keys[3:9]
        study = 'Antibody response to influenza vaccination'
        material = cache(
            keys,
            edit={
                blank: dict(title='', summary='', text_status='Manual'),
                bare: dict(summary='', text_status=materials.MISSING),
                brief: dict(summary='A brief summary'),
                vaccine: dict(title=study),
                mouse: dict(title=study + ' in mice'),
            },
        )
        ai.prepare(D, material, self.root, subset=set(keys))
        self.answers({('b', vaccine): ('exclude', 'wrong_exposure')})
        plan, labels, answers, pending = ai.collect(self.root)
        self.assertEqual(pending, [])
        rows = ai.combine(material, plan, labels, answers, set(keys), {known})
        routes = {s.record_key(r): r['route'] for r in rows}
        self.assertEqual(sorted(routes), keys)
        self.assertEqual({k for k, v in routes.items() if v == 'human'}, {blank, bare, known, brief, vaccine})
        # Both readers excluded the mouse study as nonhuman, so the exposure its text names changes nothing.
        flagged = {s.record_key(r) for r in rows if r['exposure'] == 'yes'}
        self.assertEqual((flagged, routes[mouse]), ({vaccine, mouse}, 'exclude'))
        summary = ai.summarize(rows)
        self.assertEqual(summary['by_route'], dict(advance=0, exclude=55, human=5))
        self.assertEqual((summary['not_sent'], summary['read_by_both'], summary['exclusion_same_reason']), (1, 59, 55))
        self.assertEqual(
            ai.detail(rows)['human_by_cause'],
            {
                'both exclude, catalog link': 1,
                'both exclude, incomplete text': 1,
                'both exclude, short summary': 1,
                'both exclude, exposure named in the text': 1,
                'no text': 1,
            },
        )
        path = self.root / 'ledger.csv'
        ai.write_ledger(path, rows)
        self.assertEqual(ai.read_ledger(path), rows)
        text = path.read_text()
        unlinked = [dict(r, linked='') if s.record_key(r) == known else r for r in rows]
        path.write_text(s.as_csv(ai.LEDGER, unlinked))
        with self.assertRaisesRegex(ValueError, 'differs from the rule'):
            ai.read_ledger(path)
        first, rest = text.split('\n', 1)
        path.write_text(first + '\n' + rest.replace('\n', ',surplus\n', 1))
        with self.assertRaisesRegex(ValueError, 'Malformed ledger row'):
            ai.read_ledger(path)
        path.write_text(first + ',more\n' + rest)
        with self.assertRaisesRegex(ValueError, 'Unexpected ledger header'):
            ai.read_ledger(path)

    def test_combining_needs_every_answer_the_same_stances_and_the_text_the_readers_saw(self):
        keys = KEYS[:60]
        material = cache(keys)
        ai.prepare(D, material, self.root, subset=set(keys))
        self.answers()
        plan, labels, answers, pending = ai.collect(self.root)
        later = cache(keys, edit={keys[20]: dict(summary=LONG + ' A summary that arrived later.')})
        with self.assertRaisesRegex(ValueError, 'text differs'):
            ai.combine(later, plan, labels, answers, set(keys))
        with self.assertRaisesRegex(ValueError, 'Queue differs'):
            ai.combine(cache(KEYS[:61]), plan, labels, answers, set(KEYS[:61]))
        self.assertEqual(len(ai.combine(material, plan, labels, answers, set(keys))), 60)
        (self.root / 'reader-b/answer-001.json').unlink()
        self.assertEqual(len(ai.collect(self.root)[3]), 1)
        with patch.object(ai, 'READERS', dict(ai.READERS, a='Changed')):
            with self.assertRaisesRegex(ValueError, 'stances changed'):
                ai.collect(self.root)

    def test_reader_agreement(self):
        self.assertEqual(ai.kappa([('advance', 'advance'), ('exclude', 'exclude')]), 1)
        self.assertEqual(ai.kappa([('advance', 'exclude'), ('exclude', 'advance')]), -1)
        self.assertIsNone(ai.kappa([('advance', 'advance')]))
        self.assertIsNone(ai.kappa([]))


class Bounds(unittest.TestCase):
    def test_exact_limits_match_enumeration(self):
        def chance(total, marked, drawn, values):
            return sum(Fraction(comb(marked, i) * comb(total - marked, drawn - i), comb(total, drawn)) for i in values)

        for total, drawn, found in [(40, 10, 0), (40, 10, 3), (33, 33, 7), (25, 1, 1), (12, 0, 0), (50, 20, 20)]:
            possible = [k for k in range(total + 1) if k >= found and total - k >= drawn - found]
            upper = max(k for k in possible if chance(total, k, drawn, range(found + 1)) > FORTIETH)
            lower = min(k for k in possible if chance(total, k, drawn, range(found, drawn + 1)) > FORTIETH)
            self.assertEqual(ai.upper_count(total, drawn, found, FORTIETH), upper)
            self.assertEqual(ai.lower_count(total, drawn, found, FORTIETH), lower)
        self.assertEqual(ai.upper_count(33, 33, 7, FORTIETH), 7)
        self.assertEqual(ai.lower_count(33, 33, 7, FORTIETH), 7)

    def test_more_misses_or_less_reading_widen_the_limit(self):
        limits = [ai.upper_count(2400, 400, k, FORTIETH) for k in range(4)]
        self.assertEqual(limits, sorted(set(limits)))
        self.assertGreater(ai.upper_count(2400, 200, 0, FORTIETH), limits[0])
        self.assertLess(ai.lower_count(900, 100, 80, FORTIETH), ai.lower_count(900, 100, 90, FORTIETH))
        with self.assertRaisesRegex(ValueError, 'Invalid audit sample'):
            ai.upper_count(10, 11, 0, FORTIETH)

    def test_recall_bound_counts_found_misses_as_recovered(self):
        self.assertEqual(ai.recall_bound(100, 400, 0, 20), Fraction(500, 520))
        self.assertEqual(ai.recall_bound(100, 400, 3, 20), Fraction(503, 520))
        self.assertIsNone(ai.recall_bound(0, 0, 0, 0))

    def test_limits_join_both_bounds_and_the_criterion(self):
        result = ai.limits(100, (2400, 400, 3), (900, 100, 80))
        high, low = ai.upper_count(2400, 400, 3, FORTIETH), ai.lower_count(900, 100, 80, FORTIETH)
        bound = ai.recall_bound(100, low, 3, high)
        self.assertEqual((result['upper_bound_in_frame'], result['lower_bound_in_frame']), (high, low))
        self.assertEqual(result['recall_lower_bound'], round(float(bound), 4))
        self.assertEqual(result['criterion_met'], bound >= ai.RECALL)
        self.assertEqual(result['recall_estimate'], round((100 + 720 + 3) / (100 + 720 + 18), 4))
        self.assertTrue(ai.limits(100, (2400, 2400, 0), (900, 900, 900))['criterion_met'])
        self.assertFalse(ai.limits(0, (2400, 400, 40), (900, 100, 80))['criterion_met'])
        self.assertEqual(ai.limits(0, (0, 0, 0), (0, 0, 0))['recall_lower_bound'], None)

    def test_examples_published_for_the_first_reading(self):
        """The worked figures in docs/ai-screening.md: 300 of 1,965 records set aside and 100 of 1,205 advanced."""
        frame, pool = 1965, 1205
        # The page works its examples for the reading on record. A new combination means new examples.
        run = ai_record(ROOT / 'data', D['snapshot']['search_version'])
        if run:
            routes = run['results']['by_route']
            self.assertEqual((routes['exclude'], routes['advance'], routes['human']), (frame, pool, 799))
        self.assertEqual(ai.planned_size(frame, pool), 300)
        limit = lambda found, drawn=300: ai.upper_count(frame, drawn, found, FORTIETH)
        self.assertEqual([limit(k) for k in range(6)], [22, 33, 44, 53, 63, 72])
        self.assertEqual((limit(0, 500), limit(0, 650)), (12, 9))
        low = lambda kept: ai.lower_count(pool, 100, kept, FORTIETH)
        self.assertEqual([low(kept) for kept in (60, 70, 80, 90, 100)], [605, 729, 858, 997, 1164])
        # Planning takes 843 advance-worthy records as known and counts nobody from the human group.
        self.assertEqual(int(ai.PLANNING_SHARE * pool), 843)
        self.assertEqual(ai.recall_bound(0, 843, 2, limit(2)), Fraction(845, 887))
        self.assertGreaterEqual(Fraction(845, 887), ai.RECALL)
        self.assertEqual(ai.recall_bound(0, 843, 2, limit(2, 275)), Fraction(845, 891))
        self.assertLess(Fraction(845, 891), ai.RECALL)
        self.assertEqual(min(kept for kept in range(101) if low(kept) >= 843), 79)
        # With 70 of 100 advanced, two false exclusions pass only if a person advances 67 or more of the human group.
        self.assertGreaterEqual(ai.recall_bound(67, low(70), 2, limit(2)), ai.RECALL)
        self.assertLess(ai.recall_bound(66, low(70), 2, limit(2)), ai.RECALL)

        def most(human, kept, drawn=300):
            passing = [ai.recall_bound(human, low(kept), k, limit(k, drawn)) >= ai.RECALL for k in range(40)]
            self.assertEqual(passing, sorted(passing, reverse=True))
            return sum(passing) - 1

        table = {60: (1, 2, 3), 70: (2, 3, 4), 80: (3, 3, 4), 90: (3, 4, 5), 100: (4, 6, 7)}
        for kept, row in table.items():
            self.assertEqual(tuple(most(human, kept) for human in (100, 250, 400)), row)
        # Chance of a pass, in percent, when 10, 20 or 30 of the records set aside are false exclusions.
        chances = {
            (100, 70): {300: (2, 81, 39, 14), 500: (6, 100, 77, 33), 650: (11, 100, 99, 74)},
            (250, 80): {300: (3, 95, 63, 31), 500: (10, 100, 100, 88), 650: (17, 100, 100, 100)},
            (400, 90): {300: (5, 100, 93, 70), 500: (14, 100, 100, 100), 650: (23, 100, 100, 100)},
        }
        for (human, kept), sizes in chances.items():
            for drawn, (most_found, *percent) in sizes.items():
                self.assertEqual(most(human, kept, drawn), most_found)
                found = [round(100 * float(ai.tail(most_found, frame, false, drawn))) for false in (10, 20, 30)]
                self.assertEqual(found, percent)
        # A kind of study with ten false exclusions has no member in the sample about one time in five.
        none = lambda size, drawn: round(1000 * float(ai.tail(0, frame, size, drawn)))
        self.assertEqual([none(size, 300) for size in (5, 10, 15)], [436, 190, 83])
        self.assertEqual([none(size, 650) for size in (5, 10, 15)], [134, 18, 2])
        # The public totals leave 593 records in the human group that drew the same answer from both readers.
        agreed = round(0.9493 * 3964)
        self.assertEqual((agreed, agreed - pool - frame, 3964 - agreed), (3763, 593, 201))
        self.assertEqual(593 + 201 + 5, 3969 - pool - frame)
        # With no false exclusion in the sample the limit is 22, so later readings overturn a pass from 23.
        self.assertEqual((limit(0) + 1, round(238 * (frame - 300) / frame)), (23, 202))

    def test_planned_size_is_the_smallest_step_that_tolerates_two_misses(self):
        for frame, advanced in [(2400, 900), (1000, 300), (60, 10), (0, 5)]:
            size = ai.planned_size(frame, advanced)
            planning = int(ai.PLANNING_SHARE * advanced)

            def meets(drawn):
                found = min(ai.TOLERATED, drawn)
                return ai.recall_bound(0, planning, found, ai.upper_count(frame, drawn, found, FORTIETH)) >= ai.RECALL

            if size < frame:
                self.assertTrue(size % ai.STEP == 0 and meets(size))
                self.assertFalse(size > ai.STEP and meets(size - ai.STEP))
            self.assertLessEqual(size, frame)


class Run(Local):
    """A synthetic reading of the whole queue: 2,400 set aside, 900 advanced and the rest for a person."""

    linked = ()
    short = ()
    partial = ()

    def setUp(self):
        super().setUp()
        routes = {k: 'exclude' for k in KEYS[:2400]}
        routes.update({k: 'advance' for k in KEYS[2400:3300]})
        routes.update({k: 'human' for k in KEYS[3300:]})
        self.rows = ledger(routes, self.linked)
        for row in self.rows:
            key = s.record_key(row)
            row.update(short='yes' if key in self.short else '', text='title only' if key in self.partial else ai.COMPLETE)
        # The synthetic table marks its own catalog links, so the catalog is made to agree with it.
        known = patch.object(ai, 'known_records', lambda d: {k: 'other' for k in self.linked})
        known.start()
        self.addCleanup(known.stop)
        self.samples = ai.drawn_samples(self.rows)
        self.drawn = len(self.samples['exclusion_sample'])
        self.groups = {name: [tuple(k) for k in self.samples[name]] for name in ai.GROUPS}

    def votes(self, code='R01', missed=(), dropped=(), groups=ai.GROUPS, day='2026-12-25', samples=None):
        """One reader's decisions. `missed` are sampled exclusions advanced, `dropped` sampled advances excluded."""
        result = []
        source = self.groups if samples is None else {name: [tuple(k) for k in samples[name]] for name in ai.GROUPS}
        for name in groups:
            for i, key in enumerate(source[name]):
                if name == 'human':
                    decision = 'advance' if i % 3 == 0 else 'exclude'
                elif name == 'exclusion_sample':
                    decision = 'advance' if i in missed else 'exclude'
                else:
                    decision = 'exclude' if i in dropped else 'advance'
                result.append(vote(key, code, decision, day))
        return result

    def plan(self):
        return dict(
            edition=EDITION,
            seed=ai.SEED,
            batch_size=ai.SIZE,
            records=len(KEYS),
            not_sent=[],
            batches={'a': [25], 'b': [25]},
            instructions_sha256=ai.file_digest(ai.INSTRUCTIONS),
            stances_sha256=ai.digest(ai.READERS),
            frame_sha256=ai.digest(KEYS),
            text_sha256=ai.text_digest(MATERIAL, KEYS),
        )


def digests(value):
    """Every digest in a nested record."""
    if isinstance(value, dict):
        for item in value.values():
            yield from digests(item)
    elif isinstance(value, str) and len(value) == 64 and not set(value) - set('0123456789abcdef'):
        yield value


class Samples(Run):
    def test_samples_follow_from_the_answer_table_alone(self):
        plan = self.samples
        self.assertEqual(plan, ai.drawn_samples(self.rows))
        self.assertTrue(0 < self.drawn < 2400 and self.drawn % ai.STEP == 0)
        self.assertEqual(self.drawn, ai.planned_size(2400, 900))
        self.assertEqual(len(plan['advance_sample']), ai.ADVANCE_SAMPLE)
        self.assertTrue(set(self.groups['exclusion_sample']) <= set(KEYS[:2400]))
        self.assertTrue(set(self.groups['advance_sample']) <= set(KEYS[2400:3300]))
        self.assertEqual(self.groups['human'], KEYS[3300:])
        self.assertEqual(len(ai.selected(plan)), len(KEYS) - 3300 + self.drawn + ai.ADVANCE_SAMPLE)
        self.assertEqual((plan['seed'], plan['ledger_sha256']), (ai.order_seed(self.rows), ai.ledger_digest(self.rows)))
        self.assertNotIn('nonce', plan)
        # One changed cell anywhere in the table gives another order. Nobody can pick the samples
        # without changing a cell: an answer, a safeguard flag or a catalog link.
        for field, value in (('a_note', 'Edited'), ('b_lead', 'yes'), ('exposure', 'yes'), ('linked', 'yes')):
            changed = deepcopy(self.rows)
            changed[-1][field] = value
            other = ai.drawn_samples(changed)
            self.assertNotEqual(other['seed'], plan['seed'])
            self.assertNotEqual(other['exclusion_sample'], plan['exclusion_sample'])
            self.assertNotEqual(other['advance_sample'], plan['advance_sample'])

    def test_the_public_record_does_not_give_the_order(self):
        run = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, ['R01'])
        seed = self.samples['seed']
        self.assertNotIn(seed, json.dumps(run))
        public = set(digests(run))
        self.assertEqual(len(public), 7)
        order = lambda value, name: sorted(self.groups[name], key=lambda k: ai.digest([value, 'exclude', *k]))
        self.assertEqual(order(seed, 'exclusion_sample'), self.groups['exclusion_sample'])
        # A sheet holder knows the records and every public digest. None of the digests orders them.
        for value in public | {ai.SEED, run['batching']['seed']}:
            self.assertNotEqual(order(value, 'exclusion_sample'), self.groups['exclusion_sample'])
        # The digest of the answer table and the seed are different functions of it.
        self.assertNotEqual(run['ledger_sha256'], seed)

    def test_exclusion_sample_can_only_grow_and_keeps_the_planned_records(self):
        plan, drawn = self.samples, self.drawn
        self.assertEqual(plan['planned_exclusion_sample'], drawn)
        larger = ai.drawn_samples(self.rows, drawn + 200)
        self.assertEqual(larger['exclusion_sample'][:drawn], plan['exclusion_sample'])
        self.assertEqual((len(larger['exclusion_sample']), larger['planned_exclusion_sample']), (drawn + 200, drawn))
        self.assertEqual((larger['advance_sample'], larger['human']), (plan['advance_sample'], plan['human']))
        self.assertEqual(len(ai.drawn_samples(self.rows, 2400)['exclusion_sample']), 2400)
        for size in (0, drawn - 1, 2401, '400'):
            with self.assertRaisesRegex(ValueError, 'can only grow'):
                ai.drawn_samples(self.rows, size)

    def test_sheet_mixes_groups_and_shows_no_ai_answer(self):
        rows = ai.audit_sheet(D, MATERIAL, self.samples, 'R01')
        self.assertEqual({s.record_key(r) for r in rows}, ai.selected(self.samples))
        self.assertEqual([s.record_key(r) for r in rows], sorted(s.record_key(r) for r in rows))
        blank = {'decision', 'reason', 'duplicate_database', 'duplicate_identifier', 'locator', 'decided_on'}
        for row in rows[:50]:
            self.assertEqual(set(row), set(s.FIELDS + s.CONTEXT) - blank)
        text = s.as_csv(s.FIELDS + s.CONTEXT, rows)
        self.assertNotIn('Synthetic note', text)
        self.assertNotIn(self.samples['seed'], text)
        self.assertEqual(text.splitlines()[0].split(','), list(s.FIELDS + s.CONTEXT))
        # Sheet order is the key order of the queue, so a position says nothing about a group.
        position = {name: [ORDER[k] for k in self.groups[name]] for name in ('exclusion_sample', 'advance_sample')}
        self.assertNotEqual(position['exclusion_sample'], sorted(position['exclusion_sample']))


class Audit(Run):
    def audit(self, sheets, readers=('R01',), since=None, d=D):
        """The audit these returned sheets give once their decisions are sealed and counted."""
        paths = [self.sheet(f'sheet-{i}.csv', votes) for i, votes in enumerate(sheets)]
        votes = ai.returned(d, self.samples, paths, DAY, list(readers), since)
        return ai.audit_report(EDITION, self.rows, self.samples, list(readers), votes, DAY.isoformat())

    def test_no_verdict_and_no_count_by_group_before_every_selected_record_is_read(self):
        report = self.audit([self.votes()[:-7]])
        self.assertEqual((report['complete'], report['undecided']), (False, {'R01': 7}))
        self.assertEqual(
            set(report), {'edition', 'ledger_sha256', 'samples_sha256', 'reviewers', 'complete', 'undecided'}
        )
        # A record's group is its AI answer. Whichever row is left open, the report is the same.
        for name in ai.GROUPS:
            votes = [v for v in self.votes() if s.record_key(v) != self.groups[name][0]]
            left = self.audit([votes])
            self.assertEqual(left, dict(report, undecided={'R01': 1}))
            self.assertFalse(any(group in json.dumps(left) for group in ai.GROUPS))
        chosen = len(ai.selected(self.samples))
        self.assertEqual(self.audit([])['undecided'], {'R01': chosen})
        # The count a reader sees of their own progress is one number for each planned reader.
        self.assertEqual(ai.undecided(self.samples, ['R02', 'R01'], {}), {'R01': chosen, 'R02': chosen})

    def test_a_reader_who_read_part_of_the_sheet_cannot_turn_the_result(self):
        """Nine false exclusions fail here. A second reader who skips the sampled exclusions must not rescue it."""
        first = self.votes(missed=range(9), dropped=range(30))
        alone = self.audit([first])
        self.assertTrue(alone['complete'] and not alone['criterion_met'])
        second = [vote(tuple(k), 'R02', 'advance') for name in ('human', 'advance_sample') for k in self.samples[name]]
        both = self.audit([first, second], ('R01', 'R02'))
        self.assertEqual((both['complete'], both['undecided']), (False, {'R02': self.drawn}))
        self.assertNotIn('criterion_met', both)
        # Once the second reader has read everything, any advance counts, including a new false exclusion.
        second += [vote(k, 'R02', 'advance' if i == 20 else 'exclude') for i, k in enumerate(self.groups['exclusion_sample'])]
        both = self.audit([first, second], ('R01', 'R02'))
        self.assertTrue(both['complete'])
        self.assertEqual(both['reviewers'], ['R01', 'R02'])
        self.assertEqual(both['human_route']['advanced'], len(self.groups['human']))
        self.assertEqual(both['advance_check']['advanced'], ai.ADVANCE_SAMPLE)
        self.assertEqual(both['exclusion_audit']['false_exclusions'], 10)

    def test_criterion_and_limits_follow_from_the_counts(self):
        human = len(self.groups['human'])
        clean = self.audit([self.votes()])
        self.assertTrue(clean['complete'] and clean['criterion_met'])
        self.assertNotIn('undecided', clean)
        self.assertEqual(clean['run_on'], '2026-12-25')
        self.assertEqual(clean['human_route'], dict(read=human, advanced=(human + 2) // 3))
        self.assertEqual(clean['exclusion_audit']['false_exclusions'], 0)
        self.assertEqual(clean['advance_check']['lower_bound_in_frame'], ai.lower_count(900, 100, 100, FORTIETH))
        self.assertEqual(clean['recall_estimate'], 1.0)
        self.assertLess(clean['recall_lower_bound'], 1.0)
        self.assertEqual(clean['samples_sha256'], ai.samples_digest(self.samples))
        missed = self.audit([self.votes(missed=range(12), dropped=range(40))])
        self.assertFalse(missed['criterion_met'])
        self.assertEqual(missed['exclusion_audit']['false_exclusions'], 12)
        self.assertEqual(
            missed['exclusion_audit']['upper_bound_in_frame'], ai.upper_count(2400, self.drawn, 12, FORTIETH)
        )
        self.assertEqual(missed['advance_check']['advanced'], 60)
        expected = ai.limits((human + 2) // 3, (2400, self.drawn, 12), (900, 100, 60))
        self.assertEqual(missed['recall_lower_bound'], expected['recall_lower_bound'])
        self.assertNotEqual(missed['readings_sha256'], clean['readings_sha256'])

    def test_the_report_follows_from_the_decisions_alone(self):
        """Anyone who holds the answer table and the decisions computes the same audit."""
        votes = self.votes(missed=range(3), dropped=range(8))
        report = self.audit([votes])
        table = {}
        for row in votes:
            table.setdefault(s.record_key(row), {})[row['reviewer']] = {k: row[k] for k in s.FIELDS}
        text = ai.readings_text(table)
        self.assertEqual(report['readings_sha256'], sha256(text.encode()).hexdigest())
        again = ai.read_readings(text, FRAME, ai.selected(self.samples), ['R01'], DAY)
        self.assertEqual(again, table)
        self.assertEqual(ai.audit_report(EDITION, self.rows, self.samples, ['R01'], again, '2026-12-25'), report)
        # The published order is fixed, so the same decisions always give the same digest.
        self.assertEqual(ai.readings_text(dict(reversed(list(table.items())))), text)
        self.assertEqual(text.splitlines()[0].split(','), list(s.FIELDS))
        # The sealed decisions are held to the day each worksheet was written, as a returned sheet is.
        chosen = ai.selected(self.samples)
        self.assertEqual(ai.read_readings(text, FRAME, chosen, ['R01'], DAY, {'R01': '2026-12-25'}), table)
        with self.assertRaisesRegex(ValueError, 'dated 2026-12-25, before the worksheet was written on 2026-12-26'):
            ai.read_readings(text, FRAME, chosen, ['R01'], DAY, {'R01': '2026-12-26'})
        with self.assertRaisesRegex(ValueError, 'No worksheet was written for R01'):
            ai.read_readings(text, FRAME, chosen, ['R01'], DAY, {})

    def test_only_planned_readers_and_selected_records_count(self):
        votes = self.votes()
        with self.assertRaisesRegex(ValueError, 'R02 is not a planned reader'):
            self.audit([votes, self.votes('R02')])
        with self.assertRaisesRegex(ValueError, 'Invalid reviewer code'):
            self.audit([self.votes('AI-A')])
        for readers in ([], ['R01', 'R01'], ['AI-A'], ['r01']):
            with self.assertRaisesRegex(ValueError, 'Name each planned reader once'):
                self.audit([votes], readers)
        unsampled = next(k for k in KEYS[:2400] if k not in set(self.groups['exclusion_sample']))
        with self.assertRaisesRegex(ValueError, 'not on the audit worksheet'):
            self.audit([votes + [vote(unsampled, 'R01', 'advance')]])
        with self.assertRaisesRegex(ValueError, 'Repeated decision'):
            self.audit([votes, votes[:1]])
        with self.assertRaisesRegex(ValueError, 'first-stage reviewer decisions'):
            self.audit([[dict(v, role='adjudicator') for v in votes]])
        # Decisions already in the public ledger are not used. A reader returns the whole sheet.
        published = dict(D, decisions=[{k: v[k] for k in s.FIELDS} for v in votes[:40]])
        self.assertEqual(self.audit([votes[40:]], d=published)['undecided'], {'R01': 40})
        self.assertEqual(self.audit([votes], d=published), self.audit([votes]))

    def test_a_decision_cannot_be_older_than_the_readers_worksheet(self):
        votes = self.votes()
        self.assertTrue(self.audit([votes], since={'R01': '2026-12-25'})['complete'])
        with self.assertRaisesRegex(ValueError, 'dated 2026-12-22, before the worksheet was written on 2026-12-25'):
            self.audit([self.votes(day='2026-12-22')], since={'R01': '2026-12-25'})
        with self.assertRaisesRegex(ValueError, 'No worksheet was written for R01'):
            self.audit([votes], since={})
        # Dates are local days on two computers. A decision dated ahead of the day it is checked names both days.
        with self.assertRaisesRegex(ValueError, 'dated 2026-12-26, which is after 2026-12-25'):
            self.audit([self.votes(day='2026-12-26')], since={'R01': '2026-12-25'})

    def duplicates(self, pairs, code='R01'):
        """One reader's decisions, with some records closed as duplicates of others."""
        votes = []
        for row in self.votes(code):
            kept = pairs.get(s.record_key(row))
            if kept:
                row = dict(row, decision='exclude', reason='duplicate', duplicate_database=kept[0], duplicate_identifier=kept[1])
            votes.append(row)
        return votes

    def test_a_duplicate_names_a_record_the_same_reader_decides(self):
        """A duplicate is closed on the word of the record kept, so the same person must decide that record."""
        human, drawn = self.groups['human'], set(self.groups['exclusion_sample'])
        first, second, third = human[1], human[2], human[4]
        report = self.audit([self.duplicates({first: human[0], second: self.groups['exclusion_sample'][0]})])
        self.assertTrue(report['complete'])
        # Off the sheet the record kept may be one the AI readers set aside, which nobody would read.
        aside = next(k for k in KEYS[:2400] if k not in drawn)
        unread = next(k for k in KEYS[2400:3300] if k not in set(self.groups['advance_sample']))
        for kept in (aside, unread):
            with self.assertRaisesRegex(ValueError, 'duplicate of a record that is not on the worksheet. Decide it on its own text'):
                self.audit([self.duplicates({first: kept})])
        # The record kept is decided on its own. It is not a duplicate in turn, in a chain or in a circle.
        chain = 'R01 names a record as kept that is itself marked as a duplicate'
        for pairs in ({first: second, second: third}, {first: second, second: first}):
            with self.assertRaisesRegex(ValueError, chain):
                self.audit([self.duplicates(pairs)])
        # Each reader is held to this alone. Two readers may each keep the record the other closed.
        both = self.audit([self.duplicates({first: second}), self.duplicates({second: first}, 'R02')], ('R01', 'R02'))
        self.assertTrue(both['complete'])
        # The sealed decisions are held to the same rule as a returned sheet.
        table = {}
        for row in self.duplicates({first: second, second: third}):
            table.setdefault(s.record_key(row), {})[row['reviewer']] = {k: row[k] for k in s.FIELDS}
        with self.assertRaisesRegex(ValueError, chain):
            ai.read_readings(ai.readings_text(table), FRAME, ai.selected(self.samples), ['R01'], DAY)


class CatalogLinks(Audit):
    """Some records cannot be set aside, so the limit is also given without them.

    A reader can tell which they are: the catalog links them, or their text is incomplete or short."""

    linked = set(KEYS[2400:2600]) | set(KEYS[3300:3330])
    short = set(KEYS[2600:2650]) | set(KEYS[3330:3340])
    partial = set(KEYS[2650:2700]) | set(KEYS[3340:3350])

    def test_limit_without_catalog_links(self):
        votes = self.votes(missed=range(2), dropped=range(10))
        report = self.audit([votes])
        other = report['without_catalog_links']
        known = self.linked
        sample = self.groups['advance_sample']
        new = [k for k in sample if k not in known]
        self.assertEqual(other['advance_frame'], 700)
        self.assertEqual(other['advance_read'], len(new))
        self.assertTrue(0 < len(new) < ai.ADVANCE_SAMPLE)
        self.assertEqual(other['advance_advanced'], sum(i >= 10 for i, k in enumerate(sample) if k not in known))
        human = self.groups['human']
        self.assertEqual(other['human_advanced'], sum(i % 3 == 0 for i, k in enumerate(human) if k not in known))
        self.assertLess(other['human_advanced'], report['human_route']['advanced'])
        expected = ai.limits(
            other['human_advanced'], (2400, self.drawn, 2), (700, len(new), other['advance_advanced'])
        )
        self.assertEqual(other['lower_bound_in_frame'], expected['lower_bound_in_frame'])
        self.assertEqual(other['recall_lower_bound'], expected['recall_lower_bound'])
        self.assertLess(other['recall_lower_bound'], report['recall_lower_bound'])

    def test_limit_without_the_records_a_reader_can_tell_are_protected(self):
        votes = self.votes(missed=range(2), dropped=range(10))
        report = self.audit([votes])
        other, links = report['without_protected_records'], report['without_catalog_links']
        outside = self.linked | self.short | self.partial
        sample, human = self.groups['advance_sample'], self.groups['human']
        left = [k for k in sample if k not in outside]
        self.assertEqual(set(other), set(links))
        self.assertEqual(other['advance_frame'], 600)
        self.assertEqual(other['advance_read'], len(left))
        self.assertTrue(0 < len(left) < links['advance_read'])
        self.assertEqual(other['advance_advanced'], sum(i >= 10 for i, k in enumerate(sample) if k not in outside))
        self.assertEqual(other['human_advanced'], sum(i % 3 == 0 for i, k in enumerate(human) if k not in outside))
        self.assertLess(other['human_advanced'], links['human_advanced'])
        expected = ai.limits(
            other['human_advanced'], (2400, self.drawn, 2), (600, len(left), other['advance_advanced'])
        )
        self.assertEqual(other['lower_bound_in_frame'], expected['lower_bound_in_frame'])
        self.assertEqual(other['recall_lower_bound'], expected['recall_lower_bound'])
        # Each figure leaves out more than the one before. The criterion is judged on the first alone.
        self.assertLess(other['recall_lower_bound'], links['recall_lower_bound'])
        self.assertEqual(report['criterion_met'], report['recall_lower_bound'] >= report['recall_target'])
        # No protected record is among those set aside, so the exclusion sample is the same for all three.
        self.assertFalse(outside & set(KEYS[:2400]))


def marked(run, *reviewers, day='2026-12-25'):
    """A copy of a record as it stands once these readers hold a worksheet."""
    result = change(run, ('audit_plan', 'worksheets'), [dict(reviewer=r, written_on=day) for r in sorted(reviewers)])
    return dict(result, status=ai.status(result))


def closed(run, day='2026-12-25', digest='0' * 64):
    """A copy of a marked record as it stands once the decisions are sealed."""
    result = dict(run, sealed=dict(readings_sha256=digest, reviewers=sorted(run['audit_plan']['readers']), sealed_on=day))
    return dict(result, status=ai.status(result))


class PublicRecord(Run):
    def setUp(self):
        super().setUp()
        self.run = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, ['R01'])

    def test_record_holds_counts_and_digests_but_no_answers(self):
        ai.validate_run(D, self.run)
        text = json.dumps(self.run)
        self.assertIsNone(self.run['audit'])
        self.assertEqual(self.run['status'], ai.STATUS[None])
        self.assertEqual(self.run['instructions_text'], ai.INSTRUCTIONS.read_text(encoding='utf-8'))
        self.assertNotIn('Synthetic note', text)
        # No record of any of the three groups is named, whatever its length.
        for name in ai.GROUPS:
            self.assertFalse(any(json.dumps(k[1]) in text for k in self.groups[name]), name)
        plan = self.run['audit_plan']
        self.assertEqual(plan['worksheet_records'], len(ai.selected(self.samples)))
        self.assertEqual((plan['readers'], plan['exclusion_sample'], plan['advance_sample']), (['R01'], self.drawn, 100))
        # No worksheet is marked and no decision is sealed in a record that was just written.
        self.assertEqual((plan['worksheets'], self.run['sealed']), ([], None))
        # Before the audit the record gives totals only. Tables by reader, cause or source wait for the answer table.
        self.assertEqual(set(self.run['results']), set(ai.TOTALS))
        self.assertEqual(len(ai.TOTALS), 10)
        self.assertEqual(set(self.run) & (ai.AFTER | {'after_audit', 'known_records', 'sample_nonce'}), set())
        self.assertEqual(tuple(ai.detail(self.rows)), ai.TABLES)
        for word in ai.TABLES:
            self.assertNotIn(word, text)
        # Kappa waits too. With the public totals it would bound a count the record holds back.
        self.assertIn('kappa', ai.TABLES)
        self.assertNotIn('kappa', ai.TOTALS)
        self.assertEqual(self.run['results']['by_route'], dict(advance=900, exclude=2400, human=len(KEYS) - 3300))
        self.assertFalse(set(ai.DETAILS) & ai.RECORD)
        for extra in (dict(audit={}), dict(results={}), dict(known_records={}), dict(note='Anything else')):
            with self.assertRaisesRegex(ValueError, 'does not take'):
                ai.public_run(self.plan(), self.rows, self.samples, dict(DETAILS, **extra), ['R01'])

    def test_details_held_back_are_fixed_by_a_digest_and_stay_out_of_the_record(self):
        # Invented values. Nothing in a test is taken from a real reading.
        later = dict(trial=dict(advance=70707, exclude=80808, human=90909), note='Counts that would give the odds')
        details = dict(DETAILS, after_audit=later)
        run = ai.public_run(self.plan(), self.rows, self.samples, details, ['R01'])
        ai.validate_run(D, run)
        text = json.dumps(run)
        self.assertFalse('after_audit' in run or 'trial' in run or 'would give the odds' in text or '70707' in text)
        held = ai.held_back(self.samples, details)
        self.assertEqual({k: v for k, v in held.items() if k != 'salt'}, later)
        self.assertEqual(run['withheld_sha256'], ai.digest(held))
        self.assertNotEqual(run['withheld_sha256'], self.run['withheld_sha256'])
        # The salt follows from the private order, so the public digest cannot be searched for the counts.
        self.assertEqual(held['salt'], ai.digest([self.samples['seed'], 'held back']))
        self.assertNotIn(held['salt'], text)
        self.assertNotEqual(ai.digest(dict(later, salt='')), run['withheld_sha256'])
        for bad in ('text', ['a'], dict(salt='chosen')):
            with self.assertRaisesRegex(ValueError, 'named values'):
                ai.public_run(self.plan(), self.rows, self.samples, dict(DETAILS, after_audit=bad), ['R01'])

    def test_tampered_counts_changed_instructions_and_other_editions_fail(self):
        plan = self.run['audit_plan']
        table = {'PubMed set aside': 3}
        for path, value, message in [
            (('results', 'by_route', 'exclude'), 1, 'do not reconcile'),
            (('results', 'records'), 10, 'cover the queue'),
            (('results', 'not_sent'), 3, 'readings do not reconcile'),
            (('results', 'exclusion_same_reason'), 2401, 'reasons do not reconcile'),
            (('results', 'exclusion_reasons', 'a'), {'nonhuman': 2399}, 'reasons do not reconcile'),
            (('results', 'exclusion_reasons', 'b'), {'duplicate': 2400}, 'reasons do not reconcile'),
            (('results', 'exclusion_reasons', 'c'), {'nonhuman': 2400}, 'reasons do not reconcile'),
            (('inputs', 'frame_sha256'), '0' * 64, 'another queue'),
            (('inputs', 'instructions_sha256'), '0' * 64, 'instructions changed'),
            (('inputs', 'instructions'), 'docs/other-instructions.md', 'instructions changed'),
            (('inputs', 'stances_sha256'), '0' * 64, 'stances changed'),
            (('inputs', 'stances'), dict(ai.READERS, a='Another stance'), 'stances changed'),
            (('inputs', 'stances'), dict(ai.READERS, **table), 'stances changed'),
            (('inputs', 'text_sha256'), 'abc', 'Missing text_sha256'),
            (('audit_plan', 'worksheet_records'), 1, 'worksheet'),
            (('audit_plan', 'planned_exclusion_sample'), self.drawn - ai.STEP, 'differs from the plan'),
            (('audit_plan', 'recall_target'), 0.9, 'criterion or the planning values differ'),
            (('audit_plan', 'confidence'), 0.9, 'criterion or the planning values differ'),
            (('audit_plan', 'tolerated_false_exclusions'), 5, 'criterion or the planning values differ'),
            (('audit_plan', 'planning_advance_share'), 0.9, 'criterion or the planning values differ'),
            (('results', 'route_by_database'), {}, 'no other table'),
            (('results', 'kappa'), 0.9, 'no other table'),
            (('audit_plan', 'sample'), [], 'does not write'),
            (('inputs', 'answers'), {}, 'does not write'),
            (('batching', 'order'), [], 'does not write'),
            (('known_records',), {}, 'does not write'),
            (('sample_nonce_sha256',), '0' * 64, 'does not write'),
            # A table cannot ride in a field that holds counts or fixed text.
            (('results', 'by_text'), {ai.COMPLETE: len(KEYS) - 3, **table}, 'readings do not reconcile'),
            (('batching', 'batches'), {'a': 1, 'b': 1, **table}, 'batches differs'),
            (('batching', 'batches'), {'a': 1, 'b': {'advance': 1}}, 'whole number'),
            (('batching', 'size'), '25', 'whole number'),
            (('batching', 'seed'), ['a', 'b'], 'batches differs'),
            (('results', 'review_leads'), 1.5, 'whole number'),
            (('results', 'read_by_both'), float(len(KEYS)), 'whole number'),
            (('results', 'agreement'), 2.0, 'agreement is not a share'),
            (('results', 'agreement'), 1, 'agreement is not a share'),
            (('results', 'agreement'), True, 'agreement is not a share'),
            (('results', 'agreement'), None, 'agreement is not a share'),
            (('audit_plan', 'exclusion_sample'), float(self.drawn), 'whole number'),
            (('audit_plan', 'advance_sample'), 100.0, 'whole number'),
            (('audit_plan', 'tolerated_false_exclusions'), 2.0, 'whole number'),
            (('audit_plan', 'planned_exclusion_sample'), float(self.drawn), 'whole number'),
            (('audit_plan', 'worksheet_records'), float(plan['worksheet_records']), 'whole number'),
            (('results', 'review_leads'), -1, 'reasons do not reconcile'),
            (('results', 'exclusion_no_primary_evidence'), 2401, 'reasons do not reconcile'),
            (('audit_plan', 'readers'), [], 'planned human readers'),
            (('audit_plan', 'readers'), ['R01', 'R01'], 'planned human readers'),
            (('audit_plan', 'readers'), ['AI-A'], 'planned human readers'),
            (('audit_plan', 'readers'), 'R01', 'planned human readers'),
            (('edition',), '2026-12-22.2', 'another edition'),
            (('ledger_sha256',), 'abc', 'Missing ledger_sha256'),
            (('samples_sha256',), None, 'Missing samples_sha256'),
            (('withheld_sha256',), '', 'Missing withheld_sha256'),
            (('instructions_text',), 'Edited afterwards', 'archived instructions differ'),
            (('run_date_utc',), 'yesterday', 'details are incomplete'),
            (('run_date_utc',), '23 December 2026', 'details are incomplete'),
            (('run_date_utc',), 20261223, 'details are incomplete'),
            (('models',), {'a': 'x'}, 'details are incomplete'),
            (('status',), ai.STATUS[True], 'Status differs'),
            (('status',), ai.STATUS['reading'], 'Status differs'),
            (('status',), ai.STATUS['sealed'], 'Status differs'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                ai.validate_run(D, change(self.run, path, value))
        for fields, message in [
            (dict(exclusion_sample=2401, worksheet_records=plan['worksheet_records'] - self.drawn + 2401), 'the plan'),
            (dict(advance_sample=0, worksheet_records=plan['worksheet_records'] - 100), 'differs from the plan'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                ai.validate_run(D, change(self.run, ('audit_plan',), dict(plan, **fields)))
        for field in (
            'audit_plan',
            'results',
            'instructions_text',
            'run_date_utc',
            'withheld_sha256',
            'status',
            'sealed',
            'audit',
        ):
            with self.assertRaisesRegex(ValueError, 'lacks a field'):
                ai.validate_run(D, {k: v for k, v in self.run.items() if k != field})
        with self.assertRaisesRegex(ValueError, 'does not write'):
            ai.validate_run(D, change(self.run, ('audit_plan',), {k: v for k, v in plan.items() if k != 'worksheets'}))

    def test_the_marks_follow_the_plan_and_the_status_follows_the_marks(self):
        """A worksheet mark and a seal are part of the public record, so each is held to the plan."""
        two = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, ['R01', 'R02'])
        one = marked(two, 'R01')
        both = marked(two, 'R01', 'R02')
        sealed = closed(both)
        for run, text in [(one, 'reading'), (both, 'reading'), (sealed, 'sealed')]:
            ai.validate_run(D, run)
            validate(dict(D, ai_reading=run))
            self.assertEqual(run['status'], ai.STATUS[text])
        mark = lambda code, day='2026-12-25', **more: dict(reviewer=code, written_on=day, **more)
        for sheets in (
            [mark('R03')],
            [mark('R01'), mark('R01')],
            [mark('R02'), mark('R01')],
            [mark('R01', records=5)],
            [mark('R01', '2026-13-01')],
            [mark('R01', '23 December 2026')],
            # No worksheet is older than the AI reading. An earlier mark would admit earlier decisions.
            [mark('R01', '2026-12-21')],
            [mark('R01', '1999-01-01')],
            [dict(reviewer='R01')],
            ['R01'],
            dict(R01='2026-12-25'),
        ):
            run = change(two, ('audit_plan', 'worksheets'), sheets)
            with self.assertRaisesRegex(ValueError, 'worksheet mark is malformed|lacks a field'):
                ai.validate_run(D, dict(run, status=ai.STATUS['reading']))
        # A local day can trail the UTC day of the reading by one, and no further.
        ai.validate_run(D, marked(two, 'R01', day='2026-12-24'))
        with self.assertRaisesRegex(ValueError, 'dated before the AI reading'):
            ai.validate_run(D, marked(two, 'R01', day='2026-12-23'))
        # The reading is not older than the edition it read, so the day the marks are held to cannot be moved back.
        reviewed = date.fromisoformat(D['snapshot']['reviewed_utc'][:10])
        ai.validate_run(D, dict(two, run_date_utc=reviewed.isoformat()))
        for day in (date.fromordinal(reviewed.toordinal() - 1).isoformat(), '1999-01-02', '0001-01-01'):
            for run in (two, marked(two, 'R01', day='1999-01-01')):
                with self.assertRaisesRegex(ValueError, 'dated before the edition it read'):
                    ai.validate_run(D, dict(run, run_date_utc=day))
        # A reader who holds a worksheet cannot be dropped from the plan by editing the record.
        with self.assertRaisesRegex(ValueError, 'worksheet mark is malformed'):
            ai.validate_run(D, change(both, ('audit_plan', 'readers'), ['R01']))
        seal = sealed['sealed']
        for run in (
            closed(one),
            closed(two),
            dict(sealed, sealed=dict(seal, reviewers=['R01'])),
            dict(sealed, sealed=dict(seal, reviewers=['R02', 'R01'])),
            dict(sealed, sealed=dict(seal, readings_sha256='abc')),
            dict(sealed, sealed=dict(seal, sealed_on='2026-12-22')),
            dict(sealed, sealed=dict(seal, sealed_on='yesterday')),
            dict(sealed, sealed=dict(seal, false_exclusions=0)),
            dict(sealed, sealed={k: v for k, v in seal.items() if k != 'sealed_on'}),
            dict(sealed, sealed=['R01', 'R02']),
        ):
            with self.assertRaisesRegex(ValueError, 'seal is malformed|lacks a field'):
                ai.validate_run(D, run)
        # The status is never written by hand. It is read off the marks.
        for run in (dict(one, status=ai.STATUS[None]), dict(sealed, status=ai.STATUS['reading']), dict(two, sealed=seal)):
            with self.assertRaisesRegex(ValueError, 'Status differs'):
                ai.validate_run(D, run)

    def test_nothing_about_the_samples_or_the_audit_is_published_early(self):
        for extra in (dict(withheld={}), dict(results_after_audit=ai.detail(self.rows))):
            with self.assertRaisesRegex(ValueError, 'Published before the audit'):
                ai.validate_run(D, dict(self.run, **extra))
        table = ai.public_ledger(self.rows, self.samples)
        for texts in ((table, None), (None, 'Decisions'), (table, 'Decisions')):
            with self.assertRaisesRegex(ValueError, 'never before'):
                ai.validate_run(D, self.run, *texts)
        # A withheld table cannot go into the free text of the run details under its own name.
        for name in ai.TABLES:
            with self.assertRaisesRegex(ValueError, 'no other table'):
                ai.validate_run(D, dict(self.run, development=dict(note='Checked', tables={name: {}})))
        # An audit block cannot be written by hand. It needs sealed decisions and the tables it was computed from.
        invented = dict(
            ledger_sha256=self.run['ledger_sha256'],
            complete=False,
            criterion_met=True,
            recall_lower_bound=0.999,
            recall_target=0.5,
            exclusion_audit=dict(frame=10, read=5, false_exclusions=400, upper_bound_in_frame=1),
        )
        with self.assertRaisesRegex(ValueError, 'Status differs'):
            ai.validate_run(D, dict(self.run, audit=invented))
        with self.assertRaisesRegex(ValueError, 'An audit needs sealed decisions'):
            ai.validate_run(D, dict(self.run, audit=invented, status=ai.STATUS[True]))
        sealed = closed(marked(self.run, 'R01'))
        ai.validate_run(D, sealed)
        with self.assertRaisesRegex(ValueError, 'never before'):
            ai.validate_run(D, dict(sealed, audit=invented, status=ai.STATUS[True]))
        written = dict(sealed, audit=invented, status=ai.STATUS[True], results_after_audit=ai.detail(self.rows))
        with self.assertRaisesRegex(ValueError, 'not the sealed ones'):
            ai.validate_run(D, written, table, 'Decisions')

    def test_no_part_of_the_record_names_a_queue_record_before_the_audit(self):
        """As a text, inside a sentence, as a number or as a key, in any letter case and whatever its punctuation."""
        number = next(k[1] for k in self.groups['exclusion_sample'] if k[0] == 'PubMed' and len(k[1]) >= 6)
        dotted = next(k[1] for k in KEYS if not k[1].isalnum() and len(k[1]) >= 6 and k[1].upper() != k[1].lower())
        accession = ('GEO DataSets', 'GSE73072')
        self.assertIn(accession, FRAME)
        self.assertTrue(number.isdigit())
        for value in (
            number,
            int(number),
            f'PubMed {number} was excluded by both readers.',
            f'Records {number}, {accession[1]}.',
            {number: 'exclude'},
            [list(accession)],
            dotted,
            f'See ({dotted}).',
            # The catalog writes a PubMed source as PMID and the number. A prefix hides nothing.
            f'PMID{number}',
            f'pmid{number} and others',
            f'{number}abc',
            accession[1].lower(),
            dotted.upper(),
            dotted.lower(),
        ):
            with self.assertRaisesRegex(ValueError, 'names a queue record') as refused:
                ai.validate_run(D, dict(self.run, development=dict(note='Checked', records=value)))
            # The message names what was found, so a count that only equals an identifier can be traced.
            self.assertIn(str(refused.exception).rsplit(': ', 1)[1], (number, accession[1], dotted))
        # A registry number names its trial without its letters, however the two are joined.
        trial = next(k[1] for k in KEYS if re.fullmatch('[A-Za-z]+[0-9]{6,}', k[1]))
        letters, digits = re.fullmatch('([A-Za-z]+)([0-9]+)', trial).groups()
        for value in (f'{letters} {digits}', f'{letters}-{digits}', f'{letters.lower()}:{digits}', f'Trial number {digits}.'):
            with self.assertRaisesRegex(ValueError, f'names a queue record.*: {trial}$'):
                ai.validate_run(D, dict(self.run, development=dict(note=value)))
        # The check reads names and numbers. A number written with separators is one it does not see.
        ai.validate_run(D, dict(self.run, development=dict(note=f'{number[:2]},{number[2:]} and {digits[:3]} {digits[3:]}')))
        # An accession names its record when its letters and digits stand up to three characters apart, with any number of digits.
        series = next(k[1] for k in KEYS if re.fullmatch('[A-Za-z]+[1-9][0-9]{3,4}', k[1]) and len(k[1]) >= 6)
        head, tail = re.fullmatch('([A-Za-z]+)([0-9]+)', series).groups()
        for value in (f'{head} {tail}', f'{head}-{tail}', f'{head.lower()}: {tail}', f'({head}) {tail} was read'):
            with self.assertRaisesRegex(ValueError, f'names a queue record.*: {series}$'):
                ai.validate_run(D, dict(self.run, development=dict(note=value)))
        # So does one written with other punctuation or with none.
        dashed = next(k[1] for k in KEYS if k[0] == 'ArrayExpress')
        self.assertEqual(dashed.count('-'), 2)
        for value in (dashed.replace('-', ' '), dashed.replace('-', ''), dashed.lower().replace('-', '_'), dashed.replace('-', ' - ')):
            with self.assertRaisesRegex(ValueError, f'names a queue record.*: {dashed}$'):
                ai.validate_run(D, dict(self.run, development=dict(note=f'See {value}.')))
        # And a registry number without the zeros that lead it, as long as its letters stand with it.
        runs = {x for k in KEYS for x in re.findall('[0-9]+', k[1])}
        zeros = re.compile('([A-Za-z]+)0+([1-9][0-9]{5,})')
        padded = next(k[1] for k in KEYS if zeros.fullmatch(k[1]) and zeros.fullmatch(k[1]).group(2) not in runs)
        prefix, rest = zeros.fullmatch(padded).groups()
        with self.assertRaisesRegex(ValueError, f'names a queue record.*: {padded}$'):
            ai.validate_run(D, dict(self.run, development=dict(note=f'{prefix} {rest}')))
        # An identifier with punctuation and a number that begins with a zero is found as the queue writes it.
        mixed = next(k[1] for k in KEYS if re.search('[^A-Za-z0-9]0[0-9]', k[1]) and re.search('[A-Za-z]', k[1]))
        with self.assertRaisesRegex(ValueError, f'names a queue record.*: {re.escape(mixed)}$'):
            ai.validate_run(D, dict(self.run, development=dict(note=f'See {mixed}.')))
        # What the check does not see: letters and digits further apart or in separate fields, a number of
        # fewer than six digits without its letters, and a number without both its letters and its zeros.
        for value in (f'{head} and {tail}', f'{head}    {tail}', [head, tail], {head: int(tail)}, tail, int(tail), int(rest)):
            ai.validate_run(D, dict(self.run, development=dict(note='Checked', records=value)))
        # A longer number, a longer word or a digest that only contains an identifier names nothing.
        padded = (number + 'abcdef' * 11)[:64]
        self.assertRegex(padded, '^[a-f0-9]{64}$')
        for value in (
            f'{number}7',
            f'x{accession[1]}',
            int(number) * 1000,
            f'{self.run["ledger_sha256"]}',
            padded,
            f'The digest {padded} was checked.',
        ):
            ai.validate_run(D, dict(self.run, development=dict(note=value)))
        # A reader code is read like any other text, so a code cannot be an identifier or hold one.
        for code in (accession[1], f'R-{number}'):
            run = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, [code])
            for record in (run, marked(run, code), closed(marked(run, code))):
                with self.assertRaisesRegex(ValueError, 'names a queue record'):
                    ai.validate_run(D, record)

    def test_no_other_file_sits_beside_the_public_record(self):
        folder = ai.run_path(EDITION).parent
        folder.mkdir(parents=True)
        (folder / '.DS_Store').write_text('')
        ai.validate_run(D, self.run)
        # A hidden name is no exception. The answer table saved as a hidden file would be public all the same.
        for name in ('ledger.csv.tmp', 'notes.txt', 'samples.json', '.ledger.csv', '.notes'):
            (folder / name).write_text('Left behind')
            with self.assertRaisesRegex(ValueError, 'Another file sits beside'):
                ai.validate_run(D, self.run)
            (folder / name).unlink()
        ai.validate_run(D, self.run)

    def test_catalog_validates_a_recorded_reading(self):
        validate(dict(D, ai_reading=self.run))
        broken = deepcopy(self.run)
        broken['results']['by_route']['human'] += 1
        with self.assertRaisesRegex(ValueError, 'reconcile'):
            validate(dict(D, ai_reading=broken))
        # An emptied record is still a record. The build refuses it and does not take it for no reading.
        for empty in ({}, [], '', 0):
            with self.assertRaisesRegex(ValueError, 'lacks a field'):
                validate(dict(D, ai_reading=empty))
        validate(dict(D, ai_reading=None))

    def test_the_tables_of_a_reading_never_stand_without_its_record(self):
        data = self.root / 'data'
        folder = data / 'review/history' / EDITION / 'ai-screening'
        self.assertIsNone(ai_record(data, EDITION))
        folder.mkdir(parents=True)
        (folder / '.DS_Store').write_text('')
        self.assertIsNone(ai_record(data, EDITION))
        # An interrupted publication can leave the answer table. Without the record the build must still see it.
        for name in ('ledger.csv', 'readings.csv', 'run.json.tmp'):
            (folder / name).write_text('Left behind')
            with self.assertRaisesRegex(ValueError, f'stand without its record: {name}'):
                ai_record(data, EDITION)
            (folder / name).unlink()
        # An emptied or unreadable record is still a record. The build does not take it for no reading.
        whole = json.dumps(self.run)
        emptied = ('{}', 'null', '[]', '""', '0', '', whole[: len(whole) // 2])
        for text in emptied:
            (folder / 'run.json').write_text(text)
            with self.assertRaisesRegex(ValueError, 'record of the AI reading is empty or malformed. Restore it'):
                ai_record(data, EDITION)
        (folder / 'run.json').write_text(whole)
        self.assertEqual(ai_record(data, EDITION), self.run)
        # The commands refuse such a record too. Written over, it would lose its marks without notice.
        path = ai.run_path(EDITION)
        path.parent.mkdir(parents=True)
        for text in emptied:
            path.write_text(text)
            with self.assertRaisesRegex(ValueError, 'public record is empty or malformed. Restore it'):
                ai.standing(path)
        path.unlink()
        self.assertEqual(ai.standing(path), {})


class Steps(Run):
    """The order of the commands, with the public record kept in a temporary folder."""

    def setUp(self):
        super().setUp()
        self.folder = self.private('run')
        self.record = ai.run_path(EDITION)
        self.public = self.record.parent

    def private(self, name, rows=None):
        """A run folder as combine leaves it: the plan, the answer table and the samples the table gives."""
        rows = self.rows if rows is None else rows
        folder = self.root / name
        folder.mkdir()
        ai.save(folder / 'plan.json', self.plan())
        ai.write_ledger(folder / 'ledger.csv', rows)
        ai.save(folder / 'samples.json', ai.drawn_samples(rows))
        return folder

    def recorded(self, readers=('R01',), details=DETAILS, folder=None):
        return ai.record(D, folder or self.folder, details, list(readers))

    def issued(self, reviewer='R01', name=None, day=DAY, folder=None):
        return ai.issue(D, MATERIAL, folder or self.folder, reviewer, self.root / (name or f'sheet-{reviewer}.csv'), day)

    def returned(self, name='returned.csv', **options):
        return [self.sheet(name, self.votes(**options))]

    def sealed(self, day=DAY, folder=None, **options):
        return ai.seal(D, folder or self.folder, self.returned(**options), day)

    def published(self, day=DAY, folder=None):
        return ai.publish(D, folder or self.folder, day)

    def state(self, name):
        return json.loads((self.folder / name).read_text())

    def now(self):
        """The public record as it stands."""
        return json.loads(self.record.read_text())

    def names(self):
        return sorted(p.name for p in self.public.iterdir())

    def kept(self, folder=None):
        return sorted(p.name for p in (folder or self.folder).iterdir())

    def test_a_worksheet_needs_a_recorded_reading_and_a_planned_reader(self):
        with self.assertRaisesRegex(ValueError, 'Record the reading before'):
            self.issued()
        run = self.recorded()
        self.assertEqual(self.now(), run)
        self.assertEqual(self.names(), ['run.json'])
        with self.assertRaisesRegex(ValueError, 'R02 is not a planned reader'):
            self.issued('R02')
        self.assertEqual(self.now(), run)
        rows = self.issued()
        self.assertEqual(len(rows), run['audit_plan']['worksheet_records'])
        text = (self.root / 'sheet-R01.csv').read_text()
        self.assertEqual(text.splitlines()[0].split(','), list(s.FIELDS + s.CONTEXT))
        self.assertNotIn('Synthetic note', text)
        # The mark is public. It says who holds a sheet and since when, and nothing about the sheet.
        after = self.now()
        self.assertEqual(after, marked(run, 'R01'))
        self.assertEqual(after['audit_plan']['worksheets'], [dict(reviewer='R01', written_on='2026-12-25')])
        self.assertEqual(after['status'], ai.STATUS['reading'])
        ai.validate_run(D, after)
        self.assertEqual(self.names(), ['run.json'])
        # The run folder keeps no note of its own. Every lock is in the public record.
        self.assertEqual(self.kept(), ['ledger.csv', 'plan.json', 'samples.json', 'withheld.json'])
        with self.assertRaisesRegex(ValueError, 'already exists'):
            self.issued()
        # A lost sheet is written again. It is the same sheet, and the mark keeps its first date.
        again = self.issued(name='again.csv', day=date(2026, 12, 30))
        self.assertEqual((self.root / 'again.csv').read_text(), text)
        self.assertEqual((again, self.now()), (rows, after))

    def test_a_worksheet_shows_the_text_the_ai_readers_were_sent(self):
        run = self.recorded()
        later = cache(edit={KEYS[10]: dict(summary=LONG + ' A summary that arrived later.')})
        with self.assertRaisesRegex(ValueError, 'text differs'):
            ai.issue(D, later, self.folder, 'R01', self.root / 'sheet.csv', DAY)
        self.assertFalse((self.root / 'sheet.csv').exists())
        self.assertEqual(self.now(), run)
        # The digest of that text is public. A plan changed in the run folder no longer fits the record.
        ai.save(self.folder / 'plan.json', dict(self.plan(), text_sha256=ai.text_digest(later, KEYS)))
        for step in (lambda: ai.issue(D, later, self.folder, 'R01', self.root / 'sheet.csv', DAY), self.sealed):
            with self.assertRaisesRegex(ValueError, 'plan in this folder differs from the public record'):
                step()
        self.assertEqual(self.now(), run)

    def test_a_table_combined_under_other_safeguards_gets_no_worksheet(self):
        """The software can change after the answers are combined. The first worksheet is the last check."""
        key = self.groups['exclusion_sample'][0]
        text = cache(edit={key: dict(title='A trial of influenza vaccination')})
        ai.save(self.folder / 'plan.json', dict(self.plan(), text_sha256=ai.text_digest(text, KEYS)))
        run = self.recorded()
        # The table says the text names no exposure. The software now finds one.
        with self.assertRaisesRegex(ValueError, 'combined under other safeguards'):
            ai.issue(D, text, self.folder, 'R01', self.root / 'sheet.csv', DAY)
        self.assertFalse((self.root / 'sheet.csv').exists())
        self.assertEqual(self.now(), run)
        # The same holds for the part of the text a row says was retrieved.
        partial = cache(edit={key: dict(summary='')})
        ai.save(self.folder / 'plan.json', dict(self.plan(), text_sha256=ai.text_digest(partial, KEYS)))
        self.recorded()
        with self.assertRaisesRegex(ValueError, 'combined under other safeguards'):
            ai.issue(D, partial, self.folder, 'R01', self.root / 'sheet.csv', DAY)
        # Combined again under the present rule, the table gets its worksheet. Both readers gave
        # another reason, so the record stays set aside and only its flag changes.
        rows = [dict(r, exposure='yes') if s.record_key(r) == key else r for r in self.rows]
        self.record.unlink()
        (self.folder / 'ledger.csv').unlink()
        ai.write_ledger(self.folder / 'ledger.csv', rows)
        ai.save(self.folder / 'samples.json', ai.drawn_samples(rows))
        ai.save(self.folder / 'plan.json', dict(self.plan(), text_sha256=ai.text_digest(text, KEYS)))
        run = self.recorded()
        sheet = ai.issue(D, text, self.folder, 'R01', self.root / 'sheet.csv', DAY)
        self.assertEqual(len(sheet), run['audit_plan']['worksheet_records'])

    def test_a_table_changed_after_sampling_is_refused_at_every_step(self):
        run = self.recorded()
        rows = deepcopy(self.rows)
        rows[-1]['a_note'] = 'Edited after the samples were drawn'
        (self.folder / 'ledger.csv').unlink()
        ai.write_ledger(self.folder / 'ledger.csv', rows)
        for step in (self.issued, self.sealed, self.published):
            with self.assertRaisesRegex(ValueError, 'samples differ from the ones this ledger gives'):
                step()
        self.assertEqual(self.now(), run)

    def damaged(self):
        """An answer table of the right length with one record lost and another repeated outside the samples."""
        for i in range(0, 2400, 2):
            rows = deepcopy(self.rows)
            rows[i + 1] = dict(rows[i])
            try:
                ai.selected(ai.drawn_samples(rows))
            except ValueError:
                continue
            return rows, s.record_key(self.rows[i + 1])

    def test_the_answer_table_holds_every_queue_record_once(self):
        rows, lost = self.damaged()
        self.assertEqual(len(rows), len(KEYS))
        self.assertNotIn(lost, {s.record_key(r) for r in rows})
        folder = self.private('damaged', rows)
        with self.assertRaisesRegex(ValueError, 'does not hold every queue record exactly once'):
            self.recorded(folder=folder)
        self.assertFalse(self.record.exists())
        # A table damaged after it was recorded is refused at every later step.
        run = self.recorded()
        (self.folder / 'ledger.csv').unlink()
        ai.write_ledger(self.folder / 'ledger.csv', rows)
        for step in (self.issued, self.sealed, self.published):
            with self.assertRaisesRegex(ValueError, 'exactly once'):
                step()
        self.assertEqual(self.now(), run)
        # Had every step let it through, the check of the published record would still find the lost record.
        self.record.unlink()
        samples = ai.drawn_samples(rows)
        with patch.object(ai, 'check_frame', lambda d, rows: None):
            self.recorded(folder=folder)
            self.issued(folder=folder)
            ai.seal(D, folder, [self.sheet('returned.csv', self.votes(samples=samples))], DAY)
            run = self.published(folder=folder)
            ai.validate_run(D, run)
        self.assertNotIn(f'\n{lost[0]},{lost[1]},', (self.public / 'ledger.csv').read_text())
        with self.assertRaisesRegex(ValueError, 'exactly once'):
            ai.validate_run(D, run)

    def test_the_rows_of_the_answer_table_have_one_order(self):
        """The samples follow from the rows as they stand. The same rows in another order would give other samples."""
        for rows in ([self.rows[1], self.rows[0], *self.rows[2:]], self.rows[::-1]):
            self.assertEqual(sorted(map(s.record_key, rows)), KEYS)
            other = ai.drawn_samples(rows)
            self.assertNotEqual(other['seed'], self.samples['seed'])
            self.assertNotEqual(other['exclusion_sample'], self.samples['exclusion_sample'])
            with self.assertRaisesRegex(ValueError, 'exactly once, in key order'):
                ai.check_frame(D, rows)
        ai.check_frame(D, self.rows)
        folder = self.private('reordered', rows)
        with self.assertRaisesRegex(ValueError, 'exactly once, in key order'):
            self.recorded(folder=folder)
        self.assertFalse(self.record.exists())
        # A table put in another order after it was recorded is refused at every later step.
        run = self.recorded()
        (self.folder / 'ledger.csv').unlink()
        ai.write_ledger(self.folder / 'ledger.csv', rows)
        for step in (self.issued, self.sealed, self.published):
            with self.assertRaisesRegex(ValueError, 'in key order'):
                step()
        self.assertEqual(self.now(), run)
        # Had every step let it through, the check of the published record would still refuse the order.
        self.record.unlink()
        with patch.object(ai, 'check_frame', lambda d, rows: None):
            self.recorded(folder=folder)
            self.issued(folder=folder)
            ai.seal(D, folder, [self.sheet('returned.csv', self.votes(samples=other))], DAY)
            run = self.published(folder=folder)
            ai.validate_run(D, run)
        with self.assertRaisesRegex(ValueError, 'in key order'):
            ai.validate_run(D, run)

    def test_catalog_links_are_checked_until_a_person_reads_and_fixed_from_then_on(self):
        other = lambda d: {self.groups['human'][0]: 'other'}
        with patch.object(ai, 'known_records', other):
            with self.assertRaisesRegex(ValueError, 'catalog links in the answer table differ'):
                self.recorded()
        self.assertFalse(self.record.exists())
        run = self.recorded(['R01', 'R02'])
        with patch.object(ai, 'known_records', other):
            with self.assertRaisesRegex(ValueError, 'catalog links in the answer table differ'):
                self.issued()
        self.assertEqual(self.now(), run)
        self.issued()
        # Curation goes on while a person reads. A link the catalog makes after the first worksheet
        # blocks no step and changes no route, before publication or after it.
        with patch.object(ai, 'known_records', other):
            corrected = self.recorded(['R01', 'R02'], dict(DETAILS, tool='Corrected'))
            self.assertEqual(corrected['tool'], 'Corrected')
            self.issued('R02')
            sheets = [self.sheet('one.csv', self.votes()), self.sheet('two.csv', self.votes('R02'))]
            self.assertEqual(ai.progress(D, self.folder, sheets, DAY), {'R01': 0, 'R02': 0})
            ai.seal(D, self.folder, sheets, DAY)
            run = self.published()
            ai.validate_run(D, run)
            validate(dict(D, ai_reading=run))
        self.assertEqual(run['status'], ai.STATUS[True])

    def test_a_worksheet_holds_every_selected_record_or_is_not_written(self):
        """A decision already in the public ledger would leave a hole in the sheet and in the audit."""
        run = self.recorded()
        key = self.groups['exclusion_sample'][0]
        published = dict(D, decisions=[{k: v for k, v in vote(key, 'R01', 'exclude').items() if k in s.FIELDS}])
        with self.assertRaisesRegex(ValueError, 'before any first-stage decision is published'):
            ai.issue(published, MATERIAL, self.folder, 'R01', self.root / 'sheet.csv', DAY)
        self.assertFalse((self.root / 'sheet.csv').exists())
        self.assertEqual(self.now(), run)

    def test_a_worksheet_that_cannot_be_written_leaves_no_mark(self):
        run = self.recorded()
        blocked = self.root / 'a-file'
        blocked.write_text('Not a folder')
        with self.assertRaises(OSError):
            ai.issue(D, MATERIAL, self.folder, 'R01', blocked / 'sheet.csv', DAY)
        self.assertEqual((self.now(), self.names()), (run, ['run.json']))
        # The mark is put in place before the sheet. If the second step fails, the samples are fixed
        # and no draft is left. Writing the sheet again mends it, and the mark keeps its date.
        moving, moved = os.replace, []

        def stops(source, target):
            moved.append(Path(target).name)
            if len(moved) == 2:
                raise OSError('Interrupted')
            moving(source, target)

        with patch.object(ai.os, 'replace', stops), self.assertRaisesRegex(OSError, 'Interrupted'):
            self.issued()
        self.assertEqual(moved, ['run.json', 'sheet-R01.csv'])
        self.assertEqual((self.now(), self.names()), (marked(run, 'R01'), ['run.json']))
        self.assertEqual([p.name for p in self.root.glob('sheet-R01*')], [])
        with self.assertRaisesRegex(ValueError, 'A worksheet has been written'):
            ai.enlarge(D, self.folder, self.drawn + 100)
        rows = self.issued(day=date(2026, 12, 28))
        self.assertEqual(len(rows), run['audit_plan']['worksheet_records'])
        self.assertEqual(self.now(), marked(run, 'R01'))

    def test_the_sample_grows_only_before_a_worksheet_and_must_be_recorded_again(self):
        self.recorded()
        before, after = ai.enlarge(D, self.folder, self.drawn + 150)
        self.assertEqual(after['exclusion_sample'][: self.drawn], before['exclusion_sample'])
        self.assertEqual(self.state('samples.json'), after)
        with self.assertRaisesRegex(ValueError, 'Run record again'):
            self.issued()
        with self.assertRaisesRegex(ValueError, 'Run record again'):
            ai.progress(D, self.folder, [], DAY)
        run = self.recorded()
        self.assertEqual(
            (run['audit_plan']['exclusion_sample'], run['audit_plan']['planned_exclusion_sample']),
            (self.drawn + 150, self.drawn),
        )
        ai.validate_run(D, run)
        with self.assertRaisesRegex(ValueError, 'can only grow'):
            ai.enlarge(D, self.folder, self.drawn - ai.STEP)
        with self.assertRaisesRegex(ValueError, 'does not contain the present one'):
            ai.enlarge(D, self.folder, self.drawn + 100)
        published = dict(D, decisions=[{k: v for k, v in vote(KEYS[0], 'R05', 'advance').items() if k in s.FIELDS}])
        with self.assertRaisesRegex(ValueError, 'first-stage decision is already published'):
            ai.enlarge(published, self.folder, self.drawn + 300)
        self.assertEqual(len(self.issued()), len(ai.selected(after)))
        with self.assertRaisesRegex(ValueError, 'A worksheet has been written'):
            ai.enlarge(D, self.folder, self.drawn + 300)
        self.assertEqual(self.state('samples.json'), after)

    def test_a_tighter_criterion_needs_a_larger_sample_and_a_new_record(self):
        first = self.recorded()
        patcher = patch.object(ai, 'RECALL', Fraction(97, 100))
        patcher.start()
        ai.planned_size.cache_clear()
        self.addCleanup(ai.planned_size.cache_clear)
        self.addCleanup(patcher.stop)
        with self.assertRaisesRegex(ValueError, 'criterion or the planning values differ'):
            ai.validate_run(D, first)
        size = ai.planned_size(2400, 900)
        self.assertTrue(self.drawn < size < 2400)
        # The prepared sample is now smaller than the plan, so neither step accepts it.
        for step in (self.recorded, lambda: ai.enlarge(D, self.folder, self.drawn)):
            with self.assertRaisesRegex(ValueError, f'can only grow, from {size}'):
                step()
        ai.enlarge(D, self.folder, size)
        run = self.recorded()
        plan = run['audit_plan']
        self.assertEqual((plan['recall_target'], plan['planned_exclusion_sample'], plan['exclusion_sample']), (0.97, size, size))
        self.assertEqual(self.state('samples.json')['exclusion_sample'][: self.drawn], self.samples['exclusion_sample'])

    def test_the_first_worksheet_fixes_the_samples_the_readers_and_the_details_held_back(self):
        first = self.recorded()
        self.assertEqual(self.recorded(['R01', 'R02'])['audit_plan']['readers'], ['R01', 'R02'])
        self.assertEqual(self.recorded(), first)
        self.issued()
        fixed = self.now()
        self.assertEqual(fixed, marked(first, 'R01'))
        refused = 'The samples, the readers and the details held back are fixed'
        # Samples enlarged by hand after the sheet was written cannot be recorded.
        ai.save(self.folder / 'samples.json', ai.drawn_samples(self.rows, self.drawn + 100))
        with self.assertRaisesRegex(ValueError, refused):
            self.recorded()
        ai.save(self.folder / 'samples.json', self.samples)
        # No reader is added, dropped or exchanged once a reader holds a sheet.
        for readers in (['R02'], ['R01', 'R02'], ['R02', 'R01']):
            with self.assertRaisesRegex(ValueError, refused):
                self.recorded(readers)
        with self.assertRaisesRegex(ValueError, 'R02 is not a planned reader'):
            self.issued('R02')
        # The details held back have a public digest. They cannot be exchanged for others.
        with self.assertRaisesRegex(ValueError, refused):
            self.recorded(details=dict(DETAILS, after_audit=dict(note='Other counts')))
        self.assertEqual(self.now(), fixed)
        # The open run details can still be corrected. The marks stay.
        corrected = self.recorded(details=dict(DETAILS, tool='Corrected'))
        self.assertEqual((corrected['tool'], corrected['audit_plan']), ('Corrected', fixed['audit_plan']))
        self.assertEqual(self.recorded(), fixed)
        # A second run folder with the same answer table gains nothing. The locks are not in a folder.
        copy = self.private('copy')
        with self.assertRaisesRegex(ValueError, refused):
            self.recorded(['R01', 'R02'], folder=copy)
        with self.assertRaisesRegex(ValueError, 'A worksheet has been written'):
            ai.enlarge(D, copy, self.drawn + 100)
        self.assertEqual(self.recorded(folder=copy), fixed)
        self.assertEqual((self.now(), self.kept(copy)), (fixed, self.kept()))
        # A deleted record is written again without its marks, and only the history of the public
        # folder shows that. No decision can then be sealed, because no worksheet is on record.
        self.record.unlink()
        self.assertEqual(self.recorded(), first)
        with self.assertRaisesRegex(ValueError, 'No worksheet was written for R01'):
            self.sealed()

    def test_every_planned_reader_needs_a_worksheet_of_their_own(self):
        run = self.recorded(['R01', 'R02'])
        self.issued('R02')
        sheets = [self.sheet('one.csv', self.votes()), self.sheet('two.csv', self.votes('R02', missed=range(1)))]
        for step in (ai.progress, ai.seal):
            with self.assertRaisesRegex(ValueError, 'No worksheet was written for R01'):
                step(D, self.folder, sheets, DAY)
        chosen = len(ai.selected(self.samples))
        self.assertEqual(len(self.issued('R01')), chosen)
        # The marks are kept in the order of the reader codes, whoever was given a sheet first.
        self.assertEqual(self.now(), marked(run, 'R01', 'R02'))
        self.assertEqual(ai.progress(D, self.folder, sheets[:1], DAY), {'R01': 0, 'R02': chosen})
        with self.assertRaisesRegex(ValueError, re.escape(f"Rows still undecided: {{'R02': {chosen}}}")):
            ai.seal(D, self.folder, sheets[:1], DAY)
        self.assertIsNone(self.now()['sealed'])
        sealed = ai.seal(D, self.folder, sheets, DAY)
        self.assertEqual(sealed['sealed']['reviewers'], ['R01', 'R02'])
        report = self.published()['audit']
        self.assertEqual((report['reviewers'], report['exclusion_audit']['false_exclusions']), (['R01', 'R02'], 1))

    def test_a_record_of_another_answer_table_is_not_replaced_without_notice(self):
        first = self.recorded()
        other = deepcopy(self.rows)
        other[0]['a_note'] = 'Another reading'
        again = self.private('again', other)
        with self.assertRaisesRegex(ValueError, 'belongs to another answer table. Delete it before'):
            self.recorded(folder=again)
        self.assertEqual(self.now(), first)
        # The same answers combined in another folder give the same samples and the same record.
        self.assertEqual(self.recorded(folder=self.private('copy')), first)
        self.issued()
        with self.assertRaisesRegex(ValueError, 'belongs to another answer table. It marks a worksheet and is fixed'):
            self.recorded(folder=again)
        for step in (ai.progress, ai.seal):
            with self.assertRaisesRegex(ValueError, 'samples in this folder differ from the public record'):
                step(D, again, self.returned(), DAY)
        self.record.unlink()
        self.assertNotEqual(self.recorded(folder=again)['ledger_sha256'], first['ledger_sha256'])

    def test_samples_must_follow_from_the_ledger_at_every_step(self):
        edits = [
            lambda x: x.update(exclusion_frame=self.drawn),
            lambda x: x.update(advance_frame=100),
            lambda x: x.update(human=x['human'][:-100]),
            lambda x: x.update(exclusion_sample=x['exclusion_sample'][::-1]),
            lambda x: x['exclusion_sample'].__setitem__(0, list(KEYS[2399])),
            lambda x: x.update(ledger_sha256='0' * 64),
            lambda x: x.update(seed='0' * 64),
            lambda x: x.pop('seed'),
            lambda x: x.update(extra=1),
        ]
        for edit in edits:
            samples = deepcopy(self.samples)
            edit(samples)
            ai.save(self.folder / 'samples.json', samples)
            with self.assertRaisesRegex(ValueError, 'samples differ'):
                self.recorded()
        self.assertFalse(self.record.exists())
        ai.save(self.folder / 'samples.json', self.samples)
        ai.save(self.folder / 'plan.json', dict(self.plan(), records=60))
        with self.assertRaisesRegex(ValueError, 'whole queue'):
            self.recorded()
        ai.save(self.folder / 'plan.json', self.plan())
        run = self.recorded()
        self.issued()
        # After the record is written, samples edited in the run folder fit neither it nor the table.
        for edit in edits:
            samples = deepcopy(self.samples)
            edit(samples)
            ai.save(self.folder / 'samples.json', samples)
            for step in (self.sealed, self.published, lambda: self.issued('R01', 'other.csv')):
                with self.assertRaisesRegex(ValueError, 'samples'):
                    step()
        self.assertEqual(self.now(), marked(run, 'R01'))

    def test_the_edition_must_be_the_one_that_was_read(self):
        """A returned sheet names its edition, and the record is kept under it. A later catalog fits neither."""
        later = dict(D, snapshot=dict(D['snapshot'], version='2026-12-30.1'))
        sheets = self.returned()
        steps = [
            lambda: ai.record(later, self.folder, DETAILS, ['R01']),
            lambda: ai.enlarge(later, self.folder, self.drawn + 100),
            lambda: ai.issue(later, MATERIAL, self.folder, 'R01', self.root / 'later.csv', DAY),
            lambda: ai.progress(later, self.folder, sheets, DAY),
            lambda: ai.seal(later, self.folder, sheets, DAY),
            lambda: ai.publish(later, self.folder, DAY),
        ]
        for when in ('before the record', 'after the record', 'after the worksheet', 'after the seal'):
            for step in steps:
                with self.assertRaisesRegex(ValueError, f'belongs to edition {EDITION} and the catalog is at 2026-12-30.1'):
                    step()
            if when == 'before the record':
                self.recorded()
            elif when == 'after the record':
                self.issued()
            elif when == 'after the worksheet':
                ai.seal(D, self.folder, sheets, DAY)
        self.assertFalse((self.root / 'later.csv').exists())
        # In a checkout of the edition that was read, the reading is finished as usual.
        self.assertEqual(self.published()['status'], ai.STATUS[True])

    def test_decisions_are_sealed_before_anything_is_counted(self):
        self.recorded()
        self.issued()
        before = self.now()
        part = [self.sheet('part.csv', self.votes()[:-5])]
        self.assertEqual(ai.progress(D, self.folder, part, DAY), {'R01': 5})
        with self.assertRaisesRegex(ValueError, re.escape("Rows still undecided: {'R01': 5}")):
            ai.seal(D, self.folder, part, DAY)
        with self.assertRaisesRegex(ValueError, 'Seal the decisions before the audit is published'):
            self.published()
        early = [self.sheet('early.csv', self.votes(day='2026-12-22'))]
        for step in (ai.progress, ai.seal):
            with self.assertRaisesRegex(ValueError, 'dated 2026-12-22, before the worksheet was written on 2026-12-25'):
                step(D, self.folder, early, DAY)
        # A reader whose clock is a day ahead of the one that seals is told both days.
        ahead = [self.sheet('ahead.csv', self.votes(day='2026-12-26'))]
        for step in (ai.progress, ai.seal):
            with self.assertRaisesRegex(ValueError, 'dated 2026-12-26, which is after 2026-12-25'):
                step(D, self.folder, ahead, DAY)
        self.assertEqual(ai.progress(D, self.folder, ahead, date(2026, 12, 26)), {'R01': 0})
        # A reader who checks a finished sheet learns that it is finished. Nothing is counted or kept.
        finished = self.returned('finished.csv', missed=range(12), dropped=range(40))
        self.assertEqual(ai.progress(D, self.folder, finished, DAY), {'R01': 0})
        self.assertEqual((self.now(), self.names()), (before, ['run.json']))
        self.assertEqual(self.kept(), ['ledger.csv', 'plan.json', 'samples.json', 'withheld.json'])
        # The seal puts the digest of the decisions into the public record. It counts nothing, so the
        # record still holds no audit, and what it gains is one mark and a new status.
        run = self.sealed(missed=range(12), dropped=range(40))
        text = (self.folder / 'readings.csv').read_text()
        seal = dict(readings_sha256=sha256(text.encode()).hexdigest(), reviewers=['R01'], sealed_on='2026-12-25')
        self.assertEqual(run, dict(before, sealed=seal, status=ai.STATUS['sealed']))
        self.assertEqual((self.now(), self.names()), (run, ['run.json']))
        self.assertIsNone(run['audit'])
        ai.validate_run(D, run)
        validate(dict(D, ai_reading=run))
        self.assertEqual(len(text.splitlines()), 1 + run['audit_plan']['worksheet_records'])
        # Other decisions cannot be sealed in their place, and a sheet that advances everything is no exception.
        for name, votes in [
            ('changed.csv', self.votes(dropped=range(40))),
            ('all.csv', [dict(v, decision='advance', reason='') for v in self.votes()]),
        ]:
            with self.assertRaisesRegex(ValueError, 'Other decisions are already sealed. The seal is set once'):
                ai.seal(D, self.folder, [self.sheet(name, votes)], DAY)
        with self.assertRaisesRegex(ValueError, 'Rows still undecided'):
            ai.seal(D, self.folder, part, DAY)
        with self.assertRaisesRegex(ValueError, 'The human decisions are sealed'):
            ai.progress(D, self.folder, finished, DAY)
        self.assertEqual((self.now(), (self.folder / 'readings.csv').read_text()), (run, text))
        # Nothing else changes after the seal either.
        for step, message in [
            (lambda: self.recorded(['R01', 'R02']), 'are fixed'),
            (lambda: self.recorded(details=dict(DETAILS, after_audit=dict(note='Other counts'))), 'are fixed'),
            (lambda: ai.enlarge(D, self.folder, self.drawn + 100), 'A worksheet has been written'),
            (lambda: self.issued('R01', 'late.csv'), 'decisions are sealed. No worksheet is written after that'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                step()
        self.assertEqual(self.recorded(), run)
        # Sealing the same decisions again on a later day restores a lost copy and changes nothing.
        (self.folder / 'readings.csv').unlink()
        with self.assertRaisesRegex(ValueError, 'not the sealed ones. Seal the same sheets again'):
            self.published()
        self.assertEqual(ai.seal(D, self.folder, finished, date(2026, 12, 30)), run)
        self.assertEqual((self.now(), (self.folder / 'readings.csv').read_text()), (run, text))
        # A second run folder cannot seal other decisions or publish another audit. It can only
        # publish the audit of the sealed decisions, the same one the first folder gives.
        copy = self.private('copy')
        with self.assertRaisesRegex(ValueError, 'Other decisions are already sealed'):
            ai.seal(D, copy, self.returned('changed.csv', dropped=range(40)), DAY)
        with self.assertRaisesRegex(ValueError, 'not the sealed ones'):
            self.published(folder=copy)
        ai.seal(D, copy, finished, DAY)
        self.recorded(folder=copy)
        self.assertEqual(self.kept(copy), self.kept())
        result = self.published(folder=copy)
        self.assertEqual((result['status'], result['sealed']), (ai.STATUS[False], seal))
        self.assertEqual(result['audit']['exclusion_audit']['false_exclusions'], 12)

    def test_publication_counts_the_sealed_decisions_and_releases_everything(self):
        later = dict(trial=dict(advance=70707), note='Held back')
        before = self.recorded(details=dict(DETAILS, after_audit=later))
        self.issued()
        sheets = self.returned(missed=range(1), dropped=range(5))
        sealed = ai.seal(D, self.folder, sheets, date(2026, 12, 26))
        self.assertEqual(self.names(), ['run.json'])
        run = self.published(date(2026, 12, 27))
        self.assertEqual(run['status'], ai.STATUS[True])
        self.assertEqual(self.now(), run)
        self.assertEqual(self.names(), ['ledger.csv', 'readings.csv', 'run.json'])
        # The audit is the one the sealed decisions give. It is dated on the day it was counted.
        votes = ai.returned(D, self.samples, sheets, DAY, ['R01'])
        self.assertEqual(run['audit'], ai.audit_report(EDITION, self.rows, self.samples, ['R01'], votes, '2026-12-27'))
        self.assertEqual(run['audit']['exclusion_audit']['false_exclusions'], 1)
        self.assertEqual((run['sealed'], run['audit']['run_on']), (sealed['sealed'], '2026-12-27'))
        self.assertEqual(run['audit']['readings_sha256'], run['sealed']['readings_sha256'])
        self.assertEqual(run['audit_plan'], sealed['audit_plan'])
        self.assertNotIn(json.dumps(self.samples['exclusion_sample'][0]), json.dumps(run['audit']))
        self.assertEqual(run['results_after_audit'], ai.detail(self.rows))
        self.assertEqual(tuple(run['results_after_audit']), ai.TABLES)
        self.assertEqual(run['withheld'], dict(later, salt=ai.digest([self.samples['seed'], 'held back'])))
        self.assertEqual(ai.digest(run['withheld']), before['withheld_sha256'])
        table = list(csv.DictReader(io.StringIO((self.public / 'ledger.csv').read_text())))
        self.assertEqual(tuple(table[0]), ai.LEDGER + ('audit_group',))
        self.assertEqual(len(table), len(KEYS))
        marks = {name: {s.record_key(r) for r in table if r['audit_group'] == name} for name in ai.GROUPS[1:]}
        self.assertEqual(marks, {name: set(self.groups[name]) for name in ai.GROUPS[1:]})
        self.assertEqual(sum(r['audit_group'] == '' for r in table), len(KEYS) - self.drawn - 100)
        # The sealed decisions are public, one row for each record and reader.
        readings = (self.public / 'readings.csv').read_text()
        self.assertEqual(readings, (self.folder / 'readings.csv').read_text())
        self.assertEqual(sha256(readings.encode()).hexdigest(), run['sealed']['readings_sha256'])
        cast = list(csv.DictReader(io.StringIO(readings)))
        self.assertEqual(tuple(cast[0]), s.FIELDS)
        self.assertEqual(len(cast), before['audit_plan']['worksheet_records'])
        ai.validate_run(D, run)
        validate(dict(D, ai_reading=run))
        # Anyone can now draw the samples again from the public table and count the decisions again.
        plain = [{c: r[c] for c in ai.LEDGER} for r in table]
        again = ai.drawn_samples(plain, run['audit_plan']['exclusion_sample'])
        self.assertEqual(ai.samples_digest(again), before['samples_sha256'])
        advanced = {s.record_key(r) for r in cast if r['decision'] == 'advance'}
        counts = ai.tally(plain, again, advanced)
        self.assertEqual({k: run['audit'][k] for k in counts}, counts)
        # No row of this table is protected, so the three figures are one.
        self.assertEqual(counts['without_protected_records'], counts['without_catalog_links'])
        self.assertEqual(counts['without_protected_records']['recall_lower_bound'], counts['recall_lower_bound'])
        # A published audit is the end. No step runs after it, from this folder or from another.
        for folder in (self.folder, self.private('copy')):
            for step, message in [
                (lambda: self.published(folder=folder), 'already published'),
                (lambda: self.recorded(folder=folder), 'already published'),
                (lambda: ai.enlarge(D, folder, self.drawn + 100), 'samples are fixed'),
                (lambda: self.issued('R01', 'late.csv', folder=folder), 'audit is published'),
                (lambda: ai.seal(D, folder, sheets, DAY), 'audit is published'),
                (lambda: ai.progress(D, folder, sheets, DAY), 'audit is published'),
            ]:
                with self.assertRaisesRegex(ValueError, message):
                    step()
        self.assertEqual(self.now(), run)

    def test_publication_needs_the_details_held_back_and_says_how_to_restore_them(self):
        details = dict(DETAILS, after_audit=dict(note='Held back'))
        self.recorded(details=details)
        self.issued()
        before = self.sealed()
        kept = (self.folder / 'withheld.json').read_text()
        (self.folder / 'withheld.json').unlink()
        with self.assertRaisesRegex(ValueError, 'details held back are missing from the run folder or differ'):
            self.published()
        for text in (kept.replace('Held back', 'Other counts'), kept[: len(kept) // 2], '', 'null'):
            (self.folder / 'withheld.json').write_text(text)
            with self.assertRaisesRegex(ValueError, 'Run record again with the same readers and the details file'):
                self.published()
        self.assertEqual((self.now(), self.names()), (before, ['run.json']))
        # Other details cannot take their place. The first ones restore the file, and the record stays as it was.
        for other in (DETAILS, dict(DETAILS, after_audit=dict(note='Held  back'))):
            with self.assertRaisesRegex(ValueError, 'details held back are fixed'):
                self.recorded(details=other)
        self.assertEqual(self.recorded(details=details), before)
        self.assertEqual((self.folder / 'withheld.json').read_text(), kept)
        self.assertEqual(self.published()['withheld']['note'], 'Held back')

    def test_an_emptied_public_record_stops_every_command(self):
        """Written over, an emptied record would lose its marks without notice."""
        self.recorded()
        self.issued()
        kept = self.record.read_text()
        steps = (
            self.recorded,
            self.issued,
            lambda: ai.progress(D, self.folder, self.returned(), DAY),
            self.sealed,
            self.published,
            lambda: ai.enlarge(D, self.folder, self.drawn + ai.STEP),
        )
        for text in ('{}', 'null', '[]', '', kept[: len(kept) // 2]):
            self.record.write_text(text)
            for step in steps:
                with self.assertRaisesRegex(ValueError, 'public record is empty or malformed. Restore it'):
                    step()
            self.assertEqual(self.record.read_text(), text)
        self.record.write_text(kept)
        self.assertEqual(self.recorded(), json.loads(kept))

    def test_the_day_of_the_reading_cannot_be_moved_past_the_edition_or_a_mark(self):
        self.recorded()
        self.issued()
        before = self.now()
        # Earlier than the edition, the day would admit earlier marks. Later than a mark allows, it would undo one.
        for day, message in [('2020-01-01', 'dated before the edition it read'), ('2026-12-27', 'dated before the AI reading')]:
            with self.assertRaisesRegex(ValueError, message):
                self.recorded(details=dict(DETAILS, run_date_utc=day))
            self.assertEqual(self.now(), before)
        self.assertEqual(self.recorded(details=dict(DETAILS, run_date_utc='2026-12-26'))['run_date_utc'], '2026-12-26')

    def test_the_reports_follow_the_state_of_the_record(self):
        """The front page and the progress report say where the reading stands and give no count early."""
        page = lambda run: '\n'.join(map(str, render.ai_reading(dict(D, ai_reading=run))))
        line = lambda run: render.ai_status(dict(D, ai_reading=run))
        self.assertEqual((render.ai_reading(dict(D, ai_reading=None)), line(None)), ([], ''))
        run = self.recorded(details=dict(DETAILS, run_date_utc='2026-12-25'))
        self.recorded_before = run
        sheet = f'{run["audit_plan"]["worksheet_records"]:,}'
        self.assertIn('The human reading and the audit are pending.', page(run))
        self.assertIn(f'a person would read {sheet} records', line(run))
        self.issued()
        run = self.now()
        self.assertIn('**Human reading.** A worksheet was written for R01 on 2026-12-25.', page(run))
        self.assertIn(f'a person is reading {sheet} records', line(run))
        run = ai.seal(D, self.folder, self.returned(missed=range(1), dropped=range(5)), date(2026, 12, 26))
        self.assertIn('**Human reading.** The decisions of R01 were sealed on 2026-12-26.', page(run))
        self.assertIn('nothing has been counted', page(run))
        self.assertIn(f'a person has read {sheet} records', line(run))
        self.assertIn('sealed and not yet counted', line(run))
        # Before the audit no report gives kappa, a result or a link to a table that is not yet public.
        for early in (self.recorded(), marked(self.recorded(), 'R01'), run):
            text = page(early) + line(early)
            for word in ('κ', 'kappa', '**Audit.**', 'ledger.csv', 'readings.csv', 'The criterion was'):
                self.assertNotIn(word, text)
            self.assertIn('must not open the local run folder', text)
        run = self.published(date(2026, 12, 27))
        text = page(run)
        self.assertIn(f'(κ {run["results_after_audit"]["kappa"]:.2f})', text)
        self.assertIn('**Audit.** Every planned reader (R01) decided', text)
        self.assertIn('The decisions were sealed on 2026-12-26 and counted on 2026-12-27.', text)
        self.assertIn('they advanced 1.', text)
        self.assertIn('The criterion was met.', text)
        self.assertIn('ledger.csv', text)
        self.assertIn('readings.csv', text)
        self.assertNotIn('pending', text)
        self.assertEqual(line(run), ' The AI first reading has been audited. See the review progress.')
        # After the audit the section says what happened and no longer what will happen.
        for stale in ('takes effect when', 'only if that audit meets', 'If the criterion is missed', 'therefore reads'):
            self.assertIn(stale, page(self.recorded_before))
            self.assertNotIn(stale, text)
        for said in (
            'The audit is complete and its result is given below.',
            'Protocol 1.1 stays in effect until the owner adopts the proposal.',
            'The audit met the recall criterion, so the rest can be set aside.',
            f'Each human reader read **{sheet} records** without seeing an AI answer, in place of',
            'The record planned one human reader.',
        ):
            self.assertIn(said, text)
        # The lower limit is given three ways, each leaving out more of the records that cannot be set aside.
        audit = run['audit']
        self.assertIn(
            f'The lower bound for recall is {audit["recall_lower_bound"]:.1%} against a criterion of 95%. It is '
            f'{audit["without_catalog_links"]["recall_lower_bound"]:.1%} without the records the catalog already '
            f'linked to a study, and {audit["without_protected_records"]["recall_lower_bound"]:.1%} when records '
            'with incomplete text or a short summary are left out as well.',
            text,
        )
        # A limit is undefined only when nothing could have been advanced. The report says so and does not fail.
        blank = deepcopy(run)
        for part in (blank['audit'], blank['audit']['without_catalog_links'], blank['audit']['without_protected_records']):
            part['recall_lower_bound'] = None
        self.assertIn(
            'The lower bound for recall is undefined against a criterion of 95%. It is undefined without the records '
            'the catalog already linked to a study, and undefined when records',
            page(blank),
        )

    def test_the_status_line_counts_the_planned_readers(self):
        line = lambda run: render.ai_status(dict(D, ai_reading=run))
        one = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, ['R01'])
        two = ai.public_run(self.plan(), self.rows, self.samples, DETAILS, ['R01', 'R02'])
        sheet = f'{one["audit_plan"]["worksheet_records"]:,}'
        for run, words in [
            (one, f'a person would read {sheet} records without seeing an AI answer and about'),
            (marked(one, 'R01'), f'a person is reading {sheet} records'),
            (closed(marked(one, 'R01')), f'a person has read {sheet} records'),
            (two, f'each of 2 readers would read {sheet} records without seeing an AI answer and one of them about'),
            (marked(two, 'R01'), f'each of 2 readers is reading {sheet} records'),
            (closed(marked(two, 'R01', 'R02')), f'each of 2 readers has read {sheet} records'),
        ]:
            self.assertIn(words, line(run))
            self.assertIn('No AI answer counts as a decision.', line(run))
        self.assertIn('Each reads', line(two))
        self.assertNotIn('Each reads', line(one))

    def test_only_the_sealed_decisions_are_counted(self):
        """Publication reads the decisions kept at the seal and holds them to its digest."""
        self.recorded()
        self.issued()
        before = self.sealed(missed=range(12), dropped=range(40))
        kept = (self.folder / 'readings.csv').read_text()
        first, rest = kept.split('\n', 1)
        other = ai.readings_text(ai.returned(D, self.samples, self.returned('other.csv'), DAY, ['R01']))
        for edited in (
            kept.replace(',advance,,', ',exclude,nonhuman,', 1),
            first + '\n' + rest.split('\n', 1)[1],
            other,
            '',
        ):
            (self.folder / 'readings.csv').write_text(edited)
            with self.assertRaisesRegex(ValueError, 'decisions in the run folder are not the sealed ones'):
                self.published()
        self.assertEqual((self.now(), self.names()), (before, ['run.json']))
        (self.folder / 'readings.csv').write_text(kept)
        run = self.published()
        self.assertEqual(run['status'], ai.STATUS[False])
        self.assertEqual((self.public / 'readings.csv').read_text(), kept)

    def test_a_missed_criterion_is_published_as_missed(self):
        self.recorded()
        self.issued()
        self.sealed(missed=range(30), dropped=range(40))
        run = self.published()
        self.assertFalse(run['audit']['criterion_met'])
        self.assertEqual(run['status'], ai.STATUS[False])
        self.assertEqual(self.names(), ['ledger.csv', 'readings.csv', 'run.json'])
        ai.validate_run(D, run)
        # The report says what the missed criterion means for the records set aside and for the work.
        text = '\n'.join(map(str, render.ai_reading(dict(D, ai_reading=run))))
        rest = 2400 - self.drawn
        for said in (
            'The audit missed the recall criterion, so every planned reader reads the rest as well.',
            f'Because the criterion was missed, each reader reads the other {rest:,} records set aside as well',
            'The criterion was not met, so no AI exclusion stands without a human reading.',
        ):
            self.assertIn(said, text)
        for unsaid in ('can be set aside', 'in place of', 'only if that audit meets'):
            self.assertNotIn(unsaid, text)
        with self.assertRaisesRegex(ValueError, 'Status differs'):
            ai.validate_run(D, dict(run, status=ai.STATUS[True]))

    def test_an_interrupted_publication_leaves_no_draft_and_can_be_finished(self):
        self.recorded()
        self.issued()
        before = self.sealed()
        writing = Path.write_bytes

        def no_room(path, data):
            if path.name == 'readings.csv.tmp':
                raise OSError('No space left')
            return writing(path, data)

        with patch.object(Path, 'write_bytes', no_room), self.assertRaisesRegex(OSError, 'No space'):
            self.published()
        self.assertEqual((self.names(), self.now()), (['run.json'], before))
        moving, moved = os.replace, []

        def stops(source, target):
            moved.append(Path(target).name)
            if len(moved) == 2:
                raise OSError('Interrupted')
            moving(source, target)

        with patch.object(ai.os, 'replace', stops), self.assertRaisesRegex(OSError, 'Interrupted'):
            self.published()
        # The answer table is out and the record still says the decisions are sealed. No draft is left.
        self.assertEqual((self.names(), moved), (['ledger.csv', 'run.json'], ['ledger.csv', 'readings.csv']))
        self.assertEqual(self.now(), before)
        with self.assertRaisesRegex(ValueError, 'interrupted, delete both files and publish again'):
            ai.validate_run(D, self.now())
        (self.public / 'ledger.csv').unlink()
        ai.validate_run(D, self.now())
        run = self.published(date(2026, 12, 28))
        self.assertEqual((run['status'], self.names()), (ai.STATUS[True], ['ledger.csv', 'readings.csv', 'run.json']))
        self.assertEqual(run['audit']['run_on'], '2026-12-28')
        ai.validate_run(D, run)

    def test_the_published_tables_and_audit_are_checked_against_each_other(self):
        self.recorded()
        self.issued()
        ai.seal(D, self.folder, self.returned(missed=range(1), dropped=range(5)), date(2026, 12, 26))
        run = self.published(date(2026, 12, 27))
        table = (self.public / 'ledger.csv').read_text()
        readings = (self.public / 'readings.csv').read_text()
        audit = run['audit']
        differs = 'audit differs from the published decisions'
        for path, value, message in [
            (('audit', 'exclusion_audit', 'false_exclusions'), 0, differs),
            (('audit', 'exclusion_audit', 'frame'), 2000, differs),
            (('audit', 'exclusion_audit', 'read'), self.drawn - 1, differs),
            (('audit', 'exclusion_audit', 'upper_bound_in_frame'), 1, differs),
            (('audit', 'human_route', 'advanced'), audit['human_route']['advanced'] + 300, differs),
            (('audit', 'advance_check', 'advanced'), 100, differs),
            (('audit', 'recall_lower_bound'), 0.9999, differs),
            (('audit', 'recall_target'), 0.5, differs),
            (('audit', 'complete'), False, differs),
            (('audit', 'reviewers'), ['R01', 'R02'], differs),
            (('audit', 'samples_sha256'), '0' * 64, differs),
            (('audit', 'readings_sha256'), '0' * 64, differs),
            (('audit', 'edition'), '1999-01-01.1', differs),
            (('audit', 'invented'), 1, differs),
            # The days are the values the tables cannot give. They are held to their order: no decision
            # before its worksheet, no seal before a decision and no count before the seal.
            (('audit', 'run_on'), '2026-12-25', 'dated before the seal'),
            (('audit', 'run_on'), 'yesterday', 'no valid date'),
            (('sealed', 'sealed_on'), '2026-12-28', 'dated before the seal'),
            (('sealed', 'sealed_on'), '2026-12-22', 'seal is malformed'),
            (('audit_plan', 'worksheets'), [dict(reviewer='R01', written_on='2026-12-26')], 'before the worksheet was written on 2026-12-26'),
            (('audit_plan', 'worksheets'), [dict(reviewer='R01', written_on='2026-12-21')], 'dated before the AI reading'),
            (('audit_plan', 'worksheets'), [dict(reviewer='R01', written_on='2026-12-27')], 'seal is malformed'),
            (('audit_plan', 'worksheets'), [], 'seal is malformed'),
            (('audit', 'without_catalog_links', 'recall_lower_bound'), 0.9999, differs),
            (('audit', 'without_catalog_links', 'advance_frame'), 100, differs),
            (('audit', 'without_catalog_links', 'human_advanced'), 0, differs),
            (('audit', 'without_catalog_links', 'advance_advanced'), 0, differs),
            (('audit', 'without_protected_records', 'recall_lower_bound'), 0.9999, differs),
            (('audit', 'without_protected_records', 'advance_frame'), 100, differs),
            (('audit', 'without_protected_records'), None, differs),
            (('audit_plan', 'readers'), ['R01', 'R02'], 'seal is malformed'),
            (('sealed', 'readings_sha256'), '0' * 64, 'not the sealed ones'),
            (('sealed', 'reviewers'), ['R01', 'R02'], 'seal is malformed'),
            (('sealed',), None, 'An audit needs sealed decisions'),
            (('withheld', 'salt'), '0' * 64, 'held back differ'),
            (('withheld', 'added'), 1, 'held back differ'),
            (('results_after_audit', 'by_reader', 'a', 'advance'), 1, 'Counts differ'),
            (('results_after_audit', 'kappa'), 0.5, 'Counts differ'),
            (('results', 'agreement'), 0.5, 'Counts differ'),
            (('ledger_sha256',), '0' * 64, 'differs from its digest'),
            (('samples_sha256',), '0' * 64, 'samples differ'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                ai.validate_run(D, change(run, path, value))
        for field in ('withheld', 'results_after_audit'):
            with self.assertRaisesRegex(ValueError, 'lacks a field'):
                ai.validate_run(D, {k: v for k, v in run.items() if k != field})
        first, rest = table.split('\n', 1)
        mark = self.groups['exclusion_sample'][0]
        line = next(x for x in rest.splitlines() if x.startswith(f'{mark[0]},{mark[1]},'))
        for edited, message in [
            (table.replace('Synthetic note', 'Edited note', 1), 'differs from its digest'),
            (table.replace(line, line[: -len('exclusion_sample')]), 'samples differ'),
            (first + '\n' + rest.replace('\n', ',surplus\n', 1), 'differs from its digest'),
            (first.replace(',audit_group', '') + '\n' + rest, 'Unexpected public ledger header'),
            ('\n'.join(table.splitlines()[:-1]) + '\n', 'differs from its digest'),
        ]:
            with self.assertRaisesRegex(ValueError, message):
                ai.validate_run(D, run, edited)
        head, body = readings.split('\n', 1)
        lines = body.splitlines()
        missed = next(x for x in lines if x.startswith(f'{mark[0]},{mark[1]},'))
        self.assertIn(',advance,,', missed)
        unsampled = next(k for k in KEYS[:2400] if k not in set(self.groups['exclusion_sample']))
        extra = s.as_csv(s.FIELDS, [{k: v for k, v in vote(unsampled, 'R01', 'advance').items() if k in s.FIELDS}])
        edits = [
            (readings.replace(missed, missed.replace(',advance,,', ',exclude,nonhuman,')), differs),
            (head + '\n' + '\n'.join(lines[1:]) + '\n', differs),
            (head + '\n' + '\n'.join(lines[::-1]) + '\n', differs),
            (readings + lines[0] + '\n', 'Repeated decision'),
            (readings + extra.split('\n', 1)[1], 'not on the audit worksheet'),
            (readings.replace(',R01,', ',R09,', 1), 'R09 is not a planned reader'),
            (readings.replace(',screen,reviewer,', ',screen,adjudicator,', 1), 'first-stage reviewer decisions'),
            (readings.replace(',2026-12-25\n', ',2026-12-27\n', 1), 'dated 2026-12-27, which is after 2026-12-26'),
            (head.replace('decided_on', 'day') + '\n' + body, 'Unexpected header in the published decisions'),
            (head + '\n' + body.replace('\n', ',surplus\n', 1), 'Malformed row in the published decisions'),
        ]
        for edited, message in edits:
            # Decisions changed after the seal no longer fit its digest.
            with self.assertRaisesRegex(ValueError, 'published decisions are not the sealed ones'):
                ai.validate_run(D, run, None, edited)
            # A seal changed to fit them still leaves an audit that the decisions do not give.
            resealed = change(run, ('sealed', 'readings_sha256'), sha256(edited.encode()).hexdigest())
            with self.assertRaisesRegex(ValueError, message):
                ai.validate_run(D, resealed, None, edited)
        for name in ('ledger.csv', 'readings.csv'):
            kept = (self.public / name).read_text()
            (self.public / name).unlink()
            with self.assertRaisesRegex(ValueError, 'never before'):
                ai.validate_run(D, run)
            (self.public / name).write_text(kept)
        ai.validate_run(D, run)
        ai.validate_run(D, run, table, readings)
        # The catalog goes on linking records after publication. The published reading stays as it was read.
        with patch.object(ai, 'known_records', lambda d: {KEYS[-1]: 'other'}):
            ai.validate_run(D, run)


class Commands(Local):
    """Every command once, from neutral batches to the published audit, with synthetic answers."""

    held = True

    def setUp(self):
        super().setUp()
        self.asked = []

    def catalog(self):
        """The catalog as it would load if the temporary folder were the public one."""
        path = ai.run_path(EDITION)
        data = dict(D, ai_reading=json.loads(path.read_text()) if path.is_file() else None)
        validate(data)
        # Exercise the original audit commands on a synthetic edition before focused review.
        return dict(data, focus_reading=None)

    def committed(self):
        self.asked.append(self.command)
        return self.held

    def run_command(self, *args):
        self.command = args[0]
        out, err = io.StringIO(), io.StringIO()
        argv = ['ai_screen.py', *map(str, args)]
        with patch.object(ai, 'catalog', self.catalog), patch.object(ai, 'committed', self.committed):
            with patch.object(sys, 'argv', argv), redirect_stdout(out), redirect_stderr(err):
                try:
                    ai.main()
                except SystemExit:
                    pass
        return out.getvalue() + err.getvalue()

    def test_commands_from_batches_to_publication(self):
        material, folder = self.root / 'neutral.csv', self.root / 'run'
        material.write_text(s.as_csv(materials.HEADER, MATERIAL.values()), encoding='utf-8')
        self.assertIn(f'{len(KEYS)} records, 0 without text', self.run_command('prepare', material, folder))
        self.assertIn('Choose a new local folder', self.run_command('prepare', material, folder))
        self.assertIn('still need a complete answer', self.run_command('combine', material, folder))
        labels = json.loads((folder / 'keys.json').read_text())
        plan = json.loads((folder / 'plan.json').read_text())
        pick = lambda key: ('exclude', 'advance', 'unsure')[(ORDER[key] % 10 > 5) + (ORDER[key] % 10 > 8)]
        for reader, sizes in plan['batches'].items():
            for number in range(1, len(sizes) + 1):
                name = f'{reader}{number:03d}-'
                rows = []
                for label in (k for k in labels if k.startswith(name)):
                    decision = pick(tuple(labels[label]))
                    rows.append(answer(label, decision, 'nonhuman' if decision == 'exclude' else ''))
                ai.save(folder / f'reader-{reader}/answer-{number:03d}.json', dict(decisions=rows))
        known = set(ai.known_records(D))
        expected = dict(advance=0, exclude=0, human=0)
        for key in KEYS:
            choice = pick(key)
            expected['human' if choice == 'unsure' or (choice == 'exclude' and key in known) else choice] += 1
        self.assertIn(json.dumps(expected), self.run_command('combine', material, folder))
        self.assertIn('ledger.csv', self.run_command('combine', material, folder))
        samples = json.loads((folder / 'samples.json').read_text())
        self.assertRegex(samples['seed'], '^[a-f0-9]{64}$')
        details = self.root / 'details.json'
        details.write_text(json.dumps(dict(DETAILS, after_audit=dict(note='Held back'))))
        sheet = self.root / 'sheet-R01.csv'
        self.assertIn('Record the reading', self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R01'))
        self.assertIn('--readers', self.run_command('record', folder, details))
        size = len(samples['exclusion_sample'])
        self.assertIn(f'{size} to {size + 50}', self.run_command('enlarge', folder, size + 50))
        self.assertIn("readers ['R01']", self.run_command('record', folder, details, '--readers', 'R01'))
        public = ai.run_path(EDITION).parent
        now = lambda: json.loads((public / 'run.json').read_text())
        names = lambda: sorted(p.name for p in public.iterdir())
        run = now()
        self.assertEqual(run['results']['by_route'], expected)
        self.assertFalse(samples['seed'] in json.dumps(run) or 'Held back' in json.dumps(run))
        # Only the three steps that a person's reading rests on ask whether the state is committed.
        self.assertEqual(self.asked, ['worksheet'])
        # A worksheet is written only from a committed repository, so the rule is public before anyone reads.
        self.held = False
        refused = self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R01')
        self.assertIn('Commit every change in the repository before this step', refused)
        self.assertFalse(sheet.exists())
        self.assertEqual(now(), run)
        self.held = True
        self.assertIn('not a planned reader', self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R02'))
        # Where git cannot tell, the step does not start either.
        self.held = None
        for command in (('worksheet', material, folder, sheet, '--reviewer', 'R01'), ('seal', folder, sheet), ('publish', folder)):
            self.assertIn('Git could not confirm that the repository is committed', self.run_command(*command))
        self.assertFalse(sheet.exists())
        self.assertEqual(now(), run)
        self.held = True
        # An interrupted worksheet leaves its mark and no sheet. Once the mark is committed, the same
        # command writes the sheet, and the mark keeps its date.
        moving, moved = os.replace, []

        def stops(source, target):
            moved.append(Path(target).name)
            if len(moved) == 2:
                raise OSError('Interrupted')
            moving(source, target)

        today = date.today().isoformat()
        with patch.object(ai.os, 'replace', stops):
            self.assertIn('Interrupted', self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R01'))
        self.assertEqual((now(), sheet.exists()), (marked(run, 'R01', day=today), False))
        self.held = False
        self.assertIn('Commit every change', self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R01'))
        self.assertFalse(sheet.exists())
        self.held = True
        written = self.run_command('worksheet', material, folder, sheet, '--reviewer', 'R01')
        self.assertIn(f'Wrote {run["audit_plan"]["worksheet_records"]} rows', written)
        self.assertIn('The record marks the worksheet. Run scripts/build.py, then commit and push', written)
        self.assertEqual(now(), marked(run, 'R01', day=today))
        self.assertIn('samples are fixed', self.run_command('enlarge', folder, size + 100))
        self.assertIn('are fixed', self.run_command('record', folder, details, '--readers', 'R01', 'R02'))
        self.assertIn('Seal the decisions before the audit is published', self.run_command('publish', folder))
        with (folder / 'ledger.csv').open(newline='') as handle:
            routes = {s.record_key(r): r['route'] for r in csv.DictReader(handle)}
        with sheet.open(newline='') as handle:
            rows = list(csv.DictReader(handle))
        for row in rows:
            decision = 'exclude' if routes[s.record_key(row)] == 'exclude' else 'advance'
            row.update(
                decision=decision,
                reason='' if decision == 'advance' else 'nonhuman',
                locator='Synthetic summary',
                decided_on=today,
            )
        told = (*ai.GROUPS, 'exclusion', 'advance', 'criterion', 'recall')
        # A sheet with one row left open gets one number and no word about the row's group.
        for row in (rows[0], next(r for r in rows if routes[s.record_key(r)] == 'exclude')):
            part = [dict(r, decision='', reason='', locator='', decided_on='') if r is row else r for r in rows]
            sheet.write_text(s.as_csv(s.FIELDS + s.CONTEXT, part), encoding='utf-8')
            for command in ('progress', 'seal'):
                early = self.run_command(command, folder, sheet)
                self.assertIn("Rows still undecided: {'R01': 1}", early)
                self.assertFalse(any(word in early for word in told))
        sheet.write_text(s.as_csv(s.FIELDS + s.CONTEXT, rows), encoding='utf-8')
        ready = self.run_command('progress', folder, sheet)
        self.assertIn('Every row is decided and nothing has been counted', ready)
        self.assertFalse(any(word in ready for word in told))
        self.assertEqual((now(), (folder / 'readings.csv').exists()), (marked(run, 'R01', day=today), False))
        # The seal starts from a committed worksheet mark. It counts nothing and says nothing of a result.
        self.held = False
        self.assertIn('Commit every change', self.run_command('seal', folder, sheet))
        self.assertIsNone(now()['sealed'])
        self.held = True
        done = self.run_command('seal', folder, sheet)
        self.assertIn(f"Sealed the decisions of ['R01'] on {today}. Nothing has been counted.", done)
        self.assertFalse(any(word in done for word in told))
        sealed = now()
        self.assertEqual((sealed['status'], names()), (ai.STATUS['sealed'], ['run.json']))
        kept = (folder / 'readings.csv').read_text()
        self.assertEqual(sha256(kept.encode()).hexdigest(), sealed['sealed']['readings_sha256'])
        changed = self.root / 'changed.csv'
        changed.write_text(s.as_csv(s.FIELDS + s.CONTEXT, [dict(r, decision='advance', reason='') for r in rows]))
        self.assertIn('Other decisions are already sealed', self.run_command('seal', folder, changed))
        self.assertIn('decisions are sealed', self.run_command('progress', folder, changed))
        self.assertIn('Sealed the decisions', self.run_command('seal', folder, sheet))
        self.assertEqual((now(), (folder / 'readings.csv').read_text()), (sealed, kept))
        # Publication starts from a committed seal, so the history shows the decisions were fixed first.
        self.held = False
        self.assertIn('Commit every change', self.run_command('publish', folder))
        self.assertEqual((now(), names()), (sealed, ['run.json']))
        self.held = True
        # An interrupted publication leaves the answer table beside a record that still says sealed.
        # The command then names the way out, and following it publishes the audit.
        moving, moved = os.replace, []

        def stops(source, target):
            moved.append(Path(target).name)
            if len(moved) == 2:
                raise OSError('Interrupted')
            moving(source, target)

        with patch.object(ai.os, 'replace', stops):
            self.assertIn('Interrupted', self.run_command('publish', folder))
        self.assertEqual((now(), names()), (sealed, ['ledger.csv', 'run.json']))
        for command in (('publish', folder), ('progress', folder, sheet), ('record', folder, details, '--readers', 'R01')):
            self.assertIn('interrupted, delete both files and publish again', self.run_command(*command))
        (public / 'ledger.csv').unlink()
        # A lost copy of the details held back stops the publication, and recording again restores it.
        (folder / 'withheld.json').unlink()
        lost = self.run_command('publish', folder)
        self.assertIn('details held back are missing from the run folder', lost)
        self.assertIn('Run record again with the same readers and the details file', lost)
        self.assertEqual((now(), names()), (sealed, ['run.json']))
        self.assertIn("readers ['R01']", self.run_command('record', folder, details, '--readers', 'R01'))
        self.assertEqual(now(), sealed)
        result = self.run_command('publish', folder)
        self.assertIn(ai.STATUS[True], result)
        self.assertIn('Lowest plausible share kept', result)
        run = now()
        ai.validate_run(D, run, (public / 'ledger.csv').read_text(), (public / 'readings.csv').read_text())
        self.assertEqual((run['sealed'], run['withheld']['note']), (sealed['sealed'], 'Held back'))
        self.assertEqual((public / 'readings.csv').read_text(), kept)
        self.assertEqual(names(), ['ledger.csv', 'readings.csv', 'run.json'])
        for command in (
            ('publish', folder),
            ('record', folder, details, '--readers', 'R01'),
            ('seal', folder, sheet),
            ('progress', folder, sheet),
            ('worksheet', material, folder, self.root / 'late.csv', '--reviewer', 'R01'),
        ):
            self.assertRegex(self.run_command(*command), 'already published|audit is published')
        self.assertEqual(now(), run)
        # prepare, combine, enlarge, record and progress never ask. The other three ask every time.
        self.assertEqual(set(self.asked), set(ai.GUARDED))


@unittest.skipUnless(shutil.which('git'), 'git is not installed')
class Guard(unittest.TestCase):
    """The check that a step starts from a committed state, in a repository made for the test."""

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        clean = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        patcher = patch.dict(os.environ, dict(clean, GIT_CEILING_DIRECTORIES=str(self.root.parent)), clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def git(self, *args, cwd=None):
        options = ('user.name=Test', 'user.email=test@example.org', 'commit.gpgsign=false', 'core.hooksPath=/dev/null')
        command = ['git', *(x for option in options for x in ('-c', option)), *args]
        subprocess.run(command, cwd=cwd or self.root, check=True, capture_output=True)

    def test_a_step_starts_only_from_a_committed_repository(self):
        page, folder, helper = self.root / 'page.md', self.root / 'record', self.root / 'scripts' / 'helper.py'
        table = self.root / 'data' / 'sources.csv'
        for path, text in [(page, 'The rule'), (helper, 'RULE = 1'), (table, 'identifier'), (folder / 'run.json', '{}')]:
            path.parent.mkdir(exist_ok=True)
            path.write_text(text)
        (self.root / '.gitignore').write_text('.work/\n')
        held = lambda: ai.committed(self.root)
        # Outside a repository git cannot tell, and the command then refuses.
        self.assertIsNone(held())
        self.git('init', '-q')
        # A repository with no commit holds nothing, staged or not.
        self.assertIs(held(), False)
        self.git('add', '.')
        self.assertIs(held(), False)
        self.git('commit', '-q', '-m', 'Record the reading')
        self.assertIs(held(), True)
        # The private folder is ignored. A run folder or a worksheet in it changes nothing.
        (self.root / '.work').mkdir()
        (self.root / '.work' / 'sheet.csv').write_text('Private')
        self.assertIs(held(), True)
        # Everything else counts, wherever it is: a helper the commands load, a table the catalog is
        # built from, the page, the record, a new file and a deleted one.
        for path in (helper, table, page, folder / 'run.json'):
            kept = path.read_text()
            path.write_text(kept + ' changed')
            self.assertIs(held(), False, path)
            self.git('add', '.')
            self.assertIs(held(), False, path)
            self.git('reset', '-q', '--hard')
            self.assertEqual((held(), path.read_text()), (True, kept))
        for path in (self.root / 'other.txt', folder / 'ledger.csv', helper.with_name('sitecustomize.py')):
            path.write_text('Left behind')
            self.assertIs(held(), False, path)
            path.unlink()
        table.unlink()
        self.assertIs(held(), False)
        self.git('checkout', '-q', '--', 'data/sources.csv')
        self.assertIs(held(), True)
        # A change that is staged and then undone in the folder is still not committed.
        kept = helper.read_text()
        helper.write_text('RULE = 3')
        self.git('add', '.')
        helper.write_text(kept)
        self.assertIs(held(), False)
        self.git('reset', '-q', '--hard')
        self.assertIs(held(), True)
        # A commit makes the new state the one that is held.
        helper.write_text('RULE = 2')
        self.git('commit', '-q', '-am', 'Change the rule')
        self.assertIs(held(), True)

    def test_a_file_git_is_told_not_to_look_at_counts_as_changed(self):
        helper = self.root / 'helper.py'
        helper.write_text('RULE = 1')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        held = lambda: ai.committed(self.root)
        self.assertIs(held(), True)
        for flag in ('assume-unchanged', 'skip-worktree'):
            self.git('update-index', f'--{flag}', 'helper.py')
            # The flag alone stops the step. From here on git status would report nothing for this file.
            self.assertIs(held(), False, flag)
            helper.write_text('RULE = 2')
            quiet = subprocess.run(['git', 'status', '--porcelain'], cwd=self.root, capture_output=True, text=True)
            self.assertEqual(quiet.stdout, '')
            self.assertIs(held(), False, flag)
            # With the flag cleared the edit still counts, whatever git remembers about the file.
            self.git('update-index', f'--no-{flag}', 'helper.py')
            self.assertIs(held(), False, flag)
            helper.write_text('RULE = 1')
            self.assertIs(held(), True, flag)

    def test_the_guard_compares_what_the_files_hold(self):
        """git status trusts the file times it remembers. The guard reads every tracked file again."""
        helper, old = self.root / 'helper.py', 1_600_000_000
        helper.write_text('RULE = 1')
        os.utime(helper, (old, old))
        self.git('init', '-q')
        self.git('config', 'core.trustctime', 'false')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        held = lambda: ai.committed(self.root)
        self.assertIs(held(), True)
        # An edit of the same length, with the file time put back, is one that git status does not see.
        helper.write_text('RULE = 2')
        os.utime(helper, (old, old))
        quiet = subprocess.run(['git', 'status', '--porcelain'], cwd=self.root, capture_output=True, text=True)
        self.assertEqual((quiet.returncode, quiet.stdout), (0, ''))
        # The guard works on an index of its own. It leaves the index of the repository as it found it and
        # nothing behind, wherever temporary files usually go.
        home = self.root / '.git'
        found = lambda: (sorted(p.name for p in home.iterdir()), (home / 'index').read_bytes())
        before = found()
        with patch.object(ai.tempfile, 'tempdir', str(self.root)):
            self.assertIs(held(), False)
            self.assertEqual(found(), before)
            helper.write_text('RULE = 1')
            self.assertIs(held(), True)
        self.assertEqual(found(), before)

    @unittest.skipIf(os.name == 'nt' or not hasattr(os, 'geteuid') or os.geteuid() == 0, 'Needs a folder its owner cannot list')
    def test_a_folder_git_cannot_list_is_no_answer(self):
        (self.root / 'page.md').write_text('The rule')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        held = lambda: ai.committed(self.root)
        self.assertIs(held(), True)
        closed = self.root / 'scripts'
        closed.mkdir()
        (closed / 'helper.py').write_text('RULE = 2')
        self.assertIs(held(), False)
        # git warns about a folder it cannot list, reports no file in it and still ends without an error.
        closed.chmod(0o300)
        self.addCleanup(closed.chmod, 0o700)
        quiet = subprocess.run(
            ['git', 'status', '--porcelain', '--untracked-files=all'], cwd=self.root, capture_output=True, text=True
        )
        self.assertEqual((quiet.returncode, quiet.stdout), (0, ''))
        self.assertIn('scripts', quiet.stderr)
        # The guard takes the warning for no answer. The file is still there and Python can still load it.
        self.assertIsNone(held())
        closed.chmod(0o700)
        self.assertIs(held(), False)

    def test_the_guard_reads_the_commit_and_no_object_put_in_its_place(self):
        helper = self.root / 'helper.py'
        helper.write_text('RULE = 1')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        held = lambda: ai.committed(self.root)

        def ask(*args):
            return subprocess.run(['git', *args], cwd=self.root, check=True, capture_output=True, text=True).stdout.strip()

        tree = ask('rev-parse', 'HEAD^{tree}')
        helper.write_text('RULE = 2')
        self.git('add', '.')
        self.assertIs(held(), False)
        # A replacement ref makes git read the staged tree wherever the commit names its own. git status
        # then reports nothing, while the commit still holds the first rule.
        self.git('replace', tree, ask('write-tree'))
        self.assertEqual(ask('status', '--porcelain'), '')
        self.assertEqual(ask('--no-replace-objects', 'show', 'HEAD:helper.py'), 'RULE = 1')
        self.assertIs(held(), False)
        self.git('replace', '-d', tree)
        self.assertIs(held(), False)
        self.git('reset', '-q', '--hard')
        self.assertIs(held(), True)

    def test_line_endings_that_git_normalises_are_the_one_difference_the_guard_passes(self):
        table, rules = self.root / 'table.csv', self.root / '.gitattributes'
        table.write_bytes(b'a,b\n1,2\n')
        rules.write_text('* text=auto eol=lf\n')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        held = lambda: ai.committed(self.root)
        self.assertIs(held(), True)
        # The repository tells git to normalise line endings, so git would commit no change for this file.
        table.write_bytes(b'a,b\r\n1,2\r\n')
        self.assertIs(held(), True)
        # Any other difference counts.
        table.write_bytes(b'a,b\r\n1,3\r\n')
        self.assertIs(held(), False)
        # So do line endings once the repository no longer tells git to normalise them.
        table.write_bytes(b'a,b\n1,2\n')
        rules.write_text('* -text\n')
        self.git('commit', '-q', '-am', 'Keep line endings as they are')
        self.assertIs(held(), True)
        table.write_bytes(b'a,b\r\n1,2\r\n')
        self.assertIs(held(), False)

    def test_a_repository_with_no_commit_holds_nothing(self):
        self.git('init', '-q')
        self.assertIs(ai.committed(self.root), False)
        self.assertIsNone(ai.committed(self.root / 'missing'))

    def test_the_guard_reads_this_repository_whatever_the_environment_says(self):
        (self.root / 'page.md').write_text('The rule')
        self.git('init', '-q')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'First')
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        clean = Path(temp.name).resolve()
        (clean / 'page.md').write_text('Another repository')
        for step in (('init', '-q'), ('add', '.'), ('commit', '-q', '-m', 'First')):
            self.git(*step, cwd=clean)
        (self.root / 'page.md').write_text('Another rule')
        self.assertIs(ai.committed(self.root), False)
        # Variables that point git at another repository, another index or another work tree are not passed on.
        for names in (
            dict(GIT_DIR=str(clean / '.git'), GIT_WORK_TREE=str(clean)),
            dict(GIT_DIR=str(clean / '.git')),
            dict(GIT_INDEX_FILE=str(clean / '.git' / 'index')),
        ):
            with patch.dict(os.environ, names):
                self.assertIs(ai.committed(self.root), False, names)
        self.git('checkout', '-q', '--', 'page.md')
        with patch.dict(os.environ, dict(GIT_DIR=str(self.root / 'nowhere'))):
            self.assertIs(ai.committed(self.root), True)
        # On a disk that ignores letter case the same folder can be named in another case. It is still this repository.
        other = Path(str(self.root).swapcase())
        if other.exists() and os.path.samefile(other, self.root):
            self.assertIs(ai.committed(other), True)
        # A folder inside a repository is not the repository. Git then answers for the wrong tree, so the guard cannot tell.
        inner = self.root / 'inner'
        inner.mkdir()
        self.assertIsNone(ai.committed(inner))
        # Without git the guard cannot tell either.
        with patch.object(ai.subprocess, 'run', side_effect=FileNotFoundError('git')):
            self.assertIsNone(ai.committed(self.root))
        # Nor can it tell when one of the questions it puts to git fails.
        self.assertIs(ai.committed(self.root), True)
        ask = subprocess.run
        for step in ('ls-files', 'diff-index', 'read-tree', 'status'):

            def failing(command, **options):
                result = ask(command, **options)
                if step in command:
                    result.returncode = 2
                return result

            with patch.object(ai.subprocess, 'run', side_effect=failing):
                self.assertIsNone(ai.committed(self.root), step)

    def test_the_guarded_steps_are_the_ones_a_reading_rests_on(self):
        self.assertEqual(ai.GUARDED, ('worksheet', 'seal', 'publish'))
        # The guard takes no list of paths. It answers for the whole repository the software is in.
        self.assertEqual(ai.committed.__defaults__, (ai.ROOT,))
        self.assertIn(ai.committed(), (True, False, None))


class Repository(unittest.TestCase):
    def test_known_records_cover_every_catalog_link(self):
        known = ai.known_records(D)
        self.assertTrue(set(known) <= set(FRAME))
        self.assertEqual(set(known.values()), {'documented', 'other'})
        self.assertIn(('GEO DataSets', 'GSE73072'), known)
        cited = {ref for study in D['studies'] for ref in study['source_ids']}
        expected = set()
        for ref in cited:
            expected.add(('PubMed', ref[4:]) if ref.startswith('PMID') else ('ClinicalTrials.gov', ref))
        expected |= {('ClinicalTrials.gov', t['trial_id']) for t in D['trials'] if t['study_ids']}
        for release in D['releases']:
            if release['study_ids']:
                database, key = release['repository'], release['accession']
                if key.startswith('10.'):
                    key = key.lower()
                    database = 'DataCite' if ('DataCite', key) in FRAME else 'DOI'
                expected.add(('GEO DataSets' if database == 'GEO' else database, key))
        supplementary = {(r['database'], r['identifier']) for r in D['additional'] if r['source_id'] in cited}
        self.assertGreater(len(supplementary), 20)
        self.assertTrue((expected | supplementary) & set(FRAME) <= set(known))
        releases = [r for r in D['releases'] if r['study_ids']]
        self.assertGreater(len(releases), 50)

    def test_no_ai_answer_is_a_vote_and_answers_stay_private_before_the_audit(self):
        self.assertFalse(any(v['reviewer'].startswith('AI') for v in D['decisions']))
        self.assertFalse(ai.named(['AI-A']) or ai.named(['AI01', 'R01']))
        self.assertTrue(ai.named(['R01', 'R02']))
        text = ai.INSTRUCTIONS.read_text(encoding='utf-8')
        for reason in ai.AI_REASONS:
            self.assertIn('`' + reason + '`', text)
        for reason in ('duplicate', 'inseparable_arm'):
            self.assertNotIn(reason, text)
        source_edition = D['snapshot']['search_version']
        run = ai_record(ROOT / 'data', source_edition)
        folder = ai.run_path(source_edition).parent
        tables = {'ledger.csv', 'readings.csv'}
        if run is None:
            self.assertFalse(folder.is_dir() and tables & {p.name for p in folder.iterdir()})
            return
        ai.validate_run(dict(D, snapshot=dict(D['snapshot'], version=source_edition, reviewed_utc=source_edition[:10])), run)
        names = {p.name for p in folder.iterdir() if p.name != '.DS_Store'}
        self.assertEqual(names, {'run.json'} | (tables if run['audit'] else set()))
        self.assertEqual(run['status'], ai.status(run))
        if run['audit'] is None:
            self.assertFalse(ai.AFTER & set(run))
            self.assertFalse(set(ai.TABLES) & set(run['results']))


if __name__ == '__main__':
    unittest.main()
