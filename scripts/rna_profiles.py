"""Recheck processed human expression measurements in the owner-only POLIS archive.

Only the optional replay needs the pinned host environment. It consumes one
expression collection and has no dependency on clinical or outcome records.
"""

import argparse
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import combinations, groupby
import json
import math
import os
from pathlib import Path
import tempfile

from catalog import indexed, require
import host_collection as host
from host_data import digest
from materials import private
import rna_quality as rules
from screening import as_csv


def one(rows, field):
    values = {r[field] for r in rows}
    require(len(values) == 1, 'Mixed values for ' + field)
    return next(iter(values))


def robust_scores(values):
    """An exploratory flag. A change in cell composition can produce the same signal as a quality issue."""
    import numpy as np

    values = np.asarray(values, dtype=float)
    require(len(values) >= 5 and np.all(np.isfinite(values)), 'Small or nonfinite diagnostic set')
    q1, median, q3 = np.percentile(values, [25, 50, 75])
    scale = max(1.4826 * np.median(np.abs(values - median)), (q3 - q1) / 1.349)
    if scale <= 1e-10 * max(1, abs(median)):
        return np.zeros(len(values))
    return (values - median) / scale


def fingerprint(mask, vector):
    """Compare the exact profile in the same full feature space, including the missing pattern."""
    import numpy as np

    v = np.array(vector, dtype='<f8', copy=True)
    v[v == 0] = 0.0
    v[np.isnan(v)] = np.nan
    f = sha256(np.packbits(mask).tobytes())
    f.update(v.tobytes())
    return f.digest()


def similarity(matrix, count_like):
    """Compare ranks to the within-group median profile. Keep only observed entries in each comparison."""
    import numpy as np
    from scipy.stats import rankdata

    n = matrix.shape[0]
    valid = np.isfinite(matrix).sum(axis=0) * 10 >= 9 * n
    if count_like:
        valid &= (matrix > 0).sum(axis=0) * 2 >= n
    core = matrix[:, valid]
    change = np.nanmax(core, axis=0) > np.nanmin(core, axis=0)
    core = core[:, change]
    require(core.shape[1] >= 100, 'Too few common variable features for the profile screen')
    med = np.nanmedian(core, axis=0)

    def rho(row):
        obs = np.isfinite(row)
        require(obs.sum() >= 100, 'Insufficient observed profile for the comparison')
        a, b = rankdata(row[obs]), rankdata(med[obs])
        a -= a.mean()
        b -= b.mean()
        den = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
        require(den > 0, 'Undefined within-group rank comparison')
        return float((a * b).sum()) / den

    return np.asarray([rho(v) for v in core]), core.shape[1]


