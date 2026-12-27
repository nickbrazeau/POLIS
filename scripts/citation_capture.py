"""Audit source coverage and reproduce compact, text-free snapshots of citation links."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

from active_search import digest, document
from catalog import require
import citation_fetch as fetch
from materials import private
from reference_review import read_time, sha

ROUTES = tuple(fetch.DIRECTIONS)
FILES = ('first.json', 'repeat.json')
# A release pins the complete receipt, including both sets of per-request hashes.
CAPTURE_DIGEST = '8c54f9b78c97bf9b25c188c47767661d4e4f6e5464c60ccd582d4eab43f39813'


def canonical(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)


def fingerprint(value):
    return sha256(canonical(value).encode()).hexdigest()


def url(route, ids, page):
    return fetch.url_for(route, tuple(ids), page)


def project(route, ids, page, data):
    """Select identifiers only. Service-supplied titles, authors and abstracts stay local."""
    require(not data.get('error'), 'Citation index error')
    if route == 'icite':
        require(isinstance(data.get('data'), list), 'Missing iCite response')
        results = []
        for row in data['data']:
            require(type(row['pmid']) is int, 'Malformed iCite seed')
            results.append([str(row['pmid']), row['references'], row['cited_by']])
        return results
    direction = fetch.DIRECTIONS[route][:-1]
    req = data['request']
    start = (page - 1) * fetch.PAGE
    require(
        req['source'] == 'MED'
        and req['id'] == ids[0]
        and req['pageSize'] == fetch.PAGE
        and req['offSet'] == start + int(route == 'backward'),
        'Incorrect Europe PMC seed, page or direction',
    )
    entries = data.get(direction + 'List', {}).get(direction, [])
    require(isinstance(entries, list), 'Invalid Europe PMC results')
    items = []
    for position, record in enumerate(entries, start + 1):
        require(
            not record.get('pmid')
            or (record.get('source') == 'MED' and str(record['pmid']) == record.get('id')),
            'Unreconciled PMID on citation record',
        )
        if route == 'backward':
            require(type(record.get('citedOrder')) is int, 'Missing reference position')
        row = [record.get('source', ''), record.get('id', ''), record.get('doi', '')]
        if route == 'backward' and record['citedOrder'] != position:
            row.append(record['citedOrder'])
        items.append(row)
    return [data['hitCount'], items]


def validate(route, ids, page, projection):
    if route == 'icite':
        require(isinstance(projection, list), 'Missing iCite records')
        seen = set()
        for uid, refs, citing in projection:
            require(uid in ids and uid not in seen, 'Unrequested or repeated iCite seed')
            seen.add(uid)
            for group in [refs, citing]:
                require(
                    group is None
                    or (isinstance(group, list) and all(type(k) is int and k > 0 for k in group)),
                    'Invalid linked PMID',
                )
        return
    count, rows = projection
    start = (page - 1) * fetch.PAGE
    require(
        type(count) is int
        and count >= 0
        and isinstance(rows, list)
        and (page == 1 or start < count)
        and len(rows) == min(fetch.PAGE, count - start),
        'Truncated or oversized Europe PMC page',
    )
    for item in rows:
        require(
            isinstance(item, list)
            and (
                len(item) == 3
                or (len(item) == 4 and route == 'backward' and type(item[3]) is int and item[3] >= 0)
            ),
            'Invalid citation fields',
        )
        source, identifier, doi = item[:3]
        require(
            all(isinstance(k, str) for k in item[:3])
            and (bool(source) == bool(identifier))
            and (not source or re.fullmatch('[A-Z][A-Z0-9_]+', source))
            and (not identifier or re.fullmatch(r'[A-Za-z0-9_][-a-zA-Z0-9._:]*', identifier))
            and (source != 'MED' or re.fullmatch('[1-9][0-9]*', identifier))
            and doi.isprintable()
            and len(doi) <= 512,
            'Malformed citation identity',
        )


def page_key(route, page, rows):
    # The projection leaves implicit reference positions out of the file.
    # Restore them before checking for an echoed page at another offset.
    if route == 'backward':
        start = (page - 1) * fetch.PAGE
        rows = [r if len(r) == 4 else [*r, n] for n, r in enumerate(rows, start + 1)]
    return fingerprint(rows)


def walk(keys, take):
    """Use the requested sequence to reject missing batches, missing directions and page drift."""
    for route, ids in fetch.requests_for(keys):
        value = take(route, ids, 1)
        if route == 'icite':
            rows = {k: (left, right) for k, left, right in value}
            for k in ids:
                if k not in rows and len(ids) > 1:
                    # Confirm every omission with a one-identifier request.
                    for uid, left, right in take(route, (k,), 1):
                        rows[uid] = (left, right)
                for direction, values in zip(ROUTES, rows.get(k, (None, None))):
                    status = 'absent' if k not in rows else 'null' if values is None else 'returned'
                    yield 'iCite', k, direction, status, values or []
        else:
            count, rows = value
            full = rows.copy()
            seen = {page_key(route, 1, rows)}
            for page in range(2, (count + fetch.PAGE - 1) // fetch.PAGE + 1):
                number, more = take(route, ids, page)
                h = page_key(route, page, more)
                require(number == count and h not in seen, 'Repeated page or changed citation total')
                seen.add(h)
                full.extend(more)
            require(len(full) == count, 'Incomplete Europe PMC citation list')
            yield 'Europe PMC', ids[0], route, 'returned', full


def read_local(folder, keys, prior=None):
    """Convert a complete cache to a dated receipt. A repeat may reuse identical projected data."""
    folder = private(folder)
    meta = document(folder / 'capture.json')
    require(meta['plan'] == fetch.LOCK and meta.get('finished_utc'), 'Open or unrelated citation run')
    requests = []
    known = {}
    if prior:
        known = {entry['url']: entry['selected_sha256'] for entry in prior['requests']}

    def take(route, ids, page):
        address = url(route, ids, page)
        receipt, data = fetch.archived(folder, address)
        values = project(route, ids, page, data)
        validate(route, ids, page, values)
        selected = fingerprint(values)
        entry = dict(**receipt, selected_sha256=selected)
        if known.get(address) != selected:
            entry['records'] = values
        requests.append(entry)
        return values

    for _ in walk(keys, take):
        pass
    require(len(list(folder.glob('*.meta'))) == len(requests), 'Unexpected local citation receipts')
    return dict(**meta, requests=requests)


def encoded(data):
    """Keep each request on a separate line for review."""
    fields = {k: v for k, v in data.items() if k != 'requests'}
    header = json.dumps(fields, indent=2, ensure_ascii=False).removesuffix('\n}')
    return (
        header
        + ',\n  "requests": [\n'
        + ',\n'.join('    ' + canonical(x) for x in data['requests'])
        + '\n  ]\n}\n'
    )


def unpack(data, keys, prior=None):
    start, stop = read_time(data['started_utc']), read_time(data['finished_utc'])
    require(data['plan'] == fetch.LOCK and start <= stop, 'Incorrect citation plan or time order')
    earlier = {r['url']: r for r in prior['requests']} if prior else {}
    entries = iter(data['requests'])
    checked = set()

    def take(route, ids, page):
        address = url(route, ids, page)
        row = next(entries, None)
        require(
            row
            and row['url'] == address
            and address not in checked
            and sha(row['sha256'])
            and start <= read_time(row['utc']) <= stop,
            'Missing, duplicated, reordered or undated citation request',
        )
        checked.add(address)
        if 'records' not in row:
            require(address in earlier and 'records' in earlier[address], 'Citation repeat has no original')
            records = earlier[address]['records']
        else:
            records = row['records']
        require(row['selected_sha256'] == fingerprint(records), 'Citation identifiers changed')
        validate(route, ids, page, records)
        return records

    lists = {}
    for provider, seed, route, status, records in walk(keys, take):
        lists[provider, seed, route] = status, records
    require(len(lists) == 4 * len(keys) and next(entries, None) is None, 'Unexpected citation requests')
    return lists


def compare(first, repeat):
    require(first.keys() == repeat.keys(), 'Coverage of starting reports differs')
    changed = []
    for key, (status, values) in first.items():
        check, again = repeat[key]
        if status == check and values == again:
            continue
        # Preserve duplicates. A changed reference order alone creates no new links.
        a, b = (
            Counter(canonical(x[:3] if isinstance(x, list) else x) for x in rows)
            for rows in (values, again)
        )
        changed.append(
            dict(
                provider=key[0],
                seed=key[1],
                direction=key[2],
                first=status,
                repeat=check,
                added=sum((b - a).values()),
                removed=sum((a - b).values()),
                order_only=a == b and check == status,
            )
        )
    return changed


def paired(data, repeated, keys):
    start = read_time(fetch.plan()['planned_utc'])
    require(
        start <= read_time(data['started_utc'])
        and read_time(data['finished_utc']) <= read_time(repeated['started_utc']),
        'Citation captures overlap or predate the plan',
    )
    first = unpack(data, keys)
    later = unpack(repeated, keys, data)
    changes = compare(first, later)
    raw = {r['url']: r['sha256'] for r in data['requests']}
    again = {r['url']: r['sha256'] for r in repeated['requests']}
    meta = dict(
        seeds=len(keys),
        first_requests=len(data['requests']),
        repeat_requests=len(repeated['requests']),
        first_occurrences=sum(len(values) for _, values in first.values()),
        repeat_occurrences=sum(len(values) for _, values in later.values()),
        different_raw_responses=sum(raw[k] != again[k] for k in raw.keys() & again.keys()),
        requests_only_first=len(raw.keys() - again.keys()),
        requests_only_repeat=len(again.keys() - raw.keys()),
        changes=changes,
    )
    return first, later, meta


def export(first, second, destination):
    keys = fetch.seed_ids()
    data = read_local(first, keys)
    repeat = read_local(second, keys, data)
    _, _, meta = paired(data, repeat, keys)
    target = private(destination)
    target.mkdir(mode=0o700, parents=True, exist_ok=False)
    for filename, record in zip(FILES, [data, repeat]):
        (target / filename).write_text(encoded(record), encoding='utf-8')
    meta.update(files={k: digest(target / k) for k in FILES})
    (target / 'comparison.json').write_text(json.dumps(meta, indent=2) + '\n', encoding='utf-8')
    return meta


def load(folder=fetch.TRACE):
    require(digest(folder / 'comparison.json') == CAPTURE_DIGEST, 'Citation comparison changed')
    return read_projection(folder)


def read_projection(folder):
    """Replay an internally consistent pair. Only load() authenticates the benchmark capture."""
    keys = fetch.seed_ids()
    path = folder / 'comparison.json'
    receipt = document(path)
    require(receipt['files'] == {k: digest(folder / k) for k in FILES}, 'Changed citation capture')
    data, repeat = [document(folder / k) for k in FILES]
    first, later, meta = paired(data, repeat, keys)
    require({**meta, 'files': receipt['files']} == receipt, 'Citation repeat assessment changed')
    return first, later, meta, data, repeat


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', nargs=3, type=Path, metavar=('FIRST', 'REPEAT', 'DESTINATION'))
    args = parser.parse_args()
    result = export(*args.export) if args.export else load()[2]
    print(
        'Citation seeds',
        result['seeds'],
        'occurrences',
        result['first_occurrences'],
        'provider lists differing on repeat',
        len(result['changes']),
    )
