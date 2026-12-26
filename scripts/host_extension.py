#!/usr/bin/env python3
"""Audit additional public vaccine deposits and build separate private host-expression tables."""

import argparse
from collections import defaultdict
import csv
import gzip
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

from catalog import DATA, catalog, require
import host_data as h
from materials import private
from screening import as_csv

FROZEN = DATA / 'review/history/2026-12-26.16/host-extension'
PLATFORMS = ('GPL10558', 'GPL13158')
EXTRA = {
    'GSE117580': 'GSE117580_counts_correct.csv.gz',
    'GSE211368': 'GSE211368_TMM_NormCPM_Annotated_Genes.xlsx',
}
# Frozen frame. These are record addresses, not independently identified trials.
SOURCES = {
    'GSE107990': ('P0198', 'GPL10558', 'PBMC', 'normalized log2 array', 'submitted day'),
    'GSE117580': ('P0201', 'GPL20301', 'nasal cells', 'submitted gene counts', 'submitted day'),
    'GSE120717': ('P0202', 'GPL13158', 'PBMC', 'RMA log2 array', 'vaccination'),
    'GSE120718': ('P0203', 'GPL13158', 'PBMC', 'RMA log2 array', 'vaccination'),
    'GSE165904': ('P0214', 'GPL24676', '', '', ''),
    'GSE195793': ('P0225', 'GPL5175', '', '', ''),
    'GSE211368': ('P0236', 'GPL24676', 'PBMC', 'submitted TMM log2 CPM', 'visit code only'),
    'GSE223316': ('P0241', 'GPL13158', 'blood', 'RMA array', 'cohort-specific reference'),
    'GSE274606': ('P0244', 'GPL24676', '', '', ''),
}
VISIT_CAPS = {'GSE107990': 4, 'GSE117580': 3, 'GSE120717': 5, 'GSE120718': 6, 'GSE211368': 5, 'GSE223316': 3}
HELD = {
    'GSE165904': 'Different measurement type. No comparable gene-expression table.',
    'GSE195793': 'Later review could not resolve the group. A shared code across specimens cannot establish a participant key.',
    'GSE274606': 'No explicit subject field or documented subject crosswalk. Sample title suffixes alone are insufficient.',
}
NOTES = {
    'GSE107990': 'Subject ID and day. Treatment changes at baseline and does not designate a study arm.',
    'GSE117580': 'Subject ID and day. Title suffix must match a distinct count column.',
    'GSE120717': 'Subject and day in the title checked against the description and day field. Keep phases separate.',
    'GSE120718': 'Subject and day in the title checked against the description and day field. Keep phases separate.',
    'GSE211368': 'Donor and visit. No inferred days or reference. Only jointly supported gene IDs.',
    'GSE223316': 'Subject, cohort and visit. References are specific to the cohort.',
}
QC = (
    'accession',
    'polis_id',
    'status',
    'platform',
    'sheet_rows',
    'held',
    'no_repeat',
    'retained',
    'labels',
    'distinct_visits',
    'strict_labels',
    'strict_samples',
    'native_features',
    'unsupported_ids',
    'mapped_features',
    'all_missing_genes',
    'genes',
    'missing_cells',
    'assay_units',
    'note',
)
KEYS = ('sample_key', 'source_sample', 'local_label', 'value_column')
ANNOTATIONS = ('title', 'geo_accession', 'platform_id', 'description', 'characteristics_ch1')
FIELDS = {
    'subject id',
    'subject',
    'time point',
    'timepoint',
    'days after vaccination',
    'donor',
    'time',
    'visit',
    'tissue',
    'cell type',
    'vaccine',
    'cohort',
    'antibiotic treatment',
    'treatment',
}
HEADER = (
    'Row.names',
    'ENSEMBLE_ID',
    'SYMBOL',
    'ENTREZID',
    'DESCRIPTION',
    'MIRBASE_ACC',
    'MIRBASE_ID',
    'TYPE',
    'go_id',
    'go_names',
)


