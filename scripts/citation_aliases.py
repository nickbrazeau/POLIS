"""Resolve identifiers for the first citation capture, independently of any benchmark reports.

A lookup can only identify a link already returned by a citation index. It never
adds a citation or supplies a search result on its own.
"""

import argparse
from collections import defaultdict
from pathlib import Path
import re
from urllib.parse import urlencode

from active_search import digest, document
from catalog import require
import citation_capture as capture
import citation_fetch as fetch
from benchmark import utc_today
from materials import private
from reference_review import read_time, sha
from recheck_searches import NCBI

SEARCH = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search?'
ALIAS_DIGEST = '33a43255412bd666d96c56c07145fc310aef60bedf02cf75620ddabb43a3f1e0'
PUBMED_DIGEST = 'e377228a75a72b7d969d1deea330190525b09c98e87301a6fa94e7f98b5592f1'


def doi(value):
    value = re.sub(r'^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)', '', value.strip().lower())
    # Legacy SICI identifiers contain literal angle brackets. Escape when building
    # a URL, not while matching identifiers.
    return value if re.fullmatch(r'10\.[0-9]{4,9}/[^\s"]+', value) else ''


def endpoint(provider, item):
    if provider == 'iCite':
        return 'MED', str(item), ''
    src, uid, raw = item[:3]
    return src, uid, doi(raw)


def batches(lists):
    """Look up every external record key, starting report and DOI-only link."""
    groups = defaultdict(set)
    for (provider, seed, _), (_, values) in lists.items():
        groups['MED'].add(seed)
        for item in values:
            src, uid, value = endpoint(provider, item)
            if uid:
                groups[src].add(uid)
            elif value:
                groups['DOI'].add(value)
    for src, ids in sorted(groups.items()):
        ordered = sorted(ids)
        size = 20 if src == 'DOI' else 80
        for start in range(0, len(ids), size):
            yield src, ordered[start : start + size]


def address(src, batch):
    by_doi = src == 'DOI'
    field = 'DOI' if by_doi else 'EXT_ID'
    query = (
        '(' + ' OR '.join(field + ':"' + n + '"' for n in batch) + ') AND SRC:' + ('MED' if by_doi else src)
    )
    return SEARCH + urlencode(dict(query=query, resultType='lite', format='json', pageSize=500))


def project(src, batch, obj):
    count = obj['hitCount']
    rows = obj.get('resultList', {}).get('result', [])
    require(
        type(count) is int and count == len(rows) and not obj.get('error'),
        'Incomplete citation identity response',
    )
    entries = []
    for row in rows:
        key = row['id']
        value = doi(row.get('doi') or '')
        expected = 'MED' if src == 'DOI' else src
        require(
            row['source'] == expected and (expected != 'MED' or row['pmid'] == key),
            'Inconsistent citation lookup identity',
        )
        require(expected == 'MED' or not row.get('pmid'), 'Unreconciled PMID on external identifier')
        if src == 'DOI':
            # A search hit is insufficient. Match the DOI in the metadata exactly.
            if value not in batch:
                continue
        else:
            require(key in batch, 'Unexpected external identifier')
        entries.append([key, value])
    return [count, entries]


def collect(first, folder, resume=False):
    seeds = fetch.seed_ids()
    first_data = capture.read_local(first, seeds)
    lists = capture.unpack(first_data, seeds)
    folder = private(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=resume)
    collector = fetch.Fetcher(folder)
    jobs = list(batches(lists))
    for i, (src, batch) in enumerate(jobs, 1):
        collector(address(src, batch), lambda obj: project(src, batch, obj))
        if i % 50 == 0 or i == len(jobs):
            print(i, 'of', len(jobs), 'identifier batches checked', flush=True)


def material(lists, folder):
    folder = private(folder)
    requests = []
    for src, batch in batches(lists):
        note, raw = fetch.archived(folder, address(src, batch))
        records = project(src, batch, raw)
        requests.append(dict(**note, selected_sha256=capture.fingerprint(records), records=records))
    require(len(list(folder.glob('*.meta'))) == len(requests), 'Unexpected identity lookup')
    return dict(plan=fetch.LOCK, requests=requests)


def unpack(lists, record, after, through):
    """Return only actual identifier pairs. Missing metadata is never a negative decision."""
    require(record['plan'] == fetch.LOCK, 'Changed citation alias plan')
    sequence = iter(record['requests'])
    results = {}
    for src, batch in batches(lists):
        row = next(sequence, None)
        require(
            row
            and row['url'] == address(src, batch)
            and sha(row['sha256'])
            and row['selected_sha256'] == capture.fingerprint(row['records'])
            and after <= read_time(row['utc'])
            and read_time(row['utc']).date() <= through,
            'Missing, undated or changed citation lookup',
        )
        count, entries = row['records']
        require(
            type(count) is int
            and len(entries) <= count <= 500
            and (src == 'DOI' or len(entries) == count)
            and len({k for k, _ in entries}) == len(entries),
            'Incomplete or duplicate citation identities',
        )
        for uid, value in entries:
            actual = 'MED' if src == 'DOI' else src
            require(
                (value in batch if src == 'DOI' else uid in batch)
                and (actual != 'MED' or re.fullmatch('[1-9][0-9]*', uid))
                and value == doi(value)
                and results.setdefault((actual, uid), value) == value,
                'Different identity in citation lookup',
            )
    require(next(sequence, None) is None, 'Extra citation lookup')
    return results


