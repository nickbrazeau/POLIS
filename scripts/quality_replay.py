"""Verify the frozen study shortlist against private indexes, without exporting individual rows.

No network access, expression analysis, identities or participant-level data in the public output.
The public catalog replays the aggregate evidence without needing these input files.
"""

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET

import bias_review as bias
from catalog import require
import duke_measurement
from host_collection import verify_folder
from host_data import digest
import linkage_data as link
import linkage_sources as sources
from quality_lock import BASE, check_archive

WINDOW = ('Baseline', 'Hour 00', 'Hour 045', 'Hour 053', 'Hour 060', 'Hour 069')
LABELS = ('Baseline sample', '0 h', '45 h', '53 h', '60 h', '69 h')
PACKETS = ('J039', 'J047', 'J032')
PRIVATE = duke_measurement.PREVIOUS | {'duke_evidence.csv', 'duke_measurement.json', 'duke_request.md'}


def text(node):
    return ' '.join(''.join(node.itertext()).split())


def class_cells(rows):
    """All six intended occasions, including blanks. Do not treat a dash as a result."""
    lookup = sources.unique(rows, lambda r: int(r[0]))
    require(len(lookup) == 17, 'Expected 17 published validation participants')
    cells = {}
    for who, row in lookup.items():
        require(len(row) == 9 and row[1] in ('Asx', 'Sx'), 'Unexpected Table 1 layout')
        for visit, value in zip(WINDOW, row[2:8], strict=True):
            require(value in ('S', 'n', '–'), 'Unrecognized classification in Table 1')
            cells[who, visit] = value
    return cells


def table(article, paper):
    """Check the XML against the independent printed table on journal page 111."""
    tabs = article.findall('.//table-wrap[@id="Tab1"]/table')
    require(len(tabs) == 1, 'Missing or repeated Table 1')
    tab = tabs[0]
    require(
        tuple(text(c) for c in tab.findall('./thead/tr')[-1]) == (*LABELS, ''),
        'Davenport visit labels changed',
    )
    cells = class_cells([[text(c) for c in r] for r in tab.findall('./tbody/tr')])
    page = subprocess.run(
        ['pdftotext', '-layout', '-f', '7', '-l', '7', str(paper), '-'],
        check=True,
        stdout=subprocess.PIPE,
    ).stdout.decode()
    require(
        'Table 1 Gene signature validation' in ' '.join(page.split())
        and 'Baseline sample 0h 45 h 53 h 60 h 69 h' in ' '.join(page.split()),
        'Unexpected printed validation table',
    )
    printed = class_cells([s.split() for s in page.splitlines() if re.match(r'^\s*\d+\s+(?:Sx|Asx)\s+', s)])
    require(cells == printed, 'Printed and electronic cells differ')
    return cells


def paper_checks(papers, packets, printed, receipts):
    archived = {r['item']: r for r in sources.csv_rows(bias.BASE / 'sources.csv')}
    expanded = {r['item']: r for r in sources.csv_rows(bias.BASE / 'expanded/sources.csv')}
    for item in PACKETS:
        p = packets / 'packets' / (item + '.txt')
        require(digest(p) == archived[item]['packet_sha256'], 'Appraisal packet differs')
        if item in expanded:
            p = packets / 'extended' / (item + '.txt')
            require(digest(p) == expanded[item]['packet_sha256'], 'Expanded appraisal differs')
    require(not archived['J039']['article_sha256'], 'Recheck Gentile full-text status')
    docs = {}
    for key, pmc in [('J032', '3369564'), ('J047', '4281383')]:
        xml = papers / ('PMC' + pmc + '.xml')
        pdf = printed / (key + '.pdf')
        require(
            digest(xml) == archived[key]['article_sha256']
            and digest(pdf) == receipts[key]['sha256']
            and pdf.stat().st_size == receipts[key]['size'],
            'Publication differs from reviewed copies',
        )
        docs[key] = ET.parse(xml)
    lillie = text(docs['J032'].find('.//body'))
    require(
        'main study of 11 vaccinees and 11 control subjects' in lillie
        and 'all volunteers on the day prior to challenge, as well as 8 occasions' in lillie,
        'Reassess Oxford participant accounting',
    )
    return table(docs['J047'], printed / 'J047.pdf')


