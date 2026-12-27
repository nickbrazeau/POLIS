"""Review late evidence without changing the frozen experimental comparison."""

from __future__ import annotations

from collections import defaultdict

from catalog import ROOT, indexed, public_url, require
import controlled_capture as cap
import controlled_quality as cq
import controlled_register as registry
import controlled_review as cr
from reference_review import read_time

PLAN = '6bb1d6e8235736c2f68f30f214defb099db2afe5cba22cc005578760ce79cab9'
AUDIT = '40e73fa6f1b287333c337a42f0f5a08dceb0d1518a7a9960e6ad9b2be621a8b4'


def goals(data):
    older = {
        r['identifier']
        for r in cap.origin('controlled-records')
        if r['database'] == 'PubMed' and r['repeat_count_available'] == 'yes'
    }
    for k, v in data['full'].items():
        f = v['file']
        if f['block'] in ('panel', 'reconcile') and f['pmid'] in older and k not in data['proof']:
            yield k, 'prior count'
    for r in data['queue']:
        key = r['reading']
        if not key:
            continue
        group = data['full'][key]['final']['general']
        if group == 'R':
            yield key, 'repetition'
        if group == 'A' and (
            r['selection'] == 'full reading' or r['triage_first'] == r['triage_second'] == 'K'
        ):
            yield key, 'assignment'


def verify_readings(data, digest, folder=cr.BASE):
    p = folder / 'followup'
    cr.signed(p / 'audit.json', AUDIT)
    audit = cr.obj(p / 'audit.json')
    for name, dg in audit['files'].items():
        cr.signed(p / name, dg)
    lineage = cr.obj(p / 'lineage.json')
    for name in ('plan', 'assignment', 'priorities', 'requests'):
        cr.signed(p / (name + ('.json' if name in ('plan', 'assignment') else '.csv')), lineage[name])
    cr.signed(p / 'plan.json', PLAN)
    plan = cr.obj(p / 'plan.json')
    cr.signed(ROOT / 'docs/controlled-follow-up.md', plan['protocol'])
    cr.signed(folder / 'versions/freeze.json', plan['versions'])
    start = read_time(cr.obj(p / 'assignment.json')['utc'])
    require(
        plan['score'] == digest
        and read_time(data['plan']['utc'])
        < read_time(plan['utc'])
        <= start
        <= read_time(cr.obj(p / 'freeze.json')['utc'])
        <= read_time(audit['utc']),
        'Follow-up must be separate and after the locked score',
    )
    attempts = cr.rows(p / 'requests.csv')
    for r in attempts:
        require(
            public_url(r['url'])
            and cr.SHA.fullmatch(r['sha256'])
            and read_time(plan['utc']) <= read_time(r['utc']) <= start,
            'Invalid additional request',
        )
    sources = {(r['item'], r['url'], r['sha256']) for r in attempts if r['status'] == '200'}
    pool = indexed(cr.rows(p / 'priorities.csv'), 'previous')
    reads = cr.check_block('followup', folder)
    require(
        dict(goals(data)) == {k: r['reason'] for k, r in pool.items()}
        and {r['item'] for r in pool.values() if r['item']} == reads.keys(),
        'Incomplete follow-up',
    )
    selected = {}
    for key, r in pool.items():
        x = data['full'][key]
        f = x['file']
        require(
            r['source'] == f['block'] and all(f[t] == r[t] for t in ('pmid', 'doi')), 'Wrong predecessor'
        )
        item = r['item']
        if not item:
            require(
                r['basis'] == 'no additional open material'
                and not int(f['article_lines'])
                and r['reason'] != 'prior count'
                and not int(r['extra_lines']),
                'Missed additional evidence review',
            )
            continue
        y = reads[item]
        file = y['file']
        require(
            all(f[t] == file[t] for t in ('pmid', 'doi', 'pmcid', 'metadata_sha256', 'archived_sha256'))
            and int(file['lines']) == int(f['lines']) + int(r['extra_lines'])
            and all(
                y['lines'][n][q] == line[q]
                for n, line in x['lines'].items()
                for q in ('sha256', 'locator', 'kind')
            ),
            'Prior evidence must be retained on rereading',
        )
        if r['basis'] == 'new article':
            require(
                (key, file['article_url'], file['article_sha256']) in sources
                and int(file['article_lines']) > 0,
                'Missing late article',
            )
        else:
            require(
                f['article_sha256'] == file['article_sha256']
                and (r['basis'] == 'same material') == (r['extra_lines'] == '0'),
                'Changed evidence source',
            )
        selected[key] = y
    require(len(selected) == len(reads), 'Duplicate follow-up assignment')
    return pool, selected, reads


