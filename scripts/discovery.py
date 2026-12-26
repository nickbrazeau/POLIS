"""Trace which search routes recovered historical citations without treating them as a holdout."""

from collections import Counter
from catalog import indexed, require
from screening import as_csv, record_key

COLUMNS = (
    'source_id',
    'year',
    'carrat_reference',
    'hct_rows',
    'database',
    'identifier',
    'first_route',
    'query_ids',
    'review_stage',
    'decision',
    'url',
)
ROUTES = ('general search', 'vaccine search', 'targeted only', 'other route only', 'missing')


def trace(d, queue):
    """Count a report once, even if a review listed multiple arms or both reviews cited it."""
    frame = {record_key(r): r for r in queue}
    purposes = {r['query_id']: r['purpose'] for r in d['queries']}
    sources = indexed(d['sources'], 'source_id')
    rows = []
    for ref, r in indexed(d['historical'], 'source_id').items():
        if not (r['carrat_reference'] or r['hct_rows']):
            continue
        require(ref.startswith(('PMID', 'PMC')), f'Unrecognized historical citation {ref}')
        db, identity = ('PubMed', ref[4:]) if ref.startswith('PMID') else ('PubMed Central', ref)
        record = frame.get((db, identity), {})
        queries = record.get('query_ids', [])
        purposes_found = {purposes[k] for k in queries}
        if 'discovery' in purposes_found:
            route = ROUTES[0]
        elif 'vaccine discovery' in purposes_found:
            route = ROUTES[1]
        elif queries:
            require(purposes_found == {'targeted follow-up'}, f'Unexpected historical route for {ref}')
            route = ROUTES[2]
        else:
            route = ROUTES[3] if record else ROUTES[4]
        rows.append(
            dict(
                source_id=ref,
                year=r['year'],
                carrat_reference=r['carrat_reference'],
                hct_rows=r['hct_rows'],
                database=db,
                identifier=identity,
                first_route=route,
                query_ids=queries,
                review_stage=record.get('stage', ''),
                decision=record.get('status', ''),
                url=sources[ref]['url'],
            )
        )
    return rows


def coverage_rows(rows):
    for name, field in [('Carrat', 'carrat_reference'), ('Adams-Phipps', 'hct_rows'), ('Combined', '')]:
        subset = [r for r in rows if not field or r[field]]
        for era, low, high in [
            ('Before 1990', 0, 1990),
            ('1990–2009', 1990, 2010),
            ('2010 onward', 2010, 10000),
            ('All years', 0, 10000),
        ]:
            selected = [r for r in subset if low <= int(r['year']) < high]
            if selected:
                counts = Counter(r['first_route'] for r in selected)
                yield [
                    name,
                    era,
                    len(selected),
                    *(counts[x] for x in ROUTES),
                    sum(r['decision'] == 'include' for r in selected),
                ]


def products(d, queue):
    from render import GENERATED, table

    rows = trace(d, queue)
    overlap = sum(bool(r['carrat_reference'] and r['hct_rows']) for r in rows)
    extra = [r for r in rows if r['first_route'] in ROUTES[3:]]
    lines = [
        GENERATED + '# Which earlier citations did the searches find?',
        f'**{len(rows)} distinct citations** in two curated reference sets. Both sets contain {overlap} of '
        'these citations. Each row in the [citation ledger](historical-coverage.csv) retains the reference '
        'number or workbook rows and its current screening result. AI agents decided eligibility. No person checked it.',
        'These citations were known during development and some were added directly. The table measures '
        'recovery of known items and cannot estimate sensitivity in unseen studies. A citation can be ineligible.',
        table(
            [
                'Source',
                'Year',
                'Citations',
                'General',
                'Vaccine only¹',
                'Targeted only',
                'Other only',
                'Missing',
                'Included at review',
            ],
            list(coverage_rows(rows)),
        ),
        '¹ Each citation enters the first matching route from left to right. General means pm1–pm6, '
        'vaccine means vp1 or vp2 without a general hit, targeted means pm7 or pm8 without either discovery '
        'route, and other includes manually cited sources. Included is a separate decision column. '
        'Citations indexed only outside PubMed stay in the denominator.',
        '## Citations outside the PubMed searches',
        table(
            ['Record', 'Year', 'Source set', 'Route', 'Decision'],
            [
                [
                    f'[{r["source_id"]}]({r["url"]})',
                    r['year'],
                    ' and '.join(
                        k for k, f in [('Carrat', 'carrat_reference'), ('Adams-Phipps', 'hct_rows')] if r[f]
                    ),
                    r['first_route'],
                    r['decision'] or 'No record',
                ]
                for r in extra
            ],
        ),
        '[Search validation](../docs/search-validation.md) · [Earlier reviews and links](../data/historical.csv) · '
        '[Review progress](review-progress.md)',
    ]
    return {
        'catalog/historical-coverage.csv': as_csv(COLUMNS, rows),
        'catalog/historical-coverage.md': '\n\n'.join(lines) + '\n',
    }
