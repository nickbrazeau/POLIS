#!/usr/bin/env python3
"""Exploratory public metadata searches. Keep results outside the formal screening ledger."""

import argparse
from collections import Counter
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from catalog import catalog, require
from audit_identifiers import read as read_aliases, validate_aliases, HEADER as ALIAS_HEADER
from refresh import now
from recheck_searches import reported_total, extend_page, request
from screening import candidates, as_csv

EUROPE = 'https://www.ebi.ac.uk/europepmc/webservices/rest/'
EUCTR = 'https://www.clinicaltrialsregister.eu/ctr-search/search'
CROSSREF = 'https://api.crossref.org/works'
ALEX = 'https://api.openalex.org/works'
COLUMNS = ('route', 'position', 'namespace', 'identifier', 'pmid', 'doi', 'pmcid', 'queue_match')
REFERENCES = (
    '10.1038/s41541-026-01601-x',
    '10.1038/s41597-026-08752-5',
    '10.12688/f1000research.162267.1',
)
TRIAL_DOI = re.compile(r'10\.1186/(isrctn[0-9]{8})', re.I)


def routes():
    for key, term in (
        ('ep-title', '(TITLE_ABS:"influenza challenge" OR TITLE_ABS:"human influenza challenge")'),
        ('ep-text', 'BODY:"influenza challenge" AND HAS_FT:Y'),
        (
            'ep-preprint',
            '(TITLE_ABS:"influenza challenge" OR TITLE_ABS:"human influenza challenge") AND SRC:PPR',
        ),
    ):
        yield (
            key,
            EUROPE + 'search',
            dict(query=term, format='json', resultType='lite', pageSize=200),
            'cursor',
        )
    yield (
        'oa-text',
        ALEX,
        {'search': '"human influenza challenge"', 'per_page': 100, 'select': 'id,doi,ids'},
        'basic',
    )
    for pmid in ('18230677', '36219704'):
        for direction in ('references', 'citations'):
            yield (
                'ep-' + direction + '-' + pmid,
                EUROPE + 'MED/' + pmid + '/' + direction,
                dict(format='json', pageSize=200),
                'citation',
            )
    yield 'eu-register', EUCTR, dict(query='influenza AND challenge'), 'euctr'
    yield (
        'cr-register',
        CROSSREF,
        {
            'query.title': 'influenza challenge',
            'filter': 'prefix:10.1186,type:dataset',
            'select': 'DOI',
            'rows': 200,
        },
        'registry',
    )
    # Development-only ranked probes. Deliberately bounded and never treated as complete.
    for key, query, since in (
        ('cr-recent', 'human influenza challenge', '2026-11-01'),
        ('cr-resource', 'respiratory longitudinal gene expression dataset', '2026-11-01'),
        ('cr-collection', 'respiratory transcriptome datasets', '2025-01-01'),
    ):
        yield (
            key,
            CROSSREF,
            {
                'query.title': query,
                'rows': 100,
                'select': 'DOI',
                'filter': f'from-pub-date:{since},until-pub-date:2026-12-22',
            },
            'ranked',
        )


def item(namespace, key, pmid='', doi='', pmcid=''):
    require(namespace and key, 'Missing identifier or namespace')
    return dict(
        namespace=namespace, identifier=key, pmid=pmid or '', doi=(doi or '').lower(), pmcid=pmcid or ''
    )


def europe_item(row):
    source, key = row['source'], row['id']
    return item(
        source,
        key,
        key if source == 'MED' else row.get('pmid'),
        row.get('doi'),
        key if source == 'PMC' else row.get('pmcid'),
    )


def openalex_item(row):
    identifiers = row.get('ids') or {}

    def tail(name):
        return (identifiers.get(name) or '').rstrip('/').split('/')[-1]

    require(row['id'].startswith('https://openalex.org/W'), 'Invalid OpenAlex work')
    doi = (row.get('doi') or '').removeprefix('https://doi.org/')
    return item('OpenAlex', row['id'].rsplit('/', 1)[-1], tail('pmid'), doi, tail('pmcid'))


def parse_euctr(markup, page):
    plain = ' '.join(re.sub('<[^>]+>', ' ', markup).split())
    found = re.search(r'([\d,]+) result\(s\) found.*?Displaying page (\d+) of (\d+)', plain, re.I)
    require(found and int(found[2]) == page, 'Unexpected EU register page')
    total = int(found[1].replace(',', ''))
    keys = re.findall(r'EudraCT Number:</span>\s*(\d{4}-\d{6}-\d{2})', markup, re.I)
    return total, [item('EudraCT', k) for k in keys], int(found[3])


def euctr(params, page):
    time.sleep(0.5)
    url = EUCTR + '?' + urlencode({**params, 'page': page})
    with urlopen(
        Request(url, headers={'User-Agent': 'POLIS-bibliography/1.0'}), timeout=45
    ) as response:
        return parse_euctr(response.read().decode('utf-8', 'replace'), page)


