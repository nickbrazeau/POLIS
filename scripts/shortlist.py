"""Build the focused reading order. A position belongs to one report, never a whole study family."""

from catalog import indexed, require
from screening import consensus, record_key
from sample_sheets import COUNTS

ACTIVE = ('Read first', 'Check linkage', 'Check labels', 'Assigned vaccine')
TRACKS = (*ACTIVE, 'Reserve')
INFECTION = ('Infection challenge', 'Vaccine then infection')
MAX_READS = 50
PER_REPORT = 2 + 1  # Two independent full-evidence readings and, only on disagreement, one adjudication.
FINDINGS = {'Collection', 'Related report', 'Different material', 'Insufficient follow-up', 'Reanalysis'}
FIELDS = (
    'reading_order',
    'track',
    'exposure',
    'name',
    'pmid',
    'study_ids',
    'accession',
    'companion',
    'trial',
    'profile',
    'label_basis',
    'claim_ids',
    'population_context',
    *COUNTS,
    'locator',
    'question',
    'report_url',
    'source_url',
    'companion_url',
    'trial_url',
    'stage',
    'status',
)


def ready(sheet):
    """Preference for well-described, serial data. A smaller or sparser study can still be eligible."""
    return bool(
        sheet
        and not sheet['unlabelled']
        and sheet['reference_plus_two'] >= 10
        and 5 * sheet['reference_plus_two'] >= 4 * sheet['person_labels']
    )


def active_keys(d):
    return [('PubMed', r['pmid']) for r in d['shortlist'] if r['track'] in ACTIVE]


def check_budget(d, votes):
    """Count actual work and reserve the most that each open report could still require."""
    chosen = set(active_keys(d))
    spent = d['snapshot']['other_reads']
    require(type(spent) is int and spent >= 0, 'Count reads absent from the current ledger')
    require(0 < len(chosen) * PER_REPORT <= MAX_READS, 'Reading list exceeds the team budget or is empty')
    require(all(record_key(v) in chosen for v in votes), 'Decision outside the focused reading list')
    remaining = 0
    for key in chosen:
        held = [v for v in votes if record_key(v) == key]
        if consensus(held, key)[0] in ('unreviewed', 'one_review', 'conflict'):
            remaining += PER_REPORT - len(held)
    require(spent + len(votes) + remaining <= MAX_READS, 'Remaining assignments exceed the team budget')
    return remaining


def workload(d):
    """Current assignments and worst remaining cost are separate from exhaustive queue totals."""
    statuses = [r['status'] for r in d['reading_list'] if r['reading_order']]
    return {
        'reports': len(statuses),
        'unassigned': d['review_status']['records'] - len(statuses),
        'independent': 2 * statuses.count('unreviewed') + statuses.count('one_review'),
        'adjudications': statuses.count('conflict'),
        'spent': len(d['decisions']) + d['snapshot']['other_reads'],
        'maximum_remaining': check_budget(d, d['decisions']),
        'limit': MAX_READS,
    }


def check_leads(d, records):
    """Every unlinked record in the challenge profile group needs a traceable, provisional assessment."""
    from ai_screen import known_records

    seen = set()
    known = known_records(d)
    for row in d['challenge_leads']:
        key = record_key(row)
        require(
            key in records
            and key not in known
            and key not in seen
            and row['finding'] in FINDINGS
            and row['locator']
            and row['assessment'],
            f'Invalid unlinked challenge lead {key}',
        )
        seen.add(key)
    counts = d['focus_reading']['counts']
    require(
        len(seen) == counts['groups']['challenge_profile'] - counts['catalog_links']['challenge_profile'],
        'Unlinked challenge records do not reconcile',
    )


def check_open_datasets(d, assigned):
    """No open challenge dataset may drop off the list unseen. A vaccine dataset may wait in reserve."""
    pathway = {r['polis_id']: r['pathway'] for r in d['studies']}
    deposited = {
        pid
        for r in d['releases']
        if r['role'] == 'Dataset' and r['access'] == 'Open'
        for pid in r['study_ids']
    }
    shown = {pid for r in d['shortlist'] for pid in r['study_ids']}
    require(
        {pid for pid in deposited if pathway[pid] in INFECTION} <= assigned,
        'Assign every challenge study with an open primary dataset',
    )
    require(
        {pid for pid in deposited if pathway[pid] == 'Assigned vaccine'} <= shown,
        'Show every vaccine study with an open primary dataset',
    )


