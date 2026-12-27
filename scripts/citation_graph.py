"""Build a citation graph and screening workload without opening the new benchmark."""

import argparse
from pathlib import Path
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from urllib.parse import parse_qs, quote, urlsplit

import active_search as active
from audit_search import compare_runs
import benchmark as b
from catalog import catalog, indexed, require, validate_run
import citation_aliases as aliases
import citation_capture as capture
import citation_fetch as fetch
import expanded_coverage as prior
from materials import private
import reference_coverage as original
from reference_review import read_time
import screening
import supplementary_records
import supplementary_review

BASELINE = 'd57881b68762376d2c2d68350942a8c1e41fe6ed4da8cb40afef0a3f2f9c3cad'
PROVIDERS = {'iCite': 'icite', 'Europe PMC': 'europe_pmc'}
MAIN_DECISIONS = '5c665a104855cda9bf061b1491c0a0e2b8a54740652c2d75722d02f6801296fc'
LINKS = ('seed', 'direction', 'target', 'icite', 'europe_pmc')
CANDIDATES = (
    'target',
    'pmid',
    'doi',
    'url',
    'seeds',
    'backward',
    'forward',
    'icite',
    'europe_pmc',
    'retrieval',
    'screening_status',
    'screening_keys',
)
GAPS = ('seed', 'direction', 'provider', 'position', 'source', 'identifier', 'doi', 'reason')
COVERAGE = (
    'seed',
    'ledger',
    'screening_key',
    'publication_status',
    'direction',
    'provider',
    'status',
    'occurrences',
    'self_links',
    'unresolved',
    'targets',
    'captured_utc',
    'request_url',
)
CONFLICTS = ('doi', 'pmids', 'reason')


def verify_baseline(current):
    path = fetch.TRACE / 'baseline.json'
    require(active.digest(path) == BASELINE, 'Changed replication of the tracing baseline')
    run = active.document(path)
    require(
        read_time(fetch.plan()['planned_utc']) <= read_time(run['started_utc']),
        'Replication predates tracing plan',
    )
    validate_run(dict(current, search_run=run))
    compare_runs(current['search_run'], run)
    b.check_strategy(active.document(fetch.PANEL / 'plan.json'), current['queries'])
    return run


def seeds(ledger, flags):
    """The starting set depends only on the two prior decision ledgers and notice review."""
    rows = []
    for r in ledger:
        if r['database'] != 'PubMed' or (r['ledger'], r['decision']) not in (
            ('main', 'include'),
            ('additional', 'eligible'),
        ):
            continue
        uid = r['identifier']
        alert = flags.get(uid, 'no listed flag')
        rows.append(
            dict(
                pmid=uid,
                ledger=r['ledger'],
                screening_key=r['screening_key'],
                decision=r['decision'],
                publication_status=alert,
                trace='no' if alert == 'suspended' else 'yes',
            )
        )
    return sorted(rows, key=lambda r: int(r['pmid']))


