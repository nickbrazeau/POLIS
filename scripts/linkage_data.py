#!/usr/bin/env python3
"""Build or verify the private clinical sidecars. Never write person-level data into the catalog."""

import argparse
from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import tempfile

from catalog import require
import host_collection as collection
from host_data import digest
import linkage_sources as src
from materials import private
from screening import as_csv

BASE = src.BASE
CANON = 'GSE73072'
GROUP = 'P0001'
VACCINE = 'GSE159884'
DAYS = src.DAYS
# The first draw on each of the seven reported follow-up schedules, as labeled in
# GSE73072 and Liu Fig. 2a,c. This is a declared lookup, never a nearest-time join.
FOLLOWUP = {22: 1, 46: 2, 70: 3, 94: 4, 118: 5, 142: 6, 166: 7}
REFERENCE = {-23: -1, 0: 0}
COHORT_COUNTS = {'P0001': 355, 'P0002': 477, 'P0003': 386, 'P0004': 482}
INDEX_COLUMNS = (
    'sample_key',
    'accession',
    'label_key',
    'catalog_links',
    'visit',
    'nominal_hours',
    'reference_event',
    'exposure_group',
)


def index_digest(samples):
    return sha256(
        as_csv(INDEX_COLUMNS, ({k: r[k] for k in INDEX_COLUMNS} for r in samples)).encode()
    ).hexdigest()


def load_host(host, first, lock):
    """Verify the original edition and use its actual sample keys; never mutate the H5AD."""
    checks = collection.verify_folder(host, collection.OUTPUTS)
    prov = json.loads((host / 'provenance.json').read_text())
    _, matrix = collection.source_info(first, 0, prov['edition'])
    require(
        matrix == prov['first_matrix_sha256']
        and digest(first / 'SHA256SUMS') == prov['first_manifest_sha256'],
        'First series file does not belong to this collection',
    )
    records = src.csv_rows(host / 'samples.csv')
    mapping = src.csv_rows(first / 'source_map.csv')
    require(
        len(records) == 5541
        and len(mapping) == 4275
        and checks['samples.csv'] == lock['samples_sha256']
        and digest(first / 'source_map.csv') == lock['map_sha256']
        and index_digest(records) == lock['index_sha256'],
        'Host sample build differs from the reviewed collection',
    )
    src.unique(records, lambda r: r['sample_key'])
    smap = src.unique(mapping, lambda r: r['sample_key'])
    mixed = [r for r in records if r['accession'] == CANON]
    require(Counter(r['catalog_links'] for r in mixed) == COHORT_COUNTS, 'Duke cohort counts differ')
    return records, smap


def verify_bridge(arrays, receipts, people):
    """Every person must be independently anchored in each release with identical file content."""
    proof = src.unique(receipts, lambda r: r['sample'])
    require(
        proof.keys() == src.unique(arrays, lambda r: r['sample']).keys(), 'Array checks omit or add records'
    )

    def token(x):
        r = proof[x['sample']]
        require(
            tuple(r) == src.RECEIPT_FIELDS
            and r['accession'] == x['accession']
            and re.fullmatch('[0-9a-f]{64}', r['sha256'])
            and int(r['raw_bytes']) > 0,
            'Invalid array check',
        )
        return int(r['raw_bytes']), r['sha256']

    reference = src.unique([x for x in arrays if x['accession'] == CANON], token)
    canonical = src.unique(reference.values(), lambda r: r['sample'])
    require(
        {r['person'] for r in reference.values()} == people, 'Clinical codes and combined series disagree'
    )
    links = {}
    for a in src.ARRAYS:
        subset = [r for r in arrays if r['accession'] == a]
        require({r['person'] for r in subset} == people, 'Unmatched or extra subject code')
        src.unique(subset, token)
        anchors = set()
        for r in subset:
            match = reference.get(token(r))
            if match:
                require(match['person'] == r['person'], 'Conflicting participant codes for identical array')
                anchors.add(r['person'])
                links[r['sample']] = match['sample']
        require(anchors == people, 'Participant lacks a verified independent array bridge')
    return canonical, links


