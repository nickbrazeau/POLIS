#!/usr/bin/env python3
"""Validate the public provenance review, or build the private, additive RNA metadata tables."""

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
import os
from pathlib import Path
import re
import tempfile

from catalog import ROOT, indexed, require
import host_collection as collection
from host_data import digest
from materials import private
import rna_analysis as analysis
import rna_study as study
import rna_watch as watch
from rna_sources import read
from screening import as_csv

BASE = watch.BASE
CHECKSUMS = {
    'screen.csv': 'ee0e74a3a8cb9cbf7e828538d8697fff3192a5e6a994be8ce6858785bc8b2c52',
    'decisions.csv': '69e4464ace0887262b356b04fd6e453fb3588ab833596eb1395860764e347985',
    'evidence.csv': 'db2c1fb08b08ade9274b68897192bbe8776ecf230bda19e0f851a7788541fa55',
    'denominators.csv': '14cae62c45126a5f18099ed5de60e42198b597758869bd5f7c3764519f0b68f4',
}
BUNDLE_SHA = 'f90026c705741b1d4704d375724a26e19a5e855377d3c6bd84e821defc9a9c98'
# The previously delivered edition and its independent repeat predate the upgraded checks.
# Use the complete manifest, never a self-reported edition, to identify a historical copy.
ARCHIVED = {
    '9798b91c58ce79ae1732e9ceee94a662dc99b8cbeb8685af747f5ed32b723715',
    '2db7444a2cac93c8982a9bdb48a75c937b666d8f55f62d1d067178e633ff1739',
}
FILES = (
    *CHECKSUMS,
    'README.md',
    'review.py',
    'review.csv',
    'technical-keys.csv',
    'coverage.csv',
    'receipt.json',
)
IMPLEMENTATION = (
    'scripts/rna_resolution.py',
    'scripts/rna_watch.py',
    'scripts/rna_review_start.py',
    'docs/rna-provenance.md',
)
# No individual treatment, trial, treatment date or imputed study field is added.
SCOPE = {
    'P0003': (
        'DEE4 alias confirmed',
        'cohort only',
        'early treatment reported as 0% for the cohort',
        'no individual exposure or timing',
    ),
    'P0004': (
        'DEE5 mixed cohort',
        'cohort only',
        '14 early in 21 participants',
        'no individual exposure or timing',
    ),
    'P0012': (
        'Imperial combined nasal release',
        'combined nasal only',
        'two confirmed parent trials',
        'no parent-specific comparison',
    ),
    'P0101': (
        'VAX-010 allocation conflict',
        'descriptive labels only',
        'deposited labels supported',
        'no randomized or as-treated comparison',
    ),
    'P0102': (
        'CVIA 057 flow explained',
        'deposited regimen',
        'one exclusion after randomization',
        'RNA eligibility is separate from clinical flow',
    ),
}
VAX_ORDER = ('H5N1+AS03', 'H5N1')
CVIA_ORDER = ('LAIV8-IIV5/AS03', 'LAIV8-IIV5', 'saline placebo', 'IIV8/AS03-IIV5/AS03', 'PBS-PBS')


def vector(row):
    parts = row['counts'].split('|') if row['counts'] else []
    group = row['ordering'].split('|') if row['ordering'] else []
    require(
        len(parts) == len(group) == len(set(group)) and all(x.isdecimal() for x in parts),
        'Malformed count vector',
    )
    counts = list(map(int, parts))
    require(
        int(row['total']) > 0 and (not counts or sum(counts) == int(row['total'])), 'Incorrect denominator'
    )
    return counts


