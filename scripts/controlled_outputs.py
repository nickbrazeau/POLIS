"""Public tables for the 27 December controlled infection screen."""

from __future__ import annotations

from collections import Counter, defaultdict

import benchmark
from catalog import indexed, require
import controlled_capture as cap
from controlled_coverage import PUBLISHED, ROUTES
from controlled_evidence_check import CONTEXT, SCORES as WORKBOOK_SHA
from controlled_followup import effective
import controlled_quality as cq
import controlled_review as cr
from controlled_register import parts
from screening import as_csv

EDITION = cr.BASE.parent.name
REVIEW = '../data/review/history/' + EDITION + '/controlled/'
GENERAL = {
    'I': 'Controlled infection',
    'B': 'Vaccination then controlled infection',
    'V': 'Vaccination only',
    'N': 'Nonhuman or laboratory evidence only',
    'P': 'No primary observations',
    'X': 'Other scope',
    'O': 'Observational exposure only',
    'L': 'No qualifying repetition',
    'A': 'Assignment unclear',
    'R': 'Individual follow-up unclear',
    'U': 'Insufficient evidence',
}
REPEAT = {
    'D': 'Observed individual follow-up',
    'P': 'Paired observations',
    'G': 'Group observations only',
    'M': 'Measures or periods differ',
    'T': 'Planned follow-up only',
    'U': 'Uncertain',
    'X': 'Outside period',
}
STAGES = ('metadata only', 'paired screen', 'detailed review', 'unavailable')
GROUPS = {
    'infection': 'Infection only, original and secondary',
    'original': 'Coded as original reports',
    'secondary': 'Coded as secondary analyses',
    'not_starting_publication': 'Outside the starting publications',
    'outside_starting_families': 'Outside starting families',
    'independent': 'No prior link',
    'sequential': 'Vaccination then infection',
    'sequential_independent': 'Sequential with no prior link',
    'higher_confidence_panel': 'Higher confidence within nominations',
    'higher_confidence': 'All higher-confidence reports',
    'earlier_control': 'Earlier conservative selection',
    'earlier_repeat': 'Earlier explicit repetition',
    'earlier_infection_repeat': 'Earlier infection-only repeats',
    'earlier_sequential_repeat': 'Earlier sequential repeats',
    'earlier_count': 'Earlier repeats with a count',
}


def export(values):
    """Preserve blank fields and distinguish zero from an untested analysis."""

    def cell(v):
        if isinstance(v, bool):
            return cq.yes(v)
        if isinstance(v, list):
            return '|'.join(v)
        if v is None:
            return ''
        s = str(v)
        require(
            not s.startswith(('=', '+', '-', '@', '\t', '\r')) and '\n' not in s and '\r' not in s,
            'Unsafe export field',
        )
        return s

    fields = list(values[0])
    require(all(list(r) == fields for r in values), 'Mismatched clinical export columns')
    return as_csv(fields, ({k: cell(x) for k, x in r.items()} for r in values))


def route_metrics(score):
    reports = indexed(score['reports'], 'item')
    for key, s in score['strata'].items():
        for route in ROUTES:
            estimate = s[route]
            found = [k for k in s['members'] if reports[k][route]]
            missed = [k for k in s['members'] if not reports[k][route]]
            require(
                len(found) == estimate['found']
                and len(found) + len(missed) == estimate['denominator']
                and (route != 'traced' or missed == s['missed']),
                'Inconsistent report IDs for ' + key + '/' + route,
            )
            limits = estimate['binomial_95'] or [None, None]
            yield dict(
                stratum=key,
                label=GROUPS[key],
                status=s['status'],
                route=route,
                eligible=estimate['denominator'],
                found=estimate['found'],
                proportion=round(estimate['fraction'], 9) if s['members'] else None,
                lower_95=round(limits[0], 9) if s['members'] else None,
                upper_95=round(limits[1], 9) if s['members'] else None,
                linked_groups=s['families'],
                prior_publications=s['previously_exposed'],
                reports_in_starting_families=s['starting_families'],
                reports=s['members'],
                route_found_ids=found,
                route_missed_ids=missed,
                # These four fields describe change from the baseline to full tracing.
                retained=s['retained'],
                added=s['added'],
                missed=s['missed'],
                lost=s['lost'],
            )


