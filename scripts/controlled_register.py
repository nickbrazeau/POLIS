"""Protect every earlier study family and the new reading assignments.

Components are conservative overlap exclusions, never estimates of the
number of trials or participants. A raw citation link is not a study link.
"""

from __future__ import annotations

from collections import defaultdict
import re

import benchmark as bench
import citation_review
from catalog import indexed, require
from controlled_capture import digest, origin, rows
from controlled_review import BASE, check_assessment, check_plan, signed
from screening import as_csv
from reference_sources import REGISTRY

SEEDS = BASE.parent / 'guard/seed-identities.csv'
GUARD_HASH = '21c23e2054f4df5c2629ce45c7bda0dd15bf59ceebe25e11a845fe18a635ce5f'
SEED_HASH = '6c741f25e0a173a7e1d9bff741bad5e9cb94534ed55a2a863d698577add962f3'
PREFIX = 'Prior linked registration '


def parts(s):
    return set(filter(None, s.split('|')))


def pub(key):
    return ('pmid', key)


class Components:
    def __init__(self):
        self.parents = {}

    def root(self, node):
        p = self.parents
        p.setdefault(node, node)
        while node != p[node]:
            p[node] = p[p[node]]
            node = p[node]
        return node

    def connect(self, a, *others):
        for other in others:
            low, high = sorted((self.root(a), self.root(other)))
            self.parents[high] = low


def related(node, g, studies=(), trials=()):
    for k in studies:
        if re.fullmatch(r'P\d{4,}', k):
            g.connect(node, ('study', k))
    for t in trials:
        if REGISTRY.fullmatch(t):
            g.connect(node, ('trial', t))


def screen_connections(g):
    """Propagate known links through publications outside the nominated panel."""
    screened = set()
    for r in origin('assessments'):
        if r['database'] == 'PubMed' and r['active'] == 'yes':
            p = pub(r['identifier'])
            screened.add(p)
            related(
                p, g, parts(r['study_ids']), parts(r['linked_registrations']) | parts(r['registrations'])
            )
    for r in origin('additional-screening'):
        if r['pmid']:
            p = pub(r['pmid'])
            screened.add(p)
            related(p, g, parts(r['main_ids']) | parts(r['polis_id']), parts(r['registries']))
    for r in origin('phase-review'):
        if r['database'] == 'PubMed':
            node = pub(r['identifier'])
            screened.add(node)
            related(
                node,
                g,
                parts(r['study_ids']),
                parts(r['registration_ids']) | parts(r['linked_registrations']),
            )
    for r in origin('registrations'):
        if r['relationship'] == 'Linked':
            related(('study', r['polis_id']), g, trials=[r['identifier']])
    screened.update(pub(r['identifier']) for r in origin('search-screening') if r['database'] == 'PubMed')
    return screened


def marked_sets(g, nodes):
    return {g.root(k) for k in nodes}