def inspect_links(folder, reads):
    p = folder / 'followup'
    sources = defaultdict(dict)
    for r in cr.rows(p / 'source-lines.csv'):
        k = r['item']
        require(
            r['source'] == reads[k]['file']['article_sha256']
            and cr.SHA.fullmatch(r['sha256'])
            and int(r['line']) == len(sources[k]) + 1,
            'Incorrect article linkage',
        )
        sources[k][r['line']] = r
    attribution = indexed(cr.rows(p / 'attribution.csv'), 'item')
    require(
        attribution.keys() == {k for k, m in reads.items() if cq.accepted(m['final'])},
        'Unreviewed report discovered after scoring',
    )
    for k, z in attribution.items():
        cr.pointers(z['reading_lines'], reads[k]['lines'])
        cited = registry.parts(z['source_lines'])
        require(
            cited <= sources[k].keys()
            and z['reason']
            and (
                not z['series']
                or any(z['series'] in registry.parts(sources[k][n]['mentions']) for n in cited)
            ),
            'Missing support for a later decision',
        )
    return attribution


def check_clarifications(data, folder):
    evidence = dict(data['full'])
    evidence.update({v['file']['item']: v for v in data['proof'].values()})
    clarifications = indexed(cr.rows(folder / 'followup/clarity.csv'), 'item')
    for k, r in clarifications.items():
        other = r['other']
        require(
            evidence[k]['file']['pmid'] == evidence[other]['file']['pmid']
            and r['evidence'] in (k, other)
            and r['reason'],
            'Inconsistent clarification',
        )
        cr.pointers(r['lines'], evidence[r['evidence']]['lines'])
    return clarifications


def load(data, digest, folder=cr.BASE):
    pool, selected, reads = verify_readings(data, digest, folder)
    later = inspect_links(folder, reads)
    notes = check_clarifications(data, folder)
    holds = {r['pmid']: r for r in cr.rows(folder / 'quality/notices.csv')}
    records = []
    for k, r in pool.items():
        first = data['full'][k]['final']
        new = selected[k]['final'] if k in selected else {}
        link = later.get(r['item'], {})
        records.append(
            dict(
                **r,
                first=first['general'],
                first_repeat=first['repeat'],
                decision=new.get('general', ''),
                repetition=new.get('repeat', ''),
                accounting=new.get('flow', ''),
                count=new.get('participants', ''),
                lines=new.get('repeat_lines', ''),
                contribution=link.get('contribution', ''),
                separable=link.get('separable', ''),
                series=link.get('series', ''),
                interpretation=link.get('reason', ''),
                url=cq.paper_url(data['full'][k]['file']),
            )
        )
    return dict(records=records, selected=selected, attribution=later, notes=notes, notices=holds)


def effective(data, followup, k):
    """Distinguish the historical vote on one file from the publication's current disposition."""
    parent = data['full'][k]
    item = followup['selected'].get(k, parent)
    old = data['quality'][k]
    vote = item['final']
    reason = old['quality']
    notice = followup['notices'].get(parent['file']['pmid'], {}).get('scope', '')
    late = followup['attribution'].get(item['file']['item'], {})
    if notice in (
        'version',
        'retraction',
        'participant reporting',
        'unresolved correction',
        'registration discrepancy',
    ):
        reason = 'publication hold'
    elif late:
        reason = 'controls only' if late['separable'] == 'controls only' else 'reused participant evidence'
    elif old['reuse'] == 'secondary':
        reason = 'reused participant evidence'
    elif k in data['proof'] and cq.accepted(vote) and not cq.accepted(data['proof'][k]['final']):
        reason = 'individual repetition not confirmed'
    if reason == 'higher confidence':
        require(
            cq.accepted(vote) and k in data['plan']['higher_confidence'], 'Invalid addition after scoring'
        )
    return item, reason, notice, late
