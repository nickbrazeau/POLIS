"""Reconstruct searches for alternate public text from dated bibliographic captures."""

from collections import defaultdict
from datetime import datetime, timezone
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import csv
from hashlib import sha256
import json
import re
import unicodedata
from urllib.parse import quote, urlencode
import xml.etree.ElementTree as ET

from benchmark import rows
from catalog import DATA, require, indexed
from reference_review import read_time
from screening import record_key

BASE = DATA / 'review/history/2026-12-26.27/availability'
EP = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search?'
CROSS = 'https://api.crossref.org/works'
CLOUD = 'https://pmc-oa-opendata.s3.amazonaws.com/'
HANDLES = 'https://doi.org/api/handles/'
DC = 'https://api.datacite.org/dois/'
SELECT = 'DOI,title,published,author,ISSN,volume,page,abstract'
KEY = ('database', 'identifier')
FIELDS = ('title', 'author', 'issn', 'year', 'volume', 'page')
CALL = ('file', 'request_sha256', 'code', 'started_utc', 'retrieved_utc', 'bytes', 'sha256')
MATCH = ('pmid', 'source', 'rank', 'doi', *FIELDS, 'abstract')
DISCOVERY = (
    *KEY,
    'previous_level',
    'pmcid',
    'previous_doi',
    'index_source',
    'index_id',
    'index_doi',
    'works_checked',
    'doi_alias',
    'alternative_doi',
    'public_version',
    'document',
    'material',
    'batch',
    'parent_doi',
)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def normalized(value):
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFKC', str(value or '')).casefold())


def matching_fields(article, work):
    """The six checks must refer to the same candidate. Missing data cannot agree."""
    info = article.get('journalInfo') or {}
    issn = (info.get('journal') or {}).get('issn')
    author = ((article.get('authorList') or {}).get('author') or [{}])[0].get('lastName')
    first = (work.get('author') or [{}])[0].get('family')
    date = (work.get('published') or {}).get('date-parts') or [[]]

    def eq(a, b):
        return bool(normalized(a)) and normalized(a) == normalized(b)

    def page(s):
        return re.split(r'[-‐‑‒–—−]', str(s or ''), maxsplit=1)[0]

    return {
        'title': eq(article.get('title'), (work.get('title') or [''])[0]),
        'author': eq(author, first),
        'issn': any(eq(issn, x) for x in (work.get('ISSN') or [])),
        'year': eq(article.get('pubYear'), (date[0] or [None])[0]),
        'volume': eq(info.get('volume'), work.get('volume')),
        'page': eq(page(article.get('pageInfo')), page(work.get('page'))),
    }


def rank_url(title):
    return CROSS + '?' + urlencode({'query.title': title, 'rows': 5, 'select': SELECT})


def crossref(doi):
    return CROSS + '/' + quote(doi, safe='/')


def pmids_url(keys):
    return EP + urlencode(
        dict(
            query='SRC:MED AND (' + ' OR '.join('EXT_ID:' + k for k in keys) + ')',
            format='json',
            pageSize=100,
            resultType='core',
        )
    )


def doi_url(doi):
    return EP + urlencode(dict(query='DOI:"' + doi + '"', format='json', resultType='core'))


def expected_batches(pub):
    covered = [k for k, r in pub.items() if r['pmcid'] and r['level'] in ('abstract', 'title only')]
    seen = set(covered)
    remaining = [k for k in pub if k not in seen]
    yield 'epmc.json', covered
    for i in range(0, len(remaining), 50):
        yield 'ep-' + str(i) + '.json', remaining[i : i + 50]


def selection(d):
    # These are historical decisions. Current votes are attached separately.
    return {record_key(r): r for r in d['assessments'] if r['outcome'] in ('unclear', 'unavailable')}


def candidates(pmid, source, article, works):
    return [
        dict(
            pmid=pmid,
            source=source,
            rank=str(pos),
            doi=work['DOI'].lower(),
            **{k: 'yes' if v else 'no' for k, v in matching_fields(article, work).items()},
            abstract='yes' if work.get('abstract', '').strip() else 'no',
        )
        for pos, work in enumerate(works, 1)
    ]


