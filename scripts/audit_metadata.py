#!/usr/bin/env python3
"""Compare public host-study metadata in memory. Emit aggregate diagnostics only.

No assay files are downloaded. Public record keys match metadata across two
descriptions of the same series. They do not establish participant identity.
"""

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
import math
import re
import sys
import time
from urllib.request import Request, urlopen

from catalog import DATA, read_table, require

SNAPSHOT = DATA / 'review' / 'metadata_audit.json'
MIXED = 'GSE73072'
NOVA = ('GSE253685', 'GSE253686')
EXTERNAL = ('GSE118223', *NOVA, 'GSE175551', 'GSE299820', 'GSE306525')
EARLIER = ('GSE17156', 'GSE30550', 'GSE52428')
FIELDS = {
    'subject',
    'subject id',
    'time point',
    'timepoint',
    'virus',
    'study date',
    'time p.i.',
    'time [days]',
    'patient',
    'study group',
    'infection status',
}


def geo_rows(lines):
    """Discard unrelated fields, retaining only metadata needed for these counts."""
    row = None
    for raw in lines:
        field, _, value = raw.decode('utf-8', 'replace').strip().partition(' = ')
        if field == '^SAMPLE':
            if row is not None:
                yield row
            require(re.fullmatch(r'GSM\d+', value), 'Missing GEO record key')
            row = {'key': value, 'filenames': []}
        elif row is not None and field == '!Sample_characteristics_ch1':
            name, _, item = value.partition(':')
            name = name.strip().lower()
            if name in FIELDS:
                require(name not in row, 'Repeated characteristic. Review manually.')
                row[name] = item.strip()
        elif row is not None and field == '!Sample_supplementary_file':
            base = value.rsplit('/', 1)[-1]
            if re.search(r'\.cel(?:\.gz)?$', base, re.I):
                row['filenames'].append(base)
        elif row is not None and field == '!Sample_title':
            row['title'] = value
        elif row is not None and field == '!Sample_description' and value.startswith('FR'):
            require('description' not in row, 'Ambiguous descriptive label')
            row['description'] = value
    if row is not None:
        yield row


def one_per_key(rows, column):
    keys = defaultdict(list)
    for row in rows:
        key = row.get(column)
        require(key, 'Missing metadata key')
        keys[key].append(row)
    return {key: records[0] for key, records in keys.items() if len(records) == 1}, {
        key for key, records in keys.items() if len(records) > 1
    }


def number(pattern, value):
    m = re.fullmatch(pattern, value, flags=re.I)
    return int(m[1]) if m else None


def cohort(row):
    virus = row.get('virus')
    label = re.fullmatch(r'(H\dN\d) DEE\s*(\d+) subject \d+', row.get('subject', ''), re.I)
    if virus in {'HRV', 'RSV'}:
        require(not label, 'Conflicting series label')
        return None
    require(label and virus == label[1].upper(), 'Unknown or conflicting mixed-series label')
    return f'{MIXED}_{virus}_DEE{label[2]}'


def keys(row, accession):
    """Return source-local label, nominal hours and a field discrepancy flag."""
    if accession == MIXED:
        return row.get('subject'), number(r'hour (-?\d+)', row.get('time point', '')), False
    if accession == 'GSE90732':
        v = row.get('time point', '')
        hours = 0 if v.lower() == 'baseline' else number(r'(\d+) hrs', v)
        return row.get('subject id'), hours, False
    require(accession == 'GSE61754', 'Unknown HR-VILAGE series')
    m = re.fullmatch(r'RNA_(-?\d+)hours_(subject\w+)', row.get('title', ''))
    v = row.get('timepoint', '')
    hours = 0 if v.lower() == 'pre-challenge' else number(r'(\d+) hours post-challenge', v)
    return (m[2], int(m[1]), hours != int(m[1])) if m else (None, hours, True)


