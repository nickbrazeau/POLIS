"""Account for queue identities and verify the path to every in-depth reading."""

from __future__ import annotations

from collections import Counter, defaultdict
import re
from urllib.parse import urlparse

import benchmark
from catalog import indexed, public_url, require
import controlled_capture as cap
import controlled_queue as cq
from controlled_review import BASE, BATCHES, SHA, ROUTING, check_block, rows
from reference_review import read_time


def identifiers(folder=BASE):
    decisions = indexed(rows(folder / 'identities.csv'), 'doi')
    cases = {r['doi']: r['pmids'] for r in cap.origin('citation-conflicts')}
    issues = {}
    for entry in cap.origin('citation-screening'):
        keys = entry['queue_targets'].split('|')
        if len(keys) == 2 and keys[0].startswith('DOI:') and keys[1].startswith('PMID:'):
            issues[keys[0][4:]] = entry['report_id']
            cases[keys[0][4:]] = keys[1][5:]
    require(len(cases) == 34 and decisions.keys() == cases.keys(), 'Missing citation disputes')
    aliases = {}
    flags = {}
    for doi, r in decisions.items():
        values = cases[doi].split('|')
        label = r['decision']
        chosen = r['accepted_pmid']
        require(
            r['pmids'] == cases[doi]
            and r['issue'] == issues.get(doi, 'citation identifier')
            and label in {'unique', 'shared', 'duplicate', 'reject'}
            and public_url(r['source_url'])
            and r['reason']
            and (not chosen or chosen in values)
            and bool(chosen) == (label == 'unique' or doi in issues),
            'Unsupported identifier decision',
        )
        require(
            len(r['pubmed_sha256'].split('|')) == len(values)
            and all(SHA.fullmatch(x) for x in [r['crossref_sha256'], *r['pubmed_sha256'].split('|')]),
            'Missing identifier receipt',
        )
        if label == 'duplicate':
            aliases.update({uid: min(values, key=int) for uid in values})
        else:
            for uid in values:
                flags[uid] = (
                    'distinct article'
                    if label == 'unique' and uid == chosen
                    else 'shared DOI'
                    if label == 'shared'
                    else 'discard DOI association'
                )
    return list(decisions.values()), aliases, flags


def verified_metadata(folder=BASE):
    receipts = rows(folder / 'receipts.csv')
    evidence = set()
    lookups = defaultdict(set)
    documents = defaultdict(set)
    for r in receipts:
        read_time(r['utc'])
        require(
            SHA.fullmatch(r['sha256'])
            and r['status'] in ('200', '404', '500', '403', '410')
            and urlparse(r['url']).scheme == 'https'
            and not re.search(r'(?i)[?&](api_key|token|signature)=', r['url']),
            'Invalid metadata receipt',
        )
        if r['source'].startswith('Europe PMC '):
            kind = r['source'].split()[-1]
            keys = r['keys'].split('|')
            require(
                r['url'] == cap.search_address(kind, keys) and r['status'] == '200',
                'Incomplete or inconsistent metadata capture',
            )
            lookups[kind].update(keys)
        if r['status'] == '200':
            evidence.add(r['sha256'])
            for k in r['keys'].split('|'):
                documents[r['sha256']].add(k)
    for k, expected in zip(('pmid', 'doi', 'pmc'), cap.target_set()):
        require(expected <= lookups[k], 'Missing queue query')
    aliases = indexed(rows(folder / 'aliases.csv'), 'target')
    metadata = rows(folder / 'metadata.csv')
    require(
        set(aliases) == {r['target'] for r in metadata if r['match'] != 'exact'},
        'Unexplained identifier changes',
    )
    for m in metadata:
        k, uid = m['target'].split(':', 1)
        require(
            k in ('DOI', 'PMC', 'PMID')
            and (k != 'PMID' or uid == m['pmid'])
            and (k != 'PMC' or uid == m['pmcid'])
            and (
                k != 'DOI'
                or uid == m['doi']
                or m['match'] in ('registered redirect', 'bibliographic correction')
            ),
            'Queue publication identity changed',
        )
        if m['target'] in aliases:
            other = aliases[m['target']]
            require(
                all(m[key] == other[key] for key in ('match', 'pmid', 'doi'))
                and all(s in evidence for s in filter(None, other['support'].split('|'))),
                'Unverified queue alias',
            )
        if m['source'] == 'not returned':
            require(
                m['match'] in ('possible alias', 'missing') and not m['flags'] and not m['source_sha256'],
                'Missing record cannot supply evidence',
            )
        else:
            d = m['source_sha256']
            require(
                d in evidence
                and (uid in documents[d] or m['pmid'] in documents[d] or '' in documents[d])
                and (not m['extra_sha256'] or m['extra_sha256'] in evidence),
                'Unverified screening source',
            )
        # A few MED responses contain an incomplete DOI fragment. The
        # original queue uses only their PMID. Never turn a fragment into an alias.
        if k == 'PMID' and m['doi'] and not re.fullmatch(r'10\.\d{4,9}/\S+', m['doi']):
            m['doi'] = ''
            m['invalid_doi'] = True
        benchmark.identifiers(m)
    decisions, aliases, flags = identifiers(folder)
    for r in decisions:
        require(
            {r['crossref_sha256'], *r['pubmed_sha256'].split('|')} <= evidence,
            'Missing identifier evidence',
        )
    return metadata, decisions, aliases, flags, evidence


