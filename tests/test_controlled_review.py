"""Check the clinical selection independently of the published narrative."""

from collections import Counter
from copy import deepcopy
from datetime import date
from decimal import Decimal
import json
from pathlib import Path
import re
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import benchmark as b
from catalog import indexed
import citation_fetch
import controlled_coverage as coverage
import controlled_evidence_check as source_check
import controlled_followup as late
import controlled_outputs as exports
import controlled_quality as quality
import controlled_register as register
import controlled_review as review
import expanded_review


def csv(name):
    return review.rows(ROOT / 'catalog' / (name + '.csv'))


def public(label):
    return csv('controlled-' + label)


class Readings(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = quality.load()
        cls.latest = late.load(cls.d, coverage.PUBLISHED)
        cls.rows = indexed(public('decisions'), 'item')
        cls.score = review.obj(coverage.SCORES / 'result.json')

    def test_masked_readings_and_panel_receipts(self):
        self.assertEqual(len(self.d['plan']['files']), 137)
        self.assertEqual(len(self.d['papers']), 71)
        self.assertEqual(len(review.rows(review.BASE / 'nominations.csv')), 115)
        self.assertEqual(len(self.rows), 1029)
        self.assertEqual(self.rows.keys(), self.d['full'].keys())
        for block, n, third in [
            ('panel', 71, 9),
            ('reconcile', 246, 35),
            ('checks', 20, 7),
            ('proof', 45, 13),
            ('extra', 9, 3),
            ('followup', 23, 1),
            ('versions', 2, 0),
        ]:
            v = review.check_block(block)
            self.assertEqual(len(v), n)
            self.assertEqual(sum('resolution' in x['votes'] for x in v.values()), third)
            if n > 2:
                self.assertNotEqual(
                    [x['votes']['first']['position'] for x in v.values()],
                    [x['votes']['second']['position'] for x in v.values()],
                )
            for x in v.values():
                if x['different']:
                    self.assertEqual(set(x['votes']), set(review.READER))
                    self.assertEqual(x['final'], x['votes']['resolution'])

    def test_modified_readings_plan_and_source_rejected(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / 'copy'
            shutil.copytree(review.BASE, path)
            for name in ['assessment.json', 'panel/votes.csv', 'quality/attribution.csv', 'members.csv']:
                dest = path / name
                raw = dest.read_bytes()
                dest.write_bytes(raw + b'\n')
                with self.assertRaisesRegex(ValueError, 'Different frozen input'):
                    review.check_assessment(path)
                dest.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, 'separate'):
                late.load(self.d, '0' * 64, path)
            dest = path / 'followup/attribution.csv'
            dest.write_bytes(dest.read_bytes() + b'\n')
            with self.assertRaisesRegex(ValueError, 'Different frozen input'):
                late.load(self.d, coverage.PUBLISHED, path)

    def test_language_rules_require_observed_evidence_and_valid_flow(self):
        x = self.d['full']['J036']
        for change in [
            dict(repeat_lines='99999'),
            dict(repeat_lines='1|1'),
            dict(participants='0'),
            dict(flow='U'),
            dict(general='V'),
            dict(repeat='G'),
            dict(repeat='X'),
            dict(contribution='U'),
            dict(flow_lines=''),
        ]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                review.validate_vote(dict(x['final'], **change), x['lines'])
        title = {key: dict(line, kind='title') for key, line in x['lines'].items()}
        with self.assertRaises(ValueError):
            review.validate_vote(x['final'], title)

    def test_strict_selection_needs_multiple_domains(self):
        key = 'J036'
        initial = self.d['full'][key]
        proof = self.d['proof'][key]
        ctx = dict(scope='complete', count='65', role='original', period='infection')
        source = dict(attribution='supported', registry='NCT01971255')
        self.assertEqual(quality.assess(initial, proof, ctx, source), 'higher confidence')
        self.assertNotEqual(quality.assess(initial, proof, ctx, source, reused=True), 'higher confidence')
        for flag in (
            'version',
            'retraction',
            'unresolved correction',
            'participant reporting',
            'registration discrepancy',
        ):
            self.assertEqual(quality.assess(initial, proof, ctx, source, notice=flag), 'publication hold')
        for change in [
            dict(count='64'),
            dict(scope='subgroup'),
            dict(role='secondary'),
            dict(period='sequential'),
        ]:
            self.assertNotEqual(
                quality.assess(initial, proof, dict(ctx, **change), source), 'higher confidence'
            )
        for change in [dict(attribution='unclear'), dict(registry='')]:
            self.assertNotEqual(
                quality.assess(initial, proof, ctx, dict(source, **change)), 'higher confidence'
            )
        for change in [dict(flow='P'), dict(participants='64'), dict(general='B'), dict(contribution='S')]:
            later = deepcopy(proof)
            later['final'].update(change)
            self.assertNotEqual(quality.assess(initial, later, ctx, source), 'higher confidence')
        amended = deepcopy(initial)
        amended['votes']['second']['repeat'] = 'G'
        self.assertEqual(quality.assess(amended, proof, ctx, source), 'initial disagreement')
        amended = deepcopy(proof)
        for r in amended['lines'].values():
            r['kind'] = 'abstract'
        self.assertEqual(quality.assess(initial, amended, ctx, source), 'article support incomplete')

    def test_three_original_groups_no_pooled_count(self):
        shortlist = public('shortlist')
        self.assertEqual(
            [(x['pmid'], x['polis_id'], x['repeat_contributors'], x['registry']) for x in shortlist],
            [
                ('29362240', 'P0015', '65', 'NCT01971255'),
                ('28595644', 'P0006', '21', 'NCT02014870'),
                ('39589151', 'P0024', '8', 'NCT05332899'),
            ],
        )
        self.assertEqual(shortlist[1]['other_ids'], 'P0020')
        self.assertEqual(shortlist[2]['registry_status'], 'RECRUITING')
        self.assertEqual(self.rows['C071']['notice'], 'affiliation')
        self.assertEqual(
            {r['item'] for r in shortlist},
            {k for k, r in self.rows.items() if r['disposition'] == 'higher confidence'},
        )
        for r in shortlist:
            for x in (self.d['full'][r['item']], self.d['proof'][r['item']]):
                for seat in ('first', 'second'):
                    v = x['votes'][seat]
                    self.assertEqual(review.outcome(v), ('I', 'D', 'F', 'C', r['repeat_contributors']))
                    for test in ('flow_lines', 'repeat_lines'):
                        self.assertIn('article', review.pointers(v[test], x['lines']))
        self.assertEqual(self.rows['J007']['verified_repeat'], 'G')
        self.assertEqual(self.rows['J047']['disposition'], 'reused participant evidence')
        self.assertEqual(self.rows['J037']['initial_count'], '64')
        self.assertEqual(self.rows['J037']['verified_count'], '4')
        self.assertEqual(self.rows['C051']['context_count'], '')
        self.assertIn('narrower analysis', self.rows['J029']['clarification'])

    def test_source_comparison_does_not_promote_a_related_cohort(self):
        rows = indexed(public('shortlist'), 'item')
        self.assertEqual({k for k, r in rows.items() if r['workbook_sha256']}, {'C094', 'C071'})
        self.assertEqual(rows['C094']['workbook_sha256'], source_check.SCORES)
        for key, counts in [('C094', ('21', '5')), ('C071', ('8', '8')), ('J036', ('', ''))]:
            r = rows[key]
            self.assertEqual((r['source_labels'], r['periods_per_label']), counts)
            self.assertEqual(r['earlier_selection_missingness'], 'uncertain')
        self.assertIn('64%', rows['J036']['reporting_limit'])
        self.assertEqual(rows['J036']['earlier_identity'], 'uncertain')
        self.assertFalse(any(round(100 * i / 65) == 64 for i in range(66)))
        with self.assertRaisesRegex(ValueError, 'workbook version'):
            source_check.workbook(b'changed')

    def test_blank_duplicate_incomplete_and_miscalculated_summary_rows_fail(self):
        rows = [[a, b, Decimal(16), *([Decimal(1)] * 16)] for a in ('x', 'y') for b in ('p', 'q')]
        rows[0][2:] = [Decimal(0)] * 17
        self.assertEqual(source_check.summarize(rows)['reconciled_totals'], 4)
        for problem in (rows + [rows[0]], rows[:-1], [], [rows[0][:-1]]):
            with self.assertRaises(ValueError):
                source_check.summarize(problem)
        for pos, change in ((0, ''), (1, ' '), (2, Decimal(10)), (8, Decimal('NaN'))):
            bad = deepcopy(rows)
            bad[0][pos] = change
            with self.assertRaises(ValueError):
                source_check.summarize(bad)

    def test_private_line_and_order_verification(self):
        payload = b'1 title | Test | heading\n'
        record = dict(
            file=dict(sha256=review.digest(payload)),
            lines={'1': dict(kind='title', sha256=review.digest(b'Test | heading'))},
        )
        header = dict(position=1, digest=review.digest(payload), lines=1)
        self.assertEqual(source_check.masked_copy(payload, record, header, 1), 1)
        with self.assertRaisesRegex(ValueError, 'position'):
            source_check.masked_copy(payload, record, header, 2)
        record['lines']['1']['sha256'] = '0' * 64
        with self.assertRaisesRegex(ValueError, 'line mismatch'):
            source_check.masked_copy(payload, record, header, 1)

    def test_effective_evidence_uses_one_consistent_assignment(self):
        by_key = {**self.d['full'], **review.check_block('followup')}
        for r in self.rows.values():
            current = by_key[r['assessment']]
            f, v = current['file'], current['final']
            self.assertEqual(f['block'], r['assessment_block'])
            self.assertEqual((f['pmid'], f['doi']), (r['pmid'], r['doi']))
            self.assertEqual(f['article_status'], r['assessment_source'])
            for name in ('article_lines', 'archived_article_lines', 'abstract_lines'):
                self.assertEqual(f[name], r['assessment_' + name])
            for name in ('general_lines', 'repeat_lines', 'repeat', 'contribution'):
                self.assertEqual(v[name], r[name])
        for r in public('candidates'):
            current = by_key[r['assessment']]
            self.assertEqual(r['pmid'], current['file']['pmid'])
            self.assertEqual(r['lines'], current['final']['repeat_lines'])

    def test_all_conflicts_preserve_uncertainty(self):
        cases = public('conflicts')
        self.assertEqual(len(indexed(cases, 'pmid')), 213)
        self.assertEqual(Counter(r['decision'] for r in cases), dict(eligible=72, exclude=18, unclear=123))
        self.assertEqual(
            Counter(r['controlled'] for r in cases),
            {
                'explicit individual repetition': 9,
                'outside controlled scope': 145,
                'insufficient evidence': 59,
            },
        )
        third = [r for r in cases if r['scope'] == 'third']
        a = [r for r in third if r['later_status'] == 'eligible']
        self.assertEqual({r['earlier_id'] for r in a}, {r['report_id'] for r in csv('citation-follow-up')})
        self.assertEqual(Counter(r['decision'] for r in a), {'eligible': 19, 'unclear': 8})
        self.assertEqual(
            Counter(r['decision'] for r in third if r['first_status'] == 'positive'),
            {'eligible': 5, 'exclude': 1, 'unclear': 16},
        )
        latest = review.check_block('followup')
        availability = Counter()
        for r in cases:
            prior = self.d['full'][r['previous_assessment']]
            self.assertEqual(prior['final']['general_lines'], r['previous_evidence'])
            current = latest if r['evidence_block'] == 'followup' else self.d['full']
            entry = current[r['assessment']]
            self.assertEqual(entry['file']['block'], r['evidence_block'])
            self.assertEqual(entry['file']['pmid'], r['pmid'])
            self.assertEqual(entry['file']['article_status'], r['assessment_source'])
            v = entry['final']
            self.assertEqual((v['general'], v['repeat']), (r['code'], r['repeat']))
            self.assertEqual(
                (v['general_lines'], v['repeat_lines']), (r['evidence'], r['repetition_lines'])
            )
            if r['controlled'] == 'insufficient evidence':
                availability[r['assessment_source']] += 1
        self.assertEqual(
            availability,
            {'no linked open body': 30, 'unavailable': 26, 'article': 2, 'publisher article': 1},
        )
        self.assertEqual(
            {r['item']: r['assessment'] for r in cases if r['evidence_block'] == 'followup'},
            {'J059': 'HCA01', 'C083': 'HCA15'},
        )
        self.assertEqual(self.rows['C182']['assessment'], 'W006')
        self.assertEqual(self.rows['C182']['repeat'], 'P')
        self.assertTrue(self.rows['C018']['clarification'])
        for k in ('C002', 'W016', 'C078', 'W003', 'E56-065'):
            self.assertEqual(self.rows[k]['disposition'], 'publication hold')

    def test_queue_is_total_with_no_automated_rejections(self):
        q = public('screening')
        self.assertEqual(len(q), 33709)
        self.assertEqual({r['target'] for r in q}, {r['target'] for r in csv('citation-queue')})
        self.assertEqual(Counter(r['stage'] for r in q), dict(zip(exports.STAGES, (30430, 2585, 692, 2))))
        self.assertEqual(len({r['publication'] for r in q}), 33700)
        self.assertEqual(len({r['publication'] for r in q if r['reading']}), 692)
        self.assertEqual(sum(bool(r['triage']) for r in q), 3151)
        self.assertEqual(sum(r['triage_first'] != r['triage_second'] for r in q), 76)
        self.assertEqual(sum(r['selection'] == 'audit' and bool(r['reading']) for r in q), 51)
        for r in q:
            escalated = r['selection'] == 'full reading' or bool(
                r['triage'] and (r['triage_first'] != 'X' or r['triage_second'] != 'X')
            )
            self.assertEqual(escalated, bool(r['reading']))
            self.assertEqual(bool(r['decision']), escalated)
            if r['reading']:
                self.assertEqual(r['target'], self.rows[r['reading']]['target'])
        unresolved = {r['pmid'] for r in q if r['stage'] == 'unavailable'}
        self.assertEqual(unresolved, {'36774053', '38452179'})
        self.assertEqual(sum(r['identity'] == 'ignore malformed DOI' for r in q), 4)
        adjudicated = self.d['identities']
        self.assertEqual(
            Counter(r['decision'] for r in adjudicated if r['issue'] == 'citation identifier'),
            dict(unique=13, shared=12, duplicate=5, reject=2),
        )
        self.assertEqual(
            {r['issue'] for r in adjudicated if r['issue'] != 'citation identifier'}, {'T0003', 'T0086'}
        )

    def test_later_reads_never_become_independent_studies(self):
        extra = public('follow-up')
        self.assertEqual(len(extra), 48)
        self.assertEqual(sum(bool(r['item']) for r in extra), 23)
        self.assertEqual(
            Counter(r['reason'] for r in extra), {'prior count': 4, 'assignment': 25, 'repetition': 19}
        )
        self.assertFalse(any(r['count'] for r in extra))
        leads = public('candidates')
        self.assertEqual(Counter(r['stage'] for r in leads), {'initial': 6, 'after scoring': 3})
        self.assertEqual(
            Counter(r['disposition'] for r in leads),
            {'reused participant evidence': 7, 'influenza group not separable': 1, 'controls only': 1},
        )
        ids = {r['pmid'] for r in leads}
        self.assertFalse(ids & {r['pmid'] for r in self.score['reports']})
        self.assertEqual(sum(r['seeds'] == '1' and r['contribution'] == 'secondary' for r in leads), 2)
        self.assertEqual(self.rows['M051']['assessment'], 'HCA02')
        self.assertEqual(self.rows['E12-103']['series'], 'GSE73072')
        self.assertTrue(all(r['url'].startswith('https://') for r in leads))

    def test_assigned_and_disputed_keys_never_become_fresh_hits(self):
        old = self.d['families']['register']
        current = register.next_development()
        expanded_review.validate_development(current, required=old)
        self.assertEqual(len(old), 7671)
        self.assertEqual(len(current), 8870)
        ids = {i: r['family_id'] for r in current for i in b.identifiers(r)}
        self.assertEqual(len(ids), 12411)
        for r in [*self.d['families']['members'].values(), *register.starting_publications().values()]:
            self.assertTrue(b.identifiers(r) <= ids.keys())
        for r in self.d['identities']:
            self.assertIn(('doi', r['doi']), ids)
            for v in r['pmids'].split('|'):
                self.assertIn(('pmid', v), ids)
        self.assertNotEqual(ids['pmid', '1346440'], ids['pmid', '1346441'])
        self.assertIn(('pmid', '39052734'), ids)
        self.assertNotEqual(ids['pmid', '38452179'], ids['pmid', '39052734'])
        reserved = register.reserved_families(current)
        retired = reserved - {v['family_id'] for v in current}
        self.assertEqual(len(retired), 86)
        template = next(
            r
            for r in b.rows(citation_fetch.PANEL / 'panel.csv', b.PANEL)
            if r['vote_a'] == r['vote_b'] == 'eligible'
        )
        control = dict(template, report_id='control', pmid='999999999', doi='', family_id='fresh')
        panel = [control]
        for j, (field, value) in enumerate(sorted(ids)):
            x = dict(
                template,
                report_id='seen' + str(j),
                family_id='new-group' + str(j),
                pmid='',
                doi='',
                pubmed_indexed='unknown',
            )
            x[field] = value
            panel.append(x)
        for j, name in enumerate(sorted(reserved)):
            panel.append(
                dict(template, report_id='old' + str(j), family_id=name, pmid=str(980000000 + j), doi='')
            )
        # The fresh-looking relative precedes its exposed publication.
        panel.insert(0, dict(control, report_id='unseen', pmid='999999998', family_id='new-group0'))
        eligible, dropped = b.confirmed(panel, current, date(2026, 12, 27), reserved_families=reserved)
        self.assertEqual(eligible, [control])
        self.assertEqual(len(dropped), len(panel) - 1)
        with self.assertRaisesRegex(ValueError, 'omits previously'):
            expanded_review.validate_development(old, required=current)

    def test_paired_groups_and_no_implicit_zero_performance(self):
        s = self.score
        self.assertEqual(
            [s['inputs'][k]['events'] for k in ('baseline', 'traced', 'two-seeds')], [3925, 80391, 52629]
        )
        ids = {
            r['item']
            for r in s['reports']
            if r['nomination']
            and r['general'] == 'I'
            and r['repetition'] in ('D', 'P')
            and r['role'] in ('F', 'S')
        }
        self.assertEqual(len(ids), 19)
        group = s['strata']['infection']
        self.assertEqual(set(group['members']), ids)
        self.assertEqual(
            (group['families'], group['starting_publications'], group['previously_exposed']), (11, 18, 19)
        )
        self.assertEqual(group['discovery']['found'], 19)
        self.assertAlmostEqual(group['traced']['binomial_95'][0], 0.025 ** (1 / 19), places=12)
        self.assertEqual(len(s['reports']), 317)
        routes = public('coverage')
        self.assertEqual(len(routes), 75)
        lookup = indexed(public('benchmark'), 'item')
        for r in routes:
            members = register.parts(r['reports'])
            found = {k for k in members if lookup[k][r['route']] == 'yes'}
            self.assertEqual(register.parts(r['route_found_ids']), found)
            self.assertEqual(register.parts(r['route_missed_ids']), members - found)
            self.assertEqual(len(found), int(r['found']))
            self.assertEqual(len(members), int(r['eligible']))
            self.assertEqual(
                register.parts(r['missed']), {k for k in members if lookup[k]['traced'] == 'no'}
            )
        earlier = {r['route']: r for r in routes if r['stratum'] == 'earlier_control'}
        self.assertEqual(earlier['discovery']['route_missed_ids'], 'C002|J063')
        self.assertEqual(earlier['baseline']['route_missed_ids'], 'C002')
        self.assertEqual(earlier['traced']['route_missed_ids'], 'C002')
        for name, group in s['strata'].items():
            self.assertFalse(group['added'] or group['lost'])
            self.assertEqual(set(group['members']), set(group['retained'] + group['missed']))
            if name in ('outside_starting_families', 'independent', 'sequential_independent'):
                self.assertEqual(group['status'], 'untested')
                for route in coverage.ROUTES:
                    self.assertIsNone(group[route]['fraction'])
                    self.assertIsNone(group[route]['binomial_95'])
        self.assertEqual(s['strata']['earlier_repeat']['traced']['found'], 20)
        self.assertEqual(s['strata']['earlier_control']['missed'], ['C002'])
        self.assertEqual(s['strata']['earlier_control']['discovery']['found'], 43)
        self.assertEqual(s['strata']['higher_confidence_panel']['members'], ['J036'])
        self.assertEqual(s['exploration']['qualifying'], [])
        self.assertEqual(
            (s['exploration']['pool'], s['exploration']['read'], len(s['exploration']['unlinked'])),
            (36, 5, 4),
        )

    def test_original_contribution_and_secondary_analysis_are_distinct(self):
        groups = self.score['strata']
        original, secondary = (set(groups[key]['members']) for key in ('original', 'secondary'))
        self.assertTrue(original.isdisjoint(secondary))
        self.assertEqual(original | secondary, set(groups['infection']['members']))
        by_item = indexed(public('decisions'), 'item')
        self.assertEqual(secondary, {'J007', 'J029', 'J037'})
        self.assertEqual(by_item['J007']['verified_repeat'], 'G')
        self.assertIn('J047', original)
        self.assertEqual(by_item['J047']['disposition'], 'reused participant evidence')
        self.assertTrue(all(by_item[k]['verified_repeat'] in ('D', 'P') for k in original))
        summary = json.loads((ROOT / 'catalog/polis.json').read_text())['controlled_review']
        for key, count in [('original', 16), ('secondary', 3)]:
            self.assertEqual(summary[key + '_coded'], count)
            self.assertEqual(len(groups[key]['members']), count)
            for route in ('discovery', 'baseline', 'traced', 'two_seeds'):
                self.assertEqual(groups[key][route]['found'], count)
        held = next(r for r in public('screening') if r['reading'] == 'E56-020')
        self.assertEqual(held['decision'], 'eligible')
        self.assertEqual(held['basis'], 'influenza group not separable')
        self.assertNotIn(held['pmid'], {r['pmid'] for r in public('shortlist')})

    def test_version_link_and_publication_credit_are_separate(self):
        updates = indexed(public('versions'), 'pmid')
        newer = updates['41593234']
        self.assertEqual(
            (newer['prior_pmid'], newer['prior_found'], newer['original_route'], newer['support']),
            ('37425926', 'no', 'citation only', '1'),
        )
        self.assertEqual((newer['accounting'], newer['count']), ('P', '18'))
        self.assertTrue(all(r['score_changed'] == 'no' for r in updates.values()))
        old = {r['pmid'] for r in self.score['reports']}
        self.assertTrue(old.isdisjoint(updates))
        self.assertIn('37425926', old)

    def test_offline_display_and_downloads_use_the_same_identifiers(self):
        data = (ROOT / 'catalog/citation-queue.html').read_text(encoding='utf-8')
        payload = json.loads(re.search(r'id="queue-data">(.*?)</script>', data, re.S)[1])
        q = indexed(public('screening'), 'target')
        self.assertEqual(len(payload['records']), len(payload['review']))
        for row, v in zip(payload['records'], payload['review']):
            r = q[row[0]]
            self.assertEqual(
                v,
                [
                    r['stage'],
                    r['reading'] or r['triage'],
                    r['basis'] if r['reading'] else '',
                    r['repeat'] in ('D', 'P'),
                    r['identity'],
                    r['assessment'],
                    r['decision'],
                ],
            )
        with self.assertRaises(ValueError):
            exports.export([{'value': '=not-a-formula'}])
        html = (ROOT / 'catalog/controlled-quality.html').read_text(encoding='utf-8')
        self.assertNotIn('<script', html)
        self.assertNotIn('@@', html)


if __name__ == '__main__':
    unittest.main()