def confirm_counts(records, rows):
    """Compare every vector to its own source and retain the incompatible populations."""
    facts = {k: r['facts'] for k, r in records.items()}
    count = {(x['study'], x['population']): vector(x) for x in rows}
    require(len(count) == len(rows) == 30, 'Population missing or counted twice')
    trial = facts['NCT01910519']
    v = {k: v for (s, k), v in count.items() if s == 'P0101'}
    enrolled = v['Registry starts']
    require(
        trial['enrolled'] == sum(enrolled) == 50
        and trial['STARTED'] == enrolled == [35, 15]
        and trial['baseline_by_group_and_total'] == enrolled + [50]
        and trial['outcome_denominators'] == [enrolled] * 10
        and trial['at_risk'] == [enrolled] * 2,
        'Reassess trial arm counts',
    )
    require(
        trial['COMPLETED'] == v['Registry completion'] == [31, 15]
        and trial['NOT COMPLETED'] == [4, 0]
        and trial['attrition'] == {'Withdrawal by Subject': [2, 0], 'Adverse Event': [2, 0]},
        'Reassess registry attrition',
    )
    require(
        facts['vax-summary']['histories'] == 50
        and facts['vax-mechanisticAssay']['arrays'] == [384]
        and facts['vax-design']['names'] == {'ARM3709': 'Vax010_H5N1', 'ARM3710': 'Vax010_H5N1_AS03'},
        'Incorrect ImmPort study',
    )
    arms = facts['vax-demographics']['histories']
    geo = facts['GSE102012']
    require(
        geo['samples'] == 384
        and [arms['ARM3710'], arms['ARM3709']]
        == v['ImmPort study arms']
        == v['Investigator reports']
        == v['RNA candidates']
        == [geo['histories'][key] for key in VAX_ORDER]
        == [34, 16]
        and v['Thesis randomized'] == enrolled
        and v['Thesis second dose'] == [33, 15]
        and v['Related immunology report'] == [33, 17],
        'VAX-010 disagreement lost',
    )
    for stage, tag in [('RNA day zero', 'Day0'), ('RNA at day 21', 'Day21')]:
        require(
            v[stage] == [geo['visits'][tag][key] for key in VAX_ORDER], 'Recheck dose-specific denominators'
        )
    trial = facts['NCT03300050']
    c = {k: v for (s, k), v in count.items() if s == 'P0102'}
    start, eligible = c['Registry starts'], c['Reported enrollment']
    require(
        trial['enrolled'] == sum(eligible) == 65
        and trial['STARTED'] == start
        and trial['baseline_by_group_and_total'] == start + [66]
        and sum(start) == 66
        and [a - b for a, b in zip(start, eligible, strict=True)] == [0, 0, 0, 1, 0]
        and trial['Received Treatment'] == c['Registry received treatment']
        and sum(c['Registry received treatment']) == 61,
        'Recheck the post-randomization exclusion',
    )
    geo = facts['GSE217770']
    require(
        [geo['histories'].get(str(i), 0) for i in range(1, 6)] == c['RNA deposit']
        and sum(c['RNA deposit']) * 7 == geo['samples'] == 371,
        'Recheck CVIA 057 RNA selection',
    )
    dream = facts['dream-data']
    for s, name in [('P0003', 'DEE4X H1N1'), ('P0004', 'DEE5 H3N2')]:
        require(
            count[s, 'DREAM cohort'] == dream['split'][name]
            and sum(dream['split'][name]) == dream['study_table'][name][0],
            'DREAM partitions changed',
        )
    require(
        dream['study_table'] == {'DEE4X H1N1': [19, 0.0], 'DEE5 H3N2': [21, 66.7]}
        and dream['assignment_field']
        and count['P0004', 'DREAM treatment'] == [14, 7]
        and facts['GSE73072']['records'] == {'DEE4': 19, 'DEE5': 21}
        and not facts['GSE73072']['arm_fields'],
        'Recheck Duke dictionary or treatment support',
    )
    require(
        not any(value for key in ('dream-access', 'dream-holdout') for value in facts[key].values())
        and all(not any(facts[key]['populated'].values()) for key in ('dee4-reuse', 'dee5-reuse')),
        'Reassess Duke access and metadata',
    )
    require(
        facts['E-MTAB-13038']['registrations'] == ['NCT02755948', 'NCT04204993']
        and facts['imperial-sheet'] == dict(rows=238, samples=119, histories=18, dated=0, trial_fields=[])
        and facts['imperial-runs'] == dict(rows=119, samples=119, dated=0)
        and facts['imperial-project']
        == dict(PRIMARY_ID='PRJEB62868', SECONDARY_ID='ERP148001', SUBMITTER_ID='E-MTAB-13038'),
        'Reassess Imperial metadata',
    )
    for code in facts['E-MTAB-13038']['registrations']:
        row = next(x for x in rows if x['population'] == code + ' enrollment')
        require(int(row['total']) == facts[code]['enrolled'], 'Incorrect whole-trial total')


