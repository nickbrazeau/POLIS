"""Check public bibliographic links, version notices and withdrawals. No article text is exported."""

from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
import json
import re
from urllib.parse import parse_qs, urlencode, urlsplit
from xml.etree import ElementTree as ET

import benchmark as b
from catalog import DATA, indexed, require
from recheck_searches import NCBI
import reference_review as ref
from reference_sources import digest as reference_digest, pubmed_record, REGISTRY
from render import GENERATED, table
from screening import as_csv

ROOT = DATA / 'review/history/2026-12-26.20'
EXPANDED = DATA / 'review/history/2026-12-26.22/publication-check'
INLINE = ('pmid', 'relationship', 'position', 'source_sha256', 'response_sha256')
MENTIONS = ('pmid', 'registries', 'response_sha256')
EUROPEAN = re.compile(r'\b(?:19|20)[0-9]{2}-[0-9]{6}-[0-9]{2}(?:-[0-9]{2})?\b')
RECEIPTS = ('captured_utc', 'response_sha256', 'items', 'url')
RELATIONS = ('pmid', 'relationship', 'other_pmid', 'locator', 'response_sha256')
CATEGORIES = ('pmid', 'classification', 'locator', 'response_sha256')
DATES = ('pmid', 'year', 'basis', 'indexed_on', 'response_sha256')
CUTOFF = date(2026, 12, 26)
OBSERVED = 'MedlineCitation/CommentsCorrectionsList'
TYPES = 'MedlineCitation/Article/PublicationTypeList'
METHODS = {
    'UpdateOf',
    'UpdateIn',
    'RepublishedIn',
    'RepublishedFrom',
    'RetractionIn',
    'RetractionOf',
    'ErratumIn',
    'ErratumFor',
    'ExpressionOfConcernIn',
    'ExpressionOfConcernFor',
    'CorrectedandRepublishedIn',
    'CorrectedandRepublishedFrom',
    'PartialRetractionIn',
    'PartialRetractionOf',
}
WARNINGS = {
    'Published Erratum',
    'Retracted Publication',
    'Retracted and Republished Article',
    'Retraction Notice',
    'Retraction of Publication',
    'Expression of Concern',
    'Corrected and Republished Article',
}
SUSPEND = {
    'Retracted and Republished Article',
    'Retracted Publication',
    'RetractionIn',
    'PartialRetractionIn',
    'ExpressionOfConcernIn',
}
NOTICES = {
    'Published Erratum',
    'Retraction Notice',
    'Retraction of Publication',
    'Expression of Concern',
    'RetractionOf',
    'PartialRetractionOf',
    'ErratumFor',
    'ExpressionOfConcernFor',
}
CORRECTED = {
    'ErratumIn',
    'CorrectedandRepublishedIn',
    'CorrectedandRepublishedFrom',
    'Corrected and Republished Article',
}
ENDPOINT = NCBI + 'efetch.fcgi'


def request_url(numbers):
    return (
        ENDPOINT
        + '?'
        + urlencode(dict(db='pubmed', retmode='xml', id=','.join(numbers), tool='polis-public-bibliography'))
    )


def identifiers(url):
    params = parse_qs(urlsplit(url).query)
    numbers = params.get('id', [''])[0].split(',')
    require(
        len(numbers) == len(set(numbers))
        and 0 < len(numbers) <= 55
        and all(re.fullmatch('[1-9][0-9]*', v) for v in numbers)
        and url == request_url(numbers),
        'Invalid publication request',
    )
    return numbers


