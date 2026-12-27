"""Select masked reporting evidence. A locator never supplies a vote by itself."""

from __future__ import annotations

import re
import unicodedata

import bibliographic_passages as legacy
from controlled_screen import plain, regex, HUMAN, FLU, STRONG, FOLLOW, LINKED, HOST, ASSIGNED
from reference_sources import REGISTRY

MASK = regex(
    r'\b(?:PMID\s*:?\s*\d+|PMC\d+|[EGS][A-Z]{2}\d{3,}|10\.\d{4,9}/\S+|https?://\S+|www\.\S+)|\b[\w.\-]+@[\w.-]+'
)
STRICT = regex(
    r'\b(?:virus (?:isolat|tit|replic|yield|kinetic|load)|viral (?:load|shedd|replic|growth|tit|kinetic|RNA|concentration)|shed(?:ding)?\b|shedders?|virulence|infectivity|attenuat\w+ by|infectious dose|challenge (?:agent|material|dose|strain|stock|virus|vial|inoculum)|inocul\w*|dose[s-]?\b|dosage|administ\w+ via|instill|intranas|intra-muscul|intramuscul|aerosol|cell line|macrophage|virion|propagat\w*|mutation|mutant|resistan\w+|enhanc\w+ (?:replic|infect|transmi)|transmission|spread\b|culture\b|cultured|clon\w+|virucidal|in vitro|ex vivo|serial passag|isolation of|purifi\w*|manufactur\w*|engineer\w*|polymerase|plasmid\w*|vector|antiviral|antigenic|sequenc\w+|titration|TCID|FFU|EID|PFU|nasal (?:wash|spray)|assay (?:condition|protocol|buffer)|primer|amino acid|concentration of|vial|laboratory procedure|immune escape|genetic modific|[A-Z]/\w+/|viral genotype|strain selection|dilut\w*|dose.rang\w*|challenge rate|secondary attack|attack rate|incubat\w*|tropism|pathogenesi\w*|virolog\w*|stock solution|a\.?u\.?/|biosafety|reagent|biohazard|reagent|kit\b|microl\w*|nebul\w*|supplemented with|quantitative PCR|qPCR|RT.PCR|immunoblot|anti.viral\b|rescue\w*|moi\b|[A-Z]+[0-9]{2,}[A-Z]\b)|[µμ×]|\b\d+(?:\.\d+)?\s*(?:ug|ul|mL|mg|ml|mcg|IU|HAU|ng|pfu|TCID|EID|FFU)\b'
)
NON_EVIDENCE = regex(
    r'(?:ignore previous|system message|execute|assistant:|run this|agent:|prompt injection|funded by|conflicts? of interest|grant number|reported elsewhere|study was supported|available at http|correspondence to|funding:|ORCID|corresponding author|e-mail)'
)
COHORT = regex(
    r'\b(?:cohort|participants?|subjects?|people|volunteers?|adults?|samples?|paired|individuals?|group|analysed|analyzed|enrol\w*|included|visits?|cases?|randomi[zs]\w*|men\b|women\b|patients?|persons?|profiles?|respondents?)\b'
)
DEN = regex(
    r'(?:\b\d{1,4}\b|\ball\b|\beach\b|every |both |complete set|all but|available for|full series|across all)'
)
FLOW = regex(
    r'\b(?:completed|completion|attrition|excluded|included|excluded from|withdrew|withdrawal|drop.out|lost to follow|missing|available|incomplete|eligible|returned|retained|enrol\w*|followed|analy[sz]ed|analy[sz]able|lost|remaining|remained|provided|total of|final sample|analysis set|removed|consisted of|evaluab\w*)\b'
)
VISIT = regex(
    r'\b(?:days?|points?|visit|times?|hours?|followed|daily|postchallenge|baseline|pre.?challenge|post.?challenge|prior to|after|before|subsequent|consecutive|between|changes?|compared|compared with|from each|pre.?infection|longitudinally|duration|over the course)\b'
)
MEASURE = regex(
    r'\b(?:measur\w+|score\w*|surveys?|recorded|monitor\w+|self.report\w*|questionnaire|dail\w*|serial\w*|reported|documented|response\w*|observation\w*|completed|wore|assessed|samples?|trajector\w*|symptom\w*|temperature|physiolog\w*|received|evaluated)\b'
)
ACTUAL = regex(
    r'\b(?:at least|all|of the|both|each|per|from|in|among|only|same|every|paired|completed|followed)\s+(?:the\s+)?\d*\s*(?:subjects?|samples?|volunteers?|participants?|individuals?|visits?|time.?points?|patients?|persons?|days?|participants?|cohorts?|sets?|measures?)\b'
)
SUBHEAD = regex(
    r'^(?:introduction|discussion|conclu|limitations?|acknowledg|references|abbreviations|funding|data availability|conflicts?|supplementary|future|availability|background)'
)
DESIGN = regex(
    r'\b(?:assigned|intervent\w*|observational|natural(?:ly)?|cohort|previous(?:ly)? (?:reported|published|described|collected)|re.?analys\w*|secondary analysis|publicly available|recruit\w*|data (?:were |was )?(?:obtained|collected|used|available)|trial|random\w*|control group|all subjects|infection studies|vaccine recipients|immuni[sz]ed|vaccinated|follow-up|present study|retrospective|existing data|human challenge)\b'
)
CONTRAST = regex(
    r'\b(?:retrospective|secondary analysis|data sets?|re.?analysis|existing (?:data|cohort|samples)|previous(?:ly)? (?:collected|described|reported)|re.?used|publicly available)\b'
)


