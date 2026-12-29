"""Validate the frozen clinical linkage evidence and build public aggregate views offline.

Study IDs and resources describe the search universe. Neither an accession in a
citation nor a publication-to-study assignment is a clinical participant key.
"""

from collections import Counter, defaultdict
import csv
from hashlib import sha256
from html import escape
import io
import json
import re

from catalog import DATA, ROOT, public_url, plain_cell, require
from linkage_sources import ARRAYS, BASE, csv_rows, manifest, unique
import linkage_screen as screen
import duke_measurement as duke_check
import visit_report as visits
import walters_measurement as measurement
from screening import as_csv

EDITION = BASE.parent.name
INDEXES = {
    'all-records': 'polis_id',
    'study-index': 'polis_id',
    'additional-inclusions': 'file_id',
    'controlled-decisions': 'item',
    'host-inventory': 'accession',
    'host-collection': 'accession',
    'viral-load': 'accession',
}
EXTRA_REGISTRATIONS = {'NCT03300050', 'NCT04080245', 'NCT03502291'}
ANCILLARY = {
    'GSE159884': 'P0552',
    '10.5281/zenodo.14719593': 'P0632',
    '10.5281/zenodo.15224712': 'P0632',
}
CLINICAL = {'GSE73072': 'P0001', 'GSE159884': 'P0552', 'GSE253685': 'P0016', 'GSE253686': 'P0016'}
POSITIVE = {'Linked series', 'Linked subset', 'Vaccine follow-up', 'Linked by study day'}
INPUTS = {
    'lock.json',
    'results.json',
    'files.csv',
    'studies.csv',
    'findings.csv',
    'screen.csv',
    'support.csv',
    'mentions.csv',
}


def split(value):
    return set(value.split('|')) if value else set()


def index(rows, key):
    return unique(rows, lambda r: r[key])


def register(path):
    rows = csv_rows(path)
    for row in rows:
        for k, v in row.items():
            plain_cell(v, k, path.name)
    return rows


def csv_text(rows):
    return as_csv(tuple(rows[0]), rows)


def inputs(out):
    """Use today's generated inputs, so a changed inventory cannot silently inherit old results."""

    def read(name):
        return list(csv.DictReader(io.StringIO(out['catalog/' + name + '.csv'])))

    tables = {name: index(read(name), key) for name, key in INDEXES.items()}
    tables['assessments'] = unique(
        [r for r in read('assessments') if r['outcome'] == 'include'],
        lambda r: r['database'] + ' ' + r['identifier'],
    )
    tables['releases'] = index(register(DATA / 'releases.csv'), 'accession')
    return tables


def read_json(name):
    return json.loads((BASE / name).read_text(encoding='utf-8'))


def frozen(snapshot):
    lock = read_json('freeze.json')
    require(
        snapshot.get('linkage_version') == lock['edition'] == EDITION
        and lock['bias_version'] == snapshot.get('bias_version')
        and lock['controlled_version'] == snapshot.get('controlled_version')
        and lock['collection_version'] == snapshot.get('collection_version'),
        'Clinical linkage review edition differs',
    )
    require(
        lock['files'].keys() == INPUTS
        and {p.name for p in BASE.iterdir() if not p.name.startswith('.')} == INPUTS | {'freeze.json'}
        and all(
            not (BASE / k).is_symlink() and sha256((BASE / k).read_bytes()).hexdigest() == v
            for k, v in lock['files'].items()
        ),
        'Missing or changed clinical linkage evidence',
    )
    checks = read_json('lock.json')
    require(
        set(checks) == {'samples_sha256', 'map_sha256', 'index_sha256', 'array_receipt'}
        and all(re.fullmatch('[0-9a-f]{64}', checks[k]) for k in checks if k.endswith('_sha256'))
        and re.fullmatch('[0-9a-f]{64}', checks['array_receipt']['sha256'])
        and checks['array_receipt']['bytes'] > 0,
        'Invalid private linkage fingerprints',
    )
    src = index(manifest(), 'file')
    require(
        snapshot['hr_vilage_revision'] in src['GSE73072_H3N2_DEE2_meta.csv']['url']
        and src['GSE73072_series_matrix.txt.gz']['sha256'] == lock['series_sha256'],
        'Host release revision differs',
    )
    return lock