def selected_digest(r):
    fields = {k: r[k] for k in ('pmid', 'year', 'doi', 'registry', 'indexed', 'title', 'abstract', 'types')}
    return sha256(
        json.dumps(fields, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()
    ).hexdigest()


def notices(entry, record, digest):
    pmid = record['pmid']
    related = []
    for i, r in enumerate(entry.findall(OBSERVED + '/CommentsCorrections'), 1):
        kind = r.get('RefType', '')
        other = r.findtext('PMID', '')
        if kind not in METHODS:
            continue
        if not other:
            # PubMed can give the journal reference with no identifier. Keep its location and
            # a fingerprint, including any editorial note, without reproducing the source text.
            texts = [(r.findtext(key, '') or '').strip() for key in ('RefSource', 'Note')]
            related.append(
                dict(
                    pmid=pmid,
                    relationship=kind,
                    other_pmid='',
                    position=str(i),
                    source_sha256=reference_digest(texts),
                    response_sha256=digest,
                )
            )
        else:
            require(re.fullmatch('[1-9][0-9]*', other) and other != pmid, 'Invalid linked notice PMID')
            related.append(
                dict(pmid=pmid, relationship=kind, other_pmid=other, locator=OBSERVED, response_sha256=digest)
            )
    tags = [
        dict(pmid=pmid, classification=tag, locator=TYPES, response_sha256=digest)
        for tag in record['types']
        if tag in WARNINGS
    ]
    return related, tags


def dates(entry, record, digest):
    """Preserve issue year even when ahead of print or later than the search."""
    year = record['year']
    basis = 'article year'
    if not year and entry.tag == 'PubmedBookArticle':
        year = entry.findtext('BookDocument/Book/PubDate/Year', '') or entry.findtext(
            'BookDocument/ContributionDate/Year', ''
        )
        basis = 'book year'
    if not year:
        basis = 'unreported'
    return dict(
        pmid=record['pmid'], year=year, basis=basis, indexed_on=record['indexed'], response_sha256=digest
    )


def parse(raw, url):
    digest = sha256(raw).hexdigest()
    expected = identifiers(url)
    seen = {}
    for entry in ET.fromstring(raw):
        require(entry.tag in ('PubmedArticle', 'PubmedBookArticle'), 'Unexpected PubMed material')
        rec = pubmed_record(entry)
        # Supplement earlier registry mentions. Leave the locked selection digest untouched.
        path = 'MedlineCitation/Article' if entry.tag == 'PubmedArticle' else 'BookDocument'
        accession_path = path + '/DataBankList/DataBank/AccessionNumberList/AccessionNumber'
        text = ' '.join(
            [rec['title'], rec['abstract'], *[n.text or '' for n in entry.findall(accession_path)]]
        )
        rec['registration_mentions'] = sorted(set(rec['registry']) | set(EUROPEAN.findall(text)))
        key = rec['pmid']
        require(key in expected and key not in seen, 'Unrequested or repeated PMID')
        links, tags = notices(entry, rec, digest)
        seen[key] = (rec, dates(entry, rec, digest), links, tags)
    require(seen.keys() == set(expected), 'Partial publication status response')
    return seen


def status(labels):
    if labels & SUSPEND:
        return 'suspended'
    if labels & NOTICES:
        return 'notice'
    if labels & CORRECTED:
        return 'check correction'
    if labels:
        return 'check version'
    return 'no listed flag'


def group(labels):
    return {k: status(v) for k, v in labels.items()}


def ensure_receipts(rows, expected, latest, earliest=None):
    receipts = {}
    sequence = []
    hashes = set()
    for row in rows:
        digest = row['response_sha256']
        time = ref.read_time(row['captured_utc'])
        ids = identifiers(row['url'])
        require(
            ref.sha(digest)
            and digest not in hashes
            and time <= latest
            and (not earliest or earliest <= time)
            and str(len(ids)) == row['items'],
            'Invalid capture date, size or digest',
        )
        require(not receipts.keys() & set(ids), 'Overlapping publication batches')
        sequence.append(ids)
        hashes.add(digest)
        for x in ids:
            receipts[x] = row
    keys = sorted(expected, key=int)
    require(
        sorted(sequence, key=lambda x: int(x[0])) == [keys[i : i + 55] for i in range(0, len(keys), 55)],
        'Incomplete or rearranged publication requests',
    )
    return receipts


def expanded_records(folder=EXPANDED, receipts=None):
    lock = json.loads((folder / 'verification.json').read_text(encoding='utf-8'))
    require(
        ref.read_time(lock['verified_utc']).date() == CUTOFF
        and lock['files']
        == {
            n: sha256((folder / n).read_bytes()).hexdigest()
            for n in ('unlinked.csv', 'registries.csv', 'main-effects.csv', 'additional-effects.csv')
        },
        'Changed supplemental publication check',
    )
    unlinked = b.rows(folder / 'unlinked.csv', INLINE)
    mentions = indexed(b.rows(folder / 'registries.csv', MENTIONS), 'pmid')
    seen = set()
    for r in unlinked:
        key = (r['pmid'], r['position'])
        require(
            re.fullmatch('[1-9][0-9]*', r['position'])
            and r['relationship'] in METHODS
            and ref.sha(r['source_sha256'])
            and key not in seen,
            'Invalid or repeated notice without PMID',
        )
        seen.add(key)
    extracted = {}
    for k, r in mentions.items():
        values = r['registries'].split('|')
        require(
            values == sorted(set(values))
            and all(REGISTRY.fullmatch(x) or EUROPEAN.fullmatch(x) for x in values),
            'Invalid registration mention',
        )
        extracted[k] = values
    if receipts is not None:
        for r in [*unlinked, *mentions.values()]:
            require(
                r['pmid'] in receipts
                and r['response_sha256'] == receipts[r['pmid']]['response_sha256']
                and ref.read_time(receipts[r['pmid']]['captured_utc']) <= ref.read_time(lock['verified_utc']),
                'Supplemental publication check does not match the original request',
            )
    return unlinked, extracted


def verify(captures, previous, folder=ROOT / 'publication-status', current=ROOT / 'reading-list'):
    log = json.loads((folder / 'capture.json').read_text(encoding='utf-8'))
    clock = ref.read_time(log['checked_utc'])
    require(
        clock.date() == CUTOFF
        and log['files']
        == {
            name: sha256((folder / name).read_bytes()).hexdigest()
            for name in (
                'dates.csv',
                'classifications.csv',
                'previous-responses.csv',
                'previous-relations.csv',
            )
        },
        'Changed publication status inputs',
    )
    old = ensure_receipts(b.rows(folder / 'previous-responses.csv', RECEIPTS), previous, clock)
    require(not (captures.keys() & old.keys()), 'Recounted PMID in earlier and later batches')
    receipts = {**captures, **old}
    years = indexed(b.rows(folder / 'dates.csv', DATES), 'pmid')
    require(years.keys() == receipts.keys(), 'Publication dates have different coverage')
    for k, x in years.items():
        require(
            x['response_sha256'] == receipts[k]['response_sha256']
            and (
                (
                    x['year'].isdecimal()
                    and len(x['year']) == 4
                    and x['basis'] in ('article year', 'book year')
                )
                or (not x['year'] and x['basis'] == 'unreported')
            )
            and date.fromisoformat(x['indexed_on']) <= CUTOFF,
            'Invalid bibliographic year or index date',
        )
    claims = b.rows(folder / 'classifications.csv', CATEGORIES)
    unlinked, mentions = expanded_records(receipts=receipts)
    links = []
    notes = defaultdict(set)
    seen = set()
    for f, source in ((current / 'relations.csv', captures), (folder / 'previous-relations.csv', old)):
        rows = b.rows(f, RELATIONS)
        for x in rows:
            k = x['pmid']
            kind = x['relationship']
            other = x['other_pmid']
            require(
                k in source
                and x['response_sha256'] == source[k]['response_sha256']
                and kind in METHODS
                and x['locator'] == OBSERVED
                and re.fullmatch('[1-9][0-9]*', other)
                and (k, kind, other) not in seen
                and k != other,
                'Unsupported or repeated publication link',
            )
            notes[k].add(kind)
            seen.add((k, kind, other))
        links.extend(rows)
    for x in claims:
        k = x['pmid']
        kind = x['classification']
        require(
            k in receipts
            and x['response_sha256'] == receipts[k]['response_sha256']
            and kind in WARNINGS
            and x['locator'] == TYPES
            and kind not in notes[k],
            'Invalid publication classification',
        )
        notes[k].add(kind)
    for x in unlinked:
        notes[x['pmid']].add(x['relationship'])
    # A notice can be indexed before its reciprocal link appears on the original.
    for x in links:
        if x['other_pmid'] in receipts and x['relationship'].endswith(('Of', 'For')):
            field = x['relationship'].removesuffix('Of').removesuffix('For') + 'In'
            if field in METHODS:
                notes[x['other_pmid']].add(field)
    return dict(
        receipts=receipts,
        dates=years,
        links=links,
        unlinked=unlinked,
        mentions=mentions,
        claims=claims,
        labels=dict(notes),
        status=group(notes),
    )


PUBLIC = (
    'pmid',
    'url',
    'main_stage',
    'main_status',
    'confirmation',
    'study_ids',
    'reference',
    'in_follow_up',
    'status',
    'reasons',
    'recorded_links',
    'unlinked_notices',
    'incoming_notices',
    'publication_types',
    'response_sha256',
)


def flags(d, queue, info, panel, search):
    original = {r['identifier']: r for r in queue if r['database'] == 'PubMed'}
    checked = {r['identifier']: r for r in d['assessments'] if r['database'] == 'PubMed'}
    refs = {v['pmid']: k for k, v in panel['articles'].items() if v['pmid']}
    reasons = defaultdict(list)
    incoming = defaultdict(list)
    unlinked = defaultdict(list)
    classes = defaultdict(list)
    for note in info['links']:
        reasons[note['pmid']].append(note['relationship'] + ' ' + note['other_pmid'])
        if note['relationship'].endswith(('Of', 'For')):
            incoming[note['other_pmid']].append(note['relationship'] + ' ' + note['pmid'])
    for row in info['unlinked']:
        unlinked[row['pmid']].append(row['relationship'] + ' at position ' + row['position'])
    for row in info['claims']:
        classes[row['pmid']].append(row['classification'])
    rows = []
    for key, label in sorted(info['status'].items(), key=lambda x: int(x[0])):
        item = original.get(key, {})
        last = checked.get(key, {})
        rows.append(
            dict(
                pmid=key,
                url='https://pubmed.ncbi.nlm.nih.gov/' + key + '/',
                main_stage=item.get('stage', ''),
                main_status=item.get('status', ''),
                confirmation=last.get('confirmation') or '',
                study_ids=last.get('study_ids', []),
                reference=refs.get(key, ''),
                in_follow_up='yes' if key in search else 'no',
                status=label,
                reasons=sorted(info['labels'][key]),
                recorded_links=sorted(reasons[key]),
                unlinked_notices=unlinked[key],
                incoming_notices=sorted(incoming[key]),
                publication_types=sorted(classes[key]),
                response_sha256=info['receipts'][key]['response_sha256'],
            )
        )
    return rows


def products(d, queue, state):
    info = state['integrity']
    panel = state['reference']
    rows = flags(d, queue, info, panel, state['hits'])
    for entry in d['assessments']:
        if entry['database'] == 'PubMed':
            k = entry['identifier']
            require(
                entry['publication_check'] == info['status'].get(k, 'no listed flag')
                and entry['publication_reasons'] == sorted(info['labels'].get(k, [])),
                'Stale publication alert in assessments',
            )
    tally = Counter(r['status'] for r in rows)
    old = sum(r['status'] == 'suspended' and bool(r['main_stage']) for r in rows)
    retained = [r for r in rows if r['confirmation'] == 'supported']
    misses = {r['pmid'] for r in panel['eligible'] if r['pmid']}
    suspect = {r['pmid'] for r in rows if r['status'] in ('suspended', 'notice')}
    require(
        not suspect & misses and not any(r['pmid'] in suspect for r in retained),
        'Reassess supported records or the frozen test for publication notices',
    )
    report = []
    for flag in ('suspended', 'notice', 'check correction', 'check version'):
        seen = [x for x in rows if x['status'] == flag]
        report.append(
            [
                flag,
                len(seen),
                sum(bool(x['main_stage']) for x in seen),
                sum(x['main_status'] == 'include' for x in seen),
                sum(x['confirmation'] == 'supported' for x in seen),
                sum(x['in_follow_up'] == 'yes' for x in seen),
            ]
        )
    unresolved = [
        r
        for r in rows
        if r['status'] == 'suspended' or (r['main_status'] == 'include' and r['status'] == 'check correction')
    ]
    base = '../data/review/history/2026-12-26.20'
    audit = '../data/review/history/2026-12-26.22/publication-check'
    inline = info['unlinked']
    message = [
        GENERATED + '# Publication notices and versions',
        '[All flagged records](publication-status.csv) · [Main screening history](screening.csv) · [Further reading list](additional-sources.md)',
        f'The 26 December check covered **{len(info["receipts"]):,} unique PubMed records** across the main ledger, identified external citations and follow-up searches. {len(rows)} had a listed notice, publication type or version link. A paper can appear through several routes. References without a PMID are outside this check.',
        table(
            ['Action', 'All', 'Main ledger', 'Originally included', 'Stricter set', 'Follow-up searches'],
            report,
        ),
        f'**Suspend {tally["suspended"]} records from reuse** because of retraction or an expression of concern. {old} were in the main ledger. None is in the [stricter set](confirmation.md) or the eligible [external comparison](reference-coverage.md). Keep all earlier screening decisions visible. An expression of concern warrants review and is distinct from a retraction.',
        'Each record has one action. Suspension takes precedence, followed by a notice record itself, a correction and finally an update or republication. An update can be a distinct issue with the same DOI. The [full export](publication-status.csv) retains individual flags and notice identifiers. A correction alone does not establish which claims changed.',
        f'The first extraction required an identifier on a related record. A separate check of the same source responses recovered '
        f'[{len(inline)} references without a linked PMID]({audit}/unlinked.csv) on {len({r["pmid"] for r in inline})} publications. '
        'They include multiple corrections on one report. The retraction identified this way already had a publication-type warning. '
        'No initial reading or eligibility decision was changed.',
        '## Suspended records and corrections to original inclusions',
        table(
            ['PubMed', 'Reported reason', 'Main decision', 'Later check', 'Address'],
            [
                [
                    f'[{r["pmid"]}]({r["url"]})',
                    ', '.join(r['reasons']),
                    r['main_status'] or 'Outside main ledger',
                    r['confirmation'] or '—',
                    ', '.join(r['study_ids']) or '—',
                ]
                for r in unresolved
            ],
        ),
        *impact_report(d),
        '## Scope of the check',
        f'Read the publication’s own indexed classifications and correction relationships, including explicit links from notices to originals. The check covers {len(info["links"]):,} directional links, {len(inline)} references without linked PMIDs and {len(info["claims"]):,} publication type flags. A missing link is not an assurance of validity. Some notices appear only on a journal website or in another index. A later change requires a new dated check and a review of affected claims.',
        f'[Earlier requests]({base}/publication-status/previous-responses.csv) · [Additional requests]({base}/reading-list/responses.csv) · [Earlier links]({base}/publication-status/previous-relations.csv) · [Additional links]({base}/reading-list/relations.csv) · [Classifications]({base}/publication-status/classifications.csv) · [Years and indexing]({base}/publication-status/dates.csv)',
    ]
    return {
        'catalog/publication-status.csv': as_csv(PUBLIC, rows),
        'catalog/publication-status.md': '\n\n'.join(message) + '\n',
    }


IMPACT = (
    'pmid',
    'notice_pmid',
    'doi',
    'evidence',
    'url',
    'locator',
    'effect',
    'action',
    'checked_on',
    'response_url',
    'response_sha256',
)
FIELDS = ('publication_check', 'publication_reasons', 'notice_pmids', 'notice_effect', 'notice_action')
CLAIM = ('notice_pmid', 'notice_effect', 'notice_action')


def notice_pairs(articles, links, labels, unlinked=()):
    """Allow any number of distinct notices on one paper, including an incoming link only."""
    pairs = {}
    for row in links:
        left, kind, right = row['pmid'], row['relationship'], row['other_pmid']
        if kind.endswith(('Of', 'For')):
            left, right = right, left
            kind = kind.removesuffix('Of').removesuffix('For') + 'In'
        if left in articles and kind in SUSPEND | CORRECTED:
            key = (left, right)
            pairs[key] = pairs.get(key, False) or kind in SUSPEND
    located = {
        (r['pmid'], r['relationship'] in SUSPEND)
        for r in unlinked
        if r['relationship'] in SUSPEND | CORRECTED
    }
    # An indexed publication type can require a hold even without a linked notice.
    for key in articles:
        flag = status(labels.get(key, set()))
        if flag in ('check correction', 'suspended'):
            hold = flag == 'suspended'
            if (key, hold) not in located and not any(
                k == key and decision == hold for (k, _), decision in pairs.items()
            ):
                pairs[key, ''] = hold
    return pairs


def notice_name(r):
    if r['notice_pmid']:
        return 'PMID ' + r['notice_pmid']
    if r.get('position'):
        return 'Notice ' + r['position']
    return 'Indexed status'


def strongest(rows):
    """Keep the most restrictive effect for the compact views and the complete history for audit."""
    order = ['suspend', 'unresolved', 'analysis', 'interpretation', 'editorial', 'administrative']
    grouped = defaultdict(list)
    for r in rows:
        grouped[r['pmid']].append(r)
    result = {}
    for article, group in grouped.items():
        checks = sorted(group, key=lambda r: (order.index(r['effect']), r['notice_pmid']))
        primary = checks[0]
        if len(checks) > 1:
            primary = dict(
                primary,
                action=' '.join(notice_name(r) + ' · ' + r['action'] for r in checks),
            )
        result[article] = primary
    return result


def load_effects(folder, articles, links, labels, unlinked=(), *, supplement=None):
    """The historical decisions stay available even when a notice prevents use."""
    from catalog import public_url

    rows = b.rows(folder / 'impact.csv', IMPACT)
    expected = notice_pairs(articles, links, labels, unlinked)
    keys = {(r['pmid'], r['notice_pmid']) for r in rows}
    require(
        len(rows) == len(keys) and keys == expected.keys(),
        'Unreviewed or repeated inclusion notice',
    )
    # Unlike a linked PMID, a bibliographic locator is unique only within the original record.
    positions = {
        (x['pmid'], x['position']): x
        for x in unlinked
        if x['pmid'] in articles and x['relationship'] in SUSPEND | CORRECTED
    }
    extra = b.rows(supplement, (IMPACT[0], 'position', *IMPACT[2:])) if supplement else []
    keys = {(r['pmid'], r['position']) for r in extra}
    require(
        len(extra) == len(keys) and keys == positions.keys(),
        'Missing or duplicate unlinked notice assessment',
    )
    for r in extra:
        original = positions[r['pmid'], r['position']]
        if r['evidence'] == 'PubMed metadata':
            require(
                original['response_sha256'] == r['response_sha256']
                and r['pmid'] in identifiers(r['response_url']),
                'Unlinked notice source differs',
            )
        r['notice_pmid'] = ''
        rows.append(r)
    for r in rows:
        if r.get('position'):
            hold = positions[r['pmid'], r['position']]['relationship'] in SUSPEND
        else:
            hold = expected[r['pmid'], r['notice_pmid']]
        kind = r['effect']
        evidence = r['evidence']
        require(
            (not r['notice_pmid'] or re.fullmatch('[1-9][0-9]*', r['notice_pmid']))
            and public_url(r['url'])
            and r['action']
            and r['locator']
            and b.identifiers(r)
            and (r['doi'] or evidence == 'PubMed metadata')
            and r['checked_on'] == CUTOFF.isoformat(),
            'Invalid notice source',
        )
        require(
            kind in ('administrative', 'editorial', 'analysis', 'interpretation', 'suspend', 'unresolved')
            and (kind == 'suspend') == hold
            and (kind != 'unresolved' or evidence == 'PubMed metadata')
            and (evidence != 'PubMed metadata' or kind in ('unresolved', 'suspend')),
            'Invalid notice effect',
        )
        require(
            evidence in ('PubMed metadata', 'PubMed Central notice', 'Published notice text'),
            'Invalid notice evidence',
        )
        if evidence == 'Published notice text':
            require(
                not r['response_url'] and not r['response_sha256'], 'Published text needs a journal locator'
            )
        else:
            require(ref.sha(r['response_sha256']) and public_url(r['response_url']), 'Missing notice capture')
    return rows


def attach(d, root):
    """Supply compact article flags to the offline catalog. Check against the full snapshot in products()."""
    folder = root / 'publication-status'
    prior = b.rows(folder / 'previous-relations.csv', RELATIONS)
    labels = defaultdict(set)
    related = defaultdict(set)
    articles = {
        x['identifier'] for x in d['assessments'] if x['database'] == 'PubMed' and x['outcome'] == 'include'
    }
    links = prior + b.rows(root / 'reading-list/relations.csv', RELATIONS)
    for x in links:
        k = x['pmid']
        field = x['relationship']
        labels[k].add(field)
        related[k].add(x['other_pmid'])
        if field.endswith(('Of', 'For')):
            back = field.removesuffix('Of').removesuffix('For') + 'In'
            if back in METHODS:
                labels[x['other_pmid']].add(back)
                related[x['other_pmid']].add(k)
    for x in b.rows(folder / 'classifications.csv', CATEGORIES):
        labels[x['pmid']].add(x['classification'])
    expanded = root.parent / EXPANDED.parent.name / EXPANDED.name
    unlinked, _ = expanded_records(expanded)
    for x in unlinked:
        labels[x['pmid']].add(x['relationship'])
    assessments = load_effects(
        folder, articles, links, labels, unlinked, supplement=expanded / 'main-effects.csv'
    )
    effects = strongest(assessments)
    for row in d['assessments']:
        pmid = row['identifier'] if row['database'] == 'PubMed' else ''
        item = effects.get(pmid, {})
        row.update(
            publication_check=status(labels[pmid]) if pmid else 'outside PubMed check',
            publication_reasons=sorted(labels[pmid]),
            notice_pmids=sorted(related[pmid], key=int),
            notice_effect=item.get('effect', ''),
            notice_action=item.get('action', ''),
        )
        require(
            not (row['publication_check'] == 'suspended' and row['confirmed_fields'] == 'yes'),
            'Suspended work in supported records',
        )
    claims = {x['claim_id']: x['locator_source'] for x in d['counts']}
    warnings = {}
    for row in d['population_checks']:
        key = row['claim_id']
        source = claims[key] or ''
        note = effects.get(source.removeprefix('PMID'), {}) if source.startswith('PMID') else {}
        row.update(
            {
                f: note.get(
                    {'notice_pmid': 'notice_pmid', 'notice_effect': 'effect', 'notice_action': 'action'}[f],
                    '',
                )
                for f in CLAIM
            }
        )
        if note and note['effect'] == 'unresolved':
            warnings[key] = note['action']
    for r in d['reading_list']:
        reasons = list(dict.fromkeys(warnings[k] for k in r['claim_ids'] if k in warnings))
        if reasons:
            r['population_context'] += ' · ' + ' '.join(reasons).rstrip('.')
    d['publication_effects'] = assessments


def impact_report(d):
    rows = d['publication_effects']
    listing = table(
        ['Original', 'Notice', 'Evidence', 'Effect', 'Action'],
        [
            [
                f'[{r["pmid"]}](https://pubmed.ncbi.nlm.nih.gov/{r["pmid"]}/)',
                f'[{notice_name(r)}]({r["url"]})',
                r['evidence'],
                r['effect'],
                r['action'],
            ]
            for r in rows
        ],
    )
    return [
        '## What changed in earlier inclusions',
        f'One AI reviewer checked {len(rows)} notices on {len({r["pmid"] for r in rows})} original inclusions. '
        'The [linked assessments](../data/review/history/2026-12-26.20/publication-status/impact.csv) and '
        '[additional assessments](../data/review/history/2026-12-26.22/publication-check/main-effects.csv) include locators. '
        'A notice number identifies its position within the original record when there is no linked PMID. '
        f'The effect of {sum(r["effect"] == "unresolved" for r in rows)} notices is unresolved. Version updates require separate checking.',
        'C026 and C027 keep the group sizes originally reported for FLU010. Treat both as provisional. The public citation for the correction lacks the text needed to rule out a change to these claims. C028 comes from a separate source. The notice for C045 addresses affiliation only.',
        listing,
    ]
