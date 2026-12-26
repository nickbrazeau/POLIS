"""Reconcile supplementary human literature readings and keep them distinct from the primary review."""

from collections import Counter, defaultdict
from hashlib import sha256
import json

import benchmark as b
from catalog import DATA, ROOT, indexed, require
import reference_review as ref
import record_index as registry
from render import GENERATED, table
import screening
import supplementary_records as sources

BASE = DATA / 'review/history/2026-12-26.21/supplementary'
GUIDANCE = ('docs/reference-reading.md', 'docs/supplementary-screen.md')
ADDRESSES = ('polis_id', 'pmid', 'doi', 'file_id')
ORIGINAL_ADDRESSES = 'a0003f1b30a323934eb36da87dceccc2a25bc242d33bbfdaa6504a4ad332565a'
BOOK = (
    *registry.INDEX[:-1],
    'address_status',
    'review',
    'publication_id',
    'report_decision',
    'publication_status',
    'flagged_publications',
    'suspended_pmids',
)
CODE_PATH = {
    'I': 'controlled infection',
    'V': 'assigned vaccination',
    'B': 'vaccination then controlled infection',
    'Y': 'pathway unresolved',
}
OPINIONS = (
    'file_id',
    'first',
    'second',
    'difference',
    'adjudication',
    'code',
    'decision',
    'pathway',
    'basis',
    'first_lines',
    'second_lines',
    'adjudication_lines',
)
SCREEN = (
    *sources.ROUTE,
    *OPINIONS,
    'abstract_evidence',
    'use',
    'prior_decision',
    'comparison',
    'main_ids',
    'polis_id',
    'registries',
    'reserved_id',
    'publication_registries',
    'assessment_registrations',
    'possible_links',
    'related_notices',
    'other_versions',
    'notice_pmid',
    'notice_position',
    'notice_url',
    'notice_effect',
    'notice_action',
)
BATCH = (
    'batch',
    'first',
    'second',
    'judge',
    'files',
    'eligibility_differences',
    'reason_differences',
    'readings',
    'first_reading',
    'last_reading',
)
STATUS = ('eligible', 'unclear', 'exclude')
EARLIER = {'include': 'eligible', 'exclude': 'exclude', 'unclear': 'unclear', 'unavailable': 'unavailable'}
INVALID = ('notice', 'suspended')


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def cited(vote):
    if not vote:
        return ''
    return vote['lines'] + ('/' + vote['repeat_lines'] if vote['repeat_lines'] else '')


def resolve(key, left, right, judge):
    require(
        left['report_id'] == right['report_id'] == key and (not judge or judge['report_id'] == key),
        'Wrong reading key',
    )
    require(
        left['code'] != 'Y' and right['code'] != 'Y',
        'Only adjudicators may report an unresolved eligible pathway',
    )
    a, c = left['code'], right['code']
    same = ref.decision(a) == ref.decision(c)
    require(bool(judge) == (a != c), 'Wrong adjudication coverage')
    if judge:
        require(
            ref.read_time(judge['submitted_utc'])
            >= max(ref.read_time(r['submitted_utc']) for r in (left, right)),
            'Premature adjudication',
        )
        if same:
            require(
                ref.decision(judge['code']) == ref.decision(a),
                'Adjudication changed an agreed eligibility decision',
            )
        else:
            require(judge['code'] != 'Y', 'Unresolved pathway requires prior agreement on eligibility')
    tag = (judge or left)['code']
    return dict(
        file_id=key,
        first=a,
        second=c,
        difference='none' if a == c else ('reason or pathway' if same else 'eligibility'),
        adjudication=judge['code'] if judge else '',
        code=tag,
        decision=ref.decision(tag),
        pathway=CODE_PATH.get(tag, ''),
        basis=ref.LABELS[tag],
        first_lines=cited(left),
        second_lines=cited(right),
        adjudication_lines=cited(judge),
    )


def original(panel):
    reviews = defaultdict(dict)
    for v in panel['votes']:
        reviews[v['report_id']][v['reviewer']] = v
    prior = {}
    for item in panel['panel']:
        key = item['report_id']
        r = reviews[key]
        answer = resolve(key, r['AI-L1'], r['AI-L2'], r.get('AI-L3'))
        require(
            answer['code'] == item['reason'][0]
            and answer['decision'] == (item['resolution'] or item['vote_a']),
            'Reused pair differs from original file',
        )
        prior[key] = answer
    return prior


