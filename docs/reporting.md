# What POLIS can report

**Edition 2026-12-23.1 · 23 December 2026** · [Protocol in force](protocol.md) · [Record flow](../catalog/selection-flow.svg) · [Contributors and review status](ai-and-governance.md)

POLIS is a public evidence map with a prospective review plan. Its current outputs describe records and public metadata. The right-hand column below lists the gaps a future review must address. A filled row does not establish compliance. The checklist numbers refer to the cited guidance. The descriptions and judgments are POLIS's own.

## Current evidence map

The [PRISMA extension for scoping reviews](https://www.prisma-statement.org/scoping) is a useful reporting reference for the map. POLIS has not completed a scoping review.

| Item | Evidence now | Missing or outside scope |
| --- | --- | --- |
| 1 | The [front page](../README.md) identifies a public evidence map. | Reserve a completed-review title for a completed process. |
| 2 | The [catalog summary](../catalog/README.md) and [progress report](../catalog/review-progress.md) give counts by unit. | No structured review abstract or final results. |
| 3–4 | The [question and objectives](protocol.md#objectives-and-units) address repeated host measures, public releases and overlapping reports. | Update the rationale at each approved release. |
| 5 | [Protocol 1.1](protocol.md), [draft v2](protocol-v2-draft.md) and [amendments](../CHANGELOG.md) distinguish initial curation from proposed work. | No prospective registration or dated human approval. |
| 6 | [Eligibility](protocol.md#eligibility-for-the-first-synthesis) includes assigned vaccination, preserves longitudinal observation in the same people and separates broader leads. | Calibration, interpretation of ambiguous evidence and formal arm decisions remain open. |
| 7–8 | The [search reporting record](search-reporting.md) follows all 16 PRISMA-S items. The [search history](search-validation.md) records dates, amendments, overlaps and feasibility checks. | Initial manual browsing cannot be reconstructed in full. Search peer review, independent validation, more sources and language coverage need work. |
| 9 | [Worksheet and adjudication procedures](../CONTRIBUTING.md) describe two reviewers, a separate adjudicator and reopening. A [proposed AI first reading](ai-screening.md) has a public [run record](../data/review/history/2026-12-23.1/ai-screening/run.json). | No independent votes. Preliminary triage cannot supply formal exclusions. The AI reading is not adopted and its human check is pending. |
| 10–11 | The [dictionary](data-dictionary.md), [population claims](../data/counts.csv) and [field-check tool](../scripts/assessment.py) identify entities, units, locators and questions. | No independent field comparison, translations or adjudicated extraction yet. |
| 12 | The [protocol](protocol.md) specifies six domains per study–release link. | No completed independent appraisals. The chosen domains address data usability and identity. |
| 13 | The [catalog](../catalog/README.md) separates disposition, availability and study linkage. | Do not add participants across reports or pool effects from the map. |
| 14 | [Record-level accounting](../catalog/review-progress.md) reconciles the structured hits and supplementary queue. | A final flow needs reports sought, retrieved, assessed or unavailable, explicit exclusions and distinct eligible studies after linkage. |
| 15 | [Evidence records](../catalog/evidence.md), [relationships](../catalog/relationships.csv) and [groups](../data/review/groups.csv) give source characteristics and examples. | The preliminary records may share cohorts or describe ineligible arms. Group coverage is partial. |
| 16 | [Metadata audit](metadata-audit.md) and [correction log](../data/review/corrections.csv) identify discrepancies. | Source checks cannot stand in for independent appraisals. |
| 17–18 | [Counts with locators](../data/counts.csv) and [coverage graphic](../catalog/figure-1.svg) show descriptive findings by unit. | No eligible-arm synthesis, treatment comparison or effect estimate. |
| 19–21 | [Coverage limits](search-validation.md), [measurement gaps](metadata-audit.md) and [next actions](open-data-plan.md) describe what is known and unresolved. | Selection, publication, language, affiliation and access bias remain possible. The data do not establish how many cohorts can be combined. |
| 22 | [Governance record](ai-and-governance.md) identifies vacant responsibilities. | Review funding, sponsor roles and interests remain undeclared. Source-level funding still needs abstraction. |

## Prospective review

Use the [PRISMA 2020 checklist](https://www.prisma-statement.org/prisma-2020-checklist) for the final reporting decision. The plans below are conditional on approval and the product actually produced.

| Items | Record needed for a review | Current boundary |
| --- | --- | --- |
| 1–4 | Approved review title, structured abstract, rationale and question. | The map has a question and scope. A final abstract awaits verified results. |
| 5–7 | Operational eligibility, sources, platforms, dates and executable strategies. | See [scope draft](protocol-v2-draft.md) and [PRISMA-S gaps](search-reporting.md). Complete and report independent calibration and specialist review. |
| 8–10 | Account for who selected, extracted and checked each item, which fields were sought, assumptions and missing evidence. If the [AI first reading](ai-screening.md) is adopted, name the tools, versions and dates and say that records were excluded on machine assessment. Give the number marked ineligible by automation, which is the records set aside that no person read, with both AI readers' reasons. Give separately the records set aside that a person also excluded. Give the number of human readers, the false exclusions they found, both confidence limits, the lowest plausible share kept in its three forms, the dates on which their decisions were sealed and counted, the number of practice records in each sample, the number read and the number sent forward in each reading after the audit, every earlier attempt, and each change made to the routing rule. | [Local tools](../CONTRIBUTING.md) are prepared. No eligible report has two recorded reviewers. |
| 11 | Record the tool, independent judgments, reasons and dispute resolution appropriate to the review objective. | The six domains cover linked data. An intervention-effect assessment would require a separate method. |
| 12–15 | Define summaries, handling of repeated records, synthesis eligibility, missing evidence, reporting biases and any certainty method. | Use descriptive counts and explicit missingness for the map. Effect measures, meta-analysis, statistical heterogeneity, small-study tests and effect certainty are outside this objective. Investigate missing reports, selectivity of releases and inaccessible results. |
| 16–18 | Reconcile record, report, study and arm flows with near-miss exclusions, study characteristics and assessments for included evidence. | Only the record ledger reconciles. Companion articles, overlapping populations and missing full texts still need review. |
| 19–22 | Show findings for each eligible unit, prespecified descriptive synthesis, missing evidence and implications of quality limitations. | No verified included set exists. There are no effect analyses or certainty ratings. |
| 23 | Interpret results in context, limitations of evidence and review methods, and implications for future research. | Describe limitations of the preliminary map only. |
| 24 | Give registration, protocol access and amendment dates, rationale and consequences. | Protocol and [history](../CHANGELOG.md) are public. Registration of prospective work remains pending. |
| 25–26 | Name consenting contributors, support, sponsor influence and interests. | [Roles](ai-and-governance.md) remain vacant. No inference of no conflicts or no funding. |
| 27 | Identify data, forms, analysis code, versions and access restrictions. | [Reproduction guide](update.md), [catalog](../catalog/README.md) and [licenses](../LICENSE.md) are public. Reviewer-local text, controlled materials and participant data stay out of the repository. |

## Future living versions

[PRISMA-LSR](https://www.prisma-statement.org/lsr) extends the main checklist. Its [explanation](https://www.bmj.com/content/387/bmj-2024-079183) informs the following crosswalk. Each update must also identify itself, its evidence cutoff, its relationship to earlier versions and the current status of the review.

| Item | Record for each version | Evidence or gap |
| --- | --- | --- |
| L1 | Report why continual updating is warranted, frequency and triggers for search, screening, extraction, synthesis and publication, and criteria for pausing or retiring. | New reports, deposits, corrections and changing access can alter the map. The [maintenance proposal](verification.md) requires owner approval, capacity and observed cycles. |
| L2 | State changes to methods since the prior version, date, rationale and effects on earlier decisions. Report unchanged methods explicitly. | Six queries regrouped, pagination corrected, scope unchanged. [Amendment history](update.md#december-grouping-amendment) records effects on the search. |
| L3 | Give new, unchanged, changed and removed evidence by unit. Explain whether conclusions changed and whether the synthesis was refreshed. | [Membership differences](../data/review/history/2026-12-22.1/to-2026-12-22.2.csv) and [catalog amendments](../CHANGELOG.md) cover the map. No synthesized conclusions exist to update. |
| L4 | Name the responsible authors and contributors by version, with consent, roles, support and conflicts. | [AI assistance](ai-and-governance.md) is disclosed. Consenting human names and signed responsibilities remain pending. |

A maintenance run without changes still needs a dated record. A service outage, missed cycle or change in team capacity belongs in that record. Software tests alone cannot establish that the review is current.
