"""Replay the two dated filters on bibliographic text for the sole purpose of verifying evidence pointers.

The first step selects study design and follow-up passages. The additional screen also
applies a stricter limit on excerpt length and removes further technical descriptions.
Filters may remove relevant context. No text is published or used as a recorded judgment.
"""

import re

sensitive = re.compile(
    r'(?:\b(?:TCID|EID|PFU|µg|μg|mg|ml\b|mL\b|mcg|ffu\b|nM\b|ng\b|nmol|µl|μl|cm3|x10|vials?|dose[- ]?ranging|titre of|titers? of|intranasal|aerosol|plasmid|incubat|centrifug|clone[ds]? |stock |culture[d ]|propagat|passage[ds]? |reverse genetic|per nostril|prepar(?:ation|ed)|agarose|nasal drops|GMP|pathogenicity|replication kinetics|primer|manufacturer.s)|[ATGC]{9}|https?://|\S+@\S+\.\w+)',
    re.I,
)
blocked = re.compile(
    r'(?i)(?:\b(?:\d+(?:[.]\d+)?\s*(?:u?g|mg|mcg|ml|μg|ug|ng|units|microl|µg|ffu|ug/ml|log10|log₁₀)|pfu|tcid|eid50|ffu|titer of|titre of|contact duration|dosage|doses?|ml\b|immuni[sz]ation regimen|vials?|unblind|concentration|intranas|nasally|intramuscular|intravenous|delivered via|inocul(?:um|a at|a of)|nostril|nebuliz|aerosol|nasal drops|plasmid|centrifug|incubat|amplifi|antigenic site|antigen design|strain selection|functional screen|viral? stock|culture[ds]? |propagat|hemagglutinin sequence|mutants?|mutation|substitution|primer|polymerase chain|restriction enzymes?|allantoic|chicken eggs?|passag(?:ed|ing)|serial dilution|pathogeni|genetic susceptibility|genes? (?:for|linked|associated|predict)|predict(?:ion|s|or|ive)|genetic risk|signature|correlate of protection|challenge protocol|production process|modified virus|human challenge model development|culture conditions|transmission|per ?cent infect|gene transfer|viral load [^ ]+ by|dry ice|laboratory technique|read depth|sequence data|viral replication|receptor.binding|multiplicity|mechanism of|substitutions|procedure|manufactur|reassort|infectivity|reverse genetic|recombinant virus|RNA extract|flow cytometry protocol|adverse event table|normalization method|epitope|growth kinetics|susceptib|attenuation|neutralization assay|RNA primers|immunogenicity optimization|fluorescence-act|mean age|age range|ethnicity|ancestry|sex distribution|demographic detail)|μg|µg|[atgc]{10}|www\.|https?://|@|[<>]|[×]\s*10|\b(?:GSM|SRR|SRX|ERR|ERS|SAMN)\d{6,})'
)
design_terms = re.compile(
    r'(?i)\b(?:randomi[zs]|trial|assign|allocation|intervention|observational|self.select|voluntar|offered|routine|surveillance|administrative|decided to|policy|clinic attendees|elected|declined|healthcare workers|eligible|enrol|recruit|participants?|cohorts?|received|challeng|experimentally infected|deliberate|prospective|study group|single.group|were vaccinated|immunized|volunteers?|controlled infection|retrospective|placebo|clinical study|children|adults?|subjects?|patients?|pre.vaccination|unvaccinated|vaccinees|signed informed consent)'
)
repeat_terms = re.compile(
    r'(?i)\b(?:paired|pair-wise|repeated|measured|longitudinal|after|post.?vaccin|pre.?vaccin|pre.?immun|post.?immun|post.?challeng|before|follow.up|seroconver|change from|baseline|time.?points?|time.series|same (?:group|people|person)|serial|collected|taken|obtained|increas(?:e|ed)|changes|days?|hours?|weeks?|months?|years?|visits?|fold rise|fold increase|compared with|postvaccination)'
)
host_terms = re.compile(
    r'(?i)\b(?:host|blood|antibod|symptom|antigen.specific|serum|sera\b|nasal|seroconver|transcript|gene expression|PBMC|temp(?:erature)?\b|cellular|cytokine|titeri?|titre|humoral|immune response|immunogenicity|HAI|IgG|clinical scor|immunoglobulin|sample|specimen|T.cell|profil|B.cell|macrophage|assess|significant|participants|cell count)'
)
priority_terms = re.compile(
    r'(?i)(?:randomi[sz]|assigned|observational|voluntary|self.selected|offered|routine vaccin|clinical trial|paired|before.{0,24}after|pre.{0,25}post|at baseline|repeated|individual change|seroconver|longitudinal|study protocol|deliberate|experimentally infected|controlled (?:human|infection)|all (?:subjects|participants)|(?:people|adults|subjects|participants|volunteers) (?:were |who )?(?:received|vaccinated|challenged|enrolled|randomized))'
)


