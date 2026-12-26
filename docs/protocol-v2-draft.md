# POLIS protocol v2 for review

**Draft · revised 25 December 2026**

This document preserves the proposal as of 25 December. Use [protocol 1.4](protocol.md), the [continuation rules](review-continuation.md) and the [published findings](../catalog/review-findings.md) to interpret the completed AI readings. Only the dated decisions in force apply to this edition.

The owner amended the exposure criterion on 23 December. The [current protocol](protocol.md) retains that exposure rule and adopts a focused reading list. The proposed review procedures below await review, approval and registration of prospective work. The [public review log](../catalog/review-progress.md) starts with a retrospectively assembled evidence map. No person is named by inference. The owner will provide consenting names and roles.

## Decision record

The question remains which human controlled infection and assigned influenza vaccination arms have repeated host measurements, what public evidence describes them and which releases can be traced to those observations. The intended output is a **public evidence map**. We make no claim of an exhaustive census or a completed systematic review.

| Decision | Application |
| --- | --- |
| Owner confirmed the current eligibility rules | Continue the longitudinal definition in protocol 1.1. Two different visits with repeated observation of at least a subset of the same people qualify. A baseline visit can count. A mandatory before-and-after pair would narrow eligibility and is outside this amendment. |
| Owner confirmed a separate inventory of broader leads | Preserve other infection subtypes, uncertain exposures, unreported registrations, uncertain records and comparators for follow-up. Separate the inventory from synthesis denominators. |
| Controlled infection | Apply the existing requirement for documented wild-type seasonal influenza A, initially H1N1 or H3N2, to the observed infection arm. A subtype label alone is insufficient. |
| Assigned influenza vaccination | Include trial-assigned vaccination with repeated host measures in the same participants and at least one observation after vaccination. This includes eligible live attenuated vaccines. No subsequent controlled infection is required. Evaluate any infection phase separately. Exclude natural experiments, observational vaccination, usual-care vaccination and natural-exposure comparisons. See [the dated amendment](vaccination.md). |
| Measurement and access | Retain repeated host outcomes allowed by the current protocol. Record molecular availability, source listing, permitted analysis and redistribution independently. No molecular file, fee, source language, calendar cutoff or approval is an eligibility requirement. |
| People and authority | Two independent people at each required stage, plus a distinct adjudicator for conflicts. AI can prepare metadata and flag inconsistencies. It cannot supply votes, sign a protocol, adjudicate or grant rights. The owner adopted [AI-assisted prioritization](ai-screening.md) on 24 December. Two agreeing AI readings can send a report to full evidence. People still make every decision about it. The owner will provide consenting names. Tasks and sign-off remain [open](ai-and-governance.md). |

## Apply the rules to an arm

1. Identify the report, version, study family, arm and episode. Distinguish the same evidence item under different identifiers from a companion report. Record source URL, version, date and a page, table, heading, paragraph or stable metadata field. Record conflicting evidence alongside supporting evidence.
2. Confirm a controlled human study. Natural infection alone, observational exposure alone and nonhuman experiments are outside the primary synthesis. Verify whether vaccination was assigned by the protocol. Prior immunization history alone does not establish assignment.
3. Confirm an eligible exposure and evidence of actual observations in the relevant arm. A protocol can identify a lead. A registry with results can contribute observed data. A registration without evidence of observations remains on follow-up. Check mixed designs arm by arm.
4. Confirm a qualifying host outcome across distinct visits in at least some of the same participants. Repeated assays at one visit and unrelated cross-sectional groups do not establish this. Two visits after the exposure may qualify. Pathogen-only observations are insufficient.
5. Determine what the report contributes. Original observations or indispensable linkage evidence can qualify. Track other secondary reports, reference lists, reanalyses and data mirrors as links. Apply `inseparable_arm` only when full evidence establishes inseparability. A missing public key alone is insufficient.
6. Preserve the unit of every count. Record planned or observed basis, parent population, time window, missing observations and whether reports reuse participants or measurements. A study family may contain several studies and a release may cover several arms. Restrict any descriptive summary to the stated unit and report unresolved alternatives separately.

At title or summary review, `advance` anything potentially relevant or uncertain. Use `exclude` only for affirmative evidence. At full review choose `include`, `exclude`, `unavailable` or `unclear`. For unavailable evidence, record attempts and dates. For ambiguity, record the competing interpretations and the next source to seek. Both remain pending. Reopen when new evidence becomes available.

