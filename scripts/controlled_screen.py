"""Transparent bibliographic triage, separate from the blinded eligibility readings."""

from __future__ import annotations

from collections import defaultdict
from html import unescape
import re

import controlled_capture as cap


def plain(text):
    return ' '.join(unescape(re.sub(r'<[^>]+>', ' ', str(text or ''))).split())


def regex(text):
    return re.compile(text, re.I)


FLU = regex(r'\b(?:influenza(?!e\b)|flu\b|H[13]N[12]\b|fluvid\b|grippe\b|gripal|grippal|influenzavirus)')
HUMAN = regex(
    r'\b(?:human|men\b|women\b|adult|volunteer|subject|individual|participant|patient|child|adolescent|elderly|student|recipient|recruit|pediatric|worker|person|cohorts?|people|infants?|youth|consenting|clinical trial|randomi[sz]ed controlled trial)'
)
ASSIGNED = regex(
    r'\b(?:challeng\w*|experimentally (?:induced |acquired )?(?:ill|expos|infect|cold|transmi)|experimental (?:human |influenza |viral |respiratory )*(?:infect|expos|influenza|cold|illness)|(?:controlled|induced) (?:human |influenza |viral )*(?:infect|expos|influenza|cold)|inoculat\w*|reinfected with|CHIMs?\b|HIC study|HCTs?\b|CHIVIM|CHIVA\b|HVC studies|human infection (?:model|stud)|induced (?:experimental |respiratory |viral )?disease)'
)
STRONG = regex(
    r'\b(?:human(?: viral| respiratory| influenza| influenza virus)? challenge|human (?:experimental |controlled )?infection (?:model|stud)|controlled human|CHIMs?\b|CHIVIM|experimental(?:ly)? (?:induced |infected |inoculated )?(?:human|influenza|flu\b|colds?)|volunteers?.{0,42}(?:infected|challenge|inoculat)|(?:infection|influenza|illness|challenge) (?:of|in|among) (?:healthy |adult |human )*volunteers?)'
)
VOLUNTEER = regex(
    r'\b(?:volunteers?|healthy adults?|healthy (?:persons?|men|subjects?)|healthy young|experimental group)\b'
)
FOLLOW = regex(
    r'\b(?:repeated|serial|serially|longitudinal|paired|baseline|follow.?up|each (?:participant|individual|subject)|before.{0,42}after|pre.{1,26}post\b|trajector\w*|time.?course|daily|every (?:day|morning)|symptom (?:score|diar)|within[ -](?:subject|participant|person)|over time|time points?|multiple (?:visits|times)|individual (?:changes?|profiles?)|seroconver\w*)\b'
)
LINKED = regex(
    r'\b(?:paired (?:samples?|sera|data|measurements?|observations?)|repeated measures|within[ -](?:subject|participant|person)|matched (?:samples?|pairs)|individual (?:changes?|profiles?|trajector\w*)|(?:each|same) (?:participant|subject|individual|volunteer|patient)\w*.{0,55}(?:time|visit|after|before|over|daily|days))'
)
HOST = regex(
    r'\b(?:host|symptom|clinical score|temperature|physiolog|response|immune|immunolog|antibod|serolog|serum|sera\b|molecular|transcription|gene[- ]expression|transcriptom|profile|signatures?|biomarker|omics|fatigue|fever|psycholog|well.?being|mood|cognitive|blood|sleep|activity|heart[- ]rate|vital sign|sensor|wearable|diary|diaries)'
)
RESP = regex(
    r'\b(?:respiratory|common cold|viral illness|respiratory virus|viral infection|respiratory tract infections?)\b'
)
VAC = regex(r'\b(?:vaccin|immuni[zs]|injection)')
TRIAL = regex(
    r'\b(?:clinical trial|trial|randomi[sz]|placebo|double.blind|assigned|blind(?:ed)? study|study arm|allocation)'
)
ANIMAL = regex(
    r'\b(?:mice|mouse|murine|ferret|macaque|chicken|poultry|animal model|horse|swine|piglets?|guinea pigs?|ducks?|rabbits?|dogs?|bovine|porcine|equine|non[- ]?human primates?|turkeys?|canine|feline|in vitro|cell lines?|pigs)\b'
)
OLD_INFECTION = regex(r'\b(?:infection|infected|influenza|illness|resistance|immunity|induced|illnesses)\b')
TYPES = {
    'review',
    'systematic review',
    'meta-analysis',
    'editorial',
    'comment',
    'news',
    'historical article',
    'published erratum',
    'retraction of publication',
    'practice guideline',
    'guideline',
    'biography',
    'bibliography',
    'retracted publication',
}
HOLD = regex(
    r'\b(?:retract|withdrawn|expression of concern|erratum|corrigendum|correction to|corrected and republished)'
)
FEATURES = (
    'title',
    'abstract',
    'influenza',
    'people',
    'design',
    'specific',
    'volunteer',
    'host',
    'repeat',
    'paired',
    'respiratory',
    'vaccine',
    'trial',
    'nonhuman',
    'synthesis',
    'notice',
    'title_design',
    'title_flu',
    'title_human',
    'only_animal_index',
    'infect_title',
)


