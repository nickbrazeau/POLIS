#!/usr/bin/env python3
"""Recheck two saved AI readings locally. Output aggregate counts and digests only."""

import argparse
from collections import Counter
from datetime import date, datetime
from pathlib import Path
import re

import ai_screen as first
from catalog import DATA, ROOT, require
from materials import private, read_cache
from screening import candidates, record_key

INSTRUCTIONS = ROOT / 'docs/ai-focus-instructions.md'
SEED = 'POLIS-ai-second-reading-v1'
SIZE = 25
READERS = {
    'c': 'Apply the instructions as written.',
    'd': 'After you finish a record, go back to its text and check that every value is supported there. '
    'Change each value that is not.',
}
INFECTION = {'infection', 'vaccine_then_infection'}
PATHWAYS = INFECTION | {'vaccine', 'none', 'unclear'}
VIRUSES = {'H1N1', 'H3N2', 'H1N1_and_H3N2', 'other_A', 'A_unknown', 'B', 'A_and_B', 'unclear'}
ANSWER_FIELDS = {
    'key',
    'pathway',
    'virus',
    'record',
    'measures',
    'repeated',
    'profile_repeated',
    'participants',
    'visits',
    'randomized',
    'note',
}
SUMMARY_FIELDS = {
    'search_version',
    'read_on',
    'purpose',
    'instructions',
    'seed',
    'batch_size',
    'stances',
    'models',
    'settings',
    'started_utc',
    'finished_utc',
    'counts',
}
COUNT_FIELDS = {
    'first_ledger_sha256',
    'frame_sha256',
    'text_sha256',
    'instructions_sha256',
    'stances_sha256',
    'answers_sha256',
    'records',
    'batches',
    'groups',
    'catalog_links',
    'empty_fields',
    'agreements',
}
KINDS = {'report', 'dataset', 'registration', 'reanalysis', 'review', 'other'}
PROFILES = {
    'transcriptome',
    'single_cell',
    'repertoire',
    'epigenome',
    'proteome',
    'metabolome',
    'cytometry',
    'antibody_array',
}
MEASURES = PROFILES | {'antibody', 'cytokines', 'cells', 'clinical', 'other_host'}
REPEATED = {'yes', 'single', 'not_stated'}
GROUPS = {
    'challenge_profile': 'Controlled infection, possible host profile',
    'challenge_other': 'Controlled infection, no profile identified',
    'vaccine_profile': 'Assigned vaccine, potentially repeated profile',
    'unsettled': 'Uncertain exposure or disagreement requiring clarification',
    'later': 'Other records in the second reading',
}
FIELDS = ('pathway', 'profile_repeated', 'participants')


def answer(row):
    """Empty profile repetition is unknown. The absence of a profile is a separate case."""
    require(
        set(row) == ANSWER_FIELDS and isinstance(row['note'], str) and row['note'].strip(),
        'Invalid answer fields',
    )
    require(
        row['virus'] == '' or (row['pathway'] in INFECTION and row['virus'] in VIRUSES),
        'Invalid exposure annotation',
    )
    require(row['pathway'] in PATHWAYS and row['record'] in KINDS, 'Invalid exposure or record type')
    require(
        isinstance(row['measures'], list)
        and set(row['measures']) <= MEASURES
        and len(set(row['measures'])) == len(row['measures']),
        'Invalid measures',
    )
    require(row['repeated'] in REPEATED and type(row['randomized']) is bool, 'Invalid study fields')
    require(all(type(row[k]) is int and row[k] >= 0 for k in ('participants', 'visits')), 'Invalid count')
    repeated = 'not_stated' if row['profile_repeated'] == '' else row['profile_repeated']
    require(repeated in REPEATED, 'Invalid profile repetition')
    return {**row, 'profile_repeated': repeated if PROFILES.intersection(row['measures']) else ''}


def group(database, pair):
    """Prioritize possible host data. No group confers eligibility or an exclusion."""
    paths = {row['pathway'] for row in pair}
    if paths == {'none'} or all(row['record'] == 'review' for row in pair):
        return 'later'
    profile = any(
        PROFILES.intersection(row['measures'])
        or (
            database in ('GEO DataSets', 'ArrayExpress')
            and row['record'] == 'dataset'
            and row['pathway'] != 'none'
        )
        for row in pair
    )
    if paths <= INFECTION:
        return 'challenge_profile' if profile else 'challenge_other'
    if paths == {'vaccine'}:
        single = any(row['profile_repeated'] == 'single' for row in pair)
        return 'vaccine_profile' if profile and not single else 'later'
    return 'unsettled' if profile or paths & INFECTION else 'later'


