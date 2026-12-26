"""Exercise reviewer tools with synthetic responses only. No live requests or saved ballots."""

from collections import Counter
from contextlib import redirect_stderr
from copy import deepcopy
from datetime import date
import io
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import assessment
import calibration
from catalog import catalog, validate
import materials
from relationships import edges, scope_rows
from render import selection_flow
import screening as s

D = catalog(unread=True)
EDITION = D['snapshot']['version']
FRAME = s.candidates(D)
DAY = date(2026, 12, 22)
TIME = '2026-12-20T12:30:00+00:00'
CACHE = {
    k: dict(
        database=k[0],
        identifier=k[1],
        source_url=r['url'],
        edition=EDITION,
        retrieved_utc=TIME,
        title='Local title',
        summary='Local summary',
        text_status='Available',
    )
    for k, r in FRAME.items()
}


def response(key, code='XX', stage='screen', decision='advance', **kw):
    return dict(
        database=key[0],
        identifier=key[1],
        source_url=FRAME[key]['url'],
        reviewer=code,
        stage=stage,
        role='reviewer',
        decision=decision,
        reason=kw.get('reason', ''),
        duplicate_database=kw.get('duplicate_database', ''),
        duplicate_identifier=kw.get('duplicate_identifier', ''),
        locator='Test table',
        decided_on='2026-12-20',
    )


class LocalTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def sheet(self, name, fields, rows):
        path = self.root / name
        path.write_text(s.as_csv(fields, rows), encoding='utf-8')
        return path


