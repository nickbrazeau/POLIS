"""Build normalized evidence edges and an explicitly preliminary scope worklist."""

from catalog import indexed, require
from screening import as_csv

QUESTIONS = {
    'Await results': 'Is there evidence of actual observations for an eligible arm?',
    'Definition review': 'Which exposure definition applies to each observed arm?',
    'Verify vaccination': 'Was influenza vaccination assigned in the trial, with repeated host responses in the same participants and at least one post-vaccination observation?',
    'Other subtype': 'Identify the subtype and preserve the lead for a possible scope amendment.',
    'Outside scope': 'Keep comparator evidence separate from the influenza analysis.',
    'Registry wording': 'Compare the planned exposure with a report of the observed study.',
    'Resolve identity': 'Does the evidence establish the same protocol, report or participants?',
    'Resolve parent': 'Which parent studies and measurements were reused?',
    'Stopped': 'Were there any actual observations before stopping?',
    'Type B decision': 'Retain influenza B for a separate scope decision.',
    'Verify cohort': 'Confirm the study, observed population and contributing report.',
    'Verify wild type': 'Locate direct evidence on the exposure in the observed arm.',
    'Wild-type wording': 'Verify the wording in context and identify any mixed or ineligible arms.',
}
EDGE = ('from_type', 'from_id', 'relationship', 'to_type', 'to_id', 'source_ids', 'locator')


def validate_groups(d):
    claims = indexed(d['counts'], 'claim_id')
    for key, r in indexed(d['groups'], 'group_id').items():
        require(
            r['group_kind'] in {'Study', 'Arm', 'Combined analysis', 'Analysis'}
            and r['label']
            and r['claim_ids']
            and r['locator'],
            f'{key} incomplete group',
        )
        for c in r['claim_ids']:
            require(
                c in claims
                and r['polis_id'] in claims[c]['study_ids']
                and set(r['source_ids']) & set(claims[c]['source_ids']),
                f'{key} unsupported group claim {c}',
            )
    require(all(r['scope_check'] in QUESTIONS for r in d['studies']), 'Unmapped scope check')


def edges(d):
    """Identifiers refer to catalog records, never synthetic unique people or resolved trials."""
    sources = indexed(d['sources'], 'source_id')

    def edge(a, src, verb, b, target, evidence, locator):
        return dict(zip(EDGE, (a, src, verb, b, target, evidence, locator)))

    for r in d['report_aliases']:
        for field in ('pmcid', 'pmid', 'doi'):
            if r[field]:
                yield edge(
                    'Report',
                    r['source_id'],
                    'Identified by',
                    field.upper(),
                    r[field],
                    [r['source_id']],
                    r['locator'],
                )
    for row in d['studies']:
        pid = row['polis_id']
        for ref in row['source_ids']:
            kind = sources[ref]['type']
            if kind == 'Registry':
                continue
            target = 'Report' if kind in {'Paper', 'Preprint', 'Sponsor report', 'Review'} else 'Source'
            yield edge('Record', pid, 'Cites', target, ref, [ref], 'studies.source_ids')
    for r in d['registrations']:
        yield edge(
            'Record',
            r['polis_id'],
            r['relationship'],
            'Registration',
            r['identifier'],
            [r['source_id']],
            r['locator'],
        )
    for r in d['related_reports']:
        for pid in r['study_ids']:
            yield edge(
                'Record',
                pid,
                r['focus'],
                'Report',
                r['source_id'],
                [r['source_id']],
                'related_reports.interpretation',
            )
    for r in d['groups']:
        yield edge(
            'Record',
            r['polis_id'],
            'Describes',
            r['group_kind'],
            r['group_id'],
            r['source_ids'],
            r['locator'],
        )
        for k in r['claim_ids']:
            yield edge(
                r['group_kind'], r['group_id'], 'Population', 'Claim', k, r['source_ids'], r['locator']
            )
    for r in d['counts']:
        for pid in r['study_ids']:
            yield edge(
                'Record',
                pid,
                'Population',
                'Claim',
                r['claim_id'],
                r['source_ids'],
                r['locator'] or r['trace_status'],
            )
        if r['parent_claim']:
            yield edge(
                'Claim',
                r['claim_id'],
                'Subset of',
                'Claim',
                r['parent_claim'],
                r['source_ids'],
                r['locator'] or r['trace_status'],
            )
    for r in d['releases']:
        for pid in r['study_ids']:
            yield edge(
                'Record',
                pid,
                r['role'],
                'Release',
                r['accession'],
                r['source_ids'],
                'releases.selection_note',
            )
    for r in d['overlaps']:
        for pid in r['study_ids']:
            yield edge(
                'Record',
                pid,
                r['link_type'],
                'Overlap question',
                r['overlap_id'],
                r['source_ids'],
                r['locator'],
            )
    for r in d['requests']:
        for pid in r['study_ids']:
            yield edge(
                'Record',
                pid,
                r['channel'],
                'Access question',
                r['request_id'],
                r['source_ids'],
                'requests.evidence_note',
            )


def crosswalk(d):
    rows = list(edges(d))
    keys = {tuple(r[k] for k in EDGE[:5]) for r in rows}
    require(len(keys) == len(rows), 'Duplicate relationship')
    return as_csv(EDGE, rows)


def scope_rows(d):
    """Carry forward only the evidence already coded. No enrollment or access proxy votes."""
    sources = indexed(d['sources'], 'source_id')
    vaccine = indexed(d['vaccine_evidence'], 'polis_id')
    for r in d['studies']:
        pid = r['polis_id']
        groups = [s['group_id'] for s in d['groups'] if s['polis_id'] == pid]
        releases = [x for x in d['releases'] if pid in x['study_ids']]
        kinds = sorted({sources[s]['type'] for s in r['scope_sources']})
        references = [
            x for x in d['corrections'] if pid in x['target'].split('|') and x['field'] == 'scope'
        ]
        yield dict(
            polis_id=pid,
            inventory_status=r['disposition'],
            pathway=r['pathway'],
            group_ids=groups,
            scope_prompt=r['scope_check'],
            scope_sources=r['scope_sources'],
            source_types=kinds,
            direct_locator=vaccine.get(pid, {}).get('assignment_locator')
            or d['report_checks']['wording'].get(pid, {}).get('locator')
            or ' / '.join(x['locator'] for x in references)
            or 'Review required',
            question=QUESTIONS[r['scope_check']],
            repeated_host_evidence=vaccine.get(pid, {}).get('repeated_host_locator', 'Unassessed'),
            release_candidates=[x['accession'] for x in releases if x['role'] == 'Dataset'],
            public_listings=[
                x['accession'] for x in releases if x['role'] == 'Dataset' and x['access'] == 'Open'
            ],
            overlap_ids=[x['overlap_id'] for x in d['overlaps'] if pid in x['study_ids']],
            formal_arm_decision='Pending',
        )


def scope_triage(d):
    rows = list(scope_rows(d))
    return as_csv(tuple(rows[0]), rows)
