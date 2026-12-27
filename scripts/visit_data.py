#!/usr/bin/env python3
"""Extend the checked private linkage folder with Walters days and a separate FLU010 assay audit."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import os
from pathlib import Path

from catalog import require
import flu010_keys
from host_collection import verify_folder
from host_data import digest
import linkage_data as prior
from linkage_sources import csv_rows, unique
from materials import private
from screening import as_csv
import visit_sources as sources
import walters_measurement as measurement
import walters_visits

BASE = sources.BASE
CARRIED = {
    'duke_releases.csv',
    'duke_series.csv',
    'duke_schedule.csv',
    'vaccine_followup.csv',
    'GSE159884_RawCounts.txt.gz',
}


def extend_index(rows, samples, links):
    update = unique(links, lambda x: x['sample_key'])
    for row, sample in zip(rows, samples, strict=True):
        require(
            all(
                row[k] == sample[k]
                for k in ('sample_key', 'accession', 'catalog_links', 'exposure_group')
            )
            and row['rna_hours'] == sample['nominal_hours'],
            'Index order or host labels changed',
        )
        if sample['accession'] in walters_visits.TISSUE:
            item = update.pop(row['sample_key'])
            require(
                row['relation'] == 'no_verified_series'
                and not row['clinical_key']
                and not row['episode_key']
                and item['accession'] == row['accession'],
                'Unexpected pre-existing link or tissue',
            )
            row.update({k: item[k] for k in ('episode_key', 'relation', 'clinical_key')})
            row['reason'] = (
                'Walters S1, same study day only'
                if item['clinical_key']
                else 'Walters S1 has no day 5 column'
            )
    require(not update, 'Extra Walters sample')
    return rows


def coverage(rows, old):
    def counts(items):
        return dict(sorted(Counter(x['relation'] for x in items).items()))

    series = {}
    for a in sorted(old['series']):
        here = [x for x in rows if x['accession'] == a]
        series[a] = dict(rows=len(here), **counts(here))
    return dict(
        rows=len(rows),
        series=series,
        relation=counts(rows),
        exposure=dict(Counter(x['exposure_group'] for x in rows)),
    )


MEASUREMENT_GUIDE = """## Walters qPCR interpretation • 2026-12-27.6

The scale field now gives the published GAPDH-normalized 40 − ΔCt scale and the S1 heading. Both entries above 40 also occur in S16. Neither raw Ct component is available here to reproduce the calculation. Keep the original numbers without an additional log, conversion to copies or replacement of zeros.

The measurement audit in walters_measurement.json covers 296 unique visits. Of 168 numeric zeros, 12 coincide with a positive result on the separate FilmArray panel. The clinical panel cannot define the qPCR code. Zeros appear in supplementary Figure S6, but keeping every S1 value cannot reproduce the day 3 median for the one-day shedding group in Figure 3A. The authors' inclusion rules remain unclear. Keep status=zero_unresolved. A blank nonzero_value alone says nothing about detection or missingness.

Study design lists 148 qRT-PCR samples. The 296 spreadsheet entries span four days and include 30 nonzero readings outside days 1 and 3. Do not infer which visits were tested or treat 296 as the number of successful tests.

"""

GUIDE = """## Walters and FLU010 • 2026-12-27.5

Keep all files private. This update preserves Duke and vaccine data from the previous verified folder. No changes to the host collection, original eligibility, analysis permissions or risk assessments are implied. See docs/linkage.md.

Start with walters_series.csv. It contains one row for each of 296 clinical visits. Each clinical_key occurs once. A single observation can have a PBMC and a nasal sample. The two strict sample columns point directly to sample_key in the original expression collection. A blank tissue key means no qualifying RNA draw in that tissue. The two tissues have different source group dictionaries. Use the checked arm field.

walters_samples.csv retains all 617 RNA rows. relation=study_day means same participant and scheduled day only. The 67 day-5 PBMC samples have an episode_key but no clinical_key. Four RNA rows span two repeated PBMC person-days. All repeats stay visible, with no automatic choice. walters_strict_pairs.csv contains 541 RNA samples passing the pre-existing strict filter with a clinical visit. Its key is sample_key. Clinical values repeat across tissues. Use the unique clinical_key for visit counts and episode_key for within-person dependence. Never join on person alone. In walters_series.csv, complete_both_strict=True selects all 216 clinical visits for the 54 people with both qualifying tissues on all four days. This flag depends only on RNA availability. It does not resolve zero codes, remove selection bias or grant approval for use.

