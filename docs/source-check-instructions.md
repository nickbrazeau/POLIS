# Independent checks of the starting catalog

**26 December 2026** · [Protocol](protocol.md) · [Population glossary](../catalog/populations.md) · [Reading roles](ai-and-governance.md)

These instructions were defined after preliminary curation and before the independent checks of its population claims, records, groups and links. They answer different questions from the eligibility review. A registry can establish enrollment without establishing repeated observations. A paper can establish repeated observations without making a dataset reusable.

Two separate AI agents examine the same private evidence packets. Each packet is a bounded selection from public records, reports or aggregate repository metadata. The review coordinator prepares the source material and checks formats. Withhold the catalog's proposed count, earlier reviewer answers and decisions about the link. A proposed parent, a group label or a suggested location is a question to check. The third reviewer sees the evidence and both answers without reviewer names for all differences in findings or values. No overlapping sessions are treated as independent human review.

## For each population claim

Find the number of people in the specified population and the basis, observed or planned. An observed count must refer to people who reached that stage. Count an explicit total or the sum of explicitly disjoint groups in that population. Never sum publications or serial visits. A reused analysis may have a different count from its parent. Distinguish actual from target enrollment and people from labels, episodes, samples and measurement rows. A figure described by a caption may omit the actual numbers.

Give the source line or lines and one of the following findings.

- Reported, with an exact nonnegative integer, basis and whether stated directly or obtained by adding disjoint groups.
- Unclear, when the evidence does not isolate the requested population or the relevant value is outside the available passages.
- Unavailable, when the source file is missing or inaccessible.
- Inapplicable, when the question uses the wrong unit or population for the evidence.

Check the two readings against each other before comparing with the saved claim. Retain divergent counts. Do not edit a catalog value or transfer a count from another group on the strength of a mismatch alone.

## For records and groups

Record what the supplied public source supports for each of the eight [record fields](../scripts/assessment.py) and the three fields for each group. Keep reported assignment, observed repeat visits, assay type and units, availability of files, and evidence of shared cohorts distinct. Identify planned follow-up separately. Use an explicit unknown where the packet cannot answer the question. Do not infer that groups in different papers are independent. Do not reproduce study procedures, participant details or sequences.

## For each proposed study and release pairing

Use only the assigned public evidence and the indicated source lines. Assess the six domains separately. Supported requires specific affirmative evidence. Uncertain includes missing details or an insufficient crosswalk. Conflicting requires incompatible observations with both source pointers. Unavailable applies when there is no accessible evidence to assess the domain.

| Domain | Evidence needed for support |
| --- | --- |
| Identity | A direct report, registration or deposit link to the proposed study and relevant group. Similar authors, dates or counts alone cannot establish identity. |
| Longitudinal coverage | Actual repeated host observations for the same labels or people, with a reference event and an identifiable later visit. A schedule alone is insufficient. |
| Selection and missingness | The assayed subset and losses can be reconciled with the relevant parent population. A raw sample count cannot establish this. |
| Assay provenance | Measurement type, specimen, units or scale, and provenance are sufficiently described for the proposed data product. |
| Reporting consistency | At least two designated sources agree on comparable groups, measurement type and timing. A missing comparator is uncertain. |
| Access provenance | A current primary record documents the data object, access route and applicable conditions. This rating never grants permission to analyze or share files. |

Give a locator for every conclusion. No overall quality score. Do not infer common participants from a matching count, reverse an eligibility vote or contact a custodian. Record a remaining uncertainty even when the reviewers agree that the evidence is insufficient.

## Reading the coded ledgers

[The field ledger](../data/review/history/2026-12-26.5/appraisals/votes.csv) contains one line per reader and question. The assigned record, group or pairing determines which field is being judged. Each answer cites one to five locations in that record’s packet. Every assessment of a pairing must cite the proposed release itself. An explicit conflict requires at least two locations. Use the [line index](../data/review/history/2026-12-26.5/appraisals/pointers.csv) to map each `polis_id` and `L` number to a public URL and evidence category. `P` numbers refer to passages within the corresponding private evidence file. They are not page numbers.

| Field | Codes |
| --- | --- |
| `report_identity` | `D` direct identification, `R` registration only, `M` ambiguous parent or multiple studies, `C` conflicting identity, `U` unclear, `X` unavailable |
| `arm_and_scope` | `I` controlled infection, `V` assigned vaccine, `B` vaccine then infection, `M` mixed groups or studies, `O` other exposure, `U` unclear, `X` unavailable |
| `enrolment_and_dates` | `A` observed count and dates, `N` observed count only, `D` study dates only, `P` planned count, `U` unclear, `X` unavailable |
| `repeated_host_measures` | `Y` observed repeats, `P` planned only, `N` single visit or no host measurements, `U` unclear, `X` unavailable |
| `visits_and_missingness` | `B` visits and quantified losses, `V` visits without loss account, `P` planned only, `U` unclear, `X` unavailable |
| `measurement_units` | `B` measurement and scale, `A` measurement only, `U` unclear, `X` unavailable |
| `available_data_and_terms` | `T` open with stated terms, `O` open listing, terms incomplete, `C` controlled, `R` on request, `M` mixed routes, `N` explicitly unavailable, `U` unclear, `X` unavailable |
| `overlap` | `R` reported overlap or reuse, `P` possible overlap, `D` explicitly disjoint, `U` unclear, `X` unavailable |
| `population_and_episode` | `D` explicit population or subset, `P` planned group, `M` combined or inseparable, `U` unclear, `X` unavailable |
| `longitudinal_host_evidence` | `Y` observed repeats, `P` planned only, `N` single visit or no host measurements, `U` unclear, `X` unavailable |
| All six pairing domains | `S` supported, `U` uncertain, `C` conflicting, `X` unavailable |

[The population ledger](../data/review/history/2026-12-26.4/populations/votes.csv) separates the initial check from additional follow-up. The AI-C reviewers first saw a proposed group and locator without the catalog count. The questions on follow-up after comparison could identify a narrower population or reveal the reported totals. A question about an analysis subset can elicit a different answer from one about the whole cohort. Preserve the first reading even if a later check clarifies the intended group. The [result table](../catalog/population-checks.csv) reports both rounds.

## Limits

The source packets are bounded. They can omit a table, figure, inaccessible supplement, correction or registration amendment. The choice of source and selected passages can reflect earlier curation. Independent extraction within these packets cannot certify the search, study identity, consent or legal authority. The public audit releases structured assessments and source locators only. Any human follow-up is subject to the existing reading budget.
