"""Load the editable metadata, check crosswalks and calculate reproducible totals."""

from collections import Counter
import csv
import json
from datetime import date, datetime
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data'
BASE = [
    'studies',
    'sources',
    'releases',
    'counts',
    'populations',
    'overlaps',
    'requests',
    'historical',
    'collation',
]
REVIEW = [
    'hr_vilage',
    'legacy_ids',
    'reassessment',
    'vaccine_links',
    'vaccine_evidence',
    'queries',
    'hits',
    'trials',
    'repository_screen',
    'dee_protocols',
    'geo',
    'geo_fields',
    'hr_mixed',
    'bibliography',
    'other_references',
    'related_reports',
    'report_aliases',
    'resource_totals',
    'pilot',
    'additional',
    'registrations',
    'groups',
    'access',
    'corrections',
    'notices',
    'sample_sheets',
    'shortlist',
    'challenge_leads',
    'reviewers',
    'title_screen',
]
MANY = set(
    'study_ids source_ids scope_sources modalities specimens query_ids subtype claim_ids '
    'review_sources hct_rows characteristic_names supplementary_files '
    'geo_pmids result_pmids derived_pmids source_keys'.split()
)
INTEGER = set(
    'records people year subjects observations report_year report_people hits enrollment '
    'geo_samples samples person_labels time_labels distinct_pairs extra_pair_rows missing_person '
    'missing_time missing_study_group carrat_reference priority listed_records '
    'source_rows unlabelled repeated_labels reference_plus_two missing_arm changing_arm'.split()
)
DISPOSITIONS = {
    'Documented': 'Evidence of a human influenza challenge or assigned vaccination study or study family. Eligibility and linkage still require review.',
    'Candidate': 'Trial lead, repository family, or analysis with an unresolved parent or evidence gap.',
    'Combined': 'Combined, secondary or follow-up analysis. Keep linked to parent records.',
    'Pipeline': 'Registered or proposed work awaiting results or participant flow.',
    'Watch': 'Pending scope, other subtype or stopped work.',
    'Excluded': 'Outside the current exposure definition. Retained to prevent accidental inclusion.',
    'Anchor': 'Non-influenza comparator. Excluded from the influenza synthesis.',
}
PATHWAYS = {
    'Infection challenge': 'Check the controlled influenza infection arm and its repeated host outcomes.',
    'Vaccine then infection': 'Assess trial vaccination and subsequent controlled infection separately.',
    'Assigned vaccine': 'The trial assigns influenza vaccination. Deliberate infection is unnecessary.',
    'Check arms': 'Separate mixed groups, linked studies or uncertain exposure sequences before review.',
    'Outside scope': 'Observational exposure alone or a non-influenza comparison.',
}
ROLES = {
    'Dataset': 'Primary host assay release or designated study data resource.',
    'Companion': 'Clinical, symptom or supporting files.',
    'Overlap': 'An earlier series that may repeat profiled participants.',
    'Mirror': 'Alternative representation of data indexed elsewhere.',
    'Index': 'Umbrella project covering child records.',
    'Hold': 'Identity, file scope or the relevant subset is unresolved.',
    'Ancillary': 'Associated analysis outside the primary longitudinal scope.',
    'Derived': 'Downstream features or integrated analysis outputs.',
    'Code': 'Analysis software.',
}
ACCESS = {
    'Open': 'Public files or a public file listing were identified. Review licenses and row selection before use.',
    'Managed': 'Controlled access. The public record describes files that require authorization for a specified use. A listing or login does not confer access or redistribution rights.',
    'Registration': 'The study custodian describes a registration step and terms for access.',
    'Request': 'Apply to the named archive or custodian. No approval is implied.',
    'Check terms': 'An identifier exists. File access or terms still need verification.',
}
DEES = ('P0001', 'P0002', 'P0003', 'P0004')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def archive_cutoff(snapshot, archive):
    """A new catalog date must not extend the decision window of a fixed review."""
    reviewed = date.fromisoformat(snapshot['reviewed_utc'])
    recorded = date.fromisoformat(archive.parent.name.split('.', 1)[0])
    return min(reviewed, recorded)


def public_url(value):
    """Basic URL hygiene. Content and sharing rights still require review."""
    u = urlsplit(value or '')
    return (
        u.scheme == 'https'
        and u.hostname
        and not u.username
        and not u.password
        and not any(c.isspace() for c in value)
    )


