"""Attach source-supported study, visit, specimen and assignment fields to the RNA priority set."""

from collections import Counter, defaultdict
import csv
import gzip
import json
import re

from catalog import ROOT, indexed, require
import host_data as host
import host_extension
import rna_quality as quality
from rna_sources import NASAL_IDF, read

COHORTS = ROOT / 'docs/quality/rna-cohorts.csv'
PAPERS = COHORTS.with_name('rna-evidence.csv')
PAPER_HASH = '3c41cfdc80a6ac569e5cb33cfed9c56ae731d92012002606d1d59ad793f6bad1'
TRIALS = COHORTS.with_name('rna-registrations.csv')
TRIAL_HASH = '2971ff65158a904f983abab78280d3355636bfb605dfa72a605fd02f7115ea88'
IMMPORT = COHORTS.with_name('rna-immport.csv')
IMMPORT_HASH = '263ddc00b2cccb2116d70fc6c98cd903cdbbe0cd2b7135b82ed3864c42ec7585'
COHORT_HASH = '8b694be43af39f55b984e200ab65c03f47ad83468e8351126bc24f246f0c1252'
OXFORD = 'GSE61754'
DUKE = 'GSE73072'
NASAL = 'E-MTAB-13038'
SINGAPORE = 'GSE107990'
VAX = 'GSE102012'
CHIMERIC = 'GSE217770'
SEASONS = ('GSE120717', 'GSE120718')
SERIES = (DUKE, OXFORD, NASAL, VAX, CHIMERIC, SINGAPORE, *SEASONS)
# Codes are study-local. Some codes in this source describe a subtype, not an intervention.
SOURCE_GROUP = {
    DUKE: {'G01': 'H1N1', 'G02': 'H3N2'},
    OXFORD: {'G01': 'Control', 'G02': 'Vaccinee'},
    VAX: {'G01': 'H5N1', 'G02': 'H5N1+AS03'},
    CHIMERIC: {'G01': 'IIV8/AS03-IIV5/AS03', 'G02': 'LAIV8-IIV5', 'G03': 'LAIV8-IIV5/AS03'},
    **{a: {'G01': 'No', 'G02': 'Yes'} for a in SEASONS},
}
TRIAL_GROUP = {'G01': '4', 'G02': '2', 'G03': '1'}
EXTRA = {SINGAPORE, *SEASONS}


def study_table():
    require(host.digest(COHORTS) == COHORT_HASH, 'Study reconciliation changed')
    table = indexed(read(COHORTS), 'unit')
    priority = {r['unit']: r for r in read(ROOT / 'catalog/rna-quality.csv') if r['tier'] == 'Priority'}
    require(
        priority.keys() == table.keys()
        and len(table) == 11
        and {r['accession'] for r in priority.values()} == set(SERIES),
        'Reassess cohort coverage',
    )
    for unit, r in table.items():
        require(r['study'] == priority[unit]['study'], 'Original POLIS identifiers differ')
    return table


def evidence_tables(cohorts):
    """Bind the current interpretation to a source and to the right accession, never to a person."""
    for path, expected in ((PAPERS, PAPER_HASH), (TRIALS, TRIAL_HASH), (IMMPORT, IMMPORT_HASH)):
        require(host.digest(path) == expected, 'Recheck the evidence register')
    papers = indexed(read(PAPERS), 'pmid')
    trials = indexed(read(TRIALS), 'trial')
    require(len(papers) == 11 and len(trials) == 7, 'Missing evidence')
    for r in cohorts.values():
        acc = r['unit'].split()[0]
        require(
            all(
                p in papers and acc in papers[p]['accessions'].split('|')
                for p in r['report_pmids'].split('|')
            ),
            'Unsupported study report',
        )
        require(
            r['report_url'] in {papers[p]['source_url'] for p in r['report_pmids'].split('|')},
            'Report URL differs',
        )
        parents = {t for t, item in trials.items() if acc in item['accessions'].split('|')}
        expected = {'NCT02755948', 'NCT04204993'} if acc == NASAL else set() if acc == DUKE else {r['trial']}
        require(
            parents == expected and (acc not in (NASAL, DUKE) or not r['trial']), 'Unsupported trial link'
        )
    return papers, trials


def start_totals(record):
    """Use the posted group ids, not row order. An absent results module is not a zero."""
    flow = record.get('resultsSection', {}).get('participantFlowModule')
    if not flow:
        return []
    groups = [entry['id'] for entry in flow['groups']]
    starts = [r for r in flow['periods'][0]['milestones'] if r['type'] == 'STARTED']
    require(len(starts) == 1 and len(groups) == len(set(groups)), 'Unclear registry flow')
    counts = indexed(starts[0]['achievements'], 'groupId')
    require(set(groups) == set(counts), 'Incomplete registry flow groups')
    return [int(counts[g]['numSubjects']) for g in groups]