def verify_review():
    """Entirely offline. Protect the earlier analysis and reconcile all searches and evidence pointers."""
    sources = watch.reviewed(legacy=True)
    for filename, expected in CHECKSUMS.items():
        require(digest(BASE / filename) == expected, 'Review changed. Issue a new version for ' + filename)
    cohorts = study.study_table()
    study.evidence_tables(cohorts)
    require(
        set(SCOPE) <= {c['study'] for c in cohorts.values()}, 'Review is detached from the quality edition'
    )
    tags = defaultdict(set)
    papers = {}
    for search in watch.QUERIES:
        hits = sources['papers-' + search]['facts']['items']
        if search == 'anchor':
            ids = {'MED:' + i for i in re.findall(r'EXT_ID:(\d+)', watch.QUERIES[search])}
            require(hits.keys() == ids and len(hits) == 19, 'Anchor citation check incomplete')
        else:
            for key in hits:
                tags[key].add(search)
        for key, value in hits.items():
            require(papers.setdefault(key, value) == value, 'Citation disagrees across searches')
    screen = indexed(read(BASE / 'screen.csv'), 'record')
    require(
        screen.keys() == tags.keys() and len(tags) == 94 and sum(map(len, tags.values())) == 95,
        'Search coverage changed',
    )
    for key, r in screen.items():
        require(
            r['index_digest'] == papers[key]
            and r['searches'] == '|'.join(sorted(tags[key]))
            and r['scope']
            and r['decision']
            and r['rationale'],
            'Missing citation decision',
        )
    evidence = indexed(read(BASE / 'evidence.csv'), 'evidence')
    for r in evidence.values():
        require(
            r['source'].startswith('https://')
            and r['locator']
            and r['check']
            and (r['watch'] in sources or 'manual' in r['check']),
            'Incomplete evidence locator',
        )
        if r['record'].startswith('MED:'):
            require(
                r['record'] in screen and screen[r['record']]['decision'] in ('direct evidence', 'context'),
                'Unsupported citation',
            )
        if r['reviewed_object']:
            require(
                r['reviewed_object'].startswith('https://')
                and re.fullmatch('[a-f0-9]{64}', r['object_sha256']),
                'Missing object signature',
            )
    claims = indexed(read(BASE / 'decisions.csv'), 'claim')
    counts = read(BASE / 'denominators.csv')
    require(
        {r['study'] for r in claims.values()} == set(SCOPE) and len(claims) == 11, 'Missing review question'
    )
    require(
        {k for k, v in claims.items() if v['status'] == 'unavailable'}
        == {'D4-person', 'D5-person', 'I-parent'}
        and {k for k, v in claims.items() if v['status'] == 'conflict'} == {'V-assignment'},
        'Unverified promotion',
    )
    used = set()
    for r in [*claims.values(), *counts]:
        refs = set(r['evidence'].split('|'))
        require(r['study'] in SCOPE and refs <= evidence.keys(), 'Unknown study or source')
        used.update(refs)
    require(used == evidence.keys(), 'Orphaned evidence')
    confirm_counts(sources, counts)
    return sources


def tsv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f, delimiter='\t'))


