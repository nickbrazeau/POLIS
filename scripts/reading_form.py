#!/usr/bin/env python3
"""Turn one private, undecided POLIS worksheet into an offline reading form."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

from catalog import ROOT, catalog, require
from materials import private
from screening import CONTEXT, FIELDS, OPTIONS, REASONS, record_key, worksheet

TEMPLATE = ROOT / 'templates/reading.html'
LABELS = {
    'duplicate': 'Same evidence item as another record in the search queue. Identify the retained record below.',
    'nonhuman': 'No eligible human participants.',
    'wrong_exposure': 'No controlled infection or trial-assigned influenza vaccine.',
    'wrong_influenza': 'Ineligible virus or subtype for this exposure.',
    'no_longitudinal_host_data': 'The evidence rules out repeated host measurements.',
    'inseparable_arm': 'The relevant arm cannot be separated after full review.',
    'no_primary_evidence': 'No new observations or essential linkage evidence.',
}


def read_sheet(path, d):
    with private(path).open(encoding='utf-8-sig', newline='') as file:
        reader = csv.DictReader(file)
        require(tuple(reader.fieldnames or ()) == FIELDS + CONTEXT, 'Export a worksheet with --material')
        rows = list(reader)
    require(
        rows and all(None not in r and None not in r.values() for r in rows), 'Empty or malformed worksheet'
    )
    first = rows[0]
    record = None
    if first['stage'] == 'screen' and d.get('focus_reading'):
        require(len(rows) == 1, 'Title exceptions require a single record')
        record = record_key(first)
    expected = {record_key(r): r for r in worksheet(
        d, first['reviewer'], first['stage'], first['role'], record=record
    )}
    for row in rows:
        assignment = expected.pop(record_key(row), None)
        require(
            assignment
            and row['edition'] == d['snapshot']['version']
            and all(row[k] == assignment.get(k, '') for k in FIELDS),
            'Use one current blank worksheet without repeated or reassigned records',
        )
    return rows


def public_records(d):
    """Series and trials to open beside each listed report. Order, coverage and notes stay out of the form."""
    return {
        ('PubMed', r['pmid']): [
            [r[name], r[url]]
            for name, url in (
                ('accession', 'source_url'),
                ('companion', 'companion_url'),
                ('trial', 'trial_url'),
            )
            if r[name]
        ]
        for r in d['reading_list']
    }


def page(rows, linked=None):
    stage = rows[0]['stage']
    sheet = dict(
        fields=FIELDS + ('edition',),
        options=OPTIONS[stage],
        reasons={k: LABELS[k] for k in REASONS if stage == 'full' or k != 'inseparable_arm'},
        rows=rows,
        linked=[(linked or {}).get(record_key(r), []) if stage == 'full' else [] for r in rows],
    )
    digest = sha256(json.dumps(sheet, sort_keys=True).encode('utf-8')).hexdigest()
    # A title or abstract containing markup must never close the JSON script block.
    data = json.dumps(dict(sheet, digest=digest), ensure_ascii=False)
    data = data.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')
    template = TEMPLATE.read_text(encoding='utf-8')
    require(template.count('@@SHEET@@') == 1, 'Invalid reading form template')
    return template.replace('@@SHEET@@', data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('worksheet', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        d = catalog()
        rows = read_sheet(args.worksheet, d)
        output = private(args.output)
        require(output.suffix == '.html', 'Use an HTML output file')
        require(not output.exists(), 'Choose a new output file')
        html = page(rows, public_records(d))
        output.parent.mkdir(exist_ok=True, parents=True)
        with output.open('x', encoding='utf-8') as file:
            file.write(html)
        print(f'Wrote a private form for {len(rows)} records to {output}')
    except (ValueError, OSError) as error:
        parser.error(str(error))


if __name__ == '__main__':
    main()
