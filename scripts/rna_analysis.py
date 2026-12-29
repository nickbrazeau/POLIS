#!/usr/bin/env python3
"""Build or verify the private POLIS RNA analysis copy from the dated archive. No clinical data."""

import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import tempfile

from catalog import ROOT, indexed, require
import host_collection as collection
from host_data import digest
from materials import private
import rna_profiles as qc
import rna_recovery as recovery
import rna_study as study
import rna_start as starter
from rna_sources import MAPPING, read
from screening import as_csv

INDEX_SHA = 'e88b5d0c9138d6ae0399761cbb6cd8068b7a2b815cd0b899f9923d90c811b5fa'
MAP_SHA = 'd9be21ae7de8575e6a1a54e127e43e2fd19edb1babc43848ecb68832303c70c7'
VERSION = 'RNA analysis 2026-12-28 v1'
INPUTS = (
    'POLIS-collection-2026-12-26',
    'POLIS-RNA-quality-2026-12-28.2',
    'POLIS-reviewed-2026-12-26',
    'POLIS-extension-reviewed-2026-12-26',
)
MATRICES = ('native.h5ad', 'profiles.h5ad', 'paired.h5ad', *(f'{k}.h5ad' for k in starter.PANELS))
TABLES = (
    'samples.csv',
    'pairs.csv',
    'cohorts.csv',
    'series.csv',
    'visit-coverage.csv',
    'recovery-checks.csv',
    'source-map.csv',
    'panels.csv',
    'cohort-flow.csv',
)
PRODUCTS = (
    *MATRICES,
    *TABLES,
    'evidence.csv',
    'registrations.csv',
    'immport.csv',
    'structure.csv',
    'provenance.json',
    'README.md',
    'start.py',
)
META = (
    'sample_key',
    'accession',
    'unit',
    'study',
    'family',
    'trial',
    'protocol',
    'report_pmids',
    'history',
    'label_key',
    'specimen',
    'event',
    'subtype',
    'group_code',
    'arm',
    'assignment_basis',
    'source_block',
    'platform',
    'assay_units',
    'change_scale',
    'array_batch',
    'batch_status',
    'visit',
    'segment',
    'source_hour',
    'nominal_hour',
    'reference_hour',
    'nominal_gap_h',
    'reference_key',
    'analysis_role',
    'flagged',
    'flag_reasons',
    'history_clean',
    'schedule_ok',
    'selected',
    'frozen_selection',
    'recovered',
    'selection_reason',
    'panel',
)
USAGE = (
    'Local host expression only. Stratify by unit and arm. History is source-scoped. '
    'Different tissues, events and studies are not exchangeable. No clinical outcomes.'
)


def attestation(path):
    record = json.loads(path.read_text(encoding='utf-8'))
    require(
        set(record) == {'basis', 'scope', 'redistribution', 'date'}
        and record['basis'] == 'user confirmation'
        and record['scope'] == 'local group analysis of public POLIS host data'
        and record['redistribution'] == 'not attested'
        and record['date'] == '2026-12-28',
        'Expected the project-specific analysis record',
    )
    return record


def inputs(work):
    """Pin both component crosswalks, the entire combined folder and the separate priority overlay."""
    archive, index, first, extension = [work / 'deliverables' / d for d in INPUTS]
    for folder, value, files in (
        (archive, qc.rules.HOST_SHA, collection.OUTPUTS),
        (index, INDEX_SHA, qc.PRIVATE_OUTPUTS),
    ):
        require(digest(folder / 'SHA256SUMS') == value, 'Wrong release manifest')
        collection.verify_folder(folder, files)
    crosswalk = []
    for folder, value in ((first, MAP_SHA), (extension, MAPPING)):
        path = folder / 'source_map.csv'
        require(not path.is_symlink() and digest(path) == value, 'Wrong source crosswalk')
        crosswalk.extend(read(path))
    mapping = indexed(crosswalk, 'sample_key')
    base = read(archive / 'samples.csv')
    flags = read(index / 'sample_qc.csv')
    keys = [r['sample_key'] for r in base]
    require(
        len(keys) == len(mapping) == 5541
        and set(keys) == mapping.keys()
        and keys == [r['sample_key'] for r in flags],
        'Non-bijective or reordered sample annotations',
    )
    selected = read(index / 'priority_index.csv')
    require(
        [r['sample_key'] for r in selected]
        == [r['sample_key'] for r in flags if r['priority_row'] == 'True'],
        'Priority index differs',
    )
    rows = []
    for i, (r, f) in enumerate(zip(base, flags, strict=True)):
        require(all(r[k] == f[k] for k in r.keys() & f.keys()), 'QC and matrix annotations differ')
        require((f['tier'] == 'Priority') == (r['accession'] in study.SERIES), 'Priority scope drift')
        if f['tier'] == 'Priority':
            rows.append(dict(r | f, original_row=i, recovered=False))
    require(len(rows) == 3420, 'Unexpected retained denominator')
    return archive, rows, mapping, keys