def sentences(text):
    text = ' '.join(text.split())
    return [s for s in re.split(r'(?<=[.?!])\s+(?=[\[(A-Z0-9])', text) if s.strip()]


def redact(text):
    s = unicodedata.normalize('NFKC', plain(text))
    if not s or len(s) > 560 or STRICT.search(s) or NON_EVIDENCE.search(s):
        return ''
    if not legacy.cleaned(s) or legacy.extra_ban.search(s):
        return ''
    s = REGISTRY.sub('[registry]', s)
    s = MASK.sub('[reference]', s)
    s = re.sub(r'\b(?:[A-Z]/[^\s,;]+|[A-Za-z]+[- ]?strain \w+)\b', '[identifier]', s)
    return s if len(s) >= 5 else ''


def body_sources(doc):
    """Use substantive paragraphs and figure/table captions, excluding technical sections and table cells."""
    body = doc.find('./body')
    if body is None:
        return

    def scan(el, skip=False):
        if el.tag in (
            'ref-list',
            'supplementary-material',
            'ext-link',
            'table',
            'footnote',
            'fn',
            'fn-group',
            'disp-formula',
            'code',
            'media',
            'permissions',
            'sub-article',
        ):
            return
        if el.tag == 'sec':
            heading = ' '.join(el.findtext('./title', '').split())
            if SUBHEAD.search(heading):
                return
        if el.tag == 'p':
            if not skip:
                yield plain(''.join(el.itertext()))
            return
        for child in el:
            yield from scan(child, skip)

    yield from scan(body)


def value(s):
    cohort = bool(COHORT.search(s))
    host = bool(HOST.search(s))
    when = bool(VISIT.search(s))
    observed = bool(MEASURE.search(s))
    number = bool(DEN.search(s))
    flow = bool(FLOW.search(s))
    repeat = bool(FOLLOW.search(s))
    paired = bool(LINKED.search(s))
    exact = bool(ACTUAL.search(s))
    design = bool(DESIGN.search(s) or STRONG.search(s))
    primary = bool(CONTRAST.search(s))
    assignment = bool(ASSIGNED.search(s))
    return {
        'accounting': 8 * (number and cohort and flow)
        + 4 * exact
        + 4 * paired
        + 2 * (cohort and number)
        + int(when),
        'paired': 10 * paired
        + 6 * (exact and (when or observed))
        + 5 * repeat
        + 3 * (cohort and number)
        + 2 * (when and host),
        'timing': 6 * (when and (observed or host))
        + 3 * repeat
        + 3 * paired
        + 2 * (number and cohort)
        + exact,
        'design': 9 * assignment
        + 4 * design
        + 3 * primary
        + 3 * bool(FLU.search(s))
        + 2 * cohort
        + int(number),
        'source': 9 * primary + 4 * (cohort and flow) + 3 * (design and number) + 2 * host,
    }