def coverage(tables, rows):
    report = screen.check_rows(rows)
    by = {k: index([r for r in rows if r['kind'] == k], 'record') for k in screen.KINDS}
    named = tables['study-index']
    main = tables['assessments']
    supp = tables['additional-inclusions']
    all_ids = tables['all-records']
    expected = {
        'catalog': {k: k for k in named},
        'main': {k: v['study_ids'] for k, v in main.items()},
        'supplement': {k: v['polis_id'] for k, v in supp.items()},
        'controlled': {k: '' for k in tables['controlled-decisions']},
    }
    for kind, assignments in expected.items():
        require(
            {k: r['study_ids'] for k, r in by[kind].items()} == assignments,
            'Missing or reassigned linkage screen in ' + kind,
        )
    # For public catalog fields we can reproduce even the source digest.
    for k, r in named.items():
        raw = '\n'.join(
            r[c]
            for c in (
                'name',
                'modalities',
                'design',
                'evidence_note',
                'all_resource_ids',
                'trial_ids',
                'scope_check',
            )
        )
        require(
            screen.screen('catalog', k, k, 'catalog fields', raw.encode()) == by['catalog'][k],
            'Catalog entry changed since the evidence screen',
        )
    require(
        all(t['material'] == main[k]['level'] for k, t in by['main'].items()),
        'Screening level differs from the original assessment',
    )
    require(
        {p for r in rows for p in split(r['study_ids'])} == all_ids.keys()
        and all(not t['study_ids'] for t in rows if t['kind'] not in expected),
        'Clinical study screen is incomplete',
    )
    linked = tables['releases'].keys() | tables['host-inventory'].keys()
    refs = {s for r in rows for s in split(r['geo_references'])}
    require(
        by['GEO'].keys() == refs | {a for a in linked if a.startswith('GSE')},
        'GEO coverage differs from the named releases and citation screen',
    )
    trials = {k for r in named.values() for k in split(r['trial_ids']) if k.startswith('NCT')}
    trials.update(r['identifier'] for r in main.values() if r['database'] == 'ClinicalTrials.gov')
    require(by['registry'].keys() == trials | EXTRA_REGISTRATIONS, 'Trial register coverage differs')
    report['total'] = len(rows)
    report['controlled_material'] = dict(Counter(r['material'] for r in by['controlled'].values()))
    report['main_material'] = dict(Counter(r['material'] for r in by['main'].values()))
    report['two_terms'] = {
        k: sum(r['rna_term'] == r['virology_term'] == 'yes' for r in m.values()) for k, m in by.items()
    }
    return by, report


