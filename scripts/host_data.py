#!/usr/bin/env python3
"""Build a private, sample-indexed container of existing public human expression measurements.

Only aggregate checks and file provenance belong in version control. The primary review
and tests do not require the optional scientific packages or the source matrices.
"""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import tarfile
import tempfile
import time
from urllib.request import Request, urlopen

from catalog import DATA, catalog, indexed, read_table, require
from materials import private
import sample_sheets as sheets
from screening import as_csv

# Keep native measurement scales. The same gene in different studies need not have comparable values.
# A reference day is series-specific. It must not be treated as a universal clinical origin.
SPECS = {
    # accession: (source platform, sample context, submitted units, reference)
    'GSE73072': ('GPL14604', 'peripheral blood', 'RMA processed array', 'study-specific infection reference'),
    'GSE90732': ('GPL10558', 'blood', 'neqc processed array', 'study-specific infection reference'),
    'GSE61754': ('GPL10558', 'blood', 'variance-stabilized array', 'study-specific infection reference'),
    'GSE118223': ('GPL6480', 'blood', 'submitted array signal', 'study-specific infection reference'),
    'GSE253685': ('GPL6480', 'PBMC', 'submitted array signal', 'study day'),
    'GSE253686': ('GPL6480', 'nasal epithelium', 'submitted array signal', 'study day'),
    'E-MTAB-13038': ('Ensembl', 'nasal', 'normalized counts', 'study day'),
    'E-MTAB-13041': ('Ensembl', 'blood', 'unlinked', 'study day'),
    'GSE175551': ('Ensembl', 'T cells', 'raw gene counts', 'study day'),
    'GSE74975': ('GPL13158', 'blood', 'RMA log2 array', 'vaccination'),
    'GSE102012': ('GPL13158', 'blood', 'RMA log2 array', 'vaccination'),
    'GSE217770': ('Ensembl', 'blood', 'submitted log FPKM', 'first vaccination'),
    'GSE52005': ('GPL10558', 'blood', 'normalized array signal', 'vaccination'),
    'GSE230494': ('Ensembl', 'nasal', 'submitted gene counts', 'vaccination'),
}
SUPPLEMENT = {
    'GSE175551': 'GSE175551_Raw_gene_counts_matrix.txt.gz',
    'GSE217770': 'GSE217770_logFPKM-normalized.txt.gz',
    'GSE230494': 'GSE230494_RAW.tar',
    'E-MTAB-13038': 'normalised_counts.txt',
    'E-MTAB-13041': 'FluCounts_forUpload_unlogged.csv',
}
ANNOTATIONS = ('GPL10558', 'GPL13158', 'GPL6480')
SOURCE = 'https://ftp.ncbi.nlm.nih.gov'
EBI = 'https://www.ebi.ac.uk/biostudies/files'
GENES = 'Homo_sapiens.gene_info.gz'
FROZEN = DATA / 'review/history/2026-12-26.3/host'
MANIFEST = ('directory', 'file', 'url', 'bytes', 'sha256')
QC = (
    'accession',
    'status',
    'sheet_rows',
    'outside_subset',
    'selected',
    'unlinked',
    'empty',
    'unresolved_group',
    'no_repeat',
    'retained',
    'labels',
    'label_visits',
    'replicate_excess',
    'strict_labels',
    'strict_samples',
    'native_features',
    'mapped_features',
    'all_missing_genes',
    'genes',
    'missing_cells',
    'assay_units',
    'note',
)
SAMPLES = (
    'sample_key',
    'accession',
    'catalog_links',
    'report_pmid',
    'pathway',
    'label_key',
    'specimen',
    'visit',
    'nominal_hours',
    'reference_event',
    'reference_visit',
    'group_code',
    'replicate',
    'strict',
    'assay_units',
)
REASONS = ('outside_subset', 'unlinked', 'empty', 'unresolved_group', 'no_repeat', 'retained')


def inventory():
    """Explicit source allowlist. Proposed links and user-supplied URLs are never followed."""
    for acc in SPECS:
        if acc.startswith('GSE'):
            base = f'{SOURCE}/geo/series/{acc[:-3]}nnn/{acc}'
            name = f'{acc}_series_matrix.txt.gz'
            yield acc, name, f'{base}/matrix/{name}'
            if acc in SUPPLEMENT:
                yield acc, SUPPLEMENT[acc], f'{base}/suppl/{SUPPLEMENT[acc]}'
        else:
            for name in (f'{acc}.sdrf.txt', SUPPLEMENT[acc]):
                yield acc, name, f'{EBI}/{acc}/{name}'
    for platform in ANNOTATIONS:
        name = f'{platform}.annot.gz'
        yield 'platforms', name, f'{SOURCE}/geo/platforms/{platform[:-3]}nnn/{platform}/annot/{name}'
    yield 'platforms', GENES, f'{SOURCE}/gene/DATA/GENE_INFO/Mammalia/{GENES}'


