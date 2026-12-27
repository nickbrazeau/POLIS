#!/usr/bin/env python3
"""Recheck the bounded evidence screen locally. Screening terms never establish a linkage."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re

from catalog import require
from linkage_sources import BASE, csv_rows, unique
from materials import private

FIELDS = (
    'kind',
    'record',
    'study_ids',
    'material',
    'sha256',
    'rna_term',
    'virology_term',
    'live_or_challenge',
    'geo_references',
    'sample_rows',
    'result_posted',
    'sharing_statement',
)
TERMS = {
    'rna_term': r'RNA[ -]?seq|gene.?expression|transcript(?:om|ional (?:analysis|response|change|profil|pattern|data|signature|state))|RNA[- ](?:abundance|expression|profil|signatur|sequenc|microarray|array)|microarray|microRNA|mirna|(?:bulk|sc)RNA|mRNA (?:level|abund|express|profil)|NanoString|\bnCounter\b|GSE\d{4,}|E-MTAB-\d{3,}',
    'virology_term': r'virus (?:tit(?:er|re)|concentration|isolat[ei]|count|quantit|load|shed|burden|rna cop|detected)|viral (?:load|shedd|burden|tit[er]|replic|copies|quantit|concentration|clearance|detection|excret|RNA)|shed(?:ders?|ding)|(?:PCR|RT-PCR|qPCR|nasal wash) (?:values?|data|curves?|loads?|levels?|titers?|results?|positiv)|copies(?:/| per )m[lL]|TCID.?50|EID.?(?:50|_50)|\b(?:dd|rt-?)?qPCR\b',
    'live_or_challenge': r'live[- ]attenuat|\b(?:LAIV|ca-LAIV|LAIV[34]|FluMist|M2SR|Fluenz)\b|(?<!non-)live (?:flu|influenza|virus|vaccin)|(?:nasal|intranasal|mucosal) (?:flu|influenza|virus|vaccin)|attenuated influenza|replicating vaccine|influenza challenge|virus challenge|experimentally (?:infect|challeng)|influenza (?:virus )?challenge|controlled (?:human|influenza) infection|\bCHIM\b',
}
PATTERNS = {k: re.compile(v, re.I) for k, v in TERMS.items()}
GEO_FIELDS = (
    '!Sample_title',
    '!Sample_description',
    '!Sample_source_name_ch1',
    '!Sample_characteristics_ch1',
)
GEO_SIGNAL = re.compile(
    r'\b(?:vir(?:us|al)[ _-]?(?:load|burden|copies|titer|titre|shedd\w+|RNA|repli\w+|detect\w+)|shedd\w*|'
    r'(?:t?c|e)id.?50|\d+\s*cop[iy]|qPCR|Ct[ _-]?(?:value|score)|PCR[ _-]?(?:pos|neg)\w*)\b',
    re.I,
)
KINDS = ('catalog', 'main', 'supplement', 'controlled', 'GEO', 'GEO extension', 'registry')


def geo_text(raw):
    """Include titles, descriptions, sources and submitted characteristics, where archived."""
    labels = set()
    parts = []
    for line in raw.splitlines():
        field, sep, value = line.partition(' = ')
        if field == '^SAMPLE':
            require(
                sep and re.fullmatch(r'GSM\d+', value) and value not in labels, 'Malformed GEO sample key'
            )
            labels.add(value)
        elif field in GEO_FIELDS:
            require(sep and labels, 'GEO field without a sample')
            parts.append(value)
    require(labels and parts, 'Missing GEO annotations')
    return '\n'.join(parts), str(len(labels))


def screen(kind, record, ids, material, raw):
    """Read private evidence text, a GEO brief or a targeted study metadata response."""
    text = raw.decode('utf-8-sig', 'replace')
    n = status = sharing = ''
    if kind.startswith('GEO'):
        text, n = geo_text(text)
    elif kind == 'registry':
        study = json.loads(text)
        pr = study['protocolSection']
        require(pr['identificationModule']['nctId'] == record, 'Registry entry changed')
        status = 'yes' if study.get('hasResults') else 'no'
        sharing = pr.get('ipdSharingStatementModule', {}).get('ipdSharing', 'unspecified')
        text = json.dumps({k: v for k, v in pr.items() if k != 'referencesModule'})
    flags = {k: 'yes' if p.search(text) else 'no' for k, p in PATTERNS.items()}
    if kind.startswith('GEO'):
        flags['virology_term'] = 'yes' if GEO_SIGNAL.search(text) else 'no'
    hits = sorted(set(re.findall(r'\bGSE\d{4,}\b', text)))
    # Incidental citations, concatenated superscripts and cross-study mentions are not release links.
    refs = '|'.join(hits) if kind in ('catalog', 'main', 'supplement') else ''
    return dict(
        kind=kind,
        record=record,
        study_ids=ids,
        material=material,
        sha256=sha256(raw).hexdigest(),
        **flags,
        geo_references=refs,
        sample_rows=n,
        result_posted=status,
        sharing_statement=sharing,
    )


def check_rows(rows):
    unique(rows, lambda r: (r['kind'], r['record']))
    require({r['kind'] for r in rows} == set(KINDS), 'Missing evidence stream')
    for r in rows:
        require(
            tuple(r) == FIELDS
            and r['record']
            and r['material']
            and re.fullmatch(r'[a-f0-9]{64}', r['sha256'])
            and all(r[k] in ('yes', 'no') for k in TERMS),
            'Invalid screening receipt',
        )
        require(
            not r['study_ids'] or re.fullmatch(r'P\d{4}(?:\|P\d{4})*', r['study_ids']),
            'Invalid catalog link',
        )
        require(
            not r['geo_references'] or re.fullmatch(r'GSE\d+(?:\|GSE\d+)*', r['geo_references']),
            'Bad GEO reference',
        )
        if r['kind'].startswith('GEO'):
            require(
                re.fullmatch(r'GSE\d+', r['record']) and re.fullmatch(r'[1-9]\d*', r['sample_rows']),
                'Missing sample count',
            )
        else:
            require(not r['sample_rows'], 'Sample count on a non-GEO record')
        if r['kind'] == 'registry':
            require(
                re.fullmatch(r'NCT\d{8}', r['record'])
                and r['result_posted'] in ('yes', 'no')
                and r['sharing_statement'] in ('YES', 'NO', 'UNDECIDED', 'unspecified'),
                'Invalid registry fields',
            )
        else:
            require(not r['result_posted'] and not r['sharing_statement'], 'Inapplicable registry fields')
    geo = [r for r in rows if r['kind'].startswith('GEO')]
    unique(geo, lambda r: r['record'])
    return {
        'counts': dict(Counter(r['kind'] for r in rows)),
        'sample_rows': {
            k: sum(int(r['sample_rows']) for r in geo if r['kind'] == k) for k in ('GEO', 'GEO extension')
        },
        'sharing': dict(Counter(r['sharing_statement'] for r in rows if r['kind'] == 'registry')),
        'geo_signal': sorted(r['record'] for r in geo if r['virology_term'] == 'yes'),
    }


def evidence(folder, row):
    require(re.fullmatch('[0-9a-f]{64}', row['sha256']), 'Invalid evidence digest')
    path = folder / row['sha256']
    require(path.is_file() and not path.is_symlink(), 'Missing private evidence file')
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == row['sha256'], 'Private screening evidence changed')
    return raw


def check_mentions(folder, mentions, reference_items):
    require(
        {r['reference']: set(r['items'].split('|')) for r in mentions} == reference_items,
        'Additional controlled GEO references changed',
    )
    for row in mentions:
        raw = evidence(folder, row)
        accession = row['reference']
        if row['material'] == 'GEO series description':
            require(raw.splitlines()[0] == ('^SERIES = ' + accession).encode(), 'Different GEO series')
        elif row['material'] == 'NCBI GDS series summary':
            records = json.loads(raw)['result']
            require(
                sum(records[k]['accession'] == accession for k in records['uids']) == 1,
                'Missing GDS summary',
            )
        else:
            require(
                row['material'] == 'GEO accession error'
                and accession.encode() in raw
                and b'Could not find a public or private accession' in raw,
                'Missing evidence for unresolved accession',
            )


def replay(folder, rows, mentions=None, support=None):
    """Obtain one private file named by the SHA-256 in each receipt. Never print the text."""
    check_rows(rows)
    seen = {r['record'] for r in rows if r['kind'].startswith('GEO')}
    reference_items = defaultdict(set)
    for row in rows:
        raw = evidence(folder, row)
        result = screen(*(row[k] for k in FIELDS[:4]), raw)
        require(result == row, 'Screening receipt changed for ' + row['record'])
        if row['kind'] == 'controlled':
            for k in set(re.findall(r'\bGSE\d{4,}\b', raw.decode('utf-8-sig', 'replace'))) - seen:
                reference_items[k].add(row['record'])
    if mentions is not None:
        check_mentions(folder, mentions, reference_items)
    for row in support or ():
        require(len(evidence(folder, row)) == int(row['bytes']), 'Changed supporting source length')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path, required=True)
    items = csv_rows(BASE / 'screen.csv')
    mentions = csv_rows(BASE / 'mentions.csv')
    support = csv_rows(BASE / 'support.csv')
    replay(private(parser.parse_args().evidence), items, mentions, support)
    print(
        f'Verified {len(items):,} screening receipts, {len(mentions)} additional accession references '
        f'and {len(support)} supporting files.'
    )
