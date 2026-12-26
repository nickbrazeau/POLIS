#!/usr/bin/env python3
"""Verify the four published influenza subsets in GSE73072 using aggregate metadata."""
from collections import Counter, defaultdict
import csv
import math
import re
import sys
import time

from audit_geo import rows_from_geo
from catalog import DATA, indexed, read_table, require

SERIES = 'GSE73072'
FIELDS = [
    'polis_id',
    'accession',
    'group_label',
    'virus_label',
    'samples',
    'person_labels',
    'time_labels',
    'distinct_pairs',
    'observed_hours',
]


def aggregate(rows):
    """Group using public labels only. Never output subject values or person-level rows."""
    counts = Counter()
    people = defaultdict(set)
    hours = defaultdict(set)
    pairs = defaultdict(set)
    other = Counter()
    for row in rows:
        virus = row.get('virus', '').strip().upper()
        person = row.get('subject', '').strip()
        labels = re.findall(r'\bDEE\s*(\d+)\b', person, flags=re.I)
        if virus in {'RSV', 'HRV'}:
            # Other respiratory groups also use DEE numbers in this series.
            require(
                not set(labels).intersection({'2', '3', '4', '5'}),
                'Influenza subset label on a non-influenza row',
            )
            other[virus] += 1
            continue
        require(virus in {'H1N1', 'H3N2'}, 'New or missing virus label. Inspect series metadata.')
        require(len(labels) == 1, 'Missing or ambiguous influenza group. Do not infer from counts.')
        when = re.fullmatch(r'hour\s+(-?\d+)', row.get('time point', ''), flags=re.I)
        require(when, 'Unknown time label or unit')
        hour = int(when.group(1))
        key = ('DEE' + labels[0], virus)
        counts[key] += 1
        people[key].add(person)
        hours[key].add(hour)
        pairs[key].add((person, hour))
    groups = []
    for key in sorted(counts):
        groups.append(
            dict(
                accession=SERIES,
                group_label=key[0],
                virus_label=key[1],
                samples=counts[key],
                person_labels=len(people[key]),
                time_labels=len(hours[key]),
                distinct_pairs=len(pairs[key]),
                observed_hours='|'.join(str(h) for h in sorted(hours[key])),
            )
        )
    return groups, other


def verify(groups, hr, protocols, series_size):
    """Cross-check independent aggregates without assigning a person to any other source."""
    selected = {r['polis_id']: r for r in hr if r['accession'] == SERIES}
    expected = indexed(protocols, 'polis_id')
    observed = indexed(groups, 'polis_id')
    require(set(observed) == set(expected) == set(selected), 'Incomplete pilot subsets')
    for pid, entry in observed.items():
        ref = selected[pid]
        label = expected[pid]['label']
        subset = f"{SERIES}_{entry['virus_label']}_{label}"
        require(
            entry['accession'] == SERIES and label == entry['group_label'] and subset == ref['hr_id'],
            f'{pid} subset label mismatch',
        )
        require(
            entry['samples'] == ref['observations'] == entry['distinct_pairs'],
            f'{pid} samples, observations or repeated pairs differ',
        )
        require(
            entry['person_labels'] == ref['subjects'] == expected[pid]['report_people'],
            f'{pid} subject-label mismatch',
        )
        hours = list(map(int, entry['observed_hours'].split('|')))
        days = ref['observed_days']
        require(
            hours == sorted(set(hours))
            and len(hours) == len(days) == entry['time_labels']
            and all(math.isclose(h / 24, d, abs_tol=1e-8, rel_tol=0) for h, d in zip(hours, days)),
            f'{pid} visit grid differs from HR-VILAGE',
        )
    require(sum(r['samples'] for r in groups) < series_size, 'Mixed-series denominator changed')


def collect(rows, hr, protocols, series_size):
    groups, other = aggregate(rows)
    mapping = {p['label']: p['polis_id'] for p in protocols}
    for entry in groups:
        entry['polis_id'] = mapping.get(entry['group_label'])
    require(
        sum(other.values()) + sum(g['samples'] for g in groups) == series_size,
        'The whole GEO series must reconcile before selecting a subset',
    )
    verify(groups, hr, protocols, series_size)
    return groups


def main():
    hr = read_table(DATA / 'review/hr_vilage.csv')
    protocols = read_table(DATA / 'review/dee_protocols.csv')
    size = indexed(read_table(DATA / 'review/geo_fields.csv'), 'accession')[SERIES]['samples']
    for attempt in range(3):
        try:
            rows = collect(rows_from_geo(SERIES), hr, protocols, size)
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    writer = csv.DictWriter(sys.stdout, fieldnames=FIELDS, lineterminator='\n')
    writer.writeheader()
    writer.writerows(rows)


if __name__ == '__main__':
    main()
