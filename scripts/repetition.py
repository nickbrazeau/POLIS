"""Audit the clarity of participant-level linkage in the frozen study-period evidence."""

from collections import Counter, defaultdict
from hashlib import sha256
import json

from ai_screen import kappa
from benchmark import rows
from catalog import DATA, ROOT, indexed, require
import phases
from reference_review import pointers, read_time
from reference_sources import digest
from render import GENERATED, table
from screening import as_csv, record_key

BASE = DATA / 'review/history/2026-12-26.25/repetition'
PLAN = ROOT / 'docs/repeat-evidence.md'
PLAN_COMMIT = '6f324161de0950cca667f747a1b9fb704bb79468'
SEATS = ('Z1', 'Z2', 'Z3')
VOTES = ('case_id', 'reviewer', 'position', 'sha256', 'submitted_utc', 'code', 'lines')
LABELS = {
    'D': 'Individual follow-up',
    'P': 'Paired comparison',
    'G': 'Serial group observations',
    'M': 'Different measures or periods',
    'T': 'Schedule only',
    'U': 'Insufficient evidence',
    'X': 'Different design',
}
CLEAR = frozenset(('D', 'P'))
COLUMNS = (
    'case_id',
    'database',
    'identifier',
    'url',
    'study_ids',
    'study_link',
    'level',
    'main_status',
    'same_text_as',
    'conservative',
    'exclude_multi_registration',
    'repeat_count_available',
    'infection_support',
    'design',
    'first',
    'first_lines',
    'second',
    'second_lines',
    'adjudication',
    'adjudication_lines',
    'result',
    'evidence_basis',
    'both_readers_explicit',
    'explicit_repeat',
    'conservative_and_explicit',
)


def order(seat, cases):
    return sorted(cases, key=lambda k: digest(['POLIS-repeat-1', seat, k]))


def order_hash(seat, cases):
    return sha256(''.join(k + '.txt\n' for k in order(seat, cases)).encode()).hexdigest()


def instructions():
    return (
        PLAN.read_text(encoding='utf-8')
        .split('## Reading instructions\n')[1]
        .split('## Planned reporting')[0]
        .strip()
        + '\n'
    )


def validate(vote, file, locations, earliest, latest):
    require(
        vote['reviewer'] in {'AI-' + s for s in SEATS} and vote['code'] in LABELS,
        'Invalid repeat evidence code or reader',
    )
    require(
        vote['sha256'] == file['sha256'] and vote['case_id'] == file['case_id'],
        'Repeat assignment differs from the earlier file',
    )
    require(earliest <= read_time(vote['submitted_utc']) <= latest, 'Unexpected repeat reading time')
    pointers(vote['lines'], int(file['lines']))
    if vote['code'] in CLEAR:
        require(
            any(
                i in locations
                and locations[i][0] == 'item'
                and isinstance(locations[i][1], str)
                and locations[i][1].strip()
                and locations[i][1] not in ('Title', 'Publication type', 'Availability')
                for i in vote['lines'].split('|')
            ),
            'Individual linkage needs item-level evidence',
        )


def reconcile(files, votes, locations, lock):
    """Keep agreements and require an adjudicator exactly once per divergent pair."""
    start, judge, end = (read_time(lock[k]) for k in ('assigned_utc', 'adjudication_utc', 'frozen_utc'))
    require(start <= judge <= end, 'Invalid assignment sequence')
    grouped = defaultdict(dict)
    for row in votes:
        k, who = row['case_id'], row['reviewer']
        require(k in files and who not in grouped[k], 'Unknown or repeated reading')
        after = who == 'AI-Z3'
        validate(row, files[k], locations[k], judge if after else start, end if after else judge)
        grouped[k][who] = row
    require(grouped.keys() == files.keys(), 'Missing repeat assignments')
    disputes = []
    resolved = {}
    for k, seats in grouped.items():
        first, second, third = (seats.get('AI-' + s) for s in SEATS)
        require(first and second, 'Missing independent repeat reading')
        require(bool(third) == (first['code'] != second['code']), 'Wrong adjudication coverage')
        if third:
            disputes.append(k)
        resolved[k] = dict(
            first=first['code'],
            first_lines=first['lines'],
            second=second['code'],
            second_lines=second['lines'],
            adjudication=third['code'] if third else '',
            adjudication_lines=third['lines'] if third else '',
            result=(third or first)['code'],
        )
    require(set(lock['orders']) == set(SEATS), 'Unexpected repeat reading orders')
    for who in SEATS:
        assigned = disputes if who == 'Z3' else files
        require(
            lock['orders'][who] == order_hash(who, assigned)
            and all(
                grouped[k]['AI-' + who]['position'] == str(i) for i, k in enumerate(order(who, assigned), 1)
            ),
            'Corrupt repeat reading order',
        )
    return resolved