def compare(geo, hr, entry):
    accession = entry['accession']
    left, dupl = one_per_key(geo, 'key')
    right, dupr = one_per_key(hr, 'geo_accession')
    ambiguous = dupl | dupr
    shared = left.keys() & right.keys()
    mismatches = Counter()
    pairs = Counter()
    for row in geo:
        person, hours, discrepancy = keys(row, accession)
        if discrepancy:
            mismatches['field'] += 1
        if person and hours is not None:
            pairs[person, hours] += 1
        else:
            mismatches['incomplete'] += 1
    for key in shared:
        person, hours, _ = keys(left[key], accession)
        item = right[key]
        if item.get('study_ID') != entry['hr_id']:
            mismatches['group'] += 1
        if not person or item.get('ID') != person:
            mismatches['label'] += 1
        try:
            day = float(item['timepoint'])
        except (KeyError, TypeError, ValueError):
            day = float('nan')
        if hours is None or not math.isclose(day, hours / 24, rel_tol=0, abs_tol=1e-8):
            mismatches['time'] += 1
    return dict(
        expected=entry['observations'],
        geo=len(geo),
        hr_vilage=len(hr),
        one_to_one=len(shared),
        geo_only=len(left.keys() - right.keys() - ambiguous),
        hr_vilage_only=len(right.keys() - left.keys() - ambiguous),
        ambiguous_keys=len(ambiguous),
        ambiguous_geo_rows=sum(r['key'] in ambiguous for r in geo),
        ambiguous_hr_vilage_rows=sum(r['geo_accession'] in ambiguous for r in hr),
        labels=len({label for label, _ in pairs}),
        distinct_pairs=len(pairs),
        repeated_pairs=sum(n > 1 for n in pairs.values()),
        extra_rows=sum(pairs.values()) - len(pairs),
        incomplete_rows=mismatches['incomplete'],
        group_disagreements=mismatches['group'],
        label_disagreements=mismatches['label'],
        time_disagreements=mismatches['time'],
        field_disagreements=mismatches['field'],
    )


def filenames(rows):
    """Require exactly one candidate file name per row and count both directions."""
    names = defaultdict(list)
    counters = Counter()
    blocked = set()
    for r in rows:
        files = r.get('filenames', [])
        if len(files) > 1:
            counters['multiple'] += 1
            for filename in files:
                match = re.fullmatch(r'GSM\d+_(.+)\.cel(?:\.gz)?', filename, re.I)
                if match:
                    blocked.add(match[1])
        elif len(files) == 1:
            m = re.fullmatch(r'GSM\d+_(.+)\.cel(?:\.gz)?', files[0], re.I)
            if m and files[0].split('_', 1)[0] == r['key']:
                names[m[1]].append(r)
            else:
                counters['generic'] += 1
        else:
            counters['missing'] += 1
    return names, counters, blocked


def overlap(early, main):
    before, counts, blocked_before = filenames(early)
    after, other, blocked_after = filenames(main)
    groups = Counter()
    for name, rows in before.items():
        candidates = after.get(name, [])
        if len(rows) > 1 or len(candidates) > 1 or name in blocked_after or name in blocked_before:
            counts['ambiguous'] += len(rows)
        elif not candidates:
            counts['unmatched'] += 1
            if rows[0].get('time point', '').lower() in ('pre-challenge baseline', 'baseline'):
                counts['unmatched_baseline'] += 1
        else:
            group = cohort(candidates[0])
            groups[group or 'Other'] += 1
    return dict(
        records=len(early),
        one_to_one=sum(groups.values()),
        by_subset=dict(sorted(groups.items())),
        no_name=counts['missing'],
        generic=counts['generic'],
        multiple=counts['multiple'],
        ambiguous=counts['ambiguous'],
        unmatched=counts['unmatched'],
        unmatched_baseline=counts['unmatched_baseline'],
        reference_records=len(main),
        reference_with_no_key=sum(other.values()),
        reference_ambiguous_rows=sum(len(rows) for rows in after.values() if len(rows) > 1),
    )


def external_key(accession, r):
    """Only compare days expressed in the same source-local time convention."""
    title = r.get('title', '')
    if accession == 'GSE118223':
        m = re.fullmatch(r'((?:HAI|PD)\d+)_Day (-?\d+)(?: \[\d+\])?', title)
        day = number(r'Day (-?\d+)', r.get('time p.i.', ''))
    elif accession in NOVA:
        site = 'Blood' if accession == NOVA[0] else 'N-Brush'
        m = re.fullmatch(rf'(NOVA\d+)_{site}_Phase_2_SD_?(-?\d+)(?:_(?:[ab]|rehyb))?', title)
        day = number(r'SD\s*(-?\d+)', r.get('study date', ''))
    elif accession == 'GSE175551':
        m = re.fullmatch(r'(FR\d+)_D(\d+)_(?:bl|BAL)_CD\d+', r.get('description', ''))
        day = number(r'(-?\d+)', r.get('time [days]', ''))
    elif accession == 'GSE306525':
        m = re.search(r'from donor (flu\d+)_(\d+)$', title)
        day = number(r'scATAC-seq of day(\d+) PBMC from donor flu\d+_\d+', title)
        # A code suffix can encode a visit ordinal. Never infer day from that suffix.
        return (m[1] if m else None), day, False
    else:
        require(accession == 'GSE299820', 'Unregistered metadata audit series')
        return None, None, False
    return (m[1] if m else None), day, bool(m and (day is None or day != int(m[2])))


