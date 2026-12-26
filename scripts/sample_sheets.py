#!/usr/bin/env python3
"""Count people and sampling times in public sample sheets, and compare them with the saved table.

Each row of data/review/sample_sheets.csv says where a GEO or ArrayExpress series names the person and the
time of a sample. The script reads the public sample sheet again and counts. It downloads no expression
files. It prints totals only. Sample titles and person labels serve for counting in memory and are never stored.
"""

import argparse
from collections import defaultdict
from datetime import date
import csv
import re
import sys
import time
import urllib.parse
import urllib.request

from catalog import DATA, indexed, read_table, require
from integrity import dated

COUNTS = (
    'source_rows',
    'samples',
    'unlabelled',
    'person_labels',
    'distinct_pairs',
    'repeated_labels',
    'reference_plus_two',
    'missing_arm',
    'changing_arm',
)
PLACES = ('title', 'source name', 'description')
GEO = 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?'
ARRAYEXPRESS = 'https://www.ebi.ac.uk/biostudies/files/{0}/{0}.sdrf.txt'


def put(sample, field, value):
    """Reject conflicting metadata for the same physical sample."""
    key = 'field ' + field.strip().lower()
    value = value.strip()
    if value:
        require(sample.setdefault(key, value) == value, f'Conflicting values for {key}')


def geo_samples(lines):
    """One dictionary per GEO sample, with its title, source name, description and named characteristics."""
    sample = None
    for line in lines:
        name, equals, value = line.strip().partition(' = ')
        if name == '^SAMPLE':
            if sample is not None:
                yield sample
            sample = {}
        elif sample is None or not equals:
            continue
        elif name == '!Sample_title':
            sample['title'] = value
        elif name == '!Sample_source_name_ch1':
            sample['source name'] = value
        elif name == '!Sample_description':
            sample['description'] = ' '.join(filter(None, (sample.get('description'), value)))
        elif name == '!Sample_characteristics_ch1':
            field, colon, text = value.partition(':')
            if colon:
                put(sample, field, text)
    if sample is not None:
        yield sample


def arrayexpress_samples(lines):
    """One dictionary per ArrayExpress sample. A sample with several files has several lines in the sheet."""
    seen = {}
    for row in csv.DictReader(lines, delimiter='\t'):
        require(row.get('Source Name') and None not in row, 'Missing or malformed source name')
        sample = seen.setdefault(row['Source Name'], {'title': row['Source Name']})
        for column, value in row.items():
            name = re.fullmatch(r'(?:Characteristics|Factor Value) ?\[(.+)\]', column or '')
            if name:
                put(sample, name[1], value or '')
    yield from seen.values()


def reader(rule):
    """A rule is `field NAME`, or one of PLACES and a pattern with one group for the label."""
    if rule.startswith('field '):
        require(rule[6:] and rule[6:] == rule[6:].strip().lower(), 'Missing or invalid field')
        return lambda sample: sample.get(rule, '')
    place = next((p for p in PLACES if rule.startswith(p + ' ')), None)
    require(place, f'Unknown rule {rule!r}')
    try:
        pattern = re.compile(rule[len(place) + 1 :])
    except re.error as error:
        raise ValueError(f'Invalid label pattern {rule!r}') from error
    require(pattern.groups == 1, f'A pattern needs one group: {rule!r}')

    def find(sample):
        match = pattern.search(sample.get(place, ''))
        return match[1] if match else ''

    return find


def chosen(rule):
    """The samples that belong to the influenza part of a series. An empty rule keeps all samples."""
    if not rule:
        return lambda sample: True
    place, equals, values = rule.partition(' = ')
    if equals:
        choices = values.split('; ')
        require(
            place.startswith('field ') and all(choices) and len(set(choices)) == len(choices),
            'Invalid subset field or values',
        )
        value = reader(place)
        return lambda sample: value(sample) in choices
    find = reader(rule)
    return lambda sample: bool(find(sample))


def count(rows, spec):
    """Count within a single release. Replicates at one visit add no follow-up.

    The reference and follow-up values are explicit, disjoint allowlists. An unexpected
    time string must be investigated before it can contribute an extra visit.
    """
    keep = chosen(spec['subset'] or '')
    who, when = reader(spec['person']), reader(spec['visit'])
    arm = reader(spec['arm_field']) if spec['arm_field'] else None
    reference = set(spec['reference'].split('|'))
    later = set(spec['follow_up'].split('|'))
    require(
        reference and later and '' not in reference | later and not reference & later,
        'Visit labels must be nonempty and disjoint',
    )
    seen, arms = defaultdict(set), defaultdict(set)
    source_rows = samples = unlabelled = missing_arm = 0
    for sample in rows:
        source_rows += 1
        if not keep(sample):
            continue
        samples += 1
        label, visit = who(sample), when(sample)
        if not label or not visit:
            unlabelled += 1
            continue
        require(visit in reference or visit in later, 'Unrecognized visit label')
        seen[label].add(visit)
        if arm:
            value = arm(sample)
            if value:
                arms[label].add(value)
            else:
                missing_arm += 1
    return dict(
        source_rows=source_rows,
        samples=samples,
        unlabelled=unlabelled,
        person_labels=len(seen),
        distinct_pairs=sum(map(len, seen.values())),
        repeated_labels=sum(len(visits) >= 2 for visits in seen.values()),
        reference_plus_two=sum(
            bool(visits & reference) and len(visits & later) >= 2 for visits in seen.values()
        ),
        missing_arm=missing_arm,
        changing_arm=sum(len(values) > 1 for values in arms.values()),
    )


