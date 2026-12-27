"""Rebuild the external reference passages from their original, local response digests."""

from collections import defaultdict
from hashlib import sha256
import html
import json
import re
from unicodedata import normalize
from urllib.parse import parse_qs, urlsplit

import benchmark as b
from catalog import require
import bibliographic_passages as excerpts
import publication_status as status
import reference_review as review
from reference_sources import REGISTRY


def canonical(title):
    return ' '.join(re.findall(r'\w+', normalize('NFKC', title).lower()))


def crossref(raw, *, issue=False):
    paper = json.loads(raw)['message']
    abstract = html.unescape(re.sub(r'<[^>]+>', ' ', paper.get('abstract', '')))
    publication=(paper.get('published-print') if issue else None) or paper.get('published', {})
    return dict(
        pmid='',
        doi=[paper['DOI'].lower()],
        year=str(publication.get('date-parts', [['']])[0][0]),
        registry=sorted(set(re.findall(r'\b(?:NCT|ISRCTN)\d{8}\b', abstract.upper()))),
        indexed='',
        title=(paper.get('title') or [''])[0],
        abstract=' '.join(abstract.split()),
        types=[paper.get('type', '')],
    )


def from_openalex(raw, *, current=False):
    paper = json.loads(raw)
    if current:
        require(not paper['ids'].get('pmid'),'Unreconciled PubMed link on DOI-only publication')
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


def metadata(article, originals, *, extra=None, current=False):
    key = article['pmid'] or article['doi']
    require(key in originals, 'Missing external publication')
    r = {**originals[key]}
    if article['alias_check'] and not r['doi']:
        r['doi'] = [article['doi']]
    if current:
        mentions = set(r.get('registration_mentions', r['registry']))
        for value in (r['title'], r['abstract'], (extra or {}).get('abstract', '')):
            mentions.update(REGISTRY.findall(value.upper()))
        r['registry'] = sorted(mentions)
        require(
            '|'.join(r['registry']) == article['registries'], 'Different publication registration links'
        )
    require(
        r['pmid'] == article['pmid']
        and r['doi'] == ([article['doi']] if article['doi'] else [])
        and r['year'] == article['year']
        and status.selected_digest(r) == article['selected_fields_sha256'],
        'Changed external citation fields',
    )
    return r


def openalex_abstract(source, identifier, raw, *, current=False):
    """Use only the cited work in a batch and require a complete, ordered abstract."""
    records = [item for item in json.loads(raw)['results'] if item['id'] == identifier]
    require(len(records) == 1, 'Ambiguous OpenAlex work')
    record = records[0]
    pmid = (record['ids'].get('pmid') or '').rstrip('/').split('/')[-1]
    doi = (record.get('doi') or '').lower().removeprefix('https://doi.org/')
    if current:
        require((not pmid or pmid==source['pmid']) and (not doi or doi in source['doi']),
                'Unreconciled identifiers on additional abstract')
    require(
        ((pmid and pmid == source['pmid']) or (doi and doi in source['doi']))
        and (not pmid or not source['pmid'] or pmid == source['pmid'])
        and (not doi or not source['doi'] or doi in source['doi'])
        and canonical(record['title']) == canonical(source['title'])
        and str(record['publication_year']) == source['year']
        and not source['abstract'],
        'OpenAlex publication mismatch',
    )
    words = sorted(
        (position, word)
        for word, positions in record['abstract_inverted_index'].items()
        for position in positions
    )
    require(
        words and [n for n, word in words] == list(range(len(words))),
        'Incomplete OpenAlex abstract',
    )
    return {'abstract': ' '.join(word for n, word in words)}


def supplementary_abstract(source, row, archived, expanded, current=False):
    more = None
    if row['additional_sha256']:
        url, raw = archived[row['additional_sha256']]
        if expanded and url.startswith('https://api.openalex.org/works?'):
            more = openalex_abstract(source, row['additional_source'], raw, current=current)
        else:
            more = crossref(raw)
            require(
                more['doi'] == source['doi']
                and url == row['additional_source']
                and canonical(more['title']) == canonical(source['title'])
                and (not expanded or more['year'] == source['year'])
                and not source['abstract'],
                'Invalid supplementary abstract',
            )
    return more


def original_file(source, row, archived, *, expanded=False, current=False):
    more = supplementary_abstract(source, row, archived, expanded,current=current)
    parts = excerpts.excerpt(source, more, expanded=expanded, current=current)
    body = ''.join(f'{i} {label} · {value}\n' for i, (label, value) in enumerate(parts, 1))
    return body, [label for label, _ in parts]


