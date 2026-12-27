"""Replay the two bounded source checks of the initial record, group and release inventory."""

from collections import Counter, defaultdict
from datetime import date
import re

from assessment import DOMAINS, prompts
from catalog import DATA, archive_cutoff, indexed, public_url, require
from review_results import read, split
from screening import as_csv

BASE = DATA / 'review/history/2026-12-26.5/appraisals'
PACKETS = ('polis_id', 'sha256', 'lines', 'characters', 'sources')
POINTERS = ('polis_id', 'line', 'source_key', 'url', 'section')
KEY = ('polis_id', 'kind', 'entity', 'field')
VOTES = (*KEY, 'reviewer', 'code', 'lines', 'assessed_on')
REVIEWERS = ('code', 'provider', 'model', 'role', 'stage', 'instructions', 'first_used')
FIELDS_OUT = (*KEY, 'first', 'second', 'adjudicator', 'conclusion', 'lines', 'sources', 'source_urls')
PAIR_OUT = ('polis_id', 'accession', 'role', 'access', *DOMAINS, 'disagreements', 'url')
ARM = {
    'I': 'controlled infection',
    'V': 'assigned vaccine',
    'B': 'vaccine then infection',
    'M': 'mixed groups or studies',
    'O': 'other exposure',
}
REPEATS = {'Y': 'observed repeats', 'P': 'planned only', 'N': 'single visit or no host measurements'}
SUPPORT = {'S': 'supported', 'U': 'uncertain', 'C': 'conflicting', 'X': 'unavailable'}
CODES = {
    'report_identity': {
        'D': 'direct identification',
        'R': 'registration only',
        'M': 'ambiguous parent or multiple studies',
        'C': 'conflicting identity',
    },
    'arm_and_scope': ARM,
    'enrolment_and_dates': {
        'A': 'observed count and dates',
        'N': 'observed count only',
        'D': 'study dates only',
        'P': 'planned count',
    },
    'repeated_host_measures': REPEATS,
    'visits_and_missingness': {
        'B': 'visits and quantified losses',
        'V': 'visits without loss account',
        'P': 'planned only',
    },
    'measurement_units': {'B': 'measurement and scale', 'A': 'measurement only'},
    'available_data_and_terms': {
        'T': 'open with stated terms',
        'O': 'open listing, terms incomplete',
        'C': 'controlled',
        'R': 'on request',
        'M': 'mixed routes',
        'N': 'explicitly unavailable',
    },
    'overlap': {'R': 'reported overlap or reuse', 'P': 'possible overlap', 'D': 'explicitly disjoint'},
    'population_and_episode': {
        'D': 'explicit population or subset',
        'P': 'planned group',
        'M': 'combined or inseparable',
    },
    'longitudinal_host_evidence': REPEATS,
}
CODES = {k: {**v, 'U': 'unclear', 'X': 'unavailable'} for k, v in CODES.items()} | {
    k: SUPPORT for k in DOMAINS
}
LABELS = {
    'report_identity': 'Report identity',
    'arm_and_scope': 'Exposure',
    'enrolment_and_dates': 'Enrollment and dates',
    'repeated_host_measures': 'Repeated host measurements',
    'visits_and_missingness': 'Visit accounting',
    'measurement_units': 'Measurement scale',
    'available_data_and_terms': 'Data access',
    'overlap': 'Participant overlap',
    'population_and_episode': 'Group definition',
    'longitudinal_host_evidence': 'Repeat evidence',
    'identity': 'Identity',
    'longitudinal_coverage': 'Longitudinal coverage',
    'selection_missingness': 'Selection and missingness',
    'assay_provenance': 'Assay provenance',
    'reporting_consistency': 'Reporting consistency',
    'access_provenance': 'Access provenance',
}


def reviewer_list(folder, as_of):
    profiles = indexed(read(folder / 'reviewers.csv', REVIEWERS), 'code')
    for letter, stage in [('C', 'population'), ('A', 'appraisal')]:
        for n, role in [(1, 'reader'), (2, 'reader'), (3, 'adjudicator')]:
            code = f'AI-{letter}{n}'
            item = profiles.get(code)
            require(
                item
                and item['role'] == role
                and item['stage'] == stage
                and item['provider']
                and item['model']
                and item['instructions'] == 'docs/source-check-instructions.md'
                and date.fromisoformat(item['first_used']) <= as_of,
                f'Unknown field reviewer {code}',
            )
    require(len(profiles) == 6, 'Unexpected field reviewer')
    return profiles


