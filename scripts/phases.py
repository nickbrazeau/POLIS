"""Replay paired phase-specific readings of existing human-study evidence."""

from collections import Counter, defaultdict
from hashlib import sha256
import json

from catalog import DATA, ROOT, require
import benchmark
import confirmation as c
import denominators
import record_index as registry
import reference_review as ref
from reference_sources import digest
from render import GENERATED, table
from screening import as_csv, record_key
import supplementary_review as more

BASE = DATA / 'review/history/2026-12-26.22/phases'
PLAN = ('docs/phase-reading.md', 'docs/challenge-phases.md')
MAIN = {k: v for k, v in c.EXPOSURES.items() if k in ('I', 'B')}
FIELDS = ('design', 'vaccine', 'infection', 'contribution')
LINES = tuple(k + '_lines' for k in FIELDS)
ANSWERS = ('case_id', 'reviewer', 'position', 'sha256', 'submitted_utc', *FIELDS, *LINES)
FILES = (
    'case_id',
    'evidence',
    'database',
    'identifier',
    'pmid',
    'doi',
    'file_id',
    'sha256',
    'lines',
    'triggers',
)
CODES = dict(design='IBVOU', vaccine='YNUX', infection='YNUX', contribution='DPU')
READERS = ('H1', 'H2', 'H3')
PROFILE = {
    'main': 'Main evidence',
    'external': 'External bibliography',
    'additional': 'Supplementary readings',
}


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def sequence(seat, keys):
    return sorted(keys, key=lambda k: digest(['POLIS-phase-review-1', seat, k]))


def key(entry):
    if entry['evidence'] == 'main':
        return record_key(entry)
    return 'publication', entry['pmid'] or entry['doi']


def files(d, state, rows):
    """Take the union before revealing the phase outcomes. Preserve each reason for selection."""
    original = {record_key(r): r for r in benchmark.rows(c.BASE / 'packets.csv', c.FILES)}
    evidence = {record_key(r): r for r in d['confirmation']}
    require(original.keys() == evidence.keys(), 'Inconsistent main evidence inventory')
    triggers = defaultdict(set)
    # Frozen assignments survive a later vote withdrawal. The live comparison below
    # still requires current evidence and never reinstates the archived result.
    assignments = denominators.original_pathways(d)
    for k in evidence:
        if assignments.get(k) in MAIN.values():
            triggers[k].add('original ' + assignments[k])
    for vote in benchmark.rows(c.BASE / 'readings.csv', c.HEADER):
        require(record_key(vote) in original, 'Earlier reading without a file')
        if vote['exposure'] in MAIN:
            triggers[record_key(vote)].add(vote['reviewer'] + ' ' + vote['exposure'])
    supplementary = {}
    already = set(triggers)
    for entry in rows:
        if not more.signed_codes(entry) & set('IBY'):
            continue
        file_id = entry['file_id']
        k = record_key(entry)
        if k not in already:
            k = 'publication', entry['pmid'] or entry['doi']
        require(k not in supplementary and file_id, 'Repeated or unassigned publication')
        supplementary[k] = entry
        for field in ('first', 'second', 'adjudication'):
            code = entry[field]
            if code and code in 'IBY':
                triggers[k].add(file_id + ' ' + field + ' ' + code)
    cases = {}
    ordered = sorted(triggers, key=lambda k: digest(['POLIS-phase-key-1', *k]))
    for i, k in enumerate(ordered, 1):
        opaque = f'H{i:04d}'
        entry = supplementary.get(k, {})
        file_id = entry.get('file_id', '')
        if k in already:
            database, identifier = k
            item = original[k]
            level, checksum, total = 'main', item['sha256'], item['lines']
        else:
            database, identifier = record_key(entry)
            reused = file_id.startswith('E')
            item = (state['reference'] if reused else state)['files'][file_id]
            level = 'external' if reused else 'additional'
            checksum, total = item['passage_sha256'], item['line_count']
        cases[opaque] = dict(
            case_id=opaque,
            evidence=level,
            database=database,
            identifier=identifier,
            pmid=entry.get('pmid', '') or (identifier if database == 'PubMed' else ''),
            doi=entry.get('doi', ''),
            file_id=file_id,
            sha256=checksum,
            lines=total,
            triggers=sorted(triggers[k]),
        )
        require(key(cases[opaque]) == k, 'Wrong phase file key')
    return cases