class Materials(LocalTest):
    def test_no_private_text_escapes(self):
        path = self.sheet('cache.csv', materials.HEADER, CACHE.values())
        data = materials.read_cache(path, D)
        rows = list(s.attach_material([response(next(iter(FRAME)))], data))
        worksheet = self.sheet('work.csv', s.FIELDS + s.CONTEXT, rows)
        with self.assertRaisesRegex(ValueError, 'edition'):
            s.read_decisions(worksheet, worksheet=True, edition='older')
        with self.assertRaisesRegex(ValueError, 'standard'):
            s.read_decisions(worksheet)
        votes = s.read_decisions(worksheet, worksheet=True, edition=EDITION)
        self.assertEqual(votes, [response(next(iter(FRAME)))])
        self.assertNotIn('Local summary', s.as_csv(s.FIELDS, votes))
        self.assertEqual(s.reconcile(D, votes)[1]['by_status']['screen_one_review'], 1)
        with self.assertRaisesRegex(ValueError, 'Malformed'):
            s.validate_vote(rows[0], FRAME, DAY)

    def test_formal_sheets_require_the_edition_and_one_reviewer(self):
        a, b = list(FRAME)[:2]
        simple = self.sheet('legacy.csv', s.FIELDS, [response(a)])
        with self.assertRaisesRegex(ValueError, 'edition'):
            s.read_decisions(simple, worksheet=True, edition=EDITION)
        fields = s.FIELDS + ('edition',)
        v1, v2 = dict(response(a), edition=EDITION), dict(response(b, 'YY'), edition=EDITION)
        plain = self.sheet('plain.csv', fields, [v1])
        self.assertEqual(s.read_decisions(plain, worksheet=True, edition=EDITION), [response(a)])
        with self.assertRaisesRegex(ValueError, 'edition'):
            s.read_decisions(plain, worksheet=True, edition='older')
        mixed = self.sheet('mixed.csv', fields, [v1, v2])
        with self.assertRaisesRegex(ValueError, 'separate worksheet'):
            s.read_decisions(mixed, worksheet=True, edition=EDITION)

    def test_missing_fields_unsafe_content_and_duplicate_records(self):
        row = next(iter(CACHE.values()))
        for change, reason in [
            ({'source_url': 'https://other.test/'}, 'Stale'),
            ({'title': ' =bad'}, 'Unsafe'),
            ({'title': ''}, 'needs a reason'),
            ({'retrieved_utc': '2000-01-01'}, 'retrieval time'),
        ]:
            path = self.sheet('bad.csv', materials.HEADER, [{**row, **change}])
            with self.assertRaisesRegex(ValueError, reason):
                materials.read_cache(path, D)
        for pair, reason in [([row, row], 'duplicate'), ([row], 'incomplete')]:
            path = self.sheet('bad.csv', materials.HEADER, pair)
            with self.assertRaisesRegex(ValueError, reason):
                materials.read_cache(path, D)
        for name in ('data/reviewer.csv', '.work/../catalog/work.csv'):
            with self.assertRaisesRegex(ValueError, '.work'):
                materials.private(ROOT / name)
        self.assertTrue(
            materials.private(ROOT / '.work/subdir/data.csv').is_relative_to(ROOT / '.work')
        )
        self.assertEqual(materials.clean(' <i>=unsafe()</i> '), "'=unsafe()")
        self.assertIn('x < 2', materials.clean('x < 2 and y > 3'))

    def test_structured_abstract_and_empty_title(self):
        root = ET.fromstring(
            '<x><PubmedArticle><MedlineCitation><PMID>9</PMID><Article>'
            '<ArticleTitle>Some <i>title</i></ArticleTitle><Abstract><AbstractText Label="A">'
            'Alpha <i>beta</i></AbstractText><AbstractText>Gamma</AbstractText></Abstract></Article>'
            '</MedlineCitation></PubmedArticle></x>'
        )
        self.assertEqual(
            list(materials.pubmed_items(root)), [('9', 'Some title', 'A · Alpha beta Gamma')]
        )

    def test_pubmed_book_documents_keep_their_pmid_and_prefer_the_chapter_title(self):
        root = ET.fromstring(
            '<PubmedArticleSet><PubmedBookArticle><BookDocument><PMID>11</PMID>'
            '<Book><BookTitle>Research <i>survey</i></BookTitle></Book>'
            '<Abstract><AbstractText Label="Results">Example</AbstractText></Abstract>'
            '</BookDocument></PubmedBookArticle><PubmedBookArticle><BookDocument><PMID>12</PMID>'
            '<Book><BookTitle>Parent title</BookTitle></Book><ArticleTitle>A chapter</ArticleTitle>'
            '</BookDocument></PubmedBookArticle><PubmedBookArticle/><DeleteCitation/></PubmedArticleSet>'
        )
        self.assertEqual(list(materials.pubmed_items(root)),
                         [('11', 'Research survey', 'Results · Example'), ('12', 'A chapter', '')])

    def test_accession_search_filters_series_and_matches_accessions(self):
        with patch(
            'materials.request',
            side_effect=[
                {'esearchresult': {'idlist': ['123'], 'count': '1'}},
                {'result': {'uids': ['123'], '123': {'accession': 'GSE2', 'title': 'Trial'}}},
            ],
        ) as get:
            self.assertEqual(list(materials.entrez(['GSE2'], 'gds')), [('GSE2', 'Trial', None)])
            self.assertIn('AND GSE[ETYP]', get.call_args_list[0].args[1]['term'])
        with patch(
            'materials.request', return_value={'esearchresult': {'idlist': ['1'], 'count': '2'}}
        ):
            with self.assertRaisesRegex(ValueError, 'Incomplete'):
                list(materials.entrez(['ABC'], 'bioproject'))

    def test_failed_lookup_has_reason_and_no_mismatched_answer(self):
        frame = {('test', '1'): {'url': 'https://example.org/1'}}
        for answer in ([('2', 'Wrong', '')], [('1', 'Title', ''), ('1', 'Duplicate', '')]):
            with (
                patch.dict(materials.BATCH, {'test': (1, lambda batch: answer)}),
                redirect_stderr(io.StringIO()),
            ):
                row = materials.build_rows(frame, EDITION, TIME)[0]
                self.assertFalse(row['title'])
                self.assertIn('Retry', row['text_status'])
        old = dict(row, edition='other', title='Should not transfer')
        with redirect_stderr(io.StringIO()):
            row = materials.build_rows(frame, EDITION, TIME, {('test', '1'): old})[0]
        self.assertEqual(row['text_status'], materials.MANUAL)
        self.assertFalse(row['title'])


