"""Verify the second external panel without consulting any search results or screening votes."""

from collections import Counter, defaultdict
from datetime import date
import re

from active_search import BASE, PANEL, digest, document, verify_plan
import benchmark as b
from catalog import DATA, indexed, public_url, read_table, require
import reference_review as rr
import reference_sources as sources

FRAMES = ('I', 'V', 'B')
READERS = ('Q1', 'Q2', 'Q3')
ASSIGNMENT_DIGEST = '42c44110dc7022ccb16a733d35542e37ef24b4989bb156d1a6c562016e7dbaa0'
FREEZE_DIGEST = 'd3153e7e396c6b6a4c246ed929dc22f1836e0b253c4b6545bf1824b39ee0a6a3'
IDENTITY_DIGEST = 'ec01607558b5422d2fcd8716f61f308f236e49e40a74a2725f0e8bafbf46a35d'
LIMIT = 220
ARTICLES = (
    'report_id',
    'year',
    *rr.EVIDENCE,
    'selected_fields_sha256',
    'rank_i',
    'rank_v',
    'rank_b',
    'selected',
    'family_id',
    'development',
)
REVIEWERS = ('code', 'provider', 'model', 'role', 'instructions')
REGISTRATIONS = ('source_id', 'registration', 'results', 'derived')
ASSIGNMENT = (
    'strategy-lock.json',
    'plan.json',
    'sources.csv',
    'occurrences.csv',
    'articles.csv',
    'development.csv',
    'files.csv',
    'lines.csv',
    'reviewers.csv',
    'registrations.csv',
    'registry.json',
)
DECISIONS = ('assignment.json', 'readings.csv', 'panel.csv')


def prior_records():
    """The entire first pool is exposed, even reports that were never assigned a reader."""
    lock = document(rr.BASE / 'freeze.json')
    for name in ('earlier.csv', 'articles.csv'):
        require(digest(rr.BASE / name) == lock['inputs'][name], 'Prior publication pool changed')
    prior = b.rows(rr.BASE / 'earlier.csv', rr.EARLIER)
    for item in b.rows(rr.BASE / 'articles.csv', rr.ARTICLES):
        prior.append(
            dict(
                pmid=item['pmid'],
                doi=item['doi'],
                registries=item['registries'],
                exposure='First external pool ' + item['report_id'],
            )
        )
    require(
        b.development_identifiers() <= set().union(*(b.identifiers(r) for r in prior)),
        'Missing known development items',
    )
    return prior


def draw(articles, occurrences):
    """Compute transitive exposure on the whole frame, before ranking or evidence review."""
    trials = {
        r['identifier']
        for r in read_table(DATA / 'review/registrations.csv')
        if r['relationship'] == 'Linked'
    }
    families, prior = sources.families(articles, occurrences, prior_records(), trials)
    seen = {r['family_id'] for r in prior}
    exclude = {k for k, family in families.items() if family in seen}
    ranks, selection = sources.sampling_keys(
        articles, occurrences, frames=FRAMES, exclude=exclude, salt='POLIS-reference-2', limit=LIMIT
    )
    attributes = {}
    for key, family in families.items():
        attributes[key] = {
            **{'rank_' + f.lower(): str(ranks.get(key, {}).get(f, '')) for f in FRAMES},
            'selected': 'yes' if key in selection else 'no',
            'family_id': family,
            'development': 'yes' if key in exclude else 'no',
        }
    return attributes, prior


def verify_registry(folder, occurrences, assigned):
    """Keep the zero-publication registrations visible without counting them as papers."""
    series = document(folder / 'registry.json')
    registrations = indexed(b.rows(folder / 'registrations.csv', REGISTRATIONS), 'registration')
    require(
        len(registrations) == series['total']
        and rr.sha(series['raw_response_sha256'])
        and rr.read_time(series['utc']) <= assigned
        and public_url(series['api'])
        and series['api'].startswith('https://clinicaltrials.gov/api/')
        and all(
            r['source_id'] == 'I10' and re.fullmatch('NCT[0-9]{8}', k) for k, r in registrations.items()
        ),
        'Registry source metadata changed',
    )
    counts = Counter()
    for entry in occurrences:
        if entry['source_id'] != 'I10':
            continue
        key = entry['study_block']
        kind = entry['locator'].split()[-1]
        require(
            key in registrations
            and entry['locator'].startswith(key + ' ')
            and kind in ('RESULT', 'DERIVED'),
            'Untraceable linked publication',
        )
        counts[key, kind] += 1
    require(
        all(
            r['results'] == str(counts[k, 'RESULT']) and r['derived'] == str(counts[k, 'DERIVED'])
            for k, r in registrations.items()
        ),
        'Registry publication count changed',
    )
    return registrations