def reconcile(tables, result):
    """Check both margins. Clinical observations and expression draws have different denominators."""
    host = tables['host-collection']
    inventory = tables['host-inventory']
    control = tables['viral-load']
    col = result['collection']
    duke = result['duke']
    vax = result['vaccine']
    assert_series = col['series']
    require(
        set(result) == {'collection', 'duke', 'vaccine'}
        and assert_series.keys() == host.keys()
        and len(host) == 19
        and len(control.keys() & host.keys()) == 8,
        'Incomplete host collection',
    )
    totals = Counter()
    for k, n in assert_series.items():
        counts = {a: b for a, b in n.items() if a != 'rows'}
        require(
            set(counts) <= {'no_verified_series', 'followup_schedule', 'reference_day', 'episode_only'}
            and all(type(v) is int and v > 0 for v in counts.values())
            and sum(counts.values())
            == n['rows']
            == int(host[k]['samples'])
            == int(inventory[k]['retained'])
            and host[k]['study_ids'] == inventory[k]['study_ids']
            and (k == 'GSE73072' or counts == {'no_verified_series': n['rows']}),
            'Changed series denominator or a new clinical match requires review',
        )
        totals.update(counts)
    controlled = sum(int(r['host_rows']) for r in control.values())
    require(
        totals == col['relation']
        and sum(totals.values()) == col['rows'] == 5541
        and controlled == col['exposure']['controlled infection group'] == 3179
        and sum(col['exposure'].values()) == col['rows']
        and all(
            int(r['host_rows']) == assert_series.get(k, {}).get('rows', 0) for k, r in control.items()
        )
        and all(
            r['verified_numeric_visit_link'] == ('yes' if k in {visits.PBMC, visits.NASAL, 'GSE73072'} else 'no')
            for k, r in control.items()
        )
        and {visits.PBMC, visits.NASAL, 'GSE73072'} <= control.keys(),
        'Expression inventory or verified visit status changed',
    )
    require(
        duke['labels'] == duke['followup_episodes'] == 17
        and duke['labels'] * 10 == duke['clinical_rows']
        and Counter(duke['observed'])
        == Counter(duke['followup']) + Counter(duke['reference']) + Counter(duke['unpaired'])
        and sum(duke['observed'].values()) == duke['clinical_rows']
        and duke['reference'] == {'not_detected': 34}
        and duke['followup'] == {'below_limit': 85, 'reported': 33}
        and duke['unpaired'] == {'not_detected': 17, 'reported': 1}
        and duke['complete_followup'] == 16
        and duke['with_reported'] == duke['followup_reported_episodes'] == 13
        and sum(duke['followup'].values()) == totals['followup_schedule']
        and sum(duke['reference'].values()) == totals['reference_day']
        and duke['paired'] == totals['reference_day'] + totals['followup_schedule']
        and duke['paired'] + totals['episode_only'] == ARRAYS['GSE73072'][1] == 355
        and duke['offsets'] == {'-2': totals['followup_schedule']},
        'Inconsistent DEE2 clinical counts, qualifiers or timing',
    )
    require(
        duke['aliases']
        == {
            'GSE17156': {'identical_array': 34},
            'GSE30550': {'identical_array': 267, 'episode_only': 1},
            'GSE52428': {'identical_array': 267},
            'HR-VILAGE-3K3M': {'mirror_geo_key': 355},
        }
        and duke['early_baseline_visits'] == {'hour -23': 16, 'hour 0': 1},
        'Duplicate release accounting differs',
    )
    require(
        vax['rna_samples'] == 82
        and vax['visits'] == 2 * vax['rna_samples']
        and vax['status'] == {'above_floor': 284, 'floor_code': 207, 'below_floor_review': 1}
        and vax['followup'] == 3 * vax['visits'] == sum(vax['status'].values())
        and 'GSE159884' not in host,
        'Vaccine visits, coding or denominator changed',
    )


def conclusions(name, key, universe, needed):
    rows = register(BASE / (name + '.csv'))
    items = index(rows, key)
    require(needed <= items.keys() <= universe, 'Missing or unknown clinical evidence target')
    fields = (key, 'disposition', 'finding', 'source') + (
        ('locator', 'next_check') if key == 'accession' else ()
    )
    revised = register(visits.BASE / (name + '.csv'))
    for r in rows + revised:
        require(
            tuple(r) == fields
            and r['disposition']
            and r['finding']
            and public_url(r['source'])
            and r.get('locator', True),
            'Malformed clinical evidence finding',
        )
    findings = visits.overlay(name, key, items, revised)
    if name == 'studies':
        findings['P0001']['finding'] = (
            '17 people and 355 blood RNA samples. Among 118 scheduled follow-up pairs, 33 have numeric titers. '
            'A companion table gives units of log10(TCID50/mL) for 12. Nine have matching reported hours. '
            'No simultaneous collection is verified.'
        )
        findings['P0453']['finding'] = (
            'Table 1 gives log10(TCID50/mL) for 12 nasal wash titers also printed in Huang Table S2A. '
            'This supports P0001 and adds no host RNA series or participants.'
        )
        findings['P0453']['source'] = duke_check.TABLE
        findings['P0016']['finding'] = (
            'Walters S1 links 74 participants and 296 clinical visits to 550 RNA samples, '
            'including 541 strict matches. Count each visit once across tissues. '
            'The published scale is GAPDH-normalized 40 − ΔCt. The 168 zero codes remain unexplained.'
        )
    else:
        findings['GSE73072'].update(
            finding=(
                'DEE2 only. Twelve of 33 numeric pairs have explicit units in the companion report. '
                'Nine have matching reported hours. No quantitative key was established for DEE3, DEE4 or DEE5.'
            ),
            locator='Huang S2A, Sobel Leonard Table 1, specimen metadata and overlapping blood arrays',
            next_check=duke_check.NOTE,
        )
        findings['GSE52428']['finding'] = (
            '267 H3N2 arrays overlap DEE2. They supply fractional hours for 67 scheduled follow-up pairs. '
            'Nine match reported nasal hours. The H1N1 subset is separate.'
        )
        for a in (visits.PBMC, visits.NASAL):
            findings[a]['next_check'] = measurement.FOLLOW_UP
    return findings


