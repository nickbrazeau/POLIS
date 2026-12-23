"""Evidence checks that do not depend on a generated catalog or its checksum."""

from datetime import date
from itertools import combinations
import re
from urllib.parse import urlsplit

from catalog import indexed, public_url, require

TERMS = {
    'year_basis': 'Duke study listing|Ethics review|Liu Table 1|Protocol|Publication|Registration|Registry start|Repository year|Study year|Undated public listing',
    'scope_check': 'Await results|Definition review|Verify vaccination|Other subtype|Outside scope|Registry wording|Resolve identity|Resolve parent|Stopped|Type B decision|Verify cohort|Verify wild type|Wild-type wording',
    'subtype': 'H10N7|H1N1|H3N2|HRV|Influenza A|Influenza B|LAIV|Seasonal vaccine|Mixed|RSV|SARS-CoV-2|Unresolved',
    'specimens': 'Airway|BAL|Blood|Blood-derived|Lymph node|Mixed|Multiple|Nasal|PBMC|Study subset|Throat|Unresolved|Urine|Wearable',
    'modalities': 'Analysis code|Bulk RNA-seq|Cellular immunity|Chromatin|Clinical|Cytokines|Gene expression|Host genetics|Integrated omics|Mass cytometry|Metabolomics|Methylation|Microarray|Microbiome|Proteomics|Repertoire|Serology|Single-cell RNA|Small RNA|Symptoms|Targeted RNA|Targeted metabolites|Targeted proteins|Wearables',
    'link_type': 'Measurement|Participants|Reanalysis|Registration|Study',
    'status': 'ACTIVE_NOT_RECRUITING|COMPLETED|ENROLLING_BY_INVITATION|NOT_YET_RECRUITING|RECRUITING|SUSPENDED|TERMINATED|UNKNOWN|WITHDRAWN',
    'type': 'Bibliography|Ethics summary|Institution|Method|Paper|Preprint|Registry|Repository|Review|Search history|Sponsor report',
    'trace_status': 'Located|Unavailable|Pending',
    'basis': 'Observed|Planned',
    'action': 'Hold|Link|Qualify|Queue|Revise|Separate',
    'evidence_type': 'Carried forward|Metadata checked|Report checked',
    'decision': 'Check assigned vaccine or infection arm|Background synthesis|Check influenza B scope|Check study identity|Check wild-type arm|Linked report|Non-host analysis|Provisional report link',
}
VOCAB = {key: set(items.split('|')) for key, items in TERMS.items()}


def controlled(row, *fields):
    for key in fields:
        values = row.get(key)
        values = values if isinstance(values, list) else [values]
        require(values and set(values) <= VOCAB[key], f'Unknown or missing {key}')
        require('Unresolved' not in values or len(values) == 1, f'Conflicting {key} values')


def dated(value, end, key):
    require(value and re.fullmatch(r'\d{4}-\d{2}-\d{2}', value), f'Missing or invalid {key}')
    require(date.fromisoformat(value) <= end, f'{key} after review')


def trial_dates(trials, end):
    for key, trial in trials.items():
        controlled(trial, 'status')
        when = trial['start_date']
        if when:
            require(re.fullmatch(r'\d{4}-\d{2}(?:-\d{2})?', when), f'{key} invalid start_date')
            try:
                date.fromisoformat(when if len(when) == 10 else when + '-01')
            except ValueError as exc:
                raise ValueError(f'{key} invalid start_date') from exc
        dated(trial['last_update'], end, 'last_update')
        count, basis = trial['enrollment'], trial['enrollment_type']
        require(
            (count is None and basis is None)
            or (type(count) is int and count >= 0 and basis in {'ACTUAL', 'ESTIMATED', None}),
            f'{key} invalid enrollment or enrollment_type',
        )
        if trial['status'] == 'WITHDRAWN':
            require(count in (None, 0), f'{key} withdrawn with positive enrollment')
        if trial['status'] == 'COMPLETED':
            require(count is None or count > 0, f'{key} completed with zero enrollment')


