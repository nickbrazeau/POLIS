"""Verify deposited processing notes and an ancillary batch check for the retained expression series."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re

from catalog import ROOT, indexed, require
from host_data import digest
from materials import private

BASE = ROOT / 'data/review/history/2026-12-28.2/rna-source'
PROVENANCE = '0cc009ccfc4e9f046a00dde90f8e3e1236f9ae882c49f7b08fb909399a3791eb'
PROCESSED = '2f80f32dd56390b3330d22ae5f825b9700e105a406102ded5dee53fd103c0a0c'
MAPPING = '3fea6d4f5b2faf0fa6b0938f57023e0e6fce07c614c22af6b0d8292069f21c1b'
NASAL_IDF = '664eb3c9a8c9a629a1d55c798e2379ac15425a0983a16dd0fc00787fde1306c9'


def read(path):
    with path.open(encoding='utf-8', newline='') as h:
        return list(csv.DictReader(h))


def records():
    require(
        not BASE.is_symlink()
        and not (BASE / 'processing.csv').is_symlink()
        and digest(BASE / 'processing.csv') == PROCESSED,
        'Unexpected processing evidence',
    )
    return indexed(read(BASE / 'processing.csv'), 'accession')


def validated():
    require(
        not (BASE / 'audit.json').is_symlink() and digest(BASE / 'audit.json') == PROVENANCE,
        'Source quality audit changed',
    )
    audit = json.loads((BASE / 'audit.json').read_text(encoding='utf-8'))
    notes = records()
    batch = audit['batch_sensitivity']
    require(
        audit['edition'] == BASE.parent.name
        and audit['series_checked'] == len(notes) == 19
        and audit['batch_fields'] == ['GSE107990']
        and audit['integrity_fields'] == []
        and audit['nasal_annotation'] == NASAL_IDF
        and batch['retained'] == 172
        and batch['qualify_one_batch'] == 158
        and batch['shared_one_batch'] == 153
        and batch['qualify_one_batch'] * 10 >= batch['retained'] * 9
        and batch['shared_one_batch'] * 10 >= batch['retained'] * 8,
        'Review source batch and integrity coverage',
    )
    return {a: {k: r[k] for k in ('preparation', 'reported_check')} for a, r in notes.items()}


def geo_fields(path):
    """Read processing descriptions and check named sample characteristics. No clinical variables are exported."""
    text = set()
    b = []
    ids = []
    integrity = False
    with gzip.open(path, 'rt', encoding='utf-8', errors='replace', newline='') as fh:
        for line in fh:
            if line.startswith('!series_matrix_table_begin'):
                break
            if not line.startswith(
                (
                    '!Sample_extract_protocol',
                    '!Sample_data_processing',
                    '!Sample_geo_accession',
                    '!Sample_characteristics_ch',
                )
            ):
                continue
            values = next(csv.reader([line], delimiter='\t'))[1:]
            if line.startswith('!Sample_geo_accession'):
                ids = values
            elif line.startswith('!Sample_characteristics'):
                names = {v.partition(':')[0].strip().lower() for v in values if ':' in v}
                if any('batch' in k for k in names):
                    require(not b and names == {'microarray batch'}, 'Reassess new batch field')
                    b = [v.partition(':')[-1].strip() if ':' in v else '' for v in values]
                integrity |= any(re.search(r'\brin\b|rna integrity', k) for k in names)
            else:
                text.update(values)
    require(ids and len(set(ids)) == len(ids), 'Invalid GEO series header')
    require(not b or all(b), 'Incomplete batch labels')
    return '\n'.join(sorted(text)), dict(zip(ids, b, strict=True)) if b else {}, integrity


def sensitivity(batches, source_map, index):
    """Hold the original record denominator and QC flags fixed when excluding multi-batch histories."""
    require(digest(source_map) == MAPPING, 'Unexpected supplement crosswalk')
    translation = indexed(read(source_map), 'sample_key')
    rows = [r for r in read(index) if r['accession'] == 'GSE107990']
    require(
        len(indexed(rows, 'sample_key')) == len(batches)
        and {translation[r['sample_key']]['source_sample'] for r in rows} == batches.keys(),
        'Check batch correspondence',
    )
    per_record = defaultdict(set)
    for r in rows:
        per_record[r['label_key']].add(batches[translation[r['sample_key']]['source_sample']])
    n = Counter(map(len, per_record.values()))
    same = {k for k, v in per_record.items() if len(v) == 1}

    def selected(k):
        return {r['label_key'] for r in rows if r[k] == 'True'}

    return dict(
        series='GSE107990',
        batch_values=len(set(batches.values())),
        samples=len(rows),
        retained=len(per_record),
        one_batch=n[1],
        two_batches=n[2],
        three_batches=n[3],
        original_qualify=len(selected('priority_row')),
        original_shared=len(selected('common_row')),
        qualify_one_batch=len(same & selected('priority_row')),
        shared_one_batch=len(same & selected('common_row')),
        index_rows_one_batch=sum(r['label_key'] in same and r['priority_row'] == 'True' for r in rows),
    )


def audit(raw, extra, source_map, index):
    from rna_quality import check_archive

    lock = check_archive()
    manifests = {
        r['file']: r['sha256'] for k in lock['upstream'] if k.endswith('/files.csv') for r in read(ROOT / k)
    }
    notes = records()
    batch_fields = []
    integrity_fields = []
    batch = {}
    for a, r in notes.items():
        if a == 'E-MTAB-13038':
            idf = raw / a / (a + '.idf.txt')
            sdrf = raw / a / (a + '.sdrf.txt')
            require(
                digest(idf) == NASAL_IDF and digest(sdrf) == manifests[sdrf.name],
                'Check nasal source metadata',
            )
            header = sdrf.read_text(encoding='utf-8').splitlines()[0].lower()
            require(
                not re.search(r'\bbatch\b|\brin\b|rna integrity', header), 'Recheck nasal metadata fields'
            )
            text = idf.read_text(encoding='utf-8')
        else:
            path = next(
                (
                    p / a / (a + '_series_matrix.txt.gz')
                    for p in (raw, extra)
                    if (p / a / (a + '_series_matrix.txt.gz')).is_file()
                ),
                None,
            )
            require(path and digest(path) == manifests[path.name], 'Recheck GEO metadata for ' + a)
            text, batches, integrity = geo_fields(path)
            if integrity:
                integrity_fields.append(a)
            if batches:
                require(a == 'GSE107990', 'New batch data require assessment')
                batch_fields.append(a)
                batch = sensitivity(batches, source_map, index)
        require(
            all(t.casefold() in text.casefold() for t in r['evidence_terms'].split('|')),
            'Review processing evidence for ' + a,
        )
    return dict(
        edition=BASE.parent.name,
        series_checked=len(notes),
        batch_fields=batch_fields,
        integrity_fields=integrity_fields,
        nasal_annotation=NASAL_IDF,
        batch_sensitivity=batch,
        scope='GEO sample characteristics and the SDRF header for named batch and RNA integrity fields. Processing notes are source-reported. The batch check preserves all original decisions.',
    )


def main():
    from host_collection import verify_folder
    from rna_profiles import PRIVATE_OUTPUTS

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('raw', 'extra', 'source-map', 'index'):
        parser.add_argument('--' + name, type=Path, required=True)
    args = parser.parse_args()
    validated()
    verify_folder(private(args.index), PRIVATE_OUTPUTS)
    result = audit(
        private(args.raw),
        private(args.extra),
        private(args.source_map),
        private(args.index) / 'sample_qc.csv',
    )
    require(
        result == json.loads((BASE / 'audit.json').read_text(encoding='utf-8')), 'Recheck processing evidence'
    )
    print('Verified 19 processing annotations, named metadata fields and the array batch sensitivity check.')


if __name__ == '__main__':
    main()