def digest(path):
    result = sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def input_rows(raw):
    for directory, name, url in inventory():
        path = raw / directory / name
        require(path.is_file() and path.stat().st_size > 0, f'Missing input {directory}/{name}')
        yield dict(zip(MANIFEST, (directory, name, url, path.stat().st_size, digest(path))))


def read_csv(path, fields):
    with path.open(encoding='utf-8', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or []) == fields, f'Wrong columns in {path.name}')
        rows = list(reader)
    require(all(None not in r and None not in r.values() for r in rows), f'Ragged input {path.name}')
    return rows


def manifest(folder=FROZEN):
    expected = read_csv(folder / 'files.csv', MANIFEST)
    require(
        [(r['directory'], r['file'], r['url']) for r in expected] == list(inventory()), 'Source list changed'
    )
    for r in expected:
        require(
            re.fullmatch('[1-9][0-9]*', r['bytes']) and re.fullmatch('[a-f0-9]{64}', r['sha256']),
            'Invalid file size or digest',
        )
    return expected


def check_source(path, expected):
    require(
        path.stat().st_size == int(expected['bytes']) and digest(path) == expected['sha256'],
        f'{path.name} differs from the dated input. Review the new version separately.',
    )


def acquire(root, *, files=None):
    for row in (manifest() if files is None else files):
        target = root / row['directory'] / row['file']
        if target.exists():
            check_source(target, row)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        print(f'Retrieving {row["file"]}', flush=True)
        time.sleep(0.5)
        with tempfile.TemporaryDirectory(dir=target.parent) as directory:
            tmp = Path(directory) / target.name
            req = Request(row['url'], headers={'User-Agent': 'POLIS-public-data/1.0'})
            with urlopen(req, timeout=150) as response, tmp.open('xb') as output:
                require(response.geturl().startswith('https://'), 'Unexpected non-HTTPS redirect')
                shutil.copyfileobj(response, output)
            check_source(tmp, row)
            tmp.rename(target)


def nominal_hours(label):
    """Numeric hours only when the source specifies a time. Baseline alone is not hour zero."""
    text = label.strip().lower()
    if text in ('baseline', 'pre-challenge'):
        return None
    hour = re.fullmatch(r'hour (-?\d+)|(-?\d+)(?:h| hrs?| hours post-challenge)', text)
    if hour:
        return int(hour[1] or hour[2])
    day = re.fullmatch(r'(?:sd|day|d)?\s*(-?\d+)(?:d_post_vaccine)?', text)
    require(day, f'Unrecognized source visit {label!r}')
    return 24 * int(day[1])


def note(sample, field, text):
    if field == 'geo_accession':
        sample['accession'] = text
    elif field == 'platform_id':
        sample['platform'] = text
    elif field == 'title':
        sample['title'] = text
    elif field == 'source_name_ch1':
        sample['source name'] = text
    elif field == 'description':
        sample['description'] = ' '.join(filter(None, (sample.get('description'), text)))
    elif field == 'characteristics_ch1' and ':' in text:
        label, _, value = text.partition(':')
        if label.lower() not in ('age', 'age (years)', 'gender', 'sex', 'race'):
            sheets.put(sample, label, value)


def geo_metadata(stream):
    samples = []
    for line in stream:
        if line.startswith('!series_matrix_table_begin'):
            break
        if line.startswith('!Sample_'):
            name, *cells = next(csv.reader([line.rstrip('\r\n')], delimiter='\t'))
            if not samples:
                samples = [{} for _ in cells]
            require(len(samples) == len(cells), 'Inconsistent matrix annotation length')
            for sample, cell in zip(samples, cells):
                note(sample, name[8:], cell.strip())
    else:
        raise ValueError('Missing matrix header')
    ids = [s['accession'] for s in samples]
    require(
        len(set(ids)) == len(ids) > 0 and all(re.fullmatch('GSM[0-9]+', k) for k in ids),
        'Missing or repeated sample identifier',
    )
    return samples


