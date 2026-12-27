"""Check the two follow-up reviews before updating the aggregate clinical ledger."""

from collections import Counter
from copy import deepcopy
import json
import re

from catalog import public_url, require
from linkage_sources import csv_rows, unique
from visit_sources import BASE, PBMC, NASAL, BULK, SINGLE, ATAC, PROJECTS, freeze, manifest

EDITION = BASE.parent.name
REVIEWED = {'studies': {'P0016', 'P0013'}, 'findings': {PBMC, NASAL, 'GSE299820', BULK, SINGLE, ATAC}}


def evidence(snapshot):
    lock = freeze()
    require(
        snapshot.get('visit_version') == lock['edition']
        and snapshot.get('linkage_version') == lock['linkage_version'],
        'Visit review version differs',
    )
    manifest()
    rows = csv_rows(BASE / 'support.csv')
    unique(rows, lambda r: r['url'])
    for row in rows:
        require(
            row['scope']
            and row['study_ids'] in REVIEWED['studies']
            and public_url(row['url'])
            and re.fullmatch(r'[a-f0-9]{64}', row['sha256'])
            and int(row['bytes']) > 0
            and row['retrieved_utc'].endswith('+00:00'),
            'Invalid visit source',
        )
    listing = json.loads((BASE / 'clinical_listing.json').read_text())
    require(
        listing['doi'] == '10.5061/dryad.rr4xgxdgt'
        and listing['version'] == 9
        and listing['file'] == 'admb.xlsx'
        and listing['listed_bytes'] == 849904
        and re.fullmatch(r'[a-f0-9]{64}', listing['listed_sha256'])
        and listing['verified_contents'] is False,
        'Clinical listing is metadata only',
    )
    return len(rows)


def overlay(name, key, items, rows):
    revised = unique(rows, lambda r: r[key])
    require(
        revised.keys() == REVIEWED[name] and revised.keys() <= items.keys(),
        'Reassessment may only update the two reviewed studies and their specified resources',
    )
    require(
        all(
            row['disposition']
            == (
                'Linked by study day'
                if acc in {PBMC, NASAL, 'P0016'}
                else 'Other modality'
                if acc == ATAC
                else 'Key missing'
            )
            for acc, row in revised.items()
        ),
        'Unexpected visit finding',
    )
    return {**items, **revised}


def walters(w):
    days = w['days']

    def total(field):
        return sum(d[field] for d in days)

    require(
        [d['study_day'] for d in days] == [-1, 1, 3, 5, 7]
        and w['arms'] == {'Vaccinated': 37, 'Unvaccinated': 37}
        and w['people'] == sum(w['arms'].values()) == 74
        and w['clinical_visits'] == w['people'] * 4 == total('clinical_visits')
        and w['s16_checks'] == 4 * w['s16_people'] == 60
        and w['observed'] == {'zero_unresolved': 168, 'reported_nonzero': 128}
        and all(total(k) == n for k, n in w['observed'].items()),
        'Walters denominator or measurement drift',
    )
    for d in days:
        require(
            all(type(n) is int and n >= 0 for k, n in d.items() if k != 'study_day')
            and d['clinical_visits']
            == (0 if d['study_day'] == 5 else w['people'])
            == d['reported_nonzero'] + d['zero_unresolved']
            == d['both_strict'] + d['pbmc_only_strict'] + d['nasal_only_strict']
            and d['clinical_visits'] + d['both_strict'] == d['strict_pairs'] <= d['study_day_matches']
            and d['study_day_matches'] == (0 if d['study_day'] == 5 else d['retained_rna']),
            'A clinical visit must count once across tissues, with no visit at day 5',
        )
    b, n = w['series'][PBMC], w['series'][NASAL]
    require(
        set(w['series']) == {PBMC, NASAL}
        and (b['submitted'], n['submitted']) == (339, 297)
        and (b['people'], n['people'], w['shared_people']) == (69, 71, 66)
        and b['people'] + n['people'] - w['shared_people'] == w['people']
        and (b['strict_people'], n['strict_people']) == (67, 71)
        and w['retained'] == b['retained'] + n['retained'] == total('retained_rna') == 617
        and w['day_pairs'] == b['day_pairs'] + n['day_pairs'] == total('study_day_matches') == 550
        and b['day_pairs'] == b['retained'] - 67 == b['distinct_days'] + 2 == 266
        and (b['replicate_rows'], n['replicate_rows']) == (4, 0)
        and n['retained'] == n['day_pairs'] == n['distinct_days'] == n['strict_pairs'] == 284
        and n['strict_pairs'] == total('both_strict') + total('nasal_only_strict')
        and b['strict_pairs'] == total('both_strict') + total('pbmc_only_strict') == 257
        and w['strict_pairs'] == total('strict_pairs') == 541
        and total('both_strict') == 245
        and w['complete_both_strict'] == 54,
        'Walters RNA, tissue or replicate counts disagree',
    )


def flu010(f):
    p = f['single_labels']
    require(
        f['bulk_columns'] == PROJECTS[BULK] == sum(f['bulk_arms'].values())
        and f['single_records'] == PROJECTS[SINGLE] == sum(f['single_arms'].values())
        and f['atac_records'] == PROJECTS[ATAC]
        and f['confirmed_run_records'] == sum(PROJECTS.values())
        and f['single_atac_shared_aliases'] == 37
        and f['bulk_single_shared_aliases']
        == f['confirmed_clinical_links']
        == f['own_library_matches']
        == 0
        and f['distinct_libraries'] == 41
        and f['library_as_alias']
        == {'same_arm_day': 10, 'different_arm': 12, 'different_day': 12, 'different_both': 10}
        and p['total']
        == p['one_each_placebo'] + p['one_each_vaccine'] + p['one_visit'] + p['with_repeated_day']
        == 22
        and (p['one_each_placebo'], p['one_each_vaccine'], p['one_visit'], p['with_repeated_day'])
        == (10, 7, 3, 2)
        and f['listed_samples'] == 2 * f['historical_comments'] == 12,
        'FLU010 alias coverage, excluded comments or linkage status changed',
    )


def updated(prior, result):
    """Only the two Walters series can change their linkage relation. Keep old outcomes intact."""
    require(result.keys() == prior.keys() | {'walters', 'flu010'}, 'Unexpected outcome series')
    w = result['walters']
    walters(w)
    flu010(result['flu010'])
    expected = deepcopy(prior)
    series = expected['collection']['series']
    for a in (PBMC, NASAL):
        n = w['series'][a]
        require(
            series[a] == {'rows': n['retained'], 'no_verified_series': n['retained']},
            'Unexpected earlier visit status',
        )
        series[a] = {'rows': n['retained'], 'study_day': n['day_pairs']}
        if n['retained'] > n['day_pairs']:
            series[a]['episode_only'] = n['retained'] - n['day_pairs']
    counts = Counter()
    for row in series.values():
        counts.update({k: v for k, v in row.items() if k != 'rows'})
    expected['collection']['relation'] = dict(counts)
    require(
        all(result[k] == value for k, value in expected.items()),
        'Unrelated clinical evidence or a collection denominator changed',
    )
    return result