def panels(cases):
    return {
        x: sha256(''.join(k + '.txt\n' for k in sequence(x, cases)).encode()).hexdigest() for x in READERS[:2]
    }


def encode(row):
    return ''.join(row[v] for v in FIELDS)


def validate(row, file, start, end):
    require(
        row['reviewer'] in {'AI-' + n for n in READERS} and row['case_id'] == file['case_id'],
        'Unknown phase assignment',
    )
    require(
        row['sha256'] == file['sha256'] and start <= ref.read_time(row['submitted_utc']) <= end,
        'Wrong phase file or time',
    )
    for field in FIELDS:
        code = row[field]
        require(len(code) == 1 and code in CODES[field], 'Unexpected phase code')
        citations = row[field + '_lines']
        if code == 'X':
            require(not citations, 'Unused phase must not have citations')
        else:
            ref.pointers(citations, int(file['lines']))
    require(
        (row['vaccine'] != 'X') == (row['design'] in 'BV')
        and (row['infection'] != 'X') == (row['design'] in 'BI'),
        'Phase codes disagree with assigned design',
    )


def reconcile(cases, votes, start, end):
    pairs = defaultdict(dict)
    for r in votes:
        name = r['case_id']
        reader = r['reviewer']
        require(name in cases and reader not in pairs[name], 'Unexpected or duplicate phase reading')
        validate(r, cases[name], start, end)
        pairs[name][reader] = r
    require(pairs.keys() == cases.keys(), 'Missing phase readings')
    results = {}
    disagreements = []
    for k, group in pairs.items():
        require({'AI-H1', 'AI-H2'} <= group.keys(), 'Missing phase reviewer')
        a, b, j = (group.get('AI-' + who) for who in READERS)
        diff = [x for x in FIELDS if a[x] != b[x]]
        require(bool(j) == bool(diff), 'Wrong phase adjudication coverage')
        if j:
            disagreements.append(k)
        final = j or a
        results[k] = dict(
            first=encode(a),
            second=encode(b),
            differences=diff,
            adjudication=encode(j) if j else '',
            **{x: final[x] for x in FIELDS},
        )
    for who in READERS:
        order = sequence(who, disagreements if who == 'H3' else cases)
        require(
            all(pairs[k]['AI-' + who]['position'] == str(i) for i, k in enumerate(order, 1)),
            'Out-of-order phase assignment',
        )
    if disagreements:
        cutoff = max(ref.read_time(r['submitted_utc']) for r in votes if r['reviewer'] != 'AI-H3')
        require(
            all(ref.read_time(pairs[k]['AI-H3']['submitted_utc']) >= cutoff for k in disagreements),
            'Adjudication preceded the paired phase readings',
        )
    return results


def supporting_locations(cases):
    """Keep evidence about the record separate from material supplied for context."""
    main = defaultdict(dict)
    for line in benchmark.rows(c.BASE / 'lines.csv', c.POINTERS):
        main[record_key(line)][line['line']] = (line['origin'], line['section'])
    reports = ref.evidence_locations(
        [
            *benchmark.rows(ref.BASE / 'lines.csv', ref.POINTERS),
            *benchmark.rows(more.sources.BASE / 'lines.csv', ref.POINTERS),
        ]
    )
    result = {}
    for k, row in cases.items():
        if row['evidence'] == 'main':
            result[k] = main[record_key(row)]
        else:
            result[k] = {i: ('item', locator) for i, locator in reports[row['file_id']].items()}
        require(len(result[k]) == int(row['lines']), 'Phase evidence locations do not match file')
    return result