def triage(vote):
    pair = vote['votes']
    return (pair['first']['triage'], pair['second']['triage'])


def canonical(m, duplicates):
    """Use exact PMIDs and independently verified publication duplicates. Never coalesce a shared DOI."""
    if m['pmid']:
        return 'PMID:' + duplicates.get(m['pmid'], m['pmid'])
    return 'DOI:' + m['doi'] if m['doi'] else m['target']


def check_link(m, r):
    file = r['file']
    require(
        file['metadata_sha256'] == m['source_sha256']
        and file['extra_sha256'] == m['extra_sha256']
        and benchmark.identifiers(file) == benchmark.identifiers(m),
        'Review refers to a different record',
    )


def verify_queue(full, folder=BASE):
    metadata, identities, duplicates, flags, evidence = verified_metadata(folder)
    route = cq.routing(metadata)
    mapping = cq.groups(route)
    votes = {}
    for b in ROUTING:
        records = check_block(b, folder)
        require(
            {k for block, k in mapping.values() if block == b} == records.keys(), 'Changed triage batch'
        )
        votes.update(records)
    lookup = {}
    for b in BATCHES:
        entries = rows(folder / b / 'priorities.csv')
        require(
            {r['item'] for r in entries} == {k for k, v in full.items() if v['file']['block'] == b},
            'Missing clinical review assignment',
        )
        for r in entries:
            require(r['target'] not in lookup, 'Duplicate full reading')
            lookup[r['target']] = r['item']
    groups = Counter(canonical(r, duplicates) for r in metadata)
    queue = []
    escalated = set()
    for m, r in zip(metadata, route):
        key = m['target']
        block, k = mapping.get(key, ('', ''))
        a, b = '', ''
        if k:
            v = votes[k]
            check_link(m, v)
            a, b = triage(v)
        reading = lookup.get(key, '')
        deeper = (k and (a != 'X' or b != 'X')) or r['selection'] == 'full reading'
        require(bool(reading) == bool(deeper), 'Missed escalation or unplanned assignment')
        if reading:
            escalated.add(key)
            check_link(m, full[reading])
        pub = canonical(m, duplicates)
        if m.get('invalid_doi'):
            identity = 'ignore malformed DOI'
        elif groups[pub] > 1:
            identity = 'same publication'
        elif m['pmid'] in flags:
            identity = flags[m['pmid']]
        else:
            identity = m['match']
        queue.append(
            dict(
                **r,
                publication=pub,
                identity=identity,
                source=m['source'],
                year=m['year'],
                text='abstract'
                if 'abstract' in m['flags'].split('|')
                else 'title'
                if 'title' in m['flags'].split('|')
                else 'missing',
                notice=m['notices'],
                triage=k,
                triage_first=a,
                triage_second=b,
                reading=reading,
            )
        )
    require(escalated == lookup.keys(), 'Unmatched clinical review')
    for data in full.values():
        f = data['file']
        require(
            all(f[k] in evidence for k in ('metadata_sha256', 'extra_sha256', 'article_sha256') if f[k]),
            'Untraced reading material',
        )
    return dict(metadata=metadata, identities=identities, queue=queue, triage=votes, duplicates=duplicates)
