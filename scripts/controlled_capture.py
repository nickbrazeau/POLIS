"""Capture public bibliographic records for a quality-focused review. Text remains local."""

from __future__ import annotations

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import http.client
import json
from pathlib import Path
import re
import threading
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from catalog import ROOT, require
from materials import private

SERVICE = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
CROSSREF = 'https://api.crossref.org/works/'
AGENT = 'POLIS-bibliography/1.1 (https://github.com/nickbrazeau/POLIS)'


def utc():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def digest(raw):
    return sha256(raw).hexdigest()


def rows(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


INPUTS = ROOT / 'data/review/history/2026-12-27.2/inputs'


def locked_input(name):
    """Keep the frozen review independent of later edits to the live screening ledger."""
    if name.startswith('catalog/') or name == 'data/review/registrations.csv':
        return INPUTS / Path(name).name
    return ROOT / name


def origin(name):
    return rows(INPUTS / (name + '.csv'))


def eligibility_conflicts():
    """Reopen the symmetric disagreements and every benchmark positive without a prior decision."""
    for suffix, tag in (('citation', 'third'), ('benchmark', 'second')):
        for r in origin(suffix + '-screening'):
            old, new = r['screening_status'], r['benchmark_decision']
            earlier = {'positive': 'eligible', 'negative': 'exclude', 'unclear': 'unclear'}.get(old)
            if (earlier is not None and earlier != new) or (new == 'eligible' and earlier is None):
                yield tag, r['report_id'], r['pmid'], r['doi'], old, new
    for r in origin('additional-screening'):
        if r['comparison'] == 'different decisions':
            yield 'additional', r['file_id'], r['pmid'], r['doi'], r['prior_decision'], r['decision']


def target_set():
    pmids, dois, pmcs = set(), set(), set()
    for r in origin('citation-queue'):
        if r['pmid']:
            pmids.add(r['pmid'])
        elif r['doi']:
            dois.add(r['doi'])
        else:
            require(r['target'].startswith('PMC:PMC'), 'Unknown queue identifier')
            pmcs.add(r['target'][4:])
    for _, _, pmid, doi, _, _ in eligibility_conflicts():
        if pmid:
            pmids.add(pmid)
        elif doi:
            dois.add(doi)
    for r in origin('citation-conflicts'):
        dois.add(r['doi'])
        pmids.update(r['pmids'].split('|'))
    for r in origin('phase-review'):
        if r['database'] == 'PubMed':
            pmids.add(r['identifier'])
        elif r['database'] == 'DOI':
            dois.add(r['identifier'])
        elif r['database'] == 'PubMed Central':
            pmcs.add(r['identifier'])
    return pmids, dois, pmcs


def search_address(kind, values):
    require(len(set(values)) == len(values) and 0 < len(values) <= 75, 'Invalid request size or duplicate')
    if kind == 'pmid':
        require(all(re.fullmatch('[1-9][0-9]*', v) for v in values), 'Invalid PubMed identifier')
        query = 'SRC:MED AND (' + ' OR '.join('EXT_ID:' + v for v in values) + ')'
    elif kind == 'doi':
        require(all(re.fullmatch(r'10\.\d{4,9}/[^\s"\\]+', v) for v in values), 'Unsafe DOI')
        query = ' OR '.join('DOI:"' + v + '"' for v in values)
    else:
        require(kind == 'pmc' and all(re.fullmatch('PMC[0-9]+', v) for v in values), 'Unknown source')
        query = ' OR '.join('PMCID:' + v for v in values)
    return SERVICE + '?' + urlencode(dict(query=query, format='json', pageSize=100, resultType='core'))


def requests(pmids, dois, pmcs):
    for kind, ids, batch in [('pmid', pmids, 65), ('doi', dois, 20), ('pmc', pmcs, 1)]:
        values = sorted(ids, key=int if kind == 'pmid' else None)
        for n in range(0, len(values), batch):
            group = values[n : n + batch]
            yield kind, group, search_address(kind, group)


def extract(data, kind, batch):
    values = data.get('resultList', {}).get('result', [])
    require(isinstance(values, list) and data.get('hitCount') == len(values), 'Truncated result page')
    seen = set()
    accepted = []
    for r in values:
        k = response_key(r, kind)
        # Europe PMC can return a related article without the queried DOI
        # or with another DOI. A search result alone never supplies an alias.
        if kind == 'doi' and k not in batch:
            continue
        require(k in batch, 'Returned a different identifier')
        if kind == 'pmid':
            require(r.get('source') == 'MED' and r.get('id') == k and k not in seen, 'Conflicting PMID')
        seen.add(k)
        accepted.append(r)
    return accepted


def response_key(record, kind):
    if kind == 'doi':
        return (record.get('doi') or '').strip().lower()
    return record.get('pmcid' if kind == 'pmc' else 'pmid', '')


def paths(folder, url):
    key = digest(url.encode())
    return folder / (key + '.gz'), folder / (key + '.json')


def from_cache(folder, url):
    body, receipt = paths(folder, url)
    require(not receipt.is_symlink() and not body.is_symlink(), 'Unexpected link in local cache')
    info = json.loads(receipt.read_text(encoding='utf-8'))
    with gzip.open(body, 'rb') as f:
        raw = f.read()
    require(info['url'] == url and digest(raw) == info['sha256'], 'Different response in local cache')
    return info, raw


def atomic(path, data):
    temp = path.with_suffix(path.suffix + '.partial')
    require(not temp.is_symlink(), 'Unexpected cache link')
    temp.write_bytes(data)
    temp.replace(path)


class Client:
    def __init__(self, folder, interval=0.43):
        self.folder = private(folder)
        self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.lock = threading.Lock()
        self.after = 0
        self.interval = interval

    def fetch(self, url, validate, *, absent=()):
        body, receipt = paths(self.folder, url)
        if receipt.exists():
            info, raw = from_cache(self.folder, url)
            if info['status'] not in absent:
                validate(raw)
            return info, raw
        failures = []
        for attempt in range(5):
            with self.lock:
                time.sleep(max(0, self.after - time.monotonic()))
                self.after = time.monotonic() + self.interval
            status = 0
            try:
                try:
                    req = Request(url, headers={'User-Agent': AGENT, 'Accept-Encoding': 'gzip'})
                    with urlopen(req, timeout=55) as response:
                        status = response.status
                        raw = response.read()
                        if response.headers.get('Content-Encoding', '').lower() == 'gzip':
                            raw = gzip.decompress(raw)
                    validate(raw)
                except HTTPError as exc:
                    status = exc.code
                    exc.close()
                    if status not in absent:
                        raise
                    raw = b''
                meta = dict(url=url, status=status, utc=utc(), sha256=digest(raw), failures=failures)
            except (OSError, ValueError, http.client.HTTPException, EOFError) as exc:
                failures.append(dict(utc=utc(), error=type(exc).__name__, status=status))
                if attempt == 4 or status in (400, 401, 403, 404, 414, 422):
                    raise
                if status == 429:
                    with self.lock:
                        self.after = max(self.after, time.monotonic() + 50)
                time.sleep(2 ** (attempt + 1))
                continue
            atomic(body, gzip.compress(raw, compresslevel=5, mtime=0))
            atomic(receipt, (json.dumps(meta, indent=2) + '\n').encode())
            return meta, raw


def collect(folder, targets, workers=3):
    """Resume by URL with digest checks. Never treat a failure as a negative record."""
    client = Client(folder)

    def get(job):
        key, ids, url = job
        try:
            info, raw = client.fetch(url, lambda data: extract(json.loads(data), key, ids))
            return 1, len(extract(json.loads(raw), key, ids))
        except (OSError, ValueError, http.client.HTTPException, EOFError) as exc:
            if len(ids) == 1:
                raise
            cut = len(ids) // 2
            print('Split request', key, digest(url.encode())[:10], type(exc).__name__, flush=True)
            first, second = (get((key, v, search_address(key, v))) for v in (ids[:cut], ids[cut:]))
            return first[0] + second[0], first[1] + second[1]

    jobs = list(requests(*targets))
    failed = []
    total = received = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        active = {pool.submit(get, j): j for j in jobs}
        for i, task in enumerate(as_completed(active), 1):
            try:
                count, hits = task.result()
                total += count
                received += hits
            except (OSError, ValueError, http.client.HTTPException, EOFError) as exc:
                failed.append((active[task][0], digest(active[task][2].encode()), str(exc)[:150]))
                print(failed[-1], flush=True)
            if i % 20 == 0 or i == len(jobs):
                print(
                    utc(),
                    i,
                    'of',
                    len(jobs),
                    'batches,',
                    received,
                    'records,',
                    len(failed),
                    'failures',
                    flush=True,
                )
    require(not failed, 'Unresolved metadata requests. Retry into the same cache.')
    return total, received


def captured(folder, targets):
    def visit(kind, items, url):
        if paths(folder, url)[1].is_file():
            meta, body = from_cache(folder, url)
            raw = json.loads(body)
            records = extract(raw, kind, items)
            yield kind, items, dict(meta, unmatched=raw['hitCount'] - len(records)), records
            return
        require(len(items) > 1, 'Missing required record receipt')
        half = len(items) // 2
        for g in [items[:half], items[half:]]:
            yield from visit(kind, g, search_address(kind, g))

    for request in requests(*targets):
        yield from visit(*request)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    wanted = target_set()
    print('Required identifiers', list(map(len, wanted)), flush=True)
    print('Requests and records', collect(args.folder, wanted))
