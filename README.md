# POLIS

**Pooled Omics of Longitudinal Immune Studies**

POLIS maps public evidence on longitudinal human responses to controlled influenza infection and trial-assigned influenza vaccination. It connects study reports, trial registrations and host-response datasets so a reader can check **which participants were measured, what was released and where two reports might describe the same people**.

**Public evidence map** · AI agents searched, screened and wrote this edition, and they also act as its reviewers. **No person has checked their decisions.** This repository contains aggregate metadata and review tools. Participant-level values remain outside the repository.

## Project dashboard

**[Open the POLIS dashboard](https://nicholasbrazeau.com/POLIS/)** · [Study quality](https://nicholasbrazeau.com/POLIS/study-quality.html) · [RNA quality](https://nicholasbrazeau.com/POLIS/rna-quality.html) · [Review decisions](https://nicholasbrazeau.com/POLIS/rna-decisions.html)

[Search study references by author](https://nicholasbrazeau.com/POLIS/?view=1&tab=references) or [download the reference table](catalog/study-references.csv). Expand a paper to see its authors in publication order. The [citation screen](https://nicholasbrazeau.com/POLIS/rna-decisions.html?view=1&tab=screen) also shows which papers the reviewers excluded.

For offline use, choose the [summary](catalog/dashboards/summary.html), [study quality](catalog/dashboards/study-quality.html), [RNA quality](catalog/dashboards/rna-quality.html) or [review decisions](catalog/dashboards/rna-decisions.html) file on GitHub. Select **Download raw file** and open the saved HTML in your browser. Links to original reports and registries need an internet connection.

The summary covers the 28 December 2026 review through **2026-12-28.4**. Use **Sensitivity** to omit the four cohorts with unverified assignments. The RNA quality dashboard preserves the earlier screen of 3,168 profiles. The analysis copy includes seven additional verified profiles. [Check the release and its sources](docs/verification.md#dashboard-files).

## Evidence and data

**[Transcriptomic quality](catalog/rna-quality.html)** · [RNA shortlist](catalog/rna-quality.md) · [Series](catalog/rna-series.csv) · [Cohort checks](catalog/rna-quality.csv) · [Criteria](docs/rna-quality.md)

Of 19 locally retained series, **16 pass the matrix checks and eight also meet the longitudinal criteria**. The private selection contains 3,168 profiles across 406 cohort- and specimen-specific records. Counts may overlap across series. The selection uses processed expression and visit metadata alone.

**[Combined RNA analysis](docs/rna-analysis.md)** · A separate analysis copy recovers seven verified visits in one additional history. It contains 3,175 profiles, 407 study-specific histories and 2,768 paired changes on 7,222 shared genes. The [cohort register](docs/quality/rna-cohorts.csv), [sources](docs/quality/rna-evidence.csv), [registrations](docs/quality/rna-registrations.csv) and [ImmPort groups](docs/quality/rna-immport.csv) document the study links and limits. The frozen screen above is unchanged.

**[Independent RNA review](docs/rna-adjudication.md)** · [Review decisions](data/review/history/2026-12-28.4/rna-adjudication/adjudication.csv) · [Analysis limits and reopening criteria](data/review/history/2026-12-28.4/rna-adjudication/actions.csv) · [Population counts](data/review/history/2026-12-28.4/rna-adjudication/denominators.csv) · [94 citations](data/review/history/2026-12-28.4/rna-adjudication/screen.csv) · [Refresh instructions](docs/update.md#refresh-rna-provenance)

Separate AI reviewers agreed on all 11 assignment and enrollment judgments. Three initial citation screening differences were adjudicated. Use within-cohort RNA changes with the recorded restrictions. Keep Duke individual treatment, Imperial parent trials and VAX-010 randomized assignment unverified. Imperial nasal baseline and CVIA day 0 cannot establish elapsed time. The [previous supplement](docs/rna-provenance.md) and all expression matrices remain unchanged.

[Earlier outcome dashboard](catalog/quality-lock.html) · [Result appraisal](catalog/quality-lock.md) · **[Executive summary](catalog/overview.md)** · [Evidence by POLIS ID](catalog/controlled-index.md) · [Offline catalog](catalog/index.html) · [Citation benchmark](catalog/citation-benchmark.md) · [Screening queue](catalog/citation-queue.html) · [Local collection](docs/host-collection.md) · [Work packages](docs/work-packages.md)

For report-level questions about controlled infection, see the [risk-of-bias review](catalog/risk-of-bias.md) or [filter the 31 outcomes offline](catalog/risk-of-bias.html). The [earlier shortlist](catalog/controlled-quality.md) concerns participant accounting. The [controlled benchmark](catalog/controlled-benchmark.md) separates known reports from independent validation. For vaccination and other pathways, see the [broader review](catalog/confirmation.md).

<!-- review status -->
**Last search 2026-12-26 UTC · Main review · 3,969 records · 771 included · 2,737 excluded · 461 unresolved**

| Review step | Current evidence |
| --- | --- |
| Who decided | AI agents made the decisions. No person has checked them. |
| Titles and summaries | 2,481 records excluded, 1,488 advanced, 0 open. |
| Best available evidence | 1,488 of 1,488 records read. 771 included, 256 excluded, 223 unclear, 238 without enough evidence. Of 1,488 archived files, 12 supplied article text, 334 excerpts, 489 abstracts, 121 titles only and 1 no text. The others were repository, registry or web records. The initial eligibility recheck retained fields for 754 records. The stricter comparison supports 358 of them. |
| Search validation | The 48 searches and supplementary routes found 62/65 eligible reports (95.4%) on the third panel. Citation tracing raised this to 65/65 (100.0%). The 95% reference interval is 94.5–100.0%. |
| Extraction | Two AI agents checked 107 population claims. 94 supported initially, 9 supported on follow-up, 3 reclassified, 1 unresolved. |
| Study and release appraisal | Two AI agents assessed six domains for 71 pairings. 29 have identity support. 4 have conflicting reports. Permissions require separate review. Current metadata unconfirmed for FR-FCM-Z2NZ. |
| Registration and sign-off | No prospective registration. No person has signed off on this edition. |

**[Risk of bias by outcome](catalog/risk-of-bias.md)** · 25 distinct reports in the three original selections and 6 separate checks. None met the low-risk criteria. The [group review](catalog/result-groups.csv) separates the selected result from the trial design. The [FLU010 primary single-cell analysis](catalog/risk-of-bias.html#C174) uses placebo recipients.

**[Viral load and host RNA](catalog/linkage.html)** · Walters has 74 participants and [296 clinical visits](catalog/walters-days.csv) linked by study day to 541 RNA samples passing the strict filter. The [reported qPCR scale](docs/linkage.md#walters-qpcr-scale-and-zeros) is GAPDH-normalized 40 − ΔCt. The 168 zero codes remain unresolved. FLU010 lacks a verified clinical key. Duke DEE2 has 17 participants, 355 RNA samples and 170 daily titer results. Of 118 scheduled follow-up pairs, 33 have numeric titers and 85 have upper limits. A [companion report](docs/linkage.md#duke-titer-units-and-collection-times) gives explicit units for 12 numeric titers. Nine pairs have matching reported hours. No common timestamp was verified. A separate vaccine study links baseline nasal RNA to later shedding in 82 people. [Study ledger](catalog/linkage-records.csv) · [Resources](catalog/linkage-series.csv) · [Methods and restrictions](docs/linkage.md)

**[Controlled infection reporting](catalog/controlled-quality.md)** · 3 reports met the stricter participant accounting criteria. The [controlled infection benchmark](catalog/controlled-benchmark.md) retrieved all 16 infection-only reports coded as original contributions and all 3 secondary analyses before citation tracing. There were no independent qualifying reports. [Inspect the queue decisions](catalog/controlled-screening.csv) and [earlier conflicts](catalog/controlled-conflicts.csv).

**[Earlier controlled infection review](catalog/phase-review.md)** · 55 records meet the conservative criteria for repeated observations after controlled infection. Of these, 40 link to 25 existing POLIS IDs and 15 have provisional record IDs. Excluding every address with several linked registrations leaves 51 records. Several can describe the same participants.

**[Explicit within-person follow-up](catalog/repeat-evidence.md)** · 24 of the 55 selected records document the same measure in at least some of the same people in a retrospective AI check. Both initial readers supported 19 of these. Among the 24, 6 also have a retained count of people assessed repeatedly. [Find related records by POLIS ID](catalog/controlled-index.md).

**[Citation tracing](catalog/citation-benchmark.md)** · All [three gains](catalog/citation-added.csv) were published before 1990. The third panel had no eligible controlled infection reports without prior vaccination. Of 33,709 [identifiers outside earlier screening](catalog/citation-queue.html), 7,814 connect to at least two starting publications. The [screening follow-up](catalog/citation-follow-up.csv) keeps benchmark judgments separate from existing decisions.

**[Earlier search benchmarks](catalog/expanded-benchmark.md)** · Both wider vaccination searches are now routine. The original routes found [7 of 73 known reports](catalog/reference-coverage.md). The expanded routes found 72 of 73 after revision. On the second panel they found 100 of 112. All [second-panel misses](catalog/benchmark-misses.csv) concern assigned vaccination. The [screening follow-up](catalog/benchmark-follow-up.csv) also lists retrieved reports with conflicting or incomplete decisions.

**[Additional literature](catalog/additional-review.md)** · After publication holds, 473 [provisional reports](catalog/additional-inclusions.csv) have support from selected excerpts, including 471 on assigned vaccination and 2 on controlled infection. A paper can reuse a study or appear in more than one version. Keep these findings separate from the main review. The [later phase review](catalog/phase-review.md) assessed [P0780](https://doi.org/10.4049/jimmunol.46.3.163) (controlled infection, supported) and [P1052](https://pubmed.ncbi.nlm.nih.gov/3952374/) (outside scope, set aside). These reports remain separate from the main selection.

**[The 358 supported records](catalog/confirmed-records.csv)** include 90 on controlled infection, 20 on vaccination followed by controlled infection and 248 on assigned vaccination alone. Two additional AI readings and an adjudicator checked study assignment, repeated observations and direct evidence. A [later population check](catalog/denominator-checks.md) found the same pathway in 302 records. Use the `group_check` column to identify discordant or mixed groups.

**[Check the population counts](docs/count-scope.md) before using a number.** Of the supported records, 50 have a retained count of people who received the intervention, 31 have a count of people measured repeatedly and 22 have both. Blank fields indicate unresolved evidence or scope. Several records can describe the same people.

**[Check publication notices](catalog/publication-status.md).** The original readings remain visible when a publication is suspended from reuse. Two historical FLU010 counts are provisional pending verification of a correction.

**[Local host collection](docs/host-collection.md)** · One local file indexes 5,541 sample rows from 19 series by 38,227 human Gene IDs. 6,730 genes occur in every series. Native units and time origins differ. See [coverage and missing values by series](catalog/host-collection.csv).

**Source checks** · [Reproduce the first collation](docs/host-data-protocol.md) of 4,275 sample rows in 13 series. The [source comparison](catalog/host-sources.md) finds 1,581 rows with evidence of agreement between the named paper and deposit. Also requiring [eligibility support for both](catalog/confirmation.md#link-to-the-expression-file) leaves 417 rows in 2 series. The two decisions share evidence. These are sample counts. Reuse conditions remain unresolved.

**[Additional vaccine series](catalog/host-extension.md)** · The separate local file contains 1,266 rows from 6 further series. Study-level linkage remains unverified. The [source checks](catalog/host-extension-links.csv) separate title matches and shared identifiers from actual citations.

<!-- end review status -->

[AI use and responsibilities](docs/ai-and-governance.md) · [Assessment of the work plan](docs/plan-review.md) · [Protocol v2 draft](docs/protocol-v2-draft.md) · [AI screening and priorities](docs/ai-screening.md)

[Browse all POLIS IDs](catalog/all-records.csv) · [See the collation plan](docs/open-data-plan.md) · [Check review progress](catalog/review-progress.md) · [Read the protocol](docs/protocol.md)

## Which studies qualify?

[Protocol 1.4](docs/protocol.md) covers controlled seasonal influenza A infection and trials where the study assigns influenza vaccination of any kind. Vaccination can be the only challenge. The same participants must have repeated host measurements. Check that the vaccine group has at least one post-vaccination observation. Separate later controlled infection from vaccination. Exclude observational vaccination, natural experiments and studies relying only on natural exposure. [Examples, searches and limitations](docs/vaccination.md) explain the amendment.

## Start here

| If you want to… | Open |
| --- | --- |
| Check bias for a particular measurement and group | [Interactive review](catalog/risk-of-bias.html), [all outcomes](catalog/risk-of-bias.csv), [group decisions](catalog/result-groups.csv) and [audit guide](docs/bias-audit.md) |
| Find which omics studies measured viral load | [What was measured and linked](catalog/viral-load.md) and [source audit](catalog/viral-load.csv) |
| Find the strongest evidence for repeated measurements | [Higher-confidence reports](catalog/controlled-shortlist.csv), [reporting checks](catalog/controlled-quality.md) and [earlier evidence by ID](catalog/controlled-index.md) |
| Find public files and inspect their limits | [Initial shortlist](catalog/shortlist.md), [source inventory](catalog/host-inventory.csv), [combined coverage](catalog/host-collection.csv) and [symptom workbook](catalog/symptom-coverage.md) |
| Distinguish recorded enrollment from people measured repeatedly | [Who was counted](catalog/denominator-checks.md), [individual audit results](catalog/denominator-checks.csv) and [study-level definitions](catalog/populations.md) |
| Check study assignment and repeated observations | [Criteria and results](catalog/confirmation.md), [all codes and reasons](catalog/confirmation.csv) and [the narrower export](catalog/confirmed-records.csv) |
| Inspect additional publications | [Findings](catalog/additional-review.md), [supported reports](catalog/additional-inclusions.csv), [publication alerts](catalog/additional-alerts.csv) and [all decisions](catalog/additional-screening.csv) |
| Examine decisions and extracted fields | [Findings and agreement](catalog/review-findings.md), [all assessments](catalog/assessments.csv) and [unresolved evidence](catalog/follow-up.csv) |
| Follow up the unresolved records | [What became available](catalog/availability.md), [worklist](catalog/unresolved-evidence.csv) and [separate readings](catalog/later-readings.csv) |
| Check whether the registry posted outcome values | [ClinicalTrials.gov checks](catalog/trial-results.md) and [all 232 trial records](catalog/trial-results.csv) |
| Check which references might overlap | [All identifiers](catalog/all-records.csv) and [shared trial or resource identifiers](catalog/shared-identifiers.csv) and [explicit publication citations](catalog/publication-links.csv) |
| Find a study and follow the evidence | [Study index](catalog/study-index.csv) or [evidence by study ID](catalog/evidence.md) |
| See what is available and what still needs checking | [Release ledger](data/releases.csv), [priority worklist](catalog/collation.csv) and [coverage figure](catalog/figure-1.svg) |
| Check coverage, selection, assay details and access | [Study and release appraisals](catalog/appraisals.md), [pairings](catalog/appraisals.csv) and [record and group checks](catalog/field-checks.csv) |
| Understand which participants were counted | [AI source checks](catalog/population-checks.md), [population definitions](catalog/populations.md), [claims](data/counts.csv) and [machine-readable glossary](data/populations.csv) |
| Learn what the review folder contains | [Data guide](data/README.md) and [review audit trail](data/review/README.md) |
| Check or overturn a decision | [How to replace an AI decision](CONTRIBUTING.md#check-or-overturn-a-decision) and [how votes are counted](data/review/README.md) |
| Understand the public Woods pilot | [Collation plan](docs/open-data-plan.md), [published protocols](data/review/dee_protocols.csv) and [aggregate checks](data/review/pilot.csv) |
| Trace links and unresolved eligibility questions | [Relationships](catalog/relationships.csv), [scope worklist](catalog/scope-triage.csv) and [record flow](catalog/selection-flow.svg) |
| Review citation leads | [Filter the offline queue](catalog/citation-queue.html), [compare screening decisions](catalog/citation-screening.csv) or [trace each link](catalog/citation-links.csv) |
| Examine coverage and gaps | [Search validation](docs/search-validation.md), [reporting checklist](docs/search-reporting.md) and [supplementary probes](data/review/history/2026-12-26.1/supplement/run.json) and [Europe PMC checks](catalog/supplement-leads.md) |
| Examine possible missed titles | [Independent title check](catalog/title-audit.md), [all 3,969 paired readings](catalog/title-audit.csv) and [flags among earlier exclusions](catalog/title-flags.csv) |
| Audit the search and selection process | [Queries](data/review/queries.csv), [run log](data/review/run.json), [decision on every record](catalog/screening.csv), [title and summary answers](data/review/title_screen.csv) and [votes](data/review/decisions.csv) |
| Check what changed and what the tests missed | [Verification record](docs/verification.md), [fault tests](docs/fault-testing.md) and [reporting gaps](docs/reporting.md) |
| Use the catalog programmatically | [JSON](catalog/polis.json), [field definitions](docs/data-dictionary.md) and [checksums](catalog/SHA256SUMS) |
| Review a record or contribute a correction | [Contributor guide](CONTRIBUTING.md) and [change log](CHANGELOG.md) |

For interactive search, download the ZIP of the branch or commit you are reading, extract it and open [catalog/index.html](catalog/index.html) in a browser. It works offline, including filtering, study details and CSV export. Following a source link requires internet access.

## What the numbers mean

Each catalog record uses a single POLIS ID such as `P0001`. The index distinguishes the initial inventory, two report groups and provisional IDs for single records. Distinct IDs can describe the same trial. The [migration table](data/review/legacy_ids.csv) connects older links. [Sun and colleagues](https://doi.org/10.1038/s41597-026-08752-5) contributed the HR-VILAGE metadata used to cross-check six study subsets. The [source crosswalk](data/review/hr_vilage.csv) connects their labels to the POLIS IDs. A catalog entry can represent a study family, a follow-up analysis or a lead that falls outside the first synthesis. **Documented** means public evidence supports the existence of a human influenza challenge or assigned vaccination study. The eligibility decision applies separately to each report or deposit. The [current totals](catalog/README.md) count records, resources and search results separately.

**Managed** means the underlying files require controlled access. A public description can be visible before any authorization. Files, indexes and ancillary resources have separate roles. See [access definitions](data/README.md) and check permissions for analysis and redistribution.

**Included** and **excluded** are decisions by [AI agents](data/review/reviewers.csv). Two agents judge each record separately. A record leaves the review on its title and summary only when both agents rule it out. On full evidence a third agent settles disagreements. [Review progress](catalog/review-progress.md) gives the counts. Agents can share errors, and eligible studies can be missing.

**Open** includes current and previously reported public listings. Check the date and evidence level in the [access ledger](data/review/access.csv). Access conditions, permission to redistribute, participant linkage and eligibility are separate checks. The [public Woods pilot](data/review/pilot.csv) illustrates this distinction. The four influenza groups in [GSE73072](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) agree in aggregate with the [HR-VILAGE study metadata](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M/blob/c68349578b97af04d1102eac5ad9f30f85362c53/study_meta.csv). Other respiratory groups share that accession. Counts alone cannot establish individual identity.

## Reproduce this checkout

The offline build and unit tests use Python 3.10 or newer with the standard library. The command below also requires Make. The [update guide](docs/update.md) gives the individual Python commands. No service credentials, server or data downloads are needed.

```sh
git clone --branch main https://github.com/nickbrazeau/POLIS.git
cd POLIS
make verify-edition
python3 scripts/verify_manifest.py --tracked
```

Run `python3 scripts/build.py` after editing the source tables. The [update guide](docs/update.md) explains live search reruns, independent verification and publication of a new edition. Historical results stay available through version control. Each edition identifies the reviewed search and the work still outstanding.

## Citation and reuse

Cite **POLIS contributors, POLIS influenza challenge and vaccination catalog**, with the [version](CITATION.cff), commit and date used. Cite the source publications and data repositories for their own work.

[MIT](LICENSES/MIT.txt) covers original code. [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) covers original review text and curated metadata. Source data retain their own terms. See the [license and attribution guidance](LICENSE.md).
