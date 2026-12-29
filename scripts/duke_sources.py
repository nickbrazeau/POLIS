"""Read only published Duke titer columns and collection metadata. No sequence data."""

import html
import json
import re
import time
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from linkage_sources import request, unique
from screening import as_csv

from catalog import require

PMC = 'https://pmc-oa-opendata.s3.amazonaws.com/PMC5126380.1/PMC5126380.1'
ENA = 'https://www.ebi.ac.uk/ena/'
HEADINGS = (
    'Subject',
    'Inoculum dose [log10 (TCID50/ml)]',
    'Sample day',
    'Quantity of virus in sample [log10 (TCID50/ml)]',
)
FIELDS = ('host_subject_id', 'isolate', 'description')
ARTICLE = 'companion.xml'
PDF = 'companion.pdf'
TIMES = 'nasal_hours.csv'


def text(el):
    return ' '.join(''.join(el.itertext()).split())


def point(out, subject, day, quantity):
    """Match the printed subject and day first. Never use the magnitude to infer a key."""
    m = re.fullmatch(r'S([1-9]\d?)', subject)
    require(
        m and re.fullmatch('[1-7]', day) and re.fullmatch(r'\d+\.\d+', quantity),
        'Changed clinical table label or quantity',
    )
    key = int(m[1]), int(day)
    require(key not in out, 'Repeated companion subject and day')
    out[key] = Decimal(quantity)


def clinical_table(article):
    rows = article.findall('.//table-wrap[@id="T1"]')
    require(len(rows) == 1, 'Missing or duplicate Table 1')
    table = rows[0]
    require(
        tuple(text(x) for x in table.findall('./table/thead//th')) == HEADINGS,
        'Changed units or columns in the companion table',
    )
    result = {}
    remaining = 0
    for tr in table.findall('./table/tbody/tr'):
        cells = tr.findall('./td')
        if not remaining:
            require(len(cells) == 4, 'Missing subject or quantities')
            subject = text(cells[0])
            remaining = int(cells[0].get('rowspan', '1'))
            require(remaining > 0 and remaining == int(cells[1].get('rowspan', '1')), 'Unclear row spans')
        else:
            require(len(cells) == 2, 'Broken continuation in companion table')
        point(result, subject, text(cells[-2]), text(cells[-1]))
        remaining -= 1
    require(remaining == 0 and len(result) == 12, 'Incomplete companion table')
    return result


def print_table(path):
    """Use the independent PDF coordinates on printed page 11249, ignoring the dose column."""
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        page = pdf.pages[2]
        require((page.width, page.height) == (585, 783), 'Unexpected companion PDF dimensions')
        words = [
            w
            for w in page.extract_words(x_tolerance=0.65, y_tolerance=1.7)
            if w['upright'] and 300 < w['x0'] < 560 and 555 < w['top'] < 710
        ]
    require(
        [w['text'] for w in words if w['x0'] > 483 and w['top'] < 590]
        == ['Quantity', 'of', 'virus', 'in', 'sample', '[log', '(TCID', '/ml)]', '10', '50'],
        'Printed quantity column or scale changed',
    )
    out = {}
    subject = ''
    for y in sorted({round(w['top']) for w in words if w['top'] > 590}):
        line = [w for w in words if round(w['top']) == y]
        code = [w['text'] for w in line if w['x0'] < 335]
        day = [w['text'] for w in line if 435 < w['x0'] < 465]
        value = [w['text'] for w in line if w['x0'] > 483]
        require(len(code) <= 1 and len(day) == len(value) == 1, 'Unclear printed table row')
        if code:
            subject = code[0]
        point(out, subject, day[0], value[0])
    require(len(out) == 12, 'Incomplete printed rows')
    return out


def study_records(article, get):
    """The archive contains unrelated records. Use only the article's explicit accession interval."""
    section = article.find('.//sec[@id="sec2-8"]')
    require(section is not None and 'Accession number' in text(section), 'No study accessions')
    block = text(section)
    projects = re.findall(r'\bSRP\d+\b', block)
    limits = re.findall(r'\bSRR(\d+)\b', block)
    require(len(projects) == 1 and len(limits) == 2, 'Unexpected archive references')
    start, end = map(int, limits)
    require(end - start == 12, 'Changed record interval')
    url = (
        ENA
        + 'portal/api/filereport?'
        + urlencode(
            {
                'result': 'read_run',
                'accession': projects[0],
                'fields': 'sample_accession,secondary_sample_accession,sample_alias,sample_title,collection_date',
                'format': 'json',
            }
        )
    )
    rows = unique(json.loads(get(url, 2_000_000)), lambda r: r['run_accession'])
    keys = [f'SRR{n}' for n in range(start, end + 1)]
    require(set(keys) <= rows.keys(), 'Missing article records')
    chosen = [rows[k] for k in keys]
    for key in ('sample_accession', 'secondary_sample_accession', 'sample_alias'):
        unique(chosen, lambda r, k=key: r[k])
    return chosen


