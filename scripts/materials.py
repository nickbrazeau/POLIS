#!/usr/bin/env python3
"""Make a reviewer-local cache of bibliographic text. Never publish this file."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from html import unescape
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from catalog import ROOT, catalog, public_url, require
from recheck_searches import DATACITE, EBI, NCBI, TRIALS, request
from screening import CONTEXT, as_csv, candidates, open_records, record_key

HEADER = ('database', 'identifier', 'source_url', *CONTEXT)
MISSING = 'No public summary returned. Follow the source link.'
MANUAL = 'Title and summary require manual lookup at the source link.'


def private(path):
    resolved = path.expanduser().resolve()
    require(
        not resolved.is_relative_to(ROOT) or resolved.is_relative_to(ROOT / '.work'),
        'Within this repository keep reviewer text in .work/',
    )
    return resolved


def clean(value):
    text = ' '.join(unescape(re.sub(r'</?[a-zA-Z][^<>]*>', ' ', value or '')).split())
    return "'" + text if text.startswith(('=', '+', '-', '@')) else text


def xml_text(item):
    return ' '.join(''.join(item.itertext()).split()) if item is not None else ''


def pubmed_items(root):
    for entry in root:
        if entry.tag == 'PubmedArticle':
            citation = entry.find('MedlineCitation')
            paper = entry.find('MedlineCitation/Article')
        elif entry.tag == 'PubmedBookArticle':
            citation = paper = entry.find('BookDocument')
        else:
            continue
        if paper is None or citation is None:
            continue
        title = xml_text(paper.find('ArticleTitle')) or xml_text(paper.find('Book/BookTitle'))
        abstract = []
        for part in paper.findall('Abstract/AbstractText'):
            text = xml_text(part)
            if text:
                label = part.get('Label')
                abstract.append((label + ' · ' if label else '') + text)
        yield citation.findtext('PMID'), title, ' '.join(abstract)


def pubmed(ids):
    url = NCBI + 'efetch.fcgi?' + urlencode({'db': 'pubmed', 'retmode': 'xml', 'id': ','.join(ids)})
    for attempt in range(3):
        time.sleep(0.5)
        try:
            with urlopen(
                Request(url, headers={'User-Agent': 'POLIS-bibliography/1.0'}), timeout=90
            ) as r:
                return list(pubmed_items(ET.parse(r).getroot()))
        except (OSError, ET.ParseError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def trials(ids):
    result = request(
        TRIALS,
        {
            'filter.ids': ','.join(ids),
            'fields': 'NCTId,BriefTitle,BriefSummary',
            'countTotal': 'true',
            'pageSize': 50,
        },
    )
    require(
        not result.get('nextPageToken') and result['totalCount'] == len(ids), 'Trial batch has changed'
    )
    for record in result['studies']:
        fields = record['protocolSection']
        header = fields['identificationModule']
        yield (
            header['nctId'],
            header.get('briefTitle'),
            fields.get('descriptionModule', {}).get('briefSummary'),
        )


def entrez(ids, db):
    tag = 'ACCN' if db == 'gds' else 'Project Accession'
    query = ' OR '.join(f'{x}[{tag}]' for x in ids)
    if db == 'gds':
        query = '(' + query + ') AND GSE[ETYP]'
    result = request(
        NCBI + 'esearch.fcgi', {'db': db, 'term': query, 'retmode': 'json', 'retmax': 100}
    )['esearchresult']
    keys = result['idlist']
    require(len(set(keys)) == len(keys) == int(result['count']), 'Incomplete accession batch')
    if not keys:
        return
    data = request(NCBI + 'esummary.fcgi', {'db': db, 'id': ','.join(keys), 'retmode': 'json'})[
        'result'
    ]
    require(set(data['uids']) == set(keys), 'Incomplete metadata batch')
    for key in keys:
        r = data[key]
        accession = r['accession' if db == 'gds' else 'project_acc']
        if accession in ids:
            yield (
                accession,
                r.get('title') or r.get('project_title'),
                r.get('summary') or r.get('project_description'),
            )


def datacite(ids):
    # Restrict the response to the requested metadata. Check IDs again after retrieval.
    response = request(
        DATACITE,
        {
            'query': ' OR '.join(f'doi:"{key}"' for key in ids),
            'page[size]': 100,
            'fields[dois]': 'titles,descriptions',
        },
    )
    require(len(response['data']) == response['meta']['total'], 'Incomplete DOI metadata batch')
    for result in response['data']:
        r = result['attributes']
        title = next((x['title'] for x in r.get('titles') or [] if x.get('title')), '')
        summary = next(
            (
                x['description']
                for x in r.get('descriptions') or []
                if x.get('descriptionType') in ('Abstract', 'Other') and x.get('description')
            ),
            '',
        )
        yield result['id'].lower(), title, summary


def public_heading(db, key, url):
    """Use source headings only. Reject landing pages that cannot identify an item."""
    require(public_url(url), 'Invalid public source')
    if db == 'EudraCT':
        url = 'https://www.clinicaltrialsregister.eu/ctr-search/search?query=' + quote(key, safe='')
    if db == 'Synapse':
        data = request('https://repo-prod.prod.sagebase.org/repo/v1/entity/' + quote(key, safe=''), {})
        require(data.get('id') == key, 'Unmatched project')
        return data.get('name'), ''
    if db == 'PubMed Central':
        data = request(NCBI + 'esummary.fcgi', {'db': 'pmc', 'retmode': 'json', 'id': key[3:]})[
            'result'
        ][key[3:]]
        return data.get('title'), ''
    with urlopen(
        Request(url, headers={'User-Agent': 'POLIS-bibliography/1.0', 'Accept': 'text/html'}),
        timeout=30,
    ) as response:
        require(public_url(response.geturl()), 'Invalid source redirect')
        host = urlsplit(response.geturl()).hostname.removeprefix('www.')
        origin = urlsplit(url).hostname.removeprefix('www.')
        require(host == origin or host.endswith('.' + origin), 'Unmatched source redirect')
        if response.headers.get_content_type() not in ('text/html', 'application/xhtml+xml'):
            return '', ''
        markup = response.read(300000).decode('utf-8', 'replace')
    if db == 'EudraCT':
        matches = re.findall(
            r'EudraCT Number:</span>\s*([\d-]+).*?Full Title:</span>\s*(.*?)</td>', markup, re.I | re.S
        )
        return next((text for accession, text in matches if accession == key), ''), ''
    choices = []
    for tag in ('title', 'h1') if db in ('Institution', 'Hugging Face') else ('h1', 'title'):
        choices.extend(re.findall(r'<' + tag + r'\b[^>]*>(.*?)</' + tag + r'>', markup, re.I | re.S))
    for value in choices:
        heading = clean(value)
        if (
            not heading
            or len(heading) > 500
            or re.search(
                r'(?i)checking your browser|captcha|just a moment|page not found|access denied|sign in|404 not found|enable javascript',
                heading,
            )
        ):
            continue
        return heading, ''
    return '', ''


def single(db, key, url):
    encoded = quote(key, safe='/.-_')
    if db == 'ISRCTN':
        doi = '10.1186/' + encoded
        r = request('https://api.crossref.org/works/' + doi, {})['message']
        require(r['DOI'].upper() == doi.upper(), 'Unmatched ISRCTN')
        return (r.get('title') or [''])[0], r.get('abstract')
    if db == 'ArrayExpress':
        r = request(EBI + 'biostudies/api/v1/studies/' + encoded, {})
        require(r['accno'] == key, 'Unmatched BioStudies accession')
        attrs = {a['name']: a.get('value') for a in r['section'].get('attributes', [])}
        titles = {a['name']: a.get('value') for a in r.get('attributes', [])}
        return titles.get('Title') or attrs.get('Title'), attrs.get('Description') or attrs.get(
            'Study Description'
        )
    if db == 'PRIDE':
        r = request(EBI + 'pride/ws/archive/v2/projects/' + encoded, {})
        require(r['accession'] == key, 'Unmatched PRIDE accession')
        return r.get('title'), r.get('projectDescription') or r.get('description')
    if db == 'CTIS':
        r = request('https://euclinicaltrials.eu/ctis-public-api/retrieve/' + encoded, {})
        require(r['ctNumber'] == key, 'Unmatched CTIS identifier')

        def titles(item):
            if isinstance(item, dict):
                for k, v in item.items():
                    if k == 'publicTitle' and isinstance(v, str):
                        yield v
                    elif isinstance(v, (dict, list)):
                        yield from titles(v)
            elif isinstance(item, list):
                for v in item:
                    yield from titles(v)

        return next(titles(r), ''), ''
    if db == 'DOI':
        try:
            return next((t, s) for k, t, s in datacite([key]) if k.lower() == key.lower())
        except (OSError, ValueError, StopIteration):
            r = request('https://api.crossref.org/works/' + encoded, {})['message']
            require(r['DOI'].lower() == key.lower(), 'Unmatched Crossref DOI')
            return (r.get('title') or [''])[0], r.get('abstract')
    return public_heading(db, key, url)


BATCH = {
    'PubMed': (60, pubmed),
    'ClinicalTrials.gov': (40, trials),
    'DataCite': (20, datacite),
    'GEO DataSets': (16, lambda ids: entrez(ids, 'gds')),
    'BioProject': (8, lambda ids: entrez(ids, 'bioproject')),
}
SINGLE = {
    'ArrayExpress',
    'PRIDE',
    'CTIS',
    'DOI',
    'EudraCT',
    'ISRCTN',
    'UK HRA',
    'EGA',
    'Institution',
    'Synapse',
    'Sponsor',
    'PubMed Central',
    'dbGaP',
    'GitHub',
    'arXiv',
    'Hugging Face',
    'FlowRepository',
    'Cell Atlas',
}


def build_rows(records, version, stamp, previous=None):
    grouped = defaultdict(list)
    saved = {}
    for db, key in records:
        old = (previous or {}).get((db, key))
        if (
            old
            and old['edition'] == version
            and (old['title'] or old['summary'])
            and old['source_url'] == records[db, key]['url']
        ):
            saved[db, key] = old
        else:
            grouped[db].append(key)
    for db, ids in grouped.items():
        size, collect = BATCH.get(db, (1, None))
        for start in range(0, len(ids), size):
            batch = ids[start : start + size]
            found = {}
            failure = ''
            try:
                if collect:
                    data = collect(batch)
                elif db in SINGLE:
                    data = [(batch[0], *single(db, batch[0], records[db, batch[0]]['url']))]
                else:
                    data = []
                for key, title, summary in data:
                    require(key in batch and key not in found, 'Unexpected or duplicate text record')
                    found[key] = clean(title), clean(summary)
            except (OSError, ValueError, KeyError, TypeError, ET.ParseError) as error:
                found = {}
                failure = f'Lookup incomplete ({type(error).__name__}). Retry or open source.'
            for key in batch:
                title, summary = found.get(key, ('', ''))
                status = failure or (
                    'Available'
                    if title and summary
                    else MISSING
                    if title
                    else 'No title returned. Check source.'
                    if summary
                    else MANUAL
                )
                saved[db, key] = dict(
                    database=db,
                    identifier=key,
                    source_url=records[db, key]['url'],
                    edition=version,
                    retrieved_utc=stamp,
                    title=title,
                    summary=summary,
                    text_status=status,
                )
        print(
            f'{db} · {len(ids)} records, {sum(bool(saved[db, k]["title"]) for k in ids)} titles',
            file=sys.stderr,
            flush=True,
        )
    return [saved[key] for key in sorted(records)]


def read_cache(path, d, *, complete=True):
    """Most tools need text for the whole queue. A worksheet needs it only for the records it lists."""
    records = candidates(d)
    result = {}
    with private(path).open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f)
        require(tuple(rows.fieldnames or ()) == HEADER, 'Invalid reviewer material header')
        for row in rows:
            require(None not in row and None not in row.values(), 'Malformed reviewer material')
            key = record_key(row)
            require(
                key not in result and key in records,
                'Reviewer material contains a duplicate or unknown record',
            )
            require(
                row['edition'] == d['snapshot']['version']
                and row['source_url'] == records[key]['url']
                and row['text_status']
                and row['retrieved_utc'],
                'Stale or untraceable reviewer material',
            )
            stamp = datetime.fromisoformat(row['retrieved_utc'].replace('Z', '+00:00'))
            require(
                stamp.utcoffset() == timezone.utc.utcoffset(None)
                and stamp <= datetime.now(timezone.utc),
                'Untraceable retrieval time',
            )
            require(
                row['text_status'] != 'Available' or (row['title'] and row['summary']),
                'Missing reviewer text needs a reason',
            )
            require(
                all(
                    not row[k].lstrip().startswith(('=', '+', '-', '@'))
                    for k in ('title', 'summary', 'text_status')
                ),
                'Unsafe worksheet text',
            )
            result[key] = row
    require(not complete or result.keys() == records.keys(), 'Reviewer material is incomplete')
    return result


def carry_forward(path, d):
    """Reuse an unchanged search. Validate every key and source URL and retain retrieval times."""
    snapshot = d['snapshot']
    previous = dict(d, snapshot=dict(snapshot, version=snapshot['search_version']))
    old = read_cache(path, previous)
    return [dict(row, edition=snapshot['version']) for row in old.values()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    subset = parser.add_mutually_exclusive_group()
    subset.add_argument('--open', action='store_true', help='Keep only outstanding full-stage records')
    subset.add_argument('--record', nargs=2, metavar=('DATABASE', 'IDENTIFIER'), help='Collect one record only')
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--from-search', type=Path, help='Reuse the complete source edition cache offline')
    source.add_argument(
        '--retry', type=Path, help='Keep available text and retry missing records for the same edition'
    )
    args = parser.parse_args()
    try:
        path = private(args.output)
        require(not path.exists(), 'Choose a new local output file')
        d = catalog()
        records = candidates(d)
        if args.open:
            chosen = open_records(d)
            require(chosen, 'No record is open. Reopen one first')
            records = {k: r for k, r in records.items() if k in chosen}
        if args.record:
            key = tuple(args.record)
            require(key in records, 'Unknown record')
            records = {key: records[key]}
        complete = not (args.open or args.record)
        if args.from_search:
            rows = [r for r in carry_forward(args.from_search, d) if record_key(r) in records]
        else:
            old = read_cache(args.retry, d, complete=complete) if args.retry else {}
            rows = build_rows(
                records, d['snapshot']['version'], datetime.now(timezone.utc).isoformat(), old
            )
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(HEADER, rows))
        read_cache(path, d, complete=complete)
        print(f'{len(rows)} rows. Local text only. {dict(Counter(r["text_status"] for r in rows))}')
        return int(any(r['text_status'].startswith('Lookup incomplete') for r in rows))
    except (ValueError, OSError) as e:
        parser.error(str(e))


if __name__ == '__main__':
    raise SystemExit(main())
