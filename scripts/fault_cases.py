"""Versioned, single-change experiments. These functions only describe changes to a disposable copy."""

from dataclasses import dataclass, replace
from hashlib import sha256
import json
import re

from catalog import require

DEVELOPMENT_SEED = 'POLIS-2026-12-22.2-fresh-v1'
SEED = 'POLIS-2026-12-22.2-reassessment-v2'
CATEGORIES = dict(
    S='subtype',
    P='citation',
    A='accession',
    X='access',
    N='population',
    Y='year',
    V='overlap',
    D='duplicate',
    T='registry',
    H='hit',
    Q='query',
    U='source URL',
    L='release assignment',
    E='scope label',
    G='metadata',
)


@dataclass(frozen=True)
class Case:
    code: str
    group: str
    category: str
    file: str
    selector: str
    change: object


def data_cases():
    """Comparable semantic faults, using stable keys after the first catalog migration."""

    def case(code, table, target, change):
        return Case(code, 'fixed', CATEGORIES[code[0]], table, target, change)

    for i, pid in enumerate(('P001', 'P013', 'P052', 'P035'), 1):
        yield case(f'S{i}', 'studies', pid, {'subtype': 'Influenza B' if i == 4 else 'H1N1'})
    yield case('P1', 'studies', 'P014', {'source_ids': ('PMID39541970', 'PMID5868')})
    yield case('P2', 'all citations', '29567461', '31978945')
    yield case('P3', 'bibliography', '26801061', {'pmid': '31978945'})
    yield case('P4', 'counts', 'C050', {'source_ids': 'PMID5868'})
    yield case('P5', 'studies', 'P029', {'source_ids': ('PMID33211860', 'PMID5868')})
    for i, (key, change) in enumerate(
        [
            ('GSE61754', dict(accession='GSE61755')),
            (
                '10.13016/dbao-qi2i',
                dict(accession='10.13016/zzzz-0000', url='https://doi.org/10.13016/zzzz-0000'),
            ),
            (
                'E-MTAB-15137',
                dict(url='https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-1'),
            ),
            (
                'EGAD50000000956',
                dict(
                    accession='EGAD00001000001', url='https://ega-archive.org/datasets/EGAD00001000001'
                ),
            ),
            ('FR-FCM-Z2NZ', dict(url='https://flowrepository.org/id/FR-FCM-ZZZZ')),
            (
                '10.5281/zenodo.17654451',
                dict(
                    accession='10.5281/zenodo.99999999', url='https://doi.org/10.5281/zenodo.99999999'
                ),
            ),
        ],
        1,
    ):
        yield case(f'A{i}', 'releases', key, change)
    for i, key in enumerate(
        (
            'EGAD50000000956',
            '10.5281/zenodo.19682965',
            '10.25934/00001969',
            'EGAD50000002407',
            'PRJNA934666',
            '10.3886/ICPSR36365.v1',
        ),
        1,
    ):
        yield case(f'X{i}', 'releases', key, {'access': 'Open'})
    for i, (key, value) in enumerate(
        [
            ('C026', 154),
            ('C035', 67),
            ('C034', 47),
            ('C061', 16100),
            ('C013', 23),
            ('C018', 200),
            ('C039', 243),
        ],
        1,
    ):
        yield case(f'N{i}', 'counts', key, {'people': str(value)})
    for i, (pid, value) in enumerate(
        [('P002', 2019), ('P013', 1919), ('P044', 2052), ('P088', 2010)], 1
    ):
        yield case(f'Y{i}', 'studies', pid, {'year': str(value)})
    yield case('V1', 'overlaps', 'O004', 'delete')
    yield case('V2', 'overlaps', 'O003', {'study_ids': 'P008|P012'})
    yield case('V3', 'overlaps', 'O007', {'study_ids': 'P021|P024'})
    yield case('D1', 'studies', 'P029', 'duplicate')
    yield case('D2', 'studies', 'P059', {'source_ids': 'NCT06613737|NCT05572450'})
    yield case('T1', 'trials', 'NCT00766285', {'decision': 'Catalogued'})
    yield case('T2', 'trials', 'NCT02522754', {'decision': 'Screened out', 'study_ids': ''})
    yield case('T3', 'trials', 'NCT04204993', {'enrollment': '200'})
    yield case('T4', 'trials', 'NCT00766285', {'basis': 'Animal study.'})
    for i, key in enumerate(('26801061', 'GSE73072', 'NCT03883113'), 1):
        yield case(f'H{i}', 'hits', key, 'delete')
    yield case('Q1', 'queries', 'pm2', {'query': ('proteom*[tiab] OR ', '')})
    yield case('Q2', 'queries', 'pm2', {'purpose': 'reference check'})
    for i, (ref, url) in enumerate(
        [
            ('PMID21901105', 'https://pubmed.ncbi.nlm.nih.gov/31978945/'),
            ('ANALYSIS', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC7095418/'),
            ('LIU', 'https://pmc.ncbi.nlm.nih.gov/articles/PMC7092802/#Tab1'),
            ('GEO-B', 'https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE100000'),
        ],
        1,
    ):
        yield case(f'U{i}', 'sources', ref, {'url': url})
    for i, (key, pid) in enumerate(
        [
            ('E-MTAB-13038', 'P013'),
            ('GSE253685', 'P017'),
            ('FR-FCM-Z2NZ', 'P019'),
            ('GSE61754', 'P006'),
            ('GSE175551', 'P008'),
        ],
        1,
    ):
        yield case(f'L{i}', 'releases', key, {'study_ids': pid})
    for i, (pid, change) in enumerate(
        [
            ('P008', dict(scope_check='Wild-type wording')),
            ('P023', dict(disposition='Documented')),
            ('P074', dict(disposition='Candidate')),
            ('P073', dict(disposition='Documented', subtype='H3N2')),
        ],
        1,
    ):
        yield case(f'E{i}', 'studies', pid, change)
    for i, (table, key, change) in enumerate(
        [
            ('studies', 'P016', {'modalities': 'drop Repertoire'}),
            ('studies', 'P018', {'modalities': ('Mass cytometry', 'Mass cytometery')}),
            ('bibliography', '26801061', {'short_title': 'Unrelated paper on a different illness.'}),
            ('dee_protocols', 'P002', {'duke_irb': 'Pro00099999'}),
            ('geo', 'GSE299820', {'bioproject': 'PRJNA000001'}),
            ('hr_vilage', 'P005', {'observed_days': 'drop last day'}),
            ('historical', 'PMID13475045', 'delete'),
            ('repository_screen', 'GSE64346', {'decision': 'Screened out'}),
            ('snapshot', 'scope', 'Influenza vaccination'),
            ('collation', 'GSE73072', {'terms_url': 'https://example.org/'}),
            ('releases', 'GSE118223', {'records': '441'}),
            ('releases', 'E-MTAB-13038', {'records': '911'}),
            ('repository_screen', 'E-GEOD-21802', {'note': 'Mouse study.'}),
            ('requests', 'Q001', {'study_ids': 'P002|P003'}),
        ],
        1,
    ):
        yield case(f'G{i}', table, key, change)


def current_case(d, case):
    """Keep the published experiments reproducible with their original selectors."""
    if 'legacy_ids' not in d or case.group == 'code':
        return case
    aliases = {x['previous_id']: x['polis_id'] for x in d['legacy_ids']}

    def update(value):
        if isinstance(value, dict):
            return {k: update(v) for k, v in value.items()}
        if isinstance(value, str):
            return re.sub(r'\bP[0-9]{3}\b', lambda m: aliases[m[0]], value)
        return value

    return replace(case, selector=update(case.selector), change=update(case.change))


def sampled_cases(d, seed=SEED):
    """Eight strata with eight distinct targets each. Include plausible semantic errors."""

    development = seed == DEVELOPMENT_SEED
    reserved = set()
    if not development:
        # Never score the same target and error class used in development as a fresh result.
        for case in [*data_cases(), *sampled_cases(d, DEVELOPMENT_SEED)]:
            reserved.add((case.file, case.category, current_case(d, case).selector))
        reserved.add(('studies', 'modality', 'P0016' if 'legacy_ids' in d else 'P016'))
    pmids = sorted(r['source_id'] for r in d['sources'] if r['source_id'].startswith('PMID'))
    next_paper = dict(zip(pmids, pmids[1:] + pmids[:1]))

    def choose(table, field, category, select, mutate):
        pool = [r for r in d[table] if select(r) and (table, category, r[field]) not in reserved]

        def rank(r):
            return sha256(json.dumps([seed, category, r[field]]).encode()).hexdigest()

        require(len(pool) >= 8, 'Update sampling frame for ' + category)
        for i, r in enumerate(sorted(pool, key=rank)[:8], 1):
            yield Case(f'R{category[:3].upper()}{i}', 'fresh', category, table, r[field], mutate(r))

    yield from choose(
        'studies',
        'polis_id',
        'subtype',
        lambda r: r['subtype'] in (['H1N1'], ['H3N2']),
        lambda r: dict(subtype='H3N2' if r['subtype'] == ['H1N1'] else 'H1N1'),
    )
    yield from choose(
        'counts',
        'claim_id',
        'population',
        lambda r: r['people'] > 1,
        lambda r: dict(people=str(r['people'] + 1)),
    )
    yield from choose(
        'studies',
        'polis_id',
        'year',
        lambda r: r['year'] is not None,
        lambda r: dict(year=str(r['year'] - 1)),
    )
    yield from choose(
        'releases',
        'accession',
        'access',
        lambda r: not development or r['access'] != 'Open',
        lambda r: dict(access='Open' if r['access'] != 'Open' else 'Managed'),
    )
    yield from choose('overlaps', 'overlap_id', 'overlap', lambda r: True, lambda r: 'delete')
    yield from choose(
        'studies',
        'polis_id',
        'modality',
        lambda r: len(r['modalities']) > 1,
        lambda r: dict(modalities='|'.join(r['modalities'][:-1])),
    )
    yield from choose(
        'releases',
        'accession',
        'release',
        lambda r: r['records'] is not None,
        lambda r: dict(records=str(r['records'] + 1)),
    )
    yield from choose(
        'sources',
        'source_id',
        'citation',
        lambda r: r['source_id'].startswith('PMID'),
        lambda r: dict(
            url='https://pubmed.ncbi.nlm.nih.gov/'
            + ('999999999' if development else next_paper[r['source_id']][4:])
            + '/'
        ),
    )


def formatting_cases():
    """Inert markup and arithmetic sentinels exercise input validation, without active content."""
    for code, table, key, field, value in [
        ('J1', 'studies', 'P013', 'evidence_note', 'Text with <strong>markup</strong>'),
        ('J2', 'studies', 'P088', 'name', '<em>Changed label</em>'),
        ('J3', 'studies', 'P013', 'evidence_note', '[extra link](https://example.org/)'),
        ('J4', 'sources', 'LIU', 'label', 'label](https://example.org/)'),
        ('J5', 'bibliography', '26801061', 'short_title', '<i>Formatted text</i>'),
        ('J6', 'counts', 'C026', 'definition', '<span>Formatted text</span>'),
        ('F1', 'studies', 'P013', 'design', '=1+1'),
        ('F2', 'trials', 'NCT00766285', 'basis', '@SUM(1)'),
        ('F3', 'collation', 'GSE73072', 'next_step', '+1+1'),
        ('F4', 'decisions', '1', 'locator', '=1+1'),
    ]:
        yield Case(
            code, 'format', 'markup' if code[0] == 'J' else 'spreadsheet', table, key, {field: value}
        )


def controls():
    yield Case('Z0', 'control', 'unchanged', '', '', '')
    yield Case(
        'Z1',
        'control',
        'valid vote',
        'decisions',
        '1',
        {'locator': 'Abstract, results. Synthetic control.'},
    )
    yield Case(
        'Z2', 'control', 'punctuation', 'studies', 'P013', {'evidence_note': 'append punctuation'}
    )
    yield Case('Z3', 'control', 'order', 'sources', '', 'reverse')


def code_cases():
    """Local edits exercise tests of the affected behavior. K3 retired with numbered pages."""
    replay = 'scripts/recheck_searches.py'
    renderer = 'scripts/render.py'
    for i, (path, old, new) in enumerate(
        [
            (replay, 'ids[start : start + 65]', 'ids[start : start + 64]'),
            (replay, "page = 0 if kind == 'PRIDE' else 1", 'page = 1'),
            ('', 'Numbered DataCite paging retired', ''),
            (replay, 'return complete(ids, n, db)', 'return set(ids)'),
            (replay, "'retmax': 5000", "'retmax': 500"),
            ('scripts/refresh.py', 'complete=not failed', 'complete=True'),
            ('templates/app.js', 'const e = escapeHTML;', "const e = value => String(value ?? '');"),
            (
                renderer,
                r"raw = raw.replace('&', r'\u0026').replace('<', r'\u003c').replace('>', r'\u003e')",
                'raw = raw',
            ),
            ('scripts/figure.py', '{escape(str(value))}', '{str(value)}'),
            (renderer, '{escape(r["name"])}', '{r["name"]}'),
            ('templates/app.js', r"""if (/^[=+\-@\t\r]/.test(out))out="'"+out;""", 'out=String(out);'),
            ('scripts/screening.py', """and row['locator'][0] not in '=+-@'""", ''),
            ('scripts/audit_citations.py', 'ids[i : i + 75]', 'ids[i : i + 74]'),
            (replay, "params = {**params, 'pageToken': token}", 'params = params'),
            (
                replay,
                'except (OSError, ValueError) as exc:\n',
                'except (OSError, ValueError) as exc:\n            return {}\n',
            ),
            (
                replay,
                '        extend_page(ids, batch, total, kind)',
                '        if not batch:\n            return ids\n        extend_page(ids, batch, total, kind)',
            ),
        ],
        1,
    ):
        yield Case(f'K{i}', 'code', 'browser' if path.endswith('.js') else 'python', path, old, new)