def ae_metadata(path):
    with path.open(encoding='utf-8', newline='') as f:
        samples = {r['title']: r for r in sheets.arrayexpress_samples(f)}
    with path.open(encoding='utf-8', newline='') as f:
        for row in csv.DictReader(f, delimiter='\t'):
            label = row['Source Name']
            sample = samples[label]
            sample['accession'] = label
            name = row.get('Comment[SUBMITTED_FILE_NAME]') or ''
            if name:
                match = re.fullmatch(r'(.+?)_R[12]_.+', name)
                require(
                    match and sample.setdefault('column', match[1]) == match[1],
                    'Public file names give inconsistent sample keys',
                )
    return list(samples.values())


def key_from(pattern, text):
    match = re.fullmatch(pattern, text)
    require(match, 'Unexpected column format in submitted data')
    return match[1]


def normalize_name(key):
    match = re.fullmatch(r'P(\d+)-(\d+)', key)
    require(match, 'Malformed expression column label')
    return f'P{int(match[1])}-{match[2]}'


def column_keys(acc, samples, names):
    """Return explicit label matches and quarantine all visits for discrepant labels."""
    keys = [r['accession'] for r in samples]
    values = list(names)
    if acc == 'GSE175551':
        keys = [r['description'].split()[0] for r in samples]
        values = [key_from(r'Sample_(.+)\.counts', col) for col in values]
    elif acc == 'E-MTAB-13038':
        keys = [r['column'] for r in samples]
    elif acc == 'GSE217770':
        keys = [normalize_name(key_from(r'.*\[(P\d+-\d+)\]', r['title'])) for r in samples]
        values = [normalize_name(k) for k in names]
    require(
        len(set(keys)) == len(keys) and len(set(values)) == len(values) and all(keys) and all(values),
        'Repeated or empty column key',
    )
    gap = set(keys) ^ set(values)
    if gap:
        require(
            acc == 'GSE217770'
            and len(keys) == len(values)
            and len(gap) == 2
            and len({x.split('-')[0] for x in gap}) == 1,
            f'{acc} unresolved sample columns',
        )
        bad = {x.split('-')[0] for x in gap}
    else:
        bad = set()
    columns = dict(zip(values, names))
    return {s['accession']: columns[k] for s, k in zip(samples, keys) if k.split('-')[0] not in bad}


def accessible_groups(acc, sample, links):
    if acc == 'GSE73072':
        which = re.search(r'\bDEE\s*([2345])\b', sample['title'], re.I)
        require(which and f'P000{int(which[1]) - 1}' in links, 'Missing or unknown published study group')
        return f'P000{int(which[1]) - 1}'
    return '|'.join(links)


def select(acc, samples, rule, columns, available, links, report, pathway):
    """Partition every submitted row. No visit can count twice because it has multiple files."""
    counts = sheets.count(samples, rule)
    require(all(counts[k] == rule[k] for k in sheets.COUNTS), f'{acc} differs from the audited sample sheet')
    keep = sheets.chosen(rule['subset'] or '')
    who, when = (sheets.reader(rule[field]) for field in ('person', 'visit'))
    arm = sheets.reader(rule['arm_field']) if rule['arm_field'] else None
    ref = set(rule['reference'].split('|'))
    _, tissue, units, event = SPECS[acc]
    totals, groups, labels = Counter(), defaultdict(set), []
    for s in samples:
        if not keep(s):
            totals['outside_subset'] += 1
            continue
        persona, visit = who(s), when(s)
        series = accessible_groups(acc, s, links)
        label = (series, persona)
        group = arm(s) if arm else 'unspecified'
        groups[label].add(group)
        if not persona or not visit or s['accession'] not in columns:
            totals['unlinked'] += 1
            continue
        col = columns[s['accession']]
        if col not in available:
            totals['empty'] += 1
            continue
        specimen = tissue
        if acc == 'GSE175551':
            specimen = s['source name'] + ' ' + s['field cd type'] + ' T cells'
        labels.append((s['accession'], series, persona, visit, specimen, group, col))

    visits, pairs = defaultdict(set), Counter()
    for _, series, persona, visit, specimen, _, _ in labels:
        key = (series, persona, specimen)
        visits[key].add(visit)
        pairs[key, visit] += 1
    group_codes = {g: f'G{i:02d}' for i, g in enumerate(sorted({item[5] for item in labels}), 1)}
    codes = {p: f'{acc}:L{i:04d}' for i, p in enumerate(sorted(groups), 1)}
    obs, source_map, order = [], [], []
    for identifier, series, persona, visit, specimen, group, col in labels:
        label = series, persona
        key = series, persona, specimen
        if len(groups[label]) != 1 or not group:
            totals['unresolved_group'] += 1
            continue
        if len(visits[key]) < 2:
            totals['no_repeat'] += 1
            continue
        strict = (
            bool(visits[key] & ref)
            and len(visits[key] - ref) >= 2
            and all(pairs[key, v] == 1 for v in visits[key])
        )
        code = f'{acc}:S{len(obs) + 1:05d}'
        totals['retained'] += 1
        obs.append(
            dict(
                zip(
                    SAMPLES,
                    (
                        code,
                        acc,
                        series,
                        report,
                        pathway,
                        codes[label],
                        specimen,
                        visit,
                        nominal_hours(visit),
                        event,
                        visit in ref,
                        group_codes[group] if arm else '',
                        pairs[key, visit] > 1,
                        strict,
                        units,
                    ),
                )
            )
        )
        source_map.append(
            dict(sample_key=code, source_sample=identifier, local_label=persona, value_column=col)
        )
        order.append(col)
    totals.update(
        {
            'sheet_rows': len(samples),
            'selected': counts['samples'],
            'labels': len({r['label_key'] for r in obs}),
            'label_visits': len({(r['label_key'], r['visit']) for r in obs}),
            'replicate_excess': len(obs) - len({(r['label_key'], r['specimen'], r['visit']) for r in obs}),
            'strict_labels': len({r['label_key'] for r in obs if r['strict']}),
            'strict_samples': sum(r['strict'] for r in obs),
        }
    )
    require(
        sum(totals[x] for x in REASONS) == len(samples) and len(set(order)) == len(order),
        'Sample flow mismatch',
    )
    return obs, source_map, order, totals