def reading_list(d, queue):
    """Validate manual choices and join the corresponding sheet, report, series and live review status."""
    records = {record_key(row): row for row in queue}
    check_leads(d, records)
    studies = indexed(d['studies'], 'polis_id')
    releases = indexed(d['releases'], 'accession')
    sheets = indexed(d['sample_sheets'], 'accession')
    evidence = indexed(d['vaccine_evidence'], 'polis_id')
    claims = indexed(d['counts'], 'claim_id')
    trials = indexed(d['trials'], 'trial_id')
    vaccine = {record_key(row): row for row in d['vaccine_links']}
    indexed(d['shortlist'], 'pmid')
    selected = active_keys(d)
    check_budget(d, d['decisions'])
    tracks = [r['track'] for r in d['shortlist']]
    require(
        set(tracks) <= set(TRACKS) and tracks == sorted(tracks, key=TRACKS.index),
        'Use challenge-first reading order',
    )
    used, assigned, rows = set(), set(), []
    conflicts = {r['polis_id'] for r in d['registrations'] if r['relationship'] == 'Conflict'}
    for row in d['shortlist']:
        pmid, acc, companion, ids = (row[k] for k in ('pmid', 'accession', 'companion', 'study_ids'))
        report = records.get(('PubMed', pmid))
        where = f'Reading list PMID {pmid}'
        track = row['track']
        active = track in ACTIVE
        require(
            report and acc and all(row[k] for k in ('name', 'locator', 'profile', 'question')),
            f'{where} needs a queued report and evidence',
        )
        require(
            acc not in used and (not companion or (acc != companion and companion not in used)),
            f'{where} repeated series',
        )
        used.add(acc)
        if companion:
            require(
                companion in sheets
                and companion in releases
                and set(ids).intersection(releases[companion]['study_ids']),
                f'{where} invalid companion',
            )
            used.add(companion)
        sheet = sheets.get(acc)
        basis = row['label_basis']
        if track == 'Check labels':
            # A study can qualify without a usable public key. Say so rather than count its labels.
            require(
                not sheet and basis in ('Missing', 'Unverified'), f'{where} state why no labels are counted'
            )
        else:
            require(
                sheet and basis == sheet['person'].split()[0].capitalize(),
                f'{where} verify subject label derivation',
            )
            require(track == 'Reserve' or ready(sheet), f'{where} insufficient serial coverage')
        if active:
            require(
                not assigned.intersection(ids) and not (sheet and sheet['changing_arm']),
                f'{where} duplicate study or changing group',
            )
            assigned.update(ids)
        if track in ('Read first', 'Assigned vaccine'):
            registrations = {
                r['identifier']
                for r in d['registrations']
                if r['polis_id'] in ids and r['relationship'] == 'Linked'
            }
            require(
                not sheet['missing_arm']
                and not companion
                and not conflicts.intersection(ids)
                and len(registrations) <= 1,
                f'{where} check group linkage first',
            )
        context = []
        if ids:
            claim_ids = row['claim_ids']
            require(claim_ids and set(claim_ids) <= claims.keys(), f'{where} verify reported populations')
            supported = set()
            for key in claim_ids:
                claim = claims[key]
                require(
                    claim['basis'] == 'Observed'
                    and claim['trace_status'] == 'Located'
                    and set(claim['study_ids']) <= set(ids),
                    f'{where} unrelated or unverified population',
                )
                supported.update(claim['study_ids'])
                context.append(f'{claim["population"]} {claim["people"]} ({key})')
            require(set(ids) == supported, f'{where} incomplete study coverage')
            release = releases.get(acc)
            require(
                release
                and release['study_ids'] == ids
                and 'PMID' + pmid in release['source_ids']
                and release['role'] == 'Dataset'
                and (not active or release['access'] == 'Open'),
                f'{where} check primary release, report and study links',
            )
            url = release['url']
        else:
            entry = vaccine.get(('GEO DataSets', acc))
            require(
                not row['claim_ids']
                and acc not in releases
                and row['trial']
                and entry
                and pmid in entry['geo_pmids'],
                f'{where} unlinked series needs a vaccine report and trial',
            )
            url = records['GEO DataSets', acc]['url']
        trial = row['trial']
        if trial:
            require(
                trial in trials
                and trials[trial]['enrollment_type'] == 'ACTUAL'
                and trials[trial]['enrollment'],
                f'{where} check registry population',
            )
            context.append(f'Registry enrollment {trials[trial]["enrollment"]}')
            registration = vaccine.get(('ClinicalTrials.gov', trial))
            require(
                registration
                and registration['study_type'] == 'INTERVENTIONAL'
                and registration['allocation'] == 'RANDOMIZED'
                and trial in row['locator'],
                f'{where} verify trial assignment and report linkage',
            )
            # The report can name a trial whose registry entry does not cite it back. The reader must know.
            cited = pmid in registration['result_pmids'] + registration['derived_pmids']
            require(
                cited or 'registry does not cite' in row['question'],
                f'{where} flag the missing registry citation',
            )
        if row['exposure'] == 'Challenge':
            require(
                ids
                and not trial
                and track != 'Assigned vaccine'
                and all(studies[k]['pathway'] in INFECTION for k in ids),
                f'{where} controlled infection evidence needed',
            )
        else:
            require(
                row['exposure'] == 'Vaccine'
                and track in ('Assigned vaccine', 'Reserve')
                and all(studies[k]['pathway'] == 'Assigned vaccine' and k in evidence for k in ids),
                f'{where} assigned influenza vaccination evidence needed',
            )
        order = selected.index(('PubMed', pmid)) + 1 if active else None
        rows.append(
            dict(
                **row,
                reading_order=order,
                report_url=report['url'],
                source_url=url,
                population_context=', '.join(context),
                companion_url=releases[companion]['url'] if companion else None,
                trial_url=records['ClinicalTrials.gov', trial]['url'] if trial else None,
                stage=report['stage'],
                status=report['status'],
                **{k: sheet[k] if sheet else None for k in COUNTS},
            )
        )
    require(set(sheets) <= used, 'Orphan sample sheet')
    check_open_datasets(d, assigned)
    return rows