def validate_vote(row, file, start, end, locations):
    key = file['report_id']
    label = file['batch']
    require(
        row['report_id'] == key and row['reviewer'] in {f'AI-{label}{seat}' for seat in 'ABJ'},
        'Wrong batch or reader',
    )
    require(
        row['sha256'] == file['passage_sha256'] and start <= ref.read_time(row['submitted_utc']) <= end,
        'Wrong evidence or vote date',
    )
    total = int(file['line_count'])
    ref.pointers(row['lines'], total)
    if ref.decision(row['code']) == 'eligible':
        ref.pointers(row['repeat_lines'], total)
        require(file['material'] == 'abstract', 'Check any positive reading without an abstract')
        ref.check_positive(row, locations)
    else:
        require(not row['repeat_lines'], 'Unexpected repeat citations')
    require(
        file['material'] != 'none' or row['code'] == 'U',
        'Empty file does not support a positive or negative finding',
    )


def reconcile(state, votes, end):
    files = state['files']
    start = ref.read_time(state['assignment']['assigned_utc'])
    locations = ref.evidence_locations(state['lines'])
    groups = defaultdict(dict)
    for v in votes:
        key = v['report_id']
        require(key in files and v['reviewer'] not in groups[key], 'Unknown or repeated reading')
        validate_vote(v, files[key], start, end, locations[key])
        groups[key][v['reviewer']] = v
    require(files.keys() == groups.keys(), 'Unreviewed reading files')
    outcomes = {}
    totals = []
    for batch, entries in sorted(state['batches'].items()):
        seats = [f'AI-{batch}{t}' for t in 'ABJ']
        diff = []
        times = []
        for k in entries:
            refs = groups[k]
            require(set(seats[:2]) <= refs.keys(), 'Missing a paired reading')
            outcomes[k] = resolve(k, refs[seats[0]], refs[seats[1]], refs.get(seats[2]))
            if outcomes[k]['difference'] != 'none':
                diff.append(k)
            times.extend(r['submitted_utc'] for r in refs.values())
        for who in seats:
            expected = sources.order(who.removeprefix('AI-'), diff if who == seats[2] else entries)
            require(
                all(groups[key][who]['position'] == str(pos) for pos, key in enumerate(expected, 1)),
                'Inconsistent reading order',
            )
        if diff:
            require(
                min(ref.read_time(groups[k][seats[2]]['submitted_utc']) for k in diff)
                >= max(ref.read_time(groups[k][who]['submitted_utc']) for k in entries for who in seats[:2]),
                'Batch adjudicated before all paired readings',
            )
        eligibility = sum(outcomes[k]['difference'] == 'eligibility' for k in diff)
        totals.append(
            dict(
                batch=batch,
                first=seats[0],
                second=seats[1],
                judge=seats[2] if diff else '',
                files=len(entries),
                eligibility_differences=eligibility,
                reason_differences=len(diff) - eligibility,
                readings=len(times),
                first_reading=min(times, key=ref.read_time),
                last_reading=max(times, key=ref.read_time),
            )
        )
    require(
        sum(x['readings'] for x in totals) == len(votes) and outcomes.keys() == files.keys(),
        'Reading totals disagree',
    )
    return outcomes, totals


def frozen(state, folder=BASE):
    lock = json.loads((folder / 'freeze.json').read_text(encoding='utf-8'))
    require(
        lock['assignment_sha256'] == sha(sources.BASE / 'assignment.json')
        and lock['guidance_sha256'] == {p: sha(ROOT / p) for p in GUIDANCE}
        and lock['readings_sha256'] == sha(folder / 'readings.csv'),
        'Changed supplemental guidance, roster or readings',
    )
    votes = b.rows(folder / 'readings.csv', ref.READINGS)
    require(
        lock['pairs'] == len(state['files']) and lock['readings'] == len(votes),
        'Incomplete supplement freeze',
    )
    return reconcile(state, votes, ref.read_time(lock['frozen_utc']))


def signed_codes(row):
    return {code for code in (row['first'], row['second'], row['adjudication']) if code}