def validate_nasal(rows, sheet, runs):
    """Follow the public sample, submitted file, run, library and assay links. No trial inference."""
    by_source = defaultdict(list)
    for item in sheet:
        by_source[item['Source Name']].append(item)
    ena = indexed(runs, 'run_accession')
    require(
        len(ena) == len(by_source) == len(rows) and {r['source_sample'] for r in rows} == by_source.keys(),
        'Unmatched Imperial source',
    )
    for field in ('sample_accession', 'secondary_sample_accession', 'experiment_accession', 'sample_alias'):
        indexed(runs, field)
    seen = set()
    for row in rows:
        pair = by_source[row['source_sample']]
        col = row['value_column']
        require(
            len(pair) == 2
            and {r['Comment[SUBMITTED_FILE_NAME]'] for r in pair}
            == {col + '_R1_001.fastq.gz', col + '_R2_001.fastq.gz'},
            'Unpaired Imperial file',
        )
        run = pair[0]['Comment[ENA_RUN]']
        require(run in ena and run not in seen, 'Duplicate or missing Imperial run')
        seen.add(run)
        info = ena[run]
        require(
            info['study_accession'] == 'PRJEB62868' and info['sample_alias'] == 'E-MTAB-13038:' + col,
            'Imperial sample and submitted column differ',
        )
        for r in pair:
            require(
                r['Comment[ENA_RUN]'] == run
                and r['Comment[ENA_EXPERIMENT]'] == info['experiment_accession']
                and r['Comment[BioSD_SAMPLE]'] == info['sample_accession']
                and r['Comment[ENA_SAMPLE]'] == info['secondary_sample_accession']
                and r['Characteristics[individual]'] == row['local_label']
                and r['Factor Value[time]'] == row['visit']
                and r['Unit[time unit]'] == 'day'
                and not row['trial']
                and row['arm'] == 'combined release',
                'Imperial archive linkage changed',
            )


def cel_name(gsm, link):
    """Strip only the public archive wrapper, preserve exact file name and case."""
    name = link.rsplit('/', 1)[-1]
    require(name.startswith(gsm + '_') and name.endswith('.CEL.gz'), 'Unknown Duke technical key format')
    value = name[len(gsm) + 1 : -3]
    require(re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]*\.CEL', value), 'Unexpected Duke file name')
    return value


def geo_check(row, f, i):
    code = row['accession']
    if code != study.CHIMERIC:
        require(row['source_sample'] == row['value_column'], 'Incorrect assay column')
    if code in (study.DUKE, study.VAX):
        require(row['local_label'] == f['field subject'][i], 'Study identifier drift')
    if code == study.DUKE:
        require(
            row['visit'] == f['field time point'][i]
            and row['unit'].split(' / ')[1] in row['local_label'].replace(' ', ''),
            'Duke study or time drift',
        )
        if row['study'] in ('P0003', 'P0004'):
            require(row['arm'] == 'intervention unknown' and not row['trial'], 'Unsupported Duke allocation')
            return cel_name(row['source_sample'], f['!Sample_supplementary_file'][i])
    if code == study.VAX:
        require(
            row['arm'] == f['field vaccine'][i]
            and row['visit'] == f['field day post vacciantion'][i]
            and row['trial'] == 'NCT01910519',
            'VAX-010 visit or label changed',
        )
    if code == study.CHIMERIC:
        ref = re.fullmatch(r'Group (\d+) .+ \[P(\d+)-(\d+)\]', f['!Sample_title'][i])
        col = re.fullmatch(r'P(\d+)-(\d+)', row['value_column'])
        gsm = row['source_sample']
        link = f['!Sample_supplementary_file_1'][i]
        base = f'ftp://ftp.ncbi.nlm.nih.gov/geo/samples/{gsm[:-3]}nnn/{gsm}/suppl/{gsm}_'
        # One previously verified history uses a one-step file suffix offset across its seven visits.
        shift = int(row['recovered'] == 'True')
        require(
            link == base + row['value_column'] + '_processed.txt.gz'
            and ref
            and col
            and tuple(map(int, col.groups())) == (int(ref[2]), int(ref[3]) + shift)
            and row['local_label'] == 'P' + ref[2]
            and row['visit'] == f['field time'][i]
            and study.TRIAL_GROUP[row['group_code']] == ref[1]
            and row['arm'] == f['field treatment'][i] == CVIA_ORDER[int(ref[1]) - 1]
            and row['trial'] == 'NCT03300050',
            'CVIA 057 identity or regimen changed',
        )
    return ''