def arm_counts(aggregate, arms):
    """Collapse each complete public aggregate to human arm totals. Never assign an arm to a sample."""
    totals = defaultdict(Counter)
    for entry in aggregate:
        if entry['id']['category'] != 'Count':
            continue
        view = entry['id']['pivotTable']
        for code, count in zip(
            entry['armAccessions'].split('; '), entry['armCounts'].split('; '), strict=True
        ):
            if code in arms:
                totals[view][code] += int(count)
    require(len(totals) == 3 and all(set(t) == set(arms) for t in totals.values()), 'Incomplete human arms')
    first = next(iter(totals.values()))
    require(all(t == first for t in totals.values()), 'Aggregate arm counts disagree')
    return first


def verify_immport(folder):
    register = read(IMMPORT)
    for accession in ('SDY1058', 'SDY1086'):
        entries = [r for r in register if r['immport'] == accession]
        require(len(entries) == 2, 'Expected two human arms')
        contents = {}
        for label in ('summary', 'design', 'aggregate'):
            path = folder / f'{accession}-{label}.json'
            require(
                not path.is_symlink() and {r[label + '_sha256'] for r in entries} == {host.digest(path)},
                'ImmPort metadata changed',
            )
            contents[label] = json.loads(path.read_bytes())
        source = contents['summary']
        require(
            source['studyAccession'] == accession
            and all(r['doi_url'] == 'https://doi.org/' + source['doi'] for r in entries),
            'ImmPort study differs',
        )
        if accession == 'SDY1058':
            require(
                any(link['value'].endswith('NCT01910519') for link in source['studyLinks']),
                'Registration link changed',
            )
        else:
            require(
                any(str(p['id']['pubmedId']) == '31491384' for p in source['studyPubmeds']),
                'Atlanta report link changed',
            )
        groups = indexed(contents['design']['armOrCohorts'], 'armAccession')
        counts = arm_counts(contents['aggregate'], {r['arm'] for r in entries})
        for r in entries:
            require(
                groups[r['arm']]['name'] == r['reported_name']
                and int(r['human_records']) == counts[r['arm']],
                'ImmPort arm record differs',
            )


def verify_evidence(cohorts, library, registry):
    """Check the local text extracts and archived public registry responses without a network."""
    papers, trials = evidence_tables(cohorts)
    for pmid, item in papers.items():
        path = library / (item['pmc'] + '.txt')
        require(
            not path.is_symlink() and host.digest(path) == item['local_text_sha256'], 'Source text changed'
        )
        lines = path.read_text(encoding='utf-8').splitlines()
        require(
            lines[0] == f'SOURCE PubMed Central {item["pmc"]} (PMID {pmid})'
            and all(lines[int(k)].startswith(f'[{k}] ') for k in item['local_paragraphs'].split('|')),
            'Source locator differs',
        )
    for code, item in trials.items():
        path = registry / (code + '.json')
        require(
            not path.is_symlink() and host.digest(path) == item['metadata_sha256'], 'Trial record changed'
        )
        record = json.loads(path.read_bytes())['protocolSection']
        details = record['identificationModule']
        design = record['designModule']
        updated = record['statusModule']['lastUpdatePostDateStruct']
        require(
            code == details['nctId']
            and item['org_study_id'] == details['orgStudyIdInfo']['id']
            and item['acronym'] == details.get('acronym', '')
            and design['enrollmentInfo'] == dict(count=int(item['registered_enrollment']), type='ACTUAL')
            and item['registry_allocation'] == design['designInfo']['allocation']
            and item['last_update_posted'] == updated['date']
            and item['posted_date_type'] == updated['type'],
            'Check registry interpretation',
        )
        flow = registry.parent / 'enrollment' / (code + '.json')
        require(
            not flow.is_symlink() and host.digest(flow) == item['flow_sha256'], 'Registry group flow changed'
        )
        data = json.loads(flow.read_bytes())
        require(data['protocolSection']['identificationModule']['nctId'] == code, 'Wrong flow study')
        counts = start_totals(data)
        require(
            item['started_by_group'] == '|'.join(map(str, counts))
            and item['total_starts'] == (str(sum(counts)) if counts else ''),
            'Flow and enrollment conflated',
        )
    verify_immport(registry.parent / 'metadata')
    return {'evidence.csv': PAPERS, 'registrations.csv': TRIALS, 'immport.csv': IMMPORT}


