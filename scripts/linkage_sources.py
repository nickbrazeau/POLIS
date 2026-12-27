"""Read frozen human expression and clinical records for the optional private linkage.

No outcome, row order, demographics or expression similarity participate in matching.
A CEL receipt describes equality of already deposited human microarray files only.
The public build neither imports PDF packages nor contacts any service.
"""

from bisect import bisect_right
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
import gzip
from hashlib import sha256
import io
import os
from pathlib import Path
import re
import tempfile
import time
from urllib.error import HTTPError
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from catalog import DATA, require
from host_data import digest

BASE = DATA / 'review/history/2026-12-27.4/linkage'
ARRAYS = {'GSE73072': (2886, 355), 'GSE17156': (113, 34), 'GSE30550': (268, 268), 'GSE52428': (649, 267)}
S2 = 'pgen.1002234.s020.pdf'
RECEIPT = 'array-checks.csv'
FILE_FIELDS = ('file', 'url', 'bytes', 'sha256', 'purpose')
RECEIPT_FIELDS = ('accession', 'sample', 'raw_bytes', 'sha256')
ALLOWED = {
    'ftp.ncbi.nlm.nih.gov',
    'www.ncbi.nlm.nih.gov',
    'pmc-oa-opendata.s3.amazonaws.com',
    'raw.githubusercontent.com',
    'huggingface.co',
}
DAYS = tuple(range(-2, 8))


def csv_rows(path, delimiter=','):
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = csv.DictReader(f, delimiter=delimiter)
        names = rows.fieldnames
        require(names and len(names) == len(set(names)) and all(names), 'Missing or duplicated field')
        out = list(rows)
        require(
            out and all(None not in r and None not in r.values() for r in out),
            'Malformed or empty source table',
        )
        return out


def unique(rows, key):
    result = {}
    for row in rows:
        k = key(row)
        require(
            k is not None and k != '' and k not in result, 'Missing or repeated key in linkage evidence'
        )
        result[k] = row
    return result


def manifest():
    records = csv_rows(BASE / 'files.csv')
    expected = {f'{k}_series_matrix.txt.gz' for k in ARRAYS} | {
        S2,
        '12859_2016_889_Fig2_HTML.jpg',
        'GSE73072_H3N2_DEE2_meta.csv',
        'GSE159884.soft',
        'GSE159884_RawCounts.txt.gz',
        'GSE159884_RawCounts.txt',
        'masterdatafile.tsv',
        'PMC8714852.xml',
    }
    require(set(unique(records, lambda r: r['file'])) == expected, 'Incomplete linkage manifest')
    for r in records:
        u = urlsplit(r['url'])
        require(
            tuple(r) == FILE_FIELDS
            and u.scheme == 'https'
            and u.netloc in ALLOWED
            and re.fullmatch('[a-f0-9]{64}', r['sha256'])
            and r['purpose']
            and 0 < int(r['bytes']) < 100_000_000,
            'Invalid linkage source',
        )
    return records


def checked_file(p, expected):
    require(
        not p.is_symlink()
        and p.is_file()
        and p.stat().st_size == int(expected['bytes'])
        and digest(p) == expected['sha256'],
        'Changed or unavailable input ' + p.name,
    )


def verify_inputs(folder, receipt):
    files = manifest()
    for r in files:
        checked_file(folder / r['file'], r)
    checked_file(folder / RECEIPT, receipt)


def parse_id(a, r):
    """Recognize the published DEE2 cohort independently within each series."""
    if a == 'GSE73072':
        m = re.fullmatch(r'H3N2 DEE2 subject (\d+)', r['subject'], re.I)
        if not m:
            return None
        require(r['virus'] == 'H3N2', 'Conflicting DEE2 virus code')
        visit = r['time point']
        require(re.fullmatch(r'hour -?\d+', visit), 'Unknown combined visit')
    elif a == 'GSE17156':
        m = re.fullmatch(r'flu(\d{3})', r['subject id'], re.I)
        if not m:
            return None
        visit = r['timepoint']
        require(visit in {'baseline', 'T - peak symptoms'}, 'Unknown paired visit')
    elif a == 'GSE52428':
        m = re.fullmatch(r'H3N2_(\d{3})', r['subject id'])
        require(bool(m) == (r['challenge virus'] == 'H3N2'), 'Conflicting early cohort')
        if not m:
            return None
        visit = r['time point']
    else:
        require(a == 'GSE30550', 'Unexpected study')
        m = re.fullmatch(r'Subject (\d+), (Baseline|Hour \d+)', r['title'])
        require(m and m[2] == r['time_hpi'], 'Inconsistent title or visit')
        visit = r['time_hpi']
    return int(m[1]), visit