def frozen(folder=BASE):
    previous = json.loads((phases.BASE / 'freeze.json').read_text(encoding='utf-8'))
    lock = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    require(
        lock['plan_commit'] == PLAN_COMMIT
        and lock['plan_sha256'] == phases.sha(PLAN)
        and lock['instructions_sha256'] == sha256(instructions().encode()).hexdigest()
        and lock['phase_sha256'] == phases.sha(phases.BASE / 'freeze.json')
        and previous['files_sha256'] == phases.sha(phases.BASE / 'files.csv')
        and lock['readings_sha256'] == phases.sha(folder / 'readings.csv'),
        'Changed repeat evidence guide, files or readings',
    )
    require(
        read_time(previous['frozen_utc']) <= read_time(lock['plan_utc']) <= read_time(lock['assigned_utc']),
        'Repeat plan or assignment out of order',
    )
    files = indexed(rows(phases.BASE / 'files.csv', phases.FILES), 'case_id')
    votes = rows(folder / 'readings.csv', VOTES)
    require(
        len(files) == lock['files'] == previous['files'] and len(votes) == lock['readings'],
        'Changed repetition file or reading counts',
    )
    return files, reconcile(files, votes, phases.supporting_locations(files), lock)


def link(earlier, files, answers):
    """Join on the assigned file and verify the public identity in both review stages."""
    prior = indexed(earlier, 'case_id')
    require(prior.keys() == files.keys() == answers.keys(), 'Phase and repeat inventory differ')
    out = []
    for k, source in files.items():
        phase = prior[k]
        expected = (
            record_key(source)
            if source['database']
            else (('PubMed', source['pmid']) if source['pmid'] else ('DOI', source['doi']))
        )
        require(record_key(phase) == expected, 'Changed repeat evidence source')
        require(
            phase['url'].startswith('https://') and phase['level'] and phase['level'].strip(),
            'Missing repeat evidence location',
        )
        if phase['conservative'] == 'yes':
            require(
                phase['main_status'] == 'include'
                and phase['infection_support'] == 'yes'
                and phase['design'] in ('I', 'B')
                and phase['repeat_count_available'] in ('yes', 'no')
                and phase['exclude_multi_registration'] in ('yes', 'no')
                and source['evidence'] == 'main',
                'Inconsistent phase selection',
            )
        result = answers[k]
        code = result['result']
        confirmed = code in CLEAR
        combined = confirmed and phase['conservative'] == 'yes'
        entry = dict(**phase)
        entry.update(
            result,
            evidence_basis=LABELS[code],
            both_readers_explicit='yes' if result['first'] in CLEAR and result['second'] in CLEAR else 'no',
            explicit_repeat='yes' if confirmed else 'no',
            conservative_and_explicit='yes' if combined else 'no',
        )
        out.append({name: entry[name] for name in COLUMNS})
    return out


def published(earlier, folder=BASE):
    return link(earlier, *frozen(folder))


def selected(entries):
    return [r for r in entries if r['conservative_and_explicit'] == 'yes']


def concurrence(label, pairs):
    n = len(pairs)
    score = kappa(pairs)
    same = sum(a == b for a, b in pairs)
    return [label, str(n), str(same), str(n - same), f'{score:.3f}' if score is not None else '—']


def profile(label, records):
    tally = Counter(r['result'] for r in records)
    return [label, str(len(records)), *(str(tally[k]) for k in LABELS), str(sum(tally[k] for k in CLEAR))]


def sensitivity(label, items):
    both = sum(r['both_readers_explicit'] == 'yes' for r in items)
    either = sum(r['first'] in CLEAR or r['second'] in CLEAR for r in items)
    return [label, str(len(items)), str(both), str(either), str(sum(r['result'] in CLEAR for r in items))]


INDEX = (
    'polis_id',
    'type',
    'name',
    'url',
    'records',
    'cases',
    'identifiers',
    'databases',
    'explicit_cases',
    'after_registration_check',
    'explicit_after_registration_check',
    'explicit_with_repeated_count',
    'registration_mentions',
    'other_possible_ids',
    'identical_text_cases',
    'directly_reviewed_deposits',
)


