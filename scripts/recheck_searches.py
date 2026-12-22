#!/usr/bin/env python3
"""Replay the saved bibliographic queries and report changes to the identifier sets.

Reads public metadata only. Does not edit the pinned snapshot or classify new hits.
Pass query IDs to check a subset. The default is all saved queries.
"""
import argparse
from collections import defaultdict
import json
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from catalog import catalog, indexed, require

NCBI = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
TRIALS = 'https://clinicaltrials.gov/api/v2/studies'
EBI = 'https://www.ebi.ac.uk/'
DATACITE = 'https://api.datacite.org/dois'
ENTREZ = {'PubMed': 'pubmed', 'GEO DataSets': 'gds', 'BioProject': 'bioproject'}


def request(base, params):
    """Use modest request rates and retry transient metadata-service errors."""
    url = base + '?' + urlencode(params)
    for attempt in range(3):
        time.sleep(0.42 if base.startswith(NCBI) else 0.15)
        try:
            req = Request(
                url, headers={'User-Agent': 'POLIS-bibliography/1.0', 'Accept': 'application/json'}
            )
            with urlopen(req, timeout=55) as response:
                return json.load(response)
        except (OSError, ValueError) as exc:
            if isinstance(exc, HTTPError) and exc.code not in (408, 429, 500, 502, 503, 504):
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


def ncbi(db, term, details=None):
    # 5,000 was the original search ceiling. A larger future set needs an explicit review.
    result = request(NCBI + 'esearch.fcgi', {'db': db, 'term': term, 'retmode': 'json', 'retmax': 5000})[
        'esearchresult'
    ]
    require(
        not result.get('ERROR') and not result.get('errorlist'),
        f"NCBI error for {db}: {result.get('ERROR') or result.get('errorlist')}",
    )
    warnings = {k: v for k, v in result.get('warninglist', {}).items() if v}
    require(not warnings, f'NCBI query needs review for {db}: {warnings}')
    if details is not None:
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


def clinic(term):
    filters = json.loads(term)
    params = {**filters, 'pageSize': 500, 'countTotal': 'true', 'fields': 'NCTId'}
    ids, tokens = [], set()
    while True:
        result = request(TRIALS, params)
        ids.extend(r['protocolSection']['identificationModule']['nctId'] for r in result['studies'])
        token = result.get('nextPageToken')
        if not token:
            return complete(ids, result['totalCount'], 'ClinicalTrials.gov')
        require(token not in tokens, 'Repeated page token')
        tokens.add(token)
        params['pageToken'] = token


def archive(kind, term):
    page = 0 if kind == 'PRIDE' else 1
    ids = []
    while True:
        if kind == 'ArrayExpress':
            r = request(
                EBI + 'biostudies/api/v1/ArrayExpress/search',
                {'query': term, 'pageSize': 100, 'page': page},
            )
            batch = [v.get('accession') or v.get('accno') for v in r['hits']]
            count = int(r['totalHits'])
        elif kind == 'PRIDE':
            r = request(
                EBI + 'pride/ws/archive/v2/search/projects',
                {'keyword': term, 'pageSize': 40, 'page': page},
            )
            if isinstance(r, list):
                # A list-only API response provides no total. Never accept an ambiguous full page.
                require(len(r) < 40, 'PRIDE returned a full page with no pagination metadata')
                return complete([v['accession'] for v in r], len(r), kind)
            count = int(r['page']['totalElements'])
            batch = [v['accession'] for v in r.get('_embedded', {}).get('projects', [])]
        elif kind == 'DataCite':
            params = {
                'query': term,
                'page[size]': 200,
                'fields[dois]': 'titles,publicationYear,publisher,types,relatedIdentifiers,creators',
            }
            if page > 1:
                params['page[number]'] = page
            r = request(DATACITE, params)
            count = int(r['meta']['total'])
            batch = [v['id'] for v in r['data']]
        else:
            raise ValueError(f'Unsupported archive {kind}')
        ids.extend(batch)
        if not batch or len(ids) >= count:
            return complete(ids, count, kind)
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
            live = search(queries[qid])
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f'{qid} incomplete ({exc}). Saved results unchanged.', file=sys.stderr, flush=True)
            failed += 1
            continue
        old = found[qid]
        print(
            f'{qid}  {len(old)} saved  {len(live)} live  +{len(live-old)}  -{len(old-live)}', flush=True
        )
        if live != old:
            changed += 1
            print(
                json.dumps(
                    {'query_id': qid, 'added': sorted(live - old), 'removed': sorted(old - live)}
                ),
                flush=True,
            )
    print(f'{len(only or queries)} queries. {failed} incomplete. {changed} changed. No files written.')
    return 2 if failed else int(bool(changed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('ids', nargs='*', help='Query IDs from data/review/queries.csv')
    args = parser.parse_args()
    d = catalog()
    unknown = set(args.ids) - {r['query_id'] for r in d['queries']}
    if unknown:
        parser.error(f'Unknown query IDs {sorted(unknown)}')
    return compare(d, args.ids)


if __name__ == '__main__':
    raise SystemExit(main())