def plain_cell(value, key, where):
    """Public table cells contain plain text. Keep signed numeric time grids usable."""
    require(all(c.isprintable() for c in value), f'{where} control character in {key}')
    if value.startswith(('=', '+', '-', '@')):
        numeric = (
            key == 'observed_days'
            and re.fullmatch(r'-?\d+(\.\d+)?(, *-?\d+(\.\d+)?)*', value)
            or key == 'observed_hours'
            and re.fullmatch(r'-?\d+(\|-?\d+)*', value)
        )
        require(numeric, f'{where} spreadsheet formula prefix in {key}')
    # ClinicalTrials.gov permits AREA[Field](terms) in a search expression.
    markup = re.search(r'</?[A-Za-z][^>]*>', value)
    if key not in {'query', 'old_query', 'new_query'}:
        markup = markup or re.search(r'\]\s*\(', value)
    require(not markup, f'{where} unexpected markup in {key}')


def read_table(path, *, columns=None):
    """Keep source dates and identifiers verbatim. Empty scalar fields are null."""
    result = []
    with path.open(encoding='utf-8', newline='') as handle:
        rows = csv.DictReader(handle)
        require(
            rows.fieldnames
            and all(k and k.strip() == k for k in rows.fieldnames)
            and len(rows.fieldnames) == len(set(rows.fieldnames)),
            f'{path.name} has a missing or duplicate header',
        )
        if columns is not None:
            require(rows.fieldnames == columns, f'{path.name} differs from the declared column schema')
        for i, row in enumerate(rows, 2):
            where = f'{path.name} row {i}'
            require(
                None not in row and None not in row.values(), f'{where} has an incorrect field count'
            )
            for key, val in row.items():
                require(val == val.strip(), f'{where} has extra space in {key}')
                plain_cell(val, key, where)
                if key in MANY:
                    row[key] = val.split('|') if val else []
                elif key == 'observed_days':
                    row[key] = [float(x.strip()) for x in val.split(',')]
                elif key == 'results_posted':
                    require(val in ('true', 'false', ''), f'{where} has invalid results flag')
                    row[key] = (val == 'true') if val else None
                elif key in INTEGER and val:
                    require(val.isdecimal(), f'{where} has non-integer {key}')
                    row[key] = int(val)
                else:
                    row[key] = val or None
            result.append(row)
    require(result, f'Empty table {path}')
    return result


def indexed(records, key):
    mapping = {r[key]: r for r in records}
    require(len(records) == len(mapping) and None not in mapping, f'Missing or duplicate {key}')
    return mapping


def ai_record(folder, version):
    """The public record of an AI first reading of this edition, or None when there is none.

    The answer table and the decisions are published with the record and never stand without it."""
    reading = folder / 'review/history' / str(version) / 'ai-screening'
    path = reading / 'run.json'
    if path.is_file():
        try:
            run = json.loads(path.read_text(encoding='utf-8'))
        except ValueError:
            run = None
        # An emptied record is still a record. Taken for no reading, it would lose its marks without notice.
        require(
            isinstance(run, dict) and run,
            'The public record of the AI reading is empty or malformed. Restore it from the history of the repository',
        )
        return run
    left = sorted(p.name for p in reading.iterdir() if p.name != '.DS_Store') if reading.is_dir() else []
    require(not left, f'Files of an AI reading stand without its record: {", ".join(left)}')
    return None


def load_data(folder=DATA):
    from screening import read_decisions

    schema = json.loads((folder / 'schema.json').read_text(encoding='utf-8'))
    paths = {k: f'{k}.csv' for k in BASE}
    paths.update({k: f'review/{k}.csv' for k in REVIEW})
    require(set(schema.get('columns', {})) == set(paths.values()), 'Incomplete catalog schema')
    tables = {
        k: read_table(folder / path, columns=schema['columns'][path]) for k, path in paths.items()
    }
    snapshot = json.loads((folder / 'review/snapshot.json').read_text(encoding='utf-8'))
    validate_edition(snapshot, schema)
    history = folder / 'review/history'
    focused = history / snapshot['focus_version'] / 'focus.json'
    return {
        'focus_reading': json.loads(focused.read_text(encoding='utf-8')),
        'decisions': read_decisions(folder / 'review/decisions.csv'),
        'snapshot': snapshot,
        # Counts and digests from an AI first reading. Never a source of reviewer votes.
        'ai_reading': ai_record(folder, snapshot.get('version')),
        'search_run': json.loads((folder / 'review/run.json').read_text(encoding='utf-8')),
        'report_checks': json.loads((folder / 'review/report_checks.json').read_text(encoding='utf-8')),
        'metadata_audit': json.loads(
            (folder / 'review/metadata_audit.json').read_text(encoding='utf-8')
        ),
        'definitions': {
            'dispositions': DISPOSITIONS,
            'pathways': PATHWAYS,
            'roles': ROLES,
            'access': ACCESS,
        },
        **tables,
    }


