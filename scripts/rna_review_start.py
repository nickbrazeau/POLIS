#!/usr/bin/env python3
"""Read a frozen POLIS RNA matrix with the matching provenance review. No network operations."""

from argparse import ArgumentParser
from hashlib import sha256
import os
from pathlib import Path
import re

REVIEW = '__REVIEW_DIGEST__'
BUNDLE = '__BUNDLE_DIGEST__'
ANALYSIS = 'POLIS-RNA-analysis-2026-12-28'
VIEWS = {
    'paired': (2768, 7222),
    'profiles': (3175, 7222),
    'native': (3427, 38047),
    'blood_12h': (28, 9956),
    'pbmc_day7': (172, 17794),
}


def check_file(path, expected):
    if not path.is_file() or path.is_symlink() or not re.fullmatch('[a-f0-9]{64}', expected):
        raise ValueError('Use the verified private review and original analysis folders')
    if os.name == 'posix' and (path.stat().st_mode | path.parent.stat().st_mode) & 0o077:
        raise ValueError('Keep private analysis folders and files owner-only')
    h = sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            h.update(block)
    if h.hexdigest() != expected:
        raise ValueError('Changed file ' + path.name)


def attach(data, metadata):
    """Validate a key-based many-view join. Never modify original study labels or references."""
    for frame in (metadata, data.obs):
        if not frame.index.is_unique or frame.index.hasnans:
            raise ValueError('Missing or duplicated profile key')
    if not data.obs.index.isin(metadata.index).all():
        raise ValueError('A matrix row has no review')
    match = metadata.loc[data.obs.index]
    for field in ('history', 'study', 'arm', 'selected'):
        if not (data.obs[field].astype(str).to_numpy() == match[field].astype(str).to_numpy()).all():
            raise ValueError('Review and matrix differ on ' + field)
    columns = [k for k in match if k.startswith('review_')]
    if not columns or set(columns) & set(data.obs) or 'polis_review' in data.uns:
        raise ValueError('Missing or duplicate review fields')
    flags = match['review_open_assignment']
    if not flags.isin(['True', 'False']).all():
        raise ValueError('Missing review status')
    data.obs = data.obs.join(match[columns], how='left', validate='one_to_one')
    data.obs['review_open_assignment'] = flags == 'True'
    if 'review_has_selected_day21' in columns:
        # Leave non-applicable visits missing. The strings "no" and "False" are truthy in Python.
        for field in (
            'review_has_selected_day21',
            'review_has_selected_after_day21',
            'review_day21_pair_available',
            'review_imperial_gap_verified',
        ):
            if not match[field].isin(['yes', 'no', '']).all():
                raise ValueError('Invalid visit status')
            data.obs[field] = match[field].map({'yes': True, 'no': False}).astype('boolean')
        for field in (
            'review_cvia_group_number',
            'review_imperial_followup_day',
        ):
            data.obs[field] = match[field].mask(match[field] == '').astype('Int64')
    data.uns['polis_review'] = {
        'edition': '2026-12-28.3',
        'review_digest': REVIEW,
        'bundle_manifest': BUNDLE,
        'scope': 'Study provenance only. Keep unit, arm, specimen, history, batch and source visit definitions.',
    }
    return data


def load(view='paired', *, omit_open=False, folder=None, bundle=None):
    """Keep every original observation unless omit_open=True excludes entire cohorts with open assignments."""
    if not isinstance(omit_open, bool):
        raise TypeError('omit_open must be True or False')
    import anndata as ad
    import pandas as pd

    if view not in VIEWS:
        raise ValueError('Unknown analysis view')
    here = Path(folder) if folder else Path(__file__).resolve().parent
    original = Path(bundle) if bundle else here.parent / ANALYSIS
    for p in (here, original):
        if not p.is_dir() or p.is_symlink():
            raise ValueError('Review and analysis folders must be present')
    source = original / (view + '.h5ad')
    manifest = original / 'SHA256SUMS'
    check_file(manifest, BUNDLE)
    check_file(here / 'review.csv', REVIEW)
    matching = [
        line.split('  ')[0]
        for line in manifest.read_text(encoding='utf-8').splitlines()
        if line.endswith('  ' + source.name)
    ]
    if len(matching) != 1:
        raise ValueError('Missing view in original manifest')
    check_file(source, matching[0])
    metadata = pd.read_csv(here / 'review.csv', dtype=str, keep_default_na=False, index_col='sample_key')
    data = ad.read_h5ad(source)
    if len(metadata) != 3427 or data.shape != VIEWS[view]:
        raise ValueError('Wrong analysis release')
    attach(data, metadata)
    if omit_open:
        data = data[~data.obs.review_open_assignment].copy()
    data.uns['polis_review']['omit_open'] = omit_open
    return data


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--view', choices=tuple(VIEWS), default='paired')
    parser.add_argument(
        '--omit-open', action='store_true', help='Omit all four cohorts with open assignments'
    )
    parser.add_argument('--bundle', type=Path)
    args = parser.parse_args()
    a = load(args.view, omit_open=args.omit_open, bundle=args.bundle)
    print(args.view, a.n_obs, 'observations,', a.obs.history.nunique(), 'histories,', a.n_vars, 'genes')
    for unit, part in a.obs.groupby('unit', observed=True, sort=True):
        print(unit, len(part), part.review_status.iloc[0])
    print('Keep cohorts separate. Check review_limit and assignment_basis before comparisons.')