def build_native(work, count_dir, fetch):
    import anndata as ad
    import numpy as np

    archive, rows, mapping, keys = inputs(work)
    raw, extra = work / 'pool/raw', work / 'continuation/public-data'
    source_hashes = study.check_sources(raw, extra)
    a = ad.read_h5ad(archive / collection.COMBINED, backed='r')
    try:
        require(
            a.obs_names.tolist() == keys and a.var_names.is_unique and a.var_names.name == 'GeneID',
            'Input axes differ from the archive',
        )
        mask = a.varm['measured'].loc[:, list(study.SERIES)].copy()
        keep = mask.any(axis=1).to_numpy()
        measured = mask.loc[keep].copy()
        genes = a.var.loc[keep, ['symbol']].copy()
        genes['shared'] = measured.all(axis=1).to_numpy()
        require(
            genes.index.equals(measured.index) and len(genes) == 38047 and genes.shared.sum() == 7222,
            'Gene panel changed',
        )
        # Stream contiguous runs. Never fill a structural absence with a measured zero.
        x = np.full((len(rows) + 7, len(genes)), np.nan, dtype=np.float64)
        for i in range(0, len(rows), 64):
            block = rows[i : i + 64]
            ids = [r['original_row'] for r in block]
            positions = np.array(ids) - ids[0]
            if ids[-1] - ids[0] < 128:
                x[i : i + len(ids)] = a.X[ids[0] : ids[-1] + 1][positions][:, keep]
            else:
                for k, pos in enumerate(ids):
                    x[i + k] = a.X[pos, :][keep]
    finally:
        a.file.close()
    indices = [i for i, r in enumerate(rows) if r['accession'] == recovery.ACC]
    panel = measured[recovery.ACC].to_numpy()
    additions, checks = recovery.recover(
        raw,
        count_dir,
        [rows[i] for i in indices],
        mapping,
        genes.index[panel],
        x[indices][:, panel],
        fetch=fetch,
    )
    for r, cross, values in additions:
        x[len(rows), panel] = values
        mapping[r['sample_key']] = cross
        rows.append(dict(r, recovered=True))
    require(len(rows) == len(x), 'Incomplete source recovery')
    cohorts = study.apply_studies(rows, mapping, raw, extra)
    for acc in study.SERIES:
        present = measured[acc].to_numpy()
        ix = [i for i, r in enumerate(rows) if r['accession'] == acc]
        for j in range(0, len(ix), 128):
            block = x[ix[j : j + 128]]
            require(
                np.isnan(block[:, ~present]).all() and np.isfinite(block[:, present]).all(),
                'In-panel gap or value outside the measured panel',
            )
    return rows, genes, measured, x, cohorts, [mapping[r['sample_key']] for r in rows], checks, source_hashes


def panel_for(r):
    """Only two descriptive comparisons have starter views. Keep all study strata."""
    if r['analysis_role'] != 'Follow-up' or r['batch_status'] == 'multiple':
        return ''
    cohort = r['study']
    if (
        r['event'] == 'challenge'
        and r['specimen'] == 'whole blood'
        and r['subtype'] == 'H3N2'
        and (
            (cohort == 'P0001' and r['arm'] == 'cohort only')
            or (cohort == 'P0005' and r['arm'] == 'comparison')
        )
        and r['nominal_hour'] == 12
        and r['reference_hour'] == 0
    ):
        return 'blood_12h'
    if (
        r['event'] == 'vaccination'
        and r['specimen'] == 'PBMC'
        and (
            (cohort == 'P0198' and r['arm'] == 'seasonal vaccine' and r['batch_status'] == 'single')
            or (cohort in ('P0202', 'P0203') and r['arm'] == 'no antibiotic')
        )
        and r['nominal_hour'] == 168
        and r['reference_hour'] == 0
    ):
        return 'pbmc_day7'
    return ''