def verify_register(folder, assigned):
    articles = indexed(b.rows(folder / 'articles.csv', ARTICLES), 'report_id')
    occurrences = b.rows(folder / 'occurrences.csv', rr.OCCURRENCES)
    reviews = b.rows(folder / 'sources.csv', rr.SOURCES)
    older = {r['url'] for r in b.rows(rr.BASE / 'sources.csv', rr.SOURCES)}
    require(
        {r['source_id'][0] for r in reviews} == set(FRAMES) and all(r['url'] not in older for r in reviews),
        'Missing frame or reused source list',
    )
    rr.validate_occurrences(reviews, occurrences, articles, source_pattern='[IVB](?:0[1-9]|10)')
    verify_registry(folder, occurrences, assigned)
    rr.verify_citations(articles.values(), assigned)
    attributes, prior = draw(articles, occurrences)
    require(prior == b.rows(folder / 'development.csv', b.DEVELOPMENT), 'Development register changed')
    for key, row in articles.items():
        require(
            rr.sha(row['selected_fields_sha256'])
            and all(row[name] == v for name, v in attributes[key].items()),
            'Publication rank, family or exposure changed',
        )
    return articles, occurrences, reviews


def hashes(folder, names):
    return {name: digest(folder / name) for name in names}


def verify_assignment(folder=PANEL):
    strategy, plan = verify_plan()
    assignment = document(folder / 'assignment.json')
    assigned = rr.read_time(assignment['assigned_utc'])
    require(
        assignment['inputs'] == hashes(folder, ASSIGNMENT)
        and document(folder / 'strategy-lock.json') == strategy
        and document(folder / 'plan.json') == plan
        and rr.read_time(strategy['planned_utc']) <= rr.read_time(assignment['sources_utc']) <= assigned,
        'Sampling instructions or assignment changed',
    )
    reviewers = indexed(b.rows(folder / 'reviewers.csv', REVIEWERS), 'code')
    expected = {f'AI-S{f}2': 'source selection' for f in FRAMES}
    expected.update({'AI-Q1': 'reader', 'AI-Q2': 'reader', 'AI-Q3': 'adjudicator'})
    require(
        {k: r['role'] for k, r in reviewers.items()} == expected
        and all(
            r['provider'] and r['model'] and r['instructions'] in strategy['inputs']
            for r in reviewers.values()
        ),
        'Reviewer assignments changed',
    )
    articles, occurrences, reviews = verify_register(folder, assigned)
    files = indexed(b.rows(folder / 'files.csv', rr.FILES), 'report_id')
    lines = b.rows(folder / 'lines.csv', rr.POINTERS)
    require(
        files.keys() == {k for k, r in articles.items() if r['selected'] == 'yes'},
        'Review packets differ from the draw',
    )
    rr.verify_material(files, lines, assigned)
    require(
        digest(folder / 'assignment.json') == ASSIGNMENT_DIGEST, 'Assignment differs from original lock'
    )
    return dict(
        articles=articles,
        occurrences=occurrences,
        sources=reviews,
        files=files,
        lines=lines,
        assigned=assigned,
        plan=plan,
    )


def reconcile(data, votes):
    panel = rr.reconcile(
        data['articles'], data['occurrences'], data['files'], votes, data['assigned'], readers=READERS
    )
    locations = rr.evidence_locations(data['lines'])
    for row in votes:
        if rr.decision(row['code']) == 'eligible':
            rr.check_positive(row, locations[row['report_id']])
    return panel


def verify(folder=PANEL):
    data = verify_assignment(folder)
    lock = document(folder / 'freeze.json')
    stop = rr.read_time(lock['locked_utc'])
    require(
        lock['inputs'] == hashes(folder, DECISIONS)
        and lock['edition'] == BASE.name
        and lock['reference_digest'] == b.fingerprint(folder)
        and data['assigned'] <= stop,
        'Frozen external panel changed',
    )
    votes = b.rows(folder / 'readings.csv', rr.READINGS)
    require(all(rr.read_time(v['submitted_utc']) <= stop for v in votes), 'Reading after freeze')
    panel = reconcile(data, votes)
    require(panel == b.rows(folder / 'panel.csv', b.PANEL), 'Panel differs from masked readings')
    plan, eligible, excluded = b.check_plan(folder)
    require(
        plan == data['plan'] and 'development family' not in excluded.values(),
        'Development material entered the reading sample',
    )
    cutoff = date.fromisoformat(plan['index_cutoff'])
    require(
        all(rr.read_time(x['captured_utc']).date() <= cutoff for x in data['articles'].values()),
        'Bibliographic lookup after search date',
    )
    require(digest(folder / 'freeze.json') == FREEZE_DIGEST, 'Decisions differ from the original freeze')
    return dict(**data, lock=lock, votes=votes, panel=panel, eligible=eligible, excluded=excluded)


