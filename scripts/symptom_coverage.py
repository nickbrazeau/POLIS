#!/usr/bin/env python3
"""Verify one public symptom workbook and its collection link. Report structural totals only."""

import argparse
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import re
from urllib.request import Request, urlopen
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from catalog import DATA, indexed, require
from render import GENERATED, table

BASE = DATA / 'review/history/2026-12-26.26/symptoms'
PARENT = '10.6084/m9.figshare.c.7265209'
ITEM = '10.6084/m9.figshare.25954900'
PARENT_V = PARENT + '.v1'
ITEM_V = ITEM + '.v3'
PUBLIC = 'https://api.figshare.com/v2/'
DOIS = 'https://api.datacite.org/dois/'
SHEET = 'scores.xlsx'
URLS = {
    'parent.json': PUBLIC + 'collections/7265209',
    'collection.json': PUBLIC + 'collections/7265209/articles',
    'article.json': PUBLIC + 'articles/25954900/versions/3',
    'current.json': PUBLIC + 'articles/25954900',
    'dc-c.7265209.v1.json': DOIS + PARENT_V,
    'dc-25954900.v3.json': DOIS + ITEM_V,
    SHEET: 'https://ndownloader.figshare.com/files/46955899',
}
BOOK = {
    'id': 46955899,
    'name': 'figure-3-daily-symptom-scores.xlsx',
    'download_url': URLS[SHEET],
    'size': 11741,
    'is_link_only': False,
}
FILE_HASH = 'abc6d4fed3c1d7b366b3a09b5d3be25a9ab9fc7e5cbf8e8f66822e90e48626b4'
LABELS = 8
DAYS = 8
CATEGORIES = 8
FIRST = 4
LIMIT = 1024 * 1024


def read_grid(book):
    """Parse only this pinned layout. Never evaluate formulas or dereference links."""
    with ZipFile(BytesIO(book)) as archive:
        names = archive.namelist()
        require(
            len(names) == len(set(names)) and sum(i.file_size for i in archive.infolist()) < LIMIT,
            'Unexpected workbook contents',
        )
        require(
            [p for p in names if re.fullmatch(r'xl/worksheets/[^/]+\.xml', p)]
            == ['xl/worksheets/sheet1.xml'],
            'Unexpected worksheet inventory',
        )
        text = ET.fromstring(archive.read('xl/sharedStrings.xml'))
        strings = [''.join(t.text or '' for t in si.findall('.//{*}t')).strip() for si in text]
        sheet = ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
    require(sheet.find('.//{*}f') is None, 'Unexpected formula')
    merges = [x.get('ref') for x in sheet.findall('.//{*}mergeCell')]
    cells = {}
    for c in sheet.findall('./{*}sheetData/{*}row/{*}c'):
        ref = c.get('r')
        require(ref and ref not in cells, 'Missing or duplicate cell address')
        raw = c.findtext('{*}v')
        if c.get('t') == 's':
            require(raw and raw.isdigit() and int(raw) < len(strings), 'Invalid text index')
            cells[ref] = strings[int(raw)]
        else:
            require(c.get('t', 'n') == 'n', 'Unexpected worksheet type')
            if raw is None:
                cells[ref] = None
            else:
                try:
                    cells[ref] = float(raw)
                except ValueError:
                    raise ValueError('Unexpected numeric cell') from None
    return cells, merges


def coverage(cells, merges):
    """Check contributor blocks, per-day columns and comparability without retaining values."""
    days = 'EFGHIJKL'
    starts = [FIRST + i * (CATEGORIES + 1) for i in range(LABELS)]
    expected = [f'C{i}:C{i + CATEGORIES - 1}' for i in starts]
    require(sorted(merges) == sorted(expected), 'Changed contributor blocks')
    require(
        [cells.get(col + '3') for col in 'CD' + days]
        == ['Participant identifier', 'Symptoms', *(f'Study day {n + 1}' for n in range(DAYS))],
        'Unexpected worksheet headings',
    )
    labels = set()
    categories = None
    observed = 0
    used = {col + '3' for col in 'CD' + days}
    for start in starts:
        label = cells.get('C' + str(start))
        require(
            isinstance(label, str) and label.strip() and label.strip() not in labels,
            'Missing or repeated source label',
        )
        labels.add(label.strip())
        block = []
        for i in range(start, start + CATEGORIES):
            used.update(col + str(i) for col in 'CD' + days)
            require(i == start or cells.get('C' + str(i)) is None, 'Ambiguous label within merged block')
            measure = cells.get('D' + str(i))
            require(
                isinstance(measure, str) and measure.strip() and measure.strip() not in block,
                'Missing or repeated category',
            )
            block.append(measure.strip())
            for col in days:
                value = cells.get(col + str(i))
                require(
                    type(value) in (float, int) and math.isfinite(value), 'Missing or non-numeric observation'
                )
                observed += 1
        if categories is None:
            categories = block
        require(block == categories, 'Inconsistent measures across blocks')
    require(
        not any(
            k not in used and not re.fullmatch('[A-L][12]', k) and v is not None for k, v in cells.items()
        ),
        'Unmapped worksheet entries',
    )
    return dict(
        source_labels=len(labels),
        categories=len(categories),
        days=len(days),
        label_days=len(labels) * len(days),
        numeric_cells=observed,
    )