def alias_index(lists, metadata, screens, events, supplementary=None):
    """Use a DOI as an alternate publication key only on a one-to-one mapping.

    Distinct external IDs may share the same publication DOI. A link with an
    explicit MED identifier always keeps it, even when a DOI must be withheld.
    """
    by_doi = defaultdict(set)
    by_pmid = defaultdict(set)
    external = defaultdict(set)
    withheld = {}

    def add(pmid, value):
        if pmid and value:
            by_doi[value].add(pmid)
            by_pmid[pmid].add(value)

    for (src, uid), value in metadata.items():
        if src == 'MED':
            add(uid, value)
        elif value:
            external[src, uid].add(value)
    for uid, values in (supplementary or {}).items():
        for value in values:
            add(uid, value)
    records, _, pmids = screens
    for (field, value), keys in records.items():
        if field == 'doi':
            for key in keys:
                for pmid in pmids.get(key, ()):
                    add(pmid, value)
    for e in events:
        add(e['pmid'], e['doi'])
    for (provider, _, _), (_, entries) in lists.items():
        if provider == 'Europe PMC':
            for item in entries:
                src, uid, value = aliases.endpoint(provider, item)
                if src == 'MED':
                    add(uid, value)
                elif src and value:
                    external[src, uid].add(value)
    for values in external.values():
        if len(values) > 1:
            for value in values:
                withheld[value] = 'conflicting index aliases'
    for value, ids in by_doi.items():
        if len(ids) > 1:
            withheld[value] = 'multiple PMIDs for one DOI'
        elif len(by_pmid[next(iter(ids))]) > 1:
            withheld[value] = 'multiple DOIs for one PMID'
    unique = {value: next(iter(ids)) for value, ids in by_doi.items() if value not in withheld}
    conflicts = [
        dict(doi=value, pmids=sorted(by_doi.get(value, ()), key=int), reason=why)
        for value, why in sorted(withheld.items())
    ]
    # An identifier-only occurrence can borrow an unambiguous DOI from a repeat.
    # Conflicting values never supply a DOI, including for other occurrences.
    linked = {key: min(values) for key, values in external.items() if len(values) == 1}
    return unique, {v: k for k, v in unique.items()}, conflicts, linked


def resolve(provider, item, metadata, pmid_by_doi, doi_by_pmid, withheld):
    src, uid, value = aliases.endpoint(provider, item)
    value = value or metadata.get((src, uid), '')
    if src == 'MED':
        return uid, doi_by_pmid.get(uid, ''), 'PMID:' + uid, ''
    if value and value not in withheld:
        pmid = pmid_by_doi.get(value, '')
        return pmid, value, ('PMID:' + pmid if pmid else 'DOI:' + value), ''
    if src and uid:
        return '', '', src + ':' + uid, 'ambiguous DOI' if value else 'external identifier only'
    reason = 'ambiguous DOI' if value else ('invalid DOI' if item[2] else 'no identifier')
    return '', '', '', reason


def request_map(data):
    """Keep the correct batch or omission check for each seed. Page 1 anchors list summaries."""
    receipts = {}
    for row in data['requests']:
        parts = urlsplit(row['url'])
        args = parse_qs(parts.query)
        if row['url'].startswith(fetch.ICITE + '?'):
            for pmid in args['pmids'][0].split(','):
                for direction in capture.ROUTES:
                    receipts['iCite', pmid, direction, 1] = row
        else:
            seed, name = parts.path.split('/')[-2:]
            direction = next(k for k, v in fetch.DIRECTIONS.items() if v == name)
            receipts['Europe PMC', seed, direction, int(args['page'][0])] = row
    return receipts


def compare_prior(by_doi, by_pmid, prior):
    """Quarantine a seemingly unique alias contradicted by pre-tracing publication IDs.

    Only the precommitted earlier register can supply evidence here. The new
    panel is never read by the graph builder. Exact MED links remain usable.
    """
    conflicts = []
    known = {(r['pmid'], r['doi']) for r in prior if r['pmid'] and r['doi']}
    for uid, doi in sorted(known):
        for observed in (by_pmid.get(uid), doi if doi in by_doi else None):
            if not observed or observed not in by_doi or (by_doi[observed], observed) in known:
                continue
            pmid = by_doi.pop(observed)
            require(by_pmid.pop(pmid) == observed, 'Inconsistent alias lookup')
            conflicts.append(
                dict(doi=observed, pmids=[pmid], reason='conflict with earlier publication register')
            )
    return conflicts


