"""Reproduce the PubMed publication checks locally or compare to a fresh, separate capture."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time
from urllib.error import HTTPError
from urllib.request import urlopen, Request

import bibliographic_passages as excerpts
from catalog import catalog, require
from materials import private
import publication_status as status
from screening import reconcile, as_csv
import supplementary_records as records
from supplementary_review import abstract_status

ALERTS = ('pmid', 'change')
OUTPUT = ('url', 'fetched_utc', 'sha256', 'archived_sha256', 'items')
AGENT = 'POLIS-public-bibliography/1.0 (https://github.com/nickbrazeau/POLIS)'


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')


def request(url):
    status.identifiers(url)
    for attempt in range(3):
        time.sleep(1 + 2 * attempt)
        try:
            with urlopen(Request(url, headers={'User-Agent': AGENT}), timeout=65) as f:
                body = f.read()
            return body
        except OSError as error:
            if isinstance(error, HTTPError):
                error.close()
                if error.code not in (408, 500, 502, 503, 504):
                    raise
            if attempt == 2:
                raise
    raise ValueError('Could not retrieve the publication batch')


def obtain(folder, row, live=False, fetch=request):
    url = row['url']
    path = folder / (sha256(url.encode()).hexdigest() + '.xml')
    if live:
        data = fetch(url)
        with path.open('xb') as f:
            f.write(data)
    else:
        require(not path.is_symlink(), 'Use an original capture')
        data = path.read_bytes()
    h = sha256(data).hexdigest()
    require(live or h == row['response_sha256'], 'The cached response differs from its receipt')
    entry = dict(
        url=url,
        sha256=h,
        archived_sha256=row['response_sha256'],
        fetched_utc=now() if live else row['captured_utc'],
        items=row['items'],
    )
    return entry, status.parse(data, url)


def group(rows, fields):
    result = defaultdict(list)
    for row in rows:
        result[row['pmid']].append(tuple(row[k] for k in fields))
    return result


def changes(state, folder, live=False, fetch=request):
    source = state['integrity']
    availability = abstract_status(state)
    logs = {x['url']: x for x in source['receipts'].values()}
    links = group(source['links'], ('relationship', 'other_pmid'))
    tags = group(source['claims'], ('classification',))
    unlinked = group(source['unlinked'], ('relationship', 'position', 'source_sha256'))
    files = {x['pmid']: x for x in state['files'].values() if x['pmid'] in state['records']}
    pointers = defaultdict(list)
    for x in state['lines']:
        pointers[x['report_id']].append(x['locator'])
    seen = set()
    changed = []
    receipts = []
    for url, row in sorted(logs.items()):
        check, parsed = obtain(folder, row, live, fetch)
        receipts.append(check)
        require(not seen.intersection(parsed), 'Duplicate PMID across responses')
        seen.update(parsed)
        for key, (record, dates, related, categories) in parsed.items():
            delta = []
            prior = source['dates'][key]
            if any(dates[field] != prior[field] for field in ('year', 'basis', 'indexed_on')):
                delta.append('bibliographic dates')
            positional = sorted(
                (x['relationship'], x['position'], x['source_sha256']) for x in related if not x['other_pmid']
            )
            if positional != sorted(unlinked[key]):
                delta.append('notices without identifiers')
            if record['registration_mentions'] != source['mentions'].get(key, []):
                delta.append('publication registry mentions')
            if sorted((x['relationship'], x['other_pmid']) for x in related if x['other_pmid']) != sorted(
                links[key]
            ):
                delta.append('publication links')
            if sorted((x['classification'],) for x in categories) != sorted(tags[key]):
                delta.append('publication types')
            if key in files:
                expected = files[key]
                captured = state['records'][key]
                if bool(record['abstract']) != (availability[key] != 'no source abstract'):
                    delta.append('abstract availability')
                if (
                    status.selected_digest(record) != captured['selected_fields_sha256']
                    or '|'.join(record['registry']) != captured['registries']
                    or '|'.join(record['doi']) != captured['dois']
                ):
                    delta.append('selected citation fields')
                kind, body, locations = excerpts.material(record)
                if (
                    sha256(body.encode()).hexdigest() != expected['passage_sha256']
                    or locations != pointers[expected['report_id']]
                    or kind != expected['material']
                ):
                    delta.append('masked evidence')
            changed.extend(dict(pmid=key, change=why) for why in delta)
    require(
        seen == source['receipts'].keys() and files.keys() == state['records'].keys(),
        'Incomplete source comparison',
    )
    return receipts, changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument(
        '--collect',
        action='store_true',
        help='Collect from the public index into an unused private directory',
    )
    args = parser.parse_args()
    os.umask(0o077)
    folder = private(args.folder)
    if args.collect:
        folder.mkdir(exist_ok=False, parents=True, mode=0o700)
    data = catalog()
    state = records.verify(data, reconcile(data)[0])
    receipts, changed = changes(state, folder, live=args.collect)
    if args.collect:
        (folder / 'receipts.csv').write_text(as_csv(OUTPUT, receipts), encoding='utf-8')
        (folder / 'differences.csv').write_text(as_csv(ALERTS, changed), encoding='utf-8')
        (folder / 'complete.json').write_text(
            json.dumps({'verified_utc': now(), 'batches': len(receipts), 'differences': len(changed)}) + '\n',
            encoding='utf-8',
        )
    print(
        'Checked',
        len(state['integrity']['receipts']),
        'publications in',
        len(receipts),
        'responses and',
        len(state['records']),
        'masked files',
    )
    print('Response digest changes', sum(x['sha256'] != x['archived_sha256'] for x in receipts))
    print('Fields to review', len(changed), dict(Counter(r['change'] for r in changed)))
    return int(bool(changed) or any(x['sha256'] != x['archived_sha256'] for x in receipts))


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, TypeError, status.ET.ParseError) as err:
        print('Incomplete bibliography check', err, file=sys.stderr)
        sys.exit(2)