def host_bridge(samples, smap, canonical):
    """Use the pinned source map. An equal ordinal in DEE3, DEE4 or DEE5 is never a bridge."""
    rows = [r for r in samples if r['accession'] == CANON and r['catalog_links'] == GROUP]
    direct = {}
    labels = defaultdict(set)
    for r in rows:
        x = smap[r['sample_key']]
        gsm = x['source_sample']
        require(
            gsm in canonical and gsm not in direct and x['value_column'] == gsm,
            'Missing or duplicate host key',
        )
        g = canonical[gsm]
        require(
            re.fullmatch(r'H3N2 DEE2 subject ' + str(g['person']), x['local_label'], re.I)
            and r['visit'] == g['visit']
            and Decimal(r['nominal_hours']) == int(g['visit'].split()[1]),
            'Submitted and retained episode or visit mismatch',
        )
        labels[g['person']].add(r['label_key'])
        direct[gsm] = r
    require(
        direct.keys() == canonical.keys()
        and all(len(v) == 1 for v in labels.values())
        and len(set.union(*labels.values())) == len(labels),
        'Non-bijective host mapping',
    )
    return direct, {p: next(iter(v)) for p, v in labels.items()}


def release_map(arrays, links, direct, labels, mirror):
    """Retain original times even when other releases round them differently."""
    output = []
    for r in arrays:
        if r['accession'] == CANON:
            continue
        ref = direct.get(links.get(r['sample']))
        output.append(
            dict(
                accession=r['accession'],
                source_sample=r['sample'],
                episode_key=labels[r['person']],
                submitted_visit=r['visit'],
                sample_key=ref['sample_key'] if ref else '',
                relation='identical_array' if ref else 'episode_only',
                combined_visit=ref['visit'] if ref else '',
            )
        )
    hr = src.unique(mirror, lambda r: r['geo_accession'])
    require(hr.keys() == direct.keys(), 'Derivative release has changed coverage')
    reverse = {v: k for k, v in labels.items()}
    for gsm, x in hr.items():
        ref = direct[gsm]
        require(
            x['study_ID'] == 'GSE73072_H3N2_DEE2'
            and re.fullmatch(r'H3N2 DEE2 subject ' + str(reverse[ref['label_key']]), x['ID'], re.I)
            and abs(24 * Decimal(x['timepoint']) - Decimal(ref['nominal_hours'])) < Decimal('0.00001'),
            'Unexpected mirror attribution or nominal time',
        )
        output.append(
            dict(
                accession='HR-VILAGE-3K3M',
                source_sample=gsm,
                episode_key=ref['label_key'],
                submitted_visit=x['timepoint'] + ' days',
                sample_key=ref['sample_key'],
                relation='mirror_geo_key',
                combined_visit=ref['visit'],
            )
        )
    src.unique(output, lambda r: (r['accession'], r['source_sample']))
    return output


def clinical_rows(table, labels):
    """One row per label and table day, including unpaired observations and left limits."""
    require(set(table) == labels.keys(), 'Clinical and RNA episode sets differ')
    rows = []
    for person in sorted(table):
        require(set(table[person]) == set(DAYS), 'Wrong day set for Table S2A')
        for day in DAYS:
            raw = table[person][day]
            status, value, limit = src.quantify_titer(raw)
            rows.append(
                dict(
                    clinical_key=f'{labels[person]}:D{day}',
                    episode_key=labels[person],
                    clinical_day=day,
                    load_nominal_hours=day * 24 if day > 0 else '',
                    specimen='nasal wash',
                    measure='reported titer',
                    unit='not stated in Table S2A',
                    as_reported=raw,
                    status=status,
                    reported_value=value,
                    upper_bound_exclusive=limit,
                    source='Huang Table S2A',
                    paired_sample_key='',
                )
            )
    return rows


