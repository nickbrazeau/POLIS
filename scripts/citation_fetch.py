"""Collect one step of public citation links into a local, resumable response cache."""

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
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

from active_search import digest, document
import benchmark as b
from catalog import DATA, ROOT, require
from materials import private
from supplementary_search import now

BASE = DATA / 'review/history/2026-12-26.30'
PANEL = BASE / 'validation'
TRACE = BASE / 'tracing'
# The original, pre-collection receipt had two workstation-absolute path
# names. Preserve its digest in the acquisition and assignment receipts.
LOCK = '902e03ec7eab56a737621bea9da1925d4511c0aa6ceecb846d9c7dad22513f24'
PUBLIC_LOCK = '2f5fd12407415bc2f00013e5d757a82b1a88848030d493deadf8a8ddecad4997'
SEEDS = ('pmid', 'ledger', 'screening_key', 'decision', 'publication_status', 'trace')
ICITE = 'https://icite.od.nih.gov/api/pubs'
EUROPE = 'https://www.ebi.ac.uk/europepmc/webservices/rest/MED/'
DIRECTIONS = {'backward': 'references', 'forward': 'citations'}
BATCH = 40
PAGE = 1000
AGENT = 'POLIS-bibliography/1.0 (https://github.com/nickbrazeau/POLIS)'


def plan():
    path = PANEL / 'strategy-lock.json'
    require(digest(path) == PUBLIC_LOCK, 'Changed citation test plan')
    lock = document(path)
    for name, expected in lock['inputs'].items():
        require(
            not Path(name).is_absolute()
            and '..' not in Path(name).parts
            and digest(ROOT / name) == expected,
            'Changed input to citation test ' + name,
        )
    return lock


def seed_ids():
    plan()
    rows = b.rows(TRACE / 'seeds.csv', SEEDS)
    keys = [r['pmid'] for r in rows if r['trace'] == 'yes']
    require(keys == sorted(set(keys), key=int) and keys, 'Empty, repeated or unordered seeds')
    return keys


def requests_for(keys):
    for start in range(0, len(keys), BATCH):
        yield 'icite', tuple(keys[start : start + BATCH])
    for uid in keys:
        for direction in DIRECTIONS:
            yield direction, (uid,)


def url_for(route, ids, page=1):
    require(
        ids and all(re.fullmatch('[1-9][0-9]*', k) for k in ids) and len(set(ids)) == len(ids),
        'Invalid citation seed identifiers',
    )
    if route == 'icite':
        require(0 < len(ids) <= BATCH and page == 1, 'Invalid iCite batch')
        return ICITE + '?' + urlencode(dict(pmids=','.join(ids), fl='pmid,references,cited_by'))
    require(route in DIRECTIONS and len(ids) == 1 and page >= 1, 'Invalid Europe PMC request')
    return (
        EUROPE
        + ids[0]
        + '/'
        + DIRECTIONS[route]
        + '?'
        + urlencode(dict(format='json', page=page, pageSize=PAGE))
    )


def paths(folder, url):
    code = sha256(url.encode()).hexdigest()
    return folder / (code + '.meta'), folder / (code + '.json')


def archived(folder, url):
    receipt, source = paths(folder, url)
    require(not receipt.is_symlink() and not source.is_symlink(), 'Unexpected citation source link')
    r = document(receipt)
    raw = source.read_bytes()
    require(r['url'] == url and sha256(raw).hexdigest() == r['sha256'], 'Citation response changed')
    return r, json.loads(raw)