def address_index(d, entries, phase_rows):
    """Group by reviewed record ID only. A shared citation or registration is not an identity join."""
    addresses = indexed(d['record_index'], 'polis_id')
    phases_by_id = indexed(phase_rows, 'case_id')
    groups = defaultdict(list)
    for r in entries:
        if r['conservative'] == 'yes':
            require(
                len(r['study_ids']) == 1 and r['study_ids'][0] in addresses, 'Ambiguous controlled address'
            )
            groups[r['study_ids'][0]].append(r)
    out = []
    for pid, items in sorted(groups.items()):
        address = addresses[pid]
        references = [phases_by_id[r['case_id']] for r in items]
        explicit = selected(items)
        cases = [r['case_id'] for r in items]
        out.append(
            dict(
                polis_id=pid,
                type=address['type'],
                name=address['name'],
                url=address['url'],
                records=len(items),
                cases=cases,
                identifiers=[r['identifier'] for r in items],
                databases=[r['database'] for r in items],
                explicit_cases=[r['case_id'] for r in explicit],
                after_registration_check=[
                    r['case_id'] for r in items if r['exclude_multi_registration'] == 'yes'
                ],
                explicit_after_registration_check=[
                    r['case_id'] for r in explicit if r['exclude_multi_registration'] == 'yes'
                ],
                explicit_with_repeated_count=[
                    r['case_id'] for r in explicit if r['repeat_count_available'] == 'yes'
                ],
                registration_mentions=sorted(
                    {
                        v
                        for r in references
                        for k in ('registration_ids', 'publication_registries')
                        for v in r[k]
                    }
                ),
                other_possible_ids=sorted({p for r in references for p in r['possible_links'] if p != pid}),
                identical_text_cases=sorted({r['case_id'] for r in items if r['same_text_as']}),
                directly_reviewed_deposits=[
                    r['identifier'] for r in items if r['level'] == 'repository record'
                ],
            )
        )
    return out


def case_list(items):
    return ', '.join(items) or '—'


def index_page(addresses, entries):
    numbers = {r['case_id']: r for r in entries}

    def links(keys):
        return ', '.join(f'[{name}]({numbers[name]["url"]})' for name in keys) or '—'

    return (
        '\n\n'.join(
            [
                GENERATED + '# Controlled infection evidence by POLIS ID',
                'This earlier index uses the evidence available at the phase review. For the later assessment of specific outcomes, use the [result groups](result-groups.csv) or the [interactive review](risk-of-bias.html). In P0013 the [single-cell analysis](risk-of-bias.html#C174) documents repeat measurements in placebo recipients. The full report and supplement leave the exact number of pairs unresolved. The earlier abstract decision is preserved.',
                '[Download the index](controlled-index.csv) · [Selected records](controlled-records.csv) · [Evidence for repetition](repeat-evidence.md) · [All POLIS IDs](all-records.csv)',
                f'The conservative set has **{sum(a["records"] for a in addresses)} records under {len(addresses)} POLIS IDs**. '
                f'{sum(a["type"] == "catalog entry" for a in addresses)} IDs come from the starting inventory. '
                f'{sum(a["type"] == "individual record" for a in addresses)} identify provisional single records. '
                f'{sum(a["records"] > 1 for a in addresses)} IDs have multiple selected records. '
                'One ID can cover several groups, and people can recur under different IDs. These are navigation aids. Do not sum them as independent studies or people.',
                'Each H link opens the source for one reviewed record. The next column is the subset whose selected evidence explicitly describes individual follow-up or a paired comparison of the same measure. '
                'The count column identifies entries in that subset with a retained count of people assessed repeatedly. A dash marks an empty list. Check [each denominator](denominator-checks.md) before using a count.',
                table(
                    [
                        'POLIS ID',
                        'Selected records',
                        'Explicit repetition',
                        'Also has a count',
                        'Possible other IDs',
                    ],
                    [
                        [
                            f'[{r["polis_id"]}]({r["url"]})',
                            links(r['cases']),
                            links(r['explicit_cases']),
                            links(r['explicit_with_repeated_count']),
                            case_list(r['other_possible_ids']),
                        ]
                        for r in addresses
                    ],
                ),
                'Possible other IDs share a registration reference. Check [citation, population and registration fields](phase-review.csv) before interpreting a connection. '
                'The downloadable index preserves all H keys and source identifiers, repeated text flags, deposits directly represented among selected records and the additional registration check. '
                'The [host inventory](host-inventory.csv) also contains deposits that appear only through a paper or a study link.',
            ]
        )
        + '\n'
    )