def reporting_context(data):
    """Post-score checks of specific observations. They cannot change the benchmark."""
    path = CONTEXT / 'reporting.json'
    cr.signed(path, '9ba9b27768bb340892c7bd62e79cbafb816fa584aff6fba2c2f8302c8150421f')
    notes = cr.obj(path)
    for name, sha in notes['inputs'].items():
        cr.signed(CONTEXT / name, sha)
    require(notes['score'] == PUBLISHED, 'Extra review belongs to a different benchmark')
    inventory = indexed(cr.rows(CONTEXT / 'host-inventory.csv'), 'accession')
    pairs = {(r['polis_id'], r['accession']): r for r in cr.rows(CONTEXT / 'appraisals.csv')}
    members = indexed(notes['reports'], 'item')
    require(set(members) == set(data['plan']['higher_confidence']), 'Incomplete reporting review')
    earlier = cr.BASE.parents[1] / '2026-12-26.26/symptoms/verification.json'
    cr.signed(earlier, 'b4db6d9a291277feed1ebd8d86aa1f18fd4f8b79d7e6524bf3b9e9a6ac9dc5c8')
    prior = cr.obj(earlier)
    supplement = notes['workbook']
    for name in ('D5-v1.xlsx', 'pmc-supplement.xlsx'):
        require(supplement['inputs'][name]['sha256'] == WORKBOOK_SHA, 'Supplements differ')
    area = {}
    for k, row in members.items():
        report = data['full'][k]['file']
        check = data['proof'][k]
        lines = '|'.join(map(str, row['lines']))
        require(
            row['proof'] == check['file']['item'] and 'article' in cr.pointers(lines, check['lines']),
            'Missing reporting context',
        )
        key = row['source']
        n = int(data['quality'][k]['verified_count'])
        labels = periods = book = url = ''
        if k == 'C094':
            scores = supplement['coverage']
            require(
                supplement['resource_doi'] == report['doi']
                and supplement['parent'] == key + '.v1'
                and scores['source_labels'] == n
                and scores['label_periods'] == n * scores['periods'] == scores['reconciled_totals']
                and scores['numeric_cells'] == (scores['components'] + 1) * scores['label_periods'],
                'Inconsistent daily total evidence',
            )
            labels, periods = n, scores['periods']
            book = WORKBOOK_SHA
            url = 'https://doi.org/' + supplement['doi']
        elif k == 'C071':
            scores = prior['coverage']
            require(
                prior['metadata']['item'] == key + '.v3'
                and scores['source_labels'] == n
                and scores['label_days'] == scores['days'] * n,
                'Inconsistent daily workbook',
            )
            labels, periods = n, scores['days']
            book = prior['inputs']['scores.xlsx']['sha256']
            url = 'https://doi.org/' + prior['metadata']['item']
        else:
            link = inventory[key]
            require(
                k == 'J036'
                and len(parts(link['study_ids'])) > 1
                and link['named_report']
                and link['named_report'] != report['pmid'],
                'Related publication needs a new identity check',
            )
            url = link['url']
        require(bool(book) == (row['support'] == 'summary workbook'), 'Unverified workbook claim')
        area[k] = dict(
            comparison_source=key,
            comparison_url=url,
            source_support=row['support'],
            source_labels=labels,
            periods_per_label=periods,
            workbook_sha256=book,
            file_check=row['evidence'],
            reporting_limit=row['caution'],
            limit_lines=lines,
        )
    return area, pairs