def technical(rows, mapping, capture, recovery):
    keys = indexed(rows, 'sample_key')
    source = indexed(mapping, 'sample_key')
    require(source.keys() == keys.keys(), 'Source map does not cover all candidates')
    shifted = indexed([r for r in recovery if r['shifted'] == 'True'], 'source_sample')
    recovered = [r for r in rows if r['recovered'] == 'True']
    require(
        len(shifted) == len(recovered) == 7 and len({r['history'] for r in recovered}) == 1,
        'Expected seven independently verified offsets',
    )
    for r in recovered:
        link = source[r['sample_key']]
        proof = shifted.get(link['source_sample'])
        require(
            r['study'] == 'P0102'
            and proof
            and proof['value_column'] == link['value_column']
            and int(proof['independent_columns']) == 2
            and int(proof['genes']) == 11798
            and 0 <= float(proof['max_abs_residual']) < 1e-7,
            'Unaudited recovery exception',
        )
    sources = defaultdict(list)
    for k, row in keys.items():
        sources[row['accession']].append({**row, **source[k]})
    require(sources.keys() == set(study.SERIES), 'Missing study in analysis')
    links = []

    def append(r, kind, value):
        links.append(dict(sample_key=r['sample_key'], study=r['study'], key_type=kind, source_key=value))

    for code, part in sources.items():
        indexed(part, 'source_sample')
        indexed(part, 'value_column')
        if code == study.NASAL:
            validate_nasal(part, tsv(capture / 'imperial-sheet'), tsv(capture / 'imperial-runs'))
            for r in part:
                append(r, 'Source Name', r['source_sample'])
            continue
        h = watch.header((capture / code).read_bytes())
        offsets = {k: i for i, k in enumerate(h['!Sample_geo_accession'])}
        for r in part:
            require(r['source_sample'] in offsets, 'Source sample missing from deposit')
            name = geo_check(r, h, offsets[r['source_sample']])
            if name:
                append(r, 'CEL', name)
    indexed(links, 'source_key')
    require(
        Counter(r['study'] for r in links) == {'P0003': 386, 'P0004': 482, 'P0012': 119},
        'Incomplete technical key coverage',
    )
    return sorted(links, key=lambda r: r['sample_key'])


def check_membership(rows, counts):
    """Count unique histories in each explicit population. Never identify sets by matching totals."""
    histories = defaultdict(list)
    for r in rows:
        require(r['selected'] in ('True', 'False') and r['history'], 'Missing selection or history')
        histories[r['history']].append(r)
    for group in histories.values():
        require(
            len({(r['unit'], r['study'], r['arm'], r['trial'], r['source_block']) for r in group}) == 1,
            'Conflicting history metadata',
        )
        keep = [r for r in group if r['selected'] == 'True']
        if keep:
            ref = [r['sample_key'] for r in keep if r['analysis_role'] == 'Reference']
            require(
                len(ref) == 1 and {r['reference_key'] for r in keep} == set(ref), 'Unmatched selected history'
            )

    def qualifies(row, flag):
        if flag == 'candidate':
            return True
        if flag == 'baseline':
            return row['visit'] == 'Day0'
        if flag == 'boundary':
            return row['visit'] == 'Day21'
        require(flag in ('selected', 'later'), 'Unknown population')
        return row['selected'] == 'True' and (
            flag == 'selected' or row['segment'] == 'after second dose visit'
        )

    sets = {}
    for r in counts:
        flag = r['check']
        if not flag:
            continue
        code = r['study']
        sub = [x for x in rows if x['study'] == code and qualifies(x, flag)]
        arms = {x['history']: x['arm'] for x in sub}
        sets[code, flag] = set(arms)
        require(
            len(arms) == int(r['total']) and (not r['profiles'] or len(sub) == int(r['profiles'])),
            'Population size changed ' + code + ' ' + flag,
        )
        if r['counts']:
            labels = Counter(arms.values())
            order = VAX_ORDER if code == 'P0101' else CVIA_ORDER
            require([labels[k] for k in order] == vector(r), 'RNA arm membership changed')
    selected, boundary, later = (sets['P0101', k] for k in ('selected', 'boundary', 'later'))
    require(
        selected & boundary == later
        and len(later) == 46
        and len(selected - boundary) == len(boundary - selected) == 2,
        'VAX-010 second-visit membership needs review',
    )
    return later


