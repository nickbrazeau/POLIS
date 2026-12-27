#!/usr/bin/env python3
"""Reconcile the evidence and the initial and follow-up readings of the 107 historical population claims."""

from collections import defaultdict, Counter
from datetime import date
from hashlib import sha256
import json
import re

from catalog import DATA, archive_cutoff, indexed, public_url, require
from review_results import read, split
from screening import as_csv
from publication_status import CLAIM

BASE = DATA / 'review/history/2026-12-26.4/populations'
CHECKED = ('claim_id', 'sha256')
PRIOR = ('claim_id', 'study_ids', 'population', 'people', 'basis', 'locator_source', 'locator')
EVIDENCE = ('claim_id', 'round', 'question', 'source_url', 'passages', 'sha256', 'prepared_on')
VOTES = (
    'claim_id',
    'reviewer',
    'round',
    'role',
    'finding',
    'value',
    'basis',
    'method',
    'lines',
    'note_code',
    'assessed_on',
)
OUTPUT = (
    'claim_id',
    'study_ids',
    'original_population',
    'original_people',
    'initial_1',
    'initial_2',
    'initial_judge',
    'first_result',
    'follow_up_1',
    'follow_up_2',
    'population',
    'people',
    'basis',
    'finding',
    'method',
    'source_url',
    'locator',
    'interpretation',
)
NOTES = {
    'direct',
    'disjoint',
    'subset',
    'flow',
    'planned',
    'ambiguous',
    'missing_context',
    'unavailable',
    'wrong_unit',
    'conflicting',
}
ROLES = {
    'initial': {'AI-C1': 'reader 1', 'AI-C2': 'reader 2', 'AI-C3': 'adjudicator'},
    'follow-up': {'AI-C1': 'recheck 1', 'AI-C2': 'recheck 2'},
}
CHANGES = {
    'C019': ('Analyzed', 'Study cohort', 'The H3N2 cohort precedes the two specimen subsets.'),
    'C032': (
        'Analyzed',
        'Study cohort',
        'The symptomatic analysis excludes four people. See C083 for its denominator.',
    ),
    'C053': ('Challenged', 'Analyzed', 'The reported number belongs to the pharmacokinetic analysis.'),
}
EXPLANATIONS = {
    'C041': 'The abstract gives 33 and the methods give 30. Do not count the retained abstract value as resolved.',
    'C080': 'The second check explicitly requested the influenza group alone.',
    'C083': 'This is the symptomatic diary analysis subset of C032.',
}


def outcome(v):
    return tuple(v[k] for k in ('finding', 'value', 'basis', 'method'))


def answer(v):
    if v is None:
        return ''
    return v['value'] or v['finding']


def check_vote(v, file, as_of):
    key = v['claim_id']
    require(ROLES[file['round']].get(v['reviewer']) == v['role'], f'{key} wrong reviewer role')
    require(
        date.fromisoformat(file['prepared_on']) <= date.fromisoformat(v['assessed_on']) <= as_of,
        f'{key} invalid field check date',
    )
    require(
        v['finding'] in ('reported', 'unclear', 'unavailable', 'inapplicable') and v['note_code'] in NOTES,
        f'{key} incorrect finding',
    )
    if v['finding'] == 'reported':
        require(
            re.fullmatch('[1-9][0-9]*', v['value'])
            and v['basis'] in ('Observed', 'Planned')
            and v['method'] in ('direct', 'sum'),
            f'{key} invalid population value',
        )
    else:
        require(not any(v[k] for k in ('value', 'basis', 'method')), f'{key} unresolved claim with a count')
    locations = split(v['lines'])
    require(
        (0 if v['finding'] == 'unavailable' else 1) <= len(locations) <= 5
        and len(locations) == len(set(locations))
        and all(re.fullmatch('L[1-9][0-9]*', x) and int(x[1:]) <= int(file['passages']) for x in locations),
        f'{key} invalid source lines',
    )