def diagnostics(x, rows, mask, matching):
    """Record overlapping flags. Constant one references are documented anchors in the two ratio releases."""
    import numpy as np

    acc = one(rows, 'accession')
    counts = acc in rules.COUNTS
    normalized = acc == 'E-MTAB-13038'
    require(
        mask.sum() == x.shape[1] and len(rows) == x.shape[0] and not np.isinf(x).any(), 'Invalid matrix slice'
    )
    if counts or normalized:
        require(np.isfinite(x).all() and (x >= 0).all(), 'Invalid count-like values')
    if counts:
        require(np.equal(x, np.rint(x)).all(), 'Non-integer gene counts')
    observed = np.isfinite(x)
    present = observed.sum(axis=1)
    missing = x.shape[1] - present
    require((present > 0).all(), 'Empty sample')
    low = np.nanmin(x, axis=1)
    high = np.nanmax(x, axis=1)
    ratio = np.array([r['reference_visit'] == 'True' and acc in rules.RELATIVE for r in rows])
    if acc in rules.RELATIVE:
        require(
            ratio.any() and (low[ratio] == 1).all() and (high[ratio] == 1).all() and (low[~ratio] > 0).all(),
            'Reassess baseline-relative scale',
        )
    constant = high == low
    usable = ~(constant | ratio)
    matrix = x[usable]
    require(len(matrix) >= 5, 'Insufficient profiles in a stratum')
    detection = (matrix > 0).sum(axis=1) / matrix.shape[1]
    if counts:
        totals = matrix.sum(axis=1)
        matrix = matrix / totals[:, None] * 1_000_000
        left = np.log2(totals)
        right = detection
    else:
        if normalized:
            matrix = np.log1p(matrix)
        q1, median, q3 = np.nanpercentile(matrix, [25, 50, 75], axis=1)
        left = detection if normalized else median
        right = np.log1p(q3 - q1) if normalized else np.log(np.maximum(q3 - q1, 1e-12))
    rho, comparison_genes = similarity(matrix, counts or normalized)
    z1, z2, z3 = map(robust_scores, (left, right, rho))
    for i, r in enumerate(rows):
        r.update(
            measured=x.shape[1],
            absent=int(missing[i]),
            zero=int((x[i] == 0).sum()),
            normalized_anchor=bool(ratio[i]),
            invalid=bool(constant[i] and not ratio[i]),
            duplicate=False,
            sparse=bool(100 * missing[i] > 5 * x.shape[1] and not ratio[i]),
            level=False,
            spread=False,
            discordant=False,
            correlation='',
            level_score='',
            spread_score='',
            similarity_score='',
            mapped_sum='',
            detected='',
        )
        if not ratio[i]:
            matching[fingerprint(mask, x[i])].append(r)
    for j, i in enumerate(np.flatnonzero(usable)):
        r = rows[i]
        r.update(
            correlation=round(float(rho[j]), 7),
            level=bool(abs(z1[j]) > 4),
            spread=bool(abs(z2[j]) > 4),
            discordant=bool(z3[j] < -4),
            level_score=round(float(z1[j]), 5),
            spread_score=round(float(z2[j]), 5),
            similarity_score=round(float(z3[j]), 5),
        )
        if counts or normalized:
            r['detected'] = int((x[i] > 0).sum())
        if counts:
            r['mapped_sum'] = int(totals[j])
    # Gene coverage for the units uses the accession's original, fixed measurement mask.
    good = observed.sum(axis=0) * 100 >= 95 * len(rows)
    variable = int(np.sum(np.nanmax(x[:, good], axis=0) > np.nanmin(x[:, good], axis=0)))
    return dict(
        genes=x.shape[1],
        genes_95=int(good.sum()),
        variable_95=variable,
        comparison_genes=comparison_genes,
        corr_p05=round(float(np.percentile(rho, 5)), 5),
        corr_median=round(float(np.median(rho)), 5),
        missing_p95=round(float(np.percentile(missing / x.shape[1], 95)), 6),
        detected_median=round(float(np.median(detection)), 6) if counts or normalized else '',
        mapped_total_median=round(float(np.median(totals)), 2) if counts else '',
    )


FLAGS = ('invalid', 'duplicate', 'sparse', 'level', 'spread', 'discordant')


def mark_flags(matching):
    for same in matching.values():
        for r in same:
            r['duplicate'] = len(same) > 1
            r['flagged'] = any(r[k] for k in FLAGS)
    # Deliberately exclude ratio anchors from all profile diagnostics.


def visits(rows):
    """Return one source-defined reference and later occasions. Never pick a reference by its measurements."""
    one(rows, 'unit')
    one(rows, 'label_key')
    one(rows, 'group_code')
    one(rows, 'specimen')
    refs = []
    times = []
    for r in rows:
        t = r['nominal_hours']
        time = float(t) if t != '' else None
        require(time is None or math.isfinite(time), 'Nonfinite visit time')
        times.append(time if time is not None else r['visit'])
        if r['reference_visit'] == 'True':
            refs.append((time, r))
        r['analysis_role'] = 'Outside window'
    ambiguous = len(set(times)) != len(rows) or any(r['replicate'] == 'True' for r in rows)
    if not refs:
        return None, {}, ambiguous
    if ambiguous:
        for r in rows:
            r['analysis_role'] = 'Duplicate visit'
        # Presence of an anchor is known. No occurrence is selected or used.
        return {}, {}, True
    require(len(refs) == 1 or all(x is not None for x, _ in refs), 'No ordering of multiple references')
    pivot, chosen = max(refs, key=lambda v: v[0] if v[0] is not None else -math.inf)
    chosen['analysis_role'] = 'Ratio anchor' if chosen['normalized_anchor'] else 'Reference'
    after = {}
    for t, r in zip(times, rows, strict=True):
        if r['reference_visit'] == 'True':
            if r is not chosen:
                r['analysis_role'] = 'Other reference'
            continue
        if isinstance(t, float) and t > (pivot if pivot is not None else 0):
            after[t] = r
            r['analysis_role'] = 'Follow-up'
    return chosen, after, False


