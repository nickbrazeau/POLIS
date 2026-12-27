"""Verify the Walters supplement against the existing host index using explicit study days."""

from collections import Counter, defaultdict
from decimal import Decimal
import re
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from audit_metadata import geo_rows, external_key
from catalog import require
from linkage_sources import unique
from visit_sources import PBMC, NASAL

DAYS = {-1: 'AD', 1: 'AE', 3: 'AF', 7: 'AG'}
ARMS = {'Vax': 'Vaccinated', 'Unvax': 'Unvaccinated'}
# group_code refers to a series-local dictionary, never a common arm across tissues.
ARM_CODES = {
    PBMC: {'Vaccinated': 'G03', 'Unvaccinated': 'G02'},
    NASAL: {'Vaccinated': 'G02', 'Unvaccinated': 'G01'},
}
TISSUE = {PBMC: 'PBMC', NASAL: 'nasal epithelium'}


def sheet(path, number, name):
    """Address cells in the pinned workbooks. Preserve the literal stored decimal text."""
    with ZipFile(path) as f:

        def xml(part):
            return ET.fromstring(f.read('xl/' + part))

        tab = xml('workbook.xml').findall('{*}sheets/{*}sheet')[number - 1]
        key = tab.get('{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id')
        rels = unique(xml('_rels/workbook.xml.rels'), lambda r: r.get('Id'))
        part = f'worksheets/sheet{number}.xml'
        require(tab.get('name') == name and rels[key].get('Target') == part, 'Changed supplement sheets')
        strings = [
            ''.join(t.text or '' for t in item.findall('.//{*}t')) for item in xml('sharedStrings.xml')
        ]
        cells = unique(xml(part).findall('.//{*}c'), lambda c: c.get('r'))

    def get(address, numeric=False):
        cell = cells.get(address)
        require(cell is not None and cell.find('{*}f') is None, 'Missing or calculated source cell')
        text = cell.findtext('{*}v')
        require(text and cell.get('t', 'n') == ('n' if numeric else 's'), 'Unexpected cell type')
        return text if numeric else strings[int(text)]

    return get


def result(raw):
    require(re.fullmatch(r'\d+(?:\.\d+)?(?:[Ee][+-]?\d+)?', raw), 'Missing or invalid source value')
    d = Decimal(raw)
    require(d.is_finite() and d >= 0, 'Unexpected reported quantity')
    return 'zero_unresolved' if d == 0 else 'reported_nonzero'


def read_s1(path):
    cell = sheet(path, 1, 'Sheet1')
    require(
        (cell('D2'), cell('H2'), cell('AD1'))
        == ('Subject ID', 'Study Group', 'Nasomucosal qPCR (40-Ct)'),
        'Changed S1 labels',
    )
    for day, col in DAYS.items():
        require(cell(col + '2') == 'Phase 2 SD' + ('_' if day < 0 else '') + str(day), 'Changed S1 day')
    people = {}
    for i in range(3, 77):
        who, arm = cell(f'D{i}'), cell(f'H{i}')
        require(
            re.fullmatch(r'NOVA\d+', who) and who not in people and arm in ARMS, 'Invalid S1 code or arm'
        )
        people[who] = (ARMS[arm], {d: cell(f'{col}{i}', True) for d, col in DAYS.items()})
    return people


def read_s16(path):
    expression = sheet(path, 1, 'Expression data Figure 3')
    clinical = sheet(path, 2, 'Symptom and viral load Figure 3')
    require(
        expression('A1') == 'Row Names'
        and (clinical('A1'), clinical('B1'), clinical('D1'))
        == ('Sample name', 'Study Group', 'InfA qPCR'),
        'Changed S16 labels',
    )
    columns = [chr(65 + i) for i in range(26)]
    columns = columns[1:] + ['A' + s for s in columns] + ['B' + s for s in columns[:9]]
    titles = {expression(col + '1') for col in columns}
    rows = [(clinical(f'A{i}'), clinical(f'B{i}'), clinical(f'D{i}', True)) for i in range(2, 62)]
    require(titles == unique(rows, lambda x: x[0]).keys(), 'S16 clinical and expression labels disagree')
    return rows


