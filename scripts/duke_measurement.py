"""Duke DEE2. Verify the published scale and keep reported hours distinct from timestamps."""

import argparse
from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import os
import re

from catalog import DATA, public_url, require
import duke_sources as source
import host_collection
import linkage_data as old
import linkage_sources as ls
from screening import as_csv
from visit_data import folders
import walters_measurement as walters

BASE = DATA / 'review/history/2026-12-27.7/duke'
EDITION = BASE.parent.name
SCALE = 'log10(TCID50/mL)'
TABLE = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC5126380/#T1'
ALIAS = 'GSE52428'
NOTE = 'Verify the longer subject codes, the conflicting day and actual collection timestamps.'
PREVIOUS = {
    'README.md',
    'collection_links.csv',
    'duke_releases.csv',
    'duke_series.csv',
    'duke_schedule.csv',
    'vaccine_followup.csv',
    'GSE159884_RawCounts.txt.gz',
    'walters_measurement.json',
    'walters_series.csv',
    'walters_samples.csv',
    'walters_strict_pairs.csv',
    'summary.json',
    'flu010_assays.csv',
    'flu010_excluded_comments.csv',
    'flu010_request.md',
    'walters_request.md',
}


def compare_points(huang, companion):
    """Cross-check the log scale on actual reprints, retaining all original qualifiers."""
    for key, value in companion.items():
        require(key in huang, 'Unknown companion subject or day')
        status, point, _ = ls.quantify_titer(huang[key])
        require(status == 'reported' and Decimal(point) == value, 'Companion titer mismatch or censored cell')


def archive_hours(rows, companion):
    """Require direct subject, day and specimen agreement. Never repair longer codes or dates."""
    direct = {}
    conflicts = set()
    candidates = set()
    names = {}
    for r in rows:
        host = re.fullmatch(r'Flu(\d{3,4})', r['host_subject_id'], re.I)
        tag = re.fullmatch(r'(1\d{3})_Day_([1-7])', r['isolate'])
        label = re.fullmatch(r'(\d+\.5) hours \(Day ([1-7])\)', r['description'])
        require(host and tag and label, 'Unknown archive format')
        code = int(host[1])
        day = int(tag[2])
        # The common suffix is a consistency check, never authority to translate a longer code.
        suffix = int(tag[1][1:])
        candidate = (suffix, day)
        require(
            candidate in companion and candidate not in candidates and names.setdefault(suffix, code) == code,
            'Unmatched, repeated or inconsistent archive labels',
        )
        candidates.add(candidate)
        if len(host[1]) == 4:
            require(code == int(tag[1]) and day == int(label[2]), 'Unexpected long-code record')
            continue
        require(code == suffix, 'Short subject ID disagrees with archive alias')
        if day != int(label[2]):
            conflicts.add(candidate)
            continue
        direct[code, day] = Decimal(label[1])
    require(candidates == companion.keys(), 'Archive does not cover the printed subset')
    return direct, conflicts


def release_labels(arrays, receipt, aliases, people):
    """Connect private episode labels to the checked clinical codes via identical human arrays."""
    canonical, matches = old.verify_bridge(arrays, receipt, people)
    files = ls.unique(arrays, lambda a: a['sample'])
    selected = [r for r in aliases if r['accession'] == ALIAS]
    require(
        {r['source_sample'] for r in selected} == {a['sample'] for a in arrays if a['accession'] == ALIAS},
        'Incomplete fractional-hour release',
    )
    samples = ls.unique(selected, lambda r: r['sample_key'])
    codes = {}
    hours = {}
    for sample, r in samples.items():
        item = files[r['source_sample']]
        parent = canonical[matches[item['sample']]]
        require(
            item['accession'] == ALIAS
            and r['relation'] == 'identical_array'
            and item['visit'] == r['submitted_visit']
            and parent['visit'] == r['combined_visit']
            and codes.setdefault(r['episode_key'], item['person']) == item['person'],
            'Conflicting GSE52428 array or episode label',
        )
        m = re.fullmatch(r'(\d+\.5) hours', item['visit'])
        if m:
            hours[sample] = (item['person'], Decimal(m[1]))
    require(len(codes) == len(people) and set(codes.values()) == people, 'Incomplete episode bridge')
    return codes, hours