def longitudinal(rows):
    by_id = defaultdict(list)
    for r in rows:
        by_id[r['label_key']].append(r)
        if r['normalized_anchor']:
            r['flagged'] = False
        r.update(screened_row=False, common_row=False)
    profiles = []
    frequent = Counter()
    for group in by_id.values():
        ref, later, ambiguous = visits(group)
        if ref is not None and not ambiguous:
            frequent.update(combinations(sorted(later), 2))
        profiles.append((ref, later, ambiguous))
    common = min(frequent, key=lambda pair: (-frequent[pair], pair)) if frequent else None
    cnt = Counter()
    for ref, later, ambiguous in profiles:
        cnt['ambiguous'] += int(ambiguous)
        if ref is None:
            continue
        cnt['anchors'] += 1
        if ambiguous:
            continue
        cnt['untimed'] += int(not ref['nominal_hours'])
        cnt['max_followups'] = max(cnt['max_followups'], len(later))
        cnt['paired'] += int(
            not ref['normalized_anchor']
            and not ref['flagged']
            and any(not x['flagged'] for x in later.values())
        )
        if len(later) < 2:
            continue
        cnt['scheduled'] += 1
        if ref['normalized_anchor']:
            cnt['ratio_repeats'] += 1
            continue
        cnt['direct'] += 1
        clean = {t: v for t, v in later.items() if not v['flagged']}
        if ref['flagged'] or len(clean) < 2:
            continue
        cnt['screened'] += 1
        cnt['timed_screened'] += int(ref['nominal_hours'] != '')
        balanced = all(t in clean for t in common)
        cnt['balanced'] += int(balanced)
        ref.update(screened_row=True, common_row=balanced)
        for t, r in clean.items():
            r.update(screened_row=True, common_row=(balanced and t in common))
    measures = [
        'ambiguous',
        'anchors',
        'untimed',
        'max_followups',
        'paired',
        'scheduled',
        'ratio_repeats',
        'direct',
        'screened',
        'timed_screened',
        'balanced',
    ]
    return dict(
        trajectories=len(profiles),
        **{k: cnt[k] for k in measures},
        common_before=frequent[common] if common else 0,
        first_h=format(common[0], 'g') if common else '',
        second_h=format(common[1], 'g') if common else '',
        screened_rows=sum(r['screened_row'] for r in rows),
        common_rows=sum(r['common_row'] for r in rows),
    )


def visit_checks(rows):
    """Additional descriptive checks only. A nominal visit with few profiles is too noisy to rank."""
    eligible = defaultdict(list)
    per_label = defaultdict(list)
    for r in rows:
        if r['nominal_hours'] != '' and not r['normalized_anchor']:
            eligible[float(r['nominal_hours'])].append(r)
        per_label[r['label_key']].append(r)
    contenders = [
        (sum(x['flagged'] for x in g) / len(g), -t, len(g), sum(x['flagged'] for x in g))
        for t, g in eligible.items()
        if len(g) >= 10 and any(x['flagged'] for x in g)
    ]
    worst = max(contenders, default=None)
    return dict(
        peak_hour=format(-worst[1], 'g') if worst else '',
        peak_samples=worst[2] if worst else '',
        peak_flags=worst[3] if worst else '',
        clean_histories=sum(
            any(x['screened_row'] for x in g) and not any(x['flagged'] for x in g) for g in per_label.values()
        ),
        extra_references=sum(r['analysis_role'] == 'Other reference' for r in rows),
        outside=sum(r['analysis_role'] == 'Outside window' for r in rows),
        flagged_selected=sum(r['flagged'] and r['analysis_role'] in ('Reference', 'Follow-up') for r in rows),
    )