class Fetcher:
    """Space requests across workers and retain each successful response under its URL digest."""

    def __init__(self, folder):
        self.folder = folder
        self.lock = threading.Lock()
        self.after = 0.0

    def wait(self):
        with self.lock:
            time.sleep(max(0, self.after - time.monotonic()))
            self.after = time.monotonic() + 0.52

    def __call__(self, url, check=None):
        receipt, source = paths(self.folder, url)
        log = source.with_suffix('.failures')
        require(not log.is_symlink(), 'Unexpected citation failure link')
        fails = document(log) if log.exists() else []
        if receipt.exists():
            info, obj = archived(self.folder, url)
            try:
                if check:
                    check(obj)
            except (KeyError, TypeError, ValueError, AttributeError):
                # A previously interrupted run may have cached a transient 200 error.
                # The original digest has already been verified. Retain its identity.
                fails = [
                    *info['failures'],
                    dict(utc=info['utc'], error='InvalidResponse', status=200, sha256=info['sha256']),
                ]
                log.write_text(json.dumps(fails) + '\n', encoding='utf-8')
            else:
                return obj
        require(not source.is_symlink() and not receipt.is_symlink(), 'Unexpected citation cache link')
        request = Request(url, headers={'User-Agent': AGENT, 'Accept': 'application/json'})
        for attempt in range(5):
            self.wait()
            raw = None
            try:
                with urlopen(request, timeout=60) as response:
                    raw = response.read()
                obj = json.loads(raw)
                require(isinstance(obj, dict) and not obj.get('error'), 'Invalid citation response')
                if check:
                    check(obj)
                info = dict(url=url, utc=now(), sha256=sha256(raw).hexdigest(), failures=fails)
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                http.client.HTTPException,
            ) as exc:
                status = getattr(exc, 'code', 200 if raw is not None else 0)
                fails.append(
                    dict(
                        utc=now(),
                        error=type(exc).__name__,
                        status=status,
                        sha256=sha256(raw).hexdigest() if raw is not None else '',
                    )
                )
                log.write_text(json.dumps(fails) + '\n', encoding='utf-8')
                if isinstance(exc, HTTPError):
                    exc.close()
                    if status == 429:
                        with self.lock:
                            self.after = max(self.after, time.monotonic() + 45)
                    if status not in (408, 429, 500, 502, 503, 504):
                        raise
                if attempt == 4:
                    raise
                time.sleep(2 ** (attempt + 1))
                continue
            # Publish the receipt last so an incomplete write is never a cache hit.
            for path, content in ((source, raw), (receipt, (json.dumps(info, indent=2) + '\n').encode())):
                stage = path.with_suffix(path.suffix + '.part')
                require(not stage.is_symlink(), 'Unexpected partial response link')
                stage.write_bytes(content)
                stage.replace(path)
            return obj


def crawl(request, fetch):
    import citation_capture as capture

    route, ids = request
    seen = set()

    def page(number, batch=ids, expected=None):
        def validate(obj):
            result = capture.project(route, batch, number, obj)
            capture.validate(route, batch, number, result)
            if route != 'icite':
                count, items = result
                key = capture.page_key(route, number, items)
                require(
                    (expected is None or count == expected) and key not in seen,
                    'Repeated page or changed citation total',
                )
                seen.add(key)

        return fetch(url_for(route, batch, number), validate)

    data = page(1)
    if route == 'icite':
        found = {str(r['pmid']) for r in data['data']}
        require(found <= set(ids) and len(found) == len(data['data']), 'Unexpected iCite records')
        if len(ids) > 1:
            for key in sorted(set(ids) - found, key=int):
                page(1, (key,))
    else:
        size = data['hitCount']
        require(type(size) is int and size >= 0, 'Invalid Europe PMC hit count')
        for n in range(2, (size + PAGE - 1) // PAGE + 1):
            page(n, expected=size)


def collect(folder, resume=False):
    keys = seed_ids()
    folder = private(folder)
    folder.mkdir(mode=0o700, parents=True, exist_ok=resume)
    meta = folder / 'capture.json'
    if resume:
        require(meta.is_file() and not meta.is_symlink(), 'Resume requires a capture receipt')
        log = document(meta)
        require(log['plan'] == LOCK and not log.get('finished_utc'), 'Closed or unrelated citation run')
    else:
        log = dict(started_utc=now(), plan=LOCK, failed_runs=[])
        meta.write_text(json.dumps(log, indent=2) + '\n', encoding='utf-8')
    jobs = list(requests_for(keys))
    fetch = Fetcher(folder)
    failed = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        queued = {pool.submit(crawl, job, fetch): job for job in jobs}
        for i, future in enumerate(as_completed(queued), 1):
            try:
                future.result()
            except (
                OSError,
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                http.client.HTTPException,
            ) as exc:
                route, ids = queued[future]
                print('Incomplete', route, ids[0], str(exc)[:160], flush=True)
                failed.append(dict(route=route, seeds=ids, utc=now(), error=type(exc).__name__))
            if i % 100 == 0 or i == len(jobs):
                print(
                    now(), i, 'of', len(jobs), 'requests finished,', len(failed), 'incomplete', flush=True
                )
    if failed:
        log['failed_runs'].append(dict(utc=now(), requests=failed))
    else:
        log['finished_utc'] = now()
    meta.write_text(json.dumps(log, indent=2) + '\n', encoding='utf-8')
    require(not failed, 'Incomplete citation requests. Resume the same directory after review.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--resume', action='store_true')
    args = parser.parse_args()
    collect(args.folder, args.resume)
