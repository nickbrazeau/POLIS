# Living review protocol

**Protocol 1.2 · 25 December 2026**

This process amendment adopts AI-assisted prioritization and limits the initial human assignment to 13 reports, controlled infection first. The [scope amendment of 23 December](vaccination.md) and [protocol 1.1 eligibility rules](https://github.com/nickbrazeau/POLIS/blob/e7ad08036e245a7f2eb7d6172995c02af2c3e1db/docs/protocol.md) continue, with one clarification. At least one measurement must follow the infection, as it already had to follow an assigned vaccine. The [v2 proposal](protocol-v2-draft.md) remains a draft.

**Review question** Which human studies of controlled influenza infection or trial-assigned influenza vaccination have repeated host-response measurements, which public records describe them, and which measurements can be traced to a reusable, nonduplicated release?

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
| Population and design | Human participants in an interventional study. Randomization is useful evidence of assignment, but single-group and nonrandomized trials can also qualify. No eligibility cutoff for age, country, publication year, sample size or language. | Nonhuman or in vitro work, natural experiments, routine or self-selected vaccination, observational comparisons by vaccine history and studies relying on community exposure alone. |
| Controlled infection | Documented controlled wild-type seasonal influenza A infection challenge, initially H1N1 and H3N2. Check vaccination and subsequent infection as distinct exposures. | Keep influenza B infection, other subtypes and uncertain challenge definitions as leads outside the first infection synthesis. |
| Assigned vaccine | The study protocol assigns influenza vaccination as the intervention. Vaccination itself can be the challenge. Include eligible seasonal, multivalent and live attenuated vaccine arms. The review owner still has to decide whether other influenza vaccines qualify, such as H5N1 or chimeric vaccines. A subsequent deliberate infection is unnecessary. | Prior vaccination status alone, attendance at a vaccination clinic, policy changes, vaccine uptake, ecological comparisons or natural infection surveillance do not establish a vaccine challenge. A live attenuated vaccine is assessed on the vaccination pathway. |
| Host outcome | A molecular, immune, cellular, physiological or other host response measured at two or more distinct visits with repeated observation of at least a subset of the same participants. Baseline can count as a visit. At least one measurement must follow the infection or the assigned vaccine. Two visits after the exposure can qualify. | Cross-sectional only, pathogen-only measurements or no separable repeated host outcome. Retain clinical companions as supporting evidence. |
| Evidence | A report or deposit that establishes an eligible arm or contributes original data or indispensable linkage evidence for it. Multiple reports may describe one study. | Reviews, methods references and secondary analyses with no new eligible evidence are citation leads. Registrations without evidence of completed observations remain under follow-up. |
| Access | Study eligibility is assessed regardless of the presence of a download or the result of a data-access request. | Limit the public collation track to documented source listings. Evaluate use and redistribution independently of scientific inclusion. |

**Apply the two exposure rules separately.** In a sequential trial, record which observations follow vaccination and which follow controlled infection. Evaluate the vaccination period up to the next intervention, and any separable infection period, against their own evidence. Keep placebo and comparison groups linked to their trial. Do not count the same people twice or infer a vaccine response from infection measurements alone. If a trial also monitors natural infection, only a distinct protocol-assigned vaccination response can qualify. Set aside the natural-exposure comparison.

For vaccination, locate the assignment in a trial description and repeated host observations in a report, results record or deposit. Distinguish planned measurements from observed ones. A title containing “vaccine” or two sample dates from different people is insufficient. An observational vaccine study remains excluded even if it has paired samples. See [examples and open questions](vaccination.md#how-to-apply-the-amendment).

Check the primary paper, supplement, registration, study description and repository for agreement. For the infection pathway, subtype, an informal study label or the term “challenge” alone does not establish wild-type status. Record the exact source and location supporting the determination. If definitions conflict, use `unclear` pending adjudication. Split mixed populations only when supported by a documented assignment. Distinguish demonstrated inseparability from absence of a publicly downloadable key.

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

**Vaccination discovery.** Queries `vp1` and `vp2` cover complementary PubMed terminology, `vg1` searches GEO and `vc1` searches ClinicalTrials.gov. Trace the [linked publication identifiers](../data/review/vaccine_links.csv) and preserve [earlier triage flags](../data/review/reassessment.csv). The [amendment record](vaccination.md#what-the-search-can-miss) documents limits, including incomplete coverage of nonrandomized, non-omics and older vaccine trials.

**Search quality check.** At baseline, PubMed reported 12 phrases missing from its phrase index in `pm1`, `pm4`, `pm5` and `pm6`. Following [PubMed search guidance](https://pubmed.ncbi.nlm.nih.gov/help/), the review used zero-distance proximity for those phrases. Proximity permits adjacent words in any order. Review the [pilot queries](../data/review/history/2026-12-22-pilot/queries.csv), [warnings](../data/review/history/2026-12-22-pilot/phrase-warnings.json) and [changes to the baseline](../data/review/history/2026-12-22-pilot/to-baseline.csv). The revision added 16 PubMed IDs and lost none. Two were already cited. The pilot and baseline are alternative runs, never additive sources.

**Supplementary identification.** Add public citations from the [bibliography](../data/review/bibliography.csv), [release ledger](../data/releases.csv) and [additional study sources](../data/review/additional.csv). The historical search traces [Carrat et al.](https://pubmed.ncbi.nlm.nih.gov/18230677/) and the [Adams-Phipps review](https://pmc.ncbi.nlm.nih.gov/articles/PMC9938741/) with the [pinned historical workbook](https://github.com/1DaySooner/HCTSystematicReview/blob/7df469c05b0e73b4232847268c4080260866013c/dataset.xlsm). [Historical references](../data/historical.csv) record the source reference numbers, worksheet rows and preliminary links. Do not add these again to the queue total. The public [Duke study descriptions](https://medicine.duke.edu/divisions/infectious-diseases/research/institutes-and-labs/center-infectious-disease-diagnostics-1) and [Liu study table](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/#Tab1) support the Woods crosswalk.

At each update trace references and citing reports for eligible studies and relevant reviews, trial registrations, data-availability statements, corrections, retractions and related accessions. Record the discovery route, identifiers and evidence URL for each new lead. Check the continued availability and identity of old resources even when search IDs do not change. Manually identified records are reproducible as a saved ledger. The original browsing sequence and every discarded lead cannot be reconstructed.

## Independent screening

**Prioritize before assigning.** The [two AI readings](ai-screening.md) narrow a large queue to leads for source checking. Inspect the primary report, assignment, public sample metadata and unresolved cohort links. Prioritize controlled infection first. Keep trial-assigned vaccine-only reports separate. AI answers and curation notes never become reviewer votes. Every source remains visible in [screening.csv](../catalog/screening.csv).

**Which reports people read.** The [reading list](../catalog/shortlist.md) assigns 13 reports. Nine cover every controlled infection entry in the catalog that lists an open primary dataset. The other four are examples of assigned vaccine trials with repeated sampling. This is a post hoc choice, and it can miss eligible studies. Smaller, managed-access, less completely labeled and non-transcriptomic studies may be underrepresented. Sensitivity is unmeasured. The earlier 0.95 target and large random audit are retired.

**Preference for serial data.** Eleven of the 13 reports have a public sample sheet that gives a person label and a visit for every selected sample. In each of those series, at least 10 labels and at least 80% of all labels have a reference and two later visits. Nobody has confirmed that each label is one person. The other two reports describe repeated measurements, but nobody has confirmed a public person and visit key. This preference limits the current assignment only. The two-visit eligibility rule above is unchanged.

**Start at full evidence.** Both AI readers advanced each listed report, so nobody screens its title and summary first. Two people start with the full evidence. A record outside the list has no assignment in this round and stays unreviewed.

**Count all human work.** One assessment by one person at one stage counts as one reading. The team ceiling is 50, including disputes, re-readings and calibration. Thirteen reports need 26 independent readings and at most 13 adjudications, so at most 39. Each reading gives one decision per report. Judging each study arm, linking participants and checking permissions are separate work and not in this count. Do not issue the old practice set or assign extra reports without reconciling work already done. The [review folder guide](../data/review/README.md) explains how status is maintained.

1. **Freeze a version.** Keep assignments, code and source versions together. Agree on definitions before voting. Use the first assigned reports to flag ambiguity. Discuss it only after both independent votes are recorded. Document any amendment and count affected re-readings. Independent search critique remains outstanding.
2. **Review full evidence.** Two distinct reviewers use separate worksheets without prefilled judgments. Each assesses the report, protocol, supplements, linked releases and any corrections. Record `include`, `exclude`, `unavailable` or `unclear` with a public URL, precise locator, date and reviewer code. Unavailable evidence and unresolved eligibility remain pending. Record what was sought and why a decision could not be made.
3. **Resolve disagreement.** Retain both votes. A third reviewer resolves discordant decisions, reasons or duplicate targets with a documented rationale. Reviewers must be different people. The software checks reviewer codes and chronology but cannot verify identity or independence.
4. **Report exclusions.** Apply one primary reason from the ordered list below. Record any additional concerns in the locator. Cite specific reasons for potentially eligible reports excluded after full assessment. The [decision ledger](../data/review/decisions.csv) starts with a header only. Preliminary triage is never copied into reviewer votes.
5. **Plan any later round.** Further records need their own list, evidence checks and reading budget. Only a record that both AI readers advanced can skip the first screen. For any other record, two people first read the title, abstract, registry summary or repository description. They choose `advance` for a relevant or uncertain record and `exclude` for a clear exclusion only.

| Priority | Reason code | Application |
| --- | --- | --- |
| 1 | `duplicate` | Another record represents the same evidence item. Supply the retained database and identifier. Similar cohorts or separate publications on the same participants are insufficient. |
| 2 | `nonhuman` | No eligible human study population. |
| 3 | `wrong_exposure` | No qualifying experimental arm, including natural infection alone or observational vaccination without trial assignment. |
| 4 | `wrong_influenza` | Wrong virus or ineligible type or subtype for the relevant pathway. A multivalent influenza vaccine can qualify independently of the infection subtype rule. |
| 5 | `no_longitudinal_host_data` | Affirmative evidence that the study lacks a qualifying repeated host measurement. |
| 6 | `inseparable_arm` | After full assessment the relevant arm cannot be distinguished for this synthesis. |
| 7 | `no_primary_evidence` | No new eligible observations or essential linkage information. Preserve useful background citations. |

Consult the [contributor instructions](../CONTRIBUTING.md) for worksheet commands. Review status is counted at the record level. For final reporting, link records to reports, merge duplicate reports with a retained reason, then identify distinct studies and arms. Reconcile reports sought, unavailable, assessed and excluded before producing a [PRISMA flow diagram](https://www.prisma-statement.org/prisma-2020-flow-diagram).

## Extraction, appraisal and synthesis

An extractor and an independent checker should verify each included record. Capture citation, year basis, study and protocol IDs, arm and setting, eligibility criteria, allocation, study dates, population definitions, repeated participants, missing visits, specimen, assay, measurement units, source versions, public file status, use terms, conflicts and record-level source locators. Preserve discrepancies and the evidence behind each resolution. Never substitute planned registry enrollment for actual study flow or profiled participants. Use the [population glossary and worked examples](../catalog/populations.md) with each claim’s specific definition.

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
