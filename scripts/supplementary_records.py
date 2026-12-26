"""Reconcile exact publications before reading the new bibliography. No eligibility predictions."""

from collections import Counter, defaultdict
from hashlib import sha256
import json

import benchmark as b
from catalog import indexed, require
import publication_status as status
import reference_coverage as coverage
import reference_review as review
from reference_sources import digest, REGISTRY
from render import GENERATED, table
import screening as s
import supplementary_search as search

BASE = status.ROOT / 'reading-list'
CITATIONS = (
    'pmid',
    'year',
    'indexed',
    'dois',
    'registries',
    'captured_utc',
    'response_sha256',
    'selected_fields_sha256',
)
FILES = ('report_id', 'batch', 'pmid', 'reference', *review.FILES[1:])
CHUNK = 442
ASSIGNED = '2026-12-26T05:44:55Z'
GROUPS = {'main': 'Earlier main ledger', 'panel': 'Earlier external readings', 'pair': 'New reading pair'}
MATERIAL = {
    'abstract': 'Abstract excerpt',
    'title': 'Title without excerpt',
    'type': 'Publication type only',
    'none': 'No usable text',
}
ROUTE = (
    'pmid',
    'doi',
    'year',
    'year_basis',
    'indexed_on',
    'era',
    'reference',
    'sources',
    'queries',
    'url',
    'category',
    'database',
    'identifier',
    'stage',
    'main_status',
    'panel_selected',
    'report_id',
    'batch',
    'material',
    'publication_status',
)


def order(batch, keys):
    return sorted(keys, key=lambda k: digest(['POLIS-supplement-1', batch, k]))


def primary(keys):
    return sorted(keys, key=lambda k: digest(['POLIS-bibliography-supplement-1', k]))


def order_hash(label, keys):
    return sha256(''.join(k + '.txt\n' for k in order(label, keys)).encode()).hexdigest()


def tokens(value):
    return value.split('|') if value else []


def expected_sources(d, queue, records, hits, reference):
    """Accept only exact, unambiguous article matches. Keep different journal issues with a recorded update link separate."""
    known = coverage.screening_index(d, queue)
    refs = {x['pmid'] or x['doi']: x for x in reference['articles'].values()}
    prior = {r['identifier'] for r in queue if r['database'] == 'PubMed'}
    require(
        len(refs) == len(reference['articles']) and records.keys() == hits.keys() - prior - refs.keys(),
        'Wrong new publication list',
    )
    earlier = {r['pmid']: r['doi'] for r in b.rows(coverage.ALIASES, ('pmid', 'doi', 'pmcid'))}
    require(earlier.keys() == prior, 'Wrong earlier PubMed membership')
    routes = defaultdict(set)
    for x in reference['occurrences']:
        if x['report_id']:
            routes[x['report_id']].add(x['source_id'])
    result = {}
    for key in hits.keys() | refs.keys():
        prev = refs.get(key, {})
        addition = records.get(key, {})
        pmid = key if key.isdecimal() else ''
        doi = prev.get('doi') or addition.get('dois') or earlier.get(key, '')
        require(
            '|' not in doi and (not earlier.get(key) or not prev.get('doi') or prev['doi'] == earlier[key]),
            'Conflicting DOI in earlier bibliography',
        )
        aliases = b.identifiers(dict(pmid=pmid, doi=doi))
        matches = set().union(*(known.get(label, set()) for label in aliases))
        require(
            len(matches) <= 1 and (not pmid or pmid not in prior or ('PubMed', pmid) in matches),
            'Ambiguous publication in main ledger',
        )
        record = next(iter(matches), ('', ''))
        require(
            not (pmid and record[0] == 'PubMed' and record[1] != pmid),
            'A DOI points to two publication records',
        )
        category = 'main' if matches else ('panel' if prev.get('selected') == 'yes' else 'pair')
        ref = prev.get('report_id', '')
        result[key] = dict(
            pmid=pmid,
            doi=doi,
            reference=ref,
            sources=sorted(routes[ref]),
            queries=hits.get(key, []),
            category=category,
            database=record[0],
            identifier=record[1],
            panel_selected=prev.get('selected', ''),
            url=prev.get('evidence_url') or f'https://pubmed.ncbi.nlm.nih.gov/{pmid}/',
        )
    return result, prior | {r['pmid'] for r in refs.values() if r['pmid']}


