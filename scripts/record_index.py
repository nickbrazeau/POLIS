"""Assign stable evidence-record IDs without converting a study mention into an inferred participant link."""

import argparse
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
import re

import ai_screen
from audit_citations import live
from catalog import DATA, catalog, indexed, require
from materials import private, read_cache
import review_results as review
from publication_status import FIELDS as PUBLICATION
from screening import as_csv, candidates, record_key
from vaccine_links import CITATIONS

CITATION = (*review.KEY, 'short_title', 'journal', 'published', 'doi', 'pmcid', 'captured_utc')
MAPPING = (*review.KEY, 'study_ids', 'relationship', 'locator')
CONTEXT = (
    'id_scope', 'linked_registrations', 'registration_check', 'shared_registrations',
    'analysis_claims', 'count_warning',
)
CONFLICT = 'registration conflict'
OUT = (
    *review.RESULT, *CITATION[2:-1], 'study_ids', 'relationship', 'locator', 'related_ids',
    'archived_extraction', 'eligibility_check', 'retained_fields',
    'confirmation', 'confirmation_reasons', 'confirmed_fields',
    'citation_only_ids', 'report_only_refs', 'count_note', 'cites_publications', 'cited_by_sources',
    'received_check', 'repeated_check', 'group_check', 'number_scope',
    *CONTEXT,
    *PUBLICATION,
)
INDEX = (
    'polis_id',
    'type',
    'name',
    'url',
    'source_records',
    'included',
    'unclear',
    'unavailable',
    'excluded',
    'status',
)
FOCUS = {'34174187': 'P0101', '36496417': 'P0102'}
ALIASES = DATA / 'review/history/2026-12-23.1/pubmed-aliases.csv'
LINKED = 'existing catalog link'
FOCUSED = 'shortlist source group'
ADDED = 'individual record'
NONE = 'no direct link'
CITATION_ONLY = 'citation only'
EDGES = ('database', 'identifier', 'url', 'relation', 'pmid', 'report_url', 'source_ids', 'report_ids', 'checked_on')
# These totals cover several study groups and cannot supply a single-pathway or single-trial count.
MIXED = {
    '231094': 'P0092 has two groups. C072 and C106 describe different exposures. No common denominator.',
    '34174187': 'The paper combines two trials. Its totals cannot be attributed to the P0101 group.',
}


def citation_rows(d, cache, fetch=live):
    """Retain the public citation and up to 21 title words. Never publish a summary or private source text."""
    keys = sorted(record_key(r) for r in d['title_screen'] if r['result'] == 'advance')
    ids = [k for db, k in keys if db == 'PubMed']
    ref = indexed(list(fetch(ids)), 'pmid')
    require(set(ref) == set(ids), 'Missing or repeated PubMed citation')
    when = datetime.now(timezone.utc).isoformat(timespec='seconds')
    for db, identity in keys:
        p = ref[identity] if db == 'PubMed' else {}
        source = cache[db, identity]
        title = (p.get('short_title') or source['title']).split()
        short = ' '.join(title[:21]) + ('…' if len(title) > 21 else '')
        yield dict(
            database=db,
            identifier=identity,
            short_title=short,
            **{f: p.get(f) or '' for f in CITATION[3:7]},
            captured_utc=when if p else source['retrieved_utc'],
        )


def read_citations(folder, keys, as_of):
    rows = review.read(folder / 'citations.csv', CITATION)
    refs = {record_key(r): r for r in rows}
    require(len(refs) == len(rows) and refs.keys() == keys, 'Citation set differs from reviewed records')
    identifiers = indexed(review.read(ALIASES, ('pmid', 'doi', 'pmcid')), 'pmid')
    for (db, key), r in refs.items():
        stamp = datetime.fromisoformat(r['captured_utc'].replace('Z', '+00:00'))
        require(
            stamp.tzinfo == timezone.utc and stamp.date() <= as_of and len(r['short_title'].split()) <= 21,
            f'Invalid citation length or time for {key}',
        )
        if db == 'PubMed':
            require(key in identifiers and r['published'], f'Unknown PMID {key}')
            for f in ('doi', 'pmcid'):
                require(
                    not r[f] or r[f].lower() in review.split(identifiers[key][f].lower()),
                    f'{key} changed {f} identifier requires review',
                )
        else:
            require(not any(r[f] for f in CITATION[3:7]), f'Misplaced PubMed fields on {key}')
    return refs