def check_sources(tables, by):
    all_ids = tables['all-records'].keys()
    support = register(BASE / 'support.csv')
    index(support, 'url')
    for r in support:
        require(
            tuple(r) == ('study_ids', 'scope', 'url', 'retrieved_utc', 'bytes', 'sha256')
            and r['scope']
            and public_url(r['url'])
            and r['retrieved_utc'].endswith('+00:00')
            and int(r['bytes']) > 0
            and re.fullmatch('[a-f0-9]{64}', r['sha256'])
            and split(r['study_ids']) <= all_ids,
            'Invalid supporting source',
        )
    mentions = register(BASE / 'mentions.csv')
    index(mentions, 'reference')
    for r in mentions:
        require(
            tuple(r) == ('reference', 'items', 'material', 'scope', 'url', 'sha256')
            and re.fullmatch(r'GSE\d+', r['reference'])
            and r['items']
            and split(r['items']) <= tables['controlled-decisions'].keys()
            and r['reference'] not in by['GEO']
            and r['reference'] not in by['GEO extension']
            and r['scope']
            and public_url(r['url'])
            and re.fullmatch('[a-f0-9]{64}', r['sha256']),
            'Invalid controlled citation check',
        )
    return {
        'support_files': len(support),
        'additional_citation_tokens': len(mentions),
        'citation_checks': dict(Counter(x['scope'] for x in mentions)),
    }


def address_links(tables, by):
    """Only a deposit record, the existing release map or an explicit decision supplies a resource link."""
    addresses = defaultdict(set)
    for name in ('releases', 'host-inventory'):
        for a, r in tables[name].items():
            addresses[a].update(split(r['study_ids']))
    for row in tables['assessments'].values():
        if row['database'] == 'GEO DataSets' and row['identifier'] in by['GEO']:
            addresses[row['identifier']].update(split(row['study_ids']))
    for a, p in ANCILLARY.items():
        addresses[a].add(p)
    require(all(v <= tables['all-records'].keys() for v in addresses.values()), 'Invalid resource link')
    return addresses


def resources(tables, by, result, addresses):
    geo = {**by['GEO'], **by['GEO extension']}
    named = tables['releases'].keys() | tables['host-inventory'].keys()
    all_refs = named | geo.keys() | ANCILLARY.keys()
    require(addresses.keys() <= all_refs, 'Resource is outside the documented review')
    checks = conclusions('findings', 'accession', all_refs, named | ANCILLARY.keys())
    require(
        {k for k, r in checks.items() if r['disposition'] in POSITIVE} == CLINICAL.keys()
        and all(p in addresses[a] for a, p in CLINICAL.items()),
        'New or reassigned linkage requires review',
    )
    output = []
    for a in sorted(all_refs):
        source = tables['releases'].get(a) or tables['host-inventory'].get(a)
        url = (
            source['url']
            if source
            else (
                'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=' + a
                if a.startswith('GSE')
                else 'https://doi.org/' + a
            )
        )
        g = geo.get(a, {})
        n = result['collection']['series'].get(a, {})
        proof = checks.get(a)
        if proof is None:
            require(
                g and g['virology_term'] == 'no', 'Potential virology field requires a documented check'
            )
            proof = dict(
                disposition='Metadata screen',
                finding='No quantitative key established in these GEO sample annotations. Study membership and supplementary files remain unverified.',
                source=url,
                locator='Sample fields only',
                next_check='Establish cohort membership and check linked clinical files.',
            )
        output.append(
            dict(
                accession=a,
                study_ids='|'.join(sorted(addresses.get(a, ()))),
                evidence='Targeted check' if a in checks else 'Metadata screen',
                disposition=proof['disposition'],
                linked_study=CLINICAL.get(a, ''),
                collection_rows=n.get('rows', 0),
                linked_rows=n.get('rows', 0) - n.get('no_verified_series', 0),
                followup_pairs=n.get('followup_schedule', 0),
                reference_pairs=n.get('reference_day', 0),
                study_day_pairs=n.get('study_day', 0),
                strict_day_pairs=result['walters']['series'].get(a, {}).get('strict_pairs', 0),
                exact_pairs=0,
                ancillary_baselines=result['vaccine']['rna_samples'] if a == 'GSE159884' else 0,
                finding=proof['finding'],
                next_check=proof['next_check'],
                url=url,
                source=proof['source'],
                locator=proof['locator'],
                geo_screen=g.get('kind', ''),
                annotation_rows=g.get('sample_rows', ''),
                annotation_signal=g.get('virology_term', ''),
            )
        )
    return output


