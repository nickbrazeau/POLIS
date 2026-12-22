# Living review protocol

**Protocol 1.0 · 22 December 2026**

**Review question** Which published or registered human influenza challenge cohorts have repeated host-response measurements, which public records describe them, and which measurements can be traced to a reusable, nonduplicated release?

This protocol documents a **retrospectively assembled starting map** and sets out the prospective review process. Discovery and preliminary curation preceded this protocol. There is no claimed preregistration, independent certification or completed systematic review. [Current progress](../catalog/review-progress.md) separates the search from independent decisions. The [change log](../CHANGELOG.md) records amendments.

## Objectives and units

The primary outcome is a verifiable map of eligible study arms, host measurements and public data availability. Secondary outcomes include coverage by specimen, modality, visit and participant group, and the reasons a resource cannot yet be used. There is no prespecified intervention effect, clinical recommendation or pooled estimate.

| Unit | Counting rule |
| --- | --- |
| Search occurrence | One query retrieving one identifier. Repeat matches across queries remain traceable. |
| Screening record | One database or identifier namespace and identifier. A citation or repository item can represent a whole study, a subset or a related report. |
| Report | A publication, registration, protocol, data paper or repository record giving evidence. Link versions and companion reports before counting independent reports. |
| Study, arm and episode | Infer identity only from corroborated protocol, registration and report evidence. A participant can return for another episode. |
| Release | One accession and version with a defined role. An umbrella project, a mirror and a derived matrix can reference the same source. |
| Person or measurement | Report denominators exactly as defined by their sources. No sum across cohorts until overlap has been resolved. |

The POLIS ID in [studies.csv](../data/studies.csv) identifies an evidence record. It can represent a study family, a secondary analysis or a scope lead. An ID is never proof of independent enrollment.

## Eligibility for the first synthesis

Apply the following rules to the relevant arm. Carry uncertain records forward for clarification. The broader catalog retains context even when an arm falls outside this synthesis.

| Domain | Include | Set aside or exclude |
| --- | --- | --- |
| Population and design | Human volunteers in a documented controlled influenza study, including eligible arms of intervention studies. No age, country, publication year, sample size or language cutoff at eligibility. | Nonhuman and in vitro work, naturally acquired infections and observational household exposure alone. |
| Exposure | Documented wild-type seasonal influenza A, initially H1N1 and H3N2. Prior vaccination or treatment is an arm variable. | Vaccine-only or live attenuated vaccine exposure, influenza B and other subtypes remain outside this edition’s primary synthesis. Preserve leads for scope amendments. |
| Host outcome | A molecular, immune, cellular, physiological or other host response measured at two or more distinct visits with repeated observation of at least a subset of the same participants. Baseline can count as a visit. | Cross-sectional only, pathogen-only measurements or no separable repeated host outcome. Retain clinical companions as supporting evidence. |
| Evidence | A report or deposit that establishes an eligible arm or contributes original data or indispensable linkage evidence for it. Multiple reports may describe one study. | Reviews, methods references and secondary analyses with no new eligible evidence are citation leads. Registrations without evidence of completed observations remain under follow-up. |
| Access | Study eligibility is assessed regardless of the presence of a download or the result of a data-access request. | Limit the public collation track to documented source listings. Evaluate use and redistribution independently of scientific inclusion. |

Check the primary paper, supplement, registration, study description and repository for agreement. Subtype, an informal study label or the term “challenge” alone does not establish wild-type status. Record the exact source and location supporting the determination. If definitions conflict, use `unclear` pending adjudication. Split mixed populations only when supported by a documented assignment. Distinguish demonstrated inseparability from absence of a publicly downloadable key.

## Discovery and reproducibility

Use the [exact query table](../data/review/queries.csv), [per-query run manifest](../data/review/run.json) and [identifier ledger](../data/review/hits.csv) together. The [replay implementation](../scripts/recheck_searches.py) records interface parameters and pagination. Each run saves UTC start and finish times, endpoints, purposes, result counts, query and identifier digests, and the translated queries returned by NCBI. Save the original edition before any change. The [update guide](update.md) covers live reruns.

