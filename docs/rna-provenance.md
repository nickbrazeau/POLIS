# POLIS RNA | Which assignments can be used?

**Provenance review 2026-12-28.3 · 28 December 2026 · Companion to the frozen RNA analysis v1**

Use the full RNA data for **within-cohort longitudinal analyses** with study-specific labels. Keep specimen, assay, study family, arm, batch and visit definitions in the analysis. Account for repeated visits. The same person could appear in more than one release. No individual assignment was inferred, no profile was added or removed and no expression value changed.

| Study | What the evidence supports | Limit for analysis |
| --- | --- | --- |
| Duke DEE4 · P0003 | DEE4 and DEE4X identify the same 19-person cohort. DREAM reports 0% early treatment. | Retain one cohort. Standard treatment is described. The individual early-treatment field is inapplicable. |
| Duke DEE5 · P0004 | Of 21 participants, 14 received early treatment according to DREAM. | Keep as a mixed cohort. No verified assignments or times per individual. |
| Imperial · P0012 | Two parent trials contributed to one nasal deposit. All 119 profiles link to the archive. Of 18 histories, 17 pass the existing selection. | Use a combined nasal stratum. Keep individual trial blank and exclude from parent-specific comparisons. |
| VAX-010 · P0101 | Total enrollment was 50. The deposit has 34 with adjuvant and 16 without. The selected RNA set has 32 and 16. | Use the labels descriptively. The allocation reports conflict. Avoid randomized, as-treated and efficacy interpretations. |
| CVIA 057 · P0102 | The trial flow explains 66 starts and 65 enrolled. Of 53 deposited histories, 44 are active and 43 pass selection. | Use the three deposited active regimens. Preserve the second-dose boundary. |

The [decision register](../data/review/history/2026-12-28.3/rna-provenance/decisions.csv), [population counts](../data/review/history/2026-12-28.3/rna-provenance/denominators.csv), [evidence locators](../data/review/history/2026-12-28.3/rna-provenance/evidence.csv) and [screened records](../data/review/history/2026-12-28.3/rna-provenance/screen.csv) document the basis and the conditions for changing each decision. This review updates the earlier interpretation of Duke and CVIA. The six remaining cohorts retain their earlier limits.

## Use the private analysis copy

From the new private review folder beside the original analysis folder, run `python -B review.py` in the POLIS host environment or use the following in Python.

```python
from review import load

paired = load("paired")
print(paired.obs.groupby(["unit", "review_status"], observed=True).size())
sensitivity = load("paired", omit_open=True)
print(sensitivity.shape, sensitivity.obs.history.nunique())
```

The default paired matrix has **2,768 changes on 7,222 common genes across 407 study-specific histories**. The sensitivity view omits both Duke cohorts above, Imperial and VAX-010. It retains 1,603 changes from 302 histories across seven cohorts. This restriction tests sensitivity to those four open questions. It does not establish comparability or remove all bias. The two focused views, `blood_12h` and `pbmc_day7`, already exclude these four cohorts. Use `profiles` for 3,175 selected profiles and `native` for all 3,427 candidates including flagged visits and structural missingness. Use the original analysis guide for matrix units and pairing rules.

The loader checks the original manifest, requested matrix and private review table, then joins by unique sample key and confirms history, study, arm and selection. The `review_` fields are annotations. `review_cohort_note` describes the cohort and never supplies a participant exposure. `review_has_selected_after_day21` records later coverage for selected VAX-010 histories only. Blank means out of scope. The companion contains private technical identifiers. Keep it local. The public register contains aggregate evidence only.

## Why the trial counts differ

### CVIA 057 · resolved at the trial level

