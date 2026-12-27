"""Supplement the frozen reading with high-level reporting on sample accounting."""

from __future__ import annotations
import re

from controlled_material import (
    body_sources,
    sentences,
    redact,
    FLOW,
    ACTUAL,
    COHORT,
    VISIT,
    MEASURE,
    HOST,
    LINKED,
    CONTRAST,
    DEN,
)

LOSS = re.compile(
    r'\b(?:incomplete|completed?|withdraw\w*|withdrew|miss\w*|exclu\w*|drop.?outs?|available|retained|before and after|follow.?up|loss|lost|all visits|paired|both visits|attrition)\b',
    re.I,
)


def additional(doc, original):
    """Look beyond the shorter original excerpts, keeping the same redaction rules."""
    known = {re.sub(r'[^a-z0-9]', '', s.lower()) for _, _, s in original}
    ranked = []
    if doc is None:
        return []
    for n, p in enumerate(body_sources(doc), 1):
        for j, s in enumerate(sentences(p), 1):
            text = redact(s)
            if not text or len(text) < 22:
                continue
            sig = re.sub(r'[^a-z0-9]', '', text.lower())
            if sig in known:
                continue
            linked = bool(LINKED.search(text) or ACTUAL.search(text))
            missing = bool(LOSS.search(text) or FLOW.search(text))
            count = bool(DEN.search(text))
            group = bool(COHORT.search(text))
            timing = bool(VISIT.search(text))
            observed = bool(MEASURE.search(text) or HOST.search(text))
            source = bool(CONTRAST.search(text))
            if not (
                (group and (linked or missing or count or timing or source))
                or (linked and observed)
                or (missing and (count or timing))
                or (timing and observed and count)
            ):
                continue
            weight = 8 * linked + 6 * missing + 5 * group + 4 * source + 3 * count + 2 * timing + observed
            ranked.append((n, j, weight, text))
            known.add(sig)
    pick = sorted(ranked, key=lambda z: (-z[2], z[0], z[1]))[:24]
    return [('article', f'p{n}s{j}', txt) for n, j, _, txt in sorted(pick)]
