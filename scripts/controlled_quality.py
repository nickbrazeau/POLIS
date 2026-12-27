"""Resolve the documented readings and keep participant attribution separate from eligibility."""

from __future__ import annotations

from datetime import date

import benchmark
from catalog import ROOT, indexed, require, public_url
import controlled_capture as cap
from controlled_intake import verify_queue
import controlled_register as registry
import controlled_review as cr
from controlled_review import BASE, rows, obj, signed, check_block, pointers
from reference_review import read_time


def yes(test):
    return 'yes' if test else 'no'


def accepted(vote):
    return (
        vote['general'] in ('I', 'B')
        and vote['repeat'] in ('D', 'P')
        and vote['contribution'] in ('F', 'S')
    )


def direct_pair(item):
    return all(accepted(item['votes'][role]) for role in ('first', 'second'))


def has_article(v):
    return all(
        'article' in pointers(v['final'][field], v['lines']) for field in ('repeat_lines', 'flow_lines')
    )


def general(code):
    if code in ('I', 'B', 'V'):
        return 'eligible'
    if code in ('A', 'R', 'U'):
        return 'unclear'
    return 'exclude'


def paper_url(f):
    if f['pmid']:
        return 'https://pubmed.ncbi.nlm.nih.gov/' + f['pmid'] + '/'
    if f['doi']:
        return 'https://doi.org/' + f['doi']
    return 'https://pmc.ncbi.nlm.nih.gov/articles/' + f['pmcid'] + '/'


def accounting(full, folder=BASE):
    complete = {}
    labels = {}
    old = {
        r['identifier']
        for r in cap.origin('explicit-repeats')
        if r['database'] == 'PubMed' and r['repeat_count_available'] == 'yes'
    }
    for block in ('proof', 'extra'):
        p = folder / block
        attestation = obj(p / 'accounting.json')
        for path, label in [
            (p / 'assignment.json', 'assignment'),
            (ROOT / 'scripts/controlled_support.py', 'source'),
            (ROOT / 'docs/controlled-verification.md', 'rule'),
            (p / 'priorities.csv', 'lineage'),
        ]:
            signed(path, attestation[label])
        reread = check_block(block, folder)
        links = indexed(rows(p / 'priorities.csv'), 'item')
        require(links.keys() == reread.keys(), 'Missing count verification')
        for k, v in reread.items():
            link = links[k]
            earlier = link['previous']
            initial = full[earlier]
            f = initial['file']
            require(
                earlier not in complete
                and f['block'] == link['source']
                and read_time(obj(folder / f['block'] / 'freeze.json')['utc'])
                <= read_time(obj(p / 'assignment.json')['utc'])
                and all(
                    v['file'][field] == f[field]
                    for field in ('pmid', 'doi', 'metadata_sha256', 'article_sha256', 'archived_sha256')
                )
                and int(v['file']['lines']) == int(f['lines']) + int(link['extra_lines']),
                'Inconsistent follow-up lineage',
            )
            for i, line in initial['lines'].items():
                require(
                    all(line[c] == v['lines'][i][c] for c in ('sha256', 'locator', 'kind')),
                    'Earlier reading was overwritten',
                )
            complete[earlier] = v
            labels[k] = earlier
    require(
        set(complete) == {k for k, r in full.items() if accepted(r['final']) or r['file']['pmid'] in old},
        'Incomplete verification of individual measurements',
    )
    return complete, labels


def assess(entry, recheck, context, attribution, notice='', reused=False):
    """A complete looking paper is insufficient when any attribution or accounting check fails."""
    vote = entry['final']
    if not accepted(vote):
        return 'not established'
    if notice in (
        'unresolved correction',
        'retraction',
        'version',
        'registration discrepancy',
        'participant reporting',
    ):
        return 'publication hold'
    if not direct_pair(entry):
        return 'initial disagreement'
    later = recheck['final']
    if not accepted(later) or vote['general'] != later['general']:
        return 'period uncertain'
    if vote['flow'] != 'C' or later['flow'] != 'C':
        return 'accounting incomplete'
    if not has_article(entry) or not has_article(recheck):
        return 'article support incomplete'
    if vote['participants'] != later['participants']:
        return 'denominator changed'
    if not context or context['count'] != vote['participants'] or context['scope'] != 'complete':
        return 'denominator not confirmed'
    if (
        reused
        or vote['contribution'] == 'S'
        or later['contribution'] == 'S'
        or context['role'] == 'secondary'
        or attribution['attribution'] == 'reused'
    ):
        return 'reused participant evidence'
    if (
        not attribution['registry']
        or attribution['attribution'] != 'supported'
        or context['role'] != 'original'
        or context['period'] != {'I': 'infection', 'B': 'sequential'}[vote['general']]
    ):
        return 'assignment or cohort uncertain'
    return 'higher confidence'


