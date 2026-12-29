"""Resolve publication bylines by identifier, independently of the review decisions."""
from collections import defaultdict
import csv
from io import StringIO
import re

from catalog import DATA, ROOT, indexed, public_url, require
from screening import as_csv

ADJUDICATION = DATA / 'review/history/2026-12-28.4/rna-adjudication'
ARTICLE_TYPES = {'Paper', 'Preprint', 'Review', 'Bibliography'}
# IDs used for the same work in the targeted review and in a separate index.
ALIASES = {'MED:36778336': 'PPR:PPR610771', 'MED:34013244': 'PPR:PPR315355',
           'Emory ETD 8623hz37b': 'ETD:8623hz37b'}
FIELDS = ('record', 'citation', 'authors', 'publication_title', 'journal', 'year', 'doi', 'url',
          'byline_source', 'byline_note', 'source_keys', 'polis_ids', 'study_labels', 'rna_series', 'outcomes',
          'screen_decision')


def citation(row):
    """Use a stable surname or collective credit. Never split a name on spaces."""
    names = (row['authors'] or '').split('|')
    lead = row['first_author'] or 'No indexed author'
    return f"{lead}{' et al.' if len(names) > 1 else ''} ({row['year']})"


def publications(data):
    for paper in data['bibliography']:
        pmid = paper['pmid']
        yield dict(paper, record='MED:' + pmid, year=int(paper['published'][:4]),
                   url=f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/', byline_source='PubMed',
                   byline_note='')
    yield from data['other_references']


def directory(data):
    """Do not give authorship to registries, deposits or repository listings."""
    papers = indexed(list(publications(data)), 'record')
    sources = indexed(data['sources'], 'source_id')
    by_source = {}
    for key, paper in papers.items():
        require(key == ALIASES.get(key, key), f'Duplicate publication alias {key}')
        require(paper['publication_title'] and paper['year'] and public_url(paper['url'])
                and paper['byline_source'], f'Incomplete publication metadata for {key}')
        if key.startswith('MED:'):
            require(key[4:].isdecimal() and paper['url'] == f'https://pubmed.ncbi.nlm.nih.gov/{key[4:]}/',
                    f'Incorrect publication link for {key}')
        names = paper['authors'].split('|') if paper['authors'] else []
        if names:
            require(all(s and s.strip() == s for s in names) and paper['first_author']
                    and paper['first_author'] in names[0], f'Invalid ordered byline for {key}')
        else:
            require(not paper['first_author'] and paper['byline_note'], f'Unexplained missing byline for {key}')
        for sid in paper['source_keys']:
            require(sid not in by_source and sid in sources, f'Ambiguous or unknown publication source {sid}')
            if sid.startswith('PMID'):
                require(key == 'MED:' + sid[4:], f'Incorrect PMID for {sid}')
            by_source[sid] = paper
    # HCT-DATA is the accompanying workbook, not the article.
    expected = {k for k, v in sources.items() if v['type'] in ARTICLE_TYPES and k != 'HCT-DATA'}
    require(set(by_source) == expected, f'Check publication links for {sorted(set(by_source) ^ expected)}')
    return papers, by_source


def csv_rows(path):
    with path.open(encoding='utf-8', newline='') as stream:
        return list(csv.DictReader(stream))


