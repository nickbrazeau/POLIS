"""Reconstruct the third reference panel without using search results, citation links or screening votes."""

from collections import Counter
from datetime import date
import re
from urllib.parse import parse_qs, unquote, urlsplit

from active_search import digest, document
import benchmark as b
from catalog import indexed, public_url, require
import citation_fetch as fetch
import expanded_review as previous
import reference_review as rr
import reference_sources as sources

BASE = fetch.BASE
# The citation snapshots were collected the day before the independent readings.
EDITION = '2026-12-27.1'
PANEL = fetch.PANEL
FRAMES = ('I', 'B', 'V', 'H')
READERS = ('T1', 'T2', 'T3')
ASSIGNMENT_DIGEST = '60ea3103912145590bdf70846680c9d0d516dee96dbc9e972740c172c3a7df5c'
FREEZE_DIGEST = '663f926a53a69285818597e0c99e5ef3ce42738ddff034c1395d5b54ec8711f7'
# Conflicts with at least one member of an exposed pool. Each disputed
# identifier is blocked separately, never used to merge unrelated families.
# The projection is rederived from the citation indexes during offline replay.
DISPUTES = (
    ('10.1016/0140-6736(92)91687-4', ('1346440', '1346441')),
    ('10.1056/nejmoa043540', ('15525714', '15754448')),
    ('10.1136/pgmj.49.569.209', ('4607227',)),
)
ARTICLES = (
    *previous.ARTICLES[: previous.ARTICLES.index('rank_i')],
    'rank_i',
    'rank_b',
    'rank_v',
    'rank_h',
    'selected',
    'family_id',
    'development',
)
SOURCE_IDS = ('source_id', 'pmid', 'doi', 'pmcid', 'source_key', 'response_sha256')
PREVIOUS_IDS = ('url', 'pmid', 'doi', 'pmcid', 'response_sha256')
SUPPLEMENTS = ('report_id', 'additional_source', 'additional_utc', 'additional_sha256')
ALIAS_LINKS = ('report_id', 'response_sha256')
REVIEWERS = previous.REVIEWERS
ASSIGNMENT = (
    'strategy-lock.json',
    'plan.json',
    'prior.csv',
    'sources.csv',
    'source-identities.csv',
    'previous-identities.csv',
    'occurrences.csv',
    'articles.csv',
    'development.csv',
    'alias-checks.csv',
    'supplements.csv',
    'files.csv',
    'lines.csv',
    'reviewers.csv',
)
DECISIONS = previous.DECISIONS
hashes = previous.hashes


def prior_rows():
    exposed = b.rows(PANEL / 'prior.csv', b.DEVELOPMENT)
    require(exposed == previous.next_development(), 'Different prior benchmark exposures')
    return exposed


def draw(articles, entries, prior=None, budget=None):
    """Compute family exposure across all lists before ranking or reading any publication."""
    require(
        not any(e.get('identity') == 'unconfirmed year' and e['study_block'] for e in entries),
        'Resolve the yearless publication in a study block before drawing the sample',
    )
    if prior is None:
        prior = prior_rows()
    if budget is None:
        budget = fetch.plan()['budget']
    families, earlier = sources.families(articles, entries, prior, set(), grouped_prior=True)
    seen = {row['family_id'] for row in earlier}
    blocked = {k for k, family in families.items() if family in seen}
    ranks, _ = sources.sampling_keys(
        articles,
        entries,
        frames=FRAMES,
        exclude=blocked,
        salt='POLIS-reference-3',
        limit=max(budget.values()),
    )
    attributes = {}
    for k, group in families.items():
        applicable = (
            {f: n for f, n in ranks[k].items() if f != 'H' or int(articles[k]['year']) < 1990}
            if k in ranks
            else {}
        )
        selected = any(n <= budget[f] for f, n in applicable.items())
        attributes[k] = dict(
            **{'rank_' + f.lower(): str(applicable.get(f, '')) for f in FRAMES},
            family_id=group,
            development='yes' if k in blocked else 'no',
            selected='yes' if selected else 'no',
        )
    return attributes, earlier


def url_tokens(url):
    """Extract only identifiers of the source publication, never its cited papers."""
    parsed = urlsplit(url)
    path = unquote(parsed.path).strip('/')
    if parsed.hostname == 'pubmed.ncbi.nlm.nih.gov' and re.fullmatch('[1-9][0-9]*', path):
        return {('pmid', path)}
    if parsed.hostname in ('doi.org', 'dx.doi.org', 'api.crossref.org'):
        path = path.removeprefix('works/')
        if path.startswith('10.'):
            return {('doi', path.lower())}
    if parsed.hostname in ('www.ebi.ac.uk', 'europepmc.org'):
        match = re.search(r'(?:rest|article)/MED/([1-9][0-9]*)(?:/|$)', path)
        if match:
            return {('pmid', match[1])}
    if parsed.hostname in ('pmc.ncbi.nlm.nih.gov', 'www.ncbi.nlm.nih.gov', 'europepmc.org'):
        match = re.search(r'\bPMC[1-9][0-9]*\b', path.upper())
        if match:
            return {('pmcid', match[0])}
    return set()