def quality(full, folder=BASE):
    checks, labels = accounting(full, folder)
    q = folder / 'quality'
    notes = indexed(rows(q / 'notices.csv'), 'item')
    for k, r in notes.items():
        require(
            r['pmid'] == full[k]['file']['pmid'] and public_url(r['url']) and r['scope'],
            'Unverified correction',
        )
    context = indexed(rows(q / 'context.csv'), 'item')
    attribution = indexed(rows(q / 'attribution.csv'), 'item')
    trials = indexed(rows(q / 'trials.csv'), 'registry')
    for t in trials.values():
        date.fromisoformat(t['posted'])
        require(cr.SHA.fullmatch(t['source_sha256']), 'Missing registry evidence')
    candidates = {
        r['file']['item']
        for k, r in checks.items()
        if full[k]['final']['flow'] == 'C' and r['final']['flow'] == 'C'
    }
    require(set(context) == set(attribution) == candidates, 'Missing independent cohort check')
    for k in context:
        a = attribution[k]
        association = a['registry']
        require(
            (association in trials or (not association and a['attribution'] != 'supported'))
            and a['reason']
            and context[k]['caution'],
            'Unsupported registry attribution',
        )
        for row in [a, context[k]]:
            pointers(row['lines'], checks[labels[k]]['lines'])
    for r in rows(q / 'mentions.csv'):
        require(
            r['source_sha256'] == checks[labels[r['item']]]['file']['article_sha256']
            and cr.SHA.fullmatch(r['sha256']),
            'Wrong article for trial linkage',
        )
    reuse = indexed(rows(q / 'reuse.csv'), 'item')
    require(
        reuse.keys()
        == {k for k, r in full.items() if r['file']['block'] in cr.BATCHES and accepted(r['final'])},
        'Missing cohort check for a queue positive',
    )
    sources = {(r['item'], r['line']): r for r in rows(q / 'reuse-lines.csv')}
    for k, r in reuse.items():
        require(
            r['contribution'] in ('original', 'secondary', 'unclear')
            and r['separable'] in ('yes', 'no', 'unclear')
            and r['reason'],
            'Invalid cohort decision',
        )
        for n in registry.parts(r['lines']):
            require(
                sources[k, n]['source'] == full[k]['file']['article_sha256']
                and cr.SHA.fullmatch(sources[k, n]['sha256']),
                'Missing cohort evidence',
            )
    output = {}
    for k, item in full.items():
        first = item['final']
        later = checks.get(k)
        key = later['file']['item'] if later else ''
        context_row = context.get(key, {})
        attribution_row = attribution.get(key, {})
        notice = notes.get(k, {}).get('scope', '')
        reuse_row = reuse.get(k, {})
        result = assess(
            item, later, context_row, attribution_row, notice, reuse_row.get('contribution') == 'secondary'
        )
        if reuse_row and reuse_row['separable'] != 'yes':
            result = 'influenza group not separable'
        if notice == 'retraction':
            result = 'publication hold'
        reg = attribution_row.get('registry', '')
        output[k] = dict(
            check=key,
            both_explicit=yes(direct_pair(item)),
            article_count_support=yes(first['participants'] and has_article(item)),
            verified_repeat=later['final']['repeat'] if later else '',
            verified_flow=later['final']['flow'] if later else '',
            verified_count=later['final']['participants'] if later else '',
            independent_count=context_row.get('count', ''),
            measure=context_row.get('measure', ''),
            accounting_note=context_row.get('caution', ''),
            registry=reg,
            registry_note=attribution_row.get('reason', ''),
            series=reuse_row.get('accessions', ''),
            reuse=reuse_row.get('contribution', ''),
            separable=reuse_row.get('separable', ''),
            overlap_note=reuse_row.get('reason', ''),
            notice=notice,
            quality=result,
        )
    return output, checks


def conflict_rows(full, folder=BASE):
    links = {
        r['previous']: r['item']
        for r in rows(folder / 'checks/priorities.csv')
        if r['source'] in ('abstract', 'publisher')
    }
    initial = rows(folder / 'reconcile/disagreements.csv')
    expected = list(cap.eligibility_conflicts())
    require(
        [
            (r['scope'], r['earlier_id'], r['pmid'], r['doi'], r['first_status'], r['later_status'])
            for r in initial
        ]
        == expected,
        'Incomplete earlier disagreement ledger',
    )
    for r in initial:
        k = r['item']
        item = links.get(k, k)
        v = full[item]
        first = full[k]['final']
        final = v['final']
        require(
            r['pmid'] == v['file']['pmid'] == full[k]['file']['pmid'], 'Conflicting publication identity'
        )
        status = general(final['general'])
        if accepted(final):
            narrow = 'explicit individual repetition'
        elif final['repeat'] == 'X' or status == 'exclude':
            narrow = 'outside controlled scope'
        else:
            narrow = 'insufficient evidence'
        yield dict(
            **r,
            review=first['general'],
            supplement=item if item != k else '',
            decision=status,
            code=final['general'],
            repeat=final['repeat'],
            controlled=narrow,
            evidence=final['general_lines'],
            url=paper_url(v['file']),
        )