def populations(d, end, trials):
    glossary = indexed(d['populations'], 'population')
    for name, definition in glossary.items():
        require(definition['category'] and definition['meaning'] and definition['caution'],
                f'Incomplete population definition for {name}')
    claims = indexed(d['counts'], 'claim_id')
    for key, row in claims.items():
        require(re.fullmatch(r'C\d{3,}', key), 'Invalid claim ID')
        require(row['population'] in glossary, f'{key} unknown population')
        controlled(row, 'trace_status', 'basis')
        located = row['trace_status'] == 'Located'
        require(
            bool(row['locator_source']) == bool(row['locator']) == located,
            f'{key} inconsistent locator',
        )
        if located:
            require(row['locator_source'] in row['source_ids'], f'{key} unknown locator source')
        if row['trace_status'] != 'Pending':
            dated(row['checked_on'], end, 'checked_on')
        require(
            row['basis'] == 'Observed' or row['population'] == 'Enrolled',
            f'{key} planned population cannot be an observed outcome',
        )
        # Use the registry as a comparison only for a cited whole-trial total.
        if tid := row['registry_total']:
            require(
                row['population'] == 'Enrolled' and tid in trials and tid in row['source_ids'],
                f'{key} unknown registration for enrollment',
            )
            trial = trials[tid]
            require(
                set(row['study_ids']) <= set(trial['study_ids'])
                and trial['enrollment'] == row['people']
                and (trial['enrollment_type'] == 'ACTUAL') == (row['basis'] == 'Observed'),
                f'{key} enrollment disagrees with registration',
            )
        seen = {key}
        child = row
        while parent := child['parent_claim']:
            require(parent in claims and parent not in seen, f'{key} missing or cyclic parent claim')
            seen.add(parent)
            broader = claims[parent]
            require(
                set(child['study_ids']) <= set(broader['study_ids'])
                and child['basis'] == broader['basis']
                and child['people'] <= broader['people'],
                f'{key} invalid population subset of {parent}',
            )
            child = broader
    # These are reported disjoint partitions, not a general hierarchy of populations.
    for parent, parts in [('C084', ('C085', 'C086')), ('C091', ('C092', 'C093'))]:
        require(
            parent in claims
            and all(k in claims and claims[k]['parent_claim'] == parent for k in parts),
            f'{parent} missing denominator or part',
        )
        require(
            sum(claims[k]['people'] for k in parts) == claims[parent]['people'],
            f'{parent} denominator differs from documented disjoint groups',
        )


def registrations(d, studies, sources, trials):
    linked = set()
    edges = set()
    hosts = {
        'ClinicalTrials.gov': 'clinicaltrials.gov',
        'ISRCTN': 'www.isrctn.com',
        'EudraCT': 'www.clinicaltrialsregister.eu',
        'CTIS': 'euclinicaltrials.eu',
    }
    additional = {(x['database'], x['identifier'], x['source_id']) for x in d['additional']}
    for row in d['registrations']:
        pid, sid = row['polis_id'], row['source_id']
        db, key = row['database'], row['identifier']
        require((pid, sid) not in edges and row['locator'], 'Duplicate registration or missing locator')
        edges.add((pid, sid))
        require(
            row['relationship'] in {'Linked', 'Related', 'Conflict', 'Separate'},
            'Unknown registration role',
        )
        url = urlsplit(sources[sid]['url'])
        require(
            db in hosts and url.hostname == hosts[db] and key and key in (url.path + url.query),
            f'{pid} registration link mismatch',
        )
        if db == 'ClinicalTrials.gov':
            require(key == sid and key in trials, f'{pid} registry number mismatch')
            if row['relationship'] == 'Linked':
                linked.add((pid, key))
        else:
            require((db, key, sid) in additional, f'{pid} registration missing from queue')
    citations = {
        (p, ref)
        for p, row in studies.items()
        for ref in row['source_ids']
        if sources[ref]['type'] == 'Registry'
    }
    require(edges == citations, 'Every cited registration needs a relationship and locator')
    require(
        linked == {(p, key) for key, trial in trials.items() for p in trial['study_ids']},
        'Registry screen and linked registrations disagree',
    )
    for key, trial in trials.items():
        for a, b in combinations(trial['study_ids'], 2):
            require(
                any(
                    x['link_type'] == 'Registration'
                    and key in x['source_ids']
                    and {a, b} <= set(x['study_ids'])
                    and x['locator']
                    for x in d['overlaps']
                ),
                f'{key} shared registration requires an explicit overlap',
            )


