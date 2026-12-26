#!/usr/bin/env python3
"""Collect the two checked host files on one index, retaining source units and checks.

All observation rows and source mappings stay private. The offline public build
checks only the aggregate dimensions, coverage and selection counts.
"""

import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
import csv
import json
import math
import os
from pathlib import Path
import re
import tempfile

from catalog import DATA, catalog, indexed, require
import confirmation
import host_data as host
import host_extension as extra
import host_inventory as inventory
import host_links
from materials import private
from screening import as_csv

BASE = DATA / 'review/history/2026-12-26.23/collection'
FILES = ('POLIS-host.h5ad', 'POLIS-host-extension.h5ad')
COMBINED = 'POLIS.h5ad'
STATUS = 'not assessed'
FLAG_NAMES = ('paired_support', 'six_domains')
EXTRA_FIELDS = (
    'source_file',
    'exposure_group',
    'evidence_link',
    'deposit_review',
    'named_report_review',
    *FLAG_NAMES,
    'deposit_phase_check',
    'report_phase_check',
    'analysis_permission',
    'redistribution_permission',
)
FIELDS = (*host.SAMPLES, *EXTRA_FIELDS)
INPUTS = ('edition.txt', 'samples.csv', 'source_map.csv', 'files.csv', 'series.csv', 'coverage.json')
COMPONENTS = (
    (
        'README.md',
        'selection.csv',
        'confirm-selection.csv',
        'host-confirmation.csv',
        'host-appraisals.csv',
        'host-fields.csv',
        'host-sources.csv',
    ),
    ('README.txt', 'host-extension.csv', 'host-extension-links.csv'),
)
OUTPUTS = (COMBINED, 'README.md', 'samples.csv', 'sources.csv', 'coverage.json', 'provenance.json')
SOURCE_MAP = ('sample_key', 'source_sample', 'local_label', 'value_column')
USE = (
    'Local archive of human host measurements. Keep individual observations private. '
    'Source scales and time origins differ. Labels apply only within accession. '
    'The same participant can contribute to more than one source. '
    'A coverage flag does not authorize analysis or redistribution.'
)