def check_metadata(responses):
    """Require both listings and both version-specific DOI records to agree before opening the file."""
    r = {key: json.loads(responses[key]) for key in URLS if key != SHEET}
    parent = r['parent.json']
    require(
        (parent['id'], parent['version'], parent['doi'], parent['articles_count'])
        == (7265209, 1, PARENT_V, 1),
        'Changed collection identity or size',
    )
    children = r['collection.json']
    require(
        len(children) == 1
        and (children[0]['id'], children[0]['doi'], children[0]['url'])
        == (25954900, ITEM_V, URLS['current.json']),
        'Collection member changed',
    )
    for source in ('article.json', 'current.json'):
        article = r[source]
        require(
            (article['id'], article['version'], article['doi'], article['url'])
            == (25954900, 3, ITEM_V, URLS['current.json']),
            'Item version changed',
        )
        require(
            article['is_public'] is True
            and article['is_embargoed'] is False
            and article['is_confidential'] is False,
            'File access changed',
        )
        require(
            article.get('license') == dict(value=None, name=None, url=None), 'Repository terms field changed'
        )
        files = article['files']
        found = [
            f
            for f in files
            if f['id'] == BOOK['id'] or f['name'] == BOOK['name'] or f['download_url'] == URLS[SHEET]
        ]
        require(
            len(files) == 5
            and len(found) == 1
            and all(found[0][k] == v for k, v in BOOK.items())
            and found[0]['is_link_only'] is False,
            'Source workbook identification changed',
        )
    for key, doi, alias in [
        ('dc-c.7265209.v1.json', PARENT_V, PARENT),
        ('dc-25954900.v3.json', ITEM_V, ITEM),
    ]:
        dc = r[key]['data']['attributes']
        require(
            dc['doi'] == doi
            and dc['state'] == 'findable'
            and [
                v['relatedIdentifier']
                for v in dc['relatedIdentifiers']
                if v['relationType'] == 'IsIdenticalTo'
            ]
            == [alias],
            'Different versioned DOI or alias',
        )
        rights = dc['rightsList']
        require(
            len(rights) == 1
            and rights[0]['rightsIdentifier'] == 'cc-by-4.0'
            and rights[0]['rightsIdentifierScheme'] == 'SPDX'
            and rights[0]['rightsUri'] == 'https://creativecommons.org/licenses/by/4.0/legalcode',
            'DataCite rights field changed',
        )
    return metadata()


def metadata():
    return dict(
        collection=PARENT_V,
        item=ITEM_V,
        collection_size=1,
        listed_files=5,
        checked_files=1,
        workbook=BOOK,
        public=True,
        embargoed=False,
        confidential=False,
        figshare_license=None,
        datacite_item_rights='CC-BY-4.0',
        datacite_collection_rights='CC-BY-4.0',
    )


def observation(fetch):
    responses = {k: fetch(k, url) for k, url in URLS.items() if k != SHEET}
    projection = check_metadata(responses)
    data = responses[SHEET] = fetch(SHEET, URLS[SHEET])
    require(
        len(data) == BOOK['size'] and sha256(data).hexdigest() == FILE_HASH,
        'Workbook differs from the reviewed version',
    )
    structure = coverage(*read_grid(data))
    return dict(
        metadata=projection,
        coverage=structure,
        inputs={
            k: dict(url=URLS[k], bytes=len(v), sha256=sha256(v).hexdigest()) for k, v in responses.items()
        },
    )


def get(key, url):
    require(URLS.get(key) == url, 'Unexpected input location')
    request = Request(url, headers={'User-Agent': 'POLIS-public-coverage/1.0'})
    with urlopen(request, timeout=45) as response:
        require(response.geturl().startswith('https://'), 'Expected a public HTTPS source')
        raw = response.read(LIMIT + 1)
        require(0 < len(raw) <= LIMIT, 'Unexpected response size')
        return raw