def scores(row):
    return sum(row[k] == 'yes' for k in FIELDS)


def unique_match(matches, known):
    exact = [m for m in matches if scores(m) == len(FIELDS)]
    if len(exact) != 1:
        return None
    row = exact[0]
    return row if not (known.get(row['doi'], set()) - {row['pmid']}) else None


def known_dois():
    known = defaultdict(set)
    for name in (
        'report_aliases.csv',
        'bibliography.csv',
        'history/2026-12-23.1/pubmed-aliases.csv',
        'history/2026-12-26.18/reference/articles.csv',
        'history/2026-12-26.20/reading-list/citations.csv',
    ):
        with (DATA / 'review' / name).open(encoding='utf-8', newline='') as f:
            for r in csv.DictReader(f):
                for doi in (r.get('doi') or r.get('dois') or '').lower().split('|'):
                    if doi and r['pmid']:
                        known[doi].add(r['pmid'])
    return known


def extend_dois(known, records, matches):
    # Consider all new citations together so that row order cannot grant priority.
    for r in records:
        if r['database'] == 'PubMed':
            for field in ('index_doi', 'previous_doi', 'doi_alias'):
                if r.get(field):
                    known[r[field].lower()].add(r['identifier'])
    for m in matches:
        if scores(m) == len(FIELDS):
            known[m['doi']].add(m['pmid'])


def requests(base=BASE):
    calls = indexed(rows(base / 'responses.csv', CALL), 'file')
    for key, v in calls.items():
        require(
            re.fullmatch(r'[A-Za-z0-9.-]+\.(?:xml|pdf|json)', key)
            and '..' not in key
            and re.fullmatch('[0-9a-f]{64}', v['request_sha256']),
            'Invalid response index',
        )
        require(
            v['code'] in ('200', '404')
            and (
                not v['started_utc']
                and key == 'epmc.json'
                or v['started_utc']
                and read_time(v['started_utc']) <= read_time(v['retrieved_utc'])
            )
            and read_time(v['retrieved_utc']).date().isoformat() == '2026-12-26',
            'Invalid response chronology',
        )
        require(
            (
                v['code'] == '200'
                and re.fullmatch('[1-9][0-9]*', v['bytes'])
                and re.fullmatch('[a-f0-9]{64}', v['sha256'])
            )
            or (v['code'] == '404' and not v['bytes'] and not v['sha256']),
            'Invalid response hash or size',
        )
    return calls


def fetch(url):
    for attempt in range(3):
        time.sleep(1.2 if url.startswith(CROSS) else 0.4)
        try:
            with urlopen(
                Request(url, headers={'User-Agent': 'POLIS-public-coverage/1.0'}), timeout=60
            ) as reply:
                require(reply.geturl().startswith('https://'), 'Unexpected redirect')
                body = reply.read(12 * 1024 * 1024 + 1)
                require(0 < len(body) <= 12 * 1024 * 1024, 'Unexpected response size')
                return reply.status, body
        except OSError as error:
            if isinstance(error, HTTPError) and error.code == 404:
                return 404, b''
            if (
                attempt == 2
                or isinstance(error, HTTPError)
                and error.code not in (408, 429, 500, 502, 503, 504)
            ):
                raise
            time.sleep(2 ** (attempt + 1))