def support(keys):
    visits = Counter(person for person, _ in keys)
    return {
        'pairs': len(keys),
        'people': len(visits),
        'people_with_repeats': sum(n >= 2 for n in visits.values()),
    }


def classify(huang, companion, archive, series, codes, hours):
    """One evidence row per original clinical key. No extra visits, interpolation or recoding."""
    compare_points(huang, companion)
    direct, conflicts = archive_hours(archive, companion)
    clinical = ls.unique(series, lambda r: (codes[r['episode_key']], int(r['clinical_day'])))
    ls.unique(series, lambda r: r['clinical_key'])
    ls.unique([r for r in series if r['paired_sample_key']], lambda r: r['paired_sample_key'])
    require(clinical.keys() == huang.keys(), 'Earlier clinical keys changed')
    numeric = set()
    out = []
    for key, r in clinical.items():
        subject, day = key
        sample = r['paired_sample_key']
        status, value, upper = ls.quantify_titer(huang[key])
        require(
            r['as_reported'] == huang[key]
            and r['specimen'] == 'nasal wash'
            and (r['status'], r['reported_value'], r['upper_bound_exclusive']) == (status, value, upper),
            'Original titer, specimen or qualifier differs',
        )
        if sample and day > 0 and status == 'reported':
            numeric.add(key)
        unit = 'no_amount' if status == 'not_detected' else 'table_inference'
        if key in companion:
            require(key in numeric, 'Companion result lacks the verified scheduled RNA sample')
            unit = 'companion_table'
        rna = ''
        if sample in hours:
            who, rna = hours[sample]
            require(who == subject and day > 0, 'Fractional hour matched the wrong episode or visit')
        timing = 'unpaired' if not sample else ('reference' if day <= 0 else 'schedule_only')
        nasal = ''
        if key in direct:
            nasal = direct[key]
            require(nasal == rna, 'Nasal and blood labels disagree or no identical blood array')
            timing = 'same_reported_hour'
        elif key in conflicts:
            timing = 'day_conflict'
        out.append(
            dict(
                clinical_key=r['clinical_key'],
                sample_key=sample,
                scale_evidence=unit,
                supported_scale=SCALE if unit != 'no_amount' else '',
                timing_evidence=timing,
                rna_reported_hours_gse52428=rna,
                nasal_reported_hours=nasal,
                simultaneous_collection_verified='no',
            )
        )
    same = set(direct)
    require(same <= companion.keys() <= numeric, 'Invalid evidence subset')
    audit = dict(
        scale=SCALE,
        source_rows=len(out),
        numeric_followup=support(numeric),
        reprinted=support(companion),
        same_reported_hour=support(same),
        inferred_numeric_pairs=len(numeric - companion.keys()),
        fractional_rna_pairs=sum(bool(r['rna_reported_hours_gse52428']) for r in out),
        long_code_unresolved=len(archive) - len(same) - len(conflicts),
        conflicting_days=len(conflicts),
        confirmed_timestamps=0,
        upper_bounds=sum(r['status'] == 'below_limit' for r in series),
        nondetections=sum(r['status'] == 'not_detected' for r in series),
    )
    return out, audit


def recompute(previous, original, inputs, companion):
    """Re-read Huang independently of the old output and verify the existing RNA bridge."""
    earlier = json.loads((ls.BASE / 'lock.json').read_text())
    ls.verify_inputs(original, earlier['array_receipt'])
    table = ls.table(original)
    huang = {(person, day): raw for person, days in table.items() for day, raw in days.items()}
    codes, hours = release_labels(
        ls.arrays(original),
        ls.csv_rows(original / ls.RECEIPT),
        ls.csv_rows(previous / 'duke_releases.csv'),
        set(table),
    )
    return classify(
        huang,
        companion,
        ls.csv_rows(inputs / source.TIMES),
        ls.csv_rows(previous / 'duke_series.csv'),
        codes,
        hours,
    )