def normalize(lists, metadata, screens, events, starting, receipts, supplementary=None, *, prior=()):
    """Retain every position while counting a directed edge once across both services."""
    by_doi, by_pmid, conflicts, external = alias_index(lists, metadata, screens, events, supplementary)
    extra = compare_prior(by_doi, by_pmid, prior)
    blocked = {e['doi'] for e in conflicts + extra}
    targets = {}
    edges = {}
    gaps = []
    coverage = []
    for (provider, seed, direction), (status, items) in lists.items():
        if provider == 'Europe PMC' and ('MED', seed) not in metadata:
            # A valid list may be present even when the metadata search omits
            # the PMID. Require independent evidence of the seed in that case.
            require(
                not items or seed in (supplementary or {}),
                'Citation links returned for an unconfirmed seed',
            )
            status = 'links without MED metadata' if items else 'unconfirmed seed'
        unique = set()
        self_links = unresolved = 0
        for n, item in enumerate(items, 1):
            pmid, value, key, problem = resolve(provider, item, external, by_doi, by_pmid, blocked)
            if seed == pmid:
                problem = 'self-link'
                self_links += 1
            elif problem:
                unresolved += 1
            if problem:
                src, uid, doi = aliases.endpoint(provider, item)
                gaps.append(
                    dict(
                        seed=seed,
                        direction=direction,
                        provider=provider,
                        position=n,
                        source=src,
                        identifier=uid,
                        doi=doi,
                        reason=problem,
                    )
                )
                if not key or problem == 'self-link':
                    continue
            unique.add(key)
            require(
                targets.setdefault(key, (pmid, value)) == (pmid, value),
                'Conflicting normalized publication',
            )
            edge = edges.setdefault(
                (seed, direction, key),
                dict(seed=seed, direction=direction, target=key, icite=[], europe_pmc=[]),
            )
            edge[PROVIDERS[provider]].append(str(n))
        base = starting[seed]
        r = receipts[provider, seed, direction, 1]
        coverage.append(
            dict(
                seed=seed,
                ledger=base['ledger'],
                screening_key=base['screening_key'],
                publication_status=base['publication_status'],
                direction=direction,
                provider=provider,
                status=status,
                occurrences=len(items),
                self_links=self_links,
                unresolved=unresolved,
                targets=len(unique),
                captured_utc=r['utc'],
                request_url=r['url'],
            )
        )
    links = sorted(edges.values(), key=lambda r: (int(r['seed']), r['direction'], r['target']))
    require(
        sum(len(e['icite']) + len(e['europe_pmc']) for e in links)
        + sum(
            r['reason'] in ('self-link', 'invalid DOI', 'no identifier')
            or (r['reason'] == 'ambiguous DOI' and not r['identifier'])
            for r in gaps
        )
        == sum(r['occurrences'] for r in coverage),
        'Lost or duplicated raw citation positions',
    )
    return dict(
        targets=targets,
        links=links,
        gaps=gaps,
        coverage=coverage,
        conflicts=conflicts,
        prior_conflicts=extra,
        seed_dois={k: by_pmid[k] for k in starting if k in by_pmid},
    )


def paper_url(key, pmid, doi):
    if pmid:
        return 'https://pubmed.ncbi.nlm.nih.gov/' + pmid + '/'
    if doi:
        return 'https://doi.org/' + quote(doi, safe='/()')
    src, uid = key.split(':', 1)
    return 'https://europepmc.org/article/' + src + '/' + quote(uid, safe='')


def candidates(graph, ledger, events, screens):
    """Give every distinct candidate the same ranking rule, without reference to a panel."""
    pmids = {r['identifier'] for r in ledger if r['database'] == 'PubMed'}
    aux = {t for e in events for t in b.identifiers(e)}
    groups = defaultdict(list)
    for r in graph['links']:
        groups[r['target']].append(r)
    rows = []
    for k, (pmid, doi) in graph['targets'].items():
        group = groups[k]
        tokens = b.identifiers(dict(pmid=pmid, doi=doi))
        seen = prior.match_screen(tokens, screens)
        route = 'PubMed' if pmid in pmids else 'auxiliary only' if tokens & aux else 'citation only'
        rows.append(
            dict(
                target=k,
                pmid=pmid,
                doi=doi,
                url=paper_url(k, pmid, doi),
                seeds=len({r['seed'] for r in group}),
                **{d: sum(r['direction'] == d for r in group) for d in capture.ROUTES},
                **{v: sum(bool(r[v]) for r in group) for v in PROVIDERS.values()},
                retrieval=route,
                screening_status=seen['screening_status'],
                screening_keys=seen['screening_keys'],
            )
        )
    return sorted(
        rows,
        key=lambda r: (
            -r['seeds'],
            -int(bool(r['backward'] and r['forward'])),
            -r['backward'],
            r['target'],
        ),
    )