def aggregate(rows, stats):
    a = one(rows, 'accession')
    unit = one(rows, 'unit')
    m = longitudinal(rows)
    obs = len(rows)
    flags = {k: sum(int(r[k]) for r in rows) for k in (*FLAGS, 'flagged')}
    return dict(
        unit=unit,
        accession=a,
        stratum=rules.stratum(rows[0]),
        stream=rules.COHORT[0 if one(rows, 'exposure_group') == 'controlled infection group' else 1],
        study=one(rows, 'catalog_links'),
        specimen=one(rows, 'specimen'),
        assay=one(rows, 'assay_units'),
        platform='Sequencing' if a in rules.SEQUENCING else 'Microarray',
        reference=one(rows, 'reference_event'),
        samples=obs,
        **m,
        **visit_checks(rows),
        missing_times=sum(not r['nominal_hours'] for r in rows),
        replicate_rows=sum(r['replicate'] == 'True' for r in rows),
        ratio_anchors=sum(r['normalized_anchor'] for r in rows),
        previous_strict=sum(r['strict'] == 'True' for r in rows),
        measured_groups=len({r['group_code'] for r in rows if r['group_code']}),
        support_rows=sum(r['paired_support'] == 'yes' for r in rows)
        if rows[0]['paired_support'] != 'not assessed'
        else '',
        cells=stats['genes'] * obs,
        missing=sum(r['absent'] for r in rows),
        zeros=sum(r['zero'] for r in rows),
        **stats,
        **flags,
        multi_flag=sum(sum(r[k] for k in FLAGS) >= 2 for r in rows),
    )


def read_collection(folder):
    import h5py
    import numpy as np

    require(digest(folder / 'SHA256SUMS') == rules.HOST_SHA, 'Expected the dated collection manifest')
    host.verify_folder(folder, host.OUTPUTS)
    with (folder / 'samples.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    require(
        len(indexed(rows, 'sample_key')) == 5541 and tuple(rows[0]) == host.FIELDS,
        'Unexpected RNA sample index',
    )
    groups = defaultdict(list)
    stats = {}
    masks = {}
    profiles = defaultdict(list)
    series = []
    with h5py.File(folder / host.COMBINED, 'r') as f:
        require(
            list(f['obs/sample_key'].asstr()[:]) == [r['sample_key'] for r in rows]
            and f['X'].shape == (len(rows), 38227),
            'Matrix dimension or sample index differs',
        )
        seen = set()
        for a, block in groupby(enumerate(rows), lambda t: t[1]['accession']):
            require(a not in seen, 'Interleaved accessions')
            seen.add(a)
            entries = list(block)
            first, stop = entries[0][0], entries[-1][0] + 1
            matrix = f['X'][first:stop]
            mask = f['varm/measured/' + a][:].astype(bool)
            require(np.isnan(matrix[:, ~mask]).all(), 'Unexpected value outside the source gene axis')
            masks[a] = mask
            x = matrix[:, mask]
            del matrix
            obs = np.isfinite(x).sum(axis=0)
            require((obs > 0).all(), 'Entirely unobserved feature in a measured source')
            series.append(
                dict(
                    accession=a,
                    samples=len(entries),
                    labels=len({r['label_key'] for _, r in entries}),
                    genes=x.shape[1],
                    genes_complete=int((obs == len(entries)).sum()),
                    genes_95=int((obs * 100 >= 95 * len(entries)).sum()),
                    cells=x.size,
                    missing=int(x.size - obs.sum()),
                    zeros=int((x == 0).sum()),
                )
            )
            ids = defaultdict(list)
            for i, r in entries:
                r['unit'] = rules.group_key(r)
                groups[r['unit']].append(r)
                ids[r['unit']].append(i - first)
            for key, idx in ids.items():
                stats[key] = diagnostics(x[idx], groups[key], mask, profiles)
            del x
    mark_flags(profiles)
    units = [aggregate(groups[key], stats[key]) for key in sorted(groups)]
    units_by_id = indexed(units, 'unit')
    for r in rows:
        r['tier'] = rules.decide(units_by_id[r['unit']])
        r['priority_row'] = r['tier'] == 'Priority' and r['screened_row']
    overlap = []
    for scope in ('Full collection', 'All priorities', *rules.COHORT):
        selected = sorted(
            {
                r['accession']
                for r in units
                if scope == 'Full collection'
                or (rules.decide(r) == 'Priority' and scope in ('All priorities', r['stream']))
            }
        )
        stack = np.stack([masks[a] for a in selected])
        overlap.append(
            dict(
                scope=scope,
                series=len(selected),
                union=int(stack.any(axis=0).sum()),
                shared=int(stack.all(axis=0).sum()),
                accessions='|'.join(selected),
            )
        )
    return sorted(series, key=lambda r: r['accession']), units, rows, overlap