def check_sources(raw, extra):
    """Verify the eight matrix releases including all annotation files used here."""
    lock = quality.check_archive()
    files = {}
    for name in lock['upstream']:
        if not name.endswith('/files.csv'):
            continue
        for entry in read(ROOT / name):
            a = entry['directory']
            if a not in SERIES and a != 'platforms':
                continue
            path = (extra if a in EXTRA else raw) / a / entry['file']
            require(
                not path.is_symlink() and host.digest(path) == entry['sha256'],
                'Unexpected processed input for ' + a,
            )
            files[entry['file']] = entry['sha256']
    idf = raw / NASAL / (NASAL + '.idf.txt')
    require(
        host.digest(idf) == NASAL_IDF
        and all(t in idf.read_text(encoding='utf-8') for t in ('NCT02755948', 'NCT04204993', 'HiSeq 4000')),
        'Nasal source metadata changed',
    )
    files[idf.name] = NASAL_IDF
    return files


def sample_fields(raw, extra, a, studies):
    """Keep only technical, visit and treatment annotations. Read no clinical results into outputs."""
    if a == NASAL:
        records = host.ae_metadata(raw / a / (a + '.sdrf.txt'))
        return indexed(records, 'accession')
    path = (extra if a in EXTRA else raw) / a / (a + '_series_matrix.txt.gz')
    metadata = defaultdict(list)
    with gzip.open(path, 'rt', encoding='utf-8', errors='replace') as stream:
        for line in stream:
            if line.startswith('!Sample_'):
                break
            if line.startswith('!Series_'):
                name, *values = next(csv.reader([line], delimiter='\t'))
                metadata[name].extend(values)
    require(
        metadata['!Series_geo_accession'] == [a]
        and all(
            set(s['report_pmids'].split('|')) & set(metadata['!Series_pubmed_id'])
            for s in studies.values()
            if s['unit'].split()[0] == a
        ),
        'Deposit report link changed',
    )
    if a in SEASONS:
        require('SubSeries of: GSE120719' in metadata['!Series_relation'], 'Shared parent changed')
    if a == SINGAPORE:
        design = ' '.join(metadata['!Series_overall_design'])
        require('NCT03266237' in design and 'Vaxigrip' in design, 'Verify vaccination assignment')
    with gzip.open(path, 'rt', encoding='utf-8', errors='replace') as stream:
        source = indexed(host.geo_metadata(stream), 'accession')
    return source


