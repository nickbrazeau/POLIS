"""Compare both readings of Europe PMC leads outside the formal identifier frame."""

from collections import Counter
from datetime import date, datetime, timezone
from hashlib import sha256
import re
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
from catalog import DATA, require
import evidence
from render import GENERATED, fmt, link, table
from recheck_searches import NCBI, request
from review_results import read, subset
from screening import as_csv, record_key
from supplement import COLUMNS, read_rows, routes

BASE = DATA / 'review/history/2026-12-26.7/supplement'
SOURCE = DATA / 'review/history/2026-12-26.1/supplement/occurrences.csv'
KEY = ('namespace', 'identifier')
TRIAGE = (*KEY, 'sha256', 'abstract', 'retrieved_utc', 'screen_1', 'reason_1', 'screen_2', 'reason_2')
CHECKS = (
    *KEY,
    'publication_type',
    'year',
    'animals_heading',
    'humans_heading',
    'link_basis',
    'comparison_database',
    'comparison_id',
)
OUTPUT = (*KEY, 'url', 'doi', 'abstract', *TRIAGE[5:], 'next_step', *CHECKS[2:], 'comparison_url')
CODES = {
    'possible': {'infection', 'vaccine', 'both'},
    'uncertain': {'design_unclear', 'no_text'},
    'unlikely': {'non_human', 'not_primary', 'no_longitudinal_host', 'wrong_exposure'},
}


def normal(title):
    return re.sub(r'^[0-9]+\.\s*', '', title).strip(' .').casefold()


def key(row):
    return tuple(row[x] for x in KEY)


def unique(rows):
    result = {key(x): x for x in rows}
    require(len(result) == len(rows), 'Repeated Europe PMC key')
    return result


def keep(row):
    return row['screen_1'] != 'unlikely' or row['screen_2'] != 'unlikely'


def check_triage(source, readings, as_of):
    target = unique([r for r in source if r['route'] == 'ep-title' and r['queue_match'] == 'no'])
    file = unique(readings)
    require(target.keys() == file.keys(), 'Europe PMC readings differ from unmatched sources')
    for k, r in file.items():
        stamp = datetime.fromisoformat(r['retrieved_utc'])
        require(
            stamp.tzinfo == timezone.utc
            and stamp.date() <= as_of
            and re.fullmatch('[0-9a-f]{64}', r['sha256'])
            and r['abstract'] in ('yes', 'no'),
            'Invalid Europe PMC source file',
        )
        for i in ('1', '2'):
            require(r['reason_' + i] in CODES.get(r['screen_' + i], set()), f'Invalid triage pair for {k}')
            require(r['reason_' + i] != 'no_text' or r['abstract'] == 'no', f'Available abstract at {k}')
    return target


def med_headings(ids):
    """Bibliographic indexing only. An animal heading alone cannot decide eligibility."""
    if not ids:
        return {}
    url = NCBI + 'efetch.fcgi?' + urlencode({'db': 'pubmed', 'id': ','.join(sorted(ids)), 'retmode': 'xml'})
    docs = ET.fromstring(evidence.fetch(url))
    results = {}
    for doc in docs:
        name = doc.findtext('MedlineCitation/PMID')
        fields = {m.text for m in doc.findall('.//MeshHeadingList/MeshHeading/DescriptorName')}
        require(name not in results and fields, 'Missing or duplicate MeSH record')
        results[name] = tuple('yes' if term in fields else 'no' for term in ('Animals', 'Humans'))
    require(results.keys() == set(ids), 'PubMed indexing coverage changed')
    return results


def retrieve(keys):
    """Repeat the Europe PMC core metadata query for the original unmatched keys."""
    _, base, params, _ = next(iter(routes()))
    params.update(resultType='core', pageSize=100)
    found = {}
    expected = None
    cursor = '*'
    seen = set()
    while len(seen) != expected:
        result = request(base, {**params, 'cursorMark': cursor})
        require(expected is None or expected == result['hitCount'], 'Europe PMC changed during paging')
        expected = result['hitCount']
        records = result['resultList']['result']
        require(0 < len(records) <= 100, 'Empty or invalid Europe PMC page')
        for item in records:
            k = (item['source'], item['id'])
            require(k not in seen, 'Repeated record during Europe PMC capture')
            seen.add(k)
            if k in keys:
                found[k] = item
        require(len(seen) <= expected, 'More Europe PMC records than expected')
        cursor = result.get('nextCursorMark', '')
        require(len(seen) == expected or cursor, 'Missing Europe PMC cursor')
    require(found.keys() == keys, 'Missing original Europe PMC records')
    return found