def published(base=BASE):
    result = json.loads((base / 'verification.json').read_text(encoding='utf-8'))
    require(
        set(result) == {'as_of', 'inputs', 'metadata', 'coverage'} and result['as_of'] == '2026-12-26',
        'Wrong workbook evidence edition',
    )
    sources = result['inputs']
    require(set(sources) == set(URLS), 'Missing or extra workbook source')
    for k, url in URLS.items():
        src = sources[k]
        require(
            set(src) == {'url', 'sha256', 'bytes'}
            and src['url'] == url
            and re.fullmatch('[0-9a-f]{64}', src['sha256'])
            and type(src['bytes']) == int
            and 0 < src['bytes'] <= LIMIT,
            'Invalid workbook input record',
        )
    require(
        sources[SHEET]['sha256'] == FILE_HASH and sources[SHEET]['bytes'] == BOOK['size'],
        'Different workbook bytes',
    )
    require(
        json.dumps(result['metadata'], sort_keys=True) == json.dumps(metadata(), sort_keys=True),
        'Changed workbook evidence',
    )
    require(
        all(type(v) is int for v in result['coverage'].values())
        and result['coverage']
        == dict(
            source_labels=LABELS,
            categories=CATEGORIES,
            days=DAYS,
            label_days=LABELS * DAYS,
            numeric_cells=LABELS * CATEGORIES * DAYS,
        ),
        'Unexpected coverage of the workbook',
    )
    return result


def compare(frozen, current, *, exact=False):
    """Ignore volatile API fields on a new retrieval. Check every byte for the dated local capture."""
    require(
        frozen['metadata'] == current['metadata']
        and frozen['coverage'] == current['coverage']
        and frozen['inputs'][SHEET] == current['inputs'][SHEET],
        'Workbook, rights, coverage or provenance changed',
    )
    if exact:
        require(frozen['inputs'] == current['inputs'], 'Local responses differ from original digests')


def check_catalog(d):
    reports = indexed(d['population_checks'], 'claim_id')
    claim = indexed(d['counts'], 'claim_id')['C045']
    require(
        claim['study_ids'] == ['P0024']
        and claim['population'] == 'Challenged'
        and claim['people'] == 8
        and claim['source_ids'] == ['PMID39589151']
        and claim['registry_total'] is None
        and reports['C045']['study_ids'] == 'P0024'
        and reports['C045']['people'] == '8'
        and reports['C045']['population'] == 'Challenged'
        and reports['C045']['basis'] == 'Observed'
        and reports['C045']['source_url'] == 'https://pmc.ncbi.nlm.nih.gov/articles/PMC11657674/'
        and reports['C045']['notice_pmid'] == '41055343'
        and reports['C045']['notice_effect'] == 'administrative',
        'Changed paper, count, correction or population definition',
    )
    trial = indexed(d['trials'], 'trial_id')['NCT05332899']
    require(
        trial['study_ids'] == ['P0024']
        and trial['enrollment'] == 80
        and trial['enrollment_type'] == 'ESTIMATED'
        and trial['results_posted'] is False
        and trial['last_update'] == '2026-03-27',
        'Reconcile current trial scope with the frozen check',
    )
    release = indexed(d['releases'], 'accession')[ITEM]
    require(
        release['study_ids'] == ['P0024']
        and release['source_ids'] == ['PMID39589151', 'PMID41055343']
        and release['role'] == 'Companion'
        and release['modalities'] == ['Symptoms'],
        'Inconsistent source attribution',
    )
    require(
        any(
            r['polis_id'] == 'P0024'
            and r['identifier'] == trial['trial_id']
            and r['relationship'] == 'Linked'
            for r in d['registrations']
        ),
        'Missing registration link',
    )
    inventory = indexed(d['host_inventory'], 'accession')
    for a in (ITEM, PARENT):
        r = inventory[a]
        require(
            r['study_ids'] == ['P0024']
            and r['retained'] == 0
            and r['labels'] is None
            and r['access_evidence']
            == ('Public symptom file checked' if a == ITEM else 'Collection membership checked'),
            'Workbook and expression inventory must stay separate',
        )
    return trial