def fetch_route(key, base, params, kind):
    """Reconcile each page, including unresolved reference slots. Never follow remote paging URLs."""
    cursor = '*'
    cursors = set()
    total = pages = None
    seen = set()
    output = []
    page = 0
    while True:
        page += 1
        if kind == 'euctr':
            size, batch, last = euctr(params, page)
            pages = reported_total(last, key, pages)
            require(page <= pages, 'Exceeded reported EU register pages')
        elif kind == 'basic':
            require(page * params['per_page'] <= 10000, 'OpenAlex basic paging limit reached')
            data = request(base, {**params, 'page': page})
            size = data['meta']['count']
            require(
                size <= 10000 and page == data['meta']['page'], 'OpenAlex needs a reviewed search split'
            )
            batch = [openalex_item(x) for x in data['results']]
        elif kind == 'cursor':
            require(cursor and cursor not in cursors, 'Missing or repeated cursor')
            cursors.add(cursor)
            data = request(base, {**params, 'cursorMark': cursor})
            size = data['hitCount']
            batch = [europe_item(x) for x in data['resultList']['result']]
            cursor = data.get('nextCursorMark')
        elif kind == 'citation':
            data = request(base, {**params, 'page': page})
            size = data['hitCount']
            direction = base.rsplit('/', 1)[1][:-1]
            parent = key.rsplit('-', 1)[1]
            require(data['request']['id'] == parent, 'Unmatched citation parent')
            batch = []
            for row in data.get(direction + 'List', {}).get(direction, []):
                if row.get('source') and row.get('id'):
                    batch.append(europe_item(row))
                else:
                    require(direction == 'reference' and row.get('citedOrder'), 'Untraceable reference')
                    batch.append(item('Reference position', parent + '#' + str(row['citedOrder'])))
        elif kind in ('ranked', 'registry'):
            data = request(base, params)['message']
            size = data['total-results']
            batch = []
            for r in data['items']:
                doi = r['DOI'].lower()
                match = TRIAL_DOI.fullmatch(doi)
                if kind == 'registry' and match:
                    batch.append(item('ISRCTN', match[1].upper(), doi=doi))
                else:
                    batch.append(item('DOI', doi, doi=doi))
            require(len(batch) == min(params['rows'], size), 'Short Crossref page')
            require(
                kind == 'ranked' or size <= params['rows'],
                'Split the registry query before it is truncated',
            )
        else:
            raise ValueError('Unknown supplementary method')
        total = reported_total(size, key, total)
        extend_page(seen, [r['namespace'] + '/' + r['identifier'] for r in batch], total, key)
        output.extend(batch)
        if kind == 'ranked' or len(output) == total:
            require(pages is None or page == pages, 'EU register number of pages disagrees')
            break
    return total, page, output


def queue_keys(frame, rows):
    aliases = set()
    for db, k in frame:
        if db in ('DataCite', 'DOI'):
            aliases.add(('DOI', k.lower()))
        if db == 'ISRCTN':
            aliases.add(('DOI', '10.1186/' + k.lower()))
    for r in rows:
        if ('PubMed', r['pmid']) in frame:
            for db, key in (('DOI', 'doi'), ('PubMed Central', 'pmcid')):
                aliases.update((db, alias) for alias in r[key].split('|') if alias)
    return set(frame) | aliases


def overlap(row, keys):
    aliases = [
        (row['namespace'], row['identifier']),
        ('PubMed', row['pmid']),
        ('DOI', row['doi']),
        ('PubMed Central', row['pmcid']),
    ]
    return (
        'yes'
        if any(k and (db, k) in keys for db, k in aliases)
        else 'unresolved'
        if row['namespace'] == 'Reference position'
        else 'no'
    )


def digest(rows):
    return sha256(as_csv(COLUMNS, rows).encode()).hexdigest()


def capture(d, folder, aliases):
    validate_aliases(d, aliases)
    folder.mkdir(parents=True, exist_ok=False)
    frame = candidates(d)
    keys = queue_keys(frame, aliases)
    (folder / 'aliases.csv').write_text(as_csv(ALIAS_HEADER, aliases), encoding='utf-8')
    (folder / 'frame.csv').write_text(
        as_csv(('database', 'identifier'), [dict(database=db, identifier=k) for db, k in frame]),
        encoding='utf-8',
    )
    meta = dict(edition=d['snapshot']['version'], status='Exploratory', started_utc=now(), routes={})
    output = []
    for key, base, params, kind in routes():
        record = dict(endpoint=base, parameters=params, method=kind, started_utc=now())
        meta['routes'][key] = record
        try:
            total, pages, collected = fetch_route(key, base, params, kind)
            rows = [
                dict(route=key, position=str(i), **r, queue_match=overlap(r, keys))
                for i, r in enumerate(collected, 1)
            ]
            record.update(
                reported=total,
                pages=pages,
                captured=len(rows),
                matches=dict(Counter(r['queue_match'] for r in rows)),
                selection='Top 100' if kind == 'ranked' else 'All returned',
                sha256=digest(rows),
            )
            output.extend(rows)
            print(key, total, len(rows), record['matches'], flush=True)
        except (OSError, ValueError, KeyError, TypeError) as e:
            record.update(error=type(e).__name__, http_status=getattr(e, 'code', None))
            print(key, type(e).__name__, str(e)[:160], file=sys.stderr, flush=True)
        record.update(finished_utc=now())
    meta.update(finished_utc=now())
    (folder / 'run.json').write_text(
        json.dumps(meta, indent=2, ensure_ascii=False) + '\n', encoding='utf-8'
    )
    (folder / 'occurrences.csv').write_text(as_csv(COLUMNS, output), encoding='utf-8')
    return int(any('error' in r for r in meta['routes'].values()))