def identity_check(articles, path=BASE / 'diagnostics/identity.json'):
    """Post-score identity checks never supply hits or modify the original assignment."""
    require(digest(path) == IDENTITY_DIGEST, 'Changed identity check')
    audit = document(path)
    require(audit['assignment_sha256'] == ASSIGNMENT_DIGEST, 'Different identity check assignment')
    linked = {key for receipt in audit['europe_pmc'] for key in receipt['reports']}
    require(
        linked == {k for k, row in articles.items() if row['alias_check'].startswith('Europe PMC')},
        'Incomplete Europe PMC aliases',
    )
    for row in audit['additional_registrations']:
        source = articles[row['report_id']]
        require(
            row['pmid'] == source['pmid']
            and row['response_sha256'] == source['response_sha256']
            and sources.EUROPEAN.fullmatch(row['registration']),
            'Different registration source',
        )
    for row in audit['additional_dois']:
        source = articles[row['report_id']]
        require(
            row['pmid'] == source['pmid'] and not source['doi'] and row['doi'] and b.identifiers(row),
            'Conflicting DOI evidence',
        )
    return audit


def next_development():
    """Carry forward both complete pools, aliases, registration links and earlier study blocks."""
    from publication_status import expanded_records

    data = verify_assignment()
    old_lock = document(rr.BASE / 'freeze.json')
    require(
        digest(rr.BASE / 'occurrences.csv') == old_lock['inputs']['occurrences.csv'],
        'First-panel study blocks changed',
    )
    first = b.rows(rr.BASE / 'articles.csv', rr.ARTICLES)
    prior = b.rows(rr.BASE / 'earlier.csv', rr.EARLIER)
    reports = indexed([*first, *data['articles'].values()], 'report_id')
    # Apply the later registry audit only to known publications, never to the locked draw.
    _, mentions = expanded_records()
    audit = identity_check(data['articles'])
    for link in audit['additional_dois']:
        reports[link['report_id']]['doi'] = link['doi']
    for link in audit['additional_registrations']:
        mentions.setdefault(link['pmid'], []).append(link['registration'])
    for row in [*prior, *reports.values()]:
        registrations = set(filter(None, row['registries'].split('|')))
        registrations.update(mentions.get(row['pmid'], []))
        row['registries'] = '|'.join(sorted(registrations))
    # A short source label such as B03 may denote different lists in the two exercises.
    entries = [
        dict(x, source_id='first-' + x['source_id'])
        for x in b.rows(rr.BASE / 'occurrences.csv', rr.OCCURRENCES)
    ] + data['occurrences']
    trials = {
        r['identifier']
        for r in read_table(DATA / 'review/registrations.csv')
        if r['relationship'] == 'Linked'
    }
    trials.update(t for r in [*prior, *reports.values()] for t in r['registries'].split('|') if t)
    trials.update(r['study_block'] for r in entries if sources.REGISTRY.fullmatch(r['study_block']))
    # A known registration can acquire a publication later, including a trial with no links today.
    trials.update(r['registration'] for r in b.rows(PANEL / 'registrations.csv', REGISTRATIONS))
    groups, rows = sources.families(reports, entries, prior, trials)
    represented = {r['exposure'] for r in rows}
    for trial in sorted(trials):
        reason = 'Prior linked registration ' + trial
        if reason not in represented:
            rows.append(dict(family_id='trial-' + trial, pmid='', doi='', exposure=reason))
    for key, record in reports.items():
        frame = 'Second' if key in data['articles'] else 'First'
        rows.append(
            dict(
                family_id=groups[key],
                pmid=record['pmid'],
                doi=record['doi'],
                exposure=frame + ' external pool ' + key,
            )
        )
    for entry in entries:
        doi, key = entry['reported_doi'], entry['report_id']
        if key and doi and doi != reports[key]['doi']:
            require(rr.REDIRECTS.get(doi) == reports[key]['doi'], 'Unverified prior DOI redirect')
            rows.append(dict(family_id=groups[key], pmid='', doi=doi, exposure='DOI redirect for ' + key))
    # New panels can use F0001 etc. for unrelated families. Make linkage explicit.
    return [dict(row, family_id='prior-' + row['family_id']) for row in rows]


def validate_development(exposed, *, required=None):
    """Allow additional or merged families, while preserving each known group and trial."""

    def tokens(r):
        return b.identifiers(r) or {('registration', r['exposure'])}

    families = defaultdict(set)
    for row in exposed:
        for token in tokens(row):
            families[token].add(row['family_id'])
    prior = defaultdict(set)
    for row in next_development() if required is None else required:
        prior[row['family_id']].update(tokens(row))
    for group in prior.values():
        require(
            group <= families.keys(), 'Development register omits previously exposed publications or trials'
        )
        require(
            len(set().union(*(families[k] for k in group))) == 1,
            'Development register split a prior family',
        )


if __name__ == '__main__':
    data = verify()
    print(
        'Verified',
        len(data['sources']),
        'source lists,',
        len(data['articles']),
        'publications,',
        len(data['panel']),
        'paired decisions and',
        len(data['votes']),
        'readings.',
    )
    print('Eligible by pathway', dict(Counter(r['reason'][0] for r in data['eligible'])))
    print('Reference digest', data['lock']['reference_digest'])