def usable(item, opinion):
    if item['publication_status'] == 'suspended':
        return 'suspend reuse'
    if item['publication_status'] == 'notice':
        return 'notice record'
    if item['category'] == 'main':
        return 'earlier review'
    if opinion['decision'] == 'eligible':
        return 'bibliographic support'
    return 'uncertain' if opinion['decision'] == 'unclear' else 'excluded'


def register(folder=BASE):
    """The initial directory is immutable. For each subsequent edition append to its predecessor."""
    original = BASE / 'addresses.csv'
    require(sha(original) == ORIGINAL_ADDRESSES, 'Original supplementary directory changed')
    previous = b.rows(original, ADDRESSES)
    if folder == BASE:
        return previous

    def version(directory):
        date, n = directory.parent.name.rsplit('.', 1)
        return date, int(n)

    editions = [
        file.parent
        for file in folder.parent.parent.glob('*/supplementary/addresses.csv')
        if version(BASE) < version(file.parent) <= version(folder)
    ]
    require(folder in editions, 'Missing later supplementary edition')
    for directory in sorted(editions, key=version):
        saved = b.rows(directory / 'addresses.csv', ADDRESSES)
        require(saved[: len(previous)] == previous, 'Changed previous supplementary addresses')
        previous = saved
    return previous


def allocate(d, rows, existing=None):
    """Preserve all earlier assignments, even if a paper is subsequently withdrawn or set aside."""
    if existing is None:
        existing = register()
    used = {r['polis_id'] for r in d['record_index']}
    directory = []
    saved = {}
    for record in existing:
        pid = record['polis_id']
        publication = record['pmid'] or record['doi']
        require(
            len(pid) == 5
            and pid.startswith('P')
            and pid[1:].isascii()
            and pid[1:].isdigit()
            and int(pid[1:]) >= 744
            and pid not in used
            and publication
            and publication not in saved,
            'Invalid or reused supplementary address',
        )
        saved[publication] = record
        used.add(pid)
        directory.append(record)
    high = max(int(k[1:]) for k in used)
    direct = registry.direct(d)
    active = set()
    for row in sorted(rows, key=lambda r: r['file_id']):
        publication = row['pmid'] or row['doi']
        prior = saved.get(publication)
        row['reserved_id'] = row['polis_id'] = ''
        if prior:
            require(
                all(prior[k] == row[k] for k in ('pmid', 'doi', 'file_id')),
                'Reconcile changed publication keys before updating the address list',
            )
        if row['use'] != 'bibliographic support':
            row['reserved_id'] = prior['polis_id'] if prior else ''
            continue
        require(
            publication
            and publication not in active
            and not row['main_ids']
            and row['category'] != 'main'
            and not direct.get(('PubMed', row['pmid']))
            and not direct.get(('DOI', row['doi'])),
            'Ambiguous publication address',
        )
        active.add(publication)
        if prior:
            row['polis_id'] = prior['polis_id']
        else:
            high += 1
            require(high <= 9999, 'Publication address range exhausted')
            row['polis_id'] = f'P{high:04d}'
            directory.append({name: row[name] for name in ADDRESSES})
    return directory


def trial_index(d, rows, mentions):
    """Trial mentions flag possible overlap. Never map study membership on this basis."""
    refs = defaultdict(set)
    for trial in d['registrations']:
        if trial['relationship'] == 'Linked':
            refs[trial['identifier']].add(trial['polis_id'])
    for original in d['assessments']:
        if (
            original['active'] == 'yes'
            and original['outcome'] == 'include'
            and original['publication_check'] not in INVALID
        ):
            identifiers = registry.registration_ids(original)
            if original['database'] == 'PubMed':
                identifiers.update(mentions.get(original['identifier'], []))
            for code in identifiers:
                refs[code].update(original['study_ids'])
    # Use all mentions on supported publications in both directions. A possible link is never a
    # curated registry assignment. Keep index mentions separate from earlier extracted registrations.
    for row in rows:
        if row['publication_status'] in INVALID:
            continue
        addresses = (
            {row['polis_id']}
            if row['polis_id']
            else (set(row['main_ids']) if row['main_status'] == 'include' else set())
        )
        for code in row['registries']:
            refs[code].update(addresses)
    return refs