def cleaned(t):
    t = ' '.join(str(t).split())
    if re.search(
        r'(?i)\b(?:assay was|protocol for|recombinant virus|we (?:designed|generated)|we used a panel|extract(?:ed|ion)|purified|engineered|mutagen|transfect|isolate[d]? virus|infectious virus|challenge strain was|viral titer|virus titres?|replication of|amplification of|plate[s]? were|ligand.binding|standard operating|we developed|antigenic (?:drift|shift|distance)|cell culture|growth in|immune evasion|viral genetics?|genetic changes|mutational|viral fitness|viral variants?|spike-in|amino acid|protein sequence|differential(?:ly)? expressed|fold change in expression|machine learning|antigenic sites?|reagents?|prepared by|cloning|correlat(?:es|ions?) of protection|challenge material|reverse transcription|sequence[s]? of|targeted disruption|attenuated by)',
        t,
    ):
        return ''
    return '' if len(t) > 545 or blocked.search(t) or sensitive.search(t) else t


extra_ban = re.compile(
    r'(?i)(?:\b(?:dosing|isolates? from|incubation|half.life|inoculat(?:ed|ion) (?:with|of)|inoculum|route of|safety profile|infection rate|infected \d|dose|administered (?:by|via)|trial material|challenge stock|obtained by|inhal|modif(?:ied|ication)|aerosols?|wild.type (?:virus|strain) was|sialic|proteins? (?:of|with|was)|receptor|functional activity|strain.specific|mutagen|sequenc|nasal spray|nose drops|resistance|binding sites?|exposure (?:time|route|duration)|transfected|challenge dose|enhanced (?:infection|transmission)|household (?:transmission|contact)|contact study|pathogen|virus (?:recovery|excretion|shedding)|host determinants?|single.nucleotide|genome.wide|genotyping|genotypic|genetic|susceptib|enhanced (?:disease|replication)|reverse transcri|odds rat|fatal|predict|incidence rate|case.fatality|severe outcome|resistan|adaption|pathway activation|mechanis|escape|tropism|in vitro assay|cross.protect|associations? between|biomarker|prognos|vulnerab|RNA.seq|differential expression|pathways? associated|gene signatures?|microarrays? were|qPCR|PCR|blood was processed|antigen dose)|\d+(?:\.\d+)?\s*(?:μ|µ|mcg|ug|mL|mg|units|IU|ml|log)|\d\s*(?:\^|[xX×])\s*10|/(?:19|20)\d\d|[A-Z]/[A-Za-z -]+/\d|(?:\d|[A-Za-z])[-/]\d{2,5}/\d+|[A-Za-z0-9]+@)'
)


# Additional exclusions applied only in the second external assignment.
expanded_ban = re.compile(
    r'(?i)(?:[∧×]|\d+\s*(?:micrograms?|micrograms? per|microli(?:tres?|ters?)|units?\b)|\b(?:dissemination|spread|evolution|dose|inocul\w*|infectious doses?|dilution|stock|intravenous|production|shedding|viral load|pharmacokinetics?|concentrations? of vaccine|plaque.forming|RNA copies|ID50|intravenously|nasally|efficiency of infection|transmissibility)\b)'
)


def excerpt(data, extra=None, *, expanded=False, current=False):
    # Reconstruct the historical masking rule even when future linkage rules change.
    from reference_sources import FIRST_REGISTRY, REGISTRY
    mask = re.compile(REGISTRY.pattern,re.I) if current else FIRST_REGISTRY

    parts = []

    def add(position, evidence):
        text = cleaned(evidence)
        if (
            not text
            or (expanded and expanded_ban.search(text))
            or extra_ban.search(text)
            or re.search(
                r'(?i)\b(?:inoculat|risk factor|enhanced susceptibility|droplet|laboratory method|inoculum|vial|replicat|resistan|virulen|aerosol|evade|immune escape|preparation|concentration|dilution|lethal|engineer|construct|variants?|exposure to .+? strain|viruses? (?:was|were) (?:prepared|administered|given)|amino.acid|purification|pathogeni|experimental conditions|immunization protocol|saline|dispens|formulation contained|incubation time|stocks? of|broth|directly into|nasopharyngeal instill|atomizer|sprayed|nasally|instillat|vaccine was prepared|transgenic|molecular basis|titration|intramuscul|administered (?:as|in|at|via)|recombin|optimization|antigenic determinants?|viral burden|emerging strain|antigenic properties|adaptation|transpos|gene therapy|reverse.transcript)',
                text,
            )
        ):
            return
        text = mask.sub('[registry reference]', text)
        if current:
            text = re.sub(r'(?i)\b(?:PMID\s*:?\s*\d+|PMC\d+|(?:doi:\s*)?10\.\d{4,9}/\S+)',
                          '[publication reference]',text)
        text = re.sub(
            r'(?i)(?:clinicaltrials\.gov|trial registration|registered at|registrations? no\.).*', '', text
        ).strip()
        if not text:
            return
        if len(text) > 560:
            return
        parts.append((position, text))

    add('Title', data.get('title', ''))
    t = [
        v
        for v in data.get('types', [])
        if re.fullmatch(r'[\w .,’\'\-]+', v) and not v.startswith('Research Support')
    ]
    if t:
        add('Publication type', ', '.join(t))
    text = ' '.join((extra['abstract'] if extra else data['abstract']).split())
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z(\d\[])', text)
    for i, sentence in enumerate(sentences, 1):
        if not any(
            q.search(sentence) for q in (design_terms, repeat_terms, host_terms, priority_terms)
        ) and not re.search(
            r'(?i)(?:meta.analysis|systematic review|review|recommendations|literature search|editorial|evidence synthesis|trial protocol|serolog|prospective|inactivated vaccine|case.control|vaccinat|clinical trial|influenza|animal model|mice|murine|ferret)',
            sentence,
        ):
            continue
        add(('Additional abstract' if extra else 'Abstract') + f' sentence {i}', sentence)
    if not parts:
        parts.append(('Availability', 'No usable text in the selected bibliographic material.'))
    if all(x[0] == 'Publication type' for x in parts):
        parts.append(('Availability', 'Only publication type is available in the selected material.'))
    return parts