def check_support(vote, locators):
    """A linked paper can clarify an assignment. Observations need evidence from the item itself."""
    for field, affirmative in (
        ('design', 'IBV'),
        ('infection', 'Y'),
        ('vaccine', 'Y'),
        ('contribution', 'D'),
    ):
        if vote[field] not in affirmative:
            continue
        cited = [locators[line] for line in vote[field + '_lines'].split('|')]
        require(
            any(
                section not in ('Title', 'Publication type', 'Availability')
                and (origin == 'item' or field == 'design')
                for origin, section in cited
            ),
            'Positive phase judgment lacks a substantive citation for ' + field,
        )


def frozen(cases, folder=BASE):
    lock = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    require(
        lock['guidance'] == {p: sha(ROOT / p) for p in PLAN}
        and lock['orders'] == panels(cases)
        and lock['files_sha256'] == sha(folder / 'files.csv')
        and lock['readings_sha256'] == sha(folder / 'readings.csv')
        and lock['supplementary_sha256'] == sha(more.BASE / 'freeze.json'),
        'Changed phase assignment, guidance or results',
    )
    require(
        as_csv(FILES, cases.values()) == (folder / 'files.csv').read_text(encoding='utf-8'),
        'Changed phase triggers or files',
    )
    votes = benchmark.rows(folder / 'readings.csv', ANSWERS)
    start = ref.read_time(lock['assigned_utc'])
    end = ref.read_time(lock['frozen_utc'])
    prior = json.loads((more.BASE / 'freeze.json').read_text(encoding='utf-8'))
    require(
        ref.read_time(lock['plan_utc']) <= ref.read_time(prior['frozen_utc']) <= start <= end,
        'Inconsistent evidence dates',
    )
    require(lock['files'] == len(cases) and lock['readings'] == len(votes), 'Incomplete phase freeze')
    results = reconcile(cases, votes, start, end)
    locations = supporting_locations(cases)
    for row in votes:
        check_support(row, locations[row['case_id']])
    return results, votes


RESULT = (
    'case_id',
    'database',
    'identifier',
    'url',
    'study_ids',
    'study_link',
    'level',
    'evidence',
    'triggers',
    'file_id',
    'main_status',
    'same_text_as',
    'publication_registries',
    'possible_links',
    'conflicting_ids',
    'received_count_available',
    'repeat_count_available',
    'earlier_pathway',
    'earlier_confirmation',
    'population_check',
    'bibliography',
    'first',
    'second',
    'differences',
    'adjudication',
    *FIELDS,
    'vaccine_support',
    'infection_support',
    'registration_check',
    'registration_ids',
    'linked_registrations',
    'reported_separately',
    'shared_registrations',
    'publication_check',
    'notice_effect',
    'notice_ids',
    'notice_action',
    'conservative',
    'exclude_multi_registration',
    'first_barrier',
    'all_barriers',
    'additional_support',
    'bibliography_agreement',
)
YES, NO = 'yes', 'no'
HELD = 'outside main comparison'
MAIN_SET = 'supported in earlier comparison'
LINKED = 'catalog link'
PROVISIONAL = 'provisional record'
EXTRA = 'additional report'
CHECKS = (
    'earlier comparison',
    'population differs or uncertain',
    'assigned design differs',
    'repeats after infection unconfirmed',
    'no confirmed direct contribution',
    'publication hold',
    'unresolved correction',
    'multiple or missing POLIS IDs',
    'registration conflict',
    'separate registration',
    'ambiguous registration',
)


def restrict(entry, assessment):
    """Apply the protocol to main records only. Several reasons can affect one record."""
    if entry['evidence'] != 'main':
        return []
    status = entry['publication_check']
    prior = entry['earlier_pathway']
    linked = entry['linked_registrations']
    observed = entry['registration_ids']
    flags = (
        entry['earlier_confirmation'] != MAIN_SET,
        entry['population_check'] != denominators.SAME,
        MAIN.get(entry['design']) != prior,
        entry['infection'] != 'Y',
        entry['contribution'] != 'D',
        status in more.INVALID,
        entry['notice_effect'] == 'unresolved'
        or (status == 'check correction' and not entry['notice_effect']),
        len(entry['study_ids']) != 1,
        entry['registration_check'] == registry.CONFLICT or bool(entry.get('conflicting_ids')),
        bool(entry['reported_separately']) or 'registration separate' in assessment['locator'].lower(),
        (
            len(observed) > 1
            or entry['registration_check'] == 'partial match'
            or (not observed and len(linked) > 1)
            or 'registration related' in assessment['locator'].lower()
        ),
    )
    return [reason for reason, flag in zip(CHECKS, flags, strict=True) if flag]