def study_rows(data):
    """Separate the reported group from every other group named in the paper."""
    path = cr.BASE / 'followup/bylines.csv'
    cr.signed(path, '7f380b24b44b8dce7690917841a756354cc30191f459c41293a1cef995a2d393')
    names = indexed(cr.rows(path), 'pmid')
    evidence, pairs = reporting_context(data)
    receipts = {
        r['sha256']: parts(r['keys'])
        for r in cr.rows(cr.BASE / 'receipts.csv')
        if r['source'] == 'PubMed esummary'
    }
    links = defaultdict(set)
    for r in cap.origin('registrations'):
        if r['relationship'] == 'Linked':
            links[r['identifier']].add(r['polis_id'])
    earlier = {
        r['identifier']: r
        for r in cap.origin('assessments')
        if r['database'] == 'PubMed' and r['active'] == 'yes'
    }
    trials = indexed(cr.rows(cr.BASE / 'quality/trials.csv'), 'registry')
    context = indexed(cr.rows(cr.BASE / 'quality/context.csv'), 'item')
    notices = indexed(cr.rows(cr.BASE / 'quality/notices.csv'), 'item')
    sources = indexed(cr.rows(cr.BASE / 'quality/attribution.csv'), 'item')
    seen = set()
    for k in sorted(
        data['plan']['higher_confidence'], key=lambda k: -int(data['quality'][k]['verified_count'])
    ):
        x = data['full'][k]
        f = x['file']
        src = data['families']['members'][k]
        earlier_record = earlier[f['pmid']]
        q = data['quality'][k]
        current = q['registry']
        trial = trials[current]
        ids = links[current] & parts(earlier_record['study_ids'])
        require(
            len(ids) == 1
            and f['pmid'] in receipts[names[f['pmid']]['esummary_sha256']]
            and current not in seen
            and q['verified_count'] == q['independent_count']
            and q['quality'] == 'higher confidence'
            and q['both_explicit'] == 'yes',
            'Unresolved shortlist link',
        )
        seen.add(current)
        trial_start = trial['started']
        posted = trial['posted']
        order = (
            'before listed start'
            if posted[: len(trial_start)] < trial_start
            else 'after listed start'
            if posted[: len(trial_start)] > trial_start
            else 'same period'
        )
        notice = notices.get(k, {})
        label = q['check']
        polis_id = next(iter(ids))
        pairing = pairs[polis_id, evidence[k]['comparison_source']]
        yield dict(
            item=k,
            polis_id=polis_id,
            pmid=f['pmid'],
            doi=f['doi'],
            pmcid=f['pmcid'],
            year=src['year'],
            first_author=names[f['pmid']]['first_author'],
            journal=earlier_record['journal'],
            source='nominated panel' if k in data['papers'] else 'earlier material',
            measure=q['measure'],
            repeat_contributors=q['verified_count'],
            registry=current,
            study_start=trial_start,
            first_posted=posted,
            posting=order,
            registry_status=trial['status'],
            registry_results=trial['posted_results'],
            other_ids=sorted(parts(earlier_record['study_ids']) - ids),
            **evidence[k],
            earlier_identity=pairing['identity'],
            earlier_selection_missingness=pairing['selection_missingness'],
            accounting=q['accounting_note'],
            attribution=q['registry_note'],
            correction=notice.get('interpretation', ''),
            notice_url=notice.get('url', ''),
            reading=f['block'],
            count_lines=x['final']['flow_lines'],
            check=label,
            checked_count_lines=data['proof'][k]['final']['flow_lines'],
            context_lines=context[label]['lines'],
            attribution_lines=sources[label]['lines'],
            article_sha256=f['article_sha256'],
            trial_sha256=trial['source_sha256'],
            url=cq.paper_url(f),
            article_url='https://pmc.ncbi.nlm.nih.gov/articles/' + f['pmcid'] + '/',
            registry_url='https://clinicaltrials.gov/study/' + current,
        )


def codes(v):
    return '/'.join(filter(None, (v[k] for k in cr.FIELDS))) if v else ''


