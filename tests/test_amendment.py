"""Regression checks for the December 23 identifier and eligibility amendment."""

from collections import Counter
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import audit_frame
import audit_identifiers
import audit_search
from catalog import DATA, catalog, indexed, plain_cell, validate
import screening
import vaccine_links as links


D = catalog()
STUDIES = indexed(D['studies'], 'polis_id')
QUEUE = screening.candidates(D)
END = date.fromisoformat(D['snapshot']['reviewed_utc'])


class StudyIdentity(unittest.TestCase):
    def test_one_namespace_and_permanent_anchors(self):
        mapping = {x['previous_id']: x['polis_id'] for x in D['legacy_ids']}
        self.assertEqual(mapping, {f'P{i:03}': f'P{i:04}' for i in range(1, 97) if i != 9})
        self.assertTrue(all('layer' not in r for r in STUDIES.values()))
        self.assertTrue(set(mapping.values()) <= STUDIES.keys())
        self.assertFalse(set(mapping).intersection(STUDIES))
        self.assertEqual(len(D['hr_vilage']), 6)
        self.assertTrue(all(row['polis_id'] in STUDIES for row in D['hr_vilage']))
        page = (ROOT / 'catalog/evidence.md').read_text(encoding='utf-8')
        for old, new in mapping.items():
            self.assertEqual(page.count(f'<a id="{old}"></a>\n<a id="{new}"></a>'), 1, old)
        for key in STUDIES:
            self.assertRegex(key, r'^P\d{4}$')
            self.assertEqual(page.count(f'<a id="{key}"></a>'), 1, key)

    def test_wrong_alias_reused_id_and_legacy_foreign_key_are_invalid(self):
        d = deepcopy(D)
        d['legacy_ids'][0]['polis_id'] = 'P0097'
        with self.assertRaisesRegex(ValueError, 'legacy study mapping'):
            validate(d)
        d = deepcopy(D)
        d['counts'][0]['study_ids'] = ['P001']
        with self.assertRaisesRegex(ValueError, 'unknown study'):
            validate(d)
        for ghost in ['P0009', 'P0000', 'P001']:
            d = deepcopy(D)
            d['studies'].append(dict(d['studies'][0], polis_id=ghost))
            with self.subTest(ghost=ghost), self.assertRaises(ValueError):
                validate(d)

    def test_frozen_inputs_have_their_own_edition_and_digest(self):
        self.assertEqual(audit_frame.frozen()['snapshot']['version'], '2026-12-22.2')
        with TemporaryDirectory() as tmp:
            trial = Path(tmp) / 'changed.json'
            trial.write_bytes(audit_frame.PATH.read_bytes() + b' ')
            with self.assertRaisesRegex(ValueError, 'historical audit inputs'):
                audit_frame.frozen(trial)

    def test_population_terms_and_explicit_subsets(self):
        terms = indexed(D['populations'], 'population')
        self.assertEqual(len(terms), 26)
        self.assertIn('Study cohort', terms)
        self.assertEqual(set(terms), {r['population'] for r in D['counts']})
        claims = indexed(D['counts'], 'claim_id')
        self.assertEqual(
            [
                (claims[k]['population'], claims[k]['people'], claims[k]['parent_claim'])
                for k in ['C081', 'C082', 'C033']
            ],
            [('Enrolled', 74, None), ('Challenged', 71, 'C081'), ('Analyzed', 65, 'C082')],
        )
        self.assertEqual(claims['C017']['study_ids'], ['P0007', 'P0053'])
        self.assertEqual((claims['C100']['population'], claims['C100']['people']), ('Randomized', 90))
        self.assertEqual(claims['C107']['population'], 'Paired measurements')
        self.assertEqual(claims['C031']['population'], 'Repeated')
        self.assertEqual(claims['C102']['people'], claims['C107']['people'])
        self.assertEqual(
            [
                (claims[k]['population'], claims[k]['people'], claims[k]['parent_claim'])
                for k in ['C072', 'C106']
            ],
            [('Challenged', 31, None), ('Vaccinated', 22, None)],
        )
        d = deepcopy(D)
        d['counts'][0]['population'] = 'Participants'
        with self.assertRaisesRegex(ValueError, 'unknown population'):
            validate(d)
        d = deepcopy(D)
        d['populations'][0]['meaning'] = None
        with self.assertRaisesRegex(ValueError, 'Incomplete population'):
            validate(d)

    def test_managed_roles_are_counted_separately(self):
        roles = Counter(x['role'] for x in D['releases'] if x['access'] == 'Managed')
        self.assertEqual(roles, {'Dataset': 2, 'Ancillary': 2, 'Index': 1})
        self.assertEqual(roles, D['metrics']['managed_roles'])
        self.assertEqual(roles['Dataset'], D['metrics']['dataset_access']['Managed'])