def validate_edition(snapshot, schema):
    for field in ('scope', 'protocol_version', 'scope_version'):
        require(
            snapshot.get(field) and snapshot[field] == schema.get(field), f'Unreviewed {field} change'
        )
    stamp = snapshot.get('reviewed_utc', '')
    require(
        isinstance(stamp, str) and date.fromisoformat(stamp).isoformat() == stamp,
        'Expected a UTC calendar date',
    )
    require(
        re.fullmatch(re.escape(stamp) + r'\.[1-9][0-9]*', snapshot.get('version', '') or ''),
        'Edition must be the review date and a positive revision number',
    )
    for field in ('search_version', 'focus_version'):
        value = snapshot.get(field) or ''
        require(re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}\.[1-9][0-9]*', value)
                and date.fromisoformat(value[:10]) <= date.fromisoformat(stamp), f'Invalid {field}')
    for field in ('hr_vilage_revision', 'hct_revision'):
        require(re.fullmatch('[a-f0-9]{40}', snapshot.get(field, '') or ''), f'Unpinned {field}')


def validate(d, *, schema_path=DATA / 'schema.json'):
    studies = indexed(d['studies'], 'polis_id')
    aliases = indexed(d['legacy_ids'], 'previous_id')
    indexed(d['legacy_ids'], 'polis_id')
    expected = {f'P{i:03d}': f'P{i:04d}' for i in range(1, 97) if i != 9}
    require({k: r['polis_id'] for k, r in aliases.items()} == expected, 'Changed legacy study mapping')
    sources = indexed(d['sources'], 'source_id')
    indexed(d['sources'], 'url')
    releases = indexed(d['releases'], 'accession')
    queries = indexed(d['queries'], 'query_id')
    trials = indexed(d['trials'], 'trial_id')
    hr = indexed(d['hr_vilage'], 'polis_id')
    indexed(d['hr_vilage'], 'hr_id')
    geo = indexed(d['geo'], 'accession')
    detail = indexed(d['geo_fields'], 'accession')
    papers = indexed(d['bibliography'], 'pmid')
    pubmed_links = {
        urlsplit(r['url']).path.strip('/')
        for r in sources.values()
        if urlsplit(r['url']).netloc == 'pubmed.ncbi.nlm.nih.gov'
    }
    require(set(papers) == pubmed_links, 'Every PubMed reference needs a matching bibliography entry')
    for pmid, paper in papers.items():
        require(
            pmid.isdecimal() and paper['short_title'] and paper['published'] and paper['journal'],
            f'Incomplete citation for {pmid}',
        )
    for sid, source in sources.items():
        if sid.startswith('PMID'):
            require(
                source['url'] == f'https://pubmed.ncbi.nlm.nih.gov/{sid[4:]}/',
                f'{sid} wrong PubMed URL',
            )
        if sid.startswith('NCT'):
            require(
                sid in trials and trials[sid]['url'] == source['url'], f'{sid} missing registry screen'
            )
    indexed(d['historical'], 'source_id')
    for ref, report in indexed(d['related_reports'], 'source_id').items():
        require(
            report['focus'] and report['interpretation'] and ref.startswith('PMID'),
            f'{ref} incomplete related report',
        )
        require(
            all(ref in studies.get(pid, {}).get('source_ids', []) for pid in report['study_ids']),
            f'{ref} related article needs reciprocal study links',
        )
    scope = d['snapshot']
    validate_edition(scope, json.loads(schema_path.read_text(encoding='utf-8')))
    for tag, record in [('hr_vilage_revision', 'HR'), ('hct_revision', 'HCT-DATA')]:
        require(scope[tag] in sources[record]['url'], f'Snapshot mismatch for {tag}')
    for table in BASE + REVIEW:
        for i, row in enumerate(d[table], 2):
            where = f'{table} row {i}'
            for key in MANY & row.keys():
                vals = row[key]
                require(
                    len(vals) == len(set(vals)) and all(v and v.strip() == v for v in vals),
                    f'{where} has duplicate or empty entries in {key}',
                )
            for key in ('source_ids', 'scope_sources', 'review_sources'):
                if key in row:
                    require(bool(row[key]) or key == 'review_sources', f'{where} lacks {key}')
                    for ref in row[key]:
                        require(ref in sources, f'{where} unknown source {ref}')
            if 'source_id' in row:
                require(row['source_id'] in sources, f'{where} unknown source')
            if 'study_ids' in row:
                require(
                    bool(row['study_ids']) or table in ('historical', 'trials', 'shortlist'),
                    f'{where} missing study',
                )
            for pid in row.get('study_ids', [row.get('polis_id')] if 'polis_id' in row else []):
                require(pid in studies, f'{where} unknown study {pid}')
            if 'url' in row:
                require(public_url(row['url']), f'{where} invalid source URL')
    from integrity import validate_evidence

    validate_evidence(d)
    from relationships import validate_groups

    validate_groups(d)
    for pid, r in studies.items():
        require(
            re.fullmatch(r'P[0-9]{4}', pid) and pid not in {'P0000', 'P0009'},
            f'Invalid study {pid}',
        )
        require(
            r['disposition'] in DISPOSITIONS and r['pathway'] in PATHWAYS, f'{pid} invalid classification'
        )
        require(
            all(
                r[k]
                for k in (
                    'name',
                    'subtype',
                    'modalities',
                    'year_basis',
                    'design',
                    'specimens',
                    'scope_check',
                    'source_ids',
                    'evidence_note',
                )
            ),
            f'{pid} incomplete',
        )
        require(
            (r['disposition'] == 'Anchor') == bool(set(r['subtype']) & {'HRV', 'RSV', 'SARS-CoV-2'}),
            f'{pid} comparator leak',
        )
        require(
            (r['pathway'] == 'Outside scope') == (r['disposition'] in {'Excluded', 'Anchor'}),
            f'{pid} exposure conflicts with disposition',
        )
        require(r['year'] is not None or r['year_basis'].startswith('Undated'), f'{pid} missing year')
        require(set(r['scope_sources']) <= set(r['source_ids']), f'{pid} missing scope evidence')
        named = set(re.findall(r'\bH[13]N[12]\b', r['name']))
        require(not named or named <= set(r['subtype']), f'{pid} subtype contradicts the catalog label')
        if r['disposition'] == 'Documented':
            require(any(x.startswith('PMID') for x in r['source_ids']), f'{pid} needs a publication')
            allowed = {'H1N1', 'H3N2', 'Influenza A'}
            if r['pathway'] == 'Assigned vaccine':
                allowed.update({'Seasonal vaccine', 'LAIV'})
            require(set(r['subtype']) <= allowed, f'{pid} review scope first')
    for key, r in releases.items():
        require(r['role'] in ROLES and r['access'] in ACCESS, f'{key} unknown type')
        require((r['records'] is None) == (r['unit'] is None), f'{key} missing count or unit')
        require(r['records'] is None or r['records'] > 0, f'{key} invalid count')
        if r['role'] == 'Dataset':
            require(
                all(set(r['modalities']) <= set(studies[pid]['modalities']) for pid in r['study_ids']),
                f'{key} dataset modality absent from linked study',
            )
            require(
                not any(
                    studies[p]['disposition'] in ('Watch', 'Anchor', 'Excluded', 'Pipeline')
                    for p in r['study_ids']
                ),
                f'{key} outside scope',
            )
    for row in d['counts']:
        require(
            row['people'] and row['people'] > 0 and row['definition'] and row['population'],
            'Every population count needs a definition and a positive value',
        )
    unique_claims = {
        (tuple(r['study_ids']), r['population'], r['definition'], tuple(r['source_ids']))
        for r in d['counts']
    }
    require(len(unique_claims) == len(d['counts']), 'Duplicate population claim')
    require(all(len(r['study_ids']) > 1 for r in d['overlaps']), 'Orphan overlap')
    for pid, r in hr.items():
        require(
            r['accession'] in releases and pid in releases[r['accession']]['study_ids'],
            f'{pid} missing HR release crosswalk',
        )
        require(
            r['observed_days'] == sorted(set(r['observed_days'])), f'{pid} invalid observation times'
        )
        require(r['observations'] >= r['subjects'] > 0, f'{pid} invalid subject count')
        # Compare time coverage only for explicitly full-series extracts.
        if r['accession'] in {'GSE61754', 'GSE90732'}:
            summary = detail.get(r['accession'])
            require(
                summary
                and len(r['observed_days']) == summary['time_labels']
                and r['observations'] == summary['samples'],
                f'{pid} full-series coverage mismatch',
            )
        require(
            any(
                c['study_ids'] == [pid]
                and c['people'] == r['subjects']
                and 'HR' in c['source_ids']
                and c['population'] == 'Profiled'
                for c in d['counts']
            ),
            f'{pid} HR denominator mismatch',
        )
    require(
        'HR-VILAGE-3K3M' in releases
        and sum(r['observations'] for r in hr.values()) == releases['HR-VILAGE-3K3M']['records'],
        'HR-VILAGE total mismatch',
    )
    require(
        not set(indexed(d['hr_mixed'], 'accession')).intersection(r['accession'] for r in hr.values()),
        'Mixed exposure included in HR-VILAGE',
    )
    protocols = indexed(d['dee_protocols'], 'polis_id')
    require(set(protocols) == set(DEES), 'Review the DEE crosswalk')
    for record in d['pilot']:
        pid = record['polis_id']
        require(
            pid in studies and studies[pid]['subtype'] == [record['virus_label']],
            f'{pid} pilot subtype mismatch',
        )
    for pid, r in protocols.items():
        require(
            pid in hr
            and pid in studies
            and hr[pid]['subjects'] == r['report_people']
            and r['label'] == studies[pid]['name']
            and studies[pid]['year'] == r['report_year']
            and r['source_ids'],
            f'{pid} published subset discrepancy',
        )
    require(
        set(geo) == set(detail) == {k for k, r in releases.items() if r['repository'] == 'GEO'},
        'GEO registry and field audit must cover the same series',
    )
    for key, r in geo.items():
        a = detail[key]
        require(
            r['geo_samples'] == releases[key]['records'] == a['samples'], f'{key} sample counts differ'
        )
        require(releases[key]['url'] == r['url'], f'{key} link mismatch')
        for field, values, missing in [
            ('person_field', 'person_labels', 'missing_person'),
            ('time_field', 'time_labels', 'missing_time'),
        ]:
            if a[field]:
                require(
                    a[field] in a['characteristic_names']
                    and 0 < a[values] <= a['samples'] - a[missing],
                    f'{key} field coverage inconsistent',
                )
            else:
                require(
                    a[values] is None and a[missing] is None, f'{key} unknown field silently imputed'
                )
        if a['distinct_pairs'] is not None:
            require(a['distinct_pairs'] <= a['person_labels'] * a['time_labels'], f'{key} excess pairs')
            grouped = a['distinct_pairs'] + a['extra_pair_rows']
            require(
                a['samples'] - a['missing_time'] - a['missing_person'] <= grouped <= a['samples'],
                f'{key} pair count does not reconcile',
            )
        else:
            require(a['extra_pair_rows'] is None, f'{key} paired records require both fields')
    pairs, matches = set(), Counter()
    for hit in d['hits']:
        pair = (hit['database'], hit['identifier'])
        require(
            pair not in pairs and hit['query_ids'] and hit['identifier'],
            f'Duplicate or untraceable hit {pair}',
        )
        pairs.add(pair)
        for q in hit['query_ids']:
            require(
                q in queries and queries[q]['database'] == hit['database'],
                f'Invalid query match {pair}',
            )
            matches[q] += 1
    for q, r in queries.items():
        require(r['query'] and r['purpose'] and matches[q] == r['hits'], f'{q} search count mismatch')
    trial_ids = {x for k, x in pairs if k == 'ClinicalTrials.gov'}
    trial_ids.update(r['identifier'] for r in d['additional'] if r['database'] == 'ClinicalTrials.gov')
    require(trial_ids == set(trials), 'Every registry hit must have a decision')
    for tid, r in trials.items():
        require(
            r['url'] == f'https://clinicaltrials.gov/study/{tid}' and re.fullmatch(r'NCT\d{8}', tid),
            f'{tid} wrong registry link',
        )
        require(r['decision'] in ('Catalogued', 'Screened out', 'Unresolved'), f'{tid} invalid registry decision')
        require(
            (r['decision'] == 'Catalogued') == bool(r['study_ids']) and r['basis'],
            f'{tid} inconsistent screening decision',
        )
        require(
            all(tid in studies[k]['source_ids'] for k in r['study_ids']),
            f'{tid} missing study citation',
        )
    screened = set()
    for r in d['repository_screen']:
        pair = (r['database'], r['identifier'])
        require(pair in pairs and pair not in screened, f'Duplicate or untraceable screen {pair}')
        screened.add(pair)
        require(
            r['decision'] in ('Catalogued', 'Alias', 'Screened out', 'Unresolved') and r['note'],
            f'Missing repository decision or explanation for {pair}',
        )
        require(
            (r['decision'] in ('Catalogued', 'Alias')) == bool(r['accession']),
            f'Invalid repository screen for {pair}',
        )
        if r['accession']:
            require(r['accession'] in releases, f'Unmatched release {r["accession"]}')
        if r['decision'] == 'Catalogued':
            require(r['identifier'] == r['accession'], f'Check repository alias for {pair}')
    expected = {pair for pair in pairs if pair[0] not in ('PubMed', 'ClinicalTrials.gov')}
    require(screened == expected, 'Every repository hit must have one decision')
    tasks = indexed(d['collation'], 'accession')
    require(
        set(tasks)
        == {k for k, v in releases.items() if v['role'] == 'Dataset' and v['access'] == 'Open'},
        'The collation plan must cover exactly the primary public listings',
    )
    for key, item in tasks.items():
        require(
            item['priority'] in (1, 2, 3, 4)
            and item['owner_role']
            and item['next_step']
            and item['acceptance']
            and item['status'] in ('Pilot', 'Queued', 'Hold'),
            f'{key} incomplete collation task',
        )
        require(
            item['reuse_status'] in ('Review terms', 'Restricted', 'Verified'),
            f'{key} reuse status missing',
        )
        require(
            public_url(item['terms_url'])
            and item['terms_date']
            and item['terms_note']
            and item['terms_level'] in ('Repository', 'Deposit'),
            f'{key} requires dated terms evidence',
        )
        require(
            date.fromisoformat(item['terms_date']) <= date.fromisoformat(scope['reviewed_utc']),
            f'{key} terms dated after review',
        )
        require(
            (item['reuse_status'] == 'Verified') == bool(item['verified_use']),
            f'{key} verified use must match the rights decision',
        )
    from vaccine_links import validate_review

    validate_review(d)
    validate_run(d)
    from audit_pilot import verify

    verify(d['pilot'], d['hr_vilage'], d['dee_protocols'], detail['GSE73072']['samples'])
    from audit_metadata import validate_snapshot

    validate_snapshot(d)
    from audit_resources import validate_totals
    from audit_reports import validate_reports
    from audit_versions import revisions

    revisions(d)
    validate_totals(d)
    validate_reports(d)
    from screening import record_key, reconcile, validate_reviewers

    validate_reviewers(d)
    queue, d['review_status'] = reconcile(d)
    from shortlist import MAX_READS, check_budget, reading_list
    from title_screen import validate as validate_titles
    from ai_focus import validate as validate_focus
    from sample_sheets import validate as validate_sheets

    validate_sheets(d)
    validate_titles(d, [record_key(r) for r in queue])
    previous = ai_record(schema_path.parent, scope['search_version'])
    validate_focus(d, previous)
    d['reading_list'] = reading_list(d, queue)
    d['human_readings'] = MAX_READS - check_budget(d, d['decisions'])
    # An empty record is still a record. It is checked like any other and fails.
    if d.get('ai_reading') is not None:
        from ai_screen import validate_run as validate_reading

        validate_reading(d, d['ai_reading'])