def annotate(rows, claims, later, flow):
    by_study = defaultdict(list)
    unresolved = {c['study'] for c in claims if c['status'] in ('conflict', 'unavailable')}
    annotations = []
    for row in rows:
        s = row['study']
        by_study[s].append(row)
        scope = SCOPE.get(
            s, ('original review', row['assignment_basis'], 'no change', 'retain original analysis limits')
        )
        later_coverage = ''
        if s == 'P0101' and row['selected'] == 'True':
            later_coverage = 'yes' if row['history'] in later else 'no'
        annotations.append(
            dict(
                sample_key=row['sample_key'],
                study=s,
                history=row['history'],
                arm=row['arm'],
                selected=row['selected'],
                review_open_assignment=s in unresolved,
                review_claims='|'.join(c['claim'] for c in claims if c['study'] == s),
                review_status=scope[0],
                review_scope=scope[1],
                review_cohort_note=scope[2],
                review_limit=scope[3],
                review_has_selected_after_day21=later_coverage,
            )
        )
    subset = indexed(flow, 'unit')
    result = []
    for s, b in sorted(by_study.items()):
        unit = b[0]['unit']
        group = subset[unit]
        chosen = [r for r in b if r['selected'] == 'True']
        counts = dict(
            candidate_profiles=len(b),
            candidate_histories=len({r['history'] for r in b}),
            selected_profiles=len(chosen),
            selected_histories=len({r['history'] for r in chosen}),
            paired_changes=sum(r['analysis_role'] == 'Follow-up' for r in chosen),
        )
        require(all(int(group[k]) == v for k, v in counts.items()), 'Source flow changed for ' + s)
        result.append(
            dict(
                study=s,
                unit=unit,
                **counts,
                review_status=SCOPE[s][0] if s in SCOPE else 'original review',
                limits=SCOPE[s][3] if s in SCOPE else group['interpretation'],
            )
        )
    require(
        len(result) == len(subset) == 11
        and len(annotations) == 3427
        and [
            sum(r[k] for r in result)
            for k in ('candidate_histories', 'selected_profiles', 'selected_histories', 'paired_changes')
        ]
        == [419, 3175, 407, 2768],
        'Unexpected analysis release',
    )
    return annotations, result


def table(rows):
    return as_csv(tuple(rows[0]), rows).encode('utf-8')


