#!/usr/bin/env python3
"""Check selected public registry fields even if the set of trial IDs has not changed."""
import csv
import sys

from catalog import DATA, indexed, read_table, require
from recheck_searches import request, TRIALS

FIELDS = (
    'trial_id',
    'start_date',
    'status',
    'enrollment',
    'enrollment_type',
    'results_posted',
    'last_update',
)
PARAMS = 'NCTId,StartDate,LastUpdatePostDate,OverallStatus,EnrollmentCount,EnrollmentType,HasResults'


def extract(study):
    section = study['protocolSection']
    status = section['statusModule']
    enrolled = section.get('designModule', {}).get('enrollmentInfo', {})
    return dict(
        trial_id=section['identificationModule']['nctId'],
        start_date=status.get('startDateStruct', {}).get('date'),
        status=status['overallStatus'],
        enrollment=enrolled.get('count'),
        enrollment_type=enrolled.get('type'),
        results_posted=study.get('hasResults'),
        last_update=status.get('lastUpdatePostDateStruct', {}).get('date'),
    )


def live(ids):
    for i in range(0, len(ids), 40):
        batch = ids[i : i + 40]
        r = request(
            TRIALS,
            {'filter.ids': ','.join(batch), 'fields': PARAMS, 'pageSize': 50, 'countTotal': 'true'},
        )
        require(
            r['totalCount'] == len(batch) and not r.get('nextPageToken'),
            'Incomplete ClinicalTrials.gov batch',
        )
        records = indexed([extract(s) for s in r['studies']], 'trial_id')
        require(set(records) == set(batch), 'Trial IDs differ. Check mergers or withdrawals.')
        yield from (records[k] for k in batch)


def compare(rows, fetch=live):
    old = indexed(rows, 'trial_id')
    current = indexed(list(fetch(sorted(old))), 'trial_id')
    require(set(old) == set(current), 'Incomplete registry metadata')
    return [
        (key, field, old[key][field], current[key][field])
        for key in sorted(old)
        for field in FIELDS
        if old[key][field] != current[key][field]
    ]


def main():
    records = read_table(DATA / 'review/trials.csv')
    try:
        differences = compare(records)
    except (OSError, ValueError, KeyError, TypeError) as err:
        print(f'Registry check incomplete ({err}).', file=sys.stderr)
        return 2
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['trial_id', 'field', 'saved', 'live'])
    writer.writerows(differences)
    print(f'Checked {len(records)} trials. {len(differences)} fields changed.', file=sys.stderr)
    return int(bool(differences))


if __name__ == '__main__':
    raise SystemExit(main())