def positive(answer, event):
    designs = {'vaccine': 'BV', 'infection': 'BI'}[event]
    return (
        YES if answer['design'] in designs and answer[event] == 'Y' and answer['contribution'] == 'D' else NO
    )


def registration(value):
    # EudraCT and CTIS use numeric segments. The bibliographic index has a narrower vocabulary.
    return bool(more.sources.REGISTRY.fullmatch(value) or more.sources.status.EUROPEAN.fullmatch(value))


def link_rows(d, cases, answers, rows, mentions):
    trial_index = more.trial_index(d, rows, mentions)
    known = {record_key(r): r for r in d['assessments']}
    main = {record_key(r): r for r in d['confirmation']}
    reports = {r['file_id']: r for r in rows if r['file_id']}
    publications = {r['pmid']: r for r in rows if r['pmid']}
    hashes = defaultdict(list)
    for name, case in cases.items():
        hashes[case['sha256']].append(name)
    conflicts = defaultdict(set)
    for registration_link in d['registrations']:
        if registration_link['relationship'] == 'Conflict':
            conflicts[record_key(registration_link)].add(registration_link['polis_id'])
    require(cases.keys() == answers.keys(), 'Incomplete phase results')
    combined = []
    for name, file in cases.items():
        k = record_key(file)
        reading = answers[name]
        original = known.get(k, {})
        item = reports.get(file['file_id'], {})
        meta = publications.get(file['pmid'], item)
        assessed = file['evidence'] == 'main'
        outside = not file['database']
        require(
            assessed and k in main and original or (not assessed and bool(item)), 'Unassigned reviewed record'
        )
        require(
            not outside or item.get('category') in ('panel', 'pair'), 'Unmatched publication in phase audit'
        )
        parent_ids = original.get('study_ids', [])
        note_ids = original.get('notice_pmids', [])
        if outside and item.get('polis_id'):
            parent_ids = [item['polis_id']]
        if not note_ids and item.get('notice_pmid'):
            note_ids = [item['notice_pmid']]
        earlier = main[k]['archived_pathway'] if assessed else original.get('pathway', '')
        supported = assessed and original.get('confirmed_fields') == 'yes' and earlier in MAIN.values()
        ids = sorted(registry.registration_ids(original)) if original else item.get('registries', [])
        cited = set(meta.get('publication_registries', [])) | set(mentions.get(file['pmid'], []))
        candidates = set().union(*(trial_index[code] for code in cited.union(ids)))
        status = original.get('publication_check') or item.get('publication_status', '')
        code = item.get('code', '')
        saved = (
            original.get('outcome', '') if original.get('active') == 'yes' else item.get('main_status', '')
        )
        label = original.get('id_scope') or (EXTRA if parent_ids else 'unlinked')
        result = dict(
            case_id=name,
            database=file['database'] or ('PubMed' if file['pmid'] else 'DOI'),
            identifier=file['identifier'] or file['pmid'] or file['doi'],
            url=original.get('url') or item.get('url'),
            study_ids=parent_ids,
            study_link=label,
            level=original.get('level') if assessed else item['material'],
            evidence=file['evidence'],
            triggers=file['triggers'],
            file_id=file['file_id'],
            main_status=saved,
            same_text_as=sorted(set(hashes[file['sha256']]) - {name}),
            publication_registries=sorted(cited),
            possible_links=sorted(candidates - set(parent_ids)),
            conflicting_ids=sorted(conflicts[k] & set(original.get('citation_only_ids', []))),
            received_count_available=(YES if original.get('exposed') else NO) if assessed else '',
            repeat_count_available=(YES if original.get('measured') else NO) if assessed else '',
            earlier_pathway=earlier,
            earlier_confirmation=(MAIN_SET if supported else HELD) if assessed else '',
            population_check=original.get('group_check', ''),
            bibliography=code,
            **reading,
            vaccine_support=positive(reading, 'vaccine'),
            infection_support=positive(reading, 'infection'),
            registration_check=original.get('registration_check', ''),
            registration_ids=ids,
            linked_registrations=original.get('linked_registrations', []),
            reported_separately=[x for x in original.get('report_only_refs', []) if registration(x)],
            shared_registrations=original.get('shared_registrations', []),
            publication_check=status,
            notice_effect=original.get('notice_effect') or item.get('notice_effect', ''),
            notice_ids=note_ids,
            notice_action=original.get('notice_action') or item.get('notice_action', ''),
            conservative='',
            exclude_multi_registration='',
            first_barrier='',
            all_barriers=[],
            additional_support='',
            bibliography_agreement='',
        )
        if assessed:
            held = restrict(result, original)
            result.update(
                conservative=NO if held else YES,
                exclude_multi_registration=NO if held or len(result['linked_registrations']) > 1 else YES,
                first_barrier=held[0] if held else '',
                all_barriers=held,
            )
        if code:
            # Exact design agreement is more restrictive than agreement on eligibility alone.
            result['bibliography_agreement'] = (
                YES
                if code in MAIN and code == reading['design'] and result['infection_support'] == YES
                else NO
            )
        if outside:
            result['additional_support'] = (
                YES if result['infection_support'] == YES and status not in more.INVALID else NO
            )
        require(
            set(result) == set(RESULT) and result['url'] and result['identifier'],
            'Missing phase evidence link',
        )
        combined.append({k: result[k] for k in RESULT})
    return combined


