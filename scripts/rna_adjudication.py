#!/usr/bin/env python3
"""Verify the independent RNA review or attach the adjudicated metadata to the frozen matrix views."""

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
import os
from pathlib import Path
import re

from catalog import ROOT, indexed, require
from host_collection import verify_folder
from host_data import digest
from materials import private
import rna_resolution as parent
import rna_review_evidence as evidence
from rna_sources import read
import rna_watch as watch

BASE = watch.ADJUDICATION
REVIEW_SHA = '3103a3e50b96d194b5935d9008a403255a71cac709448fc265f24a85b0f4a695'
SIGNALS = {'P0003', 'P0004', 'P0012', 'P0101'}
DISPUTES = {'MED:32601336': 'out of scope', 'MED:38788629': 'context', 'MED:41593342': 'secondary'}
IMPLEMENTATION = (
    'scripts/rna_adjudication.py',
    'scripts/rna_review_evidence.py',
    'scripts/rna_resolution.py',
    'scripts/rna_watch.py',
    'scripts/rna_review_start.py',
    'docs/rna-adjudication.md',
)
CVIA = {'G01': (4, parent.CVIA_ORDER[3]), 'G02': (2, parent.CVIA_ORDER[1]), 'G03': (1, parent.CVIA_ORDER[0])}


def data(name):
    return json.loads((BASE / name).read_bytes())


def table(name):
    return read(BASE / (name + '.csv'))


def signatures():
    require(
        digest(BASE / 'review.json') == REVIEW_SHA, 'The adjudication record changed. Issue a new edition.'
    )
    lock = data('review.json')
    require(
        lock['edition'] == watch.CURRENT
        and lock['parent'] == watch.EDITION
        and lock['parent_watch'] == watch.BASE_DIGEST
        and lock['parent_tables'] == parent.CHECKSUMS
        and lock['analysis_manifest'] == parent.BUNDLE_SHA
        and lock['roles']['human_signoff'] is False,
        'Unverified parent edition or review attribution',
    )
    require(
        not BASE.is_symlink() and {p.name for p in BASE.iterdir()} == {'review.json', *lock['tables']},
        'Unexpected review files',
    )
    for name, tag in lock['tables'].items():
        require(
            not (BASE / name).is_symlink() and digest(BASE / name) == tag, 'Review record changed ' + name
        )
    return lock


def screen_check(lock, screen, left, right, earlier, adjudicator, watchlist):
    previous = indexed(earlier, 'record')
    final, first, second, referee = [indexed(rows, 'record') for rows in (screen, left, right, adjudicator)]
    require(
        first.keys() == second.keys() == previous.keys() == final.keys()
        and len(final) == 94
        and set(DISPUTES) <= referee.keys() <= final.keys(),
        'Review panel coverage changed',
    )
    papers = {}
    for record in watchlist.values():
        if record['kind'] == 'literature':
            for label, tag in record['facts']['items'].items():
                require(papers.setdefault(label, tag) == tag, 'Inconsistent paper across searches')
    disagreements = {}
    for label, r in final.items():
        a, b = first[label], second[label]
        old = previous[label]
        require(
            (r['prior'], r['doi'], r['searches']) == (old['decision'], old['doi'], old['searches'])
            and r['index_digest'] == papers[label],
            'Citation drift',
        )
        retained = 'retrieve' in (a['decision'], b['decision']) or old['decision'] in (
            'direct evidence',
            'context',
            'limited access',
        )
        for ballot in (a, b):
            require(
                ballot['decision'] in ('retrieve', 'exclude', 'version')
                and ballot['reason']
                and bool(ballot['version_of']) == (ballot['decision'] == 'version'),
                'Incomplete bibliographic vote',
            )
        different = (a['decision'], a['version_of']) != (b['decision'], b['version_of'])
        require(
            (r['first_a'], r['first_b']) == (a['decision'], b['decision'])
            and r['disagreement'] == ('yes' if different else 'no')
            and r['retained_for_review'] == ('yes' if retained else 'no'),
            'Candidate was lost or a ballot was overwritten',
        )
        if different:
            require(
                label in referee and referee[label]['disposition'] == r['decision'],
                'Missing resolution of a screening disagreement',
            )
            disagreements[label] = r['decision']
        require(
            r['locator']
            and r['rationale']
            and r['source'].startswith('https://')
            and (
                not retained
                or r['access']
                in ('article passages', 'preprint PDF', 'abstract only', 'limited public transcription')
            ),
            'Missing access level or reason',
        )
        require(bool(r['version_of']) == (r['decision'] == 'linked version'), 'Broken version label')
        if r['version_of']:
            linked = r['version_of']
            require(linked in final and not final[linked]['version_of'], 'Version cycle or missing article')
            if label == 'PPR:PPR610771':
                require(
                    linked == 'MED:39908344' and 'MED:36778336' in papers and label in referee,
                    'Missing PubMed bridge',
                )
            else:
                require(a['version_of'] == b['version_of'] == linked, 'Unreviewed version link')
    require(
        disagreements == DISPUTES
        and lock['adjudicated_disagreements'] == sorted(DISPUTES)
        and len(final) - len(disagreements) == lock['screen_matched'] == 91
        and sum(r['retained_for_review'] == 'yes' for r in screen) == lock['retained_for_review'] == 38
        and sum(r['prior'] != r['decision'] for r in screen) == lock['changed_screen_dispositions'] == 10
        and Counter(r['decision'] for r in screen) == lock['screen_outcomes']
        and sum(r['access'] in ('article passages', 'article text search') for r in screen) == 84,
        'Inconsistent screening accounting',
    )


