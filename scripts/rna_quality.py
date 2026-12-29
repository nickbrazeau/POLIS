"""Derive the RNA-only decisions from the dated, aggregate measurement review."""

import csv
import io
from hashlib import sha256
import json

from catalog import ROOT, indexed, require
from screening import as_csv
import rna_sources

BASE = ROOT / 'data/review/history/2026-12-28.2/rna'
VERSION = BASE.parent.name
HOST_SHA = 'e90fc984c9dd46dc9b2cb383a5145277ef5f585f7121f537afce8a0963f9b766'
RELATIVE = {'GSE253685', 'GSE253686'}
SEQUENCING = {'E-MTAB-13038', 'GSE175551', 'GSE217770', 'GSE211368', 'GSE117580', 'GSE230494'}
COUNTS = {'GSE175551', 'GSE117580', 'GSE230494'}
# The additional dose schedules cannot be equated even when the submitted day number matches.
SCHEDULES = {'G01': 'Prime, day 1', 'G02': 'Boost, day 1', 'G03': 'Boost, day 3', 'G04': 'Days 1 and 3'}
DUKE = {'P0001': 'DEE2', 'P0002': 'DEE3', 'P0003': 'DEE4', 'P0004': 'DEE5'}
FRACTIONS = {
    'BAL CD4 T cells': 'BAL CD4',
    'BAL CD8 T cells': 'BAL CD8',
    'blood CD4 T cells': 'Blood CD4',
    'blood CD8 T cells': 'Blood CD8',
}
COHORT = ('Controlled / sequential', 'Vaccination')
TIER = ('Priority', 'Review', 'Two visits', 'Timing unclear', 'Relative only')
THRESHOLDS = (80, 90, 95)


def stratum(r):
    """Split known incompatible series before calculating any sample or visit diagnostics."""
    a = r['accession']
    if a == 'GSE73072':
        return DUKE[r['catalog_links']]
    if a == 'GSE175551':
        return FRACTIONS[r['specimen']]
    if a == 'GSE223316':
        return SCHEDULES[r['group_code']]
    return r['specimen']


def group_key(r):
    return r['accession'] + ' / ' + stratum(r)


def matrix_concerns(r):
    """Only the integrity, completeness and profile gates, independent of repeat coverage."""
    reasons = []
    if r['invalid']:
        reasons.append('Unusable profiles')
    if r['duplicate']:
        reasons.append('Identical profiles')
    if 100 * r['missing'] > 5 * (r['cells']):
        reasons.append('More than 5% missing')
    if 100 * r['flagged'] > 10 * r['samples']:
        reasons.append('More than 10% flagged')
    return reasons


def matrix_status(r):
    if r['accession'] in RELATIVE:
        return 'Relative only'
    return 'Inspect' if matrix_concerns(r) else 'Pass'


def concerns(r, threshold=90):
    """Use integer comparisons at the inclusive thresholds. No clinical measurements enter."""
    require(threshold in THRESHOLDS, 'Unknown sensitivity threshold')
    reasons = matrix_concerns(r)
    if 100 * r['screened'] < threshold * r['trajectories']:
        reasons.append(f'Below {threshold}% repeat coverage')
    if 100 * r['balanced'] < 80 * r['trajectories']:
        reasons.append('Below 80% shared visits')
    return reasons


def decide(r, threshold=90):
    if r['accession'] in RELATIVE:
        return 'Relative only'
    if not r['anchors']:
        return 'Timing unclear'
    if r['max_followups'] < 2:
        return 'Two visits'
    return 'Review' if concerns(r, threshold) else 'Priority'


def explain(r):
    if r['accession'] in RELATIVE:
        return 'Baseline fixed at 1 by normalization'
    if not r['anchors']:
        return 'No documented reference or numeric schedule'
    if r['max_followups'] < 2:
        return 'One follow-up per trajectory at most'
    return ' · '.join(concerns(r)) or 'Meets all technical criteria'