def citations(archive, articles, *, extras=None):
    originals = {}
    for digest in {r['response_sha256'] for r in articles.values()}:
        url, raw = archive[digest]
        if url.startswith(status.ENDPOINT + '?'):
            originals[digest] = {k: record for k, (record, *_) in status.parse(raw, url).items()}
        else:
            require(
                url.startswith(('https://api.openalex.org/works/', 'https://api.crossref.org/works/')),
                'Unknown source for external publication',
            )
            rec = (crossref(raw,issue=extras is not None) if url.startswith('https://api.crossref.org/')
                   else from_openalex(raw,current=extras is not None))
            originals[digest] = {rec['doi'][0]: rec}
    result = {}
    for k, row in articles.items():
        records = originals[row['response_sha256']]
        extra = None
        if extras and k in extras:
            source = records[row['pmid'] or row['doi']]
            if row['alias_check'] and not source['doi']:
                source = dict(source, doi=[row['doi']])
            extra = supplementary_abstract(source, extras[k], archive, True,current=True)
        result[k] = metadata(row, records, extra=extra, current=extras is not None)
    return result


def check_aliases(articles, sources, audit, archive):
    for receipt in audit['europe_pmc']:
        url, raw = archive[receipt['response_sha256']]
        doc = json.loads(raw)
        records = doc['resultList']['result']
        require(
            url.startswith('https://www.ebi.ac.uk/europepmc/webservices/rest/search?')
            and len(records) == doc['hitCount'],
            'Incomplete Europe PMC lookup',
        )
        query = parse_qs(urlsplit(url).query)['query'][0].lower()
        for key in receipt['reports']:
            doi = articles[key]['doi']
            ids = {r.get('pmid') for r in records if r.get('doi', '').lower() == doi}
            require(doi in query and ids == {articles[key]['pmid']}, 'Incorrect Europe PMC alias')
    for key, row in articles.items():
        if not row['alias_check']:
            continue
        url, raw = archive[row['alias_sha256']]
        record = crossref(raw)
        # Six manual comparisons used publication details in addition to title.
        require(
            url.startswith('https://api.crossref.org/works/')
            and record['doi'] == [row['doi']]
            and (not row['alias_url'] or row['alias_url'] == url)
            and (
                canonical(record['title']) == canonical(sources[key]['title'])
                if 'exact' in row['alias_check'].lower()
                else record['year'] == row['year']
            ),
            'Incorrect original DOI evidence',
        )
    for row in audit['additional_dois']:
        source = sources[row['report_id']]
        url, raw = archive[row['response_sha256']]
        record = crossref(raw)
        require(
            url == row['source']
            and record['doi'] == [row['doi']]
            and record['year'] == source['year']
            and canonical(record['title']) == canonical(source['title']),
            'Incorrect additional DOI evidence',
        )
    for row in audit['additional_registrations']:
        require(
            row['registration'] in sources[row['report_id']]['registration_mentions'],
            'Incorrect additional registration',
        )


def check_bibliographies(panel, archive):
    for item in [*panel['identities'].values(), *panel['prior_identities']]:
        if not item['response_sha256']:
            continue
        url, raw = archive[item['response_sha256']]
        doc = json.loads(raw)
        hits = doc.get('resultList', {}).get('result', [])
        require(
            url.startswith('https://www.ebi.ac.uk/europepmc/webservices/rest/search?')
            and len(hits) == doc['hitCount']
            and any(
                all(
                    item[k] == (hit.get(k, '').lower() if k == 'doi' else hit.get(k, ''))
                    for k in ('pmid', 'doi', 'pmcid')
                )
                for hit in hits
            ),
            'Different source publication',
        )