def annotate_visits(rows):
    histories = defaultdict(list)
    lookup = indexed(rows, 'sample_key')
    for r in rows:
        histories[r['history']].append(r)
    for records in histories.values():
        for field in (
            'accession',
            'unit',
            'study',
            'arm',
            'specimen',
            'source_block',
            'group_code',
            'label_key',
            'event',
        ):
            qc.one(records, field)
        anchors = [r for r in records if r['analysis_role'] == 'Reference']
        visits = [r for r in records if r['analysis_role'] == 'Follow-up']
        require(
            len(anchors) <= 1
            and len(set(r['nominal_hour'] for r in records)) == len(records)
            and all(r['replicate'] == 'False' for r in records),
            'Unresolved reference, replicate or visit',
        )
        pivot = anchors[0] if anchors else None
        scheduled = bool(pivot and len(visits) >= 2)
        reference_flagged = bool(pivot and pivot['flagged'] == 'True')
        clean = all(r['flagged'] == 'False' for r in records)
        eligible = bool(
            scheduled and pivot['flagged'] == 'False' and sum(r['flagged'] == 'False' for r in visits) >= 2
        )
        batches = {r['array_batch'] for r in records}
        require('' not in batches or batches == {''}, 'Partial batch annotation')
        for r in records:
            role = r['analysis_role']
            use_role = role in ('Reference', 'Follow-up')
            selected = eligible and use_role and r['flagged'] == 'False'
            require(selected == (r['priority_row'] == 'True'), 'Longitudinal selection changed')
            r['flagged'] = r['flagged'] == 'True'
            r['selected'] = selected
            r['frozen_selection'] = selected and not r['recovered']
            r['schedule_ok'] = scheduled and use_role
            r['history_clean'] = clean
            r['reference_key'] = pivot['sample_key'] if pivot else ''
            r['reference_hour'] = pivot['nominal_hour'] if pivot else None
            r['nominal_gap_h'] = (
                r['source_hour'] - pivot['source_hour']
                if use_role and pivot and pivot['source_hour'] is not None
                else None
            )
            r['batch_status'] = (
                'unreported' if batches == {''} else 'single' if len(batches) == 1 else 'multiple'
            )
            r['change_scale'] = (
                'log2(1 + normalized count)' if r['accession'] == study.NASAL else r['assay_units']
            )
            r['panel'] = panel_for(r) if r['schedule_ok'] else ''
            if selected:
                why = 'included'
            elif not pivot:
                why = 'no reference'
            elif not use_role:
                why = 'additional reference' if role == 'Other reference' else 'outside schedule'
            elif not scheduled:
                why = 'fewer than two follow-ups'
            elif reference_flagged:
                why = 'flagged reference'
            elif not eligible:
                why = 'fewer than two unflagged follow-ups'
            else:
                why = 'flagged visit'
            r['selection_reason'] = why
    for r in rows:
        if r['selected']:
            ref = lookup[r['reference_key']]
            require(
                ref['selected'] and ref['history'] == r['history'] and ref['analysis_role'] == 'Reference',
                'Missing or mismatched retained reference',
            )
    return histories


def percentiles(values):
    """Midpoint percentiles relative to the exact same observed genes in every profile."""
    import numpy as np
    from scipy.stats import rankdata

    require(values.ndim == 2 and values.shape[1] > 1 and np.isfinite(values).all(), 'Incomplete rank panel')
    result = np.empty(values.shape, dtype=np.float64)
    for lo in range(0, len(values), 64):
        part = values[lo : lo + 64]
        require((np.ptp(part, axis=1) > 0).all(), 'Constant profile on shared axis')
        result[lo : lo + 64] = (rankdata(part, axis=1, method='average') - 0.5) * (100.0 / values.shape[1])
    return result


def paired_change(values, ref_values, nasal):
    """Within-assay change only. Preserve all previously transformed values."""
    import numpy as np

    require(
        values.shape == ref_values.shape
        and len(nasal) == len(values)
        and np.isfinite(values).all()
        and np.isfinite(ref_values).all(),
        'Invalid pair dimensions or values',
    )
    nasal = np.asarray(nasal, dtype=bool)
    require((values[nasal] >= 0).all() and (ref_values[nasal] >= 0).all(), 'Invalid normalized counts')
    delta = values - ref_values
    delta[nasal] = np.log2(1.0 + values[nasal]) - np.log2(1.0 + ref_values[nasal])
    return delta