def distinct_mapping(items):
    """A source feature may have zero, one or many candidates. Keep only a unique mapping."""
    associations = defaultdict(set)
    for key, value in items:
        associations[key].add(value)
    return {key: next(iter(ids)) for key, ids in associations.items() if len(ids) == 1}


def gene_maps(root, *, annotations=ANNOTATIONS):
    human, ensembl = {}, []
    with gzip.open(root / GENES, 'rt', encoding='utf-8') as f:
        for record in csv.DictReader(f, delimiter='\t'):
            if record['#tax_id'] != '9606':
                continue
            gene = record['GeneID']
            require(gene.isdecimal() and gene not in human, 'Repeated or malformed human GeneID')
            human[gene] = record['Symbol']
            for key in re.findall(r'(?:^|\|)Ensembl:(ENSG[0-9]+)(?=\||$)', record['dbXrefs']):
                ensembl.append((key, gene))
    mappings = {'Ensembl': distinct_mapping(ensembl), 'GPL14604': {k + '_at': k for k in human}}
    for platform in annotations:
        with gzip.open(root / f'{platform}.annot.gz', 'rt', encoding='utf-8') as f:
            rows = csv.DictReader((s for s in f if not s.startswith(('^', '!', '#'))), delimiter='\t')
            pairs = distinct_mapping((r['ID'], r['Gene ID']) for r in rows)
        mappings[platform] = {key: gene for key, gene in pairs.items() if gene in human}
    require(human and all(mappings.values()), 'Missing human gene annotation')
    return human, mappings


def gene_for(feature, platform, mappings):
    if platform == 'Ensembl':
        match = re.fullmatch(r'(ENSG\d+)(?:\.\d+)?', feature)
        return mappings[platform].get(match[1]) if match else None
    return mappings[platform].get(feature)


def by_gene(frame, platform, mappings):
    """Features by sample. Drop ambiguous count rows, collapse mapped array probes by median."""
    genes = [gene_for(name, platform, mappings) for name in frame.index]
    counts = Counter(genes)
    keep = [i for i, g in enumerate(genes) if g and (platform != 'Ensembl' or counts[g] == 1)]
    require(keep, 'No unique human gene match')
    mapped = frame.iloc[keep]
    mapped.index = [genes[i] for i in keep]
    if mapped.index.has_duplicates:
        mapped = mapped.groupby(level=0, sort=False).median()
    require(
        not mapped.index.has_duplicates and not mapped.isna().all(axis=0).any(),
        'No mapped measurements for a selected column',
    )
    return mapped, len(keep)


