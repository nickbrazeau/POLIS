"""Article identity and permitted public text from the PubMed Central public cloud inventory."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from collections import Counter
import json
import re
from urllib.parse import urlencode
import xml.etree.ElementTree as ET

from controlled_capture import Client, digest
from catalog import require

CLOUD = 'https://pmc-oa-opendata.s3.amazonaws.com/'
EPMC = 'https://www.ebi.ac.uk/europepmc/webservices/rest/'
ABSENT = (403, 404, 410)


def versions(key, data):
    element = ET.fromstring(data)
    require(
        element.findtext('{*}Prefix') == key + '.' and element.findtext('{*}IsTruncated') == 'false',
        'Inconsistent or partial PMC inventory',
    )
    vv = [x.text for x in element.findall('./{*}CommonPrefixes/{*}Prefix')]
    require(all(re.fullmatch(re.escape(key) + r'\.[1-9][0-9]*/', k) for k in vv), 'Wrong PMC version')
    return sorted([v[:-1] for v in vv], key=lambda v: int(v.split('.')[1]))


def xml_identity(raw, key, pmid):
    require(b'<!ENTITY' not in raw, 'Unexpected entity declaration')
    doc = ET.fromstring(raw)
    front = doc.find('./front/article-meta')
    require(front is not None, 'Missing article identity')
    ids = {x.get('pub-id-type'): (x.text or '').strip() for x in front.findall('./article-id')}
    listed = ids.get('pmc') or ids.get('pmcid') or ids.get('pmcaid') or ''
    require(listed.removeprefix('PMC') == key[3:], 'Different PMC article')
    if pmid:
        require(ids.get('pmid') == pmid, 'Different PMID on article')
    return doc, ids


def article(client, key, pmid, *, europe_open=False):
    require(re.fullmatch(r'PMC[1-9]\d*', key), 'Invalid PMC article')
    require(not pmid or re.fullmatch(r'[1-9]\d*', pmid), 'Invalid PMID')
    notes = []

    def obtain(url, check):
        m, b = client.fetch(url, check, absent=ABSENT)
        notes.append(m)
        return b

    def result(status, **extra):
        return dict(pmcid=key, pmid=pmid, status=status, requests=notes, **extra)

    url = CLOUD + '?' + urlencode({'list-type': 2, 'prefix': key + '.', 'delimiter': '/'})
    raw = obtain(url, lambda b: versions(key, b))
    vv = versions(key, raw) if raw else []
    if vv:
        v = vv[-1]
        prefix = CLOUD + v + '/' + v + '.'
        raw = obtain(prefix + 'json', lambda b: json.loads(b))
        if raw:
            meta = json.loads(raw)
            if (
                meta['pmcid'] != key
                or str(meta['version']) != v.split('.')[1]
                or (pmid and str(meta.get('pmid') or '') != pmid)
            ):
                return result('identity conflict')
            if meta.get('is_retracted') is not False:
                return result('publication hold')
            if not any(
                meta.get(k) is True for k in ('is_pmc_openaccess', 'is_manuscript', 'is_historical_ocr')
            ):
                return result('outside public text sets')
            record = meta.get('xml_url') or ''
            if record and record.split('?')[0] == 's3://pmc-oa-opendata/' + v + '/' + v + '.xml':
                body = obtain(prefix + 'xml', lambda b: ET.fromstring(b))
                if body:
                    try:
                        doc, ids = xml_identity(body, key, pmid)
                    except ValueError:
                        return result('identity conflict')
                    if doc.find('.//body//p') is not None:
                        return result(
                            'article',
                            version=v,
                            doi=ids.get('doi', '').lower(),
                            source='PMC Cloud',
                            sha256=digest(body),
                            url=prefix + 'xml',
                        )
    if not europe_open:
        return result('no machine-readable body' if vv else 'unavailable')
    url = EPMC + key + '/fullTextXML'
    # Check the explicit XML address too when the standard endpoint fails.
    # Do not label a failed service response a missing article.
    m, body = client.fetch(url, lambda b: ET.fromstring(b), absent=ABSENT + (500,))
    notes.append(m)
    if m['status'] == 500:
        url += '?format=xml'
        m, body = client.fetch(url, lambda b: ET.fromstring(b), absent=ABSENT + (500,))
        notes.append(m)
        if m['status'] == 500:
            return result('article service unavailable')
    if body:
        try:
            doc, ids = xml_identity(body, key, pmid)
        except ValueError:
            return result('identity conflict')
        if doc.find('.//body//p') is not None:
            return result(
                'article',
                version='',
                doi=ids.get('doi', '').lower(),
                source='Europe PMC',
                sha256=digest(body),
                url=url,
            )
    return result('no machine-readable body' if vv or body else 'unavailable')


def collect(folder, cases, workers=3, *, europe_open=()):
    """Ordered input of paired PMCID and PMID values. Return every outcome, including missing bodies."""
    client = Client(folder, 0.43)
    cases = sorted(set(cases))
    require(len({key for key, p in cases}) == len(cases), 'Resolve conflicting PMC links first')
    results = {}
    counts = Counter()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks = {pool.submit(article, client, k, p, europe_open=k in europe_open): k for k, p in cases}
        for i, job in enumerate(as_completed(tasks), 1):
            k = tasks[job]
            try:
                row = job.result()
            except (OSError, ValueError, ET.ParseError, EOFError) as exc:
                print(k, type(exc).__name__, str(exc)[:100], flush=True)
                counts['failed'] += 1
                continue
            results[k] = row
            counts[row['status']] += 1
            if i % 25 == 0 or i == len(cases):
                print(i, len(cases), dict(counts), flush=True)
    require(len(results) == len(cases), 'An article request failed, resume before reading')
    return [results[k] for k, _ in cases]