def audit_shared(rows, shared):
    """Look for repeated measurements across accessions on the full intersection, never infer people."""
    import numpy as np

    seen = set()
    mask = np.ones(shared.shape[1], dtype=bool)
    for x in shared:
        n = qc.fingerprint(mask, x)
        require(n not in seen, 'Identical profile on shared genes')
        seen.add(n)
    require(len(rows) == len(seen), 'Incomplete shared profile scan')
    return len(seen)


def matrices(rows, genes, measured, x):
    import anndata as ad
    import numpy as np
    import pandas as pd

    obs = pd.DataFrame.from_records(rows, columns=META).set_index('sample_key')
    require(obs.index.is_unique and obs.history.nunique() == 419, 'Unexpected row identities')
    info = {'version': VERSION, 'source_review': qc.rules.VERSION, 'usage': USAGE}
    native = ad.AnnData(
        x,
        obs=obs.copy(),
        var=genes.copy(),
        varm={'measured': measured.copy()},
        uns=dict(info, matrix='Deposited units. Filter by accession and measured mask.'),
    )
    selected = obs.loc[obs.selected].copy()
    require(
        len(selected) == 3175
        and selected.history.nunique() == 407
        and selected.frozen_selection.sum() == 3168
        and not selected.flagged.any(),
        'Priority selection changed',
    )
    shared = genes.loc[genes.shared].copy()
    common = x[:, genes.shared.to_numpy()]
    audit_shared(rows, common)
    scores = percentiles(common[obs.selected.to_numpy()])
    require(np.allclose(scores.mean(axis=1), 50.0, rtol=0, atol=1e-10), 'Percentile invariant failed')
    profiles = ad.AnnData(
        scores.astype('float32'),
        obs=selected.copy(),
        var=shared.copy(),
        uns=dict(info, matrix='Within-profile midpoint percentiles on shared Gene IDs.'),
    )
    later = selected.loc[selected.analysis_role == 'Follow-up'].copy()
    ref = selected.index.get_indexer(later.reference_key)
    follow = selected.index.get_indexer(later.index)
    require(
        len(later) == 2768
        and (ref >= 0).all()
        and (follow >= 0).all()
        and (selected.iloc[ref].history.to_numpy() == later.history.to_numpy()).all()
        and not later.duplicated(['history', 'nominal_hour']).any(),
        'Unpaired observation',
    )
    changes = paired_change(
        common[obs.index.get_indexer(later.index)],
        common[obs.index.get_indexer(later.reference_key)],
        (later.accession == study.NASAL).to_numpy(),
    )
    contrasts = ad.AnnData(
        (scores[follow] - scores[ref]).astype('float32'),
        obs=later,
        var=shared.copy(),
        layers={'assay_change': changes},
        uns=dict(
            info,
            matrix='Follow-up minus own reference in percentile points.',
            assay_change='Within source only. See obs.change_scale.',
        ),
    )
    panels = []
    for name in starter.PANELS:
        all_pairs = starter.panel_data(native, name)
        chosen = all_pairs[all_pairs.obs.selected].copy()
        idx = later.panel == name
        require(
            chosen.obs_names.equals(later.index[idx])
            and chosen.obs.history.is_unique
            and np.array_equal(
                chosen.layers['assay_change'][:, chosen.var.shared.to_numpy()], changes[idx.to_numpy()]
            ),
            'Panel does not reproduce the same pairs on shared genes',
        )
        panels.append(chosen)
    return native, profiles, contrasts, *panels


def stratification_share(values, labels):
    """Descriptive between-group share of the total squared variation across all genes."""
    import numpy as np

    values = np.asarray(values, dtype=float)
    labels = np.asarray(labels, dtype=object)
    require(
        values.ndim == 2
        and labels.ndim == 1
        and len(labels) == len(values)
        and all(isinstance(label, str) and label.strip() for label in labels)
        and len(set(labels)) >= 2
        and np.isfinite(values).all(),
        'Invalid diagnostic strata',
    )
    mean = values.mean(axis=0)
    denominator = np.square(values - mean).sum()
    require(denominator > 0, 'No variation on diagnostic panel')
    total = 0.0
    for label in sorted(set(labels)):
        group = values[labels == label]
        total += len(group) * np.square(group.mean(axis=0) - mean).sum()
    return round(float(total / denominator), 8)