def agree(answers, key):
    require({'AI-C1', 'AI-C2'} <= answers.keys(), f'{key} missing reader')
    first, second = answers['AI-C1'], answers['AI-C2']
    different = outcome(first) != outcome(second)
    third = answers.get('AI-C3')
    require(different == bool(third), f'{key} adjudicator required for disagreements only')
    if third:
        require(
            third['assessed_on'] >= max(first['assessed_on'], second['assessed_on']),
            f'{key} premature adjudication',
        )
    return third or first


def fingerprint(claim):
    """Bind a reading to the group definition, sources, relationship and locator it actually checked."""
    content = {k: v for k, v in claim.items() if k != 'checked_on'}
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
    return sha256(canonical.encode('utf-8')).hexdigest()


def reconcile(d, base=BASE):
    initial = indexed(read(base / 'starting.csv', PRIOR), 'claim_id')
    checked = indexed(read(base / 'checked.csv', CHECKED), 'claim_id')
    require(checked.keys() == initial.keys(), 'Historical claim sets differ')
    claims = indexed(d['counts'], 'claim_id')
    require(set(initial) <= set(claims), 'Preserve all historical population checks')
    as_of = archive_cutoff(d['snapshot'], BASE)
    packets = {}
    for f in read(base / 'evidence.csv', EVIDENCE):
        key = (f['claim_id'], f['round'])
        require(
            f['claim_id'] in initial
            and f['round'] in ROLES
            and key not in packets
            and public_url(f['source_url'])
            and f['question']
            and re.fullmatch('[0-9a-f]{64}', f['sha256'])
            and re.fullmatch('[1-9][0-9]*', f['passages'])
            and date.fromisoformat(f['prepared_on']) <= as_of,
            f'{key} invalid source packet',
        )
        packets[key] = f
    rows = defaultdict(dict)
    for v in read(base / 'votes.csv', VOTES):
        key = v['claim_id'], v['round']
        require(key in packets and v['reviewer'] not in rows[key], f'{key} unassigned or duplicate response')
        check_vote(v, packets[key], as_of)
        rows[key][v['reviewer']] = v
    require(packets.keys() == rows.keys(), 'Population checks missing or extra')
    results = []
    for name, prior in initial.items():
        current = claims[name]
        require(
            prior['study_ids'] == '|'.join(current['study_ids'])
            and prior['locator_source'] == current['locator_source'],
            f'{name} changed study or source',
        )
        first = rows[name, 'initial']
        original = agree(first, name)
        first_result = (
            'unresolved'
            if original['finding'] != 'reported'
            else 'matched'
            if (original['value'], original['basis']) == (prior['people'], prior['basis'])
            else 'different'
        )
        follow = rows.get((name, 'follow-up'), {})
        require(bool(follow) == (first_result != 'matched'), f'{name} incorrect follow-up group')
        final = agree(follow, name) if follow else original
        file = packets[(name, final['round'])]
        if follow:
            require(
                date.fromisoformat(file['prepared_on']) >= date.fromisoformat(original['assessed_on']),
                f'{name} follow-up predates initial review',
            )
        old_label, label, why = CHANGES.get(
            name, (prior['population'], prior['population'], EXPLANATIONS.get(name, ''))
        )
        require(
            (prior['population'], current['population']) == (old_label, label), f'{name} changed population'
        )
        require(
            prior['people'] == str(current['people']) and prior['basis'] == current['basis'],
            f'{name} changed denominator needs a new source check',
        )
        if final['finding'] == 'reported':
            require(
                final['value'] == str(current['people']) and final['basis'] == current['basis'],
                f'{name} source discrepancy requires explicit resolution',
            )
            finding = (
                'reclassified'
                if name in CHANGES
                else 'supported on follow-up'
                if follow
                else 'supported initially'
            )
        else:
            finding = 'unresolved'
            require(why and 'Disputed' in current['definition'], f'{name} display the unresolved population')
        require(
            fingerprint(current) == checked[name]['sha256'],
            f'{name} amended group, source or locator requires a new check',
        )
        results.append(
            dict(
                zip(
                    OUTPUT,
                    (
                        name,
                        prior['study_ids'],
                        old_label,
                        prior['people'],
                        answer(first['AI-C1']),
                        answer(first['AI-C2']),
                        answer(first.get('AI-C3')),
                        first_result,
                        answer(follow.get('AI-C1')),
                        answer(follow.get('AI-C2')),
                        label,
                        str(current['people']),
                        current['basis'],
                        finding,
                        final['method'],
                        file['source_url'],
                        current['locator'],
                        why,
                    ),
                )
            )
        )
    return results