class Calibration(LocalTest):
    def test_blinded_fixed_frame(self):
        groups = calibration.select(D)
        self.assertEqual(Counter(groups.values()), {'enriched': 50, 'random': 50})
        other = {**D, 'hits': D['hits'][::-1]}
        self.assertEqual(list(groups), list(calibration.select(other)))
        self.assertNotEqual(set(groups), set(calibration.select(D, 'second')))
        self.assertTrue(set(groups) <= FRAME.keys())
        for key in ('stratum', 'query_ids', 'route', 'status', 'disposition', 'source_ids'):
            self.assertNotIn(key, calibration.COLUMNS)

    def test_undefined_agreement_and_uncertainty(self):
        report = calibration.summarize([(1, 1)] * 5, repetitions=20)
        self.assertIsNone(report['metrics']['kappa']['estimate'])
        self.assertIsNone(report['metrics']['negative_agreement']['bootstrap_95'])
        self.assertEqual(report['metrics']['positive_agreement']['estimate'], 1)
        sample = calibration.rates([(1, 1), (1, 0), (0, 1), (0, 0)])
        self.assertEqual(
            sample, dict(kappa=0, positive_agreement=0.5, negative_agreement=0.5, agreement=0.5)
        )
        with self.assertRaises(ValueError):
            calibration.rates([])

    def test_independence_lock_and_disagreement(self):
        rows = calibration.prepare(D, CACHE)

        def filled(code):
            return [
                dict(
                    r,
                    decision='advance',
                    reviewer=code,
                    locator='Example figure',
                    decided_on='2026-12-20',
                )
                for r in rows
            ]

        a = filled('AA')
        b = filled('BB')
        b[0].update(decision='exclude', reason='wrong_exposure')
        x = self.sheet('a', calibration.COLUMNS, a)
        y = self.sheet('b', calibration.COLUMNS, b)
        result = calibration.compare(D, CACHE, x, y)
        self.assertEqual(sum(len(result[k]['discrepancies']) for k in ('random', 'enriched')), 1)
        self.assertEqual(result['enriched']['n'], 50)
        with self.assertRaisesRegex(ValueError, 'independent'):
            calibration.compare(D, CACHE, x, x)
        with self.assertRaisesRegex(ValueError, 'standard'):
            s.read_decisions(x, worksheet=True, edition=EDITION)
        for invalid, reason in [
            (a[:-1], 'incomplete'),
            (a + [a[0]], 'repeated'),
            ([dict(a[0], title='Replaced')] + a[1:], 'material'),
            ([dict(a[0], reviewer='BB')] + a[1:], 'exactly one'),
        ]:
            file = self.sheet('bad', calibration.COLUMNS, invalid)
            with self.assertRaisesRegex(ValueError, reason):
                calibration.read_votes(file, rows, FRAME, DAY)


class FlowAndGroups(unittest.TestCase):
    def test_nonzero_flow_and_reopen(self):
        keys = list(FRAME)[:8]
        pair = ('AA', 'BB')
        votes = [response(k, code) for k in keys[:6] for code in pair]
        for k, choice in zip(keys, ('include', 'exclude', 'unclear', 'unavailable')):
            votes.extend(
                response(
                    k, c, 'full', choice, reason='no_primary_evidence' if choice == 'exclude' else ''
                )
                for c in pair
            )
        votes.append(response(keys[4], 'AA', 'full', 'include'))
        votes.extend(
            response(
                keys[6],
                code,
                decision='exclude',
                reason='duplicate',
                duplicate_database=keys[0][0],
                duplicate_identifier=keys[0][1],
            )
            for code in pair
        )
        d = {**D, 'decisions': votes}
        _, flow = s.reconcile(d)
        # Listed reports start at full evidence, so they join the six records that people advanced here.
        listed = len(s.listed_reports(D))
        self.assertFalse(s.listed_reports(D).intersection(keys))
        self.assertEqual(flow['pending'], len(FRAME) - 3)
        self.assertEqual(
            flow['stages'],
            dict(
                identified=len(FRAME),
                listed=listed,
                screening_pending=len(FRAME) - 7 - listed,
                screening_resolved=7,
                screening_excluded=1,
                advanced=6 + listed,
                awaiting_first_attempt=1 + listed,
                later=0,
                full_attempt_recorded=5,
                full_review_pending=1,
                unavailable=1,
                unclear=1,
                full_excluded=1,
                included=1,
                duplicates_among_exclusions=1,
            ),
        )
        diagram = ET.fromstring(selection_flow({**d, 'review_status': flow}))
        labels = set(diagram.itertext())
        self.assertIn('Advanced to second stage', labels)
        self.assertIn('Assessed on available evidence', labels)
        for stage, n in (('screen', 6), ('full', 4)):
            retained, retired, event = s.reopen(d, keys[0], stage, 'CC', 'Corrected report', DAY)
            self.assertEqual(len(retired), n)
            self.assertEqual(len(retired) + len(retained), len(votes))
            self.assertEqual(len(event['affected']), 2)
            self.assertEqual(event['review_status']['included'], 0)
            self.assertEqual(len(event['previous_ledger_sha256']), 64)
        self.assertEqual(s.reconcile(d)[1], flow)
        with self.assertRaisesRegex(ValueError, 'No votes'):
            s.reopen(d, keys[-1], 'screen', 'CC', 'New data', DAY)

    def test_links_and_scope_triage(self):
        rows = list(scope_rows(D))
        self.assertEqual(len(rows), len(D['studies']))
        self.assertTrue(all(r['formal_arm_decision'] == 'Pending' and r['question'] for r in rows))
        self.assertTrue(any(e['relationship'] == 'Subset of' for e in edges(D)))
        for change in (
            {'claim_ids': ['C999']},
            {'polis_id': 'P0005'},
            {'source_ids': ['HR']},
            {'group_kind': 'Case'},
            {'locator': None},
        ):
            d = deepcopy(D)
            d['groups'][0].update(change)
            with self.assertRaisesRegex(ValueError, 'group'):
                validate(d)
        d = deepcopy(D)
        for table, col in [('releases', 'unit'), ('access', 'listed_unit')]:
            next(r for r in d[table] if r['accession'] == 'E-MTAB-13038')[col] = 'assays'
        with self.assertRaisesRegex(ValueError, 'BioStudies unit'):
            validate(d)