def versions(items, edges):
    groups = defaultdict(list)
    links = {(x['pmid'], x['relationship'], x['other_pmid']) for x in edges}
    for k, r in items.items():
        if r['doi']:
            groups[r['doi']].append(k)
    shared = {}
    for doi, keys in groups.items():
        if len(keys) < 2:
            continue
        require(len(keys) == 2 and all(items[k]['pmid'] for k in keys), 'Unresolved DOI collision')
        a, c = keys
        directed = [
            (x, y) for x, y in ((a, c), (c, a)) if (x, 'UpdateIn', y) in links and (y, 'UpdateOf', x) in links
        ]
        require(len(directed) == 1, 'Unexplained shared DOI or ambiguous version order')
        shared[doi] = directed[0]
    return shared


def validate_new(records, receipts, integrity):
    for key, r in records.items():
        info = receipts[key]
        year = integrity['dates'][key]
        ids = tokens(r['registries'])
        require(
            r['captured_utc'] == info['captured_utc']
            and r['response_sha256'] == info['response_sha256']
            and review.sha(r['selected_fields_sha256'])
            and ids == sorted(set(ids))
            and all(REGISTRY.fullmatch(x) for x in ids),
            'Changed record evidence',
        )
        require(
            r['indexed'] == year['indexed_on']
            and (r['year'] == year['year'] or (not r['year'] and year['basis'] == 'book year')),
            'Conflicting bibliographic dates',
        )


def validate_files(items, files, lines, lock):
    start = review.read_time(lock['assigned_utc'])
    accounts = defaultdict(list)
    ordered = primary(k for k, r in items.items() if r['category'] == 'pair')
    expected = {f'U{i + 1:05d}': k for i, k in enumerate(ordered)}
    require(files.keys() == expected.keys(), 'Missing or extra new reading file')
    for n, (code, key) in enumerate(expected.items()):
        r = files[code]
        label = f'V{1 + n // CHUNK:02d}'
        require(
            r['pmid'] == items[key]['pmid']
            and r['reference'] == items[key]['reference']
            and r['batch'] == label,
            'Incorrect assignment or linked publication',
        )
        accounts[label].append(code)
        items[key].update(report_id=code, batch=label, material=r['material'])
    review.verify_material(files, lines, start)
    pointers = defaultdict(list)
    for line in lines:
        pointers[line['report_id']].append(line['locator'])
    for code, values in pointers.items():
        heads = [t for t in values if 'sentence' not in t]
        numbers = [int(t.rsplit(' ', 1)[1]) for t in values if 'sentence' in t]
        require(
            len(numbers) <= 7
            and numbers == sorted(set(numbers))
            and heads == list(dict.fromkeys(heads))
            and values[: len(heads)] == heads
            and ('Availability' not in heads or (not numbers and 'Title' not in heads)),
            'Wrong passage structure',
        )
    ordered_hashes = {
        batch + seat: order_hash(batch + seat, keys) for batch, keys in accounts.items() for seat in 'AB'
    }
    require(
        lock['orders'] == ordered_hashes and len(set(ordered_hashes.values())) == len(ordered_hashes),
        'Wrong or repeated reading order',
    )
    return dict(accounts)