def locations(d, folder):
    """Require each packet to account for every public locator in order."""
    packets = indexed(read(folder / 'packets.csv', PACKETS), 'polis_id')
    require(set(packets) == {f'P{n:04d}' for n in range(1, 101) if n != 9}, 'Missing initial catalog packet')
    source_keys = (
        {x['source_id'] for x in d['sources']}
        | {x['accession'] for x in d['releases']}
        | {x['trial_id'] for x in d['trials']}
    )
    points = defaultdict(dict)
    for r in read(folder / 'pointers.csv', POINTERS):
        pid = r['polis_id']
        require(
            pid in packets
            and r['source_key'] in source_keys
            and public_url(r['url'])
            and r['section']
            and r['line'] == f'L{len(points[pid]) + 1}',
            f'{pid} missing or invalid appraisal pointer',
        )
        points[pid][r['line']] = r
    require(packets.keys() == points.keys(), 'Missing record packet')
    for pid, p in packets.items():
        require(
            re.fullmatch('[0-9a-f]{64}', p['sha256'])
            and p['lines'] == str(len(points[pid]))
            and re.fullmatch('[1-9][0-9]*', p['characters'])
            and int(p['characters']) > len(points[pid])
            and list(dict.fromkeys(x['source_key'] for x in points[pid].values())) == split(p['sources']),
            f'{pid} inconsistent packet digest or source index',
        )
    return points


def validate(v, profiles, points, as_of):
    code, field, pid = v['code'], v['field'], v['polis_id']
    reviewer = profiles.get(v['reviewer'])
    require(
        reviewer
        and reviewer['stage'] == 'appraisal'
        and date.fromisoformat(reviewer['first_used']) <= date.fromisoformat(v['assessed_on']) <= as_of,
        f'{pid} unknown appraisal reader or invalid time',
    )
    require(code in CODES[field], f'{pid} unknown code for {field}')
    lines = split(v['lines'])
    require(
        1 <= len(lines) <= 5 and len(set(lines)) == len(lines) and set(lines) <= points.keys(),
        f'{pid} invalid field source lines',
    )
    if v['kind'] == 'link':
        require(
            any(points[n]['source_key'] == v['entity'] for n in lines),
            f'{pid} link requires release evidence',
        )
    if CODES[field][code].startswith('conflicting'):
        require(len(lines) >= 2, f'{pid} conflict requires both locations')


def adjudicate(key, votes, points, readers=('AI-A1', 'AI-A2', 'AI-A3')):
    """Keep both locators on agreement. A third reading resolves only a differing code."""
    left, right, arbiter = readers
    require({left, right} <= votes.keys() <= set(readers), f'{key} missing or unknown appraisal reader')
    first, second, judge = votes[left], votes[right], votes.get(arbiter)
    different = first['code'] != second['code']
    require(different == bool(judge), f'{key} invalid adjudication group')
    if judge:
        require(
            judge['assessed_on'] >= max(first['assessed_on'], second['assessed_on']),
            f'{key} early adjudication',
        )
    used = [judge] if judge else [first, second]
    lines = sorted({n for r in used for n in split(r['lines'])}, key=lambda n: int(n[1:]))
    sources = list(dict.fromkeys(points[n]['source_key'] for n in lines))
    urls = list(dict.fromkeys(points[n]['url'] for n in lines))
    meaning = CODES[key[-1]]
    return dict(
        zip(
            FIELDS_OUT,
            (
                *key,
                meaning[first['code']],
                meaning[second['code']],
                meaning[judge['code']] if judge else '',
                meaning[used[0]['code']],
                '|'.join(lines),
                '|'.join(sources),
                '|'.join(urls),
            ),
        )
    )