FREEZE = '088a72be680839a5467bfed6efa3524a6892a78046b2698e2182297582a04f8b'
UNITS_TEXT = set('unit accession stratum stream study specimen assay platform reference'.split())
DECIMALS = set(
    'corr_p05 corr_median missing_p95 detected_median mapped_total_median first_h second_h peak_hour'.split()
)
TOTALS = (
    'samples',
    'flagged',
    'trajectories',
    'direct',
    'screened',
    'paired',
    'screened_rows',
    'balanced',
    'common_rows',
    'timed_screened',
    'clean_histories',
    'missing',
    'cells',
    'ambiguous',
    'ratio_anchors',
    'ratio_repeats',
)
WALTERS = 'https://pmc.ncbi.nlm.nih.gov/articles/PMC12375958/#S15'


def digest(path):
    require(path.is_file() and not path.is_symlink(), 'Missing or linked RNA evidence')
    return sha256(path.read_bytes()).hexdigest()


def check_archive():
    require(
        not BASE.is_symlink() and digest(BASE / 'freeze.json') == FREEZE,
        'RNA evidence lock changed. Make a new edition.',
    )
    lock = json.loads((BASE / 'freeze.json').read_text(encoding='utf-8'))
    require(
        lock['edition'] == VERSION
        and lock['collection_manifest'] == HOST_SHA
        and {p.name for p in BASE.iterdir() if not p.name.startswith('.')}
        == lock['files'].keys() | {'freeze.json'}
        and all(digest(BASE / k) == v for k, v in lock['files'].items())
        and all(digest(ROOT / k) == v for k, v in lock['upstream'].items()),
        'RNA evidence or upstream series manifest changed',
    )
    plan = json.loads((BASE / 'design.json').read_text(encoding='utf-8'))
    require(sha256(plan['working_plan'].encode()).hexdigest() == plan['sha256'], 'Invalid working plan')
    inputs = json.loads((BASE / 'inputs.json').read_text(encoding='utf-8'))
    require(
        sum(i['rows'] for i in inputs) == 5541
        and {c['source_manifest'] for c in inputs}
        == {v for k, v in lock['upstream'].items() if k.endswith('/files.csv')},
        'Wrong expression source manifests',
    )
    return lock


def csv_records(text):
    reader = csv.DictReader(io.StringIO(text))
    fields = reader.fieldnames or []
    rows = list(reader)
    require(
        rows and len(set(fields)) == len(fields) and as_csv(fields, rows) == text,
        'Invalid RNA evidence table',
    )
    return rows


def typed(name):
    rows = csv_records((BASE / name).read_text(encoding='utf-8'))

    def number(k, v):
        if k in UNITS_TEXT or v == '':
            return v
        return float(v) if k in DECIMALS else int(v)

    return [{k: number(k, v) for k, v in row.items()} for row in rows]


def validate_unit(r):
    n = r['trajectories']
    s = r['samples']
    flags = [r[k] for k in ('invalid', 'duplicate', 'sparse', 'level', 'spread', 'discordant')]
    check = (
        r['unit'] == r['accession'] + ' / ' + r['stratum']
        and r['stream'] in COHORT
        and r['platform'] == ('Sequencing' if r['accession'] in SEQUENCING else 'Microarray')
        and 0 < n <= s
        and r['cells'] == r['genes'] * s
        and 0 <= r['missing'] <= r['cells'] - r['zeros'] <= r['cells']
        and 0 <= r['variable_95'] <= r['genes_95'] <= r['genes']
        and 100 <= r['comparison_genes'] <= r['genes']
        and -1 <= r['corr_p05'] <= r['corr_median'] <= 1
        and 0 <= r['missing_p95'] <= 1
        and 0 <= r['multi_flag'] <= r['flagged'] <= s - r['ratio_anchors']
        and 0 <= min(flags) <= max(flags) <= r['flagged'] <= sum(flags) - r['multi_flag']
        and 0 <= r['timed_screened'] <= r['screened'] <= r['paired'] <= r['anchors'] <= n
        and r['screened'] <= r['direct'] <= r['scheduled'] == r['direct'] + r['ratio_repeats']
        and r['scheduled'] <= n - r['ambiguous']
        and r['ratio_repeats'] <= r['ratio_anchors'] <= r['anchors']
        and bool(r['ratio_anchors']) == (r['accession'] in RELATIVE)
        and 0 <= r['balanced'] <= r['common_before'] <= r['scheduled'] <= r['anchors']
        and r['balanced'] <= r['screened']
        and 0 <= r['clean_histories'] <= r['screened']
        and r['common_rows']
        == 3 * r['balanced']
        <= 3 * r['screened']
        <= r['screened_rows']
        <= s - r['flagged']
        and (
            (r['scheduled'] and float(r['first_h']) < float(r['second_h']) and r['common_before'])
            or (not r['scheduled'] and r['first_h'] == r['second_h'] == '')
        )
        and (
            (r['peak_hour'] == r['peak_samples'] == r['peak_flags'] == '')
            or (
                r['peak_hour'] != ''
                and 10 <= r['peak_samples'] <= s
                and 0 < r['peak_flags'] <= min(r['peak_samples'], r['flagged'])
            )
        )
    )
    require(check, 'Illogical RNA denominators for ' + r['unit'])


