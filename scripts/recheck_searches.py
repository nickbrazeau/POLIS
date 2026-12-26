#!/usr/bin/env python3
"""Replay the saved bibliographic queries and report changes to the identifier sets.

Reads public metadata only. Does not edit the pinned snapshot or classify new hits.
Pass query IDs to check a subset. The default includes both broad vaccine routes.
"""

import argparse
from collections import defaultdict
import json
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import Request, urlopen

from catalog import catalog, indexed, require

NCBI = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
TRIALS = 'https://clinicaltrials.gov/api/v2/studies'
EBI = 'https://www.ebi.ac.uk/'
DATACITE = 'https://api.datacite.org/dois'
ENTREZ = {'PubMed': 'pubmed', 'GEO DataSets': 'gds', 'BioProject': 'bioproject'}
PUBMED_LIMIT = 9999


def request(base, params, *, with_headers=False):
    """Use modest request rates and retry transient metadata-service errors."""
    url = base + '?' + urlencode(params)
    for attempt in range(3):
        time.sleep(0.42 if base.startswith(NCBI) else 0.15)
        try:
            req = Request(
                url, headers={'User-Agent': 'POLIS-bibliography/1.0', 'Accept': 'application/json'}
            )
            with urlopen(req, timeout=55) as response:
                data = json.load(response)
                return (data, response.headers) if with_headers else data
        except (OSError, ValueError) as exc:
            if isinstance(exc, HTTPError):
                exc.close()
                if exc.code not in (408, 429, 500, 502, 503, 504):
                    raise
            if attempt == 2:
                raise
            time.sleep(2 ** (attempt + 1))


def complete(ids, count, label):
    unique = set(ids)
    require(
        len(ids) == len(unique) == count and all(unique),
        f'{label} returned {len(unique)} unique identifiers for {count} reported matches',
    )
    return unique


def validate_pubmed_page(result, ids):
    """A complete array of PMIDs must start at zero and fit in the returned page."""
    require(
        re.fullmatch(r'0|[1-9][0-9]*', str(result.get('count')))
        and str(result.get('retstart')) == '0'
        and isinstance(ids, list)
        and all(isinstance(k, str) and re.fullmatch('[1-9][0-9]*', k) for k in ids)
        and len(ids) == int(result['count']) <= PUBMED_LIMIT,
        'Oversized, offset, truncated or invalid PubMed result. Check partitions before promotion.',
    )


def ncbi(db, term, details=None, *, allow_empty_diagnostic=False):
    # Both broad vaccine routes exceed 5,000. Never accept a partial first page.
    limit = PUBMED_LIMIT if db == 'pubmed' else 5000
    result = request(
        NCBI + 'esearch.fcgi', {'db': db, 'term': term, 'retmode': 'json', 'retmax': limit}
    )['esearchresult']
    require(
        not result.get('ERROR') and not result.get('errorlist'),
        f'NCBI error for {db}: {result.get("ERROR") or result.get("errorlist")}',
    )
    warnings = {k: v for k, v in result.get('warninglist', {}).items() if v}
    # Only post-score checks on small, known PMID lists can expect an explicit zero-result message.
    empty = (
        allow_empty_diagnostic and db == 'pubmed' and str(result.get('count')) == '0'
        and warnings == {'outputmessages': ['No items found.']}
    )
    require(not warnings or empty, f'NCBI query needs review for {db}: {warnings}')
    if db == 'pubmed':
        validate_pubmed_page(result, result.get('idlist'))
    if details is not None:
        if empty:
            details['empty_message'] = 'No items found.'
        require(result.get('querytranslation'), f'No translated query returned for {db}')
        details['translation'] = result['querytranslation']
    n, ids = int(result['count']), result['idlist']
    if db == 'pubmed':
        return complete(ids, n, db)
    complete(ids, n, db)
    field = 'accession' if db == 'gds' else 'project_acc'
    accessions = []
    for start in range(0, n, 65):
        group = ids[start : start + 65]
        summary = request(NCBI + 'esummary.fcgi', {'db': db, 'id': ','.join(group), 'retmode': 'json'})[
            'result'
        ]
        accessions.extend(summary[k][field] for k in group)
    return complete(accessions, n, db)


def check_grouping(query):
    """Reject mixed AND/OR within a single group, ignoring field tags and quoted literals."""
    if query.lstrip().startswith('{'):
        params = json.loads(query)
        require(isinstance(params, dict) and params, 'Empty registry query')
        for value in params.values():
            require(isinstance(value, str) and value.strip(), 'Invalid registry query')
            check_grouping(value)
        return
    groups = [set()]
    for token in re.findall(r'"(?:[^"\\]|\\.)*"|\[[^\]]*\]|[()"]|\b(?:AND|OR)\b', query):
        if token == '(':
            groups.append(set())
        elif token == ')':
            require(len(groups) > 1, 'Unmatched closing parenthesis')
            groups.pop()
        elif token == '"':
            raise ValueError('Unclosed quotation mark')
        elif token in ('AND', 'OR'):
            groups[-1].add(token)
            require(len(groups[-1]) == 1, 'Use parentheses to separate AND and OR')
    require(len(groups) == 1, 'Unclosed parenthesis')


def reported_total(value, label, previous=None):
    """Retain the first denominator throughout the capture, including a reported zero."""
    require(
        isinstance(value, (int, str)) and str(value).isdecimal(), f'{label} missing or invalid total'
    )
    total = int(value)
    require(previous is None or total == previous, f'{label} total changed during pagination')
    return total


