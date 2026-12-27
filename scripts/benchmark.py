#!/usr/bin/env python3
"""Lock an independently assembled reference set, then score an independently captured search."""

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timezone
from functools import lru_cache
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from audit_search import AMENDMENT
from catalog import DATA, catalog, public_url, read_table, require
from materials import private
from screening import as_csv
from supplement import REFERENCES

PANEL = (
    'report_id',
    'family_id',
    'year',
    'pmid',
    'doi',
    'pubmed_indexed',
    'indexing_evidence',
    'frame_source',
    'evidence_url',
    'locator',
    'reviewer_a',
    'vote_a',
    'reviewer_b',
    'vote_b',
    'adjudicator',
    'resolution',
    'reason',
    'decided_on',
)
DEVELOPMENT = ('family_id', 'pmid', 'doi', 'exposure')
EVENTS = ('method', 'status', 'pmid', 'doi', 'evidence_url', 'locator', 'captured_on')
METHODS = {
    'second_index',
    'registry_link',
    'backward',
    'forward',
    'data_link',
    'preprint',
    'other_prespecified',
}
ERAS = ('before 1990', '1990–2009', '2010 onward')
INPUTS = ('panel.csv', 'development.csv', 'plan.json')
# Exact pre-score fingerprints. New panels must carry the full historical register.
ARCHIVED_PANELS = {
    'bee93e22133d4237abb507022a93e60f8fef3d337b27cd9f85c45a4360d9f8a1',
    'c3cfc05ee4e0346ae81544f4207e945df7e5ecc7e84fee88ca3b21d899f56f76',
    '49df4ad0c14f802488f40db04fcde00a323c7162a6c55f9d44c4d5f5cc53a2d3',
}