def inventory():
    for acc in SOURCES:
        base = f'{h.SOURCE}/geo/series/{acc[:-3]}nnn/{acc}'
        name = f'{acc}_series_matrix.txt.gz'
        yield acc, name, f'{base}/matrix/{name}'
        if acc in EXTRA:
            yield acc, EXTRA[acc], f'{base}/suppl/{EXTRA[acc]}'
    for directory, name, url in h.inventory():
        if directory == 'platforms' and name in (h.GENES, *(x + '.annot.gz' for x in PLATFORMS)):
            yield directory, name, url


def manifest(folder=FROZEN):
    rows = h.read_csv(folder / 'files.csv', h.MANIFEST)
    require(
        [(r['directory'], r['file'], r['url']) for r in rows] == list(inventory()),
        'Changed extension file list',
    )
    old = [r for r in h.manifest() if r['directory'] == 'platforms']
    for r in rows:
        require(
            re.fullmatch('[1-9][0-9]*', r['bytes']) and re.fullmatch('[a-f0-9]{64}', r['sha256']),
            'Invalid extension digest or file length',
        )
        if r['directory'] == 'platforms':
            require(r in old, 'Extension gene lookup differs from the first build')
    return rows


def metadata(stream, acc):
    """Read the source's human sample table. Retain only the fields used for technical checks."""
    rows = []
    organism = None
    for line in stream:
        if line.startswith('!series_matrix_table_begin'):
            break
        if not line.startswith('!Sample_'):
            continue
        field = line[8:].split('\t', 1)[0]
        if field not in ANNOTATIONS and field != 'organism_ch1':
            continue
        cells = next(csv.reader([line], delimiter='\t'))[1:]
        if field == 'organism_ch1':
            require(organism is None and set(cells) == {'Homo sapiens'}, 'Unexpected organism in extension')
            organism = len(cells)
            continue
        if not rows:
            rows = [{} for _ in cells]
        require(len(rows) == len(cells), 'Annotation columns differ')
        for sample, value in zip(rows, cells):
            if field == 'characteristics_ch1' and value.partition(':')[0].lower().strip() not in FIELDS:
                continue
            h.note(sample, field, value.strip())
    else:
        raise ValueError('Missing GEO matrix boundary')
    ids = [x['accession'] for x in rows]
    require(
        len(set(ids)) == len(ids) == organism and ids and all(re.fullmatch(r'GSM\d+', k) for k in ids),
        'Duplicate or missing GEO ID',
    )
    require(all(r['platform'] == SOURCES[acc][1] for r in rows), 'Unexpected assay platform')
    return rows


def excel_frame(path, mappings):
    """The submitted worksheet reports A1 as its dimension. Stream its actual rows, refusing formulas."""
    import numpy as np
    import pandas as pd
    from openpyxl import load_workbook
    from openpyxl.xml import DEFUSEDXML

    require(DEFUSEDXML, 'Install the XML protection in requirements-host.txt')
    book = load_workbook(path, read_only=True, data_only=False, keep_links=False)
    try:
        require(len(book.worksheets) == 1, 'Unexpected workbook layout')
        sheet = book.worksheets[0]
        sheet.reset_dimensions()
        rows = sheet.iter_rows()
        header_cells = next(rows)
        require(not any(c.data_type in ('f', 'e') for c in header_cells), 'Formula or cell error in header')
        header = tuple(cell.value for cell in header_cells)
        names = header[len(HEADER) :]
        require(
            header[: len(HEADER)] == HEADER
            and names
            and len(set(names)) == len(names)
            and all(isinstance(x, str) and x for x in names),
            'Unexpected gene table header',
        )
        seen = set()
        features, values = [], []
        for row in rows:
            require(
                len(row) == len(header) and not any(c.data_type in ('f', 'e') for c in row),
                'Invalid worksheet width, formula or cell error',
            )
            accession = row[1].value
            require(
                accession == row[0].value and accession not in seen and re.fullmatch(r'ENSG\d+', accession),
                'Repeated or inconsistent feature label',
            )
            seen.add(accession)
            gene = h.gene_for(accession, 'Ensembl', mappings)
            vals = [c.value for c in row[len(HEADER) :]]
            require(all(type(x) in (int, float) for x in vals), 'Missing or invalid workbook measurement')
            if gene and str(row[3].value) == gene:
                features.append(accession)
                values.append(vals)
        frame = pd.DataFrame(values, index=features, columns=names, dtype='float64')
        require(len(frame) > 0 and np.isfinite(frame.to_numpy()).all(), 'Invalid submitted table')
        return frame, len(seen) - len(features)
    finally:
        book.close()