as_reported preserves the stored S1 decimal. S1 labels the measure 40-Ct and the methods describe 40 minus delta Ct. Retain the authors' scale. Conversion to copies per volume, pooling with Duke and treating baseline readings as infection outcomes would all require additional evidence. The 168 literal zeros have an unresolved meaning. nonzero_value intentionally leaves them blank. It is neither an infection flag nor an analysis selection. s16_checked identifies the 60 rows corroborated by the Figure 3 workbook, a subset of S1.

flu010_assays.csv is a separate assay inventory. It contains 755 bulk columns and 44 single-cell records, without any clinical assignment. The isolate label is an archive field of unconfirmed scope. The treatment code applies to the submitted record. The two RNA data sets have different sample identifiers. Never use library_name as a substitute for sample_alias. library_as_alias_check describes the disagreement that substitution would cause. A shared accessibility label has no clinical implication.

flu010_excluded_comments.csv holds six older code comments in quarantine for source review only. A separate 12-aliquot list corroborates the archive labels. It supplies no independent category confirmation. Exclude every row from analysis. No daily values, participant mapping, final author selection, or verified load classes are assigned. A cumulative QPCRAUC would require its own table. It is not an amount at baseline or day 28.

"""

REQUEST = """# Draft for the FLU010 data custodian

Unsent. Use an approved transfer and access process for any participant-level information.

Subject — De-identified FLU010 assay and clinical visit keys for a reproducibility review

We are reviewing which published host RNA visits can be linked to the reported clinical measurements in FLU010 (PMID 40966076). Could you point us to an approved release or application process for the following minimal coded fields?

- The public GEO count-column or single-cell BioSample identifier, original aliquot, a study-scoped subject code shared with the clinical release, period, scheduled day and assigned arm. Please indicate how library names, sample aliases and isolate fields relate.
- The retained QC list, repeated-sample decisions and actual pairs for the principal placebo comparison and the separate vaccinated comparators. An earlier analysis archive includes six commented labels. We have excluded them pending confirmation of the final assignments.
- A coded visit table with subject, period, day or time window, measurement, units and flags for missing, censored, zero-coded and repeated results. If Dryad's admb.xlsx is appropriate, a validated key and dictionary for that release would help.
- Separately, the final QPCRAUC variable and category definitions, if shareable, including analysis population and time window.

We do not need names, calendar dates, demographics, free-text notes, genomic reads or other direct identifiers. Please advise on access terms and any restrictions on use. Thank you.
"""


WALTERS_REQUEST = """# Draft for the Walters study team

Unsent. This is a request for the measurement dictionary and study documentation only.

Subject — Interpreting the Phase 2 viral RNA entries in supplemental files S1 and S16

We are reviewing the public records accompanying PMID 40768601. Could you clarify three details?

- Does the 40-Ct heading in the Phase 2 S1 columns represent the normalized 40 minus delta Ct readout described in the methods? What do literal zero entries mean, including at baseline? Are separate missing and below-detection flags available?
- Which inclusion rule defines the 69 participants in Figure 3A relative to the 74 rows in S1? Do the relevant clinical and RNA labels indicate the same scheduled visit, or is specimen timing available separately?
- Can you confirm which registration corresponds to the 2019 cohort and how it relates to the cited registration?

A reference to the appropriate documentation would be sufficient. No personal identifiers or raw participant records are requested. Thank you.
"""


MEASUREMENT_REQUEST = """# Draft for the Walters study team

Unsent. This is a request for documentation only.

Subject — Reporting scale and zero codes in supplemental files S1 and S16

We are reviewing the public records for PMID 40768601. Could you clarify the following points or direct us to a data dictionary?

- S1 uses the heading 40-Ct. The methods and Figure S6 caption describe GAPDH-normalized 40 − ΔCt. Two S1 entries above 40 recur in S16. Does the published formula apply to every nonzero entry in both files? Is there any additional transformation behind the log2 label in Figure 3A?
- The study design reports 148 qRT-PCR samples. S1 contains 296 numeric entries across four visits. Which specimens, visits and counting unit does 148 describe? How many tests were performed and reportable at each visit?
- How were numeric zeros assigned on each of days −1, 1, 3 and 7? Do they distinguish no detectable signal, results below a reporting threshold, unavailable specimens, invalid tests and unperformed tests? Are separate reason flags or aggregate counts available?
- Figure S6 shows points at zero. Figure 3A and Figure S6 each report 69 participants, while S1 contains 74. Which inclusion rules and day-specific denominators apply to each panel? How did the authors handle zeros in the plots and statistics?
- Could you confirm the registration for this cohort and whether a common day label indicates a common collection time?

