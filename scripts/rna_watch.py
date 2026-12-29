#!/usr/bin/env python3
"""Capture and compare public RNA provenance. The reviewed baseline is never changed by this command."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode, urlsplit
import urllib.request
import zlib

from catalog import ROOT, indexed, require
from materials import private

EDITION = '2026-12-28.3'
BASE_DIGEST = '2b02dcb529374a1f49f5c88397c2e5fb9d607d2df6ee575ddea835fbf18ae1cf'
BASE = ROOT / 'data/review/history' / EDITION / 'rna-provenance'
CURRENT = '2026-12-28.4'
ADJUDICATION = BASE.parent.parent / CURRENT / 'rna-adjudication'
CURRENT_DIGEST = '9ff580036a53cf4ce015dff81d9e2946771bd5abebe99c281a2f2380be705931'
LEGACY_SIGNATURE = '24cb68036ff160413bc20fdac4a3d23bafd593f57df5c49afb06bbd4a77f64dd'
NOTICES = 'SRC:MED AND (EXT_ID:37225997 OR EXT_ID:35769471 OR EXT_ID:31120522)'
BRIDGE = 'SRC:MED AND EXT_ID:36778336'
ACCESSIONS = ('GSE73072', 'GSE61754', 'GSE102012', 'GSE107990', 'GSE120717', 'GSE120718', 'GSE217770')
REGISTRY = (
    'NCT00993083',
    'NCT01910519',
    'NCT02154061',
    'NCT02755948',
    'NCT03266237',
    'NCT03300050',
    'NCT04204993',
)
TRIAL_FIELDS = 'IdentificationModule,DesignModule,StatusModule,ReferencesModule,ArmsInterventionsModule,ParticipantFlowModule,BaselineCharacteristicsModule,DocumentSection'
CT = 'https://clinicaltrials.gov/api/v2'
BIO = 'https://www.ebi.ac.uk/biostudies/api/v1'
DREAM = 'https://repo-prod.prod.sagebase.org/repo/v1/entity/'
EPMC = 'https://www.ebi.ac.uk/europepmc/webservices/rest/search'
IMM = 'https://www.immport.org/data/query/ui/'
HR = 'https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/resolve/main/meta/'
ENA = 'https://www.ebi.ac.uk/ena/portal/api/filereport?accession=ERP148001&result=read_run&fields=study_accession,sample_accession,secondary_sample_accession,experiment_accession,run_accession,sample_alias,experiment_alias,run_alias,library_name,collection_date,first_public,last_updated,center_name&format=tsv'
QUERIES = {
    'duke': '"GSE73072" OR "Pro00019238" OR "Pro00029521" OR "DEE4X" OR ("DEE5" AND "influenza") OR ("EARLYTX" AND "influenza") OR (SRC:MED AND EXT_ID:26933666)',
    'vax': '"NCT01910519" OR "VAX-010" OR "SDY1058" OR "GSE102012" OR (SRC:MED AND EXT_ID:32661157)',
    'imp': '"E-MTAB-13038" OR "NCT04204993" OR "NCT02755948"',
    'cvia': '"NCT03300050" OR "CVIA 057" OR "GSE217770"',
    'anchor': 'SRC:MED AND (EXT_ID:26801061 OR EXT_ID:30356117 OR EXT_ID:26933666 OR EXT_ID:25345603 OR EXT_ID:22441650 OR EXT_ID:42387215 OR EXT_ID:30405641 OR EXT_ID:34471863 OR EXT_ID:34174187 OR EXT_ID:36496417 OR EXT_ID:31491384 OR EXT_ID:31630990 OR EXT_ID:39747435 OR EXT_ID:42797613 OR EXT_ID:32661157 OR EXT_ID:33503432 OR EXT_ID:42277039 OR EXT_ID:35759279 OR EXT_ID:33288923)',
}
LIMIT = 32 * 1024 * 1024
PAGE_SIZE = 250
MARKER = b'!series_matrix_table_begin'


@dataclass(frozen=True)
class Source:
    key: str
    kind: str
    url: str


def trial_fields(code):
    # The registry disagreement extends to both result denominators for VAX-010.
    return TRIAL_FIELDS + (',OutcomeMeasuresModule,AdverseEventsModule' if code == 'NCT01910519' else '')


def sources(*, legacy=False):
    """No private labels, subject lookups or participant outcomes in any network request."""
    result = []
    for acc in ACCESSIONS:
        url = f'https://ftp.ncbi.nlm.nih.gov/geo/series/{acc[:-3]}nnn/{acc}/matrix/{acc}_series_matrix.txt.gz'
        result.append(Source(acc, 'geo', url))
    for code in REGISTRY:
        result.append(Source(code, 'trial', f'{CT}/studies/{code}?fields={trial_fields(code)}'))
    result.extend(
        [
            Source('E-MTAB-13038', 'biostudies', BIO + '/studies/E-MTAB-13038'),
            Source(
                'imperial-sheet',
                'sdrf',
                'https://www.ebi.ac.uk/biostudies/files/E-MTAB-13038/E-MTAB-13038.sdrf.txt',
            ),
            Source('imperial-project', 'project', 'https://www.ebi.ac.uk/ena/browser/api/xml/ERP148001'),
            Source('imperial-runs', 'ena', ENA),
            Source('dream-data', 'wiki', DREAM + 'syn5647810/wiki/399110'),
            Source('dream-files', 'wiki', DREAM + 'syn5647810/wiki/399117'),
            Source('dream-access', 'permission', DREAM + 'syn6043449/permissions'),
            Source('dream-holdout', 'permission', DREAM + 'syn6613428/permissions'),
            Source('dee4-reuse', 'reuse', HR + 'GSE73072_H1N1_DEE4_meta.csv'),
            Source('dee5-reuse', 'reuse', HR + 'GSE73072_H3N2_DEE5_meta.csv'),
        ]
    )
    for resource in (
        'study/summary',
        'study/design',
        'subject/demographics',
        'study/studyfile',
        'study/mechanisticAssay',
    ):
        result.append(Source('vax-' + resource.split('/')[-1], 'immport', IMM + resource + '/SDY1058'))
    if not legacy:
        result.append(Source('E-MTAB-13041', 'biostudies', BIO + '/studies/E-MTAB-13041'))
        result.append(
            Source(
                'imperial-blood',
                'sdrf',
                'https://www.ebi.ac.uk/biostudies/files/E-MTAB-13041/E-MTAB-13041.sdrf.txt',
            )
        )
        for trial in ('NCT02755948', 'NCT04204993'):
            url = f'https://cdn.clinicaltrials.gov/large-docs/{trial[-2:]}/{trial}/Prot_SAP_000.pdf'
            result.append(Source(trial + '-protocol', 'document', url))
        for study in ('SDY2354', 'SDY2509'):
            for endpoint in ('study/summary', 'study/design', 'subject/demographics'):
                name = study + '-' + endpoint.split('/')[-1]
                result.append(Source(name, 'immport', IMM + endpoint + '/' + study))
        for filename in ('Prot_000', 'SAP_001'):
            url = f'https://cdn.clinicaltrials.gov/large-docs/50/NCT03300050/{filename}.pdf'
            result.append(Source('CVIA-' + filename, 'document', url))
    search = QUERIES if legacy else {**QUERIES, 'notices': NOTICES, 'bridge': BRIDGE}
    for name, query in search.items():
        opts = {
            'query': query,
            'format': 'json',
            'resultType': 'core',
            'pageSize': PAGE_SIZE,
            'cursorMark': '*',
        }
        result.append(Source('papers-' + name, 'literature', EPMC + '?' + urlencode(opts)))
    # A new version, withdrawn file or new supplement changes the public object listing.
    inventories = (
        'PMC6928577',
        'PMC9741632',
        'PMC8316438',
        'PMC12158788',
        'PMC13375583',
        'PMC6200745',
        'PMC4771939',
        'PMC4722633',
    )
    if not legacy:
        inventories += ('PMC6298190', 'PMC10317018', 'PMC13611591', 'PMC7888560', 'PMC11154122', 'PMC8828479')
        inventories += ('PMC11608262', 'PMC12644894', 'PMC8761119', 'PMC7772752', 'PMC10208202', 'PMC9235355')
    for paper in inventories:
        result.append(
            Source(
                paper,
                'inventory',
                'https://pmc-oa-opendata.s3.amazonaws.com/?list-type=2&prefix=' + paper + '.',
            )
        )
    require(len({s.key for s in result}) == len(result), 'Repeated source')
    return result


def fingerprint(blob):
    return sha256(blob).hexdigest()


def encode(data):
    return json.dumps(
        data, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=False
    ).encode('utf-8')


def human(data):
    return (json.dumps(data, sort_keys=True, allow_nan=False, indent=2, ensure_ascii=False) + '\n').encode(
        'utf-8'
    )


def stamp():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def get(url, *, geo=False):
    require(urlsplit(url).scheme == 'https', 'HTTPS source required')
    headers = {'User-Agent': 'POLIS-RNA-Review/1.0', 'Accept-Encoding': 'identity'}
    if geo:
        headers['Range'] = 'bytes=0-1048575'
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as resp:
        require(urlsplit(resp.geturl()).scheme == 'https', 'Unexpected redirect')
        if geo:
            archive = zlib.decompressobj(31)
            body = bytearray()
            for _ in range(16):
                block = resp.read(65536)
                if not block:
                    break
                body.extend(archive.decompress(block, LIMIT + 1 - len(body)))
                require(len(body) <= LIMIT, 'Excessive series header')
                if MARKER in body:
                    return bytes(body).split(MARKER, 1)[0] + MARKER + b'\n'
            raise ValueError('Incomplete series header')
        require(resp.status == 200, 'Incomplete response')
        data = resp.read(LIMIT + 1)
        require(0 < len(data) <= LIMIT, 'Empty or oversized response')
        return data


def external(source, clients):
    """Use the installed research clients when configured, retaining the original JSON fields."""
    if source.kind == 'trial':
        script = clients / 'clinicaltrials-skill/scripts/clinicaltrials_client.py'
        payload = dict(
            action='request', path='/studies/' + source.key, params={'fields': trial_fields(source.key)}
        )
    else:
        script = clients / 'biostudies-arrayexpress-skill/scripts/rest_request.py'
        payload = dict(base_url=BIO, path='studies/' + source.key)
    with tempfile.TemporaryDirectory() as td:
        path = Path(td) / 'capture.json'
        payload.update(save_raw=True, raw_output_path=str(path), timeout_sec=60)
        proc = subprocess.run(
            [sys.executable, str(script)], input=encode(payload), capture_output=True, timeout=90
        )
        require(
            proc.returncode == 0 and json.loads(proc.stdout).get('ok') and path.is_file(),
            'Research client failed',
        )
        require(0 < path.stat().st_size <= LIMIT, 'Invalid research client output')
        return path.read_bytes()


def publications(source, download):
    """Follow every cursor. Reject truncated, drifted, duplicated or inconsistent pages."""
    term = {**QUERIES, 'notices': NOTICES, 'bridge': BRIDGE}[source.key.removeprefix('papers-')]
    pages = []
    seen = set()
    cursor = '*'
    count = None
    identifiers = set()
    while True:
        require(cursor and cursor not in seen, 'Stale literature cursor')
        seen.add(cursor)
        response = download(
            EPMC
            + '?'
            + urlencode(
                dict(query=term, format='json', resultType='core', pageSize=PAGE_SIZE, cursorMark=cursor)
            )
        )
        page = json.loads(response)
        request = page['request']
        require(
            request['queryString'] == term
            and request['cursorMark'] == cursor
            and request['resultType'] in ('core', 'CORE'),
            'Mismatched query',
        )
        n = page['hitCount']
        require(type(n) is int and n >= 0 and (count is None or n == count), 'Search changed during download')
        count = n
        records = page['resultList']['result']
        require(0 < len(records) <= PAGE_SIZE or count == 0, 'Empty intermediate page')
        for entry in records:
            label = paper_key(entry)
            require(label not in identifiers, 'Duplicate citation during refresh')
            identifiers.add(label)
        require(len(identifiers) <= n, 'Excess citations')
        pages.append(page)
        if len(identifiers) == n:
            break
        cursor = page.get('nextCursorMark')
    return encode(pages)


def paper_key(row):
    key = row['source'] + ':' + row['id']
    require(re.fullmatch('[A-Z0-9]+:[A-Za-z0-9._-]+', key), 'Invalid citation key')
    return key


def ebi_sheet(url):
    # BioStudies redirects to the public file archive, which also serves FTP redirects.
    proc = subprocess.run(
        [
            'curl',
            '-q',
            '--proto',
            '=https',
            '--proto-redir',
            '=https',
            '--fail',
            '--location',
            '--silent',
            '--max-time',
            '70',
            '--max-filesize',
            str(LIMIT),
            url,
        ],
        capture_output=True,
        timeout=75,
    )
    require(proc.returncode == 0 and 0 < len(proc.stdout) <= LIMIT, 'BioStudies sheet unavailable')
    return proc.stdout


def fetch(source, clients=None):
    if source.kind == 'sdrf':
        return ebi_sheet(source.url)
    if source.kind == 'literature':
        return publications(source, get)
    if clients and source.kind in {'biostudies', 'trial'}:
        return external(source, clients)
    return get(source.url, geo=source.kind == 'geo')


def header(data):
    """Parse only the sample manifest of a GEO Series Matrix, never its values."""
    fields = {}
    for line in csv.reader(io.StringIO(data.decode('utf-8')), delimiter='\t'):
        if not line:
            continue
        k, *values = line
        if k == '!Sample_characteristics_ch1' and values:
            field = values[0].split(': ', 1)[0]
            require(all(v.startswith(field + ': ') for v in values), 'Mixed GEO fields')
            k = 'field ' + field
            values = [v.partition(': ')[2] for v in values]
        if k.startswith('field ') or k in {
            '!Sample_geo_accession',
            '!Series_geo_accession',
            '!Sample_title',
            '!Sample_supplementary_file',
            '!Sample_supplementary_file_1',
        }:
            require(k not in fields, 'Ambiguous sample manifest')
        fields.setdefault(k, values)
    require(data.endswith(MARKER + b'\n') and '!Sample_geo_accession' in fields, 'Missing matrix metadata')
    return fields


def geo_facts(key, data):
    f = header(data)
    samples = f['!Sample_geo_accession']
    n = len(samples)
    require(
        f['!Series_geo_accession'] == [key]
        and n > 0
        and n == len(set(samples))
        and all(re.fullmatch(r'GSM[0-9]+', x) for x in samples),
        'Missing or repeated GEO data',
    )
    require(
        all(len(v) == n for k, v in f.items() if k.startswith(('!Sample_', 'field '))),
        'Partial sample manifest',
    )
    info = {
        'samples': n,
        'updated': f.get('!Series_last_update_date', []),
        'publications': f.get('!Series_pubmed_id', []),
    }
    if key == 'GSE102012':
        people = {}
        labels = {}
        visits = set()
        baselines = Counter()
        days = {}
        for person, arm, title, day in zip(
            f['field subject'],
            f['field vaccine'],
            f['!Sample_title'],
            f['field day post vacciantion'],
            strict=True,
        ):
            match = re.fullmatch(r'HCAF(\d+)', person)
            require(
                match
                and labels.setdefault(int(match[1]), person) == person
                and arm
                and people.setdefault(person, arm) == arm,
                'Inconsistent VAX-010 history',
            )
            require(
                re.fullmatch('Day[0-9]+', day)
                and title == 'Subject_' + person + '_' + day
                and title not in visits,
                'Check VAX-010 visits',
            )
            days.setdefault(day, Counter())[arm] += 1
            visits.add(title)
            if title.endswith('_Day0'):
                baselines[arm] += 1
        info['histories'] = dict(Counter(people.values()))
        info['reference'] = dict(baselines)
        info['visits'] = {d: dict(counts) for d, counts in days.items()}
    if key == 'GSE217770':
        groups = {}
        for title in f['!Sample_title']:
            m = re.fullmatch(r'Group (\d+) .+ \[P(\d+)-\d+\]', title)
            require(m and groups.setdefault(int(m[2]), m[1]) == m[1], 'Check chimeric vaccine group')
        info['histories'] = dict(Counter(groups.values()))
    if key == 'GSE73072':
        info['arm_fields'] = sorted(
            k
            for k in f
            if k.startswith('field ') and re.search('early|treat|medicat|intervention|antiviral|arm', k, re.I)
        )
        people = {v.replace(' ', '') for v in f['field subject']}
        info['records'] = {key: sum(key in label for label in people) for key in ('DEE4', 'DEE5')}
    return info


def trial_facts(code, data):
    protocol = data['protocolSection']
    require(protocol['identificationModule']['nctId'] == code, 'Incorrect trial')
    enrollment = protocol['designModule']['enrollmentInfo']
    facts = {
        'enrolled': enrollment['count'],
        'type': enrollment['type'],
        'updated': protocol['statusModule']['lastUpdatePostDateStruct']['date'],
    }
    results = data.get('resultsSection', {})
    flow = results.get('participantFlowModule')
    if flow:
        labels = indexed(flow['groups'], 'id')
        for step in flow['periods'][0]['milestones']:
            if step['type'] not in ('STARTED', 'Received Treatment') and not (
                code == 'NCT01910519' and step['type'] in ('COMPLETED', 'NOT COMPLETED')
            ):
                continue
            require(step['type'] not in facts, 'Duplicate trial milestone')
            counts = indexed(step['achievements'], 'groupId')
            require(labels.keys() == counts.keys(), 'Unknown participant flow group')
            facts[step['type']] = [int(counts[k]['numSubjects']) for k in labels]
    if code in ('NCT01910519', 'NCT03300050'):
        bc = results['baselineCharacteristicsModule']
        counts = indexed(bc['denoms'][0]['counts'], 'groupId')
        facts['baseline_by_group_and_total'] = [int(counts[v['id']]['value']) for v in bc['groups']]
        titles = [g['title'] for g in flow['groups']]
        require(
            [g['title'] for g in bc['groups']] == titles + ['Total'], 'Participant and baseline groups differ'
        )
        if code == 'NCT03300050':
            require(
                all(t.startswith(f'Group {i}:') for i, t in enumerate(titles, 1)), 'Review CVIA group order'
            )
        else:
            require(
                len(titles) == 2 and ' With AS03 ' in titles[0] and ' Without AS03 ' in titles[1],
                'Review VAX-010 group order',
            )
            losses = indexed(flow['periods'][0]['dropWithdraws'], 'type')
            facts['attrition'] = {}
            for event, item in losses.items():
                group_counts = indexed(item['reasons'], 'groupId')
                require(group_counts.keys() == labels.keys(), 'Incomplete attrition group')
                facts['attrition'][event] = [int(group_counts[k]['numSubjects']) for k in labels]
            outcomes = results['outcomeMeasuresModule']['outcomeMeasures']
            denoms = []
            for o in outcomes:
                require(
                    [g['title'] for g in o['groups']] == titles
                    and len(o['denoms']) == 1
                    and o['denoms'][0]['units'] == 'Participants',
                    'Review VAX-010 results order',
                )
                by_id = indexed(o['denoms'][0]['counts'], 'groupId')
                require(len(by_id) == 2, 'Unexpected results group')
                denoms.append([int(by_id[g['id']]['value']) for g in o['groups']])
            facts['outcome_denominators'] = denoms
            risk = results['adverseEventsModule']['eventGroups']
            require([g['title'] for g in risk] == titles, 'Review adverse event groups')
            facts['at_risk'] = [[g[k] for g in risk] for k in ('seriousNumAtRisk', 'otherNumAtRisk')]
    return facts


def paper_digest(record, *, legacy=False):
    """Index factual identifiers and content changes without storing article text in the catalog."""
    relevant = {
        k: record.get(k)
        for k in (
            'id',
            'source',
            'pmid',
            'pmcid',
            'doi',
            'title',
            'abstractText',
            'publicationStatus',
            'firstPublicationDate',
            'isOpenAccess',
            'hasSuppl',
        )
    }
    relevant['types'] = sorted(record.get('pubTypeList', {}).get('pubType', []))
    relevant['links'] = sorted(
        (r.get('source', ''), r.get('id', ''), r.get('type', ''))
        for r in record.get('commentCorrectionList', {}).get('commentCorrection', [])
    )
    if not legacy:
        for name in (
            'versionNumber',
            'dateOfRevision',
            'authorString',
            'isRetracted',
            'license',
            'hasPDF',
            'inEPMC',
            'inPMC',
            'hasData',
            'fullTextReceivedDate',
            'hasDbCrossReferences',
        ):
            relevant[name] = record.get(name)
        # Ordered names and persistent identifiers can change even if initials stay the same.
        relevant['authors'] = [
            {
                k: author.get(k)
                for k in ('firstName', 'lastName', 'fullName', 'initials', 'collectiveName', 'authorId')
            }
            for author in record.get('authorList', {}).get('author', [])
        ]
        relevant['author_ids'] = record.get('authorIdList')
        relevant['versions'] = sorted(record.get('versionList', {}).get('version', []), key=encode)
        # Ignore display order. A revised note or citation can change the meaning of an existing notice.
        relevant['links'] = sorted(
            (
                {k: v for k, v in link.items() if k != 'orderIn'}
                for link in record.get('commentCorrectionList', {}).get('commentCorrection', [])
            ),
            key=encode,
        )
    return fingerprint(encode(relevant))


def papers(source, blob):
    pages = json.loads(blob)
    require(isinstance(pages, list) and pages, 'Missing literature search')
    todo = iter(pages)

    def replay(url):
        page = next(todo, None)
        require(page is not None, 'Missing page in evidence')
        return encode(page)

    require(publications(source, replay) == encode(pages), 'Extra literature pages')
    return {paper_key(item): item for page in pages for item in page['resultList']['result']}


def summarize(source, blob, *, legacy=False):
    """Compute a deterministic, aggregate signature. Source bytes are held only in a private capture."""
    import xml.etree.ElementTree as ET

    kind = source.kind
    key = source.key
    comparable = blob
    facts = {}
    if kind == 'geo':
        facts = geo_facts(key, blob)
    elif kind in ('ena', 'sdrf', 'reuse'):
        delimiter = ',' if kind == 'reuse' else '\t'
        t = list(csv.DictReader(io.StringIO(blob.decode('utf-8-sig')), delimiter=delimiter))
        require(t and all(None not in r and None not in r.values() for r in t), 'Invalid table')
        facts['rows'] = len(t)
        if kind == 'ena':
            require({r['study_accession'] for r in t} == {'PRJEB62868'}, 'Wrong ENA study')
            facts['samples'] = len(indexed(t, 'sample_accession'))
            facts['dated'] = sum(bool(re.match(r'\d{4}', r['collection_date'])) for r in t)
            comparable = encode(sorted(t, key=lambda r: r['sample_accession']))
        elif kind == 'sdrf':
            facts['samples'] = len({r['Source Name'] for r in t})
            facts['histories'] = len({r['Characteristics[individual]'] for r in t})
            if key == 'imperial-blood':
                require(
                    {row['Characteristics[organism part]'] for row in t} == {'blood'},
                    'Unexpected companion specimen',
                )
                facts['specimen'] = 'blood'
            else:
                facts['dated'] = sum(
                    bool(re.match(r'\d{4}', r['Characteristics[collection date]'])) for r in t
                )
            facts['trial_fields'] = sorted(k for k in t[0] if re.search('cohort|trial|registration', k, re.I))
        else:
            fields = ('Medications', 'turbo_reatment', 'study_group')
            facts['populated'] = {
                k: sum(r[k].strip().lower() not in ('na', 'n/a', 'null', '') for r in t) for k in fields
            }
    elif kind == 'project':
        require(b'<!DOCTYPE' not in blob and b'<!ENTITY' not in blob, 'Invalid ENA record')
        doc = ET.fromstring(blob)
        ids = {e.tag: e.text for e in doc.findall('.//IDENTIFIERS/*')}
        require(
            ids.get('PRIMARY_ID') == 'PRJEB62868'
            and ids.get('SECONDARY_ID') == 'ERP148001'
            and ids.get('SUBMITTER_ID') == 'E-MTAB-13038',
            'Unlinked ENA project',
        )
        facts = ids
    elif kind == 'inventory':
        require(b'<!DOCTYPE' not in blob and b'<!ENTITY' not in blob, 'Invalid inventory')
        doc = ET.fromstring(blob)
        require(
            doc.findtext('{*}IsTruncated') == 'false' and doc.findtext('{*}Prefix') == key + '.',
            'Partial publication inventory',
        )
        entries = sorted(
            (row.findtext('{*}Key'), row.findtext('{*}ETag'), row.findtext('{*}Size'))
            for row in doc.findall('{*}Contents')
        )
        require(
            len(entries) > 0 and len(entries) == int(doc.findtext('{*}KeyCount')),
            'Incomplete document listing',
        )
        facts['files'] = len(entries)
        comparable = encode(entries)
    elif kind == 'document':
        require(blob.startswith(b'%PDF-') and b'%%EOF' in blob[-1024:], 'Incomplete trial document')
        facts['bytes'] = len(blob)
    elif kind == 'literature':
        facts['items'] = {label: paper_digest(p, legacy=legacy) for label, p in papers(source, blob).items()}
        comparable = encode(facts)
    else:
        data = json.loads(blob)
        comparable = encode(data)
        if kind == 'trial':
            facts = trial_facts(key, data)
        elif kind == 'biostudies':
            require(data['accno'] == key and data['section']['type'] == 'Study', 'Wrong BioStudies record')
            facts['registrations'] = sorted(set(re.findall(r'NCT\d{8}', comparable.decode())))
        elif kind == 'wiki':
            require(data['id'] == source.url.rsplit('/', 1)[-1] and data['markdown'], 'Wrong study wiki')
            text = data['markdown']
            facts['modified'] = data['modifiedOn']
            if key == 'dream-data':
                matches = re.findall(
                    r'_(DEE4X H1N1|DEE5 H3N2)_ *\| *(\d+) *\|[^|\n]+\|[^|\n]+\| *([\d.]+) *$', text, re.M
                )
                facts['study_table'] = {a: [int(n), float(pct)] for a, n, pct in matches}
                facts['assignment_field'] = 'EARLYTX' in text
                split = re.findall(r'_(DEE4X H1N1|DEE5 H3N2)_ *\| *(\d+) *\| *(\d+) *\| *NA *$', text, re.M)
                facts['split'] = {a: [int(n), int(m)] for a, n, m in split}
            else:
                facts['clinical_file'] = 'syn6043449' in text
                facts['holdout_folder'] = 'syn6613428' in text
            comparable = encode([data['id'], data['markdown'], data['attachmentFileHandleIds']])
        elif kind == 'permission':
            require(
                all(
                    isinstance(data[k], bool)
                    for k in ('canPublicRead', 'canView', 'canDownload', 'isEntityOpenData')
                ),
                'Incomplete public access check',
            )
            facts = {k: data[k] for k in ('canPublicRead', 'canView', 'canDownload', 'isEntityOpenData')}
            comparable = encode(facts)
        elif kind == 'immport':
            require(data and isinstance(data, (list, dict)), 'ImmPort record unavailable')
            if key in ('SDY2354-summary', 'SDY2509-summary'):
                require(data['studyAccession'] == key.split('-')[0], 'Unexpected archive study')
                facts['archive_total'] = data['subjectsNumber']
            elif key == 'vax-summary':
                require(data['studyAccession'] == 'SDY1058', 'ImmPort study changed')
                facts['histories'] = data['subjectsNumber']
            elif key == 'vax-design':
                facts['names'] = {
                    k: v['name'] for k, v in indexed(data['armOrCohorts'], 'armAccession').items()
                }
            elif key == 'vax-demographics':
                from rna_study import arm_counts

                facts['histories'] = dict(arm_counts(data, {'ARM3709', 'ARM3710'}))
            elif key == 'vax-mechanisticAssay':
                facts['arrays'] = [
                    int(x['countExpSamples']) for x in data if x['title'] == 'HIPCVAX010 microarray'
                ]
            if isinstance(data, list):
                comparable = encode(sorted(data, key=encode))
        else:
            raise ValueError('Unknown monitor type')
    return {'kind': kind, 'url': source.url, 'digest': fingerprint(comparable), 'facts': facts}


def accession(key, kind, detail=''):
    return {'source': key, 'change': kind, 'record': detail}


def delta(before, after, errors):
    """A failed query is one unavailable source, never a set of deleted papers."""
    queue = []
    require(
        set(before) == set(after) | set(errors) and not (set(after) & set(errors)), 'Source coverage drift'
    )
    for key, previous in sorted(before.items()):
        if key in errors:
            queue.append(accession(key, 'unavailable', errors[key]))
            continue
        now = after[key]
        require((now['kind'], now['url']) == (previous['kind'], previous['url']), 'Monitor target changed')
        if previous == now:
            continue
        if previous['kind'] != 'literature':
            fields = sorted(
                k
                for k in set(previous['facts']) | set(now['facts'])
                if previous['facts'].get(k) != now['facts'].get(k)
            )
            queue.append(accession(key, 'changed', '|'.join(fields) or 'content digest'))
            continue
        old, new = previous['facts']['items'], now['facts']['items']
        for label in sorted(set(old) | set(new)):
            if label not in old:
                queue.append(accession(key, 'added', label))
            elif label not in new:
                queue.append(accession(key, 'no longer returned', label))
            elif old[label] != new[label]:
                queue.append(accession(key, 'updated', label))
    return queue


def queue_csv(queue):
    f = io.StringIO()
    writer = csv.DictWriter(f, fieldnames=['source', 'change', 'record'], lineterminator='\n')
    writer.writeheader()
    writer.writerows(queue)
    return f.getvalue().encode()


def reviewed(*, legacy=False):
    content = (BASE / 'watch.json').read_bytes()
    require(fingerprint(content) == BASE_DIGEST, 'Reviewed baseline changed')
    locked = json.loads(content)
    require(
        locked['edition'] == EDITION and fingerprint(encode(locked['sources'])) == LEGACY_SIGNATURE,
        'Wrong parent comparison edition',
    )
    if not legacy:
        content = (ADJUDICATION / 'watch.json').read_bytes()
        require(fingerprint(content) == CURRENT_DIGEST, 'Adjudicated baseline changed')
        current = json.loads(content)
        require(
            current['edition'] == CURRENT and current['parent'] == BASE_DIGEST, 'Wrong comparison edition'
        )
        for key, original in locked['sources'].items():
            new = current['sources'][key]
            if original['kind'] == 'literature':
                require(
                    original['facts']['items'].keys() == new['facts']['items'].keys(),
                    'Search membership drift',
                )
            else:
                require(original == new, 'Unexpected source replacement')
        locked = current
    plan = {s.key: s for s in sources(legacy=legacy)}
    require(set(locked['sources']) == set(plan), 'Wrong comparison source list')
    previous = locked['sources']
    for key, r in previous.items():
        require(
            r['url'] == plan[key].url
            and r['kind'] == plan[key].kind
            and re.fullmatch('[a-f0-9]{64}', r['digest']),
            'Invalid reviewed source',
        )
    return previous


def for_capture(folder):
    """Only the original signed baseline can select the historical comparison algorithm."""
    check_private(folder)
    manifest = json.loads((folder / 'manifest.json').read_bytes())
    return reviewed(legacy=manifest.get('baseline') == LEGACY_SIGNATURE)


def collect_one(src, folder, clients, downloader):
    """Never include network exception messages, raw records or signed URLs in the change queue."""
    item = None
    for attempt in range(3):
        try:
            blob = downloader(src, clients)
            item = summarize(src, blob)
            break
        except (OSError, TimeoutError, subprocess.SubprocessError) as problem:
            error = type(problem).__name__
        except Exception as problem:
            error = type(problem).__name__
            if error != 'ValueError' or str(problem) not in (
                'BioStudies sheet unavailable',
                'Research client failed',
            ):
                break
        if attempt < 2:
            time.sleep(2**attempt)
    if item is None:
        return (src.key, None, error)
    (folder / src.key).write_bytes(blob)
    return (src.key, item, fingerprint(blob))


def record_summary(files, errors, previous, as_of):
    queue = delta(previous, files, errors)
    reply = {
        'schema': 1,
        'compared_with': EDITION if fingerprint(encode(previous)) == LEGACY_SIGNATURE else CURRENT,
        'as_of': as_of,
        'sources': files,
        'unavailable': errors,
        'outcome': 'review required' if queue else 'unchanged',
        'changes': len(queue),
    }
    return human(reply), queue_csv(queue)


def check_private(folder):
    require(folder.is_dir() and not folder.is_symlink(), 'Missing local inspection folder')
    for p in [folder, *folder.iterdir()]:
        require(not p.is_symlink() and (p == folder or p.is_file()), 'Unexpected record or link')
        require(os.name != 'posix' or p.stat().st_mode & 0o077 == 0, 'Keep source evidence owner-only')


def replay(folder, previous):
    check_private(folder)
    names = {'manifest.json', 'changes.csv', 'summary.json'}
    manifest = json.loads((folder / 'manifest.json').read_bytes())
    require(
        manifest['schema'] == 1 and manifest['baseline'] == fingerprint(encode(previous)),
        'Comparison baseline changed',
    )
    errors = manifest['unavailable']
    captured = manifest['capture']
    require(
        set(manifest) == {'unavailable', 'capture', 'schema', 'as_of', 'baseline'}
        and isinstance(captured, dict)
        and isinstance(errors, dict)
        and all(re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', err) for err in errors.values())
        and datetime.fromisoformat(manifest['as_of']).tzinfo == timezone.utc,
        'Malformed inspection receipt',
    )
    require(
        set(captured).isdisjoint(errors) and set(captured) | set(errors) == set(previous),
        'Inspection receipt does not cover all sources',
    )
    require({p.name for p in folder.iterdir()} == set(captured) | names, 'Unexpected inspection contents')
    after = {}
    legacy = manifest['baseline'] == LEGACY_SIGNATURE
    for src in sources(legacy=True) if legacy else sources():
        if src.key in errors:
            continue
        data = (folder / src.key).read_bytes()
        require(fingerprint(data) == captured[src.key], 'Changed inspection file ' + src.key)
        after[src.key] = summarize(src, data, legacy=legacy)
    summary, queue = record_summary(after, errors, previous, manifest['as_of'])
    require(
        (folder / 'summary.json').read_bytes() == summary and (folder / 'changes.csv').read_bytes() == queue,
        'Source inspection does not reproduce',
    )
    return json.loads(summary)


def capture(target, previous, clients=None, downloader=fetch):
    require(fingerprint(encode(previous)) != LEGACY_SIGNATURE, 'Historical comparisons are replay only')
    require(not target.exists() and not target.is_symlink(), 'Choose a new inspection folder')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent, prefix='.rna-check-') as tmp:
        stage = Path(tmp) / 'capture'
        stage.mkdir(mode=0o700)
        with ThreadPoolExecutor(max_workers=3) as pool:
            responses = list(pool.map(lambda src: collect_one(src, stage, clients, downloader), sources()))
        successful = {k: r for k, r, _ in responses if r is not None}
        errors = {k: tag for k, r, tag in responses if r is None}
        as_of = stamp()
        manifest = {
            'schema': 1,
            'as_of': as_of,
            'baseline': fingerprint(encode(previous)),
            'capture': {k: tag for k, r, tag in responses if r is not None},
            'unavailable': errors,
        }
        summary, queue = record_summary(successful, errors, previous, as_of)
        (stage / 'summary.json').write_bytes(summary)
        (stage / 'changes.csv').write_bytes(queue)
        (stage / 'manifest.json').write_bytes(human(manifest))
        for f in stage.iterdir():
            f.chmod(0o600)
        result = replay(stage, previous)
        require(not target.exists() and not target.is_symlink(), 'Destination already present')
        stage.rename(target)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--refresh', type=Path, help='Fetch public evidence into a new owner-only folder')
    group.add_argument('--replay', type=Path, help='Rebuild a comparison offline from its saved records')
    parser.add_argument(
        '--clients',
        type=Path,
        help='Installed life-science research skills root for registry and BioStudies clients',
    )
    options = parser.parse_args()
    path = options.refresh or options.replay
    require(not path.is_symlink(), 'No linked inspection directories')
    dest = private(path)
    previous = reviewed() if options.refresh else for_capture(dest)
    if options.refresh:
        result = capture(dest, previous, options.clients)
    else:
        result = replay(dest, previous)
    print(
        f'{result["compared_with"]} · {len(result["sources"])} of {len(previous)} sources checked. {result["changes"]} review entries. {result["outcome"]}.'
    )
    for k, kind in result['unavailable'].items():
        print('Unavailable', k, kind)
    return 2 if result['changes'] else 0


if __name__ == '__main__':
    prior = os.umask(0o077)
    try:
        sys.exit(main())
    finally:
        os.umask(prior)