def matrix_header(path, total):
    """Check GEO sample identifiers against the actual expression column names."""
    rows = None
    with gzip.open(path, 'rt', encoding='utf-8', errors='replace') as f:
        for line in f:
            if line.startswith('!series_matrix_table_begin'):
                columns = next(csv.reader([next(f)], delimiter='\t'))[1:]
                require(
                    rows is not None
                    and len(columns) == len(rows) == len(set(columns)) == total
                    and set(columns) == set(unique(rows, lambda r: r['gsm'])),
                    'GEO expression column mismatch',
                )
                return rows
            if not line.startswith('!Sample_'):
                continue
            name, *values = next(csv.reader([line], delimiter='\t'))
            if name == '!Sample_title':
                require(rows is None and len(values) == total, 'Invalid GEO title row')
                rows = [dict(title=x, files=[]) for x in values]
            elif name in (
                '!Sample_geo_accession',
                '!Sample_characteristics_ch1',
                '!Sample_supplementary_file',
            ):
                require(rows is not None, 'Incomplete GEO header')
                for r, x in zip(rows, values, strict=True):
                    if name == '!Sample_geo_accession':
                        require('gsm' not in r and re.fullmatch('GSM[0-9]+', x), 'Invalid GEO accession')
                        r['gsm'] = x
                    elif name == '!Sample_characteristics_ch1':
                        k, _, v = x.partition(':')
                        k = k.strip().lower()
                        if k in {
                            'timepoint',
                            'time point',
                            'subject id',
                            'subject',
                            'virus',
                            'challenge virus',
                            'time_hpi',
                        }:
                            require(k not in r, 'Repeated GEO characteristic')
                            r[k] = v.strip()
                    elif x.lower().endswith('.cel.gz'):
                        r['files'].append(x.rsplit('/', 1)[-1])
    raise ValueError('Missing GEO matrix')


def arrays(folder):
    out = []
    for a, (total, n) in ARRAYS.items():
        rows = matrix_header(folder / f'{a}_series_matrix.txt.gz', total)
        sub = []
        for r in rows:
            k = parse_id(a, r)
            if not k:
                continue
            ident, visit = k
            gsm = r['gsm']
            require(
                len(r['files']) == 1
                and re.fullmatch(gsm + r'(?:_[A-Za-z0-9_.-]+)?\.cel\.gz', r['files'][0], re.I),
                'Missing, ambiguous or foreign CEL reference',
            )
            sub.append(dict(accession=a, sample=gsm, person=ident, visit=visit, file=r['files'][0]))
        require(len(sub) == n and len({r['person'] for r in sub}) == 17, 'Unexpected DEE2 sample count')
        unique(sub, lambda r: (r['person'], r['visit']))
        out.extend(sub)
    unique(out, lambda r: r['sample'])
    return out


def request(url, limit):
    """Only public source files. A challenge, error or unexpected byte count cannot pass."""
    req = Request(url, headers={'User-Agent': 'POLIS-links/1.0 (academic human data verification)'})
    for attempt in range(3):
        try:
            with urlopen(req, timeout=70) as fp:
                require(urlsplit(fp.url).scheme == 'https', 'Unsafe redirect')
                raw = fp.read(limit + 1)
                require(0 < len(raw) <= limit, 'Source exceeds frozen size')
                return raw
        except HTTPError as e:
            if attempt == 2 or e.code not in {500, 502, 503, 504}:
                raise
        except (TimeoutError, ConnectionError):
            if attempt == 2:
                raise
        time.sleep(2**attempt)