def link_collection(samples, clinical, context):
    """At most one prespecified scheduled pair per day. There is no exact common timestamp."""
    lookup = src.unique(clinical, lambda x: (x['episode_key'], x['clinical_day']))
    src.unique(clinical, lambda x: x['clinical_key'])
    output = []
    pairs = []
    for r in samples:
        acc = r['accession']
        ep = r['label_key']
        record = dict(
            sample_key=r['sample_key'],
            accession=acc,
            catalog_links=r['catalog_links'],
            exposure_group=r['exposure_group'],
            rna_hours=r['nominal_hours'],
            episode_key='',
            relation='no_verified_series',
            clinical_key='',
            reason=context[acc],
        )
        if acc == CANON and r['catalog_links'] == GROUP:
            require((ep, 0) in lookup, 'Combined episode has no clinical record')
            dt = Decimal(r['nominal_hours'])
            require(dt.is_finite() and dt == int(dt), 'Invalid nominal time')
            hr = int(dt)
            day = FOLLOWUP.get(hr, REFERENCE.get(hr))
            record.update(
                episode_key=ep, relation='episode_only', reason='No prespecified draw for this hour'
            )
            if day is not None:
                t = lookup[ep, day]
                require(not t['paired_sample_key'], 'Repeated RNA draw for a single clinical result')
                t['paired_sample_key'] = r['sample_key']
                phase = 'followup_schedule' if day > 0 else 'reference_day'
                record.update(
                    relation=phase, clinical_key=t['clinical_key'], reason='Nominal schedule only'
                )
                pairs.append(
                    dict(
                        sample_key=r['sample_key'],
                        episode_key=ep,
                        clinical_key=t['clinical_key'],
                        relation=phase,
                        rna_hours=hr,
                        clinical_day=day,
                        load_nominal_hours=t['load_nominal_hours'],
                        rna_minus_load_hours=(hr - t['load_nominal_hours']) if day > 0 else '',
                        status=t['status'],
                        reported_value=t['reported_value'],
                        upper_bound_exclusive=t['upper_bound_exclusive'],
                        specimen=t['specimen'],
                        unit=t['unit'],
                    )
                )
        output.append(record)
    src.unique(output, lambda r: r['sample_key'])
    src.unique(pairs, lambda r: r['clinical_key'])
    return output, pairs


def vaccine_rows(source):
    """Separate baseline-only vaccine resource. Do not carry future measurements back to baseline."""
    unique = src.unique(source, lambda x: x[0])
    src.unique(source, lambda x: x[1])
    result = []
    for gsm, (sample, column, r) in unique.items():
        require(gsm == sample and r['subid1'] == column, 'Incorrect baseline identifier')
        for comp, floor in src.FLOORS.items():
            for day in (2, 7):
                key = f'{comp}_v{day}_logeidml'
                status, value = src.vaccine_result(r[key], comp)
                result.append(
                    dict(
                        accession=VACCINE,
                        source_sample=gsm,
                        count_column=column,
                        exposure='live attenuated vaccine',
                        rna_day=0,
                        clinical_day=day,
                        component=comp,
                        clinical_field=key,
                        unit='log10 EID50 equivalent/mL',
                        as_released=r[key],
                        floor_code=floor,
                        status=status,
                        above_floor_value=value,
                    )
                )
    src.unique(result, lambda r: (r['source_sample'], r['component'], r['clinical_day']))
    return result


def summaries(samples, clinical, pairs, aliases, vaccine):
    def tally(rows, field='status'):
        return dict(sorted(Counter(r[field] for r in rows).items()))

    def people(rows):
        return len({r['episode_key'] for r in rows})

    post = [r for r in pairs if r['relation'] == 'followup_schedule']
    reported = [r for r in post if r['status'] == 'reported']
    series = {}
    for a in sorted({r['accession'] for r in samples}):
        rows = [r for r in samples if r['accession'] == a]
        series[a] = {'rows': len(rows), **tally(rows, 'relation')}
    return {
        'collection': {
            'rows': len(samples),
            'series': series,
            'relation': tally(samples, 'relation'),
            'exposure': tally(samples, 'exposure_group'),
        },
        'duke': {
            'labels': people(clinical),
            'clinical_rows': len(clinical),
            'observed': tally(clinical),
            'with_reported': people([r for r in clinical if r['status'] == 'reported']),
            'unpaired': tally([r for r in clinical if not r['paired_sample_key']]),
            'paired': len(pairs),
            'reference': tally([r for r in pairs if r['relation'] == 'reference_day']),
            'followup': tally(post),
            'followup_episodes': people(post),
            'followup_reported_episodes': people(reported),
            'complete_followup': sum(n == 7 for n in Counter(r['episode_key'] for r in post).values()),
            'offsets': {str(h): n for h, n in Counter(r['rna_minus_load_hours'] for r in post).items()},
            'aliases': {
                a: tally([r for r in aliases if r['accession'] == a], 'relation')
                for a in sorted({r['accession'] for r in aliases})
            },
            'early_baseline_visits': tally(
                [r for r in aliases if r['accession'] == 'GSE17156' and r['submitted_visit'] == 'baseline'],
                'combined_visit',
            ),
        },
        'vaccine': {
            'rna_samples': len({r['source_sample'] for r in vaccine}),
            'followup': len(vaccine),
            'status': tally(vaccine),
            'visits': len({(r['source_sample'], r['clinical_day']) for r in vaccine}),
        },
    }