def matrix(stream, sep='\t', *, implicit_id=False):
    import pandas as pd
    import numpy as np

    header = next(csv.reader([next(stream).rstrip('\r\n')], delimiter=sep))
    columns = header if implicit_id else header[1:]
    require(len(set(columns)) == len(columns) > 0 and all(columns), 'Ambiguous measurement column names')
    data = pd.read_csv(stream, sep=sep, comment='!', header=None, index_col=0, na_values=['null', 'NULL'])
    require(
        data.shape[1] == len(columns) and not data.index.has_duplicates and not data.index.isna().any(),
        'Matrix shape or feature labels differ from the header',
    )
    data.columns = columns
    data.index = data.index.astype(str)
    data = data.astype('float64')
    require(not np.isinf(data.to_numpy()).any(), 'Infinite value in submitted matrix')
    return data


def sample_archive(path):
    """Read one table per sample directly, without creating archive-provided paths on disk."""
    import pandas as pd

    series = {}
    with tarfile.open(path, 'r') as archive:
        for member in archive:
            label = re.fullmatch(r'(GSM\d+)_[^/\\]+\.gz', member.name)
            require(
                label and member.isfile() and label[1] not in series, 'Unexpected or duplicate sample file'
            )
            with archive.extractfile(member) as part, gzip.open(part, 'rt') as stream:
                df = matrix(stream, implicit_id=True)
                require(len(df.columns) == 1, 'Expected one column per sample')
                if series:
                    require(
                        df.index.equals(next(iter(series.values())).index), 'Inconsistent archive feature set'
                    )
                series[label[1]] = df.iloc[:, 0]
    return pd.DataFrame(series)


def read_release(root, acc):
    folder = root / acc
    if acc.startswith('GSE'):
        with gzip.open(folder / f'{acc}_series_matrix.txt.gz', 'rt', encoding='utf-8') as f:
            samples = geo_metadata(f)
            if acc not in SUPPLEMENT:
                require({s['platform'] for s in samples} == {SPECS[acc][0]}, 'Unexpected platform')
                return samples, matrix(f)
    else:
        samples = ae_metadata(folder / (acc + '.sdrf.txt'))
    path = folder / SUPPLEMENT[acc]
    if acc == 'GSE230494':
        return samples, sample_archive(path)
    if acc == 'E-MTAB-13041':
        # The processed file uses identifiers for which this SDRF supplies no crosswalk.
        with path.open(encoding='utf-8-sig') as f:
            header = next(csv.reader(f))[1:]
        keys = {k for s in samples for k in (s['accession'], s.get('column', '')) if k}
        require(
            len(set(header)) == len(header) == len(samples) and not keys.intersection(header),
            'The E-MTAB-13041 column mapping needs reassessment',
        )
        return samples, None
    if acc == 'E-MTAB-13038':
        with path.open(encoding='utf-8') as f:
            return samples, matrix(f, ' ', implicit_id=True)
    with gzip.open(path, 'rt') as f:
        return samples, matrix(f, implicit_id=(acc == 'GSE217770'))


def selection_tables(data=None):
    # Use the same reviewed source groups as the public list, including links assigned after intake.
    if data is None:
        data = catalog()
    rules = indexed(read_table(DATA / 'review/sample_sheets.csv'), 'accession')
    studies = {}
    for row in data['reading_list']:
        for acc in (row['accession'], row['companion']):
            if acc:
                require(acc not in studies and row['study_ids'], f'Missing or ambiguous source group for {acc}')
                if acc == row['companion']:
                    require(row['companion_ids'], 'Missing companion attribution')
                    studies[acc] = (
                        row if row['companion_ids'] == row['study_ids']
                        else {**row, 'study_ids': row['companion_ids']}
                    )
                else:
                    studies[acc] = row
    require(set(rules) == set(SPECS) <= set(studies), 'Sample-sheet coverage changed')
    return rules, studies


def collate_one(root, acc, rule, listing, mappings):
    samples, data = read_release(root, acc)
    platform, _, units, _ = SPECS[acc]
    columns = column_keys(acc, samples, data.columns) if data is not None else {}
    available = set(data.columns[~data.isna().all()]) if data is not None else set()
    obs, source_map, order, totals = select(
        acc,
        samples,
        rule,
        columns,
        available,
        listing['study_ids'],
        str(listing['pmid']),
        listing['exposure'],
    )
    qc = {
        'accession': acc,
        'status': 'held',
        'assay_units': units,
        'note': '',
        **{x: totals[x] for x in QC[2:-2]},
    }
    if data is None:
        qc['note'] = 'No documented crosswalk from value columns to sample names.'
        return obs, source_map, qc, None
    measured, matched = by_gene(data[order], platform, mappings)
    empty_genes = measured.isna().all(axis=1)
    measured = measured.loc[~empty_genes]
    if acc in ('GSE175551', 'GSE230494'):
        require(
            (measured >= 0).all().all() and (measured == measured.round()).all().all(),
            'Expected nonnegative whole counts',
        )
    notes = {
        'GSE73072': 'Only the four influenza groups. Distinct group and source labels.',
        'GSE61754': 'Empty columns excluded before repeat counts.',
        'GSE118223': 'Two candidate parent studies. No per-sample parent assignment.',
        'GSE175551': 'Repeat visits required within compartment and T-cell fraction.',
        'GSE217770': 'One inconsistent visit identifier. All visits of that label withheld.',
        'GSE230494': 'Two time points by design. No reference-plus-two subset.',
    }
    qc.update(
        status='linked',
        native_features=len(data),
        mapped_features=matched,
        all_missing_genes=int(empty_genes.sum()),
        genes=len(measured),
        missing_cells=int(measured.isna().sum().sum()),
        note=notes.get(acc, ''),
    )
    return obs, source_map, qc, measured