def trial_links(d, rows, mentions=None):
    refs = trial_index(d, rows, mentions or {})
    for row in rows:
        found = set().union(*(refs[k] for k in row['registries']))
        row['possible_links'] = sorted(found - {row['polis_id']} - set(row['main_ids']))


def abstract_status(state, folder=BASE):
    unavailable = indexed(
        b.rows(folder / 'abstract-unavailable.csv', ('pmid', 'report_id', 'response_sha256')), 'pmid'
    )
    records = state['records']
    require(unavailable.keys() <= records.keys(), 'Unknown abstract source')
    seen = set()
    result = {}
    for file in state['files'].values():
        key = file['pmid']
        if key not in records:
            continue
        require(key not in seen, 'Duplicate abstract evidence')
        seen.add(key)
        if key in unavailable:
            note = unavailable[key]
            require(
                note['report_id'] == file['report_id']
                and note['response_sha256'] == records[key]['response_sha256']
                and file['material'] != 'abstract',
                'Inconsistent source abstract',
            )
            result[key] = 'no source abstract'
        else:
            result[key] = 'excerpt selected' if file['material'] == 'abstract' else 'no sentence selected'
    require(seen == records.keys(), 'Missing source abstract classification')
    return result


def combine(d, state, answers, folder=BASE, existing=None):
    available = abstract_status(state, folder)
    info = state['integrity']
    pub = state['reference']
    saved = original(pub)
    main_effects = sources.status.strongest(d['publication_effects'])
    by_key = {screening.record_key(r): r for r in d['assessments']}
    links = defaultdict(set)
    versions = defaultdict(set)
    for r in info['links']:
        links[r['pmid']].add(r['relationship'] + ' ' + r['other_pmid'])
        if r['relationship'] in (
            'UpdateOf',
            'UpdateIn',
            'RepublishedIn',
            'RepublishedFrom',
            'CorrectedandRepublishedFrom',
            'CorrectedandRepublishedIn',
        ):
            versions[r['pmid']].add(r['other_pmid'])
            versions[r['other_pmid']].add(r['pmid'])
        if r['relationship'].endswith(('Of', 'For')):
            links[r['other_pmid']].add('incoming ' + r['relationship'] + ' ' + r['pmid'])
    for r in info['unlinked']:
        links[r['pmid']].add(r['relationship'] + ' at position ' + r['position'] + ' without a linked PMID')
    for r in info['claims']:
        links[r['pmid']].add(r['classification'])
    rows = []
    for key, item in sorted(state['items'].items()):
        ext = saved.get(item['reference'])
        prior = EARLIER.get(item['main_status'], '')
        if item['main_status'] in ('unreviewed', 'one_review', 'conflict', 'later'):
            prior = 'pending'
        first = {k: '' for k in OPINIONS}
        if item['category'] == 'pair':
            require(not ext and not prior, 'A new reading would replace an earlier decision')
            first = answers[item['report_id']]
        elif ext:
            first = ext
            item = {**item, 'material': pub['files'][item['reference']]['material']}
        actual = by_key.get((item['database'], item['identifier']), {})
        previous = main_effects.get(item['pmid'], {}) if item['category'] == 'main' else {}
        comparison = ''
        if prior and ext:
            comparison = (
                'not comparable'
                if prior in ('unavailable', 'pending')
                else 'agreement'
                if first['decision'] == prior
                else 'different decisions'
            )
        earlier = pub['articles'].get(item['reference'], {})
        mentions = set(
            sources.tokens(earlier.get('registries', ''))
            + sources.tokens(state['records'].get(key, {}).get('registries', ''))
            + info['mentions'].get(item['pmid'], [])
        )
        extracted = set(sources.tokens(actual.get('registrations', '')))
        require(bool(prior) == (item['category'] == 'main'), 'Incorrect primary decision provenance')
        rows.append(
            {
                **item,
                **first,
                'abstract_evidence': available.get(item['pmid'], ''),
                'use': usable(item, first),
                'prior_decision': prior,
                'comparison': comparison,
                'main_ids': actual.get('study_ids', []),
                'polis_id': '',
                'registries': sorted(mentions | extracted),
                'publication_registries': sorted(mentions),
                'assessment_registrations': sorted(extracted),
                'possible_links': [],
                'related_notices': sorted(links[item['pmid']]),
                'other_versions': sorted(versions[item['pmid']]),
                'notice_pmid': previous.get('notice_pmid', ''),
                'notice_position': previous.get('position', ''),
                'notice_url': previous.get('url', ''),
                'notice_effect': previous.get('effect', ''),
                'notice_action': previous.get('action', ''),
            }
        )
    allocate(d, rows, existing)
    trial_links(d, rows, info['mentions'])
    return rows