def report(entries):
    keep = phases.supported(entries)
    subset = selected(entries)
    outside = [r for r in entries if r['conservative'] != 'yes']
    single = [r for r in keep if r['exclude_multi_registration'] == 'yes']
    repeated = [r for r in keep if r['repeat_count_available'] == 'yes']
    direct = [r for r in entries if r['explicit_repeat'] == 'yes']
    pairs = [(r['first'], r['second']) for r in entries]
    contested = [r for r in entries if r['adjudication']]
    earlier = [r for r in entries if r['conservative'] == '']
    cols = ['Subset', 'Records', *LABELS, 'D or P']
    base = '../data/review/history/2026-12-26.25/repetition'
    addresses = {r['study_ids'][0] for r in subset}
    disputed_binary = Counter((a, b) for a, b in pairs if (a in CLEAR) != (b in CLEAR))
    split = ', '.join(f'{a} versus {b} ({n})' for (a, b), n in sorted(disputed_binary.items())) or 'none'
    overlap = [r for r in earlier if r['main_status']]
    exceptions = [r for r in direct if r['infection_support'] != 'yes']
    counts = Counter(r['result'] for r in keep)
    matrix = Counter(pairs)
    return (
        '\n\n'.join(
            [
                GENERATED + '# How often can the same measurement be traced to the same people?',
                '[Individual judgments](repeat-evidence.csv) · [Selected records with explicit repetition](explicit-repeats.csv) · [Index by POLIS ID](controlled-index.md) · [Phase assessment](phase-review.md) · [Reading rules](../docs/repeat-evidence.md)',
                f'**{len(subset)} of {len(keep)} records** in the conservative infection selection explicitly documented individual follow-up ({counts["D"]}) or a paired comparison ({counts["P"]}) of the same host measure. '
                f'Of those {len(subset)}, {len(selected(single))} also pass the check excluding every ID with multiple linked registrations, '
                f'{len(selected(repeated))} have a retained count of participants measured repeatedly and '
                f'{sum(r["repeat_count_available"] == "yes" for r in selected(single))} have both. '
                'The count can span more than one study period. It need not be the denominator of the specific comparison.',
                f'The {len(subset)} records represent {len(addresses)} POLIS IDs. '
                f'{sum(r["study_link"] == "provisional record" for r in subset)} entries have provisional record IDs. '
                'The same participants may appear in several records. No effect or individual outcome was extracted in this check.',
                '## What the files establish',
                'The first question was whether the material supported actual host observations in the relevant period. '
                'This narrower, retrospective check asks how explicitly the same measure can be traced to at least some of the same people. '
                'A baseline plus one later observation can qualify. A screening test and an unrelated later outcome cannot. '
                'A negative flag means the submitted file did not meet this documentation standard. The complete source may contain additional information.',
                table(['Code', 'Evidence'], [[k, v] for k, v in LABELS.items()]),
                table(
                    cols,
                    [
                        profile('All files', entries),
                        profile('Conservative selection', keep),
                        profile('Without multiple linked registrations', single),
                        profile('With a repeated count', repeated),
                        profile(
                            'Both restrictions', [r for r in single if r['repeat_count_available'] == 'yes']
                        ),
                        profile('Outside the conservative selection', outside),
                        profile('Separate bibliographic extracts', earlier),
                    ],
                ),
                'Rows overlap. The separate bibliographic extracts include overlaps with the original ledger. The original decisions retain precedence.',
                table(
                    cols,
                    [
                        profile(label, [r for r in keep if r['design'] == code])
                        for code, label in [
                            ('I', 'Controlled infection'),
                            ('B', 'Vaccination then infection'),
                        ]
                    ]
                    + [
                        profile(level.capitalize(), [r for r in keep if r['level'] == level])
                        for level in sorted({x['level'] for x in keep})
                    ],
                ),
                '## Selected records with explicit repetition',
                table(
                    [
                        'File',
                        'Source',
                        'POLIS ID',
                        'Material',
                        'Basis',
                        'Repetition count available',
                        'Passes registration sensitivity',
                    ],
                    [
                        [
                            r['case_id'],
                            phases.evidence_link(r),
                            case_list(r['study_ids']),
                            r['level'],
                            LABELS[r['result']],
                            r['repeat_count_available'],
                            r['exclude_multi_registration'],
                        ]
                        for r in subset
                    ],
                ),
                '## Outside the selection',
                f'{len(direct) - len(subset)} other files have an explicit signal. '
                f'For {sum(r["infection_support"] != "yes" for r in direct)} of these the earlier phase review did not support the infection period. '
                'The new readings cannot settle design, contribution, duplicate reporting, source linkage or notice disputes. No record was promoted on this basis.',
                f'The table shows the {len(earlier)} separate bibliographic extracts, regardless of their new code, and '
                f'{len(exceptions)} files with explicit repetition but no earlier phase support. '
                f'Of the extracts, {len(overlap)} [also occur in the original ledger](../docs/reconciliation.md). '
                f'The other {len(earlier) - len(overlap)} are outside it. '
                'H0055 documents repetition in an earlier analysis. Its exclusion concerned the contribution of the paper. '
                'H0108 and H0142 are the two outside the ledger. Neither meets the stricter reporting standard.',
                table(
                    ['File', 'Source', 'Previous decision', 'Phase support', 'New code', 'Earlier selection'],
                    [
                        [
                            r['case_id'],
                            phases.evidence_link(r),
                            r['main_status'] or 'outside main ledger',
                            r['infection_support'],
                            r['result'],
                            r['conservative'] or 'outside',
                        ]
                        for r in entries
                        if r['conservative'] == ''
                        or (r['explicit_repeat'] == 'yes' and r['infection_support'] != 'yes')
                    ],
                ),
                '## How much depends on adjudication?',
                'This additional comparison was made after seeing the votes. It shows how many records would qualify '
                'if both initial readers or at least one had to support explicit repetition (D or P). '
                'The final column keeps agreements and uses the third reading for disagreements. '
                f'The differences across the D or P threshold, in first and second reader order, were {split}.',
                table(
                    ['Subset', 'Records', 'Both readers', 'At least one', 'Final'],
                    [
                        sensitivity('All files', entries),
                        sensitivity('Conservative selection', keep),
                        sensitivity('Without multiple linked registrations', single),
                        sensitivity('With a repeated count', repeated),
                        sensitivity(
                            'Both restrictions', [r for r in single if r['repeat_count_available'] == 'yes']
                        ),
                    ],
                ),
                '## Reader agreement and verification',
                f'Two separate AI sessions read all {len(entries)} files in different orders. A third resolved {len(contested)} code differences. '
                f'The {2 * len(entries) + len(contested)} [individual readings]({base}/readings.csv) include source line numbers. '
                'The decisions use the same materials as the earlier review. Some files share text. Readers may share biases. No person checked the decisions. '
                'Agreement is descriptive and cannot validate the classifications.',
                table(
                    ['Basis', 'Pairs', 'Agree', 'Differ', 'Cohen’s κ'],
                    [
                        concurrence('All seven codes', pairs),
                        concurrence(
                            'D or P against all others', [(a in CLEAR, b in CLEAR) for a, b in pairs]
                        ),
                    ],
                ),
                table(['First / second', *LABELS], [[a, *[matrix[a, b] for b in LABELS]] for a in LABELS]),
                f'The [retrospective rules](https://github.com/nickbrazeau/POLIS/blob/{PLAN_COMMIT}/docs/repeat-evidence.md) '
                f'preceded assignment in the local repository. The [manifest]({base}/freeze.json) records hashes, orders and times. '
                'This is a locally recorded sequence, without independent timestamp certification. '
                'Use the [phase file register](../data/review/history/2026-12-26.22/phases/files.csv) and the [citation guide](phase-review.md) to trace each H key. '
                'The build checks digests and citation locations. Interpreting them requires reading the sources.',
            ]
        )
        + '\n'
    )


def products(d, entries, phase_rows):
    addresses = address_index(d, entries, phase_rows)
    return {
        'catalog/repeat-evidence.md': report(entries),
        'catalog/repeat-evidence.csv': as_csv(COLUMNS, entries),
        'catalog/explicit-repeats.csv': as_csv(COLUMNS, selected(entries)),
        'catalog/controlled-index.md': index_page(addresses, entries),
        'catalog/controlled-index.csv': as_csv(INDEX, addresses),
    }