def rows(path, header):
    with path.open(encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        require(tuple(reader.fieldnames or ()) == header, f'Unexpected {path.name} header')
        result = []
        for r in reader:
            require(
                None not in r
                and all(
                    isinstance(v, str)
                    and v == v.strip()
                    and not v.startswith(('=', '+', '-', '@'))
                    and '\n' not in v
                    and '\r' not in v
                    for v in r.values()
                ),
                f'Malformed {path.name}',
            )
            result.append(r)
    return result


def identifiers(r):
    pmid, doi = r['pmid'], r['doi']
    require(not pmid or re.fullmatch('[1-9][0-9]*', pmid), 'Invalid PMID')
    require(
        not doi or (re.fullmatch(r'10\.\d{4,9}/\S+', doi) and doi.lower() == doi), 'Use a lowercase DOI'
    )
    return {(k, r[k]) for k in ('pmid', 'doi') if r[k]}


def development_identifiers():
    """Guard known examples independently of the outcomes of the scored search."""
    blocked = {('pmid', r['pmid']) for r in read_table(AMENDMENT / 'development-items.csv')}
    aliases = read_table(AMENDMENT / 'development-aliases.csv')
    require(
        {('pmid', r['pmid']) for r in aliases} == blocked and len(aliases) == len(blocked),
        'Development identifier ledger changed',
    )
    blocked.update(('doi', r['doi']) for r in aliases if r['doi'])
    blocked.update(('doi', doi) for doi in REFERENCES)
    # The 103 historical references differ from the original set of 103 development items.
    known = {r['source_id'] for r in read_table(DATA / 'historical.csv')
             if r['carrat_reference'] or r['hct_rows']}
    known.update(k for r in read_table(DATA / 'review/vaccine_evidence.csv')
                 for k in r['source_ids'] if k.startswith(('PMID', 'PMC')))
    blocked.update(('pmid', ref[4:]) for ref in known if ref.startswith('PMID'))
    for r in read_table(DATA / 'review/report_aliases.csv'):
        if r['source_id'] in known:
            blocked.update((name, r[name].lower()) for name in ('pmid', 'doi') if r[name])
    for r in read_table(DATA / 'review/history/2026-12-23.1/pubmed-aliases.csv'):
        if ('pmid', r['pmid']) in blocked and r['doi']:
            blocked.update(('doi', doi.lower()) for doi in r['doi'].split('|'))
    return blocked


def confirmed(panel, exposed, as_of, *, reserved_families=()):
    """Exclude prior development reports and every family linked to them before scoring."""
    require(panel and exposed, 'Provide the panel and a development family register')
    blocked = development_identifiers()
    families = set(reserved_families)
    for row in exposed:
        require(row['family_id'] and row['exposure'], 'Document every exposed family')
        families.add(row['family_id'])
        blocked.update(identifiers(row))
    seen = set()
    ids = set()
    for r in panel:
        key = r['report_id']
        family = r['family_id']
        require(key and family and key not in seen, 'Missing or duplicate report key')
        seen.add(key)
        tokens = identifiers(r)
        require(tokens and ids.isdisjoint(tokens), 'Missing report identifier or repeated alias')
        ids.update(tokens)
        if tokens & blocked:
            families.add(family)
        require(r['year'].isdecimal() and 0 < int(r['year']) <= as_of.year, 'Review publication year')
        require(
            r['pubmed_indexed'] in ('yes', 'no', 'unknown') and r['indexing_evidence'],
            'Provide indexability and its dated evidence',
        )
        require(bool(r['pmid']) or r['pubmed_indexed'] != 'yes', 'Indexed reference needs a PMID')
        require(
            r['locator'] and public_url(r['evidence_url']) and r['frame_source'],
            'Document panel evidence',
        )
        stamp = date.fromisoformat(r['decided_on'])
        require(stamp.isoformat() == r['decided_on'] and stamp <= as_of, 'Invalid panel date')
        choices = {'eligible', 'exclude', 'unclear'}
        x, y = r['vote_a'], r['vote_b']
        require(x in choices and y in choices, 'Two eligibility assessments required')
        codes = [r['reviewer_a'], r['reviewer_b']]
        if x != y:
            codes.append(r['adjudicator'])
            require(r['resolution'] in choices and r['reason'], 'Adjudicate and explain discordance')
        else:
            require(not r['adjudicator'] and not r['resolution'], 'Unnecessary adjudication')
        require(
            len(codes) == len(set(codes))
            and all(re.fullmatch('[A-Z][A-Z0-9_-]{1,19}', c) for c in codes),
            'Independent reviewer codes required',
        )
        require(
            (r['resolution'] or x) == 'eligible' or r['reason'],
            'Give a reason for every exclusion or uncertainty',
        )
    result = []
    reasons = {}
    for r in panel:
        status = r['resolution'] or r['vote_a']
        if r['family_id'] in families:
            reasons[r['report_id']] = 'development family'
        elif status != 'eligible':
            reasons[r['report_id']] = status
        else:
            result.append(r)
    require(result, 'No untouched, independently eligible reports remain')
    return result, reasons


def era(year):
    return ERAS[0 if int(year) < 1990 else 1 if int(year) < 2010 else 2]


def binomial_tail(n, k, p):
    """Evaluate P(X >= k) on the log scale for a binomial count."""
    if p == 0 or p == 1:
        return float(k == 0 or p == 1)
    common = math.lgamma(n + 1)
    lp, lq = math.log(p), math.log1p(-p)
    return math.fsum(
        math.exp(common - math.lgamma(j + 1) - math.lgamma(n - j + 1) + j * lp + (n - j) * lq)
        for j in range(k, n + 1)
    )


@lru_cache(None)
def interval(k, n):
    """Two-sided Clopper–Pearson 95% reference interval under a binomial model."""
    require(0 <= k <= n, 'Invalid denominator')
    if not n:
        return None

    def lower(x):
        if not x:
            return 0.0
        lo, hi = 0.0, 1.0
        for _ in range(52):
            mid = (lo + hi) / 2
            if binomial_tail(n, x, mid) < 0.025:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2

    return [lower(k), 1 - lower(n - k)]


def estimate(values):
    k, n = sum(values), len(values)
    return dict(found=k, denominator=n, fraction=k / n if n else None, binomial_95=interval(k, n))


def evaluate(d, eligible, events, methods, as_of):
    """Measure PubMed performance separately from the combined identification routes."""
    known = {}
    matched_by = {k: r['report_id'] for r in eligible for k in identifiers(r)}
    status = {}
    for event in events:
        tokens = identifiers(event)
        method = event['method']
        require(method in methods and method in METHODS, 'Unplanned retrieval')
        label = event['status']
        require(
            label in ('record', 'zero', 'unavailable') and bool(tokens) == (label == 'record'),
            'Missing record or invalid empty route',
        )
        require(
            method not in status or status[method] == label == 'record', 'Contradictory route outcomes'
        )
        status[method] = label
        matched = {matched_by[token] for token in tokens if token in matched_by}
        require(len(matched) <= 1, 'One event points to different reports. Resolve the aliases.')
        if matched:
            reference = next(r for r in eligible if r['report_id'] in matched)
            require(
                all(not reference[field] or reference[field] == value for field, value in tokens),
                'Event conflicts with declared PMID or DOI',
            )
        require(
            public_url(event['evidence_url'])
            and event['locator']
            and date.fromisoformat(event['captured_on']) <= as_of,
            'Missing or undated route evidence',
        )
        for key in tokens:
            known.setdefault(key, set()).add(event['method'])
    require(
        {r['method'] for r in events} == set(methods),
        'Missing prespecified method. Document zero and unavailable routes.',
    )
    purposes = {q['query_id']: q['purpose'] for q in d['queries'] if q['database'] == 'PubMed'}
    broad_routes = {'discovery', 'vaccine discovery'}
    require(set(purposes.values()) <= broad_routes | {'targeted follow-up', 'reference check'},
            'Unrecognized PubMed search purpose')
    discovery = {qid for qid, purpose in purposes.items() if purpose in broad_routes}
    targeted = {qid for qid, purpose in purposes.items() if purpose == 'targeted follow-up'}
    hits = {r['identifier']: set(r['query_ids']) for r in d['hits'] if r['database'] == 'PubMed'}
    require(all(routes and routes <= purposes.keys() for routes in hits.values()),
            'Unrecognized PubMed search route')
    result = []
    for r in eligible:
        queries = hits.get(r['pmid'], set())
        broad = bool(queries & discovery)
        either = bool(queries & (discovery | targeted))
        require(not either or r['pubmed_indexed'] == 'yes', 'Resolve contradictory PubMed indexability')
        extra = sorted(set().union(*(known.get(k, set()) for k in identifiers(r))))
        result.append(
            dict(
                report_id=r['report_id'],
                family=r['family_id'],
                era=era(r['year']),
                indexed=r['pubmed_indexed'],
                discovery=broad,
                all_pubmed=either,
                combined=either or bool(extra),
                routes=sorted(queries & (discovery | targeted)) + extra,
            )
        )
    summary = {}
    for label in (*ERAS, 'overall'):
        group = [r for r in result if label == 'overall' or r['era'] == label]
        indexed = [r for r in group if r['indexed'] == 'yes']
        families = {r['family'] for r in group}
        covered = {r['family'] for r in group if r['combined']}
        summary[label] = dict(
            eligible=len(group),
            indexing=dict(Counter(r['indexed'] for r in group)),
            discovery=estimate([r['discovery'] for r in indexed]),
            all_pubmed=estimate([r['all_pubmed'] for r in indexed]),
            combined=estimate([r['combined'] for r in group]),
            families=len(families),
            families_any_report=len(covered),
            unique_targeted=sum(1 for r in indexed if r['all_pubmed'] and not r['discovery']),
            unique_supplementary=sum(1 for r in group if r['combined'] and not r['all_pubmed']),
        )
    return dict(
        summary=summary,
        by_report=result,
        supplementary_status=status,
        routes_complete='unavailable' not in status.values(),
        misses=[r['report_id'] for r in result if not r['combined']],
        assumptions='Binomial limits require independent representative trials. Related reports and purposive sampling limit inference.',
    )


def fingerprint(folder):
    hashes = {name: sha256((folder / name).read_bytes()).hexdigest() for name in INPUTS}
    hashes['development_identifiers'] = sorted(development_identifiers())
    return sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def strategy_hash(queries):
    """Bind the search definitions, independently of row order and observed hit counts."""
    keys = ('database', 'query_id', 'purpose', 'query')
    definitions = sorted(tuple(q[k] for k in keys) for q in queries)
    require(definitions and len({q[1] for q in definitions}) == len(definitions), 'Repeated query ID')
    return sha256(json.dumps(definitions, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def check_strategy(plan, queries):
    require(plan.get('strategy_sha256') == strategy_hash(queries),
            'Strategy differs from the plan. Review and freeze the revised search separately.')


def utc_today():
    return datetime.now(timezone.utc).date()


def original_strategy(plan):
    """Allow an exact replay of a locked legacy plan without making it the default."""
    return plan.get('strategy_sha256') == strategy_hash(read_table(DATA / 'review/queries.csv'))


def check_plan(folder):
    from active_search import definitions
    import expanded_review as expanded

    plan = json.loads((folder / 'plan.json').read_text(encoding='utf-8'))
    for key in (
        'scope_version',
        'sampling_frame',
        'index_cutoff',
        'independence_check',
        'strategy_reference',
    ):
        require(isinstance(plan.get(key), str) and plan[key].strip(), f'Complete {key} before freezing')
    cutoff = date.fromisoformat(plan['index_cutoff'])
    require(
        cutoff.isoformat() == plan['index_cutoff'] and cutoff <= utc_today(), 'Invalid index cutoff'
    )
    if not original_strategy(plan):
        check_strategy(plan, definitions())
    methods = plan.get('supplementary_methods')
    require(
        isinstance(methods, dict)
        and set(methods) <= METHODS
        and all(isinstance(v, str) and v.strip() for v in methods.values()),
        'Declare every supplementary method and its evidence prospectively',
    )
    exposed = rows(folder / 'development.csv', DEVELOPMENT)
    # Replay earlier experiments exactly as locked. Even a copy of a previous plan with
    # a different panel must protect every publication pool from use as fresh evidence.
    reserved = set()
    if fingerprint(folder) not in ARCHIVED_PANELS:
        from controlled_register import next_development, reserved_families

        required = next_development()
        expanded.validate_development(exposed, required=required)
        # A merger may rename a family but a stale original family label on
        # a panel report must still exclude it and all its panel relatives.
        reserved.update(reserved_families(required))
    eligible, excluded = confirmed(rows(folder / 'panel.csv', PANEL), exposed, utc_today(),
                                   reserved_families=reserved)
    return plan, eligible, excluded


def prepare(folder):
    from active_search import definitions
    from controlled_register import next_development

    baseline = next_development()
    folder.mkdir(parents=True, exist_ok=False)
    for name, header in [
        ('panel.csv', PANEL),
        ('development.csv', DEVELOPMENT),
        ('events.csv', EVENTS),
    ]:
        contents = baseline if name == 'development.csv' else []
        (folder / name).write_text(as_csv(header, contents), encoding='utf-8')
    plan = dict(
        scope_version='',
        sampling_frame='',
        index_cutoff='',
        independence_check='',
        strategy_reference='',
        strategy_sha256=strategy_hash(definitions()),
        supplementary_methods={},
    )
    (folder / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')


def main():
    from active_search import load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'freeze', 'score'))
    parser.add_argument('folder', type=Path)
    parser.add_argument('--digest')
    args = parser.parse_args()
    try:
        folder = private(args.folder)
        if args.action == 'prepare':
            prepare(folder)
            return
        plan, eligible, excluded = check_plan(folder)
        digest = fingerprint(folder)
        if args.action == 'freeze':
            print(
                'Eligible and unexposed', len(eligible), dict(Counter(era(r['year']) for r in eligible))
            )
            print('Outside evaluation', dict(Counter(excluded.values())))
            print('Record this digest independently before revealing results', digest)
            return
        require(args.digest == digest, 'Reference set differs from the external freeze digest')
        d = catalog() if original_strategy(plan) else load()
        check_strategy(plan, d['queries'])
        require(
            d['snapshot']['scope_version'] == plan['scope_version'],
            'Scope differs from approved protocol',
        )
        require(
            d['search_run']['finished_utc'][:10] == plan['index_cutoff'],
            'Cutoff differs from scored search',
        )
        events = rows(folder / 'events.csv', EVENTS)
        results = evaluate(
            d,
            eligible,
            events,
            set(plan['supplementary_methods']),
            date.fromisoformat(plan['index_cutoff']),
        )
        results.update(
            edition=d['snapshot']['version'],
            reference_digest=digest,
            strategy_sha256=plan['strategy_sha256'],
            excluded=excluded,
            event_digest=sha256((folder / 'events.csv').read_bytes()).hexdigest(),
            search_digest=sha256(json.dumps(d['search_run'], sort_keys=True).encode()).hexdigest(),
        )
        with (folder / 'comparison.json').open('x', encoding='utf-8') as f:
            json.dump(results, f, ensure_ascii=False, indent=2)
            f.write('\n')
    except (OSError, ValueError, KeyError, TypeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    main()