def link_columns(acc, samples, columns):
    """Match keys even when the supplied columns are shuffled. No fallback on row order."""
    ids = [s['accession'] for s in samples]
    keys = ids
    if acc == 'GSE117580':
        keys = []
        for s in samples:
            m = re.fullmatch(r'([A-Za-z]+)_nasal cells_(S\d+)', s['title'])
            require(
                m and m[1] in re.findall('[A-Za-z]+', s['field vaccine']), 'Ambiguous GEO count-column name'
            )
            keys.append(m[2])
    if acc == 'GSE211368':
        keys = [s['title'] for s in samples]
        require(all(s['title'] == s['description'] for s in samples), 'Workbook title and description differ')
    require(
        len(set(ids)) == len(ids) == len(set(keys)) == len(columns)
        and set(columns) == set(keys)
        and all(keys),
        'Source columns and sample keys do not match one to one',
    )
    return dict(zip(ids, keys))


def visit_info(acc, s):
    """Return the local label, local group, original visit, nominal hours, reference and later flag."""
    if acc == 'GSE107990':
        person = s['field subject id']
        group = ''
        visit = s['field time point']
        require(visit in ('Day 0', 'Day 2', 'Day 7', 'Day 28'), 'Unknown visit')
        require((visit == 'Day 0') == (s['field treatment'] == 'None'), 'Inconsistent submitted reference')
        hour = h.nominal_hours(visit)
        reference = hour == 0
    elif acc == 'GSE117580':
        person = s['field subject id']
        group = s['field vaccine']
        visit = s['field timepoint']
        hour = h.nominal_hours(visit)
        require(visit in ('D-4', 'D2', 'D9'), 'Unknown visit')
        reference = visit == 'D-4'
    elif acc in ('GSE120717', 'GSE120718'):
        m = re.fullmatch(r'Subject # (\d+), (day (-?\d+)(?: \(screening\))?)', s['title'], re.I)
        n = re.fullmatch(r'ABX(\d+)_D(-?\d+)', s['description'], re.I)
        visit = s['field days after vaccination']
        require(
            m and n and int(m[1]) == int(n[1]) and m[2] == visit and m[3] == n[2],
            'Submitted subject or visit fields disagree',
        )
        person = m[1]
        group = s['field antibiotic treatment']
        hour = 24 * int(m[3])
        require(
            hour in {24 * d for d in (-21, 0, 1, 3, 7)} or (acc == 'GSE120718' and hour == -72),
            'Unknown nominal day',
        )
        reference = hour == 0
    elif acc == 'GSE211368':
        visit = s['field time']
        require(re.fullmatch('V[1-5]', visit), 'Unrecognized visit code')
        return s['field donor'], '', visit, None, False, False
    elif acc == 'GSE223316':
        person = s['field subject']
        group = s['field cohort']
        number = s['field visit']
        visit = s['field time point']
        schedule = {
            'A': {'0': 'Baseline 1', '2': 'D1 post prime'},
            'B': {'3': 'Baseline 2', '5': 'D1 post boost'},
            'C': {'4': 'Baseline 2', '6': 'D3 post boost'},
            'D': {'0': 'Baseline', '2': 'D1', '3': 'D3'},
        }
        require(
            s['title'] == f'Subject {person}, Cohort {group}, visit {number}'
            and visit == schedule.get(group, {}).get(number),
            'Disagreement between cohort, title or visit',
        )
        reference = visit.startswith('Baseline')
        hour = None if reference else h.nominal_hours(visit.split()[0])
    else:
        raise ValueError('No approved visit rule')
    return person, group, visit, hour, reference, hour is not None and hour > 0