def evidence_file(item):
    from materials import clean

    return (
        '\n'.join(
            [
                'Source: Europe PMC ' + item['source'] + ' ' + item['id'],
                'Title: ' + clean(item.get('title')),
                'Year: ' + str(item.get('pubYear', '')),
                'Type: ' + ', '.join(item.get('pubTypeList', {}).get('pubType', [])),
                'Abstract: ' + clean(item.get('abstractText')),
            ]
        )
        + '\n'
    )


def extra(r, labels, titles):
    section, name = key(r)
    t = labels.splitlines()
    require(len(t) == 5 and t[0] == 'Source: Europe PMC ' + section + ' ' + name, 'Incorrect private source')
    kind = (
        'PubMed record'
        if section == 'MED'
        else {'ETH': 'Dissertation', 'PPR': 'Preprint', 'PMC': 'Abstract'}[section]
    )
    if section != 'MED':
        require(kind in t[3], f'Unexpected type {name}')
    year = t[2].removeprefix('Year: ')
    title = t[1].removeprefix('Title: ')
    base, db, identity = '', '', ''
    if title and normal(title) in titles and len(titles[normal(title)]) == 1:
        base, db, identity = 'title match', 'PubMed', titles[normal(title)][0]
    elif len(trials := set(re.findall(r'\bNCT[0-9]{8}\b', t[4]))) == 1:
        base, db, identity = 'trial in abstract', 'ClinicalTrials.gov', trials.pop()
    return dict(
        publication_type=kind, year=year, link_basis=base, comparison_database=db, comparison_id=identity
    )


def compare(readings, papers, texts, headings):
    """Retain only flags, identifiers and normalized exact-title or registration comparisons."""
    titles = {}
    for p in papers:
        title = p['short_title']
        if title and not title.endswith('…') and p['database'] == 'PubMed':
            titles.setdefault(normal(title), []).append(p['identifier'])
    for r in readings:
        text = texts[key(r)]
        require(sha256(text.encode()).hexdigest() == r['sha256'], 'Changed Europe PMC file')
        require(
            ('yes' if text.splitlines()[-1] != 'Abstract: ' else 'no') == r['abstract'],
            'Abstract status mismatch',
        )
        if not keep(r):
            continue
        animal, human = headings[r['identifier']] if r['namespace'] == 'MED' else ('', '')
        yield {**subset(r, KEY), **extra(r, text, titles), 'animals_heading': animal, 'humans_heading': human}


def results(readings, checks, matches, queue):
    follow = unique(checks)
    require(follow.keys() == {key(r) for r in readings if keep(r)}, 'Check every Europe PMC lead')
    links = {record_key(r): r['url'] for r in queue}
    for r in readings:
        k = key(r)
        c = follow.get(k, dict.fromkeys(CHECKS[2:], ''))
        zone, identity = k
        if keep(r):
            require(
                c['publication_type'] in {'PubMed record', 'Abstract', 'Dissertation', 'Preprint'}
                and re.fullmatch('[12][0-9]{3}', c['year']),
                f'Unexpected lead type at {k}',
            )
            for term in ('animals_heading', 'humans_heading'):
                require(c[term] in (('yes', 'no') if zone == 'MED' else ('',)), f'Invalid MeSH field at {k}')
        join = (c['comparison_database'], c['comparison_id'])
        if c['link_basis']:
            require(
                {'title match': 'PubMed', 'trial in abstract': 'ClinicalTrials.gov'}.get(c['link_basis'])
                == join[0]
                and join in links,
                f'Unknown comparison at {k}',
            )
            action = 'compare related records'
        else:
            require(not any(join), 'Unexplained comparison')
            action = (
                'no flag'
                if not keep(r)
                else 'check population'
                if c['animals_heading'] == 'yes' and c['humans_heading'] == 'no'
                else 'check design'
                if 'possible' not in (r['screen_1'], r['screen_2'])
                else 'check primary evidence'
            )
        yield {
            **subset(r, (*KEY, 'abstract', *TRIAGE[5:])),
            **subset(c, CHECKS[2:]),
            'doi': matches[k]['doi'],
            'url': f'https://europepmc.org/article/{zone}/{identity}',
            'comparison_url': links.get(join, ''),
            'next_step': action,
        }


