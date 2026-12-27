"""Replay the Walters reporting checks. The public catalog uses aggregate evidence only."""

import argparse
import json
import re
from bisect import bisect_left, bisect_right
from collections import Counter
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from statistics import correlation

import visit_sources as sources
import walters_visits as w
from linkage_sources import checked_file, csv_rows, unique
from materials import private

from catalog import DATA, public_url, require

BASE = DATA / 'review/history/2026-12-27.6/measurement'
EDITION = BASE.parent.name
SCALE = '40 - delta Ct normalized to GAPDH (published), S1 heading 40-Ct'
RPP = {-1: 'Q', 1: 'R', 3: 'T', 7: 'X'}
FOLLOW_UP = 'Count each visit once. Verify the zero codes, raw transformation, figure inclusion rules and specimen times.'


def ranks(numbers):
    """Average ranks for ties, including the block of identical zero entries."""
    ordered = sorted(numbers)
    return [(bisect_left(ordered, x) + bisect_right(ordered, x) + 1) / 2 for x in numbers]


def figure_s6(rows):
    """Compare only two stated conventions with the printed labels, without fitting a subset."""
    checks = {}
    for rule, data in (('all', rows), ('omit_zero', [r for r in rows if r[0] != 0])):
        day1, siga, hai = zip(*data)
        checks[rule] = {
            'participants': len(data),
            'panel_a_matches': format(correlation(siga, day1) ** 2, '.0e') == '2e-07',
            'panel_b_matches': format(correlation(ranks(hai), ranks(day1)) ** 2, '.3f') == '0.016',
        }
    return checks


def worksheet(inputs):
    """Use the two pinned workbooks. No expression values, time interpolation or recoding."""
    sources.freeze()
    files = unique(sources.manifest(), lambda r: r['file'])
    for name in ('w-S1.xlsx', 'w-S16.xlsx'):
        checked_file(inputs / name, files[name])
    s1 = inputs / 'w-S1.xlsx'
    table = w.visits(w.read_s1(s1))
    cell = w.sheet(s1, 1, 'Sheet1')
    require(
        cell('N1') == 'Daily Shedding (FilmArray RPP)'
        and cell('O2') == 'Days of Shedding'
        and (cell('BM1'), cell('BP2')) == ('Day -1 Nasal SIgA titers', 'Average')
        and (cell('AX1'), cell('AZ2'))
        == ('Serum HAI titer kinetics', 'Phase 2 Day -1 (Challenge baseline)')
        and all(cell(col + '2') == f'Day {day} (BINARY)' for day, col in RPP.items()),
        'Changed S1 comparison fields',
    )
    # Use the separate test only to check whether it can be equated to a zero.
    rpp = Counter()
    one_day = []
    baseline = []
    for i in range(3, 77):
        p = cell(f'D{i}')
        baseline.append(tuple(float(cell(f'{col}{i}', True)) for col in ('AE', 'BP', 'AZ')))
        if int(cell(f'O{i}', True)) == 1:
            one_day.append(table[p, 3]['status'])
        for d, col in RPP.items():
            if table[p, d]['status'] == 'zero_unresolved':
                flag = cell(f'{col}{i}', True)
                require(flag in ('0', '1'), 'Unclassifiable RPP comparison for a zero-coded visit')
                rpp[flag] += 1

    # S16 contains the Figure 3B subset. Reconcile the original codes and days again.
    subset = w.read_s16(inputs / 'w-S16.xlsx')
    keys = {}
    for title, _, raw in subset:
        m = re.fullmatch(r'(NOVA\d+)_N-Brush_Phase_2_SD_?(-?\d+)(?:_[ab])?', title)
        require(m, 'Unexpected S16 visit label')
        key = m[1], int(m[2])
        require(
            key in table and (Decimal(raw) > 40) == (Decimal(table[key]['as_reported']) > 40),
            'S16 range check failed',
        )
        keys[title] = key
    w.crosscheck(subset, keys, table)
    values = [Decimal(r['as_reported']) for r in table.values()]
    return {
        'cells': len(values),
        'zero': values.count(0),
        'above_40': sum(x > 40 for x in values),
        'positive_at_most_20': sum(0 < x <= 20 for x in values),
        'day_1_nonzero': sum(bool(r['nonzero_value']) for (_, d), r in table.items() if d == 1),
        'day_3_one_day_group': {'total': len(one_day), 'zero': one_day.count('zero_unresolved')},
        's6_label_checks': figure_s6(baseline),
        'zero_with_positive_rpp': rpp['1'],
        'zero_with_negative_rpp': rpp['0'],
        's16': {
            'cells': len(subset),
            'zero': sum(Decimal(x[2]) == 0 for x in subset),
            'above_40': sum(Decimal(x[2]) > 40 for x in subset),
        },
    }