def verify_folder(folder, required):
    """Check exact coverage and reject unsafe or repeated relative file names."""
    require(folder.is_dir() and not folder.is_symlink(), 'Expected a local directory')
    entries = list(folder.iterdir())
    require(all(p.is_file() and not p.is_symlink() for p in entries), 'Unexpected directory or file link')
    if os.name == 'posix':
        require(
            all(not (p.stat().st_mode & 0o077) for p in [folder, *entries]),
            'Use owner-only permissions for local files',
        )
    listed = {}
    for line in (folder / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        value, sep, name = line.partition('  ')
        require(
            re.fullmatch('[a-f0-9]{64}', value)
            and sep
            and re.fullmatch('[a-zA-Z0-9_][a-zA-Z0-9_.-]+', name)
            and name not in listed
            and name != 'SHA256SUMS',
            'Invalid local manifest entry',
        )
        listed[name] = value
    require(
        set(required) == listed.keys() and {p.name for p in entries} == set(listed) | {'SHA256SUMS'},
        'Missing or extra files in local build',
    )
    for name, value in listed.items():
        require(host.digest(folder / name) == value, 'Changed local file ' + name)
    return listed


def typed_records(path):
    with path.open(encoding='utf-8', newline='') as f:
        stream = csv.DictReader(f)
        require(tuple(stream.fieldnames or ()) == host.SAMPLES, 'Incompatible local sample columns')
        records = list(stream)
    order = Counter()
    for row in records:
        require(None not in row and all(x is not None for x in row.values()), 'Malformed local sample row')
        for field in ('strict', 'replicate', 'reference_visit'):
            require(row[field] in ('True', 'False'), 'Invalid local flag')
            row[field] = row[field] == 'True'
        try:
            row['nominal_hours'] = float(row['nominal_hours']) if row['nominal_hours'] else None
        except ValueError:
            raise ValueError('Invalid sample time') from None
        require(row['nominal_hours'] is None or math.isfinite(row['nominal_hours']), 'Invalid sample time')
        acc = row['accession']
        order[acc] += 1
        require(
            acc
            and row['sample_key'] == f'{acc}:S{order[acc]:05d}'
            and re.fullmatch(re.escape(acc) + r':L(?!0000)[0-9]{4}', row['label_key'])
            and re.fullmatch(r'(?:G(?!00)[0-9]{2})?', row['group_code'])
            and all(row[k].strip() for k in ('catalog_links', 'visit', 'specimen', 'reference_event')),
            'Incorrect sample order, label, group or visit metadata',
        )
    return records


def same_index(source, records):
    import pandas as pd

    expected = pd.DataFrame(records).set_index('sample_key')
    require(
        list(source.obs) == list(expected) and source.obs_names.equals(expected.index),
        'Changed sample order or columns',
    )
    for field in expected:
        try:
            pd.testing.assert_series_equal(
                source.obs[field].astype(object),
                expected[field].astype(object),
                check_index_type=False,
                check_exact=True,
            )
        except AssertionError:
            raise ValueError('Sample metadata mismatch in ' + field) from None


def verify_map(samples, mapping):
    """Check the private correspondence without copying any submitted identifiers."""
    require(len(samples) == len(mapping) and bool(samples), 'Private map has the wrong number of records')
    seen = {key: set() for key in ('source_sample', 'value_column')}
    pairs = set()
    for r, other in zip(samples, mapping, strict=True):
        require(
            r['sample_key'] == other['sample_key'] and all(other[k] for k in SOURCE_MAP),
            'Private sample crosswalk and sample order differ',
        )
        for field, used in seen.items():
            key = (r['accession'], other[field])
            require(key not in used, 'Duplicate source column or sample')
            used.add(key)
        pairs.add((r['accession'], r['label_key'], (r['catalog_links'], other['local_label'])))
    require(
        len(pairs) == len({(a, b) for a, b, _ in pairs}) == len({(a, c) for a, _, c in pairs}),
        'Local labels have an inconsistent crosswalk',
    )


def visit_hour(label):
    try:
        return host.nominal_hours(label)
    except ValueError:
        raise ValueError('Unrecognized private visit label') from None


def verify_visits(samples, qc, supplementary):
    # Recompute label and visit checks within accession. Only a repeated label and
    # specimen in the first component can have replicate rows for a visit.
    by_series = defaultdict(list)
    for r in samples:
        by_series[r['accession']].append(r)
    require(set(by_series) == {r['accession'] for r in qc if int(r['retained'])}, 'Wrong series inventory')
    for entry in qc:
        rows = by_series[entry['accession']]
        if not rows:
            continue
        visits = defaultdict(list)
        groups = defaultdict(set)
        for r in rows:
            visits[r['label_key'], r['specimen']].append(r)
            groups[r['label_key']].add((r['catalog_links'], r['group_code']))
        require(all(len(v) == 1 for v in groups.values()), 'Study or group changes within a local label')
        counts = dict(
            retained=len(rows),
            labels=len(groups),
            strict_samples=sum(r['strict'] for r in rows),
            strict_labels=len({r['label_key'] for r in rows if r['strict']}),
        )
        counts['distinct_visits' if supplementary else 'label_visits'] = len(
            {(r['label_key'], r['visit']) for r in rows}
        )
        if not supplementary:
            counts['replicate_excess'] = len(rows) - len(
                {(r['label_key'], r['specimen'], r['visit']) for r in rows}
            )
        require(all(int(entry[k]) == v for k, v in counts.items()), 'Visit and label counts differ')
        for group in visits.values():
            labels = Counter(r['visit'] for r in group)
            base = {r['visit'] for r in group if r['reference_visit']}
            require(
                len(labels) >= 2 and all(r['reference_visit'] == (r['visit'] in base) for r in group),
                'Unreconciled visit',
            )
            if supplementary:
                times = [r['nominal_hours'] if r['nominal_hours'] is not None else r['visit'] for r in group]
                require(
                    len(times) == len(set(times)) and len(labels) == len(group),
                    'Repeated supplementary visit',
                )
                strict = (
                    len(base) == 1
                    and sum(r['nominal_hours'] is not None and r['nominal_hours'] > 0 for r in group) >= 2
                )
            else:
                require(
                    all(visit_hour(r['visit']) == r['nominal_hours'] for r in group),
                    'Numeric visit time differs',
                )
                strict = bool(base) and len(labels.keys() - base) >= 2 and len(labels) == len(group)
            require(
                all(r['replicate'] == (labels[r['visit']] > 1) and r['strict'] == strict for r in group),
                'Visit rule or replicate differs',
            )


def check_references(samples, supplementary):
    """Compare reference indicators with the recorded visit rules in the two builds."""
    rules = {} if supplementary else indexed(host.read_table(DATA / 'review/sample_sheets.csv'), 'accession')
    for row in samples:
        acc = row['accession']
        visit = row['visit']
        if not supplementary:
            require(acc in rules, 'Unknown series')
            ref = set(rules[acc]['reference'].split('|'))
            require(visit in ref.union(rules[acc]['follow_up'].split('|')), 'Unknown visit')
            expected = visit in ref
            event = host.SPECS[acc][-1]
        else:
            require(acc in extra.SOURCES, 'Unknown supplementary series')
            event = extra.SOURCES[acc][-1]
            if acc == 'GSE211368':
                expected = False
                hour = None
                require(re.fullmatch(r'V[1-5]', visit), 'Unknown visit')
            elif acc == 'GSE223316':
                expected = visit.startswith('Baseline')
                hour = None if expected else visit_hour(visit.split()[0])
            else:
                hour = visit_hour(visit.lower().removesuffix(' (screening)'))
                expected = visit == 'D-4' if acc == 'GSE117580' else hour == 0
            require(row['nominal_hours'] == hour, 'Numeric visit time differs')
        require(
            row['reference_event'] == event and row['reference_visit'] == expected,
            'Reference event or visit differs',
        )


def source_info(folder, slot, edition):
    need = [*INPUTS, FILES[slot], *COMPONENTS[slot]]
    stored = verify_folder(folder, need)
    require((folder / 'edition.txt').read_text(encoding='utf-8') == edition + '\n', 'Input edition differs')
    ref = (host.FROZEN, extra.FROZEN)[slot]
    for name in ('series.csv', 'coverage.json', 'files.csv'):
        require(
            stored[name] == host.digest(ref / name), 'Local source differs from the public aggregate ' + name
        )
    samples = typed_records(folder / 'samples.csv')
    verify_map(samples, host.read_csv(folder / 'source_map.csv', SOURCE_MAP))
    verify_visits(samples, host.read_csv(ref / 'series.csv', (host, extra)[slot].QC), bool(slot))
    check_references(samples, bool(slot))
    return samples, stored[FILES[slot]]


def check_structure(obj):
    import numpy as np

    require(
        obj.raw is None
        and not any((obj.layers, obj.obsm, obj.obsp, obj.varp))
        and set(obj.varm) == {'measured'}
        and obj.X.dtype == np.float64
        and obj.obs_names.name == 'sample_key'
        and obj.var_names.name == 'GeneID',
        'Unexpected matrix structure or precision',
    )


def source_axis(objects, expected):
    """Build the union by human Gene ID and require equality for overlapping annotations."""
    import numpy as np
    import pandas as pd

    names = {}
    axes = []
    for obj in objects:
        check_structure(obj)
        require(
            obj.var_names.is_unique and obj.obs_names.is_unique and list(obj.var) == ['symbol'],
            'Nonunique matrix index or unexpected annotation',
        )
        mask = obj.varm['measured']
        require(
            mask.index.equals(obj.var_names)
            and not mask.columns.duplicated().any()
            and set(obj.obs.accession) == set(mask.columns)
            and not set(axes).intersection(mask.columns)
            and mask.to_numpy().dtype == np.bool_,
            'Invalid source feature mask or repeated series',
        )
        require(mask.any(axis=1).all(), 'Gene with no source')
        for acc, count in mask.sum().items():
            require(acc in expected and expected[acc]['genes'] == int(count), 'Wrong source feature count')
        axes.extend(mask.columns)
        for gene, symbol in zip(obj.var_names, obj.var.symbol, strict=True):
            require(
                re.fullmatch('[1-9][0-9]*', gene)
                and isinstance(symbol, str)
                and symbol.strip()
                and names.setdefault(gene, symbol) == symbol,
                'Changed Gene ID or symbol',
            )
    require(set(axes) == set(expected), 'Unexpected gene coverage')
    names_sorted = sorted(names, key=int)
    var = pd.DataFrame(
        {'symbol': [names[g] for g in names_sorted]}, index=pd.Index(names_sorted, name='GeneID')
    )
    measured = pd.concat(
        [obj.varm['measured'].reindex(var.index, fill_value=False) for obj in objects], axis=1
    )
    require(measured.to_numpy().dtype == np.bool_, 'Non-boolean coverage indicator')
    return var, measured


def metadata(inputs, folders, d, phases):
    """Recompute selection from the reviewed edition and keep unassessed values distinct."""
    active = {r['accession']: r for r in d['host_inventory'] if r['retained']}
    for folder, products in zip(folders, (host_links.products(d), extra.products(d)), strict=True):
        for filename, body in products.items():
            if filename.endswith('.csv'):
                require(
                    (folder / Path(filename).name).read_bytes() == body.encode(),
                    'Changed local source checks',
                )
    selected = host_links.sample_flags(inputs[0], d['host_sources'])
    confirmed = confirmation.sample_flags(selected, d['host_confirmation'])
    for filename, columns, records in (
        ('selection.csv', host_links.LOCAL, selected),
        ('confirm-selection.csv', confirmation.LOCAL, confirmed),
        ('host-confirmation.csv', confirmation.HOST, d['host_confirmation']),
    ):
        require(
            (folders[0] / filename).read_bytes() == as_csv(columns, records).encode(),
            'Changed local review comparison ' + filename,
        )
    status = indexed(confirmed, 'sample_key')
    result = []
    phase_by_key = {(x['database'], x['identifier']): x['conservative'] for x in phases if x['conservative']}
    for slot, obs in enumerate(inputs):
        for r in obs:
            acc = r['accession']
            entry = active[acc]
            where = (inventory.FIRST, inventory.EXTRA)[slot]
            require(
                entry['local_file'] == where
                and entry['assay_units'] == r['assay_units']
                and entry['named_report'] == r['report_pmid'],
                'Local file or measurement scale differs',
            )
            if slot:
                require(
                    entry['study_ids'] == [r['catalog_links']]
                    and not r['report_pmid']
                    and r['pathway'] == 'vaccine',
                    'Unverified identity in supplementary series',
                )
            comp = status.get(r['sample_key'])
            require((comp is None) == bool(slot), 'New sources cannot inherit previous sample checks')
            flags = {
                field: ('yes' if comp[name] else 'no') if comp else STATUS
                for field, name in zip(FLAG_NAMES, ('confirmed', 'complete'), strict=True)
            }
            exposure = {
                'Challenge': 'controlled infection group',
                'Vaccine': 'vaccination group',
                'vaccine': 'vaccination group',
            }[r['pathway']]
            result.append(
                dict(
                    **r,
                    source_file=where,
                    exposure_group=exposure,
                    evidence_link=entry['comparison'],
                    deposit_review=entry['record_check'],
                    named_report_review=entry['report_check'] or STATUS,
                    **flags,
                    deposit_phase_check=phase_by_key.get((entry['database'], acc), STATUS),
                    report_phase_check=phase_by_key.get(('PubMed', r['report_pmid']), STATUS),
                    analysis_permission=entry['analysis'],
                    redistribution_permission=entry['redistribution'],
                )
            )
    require(len(indexed(result, 'sample_key')) == len(result), 'Repeated sample key across files')
    for field, match in (
        ('retained', lambda r: True),
        ('strict_samples', lambda r: r['strict']),
        ('confirmed', lambda r: r['paired_support'] == 'yes'),
        ('complete', lambda r: r['six_domains'] == 'yes'),
    ):
        observed = Counter(r['accession'] for r in result if match(r))
        require(
            all(observed[k] == (v[field] or 0) for k, v in active.items()), 'Sample comparison totals differ'
        )
    return result, active


def missing_by_source():
    return {
        row['accession']: int(row['missing_cells'])
        for ref in (host, extra)
        for row in host.read_csv(ref.FROZEN / 'series.csv', ref.QC)
        if int(row['retained'])
    }


def joint_histogram(records, measured):
    """Cross-tabulate counts of series with the gene in each component file."""
    split = {r['accession']: r['source_file'] for r in records}
    counts = [
        measured[[acc for acc in measured if split[acc] == part]].sum(axis=1)
        for part in (inventory.FIRST, inventory.EXTRA)
    ]
    return {f'{i}+{j}': n for (i, j), n in sorted(Counter(zip(*counts, strict=True)).items())}


def coverage(records, measured):
    frequency = Counter(map(int, measured.sum(axis=1)))
    source_missing = missing_by_source()
    samples = Counter(r['accession'] for r in records)
    available = sum(int(measured[k].sum()) * n for k, n in samples.items())
    missing = sum(source_missing.values())
    return dict(
        series=len(measured.columns),
        samples=len(records),
        union_genes=len(measured),
        shared_genes=frequency[len(measured.columns)],
        genes_by_number_of_series={str(k): v for k, v in sorted(frequency.items())},
        genes_by_component_counts=joint_histogram(records, measured),
        rows_by_source_file=dict(sorted(Counter(r['source_file'] for r in records).items())),
        rows_by_group=dict(sorted(Counter(r['exposure_group'] for r in records).items())),
        no_numeric_time=sum(r['nominal_hours'] is None for r in records),
        unaligned_by_series=dict(
            sorted(Counter(r['accession'] for r in records if r['nominal_hours'] is None).items())
        ),
        structural_absences=len(records) * len(measured) - available,
        missing_in_source=missing,
        recorded_cells=available - missing,
        cells=len(records) * len(measured),
        paired_support=sum(r['paired_support'] == 'yes' for r in records),
        paired_not_assessed=sum(r['paired_support'] == STATUS for r in records),
        six_domains=sum(r['six_domains'] == 'yes' for r in records),
        paired_and_both_infection_records=sum(
            r['paired_support'] == r['report_phase_check'] == r['deposit_phase_check'] == 'yes'
            for r in records
        ),
    )


def write(path, objects, records, var, measured, details):
    """Copy blocks into an on-disk buffer. No feature imputation, rescaling or subject linkage."""
    import anndata as ad
    import numpy as np
    import pandas as pd

    obs = pd.DataFrame(records).set_index('sample_key')
    with tempfile.TemporaryFile(dir=path.parent) as temp:
        values = np.memmap(temp, mode='w+', shape=(len(obs), len(var)), dtype=np.float64)
        offset = 0
        for obj in objects:
            cols = var.index.get_indexer(obj.var_names)
            require((cols >= 0).all() and obj.X.dtype == np.float64, 'Incompatible input matrix')
            for j in range(0, obj.n_obs, 48):
                chunk = obj.X[j : j + 48]
                block = values[offset : offset + len(chunk)]
                block[:] = np.nan
                block[:, cols] = chunk
                offset += len(chunk)
        require(offset == len(obs), 'Unexpected number of samples')
        matrix = ad.AnnData(np.asarray(values), obs=obs, var=var)
        matrix.varm['measured'] = measured
        matrix.uns.update(details)
        ad.settings.allow_write_nullable_strings = True
        matrix.write_h5ad(path, compression='gzip')
        del matrix, block, values


def check(path, objects, records, var, measured, details):
    """Read back every matrix cell, verifying both native values and structural absences."""
    import anndata as ad
    import numpy as np
    import pandas as pd

    combined = ad.read_h5ad(path, backed='r')
    try:
        same_index(combined, records)
        check_structure(combined)
        require(combined.uns == details and combined.X.dtype == np.float64, 'Changed provenance or precision')
        pd.testing.assert_frame_equal(combined.var, var, check_dtype=False, check_index_type=False)
        pd.testing.assert_frame_equal(combined.varm['measured'], measured, check_index_type=False)
        current = 0
        gaps = Counter()
        observed = {acc: np.zeros(len(measured), dtype=bool) for acc in measured}
        for source in objects:
            take = combined.var_names.get_indexer(source.var_names)
            outside = ~combined.var_names.isin(source.var_names)
            require(
                (take >= 0).all() and len(take) + int(outside.sum()) == combined.n_vars,
                'Inconsistent feature mapping',
            )
            for j in range(0, source.n_obs, 48):
                actual = source.X[j : j + 48]
                rows = combined.X[current : current + len(actual)]
                require(
                    combined.obs_names[current : current + len(actual)].equals(source.obs_names[j : j + 48])
                    and np.isfinite(actual[~np.isnan(actual)]).all()
                    and np.array_equal(rows[:, take], actual, equal_nan=True)
                    and np.isnan(rows[:, outside]).all(),
                    'Measurement or missingness changed',
                )
                for acc in set(source.obs.accession.iloc[j : j + len(actual)]):
                    local = source.obs.accession.iloc[j : j + len(actual)].eq(acc).to_numpy()
                    mask = measured[acc].to_numpy()
                    seen = ~np.isnan(rows[local])
                    require(seen.any(axis=1).all(), 'Empty sample row')
                    observed[acc] |= seen.any(axis=0)
                    gaps[acc] += int(np.isnan(rows[local][:, mask]).sum())
                    require(np.isnan(rows[local][:, ~mask]).all(), 'Value outside measured feature coverage')
                current += len(actual)
        require(current == combined.n_obs, 'Incorrect collection length')
        require(
            all(np.array_equal(flags, measured[acc].to_numpy()) for acc, flags in observed.items()),
            'Feature marked present without an observed value',
        )
        return dict(gaps)
    finally:
        combined.file.close()


def validate_overlap(counts, total):
    """Recover the histograms of the two files and the union without gene-level data."""
    first, other = [
        json.loads((ref.FROZEN / 'coverage.json').read_text(encoding='utf-8')) for ref in (host, extra)
    ]
    margins = [Counter(), Counter(), Counter()]
    for code, number in counts.items():
        require(
            isinstance(code, str) and re.fullmatch(r'(?:0|[1-9][0-9]?)\+(?:0|[1-9][0-9]?)', code),
            'Invalid component bin',
        )
        i, j = map(int, code.split('+'))
        require(i + j > 0 and i <= first['series'] and j <= other['series'], 'Impossible component bin')
        for margin, k in zip(margins, (i, j, i + j), strict=True):
            if k:
                margin[str(k)] += number
    require(
        margins == [first['genes_by_number_of_series'], other['genes_by_number_of_series'], total],
        'Component gene coverage disagrees with the joint histogram',
    )


def evidence_counts(d, phases):
    """Recalculate evidence when a decision changes. Only technical data are frozen."""
    sources = [r for r in d['host_inventory'] if r['retained']]
    approved = {(r['database'], r['identifier']) for r in phases if r['conservative'] == 'yes'}
    return dict(
        paired_support=sum(r['confirmed'] or 0 for r in sources),
        paired_not_assessed=sum(r['retained'] for r in sources if r['local_file'] == inventory.EXTRA),
        six_domains=sum(r['complete'] or 0 for r in sources),
        paired_and_both_infection_records=sum(
            r['confirmed'] or 0
            for r in sources
            if (r['database'], r['accession']) in approved and ('PubMed', r['named_report']) in approved
        ),
    )


def validate_coverage(stats, d, phases):
    """Test aggregate conservation without relying on private subject labels."""
    sources = [r for r in d['host_inventory'] if r['retained']]
    assigned = {}
    for name in (inventory.FIRST, inventory.EXTRA):
        assigned[name] = sum(r['retained'] for r in sources if r['local_file'] == name)
    groups = Counter()
    links = indexed(d['host_sources'], 'accession')
    for row in sources:
        infection = (
            row['local_file'] == inventory.FIRST and links[row['accession']]['source_group'] == 'Challenge'
        )
        groups['controlled infection group' if infection else 'vaccination group'] += row['retained']
    count = len(sources)
    size = sum(assigned.values())
    expected = {
        'series',
        'samples',
        'union_genes',
        'shared_genes',
        'genes_by_number_of_series',
        'genes_by_component_counts',
        'rows_by_source_file',
        'rows_by_group',
        'no_numeric_time',
        'unaligned_by_series',
        'structural_absences',
        'missing_in_source',
        'recorded_cells',
        'cells',
        'paired_support',
        'paired_not_assessed',
        'six_domains',
        'paired_and_both_infection_records',
    }
    nested = {
        'genes_by_component_counts',
        'rows_by_source_file',
        'rows_by_group',
        'genes_by_number_of_series',
        'unaligned_by_series',
    }
    require(
        set(stats) == expected
        and all(type(stats[k]) is int and stats[k] >= 0 for k in expected - nested)
        and all(
            isinstance(stats[k], dict) and all(type(n) is int and n > 0 for n in stats[k].values())
            for k in nested
        ),
        'Unrecognized collection fields or invalid count',
    )
    freq = stats['genes_by_number_of_series']
    validate_overlap(stats['genes_by_component_counts'], freq)
    total = {r['accession']: r['retained'] for r in sources}
    late = stats['unaligned_by_series']
    require(
        late.keys() <= total.keys()
        and all(v <= total[k] for k, v in late.items())
        and sum(late.values()) == stats['no_numeric_time'],
        'Unaligned times differ from series',
    )
    expected_cells = sum(r['genes'] * r['retained'] for r in sources)
    missing = missing_by_source()
    require(
        missing.keys() == total.keys()
        and stats['missing_in_source'] == sum(missing.values())
        and stats['recorded_cells'] == expected_cells - stats['missing_in_source']
        and stats['structural_absences'] == stats['cells'] - expected_cells,
        'Source missingness mismatch',
    )
    require(
        stats['rows_by_source_file'] == assigned
        and stats['rows_by_group'] == groups
        and stats['samples'] == size
        and stats['series'] == count
        and type(stats['no_numeric_time']) is int
        and 0 <= stats['no_numeric_time'] <= size,
        'Local collection size differs',
    )
    require(
        all(
            type(v) is int and v > 0 and k.isdecimal() and str(int(k)) == k and 0 < int(k) <= count
            for k, v in freq.items()
        )
        and sum(freq.values()) == stats['union_genes']
        and sum(int(k) * v for k, v in freq.items()) == sum(x['genes'] for x in sources)
        and stats['cells'] == stats['union_genes'] * size
        and stats['shared_genes'] == freq.get(str(count), 0)
        and all(stats['shared_genes'] <= x['genes'] <= stats['union_genes'] for x in sources),
        'Feature coverage differs from input series',
    )
    require(
        all(stats[k] == n for k, n in evidence_counts(d, phases).items()),
        'Evidence levels differ from the source tables',
    )


def check_published(d, phases, folder=BASE):
    stats = json.loads((folder / 'coverage.json').read_text(encoding='utf-8'))
    dynamic = evidence_counts(d, phases)
    require(
        isinstance(stats, dict) and not set(dynamic).intersection(stats),
        'Unexpected evidence in technical archive',
    )
    stats.update(dynamic)
    validate_coverage(stats, d, phases)
    return stats


def products(d, phases, stats):
    """Publish only aggregate coverage and evidence attributions by source."""
    phase_by_key = {(r['database'], r['identifier']): r['conservative'] for r in phases if r['conservative']}
    missing = missing_by_source()
    rows = []
    for r in d['host_inventory']:
        n = r['retained']
        if not n:
            continue
        acc = r['accession']
        rows.append(
            dict(
                accession=acc,
                database=r['database'],
                url=r['url'],
                local_file=r['local_file'],
                study_ids=r['study_ids'],
                named_report=r['named_report'],
                assay_units=r['assay_units'],
                samples=n,
                no_numeric_time=stats['unaligned_by_series'].get(acc, 0),
                genes=r['genes'],
                recorded_cells=n * r['genes'] - missing[acc],
                missing_in_source=missing[acc],
                structural_absences=n * (stats['union_genes'] - r['genes']),
                paired_support=r['confirmed'],
                six_domains=r['complete'],
                deposit_phase_check=phase_by_key.get((r['database'], acc), STATUS),
                report_phase_check=phase_by_key.get(('PubMed', r['named_report']), STATUS),
                analysis=r['analysis'],
                redistribution=r['redistribution'],
                terms_url=r['terms_url'],
            )
        )
    require(
        len(rows) == stats['series']
        and all(
            sum(r[k] or 0 for r in rows) == stats[k]
            for k in (
                'samples',
                'no_numeric_time',
                'recorded_cells',
                'missing_in_source',
                'structural_absences',
                'paired_support',
                'six_domains',
            )
        ),
        'Inconsistent source summary',
    )
    return {
        'catalog/host-collection.csv': as_csv(tuple(rows[0]), rows),
        'catalog/host-coverage.json': json.dumps(stats, indent=2) + '\n',
    }


def provenance(edition, checksums, folders):
    return {
        'usage': USE,
        'edition': edition,
        'first_matrix_sha256': checksums[0],
        'supplement_matrix_sha256': checksums[1],
        'first_manifest_sha256': host.digest(folders[0] / 'SHA256SUMS'),
        'supplement_manifest_sha256': host.digest(folders[1] / 'SHA256SUMS'),
        'first_sources_sha256': host.digest(host.FROZEN / 'files.csv'),
        'supplement_sources_sha256': host.digest(extra.FROZEN / 'files.csv'),
    }


def readme(stats):
    return f"""# POLIS local collection

This is a private technical archive of {stats['samples']:,} host sample rows in {stats['series']} series. An observation is a sample. No cross-series person linkage is implied. Keep the two original build directories and their private source maps for verification. Do not publish this file or its sample index.

- `POLIS.h5ad` preserves all original observations and measurement values on the union of {stats['union_genes']:,} human Gene IDs. `varm['measured']` records whether the series provides a measurement for that feature. A NaN is missing or unmeasured. Nothing was filled with zero.
- `samples.csv` follows the file order. Keep `accession`, `sample_key`, `label_key`, specimen, group and visit together. Never join people by a local label across series. `reference_event` and `assay_units` differ across sources. An unreported numeric time is blank.
- `source_file` distinguishes the first file from the vaccine supplement. `strict` records their respective visit rules. The second file lacks a comparison of each sample to a named report. Its two sample comparison fields read `not assessed`.
- `paired_support` counts {stats['paired_support']:,} samples with matching eligibility and source evidence. These decisions can use shared material. `six_domains` also requires evidence on selection and access. The phase fields report whether each source passes the conservative infection criteria as an evidence record. A report classification cannot establish the phase of an individual sample.
- `sources.csv` records coverage and access cautions. `coverage.json` holds the aggregate checks. `provenance.json` gives the edition and input file hashes. `SHA256SUMS` covers the other files in this directory.

See the review's host collection guide, eligibility assessments and original sources. Mixing native units, specimens, reference times or unresolved populations can produce misleading results. The right to access, analyze and redistribute material must be assessed separately.
"""


def assemble(folders, output, d, phases, *, verify=False):
    import anndata as ad

    require(
        len(folders) == 2
        and folders[0] != folders[1]
        and not any(output.is_relative_to(folder) or folder.is_relative_to(output) for folder in folders),
        'Use separate source and collection directories',
    )
    require(output.is_dir() if verify else not output.exists(), 'Check the collection path and mode')
    edition = d['snapshot']['version']
    inputs, hashes = zip(*(source_info(folder, i, edition) for i, folder in enumerate(folders)))
    records, expected = metadata(inputs, folders, d, phases)
    details = provenance(edition, hashes, folders)
    with ExitStack() as stack:
        objects = []
        for folder, filename, ref, obs in zip(
            folders, FILES, (host.FROZEN, extra.FROZEN), inputs, strict=True
        ):
            source = ad.read_h5ad(folder / filename, backed='r')
            stack.callback(source.file.close)
            same_index(source, obs)
            require(
                set(source.uns) == {'source_manifest_sha256', 'usage'}
                and source.uns['source_manifest_sha256'] == host.digest(ref / 'files.csv'),
                'Source manifest mismatch',
            )
            objects.append(source)
        var, measured = source_axis(objects, expected)
        stats = coverage(records, measured)
        require(stats == check_published(d, phases), 'Collection differs from the published coverage')
        sidecars = {
            'samples.csv': as_csv(FIELDS, records),
            'sources.csv': as_csv(inventory.COLUMNS, expected.values()),
            'coverage.json': json.dumps(stats, indent=2) + '\n',
            'provenance.json': json.dumps(details, indent=2) + '\n',
            'README.md': readme(stats),
        }
        if verify:
            verify_folder(output, OUTPUTS)
            for name, body in sidecars.items():
                require(
                    (output / name).read_bytes() == body.encode('utf-8'),
                    'Changed local collection file ' + name,
                )
            require(
                check(output / COMBINED, objects, records, var, measured, details) == missing_by_source(),
                'Source missingness differs from the frozen series',
            )
            return stats
        output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        tmp = stack.enter_context(tempfile.TemporaryDirectory(dir=output.parent))
        work = Path(tmp) / 'collection'
        work.mkdir(mode=0o700)
        print(f'Writing {stats["samples"]:,} observations by {stats["union_genes"]:,} features', flush=True)
        write(work / COMBINED, objects, records, var, measured, details)
        print(f'Reopening {stats["cells"]:,} cells', flush=True)
        require(
            check(work / COMBINED, objects, records, var, measured, details) == missing_by_source(),
            'Source missingness differs from the frozen series',
        )
        for name, body in sidecars.items():
            (work / name).write_text(body, encoding='utf-8')
        names = sorted(work.iterdir())
        sums = ''.join(f'{host.digest(p)}  {p.name}\n' for p in names)
        (work / 'SHA256SUMS').write_text(sums, encoding='utf-8')
        for p in work.iterdir():
            p.chmod(0o600)
        verify_folder(work, OUTPUTS)
        require(not output.exists(), 'Refusing to overwrite a private collection')
        work.rename(output)
    return stats


def main():
    import phases
    import supplementary_review as review

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--verify',
        action='store_true',
        help='Recheck an existing collection against both input builds without writing files',
    )
    parser.add_argument('--check', action='store_true', help='Check the published aggregate counts offline')
    parser.add_argument('--first', type=Path, help='Local folder from host_data.py')
    parser.add_argument('--supplement', type=Path, help='Local folder from host_extension.py')
    parser.add_argument('--out', type=Path, help='New private output directory')
    args = parser.parse_args()
    paths = (args.first, args.supplement, args.out)
    if (args.check and (any(paths) or args.verify)) or (not args.check and not all(paths)):
        parser.error('Use --check alone or supply --first, --supplement and --out')
    os.umask(0o077)
    d = catalog()
    state = review.sources.verify(d, review.screening.reconcile(d)[0])
    decisions, _ = review.published(d, state)
    checked, _ = phases.published(d, state, decisions)
    if args.check:
        check_published(d, checked)
        print('Verified aggregate collection coverage and evidence levels')
        return
    first, second, destination = map(private, paths)
    stats = assemble([first, second], destination, d, checked, verify=args.verify)
    print(
        f'Verified {stats["samples"]:,} sample rows, {stats["series"]} sources and {stats["cells"]:,} matrix entries in {destination}'
    )


if __name__ == '__main__':
    main()