def recapture(folder, name, url, expected, reader=fetch):
    start = datetime.now(timezone.utc).isoformat(timespec='seconds')
    entry = dict(file=name, request_sha256=sha256(url.encode()).hexdigest(), started_utc=start)
    try:
        code, raw = reader(url)
        if code == 200:
            with (folder / name).open('xb') as f:
                f.write(raw)
        entry.update(
            code=str(code), bytes=str(len(raw)) if raw else '', sha256=sha256(raw).hexdigest() if raw else ''
        )
    except (ValueError, OSError) as error:
        entry.update(error=type(error).__name__)
        raise
    finally:
        entry.update(retrieved_utc=datetime.now(timezone.utc).isoformat(timespec='seconds'))
        with (folder / 'retrievals.jsonl').open('a', encoding='utf-8') as f:
            f.write(json.dumps(entry, sort_keys=True) + '\n')
    require(expected['code'] == entry['code'], 'Recheck changed access for ' + name)
    if name.endswith('.pdf'):
        require(expected['sha256'] == entry['sha256'], 'Recheck changed public PDF ' + name)
    return entry


class Captures:
    """A request can be checked without publishing titles, abstracts, people or document text."""

    def __init__(self, calls, folder=None, repeat=None):
        self.calls = calls
        self.folder = folder
        self.repeat = repeat
        self.seen = set()

    def check(self, name, url, *, optional=False):
        require(name in self.calls and name not in self.seen, 'Missing or duplicate response ' + name)
        self.seen.add(name)
        c = self.calls[name]
        # Title search URLs contain the private source wording. Recompute from local metadata on replay.
        require(
            (url is None and self.folder is None and name.startswith('rank-'))
            or (url and c['request_sha256'] == sha256(url.encode()).hexdigest()),
            'Different resolver query ' + name,
        )
        if self.repeat:
            c = recapture(self.folder, name, url, c, self.repeat)
        if c['code'] == '404':
            require(optional, 'Missing required resolver response')
            return None
        if self.folder is None:
            return None
        path = self.folder / name
        require(
            path.is_file() and path.stat().st_size == int(c['bytes']) and sha(path) == c['sha256'],
            'Local response does not match ' + name,
        )
        return json.loads(path.read_bytes()) if name.endswith('.json') else path

    def finish(self):
        require(self.seen == self.calls.keys(), 'Unaccounted resolver calls')


def verify_alias(check, pmid, old, new):
    require(old and new and old != new, 'Missing DOI alias')
    for i, doi in enumerate((old, new)):
        data = check(f'handles-{pmid}-{i}.json', HANDLES + quote(doi, safe='/'))
        if data:
            values = [x['data']['value'].lower() for x in data['values'] if x['type'] == 'HS_ALIAS']
            require(values == ([new] if i == 0 else []), 'Invalid DOI handle relationship')
    info = check('registry-' + pmid + '-1.json', crossref(new))
    if info:
        require(info['message']['DOI'].lower() == new, 'Different DOI in alias response')


def check_cloud(check, row, version=None):
    k = row['pmcid']
    listing = check(
        k + '-list.xml', CLOUD + '?' + urlencode({'list-type': 2, 'prefix': k + '.', 'delimiter': '/'})
    )
    if listing:
        root = ET.fromstring(listing.read_bytes())
        keys = [r.text for r in root.findall('./{*}CommonPrefixes/{*}Prefix')]
        require(len(keys) <= 1, 'More than one public version')
        version = keys[0].rstrip('/') if keys else ''
        require(
            root.findtext('{*}Prefix') == k + '.'
            and root.findtext('{*}IsTruncated') == 'false'
            and keys == ([version + '/'] if version else []),
            'Unexpected PMC inventory',
        )
    if not version:
        return ''
    require(re.fullmatch(re.escape(k) + r'\.[1-9][0-9]*', version), 'Invalid article version')
    base = CLOUD + version + '/' + version
    data = check(version + '.json', base + '.json')
    if data:
        require(
            data['pmcid'] == k
            and str(data['pmid']) == row['identifier']
            and str(data['version']) == version.split('.')[1]
            and data['is_pmc_openaccess'] is True
            and data['is_retracted'] is False
            and (not row['doi'] or data['doi'].lower() == row['doi'].lower())
            and all(
                data[t + '_url'].split('?')[0] == 's3://pmc-oa-opendata/' + version + '/' + version + '.' + t
                for t in ('pdf', 'xml')
            ),
            'Article version, access or provenance changed',
        )
    xml = check(version + '.xml', base + '.xml')
    if xml:
        require(not ET.fromstring(xml.read_bytes()).findall('.//body//p'), 'Unexpected body paragraphs')
    check(version + '.pdf', base + '.pdf')
    return version