def validate(audit, duke):
    def count(n, people, repeats):
        return {'pairs': n, 'people': people, 'people_with_repeats': repeats}

    expected = dict(
        scale=SCALE,
        source_rows=170,
        numeric_followup=count(33, 13, 11),
        reprinted=count(12, 7, 4),
        same_reported_hour=count(9, 6, 3),
        inferred_numeric_pairs=21,
        fractional_rna_pairs=67,
        long_code_unresolved=2,
        conflicting_days=1,
        confirmed_timestamps=0,
        upper_bounds=85,
        nondetections=51,
    )
    require(
        audit == expected
        and audit['source_rows'] == duke['clinical_rows']
        and audit['numeric_followup']['people'] == duke['followup_reported_episodes']
        and audit['numeric_followup']['pairs'] == duke['followup']['reported']
        and audit['upper_bounds'] == duke['followup']['below_limit'] == duke['observed']['below_limit']
        and audit['nondetections'] == duke['observed']['not_detected']
        and audit['reprinted']['pairs'] + audit['inferred_numeric_pairs'] == duke['followup']['reported']
        and audit['same_reported_hour']['pairs'] + audit['long_code_unresolved'] + audit['conflicting_days']
        == audit['reprinted']['pairs'],
        'Duke unit, timing or clinical totals differ',
    )


def frozen(snapshot):
    lock = json.loads((BASE / 'freeze.json').read_text())
    names = {'sources.csv', 'audit.json'}
    require(
        snapshot.get('duke_version') == lock['edition'] == EDITION
        and lock['measurement_version'] == snapshot.get('measurement_version') == walters.EDITION
        and lock['linkage_version'] == snapshot.get('linkage_version') == ls.BASE.parent.name
        and lock['linkage_sha256'] == sha256((ls.BASE / 'freeze.json').read_bytes()).hexdigest()
        and lock['measurement_sha256'] == sha256((walters.BASE / 'freeze.json').read_bytes()).hexdigest()
        and re.fullmatch('[0-9a-f]{64}', lock['previous_manifest_sha256'])
        and re.fullmatch('[0-9a-f]{40}', lock['prior'])
        and lock['files'].keys() == names
        and not BASE.is_symlink()
        and {p.name for p in BASE.iterdir() if not p.name.startswith('.')} == names | {'freeze.json'}
        and all(
            not (BASE / k).is_symlink() and sha256((BASE / k).read_bytes()).hexdigest() == v
            for k, v in lock['files'].items()
        ),
        'Changed Duke evidence archive',
    )
    receipts = ls.unique(ls.csv_rows(BASE / 'sources.csv'), lambda r: r['file'])
    ls.unique(receipts.values(), lambda r: r['url'])
    require(
        receipts.keys()
        == {
            source.ARTICLE,
            source.PDF,
            source.TIMES,
            'Huang-S2.pdf',
            'Huang.xml',
            'Liu-F2.jpg',
            'Liu.xml',
            'Zaas.xml',
            'Woods.xml',
            'notices.json',
        }
        and all(
            public_url(r['url'])
            and r['scope']
            and int(r['bytes']) > 0
            and r['retrieved_utc'].endswith('+00:00')
            and re.fullmatch('[0-9a-f]{64}', r['sha256'])
            for r in receipts.values()
        )
        and receipts[source.ARTICLE]['url'] == source.PMC + '.xml'
        and receipts[source.PDF]['url'] == source.PMC + '.pdf',
        'Changed Duke sources',
    )
    oldfiles = ls.unique(ls.manifest(), lambda r: r['file'])
    for current, prior in [('Huang-S2.pdf', ls.S2), ('Liu-F2.jpg', '12859_2016_889_Fig2_HTML.jpg')]:
        require(
            all(receipts[current][k] == oldfiles[prior][k] for k in ('bytes', 'sha256')),
            'Duke assessment does not use the earlier source',
        )
    return lock, receipts


def evidence(snapshot, duke):
    frozen(snapshot)
    audit = json.loads((BASE / 'audit.json').read_text())
    validate(audit, duke)
    return audit