META = (
    'sample_key',
    'unit',
    'accession',
    'label_key',
    'specimen',
    'group_code',
    'nominal_hours',
    'reference_visit',
    'analysis_role',
    'tier',
    'flagged',
    'normalized_anchor',
    'screened_row',
    'common_row',
    'priority_row',
)
QC = (
    *META,
    'replicate',
    'measured',
    'absent',
    'zero',
    'correlation',
    'level_score',
    'spread_score',
    'similarity_score',
    'mapped_sum',
    'detected',
    *FLAGS,
    'flag_reasons',
)
PRIVATE_OUTPUTS = ('README.md', 'sample_qc.csv', 'priority_index.csv', 'common_index.csv', 'provenance.json')


def private_outputs(folder):
    """The frozen public record is sufficient for comparison. Individual keys stay in private files."""
    lock = rules.check_archive()
    series, units, rows, overlap = read_collection(folder)
    for name, values in [('series', series), ('measurements', units), ('overlap', overlap)]:
        require(
            as_csv(tuple(values[0]), values).encode() == (rules.BASE / (name + '.csv')).read_bytes(),
            'Measured RNA aggregates differ in ' + name,
        )
    for unit in units:
        unit.update(tier=rules.decide(unit), matrix=rules.matrix_status(unit))
    rules.check_archive_rows(units, lock)
    chosen = [r for r in rows if r['priority_row']]
    common = [r for r in chosen if r['common_row']]
    for r in rows:
        r['flag_reasons'] = ' | '.join(k for k in FLAGS if r[k])
        require(
            r['flagged'] == bool(r['flag_reasons'])
            and not (r['flagged'] and r['screened_row'])
            and (not r['common_row'] or r['screened_row']),
            'Inconsistent profile flags',
        )
    for selected in (chosen, common):
        groups = defaultdict(list)
        for r in selected:
            groups[r['unit'], r['label_key']].append(r)
        require(
            len(groups)
            == sum(
                u['screened' if selected is chosen else 'balanced'] for u in units if u['tier'] == 'Priority'
            ),
            'Wrong number of indexed trajectories',
        )
        for group in groups.values():
            require(
                sum(r['analysis_role'] == 'Reference' for r in group) == 1
                and len({r['nominal_hours'] for r in group if r['analysis_role'] == 'Follow-up'})
                == len(group) - 1
                >= 2
                and (selected is chosen or len(group) == 3),
                'Invalid visit index',
            )

    def export(items, fields):
        return as_csv(fields, [{k: r[k] for k in fields} for r in items])

    contents = {
        'sample_qc.csv': export(rows, QC),
        'priority_index.csv': export(chosen, META),
        'common_index.csv': export(common, META),
        'provenance.json': json.dumps(
            dict(
                edition=rules.VERSION,
                freeze=rules.FREEZE,
                manifest=rules.HOST_SHA,
                matrix=lock['collection_matrix'],
                samples=len(rows),
                priority_rows=len(chosen),
                common_rows=len(common),
            ),
            indent=2,
        )
        + '\n',
        'README.md': f"""# POLIS · private transcriptomic QC · {rules.VERSION}

Keep this entire directory private. Join to the verified expression collection with `sample_key` only. These keys are technical identifiers. Never match participant labels between series. The source matrix and its original flags are unchanged.

- `sample_qc.csv` contains all {len(rows):,} rows in matrix order. It records warnings, visit roles and selection masks. An unusual biological profile can trigger a warning. Retain flagged observations for sensitivity checks.
- `priority_index.csv` contains {len(chosen):,} unflagged reference and later observations in priority groups. Each scoped record retains at least two later times. It omits extra references, screening samples, ambiguous visits and incomplete histories.
- `common_index.csv` contains {len(common):,} rows. Each record retains a reference and the same two later nominal times as its peers in that group. The two times can differ across groups. This is a coverage check, not a recommended endpoint.
- `provenance.json` identifies the exact collection and review. Verify the entire folder using `scripts/rna_profiles.py --collection COLLECTION --verify THIS_FOLDER` in the pinned host environment.

A record is one `unit` and `label_key`. Keep `group_code` within its deposit. A blank reference hour stays unknown. A blank correlation is expected for baseline-normalized anchors. A blank mapped sum or detection count means that diagnostic does not apply. Scores are rounded for display. Flags use unrounded values. See `docs/rna-quality.md` for definitions, limitations and software.

No outcome fields were used. This private sensitivity index gives no permission for analysis or redistribution. There was no human adjudication.
""",
    }
    require(contents.keys() == set(PRIVATE_OUTPUTS), 'Incomplete local package')
    return contents