def collate(root):
    rules, studies = selection_tables()
    human, mappings = gene_maps(root / 'platforms')
    all_obs, source_rows, audit, frames = [], [], [], {}
    for acc in SPECS:
        print('Checking', acc, flush=True)
        rows, links, qc, frame = collate_one(root, acc, rules[acc], studies[acc], mappings)
        audit.append(qc)
        print('   ', qc['retained'], 'samples,', qc['labels'], 'labels,', qc['genes'], 'genes', flush=True)
        if frame is not None:
            all_obs.extend(rows)
            source_rows.extend(links)
            frame.columns = [r['sample_key'] for r in rows]
            frames[acc] = frame
    return all_obs, source_rows, audit, frames, human


def coverage(frames):
    genes = sorted(set().union(*(set(f.index) for f in frames.values())), key=int)
    freq = Counter(g for frame in frames.values() for g in frame.index)
    return genes, {
        'series': len(frames),
        'samples': sum(f.shape[1] for f in frames.values()),
        'union_genes': len(genes),
        'shared_genes': sum(n == len(frames) for n in freq.values()),
        'genes_by_number_of_series': {str(k): v for k, v in sorted(Counter(freq.values()).items())},
    }


def write_matrix(path, obs, frames, human, genes, *, manifest_path=FROZEN / 'files.csv'):
    import anndata as ad
    import numpy as np
    import pandas as pd

    metadata = pd.DataFrame(obs).set_index('sample_key')
    variables = pd.DataFrame({'symbol': [human[g] for g in genes]}, index=pd.Index(genes, name='GeneID'))
    lookup = {g: i for i, g in enumerate(genes)}
    measured = np.zeros((len(genes), len(frames)), dtype=bool)
    values = np.full((len(obs), len(genes)), np.nan, dtype='float64')
    start = 0
    for j, (acc, f) in enumerate(frames.items()):
        end = start + len(f.columns)
        require(
            metadata.index[start:end].equals(f.columns) and metadata.accession.iloc[start:end].eq(acc).all(),
            'Incorrect sample order',
        )
        ix = [lookup[g] for g in f.index]
        measured[ix, j] = True
        values[start:end, ix] = f.to_numpy().T
        start = end
    require(start == len(obs) and metadata.index.is_unique, 'Sample identifiers do not match')
    obj = ad.AnnData(values, obs=metadata, var=variables)
    obj.varm['measured'] = pd.DataFrame(measured, index=variables.index, columns=list(frames))
    obj.uns['usage'] = (
        'Different native scales. Subset by accession, group and specimen. '
        'Missing values are NaN. Label codes apply only within accession.'
    )
    obj.uns['source_manifest_sha256'] = digest(manifest_path)
    ad.settings.allow_write_nullable_strings = True
    obj.write_h5ad(path, compression='gzip')


