#!/usr/bin/env python3
"""Collect the public evidence for each record into one local file with numbered passages.

Two reviewers read the same file, so each can cite a passage that a script can find again.
The files hold article text. Keep them in .work/ and never publish them.
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

from catalog import catalog, require
from materials import clean, private, read_cache, xml_text
from recheck_searches import DATACITE, EBI, NCBI, TRIALS, request
from screening import as_csv, candidates

GEO = 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?'
AGENT = {'User-Agent': 'POLIS-bibliography/1.0'}
INDEX = ('database', 'identifier', 'file', 'basis', 'passages', 'shown', 'characters', 'sha256', 'retrieved_utc')
LIMIT = 16000
TOPICS = [
    re.compile(pattern, re.I)
    for pattern in (
        r'challeng|inoculat|experimental(ly)? infect|intranasal|vaccin|randomi[sz]ed',
        r'\bdays? ?-?\d|baseline|time ?points?|\bvisits?\b|serial|longitudinal|hours? (post|after)|pre-?(challenge|vaccin)',
        r'microarray|transcript|sequenc|cytometr|CyTOF|proteom|metabolom|ELISA|tit(er|re)|antibod|cytokine|symptom',
        r'\bGSE\d|accession|deposited|data availab|clinicaltrials|\bNCT\d|EudraCT|ISRCTN|repositor|dbGaP|\bSDY\d',
        r'participants|volunteers|subjects|enrolled|healthy adults|\bn ?= ?\d',
        r'previously (described|published|reported)|parent (study|trial)|publicly available|downloaded|re-?analy',
    )
]
# Production of the virus stock says nothing about who was exposed or measured.
STOCK = re.compile(r'egg-grown|cell bank|virus stocks? (was|were)|propagat|reverse genetics|plasmid|GMP', re.I)


def fetch(url, *, attempts=3):
    for attempt in range(attempts):
        time.sleep(0.4)
        try:
            with urlopen(Request(url, headers=AGENT), timeout=90) as response:
                return response.read()
        except OSError as error:
            if isinstance(error, HTTPError):
                error.close()
                if error.code not in (408, 429, 500, 502, 503, 504):
                    raise
            if attempt == attempts - 1:
                raise
            time.sleep(2 ** (attempt + 1))


def table_text(item):
    rows = [' | '.join(xml_text(c) for c in row if c.tag in ('td', 'th')) for row in item.iter('tr')]
    return ' // '.join(r for r in rows if r.strip(' |'))[:4000]


def passages(root):
    """Yield (section, text) in reading order. References and equations are left out."""

    def walk(node, path):
        for child in node:
            tag = child.tag
            if tag == 'sec':
                heading = xml_text(child.find('title'))
                yield from walk(child, [*path, heading] if heading else path)
            elif tag == 'p':
                nested = [c for c in child.iter() if c.tag in ('table-wrap', 'fig')]
                text = xml_text(child)
                if text and not nested:
                    yield path, text
                for part in nested:
                    yield from walk([part], path)
            elif tag in ('table-wrap', 'fig', 'supplementary-material'):
                label = ' '.join(xml_text(child.find(t)) for t in ('label', 'caption') if child.find(t) is not None)
                body = table_text(child) if tag == 'table-wrap' else ''
                if label or body:
                    yield [*path, tag.replace('-wrap', '')], ' '.join((label, body)).strip()
            elif tag == 'list':
                text = ' ; '.join(xml_text(i) for i in child.iter('list-item'))
                if text:
                    yield path, text
            elif tag in ('ack', 'notes', 'app', 'app-group', 'fn-group', 'boxed-text', 'fig-group'):
                yield from walk(child, [*path, xml_text(child.find('title')) or tag])
            elif tag == 'fn':
                text = xml_text(child)
                if text:
                    yield path, text

    for name in ('body', 'back', 'floats-group'):
        part = root.find('.//' + name)
        if part is not None:
            yield from walk(part, [] if name == 'body' else [name])


def full_text(pmcid):
    """Open full text from PubMed Central, then from Europe PMC. Closed articles return nothing."""
    try:
        document = fetch(NCBI + 'efetch.fcgi?' + urlencode({'db': 'pmc', 'id': pmcid[3:], 'retmode': 'xml'}))
        if b'does not allow downloading of the full text' in document:
            return '', []
        source, found = 'PubMed Central', list(passages(ET.fromstring(document)))
        if len(found) <= 5:
            document = fetch(EBI + f'europepmc/webservices/rest/{pmcid}/fullTextXML', attempts=1)
            source, found = 'Europe PMC', list(passages(ET.fromstring(document)))
    except (OSError, ET.ParseError):
        return '', []
    return (source, [(' › '.join(path) or 'Text', text) for path, text in found]) if len(found) > 5 else ('', [])


def choose(found, limit=LIMIT):
    """Keep whole passages that bear on eligibility, in reading order, up to a length limit."""

    def score(item):
        where, text = item[1]
        value = sum(bool(topic.search(text)) for topic in TOPICS)
        value += 2 * bool(re.search(r'method|participant|subject|design|availab|sampl|table', where, re.I))
        return value - 4 * bool(STOCK.search(text) and not re.search(r'wild.?type', text, re.I))

    kept, size = [], 0
    for index, (where, text) in sorted(enumerate(found), key=lambda i: (-score(i), i[0])):
        if size + len(text) <= limit:
            kept.append(index)
            size += len(text)
    return sorted(kept)


def pubmed(pmids):
    """Title, abstract, notices and linked identifiers for up to 100 citations."""
    url = NCBI + 'efetch.fcgi?' + urlencode({'db': 'pubmed', 'retmode': 'xml', 'id': ','.join(pmids)})
    for entry in ET.fromstring(fetch(url)):
        cite = entry.find('MedlineCitation')
        paper = cite.find('Article') if cite is not None else entry.find('BookDocument')
        if paper is None:
            continue
        cite = paper if cite is None else cite
        lines = []
        for part in paper.findall('Abstract/AbstractText') + cite.findall('OtherAbstract/AbstractText'):
            if xml_text(part):
                lines.append((part.get('Label') or 'Abstract', xml_text(part)))
        notices = [
            f'{c.get("RefType")} {xml_text(c.find("PMID"))}'.strip()
            for c in cite.findall('CommentsCorrectionsList/CommentsCorrections')
            if c.get('RefType') not in ('Cites', 'CommentOn')
        ]
        ids = {i.get('IdType'): xml_text(i) for i in entry.findall('PubmedData/ArticleIdList/ArticleId')}
        date = paper.find('Journal/JournalIssue/PubDate')
        yield (
            cite.findtext('PMID'),
            dict(
                title=xml_text(paper.find('ArticleTitle')) or xml_text(paper.find('Book/BookTitle')),
                facts=[
                    ('Journal', f'{paper.findtext("Journal/ISOAbbreviation") or ""} {xml_text(date)[:4]}'.strip()),
                    ('Publication types', ', '.join(xml_text(t) for t in paper.iter('PublicationType'))),
                    ('Listed identifiers', ', '.join(xml_text(a) for a in paper.iter('AccessionNumber'))),
                    ('Notices', ', '.join(notices)),
                ],
                abstract=lines,
                pmcid=ids.get('pmc', ''),
            ),
        )


def trial(key):
    """The registry record, including posted participant flow and outcome results."""
    record = request(TRIALS + '/' + quote(key), {'format': 'json'})
    p = record['protocolSection']
    part = lambda name: p.get(name, {})
    design, arms, out = part('designModule'), part('armsInterventionsModule'), part('outcomesModule')
    facts = [
        ('Official title', part('identificationModule').get('officialTitle')),
        ('Status', part('statusModule').get('overallStatus')),
        ('Start', part('statusModule').get('startDateStruct', {}).get('date')),
        ('Study type', design.get('studyType')),
        ('Design', json.dumps(design.get('designInfo', {}))),
        ('Enrollment', json.dumps(design.get('enrollmentInfo', {}))),
        ('Conditions', ', '.join(part('conditionsModule').get('conditions', []))),
        ('Results posted', 'yes' if record.get('hasResults') else 'no'),
        ('References', ', '.join(r.get('pmid', '') for r in part('referencesModule').get('references', []))),
    ]
    text = [('Brief summary', part('descriptionModule').get('briefSummary', ''))]
    text.append(('Detailed description', part('descriptionModule').get('detailedDescription', '')[:6000]))
    for a in arms.get('armGroups', []):
        text.append(('Arm', ' · '.join(filter(None, (a.get('label'), a.get('type'), a.get('description'))))))
    for i in arms.get('interventions', []):
        text.append(('Intervention', ' · '.join(filter(None, (i.get('type'), i.get('name'), i.get('description'))))))
    for kind in ('primaryOutcomes', 'secondaryOutcomes', 'otherOutcomes'):
        for o in out.get(kind, [])[:25]:
            text.append((kind, ' · '.join(filter(None, (o.get('measure'), o.get('description'), o.get('timeFrame'))))))
    results = record.get('resultsSection', {})
    for period in results.get('participantFlowModule', {}).get('periods', []):
        for m in period.get('milestones', []):
            counts = ', '.join(f'{a.get("groupId")} {a.get("numSubjects")}' for a in m.get('achievements', []))
            text.append(('Participant flow', f'{period.get("title")} · {m.get("type")} · {counts}'))
    for o in results.get('outcomeMeasuresModule', {}).get('outcomeMeasures', [])[:25]:
        text.append(('Posted result', ' · '.join(filter(None, (o.get('title'), o.get('timeFrame'), o.get('unitOfMeasure'))))))
    return part('identificationModule').get('briefTitle', ''), facts, [(w, ' '.join(t.split())) for w, t in text if t]


def spread(values, limit=14):
    """Show every value of a short field and a few examples of a long one."""
    counts = Counter(values)
    shown = ', '.join(f'{v} ({n})' for v, n in counts.most_common(limit))
    return f'{len(counts)} different values in {sum(counts.values())} samples · {shown}' + (', …' if len(counts) > limit else '')


def geo(key):
    """The series record with sample fields summarized over all samples."""
    lines = fetch(GEO + urlencode(dict(acc=key, targ='self', form='text', view='quick'))).decode('utf-8', 'replace')
    field = lambda name: [v.strip() for v in re.findall(rf'^!Series_{name} = (.*)$', lines, re.M)]
    require(field('geo_accession') == [key], f'Unmatched series {key}')
    text = [('Summary', ' '.join(field('summary'))), ('Overall design', ' '.join(field('overall_design')))]
    samples = fetch(GEO + urlencode(dict(acc=key, targ='gsm', form='text', view='brief'))).decode('utf-8', 'replace')
    groups = {}
    for name, value in re.findall(r'^!Sample_(title|source_name_ch1|organism_ch1|characteristics_ch1) = (.*)$', samples, re.M):
        value = value.strip()
        if name == 'characteristics_ch1':
            name, _, value = value.partition(':') if ':' in value else ('characteristic', '', value)
        groups.setdefault(name.strip(), []).append(value.strip())
    text += [(f'Sample field · {name}', spread(values)) for name, values in groups.items()]
    facts = [
        ('Series type', ', '.join(field('type'))),
        ('Samples', str(len(field('sample_id')))),
        ('Linked PMIDs', ', '.join(field('pubmed_id'))),
        ('Relations', ' · '.join(field('relation'))[:1500]),
        ('Supplementary files', str(len(field('supplementary_file')))),
    ]
    return (field('title') or [''])[0], facts, [(w, t) for w, t in text if t]


def biostudies(key):
    record = request(EBI + 'biostudies/api/v1/studies/' + quote(key), {})
    require(record['accno'] == key, f'Unmatched accession {key}')
    texts = []

    def walk(node, path):
        if isinstance(node, dict):
            name = node.get('type') or path
            for a in node.get('attributes', []):
                if a.get('value') and a.get('name') not in ('AttachTo', 'RootPath', 'Email'):
                    texts.append((f'{name} · {a["name"]}', str(a['value'])[:3000]))
            for k in ('section', 'subsections', 'links'):
                walk(node.get(k), name)
        elif isinstance(node, list):
            for item in node:
                walk(item, path)

    walk(record, 'Study')
    title = next((t for w, t in texts if w.endswith('Title')), '')
    return title, [], texts[:80]


def doi(key):
    a = request(DATACITE + '/' + quote(key, safe='/'), {})['data']['attributes']
    facts = [
        ('Type', ' '.join(filter(None, (a['types'].get('resourceTypeGeneral'), a['types'].get('resourceType'))))),
        ('Publisher', a.get('publisher') if isinstance(a.get('publisher'), str) else (a.get('publisher') or {}).get('name')),
        ('Year', str(a.get('publicationYear') or '')),
        ('Version', a.get('version')),
        ('Related items', ', '.join(f'{r.get("relationType")} {r.get("relatedIdentifier")}' for r in a.get('relatedIdentifiers', [])[:25])),
    ]
    text = [(d.get('descriptionType') or 'Description', clean(d.get('description'))[:6000]) for d in a.get('descriptions', [])]
    return clean((a.get('titles') or [{}])[0].get('title')), facts, [(w, t) for w, t in text if t]


def bioproject(key):
    """The project text and the GEO series or citations that NCBI links to it."""
    uid = request(NCBI + 'esearch.fcgi', {'db': 'bioproject', 'term': key + '[Project Accession]', 'retmode': 'json'})
    uid = uid['esearchresult']['idlist'][0]
    r = request(NCBI + 'esummary.fcgi', {'db': 'bioproject', 'id': uid, 'retmode': 'json'})['result'][uid]
    require(r['project_acc'] == key, f'Unmatched project {key}')
    links = {}
    for db in ('gds', 'pubmed'):
        found = request(NCBI + 'elink.fcgi', {'dbfrom': 'bioproject', 'db': db, 'id': uid, 'retmode': 'json'})
        ids = [i for s in found.get('linksets', []) for b in s.get('linksetdbs', []) for i in b['links']][:20]
        if db == 'gds' and ids:
            data = request(NCBI + 'esummary.fcgi', {'db': db, 'id': ','.join(ids), 'retmode': 'json'})['result']
            ids = sorted({data[i]['accession'] for i in ids if data[i]['accession'].startswith('GSE')})
        links[db] = ', '.join(ids)
    facts = [('Data type', r.get('project_data_type')), ('Linked GEO series', links['gds']), ('Linked PMIDs', links['pubmed'])]
    return r.get('project_title', ''), facts, [('Description', r['project_description'])] if r.get('project_description') else []


def page(url):
    """Visible text of a public registry page that has no structured interface."""
    markup = fetch(url)[:900000].decode('utf-8', 'replace')
    markup = re.sub(r'(?is)<(script|style|nav|header|footer)\b.*?</\1>', ' ', markup)
    lines = [clean(part) for part in re.split(r'(?i)</(?:tr|p|h\d|li|div|dd|section)>|<br\s*/?>', markup)]
    kept, size = [], 0
    for line in dict.fromkeys(lines):
        if len(line) > 3 and size < 24000:
            kept.append(('Page', line[:3000]))
            size += len(kept[-1][1])
    return kept


def eudract(key):
    """The first national protocol page, which holds the design, arms and endpoints."""
    site = 'https://www.clinicaltrialsregister.eu/ctr-search/'
    listing = fetch(site + 'search?query=' + quote(key)).decode('utf-8', 'replace')
    found = re.search(rf'trial/{re.escape(key)}/([A-Z0-9-]+)"', listing)
    require(found, f'No protocol page for {key}')
    return page(site + f'trial/{key}/{found[1]}')


def article(key):
    """An article known only by its DOI or PubMed Central number, looked up in Europe PMC."""
    term = f'PMCID:{key}' if key.startswith('PMC') else f'DOI:"{key}"'
    query = {'query': term, 'resultType': 'core', 'format': 'json'}
    hits = request(EBI + 'europepmc/webservices/rest/search', query)['resultList']['result']
    require(hits, f'No article for {key}')
    hit = hits[0]
    facts = [('Listed identifiers', ', '.join(filter(None, (hit.get('pmid'), hit.get('pmcid'), hit.get('doi')))))]
    lines = [('Abstract', clean(hit['abstractText']))] if hit.get('abstractText') else []
    return clean(hit.get('title')), facts, lines, hit.get('pmcid')


def by_doi(key):
    """An article where Europe PMC has it, else the metadata that DataCite or Crossref holds."""
    try:
        return article(key)
    except ValueError:
        pass
    try:
        return *doi(key), None
    except (OSError, KeyError):
        a = request('https://api.crossref.org/works/' + quote(key, safe='/'), {})['message']
        lines = [('Abstract', clean(a['abstract']))] if a.get('abstract') else []
        facts = [('Type', a.get('type')), ('Published in', ', '.join(a.get('container-title', [])))]
        return clean((a.get('title') or [''])[0]), facts, lines, None


READERS = {'ClinicalTrials.gov': trial, 'GEO DataSets': geo, 'ArrayExpress': biostudies, 'DataCite': doi, 'BioProject': bioproject}


def collect(key, url, saved, citation, *, complete=False):
    """Return the evidence level, the header facts and the numbered passages for one record."""
    db, name = key
    title, facts, basis = saved['title'], [], 'title and summary' if saved['summary'] else 'title only'
    found = [('Summary', saved['summary'])] if saved['summary'] else []
    if db == 'PubMed':
        require(citation, f'No citation for {name}')
        title, facts, found = citation['title'], citation['facts'], citation['abstract']
        basis = 'abstract' if found else 'title only'
        if citation['pmcid']:
            source, body = full_text(citation['pmcid'])
            if body:
                basis = 'full text'
                facts = [*facts, ('Full text', f'{citation["pmcid"]} from {source}')]
                keep = range(len(body)) if complete else choose(body)
                if len(keep) < len(body):
                    facts.append(('Passages shown', f'{len(keep)} of {len(body)} in the article'))
                found = [*found, *(body[i] for i in keep)]
    elif db in READERS:
        title, facts, found = READERS[db](name)
        basis = 'registry record' if db == 'ClinicalTrials.gov' else 'repository record'
    elif db in ('DOI', 'PubMed Central'):
        title, facts, found, pmcid = by_doi(name)
        basis = 'abstract' if found else 'title only'
        body = full_text(pmcid)[1] if pmcid else []
        if body:
            basis, found = 'full text', [*found, *(body[i] for i in choose(body))]
    else:
        if db == 'ISRCTN':
            url = 'https://trialsearch.who.int/Trial2.aspx?TrialID=' + quote(name)
        try:
            lines = eudract(name) if db == 'EudraCT' else page(url)
        except OSError:
            require(found, f'No text for {name}')
            lines = []
        if lines:
            found, basis = [*found, *lines], 'web page'
    return basis, title, [(k, v) for k, v in facts if v], found


def linked(d, pmid):
    """The deposits and registration that the reading list ties to one report."""
    row = next((r for r in d['shortlist'] if r['pmid'] == pmid), None)
    for name in filter(None, (row[k] for k in ('accession', 'companion', 'trial'))) if row else ():
        source = trial if name.startswith('NCT') else geo if name.startswith('GSE') else biostudies
        try:
            title, facts, found = source(name)
        except (OSError, ValueError, KeyError):
            yield f'{name}', 'This linked record could not be opened'
            continue
        yield f'{name} title', title
        yield from ((f'{name} {where}', str(text)) for where, text in [*facts, *found] if text)


def write(folder, key, url, result, stamp):
    basis, title, facts, found = result
    name = re.sub(r'[^A-Za-z0-9]+', '-', ' '.join(key)).strip('-').lower() + '.txt'
    head = [f'RECORD {key[0]} {key[1]}', f'Source: {url}', f'Title: {title}', f'Evidence level: {basis}']
    head += [f'{k}: {v}' for k, v in facts]
    body = [f'[P{i}] {where}: {text}' for i, (where, text) in enumerate(found, 1)]
    text = '\n'.join(head) + '\n\n' + '\n\n'.join(body) + '\n'
    (folder / name).write_text(text, encoding='utf-8')
    return dict(
        database=key[0],
        identifier=key[1],
        file=name,
        basis=basis,
        passages=len(found),
        shown=len(body),
        characters=len(text),
        sha256=sha256(text.encode()).hexdigest(),
        retrieved_utc=stamp,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('records', type=Path, help='CSV with database and identifier columns')
    parser.add_argument('material', type=Path, help='Local cache from materials.py')
    parser.add_argument('output', type=Path, help='Local folder. Finished records are kept and skipped')
    parser.add_argument('--complete', action='store_true', help='Keep the whole article and add linked deposits')
    args = parser.parse_args()
    d = catalog()
    folder = private(args.output)
    folder.mkdir(parents=True, exist_ok=True)
    queue = candidates(d)
    old = dict(d, snapshot=dict(d['snapshot'], version=d['snapshot']['search_version']))
    cache = read_cache(args.material, old)
    with args.records.open(encoding='utf-8', newline='') as f:
        wanted = [(r['database'], r['identifier']) for r in csv.DictReader(f)]
    require(wanted and set(wanted) <= queue.keys(), 'Unknown record')
    index = folder / 'index.csv'
    done = {}
    if index.exists():
        with index.open(encoding='utf-8', newline='') as f:
            done = {(r['database'], r['identifier']): r for r in csv.DictReader(f)}
    todo = [k for k in wanted if k not in done]
    citations = {}
    pmids = [k[1] for k in todo if k[0] == 'PubMed']
    for start in range(0, len(pmids), 100):
        citations.update(pubmed(pmids[start : start + 100]))
    failed = Counter()
    for number, key in enumerate(todo, 1):
        url = queue[key]['url']
        try:
            result = collect(key, url, cache[key], citations.get(key[1]), complete=args.complete)
            if args.complete:
                result = (*result[:3], [*result[3], *linked(d, key[1])])
        except (OSError, ValueError, KeyError, IndexError, TypeError, ET.ParseError) as error:
            failed[f'{key[0]} {type(error).__name__}'] += 1
            continue
        stamp = datetime.now(timezone.utc).isoformat(timespec='seconds')
        done[key] = write(folder, key, url, result, stamp)
        if number % 20 == 0 or number == len(todo):
            index.write_text(as_csv(INDEX, [done[k] for k in sorted(done)]), encoding='utf-8')
            print(f'{number} of {len(todo)}', flush=True)
    index.write_text(as_csv(INDEX, [done[k] for k in sorted(done)]), encoding='utf-8')
    print(f'{len(done)} files. {dict(Counter(r["basis"] for r in done.values()))}. Not collected: {dict(failed)}')
    return int(bool(failed))


if __name__ == '__main__':
    raise SystemExit(main())