def validate(audit, visits):
    """Distinguish workbook counts from figure readings and from unverified semantics."""
    q = audit['worksheet']
    figures = audit['figures']
    day = unique(visits['days'], lambda r: r['study_day'])
    require(
        q['cells'] == visits['clinical_visits'] == 296
        and q['zero'] == visits['observed']['zero_unresolved'] == 168
        and q['zero_with_positive_rpp'] == 12
        and q['zero_with_negative_rpp'] + q['zero_with_positive_rpp'] == q['zero']
        and q['positive_at_most_20'] == 0
        and q['s16']['cells'] == visits['s16_checks'] == 60
        and q['s16']['zero'] == 31
        and q['s16']['above_40'] == q['above_40'] == 2
        and q['day_1_nonzero'] == day[1]['reported_nonzero'] == 60
        and (day[-1]['reported_nonzero'], day[7]['reported_nonzero']) == (16, 14)
        and q['day_3_one_day_group'] == {'total': 19, 'zero': 14}
        and q['s6_label_checks']
        == {
            'all': {'participants': visits['people'], 'panel_a_matches': False, 'panel_b_matches': False},
            'omit_zero': {
                'participants': q['day_1_nonzero'],
                'panel_a_matches': False,
                'panel_b_matches': False,
            },
        },
        'Walters measurement evidence differs from verified visits or figure subset',
    )
    require(
        audit['published_scale'] == SCALE
        and audit['raw_ct_recomputed'] is False
        and audit['design_qrt_pcr_n'] == 148
        and audit['tested_visit_count_verified'] is False
        and figures['3A']['axis'] == 'log2'
        and figures['S6']['caption'] == 'GAPDH-normalized 40 - delta Ct'
        and audit['zero_reason'] == 'unresolved'
        and figures['S6']['participants'] == figures['3A']['participants'] == 69
        and figures['S6']['zero_plotted_in_both_panels'] is True
        and figures['3A']['day_3_one_day_group_median_above_zero'] is True
        and figures['membership_verified'] is False,
        'Unsupported scale, zero interpretation or figure population',
    )


def evidence(snapshot, visits):
    lock = json.loads((BASE / 'freeze.json').read_text())
    names = {'audit.json', 'sources.csv'}
    require(
        snapshot.get('measurement_version') == lock['edition'] == EDITION
        and snapshot.get('visit_version') == lock['visit_version'] == sources.BASE.parent.name
        and sha256((sources.BASE / 'freeze.json').read_bytes()).hexdigest() == lock['visit_sha256']
        and re.fullmatch(r'[0-9a-f]{40}', lock['prior'])
        and lock['files'].keys() == names
        and {p.name for p in BASE.iterdir() if not p.name.startswith('.')} == names | {'freeze.json'}
        and all(
            not (BASE / k).is_symlink() and sha256((BASE / k).read_bytes()).hexdigest() == digest
            for k, digest in lock['files'].items()
        ),
        'Changed Walters measurement archive',
    )
    rows = csv_rows(BASE / 'sources.csv')
    by_name = unique(rows, lambda r: r['source'])
    unique(rows, lambda r: r['url'])
    previous = unique(sources.manifest(), lambda r: r['file'])
    for label in ('S1', 'S16'):
        pinned = previous[f'w-{label}.xlsx']
        require(
            label in by_name and all(by_name[label][k] == pinned[k] for k in ('url', 'sha256', 'bytes')),
            'Changed Walters workbook receipt',
        )
    require(
        all(
            public_url(r['url'])
            and re.fullmatch('[0-9a-f]{64}', r['sha256'])
            and int(r['bytes']) > 0
            and r['scope']
            and r['retrieved_utc'].endswith('+00:00')
            for r in rows
        )
        and by_name.keys()
        == {
            'Article',
            'Figure 1',
            'Figure 3',
            'Figure S6',
            'S1',
            'S16',
            'S8',
            'BioStudies',
            'Crossref',
            'Europe PMC',
            'Companion',
        },
        'Incomplete Walters measurement receipts',
    )
    # Carry over the PDF by digest. Its earlier scope label pointed to the wrong figure.
    earlier = unique(csv_rows(sources.BASE / 'support.csv'), lambda r: r['url'])
    for label in ('Article', 'BioStudies', 'Figure S6'):
        current = by_name[label]
        require(
            earlier.get(current['url'], {}).get('sha256') == current['sha256'],
            'The earlier visit report used different supporting material',
        )
    audit = json.loads((BASE / 'audit.json').read_text())
    validate(audit, visits)
    return audit


def verify(inputs):
    visits = json.loads((sources.BASE / 'results.json').read_text())['walters']
    snapshot = json.loads((DATA / 'review/snapshot.json').read_text())
    audit = evidence(snapshot, visits)
    require(worksheet(inputs) == audit['worksheet'], 'Workbook evidence changed')
    return audit


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inputs', type=Path, required=True)
    args = parser.parse_args()
    verify(private(args.inputs))
    print('Verified S1 and S16 against the aggregate review. The reason for each zero remains unknown.')
