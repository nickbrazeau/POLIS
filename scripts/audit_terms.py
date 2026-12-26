#!/usr/bin/env python3
"""List words in public headings and summaries that warrant comparison with catalog tags.

Do not use these matches to establish exposure, determine an arm's measurements or screen records.
"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from xml.etree import ElementTree

from audit_frame import frozen
from catalog import DATA, catalog, require
from integrity import VOCAB
from materials import clean, entrez, pubmed, read_cache, trials
from screening import as_csv

TAGS = {
    'Clinical': r'clinical (?:outcomes?|illness|endpoints?|signs?|symptoms?|data|scores?)|symptom scores?|illness scores?|fever|febrile',
    'Symptoms': r'symptoms?|symptomatic|symptom scores?|symptomatology',
    'Serology': r'serolog\w*|seroconver\w+|serum antibod\w*|hemagglutination inhibition|haemagglutination inhibition|hai tit\w+',
    'Cellular immunity': r'cellular immun\w+|t[- ]cells?|b[- ]cells?|lymphocyte\w*',
    'Cytokines': r'cytokine\w*|chemokine\w*|interleukin\w*',
    'Microarray': r'microarrays?|expression profiling by array|gene expression array\w*|affymetrix',
    'Mass cytometry': r'mass cytometry|cytof',
    'Targeted RNA': r'rt[- ]?qpcr|quantitative (?:real[- ]time )?pcr|nanostring',
    'Gene expression': r'gene expression|transcriptional (?:response|profil\w*)|transcriptomic\w*',
    'Small RNA': r'microrna\w*|mirnas?|small rnas?',
    'Bulk RNA-seq': r'bulk rna[- ]?seq\w*|bulk transcriptom\w*',
    'Single-cell RNA': r'single[- ]cell (?:rna|transcriptom\w*)|scrna[- ]?seq\w*',
    'Proteomics': r'proteom\w*',
    'Targeted proteins': r'olink|somascan|targeted protein\w*',
    'Metabolomics': r'metabolom\w*',
    'Targeted metabolites': r'targeted metabolite\w*',
    'Repertoire': r'(?:antibody|bcr|tcr|receptor|immune) repertoire\w*|repertoire sequencing',
    'Chromatin': r'chromatin|atac[- ]?seq\w*',
    'Methylation': r'methylation|methylome\w*',
    'Microbiome': r'microbiom\w*|microbiota',
    'Wearables': r'wearable\w*|smartwatch\w*|actigraphy',
    'Host genetics': r'host genetic\w*|genome[- ]wide association\w*|host genotype\w*',
    'H1N1': r'h1n1(?:pdm09)?',
    'H3N2': r'h3n2',
}
PATTERNS = {k: re.compile(r'\b(?:' + v + r')\b', re.I) for k, v in TAGS.items()}
COLUMNS = (
    'database',
    'identifier',
    'checked_on',
    'title_available',
    'summary_available',
    'title_terms',
    'summary_terms',
)
OUTPUT = ('polis_id', 'field', 'label', 'status', 'title_locations', 'summary_locations')
HISTORY = DATA / 'review/history/2026-12-22.2'
SAVED = HISTORY / 'terms.csv'
REPORT = HISTORY / 'term-review.csv'


def terms(text):
    value = re.sub('[‐‑‒–—]', '-', text or '')
    return '|'.join(sorted(name for name, rx in PATTERNS.items() if rx.search(value)))


def frame(d):
    return {
        'PubMed': sorted(r['pmid'] for r in d['bibliography']),
        'ClinicalTrials.gov': sorted(r['trial_id'] for r in d['trials']),
        'GEO DataSets': sorted(r['accession'] for r in d['geo']),
    }


def collect(d, cache=None):
    sources = {
        'PubMed': pubmed,
        'ClinicalTrials.gov': trials,
        'GEO DataSets': lambda ids: entrez(ids, 'gds'),
    }
    today = datetime.now(timezone.utc).date().isoformat()
    for db, ids in frame(d).items():
        for i in range(0, len(ids), 40):
            batch = ids[i : i + 40]
            if cache is None:
                received = list(sources[db](batch))
                require(
                    len(received) == len(batch) and {x[0] for x in received} == set(batch),
                    'Incomplete or repeated public metadata',
                )
                items = {k: (clean(title), clean(summary), today) for k, title, summary in received}
            else:
                items = {}
                for k in batch:
                    row = cache[db, k]
                    items[k] = row['title'], row['summary'], row['retrieved_utc'][:10]
            for key in batch:
                title, summary, stamp = items[key]
                yield dict(
                    zip(
                        COLUMNS,
                        (
                            db,
                            key,
                            stamp,
                            str(int(bool(title))),
                            str(int(bool(summary))),
                            terms(title),
                            terms(summary),
                        ),
                    )
                )


def validated(rows, d):
    observed = {}
    for r in rows:
        key = r['database'], r['identifier']
        require(
            set(r) == set(COLUMNS) and key not in observed and None not in r.values(),
            'Malformed term log',
        )
        stamp = datetime.strptime(r['checked_on'], '%Y-%m-%d').date()
        require(
            stamp.isoformat() <= d['snapshot']['reviewed_utc'], 'Term observation postdates edition'
        )
        for part in ('title', 'summary'):
            values = r[part + '_terms'].split('|') if r[part + '_terms'] else []
            present = r[part + '_available']
            require(
                present in ('1', '0')
                and (present == '1' or not values)
                and set(values) <= TAGS.keys()
                and sorted(set(values)) == values,
                'Invalid word match',
            )
        observed[key] = r
    require(
        set(observed) == {(db, k) for db, keys in frame(d).items() for k in keys},
        'Incomplete term frame',
    )
    return observed


def worklist(d, rows):
    observed = validated(rows, d)
    linked = defaultdict(set)
    for x in d['trials']:
        for pid in x['study_ids']:
            linked[pid].add(('ClinicalTrials.gov', x['trial_id']))
    for x in d['releases']:
        if x['repository'] == 'GEO':
            for pid in x['study_ids']:
                linked[pid].add(('GEO DataSets', x['accession']))
    for s in d['studies']:
        pid = s['polis_id']
        linked[pid].update(('PubMed', sid[4:]) for sid in s['source_ids'] if sid.startswith('PMID'))
        evidence = defaultdict(lambda: defaultdict(list))
        for key in sorted(linked[pid]):
            r = observed[key]
            ref = ('PMID' if key[0] == 'PubMed' else '') + key[1]
            for part in ('title', 'summary'):
                for value in filter(None, r[part + '_terms'].split('|')):
                    evidence[value][part].append(ref)
        listed = set(s['modalities'] + s['subtype']) & TAGS.keys()
        for label in sorted(listed | evidence.keys()):
            field = 'modalities' if label in VOCAB['modalities'] else 'subtype'
            status = (
                'check unlisted term'
                if label not in listed
                else ('term and tag' if label in evidence else 'check tag in full source')
            )
            result = evidence[label]
            yield dict(
                zip(
                    OUTPUT,
                    (pid, field, label, status, '|'.join(result['title']), '|'.join(result['summary'])),
                )
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument(
        '--capture', type=Path, help='New directory for an observation and review list'
    )
    actions.add_argument('--verify', action='store_true', help='Rebuild the saved comparison offline')
    parser.add_argument(
        '--cache', type=Path, help='Use a local materials.py file instead of live services'
    )
    args = parser.parse_args()
    d = catalog() if args.capture else frozen()
    if args.cache and not args.capture:
        parser.error('--cache requires --capture')
    try:
        if args.capture:
            require(not args.capture.exists(), 'Use a new folder')
            rows = list(collect(d, read_cache(args.cache, d) if args.cache else None))
        else:
            with SAVED.open(encoding='utf-8', newline='') as f:
                reader = csv.DictReader(f)
                require(tuple(reader.fieldnames or ()) == COLUMNS, 'Unexpected term header')
                rows = list(reader)
        # Live evidence may be newer. Its date is never used to change the frozen edition.
        edition = d
        if args.capture:
            edition = {
                **d,
                'snapshot': {
                    **d['snapshot'],
                    'reviewed_utc': datetime.now(timezone.utc).date().isoformat(),
                },
            }
        result = list(worklist(edition, rows))
        text = as_csv(OUTPUT, result)
        if args.capture:
            args.capture.mkdir(parents=True, exist_ok=False)
            (args.capture / SAVED.name).write_bytes(as_csv(COLUMNS, rows).encode())
            (args.capture / REPORT.name).write_bytes(text.encode())
        else:
            require(
                text == REPORT.read_text(encoding='utf-8'), 'Term worklist changed. Review differences.'
            )
        print(len(rows), 'sources with', sum(r['summary_available'] == '1' for r in rows), 'summaries')
        for field in ('modalities', 'subtype'):
            print(field, dict(Counter(r['status'] for r in result if r['field'] == field)))
        print('Triage prompts only. Word matches do not support automatic extraction or eligibility.')
    except (OSError, ValueError, KeyError, TypeError, ElementTree.ParseError) as exc:
        print('Term check incomplete.', str(exc)[:150], file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