class ReviewQueue(unittest.TestCase):
    def test_every_identifier_exactly_once_in_balanced_batches(self):
        rows, flow = screening.reconcile(D, decisions=[])
        batches = [screening.batch_rows(rows, f'{i}/40') for i in range(1, 41)]
        self.assertEqual([len(b) for b in batches], [100] * 9 + [99] * 31)
        self.assertEqual(
            Counter(screening.record_key(r) for b in batches for r in b), Counter(QUEUE.keys())
        )
        stages = flow['stages']
        self.assertEqual(flow['workload']['screen']['readings'], 2 * stages['screening_pending'])
        self.assertEqual(flow['workload']['full']['readings'], 2 * stages['awaiting_first_attempt'])
        self.assertEqual(screening.batch_rows(list(reversed(rows)), '1/40'), batches[0])
        for bad in ('', '0/40', '1/0', '41/40', '01/40', 'a/2', '2/4000'):
            with self.subTest(batch=bad), self.assertRaises(ValueError):
                screening.batch_rows(rows, bad)

    def test_same_evidence_key_preserves_every_route(self):
        geo = QUEUE[(links.GEO, 'GSE52005')]
        self.assertEqual(set(geo['query_ids']), {'geo1', 'geo2', 'vg1'})
        self.assertEqual(set(geo['route']), {'Search', 'Release ledger'})
        paper = QUEUE['PubMed', '24495909']
        self.assertFalse(paper['query_ids'])
        self.assertIn('GEO citation · GSE52005', paper['route'])
        self.assertEqual(
            set(QUEUE['PubMed', '38052824']['route']),
            {
                'Registry derived reference · NCT04110366',
                'GEO citation · GSE230494',
                'Cited literature',
            },
        )
        linked = {
            pmid for row in D['vaccine_links'] for field in links.CITATIONS for pmid in row[field]
        }
        self.assertEqual(len(linked), 232)
        self.assertTrue(all(('PubMed', pmid) in QUEUE for pmid in linked))

    def test_duplicate_report_aliases_are_detectable_but_never_auto_merged(self):
        path = DATA / 'review/history' / D['snapshot']['search_version'] / 'pubmed-aliases.csv'
        rows = audit_identifiers.read(path)
        aliases = audit_identifiers.validate_aliases(D, rows)
        self.assertEqual(len(rows), 3125)
        self.assertTrue(all(len(keys) == 1 for keys in aliases.values()))
        with self.assertRaisesRegex(ValueError, 'Incomplete queue'):
            audit_identifiers.validate_aliases(D, rows[:-1])
        empty = [r for r in rows if not r['doi']][:2]
        for row in empty:
            row['doi'] = '10.1234/test-duplicate'
        aliases = audit_identifiers.validate_aliases(D, rows)
        self.assertEqual(aliases['doi', '10.1234/test-duplicate'], {r['pmid'] for r in empty})

    def test_search_history_survives_a_later_edition(self):
        _, parent = audit_search.verify_history()
        current = audit_search.verify_vaccine_search(parent)
        with TemporaryDirectory() as tmp:
            data = Path(tmp)
            review = data / 'review'
            folder = review / 'history' / '2026-12-23.1'
            folder.mkdir(parents=True)
            (review / 'snapshot.json').write_text(json.dumps({'version': '2027-01-01.1'}))
            for file, src in [
                ('run.json', audit_search.HISTORY / folder.name / 'run.json'),
                ('replication.json', audit_search.HISTORY / folder.name / 'replication.json'),
            ]:
                (folder / file).write_bytes(src.read_bytes())
            with (
                patch.object(audit_search, 'DATA', data),
                patch.object(audit_search, 'HISTORY', folder.parent),
            ):
                self.assertEqual(audit_search.verify_vaccine_search(parent), current)
                bad = json.loads((folder / 'run.json').read_text())
                bad['queries']['vp1']['hits'] += 1
                (folder / 'run.json').write_text(json.dumps(bad))
                with self.assertRaisesRegex(ValueError, 'digest mismatch'):
                    audit_search.verify_vaccine_search(parent)

    def test_reconstruct_queries_and_check_plain_text(self):
        _, prior = audit_search.verify_history()
        queries, hits = audit_search.verify_vaccine_search(prior)
        self.assertEqual((len(queries), len(hits)), (46, 3709))
        self.assertFalse(prior[1].keys() - hits.keys())
        self.assertEqual(len(hits.keys() - prior[1].keys()), 501)
        self.assertEqual(hits['PubMed', '43230087'], {'pm6'})
        for name in ['query', 'old_query', 'new_query']:
            plain_cell('AREA[BriefTitle](flu OR influenza)', name, 'test')
            with self.assertRaisesRegex(ValueError, 'markup'):
                plain_cell('<a href="url">', name, 'test')