def context(folder=BASE):
    previous = citation_review.next_development()
    current = rows(folder / 'members.csv')
    entries = indexed(current, 'item')
    g = Components()
    before = set()
    roles = {}
    nonidentifying = {
        r['doi'] for r in rows(folder / 'identities.csv') if r['issue'] == 'citation identifier'
    }
    for r in previous:
        family = ('prior', r['family_id'])
        ids = bench.identifiers(r)
        if not ids:
            t = r['exposure'].removeprefix(PREFIX)
            require(t != r['exposure'] and REGISTRY.fullmatch(t), 'Broken earlier exposure')
            g.connect(family, ('trial', t))
        else:
            g.connect(family, *sorted(ids))
            before.update(ids)
    require(bench.development_identifiers() <= before, 'Incomplete prior exposure register')
    screened = screen_connections(g)
    seeds = {pub(r['pmid']) for r in rows(citation_review.fetch.TRACE / 'seeds.csv') if r['trace'] == 'yes'}
    prior_nodes = {('prior', r['family_id']) for r in previous}
    alias_rows = []
    active = set()
    targets = {r['target']: r['item'] for r in current if r['target']}
    for entry in current:
        k = entry['item']
        case = ('case', k)
        ids = bench.identifiers(entry)
        # Conflicting DOI strings stay blocked without connecting unrelated PMIDs.
        require(ids, 'Empty publication identity')
        if entry['doi'] in nonidentifying:
            require(entry['pmid'], 'A disputed DOI cannot establish a publication')
            ids = {pub(entry['pmid'])}
        g.connect(case, *sorted(ids))
        related(case, g, trials=parts(entry['register_mentions']))
        if entry['pmcid']:
            g.connect(case, ('pmc', entry['pmcid']))
        if entry['preprint_id']:
            g.connect(case, ('preprint', entry['preprint_id']))
        for s in parts(entry['preprints']):
            g.connect(case, ('preprint', s))
        for uid in parts(entry['version_pmids']):
            require(re.fullmatch('[1-9][0-9]*', uid), 'Invalid version')
            g.connect(case, pub(uid))
            alias_rows.append((pub(uid), 'Linked publication version ' + k))
        if entry['block'] != 'checks':
            active.add(case)
        roles[k] = ids
    for r in rows(folder / 'aliases.csv'):
        t = r['target']
        if t.startswith('DOI:') and t in targets and t[4:] != r['doi']:
            node = ('doi', t[4:])
            g.connect(('case', targets[t]), node)
            alias_rows.append((node, 'Original queue DOI ' + targets[t]))
    for r in rows(folder / 'identities.csv'):
        if r['decision'] == 'duplicate':
            g.connect(*[pub(v) for v in sorted(parts(r['pmids']))])
    for r in rows(folder / 'extension/registry.csv'):
        if r['pmid']:
            related(pub(r['pmid']), g, trials=[r['registry']])
    for r in rows(folder / 'quality/notices.csv'):
        if r['scope'] == 'version':
            g.connect(pub(r['pmid']), pub(r['related']))
            alias_rows.append((pub(r['related']), 'Version alert ' + r['item']))
        if r['scope'] == 'registration discrepancy':
            related(pub(r['pmid']), g, trials=[r['related']])
    for r in rows(folder / 'quality/attribution.csv'):
        if r['registry']:
            block = 'proof' if r['item'].startswith('Y') else 'extra'
            reported = indexed(rows(folder / block / 'files.csv'), 'item')[r['item']]
            related(pub(reported['pmid']), g, trials=[r['registry']])
    # Confirmed reuse of a named series, even if several reports cite it under different source labels.
    source_studies = {
        r['identifier']: parts(r['study_ids'])
        for r in origin('phase-review')
        if r['database'] == 'GEO DataSets'
    }
    additional = {r['item']: r for r in rows(folder / 'extra/files.csv')}
    for r in rows(folder / 'quality/reuse.csv'):
        key = next(x['item'] for x in rows(folder / 'extra/priorities.csv') if x['previous'] == r['item'])
        for s in parts(r['accessions']):
            require(s in source_studies, 'Missing study behind reused series')
            related(pub(additional[key]['pmid']), g, source_studies[s])
    # Separate validation sample identified in the article.
    supported = indexed(rows(folder / 'proof/files.csv'), 'item')
    for r in rows(folder / 'quality/attribution.csv'):
        if r['attribution'] == 'reused' and r['item'].startswith('Y'):
            for code in source_studies:
                if code in r['reason']:
                    related(pub(supported[r['item']]['pmid']), g, source_studies[code])
    touched = marked_sets(g, prior_nodes)
    started = marked_sets(g, seeds)
    existing = marked_sets(g, screened)
    assigned = marked_sets(g, active)
    by_name = defaultdict(set)
    for node in sorted(prior_nodes):
        by_name[g.root(node)].add(node[1])
    roots = sorted({g.root(('case', k)) for k in entries} | set(by_name))
    labels = {p: min(by_name[p]) if p in by_name else f'clinical-{i:05d}' for i, p in enumerate(roots, 1)}
    records = {}
    for k, ids in roles.items():
        root = g.root(('case', k))
        any_prior = bool(ids & before)
        reason = (
            'previous publication'
            if any_prior
            else 'previous family'
            if root in touched
            else 'starting publication'
            if ids & seeds
            else 'starting family'
            if root in started
            else 'screened earlier'
            if ids & screened
            else 'previously screened family'
            if root in existing
            else 'current reading family'
            if entries[k]['block'] == 'checks' and root in assigned
            else 'no prior link'
        )
        records[k] = dict(
            family=labels[root],
            prior_publication=bool(ids & before),
            prior_family=root in touched,
            seed=bool(ids & seeds),
            seed_family=root in started,
            older_screen=bool(ids & screened),
            older_family=root in existing,
            overlap=reason,
        )
    # Re-keying never drops old evidence. Old names stay reserved even after merging components.
    register = [dict(r, family_id=labels[g.root(('prior', r['family_id']))]) for r in previous]
    for k, ids in roles.items():
        register.append(
            dict(
                family_id=records[k]['family'],
                pmid=entries[k]['pmid'],
                doi=entries[k]['doi'] if ('doi', entries[k]['doi']) in ids else '',
                exposure='Controlled reporting review ' + k,
            )
        )
    used = set().union(*(bench.identifiers(r) for r in register))
    for node, detail in alias_rows:
        if node in used:
            continue
        used.add(node)
        register.append(
            dict(
                family_id=labels[g.root(node)],
                pmid=node[1] if node[0] == 'pmid' else '',
                doi=node[1] if node[0] == 'doi' else '',
                exposure=detail,
            )
        )
    seen = {r['exposure'] for r in previous if not bench.identifiers(r)}
    for node in sorted(g.parents):
        if node[0] == 'trial' and g.root(node) in labels and PREFIX + node[1] not in seen:
            register.append(
                dict(family_id=labels[g.root(node)], pmid='', doi='', exposure=PREFIX + node[1])
            )
    # Some starting publications and registrations do not reach any earlier family.
    # Preserve their known links for later experiments without changing the scored partition.
    nodes = {
        node: labels.get(g.root(node)) or standalone(g.root(node))
        for node in sorted(g.parents)
        if node[0] in ('trial', 'pmid', 'doi')
    }
    return dict(
        nodes=nodes,
        previous=previous,
        records=records,
        register=register,
        members=entries,
        seeds={p[1]: labels.get(g.root(p), '') for p in seeds},
    )