def check_extension(records, full, folder=BASE):
    p = folder / 'extension'
    signed(p / 'plan.json', cr.EXTENSION)
    rule = obj(p / 'plan.json')
    signed(ROOT / 'docs/controlled-extension.md', rule['plan'])
    signed(folder / 'panel/freeze.json', rule['panel'])
    signed(folder / 'reconcile/freeze.json', rule['prior'])
    signed(folder / 'metadata.csv', rule['metadata'])
    signed(ROOT / 'scripts/controlled_queue.py', rule['rule'])
    capture = obj(p / 'capture.json')
    require(
        capture['plan'] == cr.EXTENSION
        and read_time(rule['utc']) <= read_time(capture['registry']['utc'])
        and all(read_time(r['utc']) >= read_time(rule['utc']) for r in capture['index']),
        'Invalid additional check timing',
    )
    for key, dg in capture['files'].items():
        signed(p / key, dg)
    reg = rows(p / 'registry.csv')
    require(
        len({r['registry'] for r in reg}) == capture['registry']['count']
        and all(
            r['posted'] <= '2026-12-26' and (not r['pmid'] or r['reference_type'] in ('RESULT', 'DERIVED'))
            for r in reg
        ),
        'Invalid registry dates or reference types',
    )
    a = {r['pmid'] for r in reg if r['pmid']}
    b = {r['pmid'] for r in rows(p / 'index.csv')}
    entries = indexed(rows(p / 'selection.csv'), 'pmid')
    require(a | b == entries.keys(), 'Changed extension source pool')
    checks = {
        r['previous']: r['item']
        for r in rows(folder / 'checks/priorities.csv')
        if r['source'] == 'external'
    }
    prior = set().union(*(benchmark.identifiers(r) for r in records['previous']))
    earlier = set().union(
        *(benchmark.identifiers(r) for r in records['members'].values() if r['block'] != 'checks')
    )
    results = []
    for uid, r in entries.items():
        tokens = benchmark.identifiers(r)
        status = (
            'prior development' if tokens & prior else 'current reading' if tokens & earlier else 'check'
        )
        item = checks.get(uid, '')
        require(
            status == r['selection']
            and (status == 'check') == bool(item)
            and date.fromisoformat(r['published']) <= date(2026, 12, 26),
            'Inconsistent supplemental selection',
        )
        if item:
            require(
                tokens == benchmark.identifiers(full[item]['file']), 'Changed extension report identity'
            )
        results.append(
            dict(
                **r,
                registry=yes(uid in a),
                index=yes(uid in b),
                item=item,
                exposure=records['records'][item]['overlap'] if item else status,
                code=full[item]['final']['general'] if item else '',
                repetition=full[item]['final']['repeat'] if item else '',
            )
        )
    return results


def denominators(papers, full, ratings):
    for k, reading in full.items():
        v = reading['final']
        if accepted(v) or k in papers or reading['file']['block'] == 'checks':
            yield dict(
                item=k,
                group=v['general'],
                repetition=v['repeat'],
                role=v['contribution'],
                individual=yes(accepted(v)),
                quality=ratings[k]['quality'],
            )


def load(folder=BASE):
    plan = cr.check_assessment(folder)
    papers = cr.check_plan(folder)
    full = {k: r for block in cr.FULL for k, r in check_block(block, folder).items()}
    for key, r in papers.items():
        file = full[key]['file']
        require(
            benchmark.identifiers(file) == benchmark.identifiers(r)
            and r['medline_sha256'] == file['metadata_sha256'],
            'Nomination does not match independent reading',
        )
    intake = verify_queue(full, folder)
    families = registry.context(folder)
    registry.verify_register(families['register'], plan)
    for k, m in families['members'].items():
        f = (full if k in full else intake['triage'])[k]['file']
        require(
            f['metadata_sha256'] == m['source_sha256']
            and benchmark.identifiers(m) == benchmark.identifiers(f)
            and f['block'] == m['block'],
            'Invalid register link',
        )
    require(
        families['members'].keys()
        == set(intake['triage'])
        | {
            k for k, r in full.items() if r['file']['block'] in ('clinical', 'panel', 'reconcile', 'checks')
        },
        'Incomplete protected assignment set',
    )
    later, proof = quality(full, folder)
    frozen = list(denominators(papers, full, later))
    require(
        len(papers) == plan['nominations']
        and frozen == rows(folder / 'quality/denominators.csv')
        and [r['item'] for r in frozen if r['quality'] == 'higher confidence'] == plan['higher_confidence'],
        'Changed pre-match denominator or shortlist',
    )
    conflicts = list(conflict_rows(full, folder))
    extension = check_extension(families, full, folder)
    return dict(
        plan=plan,
        papers=papers,
        full=full,
        proof=proof,
        quality=later,
        families=families,
        conflicts=conflicts,
        extension=extension,
        **intake,
    )