def page(rows):
    first = Counter(r['first_result'] for r in rows)
    last = Counter(r['finding'] for r in rows)
    follow = sum(bool(r['follow_up_1']) for r in rows)
    judges = sum(bool(r['initial_judge']) for r in rows)
    return f"""# Which population counts held up?

[Every count and decision](population-checks.csv) · [Definitions](populations.md) · [Audit instructions](../docs/source-check-instructions.md)

Two AI agents read {len(rows)} population questions with the catalog numbers withheld. No person checked their work. They compared the number of people, observation basis and whether the value was stated or added across disjoint groups. A third AI agent settled {judges} disagreements. The coordinator knew the catalog when choosing the public source passages. Agreement is not a measure of accuracy.

| Check | Result |
| --- | ---: |
| Matched the catalog on the first reading | {first['matched']} |
| Different number or basis on the first reading | {first['different']} |
| Unresolved after the first reading and any adjudication | {first['unresolved']} |
| Additional, unblinded questions given to both readers | {follow} |
| Supported after follow-up, same population label | {last['supported on follow-up']} |
| Supported for a corrected population label | {last['reclassified']} |
| Still unresolved | {last['unresolved']} |

The second pass followed the first comparison. The same two reviewers received narrower questions, additional passages or abbreviated source notes. It is a post hoc clarification. Some of the supporting material was selected with the original count in view. Keep these findings separate from the {first['matched']} initial matches.

## Which values need special treatment?

- **C019** describes the [H3N2 cohort](https://pmc.ncbi.nlm.nih.gov/articles/PMC11608262/) of 20. Its blood and nasal subsets have 19 and 17 people respectively. Their overlap is unresolved.
- **C032 and C083** separate the [65 diary participants from the 61 included in the symptomatic analysis](https://pmc.ncbi.nlm.nih.gov/articles/PMC6064178/). The 65 in the main analysis of a different report, C033, is a separate source claim.
- **C041 remains unresolved.** The [Muller abstract and methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC5465537/) give 33 and 30 for the second validation dataset. The original 33 remains visible for traceability. Exclude it from any confirmed denominator.
- **C053** covers [100 people in a pharmacokinetic analysis](https://pubmed.ncbi.nlm.nih.gov/28639229/). The full exposure count cannot be inferred from that value.
- **C068 and C069** use the [indexed article copy](https://www.academia.edu/93678956/Psychological_Stress_Cytokine_Production_and_Severity_of_Upper_Respiratory_Illness) for the enrollment and complete-data populations. The [publisher link](https://doi.org/10.1097/00006842-199903000-00009) did not supply accessible text during the check.
- **C080** refers to recruitment in the influenza cohort alone. A separate cohort in the [same report](https://pmc.ncbi.nlm.nih.gov/articles/PMC8482058/) concerns another exposure.

Read the [original population labels and locations](../data/review/history/2026-12-26.4/populations/starting.csv), [five earlier definitions](../data/review/history/2026-12-26.4/populations/before.csv), [evidence file descriptions](../data/review/history/2026-12-26.4/populations/evidence.csv) and [individual readings](../data/review/history/2026-12-26.4/populations/votes.csv) together. Source line numbers identify private packets. The [reviewed claim digests](../data/review/history/2026-12-26.4/populations/checked.csv) bind the results to these definitions and source locations. Use the public locators for the article or repository. Identical numbers across reports do not establish identical participants. Never sum the claims to obtain a population total.
"""


def products(d):
    rows = d.get('population_checks')
    if rows is None:
        rows = reconcile(d)
    return {'catalog/population-checks.csv': as_csv((*OUTPUT, *CLAIM), rows), 'catalog/population-checks.md': page(rows)}
