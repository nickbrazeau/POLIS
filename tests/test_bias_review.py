"""Cross-check the selected result, evidence trail and availability claims offline."""

from collections import Counter
from copy import deepcopy
import csv
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import bias_review as br
import bias_report as report
from catalog import indexed
from controlled_capture import rows


def public(name):
    return rows(ROOT / 'catalog' / (name + '.csv'))


def inventory():
    return [dict(r, retained=int(r['retained'])) for r in public('host-sources')]


class ResultAssessment(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.prior = indexed(public('controlled-decisions'), 'item')
        cls.data = br.replay(cls.prior)
        cls.stats = br.summary(cls.data)
        cls.results = indexed(public('risk-of-bias'), 'item')
        cls.coverage = json.loads((ROOT / 'catalog/host-coverage.json').read_text(encoding='utf-8'))
        cls.availability = br.availability(cls.data, inventory(), cls.coverage)

    def test_membership_comes_from_the_unchanged_prior_comparison(self):
        path = br.EARLIER.parent / 'evaluation/result.json'
        self.assertEqual(
            sha256(path.read_bytes()).hexdigest(),
            '22fb3a19eb10d02bae524a574e0162fec6c861f465b16229089c2ceaf8f5812b',
        )
        old = json.loads(path.read_text(encoding='utf-8'))['strata']
        groups = [set(old[k]['members']) for k in ['infection', 'sequential', 'higher_confidence']]
        self.assertEqual(list(map(len, groups)), [19, 4, 3])
        self.assertEqual(groups[0] & groups[2], {'J036'})
        self.assertFalse(groups[0] & groups[1])
        self.assertEqual(set(self.stats['primary']['members']), set.union(*groups))
        self.assertEqual(len(self.results), 31)
        self.assertEqual(len({r['pmid'] for r in self.results.values()}), 31)
        self.assertEqual(self.results['C182']['pmid'], self.prior['W006']['pmid'])
        self.assertNotIn('W006', self.results)
        self.assertEqual(len(self.stats['primary']['members']), 25)
        self.assertEqual(set(self.results) - set.union(*groups), set(br.EXTRA))

    def test_all_votes_resolved_and_forms_complete(self):
        sets = self.data['batches']
        self.assertEqual([len(q['resolutions']) for q in sets.values()], [10, 9, 12, 9, 8, 1])
        self.assertEqual(sum(len(v) for q in sets.values() for v in q['votes'].values()), 147)
        self.assertEqual(len(public('bias-adjudications')), 49)
        forms = public('bias-items')
        self.assertEqual(len(forms), 330)
        self.assertEqual(Counter(r['tool'] for r in forms), {'S': 126, 'B': 204})
        for k, row in self.results.items():
            small = [r for r in forms if r['item'] == k]
            self.assertEqual(''.join(r['resolved'] for r in small), row['responses'])
            self.assertEqual([int(q['question']) for q in small], list(range(1, 1 + len(row['responses']))))
            for q in small:
                for role in (*br.READERS, 'full_round', 'resolved'):
                    self.assertIn(q[role], br.ANSWER)
        self.assertEqual(len(public('bias-domains')), 186)
        for k in self.results:
            domains = {r['domain']: r for r in public('bias-domains') if r['item'] == k}
            self.assertEqual(set(domains), set(br.DOMAINS))
            for domain, r in domains.items():
                self.assertEqual(r['resolved'], self.results[k][domain])
                self.assertEqual(r['judgment'], br.RISK[r['resolved']])
                self.assertGreaterEqual(len(r['reason']), 24)
                self.assertEqual(r['locators'], report.locators(self.data, k, r['lines']))

    def test_group_decision_cannot_follow_parent_design_or_deposit(self):
        original = next(r for r in public('assessments') if r['identifier'] == '40966076')
        self.assertEqual(original['pathway'], 'vaccine_then_infection')
        row = self.results['C174']
        self.assertEqual(
            (row['pmid'], row['study_ids'], row['registries']), ('40966076', 'P0013', 'NCT03883113')
        )
        self.assertEqual(
            (row['parent_design'], row['target_group']), ('Randomized vaccine trial', 'Placebo only')
        )
        self.assertEqual(
            (row['result_code'], row['result_exposure'], row['repeat_people']),
            ('I', 'Infection only', ''),
        )
        self.assertIn('Four vaccinated', row['other_groups'])
        self.assertEqual((row['period'], row['selection'], row['overall_code']), ('L', 'C', 'U'))
        self.assertNotIn('C174', self.stats['infection']['members'])
        self.assertEqual(self.results['J050']['result_code'], 'S')
        self.assertEqual(self.results['J050']['repeat_people'], '116')
        self.assertEqual(self.results['J050']['study_ids'], row['study_ids'])
        self.assertEqual(self.results['J013']['result_code'], 'M')
        self.assertEqual(self.results['C200']['result_code'], 'V')
        self.assertEqual(self.results['J058']['result_code'], 'I')
        self.assertEqual(self.results['J032']['result_code'], 'V')
        self.assertEqual(self.results['J047']['study_ids'], 'P0001')
        self.assertEqual(self.results['J044']['result_code'], 'I')
        self.assertEqual(self.results['C009']['result_code'], 'U')
        self.assertEqual(self.stats['overrides'], ['C220'])
        self.assertEqual(self.stats['historical_infection_only']['reports'], 18)
        self.assertEqual(
            set(self.stats['result_groups']['I']['members']),
            (set(self.stats['infection']['members']) - {'J013'}) | {'C071', 'C094', 'C174'},
        )
        self.assertEqual(
            Counter(r['result_code'] for r in self.results.values()),
            {'I': 21, 'S': 4, 'V': 3, 'M': 2, 'U': 1},
        )

    def test_quality_priorities_and_non_additive_rule(self):
        self.assertEqual(self.stats['infection']['risk'], dict(L=0, C=16, H=1, U=2, X=0))
        self.assertEqual(self.stats['sequential']['risk'], dict(L=0, C=3, H=0, U=1, X=0))
        self.assertEqual(self.stats['primary']['risk'], dict(L=0, C=21, H=1, U=3, X=0))
        self.assertEqual(self.stats['all_results']['risk'], dict(L=0, C=23, H=1, U=6, X=1))
        self.assertEqual(self.stats['shortlist']['risk']['C'], 3)
        self.assertEqual(self.stats['all_results']['leads'], ['J039', 'J047', 'J032'])
        self.assertEqual(self.results['J047']['priority'], 'Verify once')
        self.assertIn('J069', self.results['J047']['overlap'])
        self.assertEqual(self.results['C174']['priority'], 'Resolve uncertainty')
        self.assertEqual(self.results['C009']['priority'], 'Outside target')
        value = dict.fromkeys(br.DOMAINS, 'L')
        value.update(repeat='D', items='N' * 12)
        self.assertEqual(br.overall(value), 'L')
        value['items'] = 'Y' * 12
        for part, code in zip(br.DOMAINS, ('C', 'U', 'H')):
            value[part] = code
            self.assertEqual(br.overall(value), code)
        with self.assertRaises(ValueError):
            br.overall(dict(value, repeat='X'))
        with self.assertRaises(ValueError):
            br.overall(dict(value, repeat='G', missing='C'))
        with self.assertRaises(ValueError):
            br.overall(dict(value, selection='X'))

    def test_exact_counts_only_for_the_target(self):
        expected = {
            'J020': '83',
            'J029': '18',
            'J036': '65',
            'J039': '25',
            'J047': '17',
            'J060': '35',
            'J032': '11',
            'J050': '116',
            'C071': '8',
            'C094': '21',
        }
        self.assertEqual(
            {k: r['repeat_people'] for k, r in self.results.items() if r['repeat_people']}, expected
        )
        for k in ('J013', 'J017', 'J037', 'J043', 'J064'):
            self.assertTrue(self.results[k]['earlier_accounting_people'])
            self.assertFalse(self.results[k]['repeat_people'])
        for k in ('J048', 'J066', 'C200', 'C220', 'M051', 'C182'):
            self.assertFalse(self.results[k]['repeat_people'])
        self.assertFalse(self.data['sources']['J039']['article_sha256'])
        self.assertIn('preview', self.results['J066']['source_level'])

    def test_full_round_replacements_and_narrow_corrections(self):
        diffs = public('bias-updates')
        self.assertEqual(len(diffs), 17)
        self.assertEqual(
            {r['item'] for r in diffs if r['initial_overall'] != r['expanded_overall']},
            {'J007', 'J043', 'C174'},
        )
        self.assertEqual(
            {r['item'] for r in diffs if r['initial_people'] != r['expanded_people']}, {'J020', 'C174'}
        )
        self.assertEqual(
            {r['item']: r['clarification_changes'] for r in diffs if r['clarification_changes']},
            {'J048': 'Q9'},
        )
        for r in diffs:
            k = r['item']
            self.assertEqual(r['current_form'], self.results[k]['responses'])
            self.assertEqual(
                r['expanded_form'], self.data['batches'][int(r['expanded_set'])]['resolutions'][k]['items']
            )
        self.assertEqual(self.data['batches'][4]['resolutions']['J048']['items'][8], 'N')
        self.assertEqual(self.results['J048']['responses'][8], 'D')
        self.assertEqual(self.results['J036']['responses'][3], 'D')
        answers = [r for r in public('bias-items') if r['targeted_reason']]
        self.assertEqual(len(answers), 2)
        self.assertEqual({r['item'] for r in answers}, {'J048', 'J036'})
        self.assertTrue(
            all(
                r['check_first'] == r['check_second'] == r['check_preliminary'] == r['resolved'] == 'D'
                for r in answers
            )
        )

    def test_evidence_and_readers(self):
        evidence = public('bias-evidence')
        self.assertEqual(len(evidence), 1909)
        self.assertEqual(len({(r['item'], r['line']) for r in evidence}), len(evidence))
        for r in evidence:
            self.assertTrue(r['source_url'].startswith('https://'))
            if r['context']:
                self.assertEqual(sha256(r['context'].encode()).hexdigest(), r['sha256'])
        for k, r in self.data['group_votes'].items():
            self.assertEqual(set(r), set(br.READERS))
            self.assertEqual(len({x['packet_sha256'] for x in r.values()}), 1)
            self.assertEqual(len({x['exposure'] for x in r.values()}), 1)
        first = self.stats['agreement']['current']
        self.assertEqual(
            (first['reports'], first['domain_total'], first['checklist_total']), (25, 150, 258)
        )
        self.assertEqual(first['positive_count_same'], 11)
        self.assertEqual(first['any_positive_count'], 12)

    def test_packet_guard_rejects_unjustified_changes(self):
        data = self.data
        case = data['current']['C174']
        key = 'C174'
        r = case['decision']
        count = len(data['all_evidence'][key])
        for mutation in [
            dict(people='0'),
            dict(repeat='G', people='10'),
            dict(items='Y' * 9),
            dict(missing_lines='0'),
            dict(period_lines=str(count + 1)),
            dict(repeat_reason='None'),
            dict(selection='W'),
            dict(analysis_reason='incomplete'),
        ]:
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                br.vote(dict(r, **mutation), data['targets'][key], count)
        with self.assertRaises(ValueError):
            br.check_resolution(dict(r, people='755'), case['opinions'], data['targets'][key], count)
        with self.assertRaises(ValueError):
            br.check_resolution(dict(r, selection='L'), case['opinions'], data['targets'][key], count)
        with self.assertRaises(ValueError):
            br.check_context(data, {**self.prior, 'J036': dict(self.prior['J036'], verified_count='74')})
        with patch.object(br, 'FREEZE', '0' * 64), self.assertRaises(ValueError):
            br.replay()
        pinned = br.obj(br.BASE / 'freeze.json')['hashes']
        self.assertTrue(set(br.SCOPE_FILES) <= pinned.keys())
        for path, sha in pinned.items():
            self.assertEqual(sha256((br.BASE / path).read_bytes()).hexdigest(), sha)

    def test_availability_audit_is_bounded_to_controlled_host_sources(self):
        table = indexed(self.availability, 'accession')
        self.assertEqual(
            set(table), {r['accession'] for r in inventory() if r['source_group'] == 'Challenge'}
        )
        self.assertEqual(len(table), 11)
        self.assertEqual(sum(bool(v['host_rows']) for v in table.values()), 8)
        self.assertEqual(sum(r['host_rows'] for r in table.values()), 3179)
        self.assertEqual(len({r['inventory_pmid'] for r in table.values()}), 9)
        self.assertEqual({v['verified_numeric_visit_link'] for v in table.values()}, {'no'})
        self.assertEqual(table['GSE299820']['host_rows'], 0)
        self.assertEqual(table['GSE61754']['annotation'], 'Binary shedding')
        self.assertEqual(table['E-MTAB-13041']['annotation'], 'Binary PCR status')
        self.assertEqual(table['GSE61754']['host_rows'], 86)
        self.assertEqual(self.data['annotation_check']['oxford'], dict(negative=56, positive=32))
        self.assertEqual(table['GSE175551']['annotation'], 'Binary infection status')
        self.assertEqual(table['FR-FCM-Z2NZ']['annotation'], 'Deposit unconfirmed')
        self.assertTrue(all(len(r['annotation_sha256']) == 64 for r in table.values() if r['host_rows']))
        new = deepcopy(self.data['annotation_check'])
        new['observation_fields'].append('viral_load')
        with self.assertRaises(ValueError):
            br.availability(dict(self.data, annotation_check=new), inventory(), self.coverage)
        with self.assertRaises(ValueError):
            br.availability(self.data, inventory()[1:], self.coverage)

    def test_supplement_supersedes_count_without_erasing_it(self):
        rounds = [r for r in public('bias-adjudications') if r['item'] == 'C174']
        self.assertEqual(
            [(r['review_set'], r['used_full_round'], r['resolved_overall']) for r in rounds],
            [('3', 'no', 'H'), ('5', 'no', 'H'), ('6', 'yes', 'U')],
        )
        change = next(r for r in public('bias-updates') if r['item'] == 'C174')
        self.assertEqual(
            (change['prior_sets'], change['initial_people'], change['expanded_people']), ('3|5', '10', '')
        )
        self.assertEqual(self.results['C174']['repeat'], 'D')
        self.assertEqual(self.results['C174']['missing'], 'U')
        notes = {int(r['line']): r for r in public('bias-evidence') if r['item'] == 'C174'}
        self.assertEqual(notes[19]['source_url'], report.SUPPLEMENT)
        self.assertIn('12 placebo contributors with 21 samples', notes[19]['context'])
        self.assertIn('Author code', notes[22]['source'])
        self.assertTrue(notes[24]['source_url'].endswith('PRJNA1273890'))
        for field in ['SUPPLEMENT_PLAN', 'SUPPLEMENT_FINAL']:
            with patch.object(br, field, '0' * 64), self.assertRaises(ValueError):
                br.replay()

    def test_sample_fields_are_record_counts_only(self):
        annotations = public('flu010-annotations')
        self.assertEqual([int(a['records']) for a in annotations], [44, 39, 24, 755])
        self.assertEqual({q['verified_numeric_visit_link'] for q in annotations}, {'no'})
        rna, atac, chip, bulk = annotations
        self.assertEqual(
            [rna[f] for f in ('placebo_labels', 'vaccine_labels', 'baseline_labels', 'day_28_labels')],
            ['25', '19', '22', '22'],
        )
        self.assertEqual((atac['baseline_labels'], atac['day_28_labels']), ('19', '20'))
        self.assertFalse(chip['placebo_labels'] or bulk['baseline_labels'])
        self.assertEqual(bulk['records'], '755')
        root = br.BASE / 'supplement'
        for change in [
            dict(records=22),
            dict(treatment={'vaccine': 19}),
            dict(load_terms=1),
            dict(visits={}),
        ]:
            metadata = br.obj(root / 'metadata.json')
            metadata['projects'][0].update(change)
            with self.assertRaises(ValueError):
                br.assay_metadata(metadata, br.read_time(br.obj(root / 'plan.json')['created_utc']))

    def test_portable_guide_links(self):
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids = []
                self.urls = []
                self.remote = []

            def handle_starttag(self, tag, attrs):
                d = dict(attrs)
                if 'id' in d:
                    self.ids.append(d['id'])
                if tag == 'a' and 'href' in d:
                    self.urls.append(d['href'])
                if 'src' in d:
                    self.remote.append(d['src'])

        parser = Links()
        html = (ROOT / 'catalog/risk-of-bias.html').read_text(encoding='utf-8')
        parser.feed(html)
        self.assertFalse(parser.remote)
        self.assertEqual(len(set(parser.ids)), len(parser.ids))
        self.assertTrue(set(self.results) <= set(parser.ids))
        self.assertEqual(len(re.findall('<article data-panel=', html)), 31)
        self.assertNotIn('@@', html)
        with (ROOT / 'catalog/linkage-records.csv').open(encoding='utf-8', newline='') as f:
            linkage_records = {r['polis_id'] for r in csv.DictReader(f) if r['linked_accession']}
        for url in parser.urls:
            dest = urlsplit(url)
            if dest.scheme:
                self.assertTrue(dest.scheme == 'https' and dest.hostname, url)
            elif dest.path:
                existing = (ROOT / 'catalog' / dest.path).resolve()
                self.assertTrue(existing.is_file() and ROOT in existing.parents, url)
                if dest.fragment and dest.path == 'linkage.html':
                    self.assertIn(dest.fragment, linkage_records)
                elif dest.fragment:
                    self.assertEqual(dest.path, 'index.html')
            else:
                self.assertIn(dest.fragment, parser.ids)
        self.assertNotIn('Infection only · 10 repeat contributors', html)
        self.assertIn('12 placebo contributors and 21 single-cell RNA samples', html)
        self.assertIn('Separate checks', html)
        self.assertEqual(html, '\n'.join(line.rstrip() for line in html.split('\n')))
        self.assertIn('No result met the low-risk criteria', html)
        self.assertIn('Article, registrations, interests and evidence', html)

    def test_published_exports_reconcile(self):
        out = report.tables(dict(self.data, availability=self.availability))
        for key, values in out.items():
            self.assertEqual(
                report.export(values), (ROOT / 'catalog' / f'{key}.csv').read_text(encoding='utf-8'), key
            )
        self.assertEqual(sum(r['overall_code'] == 'H' for r in out['risk-of-bias']), 1)
        self.assertEqual(len(out['result-groups']), len(out['risk-of-bias']))
        with self.assertRaises(ValueError):
            report.export([dict(label='=mislabeled')])