def link_events(graph, min_seeds=1):
    """One event per seed, direction and scorable publication. List positions are one-based."""
    allowed = {r['target'] for r in graph['candidates'] if r['seeds'] >= min_seeds}
    for row in graph['links']:
        if row['target'] not in allowed:
            continue
        pmid, doi = graph['targets'][row['target']]
        if not (pmid or doi):
            continue
        seed, direction = row['seed'], row['direction']
        provider = 'Europe PMC' if row['europe_pmc'] else 'iCite'
        pos = int(row[PROVIDERS[provider]][0])
        page = (pos - 1) // fetch.PAGE + 1 if provider == 'Europe PMC' else 1
        receipt = graph['receipts'][provider, seed, direction, page]
        yield dict(
            method=direction,
            status='record',
            pmid=pmid,
            doi=doi,
            evidence_url=receipt['url'],
            locator=f'{provider} seed {seed} {direction} position {pos}',
            captured_on=receipt['utc'][:10],
        )


def totals(rows):
    return dict(
        targets=len(rows),
        pmids=sum(bool(r['pmid']) for r in rows),
        doi_only=sum(bool(r['doi'] and not r['pmid']) for r in rows),
        external_only=sum(not r['doi'] and not r['pmid'] for r in rows),
        prior_pubmed=sum(r['retrieval'] == 'PubMed' for r in rows),
        auxiliary_only=sum(r['retrieval'] == 'auxiliary only' for r in rows),
        citation_only=sum(r['retrieval'] == 'citation only' for r in rows),
        assessed=sum(r['screening_status'] != 'absent' for r in rows),
        queue=sum(r['screening_status'] == 'absent' for r in rows),
        new_queue=sum(
            r['screening_status'] == 'absent' and r['retrieval'] == 'citation only' for r in rows
        ),
        backward_only=sum(not r['forward'] for r in rows),
        forward_only=sum(not r['backward'] for r in rows),
        both_directions=sum(bool(r['backward'] and r['forward']) for r in rows),
        icite_only=sum(not r['europe_pmc'] for r in rows),
        europe_only=sum(not r['icite'] for r in rows),
        both_services=sum(bool(r['icite'] and r['europe_pmc']) for r in rows),
    )


def workload(graph):
    rows = graph['candidates']
    return dict(
        all=totals(rows),
        two_seeds=totals([r for r in rows if r['seeds'] >= 2]),
        occurrences=sum(r['occurrences'] for r in graph['coverage']),
        directed_links=len(graph['links']),
        withheld_dois=len(graph['conflicts']),
        gaps=dict(Counter(r['reason'] for r in graph['gaps'])),
        seed_support=dict(sorted(Counter(str(r['seeds']) for r in rows).items(), key=lambda x: int(x[0]))),
    )


def snapshot(projection=None):
    """Keep a live refresh outside the frozen analysis, even if all its links match."""
    if projection is None:
        first, _, meta, data, repeat = capture.load()
        limit = date.fromisoformat(active.document(fetch.PANEL / 'plan.json')['index_cutoff'])
        after = read_time(data['finished_utc'])
        lookups = aliases.load(first, after, limit)
        supplementary = aliases.supplement(first, lookups, after, limit)
    else:
        folder = private(projection)
        first, _, meta, data, repeat = capture.read_projection(folder)
        limit = b.utc_today()
        after = read_time(data['finished_utc'])
        lookups = aliases.unpack(first, active.document(folder / 'aliases.json'), after, limit)
        supplementary = aliases.unpack_pubmed(
            first, lookups, after, limit, active.document(folder / 'pubmed-identities.json')
        )
        meta = dict(meta, changes_since_publication=capture.compare(capture.load()[0], first))
    require(read_time(repeat['finished_utc']).date() <= limit, 'Citation replicate beyond index cutoff')
    return first, meta, data, repeat, lookups, supplementary