def panel_diagnostics(panels):
    """Describe residual source structure. No model, outcome-based adjustment or batch correction."""
    diagnostics = []
    for data in panels:
        views = [('cohort', data, 'unit')]
        if data.uns['panel'] == 'pbmc_day7':
            views.append(('Singapore batch', data[data.obs.study == 'P0198'], 'array_batch'))
        for scope, subset, field in views:
            labels = subset.obs[field].to_numpy()
            diagnostics.append(
                dict(
                    panel=data.uns['panel'],
                    grouping=scope,
                    groups=len(set(labels)),
                    histories=len(labels),
                    genes=subset.n_vars,
                    reference_share=stratification_share(percentiles(subset.layers['reference']), labels),
                    paired_share=stratification_share(subset.X, labels),
                )
            )
    return diagnostics


def summarize(rows, cohorts, archive, permission):
    index = indexed(read(archive / 'sources.csv'), 'accession')
    series = []
    reasons = defaultdict(list)
    for unit in read(ROOT / 'catalog/rna-quality.csv'):
        reasons[unit['accession']].append(unit['stratum'] + ' — ' + unit['reason'])
    for r in read(ROOT / 'catalog/rna-series.csv'):
        a = r['accession']
        eligible = a in study.SERIES
        n = sum(x['accession'] == a and x['selected'] for x in rows)
        require(
            n == (int(r['screened_rows']) + (7 if a == recovery.ACC else 0) if eligible else 0),
            'Selection and technical shortlist do not reconcile',
        )
        series.append(
            dict(
                accession=a,
                deposit=r['url'],
                source_rows=r['sheet_rows'],
                archive_profiles=r['samples'],
                recovered=sum(x['accession'] == a and x['recovered'] for x in rows),
                original_study_ids=index[a]['study_ids'],
                linked_reports=index[a]['cited_pmids'] or index[a]['named_report'],
                qc_basis=' | '.join(reasons[a]),
                matrix=r['matrix'],
                longitudinal=r['decisions'],
                selected=n,
                use='longitudinal' if eligible else 'outside longitudinal selection',
                source_analysis_field=index[a]['analysis'],
                project_analysis=permission['scope'],
                basis=permission['basis'],
                redistribution=permission['redistribution'],
            )
        )
    require(
        len(series) == 19 and sum(int(r['archive_profiles']) for r in series) == 5541,
        'Series register changed',
    )
    by_unit = []
    panel = []
    buckets = defaultdict(list)
    counts = Counter()
    for unit, study_info in cohorts.items():
        group = [r for r in rows if r['unit'] == unit]
        selected = [r for r in group if r['selected']]
        follow = [r for r in selected if r['analysis_role'] == 'Follow-up']
        a = group[0]['accession']
        ar = index[a]
        by_unit.append(
            dict(
                accession=a,
                **study_info,
                deposit=ar['url'],
                archive_rows=sum(not r['recovered'] for r in group),
                recovered=sum(r['recovered'] for r in group),
                candidate_histories=len({r['history'] for r in group}),
                histories=len({r['history'] for r in selected}),
                selected=len(selected),
                pairs=len(follow),
                clean_histories=len({r['history'] for r in selected if r['history_clean']}),
                batch_exceptions=len({r['history'] for r in selected if r['batch_status'] == 'multiple'}),
                frozen_pair_evidence=ar['comparison'],
                analysis_identity=('combined deposit only' if a == study.NASAL else 'cohort linked'),
                assignment_use=qc.one(group, 'assignment_basis'),
                same_family=' | '.join(
                    s['unit']
                    for s in cohorts.values()
                    if s['family'] == study_info['family'] and s['unit'] != unit
                ),
            )
        )
        for r in group:
            buckets[unit, r['arm'], r['source_block'], r['analysis_role'], r['nominal_hour']].append(r)
        for name in sorted({r['panel'] for r in group if r['panel']}):
            scope = [r for r in group if r['panel'] == name]
            use = [r for r in scope if r['selected']]
            require(len(use) == len({r['history'] for r in use}), 'Panel counts a record more than once')
            counts[name] += len(use)
            panel.append(
                dict(
                    panel=name,
                    genes=starter.GENES[name],
                    unit=unit,
                    family=study_info['family'],
                    arm=qc.one(scope, 'arm'),
                    specimen=study_info['specimen'],
                    event=study_info['event'],
                    nominal_hour=qc.one(scope, 'nominal_hour'),
                    before_qc=len(scope),
                    selected=len(use),
                    fully_clean=sum(r['history_clean'] for r in use),
                )
            )
    require(counts == {'blood_12h': 28, 'pbmc_day7': 172}, 'Panel composition changed')
    visits = []
    for (unit, arm, block, role, t), bucket in sorted(buckets.items()):
        visits.append(
            dict(
                unit=unit,
                arm=arm,
                source_block=block,
                role=role,
                nominal_hour=t,
                observed=len(bucket),
                flagged=sum(r['flagged'] for r in bucket),
                schedule_ok=sum(r['schedule_ok'] for r in bucket),
                selected=sum(r['selected'] for r in bucket),
                single_batch_or_unreported=sum(
                    r['selected'] and r['batch_status'] != 'multiple' for r in bucket
                ),
            )
        )
    return by_unit, series, visits, panel