def address_book(d, rows):
    coverage = defaultdict(dict)
    for article in d['assessments']:
        if article['database'] == 'PubMed' and article['active'] == 'yes':
            for pid in article['study_ids']:
                coverage[pid][article['identifier']] = article['publication_check']
    output = []
    for r in d['record_index']:
        statuses = coverage[r['polis_id']]
        ordered = sorted(statuses, key=int)
        output.append(
            dict(
                **{k: r[k] for k in registry.INDEX[:-1]},
                address_status=r['status'],
                review='main',
                publication_id='',
                report_decision='',
                publication_status=sorted(set(statuses.values())) or ['outside PubMed check'],
                flagged_publications=[
                    key + ' ' + statuses[key] for key in ordered if statuses[key] != 'no listed flag'
                ],
                suspended_pmids=[key for key in ordered if statuses[key] == 'suspended'],
            )
        )
    for r in rows:
        if not (r['polis_id'] or r['reserved_id']):
            continue
        citation = ('PMID ' + r['pmid']) if r['pmid'] else 'DOI ' + r['doi']
        output.append(
            dict(
                polis_id=r['polis_id'] or r['reserved_id'],
                type='individual publication',
                name=citation + ' · ' + r['year'],
                url=r['url'],
                source_records=1,
                included='',
                unclear='',
                unavailable='',
                excluded='',
                address_status='provisional' if r['polis_id'] else 'reserved',
                review='supplementary',
                publication_id=r['file_id'],
                report_decision=r['decision'],
                publication_status=r['publication_status'],
                flagged_publications=[r['pmid'] + ' ' + r['publication_status']]
                if r['pmid'] and r['publication_status'] != 'no listed flag'
                else [],
                suspended_pmids=[r['pmid']] if r['publication_status'] == 'suspended' else [],
            )
        )
    all_keys = indexed(output, 'polis_id')
    require(
        all(set(r['possible_links']) <= all_keys.keys() for r in rows),
        'Unknown trial reference in new reading set',
    )
    return sorted(output, key=lambda r: r['polis_id'])


def annotate_notices(rows, state, folder):
    # Restrict these assessments to supported reports outside the earlier ledger.
    selected = {
        r['pmid'] for r in rows if r['decision'] == 'eligible' and r['category'] != 'main' and r['pmid']
    }
    info = state['integrity']
    notices = sources.status.load_effects(
        folder,
        selected,
        info['links'],
        info['labels'],
        info['unlinked'],
        supplement=sources.status.EXPANDED / 'additional-effects.csv',
    )
    annotations = sources.status.strongest(notices)
    require(
        set(annotations)
        == {
            r['pmid']
            for r in rows
            if r['pmid'] in selected and r['publication_status'] in ('check correction', 'suspended')
        },
        'Unassessed publication alert',
    )
    for r in rows:
        info = annotations.get(r['pmid'])
        if info:
            require(
                (r['publication_status'] == 'suspended') == (info['effect'] == 'suspend'),
                'Incorrect suspension',
            )
            r.update(
                notice_pmid=info['notice_pmid'],
                notice_position=info.get('position', ''),
                notice_url=info['url'],
                notice_effect=info['effect'],
                notice_action=info['action'],
            )
    return annotations


def published(d, state, folder=BASE):
    answers, totals = frozen(state, folder)
    directory = register(folder)
    rows = combine(d, state, answers, folder, directory)
    annotate_notices(rows, state, folder)
    expected = [
        dict(polis_id=r['polis_id'] or r['reserved_id'], pmid=r['pmid'], doi=r['doi'], file_id=r['file_id'])
        for r in rows
        if r['polis_id'] or r['reserved_id']
    ]
    require(
        sorted(expected, key=lambda r: r['polis_id']) == directory,
        'Changed supplementary addresses',
    )
    return rows, totals