def annotation(r, entry, s, study):
    """Resolve an assignment only at the granularity supported by this deposit."""
    a = r['accession']
    who = entry['local_label']
    code = r['group_code']
    group = SOURCE_GROUP.get(a, {}).get(code)
    visit = r['visit']
    hour = float(r['nominal_hours']) if r['nominal_hours'] else None
    require(
        study['study'] == r['catalog_links']
        and study['unit'] == r['unit']
        and (not r['report_pmid'] or r['report_pmid'] in study['report_pmids'].split('|')),
        'Source and catalog disagree on cohort identity',
    )
    require(
        s['accession'] == entry['source_sample'] and r['sample_key'] == entry['sample_key'],
        'Source key mismatch',
    )
    if a not in (NASAL, CHIMERIC):
        require(entry['value_column'] == entry['source_sample'], 'Unexpected expression key')
    if a != NASAL:
        require(s['platform'] == study['platform'], 'Platform mismatch')
    if a in SOURCE_GROUP:
        require(group, 'Unknown local source group')
    else:
        require(code == '', 'Unexpected group field')
    batch = ''
    block = ''
    arm = ''
    subtype = ''
    if a == DUKE:
        cohort = quality.DUKE[r['catalog_links']]
        require(
            s['field subject'] == who
            and s['field time point'] == visit
            and (who + ', ' + visit).casefold() == s['title'].casefold()
            and who.replace(' ', '').startswith(group + cohort + 'subject')
            and s['field virus'] == group
            and s['field tissue'] == 'peripheral blood',
            'Duke cohort, subtype or visit mismatch',
        )
        subtype = group
        # No participant-level drug arm is present in the expression sheet.
        arm = 'intervention unknown' if cohort in ('DEE4', 'DEE5') else 'cohort only'
    elif a == OXFORD:
        nominal = 0 if visit == 'Pre-challenge' else int(hour)
        require(
            visit == s['field timepoint']
            and (hour is None) == (visit == 'Pre-challenge')
            and s['title'] == f'RNA_{nominal}hours_subject{who}'
            and s['description'] == f'{who}_t{nominal}'
            and s['field vaccination status'] == group,
            'Oxford title, visit or prior assignment mismatch',
        )
        arm = 'prior vaccine' if group == 'Vaccinee' else 'comparison'
        subtype = 'H3N2'
    elif a == NASAL:
        require(
            who == s['field individual']
            and s['column'] == entry['value_column']
            and visit == s['field time']
            and s['field organism part'] == 'nasal tissue'
            and re.fullmatch(r'(?:HN|SPFC)\d{3}', who),
            'Nasal metadata mismatch',
        )
        # Two source namespaces have no documented one-to-one mapping to the two registrations.
        block = 'A' if who.startswith('HN') else 'B'
        arm = 'combined release'
        subtype = 'H3N2'
    elif a == SINGAPORE:
        batch = s['field microarray batch']
        status = 'None' if hour == 0 else 'Vaxigrip influenza vaccine'
        require(
            who == s['field subject id']
            and s['field time point'] == visit
            and s['field treatment'] == status
            and s['field cell type'] == 'PBMC'
            and s['title'].casefold() == f'{who}_D{int(hour / 24)}_batch{batch}'.casefold()
            and batch,
            'Singapore batch or visit assignment mismatch',
        )
        arm = 'seasonal vaccine'
    elif a == VAX:
        require(
            s['field vaccine'] == group
            and who == s['field subject']
            and visit == s['field day post vacciantion']
            and s['title'] == f'Subject_{who}_{visit}',
            'VAX-010 assignment mismatch',
        )
        arm = group
    elif a == CHIMERIC:
        require(
            visit == s['field time']
            and group == s['field treatment']
            and s['title'].startswith(f'Group {TRIAL_GROUP[code]} {group} {visit} [{who}-')
            and host.normalize_name(entry['value_column']).split('-')[0] == who,
            'Regimen mismatch',
        )
        arm = group
    else:
        require(a in SEASONS, 'Unsupported release')
        person, assigned, observed, h, _, _ = host_extension.visit_info(a, s)
        require(
            (who, group, visit, hour) == (person, assigned, observed, h) and s['field tissue'] == 'PBMC',
            'Microbiome trial phase or group differs',
        )
        arm = 'antibiotic' if group == 'Yes' else 'no antibiotic'
    if a not in SEASONS:
        require(host.nominal_hours(visit) == hour, 'Visit translation changed')
    role = r['analysis_role']
    if role == 'Reference':
        require(
            r['reference_visit'] == 'True'
            and (hour == float(study['reference_hour']) or (hour is None and a == OXFORD)),
            'Incorrect baseline time',
        )
    if role == 'Follow-up':
        require(hour is not None and hour > 0 and r['reference_visit'] == 'False', 'Invalid follow-up')
    boundary = {VAX: 504, CHIMERIC: 2040}.get(a)
    segment = 'single schedule'
    if boundary:
        segment = (
            'before second dose visit'
            if hour < boundary
            else ('second dose visit' if hour == boundary else 'after second dose visit')
        )
    return dict(
        arm=arm,
        assignment_basis=(
            'no individual intervention key'
            if study['study'] in ('P0003', 'P0004')
            else 'combined nasal release only'
            if a == NASAL
            else 'deposited labels only, registry split differs'
            if a == VAX
            else 'prior vaccination from deposit, nonrandomized'
            if a == OXFORD
            else 'cohort only'
            if a in (DUKE, SINGAPORE)
            else 'deposited regimen'
        ),
        subtype=subtype,
        array_batch=batch,
        source_block=block,
        segment=segment,
        nominal_hour=hour if hour is not None else 0.0,
        source_hour=hour,
    )


def apply_studies(rows, mapping, raw, extra):
    studies = study_table()
    used = set()
    scoped = {}
    by_sample = indexed(rows, 'sample_key')
    observed = Counter()
    for a in SERIES:
        source = sample_fields(raw, extra, a, studies)
        for r in rows:
            if r['accession'] != a:
                continue
            entry = mapping[r['sample_key']]
            sid = entry['source_sample']
            require(sid in source and sid not in used, 'Repeated or absent source sample')
            used.add(sid)
            study = studies[r['unit']]
            r.update(annotation(r, entry, source[sid], study))
            r.update(
                {
                    k: study[k]
                    for k in (
                        'study',
                        'family',
                        'trial',
                        'protocol',
                        'specimen',
                        'event',
                        'platform',
                        'reference_hour',
                        'report_pmids',
                    )
                }
            )
            r['history'] = r['study'] + '/' + r['label_key']
            key = (r['unit'], entry['local_label'])
            require(scoped.setdefault(key, r['history']) == r['history'], 'Split source label')
            observed[a] += 1
    require(
        sum(observed.values()) == len(used) == len(by_sample) == 3427
        and len(scoped) == len(set(scoped.values())) == 419,
        'Unexpected source coverage',
    )
    return studies
