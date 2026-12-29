#!/usr/bin/env python3
"""Open the private POLIS RNA analysis bundle. All operations are offline and read-only."""

import argparse
from hashlib import sha256
from pathlib import Path

PANELS = {'blood_12h': ('P0001', 'P0005'), 'pbmc_day7': ('P0198', 'P0202', 'P0203')}
GENES = {'blood_12h': 9956, 'pbmc_day7': 17794}


def _verify(path):
    manifest = path.parent / 'SHA256SUMS'
    if path.is_symlink() or manifest.is_symlink():
        raise ValueError('Use the original analysis bundle')
    hashes = [
        line.split('  ', 1)[0]
        for line in manifest.read_text(encoding='utf-8').splitlines()
        if line.endswith('  ' + path.name)
    ]
    checksum = sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1 << 20), b''):
            checksum.update(block)
    if hashes != [checksum.hexdigest()]:
        raise ValueError('Reverify the analysis bundle before use')


def panel_data(native, panel):
    """Two fixed array-only views. Intersect the measured panels before ranking."""
    import anndata as ad
    import numpy as np
    from scipy.stats import rankdata

    if panel not in PANELS:
        raise ValueError('Unknown comparison')
    obs = native.obs
    if not obs.index.is_unique:
        raise ValueError('Repeated sample key')
    follow = obs.loc[obs.schedule_ok & (obs.panel == panel)].copy()
    if not (
        follow.history.is_unique
        and follow.reference_key.isin(obs.index).all()
        and (follow.analysis_role == 'Follow-up').all()
    ):
        raise ValueError('Invalid follow-up or reference key')
    ref = obs.loc[follow.reference_key]
    if not (
        (ref.analysis_role == 'Reference').all()
        and ref.schedule_ok.all()
        and (ref.nominal_hour == 0).all()
        and (ref.index.to_numpy() == ref.reference_key.to_numpy()).all()
        and (ref.selected.to_numpy() | ~follow.selected.to_numpy()).all()
        and all(
            (ref[k].to_numpy() == follow[k].to_numpy()).all()
            for k in ('history', 'study', 'unit', 'accession', 'arm', 'specimen', 'array_batch')
        )
    ):
        raise ValueError('Unmatched records')
    sources = sorted(set(follow.accession))
    if set(follow.study) != set(PANELS[panel]) or len(sources) != len(PANELS[panel]):
        raise ValueError('Missing source for panel')
    keep = native.varm['measured'][sources].all(axis=1).to_numpy()
    if int(keep.sum()) != GENES[panel]:
        raise ValueError('Panel-specific gene axis changed')
    ix = obs.index.get_indexer(ref.index.append(follow.index))
    unique, order = np.unique(ix, return_inverse=True)
    if (unique < 0).any():
        raise ValueError('Reference absent')
    values = native.X[unique, :][:, keep][order]
    if not np.isfinite(values).all() or (np.ptp(values, axis=1) == 0).any():
        raise ValueError('Missing or constant panel measurement')
    before, after = np.split(values, 2)
    relative = (rankdata(after, axis=1) - rankdata(before, axis=1)) * (100 / values.shape[1])
    follow['reference_flagged'] = ref.flagged.to_numpy()
    # Both technical panels use only previously transformed arrays.
    return ad.AnnData(
        relative.astype('float32'),
        obs=follow,
        var=native.var.loc[keep].copy(),
        layers={'assay_change': after - before, 'reference': before, 'follow_up': after},
        uns={
            'matrix': 'Percentile-point change in this panel only. Retain study and arm.',
            'panel': panel,
            'version': native.uns['version'],
            'units': 'Reference, follow_up and assay_change are in source units, for within-study use.',
        },
    )


def load(panel, *, population='selected', folder=None):
    """Return one paired observation per local history. Keep obs.unit and obs.family for all analyses."""
    import anndata as ad
    import numpy as np

    if panel not in PANELS or population not in ('selected', 'clean', 'schedule'):
        raise ValueError('Choose blood_12h or pbmc_day7, and selected, clean or schedule')
    home = Path(folder) if folder is not None else Path(__file__).resolve().parent
    path = home / ('native.h5ad' if population == 'schedule' else panel + '.h5ad')
    _verify(path)
    if population == 'schedule':
        native = ad.read_h5ad(path, backed='r')
        try:
            data = panel_data(native, panel)
        finally:
            native.file.close()
    else:
        pairs = ad.read_h5ad(path, backed='r')
        try:
            take = pairs.obs.panel == panel
            if population == 'clean':
                take &= pairs.obs.history_clean
            data = pairs[take].to_memory()
        finally:
            pairs.file.close()
    obs = data.obs
    if not (
        data.n_vars == GENES[panel]
        and data.uns['panel'] == panel
        and (obs.panel == panel).all()
        and data.var_names.is_unique
        and obs.history.is_unique
        and set(obs.study) == set(PANELS[panel])
        and set(obs.analysis_role) == {'Follow-up'}
        and obs.event.nunique() == obs.specimen.nunique() == obs.nominal_hour.nunique() == 1
        and (obs.nominal_hour == (12 if panel == 'blood_12h' else 168)).all()
        and (obs.reference_hour == 0).all()
        and (obs.specimen == ('whole blood' if panel == 'blood_12h' else 'PBMC')).all()
        and (obs.event == ('challenge' if panel == 'blood_12h' else 'vaccination')).all()
        and (population == 'schedule' or not (obs.flagged | obs.reference_flagged).any())
        and (obs.batch_status != 'multiple').all()
        and (population == 'schedule' or obs.selected.all())
        and np.isfinite(data.X).all()
        and np.isfinite(data.layers['assay_change']).all()
        and np.array_equal(data.layers['follow_up'] - data.layers['reference'], data.layers['assay_change'])
    ):
        raise ValueError('Inconsistent analysis panel')
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--folder', type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument('--panel', choices=tuple(PANELS))
    parser.add_argument('--population', choices=('selected', 'clean', 'schedule'), default='selected')
    args = parser.parse_args()
    for name in [args.panel] if args.panel else PANELS:
        a = load(name, population=args.population, folder=args.folder)
        print(f'{name} ({args.population})  {a.n_obs} paired observations × {a.n_vars:,} shared genes')
        for unit, part in a.obs.groupby('unit', observed=True, sort=True):
            print('  ', unit, part.arm.iloc[0], len(part))
    print(
        'Keep study strata separate. X is change in percentile points. Compare assay_change within source only.'
    )


if __name__ == '__main__':
    main()
