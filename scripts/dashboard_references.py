"""Join the approved bibliography to the four editable dashboard snapshots, offline.

Run on a copy of the reviewed data before building the portable exports.
"""
import argparse
from copy import deepcopy
import json
from pathlib import Path
from urllib.parse import urlsplit

from catalog import ROOT, indexed, require
from reference_authors import ADJUDICATION, ALIASES, csv_rows, series_links

REGISTER = 'catalog/study-references.csv'
SCOPES = {
    'summary': {'cohorts', 'series', 'decisions'},
    'study-quality': {'focus', 'reviews', 'series', 'other'},
    'rna-quality': {'series', 'units'},
    'rna-decisions': {'claims', 'populations', 'rules', 'screen'},
}
FLOW = {
    'title': 'Publication authors',
    'detail': 'Bibliographic metadata checked 29 December 2026 UTC. Match the exact report, preprint '
              'version or reviewed series link to the POLIS reference '
              'table. Retain author order, initials and collective names. A repository citation alone '
              'does not establish who enrolled or measured a cohort.',
}


def byline(paper):
    return dict(citation=paper['citation'], authors=paper['authors'].replace('|', ', '),
                paperId=paper['record'], paperTitle=paper['publication_title'],
                paperUrl=paper['url'], bylineNote=paper['byline_note'])


def register_query(papers):
    rows = []
    for p in papers.values():
        rows.append(dict(**byline(p), year=int(p['year']), journal=p['journal'], doi=p['doi'],
                         attribution=p['byline_source'], studyIds=p['polis_ids'].replace('|', ', '),
                         studyLabels=p['study_labels'].replace('|', ', '), series=p['rna_series'].replace('|', ' · '),
                         outcomes=p['outcomes'].replace('|', ', '),
                         sources=p['source_keys'].replace('|', ', '), screen=p['screen_decision']))
    rows.sort(key=lambda r: (not r['series'], r['citation'].casefold(), r['paperId']))
    return dict(
        label='Study references', rows=rows,
        source=dict(
            label='POLIS publication and citation register',
            files=[REGISTER, 'data/review/bibliography.csv', 'data/review/other_references.csv',
                   'catalog/host-sources.csv', 'catalog/host-extension-links.csv', 'docs/quality/rna-evidence.csv',
                   'catalog/rna-series.csv', 'catalog/quality-lock.csv'],
            evidenceFlow=[FLOW],
            metricDefinitions=[
                dict(field='paperId', label='Reference',
                     definition='One indexed work or version. Multiple publications may concern one study. '
                                'Screened references include excluded papers.',
                     componentIds=['study-references']),
                dict(field='authors', label='Authors',
                     definition='Names in source order. Initials are retained when full names are unavailable. '
                                'A group credit or uncredited correction is identified in the record.',
                     componentIds=['study-references']),
            ]),
        methods=[dict(language='text', code='Build catalog/study-references.csv with scripts/build.py. '
                      'Preserve all reference IDs. List RNA-linked reports first and sort each group by citation. '
                      'Match by ID, without merging versions by surname or publication year.')],
    )


def enrich(snapshot, name):
    data = deepcopy(snapshot)
    papers = indexed(csv_rows(ROOT / REGISTER), 'record')
    series = series_links(lambda key: csv_rows(ROOT / 'catalog' / (key + '.csv')))
    evidence = indexed(csv_rows(ADJUDICATION / 'evidence.csv'), 'evidence')
    articles = {(acc, p['source_url']): p['pmid'] for p in csv_rows(ROOT / 'docs/quality/rna-evidence.csv')
                for acc in p['accessions'].split('|')}

    def get(key):
        return byline(papers[ALIASES.get(key, key)])

    def references(row, field):
        refs = json.loads(row[field])
        for item in refs:
            identifier = evidence[item.get('key') or item['id']]['record']
            if identifier.startswith(('MED:', 'PPR:', 'PMC:', 'Emory ETD ')):
                item.update(get(identifier))
        row[field] = json.dumps(refs, ensure_ascii=False, separators=(',', ':'))

    for key in SCOPES[name]:
        query = data['queries'][key]
        source = query['source']
        files = source['tables'] if 'tables' in source else source['files']
        if REGISTER not in files:
            files.append(REGISTER)
        if FLOW not in source['evidenceFlow']:
            source['evidenceFlow'].append(FLOW)
            query['methods'].append(dict(language='text', code=FLOW['detail']))
        for row in query['rows']:
            if key in ('cohorts', 'series', 'units'):
                acc = row['accession']
                links = series[acc]
                if key == 'cohorts':
                    require(articles[acc, row['article']] == links[0][0], f'Check article for {acc}')
                    # This table describes the specific report used for the analysis.
                    links = links[:1]
                if row.get('pmid'):
                    require(row['pmid'] == links[0][0], f'Series report changed for {acc}')
                matched = [dict(**get('MED:' + pmid), role=role) for pmid, role in links]
                row.update(matched[0])
                row['relatedPapers'] = json.dumps(matched[1:], ensure_ascii=False, separators=(',', ':'))
                payload = query.setdefault('payloadColumns', [])
                if 'relatedPapers' not in payload:
                    payload.append('relatedPapers')
            elif key in ('reviews', 'focus'):
                row.update(get('MED:' + row['pmid']))
            elif key == 'other':
                url = urlsplit(row['url'])
                require(url.hostname == 'pubmed.ncbi.nlm.nih.gov', 'Check the alternate report URL')
                row.update(get('MED:' + url.path.strip('/')))
            elif key == 'screen':
                row.update(get(row['record']))
            else:
                references(row, 'evidence' if key == 'decisions' else 'sources')
    if name == 'summary':
        data['queries']['references'] = register_query(papers)
    return data


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name', choices=SCOPES)
    parser.add_argument('snapshot', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    enriched = enrich(json.loads(args.snapshot.read_bytes()), args.name)
    with args.output.open('x', encoding='utf-8') as dest:
        # Use the same inert encoding as the HTML export when hashing a snapshot.
        text = json.dumps(enriched, ensure_ascii=False, indent=2)
        dest.write(text.replace('<', r'\u003c') + '\n')