def cohort_flow(rows, cohorts):
    """Count each release at its own scope, retaining registry-wide totals only as context."""
    registry = indexed(read(study.TRIALS), 'trial')
    source = indexed(read(ROOT / 'catalog/rna-series.csv'), 'accession')
    # Additional deposited histories and columns beyond the candidate matrix.
    # Oxford has two completely empty columns. Atlanta has a screening-only history.
    # The submitted chimeric dataset includes nine placebo histories, seven visits each.
    differences = {study.OXFORD: (0, 2), study.SEASONS[0]: (1, 1), recovery.ACC: (9, 63)}
    notes = {
        study.DUKE: 'Only the four designated cohorts. Other exposures in this series are out of scope.',
        study.OXFORD: 'Two empty columns. Prior vaccine at 12 h and comparison at 24 h.',
        study.NASAL: 'Two possible trials. Do not allocate profiles by group size.',
        study.SINGAPORE: 'Registry subgroups unavailable in the expression deposit. Six histories span batches.',
        study.VAX: 'Use the 34 and 16 deposited labels. Registry starts differ at 35 and 15.',
        recovery.ACC: 'Exclude nine placebo histories. The 44 active histories include one recovered set of seven visits.',
        study.SEASONS[0]: 'One screening-only history. Trial-wide counts include both phases.',
        study.SEASONS[1]: 'Additional recruitment in the same trial. Do not add the trial counts twice.',
    }
    result = []
    for c in cohorts:
        a = c['accession']
        subset = [r for r in rows if r['unit'] == c['unit']]
        histories = {r['history'] for r in subset}
        n_extra, k_extra = differences.get(a, (0, 0))
        trial = registry.get(c['trial'], {})
        arms = []
        for arm in sorted({r['arm'] for r in subset}):
            group = [r for r in subset if r['arm'] == arm]
            n = len({r['history'] for r in group})
            count = len({r['history'] for r in group if r['selected']})
            arms.append(f'{arm} {n} to {count}')
        require(
            len(histories) == c['candidate_histories'] and len(subset) == c['archive_rows'] + c['recovered'],
            'Flow disagrees with observation counts',
        )
        result.append(
            dict(
                accession=a,
                unit=c['unit'],
                family=c['family'],
                trial=c['trial'],
                registry_enrollment_whole_trial=trial.get('registered_enrollment', ''),
                registry_starts_whole_trial=trial.get('total_starts', ''),
                scope_sheet_columns=len(subset) + k_extra,
                scope_sheet_histories=len(histories) + n_extra,
                candidate_profiles=len(subset),
                candidate_histories=len(histories),
                selected_profiles=c['selected'],
                selected_histories=c['histories'],
                paired_changes=c['pairs'],
                candidate_to_selected_by_label=' | '.join(arms),
                interpretation=notes[a],
            )
        )
    for a in study.SERIES:
        included = sum(r['scope_sheet_columns'] for r in result if r['accession'] == a)
        outside = 1186 if a == study.DUKE else 0
        require(included + outside == int(source[a]['sheet_rows']), 'Incomplete release accounting')
    require(
        sum(r['candidate_profiles'] for r in result) == 3427
        and sum(r['paired_changes'] for r in result) == 2768,
        'Unexpected flow',
    )
    return result