def products(d, queue):

    source = read_rows(SOURCE, COLUMNS)
    screen = read(BASE / 'readings.csv', TRIAGE)
    matches = check_triage(source, screen, date.fromisoformat(d['snapshot']['reviewed_utc']))
    checks = read(BASE / 'checks.csv', CHECKS)
    result = list(results(screen, checks, matches, queue))
    leads = [r for r in result if keep(r)]
    pairs = Counter((r['screen_1'], r['screen_2']) for r in result)
    labels = list(CODES)
    lines = [
        GENERATED + '# Europe PMC leads outside the review queue',
        '[Every triage decision](supplement-leads.csv) · [Search route and occurrences](../data/review/history/2026-12-26.1/supplement/occurrences.csv) · [Plan](../docs/review-extension.md#checks-on-retrieval)',
        f'The 26 December **ep-title** search returned {fmt(sum(r["route"] == "ep-title" for r in source))} records. '
        f'{len(result)} had no exact queue match by the saved identifier rules. AI-R1 and AI-R2 separately checked all of these. '
        f'{sum(r["abstract"] == "yes" for r in result)} had an abstract. Either reader could keep a lead. No human reviewed the readings.',
        table(
            ['AI-R1 by AI-R2', *[x.title() for x in labels]],
            [[x.title(), *[pairs[x, y] for y in labels]] for x in labels],
        ),
        f'**{len(leads)} records to investigate.** This is a separate discovery check. The [formal review](review-findings.md) retains its original denominator. '
        'A lead can represent a prior abstract, another release of an existing study, or a record outside scope. No screening vote or POLIS ID was assigned here.',
        table(
            ['Source', 'Year', 'Type', 'R1', 'R2', 'Follow-up', 'Compare with'],
            [
                [
                    link(r['namespace'] + ' ' + r['identifier'], r['url']),
                    r['year'],
                    r['publication_type'],
                    r['screen_1'],
                    r['screen_2'],
                    r['next_step'],
                    link(r['comparison_database'] + ' ' + r['comparison_id'], r['comparison_url'])
                    if r['comparison_url']
                    else '—',
                ]
                for r in leads
            ],
        ),
        '## Interpreting a flag',
        'The follow-up step was added after triage. A matching title ignores an initial abstract number, case, final punctuation and outer spaces. '
        'A trial number in an abstract can refer to a parent or another study. These matches identify material for comparison only. '
        'For MED records the table also checks whether PubMed includes the MeSH headings Animals and Humans. '
        'An animal heading with no human heading prompts a population check. The text can still contain a relevant human arm.',
        'An uncertain record stays visible even if the other reader called it unlikely. No adjudication is implied. '
        'The remaining supplementary routes have different coverage and are outside this comparison. '
        'The [reader file](../data/review/history/2026-12-26.7/supplement/readings.csv) preserves the dates, file digests, two ratings and coded reasons. '
        'The [metadata checks](../data/review/history/2026-12-26.7/supplement/checks.csv) preserve the additional evidence used here. '
        'The original abstracts and private files are excluded from the public archive.',
    ]
    return {
        'catalog/supplement-leads.csv': as_csv(OUTPUT, result),
        'catalog/supplement-leads.md': '\n\n'.join(lines) + '\n',
    }


def main():
    from catalog import catalog

    rows = read(BASE / 'readings.csv', TRIAGE)
    records = retrieve({key(x) for x in rows})
    heads = med_headings([r['identifier'] for r in rows if keep(r) and r['namespace'] == 'MED'])
    checked = list(
        compare(rows, catalog()['assessments'], {k: evidence_file(x) for k, x in records.items()}, heads)
    )
    require(checked == read(BASE / 'checks.csv', CHECKS), 'Supplement metadata changed')
    print(
        'All',
        len(rows),
        'text digests and',
        len(checked),
        'follow-up checks reproduced from public metadata.',
    )


if __name__ == '__main__':
    main()