[Figure 2 and the Results in Bernstein et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC6928577/#f0002) describe one ineligible participant randomized in error and subsequently excluded. [ClinicalTrials.gov](https://clinicaltrials.gov/study/NCT03300050?tab=results) retains 66 starts and 66 baseline records. The enrollment field gives 65. Only group 4 changes between the two aggregate vectors. No subject was identified. The registry's separate ineligibility categories are not a second correction to enrollment.

| Population in registry group order | 1 | 2 | 3 | 4 | 5 | Total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Registry starts and baseline | 20 | 15 | 5 | 16 | 10 | 66 |
| Trial report after exclusion | 20 | 15 | 5 | 15 | 10 | 65 |
| Registry received treatment | 19 | 14 | 3 | 15 | 10 | 61 |
| RNA deposit | 16 | 13 | 0 | 15 | 9 | 53 |
| RNA active regimens | 16 | 13 | 0 | 15 | 0 | 44 |
| RNA selected | 15 | 13 | 0 | 15 | 0 | 43 |

The [RNA paper](https://pmc.ncbi.nlm.nih.gov/articles/PMC9741632/) and [GSE217770](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE217770) support 371 measurements from 53 histories. Nine placebo histories fall outside the active-regimen analysis. A flagged reference accounts for the final one-history loss. These are separate selection decisions. The seven previously recovered columns stay in the active set and are checked against their original file links.

### VAX-010 · enrollment confirmed, allocation conflict retained

The order below is with AS03, then without. These sources describe the same trial or its subsets. Repeated counts within one source do not provide independent confirmations.

| Source and population | With | Without | Total |
| --- | ---: | ---: | ---: |
| [Registry starts and baseline](https://clinicaltrials.gov/study/NCT01910519?tab=results) and [Williams, 2017, trial analysis, PDF p. 12](https://etd.library.emory.edu/downloads/8623hz37b?locale=it#page=12) | 35 | 15 | 50 |
| [Williams, second-dose population, PDF p. 23](https://etd.library.emory.edu/downloads/8623hz37b?locale=it#page=23) | 33 | 15 | 48 |
| Registry completion | 31 | 15 | 46 |
| [Ellebedy et al., Figure 1A](https://pmc.ncbi.nlm.nih.gov/articles/PMC7395544/), linked via [follow-up methods](https://pmc.ncbi.nlm.nih.gov/articles/PMC7888560/) | 33 | 17 | 50 |
| [Wimmers et al.](https://pmc.ncbi.nlm.nih.gov/articles/PMC8316438/), [another trial report](https://pmc.ncbi.nlm.nih.gov/articles/PMC12158788/), [ImmPort SDY1058](https://www.immport.org/shared/study/SDY1058) and [GSE102012](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE102012) | 34 | 16 | 50 |
| Deposited day zero | 33 | 16 | 49 |
| Deposited day 21 | 32 | 16 | 48 |
| Selected RNA histories | 32 | 16 | 48 |
| Selected histories with a selected visit after day 21 | 30 | 16 | 46 |

The registry also uses 35 and 15 in all ten outcome denominators and both risk populations. The Emory thesis reports two missed second doses in the adjuvanted group. The registration reports four noncompletions. Neither observation explains the three different **50-person** allocations. No evidence establishes a switch, labeling error or correction. A [secondary analysis](https://www.mdpi.com/2076-393X/14/9/792) lists 384 arrays and 49 participants. Its denominator equals the number with day-zero arrays. The reason for that count remains unverified.

One deposited history has no baseline. Another has a flagged reference. The selected 48 and the 48 observed at day 21 share only 46 histories. RNA visit presence cannot establish receipt of a dose. The 46 later selected histories also cannot be identified with the 46 registry completers.

**To resolve the discrepancy**, obtain an authoritative, dated group-level reconciliation of randomized, first-dose, second-dose, completion and deposited populations. Ask which record supports each arm definition and whether a correction exists. A causal comparison would also require verified assignment linkage and a separate design assessment.

## What would resolve the assignments?

**Duke.** [Liu, Table 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC4722633/), [DREAM methods and Supplementary Data 1](https://pmc.ncbi.nlm.nih.gov/articles/PMC6200745/) and the [study dictionary](https://www.synapse.org/Synapse:syn5647810/wiki/399110) connect DEE4 to DEE4X through study, year, site, subtype and count. The dictionary reserves `EARLYTX` for DEE5. Coding DEE4 participants as individually untreated would misstate the evidence. DREAM and a [related report](https://pmc.ncbi.nlm.nih.gov/articles/PMC4771939/) also give different early times. No early time was imported.

The [DREAM file index](https://www.synapse.org/Synapse:syn5647810/wiki/399117) points to the [training clinical file](https://www.synapse.org/Synapse:syn6043449) and [held-out folder](https://www.synapse.org/Synapse:syn6613428). Neither allows anonymous download. The [challenge registration page](https://www.synapse.org/Synapse:syn5647810/wiki/399115) shows registration is closed. The training partition includes 13 of 21 DEE5 participants. Eight were held out. A complete check needs confirmed coverage of both partitions, including any separate metadata for the held-out group. [GEO](https://www.ncbi.nlm.nih.gov/geo/query/acc.cgi?acc=GSE73072) supplies 482 unique DEE5 and 386 DEE4 array filenames. The [secondary metadata](https://huggingface.co/datasets/xuejun72/HR-VILAGE-3K3M) contain no populated treatment fields in those records. A future release-linked key needs just the exact CEL basename, coded allocation and source definition, with a separate timing source if used. Verify consistency within history. Training totals, outcomes and expression are insufficient.

**Imperial.** The [study report](https://www.nature.com/articles/s41591-026-04483-7) and [BioStudies](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-13038) name [NCT02755948](https://clinicaltrials.gov/study/NCT02755948) and [NCT04204993](https://clinicaltrials.gov/study/NCT04204993). [ENA](https://www.ebi.ac.uk/ena/browser/view/PRJEB62868) confirms ERP148001 and PRJEB62868 refer to the same deposit. The 238 file rows form 119 pairs. Source names, submitted columns, visits, sample, experiment and run identifiers agree. The two local label blocks contain eight and ten histories. Their sizes, prefixes and order do not establish trial identity. The [controlled whole-blood archive](https://ega-archive.org/datasets/EGAD50000000956) and [another study’s sample sheet](https://www.ebi.ac.uk/biostudies/arrayexpress/studies/E-MTAB-15137) both concern blood. Neither establishes a parent trial for the nasal samples.

Seek an explicit mapping from BioStudies `Source Name` to registration or a source-confirmed partition covering all 18 histories and 119 profiles. No names, dates of birth or clinical outcomes are needed. The article dated 1 July 2026 describes written requests for deidentified individual-participant meta-analysis data 12 months to five years after publication, subject to an agreement. July 2027 is the first stated window. Availability of this key is unconfirmed. No request was sent.

## Review scope and refresh

This is a targeted, AI-assisted provenance review. It has no independent human sign-off. It supplements the existing systematic review. It does not rerun the full discovery search or upgrade risk-of-bias ratings. The four Europe PMC searches returned 95 hits and 94 unique records. The screen records the evidence actually inspected, including limited access, linked versions and secondary reuse. A separate 19-record search checks publication and correction metadata, with overlap. The thesis is additional grey literature. It is checked manually.

The repository update guide describes on-demand refresh, offline replay and versioning. A clean comparison of the 42 monitored sources establishes stability of those fields at capture time. It cannot rule out unpublished corrections or new material elsewhere. Review manually checked sources and access conditions at each release. Keep prior decisions and record the rationale for each change.
