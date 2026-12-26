"""Verify the second external panel without consulting any search results or screening votes."""

from collections import Counter
from datetime import date
import re

from active_search import BASE, PANEL, digest, document, verify_plan
import benchmark as b
from catalog import DATA, indexed, public_url, read_table, require
import reference_review as rr
import reference_sources as sources

FRAMES = ('I', 'V', 'B')
READERS = ('Q1', 'Q2', 'Q3')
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
    return dict(**data, lock=lock, votes=votes, panel=panel, eligible=eligible, excluded=excluded)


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