class AssignedVaccination(unittest.TestCase):
    def test_mixed_exposure_and_published_vaccine_groups_are_distinct(self):
        self.assertEqual(STUDIES['P0013']['pathway'], 'Vaccine then infection')
        self.assertEqual(STUDIES['P0043']['pathway'], 'Vaccine then infection')
        self.assertEqual(STUDIES['P0092']['pathway'], 'Check arms')
        self.assertEqual(STUDIES['P0073']['disposition'], 'Pipeline')
        evidence = {r['polis_id'] for r in D['vaccine_evidence']}
        self.assertEqual(evidence, {'P0097', 'P0098', 'P0099', 'P0100'})
        self.assertTrue(all(STUDIES[k]['pathway'] == 'Assigned vaccine' for k in evidence))
        roles = {
            r['polis_id']: r['relationship']
            for r in D['registrations']
            if r['identifier'] == 'NCT03999554'
        }
        self.assertEqual(roles, {'P0043': 'Separate', 'P0100': 'Linked'})
        trials = indexed(D['trials'], 'trial_id')
        self.assertEqual(trials['NCT03999554']['study_ids'], ['P0100'])
        obs = trials['NCT04059991']
        self.assertEqual((obs['decision'], obs['study_ids']), ('Screened out', []))
        self.assertIn((links.TRIAL, obs['trial_id']), QUEUE)

    def test_review_requires_assignment_repeats_and_linked_intervention(self):
        for field in ('assignment_locator', 'repeated_measure', 'repeated_host_locator', 'source_ids', 'checked_on'):
            d = deepcopy(D)
            d['vaccine_evidence'][0][field] = [] if field == 'source_ids' else None
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'missing evidence'):
                links.validate_review(d)
        d = deepcopy(D)
        row = next(r for r in d['vaccine_links'] if r['identifier'] == 'NCT04110366')
        self.assertEqual(row['allocation'], 'NON_RANDOMIZED')
        row['study_type'] = 'OBSERVATIONAL'
        with self.assertRaisesRegex(ValueError, 'trial-assigned'):
            links.validate_review(d)
        d = deepcopy(D)
        next(r for r in d['vaccine_links'] if r['identifier'] == 'GSE52005')['geo_pmids'] = ['1']
        with self.assertRaisesRegex(ValueError, 'GEO citation'):
            links.validate_review(d)

    def test_zero_link_records_and_reassessments_cannot_disappear(self):
        targets = links.frame(D['hits'], D['reassessment'])
        self.assertEqual(Counter(k[0] for k in targets), {links.GEO: 230, links.TRIAL: 170})
        self.assertEqual(len(D['reassessment']), 214)
        self.assertTrue(all(screening.record_key(r) in QUEUE for r in D['reassessment']))
        missing = next(r for r in D['vaccine_links'] if not any(r[f] for f in links.CITATIONS))
        with self.assertRaisesRegex(ValueError, 'Missing vaccine reference'):
            links.validate(targets, [r for r in D['vaccine_links'] if r != missing], END)
        for values in (['abc'], ['1', '1'], ['2', '1']):
            row = dict(
                database=links.GEO, identifier='GSE1', geo_pmids=values, checked_on=END.isoformat()
            )
            with self.assertRaisesRegex(ValueError, 'invalid linked'):
                links.validate({(links.GEO, 'GSE1')}, [row], END)

    def test_partial_registry_and_archive_results_are_rejected(self):
        def registry(*_):
            return dict(totalCount=0, studies=[])

        def archive(*_):
            return {'esearchresult': dict(count='0', idlist=[])}

        with self.assertRaisesRegex(ValueError, 'Incomplete registry'):
            list(links.trials(['NCT12345678'], registry))
        with self.assertRaisesRegex(ValueError, 'Incomplete vaccine GEO'):
            list(links.series(['GSE1'], archive))

    def test_results_and_inferred_links_exclude_background(self):
        def fetch(*_):
            record = {
                'protocolSection': {
                    'identificationModule': {'nctId': 'NCT12345678'},
                    'designModule': {'studyType': 'INTERVENTIONAL'},
                    'referencesModule': {
                        'references': [
                            {'type': 'BACKGROUND', 'pmid': '11'},
                            {'type': 'RESULT', 'pmid': '12'},
                            {'type': 'RESULT', 'pmid': '12'},
                            {'type': 'DERIVED', 'pmid': '13'},
                            {'type': 'RESULT', 'citation': 'No PMID'},
                        ]
                    },
                }
            }
            return dict(totalCount=1, studies=[record])

        (row,) = links.trials(['NCT12345678'], fetch)
        self.assertEqual(row['result_pmids'], ['12'])
        self.assertEqual(row['derived_pmids'], ['13'])


if __name__ == '__main__':
    unittest.main()