def direct_links(d):
    """Preserve a provisional or disputed citation as such, even when a source is also named elsewhere."""
    links = defaultdict(lambda: defaultdict(set))
    for key, ids in ai_screen.linked_studies(d).items():
        for pid in ids:
            links[key][pid].add('catalog citation')
    by_source = defaultdict(set)
    for row in d['studies']:
        for source in row['source_ids']:
            by_source[source].add(row['polis_id'])
    additional = defaultdict(set)
    for row in d['additional']:
        additional[row['source_id']].add(record_key(row))
    for r in d['related_reports'] + d['historical']:
        source = r['source_id']
        keys = set(additional.get(source, ()))
        if source.startswith('PMID'):
            keys.add(('PubMed', source[4:]))
        for key in keys:
            for pid in r['study_ids']:
                links[key][pid].add(r.get('decision') or 'related report')
    for r in d['report_aliases']:
        for pid in by_source[r['source_id']]:
            links['PubMed', r['pmid']][pid].add('citation alias')
    for r in d['registrations']:
        links[record_key(r)][r['polis_id']].add('registration ' + r['relationship'].lower())
    return links


def direct(d):
    return {key: sorted(links) for key, links in direct_links(d).items()}


def describe(links):
    return '. '.join(pid + ' ' + ', '.join(sorted(links[pid])) for pid in sorted(links)) + '.'


def shortlisted(d):
    """Only the named resource group in each paper. One report also covers a second trial."""
    groups = {}
    for r in d['shortlist']:
        pmid = r['pmid']
        if pmid not in FOCUS:
            continue
        require(r['trial'] and r['accession'] and r['locator'], f'Missing focused link for PMID {pmid}')
        for key in [('PubMed', pmid), ('ClinicalTrials.gov', r['trial']), ('GEO DataSets', r['accession'])]:
            require(key not in groups, f'Duplicate shortlisted record {key}')
            groups[key] = ([FOCUS[pmid]], f'PMID {pmid}. ' + r['locator'])
    require(len(groups) == 3 * len(FOCUS), 'Incomplete focused inventory')
    return groups


def assignments(d, rows):
    """Allocate once for this frozen review. Do not renumber a prior release on future updates."""
    mapped = direct_links(d)
    groups = shortlisted(d)
    index = {record_key(r): r for r in rows}
    require(
        len(index) == len(rows) and groups.keys() <= index.keys() and not groups.keys() & mapped.keys(),
        'Unresolved or repeated shortlist record',
    )
    reserved = {r['polis_id'] for r in d['studies']} | set(FOCUS.values())
    i = 103
    for key, r in sorted(index.items()):
        ids, kind, where = [], NONE, ''
        if key in mapped:
            ids, kind, where = (
                sorted(mapped[key]),
                LINKED,
                describe(mapped[key]),
            )
        elif key in groups:
            ids, where = groups[key]
            kind = FOCUSED
        elif r['outcome'] == 'include':
            pid = f'P{i:04d}'
            require(pid not in reserved and i <= 9999, 'Conflicting evidence ID')
            i += 1
            ids, kind, where = (
                [pid],
                ADDED,
                'One database record. Study identity and related reports require separate checking.',
            )
        yield dict(
            database=key[0], identifier=key[1], study_ids='|'.join(ids), relationship=kind, locator=where
        )


def apply_boundaries(row, restricted, focus):
    """Separate counterevidence, report-only identifiers and totals covering different groups."""
    key = record_key(row)
    cited = review.split(row['study_ids'])
    excluded = sorted(pid for pid in cited if (key, pid) in restricted)
    row['study_ids'] = [pid for pid in cited if pid not in excluded]
    row['citation_only_ids'] = excluded
    if excluded and not row['study_ids']:
        require(row['outcome'] != 'include', 'Included reference needs its own stable record address')
        row['relationship'] = CITATION_ONLY
    row['count_note'] = ''
    row['report_only_refs'] = []
    row['cites_publications'] = []
    row['cited_by_sources'] = []
    if row['active'] != 'yes' or row['outcome'] != 'include':
        return
    db, identifier = key
    if db == 'PubMed' and identifier in MIXED:
        row['exposed'] = row['measured'] = ''
        row['count_note'] = MIXED[identifier]
    # Keep references to other trials in a multi-trial paper at report level. Also avoid
    # propagating a contested attribution via another paper citing that registration.
    for field in ('registrations', 'accessions'):
        used = []
        for token in review.split(row[field]):
            disputed = any(token == target[1] and pid in row['study_ids'] for target, pid in restricted)
            additional = db == 'PubMed' and identifier in focus and token not in focus[identifier]
            if disputed or additional:
                row['report_only_refs'].append(token)
            else:
                used.append(token)
        row[field] = '|'.join(used)