def records(tables, by, addresses, series):
    all_ids = tables['all-records']
    lookup = index(series, 'accession')
    direct = defaultdict(list)
    sources = defaultdict(list)
    for a, ids in addresses.items():
        for k in ids:
            direct[k].append(a)
    for kind in ('catalog', 'main', 'supplement'):
        for t in by[kind].values():
            for key in split(t['study_ids']):
                sources[key].append(t)
    flags = {
        k
        for k, items in sources.items()
        if any(t['rna_term'] == t['virology_term'] == 'yes' for t in items)
    }
    checks = conclusions('studies', 'polis_id', all_ids.keys(), flags | set(CLINICAL.values()))
    require(
        {k for k, r in checks.items() if r['disposition'] in POSITIVE} == set(CLINICAL.values())
        and checks['P0001']['disposition'] == 'Linked series'
        and checks['P0552']['disposition'] == 'Vaccine follow-up',
        'Unexpected positive study assignment',
    )
    output = []
    for k, r in sorted(all_ids.items()):
        items = sources[k]
        refs = sorted(direct[k])
        cohort = tables['study-index'].get(k, {})
        rna = any(t['rna_term'] == 'yes' for t in items)
        clinical = any(t['virology_term'] == 'yes' for t in items)

        def sign(value):
            return 'yes' if value else 'no'

        specific = [
            lookup[a] for a in refs if lookup[a]['evidence'] == 'Targeted check' and addresses[a] == {k}
        ]
        if k in checks:
            proof = checks[k]
            evidence = 'Study check'
        elif len(specific) == 1:
            proof = specific[0]
            require(
                proof['disposition'] not in POSITIVE, 'Do not infer study links from resource membership'
            )
            evidence = 'Resource check'
        else:
            if cohort and not rna:
                message = (
                    'The catalog lists '
                    + cohort['modalities'].replace('|', ', ')
                    + '. No participant-linked host transcriptome and quantitative influenza measure was established.'
                )
            elif rna:
                message = 'A transcriptome term or release reference was present. No quantitative influenza series with a verified link to host RNA was established.'
            elif clinical:
                message = 'A virology or assay term was present. A corresponding coded human RNA series was not established.'
            else:
                message = 'No verified pairing in the screened material. The available record may be incomplete.'
            proof = dict(disposition='Record screen', finding=message, source=r['url'])
            evidence = 'Record screen'
        linked = '|'.join(sorted(a for a, p in CLINICAL.items() if p == k))
        require(split(linked) <= set(refs), 'Clinical accession and study ID disagree')
        pmids = {x['record'].split()[-1] for x in items if x['record'].startswith('PubMed ')}
        pmids.update(
            tables['additional-inclusions'][x['record']]['pmid']
            for x in items
            if x['kind'] == 'supplement'
        )
        output.append(
            dict(
                polis_id=k,
                type=r['type'],
                name=r['name'],
                publication_status=r['publication_status'],
                evidence=evidence,
                disposition=proof['disposition'],
                linked_accession=linked,
                resource_ids='|'.join(refs),
                pmids='|'.join(sorted(pmids)),
                screened_sources=len(items),
                rna_term=sign(rna),
                virology_term=sign(clinical),
                finding=proof['finding'],
                source=proof['source'],
                record_url=r['url'],
            )
        )
    return output