def periodicals(url):
    """Consolidate overlapping volume and issue lists, even across different services."""
    parsed = urlsplit(url)
    query = parse_qs(parsed.query)
    if parsed.hostname == 'pubmed.ncbi.nlm.nih.gov':
        term = query.get('term', [''])[0]
        journal = re.search(r'"([^"]+)"\[journal\]', term, re.I)
        numbers = re.findall(r'(\d+)\[volume\]', term, re.I)
    elif parsed.hostname == 'www.ebi.ac.uk':
        term = query.get('query', [''])[0]
        journal = re.search(r'JOURNAL:"([^"]+)"', term, re.I)
        numbers = re.findall(r'VOLUME:(\d+)', term, re.I)
    else:
        return set()
    return {(journal[1].casefold(), v) for v in numbers} if journal else set()


def source_tokens(row, url):
    require(not row['pmcid'] or re.fullmatch('PMC[1-9][0-9]*', row['pmcid']), 'Invalid source PMCID')
    require(
        not row['response_sha256'] or rr.sha(row['response_sha256']), 'Malformed source identity receipt'
    )
    fields = b.identifiers(row) | ({('pmcid', row['pmcid'])} if row['pmcid'] else set())
    direct = url_tokens(url)
    require(
        direct <= fields and (row['response_sha256'] or direct == fields),
        'Unverified or missing bibliography identifier',
    )
    return fields


def recorded_source(source, identity):
    """Reconcile direct source PMIDs already recorded in the locked URL or method."""
    location = urlsplit(source['url'])
    query = parse_qs(location.query)
    references = set()
    if (
        location.hostname == 'eutils.ncbi.nlm.nih.gov'
        and location.path == '/entrez/eutils/efetch.fcgi'
        and query.get('db') == ['pubmed']
        and len(query.get('id', ())) == 1
        and re.fullmatch('[1-9][0-9]*', query['id'][0])
    ):
        references.add(query['id'][0])
    # Two repository PDF URLs lack an identifier. Their methods explicitly
    # name the parent of the reference list used to pair citation positions.
    references.update(
        re.findall(r'Europe PMC citedOrder for PMID ([1-9][0-9]*)\b', source.get('method', ''))
    )
    # An earlier repository PDF also names its parent in the source method.
    dois = {identity['doi']} - {''}
    for uid, doi in re.findall(
        r'Table mapped to Europe PMC ([1-9][0-9]*) and Crossref DOI (10\.\d+/\S+) reference positions',
        source.get('method', ''),
    ):
        references.add(uid)
        dois.add(doi.lower())
    if identity['pmid']:
        references.add(identity['pmid'])
    require(len(references) <= 1 and len(dois) <= 1, 'Conflicting source publication identifiers')
    return dict(identity, pmid=next(iter(references), ''), doi=next(iter(dois), ''))


def source_groups(reviews, identities, prior=None):
    """Resolve alternate URLs for a source publication before computing source omissions."""
    earlier = [
        row for folder in [rr.BASE, previous.PANEL] for row in b.rows(folder / 'sources.csv', rr.SOURCES)
    ]
    if prior is None:
        prior = b.rows(PANEL / 'previous-identities.csv', PREVIOUS_IDS)
    prior_by_url = indexed(prior, 'url')
    require(prior_by_url.keys() == {s['url'] for s in earlier}, 'Earlier source list changed')
    blocked = {token for r in prior for token in source_tokens(r, r['url'])}
    for s in earlier:
        blocked.update(b.identifiers(recorded_source(s, prior_by_url[s['url']])))
    by_id = indexed(reviews, 'source_id')
    require(identities.keys() == by_id.keys(), 'Missing bibliography identity')
    seen = {}
    groups = {}
    for key, row in identities.items():
        url = by_id[key]['url']
        tokens = source_tokens(row, url)
        effective = recorded_source(by_id[key], row)
        tokens.update(b.identifiers(effective))
        require(
            url not in prior_by_url and tokens.isdisjoint(blocked),
            'Repeated or invalid source bibliography',
        )
        source = row['pmid'] or row['doi'] or row['pmcid'] or url
        require(
            source == row['source_key'] and (not row['response_sha256'] or rr.sha(row['response_sha256'])),
            'Invalid source grouping or receipt',
        )
        source = effective['pmid'] or source
        groups[key] = source
        for token in tokens | {('url', url)}:
            require(seen.setdefault(token, source) == source, 'Inconsistent source aliases')
    volumes = {k: periodicals(r['url']) for k, r in by_id.items()}
    for k, collection in volumes.items():
        if not collection:
            continue
        overlap = {groups[name] for name, v in volumes.items() if collection & v}
        groups = {name: min(overlap) if v in overlap else v for name, v in groups.items()}
    return groups