def verify_claims(lock, register, sources):
    old = indexed(read(parent.BASE / 'decisions.csv'), 'claim')
    current = indexed(table('adjudication'), 'claim')
    protocol = data('protocol.json')
    require(
        protocol['human_sign_off'] is False and protocol['edition'] == watch.CURRENT,
        'Incorrect review attribution',
    )
    require(
        current.keys() == old.keys()
        and len(current) == 11
        and {key: r['status'] for key, r in current.items()} == {key: r['status'] for key, r in old.items()}
        and {old[k]['study'] for k, v in current.items() if v['status'] in ('unavailable', 'conflict')}
        == SIGNALS,
        'Unverified assignment or missing claim',
    )
    for name in ('sources-a', 'sources-b'):
        ballot = indexed(table(name), 'claim')
        require(
            current.keys() == ballot.keys()
            and all(
                v['status'] == current[k]['status']
                and v['finding']
                and v['source_locators']
                and v['analysis_limit']
                for k, v in ballot.items()
            ),
            'Missing or inconsistent independent judgment',
        )
    sub = indexed(table('issues'), 'issue')
    actions = indexed(table('actions'), 'issue')
    require(
        len(sub) == 32
        and len(actions) == 39
        and sub.keys() <= actions.keys()
        and Counter(v['action'] for v in actions.values()) == lock['actions'],
        'Issue coverage changed',
    )
    for name, r in actions.items():
        require(
            r['claim'] in current
            and r['source_status'] in protocol['source_ballot']
            and r['analysis_decision']
            and r['reopen_on'],
            'Unreviewed issue',
        )
        if name in sub:
            require(
                (sub[name]['claim'], sub[name]['status']) == (r['claim'], r['source_status']),
                'Adjudication drift',
            )
    used = set()
    for row in [*actions.values(), *table('denominators'), *table('index-links')]:
        used.update(row['evidence'].split('|'))
    require(used == register.keys(), 'Missing or orphaned source')
    for row in register.values():
        require(
            row['source'].startswith('https://')
            and row['locator']
            and (row['watch'] in sources or 'manual' in row['check']),
            'Invalid source locator',
        )
    for row in [*register.values(), *table('screen')]:
        tag = row['object_sha256']
        require(
            bool(row['reviewed_object']) == bool(tag)
            and (
                not tag or re.fullmatch('[0-9a-f]{64}', tag) and row['reviewed_object'].startswith('https://')
            ),
            'Incomplete object provenance',
        )
    notices = {r['record']: r['related'] for r in table('index-links')}
    require(
        notices
        == {
            'MED:37225997': 'MED:34252919',
            'MED:35769471': 'MED:35663997',
            'MED:31120522': 'MED:22441650',
            'MED:36778336': 'MED:39908344',
        }
        and set(notices)
        == set(sources['papers-notices']['facts']['items']) | set(sources['papers-bridge']['facts']['items']),
        'Unreviewed notice or preprint revision',
    )


