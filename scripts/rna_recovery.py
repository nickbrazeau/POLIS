"""Recover disputed GSE217770 columns from depositor file links and processed host counts.

Never change the source archive. This module is only for the subsequent RNA analysis copy.
"""

from collections import Counter, defaultdict
import csv
import gzip
from pathlib import Path
import re
import urllib.request

from catalog import DATA, indexed, read_table, require
import host_data as host
import rna_profiles as qc

ACC = 'GSE217770'
# Unordered content identities. The source header supplies all sample and file keys.
COUNT_DIGESTS = frozenset(
    """
4be55218589136bd991b5ac2181b01d242443227cb2b567af7ce8608b5b0a367
8597da36de038ee654824a15ce1e140c1afac68c7e1d9ca6e2f65c1bb0f694e4
c3dc23ffc32e7981dbd4aa4fa72a04f08aae857dafad9df1524ef27aeac8c8a5
b8467e66d6a9875dbe073ee47fe12c72b60b8d123d733576e240648c01ceea34
532d552d13af0a258cc41b71d4f054bd54c8259eb41397b22aa86cc9d9ed1e25
d242b07a12e59ae8134cfef368defb2afc70f614030c65af270df300247ecb38
018d64c496170a6e93c68bde870ac192c24b8e606f6a46780b52b261877581e1
7dfea39598159e50dd86c6cf5d9c5bfa38fee757b55d7153a16ecc129c2923c4
325b77c0bb43188ae7a91fb620826b18d9a746ada9d1296d9356ded2fa3f5e0b
""".split()
)


def submitted_files(path, samples, columns):
    """Resolve every sample through its own file, including the seven shifted title suffixes."""
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        urls = next(
            csv.reader(
                [next(s for s in stream if s.startswith('!Sample_supplementary_file_1\t'))], delimiter='\t'
            )
        )[1:]
    relation = {}
    changed = []
    for sample, url in zip(samples, urls, strict=True):
        sid = sample['accession']
        require(re.fullmatch(r'GSM\d{7}', sid), 'Invalid GEO sample key')
        base = f'ftp://ftp.ncbi.nlm.nih.gov/geo/samples/{sid[:-3]}nnn/{sid}/suppl/{sid}_'
        m = re.fullmatch(re.escape(base) + r'(P\d+-\d+)_processed\.txt\.gz', url)
        require(m and sid not in relation, 'Missing, duplicate or foreign sample file')
        col = m[1]
        title = host.key_from(r'.*\[(P\d+-\d+)\]', sample['title'])
        person, visit = host.normalize_name(title).split('-')
        target, number = host.normalize_name(col).split('-')
        require(person == target, 'Subject portion of column cannot be reconciled')
        if visit != number:
            require(int(visit) + 1 == int(number), 'Unexpected visit offset')
            changed.append((person, int(visit), sid))
        relation[sid] = (col, url.replace('ftp:', 'https:', 1))
    require(
        len(columns) == len(relation) == len(set(columns)) == 371
        and {v[0] for v in relation.values()} == set(columns),
        'Supplement is not bijective',
    )
    require(
        len({p for p, _, _ in changed}) == 1 and sorted(i for _, i, _ in changed) == list(range(1, 8)),
        'Expected one history with seven shifted visit suffixes',
    )
    return relation, {sid for _, _, sid in changed}


def count_vector(path, column, features):
    """Only the count column is used. Do not consume sequences, genotypes or clinical data."""
    import numpy as np
    import pandas as pd

    table = pd.read_csv(path, sep='\t', usecols=[0, 6], index_col=0, comment='#')
    require(
        table.columns.tolist() == [column + '_genome.bam']
        and table.index.is_unique
        and features.is_unique
        and features.isin(table.index).all(),
        'Count feature or file identity mismatch',
    )
    v = table.loc[features].iloc[:, 0].to_numpy(dtype=float)
    require(np.isfinite(v).all() and (v >= 0).all() and (v == np.rint(v)).all(), 'Invalid submitted count')
    return v


def check_shift(anchor, candidate, matrix, control, target):
    """Test a file-proposed correspondence, never infer identities by nearest profile.

    The gene-dependent scale cancels in a ratio to a separate, correctly labelled column.
    Estimate only the two array-wide constants on alternating genes, then demand the
    identity on *every* gene. Independently rule out any other matching matrix column.
    """
    import numpy as np

    require(
        matrix.ndim == 2
        and matrix.shape[0] >= 100
        and matrix.shape[0] == len(anchor) == len(candidate)
        and np.isfinite(matrix).all()
        and control != target,
        'Invalid recovery inputs',
    )
    y = matrix[:, target] - matrix[:, control]
    ratio = np.exp2(y)
    design = np.column_stack([candidate, 1.0 - ratio])
    fit, _, rank, _ = np.linalg.lstsq(design[::2], (ratio * anchor)[::2], rcond=None)
    k, b = fit
    require(rank == 2 and k > 0 and b > 0 and np.isfinite(fit).all(), 'Invalid count scaling')
    implied = matrix[:, control] + np.log2((k * candidate + b) / (anchor + b))
    residual = np.max(np.abs(implied[:, None] - matrix), axis=0)
    require(
        np.flatnonzero(residual < 1e-7).tolist() == [target],
        'Proposed count column not independently supported',
    )
    return float(residual[target])