def external(accession, rows):
    counts = Counter()
    pairs = Counter()
    groups = defaultdict(set)
    nested = defaultdict(set)
    for row in rows:
        person, day, disagreement = external_key(accession, row)
        if accession == 'GSE306525' and not re.search(r'\bdonor flu', row.get('title', ''), re.I):
            counts['outside'] += 1
            continue
        if person is None:
            counts['unparsed'] += 1
        if day is None:
            counts['undated'] += 1
        if disagreement:
            counts['day_conflict'] += 1
        if person and day is not None:
            pairs[person, day] += 1
        if accession in NOVA and not row.get('study group'):
            counts['group_missing'] += 1
        if person and row.get('study group'):
            groups[person].add(row['study group'])
        if person and row.get('patient'):
            nested[row['patient']].add(person)
    return dict(
        records=len(rows),
        outside_title_filter=counts['outside'],
        missing_label=counts['unparsed'],
        missing_day=counts['undated'],
        day_disagreements=counts['day_conflict'],
        complete_rows=sum(pairs.values()),
        labels=len({p for p, _ in pairs}),
        distinct_pairs=len(pairs),
        repeated_pairs=sum(n > 1 for n in pairs.values()),
        extra_rows=sum(pairs.values()) - len(pairs),
        missing_group=counts['group_missing'] if accession in NOVA else None,
        inconsistent_groups=sum(len(x) > 1 for x in groups.values()) if accession in NOVA else None,
        structured_labels_with_multiple_codes=(
            sum(len(x) > 1 for x in nested.values()) if accession == 'GSE175551' else None
        ),
    )


def cross_series(geo):
    """Compare the same local coding conventions across paired tissue series."""
    summaries = []
    for series in NOVA:
        values = defaultdict(set)
        for row in geo[series]:
            label, _, _ = external_key(series, row)
            if label:
                values[label].update([row['study group']] if row.get('study group') else [])
        summaries.append(values)
    first, second = summaries
    both = first.keys() & second.keys()
    return dict(
        blood_only=len(first.keys() - both),
        nasal_only=len(second.keys() - both),
        shared_labels=len(both),
        consistent_groups=sum(len(first[k]) == 1 and first[k] == second[k] for k in both),
        ambiguous_groups=sum(len(first[k]) > 1 or len(second[k]) > 1 for k in both),
        missing_groups=sum(
            (not first[k] or not second[k]) and max(len(first[k]), len(second[k])) <= 1 for k in both
        ),
        conflicting_groups=sum(
            len(first[k]) == len(second[k]) == 1 and first[k] != second[k] for k in both
        ),
    )


def fetch(url, reader):
    for attempt in range(3):
        try:
            with urlopen(
                Request(url, headers={'User-Agent': 'POLIS-public-metadata/1.1'}), timeout=150
            ) as response:
                return list(reader(response))
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def live():
    geo = {}
    for r in read_table(DATA / 'review' / 'geo.csv'):
        key = r['accession']
        time.sleep(0.5)
        rows = fetch(r['url'] + '&targ=gsm&form=text&view=brief', geo_rows)
        require(len(rows) == r['geo_samples'], f'{key} series total changed. Inspect the update.')
        geo[key] = rows
        print(f'{key} · {len(rows)} records', file=sys.stderr, flush=True)
    pin = json.loads((DATA / 'review' / 'snapshot.json').read_text())['hr_vilage_revision']
    reports = {}
    for entry in read_table(DATA / 'review/hr_vilage.csv'):
        key, series = entry['hr_id'], entry['accession']
        url = (
            f'https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/resolve/{pin}/meta/{key}_meta.csv'
        )
        rows = fetch(url, lambda r: csv.DictReader(io.TextIOWrapper(r, encoding='utf-8-sig')))
        selected = [r for r in geo[series] if series != MIXED or cohort(r) == key]
        reports[key] = compare(selected, rows, entry)
        print(f'{key} · aggregate comparison complete', file=sys.stderr, flush=True)
    return dict(
        hr_vilage_revision=pin,
        concordance=reports,
        file_labels={s: overlap(geo[s], geo[MIXED]) for s in EARLIER},
        candidates={s: external(s, geo[s]) for s in EXTERNAL},
        nova_groups=cross_series(geo),
    )