def check_denominators(rows, sources, audit):
    by_study = defaultdict(dict)
    for r in rows:
        section = by_study[r['study']]
        require(
            r['population'] not in section and r['interpretation'] and r['unit'],
            'Repeated or undefined population',
        )
        parent.vector(r)
        section[r['population']] = r
    require(len(rows) == 59 and set(by_study) == set(parent.SCOPE), 'Incomplete denominator ledger')
    original = [by_study[r['study']][r['population']] for r in read(parent.BASE / 'denominators.csv')]
    parent.confirm_counts(sources, original)
    for study, cohort in audit['cohorts'].items():
        populations = by_study[study]
        for name, n, profiles in [
            ('RNA candidates', cohort['source_histories'], cohort['source_rows']),
            ('RNA selected', cohort['selected']['histories'], cohort['selected']['rows']),
        ]:
            row = populations[name]
            require(
                (int(row['total']), int(row['profiles'])) == (n, profiles), 'Independent assay counts differ'
            )
    cvia = by_study['P0102']
    require(
        parent.vector(cvia['Serum pools']) == [19, 15, 10]
        and cvia['Serum pools']['ordering'].split('|')[-1] == 'pooled placebo C'
        and parent.vector(cvia['RNA candidates']) == [16, 13, 0, 15, 0],
        'The two 44-person populations differ in specimen and treatment groups',
    )
    flow = audit['registry']['NCT03300050']['flow']
    for name, step in [
        ('Registry full course', 'Received All Scheduled Treatments'),
        ('Registry study completion', 'COMPLETED'),
        ('Registry noncompletion', 'NOT COMPLETED'),
    ]:
        require(parent.vector(cvia[name]) == flow[step], 'Incorrect clinical milestone')
    require(
        flow['Received All Scheduled Treatments'] != flow['COMPLETED']
        and [a + b for a, b in zip(flow['COMPLETED'], flow['NOT COMPLETED'], strict=True)] == flow['STARTED'],
        'Trial completion drift',
    )
    for name, step in [
        ('Full course outside group 3', 'Received All Scheduled Treatments'),
        ('Completion outside group 3', 'COMPLETED'),
    ]:
        vector = flow[step].copy()
        vector[2] = 0
        require(parent.vector(cvia[name]) == vector and sum(vector) == 54, 'Clinical subset changed')
    require(
        parent.vector(by_study['P0012']['Relevant trial starts'])
        == [sources['NCT02755948']['facts']['STARTED'][2], sources['NCT04204993']['facts']['STARTED'][0]]
        == [10, 20],
        'Parent trial bounds changed',
    )
    vax = by_study['P0101']
    require(
        int(vax['Prediction comparison at day 28']['total']) == 25
        and int(vax['Adjuvanted comparator elsewhere']['total']) == 33,
        'Adjuvanted comparator populations changed',
    )
    require(
        parent.vector(vax['Selected day 21']) == [29, 16]
        and parent.vector(vax['Deposited day 0 and day 21']) == [31, 16]
        and int(vax['Selected day 21']['total'])
        == audit['cohorts']['P0101']['selected_boundary_reference_available']['histories'],
        'Incorrect coverage of day 21',
    )


def verify_review():
    """Verify all locked aggregate records offline. No network or participant records required."""
    lock = signatures()
    parent.verify_review()
    sources = watch.reviewed()
    require(len(sources) == 68, 'Incomplete monitoring baseline')
    screen_check(
        lock['agreement'],
        table('screen'),
        table('screen-a'),
        table('screen-b'),
        read(parent.BASE / 'screen.csv'),
        table('screen-adjudicator'),
        sources,
    )
    verify_claims(lock, indexed(table('evidence'), 'evidence'), sources)
    counts = data('methods-counts.json')
    check_denominators(table('denominators'), sources, counts)
    report = data('methods-aggregate.json')
    require(
        report['files']['counts.json'] == counts['private_audit_sha256']
        and report['files']['matrix.json'] == digest(BASE / 'methods-matrix.json')
        and not report['human_signoff']
        and not report['assignments_added']
        and not report['changes_to_release']
        and not report['frozen_values_changed'],
        'Independent audit disconnected from the review',
    )
    replay = data('replay.json')
    require(
        replay['status'] == replay['qc_replay']['status'] == 'passed'
        and replay['manifest'] == lock['analysis_manifest']
        and replay['original_measurements_verified'] == 54287185
        and replay['recovery_independent']['column_matches_per_evaluation'] == 1,
        'Review the independent numerical replay',
    )
    return lock