def membership(cells, records, array_codes):
    """Count only original arrays matched by bytes, study subject and exact submitted visit label."""
    original = [r for r in records if r['accession'] == 'GSE30550']
    by_slot = sources.unique(original, lambda r: (array_codes[r['source_sample']], r['submitted_visit']))
    matched = {k: r['sample_key'] for k, r in by_slot.items() if r['relation'] == 'identical_array'}
    require(
        all(matched.values()) and len(set(matched.values())) == len(matched),
        'Duplicate or empty local profile',
    )
    validation = {k: v for k, v in matched.items() if k[1] in WINDOW}
    observed = {k for k, v in cells.items() if v != '–'}
    require(
        validation.keys() == observed and {k for k in by_slot if k[1] in WINDOW} == observed,
        'Printed and local visits differ',
    )
    second = [r for r in records if r['accession'] == 'GSE52428']
    require(
        len(second) == len(matched) and {r['sample_key'] for r in second} == set(matched.values()),
        'Underlying release overlap differs',
    )
    counts = Counter(who for who, _ in observed)
    all_counts = Counter(who for who, _ in matched)
    require(counts.keys() == all_counts.keys(), 'Unexpected crosswalk population')
    summary = {
        'planned_slots': len(cells),
        'observed_slots': len(observed),
        'people': len(counts),
        'complete': sum(n == len(WINDOW) for n in counts.values()),
        'missing_baselines': sum(v == 'Baseline' and c == '–' for (_, v), c in cells.items()),
        'matched_profiles': len(matched),
        'original_deposit': len(original),
        'people_with_16_profiles': sum(n == 16 for n in all_counts.values()),
        'people_with_15_profiles': sum(n == 15 for n in all_counts.values()),
        'people_with_14_profiles': sum(n == 14 for n in all_counts.values()),
    }
    return summary, set(validation.values())


def counts(rows):
    # Several sample records for the same day cannot establish a second occasion.
    require(
        len({(r['episode_key'], int(r['clinical_day'])) for r in rows}) == len(rows),
        'Repeated Duke participant-day',
    )
    totals = Counter(r['episode_key'] for r in rows)
    return {'pairs': len(rows), 'people': len(totals), 'repeated': sum(n >= 2 for n in totals.values())}


def paired_counts(clinical, annotations, links, sample_set):
    """Use clinical keys once. The paired schedule is fixed before the article subset is selected."""
    lookup = sources.unique(annotations, lambda r: r['clinical_key'])
    rows = sources.unique(clinical, lambda r: r['clinical_key'])
    require(rows.keys() == lookup.keys(), 'Missing Duke evidence')
    out = {k: [] for k in ('scheduled', 'numeric', 'explicit', 'hour', 'bound', 'reference')}
    paired = set()
    for key, row in rows.items():
        a = lookup[key]
        s = row['paired_sample_key']
        require(
            s == a['sample_key'] and a['simultaneous_collection_verified'] == 'no',
            'Incorrect annotation or unsupported simultaneous collection',
        )
        if not s:
            continue
        v = links[s]
        require(
            s not in paired
            and v['clinical_key'] == key
            and v['episode_key'] == row['episode_key']
            and v['catalog_links'] == 'P0001'
            and v['accession'] == 'GSE73072',
            'Duplicated or foreign clinical link',
        )
        paired.add(s)
        if s not in sample_set:
            continue
        if int(row['clinical_day']) <= 0:
            require(
                v['relation'] == 'reference_day' and row['status'] == 'not_detected', 'Reference mismatch'
            )
            out['reference'].append(row)
            continue
        require(v['relation'] == 'followup_schedule', 'Unexpected Duke follow-up')
        out['scheduled'].append(row)
        if row['status'] == 'below_limit':
            require(not row['reported_value'] and row['upper_bound_exclusive'], 'Misclassified upper limit')
            out['bound'].append(row)
            continue
        require(row['status'] == 'reported' and row['reported_value'], 'Missing numeric titer')
        out['numeric'].append(row)
        if a['scale_evidence'] == 'companion_table':
            out['explicit'].append(row)
        if a['timing_evidence'] == 'same_reported_hour':
            require(
                a['scale_evidence'] == 'companion_table'
                and a['nasal_reported_hours']
                and a['nasal_reported_hours'] == a['rna_reported_hours_gse52428'],
                'Time label mismatch',
            )
            out['hour'].append(row)
    return {k: counts(group) for k, group in out.items()}