def published(d, state, rows, folder=BASE):
    cases = files(d, state, rows)
    answers, votes = frozen(cases, folder)
    return link_rows(d, cases, answers, rows, state['integrity']['mentions']), votes


def supported(rows):
    return [r for r in rows if r['conservative'] == YES]


def profile(label, records):
    counts = Counter(r['design'] for r in records)
    return [
        label,
        len(records),
        *[counts[t] for t in 'IBVOU'],
        sum(r['infection_support'] == YES for r in records),
        sum(r['vaccine_support'] == YES for r in records),
        sum(r['vaccine_support'] == r['infection_support'] == YES for r in records),
    ]


def compare(records):
    from ai_screen import kappa

    labels = ('Assignment', 'After vaccination', 'After controlled infection', 'Direct contribution')
    comparisons = []
    for i, name in enumerate(labels):
        pairs = [(r['first'][i], r['second'][i]) for r in records]
        if i in (1, 2):
            with_evidence = [p for p in pairs if 'X' not in p]
        else:
            with_evidence = pairs
        for description, group in [(name, pairs)] + (
            [(name + ' · applicable to both', with_evidence)] if i in (1, 2) else []
        ):
            matches = sum(x == y for x, y in group)
            agreement = kappa(group)
            comparisons.append(
                [
                    description,
                    len(group),
                    matches,
                    len(group) - matches,
                    '—' if agreement is None else f'{agreement:.3f}',
                ]
            )
    return comparisons


def flow(main):
    steps = [
        'Earlier comparison supports controlled infection or a sequential study',
        'Population check identifies the same pathway',
        'Phase reading identifies the same assignment',
        'Observed within-person repetition in the infection period',
        'Direct contribution confirmed',
        'No publication hold',
        'No unresolved correction',
        'One POLIS address',
        'No registration conflict',
        'No separate registration',
        'No remaining registration ambiguity',
    ]
    trail = []
    seen = list(main)
    for flag, title in zip(CHECKS, steps, strict=True):
        remaining = [r for r in seen if flag not in r['all_barriers']]
        removed = sum(flag in r['all_barriers'] for r in seen)
        require(removed + len(remaining) == len(seen), 'Unaccounted phase withdrawal')
        trail.append([title, len(remaining), removed, sum(flag in r['all_barriers'] for r in main)])
        seen = remaining
    require(seen == supported(main), 'Phase filter and totals disagree')
    return trail


