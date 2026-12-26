"""Rebuild the external reference passages from their original, local response digests."""

from collections import defaultdict
from hashlib import sha256
import html
import json
import re
from unicodedata import normalize

import benchmark as b
from catalog import require
import bibliographic_passages as excerpts
import publication_status as status
import reference_review as review


def canonical(title):
    return ' '.join(re.findall(r'\w+', normalize('NFKC', title).lower()))


def crossref(raw):
    paper = json.loads(raw)['message']
    abstract = html.unescape(re.sub(r'<[^>]+>', ' ', paper.get('abstract', '')))
    return dict(
        pmid='',
        doi=[paper['DOI'].lower()],
        year=str(paper.get('published', {}).get('date-parts', [['']])[0][0]),
        registry=sorted(set(re.findall(r'\b(?:NCT|ISRCTN)\d{8}\b', abstract.upper()))),
        indexed='',
        title=(paper.get('title') or [''])[0],
        abstract=' '.join(abstract.split()),
        types=[paper.get('type', '')],
    )


def from_openalex(raw):
    paper = json.loads(raw)
    return dict(
        pmid='',
        doi=[paper['doi'].lower().removeprefix('https://doi.org/')],
        year=str(paper['publication_year']),
        registry=[],
        indexed='',
        title=paper['title'],
        abstract='',
        types=[paper['type']],
    )


def capture_index(folder, required):
    """The receipt names give no access to files outside the selected local folder."""
    received = {}
    for path in folder.glob('*.meta'):
        require(not path.is_symlink(), 'Unexpected evidence link')
        key = json.loads(path.read_text(encoding='utf-8'))
        digest = key['sha256']
        if digest not in required:
            continue
        require(sha256(key['url'].encode()).hexdigest() == path.stem, 'Response receipt name mismatch')
        file = path.with_suffix('.xml' if key['url'].startswith(status.ENDPOINT + '?') else '.json')
        require(not file.is_symlink(), 'Unexpected evidence source link')
        raw = file.read_bytes()
        require(sha256(raw).hexdigest() == digest, 'Changed external material')
        received[digest] = (key['url'], raw)
    require(received.keys() == required, 'Incomplete archived source material')
    return received


def metadata(article, originals):
    key = article['pmid'] or article['doi']
    require(key in originals, 'Missing external publication')
    r = {**originals[key]}
    if article['alias_check'] and not r['doi']:
        r['doi'] = [article['doi']]
    require(
        r['pmid'] == article['pmid']
        and r['doi'] == ([article['doi']] if article['doi'] else [])
        and r['year'] == article['year']
        and status.selected_digest(r) == article['selected_fields_sha256'],
        'Changed external citation fields',
    )
    return r


def original_file(source, row, archived):
    more = None
    if row['additional_sha256']:
        url, raw = archived[row['additional_sha256']]
        more = crossref(raw)
        require(
            more['doi'] == source['doi']
            and url == row['additional_source']
            and canonical(more['title']) == canonical(source['title'])
            and not source['abstract'],
            'Invalid supplementary abstract',
        )
    parts = excerpts.excerpt(source, more)
    body = ''.join(f'{i} {label} · {value}\n' for i, (label, value) in enumerate(parts, 1))
    return body, [label for label, _ in parts]


def verify(folder, state):
    panel = state['reference']
    first = panel['files']
    later = {r['reference']: r for r in state['files'].values() if r['reference']}
    require(not (first.keys() & later.keys()), 'Repeated masked reading')
    required = {x['response_sha256'] for x in panel['articles'].values()}
    required.update(r['additional_sha256'] for r in first.values() if r['additional_sha256'])
    archive = capture_index(folder, required)
    originals = {}
    for digest, (url, raw) in archive.items():
        if url.startswith(status.ENDPOINT + '?'):
            originals[digest] = {k: record for k, (record, *_) in status.parse(raw, url).items()}
        else:
            require(
                url.startswith(('https://api.openalex.org/works/', 'https://api.crossref.org/works/')),
                'Unknown source for external publication',
            )
            rec = crossref(raw) if url.startswith('https://api.crossref.org/') else from_openalex(raw)
            originals[digest] = {rec['doi'][0]: rec}
    positions = defaultdict(list)
    for item in [*b.rows(review.BASE / 'lines.csv', review.POINTERS), *state['lines']]:
        positions[item['report_id']].append(item['locator'])
    completed = set()
    for key, article in panel['articles'].items():
        source = metadata(article, originals[article['response_sha256']])
        if key in first:
            item = first[key]
            body, locators = original_file(source, item, archive)
        elif key in later:
            item = later[key]
            _, body, locators = excerpts.material(source)
        else:
            continue
        require(
            sha256(body.encode()).hexdigest() == item['passage_sha256']
            and locators == positions[item['report_id']],
            'Changed masked evidence ' + item['report_id'],
        )
        completed.add(key)
    require(completed == first.keys() | later.keys(), 'Incomplete source replay')
    return len(archive), len(panel['articles']), len(first), len(later)


def main():
    import argparse
    from pathlib import Path
    from catalog import catalog
    from materials import private
    from screening import reconcile
    import supplementary_records

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    d = catalog()
    counts = verify(private(args.folder), supplementary_records.verify(d, reconcile(d)[0]))
    print('Verified %d source responses, %d external citations, %d initial and %d additional files' % counts)


if __name__ == '__main__':
    main()