class Assessment(LocalTest):
    def test_tasks_per_link_and_no_votes(self):
        tasks = list(assessment.prompts(D))
        self.assertEqual(len({assessment.task_key(p) for p in tasks}), len(tasks))
        self.assertEqual(sum(p['kind'] == 'count' for p in tasks), len(D['counts']))
        self.assertTrue(all(not set(p).intersection(assessment.ANSWER) for p in tasks))
        for field, prompt in [('arm_and_scope', 'assignment evidence'),
                              ('repeated_host_measures', 'same people')]:
            subset = [p for p in tasks if p['kind'] == 'record' and p['field'] == field]
            self.assertEqual(len(subset), len(D['studies']))
            self.assertTrue(all(prompt in p['question_context'] for p in subset))
        self.assertEqual(
            sum(p['kind'] == 'link' for p in tasks), 6 * sum(len(r['study_ids']) for r in D['releases'])
        )
        with self.assertRaisesRegex(ValueError, 'standard'):
            s.read_decisions(
                self.sheet('form', assessment.HEADER, tasks), worksheet=True, edition=EDITION
            )

    def test_paired_assessments_and_locked_disputes(self):
        template = next(assessment.prompts(D))

        def fill(name, code, value, **kw):
            row = dict(
                template,
                reviewer=code,
                finding='reported',
                value=value,
                unit='people',
                population='Enrolled',
                basis='Observed',
                assessed_on='2026-12-21',
                evidence_url='https://example.org/study',
                source_version='1',
                locator='Table 1',
                rationale='Example only',
            )
            row.update(kw)
            return self.sheet(name, assessment.HEADER, [row])

        a, b, c = fill('a', 'AA', '24'), fill('b', 'BB', '23'), fill('c', 'CC', '23')
        self.assertEqual(assessment.compare(D, [a, b], DAY)[0]['status'], 'conflict')
        row = assessment.compare(D, [a, b, c], DAY)[0]
        self.assertEqual(
            (row['status'], row['paired_value'], row['differences']), ('adjudicated', '23', 'value')
        )
        with self.assertRaisesRegex(ValueError, 'Independent'):
            assessment.compare(D, [a, a], DAY)
        for changes, pattern in [
            ({'locator': ''}, 'locator'),
            ({'basis': 'Unclear'}, 'population'),
            ({'assessed_on': '2026-12-19'}, 'earlier'),
            ({'source_version': ''}, 'versioned'),
            ({'value': '-12'}, 'unsafe'),
            ({'finding': 'unavailable'}, 'impute'),
        ]:
            with self.assertRaisesRegex(ValueError, pattern):
                assessment.compare(
                    D,
                    [a, b, fill('bad', 'CC', '23', **changes)]
                    if 'value' not in changes
                    else [a, b, fill('bad', 'CC', changes['value'])],
                    DAY,
                )
        b = fill('b', 'BB', '24')
        with self.assertRaisesRegex(ValueError, 'discordant'):
            assessment.compare(D, [a, b, c], DAY)

    def test_conflicting_appraisal_requires_both_sources(self):
        row = {k: '' for k in assessment.HEADER}
        row.update(next(p for p in assessment.prompts(D) if p['kind'] == 'link'))
        row.update(
            reviewer='AA',
            finding='conflicting',
            assessed_on='2026-12-21',
            evidence_url='https://example.org/source',
            source_version='1',
            locator='Table 2',
            rationale='Incompatible labels',
        )
        with self.assertRaisesRegex(ValueError, 'conflicting evidence'):
            assessment.validate_response(row, DAY)
        row.update(contrary_url='https://example.org/other', contrary_locator='Results')
        assessment.validate_response(row, DAY)
        row.update(finding='unavailable', contrary_url='', contrary_locator='')
        assessment.validate_response(row, DAY)


if __name__ == '__main__':
    unittest.main()