def file_rows(data, follow):
    """One row per original assignment. Links between later readings are explicit."""
    queue = {r['reading']: r for r in data['queue'] if r['reading']}
    corrections = {
        r['previous']: r['item']
        for r in cr.rows(cr.BASE / 'checks/priorities.csv')
        if r['source'] in ('abstract', 'publisher')
    }
    for k, x in data['full'].items():
        f = x['file']
        q = data['quality'][k]
        original = x['final']
        row = queue.get(k, {})
        key = corrections.get(k, k)
        latest, quality, notice, late = effective(data, follow, key)
        vote = latest['final']
        member = row.get('triage') or k
        record = data['families']['records'][member]
        note = follow['notes'].get(k, {})
        yield dict(
            item=k,
            block=f['block'],
            pmid=f['pmid'],
            doi=f['doi'],
            target=row.get('target', ''),
            family=record['family'],
            overlap=record['overlap'],
            source=f['article_status'],
            article_lines=f['article_lines'],
            archived_article_lines=f['archived_article_lines'],
            abstract_lines=f['abstract_lines'],
            first=codes(x['votes']['first']),
            second=codes(x['votes']['second']),
            adjudicated='resolution' in x['votes'],
            initial=codes(original),
            initial_general=original['general'],
            initial_repeat=original['repeat'],
            initial_contribution=original['contribution'],
            initial_accounting=original['flow'],
            initial_count=original['participants'],
            initial_quality=q['quality'],
            assessment=latest['file']['item'],
            assessment_block=latest['file']['block'],
            assessment_source=latest['file']['article_status'],
            assessment_article_lines=latest['file']['article_lines'],
            assessment_archived_article_lines=latest['file']['archived_article_lines'],
            assessment_abstract_lines=latest['file']['abstract_lines'],
            general=cq.general(vote['general']),
            code=vote['general'],
            reason=GENERAL[vote['general']],
            repeat=vote['repeat'],
            repeat_basis=REPEAT[vote['repeat']],
            general_lines=vote['general_lines'],
            repeat_lines=vote['repeat_lines'],
            contribution=vote['contribution'],
            verification=q['check'],
            verified_repeat=q['verified_repeat'],
            verified_accounting=q['verified_flow'],
            verified_count=q['verified_count'],
            context_count=q['independent_count'],
            measure=q['measure'],
            registry=q['registry'],
            registry_note=q['registry_note'],
            accounting_note=q['accounting_note'],
            series=late.get('series', q['series']),
            reuse=late.get('contribution', q['reuse']),
            separable=late.get('separable', q['separable']),
            overlap_note=late.get('reason', q['overlap_note']),
            notice=notice,
            clarification=note.get('reason', ''),
            disposition=quality,
            url=cq.paper_url(f),
        )


def review_reason(row):
    if row['disposition'] == 'publication hold':
        return 'Publication hold'
    if row['repeat'] in ('D', 'P'):
        return row['disposition']
    if row['code'] in 'IB':
        return row['repeat_basis']
    return row['reason']


def screening(data, decisions):
    references = indexed(cap.origin('citation-queue'), 'target')
    for q, m in zip(data['queue'], data['metadata']):
        ref = references[q['target']]
        u = decisions.get(q['reading'])
        if u:
            stage = STAGES[2]
            basis = review_reason(u)
        elif q['triage']:
            stage = STAGES[1]
            basis = 'Neither initial reader recommended detailed reading'
        elif q['selection'] == 'unavailable':
            stage = STAGES[3]
            basis = 'Identity or metadata unresolved'
        else:
            stage = STAGES[0]
            basis = 'Outside the priority set'
        u = u or {}
        yield dict(
            **q,
            pmid=m['pmid'],
            doi=m['doi'],
            pmcid=m['pmcid'],
            retrieval=ref['retrieval'],
            seeds=ref['seeds'],
            stage=stage,
            assessment=u.get('assessment', ''),
            decision=u.get('general', ''),
            code=u.get('code', ''),
            repeat=u.get('repeat', ''),
            basis=basis,
            notice_check=u.get('notice', ''),
            url=ref['url'],
        )


def candidates(screen, decisions):
    for row in screen:
        if row['repeat'] not in ('D', 'P'):
            continue
        k = row['reading']
        x = decisions[k]
        require(
            x['overlap_note'] and x['disposition'] != 'higher confidence',
            'Reassess candidate attribution before release',
        )
        yield dict(
            item=k,
            assessment=x['assessment'],
            stage='after scoring' if x['assessment'] != k else 'initial',
            target=row['target'],
            pmid=x['pmid'],
            doi=x['doi'],
            year=row['year'],
            url=x['url'],
            retrieval=row['retrieval'],
            seeds=row['seeds'],
            general=x['code'],
            repeat=x['repeat'],
            lines=x['repeat_lines'],
            contribution=x['reuse'],
            series=x['series'],
            separable=x['separable'],
            verified_count=x['verified_count'],
            accounting=x['verified_accounting'],
            disposition=x['disposition'],
            explanation=x['overlap_note'],
        )


def conflict_details(data, decisions):
    for r in data['conflicts']:
        key = r['supplement'] or r['item']
        x = decisions[key]
        require(
            x['code'] == r['code']
            and x['repeat'] == r['repeat']
            and r['decision'] == x['general']
            and x['pmid'] == r['pmid'],
            'Conflict row no longer matches its adjudication',
        )
        # The latest review can keep the decision but cite a different set of passages.
        # Both line sets must use the same file and the same reader assignment.
        yield dict(
            r,
            previous_assessment=key,
            previous_evidence=r['evidence'],
            evidence=x['general_lines'],
            reason=x['reason'],
            repetition_basis=x['repeat_basis'],
            repetition_lines=x['repeat_lines'],
            evidence_block=x['assessment_block'],
            assessment_source=x['assessment_source'],
            assessment_article_lines=x['assessment_article_lines'],
            assessment_archived_article_lines=x['assessment_archived_article_lines'],
            assessment_abstract_lines=x['assessment_abstract_lines'],
            current_limit=x['disposition'],
            note=x['clarification'],
            assessment=x['assessment'],
        )