def vax_visits(samples, visits):
    """Validate paired availability at each period. This function does not change an expression reference."""
    raw = defaultdict(dict)
    selected = defaultdict(dict)
    arms = {}
    for row in samples:
        if row['study'] != 'P0101':
            continue
        require(
            row['specimen'] == 'whole blood' and row['arm'] in parent.VAX_ORDER, 'Unexpected VAX assay label'
        )
        h = row['history']
        day = int(row['visit'].removeprefix('Day'))
        require(
            day * 24 == float(row['nominal_hour'])
            and h not in raw[day]
            and arms.setdefault(h, row['arm']) == row['arm'],
            'Inconsistent deposited visit',
        )
        raw[day][h] = row['arm']
        if row['selected'] == 'True':
            require(float(row['reference_hour']) == 0, 'The original reference must stay at day zero')
            selected[day][h] = row['arm']
    require(
        set(raw) == set(selected) == {0, 1, 3, 7, 21, 22, 24, 28}
        and len(arms) == 50
        and len(raw[0].keys() & raw[21].keys()) == 47
        and len(selected[0]) == 48
        and len(selected[21]) == 45,
        'Missing VAX history or reference',
    )
    later = set().union(*(selected[d] for d in (22, 24, 28)))
    require(
        len(later) == 46 and selected[21].keys() <= later <= selected[0].keys(), 'Check later VAX coverage'
    )
    require([int(r['day']) for r in visits] == [1, 3, 7, 22, 24, 28], 'Incomplete visit checks')
    for check in visits:
        day = int(check['day'])
        ref = 0 if day < 21 else 21
        period = [raw[ref + shift] for shift in (0, 1, 3, 7)]
        require(
            int(check['period_reference']) == ref
            and sum(map(len, period)) == int(check['period_profiles'])
            and len(set().union(*period)) == int(check['period_histories'])
            and int(check['s5_rows']) == int(check['s11_rows']) == 23,
            'Recheck VAX period accounting',
        )
        for key, group in [
            ('deposited', raw[day]),
            ('paired_before_qc', raw[day].keys() & raw[ref].keys()),
            ('selected', selected[day]),
            ('pairable_after_qc', selected[day].keys() & selected[ref].keys()),
        ]:
            distribution = Counter(arms[h] for h in group)
            require(
                [distribution[k] for k in parent.VAX_ORDER]
                == [int(check[key + '_as03']), int(check[key + '_plain'])],
                'Inconsistent ' + key + ' count',
            )
    return set(selected[21]), later