def audit_collection(samples, clinical, host):
    import h5py

    def keys(rows):
        return [r['sample_key'] for r in rows]

    index = keys(samples)
    require(index == keys(clinical), 'Host and clinical rows must have the same order')
    with h5py.File(host / 'POLIS.h5ad', 'r') as h5:
        obs = h5['obs']
        require(
            obs[obs.attrs['_index']].asstr()[:].tolist() == index and h5['X'].shape[0] == len(index),
            'Host expression order or row count changed',
        )
    require(
        all(
            (s['accession'], s['catalog_links'], s['exposure_group'])
            == (r['accession'], r['catalog_links'], r['exposure_group'])
            and s['analysis_permission'] == s['redistribution_permission'] == 'Undetermined'
            for s, r in zip(samples, clinical, strict=True)
        ),
        'Study or permissions changed',
    )
    out = {'series': len({r['accession'] for r in samples}), 'samples': len(samples)}
    linked = [r for r in clinical if r['episode_key']]
    paired = [r for r in clinical if r['clinical_key']]
    require(
        all(r['episode_key'] for r in paired)
        and all(r['exposure_group'] == 'controlled infection group' for r in linked),
        'Visit without an episode or unexpected source',
    )
    controlled = [r for r in clinical if r['exposure_group'] == 'controlled infection group']
    return {
        **out,
        'controlled': len(controlled),
        'controlled_series': len({r['accession'] for r in controlled}),
        'linked': len(linked),
        'person_only': len(linked) - len(paired),
        'matched_rows': len(paired),
        'distinct_visits': len({r['clinical_key'] for r in paired}),
        'no_series': len(samples) - len(linked),
    }


def walters(linkage, lookup):
    clinical = sources.csv_rows(linkage / 'walters_series.csv')
    visits = sources.unique(clinical, lambda r: r['clinical_key'])
    sources.unique(clinical, lambda r: (r['episode_key'], r['clinical_day']))
    selected = sources.csv_rows(linkage / 'walters_strict_pairs.csv')
    sources.unique(selected, lambda r: r['sample_key'])
    by_day = [r for r in lookup.values() if r['relation'] == 'study_day']
    require(
        {r['clinical_key'] for r in by_day} == visits.keys() == {r['clinical_key'] for r in selected}
        and all(
            r['accession'] in ('GSE253685', 'GSE253686')
            and r['episode_key'] == visits[r['clinical_key']]['episode_key']
            for r in by_day
        )
        and all(
            s['strict'] == 'True'
            and lookup[s['sample_key']]['clinical_key'] == s['clinical_key']
            and visits[s['clinical_key']]['clinical_day'] == s['study_day']
            for s in selected
        ),
        'Walters sample or visit crosswalk changed',
    )
    return dict(
        people=len({r['episode_key'] for r in clinical}),
        rna=sum(r['accession'] in ('GSE253685', 'GSE253686') for r in lookup.values()),
        same_day=len(by_day),
        strict=len(selected),
        visits=len(visits),
        zero=sum(r['status'] == 'zero_unresolved' for r in clinical),
    )


def replay(host, first, original, linkage, papers, packets, printed, receipts):
    """Re-read the exact locked inputs. Return aggregate evidence only."""
    for name, folder in [('collection', host), ('first', first), ('linkage', linkage)]:
        require(
            digest(folder / 'SHA256SUMS') == receipts['manifests'][name],
            'Different private release supplied',
        )
    verify_folder(linkage, PRIVATE)
    cells = paper_checks(papers, packets, printed, receipts['printed'])
    lock = json.loads((sources.BASE / 'lock.json').read_text())
    sources.verify_inputs(original, lock['array_receipt'])
    samples, smap = link.load_host(host, first, lock)
    clinical = sources.csv_rows(linkage / 'collection_links.csv')
    collection = audit_collection(samples, clinical, host)
    lookup = sources.unique(clinical, lambda r: r['sample_key'])
    arrays = sources.arrays(original)
    canonical, verified = link.verify_bridge(
        arrays, sources.csv_rows(original / sources.RECEIPT), {p for p, _ in cells}
    )
    direct, labels = link.host_bridge(samples, smap, canonical)
    aliases = link.release_map(
        arrays, verified, direct, labels, sources.csv_rows(original / 'GSE73072_H3N2_DEE2_meta.csv')
    )
    require(aliases == sources.csv_rows(linkage / 'duke_releases.csv'), 'Duke aliases changed')
    grid, window = membership(cells, aliases, {r['sample']: r['person'] for r in arrays})
    full = {r['sample_key'] for r in direct.values()}
    require(window <= full, 'Foreign validation sample')
    series = sources.csv_rows(linkage / 'duke_series.csv')
    annotations = sources.csv_rows(linkage / 'duke_evidence.csv')
    return {
        'collection': collection,
        'validation': grid,
        'duke': {
            'rna': len(full),
            'full': paired_counts(series, annotations, lookup, full),
            'window': paired_counts(series, annotations, lookup, window),
        },
        'walters': walters(linkage, lookup),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('host', 'first', 'original', 'linkage', 'papers', 'packets', 'printed'):
        parser.add_argument('--' + name, type=Path, required=True)
    options = parser.parse_args()
    check_archive()
    receipts = json.loads((BASE / 'receipts.json').read_text())
    expected = json.loads((BASE / 'audit.json').read_text())
    require(replay(**vars(options), receipts=receipts) == expected, 'Quality lock differs')
    print('Verified locked host index, validation visits, clinical coverage and priority sources offline.')


if __name__ == '__main__':
    main()
