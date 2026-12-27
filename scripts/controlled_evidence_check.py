"""Optional read-only checks of private reading copies and a public symptom supplement.

No participant labels, observed scores or article text leave these routines. The
ordinary build uses the aggregate receipt alone and needs no workbook or network.
"""

from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
from io import BytesIO
import json
from pathlib import Path
import string
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from catalog import require
from controlled_capture import digest
import controlled_review as cr

CONTEXT = cr.BASE.parent / 'context'
SCORES = 'ac111feafffdfd1de611ada1ef8a2ee4ccb17321266399984a1daa4dcfe4e867'
HEADER = '8b07806509a5315bed7a5239ac1a2d4b60c58110f8d8e3dc93ae835087d80abc'


def masked_copy(raw, record, entry, position):
    """Check both the entire reader file and its numbered source passages."""
    lines = raw.decode('utf-8').splitlines()
    require(
        digest(raw) == record['file']['sha256']
        and len(lines) == len(record['lines'])
        and entry == dict(position=position, digest=digest(raw), lines=len(lines)),
        'Changed masked reading file or position',
    )
    for i, line in enumerate(lines, 1):
        ref = record['lines'][str(i)]
        prefix, delim, body = line.partition(' | ')
        require(
            prefix == f'{i} {ref["kind"]}' and delim and digest(body.encode('utf-8')) == ref['sha256'],
            'Evidence line mismatch',
        )
    return len(lines)


def check_readers(base):
    totals = Counter()
    for block in (*cr.FULL, *cr.ROUTING, 'proof', 'extra', 'versions', 'followup'):
        records = cr.check_block(block)
        totals['blocks'] += 1
        totals['assignments'] += len(records)
        totals['pointers'] += sum(len(r['lines']) for r in records.values())
        for seat, role in [('R1', 'first'), ('R2', 'second'), ('R3', 'preliminary')]:
            root = base / block / seat
            order = sorted(
                (k for k, r in records.items() if role in r['votes']),
                key=lambda k: int(records[k]['votes'][role]['position']),
            )
            require(
                {p.name for p in root.glob('[0-9][0-9][0-9][0-9].txt')}
                == {f'{i:04d}.txt' for i in range(1, len(order) + 1)},
                'Missing or additional reader file',
            )
            if not order:
                continue
            assignment = cr.obj(root / 'order.json')
            require(
                cr.obj(root.parent / (seat + '-map.json')) == order
                and assignment['block'] == block
                and assignment['seat'] == seat
                and len(assignment['files']) == len(order),
                'Masked order does not agree with ballots',
            )
            for pos, key in enumerate(order, 1):
                raw = (root / f'{pos:04d}.txt').read_bytes()
                totals['comparisons'] += masked_copy(raw, records[key], assignment['files'][pos - 1], pos)
                totals['copies'] += 1
    return dict(totals)


def summarize(rows):
    """Count unique source labels and periods without inferring their identities."""
    require(rows and all(len(r) == 19 for r in rows), 'Wrong score layout')
    labels, times, seen = set(), set(), set()
    for label, period, total, *values in rows:
        require(
            label.strip() and period.strip() and (label, period) not in seen, 'Missing or duplicate key'
        )
        require(
            all(v.is_finite() for v in (total, *values)) and total == sum(values), 'Invalid score total'
        )
        labels.add(label)
        times.add(period)
        seen.add((label, period))
    require(len(seen) == len(labels) * len(times), 'Missing combination in score grid')
    return dict(
        source_labels=len(labels),
        periods=len(times),
        label_periods=len(seen),
        components=16,
        numeric_cells=17 * len(seen),
        reconciled_totals=len(seen),
    )


def workbook(raw):
    """Read the exact public version only, without evaluating formulas or external links."""
    require(digest(raw) == SCORES, 'Unexpected workbook version')
    with ZipFile(BytesIO(raw)) as z:
        order = ET.fromstring(z.read('xl/workbook.xml')).findall('{*}sheets/{*}sheet')
        require(len(order) == 1 and order[0].get('name') == 'Sheet1', 'Unexpected worksheets')
        ss = [''.join(n.itertext()) for n in ET.fromstring(z.read('xl/sharedStrings.xml'))]
        tab = ET.fromstring(z.read('xl/worksheets/sheet1.xml'))
    rr = tab.findall('{*}sheetData/{*}row')
    require(
        len(rr) == 106
        and not tab.findall('.//{*}f')
        and not tab.findall('.//{*}mergeCell')
        and not any(n.get('hidden') in {'1', 'true'} for n in tab.iter()),
        'Unexpected formula, layout or hidden entries',
    )
    data = []
    for i, row in enumerate(rr, 1):
        cells = row.findall('{*}c')
        require(
            [c.get('r') for c in cells] == [s + str(i) for s in string.ascii_uppercase[:19]],
            'Unexpected column order or missing cell',
        )
        parsed = []
        for j, cell in enumerate(cells):
            is_string = i == 1 or j < 2
            v = cell.findtext('{*}v')
            require(
                v and cell.get('t', 'n') == ('s' if is_string else 'n'), 'Unexpected blank or cell type'
            )
            parsed.append(ss[int(v)] if is_string else Decimal(v))
        if i == 1:
            require(digest('|'.join(parsed).encode('utf-8')) == HEADER, 'Score columns changed')
        else:
            data.append(parsed)
    return summarize(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reader-folder', type=Path, help='Root of the original private reading folders')
    parser.add_argument('--scores', type=Path, help='Muller Table S2, version 1')
    args = parser.parse_args()
    if not args.reader_folder and not args.scores:
        parser.error('Specify --reader-folder or --scores')
    if args.reader_folder:
        print(json.dumps(check_readers(args.reader_folder), sort_keys=True))
    if args.scores:
        result = workbook(args.scores.read_bytes())
        require(result == cr.obj(CONTEXT / 'reporting.json')['workbook']['coverage'], 'Wrong coverage')
        print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