def extend_page(ids, batch, total, label):
    require(len(ids) + len(batch) <= total, f'{label} exceeded reported total')
    require(batch or len(ids) == total, f'{label} empty page before reported total')
    require(
        len(set(batch)) == len(batch) and ids.isdisjoint(batch),
        f'{label} duplicate identifier during pagination',
    )
    require(
        all(isinstance(i, str) and i.strip() == i and i for i in batch), f'{label} invalid identifier'
    )
    ids.update(batch)


def clinic(term):
    params = {**json.loads(term), 'pageSize': 500, 'countTotal': 'true', 'fields': 'NCTId'}
    ids, tokens, total = set(), set(), None
    while True:
        result = request(TRIALS, params)
        # The API supplies totalCount on the first page only.
        if total is None or 'totalCount' in result:
            total = reported_total(result.get('totalCount'), 'ClinicalTrials.gov', total)
        batch = [r['protocolSection']['identificationModule']['nctId'] for r in result['studies']]
        extend_page(ids, batch, total, 'ClinicalTrials.gov')
        token = result.get('nextPageToken')
        if not token:
            return complete(ids, total, 'ClinicalTrials.gov')
        require(token not in tokens, 'Repeated page token')
        require(len(ids) < total, 'ClinicalTrials.gov next page after reported total')
        tokens.add(token)
        params = {**params, 'pageToken': token}


def pride_page(term, page):
    data, headers = request(
        EBI + 'pride/ws/archive/v2/search/projects',
        {'keyword': term, 'pageSize': 40, 'page': page},
        with_headers=True,
    )
    value = headers.get('total_records')
    if isinstance(data, list):
        return [v['accession'] for v in data], reported_total(value, 'PRIDE')
    total = reported_total(data['page']['totalElements'], 'PRIDE')
    if value is not None:
        reported_total(value, 'PRIDE', total)
    return [v['accession'] for v in data.get('_embedded', {}).get('projects', [])], total


def next_cursor(link, seen):
    """Use only the cursor from the service. Retain the original endpoint and query."""
    require(isinstance(link, str), 'DataCite cursor missing before reported total')
    u = urlsplit(link)
    require(
        (u.scheme, u.netloc, u.path) == ('https', 'api.datacite.org', '/dois'),
        'Unexpected DataCite cursor destination',
    )
    values = parse_qs(u.query).get('page[cursor]', [])
    require(len(values) == 1 and values[0] not in seen, 'Missing or repeated DataCite cursor')
    seen.add(values[0])
    return values[0]


def archive(kind, term):
    page = 0 if kind == 'PRIDE' else 1
    cursor, seen = '1', {'1'}
    ids, total = set(), None
    while True:
        if kind == 'ArrayExpress':
            r = request(
                EBI + 'biostudies/api/v1/ArrayExpress/search',
                {'query': term, 'pageSize': 100, 'page': page},
            )
            batch = [v.get('accession') or v.get('accno') for v in r['hits']]
            count = r['totalHits']
        elif kind == 'PRIDE':
            batch, count = pride_page(term, page)
        elif kind == 'DataCite':
            r = request(
                DATACITE,
                {
                    'query': term,
                    'page[size]': 200,
                    'page[cursor]': cursor,
                    'fields[dois]': 'titles,publicationYear,publisher,types,relatedIdentifiers,creators',
                },
            )
            count = r['meta']['total']
            batch = [v['id'] for v in r['data']]
        else:
            raise ValueError(f'Unsupported archive {kind}')
        total = reported_total(count, kind, total)
        extend_page(ids, batch, total, kind)
        if len(ids) == total:
            return ids
        if kind == 'DataCite':
            cursor = next_cursor(r.get('links', {}).get('next'), seen)
        page += 1


def search(q, details=None):
    kind, term = q['database'], q['query']
    if kind in ENTREZ:
        return ncbi(ENTREZ[kind], term, details)
    if kind == 'ClinicalTrials.gov':
        return clinic(term)
    return archive(kind, term)


def compare(d, only=()):
    queries = indexed(d['queries'], 'query_id')
    found = defaultdict(set)
    for hit in d['hits']:
        for qid in hit['query_ids']:
            found[qid].add(hit['identifier'])
    failed, changed = 0, 0
    for qid in only or queries:
        try:
            details = {}
            live = search(queries[qid], details)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
            print(f'{qid} incomplete ({exc}). Saved results unchanged.', file=sys.stderr, flush=True)
            failed += 1
            continue
        old = found[qid]
        print(
            f'{qid}  {len(old)} saved  {len(live)} live  +{len(live - old)}  -{len(old - live)}',
            flush=True,
        )
        before = d.get('search_run', {}).get('queries', {}).get(qid, {})
        translated = before.get('translation') != details.get('translation')
        if live != old or translated:
            changed += 1
            print(
                json.dumps(
                    {'query_id': qid, 'added': sorted(live - old), 'removed': sorted(old - live),
                     'translation_changed': translated}
                ),
                flush=True,
            )
    print(f'{len(only or queries)} queries. {failed} incomplete. {changed} changed. No files written.')
    return 2 if failed else int(bool(changed))


def main():
    from active_search import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ids', nargs='*', help='Query IDs from the selected search')
    parser.add_argument('--original', action='store_true', help='Compare the 46 archived queries only')
    args = parser.parse_args()
    d = catalog() if args.original else load()
    unknown = set(args.ids) - {r['query_id'] for r in d['queries']}
    if unknown:
        parser.error(f'Unknown query IDs {sorted(unknown)}')
    return compare(d, args.ids)


if __name__ == '__main__':
    raise SystemExit(main())