def annotate_one(sample, review, boundary, later):
    """Add interpretation fields without imputing exposure, actual timestamps, parent trial or dose."""
    require(
        all(sample[name] == review[name] for name in ('sample_key', 'study', 'history', 'arm', 'selected')),
        'Original review and sample disagree',
    )
    row = dict(review)
    study = sample['study']
    chosen = sample['selected'] == 'True'
    require(row['review_open_assignment'] == str(study in SIGNALS), 'Assignment status changed')
    row.update(
        review_has_selected_day21='',
        review_day21_pair_available='',
        review_cvia_group_number='',
        review_cvia_planned_baseline_visit='',
        review_imperial_visit_role='',
        review_imperial_followup_day='',
        review_imperial_gap_verified='',
        review_timing_note='',
    )
    if study == 'P0012':
        label = int(sample['visit'])
        require(
            label in {0, 1, 2, 3, 7, 10, 14}
            and float(sample['nominal_hour']) == 24 * label
            and not sample['trial']
            and sample['arm'] == 'combined release'
            and sample['specimen'] == 'nasal scrape',
            'Unexpected nasal schedule or assignment',
        )
        # Both articles describe day -14. The parent protocols differ on pre-challenge visits.
        # The nasal archive encodes baseline as 0 without a calendar day or individual trial key.
        row['review_imperial_visit_role'] = 'baseline' if label == 0 else 'follow-up'
        row['review_imperial_followup_day'] = label if label else ''
        row['review_timing_note'] = (
            'Nasal 0 is a baseline code. Reference date and elapsed interval unverified.'
        )
        if chosen:
            require(
                float(sample['reference_hour']) == 0
                and ((label == 0) == (sample['analysis_role'] == 'Reference')),
                'Unexpected selected nasal reference',
            )
            if label:
                row['review_imperial_gap_verified'] = 'no'
    elif study == 'P0101':
        row['review_timing_note'] = (
            'Frozen reference is day 0. Day-21 sample availability does not verify dosing.'
        )
        if chosen:
            h = sample['history']
            require(
                row['review_has_selected_after_day21'] == ('yes' if h in later else 'no'),
                'Later-visit status changed',
            )
            row['review_has_selected_day21'] = 'yes' if h in boundary else 'no'
            if float(sample['nominal_hour']) > 504:
                row['review_day21_pair_available'] = row['review_has_selected_day21']
    elif study == 'P0102':
        group, arm = CVIA.get(sample['group_code'], (None, None))
        require(group is not None and sample['arm'] == arm, 'Regimen and internal group do not agree')
        row['review_cvia_group_number'] = group
        # Table 14 gives the planned transcriptomic reference by regimen, separate from actual collection.
        row['review_cvia_planned_baseline_visit'] = 'Visit 02' if group in (1, 2) else 'Visit 03'
        row['review_timing_note'] = (
            'GEO 0 codes baseline. Planned visits differ by group. Elapsed times and actual visits unverified.'
        )
    elif study == 'P0004':
        row['review_timing_note'] = 'Early timing differs across reports. No individual administration time.'
    elif study == 'P0003':
        row['review_timing_note'] = 'Sampling time only. No individual administration time.'
    return row


def annotate(samples, annotations):
    original = indexed(annotations, 'sample_key')
    require(
        original.keys() == indexed(samples, 'sample_key').keys() and len(samples) == 3427,
        'Incomplete profile mapping',
    )
    boundary, later = vax_visits(samples, table('vax-visits'))
    out = [annotate_one(s, original[s['sample_key']], boundary, later) for s in samples]
    nasal = [r for r in out if r['study'] == 'P0012']
    require(
        len(nasal) == 119
        and sum(r['review_imperial_visit_role'] == 'baseline' for r in nasal) == 17
        and sum(r['review_imperial_gap_verified'] == 'no' for r in nasal) == 95,
        'Nasal reference coverage changed',
    )
    require(
        Counter(r['review_cvia_group_number'] for r in out if r['study'] == 'P0102')
        == {1: 112, 2: 91, 4: 105},
        'Unexpected CVIA regimen coverage',
    )
    require(
        Counter(r['review_cvia_planned_baseline_visit'] for r in out if r['study'] == 'P0102')
        == {'Visit 02': 203, 'Visit 03': 105},
        'CVIA planned baseline distribution changed',
    )
    require(
        Counter(r['review_day21_pair_available'] for r in out if r['review_day21_pair_available'])
        == {'yes': 126, 'no': 3},
        'VAX later coverage changed',
    )
    return out


def check_index_links(capture):
    items = {}
    for src in watch.sources():
        if src.kind == 'literature':
            items.update(watch.papers(src, (capture / src.key).read_bytes()))

    def related(key, kind):
        links = items[key].get('commentCorrectionList', {}).get('commentCorrection', [])
        return {watch.paper_key(link) for link in links if link['type'].lower() == kind}

    for row in table('screen'):
        target = row['version_of']
        if not target:
            continue
        key = row['record']
        if key == 'PPR:PPR610771':
            require(
                items[key]['doi'] == items['MED:36778336']['doi']
                and target in related('MED:36778336', 'update in'),
                'Missing DOI bridge',
            )
        else:
            require(
                target in related(key, 'preprint of') and key in related(target, 'preprint in'),
                'Missing reciprocal preprint link',
            )
    for row in table('index-links'):
        if row['kind'] != 'Version bridge':
            require(row['related'] in related(row['record'], 'erratum for'), 'Incorrect notice link')