def receipt_row(row):
    gsm = row['sample']
    url = f'https://ftp.ncbi.nlm.nih.gov/geo/samples/{gsm[:-3]}nnn/{gsm}/suppl/' + quote(row['file'])
    time.sleep(0.5)
    compressed = request(url, 9_700_000)
    with gzip.GzipFile(fileobj=io.BytesIO(compressed)) as f:
        raw = f.read(18_000_001)
    require(0 < len(raw) <= 18_000_000, 'Unexpected human microarray file size')
    return dict(accession=row['accession'], sample=gsm, raw_bytes=len(raw), sha256=sha256(raw).hexdigest())


def collect_receipt(folder, items, expected, batch_size=24):
    """Resume a large cold download in small groups. Only a complete pinned receipt is usable."""
    dest = folder / RECEIPT
    partial = folder / (RECEIPT + '.partial')
    require(not partial.is_symlink() and not dest.is_symlink(), 'Linked receipt path')
    rows = []
    if partial.exists():
        require(
            partial.is_file() and partial.stat().st_size <= int(expected['bytes']),
            'Invalid partial receipt',
        )
        rows = csv_rows(partial)
        require(
            len(rows) <= len(items)
            and all(
                tuple(r) == RECEIPT_FIELDS
                and r['accession'] == x['accession']
                and r['sample'] == x['sample']
                and r['raw_bytes'].isdigit()
                and re.fullmatch('[a-f0-9]{64}', r['sha256'])
                for x, r in zip(items, rows)
            ),
            'Partial receipt does not match this array list',
        )
    with tempfile.TemporaryDirectory(dir=folder) as t, ThreadPoolExecutor(max_workers=2) as ex:
        path = Path(t) / RECEIPT
        for i in range(len(rows), len(items), batch_size):
            rows.extend(ex.map(receipt_row, items[i : i + batch_size]))
            with path.open('x', newline='', encoding='utf-8') as f:
                os.chmod(path, 0o600)
                wr = csv.DictWriter(f, RECEIPT_FIELDS, lineterminator='\n')
                wr.writeheader()
                wr.writerows(rows)
            path.replace(partial)
        checked_file(partial, expected)
        os.link(partial, dest)
        partial.unlink()


def fetch(folder, receipt):
    """Cache only the pinned inputs and private per-file hashes. Never store array payloads."""
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    for r in manifest():
        dest = folder / r['file']
        if not dest.exists():
            raw = request(r['url'], int(r['bytes']))
            require(
                sha256(raw).hexdigest() == r['sha256'], 'Source changed, review before use: ' + r['file']
            )
            with dest.open('xb') as f:
                f.write(raw)
        checked_file(dest, r)
    dest = folder / RECEIPT
    if not dest.exists():
        items = sorted(arrays(folder), key=lambda r: (r['accession'], r['sample']))
        collect_receipt(folder, items, receipt)
    checked_file(dest, receipt)


def grid_reader(path):
    """Table S2A has one overprinted row, a split code, and a second (antibody) panel."""
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        require(len(pdf.pages) == 1, 'Unexpected table pagination')
        page = pdf.pages[0].dedupe_chars(tolerance=1, extra_attrs=())
        require((page.width, page.height) == (792, 612), 'Unexpected table coordinates')
        bins = (130, 185, 251, 322, 395, 443, 487, 532, 577, 621, 666)
        grid = defaultdict(lambda: defaultdict(list))
        for w in page.extract_words(x_tolerance=1.5, y_tolerance=1):
            if 114 < w['top'] < 327:
                column = bisect_right(bins, (w['x0'] + w['x1']) / 2)
                grid[round(w['top'])][column].append(w['text'])
        require(
            len(grid) == 18 and all(set(cols) == set(range(12)) for cols in grid.values()),
            'Missing or extra cells in Table S2A',
        )
        head, *rows = [[' '.join(cols[i]) for i in range(12)] for _, cols in sorted(grid.items())]
        require(
            [x.replace('\u2010', '-') for x in head] == ['Pheno', 'Unique ID', *[f'Day {d}' for d in DAYS]],
            'Table day labels changed',
        )
        result = {}
        for row in rows:
            m = re.fullmatch(r'flu\s*(\d{3})', row[1])
            require(m and int(m[1]) not in result, 'Invalid or repeated table label')
            result[int(m[1])] = row[2:]
        return result