def build(inputs, host, first, lock):
    src.verify_inputs(inputs, lock['array_receipt'])
    samples, smap = load_host(host, first, lock)
    duke = src.table(inputs)
    arrays = src.arrays(inputs)
    canonical, links = verify_bridge(arrays, src.csv_rows(inputs / src.RECEIPT), set(duke))
    direct, labels = host_bridge(samples, smap, canonical)
    aliases = release_map(
        arrays, links, direct, labels, src.csv_rows(inputs / 'GSE73072_H3N2_DEE2_meta.csv')
    )
    clinical = clinical_rows(duke, labels)
    reasons = {r['accession']: r['finding'] for r in src.csv_rows(BASE / 'findings.csv')}
    coverage, pairs = link_collection(samples, clinical, reasons)
    vaccine = vaccine_rows(src.vaccine_samples(inputs))
    payload = {
        'collection_links.csv': coverage,
        'duke_series.csv': clinical,
        'duke_schedule.csv': pairs,
        'duke_releases.csv': aliases,
        'vaccine_followup.csv': vaccine,
    }
    return payload, summaries(coverage, clinical, pairs, aliases, vaccine)


README = """# Local POLIS clinical linkage

Keep this directory private. It contains coded data from published human studies. No analysis or redistribution permission is implied. The original expression collection is unchanged. Read the public linkage methods (docs/linkage.md) and the source terms before use.

Start with collection_links.csv for the complete RNA index, duke_series.csv for all daily observations, or duke_schedule.csv for the 118 follow-up and 34 reference pairs. The paired table includes 33 numeric titers, 85 results with upper bounds and 34 reference nondetections. There are no verified simultaneous specimen pairs. The study register, source checks, dispositions and risk-of-bias assessments are separate from these local files.

## Controlled infection

Use the unique sample_key to join collection_links.csv to the observation index of POLIS.h5ad. Each expression row occurs once in the same order. A blank episode_key means that the review established no quantitative clinical series for that row. A blank clinical_key is not a negative result.

Use duke_series.csv as the longitudinal outcome table. Its episode_key is the existing collection label_key for the H3N2 DEE2 subset of GSE73072 only. Each (episode_key, clinical_day) occurs once. Retain all ten table columns per episode, including unmatched visits. A numeric reported_value is a published point on the table's own scale. A below_limit result has an exclusive upper bound only. A not_detected result has neither a numerical value nor a bound. The publication does not establish an unambiguous assay unit for Table S2A. Do not convert these entries to RNA copies.

duke_schedule.csv is an optional nominal pairing. Use sample_key and clinical_key as one-to-one keys. The reference days are separate from follow-up. The 118 follow-up matches use a prespecified nominal difference of minus two hours on the published schedules. Do not interpret that difference as the actual elapsed time between draws. Daily titers have a different collection schedule from the RNA draws. No row establishes simultaneous specimen collection. Do not assign a daily result to the other draws of the same person or drop the unmatched measurements from the trajectory. A join on episode_key alone would multiply rows.

duke_releases.csv documents overlapping expression releases. A source_sample within an accession identifies an original record. identical_array means the decompressed original microarray bytes match. mirror_geo_key denotes the derivative's GEO key. episode_only leaves sample_key empty. Preserve submitted_visit and combined_visit separately. Do not count these aliases again.

## Live attenuated vaccination

vaccine_followup.csv is outside the longitudinal collection. Each RNA sample has one baseline column in the accompanying GSE159884_RawCounts.txt.gz. The count_column field names that column exactly. Each sample has six subsequent records, one per vaccine component and day. Use (source_sample, component, clinical_day) as the key. Keep vaccine shedding separate from controlled infection. No follow-up host RNA measurement is implied. The correction to Figure 3B concerns display of the plot. The source for the measurements here is the authors' table.

as_released preserves the authors' numeric coding, including values assigned to negative tests. above_floor_value is populated only for results strictly above the component's floor code. floor_code marks matches to the repeated code consistent with the published negative assignment. below_floor_review is unresolved and excluded from that field. No uncoded negative flag was assumed. Never sum the three components or treat all 492 entries as independent observations.

## Integrity

summary.json records aggregate counts. SHA256SUMS covers all other files here. The original archive and private source maps are required to recheck the links, and the numbered release evidence is recorded separately in the project. No contact or demographic fields are carried into the sidecars.
"""