def export_tables(rows, cohorts, mapping, checks, archive, permission):
    by_unit, series, visits, panels = summarize(rows, cohorts, archive, permission)
    observations = [{k: r[k] for k in META} for r in rows]
    pairs = [r for r in observations if r['selected'] and r['analysis_role'] == 'Follow-up']
    collection.verify_map(rows, mapping)
    materials = (
        observations,
        pairs,
        by_unit,
        series,
        visits,
        checks,
        mapping,
        panels,
        cohort_flow(rows, by_unit),
    )
    return {name: as_csv(tuple(table[0]), table) for name, table in zip(TABLES, materials, strict=True)}


def provenance(rows, sources, permission, checks):
    from importlib.metadata import version
    import platform

    selected = [r for r in rows if r['selected']]
    code = [
        'scripts/rna_analysis.py',
        'scripts/rna_study.py',
        'scripts/rna_recovery.py',
        'scripts/rna_start.py',
        'scripts/rna_profiles.py',
        'scripts/rna_sources.py',
        'scripts/host_collection.py',
        'scripts/sample_sheets.py',
        'data/review/sample_sheets.csv',
        'scripts/rna_quality.py',
        'scripts/host_data.py',
        'scripts/host_extension.py',
        'docs/rna-analysis.md',
        'docs/quality/rna-cohorts.csv',
        'docs/quality/rna-evidence.csv',
        'docs/quality/rna-registrations.csv',
        'docs/quality/rna-immport.csv',
        'catalog/rna-quality.csv',
        'catalog/rna-series.csv',
        'requirements-host.txt',
    ]
    return dict(
        version=VERSION,
        authority=permission,
        review=qc.rules.VERSION,
        collection_manifest=qc.rules.HOST_SHA,
        selection_manifest=INDEX_SHA,
        component_maps=[MAP_SHA, MAPPING],
        inputs=sources,
        implementation={name: digest(ROOT / name) for name in code},
        runtime={
            'python': platform.python_version(),
            **{p: version(p) for p in ('numpy', 'pandas', 'scipy', 'anndata', 'h5py')},
        },
        retained_including_recovery=len(rows),
        original_retained=3420,
        original_selected=3168,
        distinct_profiles_on_shared_panel=len(rows),
        shared_genes=7222,
        union_genes=38047,
        candidate_histories=len({r['history'] for r in rows}),
        selected_profiles=len(selected),
        selected_histories=len({r['history'] for r in selected}),
        followup_pairs=sum(r['analysis_role'] == 'Follow-up' for r in selected),
        complete_unflagged_histories=len({r['history'] for r in selected if r['history_clean']}),
        additional_profiles=sum(r['recovered'] for r in rows),
        additional_files=len(checks),
        recovery_genes=checks[0]['genes'],
        max_recovery_residual=max(r['max_abs_residual'] for r in checks),
        schedule_histories=len({r['history'] for r in rows if r['schedule_ok']}),
        excluded=dict(sorted(Counter(r['selection_reason'] for r in rows if not r['selected']).items())),
        panels=dict(Counter(r['panel'] for r in selected if r['panel'])),
        usage=USAGE,
    )


def verify_matrix(path, expected):
    """Reopen every matrix and compare all values, masks, metadata and structure."""
    import anndata as ad
    import numpy as np
    import pandas as pd

    data = ad.read_h5ad(path, backed='r')
    try:
        require(
            data.shape == expected.shape
            and data.X.dtype == expected.X.dtype
            and data.raw is None
            and data.uns == expected.uns,
            'Matrix metadata changed',
        )
        for key in ('obsm', 'obsp', 'varm', 'varp', 'layers'):
            require(set(getattr(data, key)) == set(getattr(expected, key)), 'Unexpected matrix component')
        for name in ('obs', 'var'):
            actual, want = getattr(data, name), getattr(expected, name)
            pd.testing.assert_frame_equal(
                actual, want, check_categorical=False, check_dtype=False, check_exact=True, check_like=False
            )
        for key in expected.varm:
            pd.testing.assert_frame_equal(data.varm[key], expected.varm[key], check_exact=True)
        for key in expected.layers:
            require(
                np.array_equal(data.layers[key], expected.layers[key], equal_nan=True), 'Changed matrix layer'
            )
        for lo in range(0, data.n_obs, 128):
            require(
                np.array_equal(data.X[lo : lo + 128], expected.X[lo : lo + 128], equal_nan=True),
                'Value or missingness changed in ' + path.name,
            )
    finally:
        data.file.close()