def assemble(tables, lock):
    by, report = coverage(tables, register(BASE / 'screen.csv'))
    result = read_json('results.json')
    reconcile(tables, result)
    result = visits.updated(result, json.loads((visits.BASE / 'results.json').read_text()))
    require(
        lock['series_sha256'] == tables['viral-load']['GSE73072']['annotation_sha256'],
        'The prior audit and current source file differ',
    )
    report.update(check_sources(tables, by))
    addresses = address_links(tables, by)
    series = resources(tables, by, result, addresses)
    studies = records(tables, by, addresses, series)
    linked = sum(r['linked_rows'] for r in series)
    report.update(
        dict(
            records=len(studies),
            resources=len(series),
            studies_by_evidence=dict(Counter(r['evidence'] for r in studies)),
            resources_by_evidence=dict(Counter(r['evidence'] for r in series)),
            host_series=len(tables['host-collection']),
            named_resources=len(tables['releases'].keys() | tables['host-inventory'].keys()),
            checked_arrays=sum(v[1] for v in ARRAYS.values()),
        )
    )
    require(
        sum(r['collection_rows'] for r in series) == result['collection']['rows']
        and linked == 972
        and sum(r['study_day_pairs'] for r in series) == 550
        and sum(r['strict_day_pairs'] for r in series) == 541
        and sum(r['followup_pairs'] for r in series) == 118
        and sum(r['reference_pairs'] for r in series) == 34
        and sum(r['ancillary_baselines'] for r in series) == 82
        and {r['accession']: r['linked_study'] for r in series if r['linked_study']} == CLINICAL
        and {a: r['polis_id'] for r in studies for a in split(r['linked_accession'])} == CLINICAL,
        'Inconsistent public clinical linkage totals',
    )
    summary = dict(
        edition=duke_check.EDITION,
        measurement_version=measurement.EDITION,
        visit_version=visits.EDITION,
        scope=report,
        **result,
        linked_collection_rows=linked,
        exact_same_time_pairs=0,
        private_values_in_public_files=False,
        interpretation='Walters links by study day. DEE2 has nine matches by reported hour within 118 scheduled pairs. No common timestamp was verified. Baseline vaccine RNA is separate. Unresolved links are not negative tests.',
    )
    return studies, series, summary


def html(studies, series, summary):
    text = (ROOT / 'templates/linkage.html').read_text(encoding='utf-8')
    payload = json.dumps(dict(studies=studies, series=series), ensure_ascii=False, separators=(',', ':'))
    day_rows = []
    for row in summary['walters']['days']:
        if not row['clinical_visits']:
            continue
        day = str(row['study_day']).replace('-', '−')
        both = row['both_strict']
        nasal = row['nasal_only_strict']
        blood = row['pbmc_only_strict']
        day_rows.append(
            f'<div class="day"><b>Day {day}</b>'
            f'<div class="strip" aria-hidden="true"><span class="a" style="flex:{both}"></span>'
            f'<span class="c" style="flex:{nasal}"></span><span class="d" style="flex:{blood}"></span></div>'
            f'<span><strong>{both}</strong> / {nasal} / {blood}</span></div>'
        )
    values = {
        'DAYS': ''.join(day_rows),
        'LICENSE': (ROOT / 'LICENSES/MIT.txt').read_text(encoding='utf-8'),
        'EDITION': escape(summary['edition']),
        'DATA': payload.replace('<', r'\u003c').replace('>', r'\u003e').replace('&', r'\u0026'),
        'STUDIES': f'{len(studies):,}',
        'RESOURCES': f'{len(series):,}',
    }
    for key, v in values.items():
        token = '@@' + key + '@@'
        require(text.count(token) == 1, 'Missing or repeated linkage token ' + key)
        text = text.replace(token, v)
    return text


def products(snapshot, out):
    lock = frozen(snapshot)
    supported = visits.evidence(snapshot)
    studies, series, summary = assemble(inputs(out), lock)
    summary['scope']['visit_support_files'] = supported
    summary['walters']['measurement'] = measurement.evidence(snapshot, summary['walters'])
    audit = duke_check.evidence(snapshot, summary['duke'])
    summary['duke']['measurement'] = audit
    for row in series:
        # Count a nested subset of existing follow-up pairs, never extra samples.
        is_duke = row['linked_study'] == 'P0001'
        row['reported_hour_pairs'] = audit['same_reported_hour']['pairs'] if is_duke else 0
        require(row['reported_hour_pairs'] <= row['followup_pairs'], 'Hour match outside Duke follow-up')
    return {
        'catalog/linkage-records.csv': csv_text(studies),
        'catalog/linkage-series.csv': csv_text(series),
        'catalog/walters-days.csv': csv_text(summary['walters']['days']),
        'catalog/linkage-summary.json': json.dumps(summary, sort_keys=True, ensure_ascii=False, indent=2)
        + '\n',
        'catalog/linkage.html': html(studies, series, summary),
    }