def save_new(target, contents):
    """Write only to a new private directory and validate every entry before promoting it."""
    require(not target.is_symlink(), 'Symlink output refused')
    target = private(target)
    require(not target.exists(), 'Choose a new private directory')
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.rna-check-') as temp:
        stage = Path(temp) / target.name
        stage.mkdir(mode=0o700)
        for name, body in contents.items():
            require(name in PRIVATE_OUTPUTS, 'Invalid local export name')
            (stage / name).write_bytes(body.encode('utf-8'))
            (stage / name).chmod(0o600)
        sums = ''.join(f'{digest(stage / name)}  {name}\n' for name in sorted(contents))
        (stage / 'SHA256SUMS').write_text(sums, encoding='utf-8')
        (stage / 'SHA256SUMS').chmod(0o600)
        host.verify_folder(stage, PRIVATE_OUTPUTS)
        require(not target.exists() and not target.is_symlink(), 'Output appeared during export')
        stage.rename(target)


def verify_private(target, contents):
    require(not target.is_symlink(), 'Symlink output refused')
    target = private(target)
    host.verify_folder(target, PRIVATE_OUTPUTS)
    require(
        all((target / name).read_bytes() == body.encode('utf-8') for name, body in contents.items()),
        'Private RNA index differs from replay',
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--collection', required=True, type=Path, help='Dated folder containing POLIS.h5ad')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--out', type=Path, help='Create a new owner-only index directory')
    action.add_argument('--verify', type=Path, help='Also compare a private index directory byte for byte')
    args = parser.parse_args()
    os.umask(0o077)
    require(not args.collection.is_symlink(), 'Symlink collection refused')
    outputs = private_outputs(private(args.collection))
    if args.out:
        save_new(args.out, outputs)
    if target := args.verify or args.out:
        verify_private(target, outputs)
    print('Verified all 19 source summaries, 28 group comparisons, sample diagnostics and gene overlaps.')
    if target:
        print('Verified the owner-only sample index and both sensitivity subsets.')


if __name__ == '__main__':
    main()