def validate_snapshot(d):
    audit = d['metadata_audit']
    require(
        set(audit) == {'hr_vilage_revision', 'concordance', 'candidates', 'file_labels', 'nova_groups'}
        and audit['hr_vilage_revision'] == d['snapshot']['hr_vilage_revision'],
        'Metadata revision changed',
    )
    items = {item['hr_id']: item for item in d['hr_vilage']}
    geo = {r['accession']: r for r in d['geo_fields']}
    require(
        set(audit['concordance']) == set(items)
        and set(audit['candidates']) == set(EXTERNAL)
        and set(audit['file_labels']) == set(EARLIER),
        'Incomplete aggregate audit',
    )
    for subset, values in audit['concordance'].items():
        item = items[subset]
        require(
            set(values) == set(compare([], [], item))
            and all(type(x) is int and x >= 0 for x in values.values()),
            'Invalid concordance fields',
        )
        require(
            values['geo'] == values['one_to_one'] + values['geo_only'] + values['ambiguous_geo_rows']
            and values['hr_vilage']
            == values['one_to_one'] + values['hr_vilage_only'] + values['ambiguous_hr_vilage_rows']
            and values['hr_vilage'] == values['expected'] == item['observations']
            and values['labels'] == item['subjects']
            and values['geo']
            == values['distinct_pairs'] + values['extra_rows'] + values['incomplete_rows']
            and values['repeated_pairs'] <= values['extra_rows'],
            f'{subset} aggregate count mismatch',
        )
        require(
            values['one_to_one'] == values['geo'] == values['hr_vilage']
            and not any(
                v for k, v in values.items() if k.endswith('_disagreements') or k == 'ambiguous_keys'
            ),
            f'{subset} changed correspondence requires review',
        )
        if item['accession'] != MIXED:
            require(values['geo'] == geo[item['accession']]['samples'], 'Incomplete GEO comparison')
    for key, r in audit['file_labels'].items():
        require(
            set(r) == set(overlap([], []))
            and set(r['by_subset']) <= set(items)
            and all(
                type(n) is int and n >= 0
                for n in [*r['by_subset'].values(), *(v for k, v in r.items() if k != 'by_subset')]
            ),
            'Invalid overlap fields',
        )
        require(
            r['records']
            == geo[key]['samples']
            == sum(
                r[k] for k in ('one_to_one', 'no_name', 'generic', 'multiple', 'ambiguous', 'unmatched')
            )
            and sum(r['by_subset'].values()) == r['one_to_one']
            and r['reference_records'] == geo[MIXED]['samples']
            and r['unmatched_baseline'] <= r['unmatched'],
            f'{key} unmatched file count',
        )
    mapped = {items[group]['polis_id'] for group in audit['file_labels']['GSE52428']['by_subset']}
    require(
        mapped == set(next(r['study_ids'] for r in d['releases'] if r['accession'] == 'GSE52428')),
        'GSE52428 subset evidence changed',
    )
    for key, r in audit['candidates'].items():
        schema = external(key, [])
        require(
            set(r) == set(schema)
            and all(
                (v is None if schema[k] is None else type(v) is int and 0 <= v <= r['records'])
                for k, v in r.items()
            ),
            'Invalid candidate fields',
        )
        considered = r['records'] - r['outside_title_filter']
        incomplete = considered - r['complete_rows']
        require(
            r['records'] == geo[key]['samples']
            and r['complete_rows'] == r['distinct_pairs'] + r['extra_rows']
            and max(r['missing_label'], r['missing_day'])
            <= incomplete
            <= r['missing_label'] + r['missing_day']
            and r['labels'] <= r['distinct_pairs']
            and r['repeated_pairs'] <= r['extra_rows']
            and r['missing_group'] == geo[key]['missing_study_group'],
            f'{key} metadata totals differ',
        )
    cross = audit['nova_groups']
    require(
        set(cross) == set(cross_series({k: [] for k in NOVA}))
        and all(type(n) is int and n >= 0 for n in cross.values())
        and cross['shared_labels']
        == sum(
            cross[k]
            for k in ('consistent_groups', 'ambiguous_groups', 'missing_groups', 'conflicting_groups')
        )
        and all(
            cross['shared_labels'] + cross[k] == audit['candidates'][a]['labels']
            for k, a in zip(('blood_only', 'nasal_only'), NOVA)
        ),
        'Tissue label counts differ',
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        '--check', action='store_true', help='Compare aggregates with the saved edition'
    )
    args = parser.parse_args()
    result = live()
    if args.check:
        require(
            result == json.loads(SNAPSHOT.read_text()),
            'Aggregate metadata changed. Review the differences.',
        )
        print('Matched all saved metadata aggregates.')
    else:
        print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