def rights(d, releases, end):
    evidence = indexed(d['access'], 'accession')
    require(set(evidence) == set(releases), 'Missing release or unmatched access evidence')
    for key, e in evidence.items():
        r = releases[key]
        controlled(e, 'evidence_type')
        require(e['listed_access'] == r['access'], f'{key} access differs from dated evidence')
        require(
            (e['listed_records'], e['listed_unit']) == (r['records'], r['unit']),
            f'{key} count or unit differs from dated evidence',
        )
        require(
            public_url(e['evidence_url'])
            and public_url(e['terms_url'])
            and e['locator']
            and e['owner_role']
            and e['next_step']
            and e['use_scope'],
            f'{key} incomplete rights review',
        )
        dated(e['as_of'], end, 'as_of')
        for name in ('analysis', 'redistribution'):
            require(e[name] in {'Undetermined', 'Allowed', 'Denied'}, f'{key} invalid {name}')
        decided = any(e[name] != 'Undetermined' for name in ('analysis', 'redistribution'))
        if decided:
            require(
                e['assessor'] and public_url(e['decision_source']), f'{key} missing permission evidence'
            )
            dated(e['decided_on'], end, 'decided_on')
        else:
            require(
                not any(e[n] for n in ('assessor', 'decision_source', 'decided_on')),
                f'{key} permission status missing',
            )
        if r['repository'] in {'EGA', 'dbGaP'}:
            require(r['access'] == 'Managed', f'{key} controlled access needs source review')
        if r['repository'] == 'GEO':
            require(r['unit'] == 'GEO samples', f'{key} inconsistent GEO unit')
        if r['repository'] == 'ArrayExpress' and e['locator'] and 'Sample count' in e['locator']:
            require(r['unit'] == 'repository samples', f'{key} inconsistent BioStudies unit')
    for r in d['collation']:
        a = evidence.get(r['accession'])
        require(a and a['terms_url'] == r['terms_url'], 'Collation and access evidence disagree')
        if r['reuse_status'] == 'Verified':
            require(
                a['analysis'] == 'Allowed' and a['use_scope'] == r['verified_use'],
                'Verified use requires a dated permission decision for that purpose',
            )
    for key, r in indexed(d['requests'], 'request_id').items():
        require(
            r['owner_role']
            and r['channel']
            and r['next_step']
            and r['evidence_note']
            and r['status'] in {'Unsent', 'Deferred', 'Resolved from public evidence'},
            f'{key} incomplete request',
        )


def reference_links(d, studies, sources, papers, end):
    """Check declared links only. Multiple publications may still describe the same study."""
    pmc = {sid for sid, r in sources.items() if urlsplit(r['url']).hostname == 'pmc.ncbi.nlm.nih.gov'}
    aliases = indexed(d['report_aliases'], 'source_id')
    require(set(aliases) == pmc, 'PMC sources and the identifier crosswalk differ')
    for sid, row in aliases.items():
        require(
            row['pmcid']
            and urlsplit(sources[sid]['url']).path.strip('/') == 'articles/' + row['pmcid']
            and row['locator']
            and (row['pmid'] or row['doi']),
            f'{sid} unmatched full-text identifier',
        )
        dated(row['checked_on'], end, 'checked_on')
        if row['pmid'] in papers:
            paper = papers[row['pmid']]
            require(
                row['pmcid'] == paper['pmcid']
                and (not row['doi'] or row['doi'].casefold() == (paper['doi'] or '').casefold()),
                f'{sid} conflicting article aliases',
            )
    for r in d['releases']:
        key = r['accession']
        target = urlsplit(r['url'])
        if r['repository'] != 'Cell Atlas':
            require(
                key.casefold() in (target.path + '?' + target.query).casefold(),
                f'{key} mismatched accession URL',
            )
        if key.startswith('10.'):
            require(
                target.hostname == 'doi.org' and target.path.strip('/').casefold() == key.casefold(),
                f'{key} wrong DOI destination',
            )
        for sid in r['source_ids']:
            source = sources[sid]['url']
            if r['repository'] == 'GEO' and '/geo/query/acc.cgi?acc=' in source:
                require(source == r['url'], f'{key} conflicting GEO design link')
    for table in ('releases', 'counts', 'overlaps', 'requests'):
        for row in d[table]:
            shared = [
                set(row['source_ids']) & set(studies[pid]['source_ids']) for pid in row['study_ids']
            ]
            # Joint reports or follow-up requests may cite a subset of provisional parents.
            condition = all(shared) if table in ('releases', 'overlaps') else any(shared)
            require(condition, f'{table} requires supporting evidence in the linked record')