def load(lists, after, through, path=fetch.TRACE / 'aliases.json'):
    require(digest(path) == ALIAS_DIGEST, 'Citation aliases changed')
    return unpack(lists, document(path), after, through)


def missing_dois(lists, index):
    missing = sorted(
        {
            uid
            for src, batch in batches(lists)
            if src == 'MED'
            for uid in batch
            if not index.get((src, uid))
        },
        key=int,
    )
    for start in range(0, len(missing), 100):
        ids = missing[start : start + 100]
        yield (
            ids,
            NCBI
            + 'esummary.fcgi?'
            + urlencode(
                dict(db='pubmed', id=','.join(ids), retmode='json', tool='polis-public-bibliography')
            ),
        )


def pubmed_fields(raw, ids):
    response = raw['result']
    require(sorted(response['uids']) == sorted(ids), 'Incomplete PubMed identifier lookup')
    result = []
    for uid in ids:
        item = response[uid]
        require(item.get('uid') == uid, 'Wrong PubMed summary')
        if item.get('error'):
            result.append([uid, None])
            continue
        links = sorted({doi(a['value']) for a in item['articleids'] if a['idtype'] == 'doi'} - {''})
        result.append([uid, links])
    return result


def collect_missing(lists, index, folder):
    """Confirm publication identities where the citation provider lacks a DOI."""
    folder = private(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    collector = fetch.Fetcher(folder)
    requests = []
    for ids, url in missing_dois(lists, index):
        collector(url, lambda obj: pubmed_fields(obj, ids))
        note, raw = fetch.archived(folder, url)
        records = pubmed_fields(raw, ids)
        requests.append(dict(**note, selected_sha256=capture.fingerprint(records), records=records))
    return dict(plan=fetch.LOCK, requests=requests)


def supplement(lists, index, after, through, path=fetch.TRACE / 'pubmed-identities.json'):
    require(digest(path) == PUBMED_DIGEST, 'Changed supplementary alias lookup')
    return unpack_pubmed(lists, index, after, through, document(path))


def unpack_pubmed(lists, index, after, through, data):
    require(data['plan'] == fetch.LOCK, 'Different alias lookup plan')
    sequence = iter(data['requests'])
    result = {}
    for ids, url in missing_dois(lists, index):
        row = next(sequence, None)
        require(
            row
            and row['url'] == url
            and sha(row['sha256'])
            and row['selected_sha256'] == capture.fingerprint(row['records'])
            and after <= read_time(row['utc'])
            and read_time(row['utc']).date() <= through
            and [k for k, v in row['records']] == ids,
            'Changed or incomplete supplementary identity evidence',
        )
        for uid, values in row['records']:
            if values is None:
                continue
            require(
                isinstance(values, list)
                and values == sorted(set(values))
                and all(v and v == doi(v) for v in values),
                'Unverified publication alias',
            )
            result[uid] = values
    require(next(sequence, None) is None, 'Unrequested publication metadata')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('first', type=Path)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--resume', action='store_true')
    parser.add_argument('--export', type=Path)
    parser.add_argument(
        '--pubmed', type=Path, help='Save additional PubMed alias receipts here during export'
    )
    args = parser.parse_args()
    if not args.export:
        collect(args.first, args.folder, args.resume)
    else:
        seeds = fetch.seed_ids()
        data = capture.read_local(args.first, seeds)
        lists = capture.unpack(data, seeds)
        info = material(lists, args.folder)
        # New exports may postdate the scored edition. Scoring enforces the earlier cutoff
        # independently and accepts only the original pinned files.
        finished = read_time(data['finished_utc'])
        found = unpack(lists, info, finished, utc_today())
        target = private(args.export)
        require(not target.exists(), 'Choose a new alias export file')
        if args.pubmed:
            extra = private(args.pubmed)
            supplementary = collect_missing(lists, found, extra)
            unpack_pubmed(lists, found, finished, utc_today(), supplementary)
            with (extra / 'pubmed-identities.json').open('x', encoding='utf-8') as f:
                f.write(capture.encoded(supplementary))
        with target.open('x', encoding='utf-8') as f:
            f.write(capture.encoded(info))
        print(
            len(info['requests']),
            'lookups',
            len(found),
            'external records',
            sum(bool(d) for d in found.values()),
            'with DOI',
        )