def verify_matrix(path, obs, frames, human, genes, *, manifest_path=FROZEN / 'files.csv'):
    """Compare every stored sample, value, measured-feature flag and absent cell after re-opening."""
    import anndata as ad
    import numpy as np
    import pandas as pd

    obj = ad.read_h5ad(path, backed='r')
    try:
        metadata = pd.DataFrame(obs).set_index('sample_key')
        require(
            obj.obs_names.equals(metadata.index) and list(obj.var_names) == genes, 'Index changed on disk'
        )
        require(obj.var.symbol.tolist() == [human[g] for g in genes], 'Gene names changed on disk')
        require(obj.uns['source_manifest_sha256'] == digest(manifest_path), 'Source manifest changed')
        for field in metadata:
            pd.testing.assert_series_equal(
                obj.obs[field].astype(object),
                metadata[field].astype(object),
                check_index_type=False,
                check_exact=True,
            )
        start = 0
        for acc, frame in frames.items():
            ix = obj.var_names.get_indexer(frame.index)
            mask = obj.varm['measured'][acc].to_numpy()
            require(
                np.all(ix >= 0) and mask[ix].all() and mask.sum() == len(ix), 'Measured-feature mask changed'
            )
            for i in range(0, len(frame.columns), 48):
                expected = frame.iloc[:, i : i + 48].to_numpy().T
                piece = obj.X[start : start + len(expected)]
                require(
                    np.array_equal(piece[:, ix], expected, equal_nan=True)
                    and np.isnan(piece[:, ~mask]).all(),
                    'Value or missingness changed on disk',
                )
                start += len(expected)
        require(start == obj.n_obs, 'Unexpected extra rows in matrix')
    finally:
        obj.file.close()


def validate_audit(rows, stats, rules):
    require([r['accession'] for r in rows] == list(SPECS), 'Unexpected host series order or coverage')
    linked = 0
    for r in rows:
        acc = r['accession']
        for field in QC[2:-2]:
            require(str(r[field]).isdigit(), f'{acc} invalid {field}')
        counts = {k: int(r[k]) for k in QC[2:-2]}
        require(
            counts['sheet_rows'] == rules[acc]['source_rows']
            and counts['selected'] == rules[acc]['samples']
            and counts['selected'] + counts['outside_subset'] == counts['sheet_rows']
            and sum(counts[k] for k in REASONS) == counts['sheet_rows'],
            f'{acc} incorrect sample flow',
        )
        require(
            r['assay_units'] == SPECS[acc][2] and r['status'] in ('held', 'linked'),
            f'{acc} asset or unit mismatch',
        )
        require(
            counts['strict_labels'] <= counts['labels']
            and 3 * counts['strict_labels'] <= counts['strict_samples'] <= counts['retained']
            and 2 * counts['labels'] <= counts['label_visits'] <= counts['retained']
            and counts['replicate_excess'] <= counts['retained'] - counts['label_visits'],
            f'{acc} impossible visit totals',
        )
        if r['status'] == 'held':
            require(
                r['note']
                and counts['unlinked'] == counts['selected']
                and not any(counts[k] for k in QC[6:-2]),
                f'{acc} missing reason or inconsistent hold',
            )
        else:
            linked += 1
            require(
                counts['retained'] > 0
                and 0 < counts['genes']
                and counts['genes'] + counts['all_missing_genes']
                <= counts['mapped_features']
                <= counts['native_features']
                and 0 <= counts['missing_cells'] <= counts['retained'] * counts['genes'] - max(counts['retained'], counts['genes'])
                and (SPECS[acc][0] != 'Ensembl' or counts['mapped_features'] == counts['genes'] + counts['all_missing_genes']),
                f'{acc} inconsistent feature totals',
            )
    hist = stats['genes_by_number_of_series']
    require(
        linked == stats['series']
        and stats['samples'] == sum(int(r['retained']) for r in rows)
        and all(1 <= int(k) <= linked and type(n) is int and n > 0 for k, n in hist.items())
        and sum(hist.values()) == stats['union_genes']
        and hist.get(str(linked), 0) == stats['shared_genes']
        and sum(int(k) * n for k, n in hist.items()) == sum(int(r['genes']) for r in rows),
        'Inconsistent gene coverage',
    )


def check_published(data=None, folder=FROZEN):
    manifest(folder)
    qc = read_csv(folder / 'series.csv', QC)
    stats = json.loads((folder / 'coverage.json').read_text(encoding='utf-8'))
    rules, _ = selection_tables(data)
    validate_audit(qc, stats, rules)
    return qc, stats