We do not need participant identifiers, individual results, specimens or raw readings. A reference to the reporting rules would be sufficient. Thank you.
"""


def annotate_measurement(payload, audit):
    """Only the scale label changes. Fail if either private table has lost a zero flag."""
    for filename in ('walters_series.csv', 'walters_strict_pairs.csv'):
        for row in payload[filename]:
            raw = row['as_reported']
            status = walters_visits.result(raw)
            require(
                row['status'] == status
                and row['nonzero_value'] == (raw if status == 'reported_nonzero' else ''),
                'Walters status or original entry changed',
            )
            row['scale'] = audit['published_scale']


def build(inputs, host, first, previous, expected, measurement_review=False):
    verify_folder(previous, CARRIED | {'collection_links.csv', 'README.md', 'summary.json'})
    require(digest(previous / 'SHA256SUMS') == expected, 'Unverified earlier private package')
    old = json.loads((previous / 'summary.json').read_text())
    require(old == json.loads((prior.BASE / 'results.json').read_text()), 'Earlier release differs')
    samples, smap = prior.load_host(host, first, json.loads((prior.BASE / 'lock.json').read_text()))
    payload, walters = walters_visits.build(inputs, samples, smap)
    assays, flu = flu010_keys.build(inputs)
    payload.update(assays)
    rows = extend_index(
        csv_rows(previous / 'collection_links.csv'), samples, payload['walters_samples.csv']
    )
    payload['collection_links.csv'] = rows
    summary = {**old, 'collection': coverage(rows, old['collection']), 'walters': walters, 'flu010': flu}
    out = {k: (previous / k).read_bytes() for k in CARRIED}
    if measurement_review:
        audit = measurement.verify(inputs)
        annotate_measurement(payload, audit)
        out['walters_measurement.json'] = (measurement.BASE / 'audit.json').read_bytes()
    out.update({k: as_csv(tuple(v[0]), v).encode() for k, v in payload.items()})
    out['summary.json'] = (json.dumps(summary, indent=2, sort_keys=True) + '\n').encode()
    guide = (MEASUREMENT_GUIDE if measurement_review else '') + GUIDE
    out['README.md'] = prior.README.replace(
        'Keep this directory private.', guide + '## Earlier linkage\n\nKeep this directory private.'
    ).encode()
    out['flu010_request.md'] = REQUEST.encode()
    out['walters_request.md'] = (MEASUREMENT_REQUEST if measurement_review else WALTERS_REQUEST).encode()
    out['SHA256SUMS'] = ''.join(
        f'{sha256(blob).hexdigest()}  {k}\n' for k, blob in sorted(out.items())
    ).encode()
    return out, summary


def folders(paths):
    require(not any(p.is_symlink() for p in paths), 'Linked build argument')
    values = list(map(private, paths))
    require(
        all(
            not a.is_relative_to(b) for i, a in enumerate(values) for j, b in enumerate(values) if i != j
        ),
        'Use separate private directories',
    )
    if values[0].exists():
        require(values[0].is_dir() and not values[0].stat().st_mode & 0o077, 'Use owner-only inputs')
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ('inputs', 'collection', 'first', 'previous', 'out')
    for name in names:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument(
        '--fetch',
        action='store_true',
        help='Fetch only the public files and metadata listed in files.csv',
    )
    parser.add_argument(
        '--verify', action='store_true', help='Recompute and compare an existing private build'
    )
    parser.add_argument(
        '--measurement-review',
        action='store_true',
        help='Verify the Walters measurement review and include updated scale labels and documentation',
    )
    args = parser.parse_args()
    os.umask(0o077)
    inputs, host, first, previous, out = folders([getattr(args, k) for k in names])
    require(args.verify or not out.exists(), 'Use a new output directory or --verify')
    lock = sources.freeze()
    sources.verify_inputs(inputs, args.fetch)
    files, summary = build(
        inputs, host, first, previous, lock['previous_manifest_sha256'], args.measurement_review
    )
    require(
        summary == json.loads((BASE / 'results.json').read_text()),
        'Changed visit results require review',
    )
    if not args.verify:
        prior.save_private(out, files)
    prior.verify_private(out, files)
    w = summary['walters']
    print(
        f'Verified {w["clinical_visits"]} Walters clinical visits, {w["strict_pairs"]} strict RNA matches, '
        f'{summary["flu010"]["confirmed_run_records"]} FLU010 RNA and accessibility records. '
        'No clinical values assigned to FLU010.'
    )


if __name__ == '__main__':
    main()