def verify_assignment(folder=PANEL):
    protocol = fetch.plan()
    assignment = document(folder / 'assignment.json')
    assigned = rr.read_time(assignment['assigned_utc'])
    inputs = hashes(folder, ASSIGNMENT)
    # Bind the portable copy to the original digest in the unchanged assignment.
    require(inputs['strategy-lock.json'] == fetch.PUBLIC_LOCK, 'Unexpected public strategy receipt')
    inputs['strategy-lock.json'] = fetch.LOCK
    require(
        assignment['inputs'] == inputs
        and document(folder / 'strategy-lock.json') == protocol
        and document(folder / 'plan.json') == document(PANEL / 'plan.json')
        and rr.read_time(protocol['planned_utc']) <= rr.read_time(assignment['sources_utc']) <= assigned,
        'Changed sampling plan, assignment or chronology',
    )
    plan = document(folder / 'plan.json')
    require(
        digest(folder / 'prior.csv') == digest(PANEL / 'prior.csv'), 'Changed initial exposure register'
    )
    reviewers = indexed(b.rows(folder / 'reviewers.csv', REVIEWERS), 'code')
    roles = {f'AI-S{f}3': 'source selection' for f in FRAMES}
    roles.update({'AI-T1': 'reader', 'AI-T2': 'reader', 'AI-T3': 'adjudicator'})
    require(
        {k: r['role'] for k, r in reviewers.items()} == roles
        and all(
            r['instructions'] in protocol['inputs'] and r['provider'] and r['model']
            for r in reviewers.values()
        ),
        'Wrong source or reviewer roles',
    )
    articles = indexed(b.rows(folder / 'articles.csv', ARTICLES), 'report_id')
    occurrences = b.rows(folder / 'occurrences.csv', rr.OCCURRENCES)
    reviews = b.rows(folder / 'sources.csv', rr.SOURCES)
    identities = indexed(b.rows(folder / 'source-identities.csv', SOURCE_IDS), 'source_id')
    prior = b.rows(folder / 'previous-identities.csv', PREVIOUS_IDS)
    groups = source_groups(reviews, identities, prior)
    require({r['source_id'][0] for r in reviews} == set(FRAMES), 'An entire reference frame is missing')
    rr.validate_occurrences(
        reviews,
        occurrences,
        articles,
        source_pattern='[IBVH](?:0[1-9]|1[012])',
        unresolved=('unconfirmed identifier', 'unconfirmed year', 'conflicting identifiers'),
    )
    rr.verify_citations(articles.values(), assigned)
    aliases = indexed(b.rows(folder / 'alias-checks.csv', ALIAS_LINKS), 'report_id')
    require(
        aliases.keys() == {k for k, r in articles.items() if r['alias_check'].startswith('Europe PMC')}
        and all(rr.sha(r['response_sha256']) for r in aliases.values()),
        'Missing alternate identity evidence',
    )
    attributes, earlier = draw(articles, occurrences)
    require(earlier == b.rows(folder / 'development.csv', b.DEVELOPMENT), 'Development register changed')
    for key, row in articles.items():
        require(
            rr.sha(row['selected_fields_sha256'])
            and all(row[k] == value for k, value in attributes[key].items()),
            'Changed ranks, family links or prior exposure',
        )
    files = indexed(b.rows(folder / 'files.csv', rr.FILES), 'report_id')
    lines = b.rows(folder / 'lines.csv', rr.POINTERS)
    require(
        files.keys() == {k for k, r in articles.items() if r['selected'] == 'yes'},
        'Review sample differs from draw',
    )
    rr.verify_material(files, lines, assigned)
    extras = indexed(b.rows(folder / 'supplements.csv', SUPPLEMENTS), 'report_id')
    for key, row in extras.items():
        require(
            key in articles
            and public_url(row['additional_source'])
            and rr.sha(row['additional_sha256'])
            and rr.read_time(row['additional_utc']) <= assigned,
            'Invalid alternate abstract evidence',
        )
    for key, row in files.items():
        if row['additional_source']:
            require(
                key in extras and all(row[f] == extras[key][f] for f in SUPPLEMENTS),
                'Additional abstract differs from recorded evidence',
            )
    require(
        digest(folder / 'assignment.json') == ASSIGNMENT_DIGEST,
        'Third panel assignment differs from the lock',
    )
    return dict(
        articles=articles,
        development=earlier,
        occurrences=occurrences,
        sources=reviews,
        source_groups=groups,
        identities=identities,
        prior_identities=prior,
        extras=extras,
        aliases=aliases,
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
    for v in votes:
        if rr.decision(v['code']) == 'eligible':
            rr.check_positive(v, locations[v['report_id']])
    return panel


def verify(folder=PANEL):
    data = verify_assignment(folder)
    lock = document(folder / 'freeze.json')
    require(
        lock['inputs'] == hashes(folder, DECISIONS)
        and lock['edition'] == EDITION
        and lock['reference_digest'] == b.fingerprint(folder)
        and data['assigned'] <= rr.read_time(lock['locked_utc'])
        and digest(folder / 'freeze.json') == FREEZE_DIGEST,
        'Third panel freeze differs from recorded decisions',
    )
    votes = b.rows(folder / 'readings.csv', rr.READINGS)
    require(
        all(rr.read_time(r['submitted_utc']) <= rr.read_time(lock['locked_utc']) for r in votes),
        'A reading postdates the panel freeze',
    )
    panel = reconcile(data, votes)
    require(panel == b.rows(folder / 'panel.csv', b.PANEL), 'Disagreement with ordered reading ledger')
    plan, eligible, excluded = b.check_plan(folder)
    require(
        plan == data['plan'] and 'development family' not in excluded.values(), 'Exposed family selected'
    )
    cutoff = date.fromisoformat(plan['index_cutoff'])
    require(
        all(rr.read_time(r['captured_utc']).date() <= cutoff for r in data['articles'].values()),
        'Bibliographic lookup after search date',
    )
    return dict(**data, lock=lock, votes=votes, panel=panel, eligible=eligible, excluded=excluded)


def exposure_rows(data):
    """Expose the entire third pool for future work, including unsampled publications and trial-only records."""
    rows = list(data['development'])
    linked = {r['exposure']: r['family_id'] for r in rows if not b.identifiers(r)}

    def trial(t, group):
        label = 'Prior linked registration ' + t
        if label not in linked:
            linked[label] = group
            rows.append(dict(family_id=group, pmid='', doi='', exposure=label))
        require(group == linked[label], 'Split registration family')

    for key, row in data['articles'].items():
        group = row['family_id']
        rows.append(
            dict(family_id=group, pmid=row['pmid'], doi=row['doi'], exposure='Third external pool ' + key)
        )
        for t in filter(None, row['registries'].split('|')):
            trial(t, group)
    # A registration without a paper can precede another list's linked paper.
    for entry in sorted(data['occurrences'], key=lambda x: not x['report_id']):
        key = entry['report_id']
        t = entry['study_block']
        if sources.REGISTRY.fullmatch(t):
            group = (
                data['articles'][key]['family_id']
                if key
                else linked.get('Prior linked registration ' + t, 'trial-' + t)
            )
            trial(t, group)
        doi = entry['reported_doi']
        if key and doi and doi != data['articles'][key]['doi']:
            rows.append(
                dict(
                    family_id=data['articles'][key]['family_id'],
                    pmid='',
                    doi=doi,
                    exposure='DOI redirect for ' + key,
                )
            )
    # An unresolved pair must not silently link two reports. Preserve each observed
    # identifier separately so neither can be reused as fresh development evidence.
    known = {t for r in rows for t in b.identifiers(r)}
    for entry in data['occurrences']:
        if entry['report_id']:
            continue
        for field in ('pmid', 'doi'):
            value = entry['reported_' + field]
            if value and (field, value) not in known:
                label = entry['origin'] + '-' + field
                rows.append(
                    dict(
                        family_id='unresolved-' + label,
                        pmid=value if field == 'pmid' else '',
                        doi=value if field == 'doi' else '',
                        exposure='Third unresolved ' + label,
                    )
                )
                known.add((field, value))
    return rows


def next_development():
    rows = exposure_rows(verify_assignment())
    known = {t for r in rows for t in b.identifiers(r)}
    for i, (doi, pmids) in enumerate(DISPUTES, 1):
        for j, (field, value) in enumerate([('doi', doi), *(('pmid', uid) for uid in pmids)]):
            if (field, value) in known:
                continue
            label = f'disputed-{i}-{j}'
            rows.append(
                dict(
                    family_id=label,
                    pmid=value if field == 'pmid' else '',
                    doi=value if field == 'doi' else '',
                    exposure='Citation identity ' + label,
                )
            )
            known.add((field, value))
    return [dict(r, family_id='prior-' + r['family_id']) for r in rows]


if __name__ == '__main__':
    data = verify()
    print(
        'Verified source lists',
        len(data['sources']),
        'unique publications',
        len(data['articles']),
        'reviewed',
        len(data['panel']),
        'readings',
        len(data['votes']),
    )
    print('Eligible pathways', dict(Counter(r['reason'][0] for r in data['eligible'])))
    print('Reference digest', data['lock']['reference_digest'])