def products(bundle, capture):
    verify_review()
    catalog = watch.for_capture(capture)
    report = watch.replay(capture, catalog)
    require(
        report['outcome'] == 'unchanged' and report['sources'] == catalog and not report['unavailable'],
        'Re-adjudicate changes before attaching the review',
    )
    require(digest(bundle / 'SHA256SUMS') == BUNDLE_SHA, 'Wrong RNA analysis edition')
    collection.verify_folder(bundle, analysis.PRODUCTS)
    rows = read(bundle / 'samples.csv')
    links = technical(rows, read(bundle / 'source-map.csv'), capture, read(bundle / 'recovery-checks.csv'))
    later = check_membership(rows, read(BASE / 'denominators.csv'))
    attached, stats = annotate(rows, read(BASE / 'decisions.csv'), later, read(bundle / 'cohort-flow.csv'))
    out = {name: (BASE / name).read_bytes() for name in CHECKSUMS}
    out.update(
        {'review.csv': table(attached), 'coverage.csv': table(stats), 'technical-keys.csv': table(links)}
    )
    out['README.md'] = (
        (ROOT / 'docs/rna-provenance.md')
        .read_bytes()
        .replace(('../data/review/history/' + watch.EDITION + '/rna-provenance/').encode(), b'')
    )
    out['review.py'] = (
        (ROOT / 'scripts/rna_review_start.py')
        .read_bytes()
        .replace(b'__REVIEW_DIGEST__', watch.fingerprint(out['review.csv']).encode())
        .replace(b'__BUNDLE_DIGEST__', BUNDLE_SHA.encode())
    )
    out['receipt.json'] = watch.human(
        dict(
            edition=watch.EDITION,
            bundle_manifest=BUNDLE_SHA,
            source_capture=digest(capture / 'manifest.json'),
            checked=report['as_of'],
            baseline=watch.BASE_DIGEST if report['compared_with'] == watch.EDITION else watch.CURRENT_DIGEST,
            comparison=report['outcome'],
            sources=len(report['sources']),
            tables=CHECKSUMS,
            matched_profiles=len(rows),
            matched_technical_keys=len(links),
            selected_histories_after_day21_vax=len(later),
            implementation={p: digest(ROOT / p) for p in IMPLEMENTATION},
        )
    )
    require(set(out) == set(FILES), 'Incomplete review package')
    return out


def save(folder, contents, *, expected=FILES):
    require(not folder.exists() and not folder.is_symlink(), 'Choose a new review folder')
    folder.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent, prefix='.rna-review-') as tmp:
        destination = Path(tmp) / 'review'
        destination.mkdir(mode=0o700)
        for filename, body in contents.items():
            (destination / filename).write_bytes(body)
        manifest = ''.join(f'{watch.fingerprint(contents[k])}  {k}\n' for k in sorted(contents))
        (destination / 'SHA256SUMS').write_text(manifest, encoding='utf-8')
        for f in destination.iterdir():
            f.chmod(0o400)
        collection.verify_folder(destination, expected)
        require(not folder.exists() and not folder.is_symlink(), 'Destination already exists')
        destination.rename(folder)
        folder.chmod(0o500)


def compare(folder, contents):
    collection.verify_folder(folder, FILES)
    archived = digest(folder / 'SHA256SUMS') in ARCHIVED
    for k, body in contents.items():
        original = (folder / k).read_bytes()
        if archived and k == 'receipt.json':
            # Verify the original capture, time, tables and counts even when code has since changed.
            stored, current = json.loads(original), json.loads(body)
            stored.pop('implementation')
            current.pop('implementation')
            require(stored == current, 'Review does not reproduce receipt.json')
        elif archived and k == 'review.py':
            # Bytes authenticated by the fixed, complete archive manifest above.
            require(
                watch.fingerprint(original)
                == '3bc3c289ff235b70bac62fd85c4d1395126d1d961a320855f683ffaba7bed261',
                'Changed historical reader',
            )
        else:
            require(original == body, 'Review does not reproduce ' + k)