def read_time(row, get):
    """Read only specimen, subject and time labels. The portals mirror one submission."""
    primary = row['sample_accession']
    secondary = row['secondary_sample_accession']
    name = row['sample_alias']
    require(
        re.fullmatch(r'SAMN\d+', primary)
        and re.fullmatch(r'SRS\d+', secondary)
        and row['sample_title'] == name
        and row['collection_date'] == '2008',
        'Unknown sample fields or a new collection date',
    )
    entry = ET.fromstring(get(ENA + 'browser/api/xml/' + secondary, 500_000)).find('./SAMPLE')
    require(
        entry is not None
        and entry.get('accession') == entry.findtext('IDENTIFIERS/PRIMARY_ID') == primary
        and entry.findtext('IDENTIFIERS/SECONDARY_ID') == secondary
        and entry.findtext('TITLE') == name,
        'Archive identifiers disagree',
    )
    attrs = unique(entry.findall('.//SAMPLE_ATTRIBUTE'), lambda e: e.findtext('TAG'))
    rec = {tag: field.findtext('VALUE') for tag, field in attrs.items()}
    ncbi = html.unescape(
        get('https://www.ncbi.nlm.nih.gov/biosample/' + primary + '?report=xml&format=text', 500_000).decode()
    )
    desc = entry.findtext('DESCRIPTION')
    nm = re.search(r'^Description:\s*([^\n]+)', ncbi, re.MULTILINE)
    require(
        name in ncbi and re.search(r'\b' + primary + r'\b', ncbi) and nm and nm[1].strip() == desc,
        'BioSample record or description differs',
    )
    if rec['host_subject_id'] == 'N/A':
        require(desc == 'N/A' and '_Ref_' in name, 'Unknown record without a subject')
        return None
    for k in ('host_subject_id', 'host_tissue_sampled', 'isolation_source', 'collection_date', 'isolate'):
        vals = re.findall(r'^\s*/' + k.replace('_', ' ') + r'="([^"]*)"', ncbi, re.MULTILINE)
        require(vals == [rec[k]], 'BioSample and ENA clinical fields disagree')
    tag = re.fullmatch(r'CW_\d+_(\d+)_(\d+)_Illumina', name)
    require(
        tag
        and rec['isolate'] == tag[1] + '_Day_' + tag[2]
        and rec['collection_date'] == '2008'
        and rec['host_tissue_sampled'] == rec['isolation_source'] == 'Nasal wash',
        'Unexpected specimen or visit alias',
    )
    return {'host_subject_id': rec['host_subject_id'], 'isolate': rec['isolate'], 'description': desc}


def metadata(article, get):
    records = [read_time(r, get) for r in study_records(article, get)]
    require(records.count(None) == 1, 'Expected one nonclinical reference')
    rows = sorted((r for r in records if r), key=lambda r: r['isolate'])
    unique(rows, lambda r: r['isolate'])
    return as_csv(FIELDS, rows).encode()


def download(url, size):
    time.sleep(0.4)
    return request(url, size)


def inputs(folder, receipts, fetch=False):
    """Cache only the two published documents and the minimum time projection."""
    if fetch:
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    require(folder.is_dir() and not folder.stat().st_mode & 0o077, 'Use owner-only inputs')
    article = None
    for name in (ARTICLE, PDF, TIMES):
        path = folder / name
        ref = receipts[name]
        if not path.exists() and fetch:
            data = (
                metadata(article, download)
                if name == TIMES
                else download(PMC + Path(name).suffix, int(ref['bytes']))
            )
            require(sha256(data).hexdigest() == ref['sha256'], 'Changed Duke evidence. Review before use.')
            with path.open('xb') as f:
                f.write(data)
        require(
            path.is_file()
            and not path.is_symlink()
            and not path.stat().st_mode & 0o077
            and path.stat().st_size == int(ref['bytes'])
            and sha256(path.read_bytes()).hexdigest() == ref['sha256'],
            'Incomplete or altered Duke evidence',
        )
        if name == ARTICLE:
            article = ET.parse(path).getroot()
    clinical = clinical_table(article)
    require(clinical == print_table(folder / PDF), 'Independent readings of Table 1 differ')
    return clinical