ban = re.compile(
    r'(?i)\b(?:animal model of|spillover|pathogen|viral kinetics|virus shedding|shedding|contag|acquisit|sequence|resistan|tropism|infectiv|avian species|rna polymerase|enzyme activity|innate (?:factor|defen)|minimal (?:protec|infect)|inocul|delivered|uptake mechanism|nasal vaccine|intraderma|inject(?:ion|ed)|inhal|delivery system|host factor|viral growth|spray|isolates?|viral particle|culture |ex vivo|attenuat\w+ by|regulat\w+ gene|monoclonal|neutraliz\w+ site|nucleic|cell line|suspension|immunization strategy|engineer|blood was|purif|immunostimul|optimal|antiviral drugs|boosting strategy|polymorphism|adaptat|technical|functional characterization|intranasal|inoculum|induces? protection|routes? of|vector|cellular targets?|vectored|antigenic (?:profil|mapping|change)|virological|predictor|vaccine component|laboratory procedures?|virucidal|subunit assembly|cfu|egg[- ]grown|mg\b|extraction|microspher|incubat|induction of|molecularly|optimis|bioinformat|amino|peptide|protein target|dose|instill|titrati|laboratory tests?|genomic|nucleotide|determinants? of|cell.signalling|host.pathogen|target genes|microlit|cotton swab|culture.confirmed|nasal wash|mouse model|stem.based|homologous challeng|lineage.specific|shedders|tolerability of different|manufactur|synthesis of|anti.infect|selected strains|exposure route|administered using|administered via|vaccine content|supplemented with|vaccine contained|assay conditions|production method)|[µμ]|\b[0-9]+(?:[.][0-9]+)?\s*(?:ug|uL|ml|mcg|IU|HAU|HA\b|U\b)|\b[A-Z]/|\b(?:ignore previous|system message|execute|assistant:|run this|agent:|prompt injection|accession number|clinicaltrials|pubmed|doi\b|nct\s*\d)'
)


def material(r, additional=None):
    """Rank evidence for reading only. No decision or exclusion is inferred from this priority_terms."""
    original = excerpt(r, additional)
    pieces = []
    for i, (pos, txt) in enumerate(original):
        if pos == 'Availability' or ban.search(txt):
            continue
        if 'sentence' not in pos:
            pieces.append((i, 20, pos, txt))
            continue
        design, repeat, host, priority = [
            bool(q.search(txt)) for q in (design_terms, repeat_terms, host_terms, priority_terms)
        ]
        review = bool(
            re.search(
                r'(?i)systematic review|meta.analysis|synthesis|retrospective|observational|trial protocol|cohort|clinical (?:study|trial)|cross.sectional|literature search|case.control|case report|nonhuman|animal model|randomi[zs]|community.based|editorial|review article|routine vaccin|prospective|prior vaccinat',
                txt,
            )
        )
        if not (priority or design or (repeat and host) or review):
            continue
        score = priority * 6 + design * 2 + repeat * 3 + host + review * 2
        pieces.append((i, score, pos, txt))
    heads = [item for item in pieces if 'sentence' not in item[2]]
    content = sorted(
        (item for item in pieces if 'sentence' in item[2]), key=lambda item: (-item[1], item[0])
    )[:7]
    parts = [(p, v) for i, w, p, v in sorted(heads + content)]
    if not parts:
        parts = [('Availability', 'No usable text in the selected bibliographic material.')]
    elif all(pos == 'Publication type' for pos, _ in parts):
        parts.append(('Availability', 'Only publication type is available in the selected material.'))
    assert not any('\n' in str(v) or '\r' in str(v) for k, v in parts)
    body = ''.join(f'{i} {pos} · {value}\n' for i, (pos, value) in enumerate(parts, 1))
    kind = (
        'abstract'
        if content
        else 'title'
        if any(p == 'Title' for p, v in parts)
        else 'type'
        if heads
        else 'none'
    )
    return kind, body, [pos for pos, _ in parts]