def candidate_coverage(code, candidates, links, records):
    """Report exact coverage only. Never emit assignments, fill in missing rows or promote a candidate."""
    values = {'P0004': {'0', '1'}, 'P0012': {'NCT02755948', 'NCT04204993'}}
    require(code in values, 'Unsupported candidate study')
    known = indexed([r for r in links if r['study'] == code], 'source_key')
    lookup = indexed([r for r in records if r['study'] == code], 'sample_key')
    require(
        {r['sample_key'] for r in known.values()} == lookup.keys() and len(known) == len(lookup) > 0,
        'Incomplete technical reference',
    )
    histories = {r['history'] for r in lookup.values()}
    require(
        candidates and all(list(r) == ['source_key', 'assignment'] for r in candidates),
        'Supply only source_key and assignment',
    )
    unique = indexed(candidates, 'source_key')
    grouped = {}
    for k, r in unique.items():
        require(
            k in known and r['assignment'] in values[code], 'Unrecognized technical key or unsupported code'
        )
        h = lookup[known[k]['sample_key']]['history']
        require(
            grouped.setdefault(h, r['assignment']) == r['assignment'],
            'Conflicting assignments within history',
        )
    groups = Counter(grouped.values())
    full_histories = grouped.keys() == histories
    full_profiles = unique.keys() == known.keys()
    if code == 'P0004':
        compatible = groups == {'1': 14, '0': 7}
    else:
        # NCT02755948 FG002 and NCT04204993 FG000. Count distinct histories, not files.
        # These are upper bounds on representation, never an inferred partition of the release.
        compatible = 0 < groups['NCT02755948'] <= 10 and 0 < groups['NCT04204993'] <= 20
    # EARLYTX is study-dictionary metadata at the history level. Imperial requests target the source rows.
    ready = full_histories and compatible and (code == 'P0004' or full_profiles)
    return dict(
        study=code,
        profiles_matched=len(unique),
        profiles_expected=len(known),
        histories_matched=len(grouped),
        histories_expected=len(histories),
        full_history_coverage=full_histories,
        full_profile_coverage=full_profiles,
        consistent_with_aggregate=compatible if full_histories else None,
        ready_for_source_review=ready,
        decision_changed=False,
    )


def assess(path, code, contents):
    require(
        path.is_file() and not path.is_symlink() and (os.name != 'posix' or path.stat().st_mode & 0o077 == 0),
        'Keep the candidate file owner-only',
    )

    def load_table(name):
        return list(csv.DictReader(io.StringIO(contents[name].decode('utf-8'))))

    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f, strict=True)
        require(rows.fieldnames == ['source_key', 'assignment'], 'Unexpected candidate file columns')
        candidates = list(rows)
    return candidate_coverage(code, candidates, load_table('technical-keys.csv'), load_table('review.csv'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--check', action='store_true', help='Check the public review offline')
    actions.add_argument('--out', type=Path, help='Write a new private review folder')
    actions.add_argument('--verify', type=Path, help='Compare a private review to the original files')
    actions.add_argument(
        '--assess', type=Path, help='Evaluate an authorized private candidate key without applying it'
    )
    parser.add_argument('--study', choices=['P0004', 'P0012'], help='Candidate key study for --assess only')
    parser.add_argument('--bundle', type=Path, help='Original read-only RNA analysis bundle')
    parser.add_argument('--capture', type=Path, help='Original rna_watch inspection folder')
    args = parser.parse_args()
    if bool(args.assess) != bool(args.study):
        parser.error('Pair --assess with --study')
    if args.check:
        if args.bundle or args.capture:
            parser.error('Check takes no private files')
        print(
            f'Checked {len(verify_review())} sources, 94 screened records, 11 decisions and 30 populations offline.'
        )
        return
    if not args.bundle or not args.capture:
        parser.error('Specify --bundle and --capture for private operations')
    out = args.out or args.verify or args.assess
    paths = [args.bundle, args.capture, out]
    require(not any(p.is_symlink() for p in paths), 'Linked review paths are not allowed')
    bundle, capture, dest = map(private, paths)
    require(
        not any(dest.is_relative_to(p) or p.is_relative_to(dest) for p in (bundle, capture)),
        'Keep review and inputs separate',
    )
    contents = products(bundle, capture)
    if args.assess:
        result = assess(dest, args.study, contents)
        print(json.dumps(result, sort_keys=True))
        return 0 if result['ready_for_source_review'] else 2
    if args.out:
        save(dest, contents)
    compare(dest, contents)
    print(
        'Verified 3,427 source mappings, 987 technical keys and 3,175 selected profiles. No assignments imputed.'
    )


if __name__ == '__main__':
    previous = os.umask(0o077)
    try:
        raise SystemExit(main())
    finally:
        os.umask(previous)
