"""Identity and sampling rules for the external bibliography check.

Process public bibliographic metadata locally. Do not include bibliographic text in the
public ledgers. Only explicitly identified publications and trials can create a link.
"""

from collections import defaultdict
from datetime import date
from hashlib import sha256
import json
import re

from benchmark import era, identifiers
from catalog import require
from materials import pubmed_items

FIRST_REGISTRY = re.compile(
    r'\b(?:NCT\d{8}|ISRCTN\d{8}|ACTRN\d{14}|UMIN\d{9}|DRKS\d{8}|CHICTR[A-Z-]{0,6}\d{8,14})\b'
)
EUROPEAN = re.compile(r'\b(?:19|20)[0-9]{2}-[0-9]{6}-[0-9]{2}(?:-[0-9]{2})?\b')
REGISTRY = re.compile(FIRST_REGISTRY.pattern + '|' + EUROPEAN.pattern)


def pubmed_record(entry, *, original_fields=False):
    """Read this publication only. References in PubmedData also have ArticleIdList nodes."""
    section, article = {
        'PubmedArticle': ('PubmedData', 'MedlineCitation/Article'),
        'PubmedBookArticle': ('PubmedBookData', 'BookDocument'),
    }[entry.tag]
    ids = entry.findall(section + '/ArticleIdList/ArticleId')
    aliases = {
        k: sorted({v.text.strip().lower() for v in ids if v.get('IdType') == k and v.text})
        for k in ('doi', 'pmc')
    }
    pmid, title, abstract = next(pubmed_items([entry]))
    issue = entry.find(article + '/Journal/JournalIssue/PubDate')
    year = ''
    if issue is not None:
        year = issue.findtext('Year') or issue.findtext('MedlineDate', '')[:4]
    stamp = entry.find(section + '/History/PubMedPubDate[@PubStatus="pubmed"]')
    indexed = ''
    if stamp is not None:
        parts = [stamp.findtext(key) for key in ('Year', 'Month', 'Day')]
        if all(parts):
            indexed = date(*map(int, parts)).isoformat()
    registry = ' '.join(
        [
            title,
            abstract,
            *[
                v.text or ''
                for v in entry.findall(article + '/DataBankList/DataBank/AccessionNumberList/AccessionNumber')
            ],
        ]
    )
    return dict(
        pmid=pmid,
        year=year or entry.findtext(article + '/ArticleDate/Year', ''),
        doi=aliases['doi'],
        registry=sorted(set((FIRST_REGISTRY if original_fields else REGISTRY).findall(registry.upper()))),
        pmc=aliases['pmc'],
        title=title,
        abstract=abstract,
        types=[v.text for v in entry.findall(article + '/PublicationTypeList/PublicationType') if v.text],
        indexed=indexed,
    )


def digest(values):
    return sha256(json.dumps(values, separators=(',', ':')).encode()).hexdigest()


def sampling_keys(
    reports, occurrences, *, frames=('A', 'B'), exclude=frozenset(), salt='POLIS-reference-1', limit=100
):
    """Return every within-frame rank and the union selected before eligibility screening."""
    grouped = defaultdict(set)
    keys = {}
    used = set()
    for code, r in reports.items():
        ids = identifiers(r)
        require(ids and not ids & used, 'Repeated or missing publication identity')
        used.update(ids)
        require(r['year'].isdigit() and 0 < int(r['year']) <= 2026, 'Missing or invalid publication year')
        keys[code] = r['pmid'] or r['doi']
    for occurrence in occurrences:
        code = occurrence['report_id']
        if not code:
            continue
        require(code in reports, 'Unknown publication in selected section')
        frame = occurrence['source_id'][0]
        require(frame in frames, 'Unknown source frame')
        grouped[frame, era(reports[code]['year'])].add(code)
    require(set().union(*grouped.values()) == set(reports), 'Publication lacks an origin')
    require(exclude <= reports.keys() and limit > 0, 'Invalid sampling exclusions or limit')
    ranks = defaultdict(dict)
    for (frame, _), codes in sorted(grouped.items()):
        order = sorted(codes - exclude, key=lambda x: (digest([salt, frame, keys[x]]), x))
        for position, code in enumerate(order, 1):
            ranks[code][frame] = position
    return dict(ranks), {code for code, positions in ranks.items() if min(positions.values()) <= limit}


def families(reports, occurrences, prior, prior_trials, *, grouped_prior=False):
    """Conservative components for exclusion and a descriptive family count.

    Connect exact identifiers, named trial references and explicit source blocks,
    including evidence from unsampled publications. A grouping can over-merge material
    in multi-trial reports. It does not infer independence or participant identity.
    """
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while x != parent[x]:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def link(a, b):
        left, right = sorted((root(a), root(b)))
        parent[right] = left

    def identity(node, r):
        ids = identifiers(r)
        require(ids, 'Publication lacks identifiers')
        for field, value in sorted(ids):
            link(node, (field, value))
        if r.get('registries'):
            reg = r['registries'].split('|')
            require(
                reg == sorted(set(reg)) and all(REGISTRY.fullmatch(x) for x in reg), 'Invalid registry key'
            )
            for trial in reg:
                link(node, ('trial', trial))

    for code, row in reports.items():
        identity(('report', code), row)
    for occ in occurrences:
        block, code = occ['study_block'], occ['report_id']
        if block and code:
            # Trial identifiers carry across sources. Other grouping labels are local.
            group = ('trial', block) if REGISTRY.fullmatch(block) else ('block', occ['source_id'], block)
            link(('report', code), group)
    for i, row in enumerate(prior):
        node = ('earlier', str(i))
        if grouped_prior:
            # Link the full previous components, even when a prior trial has no paper yet.
            require(row['family_id'], 'Missing prior study family')
            link(node, ('prior', row['family_id']))
            if not identifiers(row):
                trial = row['exposure'].removeprefix('Prior linked registration ')
                require(trial != row['exposure'] and REGISTRY.fullmatch(trial), 'Invalid prior registration')
                link(node, ('trial', trial))
                continue
        identity(node, row)
    linked = {root(('trial', t)) for t in prior_trials}
    components = {root(('report', x)) for x in reports}
    components.update(root(('earlier', str(i))) for i in range(len(prior)))
    ordered = {key: f'F{i:04d}' for i, key in enumerate(sorted(components), 1)}
    groups = {k: ordered[root(('report', k))] for k in reports}
    past = [
        dict(
            family_id=ordered[root(('earlier', str(i)))], pmid=r['pmid'], doi=r['doi'], exposure=r['exposure']
        )
        for i, r in enumerate(prior)
    ]
    for trial in sorted(prior_trials):
        group = root(('trial', trial))
        if group in linked & components:
            past.append(
                dict(family_id=ordered[group], pmid='', doi='', exposure='Prior linked registration ' + trial)
            )
    return groups, past