def products(d):
    require(d['snapshot'].get('workbook_version') == BASE.parent.name, 'Missing workbook edition')
    audit = published()
    n = audit['coverage']
    trial = check_catalog(d)
    rows = indexed(d['repeat_review'], 'case_id')
    item, collection, paper = (rows[k] for k in ('H0124', 'H0072', 'H0107'))
    require(
        item['identifier'] == ITEM
        and collection['identifier'] == PARENT
        and paper['identifier'] == '39589151'
        and all(r['study_ids'] == ['P0024'] for r in (collection, item, paper))
        and item['same_text_as'] == ['H0072']
        and collection['same_text_as'] == ['H0124']
        and item['result'] == collection['result'] == 'G'
        and paper['result'] == 'D',
        'Reconcile workbook with the three historical readings',
    )
    return {
        'catalog/symptom-coverage.md': '\n\n'.join(
            [
                GENERATED + '# P0024 · One workbook behind two repository citations',
                '[Study](evidence.md#P0024) · [Source inventory](host-inventory.csv) · [Repetition review](repeat-evidence.md) · [Verification record](../data/review/history/2026-12-26.26/symptoms/verification.json)',
                f'The [version 1 collection](https://doi.org/{PARENT_V}) lists [one member]({URLS["collection.json"]}). '
                f'The [version 3 item](https://doi.org/{ITEM_V}) lists five files. POLIS checked the daily symptom workbook only. '
                'Both citations lead to that same file. The workbook contributes no rows to the local expression collection.',
                '## What is present in the file?',
                table(
                    ['Unit', 'Count'],
                    [
                        ['Distinct source labels', str(n['source_labels'])],
                        ['Study days per label', str(n['days'])],
                        ['Symptom categories per day', str(n['categories'])],
                        ['Label and day combinations', str(n['label_days'])],
                        ['Populated numeric cells', str(n['numeric_cells'])],
                    ],
                ),
                'Row 3 labels the day columns. The merged identifiers in column C define eight blocks. Each has the same ordered categories in column D. '
                'All cells in columns E through L of those blocks are finite numbers. Zeros count as populated entries. '
                'This verifies the layout and presence of entries. It cannot distinguish original observations from later processing. No labels, values or estimates of symptom change are included here.',
                '## Which count belongs to which population?',
                f'The [report](https://pmc.ncbi.nlm.nih.gov/articles/PMC11657674/) gives eight participants in the reported subset '
                '([claim C045](population-checks.csv), Abstract and Figure 1). The [correction](https://journals.asm.org/doi/10.1128/jvi.01354-25) concerns an author affiliation. '
                f'The [registration]({trial["url"]}) in the [captured trial table](../data/review/trials.csv) lists **{trial["enrollment"]} estimated** for the wider study. '
                f'The registry record was last updated {trial["last_update"]} at the time of the check and had no posted results. '
                'A planned enrollment is a different quantity from a reported subset. The equal numbers of labels and reported participants do not demonstrate individual identity or overlap with another file.',
                '## How this affects the review',
                'The [earlier extracts](repeat-evidence.csv) for the collection H0072 and the item H0124 were identical. Both showed group-level repetition (G). '
                'The associated article H0107 supported individual follow-up (D). This targeted workbook check came later. '
                'It leaves the 178 earlier readings per initial reader, all selections and all denominators unchanged. POLIS made no individual links between sources.',
                '## Access and reproducibility',
                f'On {audit["as_of"]} the '
                f'[versioned item DOI metadata]({DOIS + ITEM_V}) and [collection DOI metadata]({DOIS + PARENT_V}) listed CC BY 4.0. '
                'A separate check of the [public item page](https://figshare.com/articles/dataset/Figure_data/25954900) '
                'found the same license. The page itself was outside the seven archived inputs and is omitted from the automated check. '
                f'The [repository API]({URLS["article.json"]}) showed a public item without an embargo and returned empty license fields. '
                'These are source statements. POLIS makes no separate determination about permission, consent or redistribution. The workbook remains with the source.',
                'Use the [replay instructions](../docs/update.md#verify-the-symptom-workbook) to check the version, collection membership, terms fields, file digest and coverage. '
                'An offline build checks the archived aggregate and catalog links. Checking the grid again requires the original workbook or a fresh retrieval.',
            ]
        )
        + '\n'
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true', help='Verify the public summary only, offline')
    mode.add_argument(
        '--replay', action='store_true', help='Repeat the version and coverage checks in memory'
    )
    mode.add_argument('--cache', type=Path, help='Verify all original response bytes using a local directory')
    args = parser.parse_args()
    stored = published()
    if args.replay or args.cache:
        reader = (lambda k, url: (args.cache / k).read_bytes()) if args.cache else get
        compare(stored, observation(reader), exact=bool(args.cache))
        print('Verified public workbook bytes, metadata and observation coverage')
    else:
        print('Verified archived workbook summary and input register (offline)')


if __name__ == '__main__':
    main()