def validate_run(d, *, historical=False):
    from refresh import signature, ENTREZ
    from recheck_searches import check_grouping

    run = d['search_run']
    require(run['complete'] is True, 'The saved search run was incomplete')
    dt = lambda s: datetime.strptime(s, '%Y-%m-%dT%H:%M:%SZ')
    start, end = dt(run['started_utc']), dt(run['finished_utc'])
    require(
        start <= end and end.date() <= date.fromisoformat(d['snapshot']['reviewed_utc']),
        'Check the release and search dates',
    )
    groups = {q['query_id']: set() for q in d['queries']}
    for hit in d['hits']:
        for qid in hit['query_ids']:
            groups[qid].add(hit['identifier'])
    require(set(run['queries']) == set(groups), 'Search manifest differs from query ledger')
    for q in d['queries']:
        key = q['query_id']
        if not historical:
            check_grouping(q['query'])
        entry = run['queries'][key]
        if q['database'] in ENTREZ:
            require(entry.get('translation'), f'{key} needs the NCBI translated query')
        require(
            start <= dt(entry['started_utc']) <= dt(entry['finished_utc']) <= end,
            f'{key} invalid search dates',
        )
        expected = signature(q, groups[key])
        require(
            all(entry.get(k) == v for k, v in expected.items()),
            f'{key} query or identifier digest mismatch',
        )