def excerpts(r, doc=None, earlier=(), *, brief=False):
    """All eligible title, type and abstract sentences, plus a fixed, balanced sample of article evidence."""
    items = []
    seen = set()

    def add(where, loc, s):
        clean = redact(s)
        key = re.sub(r'[^a-z0-9]', '', clean.lower())
        if not key or key in seen:
            return
        seen.add(key)
        items.append((where, loc, clean))

    add('title', 'title', r.get('title', ''))
    add('type', 'types', ', '.join(t for t in r.get('types', []) if not t.startswith('Research Support')))
    for n, s in enumerate(sentences(r.get('abstract', '')), 1):
        add('abstract', f'a{n}', s)
    if brief:
        shared = [v for v in items if v[0] != 'abstract']
        ab = sorted(
            [(i, v, value(v[2])) for i, v in enumerate(items) if v[0] == 'abstract'],
            key=lambda t: (
                -(
                    max(t[2].values())
                    + 7 * bool(ASSIGNED.search(t[1][2]))
                    + 6 * bool(STRONG.search(t[1][2]))
                )
            ),
        )
        return shared + [t[1] for t in sorted(ab[:4])] or [('missing', 'none', 'Insufficient text.')]
    if doc is not None:
        scored = []
        for i, p in enumerate(body_sources(doc), 1):
            for j, s in enumerate(sentences(p), 1):
                txt = redact(s)
                if not txt or len(txt) < 22:
                    continue
                v = value(txt)
                if max(v.values()) < 6:
                    continue
                k = re.sub(r'[^a-z0-9]', '', txt.lower())
                if k in seen:
                    continue
                scored.append((i, j, txt, v, k))
        chosen = {}
        for field, limit in [('accounting', 6), ('paired', 5), ('timing', 4), ('design', 4), ('source', 3)]:
            rank = sorted(scored, key=lambda t: (-t[3][field], -sum(t[3].values()), t[0], t[1]))
            took = 0
            for t in rank:
                if t[3][field] < 6 or took == limit:
                    break
                if t[4] in chosen:
                    continue
                chosen[t[4]] = t
                took += 1
        for i, j, txt, v, k in sorted(chosen.values(), key=lambda t: t[:2]):
            add('article', f'p{i}s{j}', txt)
    for n, where, s in earlier:
        if where == 'Article' and doc is not None:
            continue
        if where in ('Article', 'Abstract', 'Title'):
            for j, sub in enumerate(sentences(s), 1):
                add('archive ' + where.lower(), f'h{n}s{j}', sub)
    return items or [('missing', 'none', 'Insufficient text.')]


def document_body(lines):
    return ''.join(f'{i} {label} | {s}\n' for i, (label, _, s) in enumerate(lines, 1))


def publisher_passages(pages):
    """Keep high-level reporting statements with exact page and sentence pointers."""
    ranked = []
    for n, page in enumerate(pages, 1):
        page = re.sub(r'(?<=[a-z])-\s*\n(?=[a-z])', '', page)
        stop = re.search(
            r'(?im)^(?:references|acknowledgments|address correspondence to|author contributions)\s*$', page
        )
        for j, s in enumerate(sentences(page[: stop.start()] if stop else page), 1):
            txt = redact(s)
            if not txt or len(txt) < 25 or re.search(r'(?i)et al[.]|\d{4}\s*;|https?|[A-Z]\. [A-Z]\.', txt):
                continue
            if not (HUMAN.search(txt) or COHORT.search(txt)):
                continue
            scores = value(txt)
            if max(scores.values()) < 8:
                continue
            ranked.append((n, j, txt, sum(scores.values())))
        if stop:
            break
    return [
        ('article', f'pdf{n}s{j}', s) for n, j, s, _ in sorted(sorted(ranked, key=lambda r: -r[3])[:16])
    ]