def rollup(rows):
    return dict(
        series=len({r['accession'] for r in rows}),
        units=len(rows),
        **{k: sum(r[k] for r in rows) for k in TOTALS},
    )


def summarize(rows, lock):
    check_archive_rows(rows, lock)
    primary = [r for r in rows if r['tier'] == 'Priority']
    overlaps = csv_records((BASE / 'overlap.csv').read_text(encoding='utf-8'))
    for row, scope in zip(overlaps, ('Full collection', 'All priorities', *COHORT), strict=True):
        subset = (
            rows
            if scope == 'Full collection'
            else [r for r in primary if scope in ('All priorities', r['stream'])]
        )
        acc = sorted({r['accession'] for r in subset})
        for k in ('series', 'union', 'shared'):
            row[k] = int(row[k])
        require(
            row['scope'] == scope
            and row['series'] == len(acc)
            and acc == row['accessions'].split('|')
            and 0
            < row['shared']
            <= min(r['genes'] for r in subset)
            <= max(r['genes'] for r in subset)
            <= row['union']
            <= 38227,
            'Invalid gene mask overlap',
        )
    ratios = json.loads((BASE / 'ratio-check.json').read_text(encoding='utf-8'))['native_checks']
    require(
        ratios.keys() == RELATIVE
        and all(
            v['not_unity'] == 0
            and v['recorded'] > 0
            and sum(r['ratio_anchors'] for r in rows if r['accession'] == a) == v['anchors']
            for a, v in ratios.items()
        ),
        'Wrong relative-baseline validation',
    )
    return dict(
        edition=VERSION,
        lock_sha256=FREEZE,
        collection_edition=lock['collection_build'],
        review=lock['reviewer'],
        basis=lock['basis'],
        all=rollup(rows),
        matrix_pass=rollup([r for r in rows if r['matrix'] == 'Pass']),
        priority=rollup(primary),
        priority_accessions=sorted({r['accession'] for r in primary}),
        decisions={t: sum(r['tier'] == t for r in rows) for t in TIER},
        genes=overlaps,
        unity_signals=sum(x['recorded'] for x in ratios.values()),
        strictly_local_labels=True,
        streams={
            s: dict(
                all=rollup([r for r in rows if r['stream'] == s]),
                priority=rollup([r for r in primary if r['stream'] == s]),
            )
            for s in COHORT
        },
        sensitivity=[
            dict(
                threshold=t,
                **rollup([r for r in rows if decide(r, t) == 'Priority']),
                added=sorted(set(lock['priority'][str(t)]) - set(lock['priority']['90'])),
                lost=sorted(set(lock['priority']['90']) - set(lock['priority'][str(t)])),
            )
            for t in THRESHOLDS
        ],
    )


def check_archive_rows(rows, lock):
    require(
        len(indexed(rows, 'unit')) == 28
        and len({r['accession'] for r in rows}) == 19
        and sum(r['samples'] for r in rows) == 5541
        and sum(r['previous_strict'] for r in rows) == 5082,
        'RNA collection coverage changed',
    )
    for r in rows:
        validate_unit(r)
        require(r['tier'] == decide(r) and r['matrix'] == matrix_status(r), 'RNA decision changed')
    for t in THRESHOLDS:
        require(
            sorted(r['unit'] for r in rows if decide(r, t) == 'Priority') == lock['priority'][str(t)],
            'RNA eligibility changed for ' + str(t),
        )
    require(
        sorted(r['unit'] for r in rows if r['matrix'] == 'Pass') == lock['matrix_pass'],
        'Matrix-only checks changed',
    )