def select(acc, samples, columns):
    pid, _, tissue, units, event = SOURCES[acc]
    by_person = defaultdict(list)
    groups = defaultdict(set)
    visits = defaultdict(set)
    indexed = []
    for s in samples:
        who, group, visit, hour, reference, after = visit_info(acc, s)
        require(
            who and visit and (group or acc in ('GSE107990', 'GSE211368')),
            'Incomplete person, group or visit',
        )
        visit_key = hour if hour is not None else visit
        require(visit_key not in visits[who], 'Repeated visit needs separate replicate review')
        visits[who].add(visit_key)
        groups[who].add(group)
        by_person[who].append((reference, after))
        indexed.append((s['accession'], who, group, visit, hour, reference))
    require(all(len(v) == 1 for v in groups.values()), 'Group changed within a local label')
    strict = {
        who for who, occ in by_person.items() if sum(r for r, _ in occ) == 1 and sum(a for _, a in occ) >= 2
    }
    codes = {k: f'{acc}:L{i:04d}' for i, k in enumerate(sorted(by_person), 1)}
    group_codes = {g: f'G{i:02d}' for i, g in enumerate(sorted({g for _, _, g, *rest in indexed if g}), 1)}
    obs, source_map = [], []
    for sid, who, group, visit, hour, ref in indexed:
        if len(visits[who]) < 2:
            continue
        key = f'{acc}:S{len(obs) + 1:05d}'
        obs.append(
            dict(
                zip(
                    h.SAMPLES,
                    (
                        key,
                        acc,
                        pid,
                        '',
                        'vaccine',
                        codes[who],
                        tissue,
                        visit,
                        hour,
                        event,
                        ref,
                        group_codes.get(group, ''),
                        False,
                        who in strict,
                        units,
                    ),
                )
            )
        )
        source_map.append(dict(zip(KEYS, (key, sid, who, columns[sid]))))
    return obs, source_map


def collate_one(raw, acc, mappings):
    pid, platform, _, units, _ = SOURCES[acc]
    directory = raw / acc
    with gzip.open(directory / f'{acc}_series_matrix.txt.gz', 'rt', encoding='utf-8') as f:
        samples = metadata(f, acc)
        qc = {k: 0 for k in QC}
        qc.update(
            accession=acc,
            polis_id=pid,
            status='held',
            platform=platform,
            sheet_rows=len(samples),
            assay_units=units,
            note=HELD.get(acc) or NOTES.get(acc),
        )
        if acc in HELD:
            qc['held'] = len(samples)
            return [], [], qc, None
        unsupported = 0
        if acc == 'GSE211368':
            data, unsupported = excel_frame(directory / EXTRA[acc], mappings)
        elif acc == 'GSE117580':
            with gzip.open(directory / EXTRA[acc], 'rt', encoding='utf-8') as stream:
                data = h.matrix(stream, ',')
            require(
                not data.isna().any().any()
                and (data >= 0).all().all()
                and (data == data.round()).all().all(),
                'Expected nonnegative whole counts',
            )
        else:
            data = h.matrix(f)
    columns = link_columns(acc, samples, data.columns)
    require(not data.isna().all().any(), 'Empty submitted column')
    obs, source_map = select(acc, samples, columns)
    require(obs and len(obs) == len(source_map), 'Missing extension rows')
    order = [r['value_column'] for r in source_map]
    frame, mapped = h.by_gene(data[order], 'Ensembl' if acc in EXTRA else platform, mappings)
    empty = frame.isna().all(axis=1)
    frame = frame.loc[~empty]
    frame.columns = [r['sample_key'] for r in obs]
    qc.update(
        status='linked',
        no_repeat=len(samples) - len(obs),
        retained=len(obs),
        labels=len({r['label_key'] for r in obs}),
        distinct_visits=len({(r['label_key'], r['visit']) for r in obs}),
        strict_labels=len({r['label_key'] for r in obs if r['strict']}),
        strict_samples=sum(r['strict'] for r in obs),
        native_features=len(data) + unsupported,
        unsupported_ids=unsupported,
        mapped_features=mapped,
        all_missing_genes=int(empty.sum()),
        genes=len(frame),
        missing_cells=int(frame.isna().sum().sum()),
    )
    return obs, source_map, qc, frame