def agreement(title, rows):
    from ai_screen import kappa

    pairs = [(ref.decision(r['first']), ref.decision(r['second'])) for r in rows]
    same = sum(x == y for x, y in pairs)
    exact = sum(r['first'] == r['second'] for r in rows)
    score = kappa(pairs)
    return [
        title,
        len(rows),
        exact,
        same,
        len(rows) - same,
        same - exact,
        '—' if score is None else f'{score:.3f}',
    ]


def profile(label, rows):
    categories = Counter(r['decision'] for r in rows)
    pathways = Counter(r['code'] for r in rows)
    eligible = [r for r in rows if r['decision'] == 'eligible']
    return [
        label,
        len(rows),
        categories['exclude'],
        categories['unclear'],
        len(eligible),
        pathways['I'],
        pathways['B'],
        pathways['V'],
        pathways['Y'],
        sum(bool(r['polis_id']) for r in rows),
    ]


def paired_summary(rows):
    answers = Counter((ref.decision(r['first']), ref.decision(r['second'])) for r in rows)
    return [[a, *[answers[a, b] for b in STATUS]] for a in STATUS]


def discordance(earlier):
    outcomes = Counter((r['main_status'], r['decision']) for r in earlier if r['file_id'])
    labels = list(EARLIER) + sorted({r['main_status'] for r in earlier} - set(EARLIER))
    return [[label, *[outcomes[label, x] for x in STATUS]] for label in labels]


def circumstances(rows):
    for name, group in sources.strata(rows):
        yield profile(name, group)
    for level, description in sources.MATERIAL.items():
        yield profile(description, [r for r in rows if r['material'] == level])


def linked_paper(row):
    return f'[{row["pmid"] or row["doi"]}]({row["url"]})'


def phase_summary(phases, prefix=''):
    cases = [r for r in phases if r['additional_support']]
    if not cases:
        return ''
    designs = {
        'I': 'controlled infection',
        'B': 'vaccination followed by infection',
        'V': 'vaccination alone',
        'O': 'outside scope',
        'U': 'uncertain design',
    }
    decisions = []
    for row in sorted(cases, key=lambda r: r['study_ids']):
        key = ', '.join(row['study_ids']) or row['case_id']
        label = 'supported' if row['additional_support'] == 'yes' else 'set aside'
        decisions.append(f'[{key}]({row["url"]}) ({designs[row["design"]]}, {label})')
    return (
        f'The [later phase review]({prefix}phase-review.md) assessed '
        + ' and '.join(decisions)
        + '. These reports remain separate from the main selection.'
    )