def series_links(tables):
    """Each matrix has a study report or a labeled set of GEO citations."""
    wanted = {r['accession'] for r in tables('rna-series')}
    links = defaultdict(list)
    withdrawn = set()
    for row in tables('host-sources'):
        acc, pmid = row['accession'], row['report_pmid']
        if acc in wanted:
            role = 'Study report'
            if row['report_decision'] == 'superseded':
                withdrawn.add((acc, pmid))
                role = 'Report link · earlier decision withdrawn'
            links[acc].append((pmid, role))
    evidence = csv_rows(ROOT / 'docs/quality/rna-evidence.csv')
    primary = {
        (a, row['pmid']) for row in evidence
        if row['role'] == 'primary' for a in row['accessions'].split('|')
    }
    for row in tables('host-extension-links'):
        acc, pmid = row['accession'], row['target_id']
        if acc not in wanted or row['target_type'] != 'PubMed' or row['citation'] != 'yes':
            continue
        role = 'GEO citation · ' + row['target_check']
        if row['target_check'] == 'earlier decision withdrawn':
            withdrawn.add((acc, pmid))
        elif (acc, pmid) in primary:
            require(row['target_check'] == 'supported', f'Check primary report for {acc}')
            role = 'Study report'
        links[acc].append((pmid, role))
    # Use the reviewed role for parent papers and secondary analyses. A paper
    # can be primary for one deposit and reuse data from a different deposit.
    for row in evidence:
        for acc in row['accessions'].split('|'):
            pmid = row['pmid']
            current = dict(links[acc])
            # A new vote may supersede a historical assessment. Keep the
            # citation visible without reinstating its earlier classification.
            if (acc, pmid) in withdrawn or current.get(pmid) == 'Study report':
                continue
            role = {'reuse': 'Secondary analysis', 'primary and reuse': 'Secondary analysis',
                    'context only': 'Clinical context', 'parent': 'Parent trial'}.get(row['role'])
            require(role and current.get(pmid) in (None, 'GEO citation · supported'),
                    f'Check the reviewed report role for {acc} and {pmid}')
            links[acc] = [(p, label) for p, label in links[acc] if p != pmid] + [(pmid, role)]
    require(set(links) == wanted, 'Check coverage of the RNA publication links')
    for acc, reports in links.items():
        require(len(set(p for p, _ in reports)) == len(reports)
                and sum(role == 'Study report' for _, role in reports) <= 1, f'Duplicate report for {acc}')
        reports.sort(key=lambda pair: pair[1] != 'Study report')
    return links


def products(data, outputs):
    """Generate the publication-level lookup without changing source or study counts."""
    papers, sources = directory(data)
    studies, series, outcomes, labels = (defaultdict(set) for _ in range(4))

    def read(name):
        return csv.DictReader(StringIO(outputs[f'catalog/{name}.csv']))

    def resolve(key):
        key = ALIASES.get(key, key)
        require(key in papers, f'Unknown publication {key}')
        return key

    for study in data['studies']:
        for sid in study['source_ids']:
            if sid in sources:
                studies[sources[sid]['record']].add(study['polis_id'])
    for row in read('all-records'):
        match = re.fullmatch(r'https://pubmed.ncbi.nlm.nih.gov/(\d+)/?', row['url'])
        if match:
            studies[resolve('MED:' + match[1])].add(row['polis_id'])
        elif row['type'] == 'individual publication' and row['url'].startswith('https://doi.org/'):
            key = resolve('DOI:' + row['url'].removeprefix('https://doi.org/'))
            studies[key].add(row['polis_id'])
    for row in read('retained-records'):
        if row['database'] in ('PubMed', 'DOI'):
            key = resolve(('MED:' if row['database'] == 'PubMed' else 'DOI:') + row['identifier'])
            studies[key].update(filter(None, row['study_ids'].split('|')))
    series_names = {r['accession']: r['name'] for r in read('rna-series')}
    for acc, reports in series_links(read).items():
        for pmid, role in reports:
            key = resolve('MED:' + pmid)
            series[key].add(f'{acc} ({role})')
            labels[key].add(series_names[acc])
    for row in read('quality-lock'):
        key = resolve('MED:' + row['pmid'])
        outcomes[key].add(row['item'])
        labels[key].add(row['study'])
        studies[key].update(filter(None, row['study_ids'].split('|')))
    screened = {}
    for row in csv_rows(ADJUDICATION / 'screen.csv'):
        key = resolve(row['record'])
        if row['doi'] and papers[key]['doi']:
            require(row['doi'].casefold() == papers[key]['doi'].casefold(), f'Check citation DOI for {key}')
        screened[key] = row['decision']
    for row in csv_rows(ADJUDICATION / 'evidence.csv'):
        if row['record'].startswith(('MED:', 'PPR:', 'PMC:', 'Emory ETD ')):
            resolve(row['record'])
    rows = []
    for key, paper in sorted(papers.items()):
        row = {k: paper[k] or '' for k in FIELDS if k in paper}
        row.update(citation=citation(paper), source_keys='|'.join(paper['source_keys']),
                   polis_ids='|'.join(sorted(studies[key])), study_labels='|'.join(sorted(labels[key])),
                   rna_series='|'.join(sorted(series[key])),
                   outcomes='|'.join(sorted(outcomes[key])), screen_decision=screened.get(key, ''))
        rows.append(row)
    return {'catalog/study-references.csv': as_csv(FIELDS, rows)}