def evidence_link(entry):
    return f'[{entry["identifier"]}]({entry["url"]})'


def phase_rows(rows):
    return [
        [
            evidence_link(r),
            ', '.join(r['study_ids']) or '—',
            r['main_status'] or 'outside main ledger',
            r['bibliography'] or '—',
            encode(r),
            r['infection_support'],
            r['vaccine_support'],
            r['publication_check'],
        ]
        for r in rows
    ]


def report(rows, votes):
    main = [r for r in rows if r['evidence'] == 'main']
    earlier = [r for r in main if r['earlier_confirmation'] == MAIN_SET]
    same = [r for r in earlier if r['population_check'] == denominators.SAME]
    retained = supported(rows)
    known = [r for r in retained if r['study_link'] == LINKED]
    provisional = [r for r in retained if r['study_link'] == PROVISIONAL]
    single = [r for r in retained if r['exclude_multi_registration'] == YES]
    links_only = [r for r in single if r['study_link'] == LINKED]
    single_ids = {i for r in links_only for i in r['study_ids']}
    multi = [r for r in retained if r['exclude_multi_registration'] == NO]
    existing = {i for r in known for i in r['study_ids']}
    require(len(provisional) + len(known) == len(retained), 'Unrecognized retained address class')
    points = [r for r in rows if r['evidence'] != 'main']
    earlier_overlaps = [r for r in points if r['main_status']]
    recovered = [r for r in earlier_overlaps if r['bibliography'] in MAIN and r['main_status'] != 'include']
    outside = [r for r in rows if r['additional_support']]
    direct = [r for r in outside if r['additional_support'] == YES]
    matched = [r for r in direct if r['bibliography_agreement'] == YES]
    differences = [r for r in rows if r['differences']]
    corrected = sum(
        any(r['first'][i] == r['second'][i] != encode(r)[i] for i in range(len(FIELDS))) for r in differences
    )
    dual = [r for r in earlier if r['earlier_pathway'] == MAIN['B']]
    secondary = [r for r in main if r['earlier_confirmation'] != MAIN_SET and r['infection_support'] == YES]
    sources = Counter(r['database'] for r in retained)
    repeated = Counter((r['vaccine_support'], r['infection_support']) for r in dual)
    header = ['File group', 'Total', 'I', 'B', 'V', 'O', 'U', 'Infection support', 'Vaccine support', 'Both']
    alerts = [r for r in retained if r['publication_check'] not in ('no listed flag', 'outside PubMed check')]
    files = '../data/review/history/2026-12-26.22/phases'
    phase_heads = [
        'Record',
        'POLIS ID',
        'Main decision',
        'Bibliographic code',
        'Four phase codes',
        'Infection support',
        'Vaccine support',
        'Publication check',
    ]
    both = sum(r['infection_support'] == YES and r['vaccine_support'] == YES for r in retained)
    unique_texts = {min([r['case_id'], *r['same_text_as']]) for r in rows}
    text = [
        GENERATED + '# Which records support repeated observations after controlled infection?',
        '[Conservative set](controlled-records.csv) · [All phase results](phase-review.csv) · [Offline browser](index.html#phases) · [Selection rules](../docs/challenge-phases.md) · [Reading instructions](../docs/phase-reading.md)',
        f'**{len(retained)} main records** pass the conservative check. Of those, **{len(known)} records link to {len(existing)} existing catalog addresses** and {len(provisional)} have provisional individual record IDs. '
        f'{both} support repeated observations in both periods. One person or cohort can appear under several records or addresses. '
        'These totals describe evidence for eligibility. They cannot establish study quality, participant totals, treatment effects or permission to reuse data.',
        f'The {len(rows)} files use {len(unique_texts)} distinct selected texts by SHA-256. '
        f'The conservative set has {len({min([r["case_id"], *r["same_text_as"]]) for r in retained})} distinct texts. '
        'Identical extracts can represent duplicate descriptions. Different texts can still describe the same participants.',
        table(
            ['Phase file', 'Record', 'Same text as', 'POLIS address', 'Conservative set'],
            [
                [
                    r['case_id'],
                    evidence_link(r),
                    ', '.join(r['same_text_as']),
                    ', '.join(r['study_ids']) or '—',
                    r['conservative'] or 'outside',
                ]
                for r in rows
                if r['same_text_as']
            ],
        ),
        f'The earlier [count checks](denominator-checks.md) released a receipt count for {sum(r["received_count_available"] == YES for r in retained)} '
        f'and a repeated-observation count for {sum(r["repeat_count_available"] == YES for r in retained)} of these records. '
        f'Of {sum(r["design"] == "B" for r in retained)} sequential records, {sum(r["design"] == "B" and r["repeat_count_available"] == YES for r in retained)} have a retained repeated-observation count. '
        'Support for repeated observations need not establish how many people were measured. Even a retained number can cover more than one period.',
        'The [later reading](repeat-evidence.md) asks the narrower question of whether the same measure can be traced to the same people. '
        'The [ID index](controlled-index.md) groups related records while retaining separate source links.',
        '## Why records leave the conservative set',
        f'The [earlier comparison](confirmation.md) supported {len(earlier)} controlled infection or sequential records. '
        f'The [population audit](denominator-checks.md) agreed with the pathway for {len(same)}. The phase check starts with {len(main)} files including earlier disagreements and set-asides. '
        'The first two numbers in each row apply the checks in order. The final column counts that reason anywhere in the main phase review, including cases already set aside. Those reasons overlap.',
        table(
            ['Cumulative requirement', 'Remain', 'Removed here', 'Affected among all main files'], flow(main)
        ),
        f'Of the {sum(r["first_barrier"] == CHECKS[3] for r in main)} removed at the infection repeat check, '
        f'{sum(r["first_barrier"] == CHECKS[3] and r["infection"] == "U" for r in main)} had uncertain follow-up. '
        'A conflict remains visible even if the earlier index already removed the disputed link.',
        'A record with several reported registration IDs, a partial match, a separately attributed registration or competing links without a reported registration is held. Some identifiers may describe the same study in different registries. Absence of a listed registration does not verify identity.',
        '## How much does the registration rule matter?',
        f'In {len(multi)} retained records, one reported registration matches one of several linked to the same catalog address. '
        'The primary rule accepts the explicit match. The following sensitivity analysis was added after the readings. '
        f'Excluding every record whose address has more than one linked registration leaves {len(single)} records, '
        f'including {len(links_only)} with links to {len(single_ids)} existing catalog addresses. '
        'Filter `exclude_multi_registration` to `yes` in the [download](controlled-records.csv) to reproduce that set. '
        'A record without a registration may still qualify under either rule.',
        table(
            ['Record', 'POLIS ID', 'Registration in record', 'All linked registrations'],
            [
                [
                    evidence_link(r),
                    ', '.join(r['study_ids']),
                    ', '.join(r['registration_ids']),
                    ', '.join(r['linked_registrations']),
                ]
                for r in multi
            ],
        ),
        '## Interpreting sequential studies',
        f'The earlier comparison counted {len(dual)} reports of assigned vaccination followed by controlled infection. '
        'Look for measurements in the same participants within each period. A measurement before vaccination and one after infection cannot by themselves show which exposure is associated with the observation.',
        table(
            ['Vaccine phase supported', 'Infection phase supported', 'Earlier sequential records'],
            [[a, b, repeated[a, b]] for a, b in ((YES, YES), (NO, YES), (YES, NO), (NO, NO))],
        ),
        'A missing positive finding includes uncertainty, lack of applicability, a changed design assessment or no direct contribution. It does not establish absence of follow-up. The two columns cannot be added together to count studies.',
        '## Evidence at each stage',
        'I means controlled infection, B means assigned vaccination followed by controlled infection and V means assigned vaccination without an established later controlled infection. O means outside scope and U means unresolved. Support requires an observed repeat within the relevant period and a direct contribution. The groups in this table overlap.',
        table(
            header,
            [
                profile('All files', rows),
                profile('Main files', main),
                profile('Earlier comparison', earlier),
                profile('Same population pathway', same),
                profile('Conservative set', retained),
                profile('Conservative with catalog links', known),
                profile('Extra bibliographic files', points),
                profile('Outside the main ledger', outside),
            ],
        ),
        f'Among the conservative records, {sources["PubMed"]} are PubMed reports, {sources["ClinicalTrials.gov"]} are ClinicalTrials.gov entries and '
        f'{len(retained) - sources["PubMed"] - sources["ClinicalTrials.gov"]} come from other sources. '
        f'Evidence available to the agents included article text for {sum(r["level"] == "article text" for r in retained)}, '
        f'article excerpts for {sum(r["level"] == "article excerpts" for r in retained)} and abstracts alone for {sum(r["level"] == "abstract" for r in retained)}. '
        f'{sum(bool(r["shared_registrations"]) for r in retained)} share a registration with another main inclusion. '
        f'{sum(r["publication_check"] == "outside PubMed check" for r in retained)} were outside the PubMed notice check. '
        f'{len(alerts)} carry a version or reviewed correction flag. Check the [notice findings](publication-status.md) and [related publications](publication-links.csv) before reuse.',
        '## Reports requiring reconciliation',
        f'{len(recovered)} reports have an eligible controlled or sequential bibliographic reading and an earlier exclusion or missing evidence. '
        f'The table shows all {len(earlier_overlaps)} additional files that match a main record. '
        'A is unresolved assignment in the final bibliographic reading. A different initial opinion can still trigger this check. '
        'The new review preserves the earlier outcomes. The four codes in order are design, vaccine repetition, infection repetition and contribution. For the repetition fields Y means observed, N means ruled out, U means uncertain and X means the design did not establish the event. D means direct contribution, P means no new contribution and U means unclear.',
        table(phase_heads, phase_rows(earlier_overlaps)),
        f'{len(secondary)} other main-file readings support a direct contribution with repeated measurements after infection outside the earlier supported infection and sequential set. '
        'They remain separate. The [full table](phase-review.csv) gives the earlier decisions and all reasons for withholding.',
        '## Additional publications outside the main ledger',
        f'Among {len(outside)} publications outside the main ledger selected by a bibliographic opinion, {len(direct)} had phase-specific infection support without a publication hold. '
        f'Requiring the same I or B design in the final bibliographic decision leaves {len(matched)}. These use the same short evidence twice. Agreement between readings cannot establish independent corroboration.',
        table(phase_heads, phase_rows(outside)),
        '## Agreement and traceability',
        f'Two AI agents separately read {len(rows)} files in different orders. A third read {len(differences)} files with at least one code difference before comparing anonymous answers. '
        f'The archive contains {len(votes)} readings. The third reader changed a field that the original pair agreed on in {corrected} files. '
        'The agents share a model family and limited evidence. Cohen’s κ describes agreement before adjudication. An X in both opinions can inflate agreement on a phase. The restricted rows omit a pair when either reader used X.',
        table(['Judgment', 'Pairs', 'Agree', 'Differ', 'κ'], compare(rows)),
        f'[All readings]({files}/readings.csv) · [Evidence files and triggers]({files}/files.csv) · [Order and digests]({files}/freeze.json)',
        'For a main file, match database and identifier to the [earlier line references](../data/review/history/2026-12-26.12/confirmation/lines.csv). '
        'For a bibliographic file, match the E or U key to the [external](../data/review/history/2026-12-26.18/reference/lines.csv) or [additional](../data/review/history/2026-12-26.20/reading-list/lines.csv) index. '
        'Where both routes selected one publication the main evidence was used once. Linked report material can supply context for a deposit. It cannot supply the deposit’s missing observations. No earlier decision or population claim is overwritten.',
    ]
    return '\n\n'.join(text) + '\n'


def products(rows, votes):
    return {
        'catalog/phase-review.csv': as_csv(RESULT, rows),
        'catalog/controlled-records.csv': as_csv(RESULT, supported(rows)),
        'catalog/phase-review.md': report(rows, votes),
    }