def collate(raw, folder=FROZEN):
    for row in manifest(folder):
        h.check_source(raw / row['directory'] / row['file'], row)
    human, mappings = h.gene_maps(raw / 'platforms', annotations=PLATFORMS)
    all_obs, keys, audit, frames = [], [], [], {}
    for acc in SOURCES:
        print('Checking', acc, flush=True)
        obs, local, qc, frame = collate_one(raw, acc, mappings)
        audit.append(qc)
        if frame is not None:
            all_obs.extend(obs)
            keys.extend(local)
            frames[acc] = frame
        print('  ', qc['retained'], 'samples,', qc['labels'], 'labels,', qc['genes'], 'genes', flush=True)
    return all_obs, keys, audit, frames, human


def validate_audit(audit, stats):
    require([r['accession'] for r in audit] == list(SOURCES), 'Unexpected extension scope')
    for r in audit:
        acc = r['accession']
        pid, platform, _, units, _ = SOURCES[acc]
        require(
            (r['polis_id'], r['platform'], r['assay_units'], r['note'])
            == (pid, platform, units, HELD.get(acc) or NOTES.get(acc)),
            'Incorrect extension context',
        )
        require(all(type(r[k]) is int and r[k] >= 0 for k in QC[4:-2]), 'Invalid extension count')
        n = r['sheet_rows']
        require(n and n == r['held'] + r['no_repeat'] + r['retained'], 'Incorrect extension partition')
        if acc in HELD:
            require(
                r['status'] == 'held' and r['held'] == n and not any(r[f] for f in QC[6:-2]),
                'Ineligible series contributes values',
            )
            continue
        kept, labels = r['retained'], r['labels']
        strict, complete = r['strict_labels'], r['strict_samples']
        require(
            r['status'] == 'linked'
            and not r['held']
            and kept == r['distinct_visits']
            and labels
            and labels >= strict
            and kept >= complete >= 3 * strict
            and kept - complete >= 2 * (labels - strict)
            and bool(strict) == bool(complete)
            and (strict == labels) == (complete == kept)
            and complete <= strict * VISIT_CAPS[acc]
            and kept - complete <= (labels - strict) * (VISIT_CAPS[acc] - int(acc != 'GSE211368'))
            and (acc != 'GSE211368' or strict == 0),
            'Invalid extension sample or visit counts',
        )
        require(
            r['genes']
            and r['native_features'] - r['unsupported_ids']
            >= r['mapped_features']
            >= r['genes'] + r['all_missing_genes']
            and r['missing_cells'] <= kept * r['genes'] - max(kept, r['genes'])
            and (
                acc not in EXTRA
                or (
                    r['mapped_features'] == r['genes']
                    and not r['all_missing_genes']
                    and not r['missing_cells']
                )
            )
            and (not r['unsupported_ids'] or acc == 'GSE211368'),
            'Invalid extension feature counts',
        )
    contributing = len(SOURCES) - len(HELD)
    freq = stats['genes_by_number_of_series']
    require(
        set(stats) == {'series', 'samples', 'union_genes', 'shared_genes', 'genes_by_number_of_series'}
        and all(type(v) is int and v >= 0 for k, v in stats.items() if k != 'genes_by_number_of_series')
        and all(
            k in {str(i) for i in range(1, contributing + 1)} and type(v) is int and v > 0
            for k, v in freq.items()
        )
        and stats['series'] == contributing
        and stats['samples'] == sum(r['retained'] for r in audit)
        and stats['shared_genes'] == freq.get(str(contributing), 0)
        and stats['union_genes'] == sum(freq.values())
        and sum(int(k) * v for k, v in freq.items()) == sum(r['genes'] for r in audit)
        and all(stats['shared_genes'] <= r['genes'] <= stats['union_genes'] for r in audit if r['retained']),
        'Extension coverage mismatch',
    )


def check_published(folder=FROZEN):
    manifest(folder)
    audit = h.read_csv(folder / 'series.csv', QC)
    for r in audit:
        for key in QC[4:-2]:
            require(re.fullmatch('0|[1-9][0-9]*', r[key]), 'Invalid aggregate count')
            r[key] = int(r[key])
    stats = json.loads((folder / 'coverage.json').read_text(encoding='utf-8'))
    validate_audit(audit, stats)
    return audit, stats