def report(rows, totals, phases=()):
    decisions = [r for r in rows if r['category'] != 'main']
    prior = [r for r in rows if r['category'] == 'main']
    panel = [r for r in rows if r['category'] == 'panel']
    paired = [r for r in rows if r['category'] == 'pair']
    positive = [r for r in decisions if r['decision'] == 'eligible']
    added = [r for r in rows if r['polis_id']]
    overlap = [r for r in prior if r['file_id']]
    review = [r for r in overlap if r['decision'] == 'eligible' and r['main_status'] != 'include']
    uncertain = sum(r['decision'] == 'unclear' for r in decisions)
    excluded = sum(r['decision'] == 'exclude' for r in decisions)
    stage = Counter(r['stage'] for r in prior)
    rate = Counter(r['difference'] for r in paired)
    total = sum(r['readings'] for r in totals)
    require(
        len(decisions) == len(panel) + len(paired) == len(positive) + excluded + uncertain
        and len(rows) == len(decisions) + len(prior),
        'Review flow does not reconcile',
    )
    require(
        total == 2 * len(paired) + rate['eligibility'] + rate['reason or pathway'], 'Reading total mismatch'
    )
    counts = Counter(r['publication_status'] for r in added)
    coverage = Counter(r['abstract_evidence'] for r in paired if r['abstract_evidence'])
    text = Counter(r['material'] for r in paired if r['abstract_evidence'])
    comparable = sum(r['comparison'] != 'not comparable' for r in overlap)
    heads = [
        'Group',
        'Publications',
        'Excluded',
        'Unclear',
        'Eligible',
        'Infection',
        'Sequential',
        'Vaccine',
        'Unresolved pathway',
        'New IDs',
    ]
    folder = '../data/review/history/2026-12-26.21/supplementary'
    original = '../data/review/history/2026-12-26.18/reference'
    content = [
        GENERATED + '# What the additional literature screen found',
        '[Additional reports with support](additional-inclusions.csv) · [All publication decisions](additional-screening.csv) · [Cross-checks](additional-comparison.csv) · [Every POLIS address](all-records.csv)',
        f'**{len(added):,} additional publications have bibliographic evidence of eligibility after publication holds.** '
        'They have provisional report addresses. Evidence from a selected abstract does not establish the quality of a whole study, the number of participants or a usable data release. Do not combine these counts with the [stricter main set](confirmation.md).',
        f'The [additional identification routes](additional-sources.md) produced {len(rows):,} unique publications and journal versions. '
        f'Of these, {len(prior):,} were already in the main ledger, including {stage["screen"]:,} earlier title or summary screens and {stage["full"]:,} full-stage reviews. Earlier evidence was unavailable for {sum(r["main_status"] == "unavailable" for r in prior):,}. '
        f'The remaining {len(decisions):,} comprise {len(panel):,} prior external reading pairs and {len(paired):,} new pairs. Each paper enters only one group.',
        f'The bibliographic readings found {len(positive):,} eligible, {excluded:,} excluded and {uncertain:,} unclear reports outside the main ledger. '
        f'The publication check withheld {len(positive) - len(added):,} of the eligible reports. '
        f'For the new addresses the publication check found {counts["check correction"]:,} correction flags, {counts["check version"]:,} version flags and {counts["outside PubMed check"]:,} outside its coverage. '
        'Review the [flagged records](additional-alerts.csv) before using them. The absence of a flag cannot establish validity.',
        phase_summary(phases),
        '## Evidence outside the original ledger',
        'Infection means controlled infection. Sequential means vaccination followed by controlled infection. Vaccine means trial-assigned vaccination. The pathway count describes the reported design. A sequential reading can reflect repeated observations during only one phase.',
        table(
            heads, [profile('New pairs', paired), profile('Reused pairs', panel), *circumstances(decisions)]
        ),
        'Rows for era, retrieval and text availability show the same publications from different perspectives. The last column applies the notice check. The original retrieval result of [7 out of 73](reference-coverage.md) is unchanged. The expanded searches were designed after the gaps were known.',
        f'The {sum(coverage.values()):,} new PubMed files outside the reference bibliography included '
        f'{text["abstract"]:,} abstract excerpts, {text["title"]:,} titles without excerpts, '
        f'{text["type"]:,} with publication type only and {text["none"]:,} without usable text. '
        f'For [{coverage["no source abstract"]:,} records]({folder}/abstract-unavailable.csv) PubMed supplied no abstract. '
        f'For another {coverage["no sentence selected"]:,}, the selector retained no abstract sentence. '
        'An unclear reading can reflect this loss of information.',
        '## Publication holds and corrections',
        f'One AI reviewer checked the [notice evidence]({folder}/impact.csv) and [notices without linked PMIDs](../data/review/history/2026-12-26.22/publication-check/additional-effects.csv) for eligible reports outside the main ledger. The codes record the eligibility readings before any publication hold. A correction may change interpretation without changing assignment or follow-up.',
        table(
            ['Publication', 'POLIS ID', 'Notice', 'Scope', 'Action'],
            [
                [
                    linked_paper(r),
                    r['polis_id'] or 'withheld',
                    f'[{sources.status.notice_name(dict(r, position=r["notice_position"]))}]({r["notice_url"]})',
                    r['notice_effect'],
                    r['notice_action'],
                ]
                for r in positive
                if r['notice_effect']
            ],
        ),
        'The following links identify journal versions. Count these as related reports when assessing overlap. Other common cohorts can go unrecognized.',
        table(
            ['Publication', 'POLIS ID', 'Other versions'],
            [
                [
                    linked_paper(r),
                    r['polis_id'] or 'withheld',
                    ', '.join(
                        f'[{key}](https://pubmed.ncbi.nlm.nih.gov/{key}/)' for key in r['other_versions']
                    ),
                ]
                for r in positive
                if r['other_versions']
            ],
        ),
        '## Why reports were included, excluded or left open',
        table(
            ['Code', 'Interpretation', 'New pairs', 'Reused pairs'],
            [
                [k, v, sum(r['code'] == k for r in paired), sum(r['code'] == k for r in panel)]
                for k, v in ref.LABELS.items()
            ],
        ),
        '## Agreement before adjudication',
        f'The two agents used the same limited evidence in different orders. There were {len(totals)} pairs of sessions. A third session per batch reviewed each code difference. '
        f'There were {rate["eligibility"] + rate["reason or pathway"]:,} new adjudications and {total:,} new readings including the initial pairs. '
        'The eligibility classes are eligible, exclude and unclear. Cohen’s κ uses those three classes. The agents share a model family. Agreement cannot detect a shared misconception or prove eligibility.',
        table(
            ['Group', 'Pairs', 'Exact code', 'Same class', 'Class difference', 'Other difference', 'κ'],
            [
                agreement('New', paired),
                agreement('Reused', panel),
                *[agreement(name, group) for name, group in sources.strata(paired) if name in b.ERAS],
            ],
        ),
        '### New independent pairs before discussion',
        table(['First reader versus second', *STATUS], paired_summary(paired)),
        f'[Batch totals](additional-batches.csv) · [All new readings]({folder}/readings.csv) · [Original external readings]({original}/readings.csv) · [Assignment and methods](../docs/additional-records.md) · [Codes](../docs/reference-reading.md)',
        '## Earlier decisions on the same publications',
        f'Of {len(prior):,} matches to the main ledger, {len(overlap)} also had locked external readings. Of these, {comparable} had a decision to compare and {len(overlap) - comparable} lacked one. Different material, different access and different decision instructions limit this comparison. An unavailable original record has no eligibility decision to compare. Neither reading replaces the other.',
        table(['Earlier main decision versus external', *STATUS], discordance(overlap)),
        f'For {len(review)} records the external reading was eligible and the main decision was something other than inclusion. The [phase protocol](../docs/challenge-phases.md) specifies how to check controlled infection evidence. '
        'The table uses publication identity. A match to a publication cannot by itself confirm its relationship to a study.',
        table(
            ['Publication', 'Earlier main decision', 'External file', 'Design', 'Earlier POLIS references'],
            [
                [
                    linked_paper(r),
                    r['main_status'],
                    r['file_id'],
                    r['pathway'],
                    ', '.join(r['main_ids']) or '—',
                ]
                for r in review
            ],
        ),
        '## Interpreting the new addresses',
        f'{sum(bool(r["registries"]) for r in added)} additional reports cite at least one trial identifier. '
        f'{sum(bool(r["possible_links"]) for r in added)} have a candidate link to another address through a shared trial reference. '
        'The [PMID crosswalk](../data/review/history/2026-12-26.22/publication-check/registries.csv) includes possible registry identifiers in titles, abstracts or indexed data links. These signals can connect unrelated subgroups. They cannot establish independent cohorts or common participants. Missing references can conceal shared enrollment.',
        'Keep the [original study index](record-index.csv), [assignment history](additional-sources.md), [publication notices](publication-status.md) and [screening history](review-progress.md) with this supplement. The added findings do not change the earlier flow or the host files.',
    ]
    return '\n\n'.join(content) + '\n'


def display(rows):
    eligible = sorted((r for r in rows if r['polis_id']), key=lambda r: r['polis_id'])
    overlap = [r for r in rows if r['category'] == 'main' and r['file_id']]
    return {
        field: [{k: r[k] for k in SCREEN} for r in group]
        for field, group in (('additional_publications', eligible), ('additional_comparison', overlap))
    }


def products(d, rows, totals):
    visible = display(rows)
    flags = [r for r in rows if r['publication_status'] != 'no listed flag']
    return {
        'catalog/additional-screening.csv': screening.as_csv(SCREEN, rows),
        'catalog/additional-inclusions.csv': screening.as_csv(SCREEN, visible['additional_publications']),
        'catalog/additional-comparison.csv': screening.as_csv(SCREEN, visible['additional_comparison']),
        'catalog/additional-alerts.csv': screening.as_csv(SCREEN, flags),
        'catalog/additional-batches.csv': screening.as_csv(BATCH, totals),
        'catalog/all-records.csv': screening.as_csv(BOOK, address_book(d, rows)),
        'catalog/additional-review.md': report(rows, totals, d.get('phase_review', ())),
    }