def compare(folder, expected, texts):
    collection.verify_folder(folder, PRODUCTS)
    for name, contents in texts.items():
        require((folder / name).read_bytes() == contents.encode('utf-8'), 'Verification failed for ' + name)
    for name, matrix in zip(MATRICES, expected, strict=True):
        verify_matrix(folder / name, matrix)


def save(target, expected, texts):
    """Create a new owner-only bundle. Never overwrite a review, input or previous analysis."""
    require(not target.exists() and not target.is_symlink(), 'Choose a new destination')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.rna-') as staging:
        stage = Path(staging) / 'bundle'
        stage.mkdir(mode=0o700)
        for name, content in texts.items():
            (stage / name).write_bytes(content.encode('utf-8'))
        for name, matrix in zip(MATRICES, expected, strict=True):
            matrix.write_h5ad(stage / name, compression='gzip', compression_opts=1)
        for p in stage.iterdir():
            p.chmod(0o600)
        manifest = ''.join(f'{digest(stage / name)}  {name}\n' for name in sorted(PRODUCTS))
        (stage / 'SHA256SUMS').write_text(manifest, encoding='utf-8')
        (stage / 'SHA256SUMS').chmod(0o600)
        compare(stage, expected, texts)
        require(not target.exists() and not target.is_symlink(), 'Destination already present')
        stage.rename(target)


def run(work, sources, authority, destination, *, registry=None, verify=False, fetch=False):
    require(not destination.is_symlink(), 'Linked destination')
    work, sources, authority, target = map(private, (work, sources, authority, destination))
    require(verify or not target.exists(), 'Refusing to replace a previous build')
    permission = attestation(authority)
    references = study.verify_evidence(
        study.study_table(),
        work / 'ai-screen/evidence-1/sources',
        private(registry or authority.parent / 'registry'),
    )
    rows, genes, mask, x, cohorts, mapping, checks, inputs_used = build_native(work, sources, fetch)
    annotate_visits(rows)
    data = matrices(rows, genes, mask, x)
    texts = export_tables(rows, cohorts, mapping, checks, work / 'deliverables' / INPUTS[0], permission)
    for name, path in references.items():
        texts[name] = path.read_text(encoding='utf-8')
    diagnostics = panel_diagnostics(data[3:])
    texts['structure.csv'] = as_csv(tuple(diagnostics[0]), diagnostics)
    receipt = provenance(rows, inputs_used, permission, checks)
    receipt['panel_genes'] = starter.GENES
    texts['provenance.json'] = json.dumps(receipt, ensure_ascii=False, sort_keys=True, indent=2) + '\n'
    texts['start.py'] = (ROOT / 'scripts/rna_start.py').read_text(encoding='utf-8')
    texts['README.md'] = (ROOT / 'docs/rna-analysis.md').read_text(encoding='utf-8')
    if verify:
        compare(target, data, texts)
    else:
        save(target, data, texts)
    print(
        f'Verified {receipt["selected_profiles"]:,} profiles, {receipt["selected_histories"]} histories, '
        f'{receipt["followup_pairs"]:,} paired changes and {receipt["shared_genes"]:,} shared genes.'
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--work', type=Path, default=ROOT / '.work')
    parser.add_argument(
        '--counts', type=Path, required=True, help='Local folder with the nine processed count files'
    )
    parser.add_argument(
        '--fetch-counts', action='store_true', help='Fetch missing pinned processed tables from GEO'
    )
    parser.add_argument('--authority', type=Path, required=True, help='Private project analysis confirmation')
    parser.add_argument(
        '--registry',
        type=Path,
        help='Directory of archived trial records beside enrollment/ and metadata/. Defaults to registry/ beside the confirmation.',
    )
    command = parser.add_mutually_exclusive_group(required=True)
    command.add_argument('--out', type=Path)
    command.add_argument('--verify', type=Path)
    args = parser.parse_args()
    require(not (args.verify and args.fetch_counts), 'Verification is offline')
    original = os.umask(0o077)
    try:
        run(
            args.work,
            args.counts,
            args.authority,
            args.verify or args.out,
            registry=args.registry,
            verify=args.verify is not None,
            fetch=args.fetch_counts,
        )
    finally:
        os.umask(original)


if __name__ == '__main__':
    main()