GUIDE = """## Duke DEE2 measurement review • 2026-12-27.7

Join duke_evidence.csv to duke_series.csv by clinical_key, once per clinical observation. The optional sample_key is the original scheduled RNA sample and stays empty on unmatched observations. All 170 clinical observations, the 118 follow-up pairs and the original source labels remain unchanged. Use duke_measurement.json for aggregate checks.

- scale_evidence. Use companion_table for the 12 numeric pairs explicitly reprinted on a log10(TCID50/mL) scale in Sobel Leonard Table 1. The remaining 21 numeric pairs, one unpaired numeric result and 85 upper limits have table_inference. For no_amount the supported_scale is blank. Preserve the source-specific limits, qualifiers and nondetections. Never log the published values again or treat them as RNA copies.
- timing_evidence. same_reported_hour means that the nasal archive description agrees with the fractional GSE52428 RNA label for the same person and day. Nine such matches involve six people, three with repeats. Only these rows receive a nasal_reported_hours field. Both hours are labels. Specimen timestamps are unverified. Use rna_reported_hours_gse52428 only for the matching array. Two longer identifiers stay unlinked. day_conflict withholds the contradictory nasal time. schedule_only records have no confirmed matching nasal hour. reference and unpaired preserve their original status.
- The old nominal offset comes from day number times 24 and whole-hour RNA labels. It is not an observed lag. The 12 reprinted pairs are a selected subset of the same cohort. Do not count them twice or assume that they represent the other visits.

"""


REQUEST = """# Clarification of published Duke DEE2 measurements

Unsent draft for the study team

We are reviewing the measurements in Huang et al., Table S2A (PMID 21901105). Twelve subject-day entries agree exactly with the sample quantity column in Sobel Leonard et al., Table 1 (PMID 27707932).

Could you confirm whether every nasal wash titer and upper limit in S2A uses log10(TCID50/mL), including the one different upper limit? How should the separate nondetection entries be read?

Could you clarify whether the fractional hours in GSE52428 and the nasal sample descriptions represent planned visits, rounded labels or recorded times? If available, a de-identified table of elapsed collection times by study code, study day and specimen type would be helpful.

Two nasal specimens use a longer subject code. Does the leading digit designate the study? One specimen has a day 6 alias and isolate but its description indicates day 1. Which day and hour should be used? The sample records give 2008 and Liu Table 1 lists 2009 for DEE2. Could you clarify which year refers to collection? A coding note is sufficient. Please omit names, dates of birth, calendar dates and other identifying information.
"""


def private_files(previous, rows, audit):
    out = {name: (previous / name).read_bytes() for name in PREVIOUS}
    out['duke_evidence.csv'] = as_csv(tuple(rows[0]), rows).encode()
    out['duke_measurement.json'] = (BASE / 'audit.json').read_bytes()
    out['duke_request.md'] = REQUEST.encode()
    first, rest = out['README.md'].decode().split('\n\n', 1)
    out['README.md'] = (first + '\n\n' + GUIDE + rest).encode()
    summary = json.loads(out['summary.json'])
    summary['duke']['measurement'] = audit
    out['summary.json'] = (json.dumps(summary, indent=2, sort_keys=True) + '\n').encode()
    out['SHA256SUMS'] = ''.join(
        f'{sha256(data).hexdigest()}  {name}\n' for name, data in sorted(out.items())
    ).encode()
    return out


def build(inputs, original, previous, fetch=False):
    snapshot = json.loads((DATA / 'review/snapshot.json').read_text())
    lock, receipts = frozen(snapshot)
    host_collection.verify_folder(previous, PREVIOUS)
    require(
        sha256((previous / 'SHA256SUMS').read_bytes()).hexdigest() == lock['previous_manifest_sha256'],
        'Expected the reviewed Walters measurement release',
    )
    earlier = json.loads((previous / 'summary.json').read_text())['duke']
    companion = source.inputs(inputs, receipts, fetch)
    rows, audit = recompute(previous, original, inputs, companion)
    validate(audit, earlier)
    require(audit == json.loads((BASE / 'audit.json').read_text()), 'Unexpected Duke results')
    return private_files(previous, rows, audit)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    names = ('inputs', 'original', 'previous', 'out')
    for name in names:
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument(
        '--fetch', action='store_true', help='Retrieve the pinned papers and clinical metadata'
    )
    parser.add_argument(
        '--verify', action='store_true', help='Check every byte of an existing private package'
    )
    args = parser.parse_args()
    os.umask(0o077)
    inputs, original, previous, out = folders([getattr(args, name) for name in names])
    require(args.verify or not out.exists(), 'Use a new output directory or --verify')
    files = build(inputs, original, previous, args.fetch)
    if not args.verify:
        old.save_private(out, files)
    old.verify_private(out, files)
    print(
        'Verified 170 Duke rows, 12 explicit titer units and 9 matching reported hours. No timestamps inferred.'
    )


if __name__ == '__main__':
    main()