def read_rows(path, fields):
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == fields, 'Unexpected saved header')
        result = list(reader)
    require(
        all(
            None not in r
            and all(
                isinstance(v, str)
                and v.strip() == v
                and not v.startswith(('=', '+', '-', '@'))
                and '\n' not in v
                and '\r' not in v
                for v in r.values()
            )
            for r in result
        ),
        'Unsafe saved identifier',
    )
    return result


def verify(folder, d=None, initial=False):
    """Check the saved evidence and denominators without requesting mutable data."""
    base = folder / 'initial' if initial else folder
    meta = json.loads((base / 'run.json').read_text(encoding='utf-8'))
    frame = read_rows(folder / 'frame.csv', ('database', 'identifier'))
    keys = {(r['database'], r['identifier']) for r in frame}
    require(len(keys) == len(frame), 'Repeated identifier in saved frame')
    aliases = read_aliases(folder / 'aliases.csv')
    require(
        len(aliases) == sum(db == 'PubMed' for db, _ in keys)
        and {row['pmid'] for row in aliases} == {k for db, k in keys if db == 'PubMed'},
        'Incomplete PMID alias register',
    )
    if d and d['snapshot']['version'] == meta['edition']:
        require(keys == set(candidates(d)), 'Saved screening frame differs from declared edition')
        validate_aliases(d, aliases)
    comparison = queue_keys(keys, aliases)
    rows = read_rows(base / 'occurrences.csv', COLUMNS)
    require(
        meta['status'] == 'Exploratory' and set(meta['routes']) == {t[0] for t in routes()},
        'Changed supplementary routes',
    )
    require(all(r['route'] in meta['routes'] for r in rows), 'Unknown saved route')
    ledger = {}
    for key, endpoint, params, kind in routes():
        saved = meta['routes'][key]
        require(saved['endpoint'] == endpoint and saved['parameters'] == params, 'Saved route changed')
        require(
            meta['started_utc']
            <= saved['started_utc']
            <= saved['finished_utc']
            <= meta['finished_utc'],
            'Saved search chronology is inconsistent',
        )
        group = [r for r in rows if r['route'] == key]
        if initial and key == 'oa-text':
            require(not group and saved.get('error') == 'HTTPError', 'Preserve failed OpenAlex attempt')
            continue
        require(
            'error' not in saved and saved['method'] == kind and saved['pages'] >= 1,
            'Missing capture or unexpected source method',
        )
        actual = len(group)
        expected = min(saved['reported'], params['rows']) if kind == 'ranked' else saved['reported']
        require(
            actual == expected == saved['captured'] and digest(group) == saved['sha256'],
            f'{key} saved identifiers or totals changed',
        )
        require(
            saved['selection'] == ('Top 100' if kind == 'ranked' else 'All returned'),
            'Incorrect retrieval limit',
        )
        require(
            Counter(r['queue_match'] for r in group) == saved['matches'], 'Queue overlap count changed'
        )
        require(
            [x['position'] for x in group] == [str(i + 1) for i in range(actual)], 'Invalid positions'
        )
        identifiers = {(r['namespace'], r['identifier']) for r in group}
        require(len(identifiers) == actual, 'Duplicate result within a route')
        if not initial:
            require(
                all(overlap(row, comparison) == row['queue_match'] for row in group),
                'Match differs from frozen queue and public aliases',
            )
        ledger[key] = identifiers
    return ledger


def differences(first, second):
    """Keep exact additions and losses separate from unavailable routes."""
    return {
        k: dict(added=sorted(second[k] - first[k]), removed=sorted(first[k] - second[k]))
        for k in sorted(first.keys() & second.keys())
        if first[k] != second[k]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--aliases', type=Path, help='Current audit_identifiers.py output')
    parser.add_argument('--verify', action='store_true', help='Verify a saved directory offline')
    args = parser.parse_args()
    if args.verify:
        d = catalog()
        after = verify(args.output, d)
        print(f'Checked {len(after)} supplementary routes.')
        if (args.output / 'initial').is_dir():
            first = verify(args.output, d, initial=True)
            print('Earlier unavailable routes', sorted(after.keys() - first.keys()))
            print(json.dumps(differences(first, after), indent=2))
        return 0
    if not args.aliases:
        parser.error('--aliases is required for a new capture')
    return capture(catalog(), args.output, read_aliases(args.aliases))


if __name__ == '__main__':
    raise SystemExit(main())