def plan(cache, frame):
    """Derive batch membership from the original record keys, independently of saved answers."""
    batches, labels = {}, {}
    for code in READERS:
        ordered = sorted(frame, key=lambda k: first.digest([SEED, code, *k]))
        sizes = []
        for index, start in enumerate(range(0, len(ordered), SIZE), 1):
            members = ordered[start : start + SIZE]
            sizes.append(len(members))
            for pos, key in enumerate(members, 1):
                labels[f'{code}{index:03d}-{pos:02d}'] = list(key)
        batches[code] = sizes
    return dict(
        seed=SEED,
        batch_size=SIZE,
        records=len(frame),
        batches=batches,
        instructions_sha256=first.file_digest(INSTRUCTIONS),
        stances_sha256=first.digest(READERS),
        frame_sha256=first.digest(sorted(frame)),
        text_sha256=first.text_digest(cache, sorted(frame)),
    ), labels


def recount(d, cache, ledger, folder, previous):
    first.check_frame(d, ledger)
    first.check_flags(d, ledger, cache)
    require(
        first.ledger_digest(ledger) == previous['ledger_sha256'],
        'First reading differs from the frozen ledger',
    )
    frame = [record_key(r) for r in ledger if r['route'] != 'exclude' and r['text'] != 'none']
    expected, labels = plan(cache, frame)
    require(
        first.load(folder / 'plan.json') == expected
        and first.load(folder / 'keys.json') == labels
        and first.file_digest(folder / 'instructions.md') == expected['instructions_sha256'],
        'Second reading differs from its inputs',
    )
    answers, empty = {}, Counter()
    for code, sizes in expected['batches'].items():
        for number, size in enumerate(sizes, 1):
            name = f'{number:03d}'
            source = folder / f'reader-{code}'
            batch = [f'{code}{name}-{pos:02d}' for pos in range(1, size + 1)]
            sent = []
            for label in batch:
                key = tuple(labels[label])
                material = cache[key]
                sent.append(
                    dict(
                        key=label,
                        database=key[0],
                        text=first.text_basis(material),
                        title=material['title'],
                        summary=material['summary'],
                    )
                )
            require(first.load(source / f'batch-{name}.json') == dict(records=sent), 'Changed batch material')
            rows = first.load(source / f'answer-{name}.json')['records']
            require(sorted(r['key'] for r in rows) == batch, 'Incomplete, duplicate or unexpected answer')
            for row in rows:
                if PROFILES.intersection(row['measures']) and not row['profile_repeated']:
                    empty['profile_repeated'] += 1
                if row['pathway'] in INFECTION and not row['virus']:
                    empty['virus'] += 1
                answers.setdefault(tuple(labels[row['key']]), {})[code] = answer(row)
    require(
        set(answers) == set(frame) and all(set(a) == READERS.keys() for a in answers.values()),
        'The second reading lacks a complete pair',
    )
    linked = first.known_records(d)
    from shortlist import ACTIVE

    counts, known, groups = Counter(), Counter(), {}
    for key, pair in answers.items():
        g = group(key[0], list(pair.values()))
        groups[key] = g
        counts[g] += 1
        if key in linked:
            known[g] += 1
    missing = {key for key, g in groups.items() if g == 'challenge_profile' and key not in linked}
    require(
        missing == {record_key(row) for row in d['challenge_leads']},
        'Check each unlinked challenge lead against the second reading',
    )
    routes = {record_key(r): r['route'] for r in ledger}
    for row in d['shortlist']:
        if row['track'] in ACTIVE:
            key = ('PubMed', row['pmid'])
            expected_group = 'challenge_profile' if row['exposure'] == 'Challenge' else 'vaccine_profile'
            require(groups.get(key) == expected_group, 'Check the active report against its group')
            require(routes[key] == 'advance', 'Both first readers must advance a report that skips a human screen')
    return dict(
        first_ledger_sha256=first.ledger_digest(ledger),
        frame_sha256=expected['frame_sha256'],
        text_sha256=expected['text_sha256'],
        instructions_sha256=expected['instructions_sha256'],
        stances_sha256=expected['stances_sha256'],
        answers_sha256=first.digest([[*k, answers[k]] for k in sorted(frame)]),
        records=len(frame),
        batches={k: len(v) for k, v in expected['batches'].items()},
        groups=dict(counts),
        catalog_links=dict(known),
        empty_fields=dict(empty),
        agreements={f: sum(p['c'][f] == p['d'][f] for p in answers.values()) for f in FIELDS},
    )