def validate(d):
    """Check the saved aggregate counts offline against other repository audits."""
    geo = indexed(d['geo'], 'accession')
    for key, spec in indexed(d['sample_sheets'], 'accession').items():
        where = f'Sample sheet {key}'
        dated(spec['checked_on'], date.fromisoformat(d['snapshot']['reviewed_utc']), where)
        require(re.fullmatch(r'GSE[1-9][0-9]*|E-MTAB-[1-9][0-9]*', key), f'{where} invalid accession')
        require(all(type(spec[k]) is int and spec[k] >= 0 for k in COUNTS), f'{where} missing count')
        require(
            all(spec[k] for k in ('person', 'visit', 'reference', 'follow_up')), f'{where} incomplete rules'
        )
        count((), spec)
        refs, later = [s.split('|') for s in (spec['reference'], spec['follow_up'])]
        require(
            all(x == x.strip() for x in refs + later) and len(set(refs + later)) == len(refs + later),
            f'{where} duplicate or ambiguous visit',
        )
        size, used, people = spec['source_rows'], spec['samples'], spec['person_labels']
        pairs, twice, three = spec['distinct_pairs'], spec['repeated_labels'], spec['reference_plus_two']
        require(
            0 < used <= size
            and 0 < people <= pairs <= used - spec['unlabelled']
            and three <= twice <= people
            and people + twice + three <= pairs
            and pairs <= people + twice * (len(refs) + len(later) - 1)
            and (not three or len(later) >= 2)
            and (bool(spec['subset']) or size == used)
            and spec['missing_arm'] <= used - spec['unlabelled']
            and spec['changing_arm'] <= people
            and spec['changing_arm'] * 2 <= used - spec['unlabelled'] - spec['missing_arm']
            and (spec['arm_field'] or not (spec['missing_arm'] or spec['changing_arm'])),
            f'{where} inconsistent counts',
        )
        if key in geo:
            require(geo[key]['geo_samples'] == size, f'{where} differs from GEO total')
        if key == 'GSE73072':
            for field in ('samples', 'person_labels', 'distinct_pairs'):
                require(spec[field] == sum(r[field] for r in d['pilot']), f'{where} differs from pilot')
        if key in ('GSE61754', 'GSE90732'):
            hr = next(r for r in d['hr_vilage'] if r['accession'] == key)
            require(
                people == hr['subjects'] and used == hr['observations'], f'{where} differs from HR-VILAGE'
            )
        if key.startswith('E-MTAB-'):
            releases = indexed(d['releases'], 'accession')
            require(key in releases and size == releases[key]['records'], f'{where} differs from release')


def fetch(accession):
    if accession.startswith('GSE'):
        url = GEO + urllib.parse.urlencode(dict(acc=accession, targ='gsm', form='text', view='brief'))
        read = geo_samples
    else:
        url, read = ARRAYEXPRESS.format(accession), arrayexpress_samples
    request = urllib.request.Request(url, headers={'User-Agent': 'POLIS-study-catalog/1.0'})
    with urllib.request.urlopen(request, timeout=300) as response:
        yield from read(line.decode('utf-8', 'replace') for line in response)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('series', nargs='*', help='Series from data/review/sample_sheets.csv (default all)')
    args = parser.parse_args()
    table = indexed(read_table(DATA / 'review/sample_sheets.csv'), 'accession')
    unknown = set(args.series) - set(table)
    if unknown:
        parser.error('Not in the table: ' + ', '.join(sorted(unknown)))
    changed = 0
    for accession in args.series or table:
        row = table[accession]
        for attempt in range(3):
            try:
                found = count(fetch(accession), row)
                break
            except OSError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
        same = all(found[k] == row[k] for k in COUNTS)
        changed += not same
        print(accession, 'matches' if same else f'differs. Saved {[row[k] for k in COUNTS]}', *found.values())
        time.sleep(0.4)
    if changed:
        sys.exit(f'{changed} series differ from the saved table. Review them before you change it.')


if __name__ == '__main__':
    main()