def products(bundle, capture, library):
    lock = verify_review()
    require(
        watch.for_capture(capture) == watch.reviewed(), 'A new review needs the full adjudicated source set'
    )
    # Rebuild the parent join against the new capture and verify both old tables before adding fields.
    prior = parent.products(bundle, capture)
    require(
        watch.fingerprint(prior['review.csv']) == lock['parent_annotations']
        and watch.fingerprint(prior['technical-keys.csv']) == lock['technical_links'],
        'Parent records changed',
    )
    check_index_links(capture)
    proof = evidence.verify(
        capture, library, table('screen'), table('evidence'), table('vax-visits'), table('denominators')
    )
    prior_rows = table_from_bytes(prior['review.csv'])
    rows = annotate(read(bundle / 'samples.csv'), prior_rows)
    out = {name: (BASE / name).read_bytes() for name in ('review.json', *lock['tables'])}
    out.update(
        {
            'coverage.csv': prior['coverage.csv'],
            'technical-keys.csv': prior['technical-keys.csv'],
            'review.csv': parent.table(rows),
        }
    )
    out['review.py'] = (
        prior['review.py']
        .replace(lock['parent_annotations'].encode(), watch.fingerprint(out['review.csv']).encode())
        .replace(watch.EDITION.encode(), watch.CURRENT.encode())
    )
    require(
        watch.fingerprint(out['review.csv']).encode() in out['review.py']
        and watch.CURRENT.encode() in out['review.py'],
        'Reader not bound to this release',
    )
    prefix = ('../data/review/history/' + watch.CURRENT + '/rna-adjudication/').encode()
    out['README.md'] = (ROOT / 'docs/rna-adjudication.md').read_bytes().replace(prefix, b'')
    record = json.loads(prior['receipt.json'])
    out['receipt.json'] = watch.human(
        dict(
            edition=watch.CURRENT,
            review=REVIEW_SHA,
            parent=watch.EDITION,
            analysis=lock['analysis_manifest'],
            implementation={k: digest(ROOT / k) for k in IMPLEMENTATION},
            reader=watch.fingerprint(out['review.py']),
            as_of=record['checked'],
            capture=record['source_capture'],
            comparison=record['comparison'],
            monitored=record['sources'],
            reviewed=proof,
            observations=len(rows),
            selected=sum(r['selected'] == 'True' for r in rows),
            pairs=sum(int(r['paired_changes']) for r in table_from_bytes(prior['coverage.csv'])),
            modified_expression_values=0,
            individual_assignments_added=0,
            human_signoff=False,
        )
    )
    return out


def table_from_bytes(raw):
    return list(csv.DictReader(io.StringIO(raw.decode('utf-8'))))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument(
        '--check', action='store_true', help='Verify aggregate records, decisions and audit offline'
    )
    action.add_argument('--out', type=Path, help='Create a new owner-only review directory')
    action.add_argument('--verify', type=Path, help='Replay the source checks and compare the entire release')
    parser.add_argument('--bundle', type=Path, help='Original RNA analysis directory')
    parser.add_argument('--capture', type=Path, help='Complete rna_watch capture for this release')
    parser.add_argument('--evidence', type=Path, help='Owner-only evidence library, named by SHA-256')
    args = parser.parse_args()
    paths = [args.bundle, args.capture, args.evidence]
    if args.check:
        if any(paths):
            parser.error('Use --check alone for offline public verification')
        verify_review()
        print(
            'Verified 11 claims, 94 screened records, 39 decisions, 59 populations and 68 monitored sources.'
        )
        return
    if not all(paths):
        parser.error('Provide --bundle, --capture and --evidence for a private review')
    paths.append(args.out or args.verify)
    require(not any(p.is_symlink() for p in paths), 'No linked input folders')
    bundle, capture, library, target = map(private, paths)
    require(
        not any(target.is_relative_to(p) or p.is_relative_to(target) for p in [bundle, capture, library]),
        'Keep output separate from inputs',
    )
    out = products(bundle, capture, library)
    if args.out:
        parent.save(target, out, expected=tuple(out))
    verify_folder(target, tuple(out))
    for path, expected in out.items():
        require((target / path).read_bytes() == expected, 'Review differs on ' + path)
    print(
        f'Verified {json.loads(out["receipt.json"])["reviewed"]["objects"]} evidence objects, 3,427 annotations and 2,768 original pairs. No individual assignments added.'
    )


if __name__ == '__main__':
    mask = os.umask(0o077)
    try:
        main()
    finally:
        os.umask(mask)