def visits(people):
    table = {}
    for i, person in enumerate(sorted(people), 1):
        arm, values = people[person]
        require(set(values) == set(DAYS) and arm in ARMS.values(), 'Invalid S1 trajectory')
        episode = f'P0016:E{i:03d}'
        for day in DAYS:
            raw = values[day]
            status = result(raw)
            table[person, day] = dict(
                clinical_key=f'{episode}:D{day}',
                episode_key=episode,
                clinical_day=day,
                arm=arm,
                specimen='nasomucosal',
                source='Walters S1',
                measure='qPCR as supplied',
                scale='S1 40-Ct / methods 40-delta-Ct unresolved',
                as_reported=raw,
                status=status,
                nonzero_value=raw if status == 'reported_nonzero' else '',
                s16_checked=False,
                pbmc_strict_sample_key='',
                nasal_strict_sample_key='',
            )
    return table


def match_host(r, source, geo, table):
    a = r['accession']
    person, day, conflict = external_key(a, geo)
    require(
        person and not conflict and day in {*DAYS, 5} and (person, -1) in table,
        'Invalid day or participant in retained GEO sample',
    )
    arm = table[person, -1]['arm']
    require(
        geo['key'] == source['source_sample'] == source['value_column']
        and source['sample_key'] == r['sample_key']
        and source['local_label'] == person
        and geo['study group'] == arm
        and r['group_code'] == ARM_CODES[a][arm]
        and r['catalog_links'] == 'P0016'
        and r['specimen'] == TISSUE[a]
        and r['reference_event'] == 'study day'
        and r['visit'].replace(' ', '') == f'SD{day}'
        and Decimal(r['nominal_hours']) == day * 24
        and (day != 5 or a == PBMC),
        'GEO title, date, tissue, group or host source mismatch',
    )
    return person, day


def validate_flags(rows):
    """Recheck the original series-level filter before selecting any one-to-one tissue pairs."""
    groups = defaultdict(Counter)
    for r in rows:
        groups[r['accession'], r['episode_key']][r['study_day']] += 1
    for r in rows:
        visits = groups[r['accession'], r['episode_key']]
        strict = -1 in visits and len(visits) >= 3 and max(visits.values()) == 1
        require(
            r['replicate'] == str(visits[r['study_day']] > 1) and r['strict'] == str(strict),
            'Replicate or strict flag conflicts with the retained series',
        )


def crosscheck(subset, nasal, table):
    seen = set()
    for title, arm, raw in subset:
        require(title in nasal, 'Figure 3 sample absent from retained nasal RNA')
        key = nasal[title]
        require(key not in seen and key in table, 'Duplicate or missing S16 participant-day')
        visit = table[key]
        require(
            arm == visit['arm']
            and result(raw) == visit['status']
            and abs(Decimal(raw) - Decimal(visit['as_reported'])) <= Decimal('1e-8'),
            'Figure 3 clinical disagreement',
        )
        visit['s16_checked'] = True
        seen.add(key)
    require(
        all({day for name, day in seen if name == person} == set(DAYS) for person, _ in seen),
        'Incomplete S16 trajectory',
    )


def mark_complete(clinical):
    """Flag a full strict tissue panel without filtering on clinical results."""
    covered = defaultdict(set)
    unique(clinical, lambda r: (r['episode_key'], r['clinical_day']))
    for r in clinical:
        if r['pbmc_strict_sample_key'] and r['nasal_strict_sample_key']:
            covered[r['episode_key']].add(r['clinical_day'])
    complete = {k for k, dates in covered.items() if dates == set(DAYS)}
    for r in clinical:
        r['complete_both_strict'] = r['episode_key'] in complete