def validate(d, previous):
    """Verify the public summary without requiring the private bibliographic cache."""
    summary = d['focus_reading']
    require(previous and summary and isinstance(summary, dict), 'Missing AI reading record')
    require(
        set(summary) == SUMMARY_FIELDS and set(summary['counts']) == COUNT_FIELDS,
        'Unexpected or incomplete public AI reading fields',
    )
    version = d['snapshot']['search_version']
    first.validate_run(
        dict(d, snapshot=dict(d['snapshot'], version=version, reviewed_utc=version[:10])), previous
    )
    start, end = (
        datetime.fromisoformat(summary[k].replace('Z', '+00:00')) for k in ('started_utc', 'finished_utc')
    )
    require(
        all(summary[k].endswith('Z') for k in ('started_utc', 'finished_utc'))
        and datetime.fromisoformat(previous['combined_utc'].replace('Z', '+00:00')) <= start <= end
        and end.date()
        == date.fromisoformat(summary['read_on'])
        <= date.fromisoformat(d['snapshot']['focus_version'][:10])
        and summary['instructions'] == INSTRUCTIONS.relative_to(ROOT).as_posix(),
        'Invalid second reading date or instructions',
    )
    results, source = previous['results'], previous['inputs']
    require(
        previous['edition'] == summary['search_version'] == d['snapshot']['search_version']
        and source['frame_sha256'] == first.digest(sorted(candidates(d)))
        and source['instructions_sha256'] == first.file_digest(first.INSTRUCTIONS)
        and previous['audit'] is None
        and not previous['audit_plan']['worksheets'],
        'Review the source or queue before carrying the focused list forward',
    )
    counts = summary['counts']
    require(
        counts['first_ledger_sha256'] == previous['ledger_sha256']
        and counts['instructions_sha256'] == first.file_digest(INSTRUCTIONS)
        and counts['stances_sha256'] == first.digest(READERS)
        and summary['stances'] == READERS
        and summary['seed'] == SEED
        and summary['batch_size'] == SIZE
        and set(summary['models']) == set(READERS)
        and all(summary['models'].values())
        and summary['settings']
        and summary['purpose'],
        'Focused AI reading differs from its run record',
    )
    require(
        all(
            re.fullmatch('[0-9a-f]{64}', counts[k]) for k in ('frame_sha256', 'answers_sha256', 'text_sha256')
        ),
        'Invalid second reading digest',
    )
    n = counts['records']
    require(
        type(n) is int
        and n > 0
        and set(counts['empty_fields']) == {'profile_repeated', 'virus'}
        and all(type(v) is int and 0 <= v <= n * len(READERS) for v in counts['empty_fields'].values()),
        'Invalid second reading missing fields',
    )
    groups, known, agreements = counts['groups'], counts['catalog_links'], counts['agreements']
    require(
        n == results['read_by_both'] - results['by_route']['exclude']
        and results['records'] == results['read_by_both'] + results['not_sent'] == len(candidates(d))
        and counts['batches'] == {r: (n + SIZE - 1) // SIZE for r in READERS}
        and set(groups) == set(known) == set(GROUPS)
        and sum(groups.values()) == n
        and set(agreements) == set(FIELDS)
        and all(
            type(v) is int and 0 <= v <= n for v in [*groups.values(), *known.values(), *agreements.values()]
        )
        and all(known[g] <= groups[g] for g in groups),
        'Focused reading counts do not reconcile',
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('material', type=Path)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    from catalog import catalog

    try:
        d = catalog()
        version = d['snapshot']['search_version']
        previous = first.load(DATA / 'review/history' / version / 'ai-screening/run.json')
        old = dict(d, snapshot=dict(d['snapshot'], version=version))
        counts = recount(
            d,
            read_cache(args.material, old),
            first.read_ledger(private(args.ledger)),
            private(args.folder),
            previous,
        )
        require(counts == d['focus_reading']['counts'], 'The private counts differ from the public record')
        print(f'Both readings match. Verified {counts["records"]:,} pairs of second answers.')
    except (OSError, ValueError, KeyError, TypeError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