def assemble(raw, output):
    require(not output.exists(), 'Destination must be a new private directory')
    current = catalog()
    expected = check_published()
    summary, edges = links(current, expected[0])
    require(
        all(
            not r['retained'] or (r['record_check'] == 'supported' and r['group_check'] == 'same pathway')
            for r in summary
        ),
        'Reassess the affected series before rebuilding measurements',
    )
    obs, keys, audit, frames, human = collate(raw)
    genes, stats = h.coverage(frames)
    validate_audit(audit, stats)
    require((audit, stats) == expected, 'Results differ from the published extension')
    require(
        [r['sample_key'] for r in keys] == [r['sample_key'] for r in obs]
        and len({r['source_sample'] for r in keys}) == len(obs),
        'Incorrect extension crosswalk',
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory) / 'provisional'
        work.mkdir(mode=0o700)
        for f in ('files.csv', 'series.csv', 'coverage.json'):
            shutil.copyfile(FROZEN / f, work / f)
        for name, fields, rows in (
            ('samples', h.SAMPLES, obs),
            ('source_map', KEYS, keys),
            ('host-extension', PUBLIC, summary),
            ('host-extension-links', EDGES, edges),
        ):
            (work / (name + '.csv')).write_text(as_csv(fields, rows), encoding='utf-8')
        path = work / 'POLIS-host-extension.h5ad'
        print('Writing and verifying the local extension', flush=True)
        for action in (h.write_matrix, h.verify_matrix):
            action(path, obs, frames, human, genes, manifest_path=FROZEN / 'files.csv')
        (work / 'edition.txt').write_text(current['snapshot']['version'] + '\n', encoding='utf-8')
        (work / 'README.txt').write_text(
            'POLIS additional vaccine series\n\nPrivate host measurements. Keep all sample rows and source links private. '
            'Read docs/host-extension.md before use. Check rights separately for each source. '
            'These extra series have no six-domain assessment of study linkage. '
            'A citation, matching title or registration does not prove shared participants. '
            'No report identity is imputed in samples.csv. Multiple records can refer to the same trial. '
            'Group codes and days are scoped to each series. Do not combine scales, infer zero from missing values '
            'or sum sample or label totals as a count of people. Use sample_key to join rows locally. '
            'The strict flag requires a source reference and two distinct later visits in that series. '
            'It measures visit coverage alone. Refer to series.csv for exclusions and mapping loss.\n',
            encoding='utf-8',
        )
        (work / 'SHA256SUMS').write_text(
            ''.join(f'{h.digest(p)}  {p.name}\n' for p in sorted(work.iterdir())), encoding='utf-8'
        )
        for p in work.iterdir():
            p.chmod(0o600)
        require(not output.exists(), 'Refusing to replace an existing directory')
        work.rename(output)
    print(f'Checked {len(obs):,} rows from {len(frames)} additional series in {output}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--raw', type=Path)
    parser.add_argument('--fetch', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.check:
        require(not any((args.raw, args.fetch, args.out)), 'Use --check alone')
        check_published()
        print('Verified additional host data inventory and aggregate checks')
        return
    if not (args.raw and (args.fetch or args.out)):
        parser.error('Supply --raw with --out and/or --fetch')
    os.umask(0o077)
    raw = private(args.raw)
    if args.fetch:
        h.acquire(raw, files=manifest())
    if args.out:
        assemble(raw, private(args.out))


PUBLIC = (
    *QC,
    'url',
    'record_check',
    'group_check',
    'cited_pmids',
    'supported_citations',
    'report_names_accession',
    'other_record_links',
    'terms_url',
    'reuse',
)
EDGES = (
    'accession',
    'url',
    'target_type',
    'target_id',
    'target_url',
    'target_ids',
    'target_check',
    'group_check',
    'citation',
    'accession_in_report',
    'shared_accessions',
    'shared_registrations',
    'title_match',
)


def decision(row):
    if not row:
        return 'outside full review'
    if row['active'] != 'yes':
        return 'earlier decision withdrawn'
    return row['confirmation'] or row['eligibility_check'] or row['outcome']


def links(d, audit):
    """Directed bibliography and explicit cross-references. Never promote a title to a trial link."""
    import screening as screen

    import denominators as n

    earlier = {r['accession'] for r in d['host_sources']}
    selected = {
        r['identifier']
        for r in d['denominators']
        if r['database'] == 'GEO DataSets'
        and r['selection'] == n.PRIMARY
        and r['pathway'] == 'vaccine'
        and r['identifier'] not in earlier
    }
    require(selected == set(SOURCES), 'Reconcile the extension against the original comparison')
    primary = {screen.record_key(r): r for r in d['assessments']}
    lookup = screen.candidates(d)
    summaries, edges = [], []
    for r in audit:
        acc = r['accession']
        key = ('GEO DataSets', acc)
        entry = primary[key]
        require(entry['study_ids'] == [r['polis_id']], 'Recheck provisional record addresses')
        cited = entry['cites_publications']
        selected = {('PubMed', pmid) for pmid in cited}
        titles = {}

        def title(row):
            return row['short_title'].strip().rstrip('.').casefold()

        if acc == 'GSE274606':
            other = ('PubMed', '37665976')
            require(title(entry) == title(primary[other]) and '…' not in title(entry), 'Title lead changed')
            titles[other] = 'matching title'
        if acc == 'GSE211368':
            other = ('GEO DataSets', 'GSE211560')
            require(
                title(primary[other]).startswith(title(entry) + ' (') and '…' not in title(entry),
                'Companion title changed',
            )
            titles[other] = 'title with suffix'
        selected.update(titles)

        def tokens(row, field):
            return (
                set(row[field].split('|'))
                if row.get('retained_fields') == 'yes' and row.get(field)
                else set()
            )

        references = {}
        for other, rel in primary.items():
            if other == key:
                continue
            common = tokens(entry, 'accessions') & tokens(rel, 'accessions')
            trials = tokens(entry, 'registrations') & tokens(rel, 'registrations')
            if common or trials:
                references[other] = (sorted(common), sorted(trials))
                selected.add(other)
        supported, named, others = [], [], []
        for other in sorted(selected):
            rel = primary.get(other, {})
            db, ident = other
            cites = db == 'PubMed' and ident in cited
            names = db == 'PubMed' and acc in tokens(rel, 'accessions')
            if cites and rel.get('confirmed_fields') == 'yes':
                supported.append(ident)
            if names:
                named.append(ident)
            if not cites:
                others.append(ident)
            common, trials = references.get(other, ([], []))
            edges.append(
                dict(
                    accession=acc,
                    url=entry['url'],
                    target_type=db,
                    target_id=ident,
                    target_url=lookup[other]['url'],
                    target_ids=rel.get('study_ids', []),
                    target_check=decision(rel),
                    group_check=rel.get('group_check', ''),
                    citation='yes' if cites else 'no',
                    accession_in_report=(
                        'yes'
                        if names
                        else ('no retained match' if rel.get('retained_fields') == 'yes' else 'not assessed')
                    )
                    if db == 'PubMed'
                    else '',
                    shared_accessions=common,
                    shared_registrations=trials,
                    title_match=titles.get(other, ''),
                )
            )
        summaries.append(
            dict(
                **r,
                url=entry['url'],
                record_check=decision(entry),
                group_check=entry['group_check'],
                cited_pmids=cited,
                supported_citations=supported,
                report_names_accession=named,
                other_record_links=others,
                terms_url='https://www.ncbi.nlm.nih.gov/geo/info/disclaimer.html',
                reuse='Undetermined',
            )
        )
    return summaries, edges


def findings(sources, edges, stats):
    from render import GENERATED, fmt, table

    def total(k):
        return sum(r[k] for r in sources)

    citations = [r for r in edges if r['citation'] == 'yes']
    named = [r for r in citations if r['accession_in_report'] == 'yes']
    return (
        '\n\n'.join(
            [
                GENERATED + '# Additional public vaccine series',
                '[Series table](host-extension.csv) · [Citation and identifier checks](host-extension-links.csv) · '
                '[Source files](../data/review/history/2026-12-26.16/host-extension/files.csv) · '
                '[Reproduce this comparison](../docs/host-extension.md) · [First collation](host-sources.md)',
                f'**{fmt(total("retained"))} sample rows in {stats["series"]} additional series** have a documented label, at least '
                'two distinct visits and a unique match to a measurement column. These rows are in a separate local file. '
                'They have no completed six-domain study pairing appraisal. Each POLIS ID here addresses the deposit record alone.',
                f'Of {fmt(total("sheet_rows"))} sample annotations, {fmt(total("held"))} belong to series on hold. '
                f'Another {total("no_repeat")} lack a repeat visit. {fmt(total("strict_samples"))} rows belong to labels with a reference and two '
                'distinct later visits. This includes their earlier screening and extra visits. No total in this table counts distinct people.',
                table(
                    [
                        'Public series',
                        'Record',
                        'Listed',
                        'Held',
                        'Single visit',
                        'Kept',
                        'Labels',
                        'Rows from qualifying labels',
                        'Gene IDs',
                    ],
                    [
                        [f'[{r["accession"]}]({r["url"]})', r['polis_id']]
                        + [
                            fmt(r[k])
                            for k in (
                                'sheet_rows',
                                'held',
                                'no_repeat',
                                'retained',
                                'labels',
                                'strict_samples',
                                'genes',
                            )
                        ]
                        for r in sources
                    ],
                ),
                f'The union contains {fmt(stats["union_genes"])} human gene identifiers, including {fmt(stats["shared_genes"])} '
                'present in all contributing series. Counts, processed array signals and normalized values keep their original scales. '
                'No missing observation was set to zero. The source files and participant-level values stay outside the repository.',
                '## What is known about each release?',
                table(
                    ['Series', 'Later population check', 'Linkage rule or reason for holding the series'],
                    [[r['accession'], r['group_check'] or 'outside check', r['note']] for r in sources],
                ),
                '## Which papers can a reader check?',
                f'The captured GEO citations link these records to {len({r["target_id"] for r in citations})} papers through '
                f'{len(citations)} references. In {len(named)} references the earlier retained report fields also name the accession. '
                f'Of those, {sum(r["target_check"] == "supported" for r in named)} papers passed the separate eligibility comparison. '
                'A reference or shared identifier alone cannot show which measurement corresponds to which report.',
                table(
                    [
                        'Series',
                        'Cited papers',
                        'Eligibility supported in paper',
                        'Accession named in retained paper fields',
                    ],
                    [
                        [r['accession']]
                        + [
                            ', '.join(f'[{v}](https://pubmed.ncbi.nlm.nih.gov/{v}/)' for v in r[k]) or '—'
                            for k in ('cited_pmids', 'supported_citations', 'report_names_accession')
                        ]
                        for r in sources
                    ],
                ),
                'An independent AI reviewer flagged two additional title leads. GSE274606 matches the title of '
                '[PMID 37665976](https://pubmed.ncbi.nlm.nih.gov/37665976/) apart from punctuation. '
                'GSE211560 adds a suffix to the title of GSE211368. Keep both leads separate from the GEO citation list. '
                'Do not transfer a registration, study address or count across those links.',
                'The two phases GSE120717 and GSE120718 share a series family and a cited report. GSE107990 has two supported '
                'papers naming the same accession and registration. The paper linked to GSE165904 covers two trials. '
                'The [link table](host-extension-links.csv) preserves the direction and basis for each comparison. '
                'The file makes no assignment to a specific trial arm or person across series.',
            ]
        )
        + '\n'
    )


def products(d):
    if 'host_extension' not in d:
        return {}
    sources, edges = d['host_extension'], d['extension_links']
    return {
        'catalog/host-extension.csv': as_csv(PUBLIC, sources),
        'catalog/host-extension-links.csv': as_csv(EDGES, edges),
        'catalog/host-extension.md': findings(sources, edges, d['extension_coverage']),
    }


if __name__ == '__main__':
    main()