def verify_register(register, plan):
    require(
        digest(as_csv(bench.DEVELOPMENT, register).encode()) == plan['register_sha256'],
        'Controlled review exposure register changed',
    )
    return register


def reserved_families(current):
    """Preserve retired names when distinct older components were joined in this review."""
    return {r['family_id'] for group in (current, citation_review.next_development()) for r in group}


def standalone(node):
    return 'reserved-' + digest('|'.join(node).encode())[:20]


def starting_publications(network=None):
    signed(SEEDS, SEED_HASH)
    seeds = indexed(rows(SEEDS), 'pmid')
    if network is not None:
        require(
            {k: r['doi'] for k, r in seeds.items()}
            == {
                r['pmid']: network['seed_dois'].get(r['pmid'], '')
                for r in network['initial']
                if r['trace'] == 'yes'
            },
            'Different starting publication identity',
        )
    return seeds


def future_register(families, folder=BASE):
    """Keep extra exposures out of *future* panels, without changing previous scores.

    The locked register predates this audit. Keep each disputed alias separately
    blocked, including where the association was rejected. A shared DOI does
    not establish shared participants, authorship, or publication identity.
    """
    result = list(families['register'])
    used = {t for r in result for t in bench.identifiers(r)}
    trials = {r['exposure'] for r in result if not bench.identifiers(r)}
    nodes = families['nodes']

    def include(field, value, reason, related=None):
        node = (field, value)
        if not value or node in used:
            return
        used.add(node)
        family = nodes.get(node) or nodes.get(related) or standalone(related or node)
        item = dict(family_id=family, pmid='', doi='', exposure=reason)
        item[field] = value
        require(bench.identifiers(item) == {node}, 'Invalid withheld identifier')
        result.append(item)

    for r in rows(folder / 'identities.csv'):
        for uid in sorted(parts(r['pmids'])):
            include('pmid', uid, 'Identifier review ' + r['issue'])
        include('doi', r['doi'], 'Withheld association ' + r['issue'])
    for r in rows(folder / 'aliases.csv'):
        name, key = r['target'].split(':', 1)
        if name in ('PMID', 'DOI'):
            include(name.lower(), key, 'Queue identity check')
        include('pmid', r['pmid'], 'Checked publication')
        include('doi', r['doi'], 'Checked alias')
        include('pmid', r['possible_pmid'], 'Unconfirmed alternative identifier')
    for r in rows(folder / 'quality/notices.csv'):
        if r['related'].isdecimal():
            include('pmid', r['related'], 'Publication check ' + r['item'])
    for r in rows(folder / 'extension/selection.csv'):
        include('pmid', r['pmid'], 'Additional publication check')
        include('doi', r['doi'], 'Additional publication alias', pub(r['pmid']))
    for r in rows(folder / 'extension/registry.csv'):
        label = PREFIX + r['registry']
        if label not in trials:
            node = ('trial', r['registry'])
            result.append(
                dict(family_id=nodes.get(node, standalone(node)), pmid='', doi='', exposure=label)
            )
            trials.add(label)
    seeds = starting_publications()
    require(seeds.keys() == families['seeds'].keys(), 'Incomplete starting-publication register')
    for uid, r in seeds.items():
        include('pmid', uid, 'Starting publication')
        include('doi', r['doi'], 'Starting publication alias', pub(uid))
    require(
        digest(as_csv(bench.DEVELOPMENT, result).encode()) == GUARD_HASH,
        'Changed publication or alias protection for future tests',
    )
    return result


def next_development():
    """Only used for future freezes. The historical tests retain their original registers."""
    check_plan()
    plan = check_assessment()
    families = context()
    verify_register(families['register'], plan)
    return future_register(families)