def statistics(d):
    """Only count like units. No summation across people or distinct study arms."""
    documented = [r for r in d['studies'] if r['disposition'] == 'Documented']
    primary = [r for r in d['releases'] if r['role'] == 'Dataset']
    resources = [r['accession'] for r in primary if r['access'] == 'Open']
    frequency = lambda rows, key: dict(sorted(Counter(r[key] for r in rows).items()))
    return {
        'catalog_records': len(d['studies']),
        'dispositions': frequency(d['studies'], 'disposition'),
        'documented_by_scope': frequency(documented, 'scope_check'),
        'documented_by_pathway': frequency(documented, 'pathway'),
        'documented_by_programme': frequency(documented, 'programme'),
        'documented_by_subtype': dict(
            sorted(Counter(' / '.join(r['subtype']) for r in documented).items())
        ),
        'release_records': len(d['releases']),
        'by_role': frequency(d['releases'], 'role'),
        'dataset_access': frequency(primary, 'access'),
        'managed_roles': frequency([r for r in d['releases'] if r['access'] == 'Managed'], 'role'),
        'open_datasets': resources,
        'open_without_current_metadata': sorted(
            r['accession']
            for r in d['access']
            if r['accession'] in resources and r['evidence_type'] != 'Metadata checked'
        ),
        'geo_series': len(d['geo']),
        'hr_rows': len(d['hr_vilage']),
        'hr_series': len({r['accession'] for r in d['hr_vilage']}),
        'hr_subject_entries': sum(r['subjects'] for r in d['hr_vilage']),
        'hr_observations': sum(r['observations'] for r in d['hr_vilage']),
        'collation_status': frequency(d['collation'], 'status'),
        'raw_search_hits': sum(q['hits'] for q in d['queries']),
        'distinct_hits': len(d['hits']),
        'queries': len(d['queries']),
        'database_hits': frequency(d['hits'], 'database'),
        'trial_decisions': frequency(d['trials'], 'decision'),
        'repository_decisions': frequency(d['repository_screen'], 'decision'),
        'historical_references': len(d['historical']),
        'historical_linked': sum(bool(r['study_ids']) for r in d['historical']),
        'related_reports': len(d['related_reports']),
        'evidence_sources': len(d['sources']),
        'pubmed_citations': len(d['bibliography']),
        'population_claims': len(d['counts']),
        'unique_people': None,
    }


