#!/usr/bin/env python3
"""Check public citation landing pages by HEAD only. Never follow redirects or request file contents."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import time
from urllib.error import HTTPError
from urllib.parse import urldefrag, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

from audit_frame import HISTORY, frozen
from catalog import DATA, indexed, public_url, read_table, require

# Those three services have dedicated batch checks with explicit identifier comparisons.
STRUCTURED = {'pubmed.ncbi.nlm.nih.gov', 'pmc.ncbi.nlm.nih.gov', 'clinicaltrials.gov'}
SITES = set(
    """
api.crossref.org api.repository.cam.ac.uk arxiv.org atomic-lab.org datadryad.org
doi.org ega-archive.org euclinicaltrials.eu github.com hdl.handle.net huggingface.co
ir.cocrystalpharma.com jamanetwork.com medicine.duke.edu repository.nottingham.ac.uk
stacks.cdc.gov www.clinicaltrialsregister.eu www.cmu.edu www.ebi.ac.uk www.hra.nhs.uk
www.icpsr.umich.edu www.isrctn.com www.nature.com www.ncbi.nlm.nih.gov www.synapse.org zenodo.org
""".split()
)
FIELDS = ('source_id', 'host', 'url_sha256', 'checked_utc', 'http_status', 'result')


class StopAtRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def targets(sources):
    rows = indexed(sources, 'source_id')
    for key in sorted(rows):
        url = rows[key]['url']
        u = urlsplit(url)
        if u.hostname in STRUCTURED:
            continue
        require(public_url(url) and u.netloc in SITES, f'Review the public destination for {key}')
        yield key, u.netloc, url


def head(url, call):
    try:
        req = Request(url, method='HEAD', headers={'User-Agent': 'POLIS-bibliography/1.0'})
        with call(req, timeout=12) as response:
            code = response.status
    except HTTPError as err:
        code = err.code
        err.close()
    except OSError as err:
        return '', type(err).__name__
    result = 'responded' if 200 <= code < 300 else 'redirect' if 300 <= code < 400 else 'review'
    return str(code), result


def audit(sources, call, delay=time.sleep):
    checked = {}
    for key, site, url in targets(sources):
        address = urldefrag(url).url
        if address not in checked:
            delay(0.55)
            code, result = head(address, call)
            stamp = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
            checked[address] = (stamp, code, result)
        yield (key, site, sha256(url.encode()).hexdigest(), *checked[address])


def verify(path, sources):
    expected = {k: (h, sha256(u.encode()).hexdigest()) for k, h, u in targets(sources)}
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == FIELDS, 'Unexpected link check columns')
        rows = indexed(list(reader), 'source_id')
    require(rows.keys() == expected.keys(), 'Incomplete link check frame')
    for key, r in rows.items():
        require((r['host'], r['url_sha256']) == expected[key], f'Changed destination for {key}')
        require(
            r['checked_utc'].endswith('Z')
            and datetime.fromisoformat(r['checked_utc'].replace('Z', '+00:00')),
            f'Invalid check time {key}',
        )
        code = int(r['http_status'] or 0)
        if code:
            status = 'responded' if 200 <= code < 300 else 'redirect' if 300 <= code < 400 else 'review'
            require(status == r['result'], f'Unexpected HTTP status for {key}')
        else:
            require(
                r['result'] and r['result'] not in ('responded', 'redirect', 'review'),
                f'Missing failure {key}',
            )
    return Counter(r['result'] for r in rows.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--verify', action='store_true', help='Verify an existing log offline')
    args = parser.parse_args()
    historical = args.verify and args.output.resolve() == (HISTORY / 'links.csv').resolve()
    sources = frozen()['sources'] if historical else read_table(DATA / 'sources.csv')
    if not args.verify:
        args.output.parent.mkdir(exist_ok=True, parents=True)
        with args.output.open('x', encoding='utf-8', newline='') as f:
            writer = csv.writer(f, lineterminator='\n')
            writer.writerow(FIELDS)
            for row in audit(sources, build_opener(StopAtRedirect).open):
                writer.writerow(row)
                f.flush()
    outcomes = verify(args.output, sources)
    print('Citation landing pages', dict(outcomes))
    print('Review redirects and failures separately. A response does not verify content or access.')
    return int(not args.verify and bool(set(outcomes) - {'responded', 'redirect'}))


if __name__ == '__main__':
    raise SystemExit(main())
