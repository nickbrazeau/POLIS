"""Restrict reading packets to report-level evidence. This module produces no ratings."""

from __future__ import annotations

import re

from controlled_material import ACTUAL, COHORT, DESIGN, FLOW, MEASURE, VISIT, redact, sentences

# Exclude individual identifiers, observation-level rows and technical sections.
SKIP = {
    'ref-list',
    'supplementary-material',
    'table',
    'table-wrap-foot',
    'fn-group',
    'media',
    'code',
    'sub-article',
    'disp-formula',
    'permissions',
    'ext-link',
}
SKIP_HEAD = re.compile(
    r'^(?:introduction|background|references?|abbreviations?|data availability|literature|acknowledg|funding|author|conflicts?|supplement|abbreviations?)',
    re.I,
)
SENSITIVE = re.compile(
    r'\b(?:volunteer|patient|individual|participant|subject|donor)s?\s*(?:numbers?\s*)?#?\s*(?:\d{2,}|[A-Z]\d+)\b'
    r'|(?:\b(?:blow (?:their|the)|nasopharyngeal swabs?|lavage|exhaled|per minute|respiratory particles|air sampler|virus was (?:recovered|isolated)|live (?:homologous|attenuated|virus)|ferrets?|replication|treat(?:ment)? regimen|following regimen|serum antibody against challenge|formula(?:ted|tion)|taken in |from nares|volunteers? given|chromatography|thermometers? were|treatment schedule|injected|calibrat|administration of|purific|MRC-\d|sample processing|tissue collection|clustering algorithm|phosphate|fractionat|received (?:HEX17|placebo) once daily|quantile normalization|centrifug|reagents?|chromatograph|genotyp|laboratory protocol|oligonucleotid|plating|dangerous|variant|reagent|algorithm code|extracti|plasma isolation|biosafety|specimen processing|gating strateg|stimulation protocol|supplemented|euthan|mouse|mice|stored at|productive infection|virus was recovered|viral level|virus level|detectable virus|placebo (?:formula|preparation)|challenge protocol|vaccination regimen|gene locus|mutation)|\b\d+\s*°|@|[<>{}])',
    re.I,
)
LOSS = re.compile(
    r'\b(?:available|complete|retain|follow.?up|retention|select|discard|omitt|remov|valid|lost|lack|missing|unavailable|quality control|lack|failure|error|exclu|incomplet|drop.?out|decline|discontinu|withdraw|withdrew|withheld|imput|non.wear|bias|limitation|uncerta|diar|adher|attrit|outlier|set to|re.?cod|sub.?set|equivocal|co.infect|restrict|post.hoc|sensitivity analys)',
    re.I,
)
STATS = re.compile(
    r'\b(?:statisti|regress|ANOVA|generalized|matched|independen|dependenc|power|sample size|random|multipl|compari|false discovery|permutation|variance|significan.{0,8}threshold|normaliz|adjust|Bonferro|Wilcoxon|t.test|pair|within.subject|longitudinal|multiple.test|multiplicity|repeated.measur|two.sided|linear|grouped|correlat|estimate|models?|unpaired|FDR|confidence interval|outcome|end.?point|pre.?specif|a priori|explorator|calculate|mixed.effect|training|validation|measurement error|hypothes|primary aim|objective|aim of|purpose of|intent.to|per.protocol|power|alpha|blin|masking|conceal)',
    re.I,
)
COUNT = re.compile(
    r'(?i)\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|\d+|each|all|both|every)\b'
)


def tidy(t):
    clean = redact(t)
    return clean if clean and not SENSITIVE.search(clean) and len(clean) >= 19 else ''


def selected(t):
    return bool(
        LOSS.search(t)
        or STATS.search(t)
        or FLOW.search(t)
        or DESIGN.search(t)
        or ACTUAL.search(t)
        or ((COHORT.search(t) or MEASURE.search(t)) and (COUNT.search(t) or VISIT.search(t)))
    )


def jats(doc):
    """Count all body paragraphs in document order (including skipped paragraphs)."""
    body = doc.find('body')
    if body is None:
        return
    parents = {c: p for p in body.iter() for c in p}
    for i, p in enumerate(body.iter('p'), 1):
        ancestors = []
        elem = p
        while elem in parents:
            elem = parents[elem]
            ancestors.append(elem)
        if any(
            e.tag in SKIP or (e.tag == 'sec' and SKIP_HEAD.search(e.findtext('title', '').strip()))
            for e in ancestors
        ):
            continue
        label = next((e.findtext('label', '') for e in ancestors if e.tag in ('fig', 'table-wrap')), '')
        group = next((e.findtext('title', '') for e in reversed(ancestors) if e.tag == 'sec'), '')
        section = label if re.match(r'^(?:table|fig)', label, re.I) else group
        section = ' '.join(section.split())[:50]
        if not re.fullmatch(
            r'(?i)(?:fig(?:ure)?\.?\s?\w{1,5}\.?|table\s?\w{1,5}\.?|results|discussion|methods|patients and methods|methodology|limitations|materials and methods|subjects and methods|conclusions?|study design|methods and materials|statistical analysis)',
            section,
        ):
            section = 'Body'
        for n, raw in enumerate(sentences(''.join(p.itertext())), 1):
            t = tidy(raw)
            if t and selected(t):
                yield ('Article', f'{section}, p{i}s{n}', t)


def pdf(pages):
    for i, page in enumerate(pages, 1):
        text = re.split(r'(?i)\b(?:REFERENCES|LITERATURE CITED)\b', page)[0]
        for n, raw in enumerate(sentences(text), 1):
            t = tidy(raw)
            if (
                t
                and selected(t)
                and not re.search(
                    r'\b(?:doi|published|vol\.|copyright|http|downloaded|reprint|press|university)\b',
                    t,
                    re.I,
                )
            ):
                yield ('PDF', f'PDF page {i}, s{n}', t)


def compact(rows):
    seen = set()
    for kind, locator, t in rows:
        key = re.sub('[^a-z0-9]', '', t.lower())
        if key in seen:
            continue
        seen.add(key)
        yield kind, locator, t