def summarize(clinical, samples, submitted):
    def ids(rows):
        return {r['episode_key'] for r in rows}

    def tally(rows, field):
        return dict(sorted(Counter(r[field] for r in rows).items()))

    matched = [r for r in samples if r['clinical_key']]
    strict = [r for r in matched if r['strict'] == 'True']
    per = {}
    for a in TISSUE:
        rows = [r for r in samples if r['accession'] == a]
        linked = [r for r in rows if r['clinical_key']]
        primary = [r for r in linked if r['strict'] == 'True']
        per[a] = dict(
            submitted=submitted[a],
            retained=len(rows),
            people=len(ids(rows)),
            day_pairs=len(linked),
            distinct_days=len({r['clinical_key'] for r in linked}),
            replicate_rows=sum(r['replicate'] == 'True' for r in linked),
            strict_pairs=len(primary),
            strict_people=len(ids(primary)),
        )
    days = []
    for d in sorted({*DAYS, 5}):
        visits = [r for r in clinical if r['clinical_day'] == d]
        rows = [r for r in samples if r['study_day'] == d]
        blood = {r['episode_key'] for r in visits if r['pbmc_strict_sample_key']}
        nasal = {r['episode_key'] for r in visits if r['nasal_strict_sample_key']}
        require((blood | nasal) == ids(visits), 'Uncovered clinical visit')
        days.append(
            dict(
                study_day=d,
                clinical_visits=len(visits),
                reported_nonzero=sum(bool(r['nonzero_value']) for r in visits),
                zero_unresolved=sum(not r['nonzero_value'] for r in visits),
                retained_rna=len(rows),
                study_day_matches=sum(bool(r['clinical_key']) for r in rows),
                strict_pairs=len(blood) + len(nasal),
                both_strict=len(blood & nasal),
                pbmc_only_strict=len(blood - nasal),
                nasal_only_strict=len(nasal - blood),
            )
        )
    checked = [r for r in clinical if r['s16_checked']]
    return dict(
        series=per,
        people=len(ids(clinical)),
        clinical_visits=len(clinical),
        arms=tally([r for r in clinical if r['clinical_day'] == -1], 'arm'),
        retained=len(samples),
        day_pairs=len(matched),
        strict_pairs=len(strict),
        shared_people=len(
            ids([r for r in samples if r['accession'] == PBMC])
            & ids([r for r in samples if r['accession'] == NASAL])
        ),
        complete_both_strict=len(ids([r for r in clinical if r['complete_both_strict']])),
        observed=tally(clinical, 'status'),
        s16_checks=len(checked),
        s16_people=len(ids(checked)),
        days=days,
    )


def build(inputs, records, smap):
    table = visits(read_s1(inputs / 'w-S1.xlsx'))
    geo = {}
    for a in TISSUE:
        with (inputs / (a + '.soft')).open('rb') as f:
            geo[a] = unique(geo_rows(f), lambda g: g['key'])
    samples = []
    nasal = {}
    labels = {}
    used = set()
    pairs = []
    for r in records:
        a = r['accession']
        if a not in TISSUE:
            continue
        key = r['sample_key']
        src = smap[key]
        g = geo[a][src['source_sample']]
        person, day = match_host(r, src, g, table)
        ep = table[person, -1]['episode_key']
        require(
            g['key'] not in used and labels.setdefault((a, ep), r['label_key']) == r['label_key'],
            'Repeated source or inconsistent episode',
        )
        used.add(g['key'])
        if a == NASAL:
            require(g['title'] not in nasal, 'Duplicate retained nasal title')
            nasal[g['title']] = person, day
        visit = table.get((person, day))
        require(bool(visit) == (day in DAYS), 'Unexpected clinical coverage')
        record = dict(
            sample_key=key,
            accession=a,
            episode_key=ep,
            arm=table[person, -1]['arm'],
            specimen=TISSUE[a],
            study_day=day,
            strict=r['strict'],
            replicate=r['replicate'],
            relation='study_day' if visit else 'episode_only',
            clinical_key=visit['clinical_key'] if visit else '',
        )
        samples.append(record)
        if visit and r['strict'] == 'True':
            field = 'nasal_strict_sample_key' if a == NASAL else 'pbmc_strict_sample_key'
            require(not visit[field], 'Ambiguous strict link for a tissue')
            visit[field] = key
            pairs.append(
                {**record, **{k: visit[k] for k in ('as_reported', 'status', 'nonzero_value', 'scale')}}
            )
    require(len(set(labels.values())) == len(labels), 'Retained label shared between different episodes')
    validate_flags(samples)
    crosscheck(read_s16(inputs / 'w-S16.xlsx'), nasal, table)
    unique(samples, lambda r: r['sample_key'])
    unique(pairs, lambda r: (r['clinical_key'], r['accession']))
    require(
        {r['clinical_key'] for r in pairs} == unique(table.values(), lambda v: v['clinical_key']).keys(),
        'Incomplete clinical key coverage',
    )
    clinical = list(table.values())
    mark_complete(clinical)
    summary = summarize(clinical, samples, {a: len(obs) for a, obs in geo.items()})
    return {
        'walters_series.csv': clinical,
        'walters_samples.csv': samples,
        'walters_strict_pairs.csv': pairs,
    }, summary