def publication_links(d, rows):
    """The linked publication is a directed bibliographic reference, never a shared-study vote."""
    by_key = {record_key(r): r for r in rows}
    queue = candidates(d)
    edges = []
    for r in d['vaccine_links']:
        key = record_key(r)
        for field, label in CITATIONS.items():
            for pmid in r[field]:
                paper = ('PubMed', pmid)
                require(key in queue and paper in queue, 'Publication link outside source frame')
                left, right = by_key.get(key, {}), by_key.get(paper, {})
                edges.append(dict(database=key[0], identifier=key[1], url=queue[key]['url'],
                                  relation=label, pmid=pmid, report_url=queue[paper]['url'],
                                  source_ids=left.get('study_ids', []), report_ids=right.get('study_ids', []),
                                  checked_on=r['checked_on']))
    return edges


def attach_citations(d, rows):
    by_key = {record_key(r): r for r in rows}
    outgoing, incoming = defaultdict(set), defaultdict(set)
    for edge in publication_links(d, rows):
        key = record_key(edge)
        paper = ('PubMed', edge['pmid'])
        outgoing[key].add(edge['pmid'])
        incoming[paper].add(key[1])
    for k, r in by_key.items():
        r['cites_publications'] = sorted(outgoing[k])
        r['cited_by_sources'] = sorted(incoming[k])


def registration_ids(row):
    ids = set(review.split(row['registrations']))
    if row['database'] in ('ClinicalTrials.gov', 'EudraCT', 'CTIS', 'ISRCTN'):
        ids.add(row['identifier'])
    return ids


def count_context(d, rows):
    """Report links and typed populations qualify the meaning of a reproduced number."""
    curated = defaultdict(set)
    for r in d['registrations']:
        if r['relationship'] == 'Linked':
            curated[r['polis_id']].add(r['identifier'])
    for r in d['shortlist']:
        if r['pmid'] in FOCUS and r['trial']:
            curated[FOCUS[r['pmid']]].add(r['trial'])
    links = defaultdict(set)
    for r in rows:
        if r['active'] == 'yes' and r['outcome'] == 'include':
            for token in registration_ids(r):
                links[token].add(record_key(r))
    claims = defaultdict(list)
    for r in d['counts']:
        if r['basis'] == 'Observed' and len(r['study_ids']) == 1:
            claims[r['study_ids'][0]].append(r)
    for r in rows:
        ids = r['study_ids']
        reported = registration_ids(r)
        linked = set().union(*(curated[i] for i in ids))
        shared = sorted(t for t in reported if links[t] - {record_key(r)})
        flag = link_status(reported, linked)
        provisional = r['relationship'] == ADDED
        r['id_scope'] = ('provisional record' if provisional else 'multiple links' if len(ids)>1 else
                         'report group' if r['relationship']==FOCUSED else 'catalog link' if ids else 'unlinked')
        r['linked_registrations'] = sorted(linked)
        r['registration_check'] = flag
        r['shared_registrations'] = shared
        r['analysis_claims'] = []
        if len(ids) == 1 and r.get('exposed'):
            same = [x for x in claims[ids[0]] if str(x['people']) == r['exposed']]
            kind = 'Vaccinated' if r['pathway']=='vaccine' else 'Challenged'
            if not any(x['population'] == kind for x in same):
                r['analysis_claims'] = sorted(x['claim_id'] for x in same if x['population']=='Analyzed')
        notes = []
        if flag == CONFLICT:
            notes.append('Reported registration differs from the linked register. Counts withheld.')
        if r['analysis_claims']:
            notes.append('Receipt withheld. The same number describes an analysis subset in '
                         + ', '.join(r['analysis_claims']) + '.')
        if provisional:
            notes.append('Provisional ID for this record only.')
        if shared:
            notes.append('Other included records cite ' + ', '.join(shared) + '. Check for overlap.')
        r['count_warning'] = ' '.join(notes)


def link_status(reported, linked):
    if not reported or not linked:
        return 'reported only' if reported else 'catalog only' if linked else 'no registration'
    if not reported & linked:
        return CONFLICT
    return 'listed' if reported <= linked else 'partial match'