def catalog(folder=DATA, *, unread=False, original_decisions=False):
    """Load and validate the tables. A test that brings its own votes starts unread, whatever was decided."""
    data = load_data(folder)
    if original_decisions:
        import review_results as original

        require(not unread, 'Select only one decision frame')
        saved = folder / original.FOLDER.relative_to(DATA)
        files = original.read(saved / 'files.csv', original.FILE)
        votes = original.read(saved / 'readings.csv', original.ENTRY)
        data['decisions'] = original.reconcile(data, files, votes)[0]
    if unread:
        data['decisions'], data['title_screen'], data['reviewers'] = [], [], []
        data['snapshot']['other_reads'] = 0
    validate(data, schema_path=folder / 'schema.json')
    data['metrics'] = statistics(data)
    from population_checks import BASE as population_history, reconcile as check_populations

    local_history = folder / population_history.relative_to(DATA)
    if local_history.is_dir():
        data['population_checks'] = check_populations(data, local_history)
    from field_audit import BASE as field_history, reconcile as check_fields

    local_fields = folder / field_history.relative_to(DATA)
    if local_fields.is_dir():
        data['field_checks'], data['appraisals'] = check_fields(data, local_fields)
    if not unread and data.get('title_screen'):
        import record_index
        import review_results

        archive = folder / review_results.FOLDER.relative_to(DATA)
        edition = data['snapshot'].get('assessment_version')
        if archive.is_dir() or edition:
            require(edition == review_results.EDITION and archive.is_dir(), 'Missing or changed evidence archive')
            assessments, data['assessment_files'] = review_results.published(data, archive)
            data['assessments'] = record_index.released(data, assessments, archive)
            data['record_index'] = record_index.inventory(data, data['assessments'])
            if data['snapshot'].get('recheck_version'):
                import recheck_report as checks
                import title_audit

                require(data['snapshot']['recheck_version'] == checks.BASE.parent.name,
                        'Eligibility check archive changed')
                checks_folder = folder / checks.BASE.relative_to(DATA)
                titles_folder = folder / title_audit.BASE.relative_to(DATA)
                data['rechecks'] = checks.published(data, checks_folder, titles_folder)
                data['assessments'] = checks.annotate(data['assessments'], data['rechecks'])
            # The original sheet and release imports predate these source groups. Preserve both as entered.
            for paper in data['reading_list']:
                if paper['pmid'] in record_index.FOCUS:
                    require(not paper['study_ids'], 'Shortlist now has two sources for one paper link')
                    paper['study_ids'] = [record_index.FOCUS[paper['pmid']]]
            if data['snapshot'].get('host_links_version'):
                import host_links

                require(data['snapshot']['host_links_version'] == host_links.BASE.parent.name
                        and data.get('rechecks'), 'Missing host source checks')
                links = folder / host_links.BASE.relative_to(DATA)
                raw = folder / host_links.host.FROZEN.relative_to(DATA)
                data['host_fields'], data['host_appraisals'], data['host_sources'] = host_links.published(
                    data, links, raw
                )
            if data['snapshot'].get('confirmation_version'):
                import confirmation

                require(data['snapshot']['confirmation_version'] == confirmation.BASE.parent.name
                        and data.get('host_sources'), 'Missing confirmation evidence')
                records = folder / confirmation.BASE.relative_to(DATA)
                data['confirmation'] = confirmation.published(data, records)
                data['assessments'] = confirmation.annotate(data['assessments'], data['confirmation'])
                data['host_confirmation'] = confirmation.source_checks(data)
            import denominators

            archive = folder / denominators.BASE.relative_to(DATA)
            version = data['snapshot'].get('denominator_version')
            if archive.is_dir() or version or data.get('confirmation'):
                require(version == denominators.BASE.parent.name and archive.is_dir()
                        and data.get('confirmation'), 'Missing population audit evidence')
                data['denominators'] = denominators.published(data, archive)
                data['assessments'] = denominators.annotate(data['assessments'], data['denominators'])
            import host_extension

            extension = folder / host_extension.FROZEN.relative_to(DATA)
            version = data['snapshot'].get('host_extension_version')
            if extension.is_dir() or version:
                require(version == host_extension.FROZEN.parent.name and extension.is_dir()
                        and data.get('denominators'), 'Missing supplementary host evidence')
                extra, coverage = host_extension.check_published(extension)
                data['host_extension'], data['extension_links'] = host_extension.links(data, extra)
                data['extension_coverage'] = coverage
                import host_inventory
                data['host_inventory'] = host_inventory.build(data, folder / host_inventory.host.FROZEN.relative_to(DATA))
                import shortlist
                data['reading_list'] = shortlist.with_findings(data)
                import publication_status as notices

                documents = folder / notices.ROOT.relative_to(DATA)
                version = data['snapshot'].get('publication_status_version')
                if documents.is_dir() or version:
                    require(version == notices.ROOT.name and documents.is_dir(), 'Missing publication status')
                    require(data['snapshot'].get('publication_check_version') == notices.EXPANDED.parent.name
                            and (folder / notices.EXPANDED.relative_to(DATA)).is_dir(),
                            'Missing supplemental publication check')
                    notices.attach(data, documents)
    return data