def text_reader(path):
    """Independently parse the text layer. Require agreement of both impressions of the duplicate."""
    from pypdf import PdfReader

    raw = PdfReader(path).pages[0].extract_text().split('Serology', 1)[0]
    out = {}
    overlays = 0
    for line in raw.splitlines():
        labels = list(re.finditer(r'(?:Asx|Sx)\s+flu\s*(\d{3})', line))
        if not labels:
            continue
        label = labels[-1]
        code = int(label[1])
        require(code not in out, 'Repeated ID in text layer')
        if len(labels) > 1:
            left = line[labels[0].start() : label.start()]
            right = line[label.start() :]
            require(
                len(labels) == 2 and re.sub(r'[\s.]', '', left) == re.sub(r'[\s.]', '', right),
                'Inconsistent overprinted row',
            )
            overlays += 1
        values = re.sub(r'none\s+detected', 'ND', line[label.end() :]).split()
        require(len(values) == len(DAYS), 'Missing or extra item in text layer')
        out[code] = ['none detected' if v == 'ND' else v for v in values]
    require(overlays == 1 and len(out) == 17, 'Unexpected table text structure')
    return out


def table(folder):
    data = grid_reader(folder / S2)
    require(data == text_reader(folder / S2), 'Independent readings of the published table disagree')
    return {k: dict(zip(DAYS, v, strict=True)) for k, v in data.items()}


def quantify_titer(raw):
    """Classify one transcription without replacing a bound or nondetection by a point."""
    if raw == 'none detected':
        return 'not_detected', '', ''
    require(re.fullmatch(r'<?\d+(?:\.\d+)?', raw), 'Unrecognized titer cell')
    if raw.startswith('<'):
        return 'below_limit', '', raw[1:]
    return 'reported', raw, ''


# Costa-Martins et al. report negative results assigned to assay-specific values, rounded
# to three decimals in the article. These are their full-precision repeated release codes.
FLOORS = {'h1': '-0.2188843', 'h3': '-0.3188843', 'b': '-0.6188843'}


def vaccine_result(raw, component):
    floor = Decimal(FLOORS[component])
    if raw in {'', 'NA'}:
        return 'missing', ''
    require(re.fullmatch(r'-?\d+(?:\.\d+)?', raw), 'Unknown follow-up value')
    value = Decimal(raw)
    if value == floor:
        return 'floor_code', ''
    if value < floor:
        return 'below_floor_review', ''
    return 'above_floor', raw


def vaccine_samples(folder):
    """Key the published baseline counts by their exact sample names, not by file order."""
    from audit_metadata import geo_rows

    with (folder / 'GSE159884.soft').open('rb') as f:
        geo = list(geo_rows(f))
    unique(geo, lambda r: r['key'])

    def code(r):
        m = re.fullmatch(r'([A-Z]\d{3}[A-Z]) baseline Nasopharyngeal swab', r['title'])
        require(m, 'Unexpected baseline title')
        return m[1]

    samples = unique(geo, code)
    path = folder / 'GSE159884_RawCounts.txt'
    with gzip.open(str(path) + '.gz', 'rb') as f:
        require(f.read(path.stat().st_size + 1) == path.read_bytes(), 'Count matrix and author copy differ')
    with path.open(encoding='utf-8-sig', newline='') as f:
        rows = csv.reader(f, delimiter='\t')
        header = next(rows)
        require(
            header[:3] == ['ID', 'nameofG', 'geneLength']
            and len(header) == 85
            and len(set(header)) == len(header)
            and set(header[3:]) == samples.keys(),
            'Invalid expression keys',
        )
        count = 0
        for row in rows:
            require(len(row) == len(header), 'Unexpected number of expression fields')
            count += 1
        require(count == 60675, 'Expression table length changed')
    clinical = unique(csv_rows(folder / 'masterdatafile.tsv', '\t'), lambda r: r['subid1'])
    require(
        samples.keys() == clinical.keys() and len(samples) == 82,
        'Clinical or baseline expression key missing',
    )
    return [(samples[k]['key'], k, clinical[k]) for k in sorted(samples)]