def original_votes(d):
    return sha256(screening.as_csv(screening.FIELDS, d['decisions']).encode()).hexdigest() == MAIN_DECISIONS


def original_frame():
    """Reconstruct the 26 December screen after later votes have changed the live ledger."""
    d = catalog(original_decisions=True)
    require(original_votes(d), 'Main decision archive differs from the pre-tracing ledger')
    queue = screening.reconcile(d)[0]
    state = supplementary_records.verify(d, queue)
    return d, queue, state, supplementary_review.published(d, state)[0]


def build(d, queue, state, additional, current, ledger, *, projection=None):
    require(original_votes(d), 'Use the frozen decision ledger for the starting publications')
    verify_baseline(current)
    initial = seeds(ledger, state['integrity']['status'])
    require(
        initial == b.rows(fetch.TRACE / 'seeds.csv', fetch.SEEDS),
        'Citation starting set does not follow prior decisions',
    )
    starting = indexed([r for r in initial if r['trace'] == 'yes'], 'pmid')
    require(list(starting) == fetch.seed_ids(), 'Different starting identifiers')
    first, meta, data, repeat, lookups, supplementary = snapshot(projection)
    screens = prior.screen_index(d, queue, additional)
    baseline = original.evidence(d)
    receipts = request_map(data)
    earlier = b.rows(fetch.PANEL / 'prior.csv', b.DEVELOPMENT)
    graph = normalize(first, lookups, screens, baseline, starting, receipts, supplementary, prior=earlier)
    graph['candidates'] = candidates(graph, ledger, baseline, screens)
    graph['workload'] = workload(graph)
    graph.update(
        published=projection is None,
        screens=screens,
        baseline=baseline,
        receipts=receipts,
        meta=meta,
        initial=initial,
        start=data['started_utc'],
        stop=repeat['finished_utc'],
        lookup_count=len(lookups),
        pubmed_supplement=len(supplementary),
        retried=sum(bool(r['failures']) for doc in (data, repeat) for r in doc['requests']),
    )
    return graph


def independently(projection=None):
    d, queue, state, additional = original_frame()
    current = active.load()
    active.verify_transition(d, current)
    ledger = list(prior.routing(current, queue, additional))
    return build(d, queue, state, additional, current, ledger, projection=projection)


def products(graph):
    waiting = [r for r in graph['candidates'] if r['screening_status'] == 'absent']
    return {
        'catalog/citation-' + name + '.csv': screening.as_csv(fields, rows)
        for name, fields, rows in (
            ('links', LINKS, graph['links']),
            ('seeds', COVERAGE, graph['coverage']),
            ('unresolved', GAPS, graph['gaps']),
            ('conflicts', CONFLICTS, graph['conflicts'] + graph['prior_conflicts']),
            ('candidates', CANDIDATES, graph['candidates']),
            ('queue', CANDIDATES, waiting),
        )
    }


if __name__ == '__main__':
    import json

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path)
    parser.add_argument(
        '--projection',
        type=Path,
        help='Compare a new pair and its alias files with the frozen capture, without scoring',
    )
    args = parser.parse_args()
    if args.projection and not args.export:
        parser.error('A refresh requires --export to a new private directory')
    result = independently(args.projection)
    if args.export:
        folder = private(args.export)
        folder.mkdir(mode=0o700, parents=True, exist_ok=False)
        for name, text in products(result).items():
            (folder / name.split('/')[-1]).write_text(text, encoding='utf-8')
        (folder / 'workload.json').write_text(
            json.dumps(result['workload'], indent=2) + '\n', encoding='utf-8'
        )
        if args.projection:
            (folder / 'refresh.json').write_text(
                json.dumps(result['meta'], indent=2) + '\n', encoding='utf-8'
            )
    print(json.dumps(result['workload'], indent=2))