| Source | Interface and intent |
| --- | --- |
| PubMed | NCBI ESearch. Broad influenza and volunteer terms, study terminology, host measurements, authors, earlier clinical literature and targeted follow-up. Some searches exclude records indexed solely as animal studies. `pm5` ends in 2007 and `pm8` in 2008. Other searches cover later dates. |
| ClinicalTrials.gov | API v2 records using title, condition and term fields. `ct12` checks names from public sources. `ct11` tests known identifiers and contributes no independent discovery evidence. |
| GEO DataSets and BioProject | NCBI ESearch, then ESummary to obtain accession identifiers. Search restrictions include organism and series or project fields. |
| ArrayExpress | BioStudies ArrayExpress collection search, retaining study accessions. |
| PRIDE | Project keyword search, retaining project accessions. |
| DataCite | DOI metadata queries using titles, descriptions and selected publisher restrictions. Retain versions, aliases and components for review. |

Search from inception wherever no individual query specifies a date. Use no language filter. English search terms and database indexing may underrepresent other languages. Obtain appropriate translation for potentially relevant reports. Record unavailable reports and the limits of retrieved evidence.

**Search quality check.** At baseline, PubMed reported 12 phrases missing from its phrase index in `pm1`, `pm4`, `pm5` and `pm6`. Following [PubMed search guidance](https://pubmed.ncbi.nlm.nih.gov/help/), the review used zero-distance proximity for those phrases. Proximity permits adjacent words in any order. Review the [pilot queries](../data/review/history/2026-12-22-pilot/queries.csv), [warnings](../data/review/history/2026-12-22-pilot/phrase-warnings.json) and [changes to the baseline](../data/review/history/2026-12-22-pilot/to-baseline.csv). The revision added 16 PubMed IDs and lost none. Two were already cited. The pilot and baseline are alternative runs, never additive sources.

**Supplementary identification.** Add public citations from the [bibliography](../data/review/bibliography.csv), [release ledger](../data/releases.csv) and [additional study sources](../data/review/additional.csv). The historical search traces [Carrat et al.](https://pubmed.ncbi.nlm.nih.gov/18230677/) and the [Adams-Phipps review](https://pmc.ncbi.nlm.nih.gov/articles/PMC9938741/) with the [pinned historical workbook](https://github.com/1DaySooner/HCTSystematicReview/blob/7df469c05b0e73b4232847268c4080260866013c/dataset.xlsm). [Historical references](../data/historical.csv) record the source reference numbers, worksheet rows and preliminary links. Do not add these again to the queue total. The public [Duke study descriptions](https://medicine.duke.edu/divisions/infectious-diseases/research/institutes-and-labs/center-infectious-disease-diagnostics-1) and [Liu study table](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1) support the Woods crosswalk.

At each update trace references and citing reports for eligible studies and relevant reviews, trial registrations, data-availability statements, corrections, retractions and related accessions. Record the discovery route, identifiers and evidence URL for each new lead. Check the continued availability and identity of old resources even when search IDs do not change. Manually identified records are reproducible as a saved ledger. The original browsing sequence and every discarded lead cannot be reconstructed.

## Independent screening

1. **Freeze a version.** Have a second information specialist or reviewer critique search syntax, filters, coverage gaps and missed known papers. Pilot the eligibility rules on a common, varied set of records. Discuss ambiguous definitions, document amendments and repeat affected decisions.
2. **Screen independently.** Two distinct reviewers use separate worksheets without prefilled judgments. Assess titles, abstracts, registry summaries or repository descriptions. Use `advance` for any potentially relevant or uncertain record. Only clear exclusions receive `exclude`. Keep a public URL, precise locator, date and reviewer code.
3. **Review full evidence.** Independently assess the report, protocol, supplements, linked releases and any corrections. Record `include`, `exclude`, `unavailable` or `unclear`. Unavailable evidence and unresolved eligibility remain pending. Record what was sought and why a decision could not be made.
4. **Resolve disagreement.** Retain both votes. A third reviewer resolves discordant decisions, reasons or duplicate targets with a documented rationale. Reviewers must be different people. The software checks reviewer codes and chronology but cannot verify identity or independence.
5. **Report exclusions.** Apply one primary reason from the ordered list below. Record any additional concerns in the locator. Cite specific reasons for potentially eligible reports excluded after full assessment. The [decision ledger](../data/review/decisions.csv) starts with a header only. Preliminary triage is never copied into reviewer votes.

| Priority | Reason code | Application |
| --- | --- | --- |
| 1 | `duplicate` | Another record represents the same evidence item. Supply the retained database and identifier. Similar cohorts or separate publications on the same participants are insufficient. |
| 2 | `nonhuman` | No eligible human study population. |
| 3 | `wrong_exposure` | No qualifying experimental arm, such as natural infection or vaccination alone. |
| 4 | `wrong_influenza` | Wrong virus, type or subtype under the current definition. |
| 5 | `no_longitudinal_host_data` | Affirmative evidence that the study lacks a qualifying repeated host measurement. |
| 6 | `inseparable_arm` | After full assessment the relevant arm cannot be distinguished for this synthesis. |
| 7 | `no_primary_evidence` | No new eligible observations or essential linkage information. Preserve useful background citations. |

Consult the [contributor instructions](../CONTRIBUTING.md) for worksheet commands. Review status is counted at the record level. For final reporting, link records to reports, merge duplicate reports with a retained reason, then identify distinct studies and arms. Reconcile reports sought, unavailable, assessed and excluded before producing a [PRISMA flow diagram](https://www.prisma-statement.org/prisma-2020-flow-diagram).

## Extraction, appraisal and synthesis

An extractor and an independent checker should verify each included record. Capture citation, year basis, study and protocol IDs, arm and setting, eligibility criteria, allocation, study dates, population definitions, repeated participants, missing visits, specimen, assay, measurement units, source versions, public file status, use terms, conflicts and record-level source locators. Preserve discrepancies and the evidence behind each resolution. Never substitute planned registry enrollment for actual study flow or profiled participants.

For each proposed study–release link record **supported**, **uncertain** or **conflicting** with evidence for the following domains.

- Identity of the cohort, arm and source report, including reuse between studies.
- Exposure definition, temporal ordering and longitudinal participant coverage.
- Selection of the assayed subset, attrition, missingness and representativeness.
- Assay comparability, repeated measurements, processing provenance and availability of clinical annotations.
- Agreement of protocol, primary report and public deposit, including selective reporting or missing outcomes.
- Access, permitted uses and provenance of any external data.

Keep scientific limitations distinct from restrictions on reuse. Resolve disagreements with an independent assessor. Do not reduce these judgments to a single quality score. Before effect estimation, predefine the estimand, bias assessment appropriate to each design and outcome, confounders, sensitivity analyses and missing-data approach in a separate protocol.

Report descriptive counts by study family, evidence status, measurement, access route and uncertainty. Show numerator, denominator and unit for each claim. Count versions and related reports explicitly. Show how estimates of coverage change when unresolved exposure, identity and duplicate-release links are set aside. No meta-analysis, certainty rating of an effect, or participant-level pooling is part of this edition.

## Living maintenance and limitations

The proposed cadence is a full rerun **each quarter**, plus review after a newly linked dataset, correction, withdrawal, major source revision or reported error. The review lead owns the schedule. A curator reviews additions, removals and modified queries. A second reviewer verifies changes, decisions and versioned products. Record a dated no-change result as well. If the review is paused or retired, publish the last search, unresolved work and reason. No background schedule is installed.

The seven sources do not cover every index, full-text archive, language, preprint server or international registry. There is no completed exhaustive forward-citation search, independent search peer review or dual screening. Future coverage work should assess additional indexes and registries, record exact search strings and dates, and repeat eligibility checks for records affected by changes. [AI use and responsibilities](ai-and-governance.md) describes assistance already used for discovery, curation, audit and software development. Record and evaluate any change in its role before relying on it. Public metadata alone cannot establish consent, participant identity or transportability.

Report deviations and rationale in the [change log](../CHANGELOG.md). Document contributors, funding, competing interests and review governance before a formal synthesis. This protocol uses [PRISMA-P](https://www.prisma-statement.org/protocols), [PRISMA 2020](https://www.prisma-statement.org/prisma-2020-checklist), [PRISMA-S](https://www.prisma-statement.org/prisma-search), [PRISMA-LSR](https://www.prisma-statement.org/lsr) and the Cochrane Handbook chapters on [selection](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-04) and [living reviews](https://www.cochrane.org/authors/handbooks-and-manuals/handbook/current/chapter-21) as planning and reporting guides.