def check_third_aliases(panel, sources, archive):
    """Validate publication-level metadata beyond the title on legacy citations."""
    from difflib import SequenceMatcher
    from xml.etree import ElementTree as ET

    for key, item in panel['articles'].items():
        reason = item['alias_check']
        if not reason:
            continue
        url, raw = archive[item['alias_sha256']]
        work = json.loads(raw)['message']
        source = sources[key]
        a = canonical(source['title'])
        b_title = canonical((work.get('title') or [''])[0])
        require(
            a and b_title and crossref(raw, issue=True)['year'] == item['year'], 'Incorrect alias year or empty title'
        )
        if 'exact' in reason.lower():
            require(a == b_title, 'Inexact alternate title')
            continue
        _, xml = archive[item['response_sha256']]
        entries = [r for r in ET.fromstring(xml) if r.findtext('MedlineCitation/PMID') == item['pmid']]
        require(len(entries) == 1, 'Missing PubMed record for alternate title')
        record = entries[0].find('MedlineCitation/Article')
        volume = record.findtext('Journal/JournalIssue/Volume', '')
        page = record.findtext('Pagination/MedlinePgn') or record.findtext('Pagination/StartPage', '')
        require(
            volume
            and page
            and canonical(volume) == canonical(work.get('volume', ''))
            and canonical(page.split('-')[0]) == canonical(work.get('page', '').split('-')[0]),
            'Wrong volume or page in DOI crosswalk',
        )
        if 'prefix' in reason:
            require(
                min(len(a), len(b_title)) > 25 and (a.startswith(b_title) or b_title.startswith(a)),
                'Different title stem',
            )
        else:
            author = record.findtext('AuthorList/Author/LastName', '')
            issue = record.findtext('Journal/JournalIssue/Issue', '')
            require(
                author
                and issue
                and canonical(author) == canonical(work['author'][0]['family'])
                and canonical(issue) == canonical(work['issue'])
                and SequenceMatcher(None, a, b_title).ratio() >= 0.70,
                'Different author, title or issue in DOI crosswalk',
            )


def verify_packets(folder, panel, lines, later, *, expanded=False, current=False):
    first = panel['files']
    require(not (first.keys() & later.keys()), 'Repeated masked reading')
    required = {x['response_sha256'] for x in panel['articles'].values()}
    required.update(r['additional_sha256'] for r in first.values() if r['additional_sha256'])
    if current:
        required.update(r['additional_sha256'] for r in panel['extras'].values())
        required.update(
            r['response_sha256']
            for r in [*panel['identities'].values(), *panel['prior_identities']]
            if r['response_sha256']
        )
        required.update(r['alias_sha256'] for r in panel['articles'].values() if r['alias_sha256'])
        required.update(r['response_sha256'] for r in panel['aliases'].values())
        audit = dict(
            europe_pmc=[
                dict(response_sha256=r['response_sha256'], reports=[k]) for k, r in panel['aliases'].items()
            ],
            additional_dois=[],
            additional_registrations=[],
        )
    elif expanded:
        from expanded_review import identity_check

        audit = identity_check(panel['articles'])
        required.update(r['alias_sha256'] for r in panel['articles'].values() if r['alias_sha256'])
        required.update(r['response_sha256'] for r in audit['europe_pmc'] + audit['additional_dois'])
    archive = capture_index(folder, required)
    sources = citations(archive, panel['articles'], extras=panel['extras'] if current else None)
    if current:
        check_bibliographies(panel, archive)
        check_third_aliases(panel, sources, archive)
    if expanded or current:
        check_aliases(panel['articles'], sources, audit, archive)
    positions = defaultdict(list)
    for item in lines:
        positions[item['report_id']].append(item['locator'])
    completed = set()
    for key, source in sources.items():
        if key in first:
            item = first[key]
            body, locators = original_file(
                source, item, archive, expanded=expanded or current, current=current
            )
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


def verify(folder, state):
    lines = [*b.rows(review.BASE / 'lines.csv', review.POINTERS), *state['lines']]
    later = {r['reference']: r for r in state['files'].values() if r['reference']}
    return verify_packets(folder, state['reference'], lines, later)


def main():
    import argparse
    from pathlib import Path
    from catalog import catalog
    from materials import private
    from screening import reconcile
    import supplementary_records

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    kind = parser.add_mutually_exclusive_group()
    kind.add_argument('--expanded', action='store_true', help='Verify the second external assignment')
    kind.add_argument('--traced', action='store_true', help='Verify the third external assignment')
    args = parser.parse_args()
    if args.traced:
        import citation_review

        panel = citation_review.verify_assignment()
        counts = verify_packets(private(args.folder), panel, panel['lines'], {}, current=True)
        print('Verified %d responses, %d external citations and %d masked files' % counts[:3])
        return
    if args.expanded:
        import expanded_review

        panel = expanded_review.verify()
        counts = verify_packets(private(args.folder), panel, panel['lines'], {}, expanded=True)
        print('Verified %d responses, %d external citations and %d masked files' % counts[:3])
        return
    d = catalog()
    counts = verify(private(args.folder), supplementary_records.verify(d, reconcile(d)[0]))
    print(
        'Verified %d source responses, %d external citations, %d initial and %d additional files' % counts
    )


if __name__ == '__main__':
    main()