def work_row(row):
    return dict(
        database=row['database'],
        identifier=row['identifier'],
        previous_level=row['level'],
        pmcid=row['pmcid'],
        previous_doi=row['doi'],
        index_source='',
        index_id='',
        index_doi='',
        works_checked='',
        doi_alias='',
        alternative_doi='',
        public_version='',
        document='',
        material='',
        batch='',
        parent_doi='',
    )


def lookup(d, calls, folder=None, *, published=None, repeat=None):
    """Build the reduced source table locally, or enforce the same selection using public fields only."""
    require(not repeat or folder is not None, 'A private output directory is required')
    look = Captures(calls, folder, repeat)
    check = look.check
    actual = folder is not None
    require(actual or published is not None, 'Provide local captures or a published index')
    original = selection(d)
    pub = {k: r for (db, k), r in original.items() if db == 'PubMed'}
    targets = {k: r for (db, k), r in original.items() if db in ('PubMed', 'DOI')}
    output = {k: work_row(r) for k, r in targets.items()}
    if not actual:
        saved = indexed(published[0], 'identifier')
        require(saved.keys() == output.keys(), 'Alternate lookup frame changed')
    by_key = defaultdict(list)
    if not actual:
        for v in published[1]:
            require(
                v['pmid'] in pub
                and all(v[k] in ('yes', 'no') for k in (*FIELDS, 'abstract'))
                and re.fullmatch(r'10\.[0-9]{4,9}/\S+', v['doi'])
                and v['doi'] == v['doi'].lower(),
                'Invalid candidate metadata',
            )
            by_key[v['pmid']].append(v)
    known = known_dois()
    results = []
    articles = {}
    deferred = {}
    for name, ids in expected_batches(pub):
        data = check(name, pmids_url(ids))
        if actual:
            found = indexed(data['resultList']['result'], 'id')
            require(
                len(found) == int(data['hitCount']) and set(found) <= set(ids), 'Unexpected Europe PMC result'
            )
            articles.update(found)
        for k in ids:
            r = output[k]
            if actual:
                if k not in found:
                    continue
                a = found[k]
                require(
                    a['source'] == 'MED'
                    and a.get('pmcid', '') == r['pmcid']
                    and (r['previous_level'] != 'title only' or not a.get('abstractText')),
                    'Check new Europe PMC record or abstract',
                )
                r.update(index_source='MED', index_id=k, index_doi=a.get('doi', '').lower())
            else:
                r.update({field: saved[k][field] for field in ('index_source', 'index_id', 'index_doi')})
    for k, orig in targets.items():
        r = output[k]
        if orig['database'] == 'DOI':
            idkey = '-id-' + k.split('/')[0] + '.json'
            ep = check('epdoi' + idkey, doi_url(k))
            dc = check('dc' + idkey, DC + quote(k, safe='/'), optional=True)
            cr = check('cr' + idkey, crossref(k), optional=True)
            registered = [s for s in ('dc', 'cr') if calls[s + idkey]['code'] == '200']
            require(len(registered) == 1, 'Ambiguous DOI registration')
            if registered == ['dc']:
                require(
                    not actual or dc['data']['attributes']['doi'].lower() == k, 'DataCite identity mismatch'
                )
                r['index_source'] = 'DataCite'
            else:
                require(
                    not actual or cr['message']['DOI'].lower() == k and not cr['message'].get('abstract'),
                    'Check Crossref identity or additional abstract',
                )
                r['index_source'] = 'Crossref'
                if actual:
                    components = cr['message'].get('relation', {}).get('is-component-of', [])
                    r['parent_doi'] = '|'.join(x['id'].lower() for x in components if x['id-type'] == 'doi')
                else:
                    r['parent_doi'] = saved[k]['parent_doi']
                require(
                    not r['parent_doi'] or len(known.get(r['parent_doi'], set())) == 1,
                    'Unidentified component parent',
                )
            require(not actual or ep['hitCount'] == 0, 'New Europe PMC DOI match')
            r['index_doi'] = k
            continue
        if r['index_source'] != 'MED':
            data = check(orig['pmcid'] + '-doi.json', doi_url(orig['doi']))
            if actual:
                hits = data['resultList']['result']
                require(
                    len(hits) == int(data['hitCount']) == 1 and hits[0]['source'] == 'PPR',
                    'Unexpected preprint',
                )
                r.update(index_source='PPR', index_id=hits[0]['id'], index_doi=hits[0]['doi'].lower())
            require(
                r['index_source'] == 'PPR'
                and re.fullmatch('PPR[0-9]+', r['index_id'])
                and orig['doi']
                and orig['doi'].lower() == r['index_doi'],
                'Wrong preprint alias',
            )
        else:
            require(
                r['index_id'] == k
                and (not orig['doi'] or not r['index_doi'] or orig['doi'].lower() == r['index_doi']),
                'Mismatched PubMed record',
            )
        if orig['pmcid'] and orig['level'] in ('abstract', 'title only'):
            version = check_cloud(check, orig, None if actual else saved[k]['public_version'])
            if version:
                r.update(
                    public_version=version, document=version + '.pdf', material='Public PDF', batch='initial'
                )
        earlier = orig['doi'].lower()
        fresh = r['index_doi'] if not earlier else ''
        title_only = orig['level'] == 'title only'
        if title_only and earlier:
            name = 'cr-' + k + '.json'
            reply = check(name, crossref(orig['doi']))
            new_id = reply['message']['DOI'].lower() if actual else saved[k]['doi_alias'] or earlier
            if new_id != earlier:
                verify_alias(check, k, earlier, new_id)
                r['doi_alias'] = new_id
            if actual:
                require(not reply['message'].get('abstract') or not r['doi_alias'], 'Abstract for DOI alias')
            available = bool(reply['message'].get('abstract')) if actual else saved[k]['document'] == name
            if available:
                require(not r['document'] and not r['doi_alias'], 'Conflicting abstract selection')
                r.update(document=name, material='Crossref abstract', batch='initial')
            r['works_checked'] = '1'
        elif fresh or title_only:
            source = 'Europe PMC DOI' if fresh else 'Title search'
            name = ('extra-' if fresh else 'rank-') + k + '.json'
            url = crossref(fresh) if fresh else (rank_url(articles[k]['title']) if actual else None)
            data = check(name, url)
            if actual:
                works = [data['message']] if fresh else data['message']['items']
                matches = candidates(k, source, articles[k], works)
            else:
                matches = by_key.pop(k, [])
            require(
                len(matches) == (1 if fresh else 5)
                and all(m['source'] == source and m['rank'] == str(i) for i, m in enumerate(matches, 1)),
                'Wrong candidate source, rank or number',
            )
            require(
                not fresh or len(matches) == 1 and matches[0]['doi'] == fresh,
                'Different Crossref DOI from Europe PMC',
            )
            results.extend(matches)
            r['works_checked'] = str(len(matches))
            deferred[k] = (matches, name, title_only)
    extend_dois(known, output.values(), results)
    for k, (matches, name, title_only) in deferred.items():
        r = output[k]
        agreed = unique_match(matches, known)
        if agreed:
            r['alternative_doi'] = agreed['doi']
            if title_only and agreed['abstract'] == 'yes':
                require(not r['document'], 'Repeated abstract selection')
                r.update(document=name, material='Crossref abstract', batch='additional')
    look.finish()
    require(not by_key, 'Unexpected candidate records')
    reduced = list(output.values())
    if not actual:
        require((reduced, results) == published, 'Published lookup does not follow matching criteria')
    return reduced, results