def assemble(raw, output):
    import confirmation
    import host_links

    require(not output.exists(), 'Output already exists. Select a new private directory.')
    for row in manifest():
        check_source(raw / row['directory'] / row['file'], row)
    obs, source_rows, audit, frames, human = collate(raw)
    genes, stats = coverage(frames)
    validate_audit(audit, stats, selection_tables()[0])
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        working = Path(directory) / 'provisional'
        working.mkdir(mode=0o700)
        for name, fields, rows in (
            ('samples', SAMPLES, obs),
            ('source_map', tuple(source_rows[0]), source_rows),
            ('series', QC, audit),
        ):
            (working / (name + '.csv')).write_text(as_csv(fields, rows), encoding='utf-8')
        (working / 'coverage.json').write_text(json.dumps(stats, indent=2) + '\n', encoding='utf-8')
        for name in ('series.csv', 'coverage.json'):
            saved = FROZEN / name
            if saved.exists():
                require(
                    saved.read_bytes() == (working / name).read_bytes(),
                    f'{name} differs from the reviewed result',
                )
        path = working / 'POLIS-host.h5ad'
        print('Writing and reopening the local expression file', flush=True)
        write_matrix(path, obs, frames, human, genes)
        verify_matrix(path, obs, frames, human, genes)
        shutil.copyfile(FROZEN / 'files.csv', working / 'files.csv')
        current = catalog()
        selection = host_links.sample_flags(obs, current['host_sources'])
        (working / 'selection.csv').write_text(as_csv(host_links.LOCAL, selection), encoding='utf-8')
        checks = current['host_confirmation']
        selected = confirmation.sample_flags(selection, checks)
        (working / 'confirm-selection.csv').write_text(
            as_csv(confirmation.LOCAL, selected), encoding='utf-8'
        )
        (working / 'host-confirmation.csv').write_text(
            as_csv(confirmation.HOST, checks), encoding='utf-8'
        )
        for key, value in host_links.products(current).items():
            if key.endswith('.csv'):
                (working / Path(key).name).write_text(value, encoding='utf-8')
        (working / 'edition.txt').write_text(current['snapshot']['version'] + '\n', encoding='utf-8')
        (working / 'README.md').write_text(
            '# POLIS host measurements\n\nPrivate local build. Do not publish individual rows or keys. '
            'Review upstream conditions for each use. The source_map.csv file links sample keys to original '
            'source labels and must stay private. The samples.csv table mirrors the matrix observation index. '
            'Read docs/host-data-protocol.md before interpretation. '
            'Different source scales and possibly overlapping cohorts preclude naive pooling. '
            'A label cannot identify an individual across data sources.\n\n'
            'The catalog_links field uses the public reading list, including P0101 for GSE102012 and P0102 '
            'for GSE217770. A pipe separates possible parents of a shared source. These reference links do '
            'not confirm study identity or indicate permission to pool. Refer to the source-specific audit '
            'and the current record decisions before choosing series.\n\n'
            'Join selection.csv to the matrix by sample_key. The cumulative flags are strict_samples '
            '(the visit rule), eligible (both sources retained in the original filtered review), attributed '
            '(confirmed assignment to a single group and support for identity, visits and assay), consistent '
            '(also agreement across sources), and complete (also selection and access provenance). These are '
            'post hoc limits on interpreting the file. None grants permission to reuse or share it. '
            'For the narrower comparison join confirm-selection.csv by sample_key. The confirmed flag '
            'requires consistent evidence and matching decisions on assignment, repeated observations '
            'and original evidence. Deposit review also used the linked paper and can share readers '
            'with paper review. This comparison cannot establish independent corroboration, resolve '
            'a mixed parent study or establish a participant identity. See the parent_status and '
            'trial_checks fields. The complete flag adds selection and access. '
            'See host-confirmation.csv for the totals and docs/confirmation.md for the rules. '
            'See host-sources.csv, host-appraisals.csv and host-fields.csv for counts and the individual '
            'domain findings. The build version is in edition.txt. Read docs/host-source-check.md for scope.\n',
            encoding='utf-8',
        )
        checks = ''.join(f'{digest(p)}  {p.name}\n' for p in sorted(working.iterdir()))
        (working / 'SHA256SUMS').write_text(checks, encoding='utf-8')
        for p in working.iterdir():
            p.chmod(0o600)
        require(not output.exists(), 'Cannot replace an existing private directory')
        working.rename(output)
    print(f'Verified {stats["samples"]:,} samples across {stats["series"]} series in {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify published aggregates offline')
    parser.add_argument('--raw', type=Path, help='Private input directory')
    parser.add_argument(
        '--fetch', action='store_true', help='Download missing public files from pinned sources'
    )
    parser.add_argument('--out', type=Path, help='New private output directory')
    args = parser.parse_args()
    if args.check:
        require(not args.raw and not args.fetch and not args.out, 'Use --check alone')
        check_published()
        print('Verified public human host data inventory and aggregate checks')
        return
    if not args.raw or not (args.out or args.fetch):
        parser.error('Supply --raw with --out and/or --fetch')
    os.umask(0o077)
    raw = private(args.raw)
    if args.fetch:
        acquire(raw)
    if args.out:
        assemble(raw, private(args.out))


if __name__ == '__main__':
    main()