def products(payload, summary, inputs):
    out = {k: as_csv(tuple(v[0]), v).encode() for k, v in payload.items()}
    out['README.md'] = README.encode()
    out['summary.json'] = (json.dumps(summary, indent=2, sort_keys=True) + '\n').encode()
    name = 'GSE159884_RawCounts.txt.gz'
    out[name] = (inputs / name).read_bytes()
    out['SHA256SUMS'] = ''.join(f'{sha256(b).hexdigest()}  {k}\n' for k, b in sorted(out.items())).encode()
    return out


def verify_private(folder, files):
    collection.verify_folder(folder, set(files) - {'SHA256SUMS'})
    for name, blob in files.items():
        require((folder / name).read_bytes() == blob, 'Rebuilt linkage differs in ' + name)


def save_private(folder, files):
    require(not folder.exists() and not folder.is_symlink(), 'Use a new destination')
    folder.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as t:
        stage = Path(t) / 'build'
        stage.mkdir(mode=0o700)
        for name, blob in files.items():
            with (stage / name).open('xb') as f:
                os.chmod(stage / name, 0o600)
                f.write(blob)
        verify_private(stage, files)
        require(not folder.exists() and not folder.is_symlink(), 'Destination appeared during build')
        stage.rename(folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('inputs', 'collection', 'first', 'out'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument(
        '--fetch', action='store_true', help='Retrieve pinned public sources including human array checks'
    )
    parser.add_argument(
        '--verify', action='store_true', help='Recompute and compare an existing folder without editing it'
    )
    args = parser.parse_args()
    os.umask(0o077)
    paths = (args.inputs, args.collection, args.first, args.out)
    require(not any(p.is_symlink() for p in paths), 'Symlink in local build arguments')
    source, host, first, out = map(private, paths)
    require(
        len({source, host, first, out}) == 4
        and all(
            not a.is_relative_to(b) for a in (source, out) for b in (source, host, first, out) if a != b
        )
        and not any(
            b.is_relative_to(a) for a in (source, out) for b in (source, host, first, out) if a != b
        ),
        'Use separate local directories',
    )
    require(args.verify or not out.exists(), 'Use a new destination or verify existing output')
    lock = json.loads((BASE / 'lock.json').read_text())
    if source.exists():
        require(
            source.is_dir() and not source.stat().st_mode & 0o077, 'Use owner-only permissions for inputs'
        )
    if args.fetch:
        src.fetch(source, lock['array_receipt'])
    payload, summary = build(source, host, first, lock)
    require(
        summary == json.loads((BASE / 'results.json').read_text()),
        'New findings require a versioned review',
    )
    files = products(payload, summary, source)
    if not args.verify:
        save_private(out, files)
    verify_private(out, files)
    print(
        f'Verified {summary["collection"]["rows"]:,} expression rows, {summary["duke"]["clinical_rows"]} '
        f'daily results and {summary["vaccine"]["followup"]} separate vaccine follow-up entries.'
    )


if __name__ == '__main__':
    main()