def verify(d, queue, folder=BASE):
    lock = json.loads((folder / 'assignment.json').read_text(encoding='utf-8'))
    require(
        lock['inputs']
        == {
            name: sha256((folder / name).read_bytes()).hexdigest()
            for name in ('citations.csv', 'files.csv', 'lines.csv', 'responses.csv', 'relations.csv')
        },
        'Changed assignment data',
    )
    reference = review.verify()
    first, repeat, hits = search.paired()
    require(
        lock['assigned_utc'] == ASSIGNED
        and lock['batch_size'] == CHUNK
        and lock['reference_digest'] == reference['lock']['reference_digest']
        and lock['plan_sha256'] == search.DIGEST,
        'Changed reading list provenance',
    )
    records = indexed(b.rows(folder / 'citations.csv', CITATIONS), 'pmid')
    items, previous = expected_sources(d, queue, records, hits, reference)
    receipt_data = b.rows(folder / 'responses.csv', status.RECEIPTS)
    require(
        len(records) == lock['record_count'] and len(receipt_data) == lock['response_count'],
        'Changed record totals',
    )
    responses = status.ensure_receipts(
        receipt_data, records, review.read_time(ASSIGNED), review.read_time(repeat['finished_utc'])
    )
    integrity = status.verify(responses, previous, current=folder)
    validate_new(records, responses, integrity)
    repeated = versions(items, integrity['links'])
    files = indexed(b.rows(folder / 'files.csv', FILES), 'report_id')
    lines = b.rows(folder / 'lines.csv', review.POINTERS)
    batches = validate_files(items, files, lines, lock)
    original = {s.record_key(x): x for x in queue}
    for k, row in items.items():
        prior = original.get((row['database'], row['identifier']), {})
        external = reference['articles'].get(row['reference'], {})
        rec = integrity['dates'].get(row['pmid'], {})
        year = rec.get('year') or external.get('year', '')
        era = b.era(year) if year else 'unknown'
        if row['category'] == 'panel':
            row.update(material=reference['files'][row['reference']]['material'])
        row.update(
            year=year,
            year_basis=rec.get('basis', 'external bibliography'),
            indexed_on=rec.get('indexed_on', ''),
            era=era,
            stage=prior.get('stage', ''),
            main_status=prior.get('status', ''),
            publication_status=integrity['status'].get(row['pmid'], 'no listed flag')
            if row['pmid']
            else 'outside PubMed check',
        )
        row.setdefault('report_id', '')
        row.setdefault('batch', '')
        row.setdefault('material', '')
    return dict(
        assignment=lock,
        records=records,
        items=items,
        batches=batches,
        files=files,
        lines=lines,
        integrity=integrity,
        versions=repeated,
        reference=reference,
        hits=hits,
        first=first,
        repeat=repeat,
    )


def strata(rows):
    for name, subset in [
        ('All', rows),
        *((era, [r for r in rows if r['era'] == era]) for era in b.ERAS),
        ('vt1 only', [r for r in rows if r['queries'] == ['vt1']]),
        ('vt2 only', [r for r in rows if r['queries'] == ['vt2']]),
        ('Both searches', [r for r in rows if len(r['queries']) == 2]),
        ('Bibliography only', [r for r in rows if not r['queries']]),
    ]:
        yield name, subset


def evidence_table(rows):
    result = []
    for name, subset in strata(rows):
        levels = Counter(r['material'] if r['category'] != 'main' else r['stage'] for r in subset)
        result.append(
            [name, len(subset), levels['screen'], levels['full'], *[levels[key] for key in MATERIAL]]
        )
    return result


def disposition(rows):
    output = []
    for name, group in strata(rows):
        categories = Counter(r['category'] for r in group)
        output.append(
            [name, len(group), sum(bool(x['reference']) for x in group), *(categories[k] for k in GROUPS)]
        )
    return output