def compact_counts(tab, data, score):
    screen = tab['screening']
    detailed = [r for r in screen if r['reading']]
    route = [r for r in screen if r['triage']]

    def aggregate(name, rows):
        return dict(Counter(r[name] for r in rows))

    prior = {k: r for k, r in data['full'].items() if r['file']['block'] in cr.BATCHES}
    checks = tab['conflicts']
    positives = tab['candidates']
    additions = [r for r in positives if r['stage'] == 'after scoring']
    primary = score['strata']['infection']
    clean = [r for r in score['reports'] if r['item'] in primary['members']]
    return dict(
        edition=EDITION,
        review='AI only',
        eligible=len(primary['members']),
        original_coded=len(score['strata']['original']['members']),
        secondary_coded=len(score['strata']['secondary']['members']),
        discovered=primary['discovery']['found'],
        traced=primary['traced']['found'],
        added=len(primary['added']),
        linked_groups=primary['families'],
        independent=len(score['strata']['independent']['members']),
        higher_confidence=len(tab['shortlist']),
        supporting_workbooks=sum(bool(r['workbook_sha256']) for r in tab['shortlist']),
        nominated=len(data['papers']),
        stages=aggregate('stage', screen),
        queue=len(screen),
        routing=len(route),
        routing_escalated=sum(bool(r['reading']) for r in route),
        detailed=len(detailed),
        distinct=len({r['publication'] for r in screen}),
        metadata=aggregate('text', screen),
        audit=sum(r['selection'] == 'audit' for r in route),
        audit_escalated=sum(r['selection'] == 'audit' and bool(r['reading']) for r in route),
        route_differences=sum(r['triage_first'] != r['triage_second'] for r in route),
        detailed_thirds=sum('resolution' in r['votes'] for r in prior.values()),
        initial=dict(Counter(cq.general(r['final']['general']) for r in prior.values())),
        updated=aggregate('decision', detailed),
        candidates=len(positives),
        later=len(additions),
        reused=sum(r['contribution'] == 'secondary' for r in positives),
        conflicts=len(checks),
        resolution=aggregate('decision', checks),
        narrow=aggregate('controlled', checks),
        disputed=aggregate(
            'decision', [r for r in data['identities'] if r['issue'] == 'citation identifier']
        ),
        any_citation=sum(bool(r['distinct_seeds']) for r in clean),
        different_group=sum(r['distinct_seeds'] > r['linked_family_seeds'] for r in clean),
        first_agreement=sum(cq.direct_pair(data['full'][r['item']]) for r in clean),
        verified=sum(cq.accepted(data['proof'][r['item']]['final']) for r in clean),
        queue_higher=sum(r['disposition'] == 'higher confidence' for r in tab['decisions'] if r['target']),
    )


def assemble(review):
    d = review['data']
    follow = review['followup']
    score = review['score']
    decisions = list(file_rows(d, follow))
    by_id = indexed(decisions, 'item')
    queue = list(screening(d, by_id))
    groups = defaultdict(list)
    for r in decisions:
        # Never use a disputed DOI to coalesce two PubMed identifiers.
        k = ('pmid', r['pmid']) if r['pmid'] else ('doi', r['doi'])
        require(k[1] and benchmark.identifiers(r), 'Missing decision identity')
        groups[k].append(r['item'])
    for r in decisions:
        k = ('pmid', r['pmid']) if r['pmid'] else ('doi', r['doi'])
        r['also_read_as'] = [t for t in groups[k] if t != r['item']]
    tabs = {
        'shortlist': list(study_rows(d)),
        'candidates': list(candidates(queue, by_id)),
        'conflicts': list(conflict_details(d, by_id)),
        'decisions': decisions,
        'screening': queue,
        'benchmark': score['reports'],
        'coverage': list(route_metrics(score)),
        'follow-up': follow['records'],
        'extension': d['extension'],
        'versions': review['versions'],
    }
    return tabs, compact_counts(tabs, d, score)