Use one [primary reason](protocol.md#independent-screening) in order. Use `duplicate` with a retained identifier, `nonhuman`, `wrong_exposure`, `wrong_influenza`, `no_longitudinal_host_data`, `inseparable_arm` at full review only, then `no_primary_evidence`. Preserve subsidiary concerns in the rationale. A report with one eligible separable arm is assessed for that arm. Keep the other arms visible outside the synthesis.

## Cases for discussion after the independent exercise

These are prompts for checking the [source locations](../data/review/corrections.csv). They do not constitute screening decisions.

| Case | How the rule changes the interpretation |
| --- | --- |
| [P0007 and P0053](../data/overlaps.csv) | A common ethics title and linked reports merit investigation of a possible alias. Preserve the two leads until identity and participant overlap are checked. Different reports about the same people are still distinct reports. |
| [P0015](https://pubmed.ncbi.nlm.nih.gov/27094330/) | Figure 1 distinguishes 74 enrolled, 71 challenged and 65 analyzed. A [diary report](https://pubmed.ncbi.nlm.nih.gov/30055573/) also describes 65. The matching number does not establish identical membership. |
| [P0038](https://clinicaltrials.gov/study/NCT03220048?tab=results) | The registry total of 66 includes an 11-person sentinel group. The [main comparison](https://pubmed.ncbi.nlm.nih.gov/29567461/) starts from 55 and reports 52 challenged. Keep group and analysis denominators explicit. |
| [P0082](https://www.isrctn.com/ISRCTN85449588) | Different protocol codes for a shared product warrant separate leads. Confirm observed study results before considering an inclusion. |
| [P0088](../data/counts.csv) | A subgroup of 38 and an analysis of 189 across both respiratory groups are compatible. Require a documented subset before enforcing an inequality. |
| [Vaccine-only examples](vaccination.md#four-documented-records) | Locate both the assignment and actual repeat outcomes. Keep the prior infection-challenge and vaccine-only protocols in P0043 and P0100 separate. |
| [Mixed series](metadata-audit.md) | Titles, timing fields and filenames can identify possible repeated observations. Ambiguous identities, duplicate labels and incompatible timing remain unresolved until corroborated. Never use the count of samples as the count of people. |

The [scope worklist](../catalog/scope-triage.csv) covers every inventory record. Its prompts, available evidence and release candidates came from preliminary curation. The [relationship table](../catalog/relationships.csv) and [group examples](../data/review/groups.csv) expose current mappings. Formal arm judgments remain pending. Keep these materials away from blind practice reviewers.

## Calibrate before the formal review

Freeze the queue, material file, commit, seed, code version and date. The [practice tool](../scripts/calibration.py) orders keys by SHA-256 of a versioned seed, stream label and database–identifier pair. Take 50 without replacement from the full frame. From the remaining records take 15 papers linked to ambiguous inventory entries, 15 linked to documented entries, 10 registry records and 10 archive leads in that order. Remove selected keys after every draw. Shared study families can appear more than once. Shuffle the common set deterministically without showing the stratum or past disposition. Reviewers receive identical content and separate sheets.

Two independent reviewers lock decisions and evidence before discussing them. Compare advance versus exclude for each stratum. Report all four cells, overall, positive and negative agreement, Cohen’s κ and disagreements in reasons or duplicate targets. Show paired 95% percentile bootstrap intervals using 2,000 record resamples within each stratum. Suppress an interval when more than 5% of draws are undefined. Report those draws and any undefined point estimate. The intervals describe resampling variation in these records. Shared families and deliberate enrichment limit generalization. Never pool strata to estimate performance.

Discuss material errors even with high agreement. Use κ below 0.70, undefined κ or more than half of disagreements involving one criterion as discussion prompts. Check counts and prevalence. If the rules change, date the reason, draw a new practice round with an explicit new seed and document any repeated items. Run formal review anew, including the practice records. Keep the workbooks private. Follow the [reviewer guide](../CONTRIBUTING.md) for commands.

## Independent review, extraction and appraisal

The search team should separately freeze a held-out set, assess coverage and obtain specialist review before opening the formal queue. Establish access to lawful full evidence and translation. Two people independently review each applicable stage. A different person resolves any conflicting decision, primary reason or duplicate target after both have committed. Preserve both originals, resolution, evidence and chronology. An amendment or correction reopens dependent judgments with a dated reason.

Separate initial identification, first-stage decisions, full reports sought, attempted, unavailable, assessed and excluded, records included, linked reports and distinct studies. The [current diagram](../catalog/selection-flow.svg) counts record identifiers. It uses a first full-stage vote as evidence of an attempt. At reporting time reconcile a separate retrieval log with linked report versions. No unknown report count becomes zero.

For each included arm and report, independently extract or check identity, eligibility evidence, episode, dates, denominator and basis, comparable visits, subset selection, missingness, measurements and units, linked releases, access evidence and unresolved overlap. Record any new arm or claim explicitly. The [assessment tool](../scripts/assessment.py) provides initial checks against the existing inventory. Its count prompts identify a target population and location but withhold the proposed number. Add newly discovered evidence to a reviewed inventory revision before regenerating forms. A matching response is a prompt for review, never automatic verification.

For each study–release link assess the six [protocol domains](protocol.md#extraction-appraisal-and-synthesis) separately. Use `supported`, `uncertain` or `conflicting` with precise evidence. An unavailable source is a pending retrieval state. Cite the conflicting evidence when applicable. Keep limitations in eligibility and selection distinct from technical usability and rights. Do not average the domains.

Check all material claims independently. If lighter extraction is piloted for ancillary fields, prespecify the records and fields and sample at least 20% with a minimum of ten records, or the entire set if smaller. Stratify by source and period, record the seed, document the reviewed field denominator and distinguish wrong, incomplete and unverifiable fields. A critical error in identity, permission or counting triggers investigation at once. Use more than 5% confirmed errors as a trigger for expanded checks. A small sample cannot certify the remaining fields.

## Before activation

The lead should record consenting roles, interests, funding, search review, calibration outcomes, validation results and handling of disagreements. Freeze and date the agreed protocol and register the prospective work, including an explicit history of the earlier map, searches, audit and amendments. Record the public registration link and the applicable commit before formal screening. The team should document changes, support for translations, incident handling and the proposed update schedule. These actions remain pending. This draft authorizes no contact, file reuse, statistical pooling or clinical recommendations.
