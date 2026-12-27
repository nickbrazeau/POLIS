"""Pinned public inputs for the optional local day-level review. No sequencing reads."""

import csv
import io
import json
from hashlib import sha256
import re
import time
from urllib.parse import urlencode, urlsplit
from xml.etree import ElementTree as ET

from catalog import DATA, require
from linkage_sources import checked_file, csv_rows, request, unique
from screening import as_csv

BASE = DATA / 'review/history/2026-12-27.5/visits'
PBMC, NASAL = 'GSE253685', 'GSE253686'
SINGLE, BULK, ATAC = 'PRJNA1273890', 'PRJNA1276569', 'PRJNA1276501'
PROJECTS = {SINGLE: 44, BULK: 755, ATAC: 39}
EUTILS = 'https://eutils.ncbi.nlm.nih.gov/entrez/eutils/'
HOSTS = {
    'w-S1.xlsx': 'ftp.ebi.ac.uk',
    'w-S16.xlsx': 'ftp.ebi.ac.uk',
    'ff-rsem.txt.gz': 'ftp.ncbi.nlm.nih.gov',
    'clinical-index.zip': 'zenodo.org',
    **{a + '.soft': 'www.ncbi.nlm.nih.gov' for a in (PBMC, NASAL, 'GSE299820')},
    **{a + '.tsv': 'www.ebi.ac.uk' for a in PROJECTS},
    **{a + '-' + k + '.csv': 'eutils.ncbi.nlm.nih.gov' for a in PROJECTS for k in ('biosample', 'sra')},
}


def manifest():
    entries = csv_rows(BASE / 'files.csv')
    require(set(unique(entries, lambda x: x['file'])) == set(HOSTS), 'Missing or duplicate visit file')
    for r in entries:
        u = urlsplit(r['url'])
        require(
            tuple(r) == ('file', 'url', 'bytes', 'sha256', 'purpose')
            and u.scheme == 'https'
            and u.netloc == HOSTS[r['file']]
            and r['purpose']
            and re.fullmatch('[a-f0-9]{64}', r['sha256'])
            and 0 < int(r['bytes']) < 50_000_000,
            'Bad visit source manifest',
        )
    return entries


def sra_rows(root, project):
    """Project-scoped projection of an NCBI SRA experiment package response."""
    for pkg in root.findall('EXPERIMENT_PACKAGE'):
        sample, exp = pkg.find('SAMPLE'), pkg.find('EXPERIMENT')
        study = pkg.findtext('STUDY/IDENTIFIERS/EXTERNAL_ID[@namespace="BioProject"]')
        if study != project:
            continue
        for run in pkg.findall('RUN_SET/RUN'):
            yield dict(
                project=study,
                run=run.get('accession'),
                experiment=exp.get('accession'),
                experiment_alias=exp.get('alias'),
                sample=sample.findtext('IDENTIFIERS/EXTERNAL_ID[@namespace="BioSample"]'),
                sample_alias=sample.get('alias'),
                library=exp.findtext('DESIGN/LIBRARY_DESCRIPTOR/LIBRARY_NAME'),
            )


def bio_rows(root, project):
    """Do not carry demographics into the local assay index."""
    for sample in root.findall('.//BioSample'):
        fields = {}
        for att in sample.findall('Attributes/Attribute'):
            key = att.get('attribute_name')
            if key in {'title', 'treatment', 'Time_Point', 'isolate'}:
                fields.setdefault(key, []).append(att.text or '')
        titles = sorted(t.split(';')[0].strip() for t in fields.pop('title', []))
        require(all(len(values) == 1 for values in fields.values()), 'Ambiguous BioSample annotations')
        require('treatment' in fields, 'Missing treatment label')
        if project == BULK:
            require(not titles and set(fields) == {'treatment'}, 'Recheck bulk metadata for new keys')
        else:
            require(
                titles and set(fields) == {'treatment', 'Time_Point', 'isolate'},
                'Missing single-cell fields',
            )
        yield dict(
            sample=sample.get('accession'),
            arm=fields['treatment'][0],
            day=fields.get('Time_Point', [''])[0],
            isolate=fields.get('isolate', [''])[0],
            title_codes='|'.join(titles),
        )