def reconcile(d, folder=BASE):
    """Later additions to the inventory are outside this fixed assessment set."""
    as_of = archive_cutoff(d['snapshot'], BASE)
    profiles = reviewer_list(folder, as_of)
    points = locations(d, folder)
    expected = [
        (r['record_ids'], r['kind'], r['entity'], r['field'])
        for r in prompts(d)
        if r['kind'] != 'count' and r['record_ids'] in points
    ]
    assigned = set(expected)
    require(
        len(assigned) == len(expected) and {k[0] for k in expected} == points.keys(),
        'Inconsistent appraisal inventory',
    )
    answers = defaultdict(dict)
    for vote in read(folder / 'votes.csv', VOTES):
        key = tuple(vote[k] for k in KEY)
        require(
            key in assigned and vote['reviewer'] not in answers[key],
            f'{key} unexpected or duplicate appraisal',
        )
        validate(vote, profiles, points[key[0]], as_of)
        answers[key][vote['reviewer']] = vote
    require(answers.keys() == assigned, 'Missing appraisal questions')
    results = [adjudicate(key, answers[key], points[key[0]]) for key in expected]
    releases = indexed(d['releases'], 'accession')
    pairs = {}
    for r in results:
        if r['kind'] != 'link':
            continue
        pid, acc = r['polis_id'], r['entity']
        source = releases[acc]
        pair = pairs.setdefault(
            (pid, acc),
            dict(
                polis_id=pid,
                accession=acc,
                role=source['role'],
                access=source['access'],
                disagreements=0,
                url=source['url'],
            ),
        )
        pair[r['field']] = r['conclusion']
        pair['disagreements'] += int(bool(r['adjudicator']))
    require(all(set(r) == set(PAIR_OUT) for r in pairs.values()), 'Incomplete release pairing')
    return results, [pairs[k] for k in sorted(pairs)]