def released(d, rows, folder=review.FOLDER):
    """Historical link membership stays explicit. Only active evidence supports current connections."""
    keys = {record_key(r) for r in rows}
    refs = read_citations(folder, keys, date.fromisoformat(d['snapshot']['reviewed_utc']))
    mapping = review.read(folder / 'records.csv', MAPPING)
    require(mapping == list(assignments(d, rows)), 'Record links differ from the frozen assignments')
    links = {record_key(r): r for r in mapping}
    restricted = {(record_key(r), r['polis_id']) for r in d['registrations']
                  if r['relationship'] in ('Separate', 'Conflict', 'Related')}
    focus = {r['pmid']: {r['trial'], r['accession']} for r in d['shortlist'] if r['pmid'] in FOCUS}
    candidates = defaultdict(set)
    result = []
    for row in rows:
        k = record_key(row)
        r = {**row, **review.subset(refs[k], CITATION[2:-1]), **review.subset(links[k], MAPPING[2:])}
        apply_boundaries(r, restricted, focus)
        if r['active'] == 'yes' and r['outcome'] == 'include':
            for item in tokens(r):
                candidates[item].update(r['study_ids'])
        result.append(r)
    for r in result:
        other = set()
        if r['active'] == 'yes' and r['outcome'] == 'include':
            for item in tokens(r):
                other.update(candidates[item])
        r['related_ids'] = sorted(other - set(r['study_ids']))
    attach_citations(d, result)
    count_context(d, result)
    return result


def tokens(row):
    """Candidate report connections only. Never claim a participant merge or transitive membership."""
    yield from review.split(row['registrations'])
    yield from review.split(row['accessions'])
    if row['database'] in (
        'ClinicalTrials.gov',
        'GEO DataSets',
        'BioProject',
        'ArrayExpress',
        'EudraCT',
        'ISRCTN',
        'CTIS',
        'DOI',
        'DataCite',
        'PRIDE',
        'EGA',
    ):
        yield row['identifier']


def inventory(d, rows):
    initial = {s['polis_id']: s for s in d['studies']}
    papers = {pid: pmid for pmid, pid in FOCUS.items()}
    groups = defaultdict(list)
    for row in rows:
        for pid in row['study_ids']:
            groups[pid].append(row)
    listed = {r['pmid']: r for r in d['shortlist']}
    out = []
    for pid in sorted(set(initial) | groups.keys()):
        members = groups[pid]
        active = [r for r in members if r['active'] == 'yes']
        if pid in initial:
            name = initial[pid]['name']
            category = 'catalog entry'
            url = 'evidence.md#' + pid
        elif pid in papers:
            pmid = papers[pid]
            name = listed[pmid]['name']
            category = FOCUSED
            url = 'https://pubmed.ncbi.nlm.nih.gov/' + pmid + '/'
            require(
                len(members) == 3
                and {r['database'] for r in members} == {'GEO DataSets', 'ClinicalTrials.gov', 'PubMed'},
                f'Incomplete focused sources for {pid}',
            )
        else:
            require(
                len(members) == 1 and members[0]['relationship'] == ADDED and re.fullmatch(r'P[0-9]{4}', pid),
                f'Unexpected group {pid}',
            )
            ref = members[0]
            category = ADDED
            name = ref['short_title'] or ref['database'] + ' ' + ref['identifier']
            url = ref['url']
        status = (
            'no advanced link' if not members else 'changed' if len(active) != len(members) else 'current'
        )
        out.append(
            dict(
                zip(
                    INDEX,
                    (
                        pid,
                        category,
                        name,
                        url,
                        len(members),
                        *[
                            sum(r['outcome'] == x for r in active)
                            for x in ('include', 'unclear', 'unavailable', 'exclude')
                        ],
                        status,
                    ),
                )
            )
        )
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, help='Private staged output of collect_reviews.py')
    parser.add_argument('material', type=Path, help='Frozen private title and summary export')
    args = parser.parse_args()
    folder = private(args.folder)
    d = catalog()
    original = {**d, 'snapshot': {**d['snapshot'], 'version': d['snapshot']['search_version']}}
    cache = read_cache(args.material, original)
    reviewed = review.read(folder / 'assessments.csv', review.RESULT)
    require(
        {record_key(r) for r in reviewed}
        == {record_key(r) for r in d['title_screen'] if r['result'] == 'advance'},
        'Partial assessment stage',
    )
    refs = list(citation_rows(d, cache))
    ids = list(assignments(d, reviewed))
    for name, header, data in [('citations.csv', CITATION, refs), ('records.csv', MAPPING, ids)]:
        with (folder / name).open('x', encoding='utf-8', newline='') as f:
            f.write(as_csv(header, data))
    print('Validated', len(released(d, reviewed, folder)), 'record links and citations.')


if __name__ == '__main__':
    main()