def projected(rows, key):
    return as_csv(tuple(rows[0]), sorted(rows, key=lambda r: r[key])).encode()


def ncbi_projection(url, project, kind):
    time.sleep(0.45)
    reply = json.loads(request(url, 2_000_000))
    if kind == 'sra':
        hits = reply['esearchresult']
        ids = hits['idlist']
        require(int(hits['count']) == len(ids), 'Incomplete SRA index')
        parser, key, batch = sra_rows, 'run', 85
    else:
        sets = reply['linksets']
        require(len(sets) == 1, 'Unexpected BioProject response')
        hits = unique(sets[0]['linksetdbs'], lambda x: x['linkname'])
        ids = hits['bioproject_biosample']['links']
        parser, key, batch = bio_rows, 'sample', 150
    require(
        0 < len(set(ids)) == len(ids) <= 1000 and all(n.isdigit() for n in ids), 'Ambiguous NCBI index'
    )
    rows = []
    for i in range(0, len(ids), batch):
        params = dict(db=kind, id=','.join(ids[i : i + batch]), retmode='xml', tool='POLIS_metadata')
        if kind == 'sra':
            params['rettype'] = 'full'
        time.sleep(0.45)
        data = request(EUTILS + 'efetch.fcgi?' + urlencode(params, safe=','), 24_000_000)
        rows.extend(parser(ET.fromstring(data), project))
    require(len(rows) == PROJECTS[project], 'Project contents changed')
    return projected(rows, key)


def normalize_ena(raw):
    """An ENA file report has no stable record order. Sort by run before hashing."""
    reader = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')), delimiter='\t')
    rows = list(reader)
    require(rows and all(None not in r and None not in r.values() for r in rows), 'Malformed ENA report')
    out = io.StringIO(newline='')
    writer = csv.DictWriter(out, fieldnames=reader.fieldnames, delimiter='\t', lineterminator='\n')
    writer.writeheader()
    writer.writerows(sorted(rows, key=lambda r: r['run_accession']))
    return out.getvalue().encode()


def verify_inputs(folder, fetch=False):
    if fetch:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for r in manifest():
        name = r['file']
        target = folder / name
        require(not target.is_symlink(), 'Symlink in visit inputs')
        if fetch and not target.exists():
            if name.endswith('.csv'):
                project, kind = name[:-4].split('-')
                raw = ncbi_projection(r['url'], project, kind)
            else:
                raw = request(r['url'], max(int(r['bytes']), 500_000))
                if name.endswith('.tsv'):
                    raw = normalize_ena(raw)
            require(
                len(raw) == int(r['bytes']) and sha256(raw).hexdigest() == r['sha256'],
                'Public source changed. Reassess ' + name,
            )
            with target.open('xb') as f:
                f.write(raw)
        checked_file(target, r)


def freeze():
    """Both the public and the local build require the same versioned evidence."""
    lock = json.loads((BASE / 'freeze.json').read_text())
    expected = {
        'findings.csv',
        'studies.csv',
        'results.json',
        'support.csv',
        'files.csv',
        'clinical_listing.json',
    }
    require(
        lock['edition'] == BASE.parent.name
        and lock['files'].keys() == expected
        and {p.name for p in BASE.iterdir() if not p.name.startswith('.')} == expected | {'freeze.json'}
        and re.fullmatch(r'[0-9a-f]{40}', lock['prior'])
        and re.fullmatch(r'[0-9a-f]{64}', lock['previous_manifest_sha256'])
        and all(
            not (BASE / k).is_symlink() and sha256((BASE / k).read_bytes()).hexdigest() == v
            for k, v in lock['files'].items()
        ),
        'Changed or incomplete visit evidence',
    )
    return lock
