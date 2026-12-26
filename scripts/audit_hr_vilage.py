#!/usr/bin/env python3
"""Recheck the pinned, study-level HR-VILAGE metadata. No expression downloads."""
from collections import Counter
import csv
import io
import urllib.request

from catalog import catalog, indexed, require

SUBTYPES = {'H1N1', 'H3N2'}


def check(d, rows):
    """Compare the full selected subset and keep mixed exposures under review."""
    hr = indexed(d['hr_vilage'], 'hr_id')
    studies = indexed(d['studies'], 'polis_id')
    by_id = indexed(rows, 'study_ID')
    inoculations = {k: r for k, r in by_id.items() if r['study_type'] == 'inoculation'}
    selected = {k: r for k, r in inoculations.items() if r['pathogen'] in SUBTYPES}
    mixed = {
        k
        for k, r in by_id.items()
        if r['study_type'] == 'mixed exposure' and 'influenza' in r['pathogen'].lower()
    }
    require(mixed == {r['accession'] for r in d['hr_mixed']}, 'Check the mixed-exposure decisions')
    require(set(hr) == set(selected), 'HR-VILAGE selection differs from the study metadata')
    for key, r in selected.items():
        item = hr[key]
        require(item['accession'] == key.split('_')[0], f'{key} accession mismatch')
        require(studies[item['polis_id']]['subtype'] == [r['pathogen']], f'{key} subtype mismatch')
        require(
            item['specimen'] == r['tissue'] and item['platform'] == r['platform'],
            f'{key} measurement mismatch',
        )
        require(
            (item['subjects'], item['observations'])
            == (int(r['num_subjects']), int(r['num_observations'])),
            f'{key} count mismatch',
        )
        times = [float(t.strip()) for t in r['observed_timepoints'].split(',')]
        require(item['observed_days'] == times, f'{key} relative times differ')
    return Counter(r['pathogen'] for r in inoculations.values())


def main():
    d = catalog()
    pinned = indexed(d['sources'], 'source_id')['HR']['url']
    url = pinned.replace('/blob/', '/resolve/')
    request = urllib.request.Request(url, headers={'User-Agent': 'POLIS-study-catalog/1.0'})
    with urllib.request.urlopen(request, timeout=60) as response:
        rows = list(csv.DictReader(io.TextIOWrapper(response, encoding='utf-8-sig', newline='')))
    counts = check(d, rows)
    print(f"Checked {len(rows)} study metadata rows at revision {d['snapshot']['hr_vilage_revision']}.")
    print('Inoculation rows by pathogen')
    for key, value in sorted(counts.items()):
        print(f'  {key}  {value}')
    m = d['metrics']
    print(
        f"{m['hr_rows']} matching subsets, {m['hr_subject_entries']} subject entries, "
        f"{m['hr_observations']} observations. All fields match."
    )


if __name__ == '__main__':
    main()