def report(state, rows):
    reference = state['reference']
    documented = [x for x in reference['occurrences'] if x['report_id']]
    q = [x for x in rows if x['queries']]
    ext = [x for x in rows if x['reference']]
    both = [x for x in q if x['reference']]
    earlier = [x for x in rows if x['category'] == 'main']
    reused = [x for x in rows if x['category'] == 'panel']
    assigned = [x for x in rows if x['category'] == 'pair']
    selected_main = [x for x in earlier if x['panel_selected'] == 'yes']
    base = '../data/review/history/2026-12-26.20/reading-list'
    origins = '../data/review/history/2026-12-26.18/reference'
    counts = Counter(r['material'] for r in assigned)
    history = state['integrity']['dates']
    latest = sum(int(r['year']) > status.CUTOFF.year for r in rows if r['year'])
    books = sum(r['year_basis'] == 'book year' for r in rows)
    summary = [
        GENERATED + '# Additional bibliography and reading assignments',
        '[Every publication and route](additional-sources.csv) · [Separate search results](reference-recovery.md) · [Publication notices](publication-status.md) · [Plan before collection](../docs/supplementary-screen.md)',
        f'**{len(q):,} PubMed search results and {len(ext):,} identifiable external publications yielded {len(rows):,} records after {len(both):,} exact matches between these routes.** Each publication appears once. Related publications can share a trial, participants or data.',
        f'The bibliography contains {len(reference["occurrences"]):,} entries. Of these, {len(documented):,} have resolved publication identifiers and {len(reference["occurrences"]) - len(documented)} remain unresolved. The [source occurrence table]({origins}/occurrences.csv) preserves every original location, including duplicate references. Two repeat captures of the same searches do not add to the counts.',
        '## Where each report goes',
        table(
            ['Group', 'Total', 'From bibliography', 'Main ledger', 'Reuse earlier pair', 'New pair'],
            disposition(rows),
        ),
        'The last three columns partition each row. The bibliography column overlaps the search rows. Publication year and source route are two different breakdowns of the same records.',
        f'For {len(earlier):,} exact matches in the main ledger, the original decisions take precedence. {len(selected_main)} also had an external reading. '
        f'For {len(reused):,} further reports we reused the complete [external decisions]({origins}/readings.csv). '
        f'The remaining {len(assigned):,} reports require new pairs, including {sum(bool(x["reference"]) for x in assigned)} identified in the bibliography but outside its earlier sampling caps.',
        f'The [captured years](../data/review/history/2026-12-26.20/publication-status/dates.csv) distinguish issue year and indexing date. {books} book entries use a book publication year. '
        f'{latest} reports had a later issue year than the search. Each was indexed by the search date. The separate notice inventory also checks earlier PubMed records and covers {len(history):,} PMIDs.',
        '## Material available',
        table(
            [
                'Group',
                'Total',
                'Earlier screen',
                'Earlier full stage',
                'Abstract',
                'Title only',
                'Type only',
                'No usable text',
            ],
            evidence_table(rows),
        ),
        'Earlier screen and earlier full stage identify the main workflow, including incomplete and unavailable evidence. They do not imply the complete text was obtainable. The other columns classify the best available material for a masked bibliographic reading.',
        f'Among the {len(assigned):,} new assignments, {counts["abstract"]:,} have abstract material, {counts["title"]:,} a title without an excerpt, {counts["type"]:,} only publication type and {counts["none"]:,} no usable text. '
        f'The [assignment]({base}/assignment.json) fixes {len(state["batches"])} mixed batches and distinct orders for the two agents in each. Excerpts can omit evidence of assignment or follow-up. No record was dropped because text was missing.',
        '## Identity checks',
        'Use exact PMID or a resolved DOI. One article in the main ledger has a PubMed Central address and matches by DOI. '
        'Two pairs of records have a shared DOI but reciprocal links between earlier and later journal issues. Keep the versions distinct. A trial registration is never a publication identifier.',
        table(
            ['DOI', 'Earlier PMID', 'Update PMID'],
            [
                [
                    doi,
                    f'[{a}](https://pubmed.ncbi.nlm.nih.gov/{a}/)',
                    f'[{c}](https://pubmed.ncbi.nlm.nih.gov/{c}/)',
                ]
                for doi, (a, c) in sorted(state['versions'].items())
            ],
        ),
        f'[Citation metadata]({base}/citations.csv) · [Requests and checksums]({base}/responses.csv) · [Masked file descriptions]({base}/files.csv) · [Evidence locations]({base}/lines.csv) · [Rebuild and verify](../docs/additional-records.md)',
    ]
    return '\n\n'.join(summary) + '\n'


def products(d, queue, state=None):
    state = state or verify(d, queue)
    rows = [
        state['items'][k]
        for k in sorted(state['items'], key=lambda x: (not x.isdecimal(), int(x) if x.isdecimal() else x))
    ]
    return {
        'catalog/additional-sources.csv': s.as_csv(ROUTE, rows),
        'catalog/additional-sources.md': report(state, rows),
        **status.products(d, queue, state),
    }


def main():
    from catalog import catalog

    d = catalog()
    queue = s.reconcile(d)[0]
    state = verify(d, queue)
    print(
        'Publication inventory', len(state['items']), Counter(x['category'] for x in state['items'].values())
    )
    print(
        'Status checks', len(state['integrity']['receipts']), Counter(state['integrity']['status'].values())
    )
    print('New readings assigned', len(state['files']), len(state['batches']), 'batches')
    print('Checked', len(products(d, queue, state)), 'outputs')


if __name__ == '__main__':
    main()