def validate_evidence(d):
    studies = indexed(d['studies'], 'polis_id')
    sources = indexed(d['sources'], 'source_id')
    papers = indexed(d['bibliography'], 'pmid')
    trials = indexed(d['trials'], 'trial_id')
    releases = indexed(d['releases'], 'accession')
    end = date.fromisoformat(d['snapshot']['reviewed_utc'])
    trial_dates(trials, end)
    reference_links(d, studies, sources, papers, end)
    for source in sources.values():
        controlled(source, 'type')
        require(source['label'], 'Missing source label')
    for sid, row in studies.items():
        controlled(row, 'year_basis', 'subtype', 'modalities', 'specimens', 'scope_check')
        require(row['programme'], f'{sid} missing programme')
        year = row['year']
        require(
            (row['year_basis'] == 'Undated public listing') == (year is None),
            f'{sid} inconsistent year',
        )
        if year is not None:
            require(
                0 < year <= end.year
                or (
                    year > end.year
                    and row['disposition'] == 'Pipeline'
                    and row['year_basis'] == 'Registry start'
                ),
                f'{sid} invalid year',
            )
        if row['year_basis'] == 'Registry start':
            require(
                any(
                    sid in t['study_ids'] and (t['start_date'] or '')[:4] == str(year)
                    for t in trials.values()
                ),
                f'{sid} start year differs from linked registration',
            )
        if row['year_basis'] == 'Publication':
            require(
                any(
                    ref.startswith('PMID')
                    and ref[4:] in papers
                    and papers[ref[4:]]['published'][:4] == str(year)
                    for ref in row['source_ids']
                ),
                f'{sid} publication year differs from bibliography',
            )
        kinds = {sources[ref]['type'] for ref in row['scope_sources']}
        if row['scope_check'] == 'Wild-type wording':
            require('Paper' in kinds, f'{sid} publication scope needs a report')
        if row['scope_check'] == 'Registry wording':
            require(kinds == {'Registry'}, f'{sid} registry scope needs a registration')
    for row in releases.values():
        controlled(row, 'modalities', 'specimens')
    for row in d['requests']:
        controlled(row, 'modalities')
    for row in d['historical']:
        controlled(row, 'decision')
    for key, row in indexed(d['overlaps'], 'overlap_id').items():
        controlled(row, 'link_type')
        require(
            row['locator']
            and row['interpretation']
            and row['relationship']
            and row['assessment'] == 'Pending',
            f'{key} invalid overlap evidence',
        )
    seen = set()
    for row in d['corrections']:
        controlled(row, 'action')
        target = row['target']
        require(
            target in sources or target in releases or set(target.split('|')) <= studies.keys(),
            f'{target} unknown correction target',
        )
        dated(row['checked_on'], end, 'checked_on')
        require(
            row['field'] and row['locator'] and row['finding'] and (target, row['field']) not in seen,
            f'{target} invalid correction',
        )
        seen.add((target, row['field']))
    from audit_notices import KINDS

    notices = set()
    for row in d['notices']:
        key = row['pmid'], row['notice_type'], row['related_pmid']
        require(
            key not in notices
            and key[0] in papers
            and key[1] in KINDS
            and key[2]
            and (key[2].isdecimal() or key[2] in {'Self', 'Unknown'}),
            'Invalid PubMed notice',
        )
        notices.add(key)
    populations(d, end, trials)
    registrations(d, studies, sources, trials)
    rights(d, releases, end)