def signals(title, abstract, types=(), mesh=()):
    title, abstract = plain(title), plain(abstract)
    text = ' '.join([title, abstract, *types, *mesh])
    direct = title + ' ' + abstract
    heading = set(mesh)
    results = (
        title,
        abstract,
        FLU.search(text),
        HUMAN.search(text),
        ASSIGNED.search(direct),
        STRONG.search(direct),
        VOLUNTEER.search(direct),
        HOST.search(text),
        FOLLOW.search(direct),
        LINKED.search(direct),
        RESP.search(text),
        VAC.search(direct),
        TRIAL.search(text),
        ANIMAL.search(direct),
        TYPES.intersection(t.lower() for t in types),
        HOLD.search(' '.join([title, *types])),
        ASSIGNED.search(title),
        FLU.search(title),
        HUMAN.search(title),
        'Animals' in heading and 'Humans' not in heading,
        OLD_INFECTION.search(title),
    )
    assert len(results) == len(FEATURES)
    return {k for k, v in zip(FEATURES, results) if v}


def evidence(r):
    types = [plain(x) for x in r.get('pubTypeList', {}).get('pubType', [])]
    heading = [
        plain(x.get('descriptorName', '')) for x in r.get('meshHeadingList', {}).get('meshHeading', [])
    ]
    return plain(r.get('title')), plain(r.get('abstractText')), types, heading


def priority(f, related):
    """Metadata routing never supplies an eligibility vote."""
    if not f & {'title', 'abstract'}:
        return 'no text'
    if 'notice' in f:
        return 'notice'
    if 'synthesis' in f:
        return 'secondary'
    if (
        ('only_animal_index' in f or 'nonhuman' in f)
        and not f & {'specific', 'title_human'}
        and ('only_animal_index' in f or 'people' not in f)
    ):
        return 'nonhuman signal'
    if 'specific' in f and ('influenza' in f or related):
        return 'explicit clinical'
    if {'influenza', 'design'} <= f and ('people' in f or related or 'title_design' in f):
        return 'infection signal'
    if 'design' in f and related and ('people' in f or 'title_design' in f):
        return 'linked design'
    if {'influenza', 'volunteer'} <= f and ('vaccine' not in f or related):
        return 'volunteers'
    if (
        related
        and 'vaccine' not in f
        and ('influenza' in f or 'respiratory' in f)
        and ('repeat' in f or 'abstract' not in f or {'people', 'host', 'trial'} <= f)
    ):
        return 'linked follow-up'
    if {'influenza', 'people', 'host', 'paired'} <= f and 'vaccine' not in f:
        return 'paired host'
    if 'influenza' in f and 'vaccine' in f:
        if {'trial', 'people', 'repeat'} <= f:
            return 'vaccination follow-up'
        return 'vaccination signal'
    if 'influenza' in f:
        return 'other influenza'
    if 'abstract' not in f:
        return 'title only'
    return 'other subject'


def linked_seeds():
    keys = {
        r['identifier']
        for r in cap.origin('phase-review')
        if r['database'] == 'PubMed' and r['design'] in ('I', 'B')
    }
    by_target = defaultdict(set)
    for row in cap.origin('citation-links'):
        if row['seed'] in keys:
            by_target[row['target']].add(row['seed'])
    return by_target