def verify_counts(samples, frame, links, changed, folder, fetch=False):
    files = []
    # Two undisputed controls, then each disputed visit. No positional matrix matching.
    controls = [s['accession'] for s in samples if s['accession'] not in changed][:2]
    counts = {}
    if fetch:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for sid in [*controls, *sorted(changed)]:
        col, url = links[sid]
        path = folder / Path(url).name
        require(not path.is_symlink(), 'Count file must be local')
        if fetch and not path.exists():
            from hashlib import sha256

            with urllib.request.urlopen(url, timeout=90) as response:
                body = response.read(8_000_000)
            require(sha256(body).hexdigest() in COUNT_DIGESTS, 'Different posted count file')
            with path.open('xb') as stream:
                stream.write(body)
        digest = host.digest(path)
        require(digest in COUNT_DIGESTS, 'Unverified count file')
        counts[sid] = count_vector(path, col, frame.index)
        files.append(
            dict(
                source_sample=sid,
                value_column=col,
                url=url,
                sha256=digest,
                shifted=sid in changed,
                genes=len(frame),
            )
        )
    require({r['sha256'] for r in files} == COUNT_DIGESTS, 'Incomplete count checks')
    mat = frame.to_numpy()
    for r in files:
        sid = r['source_sample']
        errors = [
            check_shift(
                counts[key],
                counts[sid],
                mat,
                frame.columns.get_loc(links[key][0]),
                frame.columns.get_loc(r['value_column']),
            )
            for key in controls
            if key != sid
        ]
        r.update(independent_columns=len(errors), max_abs_residual=max(errors))
    return files


def recover(raw, folder, prior_rows, crosswalk, genes, old_values, *, fetch=False):
    """Rebuild the active-arm subset, preserve prior keys, and repeat the entire series QC."""
    import numpy as np

    samples, frame = host.read_release(raw, ACC)
    require(frame.shape == (11798, 371) and np.isfinite(frame.to_numpy()).all(), 'Changed submitted matrix')
    links, changed = submitted_files(raw / ACC / f'{ACC}_series_matrix.txt.gz', samples, frame.columns)
    checks = verify_counts(samples, frame, links, changed, folder, fetch)
    rule = indexed(read_table(DATA / 'review/sample_sheets.csv'), 'accession')[ACC]
    cols = {sid: c for sid, (c, _) in links.items()}
    records, sources, order, totals = host.select(
        ACC, samples, rule, cols, set(frame.columns), ('P0102',), '36496417', 'vaccination'
    )
    require(
        totals['retained'] == 308 and totals['outside_subset'] == 63 and totals['labels'] == 44,
        'Unexpected rebuilt active-arm scope',
    )
    _, mappings = host.gene_maps(raw / 'platforms', annotations=())
    measured, _ = host.by_gene(frame[order], 'Ensembl', mappings)
    require(
        len(measured) == len(genes) == 11016 and set(measured.index) == set(genes), 'Recovered panel changed'
    )
    values = measured.loc[genes].T.to_numpy()
    old = {crosswalk[r['sample_key']]['source_sample']: (i, r) for i, r in enumerate(prior_rows)}
    require(
        len(old) == len(prior_rows) == 301
        and old.keys().isdisjoint(changed)
        and old.keys() | changed == {s['source_sample'] for s in sources},
        'Unexpected recovery boundary',
    )
    qc_rows = []
    new = []
    for i, (row, source) in enumerate(zip(records, sources, strict=True)):
        sid = source['source_sample']
        row = {k: str(v) if v is not None else '' for k, v in row.items()}
        if sid in old:
            j, locked = old[sid]
            key = locked['sample_key']
            require(
                crosswalk[key]['value_column'] == source['value_column']
                and np.array_equal(old_values[j], values[i])
                and all(locked[k] == row[k] for k in ('label_key', 'visit', 'group_code', 'reference_visit')),
                'An existing visit or value changed during recovery',
            )
        else:
            key = f'{ACC}:R{len(new) + 1:05d}'
            require(key not in crosswalk, 'New key collision')
            source['sample_key'] = key
            new.append((i, source))
        row.update(
            sample_key=key,
            unit=ACC + ' / blood',
            tier='Priority',
            exposure_group='vaccination',
            paired_support='not assessed',
        )
        qc_rows.append(row)
    matching = defaultdict(list)
    stats = qc.diagnostics(values, qc_rows, np.ones(len(genes), dtype=bool), matching)
    qc.mark_flags(matching)
    totals = qc.aggregate(qc_rows, stats)
    require(qc.rules.decide(totals) == 'Priority', 'Series no longer meets longitudinal criteria')
    for sid, row in zip([s['source_sample'] for s in sources], qc_rows, strict=True):
        if sid in old:
            locked = old[sid][1]
            require(
                all(
                    str(row[k]) == locked[k]
                    for k in ('flagged', 'screened_row', 'common_row', 'analysis_role')
                ),
                'Expanded QC changes a frozen classification',
            )
    additions = []
    for i, source in new:
        row = qc_rows[i]
        require(row['screened_row'] and not row['flagged'], 'A recovered visit did not pass')
        row.update(priority_row=True, flag_reasons='')
        additions.append(({k: str(v) for k, v in row.items()}, source, values[i]))
    require(
        len(additions) == 7 and len(Counter(r['label_key'] for r, _, _ in additions)) == 1,
        'Unexpected number of recovered histories',
    )
    return additions, checks
