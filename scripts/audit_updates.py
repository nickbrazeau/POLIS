#!/usr/bin/env python3
"""Compare Crossref notice links with the dated bibliography. Do not change study decisions."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from urllib.error import HTTPError
from urllib.parse import quote

from catalog import DATA, catalog, indexed, require
from recheck_searches import request

WORKS = 'https://api.crossref.org/works'
BATCH = 20
DIRECTIONS = ('update-to', 'updated-by')
SELECT = 'DOI,' + ','.join(DIRECTIONS)


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def relations(item):
    result = []
    for direction in DIRECTIONS:
        for link in item.get(direction, []):
            require(link.get('type') and link.get('DOI'), 'Incomplete Crossref notice')
            result.append(
                dict(
                    direction=direction,
                    doi=link['DOI'].lower(),
                    kind=link['type'],
                    provenance=link.get('source', 'unspecified'),
                )
            )
    return sorted(result, key=lambda x: tuple(x[k] for k in ('direction', 'doi', 'kind', 'provenance')))


def retrieve(dois, fetch=request):
    """Fallback to individual lookup for each omission, including DOIs with a filter delimiter."""
    queried = sorted(k for k in dois if ',' not in k)
    output = {}
    for i in range(0, len(queried), BATCH):
        group = queried[i : i + BATCH]
        page = fetch(
            WORKS, dict(filter=','.join('doi:' + k for k in group), rows=len(group), select=SELECT)
        )['message']
        require(
            page['total-results'] == len(page['items']) <= len(group), 'Crossref response truncated'
        )
        for item in page['items']:
            doi = item['DOI'].lower()
            require(doi in group and doi not in output, 'Unrequested or repeated DOI')
            output[doi] = dict(route='filter', links=relations(item))
    for key in sorted(set(dois) - output.keys()):
        try:
            item = fetch(WORKS + '/' + quote(key, safe='/'), {})['message']
        except HTTPError as error:
            error.close()
            if error.code != 404:
                raise
            output[key] = dict(route='lookup returned 404', links=[])
            continue
        identifier = item['DOI'].lower()
        if identifier != key:
            # A DOI alias needs independent resolution. Never import a different item's notices.
            output[key] = dict(route='lookup returned different DOI', candidate=identifier, links=[])
        else:
            output[key] = dict(route='lookup', links=relations(item))
    return output


def capture(d, fetch=request):
    items = indexed(d['bibliography'], 'pmid')
    mapping = {k: (r['doi'] or '').lower() for k, r in items.items()}
    report = dict(
        edition=d['snapshot']['version'],
        endpoint=WORKS,
        started_utc=stamp(),
        batch_size=BATCH,
        fields=SELECT,
        pmids=mapping,
    )
    report['records'] = retrieve(set(mapping.values()) - {''}, fetch)
    report['finished_utc'] = stamp()
    return report


def validate_saved(d, report):
    require(
        report['endpoint'] == WORKS and report['fields'] == SELECT and report['batch_size'] == BATCH,
        'Crossref audit definition changed',
    )
    mapping = {r['pmid']: (r['doi'] or '').lower() for r in d['bibliography']}
    require(
        report['edition'] == d['snapshot']['version']
        and report['pmids'] == mapping
        and set(report['records']) == set(mapping.values()) - {''},
        'Unreconciled bibliography or DOI frame',
    )
    start, finish = (
        datetime.fromisoformat(report[k].replace('Z', '+00:00'))
        for k in ('started_utc', 'finished_utc')
    )
    require(
        start <= finish and finish.date().isoformat() <= d['snapshot']['reviewed_utc'],
        'Notice audit dates',
    )
    for record in report['records'].values():
        status = record['route']
        require(
            status in ('filter', 'lookup', 'lookup returned 404', 'lookup returned different DOI')
            and not (status.startswith('lookup returned') and record['links'])
            and bool(record.get('candidate')) == (status == 'lookup returned different DOI'),
            'Invalid DOI route',
        )
        for entry in record['links']:
            require(
                entry['direction'] in DIRECTIONS
                and entry['kind']
                and entry['doi']
                and entry['provenance'],
                'Untraceable update link',
            )


def differences(a, b):
    for table in ('pmids', 'records'):
        first, second = a[table], b[table]
        for key in sorted(first.keys() | second.keys()):
            if first.get(key) != second.get(key):
                yield table, key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument(
        '--compare',
        type=Path,
        help='Saved report for comparison, otherwise use the current history if available',
    )
    args = parser.parse_args()
    if args.output.exists():
        parser.error('Use a new output file')
    d = catalog()
    previous = args.compare or DATA / 'review/history' / d['snapshot']['version'] / 'updates.json'
    if not args.compare and not previous.is_file():
        previous = DATA / 'review/history' / d['snapshot']['search_version'] / 'updates.json'
    try:
        report = capture(d)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as f:
            f.write(json.dumps(report, indent=2, sort_keys=True) + '\n')
        print('Without DOI', sum(not v for v in report['pmids'].values()))
        print('Routes', dict(Counter(x['route'] for x in report['records'].values())))
        print(
            'Update types',
            dict(Counter(x['kind'] for r in report['records'].values() for x in r['links'])),
        )
        if previous.is_file() or args.compare:
            changes = list(differences(json.loads(previous.read_text(encoding='utf-8')), report))
            print('Changed entries', changes)
            return int(bool(changes))
        print('First capture. Examine all results and missing identifiers.')
        return 0
    except (OSError, KeyError, ValueError, TypeError) as exc:
        print('Crossref audit incomplete.', str(exc)[:140], file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