def page(rows, pairs):
    from render import GENERATED, table

    kinds = ('record', 'group', 'link')

    def counts(field):
        return Counter(r['conclusion'] for r in rows if r['field'] == field and r['kind'] == 'record')

    compared = {k: [r for r in rows if r['kind'] == k] for k in kinds}
    entities = {k: len({(r['polis_id'], r['entity']) for r in subset}) for k, subset in compared.items()}
    differences = {k: sum(bool(r['adjudicator']) for r in subset) for k, subset in compared.items()}
    matrix = {f: Counter(r[f] for r in pairs) for f in DOMAINS}
    source = '../data/review/history/2026-12-26.5/appraisals/'
    out = [
        GENERATED + '# How well do the public records support the proposed links?',
        '[Study and release pairs](appraisals.csv) · [All field checks](field-checks.csv) · [Reading instructions](../docs/source-check-instructions.md) · [Population checks](population-checks.md)',
        f'**{entities["record"]} existing catalog records, {entities["group"]} named groups and {entities["link"]} proposed pairings.** '
        'Two AI agents independently read the same selected evidence and a third adjudicated differences. '
        'No person checked these judgments. This audit covers the initial catalog, including unresolved leads and mirrors. '
        'It cannot determine eligibility for a paper, grant access or confirm that two rows represent distinct people.',
        '## What can be checked?',
        f'The packets describe actual repeated host observations for **{counts("repeated_host_measures")["observed repeats"]}** records. '
        f'Another {counts("repeated_host_measures")["planned only"]} describe plans alone. '
        'A trial plan or a completion date does not establish observed follow-up. '
        'For a link, coverage may concern the series as a whole. Check identity before attributing those observations to a particular group.',
        table(
            ['Domain', *[v.title() for v in SUPPORT.values()], 'Adjudicated'],
            [
                [
                    LABELS[f],
                    *[matrix[f][v] for v in SUPPORT.values()],
                    sum(r['field'] == f and bool(r['adjudicator']) for r in compared['link']),
                ]
                for f in DOMAINS
            ],
        ),
        f'The sources fully account for selection and losses in **{matrix["selection_missingness"]["supported"]} of {len(pairs)} pairings**. '
        'A high number of paired sample labels alone cannot establish complete follow-up. '
        'A public listing can have a clear access route and still lack permission for the proposed use. '
        'See the [separate rights ledger](../data/review/access.csv).',
        '## Check each proposed pairing',
        'Each row is one question about a catalog record and a resource. A resource can recur. '
        'Use the source link to inspect the release and the POLIS identifier for the catalog entry.',
        table(
            ['Record', 'Resource', *[LABELS[f] for f in DOMAINS]],
            [
                [
                    f'[{r["polis_id"]}](evidence.md#{r["polis_id"]})',
                    f'[{r["accession"]}]({r["url"]})',
                    *[r[f] for f in DOMAINS],
                ]
                for r in pairs
            ],
        ),
        '## Which fields needed a third opinion?',
        table(
            ['Unit', 'Items', 'Fields compared', 'Two matching readings', 'Adjudicated'],
            [
                [k.title(), entities[k], len(compared[k]), len(compared[k]) - differences[k], differences[k]]
                for k in kinds
            ],
        ),
        'The agents compared codes. They sometimes cited different passages for the same judgment. '
        'Matching pairs retain both sets of locators. A disagreement retains the third reading as the conclusion and all originals in the ledger. '
        'Agreement measures consistency within selected passages. The agents use the same model and can make the same mistake.',
        '## Conflicting evidence',
    ]
    conflicts = [r for r in rows if r['conclusion'].startswith('conflicting')]
    if conflicts:
        out.extend(
            [
                '**P0015 and P0016** share a disputed registration citation. The [earlier registry](https://clinicaltrials.gov/study/NCT01971255) starts in 2013. '
                'The [later registry](https://clinicaltrials.gov/study/NCT03845231) starts in 2019 and fits the later protocol. '
                'The [first paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC10865821/) and [second paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/) cite the earlier identifier. '
                'Keep the two records distinct and the assignment of the two linked series provisional.',
                '**P0083 and P0084** refer to a [Dryad collection](https://datadryad.org/dataset/doi%3A10.5061/dryad.77471) whose review description specifies naturally occurring influenza. '
                'The [reanalysis](https://www.frontiersin.org/journals/microbiology/articles/10.3389/fmicb.2021.631211/full) cites trial reports from that archive. '
                'The description of a review can differ in scope from its supporting files. A file-level crosswalk is needed before attributing individual documents to either record. '
                'P0084 is an influenza B lead outside the current infection scope.',
            ]
        )
        out.append(
            table(
                ['Record', 'Entity', 'Question', 'Sources', 'Packet lines'],
                [
                    [
                        f'[{r["polis_id"]}](evidence.md#{r["polis_id"]})',
                        r['entity'],
                        LABELS[r['field']],
                        r['sources'].replace('|', ', '),
                        r['lines'].replace('|', ', '),
                    ]
                    for r in conflicts
                ],
            )
        )
        out.append(
            'Keep each conflict open until comparable populations, versions and primary identifiers can be reconciled. An uncertain pairing is also insufficient to establish identity.'
        )
    else:
        out.append(
            'No explicit contradiction remained after adjudication. Uncertain or missing evidence still prevents confirmation.'
        )
    out.extend(
        [
            '## What the packets contain',
            'The coordinator knew the preliminary catalog and selected bounded passages from reports and registries, citation and release metadata, aggregate sample-sheet counts and public access descriptions. '
            'Some observations came from earlier POLIS curation. The packet can omit a decisive table or paper. '
            'Reviewers saw the record label and proposed pairings, with earlier judgments withheld. '
            'Technical checks establish file and citation consistency only. There is no composite quality score or assessment of treatment effects.',
            f'Inspect the [reviewers]({source}reviewers.csv), [packet digests]({source}packets.csv), [line-to-source index]({source}pointers.csv) and [coded readings]({source}votes.csv). '
            'Join on the POLIS ID and line number. The locator identifies the public source and the section or private passage number, where available. '
            'The private excerpts and participant rows are excluded. The [field guide](../docs/source-check-instructions.md) explains the codes.',
        ]
    )
    return '\n\n'.join(out) + '\n'


def products(d):
    rows, pairs = d['field_checks'], d['appraisals']
    return {
        'catalog/field-checks.csv': as_csv(FIELDS_OUT, rows),
        'catalog/appraisals.csv': as_csv(PAIR_OUT, pairs),
        'catalog/appraisals.md': page(rows, pairs),
    }