def assess(snapshot, host_table):
    lock = check_archive()
    require(
        snapshot.get('rna_version') == VERSION
        and snapshot['collection_version'] == lock['collection_version'],
        'Wrong RNA comparison edition',
    )
    host = indexed(csv_records(host_table), 'accession')
    processing = rna_sources.validated()
    source = indexed(
        [
            r
            for k in lock['upstream']
            if k.endswith('/series.csv')
            for r in csv_records((ROOT / k).read_text(encoding='utf-8'))
            if int(r['retained'] or 0)
        ],
        'accession',
    )
    context = csv_records((BASE / 'context.csv').read_text(encoding='utf-8'))
    series = indexed(typed('series.csv'), 'accession')
    measured = typed('measurements.csv')
    require(
        indexed(context, 'accession').keys()
        == host.keys()
        == processing.keys()
        == source.keys()
        == series.keys()
        == {r['accession'] for r in measured},
        'Series coverage mismatch',
    )
    units = []
    master = []
    for note in context:
        a = note['accession']
        h = host[a]
        s = series[a]
        m = source[a]
        subset = [r for r in measured if r['accession'] == a]
        require(
            s['samples'] == int(h['samples']) == int(m['retained'])
            and s['labels'] == int(m['labels'])
            and 0 <= s['genes_complete'] <= s['genes_95'] <= s['genes'] == int(h['genes']) == int(m['genes'])
            and s['genes'] <= int(m['mapped_features']) <= int(m['native_features'])
            and s['missing'] == int(h['missing_in_source']) == int(m['missing_cells'])
            and s['cells'] == s['genes'] * s['samples'] == int(h['recorded_cells']) + s['missing']
            and s['cells'] + int(h['structural_absences']) == s['samples'] * 38227
            and all(s[k] == sum(r[k] for r in subset) for k in ('cells', 'samples', 'missing', 'zeros'))
            and all(
                r['genes'] == s['genes'] and r['assay'] == h['assay_units'] == m['assay_units']
                for r in subset
            )
            and {p for r in subset for p in r['study'].split('|')} == set(h['study_ids'].split('|'))
            and sum(r['missing_times'] for r in subset) == int(h['no_numeric_time'])
            and sum(r['previous_strict'] for r in subset) == int(m['strict_samples']),
            'Upstream expression summary changed for ' + a,
        )
        common = dict(
            **note,
            **processing[a],
            url=h['url'],
            native_features=int(m['native_features']),
            mapped_features=int(m['mapped_features']),
            sheet_rows=int(m['sheet_rows']),
            retained=s['samples'],
            release=h['local_file'],
        )
        for r in subset:
            units.append(
                {
                    **r,
                    **common,
                    'matrix': matrix_status(r),
                    'tier': decide(r),
                    'reason': explain(r),
                    'relaxed': decide(r, 80),
                    'stricter': decide(r, 95),
                }
            )
        statuses = {matrix_status(r) for r in subset}
        require(
            len(statuses) == 1 and len({(r['stream'], r['platform']) for r in subset}) == 1,
            'Mixed series type',
        )
        master.append(
            {
                **s,
                **common,
                'matrix': next(iter(statuses)),
                'stream': subset[0]['stream'],
                'assay': h['assay_units'],
                'platform': subset[0]['platform'],
                'units': len(subset),
                'priority_units': sum(decide(r) == 'Priority' for r in subset),
                'decisions': ' | '.join(t for t in TIER if any(decide(r) == t for r in subset)),
                **{
                    k: sum(r[k] for r in subset)
                    for k in (
                        'trajectories',
                        'screened',
                        'screened_rows',
                        'balanced',
                        'flagged',
                        'clean_histories',
                        'direct',
                        'paired',
                        'timed_screened',
                    )
                },
            }
        )
    return units, master, summarize(units, lock)


def products(snapshot, out):
    from rna_report import dashboard, report

    rows, series, summary = assess(snapshot, out['catalog/host-collection.csv'])
    return {
        'catalog/rna-quality.csv': as_csv(tuple(rows[0]), rows),
        'catalog/rna-series.csv': as_csv(tuple(series[0]), series),
        'catalog/rna-summary.json': json.dumps(summary, indent=2, ensure_ascii=False) + '\n',
        'catalog/rna-quality.md': report(rows, series, summary),
        'catalog/rna-quality.html': dashboard(rows, series, summary),
    }
